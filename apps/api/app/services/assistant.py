"""Merchant assistant (plan 7.8): policy wording + merchant context in the system prompt; answers in the user's
language; says "I don't know" outside the policy. Deterministic template answers when no LLM is configured."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from ..config import settings
from ..db import get_db, new_id
from . import explainer, llm

IDK = {"hi": "Mujhe iska pakka jawaab nahin pata. Yeh policy ke daayre se bahar hai.",
       "en": "I don't know. That is outside what the policy covers.",
       "mr": "मला याचे उत्तर माहीत नाही. हे पॉलिसीच्या बाहेर आहे."}


def policy_text() -> str:
    p = Path(settings.policy_wording_path)
    return p.read_text(encoding="utf-8") if p.exists() else ""


def detect_lang(text: str) -> str:
    if re.search(r"[ऀ-ॿ]", text):
        return "mr" if re.search(r"(आहे|नाही|काय|मला)", text) else "hi"
    hinglish = {"kab", "kya", "paisa", "mera", "meri", "kitna", "hai", "nahi", "baarish", "kaise", "milega"}
    return "hi" if set(re.findall(r"[a-z]+", text.lower())) & hinglish else "en"


def merchant_context(merchant_id: str | None) -> dict:
    if not merchant_id:
        return {}
    db = get_db()
    m = db.one("select m.display_name, m.category, w.name as ward from merchants m left join wards w "
               "on w.code = m.ward_code where m.id = :id", {"id": merchant_id})
    pol = db.one("select status, start_date, waiting_until, end_date, daily_cover_paise, premium_daily_paise, max_days, "
                 "days_used, emi_first from policies where merchant_id = :m order by created_at desc limit 1",
                 {"m": merchant_id})
    pays = db.all("select p.amount_paise, p.emi_covered_paise, t.date, t.peril, t.index_value from payouts p join "
                  "triggers t on t.id = p.trigger_id where p.merchant_id = :m order by p.created_at desc limit 5",
                  {"m": merchant_id})
    loan = db.one("select daily_emi_paise, outstanding_paise, lender from loans where merchant_id = :m and "
                  "status = 'active' limit 1", {"m": merchant_id})
    return {"merchant": m, "policy": pol, "last_payouts": pays, "loan": loan, "sales_are_simulated": True}


def template_answer(q: str, lang: str, ctx: dict) -> str:
    t = q.lower()
    pol = ctx.get("policy") or {}
    cover = explainer.rupees(pol.get("daily_cover_paise")) if pol else None
    if any(k in t for k in ("emi", "loan", "karz", "कर्ज", "ईएमआई")):
        return {"hi": "Agar aapne 'EMI pehle' chuna hai, to payout se pehle us din ki EMI bhari jaati hai, baaki aapko milta hai.",
                "en": "If you chose 'EMI first', the payout pays that day's EMI first and the rest comes to you.",
                "mr": "'EMI आधी' निवडले असल्यास, पेआउटमधून आधी त्या दिवसाची EMI भरली जाते."}[lang]
    if any(k in t for k in ("kab", "when", "baarish", "rain", "बारिश", "पाऊस", "trigger", "kab milega")):
        return {"hi": "Jab aapke ward mein ek din mein 115.6 mm ya usse zyada baarish ho (ya heatwave / confirmed bandh), "
                      "to paisa apne aap usi din aata hai. Claim nahin karna padta.",
                "en": "When your ward gets 115.6 mm or more rain in a day (or a heatwave / confirmed bandh), the payout "
                      "is sent automatically the same day. No claim needed.",
                "mr": "तुमच्या वॉर्डमध्ये एका दिवसात 115.6 mm किंवा जास्त पाऊस झाल्यास पैसे आपोआप येतात."}[lang]
    if any(k in t for k in ("kitna", "how much", "cover", "amount", "कितना", "किती")):
        c = cover or "35% of normal daily sales"
        return {"hi": f"Aapka cover {c} roz tak hai, saal mein {pol.get('max_days', 5)} din tak.",
                "en": f"Your cover is up to {c} a day, for up to {pol.get('max_days', 5)} days a year.",
                "mr": f"तुमचे कव्हर दररोज {c} पर्यंत आहे."}[lang]
    if any(k in t for k in ("price", "premium", "keemat", "kharcha", "cost", "कीमत")):
        p = explainer.rupees(pol.get("premium_daily_paise")) if pol else "₹2–₹9"
        return {"hi": f"Keemat {p} roz hai, settlement se katti hai.", "en": f"It costs {p} a day, deducted from settlement.",
                "mr": f"किंमत दररोज {p} आहे."}[lang]
    if any(k in t for k in ("wait", "intezaar", "shuru", "start")):
        return {"hi": "Policy khareedne ke 7 din baad cover shuru hota hai.", "en": "Cover starts 7 days after purchase.",
                "mr": "खरेदीनंतर 7 दिवसांनी कव्हर सुरू होते."}[lang]
    return IDK[lang]


def answer(question: str, lang: str | None, merchant_id: str | None, user_id: str | None = None) -> dict:
    lang = lang if lang in ("hi", "en", "mr") else detect_lang(question)
    ctx = merchant_context(merchant_id)
    lang_name = {"hi": "Hindi (Devanagari or simple Hinglish, as the user wrote)", "en": "English", "mr": "Marathi"}[lang]
    system = ("You are Dukaan Kavach's assistant for a small shopkeeper. Answer ONLY from the policy text and the "
              f"merchant context below. Reply in {lang_name}, in at most 3 short sentences, suitable to be read aloud. "
              f"If the answer is not in the policy or context, reply exactly: \"{IDK[lang]}\". Never invent numbers.\n\n"
              f"POLICY:\n{policy_text()}\n\nMERCHANT CONTEXT (JSON):\n{json.dumps(ctx, default=str, ensure_ascii=False)}")
    r = llm.chat([{"role": "system", "content": system}, {"role": "user", "content": question}], smart=True,
                 max_tokens=700, temperature=0.1)
    if r:
        text = re.sub(r"<think>.*?</think>", "", r["text"], flags=re.S).strip()
        out = {"answer": text, "lang": lang, "source": "llm", "provider": r["provider"], "model": r["model"]}
    else:
        out = {"answer": template_answer(question, lang, ctx), "lang": lang, "source": "template", "provider": None,
               "model": None}
    if user_id:
        db = get_db()
        now = datetime.now(timezone.utc).isoformat()
        for role, content in (("user", question), ("assistant", out["answer"])):
            db.insert("chat_messages", {"id": new_id(), "user_id": user_id, "role": role, "content": content,
                                        "lang": lang, "created_at": now}, returning=False)
    return out
