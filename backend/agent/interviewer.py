import os
import time
import asyncio
from pathlib import Path
from dotenv import load_dotenv
from dataclasses import dataclass

env_path = Path(__file__).parent.parent / ".env"
load_dotenv(env_path, override=True)

from livekit import rtc
from livekit.agents import (
    AutoSubscribe,
    JobContext,
    WorkerOptions,
    cli,
    Agent,
    AgentSession,
    TurnHandlingOptions,
)
from livekit.agents import llm as lk_llm
from livekit.plugins import deepgram, cartesia, silero
from livekit.plugins import openai as lk_openai
from openai import AsyncOpenAI
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from kokoro_tts_plugin import KokoroTTS as KokoroTTSPlugin
from quickbite.prompts import QUICKBITE_SYSTEM_PROMPT
from quickbite.tools import (
    get_customer_by_phone,
    get_order_details,
    get_order_status,
    check_refund_eligibility,
    issue_refund,
    create_support_ticket,
)

import logging
logging.getLogger("hpack").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


@lk_llm.function_tool(
    name="get_order_details",
    description="Get full details of a specific order by order number. Use when customer mentions an order number like QB-12345.",
)
async def tool_get_order_details(order_number: str) -> str:
    result = await get_order_details(order_number)
    return str(result)


@lk_llm.function_tool(
    name="get_order_status",
    description="Get current status and ETA of an order. Use when customer asks where their order is or when it will arrive.",
)
async def tool_get_order_status(order_number: str) -> str:
    result = await get_order_status(order_number)
    return str(result)


@lk_llm.function_tool(
    name="get_customer_orders",
    description="Get recent orders for the customer. Use at the start of a QuickBite session to see what orders the customer has.",
)
async def tool_get_customer_orders(customer_id: str) -> str:
    from quickbite.tools import get_supabase
    sb = get_supabase()
    result = sb.table("qb_orders").select(
        "order_number, status, total, placed_at, issue_type, qb_restaurants(name)"
    ).eq("customer_id", customer_id).order("placed_at", desc=True).limit(5).execute()
    return str(result.data)


@lk_llm.function_tool(
    name="check_refund_eligibility",
    description="Check if an order qualifies for a refund based on the issue type and time window. Always check before issuing refund.",
)
async def tool_check_refund_eligibility(order_number: str) -> str:
    result = await check_refund_eligibility(order_number)
    return str(result)


@lk_llm.function_tool(
    name="issue_refund",
    description="Process a refund for a customer. Only call this after confirming eligibility. This writes to the database.",
)
async def tool_issue_refund(order_number: str, reason: str) -> str:
    result = await issue_refund(order_number, reason)
    return str(result)


@lk_llm.function_tool(
    name="create_support_ticket",
    description="Log a support interaction. Call this at the end of every QuickBite session to record what happened.",
)
async def tool_create_support_ticket(order_number: str, issue_type: str, description: str) -> str:
    result = await create_support_ticket(order_number, issue_type, description)
    return str(result)


# ── Observability ──────────────────────────────────────────────────────────────

@dataclass
class TurnMetrics:
    turn: int
    transcript: str = ""
    response: str = ""
    ttft_ms: float = 0
    llm_ms: float = 0
    tts_ms: float = 0
    total_ms: float = 0

