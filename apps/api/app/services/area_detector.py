"""Area disruption detector (plan 7.3): ALR = 1 - sum(actual)/sum(expected); robust z vs the ward's own history."""
from __future__ import annotations

from datetime import date

from ..db import get_db
from . import artifacts, forecaster

ALR_T, Z_T, N_T = 0.30, 3.0, 20


def alr(actual: float, expected: float) -> float | None:
    if expected <= 0:
        return None
    return 1.0 - actual / expected


def robust_z(value: float, median: float, mad: float) -> float:
    return (value - median) / max(mad, 1e-3)


def fires(alr_v: float | None, z: float | None, n: int) -> bool:
    return alr_v is not None and z is not None and alr_v >= ALR_T and z >= Z_T and n >= N_T


def ward_day(ward: str, d) -> dict:
    """Daily area signal from daily_sales (historical days) or hourly_sales (today, intra-day)."""
    d = d if isinstance(d, date) else date.fromisoformat(str(d)[:10])
    db = get_db()
    rows = db.all("select s.merchant_id, s.amount_paise from daily_sales s join merchants m on m.id = s.merchant_id "
                  "where m.ward_code = :w and s.date = :d", {"w": ward, "d": d.isoformat()})
    actual = {r["merchant_id"]: r["amount_paise"] for r in rows}
    intraday = False
    if not actual:
        return {"ward_code": ward, "date": d.isoformat(), "n": 0, "alr": None, "z": None, "fired": False,
                "expected_paise": 0, "actual_paise": 0, "intraday": intraday, "merchants": []}
    exp = forecaster.expected(list(actual), d)
    both = [m for m in actual if m in exp]
    se = sum(exp[m]["expected_paise"] for m in both)
    sa = sum(actual[m] for m in both)
    a = alr(sa, se)
    st = artifacts.area_stats(ward)
    z = None if a is None else robust_z(a, st["median"], st["mad"])
    return {"ward_code": ward, "date": d.isoformat(), "n": len(both), "alr": a, "z": z, "fired": fires(a, z, len(both)),
            "expected_paise": int(se), "actual_paise": int(sa), "intraday": intraday,
            "merchants": [{"merchant_id": m, "expected_paise": exp[m]["expected_paise"], "actual_paise": actual[m]}
                          for m in both]}


def predicted_alr(precip_mm: float, apparent_tmax_c: float, prev_precip_mm: float) -> float:
    """Loss model (plan 7.4) used in weather_only mode."""
    lm = artifacts.load_joblib("loss_model.joblib")
    if lm is None:
        from .simcore import area_drop
        return float(area_drop(precip_mm, apparent_tmax_c, prev_precip_mm))
    v = float(lm["model"].predict([[precip_mm or 0, apparent_tmax_c or 30, prev_precip_mm or 0]])[0])
    return max(0.0, min(0.95, v))
