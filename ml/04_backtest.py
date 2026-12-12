"""Backtest over the real-weather period (plan 12 / 9.3 /ops/backtest). Writes ml/artifacts/backtest.json.

- Trigger days per ward from REAL Open-Meteo weather (IMD thresholds).
- Area signal (ALR >= 0.30, robust z >= 3, n >= 20) precision/recall against the simulator's ground truth
  (area_drop_true >= 0.30). Sales are SIMULATED; weather is real.
- Portfolio economics if every simulated merchant had held the quoted policy: premiums vs payouts, both modes.
Run after 03 and 05.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from common import ART, DATA, SALES_START, WARDS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from app.services import pricing  # noqa: E402

ALR_T, Z_T, N_T, TRUTH_T = 0.30, 3.0, 20, 0.30


def prf(pred: pd.Series, truth: pd.Series) -> dict:
    tp = int((pred & truth).sum())
    fp = int((pred & ~truth).sum())
    fn = int((~pred & truth).sum())
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f1 = 2 * p * r / (p + r) if p and r else None
    return {"tp": tp, "fp": fp, "fn": fn, "precision": None if p is None else round(p, 4),
            "recall": None if r is None else round(r, 4), "f1": None if f1 is None else round(f1, 4)}


def main() -> None:
    metrics = json.loads((ART / "metrics.json").read_text())
    tables = json.loads((ART / "pricing_tables.json").read_text())
    lm = joblib.load(ART / "loss_model.joblib")["model"]
    area = pd.read_parquet(DATA / "area_daily.parquet")
    truth = pd.read_parquet(DATA / "area_truth.parquet")
    trig = pd.read_parquet(DATA / "trigger_days.parquet")
    for d in (area, truth, trig):
        d["date"] = pd.to_datetime(d["date"])
    df = area.merge(truth[["ward_code", "date", "area_drop_true"]], on=["ward_code", "date"]).merge(
        trig[["ward_code", "date", "trigger", "rain_vh", "heat"]], on=["ward_code", "date"])
    df = df[df.date >= pd.Timestamp(SALES_START)]
    df["area_fired"] = (df.alr >= ALR_T) & (df.z >= Z_T) & (df.n >= N_T)
    df["truth"] = df.area_drop_true >= TRUTH_T
    df["index_fired"] = df.trigger.astype(bool)
    df["dual_fired"] = df.index_fired & df.area_fired
    df["alr_pred"] = np.clip(lm.predict(df[["precip_mm", "apparent_tmax_c", "prev_precip"]].fillna(0).to_numpy()), 0, 0.95)

    sales = pd.read_parquet(DATA / "daily_sales.parquet")
    sales["date"] = pd.to_datetime(sales["date"])
    mer = pd.read_parquet(DATA / "merchants.parquet")
    # each merchant's baseline = median of non-zero sales in its first 180 days (what a quote would have used)
    first = sales[sales.date < pd.Timestamp(SALES_START) + pd.Timedelta(days=180)]
    base = first[first.amount_paise > 0].groupby("merchant_id").amount_paise.median()
    n_years = (df.date.max() - df.date.min()).days / 365.25
    wards_out, ports = [], {"weather_only": [0, 0], "dual": [0, 0]}
    for code, g in df.groupby("ward_code"):
        tw = tables["wards"][code]
        ms = mer[mer.ward_code == code]
        prem_total = 0
        pay = {"weather_only": 0, "dual": 0}
        for _, r in ms.iterrows():
            b = int(base.get(r.id, 0))
            if b <= 0:
                continue
            q = pricing.quote(b, tw["lambda"], tw["alr_samples"])
            prem_total += q["premium_daily_paise"] * len(g)
            for mode, col, alr_col in (("weather_only", "index_fired", "alr_pred"), ("dual", "dual_fired", "alr")):
                days = g[g[col]]
                used = {}
                for d, a in zip(days.date, days[alr_col]):
                    if used.get(d.year, 0) >= q["max_days"]:
                        continue
                    amt = min(q["daily_cover_paise"], b * max(0.0, a))
                    amt = int(amt // 1000 * 1000)  # floor to Rs 10
                    if amt > 0:
                        used[d.year] = used.get(d.year, 0) + 1
                        pay[mode] += amt
        for mode in ports:
            ports[mode][0] += prem_total
            ports[mode][1] += pay[mode]
        sig = prf(g.area_fired, g.truth)
        idx = prf(g.index_fired, g.truth)
        wards_out.append({"ward_code": code, "name": WARDS[code][1], "merchants": int(len(ms)),
                          "trigger_days": int(g.index_fired.sum()),
                          "trigger_days_per_year": round(float(g.index_fired.sum() / n_years), 2),
                          "lambda_era5": tw["lambda"], "area_signal_days": int(g.area_fired.sum()),
                          "truth_disruption_days": int(g.truth.sum()),
                          "precision": sig["precision"], "recall": sig["recall"],
                          "index_precision": idx["precision"], "index_recall": idx["recall"],
                          "premiums_paise": int(prem_total), "payouts_paise": pay["weather_only"],
                          "payouts_dual_paise": pay["dual"],
                          "loss_ratio": round(pay["weather_only"] / prem_total, 4) if prem_total else None,
                          "loss_ratio_dual": round(pay["dual"] / prem_total, 4) if prem_total else None})
    td = df[df.index_fired | df.area_fired | df.truth].sort_values("date")
    out = {"generated_at": datetime.now(timezone.utc).isoformat(),
           "period": {"start": df.date.min().date().isoformat(), "end": df.date.max().date().isoformat(),
                      "years": round(n_years, 2)},
           "model_version": metrics["model_version"],
           "forecaster": {k: metrics[k] for k in ("wape", "mape", "p10_p90_coverage", "holdout_days",
                                                   "wape_naive_same_weekday")},
           "loss_model": metrics.get("loss_model"),
           "thresholds": {"alr": ALR_T, "z": Z_T, "min_merchants": N_T, "truth_drop": TRUTH_T,
                          "rain_mm": tables["thresholds"]["rain_mm"]},
           "area_signal": prf(df.area_fired, df.truth),
           "index_trigger": prf(df.index_fired, df.truth),
           "dual_trigger": prf(df.dual_fired, df.truth),
           "wards": wards_out,
           "portfolio": {m: {"premiums_paise": int(v[0]), "payouts_paise": int(v[1]),
                             "loss_ratio": round(v[1] / v[0], 4) if v[0] else None} for m, v in ports.items()},
           "trigger_days": [{"date": d.date().isoformat(), "ward_code": c, "precip_mm": round(float(p), 1),
                             "alr_actual": round(float(a), 4), "alr_pred": round(float(ap), 4), "z": round(float(z), 2),
                             "index_fired": bool(i), "area_fired": bool(af), "truth": bool(t)}
                            for d, c, p, a, ap, z, i, af, t in td[["date", "ward_code", "precip_mm", "alr", "alr_pred",
                                                                    "z", "index_fired", "area_fired", "truth"]]
                            .itertuples(index=False)],
           "simulated_sales": True,
           "notes": "Weather is real (Open-Meteo/ERA5). Merchant sales are simulated from that weather; "
                    "precision/recall is against the simulator's ground truth."}
    out["portfolio"]["loss_ratio"] = out["portfolio"]["weather_only"]["loss_ratio"]
    (ART / "backtest.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({"area_signal": out["area_signal"], "index": out["index_trigger"], "dual": out["dual_trigger"],
                      "portfolio": out["portfolio"]}, indent=1))
    for w in wards_out:
        print(w["ward_code"], "trig", w["trigger_days"], "P", w["precision"], "R", w["recall"], "LR", w["loss_ratio"])


if __name__ == "__main__":
    main()
