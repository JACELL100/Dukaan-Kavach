"""Server-side speech (Microsoft Edge neural voices via edge-tts), cached on disk.

Browsers often have no Hindi voice, so the Soundbox and assistant fetch an MP3 from here instead.
"""
from __future__ import annotations

import asyncio
import hashlib
import tempfile
from pathlib import Path

CACHE = Path(tempfile.gettempdir()) / "dk_tts"
VOICES = {"hi": "hi-IN-SwaraNeural", "mr": "mr-IN-AarohiNeural", "en": "en-IN-NeerjaNeural"}


def synth(text: str, lang: str = "hi") -> Path:
    import edge_tts

    voice = VOICES.get(lang[:2], VOICES["hi"])
    text = text.strip()[:600]
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / (hashlib.sha256(f"{voice}|{text}".encode()).hexdigest()[:32] + ".mp3")
    if not p.exists() or p.stat().st_size < 500:
        tmp = p.with_suffix(".part")
        asyncio.run(edge_tts.Communicate(text, voice, rate="-4%").save(str(tmp)))
        tmp.replace(p)
    return p
