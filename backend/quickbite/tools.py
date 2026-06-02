import os
import asyncio
from datetime import datetime, timezone
from dotenv import load_dotenv
from pathlib import Path

load_dotenv(Path(__file__).parent.parent / ".env")

from supabase import create_client, Client

def get_supabase() -> Client:
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_ANON_KEY") or os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise ValueError("SUPABASE_URL and SUPABASE_SERVICE_KEY must be set in .env")
    return create_client(url, key)

async def get_customer_by_phone(phone: str) -> dict:
    """Identify customer from phone number. Called on session start."""
    try:
        sb = get_supabase()
        # Normalize phone number
        normalized = phone.strip().replace(" ", "").replace("-", "")
        if not normalized.startswith("+"):
            normalized = "+" + normalized
        result = sb.table("qb_customers").select("*").eq("phone", normalized).execute()
        if result.data:
            customer = result.data[0]
            # Get their most recent order
            orders = sb.table("qb_orders").select("*").eq("customer_id", customer["id"]).order("placed_at", desc=True).limit(3).execute()
            customer["recent_orders"] = orders.data
            return {"found": True, "customer": customer}
        return {"found": False, "phone": phone}
    except Exception as e:
        return {"error": str(e)}

async def get_order_details(order_number: str) -> dict:
    """Get full details of a specific order including restaurant and dasher info."""
    try:
        sb = get_supabase()
        result = sb.table("qb_orders").select(
            "*, qb_customers(name, phone, email), qb_restaurants(name, cuisine), qb_dashers(name, phone, current_location, rating)"
        ).eq("order_number", order_number.upper()).execute()
        if result.data:
            return {"found": True, "order": result.data[0]}
        return {"found": False, "order_number": order_number}
    except Exception as e:
        return {"error": str(e)}

async def get_order_status(order_number: str) -> dict:
    """Get current status and ETA of an order."""
    try:
        sb = get_supabase()
        result = sb.table("qb_orders").select(
            "order_number, status, placed_at, estimated_delivery, delivered_at, issue_type, qb_restaurants(name), qb_dashers(name, current_location)"
        ).eq("order_number", order_number.upper()).execute()
        if not result.data:
            return {"found": False}
        order = result.data[0]
        now = datetime.now(timezone.utc)

        # Calculate ETA
        eta_message = ""
        if order["status"] == "preparing":
            eta_message = "Being prepared at the restaurant. Estimated 20-25 minutes."
        elif order["status"] == "picked_up":
            eta_message = "Dasher has picked up your order. Estimated 10-15 minutes."
        elif order["status"] == "delivered":
            eta_message = "Delivered."
        elif order["status"] == "pending":
            eta_message = "Order received, waiting for restaurant confirmation."
        elif order["status"] == "cancelled":
            eta_message = "Order was cancelled."

        return {
            "found": True,
            "order_number": order["order_number"],
            "status": order["status"],
            "restaurant": order["qb_restaurants"]["name"] if order.get("qb_restaurants") else "Unknown",
            "dasher": order["qb_dashers"]["name"] if order.get("qb_dashers") else None,
            "dasher_location": order["qb_dashers"]["current_location"] if order.get("qb_dashers") else None,
            "eta_message": eta_message,
            "placed_at": order["placed_at"],
            "estimated_delivery": order["estimated_delivery"],
            "delivered_at": order["delivered_at"],
            "issue_type": order["issue_type"],
        }
    except Exception as e:
        return {"error": str(e)}

async def check_refund_eligibility(order_number: str) -> dict:
    """Check if an order is eligible for refund based on issue type and time window."""
    try:
        sb = get_supabase()
        order_result = sb.table("qb_orders").select("*").eq("order_number", order_number.upper()).execute()
        if not order_result.data:
            return {"eligible": False, "reason": "Order not found"}

        order = order_result.data[0]
        issue_type = order.get("issue_type")

        if not issue_type:
            return {"eligible": False, "reason": "No issue reported on this order"}

        policy_result = sb.table("qb_refund_policies").select("*").eq("scenario", issue_type).execute()
        if not policy_result.data:
            return {"eligible": False, "reason": "No policy found for this issue type"}

        policy = policy_result.data[0]

        # Check time window
        placed_at = datetime.fromisoformat(order["placed_at"].replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        hours_elapsed = (now - placed_at).total_seconds() / 3600

        if hours_elapsed > policy["time_window_hours"]:
            return {
                "eligible": False,
                "reason": f"Outside {policy['time_window_hours']}-hour refund window",
                "hours_elapsed": round(hours_elapsed, 1),
            }

        refund_amount = round(float(order["total"]) * policy["refund_percentage"] / 100, 2)

        return {
            "eligible": True,
            "order_number": order_number,
            "issue_type": issue_type,
            "refund_percentage": policy["refund_percentage"],
            "refund_amount": refund_amount,
            "original_total": order["total"],
            "policy_description": policy["description"],
        }
    except Exception as e:
        return {"error": str(e)}

async def issue_refund(order_number: str, reason: str) -> dict:
    """Process a refund for a customer. Updates the database and creates a resolved support ticket."""
    try:
        sb = get_supabase()

        eligibility = await check_refund_eligibility(order_number)
        if not eligibility.get("eligible"):
            return {"success": False, "reason": eligibility.get("reason", "Not eligible")}

        order_result = sb.table("qb_orders").select("*").eq("order_number", order_number.upper()).execute()
        if not order_result.data:
            return {"success": False, "reason": "Order not found"}

        order = order_result.data[0]
        refund_amount = eligibility["refund_amount"]

        ticket = sb.table("qb_support_tickets").insert({
            "order_id": order["id"],
            "customer_id": order["customer_id"],
            "issue_type": order.get("issue_type", "general"),
            "description": reason,
            "resolution": f"Full refund of ${refund_amount} issued to customer.",
            "status": "resolved",
            "refund_amount": refund_amount,
            "resolved_at": datetime.now(timezone.utc).isoformat(),
            "agent_actions": [
                {
                    "action": "refund_issued",
                    "amount": refund_amount,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            ]
        }).execute()

        print(f"[QUICKBITE] Refund issued: ${refund_amount} for {order_number}")

        return {
            "success": True,
            "order_number": order_number,
            "refund_amount": refund_amount,
            "message": f"Refund of ${refund_amount} processed. Customer will see it in 3-5 business days.",
            "ticket_id": ticket.data[0]["id"] if ticket.data else None,
        }
    except Exception as e:
        print(f"[QUICKBITE] Refund error: {e}")
        return {"success": False, "error": str(e)}

async def create_support_ticket(order_number: str, issue_type: str, description: str) -> dict:
    """Log a support interaction without issuing a refund."""
    try:
        sb = get_supabase()
        order_result = sb.table("qb_orders").select("id, customer_id").eq("order_number", order_number.upper()).execute()
        if not order_result.data:
            return {"success": False, "reason": "Order not found"}
        order = order_result.data[0]
        ticket = sb.table("qb_support_tickets").insert({
            "order_id": order["id"],
            "customer_id": order["customer_id"],
            "issue_type": issue_type,
            "description": description,
            "status": "open",
            "agent_actions": [{"action": "ticket_created", "timestamp": datetime.now(timezone.utc).isoformat()}]
        }).execute()
        return {"success": True, "ticket_id": ticket.data[0]["id"]}
    except Exception as e:
        return {"success": False, "error": str(e)}
