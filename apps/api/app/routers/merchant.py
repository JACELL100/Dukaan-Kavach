from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel

from ..config import settings
from ..db import get_db
from ..deps import ApiError, User, check_owner, current_user, not_found, require_merchant
from ..services import artifacts, chain, explainer, forecaster, idempotency, ingest_weather, insurance, simulator

router = APIRouter()
IST = timezone(timedelta(hours=5, minutes=30))


def merchant_view(m: dict | None) -> dict | None:
    if not m:
        return None
    return {"id": m["id"], "display_name": m["display_name"], "category": m["category"], "ward_code": m["ward_code"],
            "ward_name": m.get("ward_name"), "lat": m["lat"], "lon": m["lon"], "pincode": m.get("pincode"),
            "is_demo": bool(m.get("is_demo")), "simulated": True}


def get_merchant(mid: str) -> dict | None:
    return get_db().one("select m.*, w.name as ward_name from merchants m left join wards w on w.code = m.ward_code "
                        "where m.id = :id", {"id": mid})


def _own(user: User, merchant_id: str | None) -> str:
    mid = merchant_id or user.merchant_id
    if not mid:
        raise ApiError(404, "not_found", "No merchant linked to this user. Call POST /v1/merchants/claim-demo first.")
    check_owner(user, mid)
    return mid


# ------------------------------------------------------------------ public
@router.get("/v1/public/stats")
def public_stats():
    db = get_db()
    today = date.today().isoformat()
    row = db.one("select count(*) as n, coalesce(sum(daily_cover_paise), 0) as cover from policies where "
                 "status = 'active' and start_date <= :d and end_date >= :d", {"d": today})
    since = (date.today() - timedelta(days=30)).isoformat()
    pay = db.scalar("select coalesce(sum(amount_paise), 0) as s from payouts where created_at >= :s", {"s": since})
    return {"protected_today_paise": int(row["cover"]), "active_policies": row["n"],
            "merchants": db.scalar("select count(*) as n from merchants"), "payouts_paise_30d": int(pay or 0),
            "simulated": True, "as_of": datetime.now(timezone.utc).isoformat()}


@router.get("/v1/public/demo-merchants")
def demo_merchants():
    rows = get_db().all("select m.*, w.name as ward_name from merchants m left join wards w on w.code = m.ward_code "
                        "where m.is_demo = :t order by case when m.ward_code = 'L' then 0 else 1 end, m.ward_code, "
                        "m.display_name", {"t": True})
    return {"items": [merchant_view(r) for r in rows]}


# ------------------------------------------------------------------ identity
@router.get("/v1/me")
def me(user: User = Depends(current_user)):
    db = get_db()
    prof = db.one("select * from profiles where id = :id", {"id": user.id})
    m = get_merchant(user.merchant_id) if user.merchant_id else None
    pol = db.one("select * from policies where merchant_id = :m and status in ('active', 'paused') order by created_at desc limit 1",
                 {"m": user.merchant_id}) if user.merchant_id else None
    return {"user": {"id": user.id, "email": user.email, "role": user.role},
            "profile": {k: (prof or {}).get(k) for k in ("id", "role", "merchant_id", "full_name", "language")},
            "merchant": merchant_view(m), "active_policy": insurance.policy_view(pol) if pol else None}


class ClaimBody(BaseModel):
    merchant_id: str | None = None


@router.post("/v1/merchants/claim-demo")
def claim_demo(body: ClaimBody | None = None, user: User = Depends(current_user)):
    require_merchant(user)
    db = get_db()
    mid = body.merchant_id if body else None
    if mid:
        m = db.one("select * from merchants where id = :id and is_demo = :t", {"id": mid, "t": True})
        if not m:
            raise not_found("demo merchant")
        if m.get("owner_user_id") and m["owner_user_id"] != user.id:
            raise ApiError(409, "conflict", "That demo merchant is already claimed by another user")
    else:
        m = db.one("select * from merchants where is_demo = :t and (owner_user_id is null or owner_user_id = :u) order by "
                   "case when owner_user_id = :u then 0 when ward_code = 'L' then 1 else 2 end, display_name limit 1",
                   {"t": True, "u": user.id})
        if not m:
            raise ApiError(409, "conflict", "All demo merchants are claimed")
    if user.merchant_id and user.merchant_id != m["id"]:
        db.execute("update merchants set owner_user_id = null where id = :id and owner_user_id = :u",
                   {"id": user.merchant_id, "u": user.id})
    db.update("merchants", {"id": m["id"]}, {"owner_user_id": user.id})
    db.update("profiles", {"id": user.id}, {"merchant_id": m["id"]})
    return {"merchant": merchant_view(get_merchant(m["id"]))}


