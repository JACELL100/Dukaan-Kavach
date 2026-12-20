"""AI early warning: the evening before, flag wards whose rain/heat nowcast is far above normal.

A warning is a heads-up for the merchant (stock up, plan the day) and for ops/insurer (expect a trigger).
It never pays anything: payouts still need the official weather threshold to be crossed.
Calibration (real weather, 2022-2026 test): alerting at P(rain >= 115.6 mm) >= 1% catches ~25% of trigger days
with ~2% false alarms on ordinary monsoon days; the normal-day base rate is ~0.26%.
"""
from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta, timezone

from ..db import get_db
from . import hf_models, telegram

log = logging.getLogger("early_warning")
NS = uuid.UUID("3c1f7e2a-5b6d-4e8f-9a0b-1c2d3e4f5a6b")
RAIN_BASE = 0.0026          # base rate of a payout-level rain day per ward
LEVELS = {"rain": [(0.02, "high"), (0.008, "watch")], "heat": [(0.5, "high"), (0.3, "watch")]}


def _level(peril: str, p: float) -> str | None:
    for thr, lvl in LEVELS[peril]:
        if p >= thr:
            return lvl
    return None


def _messages(ward: str, peril: str, p: float, lift: float, lvl: str, for_date: str) -> tuple[str, str]:
    if peril == "rain":
        en = (f"{'High' if lvl == 'high' else 'Elevated'} chance of very heavy rain in {ward} on {for_date} "
              f"({p * 100:.1f}%, about {lift:.0f}x a normal day). Your Kavach cover is active: if it crosses 115.6 mm, "
              f"you are paid automatically the same day.")
        hi = (f"Dukaan Kavach chetavani: kal {ward} mein bhaari baarish ka khatra hai. Aapka cover chaalu hai. "
              f"Agar baarish ek sau pandrah millimeter se zyada hui, to paisa usi din aapke khaate mein aa jaayega.")
    else:
        en = (f"Heat alert for {ward} on {for_date}: feels-like temperature may reach 40 C ({p * 100:.0f}% chance). "
              f"Your Kavach cover is active.")
        hi = f"Dukaan Kavach chetavani: kal {ward} mein bahut garmi pad sakti hai. Aapka cover chaalu hai. Dhyaan rakhiye."
    return en, hi


def run(as_of: str | None = None, send: bool = True) -> dict:
    """Score every ward for the day after `as_of` (default: today, IST). Upserts warnings; sends new ones to Telegram."""
    db = get_db()
    d = date.fromisoformat(as_of) if as_of else (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date()
    for_date = (d + timedelta(days=1)).isoformat()
    demo = bool(as_of) and d < (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date()
    wards = db.all("select code, name from wards order by code")
    scored, created = [], []
    for w in wards:
        nc = hf_models.nowcast(w["code"], d.isoformat()) or {}
        for peril, key in (("rain", "rain_trigger_prob"), ("heat", "heat_prob")):
            p = nc.get(key)
            if p is None:
                continue
            lift = p / RAIN_BASE if peril == "rain" else p / 0.044
            lvl = _level(peril, p)
            scored.append({"ward_code": w["code"], "ward_name": w["name"], "peril": peril, "prob": p, "lift": round(lift, 1), "level": lvl})
            if not lvl:
                continue
            en, hi = _messages(w["name"], peril, p, lift, lvl, for_date)
            row = {"id": str(uuid.uuid5(NS, f"{w['code']}:{for_date}:{peril}")), "ward_code": w["code"], "as_of": d.isoformat(),
                   "for_date": for_date, "peril": peril, "prob": round(p, 5), "lift": round(lift, 1), "level": lvl,
                   "message_en": en, "message_hi": hi, "demo": demo, "telegram_sent": False,
                   "created_at": datetime.now(timezone.utc).isoformat()}
            existing = db.one("select id, telegram_sent from early_warnings where id = :id", {"id": row["id"]})
            db.insert("early_warnings", row, on_conflict="ward_code, for_date, peril",
                      update=["prob", "lift", "level", "message_en", "message_hi", "created_at"], returning=False)
            if send and not (existing and existing.get("telegram_sent")):
                tag = " [BACKTEST]" if demo else ""
                telegram.send_early_warning(w["name"], peril, lvl, p, lift, for_date, tag, en, hi)
                db.execute("update early_warnings set telegram_sent = :t where id = :id", {"t": True, "id": row["id"]})
                if not demo:  # real forecasts only: no phone calls for back-dated demos
                    from . import calls
                    calls.on_warning(w["code"], w["name"], peril, p, for_date, row["id"])
            created.append(row)
    scored.sort(key=lambda x: -x["prob"])
    return {"as_of": d.isoformat(), "for_date": for_date, "demo": demo, "warnings": created, "scored": scored[:12],
            "thresholds": {k: [{"min_prob": t, "level": l} for t, l in v] for k, v in LEVELS.items()}}


def latest(ward_code: str | None = None, days: int = 3) -> list[dict]:
    """Warnings created in the last few days (includes back-dated demo runs)."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    q = "select * from early_warnings where created_at >= :s"
    args: dict = {"s": since}
    if ward_code:
        q += " and ward_code = :w"
        args["w"] = ward_code
    return get_db().all(q + " order by created_at desc, prob desc limit 20", args)
