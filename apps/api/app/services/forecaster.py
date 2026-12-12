"""Counterfactual income forecaster at serving time (plan 7.2). Reads stored forecasts first; computes and stores
missing ones from the trained LightGBM artifact using sales history up to D-1."""
from __future__ import annotations

from datetime import date, timedelta

from ..db import get_db
from . import artifacts


def _as_date(d) -> date:
    return d if isinstance(d, date) else date.fromisoformat(str(d)[:10])


def expected(merchant_ids: list[str], d, store: bool = True) -> dict[str, dict]:
    """-> {merchant_id: {"expected_paise","p10_paise","p90_paise"}} for date d."""
    d = _as_date(d)
    if not merchant_ids:
        return {}
    db = get_db()
    mv = artifacts.model_version()
    ids = list(dict.fromkeys(merchant_ids))
    out: dict[str, dict] = {}
    for i in range(0, len(ids), 400):
        chunk = ids[i:i + 400]
        ph = ", ".join(f":m{j}" for j in range(len(chunk)))
        rows = db.all(f"select merchant_id, expected_paise, p10_paise, p90_paise from forecasts "
                      f"where date = :d and model_version = :mv and merchant_id in ({ph})",
                      {"d": d.isoformat(), "mv": mv, **{f"m{j}": m for j, m in enumerate(chunk)}})
        for r in rows:
            out[r["merchant_id"]] = r
    missing = [m for m in ids if m not in out]
    if missing:
        out.update(_compute(missing, d, store))
    return out


def _compute(merchant_ids: list[str], d: date, store: bool) -> dict[str, dict]:
    import numpy as np
    import pandas as pd

    from .features import build_features
    art = artifacts.load_joblib("forecaster.joblib")
    db = get_db()
    if art is None:
        return {}
    start = (d - timedelta(days=42)).isoformat()
    res: dict[str, dict] = {}
    for i in range(0, len(merchant_ids), 400):
        chunk = merchant_ids[i:i + 400]
        ph = ", ".join(f":m{j}" for j in range(len(chunk)))
        p = {"s": start, "d": d.isoformat(), **{f"m{j}": m for j, m in enumerate(chunk)}}
        hist = pd.DataFrame(db.all(
            f"select s.merchant_id, s.date, s.amount_paise from daily_sales s where s.date >= :s and s.date < :d "
            f"and s.merchant_id in ({ph})", p))
        meta = pd.DataFrame(db.all(f"select id as merchant_id, category, ward_code from merchants where id in ({ph})", p))
        if meta.empty:
            continue
        target = meta.assign(date=d.isoformat(), amount_paise=np.nan)
        df = pd.concat([hist.merge(meta, on="merchant_id"), target], ignore_index=True) if not hist.empty else target
        df["amount_paise"] = df["amount_paise"].astype(float)
        f = build_features(df)
        f = f[f["date"] == pd.Timestamp(d)]
        X = f[art["features"]]
        med = np.expm1(art["median"].predict(X))
        lo = np.expm1(art["p10"].predict(X))
        hi = np.expm1(art["p90"].predict(X))
        for mid, a, b, c in zip(f.merchant_id, med, lo, hi):
            if np.isnan(a):
                continue
            res[mid] = {"merchant_id": mid, "expected_paise": int(round(a)), "p10_paise": int(round(b)),
                        "p90_paise": int(round(c))}
    if store and res:
        mv = artifacts.model_version()
        db.bulk_insert("forecasts", ["merchant_id", "date", "expected_paise", "p10_paise", "p90_paise", "model_version"],
                       [(m, d.isoformat(), r["expected_paise"], r["p10_paise"], r["p90_paise"], mv) for m, r in res.items()],
                       "merchant_id, date, model_version", ["expected_paise", "p10_paise", "p90_paise"])
    return res


def baseline(merchant_id: str, as_of=None) -> int:
    """Typical-day counterfactual: median of the merchant's forecasts over the last 28 days (plan 7.5 step 2)."""
    db = get_db()
    as_of = _as_date(as_of or date.today())
    rows = db.all("select expected_paise from forecasts where merchant_id = :m and model_version = :mv and date < :d "
                  "order by date desc limit 28", {"m": merchant_id, "mv": artifacts.model_version(),
                                                   "d": as_of.isoformat()})
    vals = sorted(r["expected_paise"] for r in rows)
    if not vals:
        rows = db.all("select amount_paise from daily_sales where merchant_id = :m and amount_paise > 0 "
                      "order by date desc limit 28", {"m": merchant_id})
        vals = sorted(r["amount_paise"] for r in rows)
    return int(vals[len(vals) // 2]) if vals else 0
