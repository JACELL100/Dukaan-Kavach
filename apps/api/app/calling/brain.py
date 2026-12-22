"""What the Dukaan Kavach calling agent says.

The agent is a HELPER around the product, never part of getting paid: payouts happen automatically, with no
claim. It calls to reassure and inform (storm warning, payout follow-up) and to sort out premiums (a failed
deduction, renewal). Rules enforced here and in the prompt:
  * first sentence says it is an AI assistant;
  * never asks for OTP, PIN, card or bank details, never asks for money on the call;
  * cannot change, start or speed up a payout; explains it using the stored calculation instead;
  * "talk to a person" -> recorded as `callback` for the ops team.
respond(text) -> Reply. Groq -> OpenRouter models within a turn budget, then a keyword fallback (no network).
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from ..config import settings
from . import clients

log = logging.getLogger("kavach.calling.brain")
TURN_BUDGET = 6.0

ARE_YOU_THERE = ("क्या आप लाइन पर हैं?", "Are you still on the line?")
NO_RESPONSE_BYE = ("लगता है आवाज़ नहीं आ रही, जानकारी ऐप में भी है। धन्यवाद!", "I can't hear you, the details are in the app too. Thank you!")
TIME_UP_BYE = ("हमारा समय पूरा हुआ, बाकी जानकारी ऐप में है। धन्यवाद!", "We're out of time, the rest is in the app. Thank you!")
REASK = {
    "premium": ("क्या मैं अगले सेटलमेंट से प्रीमियम कटने दूँ, या आप कवर कुछ दिन रोकना चाहेंगे?",
                "Shall I let the premium be deducted from the next settlement, or would you like to pause the cover for a few days?"),
    "renewal": ("क्या आप अपना कवर अगले साल के लिए जारी रखना चाहेंगे?", "Would you like to continue your cover for next year?"),
}
CHOICES = {
    "warning": ["ok", "question", "callback"],
    "payout": ["ok", "question", "callback"],
    "premium": ["retry", "pause", "callback"],
    "renewal": ["renew", "later", "decline", "callback"],
    "assist": ["ok", "question", "callback"],
    "test": ["ok"],
}
BYE_WORDS = ["बाय", "रखता हूं", "रखता हूँ", "बस", "ठीक है धन्यवाद", "धन्यवाद", "शुक्रिया", "bye", "thank you", "thanks"]
CALLBACK_WORDS = ["किसी से बात", "इंसान", "आदमी से", "बात करवा", "कॉल करो", "person", "human", "agent"]
YES_WORDS = ["हां", "हाँ", "जी हां", "ठीक है", "बिल्कुल", "कर दो", "काट लो", "yes", "ok", "okay", "haan"]
NO_WORDS = ["नहीं", "नही", "मत", "रोक", "no", "stop", "pause"]
WHY_WORDS = ["क्यों", "कम", "कैसे", "why", "how", "only"]


def _t(lang: str, hi: str, en: str) -> str:
    return en if lang == "en" else hi


def _has(t: str, words: list[str]) -> bool:
    t = f" {t.lower()} "
    return any(w.lower() in t for w in words)


def rs(paise) -> str:
    try:
        return f"₹{int(paise or 0) // 100:,}"
    except (TypeError, ValueError):
        return "₹0"


def spoken_owner(m, lang: str) -> str | None:
    name = (getattr(m, "owner_name", None) or "") if m else ""
    return name.split(" ")[0] or None


def opening_for(call, m) -> str:
    """First thing said when the call is answered: who we are (an AI), why we call, in one breath."""
    lang = call.lang if call.lang in ("hi", "en") else "hi"
    c = call.context or {}
    hello = _t(lang, "नमस्ते, मैं डुकान कवच की AI सहायक बोल रही हूँ।", "Hello, I'm the Dukaan Kavach AI assistant.")
    p = call.purpose
    if p == "warning":
        body = _t(lang, f"कल {c.get('ward_name', 'आपके इलाके')} में बहुत तेज़ {'गर्मी' if c.get('peril') == 'heat' else 'बारिश'} का अनुमान है। "
                        "आपका कवर चालू है। अगर दुकान बंद रही तो पैसा अपने आप आएगा, आपको कुछ करना नहीं है।",
                  f"Very heavy {'heat' if c.get('peril') == 'heat' else 'rain'} is forecast in {c.get('ward_name', 'your area')} tomorrow. "
                  "Your cover is active. If the shop has to stay shut, the money comes automatically; you don't need to do anything.")
    elif p == "payout":
        emi = int(c.get("emi_paise") or 0)
        split = _t(lang, f" उनमें से {rs(emi)} आपकी ईएमआई में गए और {rs(c.get('net_paise'))} आपके खाते में।",
                   f" {rs(emi)} went to your EMI and {rs(c.get('net_paise'))} to your account.") if emi else ""
        body = _t(lang, f"{(c.get('date_spoken') + ' की') if c.get('date_spoken') else 'हाल की'} {'गर्मी' if c.get('peril') == 'heat' else 'बारिश'} के लिए {rs(c.get('amount_paise'))} आए।{split}",
                  f"{rs(c.get('amount_paise'))} came for the {c.get('peril', 'rain')} on {c.get('date', 'that day')}.{split}")
        body += _t(lang, " कोई सवाल हो तो पूछिए।", " Any questions?")
    elif p == "premium":
        body = _t(lang, f"पिछले {c.get('failed_days', 'कुछ')} दिन बिक्री कम रहने से {rs(c.get('premium_paise'))} का रोज़ का प्रीमियम सेटलमेंट से नहीं कट पाया। "
                        "मैं आपसे कोई पेमेंट नहीं माँगूँगी। " + REASK["premium"][0],
                  f"Your daily premium of {rs(c.get('premium_paise'))} couldn't be deducted for {c.get('failed_days', 'a few')} days because sales were low. "
                  "I won't ask you for any payment on this call. " + REASK["premium"][1])
    elif p == "renewal":
        body = _t(lang, f"आपका कवर {c.get('end_date', 'जल्द')} को पूरा हो रहा है। " + REASK["renewal"][0],
                  f"Your cover ends on {c.get('end_date', 'soon')}. " + REASK["renewal"][1])
    elif p == "test":
        body = _t(lang, "यह एक टेस्ट कॉल है। सब ठीक काम कर रहा है।", "This is a test call. Everything is working.")
    else:
        body = _t(lang, "मैं आपके कवर, भुगतान या ईएमआई के बारे में मदद कर सकती हूँ।", "I can help with your cover, payouts or EMI.")
    return f"{hello} {body}"


@dataclass
class Reply:
    text: str
    end: bool = False
    provider: str = "rules"
    ms: int = 0


@dataclass
class Provider:
    name: str
    base_url: str
    api_key: str
    model: str


def default_providers() -> list[Provider]:
    out = []
    if settings.groq_api_key:
        out.append(Provider("groq", settings.groq_base_url, settings.groq_api_key, settings.groq_model_agent))
    if settings.openrouter_api_key:
        for m in [x.strip() for x in settings.openrouter_models.split(",") if x.strip()]:
            out.append(Provider("openrouter", settings.openrouter_base_url, settings.openrouter_api_key, m))
    return out


class Brain:
    def __init__(self, call, merchant, *, providers: list[Provider] | None = None, budget: float = TURN_BUDGET,
                 on_outcome: Callable[[str, str | None], Awaitable[None]] | None = None,
                 on_action: Callable[[str], Awaitable[None]] | None = None):
        self.call, self.merchant = call, merchant
        self.lang = call.lang if call.lang in ("hi", "en") else "hi"
        self.owner = spoken_owner(merchant, self.lang)
        self.merchant_id = getattr(merchant, "id", None)
        self.providers = default_providers() if providers is None else providers
        self.budget = budget
        self.on_outcome, self.on_action = on_outcome, on_action
        self.opening = opening_for(call, merchant)
        self.history: list[dict] = [{"role": "assistant", "content": self.opening}]
        self.choice: str | None = None
        self.note: str | None = None
        self.action_log: list[str] = []
        self.prefetched: dict = {}
        self.reasks = 0  # consecutive "please repeat" replies; capped at 1 so the call never loops on noise

    # ---------------------------------------------------------------- prompt
    def system_prompt(self) -> str:
        c = self.call.context or {}
        facts = json.dumps({k: v for k, v in c.items() if v is not None}, ensure_ascii=False, default=str)[:2500]
        lang = "Hindi (Devanagari script, simple everyday words)" if self.lang == "hi" else "simple Indian English"
        return (
            "You are the Dukaan Kavach AI phone assistant talking to a small shopkeeper in India. Dukaan Kavach is "
            "income-loss cover: when official rain/heat thresholds are crossed in the ward, it pays automatically the "
            "same day and pays the loan EMI first. Nobody files a claim.\n"
            f"Call purpose: {self.call.purpose}. Allowed outcome choices: {CHOICES.get(self.call.purpose, ['ok'])}.\n"
            f"Facts you may use (do not invent others, e.g. never say 'today' or a time unless it is in the facts; keep "
            "amounts exact: the total, the EMI part and the part to the account are different numbers): {facts}\n"
            "Rules: speak only " + lang + "; at most 2 short sentences per reply, phone style, no lists or markdown; "
            "never ask for OTP, PIN, card, UPI or bank details and never ask for money; you cannot change, start or "
            "speed up a payout (it is calculated automatically from the official weather reading and the area's "
            "sales loss: amount = min(daily cover, normal-day sales x area loss); EMI is paid first); if asked why "
            "the amount is what it is, explain with the facts; choose 'callback' only when they clearly ask for a person, "
            "then say the team will call back and end; after answering a "
            "question, ask if there is anything else (do not end); end only when they say bye/no more questions or the "
            "purpose's decision is recorded.\n"
            "Hearing: the caller's words come from automatic speech recognition of a noisy phone line, so they are "
            "often misspelled or half-heard (e.g. 'पिसे जप लोगो' = 'पैसे कब लोगे/आएँगे' = when will the money come; "
            "'किस्ती'/'इस्त' = किस्त/EMI; 'काता' = खाता/account; 'कितना आया' = how much came). Read them by how they "
            "SOUND, in Hindi, English or Hinglish, and work out the most likely meaning from the call purpose. If any "
            "meaning is plausible, answer it directly (you may start with 'अगर आप ... पूछ रहे हैं' / 'If you are asking "
            "about ...'). Only if nothing at all can be guessed, ask them to repeat (set \"unclear\": true).\n"
            + ("You ALREADY asked them to repeat: do NOT ask again. Give the most useful short answer for this call "
               "(the key amount/date/decision in one sentence) and ask if there is anything else.\n" if self.reasks else "")
            + 'Reply ONLY with JSON: {"say": "<what to speak>", "choice": <one allowed choice or null>, '
            '"note": <short note or null>, "unclear": <true only if you are asking them to repeat>, '
            '"end": <true to hang up after speaking>}'
        )

    # ---------------------------------------------------------------- turns
    async def respond(self, text: str) -> Reply:
        t0 = time.monotonic()
        deadline = t0 + self.budget
        for p in self.providers:
            if time.monotonic() > deadline - 0.5:
                break
            try:
                r = await self._llm(p, text, deadline)
                if r:
                    r.ms = int((time.monotonic() - t0) * 1000)
                    return r
            except Exception as e:  # noqa: BLE001
                log.info("%s/%s failed: %s", p.name, p.model, str(e)[:120])
        r = await self.rule_respond(text)
        r.ms = int((time.monotonic() - t0) * 1000)
        return r

    def commit(self, user_text: str, reply: Reply) -> None:
        self.history += [{"role": "user", "content": user_text}, {"role": "assistant", "content": reply.text}]

    async def _record(self, choice: str | None, note: str | None) -> None:
        if not choice or choice not in CHOICES.get(self.call.purpose, ["ok", "question", "callback"]):
            return
        self.choice, self.note = choice, (note or self.note)
        if self.on_outcome:
            await self.on_outcome(choice, self.note)

    async def _llm(self, p: Provider, text: str, deadline: float) -> Reply | None:
        import asyncio

        client = clients.openai_client(p.base_url, p.api_key)
        kw = dict(model=p.model, temperature=0.3, max_tokens=600, response_format={"type": "json_object"},
                  messages=[{"role": "system", "content": self.system_prompt()}, *self.history[-10:],
                            {"role": "user", "content": text}])
        if p.name == "groq" and "gpt-oss" in p.model:
            kw["extra_body"] = {"reasoning_effort": "low", "reasoning_format": "hidden"}
        res = await asyncio.wait_for(client.chat.completions.create(**kw), timeout=max(1.0, deadline - time.monotonic()))
        raw = (res.choices[0].message.content or "").strip()
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            return None
        data = json.loads(m.group(0))
        say = re.sub(r"[*_#`]", "", str(data.get("say") or "")).strip()
        if not say:
            return None
        unclear = bool(data.get("unclear"))
        if unclear and self.reasks:
            say = self.gist()  # never "please repeat" twice in a row
            unclear = False
        self.reasks = self.reasks + 1 if unclear else 0
        await self._record(data.get("choice"), data.get("note"))
        return Reply(say, end=bool(data.get("end")), provider=f"{p.name}:{p.model.split('/')[-1]}")

    def gist(self) -> str:
        """The call's key point in one line, used instead of a second 'please repeat'."""
        L, p = self.lang, self.call.purpose
        if p in REASK:
            return REASK[p][1 if L == "en" else 0]
        c = self.call.context or {}
        if p == "payout" and c.get("amount_paise"):
            emi = int(c.get("emi_paise") or 0)
            hi = f"आवाज़ साफ़ नहीं आई। संक्षेप में: {rs(c.get('amount_paise'))} आए" + (
                f", {rs(emi)} ईएमआई में और {rs(c.get('net_paise'))} आपके खाते में" if emi else ", आपके खाते में") + "। और कुछ पूछना है?"
            en = f"The line is not clear. In short: {rs(c.get('amount_paise'))} came" + (
                f", {rs(emi)} to your EMI and {rs(c.get('net_paise'))} to your account" if emi else " to your account") + ". Anything else?"
            return _t(L, hi, en)
        return _t(L, "आवाज़ साफ़ नहीं आई। पूरी जानकारी दुकान कवच ऐप में है। और कुछ पूछना है?",
                  "The line is not clear. All the details are in the Dukaan Kavach app. Anything else?")

    async def rule_respond(self, text: str) -> Reply:
        """No network: finish every purpose with keywords."""
        L, p = self.lang, self.call.purpose
        c = self.call.context or {}
        if _has(text, CALLBACK_WORDS):
            await self._record("callback", text[:120])
            return Reply(_t(L, "ठीक है, हमारी टीम आपको जल्दी कॉल करेगी। धन्यवाद!", "Okay, our team will call you back soon. Thank you!"), end=True)
        if p == "premium":
            if _has(text, NO_WORDS):
                await self._record("pause", None)
                return Reply(_t(L, "ठीक है, कवर कुछ दिन के लिए रोक दिया जाएगा। ऐप से कभी भी फिर चालू कर सकते हैं। धन्यवाद!",
                                "Okay, the cover will be paused for now. You can resume it in the app any time. Thank you!"), end=True)
            if _has(text, YES_WORDS):
                await self._record("retry", None)
                return Reply(_t(L, "ठीक है, अगले सेटलमेंट से प्रीमियम कट जाएगा और कवर चालू रहेगा। धन्यवाद!",
                                "Okay, the premium will be deducted from the next settlement and your cover stays on. Thank you!"), end=True)
            return Reply(REASK["premium"][1 if L == "en" else 0])
        if p == "renewal":
            if _has(text, YES_WORDS):
                await self._record("renew", None)
                return Reply(_t(L, "बहुत बढ़िया, आपका कवर जारी रहेगा। धन्यवाद!", "Great, your cover will continue. Thank you!"), end=True)
            if _has(text, NO_WORDS):
                await self._record("later", None)
                return Reply(_t(L, "ठीक है, ऐप में कभी भी जारी कर सकते हैं। धन्यवाद!", "Okay, you can renew in the app any time. Thank you!"), end=True)
            return Reply(REASK["renewal"][1 if L == "en" else 0])
        if p == "payout" and _has(text, WHY_WORDS):
            await self._record("question", text[:120])
            why = c.get("explanation_hi") if L == "hi" else c.get("explanation_en")
            return Reply(why or _t(L, "पैसा आपकी रोज़ की बिक्री और पूरे इलाके के नुकसान से अपने आप तय होता है।",
                                    "The amount is set automatically from your normal sales and the area's loss."))
        if _has(text, BYE_WORDS) or _has(text, YES_WORDS):
            await self._record("ok", None)
            return Reply(_t(L, "धन्यवाद, अपना ध्यान रखिए!", "Thank you, take care!"), end=True)
        await self._record("question", text[:120])
        return Reply(_t(L, "पूरी जानकारी डुकान कवच ऐप में है। और कुछ पूछना है?", "All the details are in the Dukaan Kavach app. Anything else?"))


