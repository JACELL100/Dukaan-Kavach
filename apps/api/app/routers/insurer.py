"""Insurer console API: portfolio exposure, reserves, worst-case scenarios and ward caps (read-only)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..config import settings
from ..db import get_db
from ..deps import User, current_user, require_insurer
from ..services import hf_models

router = APIRouter()
PILOT = 2000  # merchants in the proposed 60-day pilot
RP = '%"replay": true%'  # payouts from historical replays = stress tests, not live claims


def insurer_user(user: User = Depends(current_user)) -> User:
    return require_insurer(user)


@router.get("/v1/insurer/overview")
def overview(user: User = Depends(insurer_user)):
    db = get_db()
    cap = int(settings.per_event_ward_cap_paise)
    wards = db.all("select code, name, flood_risk, trigger_freq_per_year from wards order by code")
    pol = db.all("""select m.ward_code, count(*) as n, coalesce(sum(p.daily_cover_paise), 0) as daily,
                    coalesce(sum(p.daily_cover_paise * (p.max_days - coalesce(p.days_used, 0))), 0) as annual,
                    coalesce(sum(p.premium_daily_paise), 0) as prem_day
                    from policies p join merchants m on m.id = p.merchant_id where p.status = 'active' group by m.ward_code""")
    prem = db.all("""select m.ward_code, coalesce(sum(r.amount_paise), 0) as s from premiums r join policies p on p.id = r.policy_id
                     join merchants m on m.id = p.merchant_id where r.status <> 'failed' group by m.ward_code""")
    pay = db.all("""select m.ward_code, count(*) as n, coalesce(sum(y.amount_paise), 0) as s, coalesce(sum(y.emi_covered_paise), 0) as e
                    from payouts y join merchants m on m.id = y.merchant_id where cast(y.calc as text) not like :rp group by m.ward_code""", {"rp": RP})
    rep = db.one("""select count(*) as n, coalesce(sum(y.amount_paise), 0) as s, count(distinct y.trigger_id) as t
                    from payouts y where not (cast(y.calc as text) not like :rp)""", {"rp": RP})
    P = {r["ward_code"]: r for r in pol}
    PR = {r["ward_code"]: int(r["s"]) for r in prem}
    PY = {r["ward_code"]: r for r in pay}
    rows = []
    for w in wards:
        c = w["code"]
        p = P.get(c) or {}
        daily = int(p.get("daily") or 0)
        nc = None
        try:
            nc = hf_models.nowcast(c)
        except Exception:  # noqa: BLE001
            pass
        prob = float((nc or {}).get("rain_trigger_prob") or 0)
        premiums, paid = PR.get(c, 0), int((PY.get(c) or {}).get("s") or 0)
        rows.append({"ward_code": c, "ward_name": w["name"], "policies": int(p.get("n") or 0), "event_exposure_paise": daily,
                     "annual_exposure_paise": int(p.get("annual") or 0), "premium_per_day_paise": int(p.get("prem_day") or 0),
                     "premiums_paise": premiums, "payouts_paise": paid, "payouts": int((PY.get(c) or {}).get("n") or 0),
                     "emi_covered_paise": int((PY.get(c) or {}).get("e") or 0),
                     "loss_ratio": round(paid / premiums, 4) if premiums else None,
                     "cap_paise": cap, "cap_used": round(min(1.0, daily / cap), 6) if cap else None,
                     "tomorrow_rain_prob": prob, "expected_loss_tomorrow_paise": int(prob * min(daily, cap)),
                     "flood_risk": w["flood_risk"], "trigger_freq_per_year": w["trigger_freq_per_year"]})
    tot = lambda k: sum(r[k] for r in rows)  # noqa: E731
    n_pol = tot("policies")
    premiums, paid = tot("premiums_paise"), tot("payouts_paise")
    capped = sorted((min(r["event_exposure_paise"], cap) for r in rows), reverse=True)
    scale = PILOT / n_pol if n_pol else 0

    # real worst days: most wards over the payout threshold on the same day (2003 onwards)
    worst = db.all("""select date, count(*) as n from weather_daily where precip_mm >= 115.6 group by date
                      order by count(*) desc, date desc limit 3""")
    by = {r["ward_code"]: min(r["event_exposure_paise"], cap) for r in rows}
    real = []
    for d in worst:
        ws = [r["ward_code"] for r in db.all("select ward_code from weather_daily where date = :d and precip_mm >= 115.6", {"d": d["date"]})]
        loss = sum(by.get(x, 0) for x in ws)
        real.append({"date": str(d["date"])[:10], "wards": ws, "loss_paise": loss, "pilot_loss_paise": int(loss * scale)})
    scenarios = [{"name": f"Storm hits {k} ward{'s' if k > 1 else ''}", "wards": k, "loss_paise": sum(capped[:k]),
                  "pilot_loss_paise": int(sum(capped[:k]) * scale)} for k in (1, 3, len(capped))]
    month = db.all("""select substr(cast(r.date as text), 1, 7) as m, sum(r.amount_paise) as s from premiums r
                      group by substr(cast(r.date as text), 1, 7) order by m desc limit 12""")
    mpay = db.all("""select substr(cast(t.date as text), 1, 7) as m, sum(y.amount_paise) as s from payouts y join triggers t on t.id = y.trigger_id
                     where cast(y.calc as text) not like :rp group by substr(cast(t.date as text), 1, 7)""", {"rp": RP})
    MP = {r["m"]: int(r["s"]) for r in mpay}
    monthly = [{"month": r["m"], "premiums_paise": int(r["s"]), "payouts_paise": MP.get(r["m"], 0)} for r in reversed(month)]
    recent = db.all("""select y.id, y.amount_paise, y.emi_covered_paise, y.chain_signature, t.date, t.ward_code, m.display_name,
                       (cast(y.calc as text) not like :rp) as live
                       from payouts y join triggers t on t.id = y.trigger_id join merchants m on m.id = y.merchant_id
                       order by y.created_at desc limit 8""", {"rp": RP})
    return {
        "portfolio": {"policies": n_pol, "event_exposure_paise": tot("event_exposure_paise"), "annual_exposure_paise": tot("annual_exposure_paise"),
                      "premiums_paise": premiums, "payouts_paise": paid, "reserve_paise": premiums - paid,
                      "loss_ratio": round(paid / premiums, 4) if premiums else None, "premium_per_day_paise": tot("premium_per_day_paise"),
                      "expected_loss_tomorrow_paise": tot("expected_loss_tomorrow_paise"), "emi_covered_paise": tot("emi_covered_paise"),
                      "per_event_ward_cap_paise": cap, "pilot_merchants": PILOT, "pilot_scale": round(scale, 2),
                      "stress_test_payouts": int(rep["n"] or 0), "stress_test_paise": int(rep["s"] or 0), "stress_test_events": int(rep["t"] or 0)},
        "wards": rows, "scenarios": scenarios, "worst_real_days": real, "monthly": monthly,
        "recent_payouts": [{**r, "date": str(r["date"])[:10], "on_chain": bool(r.get("chain_signature"))} for r in recent],
        "simulated": True,
    }
