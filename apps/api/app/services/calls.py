"""Queue AI helper calls (the call worker on the venue laptop dials them through OpenLine).

Never part of getting paid. Rules:
  * only shops with a phone number AND recorded call consent;
  * automatic (system) calls only 09:00-20:00 IST, one per event (unique purpose/ref/merchant);
  * at most CALL_MAX_ATTEMPTS attempts (enforced by the worker).
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from ..config import settings
from ..db import get_db, new_id

log = logging.getLogger("calls")
IST = timezone(timedelta(hours=5, minutes=30))
PURPOSES = ("warning", "payout", "premium", "renewal", "assist", "test")
HI_MONTHS = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]


def _date_hi(d: str | None) -> str | None:
    try:
        x = date.fromisoformat(str(d)[:10])
        return f"{x.day} {HI_MONTHS[x.month - 1]}"
    except (TypeError, ValueError):
        return None


def in_call_hours(now: datetime | None = None) -> bool:
    h = (now or datetime.now(IST)).astimezone(IST).hour
    return settings.call_hours_start <= h < settings.call_hours_end


def queue_call(merchant_id: str, purpose: str, *, ref_id: str | None = None, context: dict | None = None,
               lang: str = "hi", to_number: str | None = None, created_by: str = "system", system: bool = True) -> dict | None:
    """Insert a queued call. Returns the row, or None if a rule says no (logged, never raises into callers)."""
    db = get_db()
    m = db.one("select id, display_name, ward_code, phone, call_consent_at from merchants where id = :id", {"id": merchant_id})
    if not m:
        return None
    number = to_number or m.get("phone")
    if not number:
        log.info("no call: %s has no phone number", m["display_name"])
        return None
    if system and not m.get("call_consent_at"):
        log.info("no call: %s has not consented to calls", m["display_name"])
        return None
    if system and not in_call_hours():
        log.info("no call: outside calling hours")
        return None
    if ref_id and db.one("select id from calls where purpose = :p and ref_id = :r and merchant_id = :m",
                         {"p": purpose, "r": ref_id, "m": merchant_id}):
        return None
    row = {"id": new_id(), "merchant_id": merchant_id, "purpose": purpose, "ref_id": ref_id, "channel": "phone",
           "status": "queued", "lang": lang, "to_number": number, "attempts": 0,
           "context": {"shop": m["display_name"], **(context or {})}, "outcome": {}, "created_by": created_by,
           "created_at": datetime.now(timezone.utc).isoformat(), "updated_at": datetime.now(timezone.utc).isoformat()}
    db.insert("calls", row, returning=False)
    return row


# ---------------------------------------------------------------- triggers (best-effort; never break the caller)
def on_payout(payout: dict, trigger: dict, ward_name: str) -> None:
    if not settings.call_auto:
        return
    try:
        queue_call(payout["merchant_id"], "payout", ref_id=str(payout["id"]), context={
            "amount_paise": payout["amount_paise"], "emi_paise": payout.get("emi_covered_paise") or 0,
            "net_paise": payout.get("net_to_merchant_paise"), "peril": trigger.get("peril", "rain"),
            "date": str(trigger.get("date"))[:10], "date_spoken": _date_hi(trigger.get("date")), "ward_name": ward_name,
            "index_value": trigger.get("index_value"), "threshold": trigger.get("threshold"),
            "baseline_paise": payout.get("baseline_paise"), "area_loss_ratio": payout.get("area_loss_ratio"),
            "explanation_hi": payout.get("explanation_hi"), "explanation_en": payout.get("explanation_en")})
    except Exception as e:  # noqa: BLE001
        log.warning("payout call not queued: %s", e)


def on_warning(ward_code: str, ward_name: str, peril: str, prob: float, for_date: str, ref: str) -> int:
    if not settings.call_auto:
        return 0
    n = 0
    try:
        shops = get_db().all("""select m.id from merchants m join policies p on p.merchant_id = m.id and p.status = 'active'
                                where m.ward_code = :w and m.phone is not null and m.call_consent_at is not null""", {"w": ward_code})
        for s in shops:
            if queue_call(s["id"], "warning", ref_id=ref, context={"ward_name": ward_name, "peril": peril,
                                                                   "chance_pct": round(prob * 100, 1), "for_date": for_date}):
                n += 1
    except Exception as e:  # noqa: BLE001
        log.warning("warning calls not queued: %s", e)
    return n


def premium_and_renewal_sweep() -> dict:
    """Daily: failed premiums for 2+ of the last 3 days -> 'premium' call; cover ending within 7 days -> 'renewal'."""
    db = get_db()
    today = date.today()
    out = {"premium": 0, "renewal": 0}
    since = (today - timedelta(days=3)).isoformat()
    for r in db.all("""select p.id, p.merchant_id, p.premium_daily_paise, count(*) as n from premiums r join policies p on p.id = r.policy_id
                       where r.status = 'failed' and r.date >= :s and p.status = 'active' group by p.id, p.merchant_id, p.premium_daily_paise""",
                    {"s": since}):
        if int(r["n"]) >= 2 and queue_call(r["merchant_id"], "premium", ref_id=f"{r['id']}:{today.isoformat()}",
                                           context={"premium_paise": r["premium_daily_paise"], "failed_days": int(r["n"])}):
            out["premium"] += 1
    for p in db.all("select id, merchant_id, end_date from policies where status = 'active' and end_date between :a and :b",
                    {"a": today.isoformat(), "b": (today + timedelta(days=7)).isoformat()}):
        if queue_call(p["merchant_id"], "renewal", ref_id=f"{p['id']}:renewal",
                      context={"end_date": _date_hi(p["end_date"]) or str(p["end_date"])[:10]}):
            out["renewal"] += 1
    return out
