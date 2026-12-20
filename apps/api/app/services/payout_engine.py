"""Payout engine (plan 7.9). Pure formula helpers + the DB-writing `pay_trigger`."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from ..config import settings
from ..db import get_db
from . import artifacts, chain, emi_shield, explainer, telegram
from .hashing import bps, sha256_hex

FORMULA = "amount = floor_to_Rs10(min(daily_cover, baseline * alr)); emi = min(today_emi, amount) if emi_first"
PAYOUT_NS = uuid.UUID("2c4b8d0e-55aa-4c11-8f3e-9b1d2e3f4a5b")


def payout_amount(daily_cover_paise: int, baseline_paise: int, alr: float) -> int:
    raw = min(daily_cover_paise, baseline_paise * max(0.0, min(1.0, alr)))
    return int(raw // 1000 * 1000)  # floor to Rs 10


def eligible(policy: dict, d: date, replay: bool = False) -> tuple[bool, str]:
    if policy.get("status") != "active":
        return False, "policy not active"
    if (policy.get("days_used") or 0) >= (policy.get("max_days") or 0):
        return False, "max_days used"
    if replay:  # demo replay: a historical day is treated as "today" for currently active policies
        return True, "ok (replay)"
    sd, wu, ed = (date.fromisoformat(str(policy[k])[:10]) for k in ("start_date", "waiting_until", "end_date"))
    if d < sd or d > ed:
        return False, "outside policy period"
    if d < wu:
        return False, "in waiting period"
    return True, "ok"


def apply_ward_cap(amounts: list[int], cap_paise: int) -> list[int]:
    total = sum(amounts)
    if total <= cap_paise or total == 0:
        return amounts
    f = cap_paise / total
    return [int(a * f // 1000 * 1000) for a in amounts]


def payout_id(policy_id: str, trigger_id: str) -> str:
    return str(uuid.uuid5(PAYOUT_NS, f"{policy_id}:{trigger_id}"))


def calc_record(p: dict) -> dict:
    """Canonical, integer-only record hashed into calc_hash (also returned by /v1/proof/payout)."""
    return {"payout_id": p["id"], "policy_id": p["policy_id"], "trigger_id": p["trigger_id"],
            "baseline_paise": int(p["baseline_paise"]), "area_loss_ratio_bps": bps(p["area_loss_ratio"]),
            "daily_cover_paise": int(p["daily_cover_paise"]), "amount_paise": int(p["amount_paise"]),
            "emi_covered_paise": int(p["emi_covered_paise"]), "net_to_merchant_paise": int(p["net_to_merchant_paise"]),
            "model_version": p["model_version"], "mode": p["mode"], "date": p["date"], "formula": FORMULA}


def pay_trigger(trigger: dict, ward_name: str, replay: bool = False) -> list[dict]:
    """Create payouts for every eligible policy in the trigger's ward. Idempotent on (policy_id, trigger_id)."""
    db = get_db()
    d = date.fromisoformat(str(trigger["date"])[:10])
    alr_used = trigger["area_loss_ratio"] if trigger["mode"] == "dual" else trigger.get("predicted_alr")
    if alr_used is None or alr_used <= 0:
        return []
    pols = db.all("select p.*, m.is_demo, m.display_name from policies p join merchants m on m.id = p.merchant_id "
                  "where m.ward_code = :w and p.status = 'active'", {"w": trigger["ward_code"]})
    plan = []
    for p in pols:
        ok, _ = eligible(p, d, replay)
        if not ok:
            continue
        if db.one("select id from payouts where policy_id = :p and trigger_id = :t",
                  {"p": p["id"], "t": trigger["id"]}):
            continue
        baseline = int((p.get("terms") or {}).get("baseline_paise") or 0)
        plan.append((p, baseline, payout_amount(int(p["daily_cover_paise"]), baseline, alr_used)))
    capped = apply_ward_cap([a for _, _, a in plan], settings.per_event_ward_cap_paise)
    out = []
    now = datetime.now(timezone.utc).isoformat()
    for (p, baseline, _), amount in zip(plan, capped):
        if amount <= 0:
            continue
        pid = payout_id(p["id"], trigger["id"])
        emi = emi_shield.emi_due(p["merchant_id"]) if p.get("emi_first", True) else None
        emi_amt = min(emi["daily_emi_paise"], amount) if emi else 0
        row = {"id": pid, "policy_id": p["id"], "trigger_id": trigger["id"], "merchant_id": p["merchant_id"],
               "baseline_paise": baseline, "area_loss_ratio": round(float(alr_used), 4), "amount_paise": amount,
               "emi_covered_paise": emi_amt, "net_to_merchant_paise": amount - emi_amt, "status": "paid",
               "announced_at": now, "created_at": now}
        calc = calc_record({**row, "daily_cover_paise": p["daily_cover_paise"],
                            "model_version": trigger.get("model_version") or artifacts.model_version(),
                            "mode": trigger["mode"], "date": d.isoformat()})
        calc["replay"] = bool(replay)
        n = {"ward_name": ward_name, "peril": trigger.get("peril", "rain"), "index_value": float(trigger["index_value"]),
             "threshold": float(trigger["threshold"]), "alr": float(alr_used), "amount_paise": amount,
             "emi_paise": emi_amt}
        en, hi = explainer.payout_template(n)
        row.update({"calc": calc, "calc_hash": sha256_hex(calc), "explanation_en": en, "explanation_hi": hi})
        ins = db.insert("payouts", row, on_conflict="policy_id, trigger_id")
        if ins is None:  # lost a race: already paid
            continue
        db.execute("update policies set days_used = days_used + 1 where id = :id", {"id": p["id"]})
        if emi:
            emi_shield.cover(emi, d, emi_amt)
        ins["chain"] = chain.enqueue("payout", pid) if p.get("is_demo") else chain.status_block(None, None, False)
        ins["soundbox_text_hi"] = explainer.soundbox_text_hi(n)
        if p.get("is_demo") and len(out) < 5:
            telegram.notify_payout(ins, merchant_name=p.get("display_name"), trigger=trigger)
        if p.get("is_demo"):
            from . import calls
            calls.on_payout({**ins, "baseline_paise": baseline}, trigger, ward_name)
        out.append(ins)
    return out