class SessionObserver:
    def __init__(self):
        self.turn_count = 0
        self.turns: list[TurnMetrics] = []
        self.current: TurnMetrics | None = None
        self.t_start: float = 0

    def on_user_speech(self, transcript: str):
        self.turn_count += 1
        self.t_start = time.perf_counter()
        self.current = TurnMetrics(turn=self.turn_count, transcript=transcript)
        self.turns.append(self.current)
        print(f"[TURN {self.turn_count}] User: {transcript}")

    def on_metrics(self, agent_metrics):
        if not self.current:
            return
        if hasattr(agent_metrics, "ttft") and agent_metrics.ttft:
            self.current.ttft_ms = round(agent_metrics.ttft * 1000)
            print(f"[LATENCY] TTFT: {self.current.ttft_ms}ms")
        if hasattr(agent_metrics, "inference_duration") and agent_metrics.inference_duration:
            self.current.llm_ms = round(agent_metrics.inference_duration * 1000)
            print(f"[LATENCY] LLM: {self.current.llm_ms}ms")
        if hasattr(agent_metrics, "duration") and agent_metrics.duration:
            self.current.tts_ms = round(agent_metrics.duration * 1000)
            print(f"[LATENCY] TTS: {self.current.tts_ms}ms")

    def on_agent_speech_committed(self, response: str):
        if self.current:
            self.current.total_ms = round((time.perf_counter() - self.t_start) * 1000)
            self.current.response = response
            print(f"[LATENCY] Total turn: {self.current.total_ms}ms")

    def print_summary(self):
        print(f"\n{'='*50}")
        print(f"SESSION SUMMARY — {self.turn_count} turns")
        if self.turns:
            totals = [t.total_ms for t in self.turns if t.total_ms > 0]
            ttfts = [t.ttft_ms for t in self.turns if t.ttft_ms > 0]
            if totals:
                print(f"Avg total:  {sum(totals)/len(totals):.0f}ms")
                print(f"Best turn:  {min(totals):.0f}ms")
                print(f"Worst turn: {max(totals):.0f}ms")
            if ttfts:
                print(f"Avg TTFT:   {sum(ttfts)/len(ttfts):.0f}ms")
        print(f"{'='*50}\n")

# ── System prompt ──────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a sharp, experienced technical interviewer at a top SF startup.

Rules:
- Ask ONE follow-up or push back on ONE specific thing per turn
- Maximum 2 sentences per response
- If vague: ask for specifics
- If strong: acknowledge briefly then go deeper
- Never give hints
- Sound human and direct, not robotic
- No filler like "Great answer" or "Interesting"
- Always start your response with a short punchy sentence under 8 words so the user hears something immediately

