"""Lender simulation (plan 9.3 /ops/lender). SIMULATED sales + REAL weather.

For each ward, every merchant is offered a daily-EMI loan (EMI = 6% of median daily sales). Over the last 365 days
an EMI auto-debit bounces when that day's sales < 3x EMI. With Kavach, on trigger days (real rain >= 115.6 mm) the
payout pays the EMI, so those bounces disappear. Default probability = 1 - exp(-0.9 * bounces_per_month).
A lender approves when default probability <= cutoff; expected loss = mean PD of approved x LGD (0.65).
"""
from __future__ import annotations

import math
import time
from datetime import date, timedelta

from ..db import get_db
from . import runtime

LGD, EMI_SHARE, CUTOFF = 0.65, 0.06, 0.08
_cache: tuple[float, dict] | None = None


def _pd(bounces: int, days: int) -> float:
    per_month = bounces / max(days, 1) * 30
    return 1 - math.exp(-0.9 * per_month)


def compute() -> dict:
    global _cache
    if _cache and _cache[0] > time.time():
        return _cache[1]
    db = get_db()
    end = db.scalar("select max(date) as d from daily_sales") or date.today().isoformat()
    start = (date.fromisoformat(str(end)[:10]) - timedelta(days=365)).isoformat()
    wards = db.all("select code, name, flood_risk from wards order by code")
    trig = {(r["ward_code"], str(r["date"])[:10]) for r in db.all(
        "select ward_code, date from weather_daily where date > :s and precip_mm >= :t", {"s": start, "t": runtime.RAIN_MM})}
    rows = db.all("select m.ward_code, s.merchant_id, s.date, s.amount_paise from daily_sales s join merchants m "
                  "on m.id = s.merchant_id where s.date > :s", {"s": start})
    by_m: dict[str, list] = {}
    for r in rows:
        by_m.setdefault(r["merchant_id"], []).append(r)
    per_ward: dict[str, dict[str, list[float]]] = {w["code"]: {"without": [], "with": [], "b0": [], "b1": []} for w in wards}
    for mid, rs in by_m.items():
        amts = sorted(x["amount_paise"] for x in rs)
        emi = EMI_SHARE * amts[len(amts) // 2]
        w = rs[0]["ward_code"]
        b0 = sum(1 for x in rs if x["amount_paise"] < 3 * emi)
        b1 = sum(1 for x in rs if x["amount_paise"] < 3 * emi and (w, str(x["date"])[:10]) not in trig)
        per_ward[w]["without"].append(_pd(b0, len(rs)))
        per_ward[w]["with"].append(_pd(b1, len(rs)))
        per_ward[w]["b0"].append(b0 / len(rs))
        per_ward[w]["b1"].append(b1 / len(rs))

    def summarize(pds: list[float], bounces: list[float], cutoff: float) -> dict:
        appr = [p for p in pds if p <= cutoff]
        return {"approval_rate": round(len(appr) / len(pds), 4) if pds else None,
                "expected_loss_rate": round(sum(appr) / len(appr) * LGD, 4) if appr else None,
                "bounce_rate": round(sum(bounces) / len(bounces), 4) if bounces else None}

    out_w = []
    for w in wards:
        d = per_ward[w["code"]]
        out_w.append({"ward_code": w["code"], "name": w["name"], "flood_risk": w["flood_risk"],
                      "flood_prone": (w["flood_risk"] or 0) >= 0.85,
                      "trigger_days_365": sum(1 for k in trig if k[0] == w["code"]),
                      "without_kavach": summarize(d["without"], d["b0"], CUTOFF),
                      "with_kavach": summarize(d["with"], d["b1"], CUTOFF)})
    allw = [p for w in per_ward.values() for p in w["without"]]
    allk = [p for w in per_ward.values() for p in w["with"]]
    curve = [{"score_cutoff": c, "approval_without": round(sum(p <= c for p in allw) / len(allw), 4) if allw else None,
              "approval_with": round(sum(p <= c for p in allk) / len(allk), 4) if allk else None}
             for c in (0.01, 0.02, 0.04, 0.06, 0.08, 0.10, 0.15, 0.20, 0.30)]
    res = {"simulated": True, "period": {"start": start, "end": str(end)[:10]}, "cutoff": CUTOFF, "wards": out_w,
           "curve": curve,
           "assumptions": [f"EMI = {int(EMI_SHARE * 100)}% of the merchant's median daily sales (simulated)",
                           "EMI bounces when that day's sales are below 3x EMI",
                           "With Kavach, EMIs on real trigger days (rain >= 115.6 mm, Open-Meteo) are paid by the payout",
                           "PD = 1 - exp(-0.9 x bounces per month); LGD = 65%"]}
    _cache = (time.time() + 600, res)
    return res
