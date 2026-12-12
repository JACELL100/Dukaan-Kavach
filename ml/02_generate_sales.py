"""Weather-driven SIMULATED merchant sales (plan 7.1). Seeded and reproducible.

Inputs (real, from 01_fetch_real_data.py): OSM shop points per ward, Open-Meteo daily/hourly weather, holidays.
Outputs (ml/data/):
  merchants.parquet     id, display_name, category, ward_code, lat, lon, pincode, osm_id, is_demo, is_gamer, base_paise
  daily_sales.parquet   merchant_id, date, amount_paise, txn_count, paytm_share, closed, gamed
  hourly_sales.parquet  last 14 days, demo merchants only
  area_truth.parquet    ward_code, date, area_drop_true (the simulator's ground truth disruption)
  loans.parquet / emi_ledger.parquet   simulated lending book
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from common import DATA, SALES_START, SEED, WARDS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from app.services import simcore  # noqa: E402

FESTIVAL_KEYS = {  # substring in `holidays` name -> (pre-festival lift, day-of lift)
    "diwali": (0.30, 0.10), "deepavali": (0.30, 0.10), "ganesh": (0.25, 0.15), "id-ul": (0.25, 0.10),
    "eid": (0.25, 0.10), "bakrid": (0.20, 0.05), "dussehra": (0.20, 0.05), "navratri": (0.15, 0.05),
    "holi": (0.15, -0.10), "christmas": (0.10, 0.0), "gudi": (0.15, 0.05), "janmashtami": (0.10, 0.0),
}
SWEETS_BOOST = {"bakery_sweets": 1.8, "kirana": 1.2, "chemist": 0.3, "tea_snacks": 0.6, "mobile_recharge": 0.8}
DEMO_PER_WARD = 5
GAMER_FRAC = 0.02
CLOSURE_P = 0.01


def festival_lift(dates: pd.DatetimeIndex) -> np.ndarray:
    hol = pd.read_csv(DATA / "holidays.csv")
    pre = np.zeros(len(dates))
    day = np.zeros(len(dates))
    idx = {d: i for i, d in enumerate(dates.date)}
    for d, name in hol.itertuples(index=False):
        key = next((k for k in FESTIVAL_KEYS if k in name.lower()), None)
        if key is None:
            continue
        d = date.fromisoformat(d)
        lp, ld = FESTIVAL_KEYS[key]
        for k in range(1, 4):
            i = idx.get(d - timedelta(days=k))
            if i is not None:
                pre[i] = max(pre[i], lp * (1 - 0.25 * (k - 1)))
        i = idx.get(d)
        if i is not None:
            day[i] = ld
    return pre, day


def main() -> None:
    rng = np.random.default_rng(SEED)
    wards = json.loads((DATA / "wards.json").read_text())
    shops = pd.read_csv(DATA / "osm_shops.csv", dtype={"osm_postcode": str}).fillna({"osm_postcode": ""})
    pins = pd.read_csv(DATA / "pincodes.csv", dtype={"pincode": str})
    wd = pd.read_parquet(DATA / "weather_daily.parquet")
    wd["date"] = pd.to_datetime(wd.date)
    end = wd.date.max().date()
    dates = pd.date_range(SALES_START, end, freq="D")
    print(f"simulating {len(shops)} merchants x {len(dates)} days ({SALES_START}..{end})")

    # ---------------- merchants
    ward_pin = pins.sort_values("count_in_osm", ascending=False).groupby("ward_code").pincode.first().to_dict()
    shops = shops.sort_values(["ward_code", "osm_id"]).reset_index(drop=True)
    rows = []
    for i, s in shops.iterrows():
        med, sig, _, _ = simcore.CATEGORY[s.category]
        pin = s.osm_postcode if len(str(s.osm_postcode)) == 6 else None
        if pin is None:  # nearest shop in the same ward that has a real OSM postcode, else ward's commonest pincode
            same = shops[(shops.ward_code == s.ward_code) & (shops.osm_postcode.str.len() == 6)]
            if len(same):
                j = ((same.lat - s.lat) ** 2 + (same.lon - s.lon) ** 2).idxmin()
                pin = same.loc[j, "osm_postcode"]
            else:
                pin = ward_pin.get(s.ward_code)
        rows.append({"id": simcore.merchant_uuid(s.osm_id), "osm_id": s.osm_id, "category": s.category,
                     "ward_code": s.ward_code, "lat": round(s.lat, 6), "lon": round(s.lon, 6), "pincode": pin,
                     "elevation_m": s.elevation_m,
                     "display_name": simcore.display_name(s.category, i + 1, wards[s.ward_code]["name"]),
                     "base_paise": float(med * 100 * rng.lognormal(0, sig))})
    m = pd.DataFrame(rows)
    m["is_demo"] = False
    for code in WARDS:
        idx = m[m.ward_code == code].index
        # demo merchants: kiranas first (the persona), then others
        order = sorted(idx, key=lambda k: (m.loc[k, "category"] != "kirana", k))
        m.loc[order[:DEMO_PER_WARD], "is_demo"] = True
    non_demo = m[~m.is_demo].index.to_numpy()
    gamers = rng.choice(non_demo, size=max(1, int(round(GAMER_FRAC * len(m)))), replace=False)
    m["is_gamer"] = False
    m.loc[gamers, "is_gamer"] = True
    # Kurla's first demo kirana is the main persona: put it first in the file.
    m = pd.concat([m[m.is_demo & (m.ward_code == "L")], m[~(m.is_demo & (m.ward_code == "L"))]]).reset_index(drop=True)

    # ---------------- weather-driven area effect (real weather)
    wd = wd.sort_values(["ward_code", "date"])
    wd["prev_precip"] = wd.groupby("ward_code").precip_mm.shift(1).fillna(0)
    wd["area_drop_true"] = simcore.area_drop(wd.precip_mm.fillna(0), wd.apparent_tmax_c.fillna(30), wd.prev_precip)
    wsel = wd[wd.date >= pd.Timestamp(SALES_START)]
    drop_by_ward = {c: g.set_index("date").reindex(dates).area_drop_true.fillna(0).to_numpy()
                    for c, g in wsel.groupby("ward_code")}
    wsel[["ward_code", "date", "precip_mm", "apparent_tmax_c", "area_drop_true"]].to_parquet(
        DATA / "area_truth.parquet", index=False)

    dow = dates.dayofweek.to_numpy()
    dom = dates.day.to_numpy()
    years = (dates - dates[0]).days.to_numpy() / 365.25
    pre, day = festival_lift(dates)
    n = len(dates)

    # ward-level common shocks (local events not in weather: markets, construction, etc.)
    ward_shock = {c: rng.normal(0, 0.03, n) for c in WARDS}

    out = []
    for _, r in m.iterrows():
        cat = r.category
        wk = np.array(simcore.WEEKDAY[cat])[dow]
        payday = np.where(dom <= 7, 1.0 + rng.uniform(0.04, 0.10), 1.0)
        fest = 1 + pre * SWEETS_BOOST[cat] + day
        trend = np.exp(rng.normal(0.05, 0.03) * years)
        ar = np.zeros(n)
        eps = rng.normal(0, 0.06, n)
        for t in range(1, n):  # AR(1) merchant-level drift
            ar[t] = 0.85 * ar[t - 1] + eps[t]
        noise = np.exp(ar * 0.6 + rng.normal(0, 0.07, n) + ward_shock[r.ward_code])
        sens = float(np.clip(rng.normal(1.0, 0.18), 0.6, 1.4))
        ward_elev = m.loc[m.ward_code == r.ward_code, "elevation_m"].median()
        sens *= float(np.clip(1 + 0.03 * (ward_elev - r.elevation_m), 0.8, 1.25))  # lower shops flood more
        drop = np.clip(drop_by_ward[r.ward_code] * sens + rng.normal(0, 0.04, n) * (drop_by_ward[r.ward_code] > 0.05),
                       0, 0.95)
        total = r.base_paise * wk * payday * fest * trend * noise * (1 - drop)
        closed = rng.random(n) < CLOSURE_P
        total[closed] = 0
        share0 = float(np.clip(rng.beta(6, 3), 0.35, 0.95))
        share = np.clip(share0 + 0.04 * years + rng.normal(0, 0.01, n), 0.2, 0.98)
        gamed = np.zeros(n, dtype=bool)
        if r.is_gamer:  # in the last ~150 days, quietly move ~60-75% of payments to another QR on some days
            start = n - int(rng.integers(90, 150))
            gamed[start:] = rng.random(n - start) < 0.25
            share = share.copy()
            share[start:] = share[start:] * np.linspace(1, 0.75, n - start)
        amount = total * np.where(gamed, rng.uniform(0.25, 0.4, n), 1.0)
        ticket = simcore.CATEGORY[cat][2] * 100
        txn = rng.poisson(np.maximum(amount / ticket, 0))
        out.append(pd.DataFrame({"merchant_id": r.id, "date": dates.date, "amount_paise": np.round(amount).astype("int64"),
                                 "txn_count": txn.astype("int32"), "paytm_share": np.round(share, 3),
                                 "closed": closed, "gamed": gamed}))
    sales = pd.concat(out, ignore_index=True)
    sales.to_parquet(DATA / "daily_sales.parquet", index=False)
    m.to_parquet(DATA / "merchants.parquet", index=False)
    print(f"daily_sales rows={len(sales):,}  merchants={len(m)}  demo={int(m.is_demo.sum())}  gamers={int(m.is_gamer.sum())}")

    # ---------------- hourly sales: last 14 days for demo merchants, split with real hourly weather
    wh = pd.read_parquet(DATA / "weather_hourly.parquet")
    wh["d"] = wh.ts_local.str[:10]
    wh["h"] = wh.ts_local.str[11:13].astype(int)
    last = [d.isoformat() for d in dates.date[-14:]]
    hrows = []
    sales_idx = sales.set_index(["merchant_id", "date"]).amount_paise
    for _, r in m[m.is_demo].iterrows():
        for d in last:
            w = wh[(wh.ward_code == r.ward_code) & (wh.d == d)].sort_values("h")
            if len(w) != 24:
                continue
            amt = float(sales_idx.get((r.id, date.fromisoformat(d)), 0))
            g = np.random.default_rng(simcore.stable_seed(r.id, d))
            # distribute the actual day total by the weather-hit hourly shape so hourly sums equal daily
            _, act = simcore.split_hourly(1.0, r.category, w.precip_mm.fillna(0), w.apparent_temp_c.fillna(30), g)
            act = act / act.sum() * amt if act.sum() > 0 else act * 0
            for h in range(24):
                ts = pd.Timestamp(f"{d}T{h:02d}:00:00", tz="Asia/Kolkata").tz_convert("UTC")
                hrows.append({"merchant_id": r.id, "ts": ts.isoformat(), "amount_paise": int(round(act[h]))})
    pd.DataFrame(hrows).to_parquet(DATA / "hourly_sales.parquet", index=False)
    print("hourly_sales rows=", len(hrows))

    # ---------------- simulated loans for ~40% of merchants (all demo merchants have one)
    lrng = np.random.default_rng(SEED + 1)
    loans, ledger = [], []
    recent = sales[sales.date >= dates.date[-90]].groupby("merchant_id").amount_paise.mean()
    for _, r in m.iterrows():
        if not r.is_demo and lrng.random() > 0.4:
            continue
        avg = float(recent.get(r.id, r.base_paise))
        emi = int(round(avg * lrng.uniform(0.05, 0.08) / 100) * 100)  # 5-8% of daily sales, rounded to Rs 1
        principal = emi * 365
        start = dates.date[-int(lrng.integers(60, 200))]
        lid = simcore.merchant_uuid(f"loan:{r.id}")
        paid = 0
        msales = sales[(sales.merchant_id == r.id) & (sales.date >= start)]
        for d, a in zip(msales.date, msales.amount_paise):
            st = "paid" if a >= emi * 3 else "bounced"  # auto-debit from settlement bounces on a bad day
            paid += emi if st == "paid" else 0
            ledger.append({"loan_id": lid, "merchant_id": r.id, "date": d, "amount_paise": emi, "status": st})
        loans.append({"id": lid, "merchant_id": r.id, "lender": "Partner NBFC (simulated)",
                      "principal_paise": principal, "daily_emi_paise": emi,
                      "outstanding_paise": max(principal - paid, 0), "status": "active",
                      "created_at": pd.Timestamp(start, tz="UTC").isoformat()})
    pd.DataFrame(loans).to_parquet(DATA / "loans.parquet", index=False)
    pd.DataFrame(ledger).to_parquet(DATA / "emi_ledger.parquet", index=False)
    lg = pd.DataFrame(ledger)
    print(f"loans={len(loans)} emi rows={len(lg)} bounce_rate={(lg.status == 'bounced').mean():.3f}")


if __name__ == "__main__":
    main()
