from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..deps import ApiError, User, current_user, require_merchant
from ..ratelimit import limiter
from ..services import assistant, llm

router = APIRouter()
MAX_AUDIO = 10 * 1024 * 1024


class ChatBody(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    lang: str | None = None


@router.post("/v1/assistant/chat")
@limiter.limit("20/minute")
def chat(request: Request, body: ChatBody, user: User = Depends(current_user)):
    require_merchant(user)
    return assistant.answer(body.message, body.lang, user.merchant_id, user.id)


@router.post("/v1/assistant/voice")
@limiter.limit("20/minute")
async def voice(request: Request, audio: UploadFile = File(...), lang: str | None = Form(None),
                user: User = Depends(current_user)):
    require_merchant(user)
    data = await audio.read()
    if not data:
        raise ApiError(422, "validation_error", "audio is empty")
    if len(data) > MAX_AUDIO:
        raise ApiError(413, "validation_error", "audio larger than 10 MB")
    try:
        tr = llm.transcribe(data, audio.filename or "audio.webm", lang)
    except llm.STTUnavailable as e:
        raise ApiError(503, "upstream_unavailable", str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise ApiError(502, "upstream_unavailable", f"Speech-to-text failed: {str(e)[:160]}") from e
    if not tr["text"]:
        raise ApiError(422, "validation_error", "Could not hear any speech in the audio")
    ans = assistant.answer(tr["text"], lang or tr["lang"], user.merchant_id, user.id)
    return {"transcript": tr["text"], **ans}


class TTSBody(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    lang: str = "hi"


@router.post("/v1/assistant/tts")
@limiter.limit("20/minute")
def tts(request: Request, body: TTSBody, user: User = Depends(current_user)):
    """Optional server-side Indic TTS via Hugging Face (MMS-TTS). Browser Web Speech is the primary path."""
    try:
        audio, ctype = llm.tts(body.text, body.lang)
    except llm.STTUnavailable as e:
        raise ApiError(503, "upstream_unavailable", str(e)) from e
    return Response(content=audio, media_type=ctype)
