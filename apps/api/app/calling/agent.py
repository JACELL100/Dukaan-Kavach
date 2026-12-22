"""The phone agent: a WebSocket server the OpenLine gateway connects to when a call is answered.

Raw stream format (calling/openline docs, reference/stream-protocol.md):
  gateway -> us : {"type":"start", "callId", "remoteNumber", ..., "mohallaCallId"}, then binary 16 kHz s16le
                  frames (640 B = 20 ms) of the shopkeeper's voice; {"type":"stop"} when they hang up.
  us -> gateway : binary PCM (same format, any length, played in order); {"type":"clear"} drops unplayed
                  audio (barge-in). Closing our socket hangs up the call.

Per call: opening line at once (pre-synthesized while the phone rang) -> VAD endpointing -> Whisper ->
Brain (LLM with tools, or rules) -> edge-tts sentence by sentence. Every utterance is saved as a CallTurn
immediately (the UI polls for a live transcript); the outcome is saved when it's decided and at the end.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from pathlib import Path

from ..config import settings
from .store import FINAL, utcnow
from . import audio, clients, store
from .brain import ARE_YOU_THERE, NO_RESPONSE_BYE, REASK, TIME_UP_BYE, Brain, likely_lines, summarize

RECORDINGS = Path(__file__).resolve().parents[4] / "calling" / "recordings"
log = logging.getLogger("kavach.calling.agent")

GREETINGS = {"हेलो", "हैलो", "हलो", "हेल्लो", "hello", "hallo", "हां जी", "हाँ जी", "जी", "जी हां", "जी हाँ", "हां",
             "हाँ", "नमस्ते", "namaste", "हां बोलिए", "हाँ बोलिए", "बोलिए", "जी बोलिए", "haan ji", "ji", "हेलो हेलो"}

SILENCE_PROMPT_S = 10.0  # no caller speech this long after the agent finished -> "are you there?"
SILENCE_HANGUP_S = 8.0  # then this much more -> goodbye and hang up
START_TIMEOUT_S = 20.0  # socket open but no start message (call audio never connected)


def _greeting_only(text: str) -> bool:
    t = " ".join(audio._norm(text).split())
    return t in GREETINGS


class CallSession:
    def __init__(self, ws, *, brain_factory=Brain, stt=None, now=time.monotonic):
        self.ws = ws
        self.brain_factory = brain_factory
        self.stt = stt or audio.transcribe
        self.now = now
        self.call_id: uuid.UUID | None = None
        self.brain: Brain | None = None
        self.lang = "hi"
        self.vad = audio.Endpointer()
        self.out_q: asyncio.Queue = asyncio.Queue()
        self.db_q: asyncio.Queue = asyncio.Queue()
        self.utt_q: asyncio.Queue = asyncio.Queue()
        self.speaking_until = 0.0
        self.protect_until = 0.0  # no barge-in before this (the opening's first sentence)
        self.opening_playing = True
        self.last_activity = self.now()
        self.started_at = self.now()
        self.speak_task: asyncio.Task | None = None
        self.tasks: list[asyncio.Task] = []
        self.thinking = False
        self.stt_inflight = 0
        self.ending = False
        self.closed = False
        self.caller_turns = 0
        self.prompted = False
        self.turn_marks: dict = {}

    # ---------------------------------------------------------------- output
    def speaking(self) -> bool:
        return self.now() < self.speaking_until

    def _enqueue_pcm(self, pcm: bytes) -> None:
        t = self.now()
        self.speaking_until = max(self.speaking_until, t) + audio.pcm_seconds(len(pcm))
        if self.turn_marks.get("first_audio") is None and self.turn_marks.get("endpoint"):
            self.turn_marks["first_audio"] = t
            m = self.turn_marks
            log.info("turn latency: endpoint->audio %d ms (stt %d ms, brain %d ms via %s, tts %d ms)",
                     (t - m["endpoint"]) * 1000, m.get("stt_ms", 0), m.get("brain_ms", 0), m.get("provider", "?"),
                     (t - m.get("brain_done", t)) * 1000)
        self.out_q.put_nowait(pcm)

    async def _sender(self) -> None:
        while True:
            item = await self.out_q.get()
            try:
                await self.ws.send(item)
            except Exception:  # noqa: BLE001 - socket gone: the receive loop ends the session
                return

    def barge_in(self) -> None:
        while not self.out_q.empty():
            self.out_q.get_nowait()
        self.out_q.put_nowait(json.dumps({"type": "clear"}))
        self.speaking_until = self.now()
        if self.speak_task and not self.speak_task.done():
            self.speak_task.cancel()
        self.opening_playing = False
        log.info("barge-in: cleared agent audio")

    async def _say(self, text: str, persist: bool = True, opening: bool = False) -> None:
        sentences = audio.split_sentences(text)
        if not sentences:
            return
        for s in sentences:  # start all syntheses now; play each as soon as it (and the ones before) are ready
            audio.prefetch(s, lang=self.lang)
        if persist:
            self.save_turn("agent", text)
        protect = opening  # no barge-in during the opening's first full sentence (hello + "I'm an AI assistant")
        for s in sentences:
            pcm = await audio.synth(s, lang=self.lang)
            if not pcm:
                continue
            if protect:
                self.protect_until = max(self.now(), self.speaking_until) + audio.pcm_seconds(len(pcm))
                protect = not s.rstrip().endswith(("।", ".", "?", "!"))
            self._enqueue_pcm(pcm)

    def say(self, text: str, persist: bool = True, opening: bool = False) -> asyncio.Task:
        self.speak_task = asyncio.create_task(self._say(text, persist, opening))
        return self.speak_task

    # ---------------------------------------------------------------- persistence (ordered, off the audio path)
    def save_turn(self, role: str, text: str) -> None:
        if self.call_id:
            cid = self.call_id
            self.db_q.put_nowait(lambda: store.add_turn(cid, role, text))

    def db(self, fn) -> None:
        self.db_q.put_nowait(fn)

    async def _db_writer(self) -> None:
        while True:
            fn = await self.db_q.get()
            if fn is None:
                return
            try:
                await fn()
            except Exception as e:  # noqa: BLE001 - never let a DB blip end the call
                log.warning("db write failed: %s", e)

    async def _on_outcome(self, choice: str, note: str | None) -> None:
        cid, call = self.call_id, self.brain.call
        self.db(lambda: store.merge_outcome(cid, choice=choice, note=note, actions=[f"Recorded choice: {choice}"]))

    async def _on_action(self, text: str) -> None:
        cid = self.call_id
        self.db(lambda: store.merge_outcome(cid, actions=[text]))

    # ---------------------------------------------------------------- session
    async def run(self) -> None:
        self.tasks.append(asyncio.create_task(self._sender()))
        writer = asyncio.create_task(self._db_writer())
        try:
            start = await self._wait_start()
            if start is None:
                return
            if not await self._begin(start):
                return
            self.tasks += [asyncio.create_task(self._brain_loop()), asyncio.create_task(self._silence_watch())]
            async for msg in self.ws:
                if isinstance(msg, (bytes, bytearray)):
                    self._on_audio(bytes(msg))
                    continue
                try:
                    data = json.loads(msg)
                except ValueError:
                    continue
                if data.get("type") == "stop":
                    log.info("call %s: other side hung up", self.call_id)
                    break
        except Exception as e:  # noqa: BLE001
            if not self.closed:
                log.info("call %s: socket ended (%s)", self.call_id, type(e).__name__)
        finally:
            await self._finish(writer)

    async def _wait_start(self) -> dict | None:
        try:
            while True:
                msg = await asyncio.wait_for(self.ws.recv(), timeout=START_TIMEOUT_S)
                if isinstance(msg, str):
                    data = json.loads(msg)
                    if data.get("type") == "start":
                        return data
        except asyncio.TimeoutError:
            log.warning("gateway connected but no start message in %.0f s (call audio not ready?)", START_TIMEOUT_S)
        except Exception as e:  # noqa: BLE001
            log.warning("socket closed before start: %s", e)
        await self._close()
        return None

    async def _begin(self, start: dict) -> bool:
        try:
            self.call_id = uuid.UUID(str(start.get("kavachCallId") or start.get("mohallaCallId")))
        except ValueError:
            log.error("start message without a valid mohallaCallId: %s", {k: start.get(k) for k in ("callId",)})
            await self._close()
            return False
        call, merchant = await store.load_call(self.call_id)
        if call is None or call.status in FINAL:
            log.warning("call %s is %s: hanging up", self.call_id, call.status if call else "unknown")
            await self._close()
            return False
        if not await self._admit(start, call):
            await self._close()
            return False
        self.lang = call.lang if call.lang in ("hi", "en") else "hi"
        self.brain = self.brain_factory(call, merchant, on_outcome=self._on_outcome, on_action=self._on_action)
        log.info("call %s answered (%s, %s, gateway %s)", self.call_id, call.purpose, self.lang, start.get("callId"))
        self.started_at = self.now()
        self.say(self.brain.opening, opening=True)  # no LLM wait: usually pre-synthesized while it rang
        cid = self.call_id
        self.db(lambda: store.update_call(cid, only_if_status=("queued", "dialing", "ringing"), status="in_call",
                                          answered_at=utcnow()))
        self.tasks.append(asyncio.create_task(self._prefetch_lines(call.purpose)))
        self.tasks.append(asyncio.create_task(self._keep_warm()))
        return True

    async def _admit(self, start: dict, call) -> bool:
        """Phone path: the gateway (on this laptop) is trusted, but never for an in-app call's id."""
        if call.channel == "web":
            log.warning("call %s is an in-app call: refusing it on the phone path", self.call_id)
            return False
        return True

    def _final_writes(self) -> None:
        """Extra DB writes queued at the end of the session (the phone worker finalises phone calls itself)."""

    async def _prefetch_lines(self, purpose: str) -> None:
        """Synthesize canned lines (goodbyes, 'are you there?') once the opening is ready, not before it."""
        if self.speak_task:
            await asyncio.wait([self.speak_task])
        lines = likely_lines(purpose, self.lang)
        for line in (REASK.get(purpose), ARE_YOU_THERE, NO_RESPONSE_BYE):
            if line:
                lines.append(line[1] if self.lang == "en" else line[0])
        for line in lines:
            audio.prefetch_text(line, lang=self.lang, background=True)

    async def _keep_warm(self) -> None:
        """Keep the Groq/OpenRouter connections open during the call (a cold one adds seconds to a turn)."""
        while not self.ending:
            if not self.thinking and self.stt_inflight == 0:
                await clients.warm()
            await asyncio.sleep(20)

    # ---------------------------------------------------------------- input
    def _on_audio(self, data: bytes) -> None:
        for ev in self.vad.feed(data):
            t = self.now()
            if ev.kind == "speech_start":
                self.last_activity = t
                if self.speaking() and t >= self.protect_until and not self.ending:
                    self.barge_in()
            elif ev.kind == "utterance":
                self.last_activity = t
                self.stt_inflight += 1
                fut = asyncio.create_task(self._transcribe(ev.pcm, ev.speech_ms, t))
                self.utt_q.put_nowait(fut)

    def _save_utterance(self, pcm: bytes, speech_ms: int) -> None:
        """Keep the caller's audio so a bad transcript can be checked against what was actually said."""
        if not settings.call_save_audio or not self.call_id:
            return
        try:
            self.utt_n = getattr(self, "utt_n", 0) + 1
            d = RECORDINGS / str(self.call_id)
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{self.utt_n:02d}_{speech_ms}ms.wav").write_bytes(audio.to_wav(pcm))
            import array
            a = array.array("h", pcm[: len(pcm) // 2 * 2])
            peak = max((abs(x) for x in a), default=0)
            log.info("utterance %d: %d ms speech, peak %d, rms %.0f", self.utt_n, speech_ms, peak, audio.rms(pcm))
        except Exception as e:  # noqa: BLE001
            log.info("could not save utterance audio: %s", e)

    async def _transcribe(self, pcm: bytes, speech_ms: int, endpoint_t: float) -> tuple[str, float, int]:
        t0 = time.perf_counter()
        self._save_utterance(pcm, speech_ms)
        try:
            text = await self.stt(pcm, self.lang, speech_ms)
        except Exception as e:  # noqa: BLE001
            log.warning("STT error: %s", e)
            text = ""
        finally:
            self.stt_inflight -= 1
        ms = int((time.perf_counter() - t0) * 1000)
        log.info("caller (%d ms speech, stt %d ms): %r", speech_ms, ms, text)
        if text and self.ending:
            # after the goodbye the line closes; what Whisper hears now is hang-up noise ("प्यार।")
            log.info("ignoring speech after the goodbye: %r", text)
            text = ""
        if text:
            self.caller_turns += 1
            self.prompted = False
            self.save_turn("caller", text)
        return text, endpoint_t, ms

    async def _collect(self, first: asyncio.Task) -> tuple[list[str], float, int]:
        """Await the next transcript and any others already queued (the caller paused mid-sentence)."""
        texts, endpoint_t, stt_ms = [], 0.0, 0
        futs = [first]
        while not self.utt_q.empty():
            futs.append(self.utt_q.get_nowait())
        for f in futs:
            text, endpoint_t, stt_ms = await f
            if text:
                texts.append(text)
        return texts, endpoint_t, stt_ms

    async def _brain_loop(self) -> None:
        while not self.ending:
            fut = await self.utt_q.get()
            texts, endpoint_t, stt_ms = await self._collect(fut)
            if not texts:
                continue
            user_text = " ".join(texts)
            opening_busy = self.speaking() or (self.speak_task is not None and not self.speak_task.done())
            if self.opening_playing and opening_busy and _greeting_only(user_text):
                log.info("ignoring greeting during the opening: %r", user_text)
                continue
            self.thinking = True
            try:
                self.turn_marks = {"endpoint": endpoint_t, "stt_ms": stt_ms}
                reply = await self.brain.respond(user_text)
                # the caller kept talking while we thought: answer everything they said, once
                for _ in range(2):
                    waited = 0.0
                    while self.vad.in_speech and waited < 4.0:
                        await asyncio.sleep(0.05)
                        waited += 0.05
                    if reply.end or self.utt_q.empty():
                        break
                    more, endpoint_t, _ms = await self._collect(self.utt_q.get_nowait())
                    if not more:
                        break
                    user_text = " ".join([user_text, *more])
                    self.turn_marks = {"endpoint": endpoint_t, "stt_ms": _ms}
                    reply = await self.brain.respond(user_text)
                self.brain.commit(user_text, reply)
                self.turn_marks.update(brain_ms=reply.ms, provider=reply.provider, brain_done=self.now())
                log.info("agent (%s, %d ms%s): %r", reply.provider, reply.ms, ", END" if reply.end else "", reply.text)
            finally:
                self.thinking = False
            if self.speak_task and not self.speak_task.done():
                await asyncio.wait([self.speak_task])  # (only the opening can still be synthesizing here)
            self.opening_playing = False
            if reply.end:
                await self.end_with(reply.text)
                return
            self.say(reply.text)

    async def _silence_watch(self) -> None:
        while not self.ending:
            await asyncio.sleep(0.25)
            t = self.now()
            if t - self.started_at > max(30, settings.call_max_seconds - 15):
                await self.end_with(TIME_UP_BYE[1] if self.lang == "en" else TIME_UP_BYE[0])
                return
            busy = (self.thinking or self.stt_inflight > 0 or not self.utt_q.empty() or self.vad.in_speech
                    or self.speaking() or (self.speak_task is not None and not self.speak_task.done()))
            if busy:
                continue
            quiet = t - max(self.last_activity, self.speaking_until)
            if not self.prompted and quiet > SILENCE_PROMPT_S:
                self.prompted = True
                log.info("silence: asking if they're on the line")
                self.say(ARE_YOU_THERE[1] if self.lang == "en" else ARE_YOU_THERE[0])
            elif self.prompted and quiet > SILENCE_HANGUP_S:
                log.info("silence: hanging up")
                await self.end_with(NO_RESPONSE_BYE[1] if self.lang == "en" else NO_RESPONSE_BYE[0])
                return

    # ---------------------------------------------------------------- ending
    async def end_with(self, text: str) -> None:
        """Say goodbye, let it finish playing, then close the socket (the gateway hangs up)."""
        if self.ending:
            return
        self.ending = True
        try:
            await self._say(text)
        except Exception as e:  # noqa: BLE001
            log.warning("goodbye failed: %s", e)
        wait = max(0.0, self.speaking_until - self.now()) + 0.5
        await asyncio.sleep(wait)
        await self._close()

    async def _close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            await self.ws.close()
        except Exception:  # noqa: BLE001
            pass

    async def _finish(self, writer: asyncio.Task) -> None:
        self.ending = True
        current = asyncio.current_task()
        for t in [*self.tasks, self.speak_task]:
            if t and t is not current and not t.done():
                t.cancel()
        await self._close()
        if self.brain and self.call_id:
            b, cid = self.brain, self.call_id
            outcome = {"choice": b.choice, "note": b.note}
            summary = summarize(b.call, b.owner, outcome, self.caller_turns)
            self.db(lambda: store.merge_outcome(cid, choice=b.choice, note=b.note, summary=summary,
                                                actions=list(b.action_log)))
            log.info("call %s finished: %s", cid, summary)
        self._final_writes()
        self.db_q.put_nowait(None)
        try:
            await asyncio.wait_for(writer, timeout=15)
        except Exception as e:  # noqa: BLE001
            log.warning("could not flush call %s to the DB: %s", self.call_id, e)


# ------------------------------------------------------------------ server
async def handler(ws) -> None:
    path = (getattr(getattr(ws, "request", None), "path", "") or "").split("?")[0].rstrip("/")
    if path != "/agent":
        await ws.close(1008, "unknown path")
        return
    await CallSession(ws).run()


async def serve(host: str | None = None, port: int | None = None):
    """Start the agent server (returns the websockets Server; `async with` or .close() it)."""
    from websockets.asyncio.server import serve as ws_serve

    host = host or settings.call_agent_host
    port = settings.call_agent_port if port is None else port  # 0 = any free port (tests)
    clients.prepare()
    server = await ws_serve(handler, host, port, compression=None, max_size=2 ** 22, ping_interval=20,
                            ping_timeout=30)
    log.info("agent listening on ws://%s:%d/agent (phone)", host, port)
    return server
