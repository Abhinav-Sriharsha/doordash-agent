import io
import sys
import time
import struct
import asyncio
import aiohttp
import numpy as np
from pathlib import Path
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional, TYPE_CHECKING

from livekit.agents import tts, utils
from livekit import rtc
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS, APIConnectOptions

KOKORO_URL = "http://127.0.0.1:8001"
SAMPLE_RATE = 24000
NUM_CHANNELS = 1


class KokoroTTS(tts.TTS):
    def __init__(
        self,
        voice: str = "af_heart",
        speed: float = 1.0,
        base_url: str = KOKORO_URL,
    ):
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=SAMPLE_RATE,
            num_channels=NUM_CHANNELS,
        )
        self._voice = voice
        self._speed = speed
        self._base_url = base_url

    @asynccontextmanager
    async def synthesize(self, text: str, *, conn_options: Optional[APIConnectOptions] = None, **kwargs):
        conn_options = conn_options or DEFAULT_API_CONNECT_OPTIONS
        stream = KokoroChunkedStream(
            tts=self,
            text=text,
            voice=self._voice,
            speed=self._speed,
            base_url=self._base_url,
            conn_options=conn_options,
        )
        try:
            yield stream
        finally:
            await stream.aclose()

    def stream(self, *, conn_options: Optional[APIConnectOptions] = None, **kwargs):
        conn_options = conn_options or DEFAULT_API_CONNECT_OPTIONS
        return KokoroSynthesizeStream(
            tts=self,
            voice=self._voice,
            speed=self._speed,
            base_url=self._base_url,
            conn_options=conn_options,
        )


class KokoroChunkedStream(tts.ChunkedStream):
    def __init__(self, *, tts, text: str, voice: str, speed: float, base_url: str, conn_options=None):
        super().__init__(tts=tts, input_text=text, conn_options=conn_options or DEFAULT_API_CONNECT_OPTIONS)
        self._text = text
        self._voice = voice
        self._speed = speed
        self._base_url = base_url

    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        t_start = time.perf_counter()
        text = self._text.strip()
        if not text:
            return

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self._base_url}/synthesize",
                    json={
                        "text": text,
                        "voice": self._voice,
                        "speed": self._speed,
                    },
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    resp.raise_for_status()
                    wav_bytes = await resp.read()

            elapsed = int((time.perf_counter() - t_start) * 1000)
            print(f"[KOKORO] {len(text)} chars in {elapsed}ms")

            # Skip 44-byte WAV header to get raw int16 PCM bytes
            pcm_data = wav_bytes[44:]

            request_id = utils.shortuuid()
            output_emitter.initialize(
                request_id=request_id,
                sample_rate=SAMPLE_RATE,
                num_channels=NUM_CHANNELS,
                mime_type="audio/pcm",
                stream=False,
            )

            # Push all PCM bytes directly (AudioEmitter handles chunking internally based on frame_size_ms)
            output_emitter.push(pcm_data)

        except Exception as e:
            print(f"[KOKORO] Error: {e}")
            raise


class KokoroSynthesizeStream(tts.SynthesizeStream):
    def __init__(self, *, tts, voice: str, speed: float, base_url: str, conn_options=None):
        super().__init__(tts=tts, conn_options=conn_options or DEFAULT_API_CONNECT_OPTIONS)
        self._voice = voice
        self._speed = speed
        self._base_url = base_url
        self._buf = []

    def push_text(self, text: str) -> None:
        if text:
            self._buf.append(text)

    def flush(self) -> None:
        pass

    def end_input(self) -> None:
        pass

    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        text = " ".join(self._buf).strip()
        if not text:
            return

        t_start = time.perf_counter()
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self._base_url}/synthesize",
                    json={
                        "text": text,
                        "voice": self._voice,
                        "speed": self._speed,
                    },
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    resp.raise_for_status()
                    wav_bytes = await resp.read()

            elapsed = int((time.perf_counter() - t_start) * 1000)
            print(f"[KOKORO STREAM] {len(text)} chars in {elapsed}ms")

            # Skip 44-byte WAV header to get raw int16 PCM bytes
            pcm_data = wav_bytes[44:]

            request_id = utils.shortuuid()
            output_emitter.initialize(
                request_id=request_id,
                sample_rate=SAMPLE_RATE,
                num_channels=NUM_CHANNELS,
                mime_type="audio/pcm",
                stream=True,
            )

            # Push all PCM bytes directly
            output_emitter.push(pcm_data)

        except Exception as e:
            print(f"[KOKORO STREAM] Error: {e}")
            raise
