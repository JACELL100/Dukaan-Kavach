"""Provider-agnostic LLM client (plan 7.8). One OpenAI-compatible client, ordered fallback:
LLM_PROVIDERS=groq,openrouter,hf,xai. Providers without a key are skipped. 15 s timeout, 2 tries per provider,
in-memory cache by prompt hash. Returns None when no provider is available -> callers use deterministic templates.
Also: Groq Whisper speech-to-text and optional Hugging Face Indic TTS.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from typing import Any

import httpx

from ..config import settings

log = logging.getLogger("llm")

PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1", "groq_api_key"),
    "openrouter": ("https://openrouter.ai/api/v1", "openrouter_api_key"),
    "hf": ("https://router.huggingface.co/v1", "hf_api_token"),
    "xai": ("https://api.x.ai/v1", "xai_api_key"),
}
_cache: dict[str, dict] = {}
_lock = threading.Lock()


class STTUnavailable(RuntimeError):
    pass


def configured() -> list[str]:
    return [p for p in order() if getattr(settings, PROVIDERS[p][1])]


def order() -> list[str]:
    o = [p.strip() for p in settings.llm_providers.split(",") if p.strip() in PROVIDERS]
    if settings.hf_api_token and "hf" not in o:  # HF is always the last optional fallback when a token exists
        o.append("hf")
    return o


def _models(provider: str, smart: bool) -> list[str]:
    if provider == "groq":
        m = (settings.llm_model_smart or settings.groq_model) if smart else (settings.llm_model_fast or settings.groq_model_fast)
    else:
        m = {"openrouter": settings.openrouter_model, "hf": settings.hf_model, "xai": settings.xai_model}[provider]
    return [x.strip() for x in m.split(",") if x.strip()]


def _client(provider: str):
    from openai import OpenAI
    base, key_attr = PROVIDERS[provider]
    headers = {"HTTP-Referer": "http://localhost:3000", "X-Title": "Dukaan Kavach"} if provider == "openrouter" else None
    return OpenAI(base_url=base, api_key=getattr(settings, key_attr), timeout=settings.llm_timeout_s, max_retries=0,
                  default_headers=headers)


def chat(messages: list[dict], *, json_mode: bool = False, smart: bool = True, temperature: float = 0.2,
         max_tokens: int = 600, use_cache: bool = True) -> dict | None:
    """-> {"text", "provider", "model"} or None if every provider failed / none configured."""
    key = hashlib.sha256(json.dumps([messages, json_mode, smart, temperature], sort_keys=True).encode()).hexdigest()
    if use_cache:
        with _lock:
            if key in _cache:
                return {**_cache[key], "cached": True}
    for provider in configured():
        for attempt, model in enumerate((_models(provider, smart) * 2)[:2]):
            try:
                kw: dict[str, Any] = {"model": model, "messages": messages, "temperature": temperature,
                                      "max_tokens": max_tokens}
                if json_mode and provider in ("groq", "openrouter", "xai"):
                    kw["response_format"] = {"type": "json_object"}
                if provider == "groq" and ("gpt-oss" in model or "qwen" in model):
                    # reasoning models: thinking tokens count against max_tokens and left `content` empty
                    kw["max_tokens"] = max(max_tokens, 1200) + 800
                    kw["extra_body"] = {"reasoning_effort": "low", "reasoning_format": "hidden"} if "gpt-oss" in model \
                        else {"reasoning_format": "hidden"}
                r = _client(provider).chat.completions.create(**kw)
                text = (r.choices[0].message.content or "").strip()
                if not text:
                    raise ValueError("empty completion")
                out = {"text": text, "provider": provider, "model": model}
                with _lock:
                    _cache[key] = out
                return out
            except Exception as e:  # noqa: BLE001
                log.warning("llm provider=%s attempt=%d failed: %s", provider, attempt + 1, str(e)[:200])
                time.sleep(0.4 * (attempt + 1))
    return None


def extract_json(text: str) -> dict:
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[t.find("{"):]
    s, e = t.find("{"), t.rfind("}")
    if s < 0 or e < 0:
        raise ValueError("no JSON object in LLM output")
    return json.loads(t[s:e + 1])


def transcribe(audio: bytes, filename: str, lang: str | None = None) -> dict:
    """Groq Whisper. Raises STTUnavailable with a clear message when GROQ_API_KEY is missing."""
    if not settings.groq_api_key:
        raise STTUnavailable("Speech-to-text needs GROQ_API_KEY (Groq Whisper). Set it in apps/api/.env.")
    from openai import OpenAI
    c = OpenAI(base_url=PROVIDERS["groq"][0], api_key=settings.groq_api_key, timeout=30, max_retries=1)
    kw: dict[str, Any] = {"model": settings.groq_stt_model, "file": (filename, audio),
                          "response_format": "verbose_json"}
    if lang in ("hi", "en", "mr"):
        kw["language"] = lang
    r = c.audio.transcriptions.create(**kw)
    d = r.model_dump() if hasattr(r, "model_dump") else dict(r)
    language = (d.get("language") or lang or "").lower()
    lang_map = {"hindi": "hi", "english": "en", "marathi": "mr"}
    return {"text": (d.get("text") or "").strip(), "lang": lang_map.get(language, language[:2] or "hi")}


TTS_MODELS = {"hi": "facebook/mms-tts-hin", "mr": "facebook/mms-tts-mar", "en": "facebook/mms-tts-eng"}


def tts(text: str, lang: str = "hi") -> tuple[bytes, str]:
    """Optional Hugging Face Inference (MMS-TTS, open Indic voices). Browser Web Speech remains the primary TTS."""
    if not settings.hf_api_token:
        raise STTUnavailable("Server TTS needs HF_API_TOKEN; the browser's Web Speech API is the default.")
    model = TTS_MODELS.get(lang, TTS_MODELS["hi"])
    r = httpx.post(f"https://router.huggingface.co/hf-inference/models/{model}",
                   headers={"Authorization": f"Bearer {settings.hf_api_token}"}, json={"inputs": text[:500]},
                   timeout=60)
    if r.status_code >= 300 or not r.headers.get("content-type", "").startswith("audio"):
        raise STTUnavailable(f"Hugging Face TTS unavailable ({r.status_code}): {r.text[:160]}")
    return r.content, r.headers["content-type"]