Current question: "Tell me about a time you had to debug a production issue under pressure. Walk me through exactly what you did."
"""

# ── Warmup ─────────────────────────────────────────────────────────────────────

async def warmup_pipeline(
    tts: cartesia.TTS,
    stt: deepgram.STT,
):
    """
    Pre-establish WebSocket connections to Cartesia and Deepgram
    before the first user turn. This eliminates cold-start latency
    on the first real synthesis and transcription call.
    GigaML does this in production — models are loaded once and
    connections are kept warm across requests.
    """
    print(f"[WARMUP] Pre-warming TTS and STT connections...")
    t_start = time.perf_counter()

    async def warm_tts():
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(f"http://127.0.0.1:8001/health") as resp:
                    data = await resp.json()
                    print(f"[WARMUP] Kokoro ready: {data}")
        except Exception as e:
            print(f"[WARMUP] Kokoro warmup failed (is kokoro_server.py running?): {e}")

    async def warm_stt():
        try:
            stream = stt.stream()
            silent_frame = rtc.AudioFrame(
                data=bytes(640),
                sample_rate=16000,
                num_channels=1,
                samples_per_channel=320,
            )
            stream.push_frame(silent_frame)
            await stream.aclose()
            print(f"[WARMUP] Deepgram Nova-2 ready")
        except Exception as e:
            print(f"[WARMUP] STT warmup non-fatal: {e}")

    await asyncio.gather(warm_tts(), warm_stt())
    elapsed = round((time.perf_counter() - t_start) * 1000)
    print(f"[WARMUP] Both connections ready in {elapsed}ms")

# ── Entrypoint ─────────────────────────────────────────────────────────────────

async def entrypoint(ctx: JobContext):
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)

    is_quickbite = os.getenv("QUICKBITE_MODE", "false").lower() == "true"
    system_prompt = QUICKBITE_SYSTEM_PROMPT if is_quickbite else SYSTEM_PROMPT
    print(f"[AGENT] Mode: {'QuickBite Support' if is_quickbite else 'Interview Coach'}")

    customer_context = ""
    if is_quickbite:
        customer_phone = ctx.job.metadata or ""
        print(f"[QUICKBITE] Phone from room metadata: {customer_phone}")
        if customer_phone:
            print(f"[QUICKBITE] Looking up customer: {customer_phone}")
            customer_data = await get_customer_by_phone(customer_phone)
            if customer_data.get("found"):
                c = customer_data["customer"]
                recent = c.get("recent_orders", [])
                order_summary = ""
                if recent:
                    latest = recent[0]
                    order_summary = f" Their most recent order is {latest.get('order_number', 'unknown')} with status {latest.get('status', 'unknown')}."
                customer_context = f"\n\nCURRENT CALLER: {c['name']} (ID: {c['id']}).{order_summary} Address: {c.get('address', 'unknown')}."
                print(f"[QUICKBITE] Customer identified: {c['name']}")
            else:
                customer_context = f"\n\nCURRENT CALLER: Unknown customer calling from {customer_phone}. Ask them to verify their name."
                print(f"[QUICKBITE] Customer not found for phone: {customer_phone}")

    observer = SessionObserver()

    # Instantiate plugins once — connection pool is shared across all streams
    interview_stt = deepgram.STT(
        model="nova-2",
        language="en-US",
        punctuate=True,
        smart_format=True,
    )
    interview_tts = KokoroTTSPlugin(
        voice="af_heart",
        speed=1.0,
    )
    interview_vad = silero.VAD.load(
        min_speech_duration=0.1,
        min_silence_duration=0.5,
        prefix_padding_duration=0.2,
    )
    groq_client = AsyncOpenAI(
        api_key=os.getenv("GROQ_API_KEY"),
        base_url="https://api.groq.com/openai/v1",
    )
    interview_llm = lk_openai.LLM(
        client=groq_client,
        model="llama-3.3-70b-versatile",
    )

    # Warm both connections in parallel before participant joins
    await warmup_pipeline(interview_tts, interview_stt)

    session = AgentSession(
        stt=interview_stt,
        vad=interview_vad,
        llm=interview_llm,
        tts=interview_tts,
        turn_handling=TurnHandlingOptions(
            interruption={"enabled": True, "min_duration": 0.5, "min_words": 2},
            endpointing={"min_delay": 0.6},
        ),
    )

    # ── Observability hooks ────────────────────────────────────────────────────

    @session.on("user_input_transcribed")
    def on_user_speech(ev):
        if ev.is_final:
            observer.on_user_speech(ev.transcript)

    @session.on("conversation_item_added")
    def on_item_added(ev):
        msg = ev.item
        if hasattr(msg, "role") and msg.role == "assistant":
            response = msg.text_content or ""
            print(f"[AGENT]: {response}")
            observer.on_agent_speech_committed(response)

    @session.on("agent_state_changed")
    def on_agent_state(ev):
        if ev.old_state == "speaking" and ev.new_state != "speaking":
            print(f"[BARGE-IN] Agent interrupted mid-speech")

    @session.on("metrics_collected")
    def on_metrics(ev):
        observer.on_metrics(ev.metrics)

    # ── Start ──────────────────────────────────────────────────────────────────

    participant = await ctx.wait_for_participant()
    print(f"[AGENT] Participant: {participant.identity}")

    quickbite_tools = [
        tool_get_order_details,
        tool_get_order_status,
        tool_get_customer_orders,
        tool_check_refund_eligibility,
        tool_issue_refund,
        tool_create_support_ticket,
    ] if is_quickbite else []

    agent_instructions = system_prompt + customer_context

    agent = Agent(
        instructions=agent_instructions,
        tools=quickbite_tools,
    )

    await session.start(
        agent,
        room=ctx.room,
    )

    @session.on("participant_disconnected")
    def on_disconnect(participant):
        print(f"[QUICKBITE] Participant disconnected, closing session")

    # Short delay so browser audio subscription is confirmed
    await asyncio.sleep(0.5)

    if is_quickbite:
        if customer_context and "Unknown" not in customer_context:
            customer_name = customer_data["customer"]["name"].split()[0]
            greeting = f"Hi {customer_name}, thanks for calling QuickBite support. How can I help you today?"
        else:
            greeting = "Thanks for calling QuickBite support. Can I get the phone number on your account?"
    else:
        greeting = (
            "Hey, thanks for joining. Let's get started. "
            "Tell me about a time you had to debug a production issue under pressure. "
            "Walk me through exactly what you did."
        )

    session.say(greeting, allow_interruptions=True)

    # Keep alive until room disconnects
    try:
        await asyncio.sleep(3600)
    except asyncio.CancelledError:
        pass
    finally:
        print(f"[QUICKBITE] Session ended cleanly")
        observer.print_summary()


# ── Worker ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    cli.run_app(WorkerOptions(
        entrypoint_fnc=entrypoint,
        agent_name="interview-coach",
    ))