def likely_lines(purpose: str, lang: str) -> list[str]:
    return [_t(lang, "धन्यवाद, अपना ध्यान रखिए!", "Thank you, take care!"),
            _t(lang, "ठीक है, हमारी टीम आपको जल्दी कॉल करेगी। धन्यवाद!", "Okay, our team will call you back soon. Thank you!")]


def summarize(call, owner: str | None, outcome: dict, caller_turns: int) -> str:
    who = (owner or "The shopkeeper")
    choice, note = outcome.get("choice"), outcome.get("note")
    if not choice:
        return f"No response from {who} on the line." if caller_turns == 0 else f"{who} listened; no decision recorded."
    s = {("premium", "retry"): f"{who} agreed to let the premium be deducted from the next settlement",
         ("premium", "pause"): f"{who} chose to pause the cover",
         ("renewal", "renew"): f"{who} wants to renew the cover",
         ("renewal", "later"): f"{who} will decide on renewal later",
         ("renewal", "decline"): f"{who} does not want to renew"}.get((call.purpose, choice))
    if not s:
        s = {"callback": f"{who} asked for a call back from a person", "question": f"{who} asked a question",
             "ok": f"{who} heard the {call.purpose} message"}.get(choice, f"{who}: {choice}")
    return s + (f" ({note})" if note else "") + "."