@router.get("/v1/merchants")
def list_merchants(ward_code: str | None = None, demo: bool | None = None, limit: int = Query(50, le=500),
                   user: User = Depends(current_user)):
    if user.role != "ops":
        raise ApiError(403, "forbidden", "ops role required")
    db = get_db()
    where, p = ["1=1"], {"n": limit}
    if ward_code:
        where.append("m.ward_code = :w")
        p["w"] = ward_code
    if demo is not None:
        where.append("m.is_demo = :d")
        p["d"] = demo
    rows = db.all(f"select m.*, w.name as ward_name from merchants m left join wards w on w.code = m.ward_code "
                  f"where {' and '.join(where)} order by m.display_name limit :n", p)
    total = db.scalar(f"select count(*) as n from merchants m where {' and '.join(where)}", p)
    return {"items": [merchant_view(r) for r in rows], "total": total}


# ------------------------------------------------------------------ merchant data
@router.get("/v1/merchants/{merchant_id}/pulse")
def pulse(merchant_id: str, date_: str | None = Query(None, alias="date"), user: User = Depends(current_user)):
    check_owner(user, merchant_id)
    m = get_merchant(merchant_id)
    if not m:
        raise not_found("merchant")
    db = get_db()
    d = date.fromisoformat(date_) if date_ else simulator.ist_today()
    start = datetime(d.year, d.month, d.day, tzinfo=IST).astimezone(timezone.utc)
    rows = db.all("select ts, amount_paise from hourly_sales where merchant_id = :m and ts >= :a and ts < :b",
                  {"m": merchant_id, "a": start.isoformat(), "b": (start + timedelta(days=1)).isoformat()})
    if not rows and not date_:  # fall back to the latest day with hourly data
        last = db.scalar("select max(ts) as t from hourly_sales where merchant_id = :m", {"m": merchant_id})
        if last:
            d = datetime.fromisoformat(str(last).replace("Z", "+00:00")).astimezone(IST).date()
            return pulse(merchant_id, d.isoformat(), user)
    actual = {datetime.fromisoformat(str(r["ts"]).replace("Z", "+00:00")).astimezone(IST).hour: r["amount_paise"]
              for r in rows}
    e = forecaster.expected([merchant_id], d).get(merchant_id)
    exp_h, _ = simulator.hourly_for(m, d, e["expected_paise"] if e else 0)
    hours, ce, ca = [], 0, 0
    for h in range(24):
        ce += int(exp_h[h])
        a = actual.get(h)
        ca += a or 0
        hours.append({"hour": h, "ts": datetime(d.year, d.month, d.day, h, tzinfo=IST).astimezone(timezone.utc).isoformat(),
                      "expected_paise": int(exp_h[h]), "actual_paise": a, "cum_expected_paise": ce,
                      "cum_actual_paise": ca if a is not None else None})
    seen = [h for h in hours if h["actual_paise"] is not None]
    te = sum(h["expected_paise"] for h in seen)
    ta = sum(h["actual_paise"] for h in seen)
    p, a, _ = simulator.hourly_weather(m["ward_code"], d)
    nowh = max(actual) if actual else 0
    return {"merchant_id": merchant_id, "date": d.isoformat(), "simulated": True,
            "model_version": artifacts.model_version(), "hours": hours,
            "totals": {"expected_paise": te, "actual_paise": ta, "ratio": round(ta / te, 4) if te else None,
                       "expected_full_day_paise": ce},
            "weather_now": {"precip_mm": p[nowh], "temp_c": a[nowh]}}


