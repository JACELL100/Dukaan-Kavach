"""Explainer (plan 7.8): structured numbers -> two short sentences (en + hi). The LLM receives ONLY the numbers and
must not invent any; output is checked so every number it states appears in the input. Template fallback always."""
from __future__ import annotations

import json
import re

from . import llm

PERIL_HI = {"rain": "baarish", "heat": "garmi (heatwave)", "bandh": "bandh", "power": "bijli katauti",
            "flood": "baadh", "other": "rukaavat"}


def rupees(paise: int | float | None) -> str:
    r = int(round((paise or 0) / 100))
    s = str(r)
    if len(s) > 3:  # Indian grouping
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    return f"₹{s}"


def payout_template(n: dict) -> tuple[str, str]:
    peril = n.get("peril", "rain")
    idx = f"{n.get('index_value', 0):.1f} mm rain" if peril == "rain" else f"{n.get('index_value', 0):.1f}°C"
    en = (f"{n['ward_name']}: {idx} crossed the {n.get('threshold')} threshold, so expected sales fell about "
          f"{round(100 * n['alr'])}% for shops in the area. Dukaan Kavach paid {rupees(n['amount_paise'])}"
          + (f", of which {rupees(n['emi_paise'])} paid today's loan EMI." if n.get("emi_paise") else "."))
    hi = (f"{n['ward_name']} mein {PERIL_HI.get(peril, peril)} ({idx}) seema {n.get('threshold')} se upar gayi, "
          f"is ilaake ki bikri lagbhag {round(100 * n['alr'])}% kam rahi. Dukaan Kavach ne {rupees(n['amount_paise'])} "
          f"bheje" + (f"; inmein se {rupees(n['emi_paise'])} se aaj ki EMI bhar di gayi." if n.get("emi_paise") else "."))
    return en, hi


def soundbox_text_hi(n: dict) -> str:
    t = (f"Dukaan Kavach: {PERIL_HI.get(n.get('peril', 'rain'), 'rukaavat')} se hue nuksaan ke liye "
         f"{rupees(n['amount_paise'])} aapke khaate mein bheje gaye.")
    if n.get("emi_paise"):
        t += " Aaj ki EMI bhi bhar di gayi hai."
    return t


def trigger_template(n: dict) -> tuple[str, str]:
    fired = "fired" if n["fired"] else "did not fire"
    alr = "n/a" if n.get("alr") is None else f"{round(100 * n['alr'])}%"
    en = (f"{n['ward_name']} on {n['date']}: {n['index_name']} was {n['index_value']:.1f} against a threshold of "
          f"{n['threshold']} ({n['mode']} mode), so the trigger {fired}. Area sales were {alr} below forecast "
          f"across {n['n']} shops.")
    hi = (f"{n['ward_name']}, {n['date']}: {n['index_name']} {n['index_value']:.1f} raha (seema {n['threshold']}); "
          f"trigger {'chala' if n['fired'] else 'nahin chala'}. {n['n']} dukaanon ki bikri anumaan se {alr} kam rahi.")
    return en, hi


def quote_template(n: dict) -> tuple[str, str]:
    en = (f"Your shop usually sells about {rupees(n['baseline_paise'])} a day, so we cover {rupees(n['daily_cover_paise'])} "
          f"a day for up to {n['max_days']} disrupted days a year. {n['ward_name']} has seen about {n['lambda_per_year']:.1f} "
          f"such days a year since 2003, so cover costs {rupees(n['premium_daily_paise'])} a day.")
    hi = (f"Aapki dukaan roz lagbhag {rupees(n['baseline_paise'])} bechti hai, isliye har rukaavat wale din "
          f"{rupees(n['daily_cover_paise'])} ka cover, saal mein {n['max_days']} din tak. {n['ward_name']} mein 2003 se "
          f"saal mein lagbhag {n['lambda_per_year']:.1f} aise din aaye, isliye keemat {rupees(n['premium_daily_paise'])} roz.")
    return en, hi


def _numbers(s: str) -> set[str]:
    return {x.replace(",", "") for x in re.findall(r"\d[\d,]*\.?\d*", s)}


def llm_explain(kind: str, numbers: dict, fallback: tuple[str, str]) -> tuple[str, str, str]:
    """-> (en, hi, source). Uses LLM when available and its numbers check out; else the template."""
    sys = ("You write two short plain-language sentences for an Indian shopkeeper about an insurance calculation. "
           "Use ONLY the numbers in the JSON (rupee amounts already formatted). Never invent numbers. "
           'Return strict JSON: {"en": "...", "hi": "..."} where hi is Hindi in Devanagari or simple Hinglish.')
    r = llm.chat([{"role": "system", "content": sys},
                  {"role": "user", "content": f"kind={kind}\n" + json.dumps(numbers, ensure_ascii=False)}],
                 json_mode=True, smart=False, max_tokens=500)
    if r:
        try:
            js = llm.extract_json(r["text"])
            en, hi = str(js["en"]).strip(), str(js["hi"]).strip()
            allowed = _numbers(json.dumps(numbers, ensure_ascii=False)) | _numbers(fallback[0]) | {"2003", "1", "2"}
            if en and hi and _numbers(en) <= allowed:
                return en, hi, "llm"
        except (ValueError, KeyError):
            pass
    return fallback[0], fallback[1], "template"
