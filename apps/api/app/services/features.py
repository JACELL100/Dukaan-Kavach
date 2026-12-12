"""Forecaster features, shared by ml/03_train_forecaster.py and the API (plan 7.2).

Counterfactual model: NO same-day weather features. All merchant statistics use history up to D-1.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

CATEGORIES = ["kirana", "chemist", "bakery_sweets", "tea_snacks", "mobile_recharge"]
WARD_CODES = ["L", "FN", "GN", "KE", "MW", "PN"]
FEST_WORDS = ("diwali", "deepavali", "ganesh", "id-ul", "eid", "bakrid", "dussehra", "navratri", "holi",
              "christmas", "gudi", "janmashtami")

FEATURES = (["dow", "dom", "month", "payday", "holiday", "days_to_fest", "days_after_fest",
             "m28_mean", "m28_median", "same_wd_mean4", "cv28", "lag7", "lag14", "lag28", "m7_mean", "trend_ratio"]
            + [f"cat_{c}" for c in CATEGORIES] + [f"ward_{w}" for w in WARD_CODES])


def holiday_tables(years) -> tuple[set, list]:
    import holidays as hol
    h = hol.India(years=list(years), subdiv="MH")
    all_days = set(h.keys())
    fest = sorted(d for d, n in h.items() if any(w in n.lower() for w in FEST_WORDS))
    return all_days, fest


def _fest_distances(dates: pd.Series, fest: list) -> tuple[np.ndarray, np.ndarray]:
    f = np.array([np.datetime64(d) for d in fest], dtype="datetime64[D]")
    d = dates.values.astype("datetime64[D]")
    pos = np.searchsorted(f, d)
    nxt = np.where(pos < len(f), (f[np.minimum(pos, len(f) - 1)] - d).astype(int), 60)
    prv = np.where(pos > 0, (d - f[np.maximum(pos - 1, 0)]).astype(int), 60)
    return np.clip(nxt, 0, 30), np.clip(prv, 0, 30)


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """df: merchant_id, date (datetime64), amount_paise, category, ward_code. Must contain >= 28 days of history
    before the rows to be predicted. Rows to predict may have amount_paise = NaN (future)."""
    df = df.sort_values(["merchant_id", "date"]).copy()
    df["date"] = pd.to_datetime(df["date"])
    g = df.groupby("merchant_id")["amount_paise"]
    s1 = g.shift(1)
    df["lag7"] = g.shift(7)
    df["lag14"] = g.shift(14)
    df["lag28"] = g.shift(28)
    grp = s1.groupby(df["merchant_id"])
    df["m28_mean"] = grp.transform(lambda x: x.rolling(28, min_periods=14).mean())
    df["m28_median"] = grp.transform(lambda x: x.rolling(28, min_periods=14).median())
    df["m7_mean"] = grp.transform(lambda x: x.rolling(7, min_periods=4).mean())
    m28_std = grp.transform(lambda x: x.rolling(28, min_periods=14).std())
    df["cv28"] = m28_std / df["m28_mean"].replace(0, np.nan)
    df["same_wd_mean4"] = pd.concat([g.shift(k) for k in (7, 14, 21, 28)], axis=1).mean(axis=1)
    df["trend_ratio"] = df["m7_mean"] / df["m28_mean"].replace(0, np.nan)
    df["dow"] = df["date"].dt.dayofweek
    df["dom"] = df["date"].dt.day
    df["month"] = df["date"].dt.month
    df["payday"] = (df["dom"] <= 7).astype(int)
    years = range(df["date"].dt.year.min() - 1, df["date"].dt.year.max() + 2)
    hol_days, fest = holiday_tables(years)
    df["holiday"] = df["date"].dt.date.isin(hol_days).astype(int)
    df["days_to_fest"], df["days_after_fest"] = _fest_distances(df["date"], fest)
    for c in CATEGORIES:
        df[f"cat_{c}"] = (df["category"] == c).astype(int)
    for w in WARD_CODES:
        df[f"ward_{w}"] = (df["ward_code"] == w).astype(int)
    for col in ("lag7", "lag14", "lag28", "m28_mean", "m28_median", "m7_mean", "same_wd_mean4"):
        df[col] = np.log1p(df[col].clip(lower=0))
    return df


def model_version_for(d: date, suffix: str = "a") -> str:
    return f"fc-{d.isoformat()}-{suffix}"