@router.get("/v1/merchants/{merchant_id}/history")
def history(merchant_id: str, days: int = Query(180, ge=7, le=730), user: User = Depends(current_user)):
    check_owner(user, merchant_id)
    m = get_merchant(merchant_id)
    if not m:
        raise not_found("merchant")
    db = get_db()
    end = db.scalar("select max(date) as d from daily_sales where merchant_id = :m", {"m": merchant_id})
    if not end:
        return {"merchant_id": merchant_id, "simulated": True, "days": [], "summary": {}}
    start = (date.fromisoformat(str(end)[:10]) - timedelta(days=days - 1)).isoformat()
    rows = db.all("select s.date, s.amount_paise, s.txn_count, s.paytm_share, f.expected_paise, f.p10_paise, "
                  "f.p90_paise, w.precip_mm from daily_sales s left join forecasts f on f.merchant_id = s.merchant_id "
                  "and f.date = s.date and f.model_version = :mv left join weather_daily w on w.ward_code = :wc "
                  "and w.date = s.date where s.merchant_id = :m and s.date >= :s order by s.date",
                  {"m": merchant_id, "s": start, "mv": artifacts.model_version(), "wc": m["ward_code"]})
    out = [{"date": str(r["date"])[:10], "actual_paise": r["amount_paise"], "txn_count": r["txn_count"],
            "paytm_share": r["paytm_share"], "expected_paise": r["expected_paise"], "p10_paise": r["p10_paise"],
            "p90_paise": r["p90_paise"], "precip_mm": r["precip_mm"],
            "disrupted": (r["precip_mm"] or 0) >= 64.5} for r in rows]
    vals = sorted(x["actual_paise"] for x in out)
    mean = sum(vals) / len(vals)
    sd = (sum((v - mean) ** 2 for v in vals) / len(vals)) ** 0.5
    return {"merchant_id": merchant_id, "simulated": True, "model_version": artifacts.model_version(), "days": out,
            "summary": {"mean_paise": int(mean), "median_paise": vals[len(vals) // 2], "cv": round(sd / mean, 4) if mean else None}}


# ------------------------------------------------------------------ insurance
class QuoteBody(BaseModel):
    merchant_id: str | None = None


@router.post("/v1/quotes")
def create_quote(body: QuoteBody | None = None, user: User = Depends(current_user)):
    require_merchant(user)
    mid = _own(user, body.merchant_id if body else None)
    if get_db().one("select merchant_id from fraud_flags where merchant_id = :m and date >= :d limit 1",
                    {"m": mid, "d": (date.today() - timedelta(days=30)).isoformat()}) and user.role != "ops":
        raise ApiError(409, "conflict", "This merchant is under review and cannot be quoted right now")
    q = insurance.create_quote(mid)
    if not q:
        raise not_found("merchant")
    return q


class PolicyBody(BaseModel):
    quote_id: str
    consent: bool = False
    emi_first: bool = True


@router.post("/v1/policies", status_code=201)
def create_policy(body: PolicyBody, user: User = Depends(current_user),
                  idempotency_key: str | None = Header(None)):
    require_merchant(user)
    if idempotency_key:
        hit = idempotency.get(f"policy:{user.id}", idempotency_key)
        if hit is not None:
            return hit
    if not body.consent:
        raise ApiError(422, "validation_error", "consent must be true (DPDP consent to use sales data and deduct premium)")
    q = get_db().one("select * from quotes where id = :id", {"id": body.quote_id})
    if not q:
        raise not_found("quote")
    check_owner(user, q["merchant_id"])
    if str(q["expires_at"]) < datetime.now(timezone.utc).isoformat():
        raise ApiError(409, "conflict", "Quote expired; request a new one")
    existing = get_db().one("select * from policies where quote_id = :q", {"q": q["id"]})
    res = insurance.policy_view(existing) if existing else insurance.accept(q, body.emi_first)
    if idempotency_key:
        idempotency.put(f"policy:{user.id}", idempotency_key, res)
    return res


@router.get("/v1/policies")
def list_policies(merchant_id: str | None = None, user: User = Depends(current_user)):
    db = get_db()
    if user.role == "ops" and not merchant_id:
        rows = db.all("select * from policies order by created_at desc limit 200")
    else:
        mid = _own(user, merchant_id)
        rows = db.all("select * from policies where merchant_id = :m order by created_at desc", {"m": mid})
    return {"items": [insurance.policy_view(r) for r in rows]}


@router.get("/v1/policies/{policy_id}")
def get_policy(policy_id: str, user: User = Depends(current_user)):
    p = get_db().one("select * from policies where id = :id", {"id": policy_id})
    if not p:
        raise not_found("policy")
    check_owner(user, p["merchant_id"])
    return insurance.policy_view(p, with_premiums=True)


def payout_view(r: dict) -> dict:
    is_demo = bool(r.get("is_demo"))
    out = {k: r.get(k) for k in ("id", "policy_id", "trigger_id", "merchant_id", "baseline_paise", "area_loss_ratio",
                                 "amount_paise", "emi_covered_paise", "net_to_merchant_paise", "status", "calc_hash",
                                 "announced_at", "explanation_en", "explanation_hi", "created_at")}
    out.update({"date": str(r.get("t_date") or "")[:10] or None, "peril": r.get("peril"), "ward_code": r.get("ward_code"),
                "index_value": r.get("index_value"), "threshold": r.get("threshold"),
                "replay": bool((r.get("calc") or {}).get("replay")),
                "soundbox_text_hi": explainer.soundbox_text_hi({"peril": r.get("peril") or "rain",
                                                                "amount_paise": r["amount_paise"],
                                                                "emi_paise": r.get("emi_covered_paise")}),
                "chain": chain.status_block(r.get("chain_signature"), r.get("chain_pda"), is_demo)})
    return out


PAYOUT_SQL = ("select p.*, t.date as t_date, t.peril, t.ward_code, t.index_value, t.threshold, m.is_demo from payouts p "
              "join triggers t on t.id = p.trigger_id join merchants m on m.id = p.merchant_id ")


@router.get("/v1/payouts")
def list_payouts(merchant_id: str | None = None, limit: int = Query(100, le=500), user: User = Depends(current_user)):
    db = get_db()
    if user.role == "ops" and not merchant_id:
        rows = db.all(PAYOUT_SQL + "order by p.created_at desc limit :n", {"n": limit})
    else:
        mid = _own(user, merchant_id)
        rows = db.all(PAYOUT_SQL + "where p.merchant_id = :m order by p.created_at desc limit :n", {"m": mid, "n": limit})
    return {"simulated": True, "items": [payout_view(r) for r in rows]}


@router.get("/v1/loans")
def list_loans(merchant_id: str | None = None, user: User = Depends(current_user)):
    mid = _own(user, merchant_id)
    db = get_db()
    loans = db.all("select * from loans where merchant_id = :m order by created_at desc", {"m": mid})
    for ln in loans:
        ln["emi_ledger"] = [{"date": str(r["date"])[:10], "amount_paise": r["amount_paise"], "status": r["status"]}
                            for r in db.all("select date, amount_paise, status from emi_ledger where loan_id = :l "
                                            "order by date desc limit 90", {"l": ln["id"]})]
    return {"simulated": True, "items": loans}


@router.get("/v1/weather/{ward_code}")
def weather(ward_code: str, user: User = Depends(current_user)):
    try:
        w = ingest_weather.live(ward_code)
    except RuntimeError as e:
        raise ApiError(503, "upstream_unavailable", str(e)) from e
    if not w:
        raise not_found("ward")
    from ..services import hf_models
    try:
        w = {**w, "nowcast": hf_models.nowcast(ward_code)}
    except Exception:  # noqa: BLE001 - the ML layer must never break the weather card
        pass
    return w


class PauseBody(BaseModel):
    reason: str | None = None


def _my_policy(policy_id: str, user: User) -> dict:
    p = get_db().one("select * from policies where id = :id", {"id": policy_id})
    if not p:
        raise not_found("policy")
    check_owner(user, p["merchant_id"])
    return p


@router.get("/v1/policies/{policy_id}/ledger")
def premium_ledger(policy_id: str, user: User = Depends(current_user)):
    """Premiums deducted from daily settlement, with totals (simulated settlement rails)."""
    p = _my_policy(policy_id, user)
    db = get_db()
    rows = db.all("select date, amount_paise, status from premiums where policy_id = :p order by date desc limit 120", {"p": policy_id})
    tot = db.one("select coalesce(sum(amount_paise), 0) as s, count(*) as n from premiums where policy_id = :p and status <> 'failed'", {"p": policy_id})
    month = str(date.today())[:7]
    mtot = db.scalar("select coalesce(sum(amount_paise), 0) as s from premiums where policy_id = :p and substr(cast(date as text), 1, 7) = :m",
                     {"p": policy_id, "m": month})
    paid = db.scalar("select coalesce(sum(amount_paise), 0) as s from payouts where policy_id = :p", {"p": policy_id})
    return {"policy_id": policy_id, "status": p["status"], "premium_daily_paise": p["premium_daily_paise"],
            "total_paise": int(tot["s"] or 0), "days_paid": int(tot["n"] or 0), "this_month_paise": int(mtot or 0),
            "payouts_received_paise": int(paid or 0),
            "items": [{"date": str(r["date"])[:10], "amount_paise": int(r["amount_paise"]), "status": r["status"]} for r in rows],
            "simulated": True}


@router.post("/v1/policies/{policy_id}/pause")
def pause_policy(policy_id: str, body: PauseBody | None = None, user: User = Depends(current_user)):
    """Stop daily premium deductions. Cover is also paused: no payouts while paused."""
    p = _my_policy(policy_id, user)
    if p["status"] != "active":
        raise ApiError(409, "conflict", f"policy is {p['status']}, not active")
    get_db().execute("update policies set status = 'paused' where id = :id", {"id": policy_id})
    return insurance.policy_view(get_db().one("select * from policies where id = :id", {"id": policy_id}))


@router.post("/v1/policies/{policy_id}/resume")
def resume_policy(policy_id: str, user: User = Depends(current_user)):
    """Restart deductions and cover. Resuming restarts the 7-day waiting period, so nobody can resume just before a storm."""
    p = _my_policy(policy_id, user)
    if p["status"] != "paused":
        raise ApiError(409, "conflict", f"policy is {p['status']}, not paused")
    from datetime import timedelta as _td
    wu = (date.today() + _td(days=settings.waiting_days)).isoformat()
    get_db().execute("update policies set status = 'active', waiting_until = :w where id = :id", {"id": policy_id, "w": wu})
    return insurance.policy_view(get_db().one("select * from policies where id = :id", {"id": policy_id}))


@router.get("/v1/loans/{loan_id}/kavach-offer")
def kavach_offer(loan_id: str, user: User = Depends(current_user)):
    """Lender loop: an active Kavach policy with EMI-first lowers the lender's expected loss, so the rate can drop."""
    db = get_db()
    ln = db.one("select * from loans where id = :id", {"id": loan_id})
    if not ln:
        raise not_found("loan")
    check_owner(user, ln["merchant_id"])
    pol = db.one("select * from policies where merchant_id = :m and status = 'active' order by created_at desc limit 1", {"m": ln["merchant_id"]})
    led = db.one("select count(*) as n, sum(case when status = 'covered_by_kavach' then 1 else 0 end) as k, "
                 "sum(case when status = 'bounced' then 1 else 0 end) as x from emi_ledger where loan_id = :l", {"l": loan_id})
    base_apr, cut_bps = 0.24, 250 if (pol and pol.get("emi_first")) else 0   # typical unsecured merchant-loan APR (simulated)
    new_apr = base_apr - cut_bps / 10000
    out = int(ln["outstanding_paise"] or 0)
    yearly_saving = int(out * cut_bps / 10000)
    return {"loan_id": loan_id, "eligible": bool(cut_bps), "has_policy": bool(pol), "emi_first": bool(pol and pol.get("emi_first")),
            "base_apr": base_apr, "kavach_apr": round(new_apr, 4), "rate_cut_bps": cut_bps,
            "outstanding_paise": out, "yearly_saving_paise": yearly_saving,
            "emis_total": int(led["n"] or 0), "emis_covered_by_kavach": int(led["k"] or 0), "emis_missed": int(led["x"] or 0),
            "lender_case": {"default_prob_without": 0.062, "default_prob_with": 0.041, "lgd": 0.65,
                            "expected_loss_cut_bps": int((0.062 - 0.041) * 0.65 * 10000)},
            "why": ("Bad-weather days are when EMIs bounce. Kavach pays the EMI first on those days, so the lender's expected loss "
                    "falls by about 1.4% of the book a year; we pass about 2.5% of APR back to the merchant."),
            "simulated": True}


@router.get("/v1/early-warnings")
def early_warnings(ward_code: str | None = None, user: User = Depends(current_user)):
    """Latest AI early warnings (last 3 days); merchants usually ask for their own ward."""
    from ..services import early_warning
    return {"items": early_warning.latest(ward_code), "simulated": False}


@router.get("/v1/tts")
def tts(text: str, lang: str = "hi", user: User = Depends(current_user)):
    """Server-side neural speech (MP3) so announcements work on browsers without a Hindi voice."""
    from fastapi.responses import FileResponse
    from ..services import tts as tts_svc
    if not text.strip():
        raise ApiError(400, "bad_request", "text is required")
    try:
        path = tts_svc.synth(text, lang)
    except Exception as e:  # noqa: BLE001
        raise ApiError(502, "upstream_unavailable", f"speech synthesis failed: {str(e)[:120]}") from e
    return FileResponse(path, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/v1/public/models")
def public_models():
    """The three ML models (published on Hugging Face) and their held-out metrics."""
    from ..services import hf_models
    return {"repo": hf_models.REPO, "url": f"https://huggingface.co/{hf_models.REPO}", "metrics": hf_models.metrics()}
