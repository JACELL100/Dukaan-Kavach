"""Audio for phone calls: 16 kHz mono s16le in and out (OpenLine raw stream format).

- Endpointer: webrtcvad on 20 ms frames -> "speech started" (for barge-in) and complete utterances.
- transcribe(): Groq Whisper, with filters for Whisper's well-known hallucinations on noise/silence.
- synth(): edge-tts (MP3) -> miniaudio decode -> 16 kHz PCM, cached so known lines play instantly.
- split_sentences(): reply text -> sentences, so the first one can play while the rest synthesize.
"""

from __future__ import annotations

import array
import asyncio
import io
import logging
import math
import re
import time
import unicodedata
import wave
from collections import OrderedDict, deque
from dataclasses import dataclass

import edge_tts
import miniaudio
import webrtcvad

from ..config import settings

log = logging.getLogger("kavach.calling.audio")

SAMPLE_RATE = 16000
FRAME_MS = 20
FRAME_BYTES = SAMPLE_RATE * 2 * FRAME_MS // 1000  # 640
BYTES_PER_SECOND = SAMPLE_RATE * 2  # 32000


def normalize(pcm: bytes, target_peak: int = 22000, max_gain: float = 8.0) -> tuple[bytes, int, float]:
    """Boost quiet phone audio before STT (SIM-call capture is often far below full scale).
    Returns (pcm, original peak, gain applied)."""
    a = array.array("h", pcm[: len(pcm) // 2 * 2])
    if not a:
        return pcm, 0, 1.0
    peak = max(abs(min(a)), max(a))
    if peak < 200:
        return pcm, peak, 1.0  # silence: boosting would only amplify hiss
    g = min(max_gain, target_peak / peak)
    if g <= 1.05:
        return pcm, peak, 1.0
    out = array.array("h", (max(-32768, min(32767, int(x * g))) for x in a))
    return out.tobytes(), peak, g


def pcm_seconds(n_bytes: int) -> float:
    return n_bytes / BYTES_PER_SECOND


def rms(frame: bytes) -> float:
    a = array.array("h", frame[: len(frame) // 2 * 2])
    if not a:
        return 0.0
    return math.sqrt(sum(x * x for x in a) / len(a))


def to_wav(pcm: bytes, rate: int = SAMPLE_RATE, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


# ------------------------------------------------------------------ endpointing
@dataclass
class VadEvent:
    kind: str  # "speech_start" | "utterance" | "discard"
    pcm: bytes = b""
    speech_ms: int = 0


class Endpointer:
    """Turns a stream of 20 ms frames into utterances.

    speech_start: >= `start_ms` of speech within the last 300 ms (used for barge-in).
    utterance:    after speech_start, >= `min_speech_ms` speech in total, then >= `end_silence_ms` silence
                  (or `max_ms` reached). Includes ~300 ms of audio from before the start (pre-roll).
    """

    def __init__(self, *, aggressiveness: int = 2, start_ms: int = 240, min_speech_ms: int = 250,
                 end_silence_ms: int = 850, max_ms: int = 15000, energy_floor: float = 120.0, vad=None):
        if vad is None:
            vad = webrtcvad.Vad(aggressiveness)
        self.vad = vad
        self.start_frames = start_ms // FRAME_MS
        self.min_speech_frames = -(-min_speech_ms // FRAME_MS)  # ceil: "at least 250 ms" = 13 frames
        self.end_frames = -(-end_silence_ms // FRAME_MS)
        self.max_frames = max_ms // FRAME_MS
        self.energy_floor = energy_floor
        self.window: deque[bool] = deque(maxlen=15)
        self.preroll: deque[bytes] = deque(maxlen=15)
        self.reset()

    def reset(self) -> None:
        self.in_speech = False
        self.frames: list[bytes] = []
        self.speech_frames = 0
        self.trailing_silence = 0
        self.window.clear()
        self.preroll.clear()
        self._buf = b""

    def is_speech(self, frame: bytes) -> bool:
        if rms(frame) < self.energy_floor:
            return False
        try:
            return self.vad.is_speech(frame, SAMPLE_RATE)
        except Exception:  # noqa: BLE001 - malformed frame
            return False

    def feed(self, data: bytes) -> list[VadEvent]:
        """Accepts any number of bytes; processes complete 20 ms frames."""
        self._buf += data
        out: list[VadEvent] = []
        while len(self._buf) >= FRAME_BYTES:
            frame, self._buf = self._buf[:FRAME_BYTES], self._buf[FRAME_BYTES:]
            ev = self._frame(frame)
            if ev:
                out.append(ev)
        return out

    def _frame(self, frame: bytes) -> VadEvent | None:
        speech = self.is_speech(frame)
        if not self.in_speech:
            self.window.append(speech)
            self.preroll.append(frame)
            if sum(self.window) >= self.start_frames:
                self.in_speech = True
                self.frames = list(self.preroll)
                self.speech_frames = sum(self.window)
                self.trailing_silence = 0
                self.window.clear()
                self.preroll.clear()
                return VadEvent("speech_start", speech_ms=self.speech_frames * FRAME_MS)
            return None
        self.frames.append(frame)
        if speech:
            self.speech_frames += 1
            self.trailing_silence = 0
        else:
            self.trailing_silence += 1
        if self.trailing_silence >= self.end_frames or len(self.frames) >= self.max_frames:
            keep = len(self.frames) - max(0, self.trailing_silence - 10)  # keep 200 ms of the tail
            pcm = b"".join(self.frames[:keep])
            n = self.speech_frames
            self.in_speech = False
            self.frames, self.speech_frames, self.trailing_silence = [], 0, 0
            kind = "utterance" if n >= self.min_speech_frames else "discard"
            return VadEvent(kind, pcm=pcm, speech_ms=n * FRAME_MS)
        return None


# ------------------------------------------------------------------ text helpers
def n_letters(s: str) -> int:
    """Letters + digits + combining marks (Python's \\w excludes Devanagari vowel signs like ा, ँ)."""
    return sum(1 for c in s if c.isalnum() or unicodedata.category(c).startswith("M"))


_SENT_END = re.compile(r"(?<=[।.?!])\s+|(?<=[।?!])|\n+")


def split_sentences(text: str, max_len: int = 140, first_max: int = 60) -> list[str]:
    """Split a reply for sentence-by-sentence TTS. Very long sentences are split at a comma, and so is a
    long first sentence (a short first chunk synthesizes faster, so the caller hears the reply sooner)."""
    text = re.sub(r"\s+", " ", (text or "").strip())
    if not text:
        return []
    parts = [p.strip() for p in _SENT_END.split(text) if p and p.strip()]
    out: list[str] = []
    for p in parts:
        while len(p) > max_len:
            cut = p.rfind(", ", 0, max_len)
            if cut < 20:
                break
            out.append(p[: cut + 1].strip())
            p = p[cut + 1:].strip()
        if p:
            out.append(p)
    if out and len(out[0]) > first_max:
        m = re.search(r",\s", out[0][8:first_max])  # ", " only: never inside "₹1,633"
        cut = m.start() + 8 if m else -1
        if cut > 0 and len(out[0]) - cut > 15:
            out[0:1] = [out[0][: cut + 1].strip(), out[0][cut + 1:].strip()]
    # glue fragments that are only punctuation/very short onto the previous sentence
    merged: list[str] = []
    for p in out:
        if merged and n_letters(p) < 2:
            merged[-1] += " " + p
        else:
            merged.append(p)
    return merged


def is_latin(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    latin = sum(1 for c in letters if c.isascii())
    return latin / len(letters) > 0.6


_HALLUCINATIONS = {
    "thank you", "thanks for watching", "thank you for watching", "thank you so much for watching",
    "please subscribe", "subscribe", "like and subscribe", "bye", "you", "so", "okay", "hmm", "uh", "um",
    "धन्यवाद", "शुक्रिया", "सब्सक्राइब", "सब्सक्राइब करें", "चैनल को सब्सक्राइब करें", "थैंक यू", "धन्यवाद।",
    "ご視聴ありがとうございました", "продолжение следует", "music", "applause", "silence",
}
# Devanagari thank-yous are kept when there was clearly real speech; English "Thank you." (Whisper's most
# common hallucination on noise) is always dropped (it's in _HALLUCINATIONS)
_THANKS = {"धन्यवाद", "शुक्रिया", "थैंक यू", "थैंक्यू", "बहुत बहुत धन्यवाद"}
_CREDITS = re.compile(r"(subtitles?|captions?)\s+(by|from)|amara\.org|transcribed by|www\.|\.com|उपशीर्षक", re.I)


def _norm(text: str) -> str:
    return re.sub(r"[\s।.,!?…'\"\-]+", " ", text.lower()).strip()


def clean_transcript(text: str, speech_ms: int = 1000, no_speech_prob: float | None = None,
                     avg_logprob: float | None = None) -> str:
    """'' if the transcript is empty, noise, or a known Whisper hallucination."""
    t = (text or "").strip()
    n = _norm(t)
    if n_letters(n) < 2:
        return ""
    if _CREDITS.search(t):
        return ""
    if no_speech_prob is not None and no_speech_prob > 0.85:
        return ""
    # low decoder confidence = Whisper guessing words out of line noise (e.g. "अजया, झार्ण, भूट्पाइब")
    if avg_logprob is not None:
        if avg_logprob < -1.0:
            return ""
        if avg_logprob < -0.7 and (speech_ms < 1200 or (no_speech_prob or 0) > 0.4):
            return ""
    if n in _THANKS:
        # a real "dhanyavaad" is possible at the end of a call; on short noise bursts it's a hallucination
        return t if speech_ms >= 600 and (no_speech_prob is None or no_speech_prob < 0.5) else ""
    if n in _HALLUCINATIONS:
        return ""
    # the same short phrase repeated many times ("हाँ हाँ हाँ हाँ हाँ हाँ ...") is a decoding loop
    words = n.split()
    if len(words) >= 8 and len(set(words)) <= 2:
        return " ".join(words[:2])
    return t


# ------------------------------------------------------------------ STT
def stt_client():
    from .clients import groq

    return groq()


# vocabulary hint for Whisper: words a Kavach caller actually says (Whisper leans toward prompt words, so
# keep this to the call's own domain)
STT_PROMPT_HI = "पैसे, ईएमआई, किस्त, लोन, खाता, बारिश, गर्मी, दुकान कवच, पेटीएम, प्रीमियम, कवर।"


def _parse_stt(r, speech_ms: int) -> str:
    text = (getattr(r, "text", "") or "").strip()
    segs = getattr(r, "segments", None) or []
    probs = [s.get("no_speech_prob") if isinstance(s, dict) else getattr(s, "no_speech_prob", None) for s in segs]
    probs = [p for p in probs if p is not None]
    lps = [s.get("avg_logprob") if isinstance(s, dict) else getattr(s, "avg_logprob", None) for s in segs]
    lps = [x for x in lps if x is not None]
    if _norm(text) == _norm(STT_PROMPT_HI):  # Whisper echoing its prompt on noise
        return ""
    nsp, alp = (min(probs) if probs else None), (sum(lps) / len(lps) if lps else None)
    out = clean_transcript(text, speech_ms, nsp, alp)
    log.info("STT %r speech=%dms no_speech=%s logprob=%s -> %s", text[:60], speech_ms,
             None if nsp is None else round(nsp, 2), None if alp is None else round(alp, 2), "kept" if out else "dropped")
    return out


async def transcribe(pcm: bytes, lang: str = "hi", speech_ms: int = 1000, hedge_after: float = 1.5) -> str:
    """Whisper on Groq. Returns '' for silence/noise/hallucinations or when STT is unavailable.

    Hedged: if the first request hasn't answered after `hedge_after` s (Groq's tail latency is 3+ s at
    times), a second identical request starts and the first answer wins. One more retry on errors."""
    c = stt_client()
    if c is None:
        return ""
    pcm, peak, gain = normalize(pcm)
    if gain > 1.0:
        log.info("STT input peak %d, boosted x%.1f", peak, gain)
    wav = to_wav(pcm)
    kw = {"model": settings.call_stt_model, "language": lang if lang in ("hi", "en") else "hi",
          "response_format": "verbose_json", "temperature": 0}
    if lang != "en":
        kw["prompt"] = STT_PROMPT_HI

    async def req():
        return await c.audio.transcriptions.create(file=("speech.wav", wav, "audio/wav"), timeout=6.0, **kw)

    for attempt in range(2):
        tasks = [asyncio.ensure_future(req())]
        try:
            done, _ = await asyncio.wait(tasks, timeout=hedge_after)
            if not done:
                tasks.append(asyncio.ensure_future(req()))
            while tasks:
                done, _ = await asyncio.wait(tasks, timeout=7.0, return_when=asyncio.FIRST_COMPLETED)
                if not done:
                    break
                for t in done:
                    tasks.remove(t)
                    if t.exception() is None:
                        return _parse_stt(t.result(), speech_ms)
                    log.warning("STT request failed: %s", t.exception())
        finally:
            for t in tasks:
                t.cancel()
        log.warning("STT attempt %d gave no result", attempt + 1)
    return ""


# ------------------------------------------------------------------ TTS
def voice_for(text: str, lang: str = "hi") -> str:
    """English voice for (mostly) Latin-script text, the Hindi voice otherwise (it reads English loanwords fine)."""
    return settings.call_tts_voice_en if is_latin(text) else settings.call_tts_voice


def _decode_raw(mp3: bytes) -> array.array:
    snd = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=SAMPLE_RATE)
    return snd.samples


def decode_mp3(mp3: bytes) -> bytes:
    return trim_silence(_decode_raw(mp3).tobytes())


def trim_silence(pcm: bytes, threshold: int = 200, keep_ms: int = 40) -> bytes:
    """Drop leading/trailing digital silence (edge-tts pads ~100-300 ms) to cut latency and gaps."""
    a = array.array("h", pcm[: len(pcm) // 2 * 2])
    n = len(a)
    start = 0
    while start < n and abs(a[start]) < threshold:
        start += 1
    end = n
    while end > start and abs(a[end - 1]) < threshold:
        end -= 1
    keep = SAMPLE_RATE * keep_ms // 1000
    start, end = max(0, start - keep), min(n, end + keep)
    return a[start:end].tobytes()


async def _edge_tts(text: str, voice: str) -> bytes:
    com = edge_tts.Communicate(text, voice, rate="+8%")
    mp3 = bytearray()
    async for chunk in com.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            mp3 += chunk["data"]
    if not mp3:
        raise RuntimeError("edge-tts returned no audio")
    return bytes(mp3)


# edge-tts slows down a lot with many parallel requests: 3 slots for live speech, 2 for background prefetch
_tts_slots: dict[bool, asyncio.Semaphore] = {}


async def _synth_uncached(text: str, voice: str, background: bool = False) -> bytes:
    if background not in _tts_slots:
        _tts_slots[background] = asyncio.Semaphore(2 if background else 3)
    last: Exception | None = None
    async with _tts_slots[background]:
        for attempt in range(2):  # retry once, then give up (speak nothing) and log
            t0 = time.perf_counter()
            try:
                mp3 = await asyncio.wait_for(_edge_tts(text, voice), timeout=5.0 if attempt == 0 else 7.0)
                pcm = decode_mp3(mp3)
                log.debug("tts %.0f ms for %r", (time.perf_counter() - t0) * 1000, text[:40])
                return pcm
            except Exception as e:  # noqa: BLE001
                last = e
                log.warning("TTS attempt %d failed for %r: %s", attempt + 1, text[:40], repr(e))
    raise RuntimeError(f"TTS failed: {last!r}")


_tts_cache: OrderedDict[tuple[str, str], asyncio.Task] = OrderedDict()
_TTS_CACHE_MAX = 64


def prefetch(text: str, voice: str | None = None, lang: str = "hi", background: bool = False) -> asyncio.Task:
    """Start synthesizing now (e.g. the opening line while the phone rings); synth() then returns at once."""
    voice = voice or voice_for(text, lang)
    key = (voice, text)
    task = _tts_cache.get(key)
    if task is not None and not (task.done() and (task.cancelled() or task.exception())):
        _tts_cache.move_to_end(key)
        return task
    task = asyncio.get_running_loop().create_task(_synth_uncached(text, voice, background))
    _tts_cache[key] = task
    while len(_tts_cache) > _TTS_CACHE_MAX:
        _tts_cache.popitem(last=False)
    return task


def cached(text: str, lang: str = "hi") -> bool:
    """True if `text` is already synthesized or being synthesized (synth() will be quick)."""
    task = _tts_cache.get((voice_for(text, lang), text))
    return task is not None and not (task.done() and (task.cancelled() or task.exception()))


def prefetch_text(text: str, lang: str = "hi", background: bool = False) -> None:
    """Prefetch a whole reply the way it will be spoken: sentence by sentence (the cache key is the sentence)."""
    for s in split_sentences(text):
        prefetch(s, lang=lang, background=background)


async def synth(text: str, lang: str = "hi") -> bytes:
    """16 kHz PCM for `text`, or b'' if TTS failed twice (logged)."""
    text = text.strip()
    if not text:
        return b""
    task = prefetch(text, lang=lang)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        raise
    except Exception as e:  # noqa: BLE001
        log.error("speaking nothing: %s", e)
        return b""
