import os
import random
from datetime import datetime, timezone, timedelta
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

from supabase import create_client


def get_supabase():
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_KEY")
    return create_client(url, key)


def seed():
    sb = get_supabase()
    now = datetime.now(timezone.utc)

    print("[QUICKBITE] Starting seed...")

    # 1. Refund policies
    policies = [
        {"scenario": "order_not_arrived", "eligible": True, "refund_percentage": 100, "time_window_hours": 24, "description": "Full refund if order never arrived"},
        {"scenario": "wrong_items", "eligible": True, "refund_percentage": 100, "time_window_hours": 48, "description": "Full refund for wrong items delivered"},
        {"scenario": "missing_items", "eligible": True, "refund_percentage": 50, "time_window_hours": 48, "description": "Partial refund for missing items"},
        {"scenario": "late_delivery", "eligible": True, "refund_percentage": 25, "time_window_hours": 2, "description": "Partial refund if delivery over 30 min late"},
        {"scenario": "quality_issue", "eligible": True, "refund_percentage": 50, "time_window_hours": 24, "description": "Partial refund for food quality issues"},
        {"scenario": "cancelled_by_restaurant", "eligible": True, "refund_percentage": 100, "time_window_hours": 1, "description": "Full refund if restaurant cancelled"},
    ]
    sb.table("qb_refund_policies").upsert(policies, on_conflict="scenario").execute()
    print(f"[QUICKBITE] Seeded {len(policies)} refund policies")

    # 2. Restaurants
    restaurants_data = [
        {"name": "Chipotle", "cuisine": "Mexican", "address": "100 Mission St SF", "rating": 4.2},
        {"name": "Pizza Hut", "cuisine": "Pizza", "address": "200 Market St SF", "rating": 4.0},
        {"name": "Panda Express", "cuisine": "Chinese", "address": "300 Castro St SF", "rating": 4.1},
        {"name": "Subway", "cuisine": "Sandwiches", "address": "400 Haight St SF", "rating": 3.9},
        {"name": "Shake Shack", "cuisine": "Burgers", "address": "500 Valencia St SF", "rating": 4.5},
        {"name": "Sweetgreen", "cuisine": "Salads", "address": "600 Hayes St SF", "rating": 4.3},
        {"name": "Din Tai Fung", "cuisine": "Taiwanese", "address": "700 Fillmore St SF", "rating": 4.7},
        {"name": "Ikes Sandwiches", "cuisine": "Sandwiches", "address": "800 Divisadero St SF", "rating": 4.4},
    ]
    r = sb.table("qb_restaurants").insert(restaurants_data).execute()
    restaurants = {row["name"]: row["id"] for row in r.data}
    print(f"[QUICKBITE] Seeded {len(restaurants)} restaurants")

    # 3. Dashers
    dashers_data = [
        {"name": "Marcus Johnson", "phone": "+14155550101", "rating": 4.8, "status": "active", "current_location": "Mission District SF"},
        {"name": "Priya Patel", "phone": "+14155550102", "rating": 4.6, "status": "active", "current_location": "SoMa SF"},
        {"name": "Carlos Rivera", "phone": "+14155550103", "rating": 4.9, "status": "active", "current_location": "Castro SF"},
        {"name": "Aisha Williams", "phone": "+14155550104", "rating": 4.7, "status": "active", "current_location": "Noe Valley SF"},
        {"name": "David Park", "phone": "+14155550105", "rating": 4.5, "status": "active", "current_location": "Richmond SF"},
    ]
    d = sb.table("qb_dashers").insert(dashers_data).execute()
    dashers = [row["id"] for row in d.data]
    print(f"[QUICKBITE] Seeded {len(dashers)} dashers")

    # 4. Customers
    customers_data = [
        {"phone": "+14155551001", "name": "Alex Chen", "email": "alex@quickbite.com", "address": "123 Valencia St SF"},
        {"phone": "+14155551002", "name": "Jordan Smith", "email": "jordan@quickbite.com", "address": "456 Market St SF"},
        {"phone": "+14155551003", "name": "Sam Rodriguez", "email": "sam@quickbite.com", "address": "789 Mission St SF"},
        {"phone": "+14155551004", "name": "Taylor Kim", "email": "taylor@quickbite.com", "address": "321 Castro St SF"},
        {"phone": "+14155551005", "name": "Morgan Lee", "email": "morgan@quickbite.com", "address": "654 Haight St SF"},
        {"phone": "+14155551006", "name": "Jamie Torres", "email": "jamie@quickbite.com", "address": "987 Divisadero St SF"},
        {"phone": "+14155551007", "name": "Riley Park", "email": "riley@quickbite.com", "address": "147 Hayes St SF"},
        {"phone": "+14155551008", "name": "Casey Johnson", "email": "casey@quickbite.com", "address": "258 Valencia St SF"},
        {"phone": "+14155551009", "name": "Drew Martinez", "email": "drew@quickbite.com", "address": "369 16th St SF"},
        {"phone": "+14155551010", "name": "Quinn Davis", "email": "quinn@quickbite.com", "address": "741 Guerrero St SF"},
    ]
    c = sb.table("qb_customers").insert(customers_data).execute()
    customers = {row["phone"]: row["id"] for row in c.data}
    print(f"[QUICKBITE] Seeded {len(customers)} customers")

    # 5. Orders - 10 specific demo scenarios + 10 random
    def order_num():
        return f"QB-{random.randint(10000, 99999)}"

    def items_for(restaurant):
        menus = {
            "Chipotle": [{"name": "Burrito Bowl", "price": 12.99, "quantity": 1}, {"name": "Chips and Guac", "price": 4.50, "quantity": 1}],
            "Pizza Hut": [{"name": "Pepperoni Pizza (Large)", "price": 18.99, "quantity": 1}, {"name": "Garlic Bread", "price": 3.99, "quantity": 1}],
            "Panda Express": [{"name": "Orange Chicken", "price": 10.99, "quantity": 1}, {"name": "Fried Rice", "price": 4.99, "quantity": 1}],
            "Subway": [{"name": "Italian BMT Footlong", "price": 11.99, "quantity": 1}, {"name": "Cookies", "price": 2.50, "quantity": 2}],
            "Shake Shack": [{"name": "ShackBurger", "price": 9.99, "quantity": 2}, {"name": "Fries", "price": 4.99, "quantity": 1}],
            "Sweetgreen": [{"name": "Harvest Bowl", "price": 14.99, "quantity": 1}, {"name": "Lemonade", "price": 3.99, "quantity": 1}],
            "Din Tai Fung": [{"name": "Pork Xiao Long Bao (10pc)", "price": 16.99, "quantity": 1}, {"name": "Fried Rice", "price": 12.99, "quantity": 1}],
            "Ikes Sandwiches": [{"name": "Menage a Trois", "price": 13.99, "quantity": 1}, {"name": "Dirty Chips", "price": 2.99, "quantity": 1}],
        }
        return menus.get(restaurant, [{"name": "Combo Meal", "price": 14.99, "quantity": 1}])

    def make_order(customer_phone, restaurant_name, status, issue_type=None, hours_ago=2, late=False, delivered_at_null=False):
        items = items_for(restaurant_name)
        subtotal = round(sum(i["price"] * i["quantity"] for i in items), 2)
        delivery_fee = 3.99
        total = round(subtotal + delivery_fee, 2)
        placed = now - timedelta(hours=hours_ago)
        estimated = placed + timedelta(minutes=35)

        if status == "delivered" and not delivered_at_null:
            if late:
                delivered_at = (estimated + timedelta(minutes=45)).isoformat()
            else:
                delivered_at = (estimated + timedelta(minutes=random.randint(3, 10))).isoformat()
        else:
            delivered_at = None

        return {
            "order_number": order_num(),
            "customer_id": customers[customer_phone],
            "restaurant_id": restaurants[restaurant_name],
            "dasher_id": random.choice(dashers),
            "status": status,
            "items": items,
            "subtotal": subtotal,
            "delivery_fee": delivery_fee,
            "total": total,
            "delivery_address": next(c["address"] for c in customers_data if c["phone"] == customer_phone),
            "placed_at": placed.isoformat(),
            "estimated_delivery": estimated.isoformat(),
            "delivered_at": delivered_at,
            "issue_type": issue_type,
        }

    orders = [
        # 10 specific demo scenarios
        make_order("+14155551001", "Chipotle", "delivered", "order_not_arrived", hours_ago=3, delivered_at_null=True),
        make_order("+14155551002", "Pizza Hut", "preparing", None, hours_ago=0.4),
        make_order("+14155551003", "Panda Express", "picked_up", None, hours_ago=0.8),
        make_order("+14155551004", "Shake Shack", "delivered", "wrong_items", hours_ago=2),
        make_order("+14155551005", "Sweetgreen", "delivered", "late_delivery", hours_ago=3, late=True),
        make_order("+14155551006", "Subway", "cancelled", "cancelled_by_restaurant", hours_ago=1),
        make_order("+14155551007", "Din Tai Fung", "delivered", None, hours_ago=5),
        make_order("+14155551008", "Chipotle", "pending", None, hours_ago=0.1),
        make_order("+14155551009", "Pizza Hut", "delivered", "missing_items", hours_ago=4),
        make_order("+14155551010", "Shake Shack", "delivered", "quality_issue", hours_ago=6),
        # 10 extra random orders
        make_order("+14155551001", "Sweetgreen", "delivered", None, hours_ago=48),
        make_order("+14155551002", "Chipotle", "delivered", None, hours_ago=72),
        make_order("+14155551003", "Ikes Sandwiches", "delivered", None, hours_ago=24),
        make_order("+14155551004", "Subway", "delivered", None, hours_ago=36),
        make_order("+14155551005", "Panda Express", "delivered", None, hours_ago=12),
        make_order("+14155551006", "Din Tai Fung", "delivered", None, hours_ago=60),
        make_order("+14155551007", "Shake Shack", "delivered", None, hours_ago=20),
        make_order("+14155551008", "Pizza Hut", "delivered", None, hours_ago=30),
        make_order("+14155551009", "Sweetgreen", "delivered", None, hours_ago=15),
        make_order("+14155551010", "Chipotle", "delivered", None, hours_ago=40),
    ]

    o = sb.table("qb_orders").insert(orders).execute()
    print(f"[QUICKBITE] Seeded {len(orders)} orders")

    # Print demo scenarios
    main_orders = o.data[:10]
    scenarios = [
        ("order_not_arrived", "Alex Chen"),
        ("order preparing", "Jordan Smith"),
        ("order picked_up", "Sam Rodriguez"),
        ("wrong_items", "Taylor Kim"),
        ("late_delivery", "Morgan Lee"),
        ("cancelled_by_restaurant", "Jamie Torres"),
        ("happy path delivered", "Riley Park"),
        ("order pending", "Casey Johnson"),
        ("missing_items", "Drew Martinez"),
        ("quality_issue", "Quinn Davis"),
    ]

    print("\n" + "=" * 60)
    print("QUICKBITE DEMO SCENARIOS")
    print("=" * 60)
    phones = [
        "+14155551001",
        "+14155551002",
        "+14155551003",
        "+14155551004",
        "+14155551005",
        "+14155551006",
        "+14155551007",
        "+14155551008",
        "+14155551009",
        "+14155551010",
    ]
    for i, (scenario, name) in enumerate(scenarios):
        order = main_orders[i]
        print(f"[DEMO] {name} ({phones[i]}) -> {order['order_number']} -> {scenario}")
    print("=" * 60)


if __name__ == "__main__":
    seed()
