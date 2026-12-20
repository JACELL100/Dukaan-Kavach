"""Quotes and policies."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from ..config import settings
from ..db import get_db, new_id
from . import artifacts, chain, explainer, forecaster, pricing, runtime, telegram
from .hashing import milli, sha256_hex

WORDING_VERSION = "pw-2026-12-v1"


def create_quote(merchant_id: str) -> dict:
    db = get_db()
    m = db.one("select m.*, w.name as ward_name from merchants m left join wards w on w.code = m.ward_code "
               "where m.id = :id", {"id": merchant_id})
    if not m:
        return {}
    base = forecaster.baseline(merchant_id)
    tw = artifacts.pricing_table(m["ward_code"])
    q = pricing.quote(base, tw["lambda"], tw.get("alr_samples") or [tw.get("mean_alr_given_trigger", 0.5)])
    n = {**q, "ward_name": m["ward_name"]}
    en, hi = explainer.quote_template(n)
    nums = {"baseline": explainer.rupees(q["baseline_paise"]), "daily_cover": explainer.rupees(q["daily_cover_paise"]),
            "premium_per_day": explainer.rupees(q["premium_daily_paise"]), "max_days_per_year": q["max_days"],
            "ward": m["ward_name"], "disrupted_days_per_year_since_2003": round(q["lambda_per_year"], 1)}
    en, hi, src = explainer.llm_explain("quote", nums, (en, hi))
    now = datetime.now(timezone.utc)
    row = {"id": new_id(), "merchant_id": merchant_id, "baseline_paise": q["baseline_paise"],
           "daily_cover_paise": q["daily_cover_paise"], "premium_daily_paise": q["premium_daily_paise"],
           "max_days": q["max_days"], "risk_score": q["risk_score"], "lambda_per_year": q["lambda_per_year"],
           "details": {**q, "explanation_source": src, "model_version": artifacts.model_version(),
                       "flood_risk": tw.get("flood_risk")},
           "explanation_en": en, "explanation_hi": hi, "created_at": now.isoformat(),
           "expires_at": (now + timedelta(hours=24)).isoformat()}
    db.insert("quotes", row, returning=False)
    return quote_view(row)


def quote_view(r: dict) -> dict:
    d = r.get("details") or {}
    return {"id": r["id"], "merchant_id": r["merchant_id"], "baseline_paise": r["baseline_paise"],
            "daily_cover_paise": r["daily_cover_paise"], "premium_daily_paise": r["premium_daily_paise"],
            "max_days": r["max_days"], "risk_score": r["risk_score"], "lambda_per_year": r["lambda_per_year"],
            "loading": d.get("loading"), "expected_annual_payout_paise": d.get("expected_annual_payout_paise"),
            "explanation_en": r["explanation_en"], "explanation_hi": r["explanation_hi"],
            "explanation_source": d.get("explanation_source", "template"), "created_at": r["created_at"],
            "expires_at": r["expires_at"], "simulated": True}


def terms_record(p: dict, baseline: int) -> dict:
    return {"policy_id": p["id"], "merchant_id": p["merchant_id"], "quote_id": p["quote_id"],
            "start_date": p["start_date"], "waiting_until": p["waiting_until"], "end_date": p["end_date"],
            "daily_cover_paise": int(p["daily_cover_paise"]), "premium_daily_paise": int(p["premium_daily_paise"]),
            "max_days": int(p["max_days"]), "baseline_paise": int(baseline), "emi_first": bool(p["emi_first"]),
            "thresholds": {"rain_mm_milli": milli(runtime.RAIN_MM), "heat_tmax_c_milli": milli(runtime.HEAT_ABS),
                           "heat_min_c_milli": milli(runtime.HEAT_MIN), "heat_anomaly_c_milli": milli(runtime.HEAT_ANOM),
                           "alr_bps": 3000, "z_milli": 3000, "min_merchants": 20},
            "trigger_mode_at_purchase": runtime.trigger_mode(), "model_version": artifacts.model_version(),
            "wording_version": WORDING_VERSION, "formula": "min(daily_cover, baseline*alr) floor Rs10"}


def accept(quote: dict, emi_first: bool) -> dict:
    db = get_db()
    today = date.today()
    pid = new_id()
    p = {"id": pid, "merchant_id": quote["merchant_id"], "quote_id": quote["id"], "status": "active",
         "start_date": today.isoformat(), "waiting_until": (today + timedelta(days=settings.waiting_days)).isoformat(),
         "end_date": (today + timedelta(days=364)).isoformat(), "daily_cover_paise": quote["daily_cover_paise"],
         "premium_daily_paise": quote["premium_daily_paise"], "max_days": quote["max_days"], "days_used": 0,
         "emi_first": emi_first, "created_at": datetime.now(timezone.utc).isoformat()}
    terms = terms_record(p, quote["baseline_paise"])
    p["terms"] = terms
    p["terms_hash"] = sha256_hex(terms)
    # one active policy per merchant: the new one replaces any previous active policy
    db.execute("update policies set status = 'replaced' where merchant_id = :m and status = 'active'",
               {"m": quote["merchant_id"]})
    db.insert("policies", p, returning=False)
    is_demo = db.scalar("select is_demo from merchants where id = :id", {"id": quote["merchant_id"]})
    ch = chain.enqueue("policy", pid) if is_demo else chain.status_block(None, None, False)
    row = db.one("select * from policies where id = :id", {"id": pid})
    merch = db.one("select m.display_name, m.ward_code, w.name as ward_name from merchants m "
                   "left join wards w on w.code = m.ward_code where m.id = :id", {"id": quote["merchant_id"]})
    telegram.notify_policy_purchased(row, merch)
    return policy_view(row, chain_block=ch)


def policy_view(p: dict, chain_block: dict | None = None, with_premiums: bool = False) -> dict:
    db = get_db()
    is_demo = bool(db.scalar("select is_demo from merchants where id = :id", {"id": p["merchant_id"]}))
    out = {k: p.get(k) for k in ("id", "merchant_id", "quote_id", "status", "start_date", "waiting_until", "end_date",
                                 "daily_cover_paise", "premium_daily_paise", "max_days", "days_used", "emi_first",
                                 "terms_hash", "terms", "created_at")}
    out["chain"] = chain_block or chain.status_block(p.get("chain_signature"), p.get("chain_pda"), is_demo)
    if with_premiums:
        out["premiums"] = db.all("select date, amount_paise, status from premiums where policy_id = :p "
                                 "order by date desc limit 30", {"p": p["id"]})
    out["simulated"] = True
    return out


def deduct_premiums(d: date) -> dict:
    """Daily job: premium deducted from (simulated) settlement for every active policy."""
    db = get_db()
    prev = (d - timedelta(days=1)).isoformat()
    pols = db.all("select p.id, p.premium_daily_paise, s.amount_paise as sales from policies p "
                  "left join daily_sales s on s.merchant_id = p.merchant_id and s.date = :prev "
                  "where p.status = 'active' and p.start_date <= :d and p.end_date >= :d", {"d": d.isoformat(), "prev": prev})
    # deducted from yesterday's settlement; if that settlement was too small (shop shut / very low sales) -> failed
    def status(p):
        return "failed" if p["sales"] is not None and int(p["sales"]) < int(p["premium_daily_paise"]) * 2 else "deducted_from_settlement"
    n = db.bulk_insert("premiums", ["policy_id", "date", "amount_paise", "status"],
                       [(p["id"], d.isoformat(), p["premium_daily_paise"], status(p)) for p in pols], "policy_id, date")
    return {"date": d.isoformat(), "policies": len(pols), "rows": n}
