"""Shared HTTP clients for Groq / OpenRouter with long keep-alive, plus warm-up.

Measured on the venue laptop (Windows): `import openai` takes ~3 s and blocks the event loop, so it is
imported here at module load (process start), never lazily during a call. A cold HTTPS connection to
Groq adds ~1-2 s; httpx drops idle connections after 5 s by default (longer than the gap between turns),
so these clients keep them for 90 s, and the worker/agent re-warm them while the phone rings and every 20 s.
"""

from __future__ import annotations

import array
import asyncio
import logging
import math
import time

import httpx
from openai import AsyncOpenAI  # heavy import (~3 s): at process start, not mid-call

from ..config import settings

log = logging.getLogger("kavach.calling.clients")
_http: dict[str, httpx.AsyncClient] = {}
_oa: dict[tuple[str, str], AsyncOpenAI] = {}


def http(base_url: str) -> httpx.AsyncClient:
    c = _http.get(base_url)
    if c is None or c.is_closed:
        c = httpx.AsyncClient(timeout=httpx.Timeout(8.0, connect=5.0),
                              limits=httpx.Limits(max_connections=8, max_keepalive_connections=4, keepalive_expiry=90))
        _http[base_url] = c
    return c


def openai_client(base_url: str, api_key: str) -> AsyncOpenAI:
    key = (base_url, api_key)
    c = _oa.get(key)
    if c is None:
        c = AsyncOpenAI(api_key=api_key, base_url=base_url, max_retries=0, http_client=http(base_url))
        c.chat.completions, c.audio.transcriptions  # noqa: B018 - build the lazy resources now (~0.2 s)
        _oa[key] = c
    return c


def groq() -> AsyncOpenAI | None:
    return openai_client(settings.groq_base_url, settings.groq_api_key) if settings.groq_api_key else None


def prepare() -> None:
    """Build every client up front (call at process start)."""
    groq()
    if settings.openrouter_api_key:
        openai_client(settings.openrouter_base_url, settings.openrouter_api_key)


async def _touch(base_url: str, api_key: str, n: int = 2) -> None:
    # n parallel requests -> n pooled connections (STT and the LLM can then run at the same time)
    async def one():
        try:
            await http(base_url).get(base_url.rstrip("/") + "/models", headers={"Authorization": f"Bearer {api_key}"})
        except Exception as e:  # noqa: BLE001
            log.debug("warm %s failed: %s", base_url, e)

    await asyncio.gather(*(one() for _ in range(n)))


_stt_warm_at = 0.0


async def _warm_stt() -> None:
    """Measured: the first Whisper request of a process takes ~3.4 s even on an open connection, later ones
    ~0.5 s. One tiny transcription takes that hit before the shopkeeper speaks (repeated every 10 min)."""
    global _stt_warm_at
    if time.monotonic() - _stt_warm_at < 600:
        return
    _stt_warm_at = time.monotonic()
    from .audio import to_wav

    pcm = array.array("h", (int(300 * math.sin(i / 8)) for i in range(16000))).tobytes()
    try:
        await groq().audio.transcriptions.create(model=settings.call_stt_model, file=("w.wav", to_wav(pcm), "audio/wav"),
                                                 language="hi", response_format="verbose_json", timeout=10)
    except Exception as e:  # noqa: BLE001
        _stt_warm_at = 0.0
        log.debug("stt warm failed: %s", e)


async def warm() -> None:
    """Open (or refresh) connections to the STT/LLM providers. Cheap; safe to call often."""
    jobs = []
    if settings.groq_api_key:
        jobs += [_touch(settings.groq_base_url, settings.groq_api_key, 2), _warm_stt()]
    if settings.openrouter_api_key:
        jobs.append(_touch(settings.openrouter_base_url, settings.openrouter_api_key, 1))
    if jobs:
        await asyncio.gather(*jobs)
