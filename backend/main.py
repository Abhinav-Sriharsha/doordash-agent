import os
import random
import time
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from pydantic import BaseModel
from livekit.api import AccessToken, VideoGrants, LiveKitAPI, CreateAgentDispatchRequest

load_dotenv()

app = FastAPI(title="interview-coach")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_REQUIRED_ENV_VARS = [
    "ANTHROPIC_API_KEY",
    "DEEPGRAM_API_KEY",
    "CARTESIA_API_KEY",
    "LIVEKIT_URL",
    "LIVEKIT_API_KEY",
    "LIVEKIT_API_SECRET",
]


@app.get("/")
def root():
    return {"status": "ok", "service": "interview-coach"}


@app.get("/health")
def health():
    return {"healthy": True}


@app.get("/config-check")
def config_check():
    """Returns which required env vars are set (true/false) without exposing values."""
    return {key: bool(os.getenv(key)) for key in _REQUIRED_ENV_VARS}


class TokenRequest(BaseModel):
    room_name: str = ""
    phone: str = ""


@app.post("/token")
async def get_token(request: TokenRequest):
    livekit_url = os.getenv("LIVEKIT_URL")
    api_key = os.getenv("LIVEKIT_API_KEY")
    api_secret = os.getenv("LIVEKIT_API_SECRET")

    # Generate unique room per session if not specified
    room_name = request.room_name or f"interview-{int(time.time())}"

    token = AccessToken(api_key, api_secret)
    token.with_identity(f"user-{random.randint(100000, 999999)}")
    token.with_grants(VideoGrants(
        room=room_name,
        room_join=True,
        can_publish=True,
        can_subscribe=True,
        can_publish_data=True,
    ))
    jwt = token.to_jwt()

    async with LiveKitAPI(
        url=livekit_url.replace("wss://", "https://"),
        api_key=api_key,
        api_secret=api_secret,
    ) as lk:
        try:
            await lk.agent_dispatch.create_dispatch(
                CreateAgentDispatchRequest(
                    room=room_name,
                    agent_name="interview-coach",
                    metadata=request.phone,
                )
            )
            print(f"[DISPATCH] Agent dispatched to {room_name}")
        except Exception as e:
            print(f"[DISPATCH ERROR] {e}")

    return {"token": jwt, "room": room_name, "url": livekit_url}
