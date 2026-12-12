"""Per-ward pricing tables from 20+ years of REAL ERA5 daily weather (Open-Meteo archive), plan 7.5.

lambda = expected trigger days / year (IMD very heavy rain >= 115.6 mm, or IMD heatwave rule).
ALR samples on historical trigger days come from the loss model (fitted on weather -> simulated area ALR).
Also derives ward flood_risk / heat_risk (heavy-rain frequency, GloFAS discharge, OSM-point elevation).
Writes ml/artifacts/pricing_tables.json
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd

from common import ART, DATA, ERA5_START, HEAT_ABS, HEAT_ANOM, HEAT_MIN, RAIN_HEAVY, RAIN_VERY_HEAVY, WARDS


def main() -> None:
    w = pd.read_parquet(DATA / "weather_daily.parquet")
    w["date"] = pd.to_datetime(w["date"])
    w = w.sort_values(["ward_code", "date"])
    w["prev_precip"] = w.groupby("ward_code").precip_mm.shift(1).fillna(0)
    w["doy"] = w.date.dt.dayofyear
    # heat "normal" = 2003-2022 day-of-year climatology of tmax (+-7 day window)
    base = w[w.date.dt.year <= 2022]
    clim = {}
    for code, g in base.groupby("ward_code"):
        s = g.groupby("doy").tmax_c.mean().reindex(range(1, 367)).interpolate().bfill().ffill()
        clim[code] = s.rolling(15, center=True, min_periods=1).mean()
    w["tmax_normal"] = [clim[c].get(d, np.nan) for c, d in zip(w.ward_code, w.doy)]
    w["heat"] = (w.tmax_c >= HEAT_ABS) | ((w.tmax_c >= HEAT_MIN) & (w.tmax_c - w.tmax_normal >= HEAT_ANOM))
    w["rain_vh"] = w.precip_mm >= RAIN_VERY_HEAVY
    w["trigger"] = w.rain_vh | w.heat
    w[["ward_code", "date", "precip_mm", "tmax_c", "tmax_normal", "apparent_tmax_c", "prev_precip", "heat", "rain_vh",
       "trigger"]].to_parquet(DATA / "trigger_days.parquet", index=False)
    lm = joblib.load(ART / "loss_model.joblib")["model"]
    shops = pd.read_csv(DATA / "osm_shops.csv")
    elev = shops.groupby("ward_code").elevation_m.median().to_dict()
    try:
        fl = pd.read_parquet(DATA / "flood_daily.parquet")
        q99 = fl.groupby("ward_code").river_discharge.quantile(0.99).to_dict()
    except Exception:  # noqa: BLE001
        q99 = {}
    full_years = w[w.date.dt.year < datetime.now().year]
    n_years = full_years.date.dt.year.nunique()
    out = {"generated_at": datetime.now(timezone.utc).isoformat(), "source": "Open-Meteo archive (ERA5)",
           "period": {"start": ERA5_START.isoformat(), "end": w.date.max().date().isoformat(), "full_years": n_years},
           "thresholds": {"rain_mm": RAIN_VERY_HEAVY, "heat_abs_c": HEAT_ABS, "heat_min_c": HEAT_MIN,
                          "heat_anomaly_c": HEAT_ANOM}, "wards": {}}
    heavy_freq = {}
    for code, g in full_years.groupby("ward_code"):
        heavy_freq[code] = (g.precip_mm >= RAIN_HEAVY).sum() / n_years
    hf_max = max(heavy_freq.values()) or 1
    el_vals = list(elev.values())
    for code, g in full_years.groupby("ward_code"):
        trig = g[g.trigger]
        lam = len(trig) / n_years
        X = trig[["precip_mm", "apparent_tmax_c", "prev_precip"]].fillna(0).to_numpy()
        alr = np.clip(lm.predict(X), 0, 0.95).tolist() if len(X) else []
        per_year = g.groupby(g.date.dt.year).trigger.sum()
        el_norm = (max(el_vals) - elev.get(code, np.median(el_vals))) / max(1e-6, max(el_vals) - min(el_vals))
        flood_risk = round(float(0.6 * heavy_freq[code] / hf_max + 0.4 * el_norm), 3)
        heat_days = int(g.heat.sum())
        out["wards"][code] = {
            "name": WARDS[code][1], "lambda": round(lam, 3), "rain_vh_days": int(g.rain_vh.sum()),
            "heat_days": heat_days, "heavy_rain_days_per_year": round(float(heavy_freq[code]), 2),
            "trigger_days_by_year": {int(k): int(v) for k, v in per_year.items()},
            "alr_samples": [round(a, 4) for a in alr], "mean_alr_given_trigger": round(float(np.mean(alr)), 4) if alr else 0,
            "median_elevation_m": round(float(elev.get(code, np.nan)), 1),
            "river_discharge_q99": round(float(q99[code]), 3) if code in q99 and q99[code] == q99[code] else None,
            "flood_risk": flood_risk, "heat_risk": round(min(1.0, heat_days / n_years / 5), 3),
            "top_days": [{"date": d.date().isoformat(), "precip_mm": round(float(p), 1)}
                         for d, p in g.nlargest(5, "precip_mm")[["date", "precip_mm"]].itertuples(index=False)]}
        print(f"{code}: lambda={lam:.2f}/yr rain>=115.6 days={int(g.rain_vh.sum())} heat={heat_days} "
              f"meanALR|trig={out['wards'][code]['mean_alr_given_trigger']:.2f} flood_risk={flood_risk}")
    (ART / "pricing_tables.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
