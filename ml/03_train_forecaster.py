"""Train the counterfactual income forecaster (plan 7.2) and the weather->ALR loss model (plan 7.4).

Writes ml/artifacts/: forecaster.joblib, loss_model.joblib, metrics.json, area_stats.json,
and ml/data/: forecasts.parquet (last 400 days), area_daily.parquet (ward-day ALR history).
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score

from common import ART, DATA, RAIN_HEAVY, SEED

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from app.services.features import FEATURES, build_features, model_version_for  # noqa: E402

HOLDOUT_DAYS = 60


def main() -> None:
    sales = pd.read_parquet(DATA / "daily_sales.parquet")
    m = pd.read_parquet(DATA / "merchants.parquet")[["id", "category", "ward_code"]].rename(columns={"id": "merchant_id"})
    df = sales.merge(m, on="merchant_id")
    df["date"] = pd.to_datetime(df["date"])
    w = pd.read_parquet(DATA / "weather_daily.parquet")
    w["date"] = pd.to_datetime(w["date"])
    w = w.sort_values(["ward_code", "date"])
    w["prev_precip"] = w.groupby("ward_code").precip_mm.shift(1).fillna(0)
    df = df.merge(w[["ward_code", "date", "precip_mm", "apparent_tmax_c", "prev_precip"]], on=["ward_code", "date"], how="left")

    print("building features ...")
    f = build_features(df)
    f = f.dropna(subset=["m28_mean", "lag28"])
    # "Disruption-free" days, decided ONLY from real weather (not from sales): no heavy rain today or yesterday
    # and no extreme heat. Closures are idiosyncratic and excluded from training.
    clean = (f.precip_mm < RAIN_HEAVY) & (f.prev_precip < RAIN_HEAVY) & (f.apparent_tmax_c < 41) & (f.amount_paise > 0)
    cutoff = f.date.max() - pd.Timedelta(days=HOLDOUT_DAYS)
    tr = f[clean & (f.date <= cutoff)]
    te = f[clean & (f.date > cutoff)]
    y = np.log1p(tr.amount_paise)
    print(f"train rows={len(tr):,} holdout rows={len(te):,}")
    params = dict(n_estimators=600, learning_rate=0.04, num_leaves=63, min_child_samples=40, subsample=0.8,
                  subsample_freq=1, colsample_bytree=0.8, random_state=SEED, verbose=-1)
    med = lgb.LGBMRegressor(objective="regression", **params).fit(tr[FEATURES], y)
    p10 = lgb.LGBMRegressor(objective="quantile", alpha=0.1, **params).fit(tr[FEATURES], y)
    p90 = lgb.LGBMRegressor(objective="quantile", alpha=0.9, **params).fit(tr[FEATURES], y)

    pred = np.expm1(med.predict(te[FEATURES]))
    lo = np.expm1(p10.predict(te[FEATURES]))
    hi = np.expm1(p90.predict(te[FEATURES]))
    act = te.amount_paise.to_numpy(dtype=float)
    wape = float(np.abs(act - pred).sum() / act.sum())
    mape = float(np.mean(np.abs(act - pred) / np.maximum(act, 1)))
    cov = float(np.mean((act >= lo) & (act <= hi)))
    # naive baseline for context: same-weekday mean of last 4 weeks
    naive = np.expm1(te.same_wd_mean4.to_numpy())
    wape_naive = float(np.abs(act - naive).sum() / act.sum())
    today = date.today()
    version = model_version_for(today)
    metrics = {"model_version": version, "trained_at": datetime.now(timezone.utc).isoformat(),
               "holdout_days": HOLDOUT_DAYS, "holdout_rows": int(len(te)), "train_rows": int(len(tr)),
               "wape": round(wape, 4), "mape": round(mape, 4), "p10_p90_coverage": round(cov, 4),
               "wape_naive_same_weekday": round(wape_naive, 4), "target_wape": 0.15, "ci_fail_wape": 0.20,
               "features": FEATURES, "simulated_sales": True}
    print(json.dumps({k: metrics[k] for k in ("wape", "mape", "p10_p90_coverage", "wape_naive_same_weekday")}))
    joblib.dump({"median": med, "p10": p10, "p90": p90, "features": FEATURES, "model_version": version},
                ART / "forecaster.joblib", compress=3)

    # ---------- counterfactual predictions for ALL days (incl. disrupted) -> ALR history
    f["expected"] = np.expm1(med.predict(f[FEATURES]))
    f["p10"] = np.expm1(p10.predict(f[FEATURES]))
    f["p90"] = np.expm1(p90.predict(f[FEATURES]))
    valid = f[f.amount_paise.notna()]
    area = valid.groupby(["ward_code", "date"]).agg(actual=("amount_paise", "sum"), expected=("expected", "sum"),
                                                  n=("merchant_id", "nunique"), precip_mm=("precip_mm", "first"),
                                                  apparent_tmax_c=("apparent_tmax_c", "first"),
                                                  prev_precip=("prev_precip", "first")).reset_index()
    area["alr"] = 1 - area.actual / area.expected
    stats = {}
    for code, g in area.groupby("ward_code"):
        base = g[(g.precip_mm < RAIN_HEAVY) & (g.prev_precip < RAIN_HEAVY)].alr
        medv = float(base.median())
        mad = float((base - medv).abs().median() * 1.4826)
        stats[code] = {"median": medv, "mad": max(mad, 1e-3), "n_days": int(len(base))}
    area["z"] = [(a - stats[c]["median"]) / stats[c]["mad"] for a, c in zip(area.alr, area.ward_code)]
    area.to_parquet(DATA / "area_daily.parquet", index=False)
    (ART / "area_stats.json").write_text(json.dumps(stats, indent=1))

    keep = f[f.date > f.date.max() - pd.Timedelta(days=400)]
    fc = pd.DataFrame({"merchant_id": keep.merchant_id, "date": keep.date.dt.date,
                       "expected_paise": keep.expected.round().astype("int64"),
                       "p10_paise": keep.p10.round().astype("int64"), "p90_paise": keep.p90.round().astype("int64"),
                       "model_version": version})
    fc.to_parquet(DATA / "forecasts.parquet", index=False)

    # ---------- loss model: area ALR from real weather (plan 7.4)
    X = area[["precip_mm", "apparent_tmax_c", "prev_precip"]].fillna(0).to_numpy()
    yv = area.alr.clip(-0.5, 1).to_numpy()
    order = np.argsort(area.date.to_numpy())
    cut = int(len(order) * 0.8)
    lm = GradientBoostingRegressor(n_estimators=300, max_depth=3, learning_rate=0.05, random_state=SEED)
    lm.fit(X[order[:cut]], yv[order[:cut]])
    pv = lm.predict(X[order[cut:]])
    heavy = X[order[cut:], 0] >= RAIN_HEAVY
    lm_metrics = {"mae": round(float(mean_absolute_error(yv[order[cut:]], pv)), 4),
                  "r2": round(float(r2_score(yv[order[cut:]], pv)), 4),
                  "mae_heavy_rain_days": round(float(mean_absolute_error(yv[order[cut:]][heavy], pv[heavy])), 4)
                  if heavy.any() else None, "n_train": cut, "n_test": int(len(order) - cut)}
    lm.fit(X, yv)
    joblib.dump({"model": lm, "inputs": ["precip_mm", "apparent_tmax_c", "prev_precip"]}, ART / "loss_model.joblib")
    metrics["loss_model"] = lm_metrics
    (ART / "metrics.json").write_text(json.dumps(metrics, indent=1))
    print("loss model:", lm_metrics)
    print("model_version:", version)


if __name__ == "__main__":
    main()
