"""Add a heat-belt city (Nagpur) with REAL weather, so the demo matches the heat-belt pilot in the pitch.

Run from apps/api (Telegram off so the replays don't spam the chat):
  TELEGRAM_BOT_TOKEN= python ../../ml/09_add_heat_city.py '<demo password>'

Real: daily weather 2003..today and hourly weather on the hottest days (Open-Meteo ERA5 archive).
Simulated (like Mumbai): merchants, their sales (driven by the real heat), loans and EMIs.
Idempotent: re-running upserts the same rows.
"""
from __future__ import annotations

import math
import sys
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from app.config import settings  # noqa: E402
from app.db import get_db, new_id  # noqa: E402
from app.services import insurance, simcore, trigger_engine  # noqa: E402
from app.services.hashing import sha256_hex  # noqa: E402

PW = sys.argv[1] if len(sys.argv) > 1 else None
IST = timezone(timedelta(hours=5, minutes=30))
TODAY = datetime.now(IST).date()
WARDS = [
    {"code": "NS", "name": "Sitabuldi", "lat": 21.1430, "lon": 79.0820, "pin": "440012",
     "localities": ["Sitabuldi", "Dhantoli", "Ramdaspeth", "Civil Lines"]},
    {"code": "NI", "name": "Itwari", "lat": 21.1540, "lon": 79.1120, "pin": "440002",
     "localities": ["Itwari", "Mahal", "Gandhibagh", "Kotwali"]},
]
PER_WARD, DEMO_PER_WARD = 24, 4
CATS = ["kirana", "kirana", "chemist", "tea_snacks", "bakery_sweets", "mobile_recharge"]
db = get_db()
rng = np.random.default_rng(2027)


def hexagon(lat, lon, r=0.016):
    k = math.cos(math.radians(lat))
    pts = [[round(lon + r / k * math.cos(math.radians(a)), 6), round(lat + r * math.sin(math.radians(a)), 6)] for a in range(0, 360, 60)]
    return {"type": "MultiPolygon", "coordinates": [[pts + [pts[0]]]]}


def get(url, params):
    for i in range(5):
        r = httpx.get(url, params=params, timeout=90)
        if r.status_code == 429:
            time.sleep(5 * (i + 1)); continue
        r.raise_for_status(); return r.json()
    raise RuntimeError("open-meteo rate limited")


# ---------------- 1. wards + real daily weather
for w in WARDS:
    js = get("https://archive-api.open-meteo.com/v1/archive", {
        "latitude": w["lat"], "longitude": w["lon"], "start_date": "2003-01-01", "end_date": (TODAY - timedelta(days=6)).isoformat(),
        "daily": "precipitation_sum,temperature_2m_max,temperature_2m_min,apparent_temperature_max", "timezone": "Asia/Kolkata"})
    d = js["daily"]
    rows = [(w["code"], t, p, mx, mn, ap, "open-meteo-era5") for t, p, mx, mn, ap in zip(d["time"], d["precipitation_sum"], d["temperature_2m_max"],
            d["temperature_2m_min"], d["apparent_temperature_max"]) if mx is not None]
    fc = get("https://api.open-meteo.com/v1/forecast", {"latitude": w["lat"], "longitude": w["lon"], "past_days": 7, "forecast_days": 1,
             "daily": "precipitation_sum,temperature_2m_max,temperature_2m_min,apparent_temperature_max", "timezone": "Asia/Kolkata"})
    f = fc["daily"]
    rows += [(w["code"], t, p, mx, mn, ap, "open-meteo-forecast") for t, p, mx, mn, ap in zip(f["time"], f["precipitation_sum"], f["temperature_2m_max"],
             f["temperature_2m_min"], f["apparent_temperature_max"]) if mx is not None and t < TODAY.isoformat()]
    rows = list({r[1]: r for r in reversed(rows)}.values())  # one row per date (archive wins over the forecast)
    n = db.bulk_insert("weather_daily", ["ward_code", "date", "precip_mm", "tmax_c", "tmin_c", "apparent_tmax_c", "source"], rows,
                       "ward_code, date", ["precip_mm", "tmax_c", "tmin_c", "apparent_tmax_c", "source"])
    # real heat-trigger frequency: days >= 45 C, per year (2003-2025)
    hot = [r for r in rows if r[1] < "2026-01-01" and (r[3] or 0) >= 45.0]
    lam = round(len(hot) / 23.0, 3)
    db.insert("wards", {"code": w["code"], "name": w["name"], "bmc_ward": None, "geojson": hexagon(w["lat"], w["lon"]),
                        "centroid_lat": w["lat"], "centroid_lon": w["lon"], "flood_risk": 0.08, "heat_risk": 0.92,
                        "trigger_freq_per_year": lam, "localities": w["localities"], "city": "Nagpur"},
              on_conflict="code", update=["name", "geojson", "centroid_lat", "centroid_lon", "flood_risk", "heat_risk",
                                          "trigger_freq_per_year", "localities", "city"], returning=False)
    print(f"{w['name']}: {n} real weather days, {len(hot)} days >= 45 C since 2003 -> {lam}/yr")

# ---------------- 2. real hourly weather on the hottest days since 2023 (for the replay) + recent days
for w in WARDS:
    hot = db.all("select date from weather_daily where ward_code = :w and date >= '2023-01-01' order by tmax_c desc limit 12", {"w": w["code"]})
    for dd in [str(r["date"])[:10] for r in hot]:
        js = get("https://archive-api.open-meteo.com/v1/archive", {"latitude": w["lat"], "longitude": w["lon"], "start_date": dd, "end_date": dd,
                 "hourly": "precipitation,temperature_2m,apparent_temperature", "timezone": "Asia/Kolkata"})
        h = js["hourly"]
        rows = [(w["code"], datetime.fromisoformat(t).replace(tzinfo=IST).astimezone(timezone.utc).isoformat(), p, tc, ap)
                for t, p, tc, ap in zip(h["time"], h["precipitation"], h["temperature_2m"], h["apparent_temperature"]) if tc is not None]
        db.bulk_insert("weather_hourly", ["ward_code", "ts", "precip_mm", "temp_c", "apparent_temp_c"], rows, "ward_code, ts",
                       ["precip_mm", "temp_c", "apparent_temp_c"])
    print(f"{w['name']}: hourly weather for {len(hot)} hottest days")

# ---------------- 3. merchants + simulated sales driven by the real heat
start = date(2023, 1, 1)
dates = [start + timedelta(days=i) for i in range((TODAY - start).days)]
merchants = []
for w in WARDS:
    wd = {str(r["date"])[:10]: r for r in db.all("select date, precip_mm, apparent_tmax_c from weather_daily where ward_code = :w and date >= '2022-12-31'",
                                                   {"w": w["code"]})}
    prec = np.array([float((wd.get(d.isoformat()) or {}).get("precip_mm") or 0) for d in dates])
    app_t = np.array([float((wd.get(d.isoformat()) or {}).get("apparent_tmax_c") or 32) for d in dates])
    prev = np.concatenate([[0.0], prec[:-1]])
    drop_w = simcore.area_drop(prec, app_t, prev)
    dow = np.array([d.weekday() for d in dates]); dom = np.array([d.day for d in dates])
    years = np.arange(len(dates)) / 365.25
    order = ["kirana"] * DEMO_PER_WARD + [CATS[i % len(CATS)] for i in range(PER_WARD - DEMO_PER_WARD)]
    for i, cat in enumerate(order):
        mid = simcore.merchant_uuid(f"nagpur/{w['code']}/{i}")
        seq = 2001 + len(merchants)
        med, sig, ticket, _ = simcore.CATEGORY[cat]
        base = med * 100 * rng.lognormal(0, sig)
        m = {"id": mid, "display_name": simcore.display_name(cat, seq, w["name"]), "category": cat, "ward_code": w["code"],
             "lat": round(w["lat"] + rng.normal(0, 0.006), 6), "lon": round(w["lon"] + rng.normal(0, 0.006), 6), "pincode": w["pin"],
             "osm_id": f"synthetic/nagpur-{w['code']}-{i}", "is_demo": i < DEMO_PER_WARD, "is_gamer": False,
             "created_at": "2023-01-01T00:00:00+00:00"}
        db.insert("merchants", m, on_conflict="id", update=["display_name", "category", "is_demo"], returning=False)
        wk = np.array(simcore.WEEKDAY[cat])[dow]
        ar = np.zeros(len(dates)); eps = rng.normal(0, 0.06, len(dates))
        for t in range(1, len(dates)):
            ar[t] = 0.85 * ar[t - 1] + eps[t]
        sens = float(np.clip(rng.normal(1.0, 0.18), 0.6, 1.4))
        total = base * wk * np.where(dom <= 7, 1.06, 1.0) * np.exp(0.05 * years) * np.exp(ar * 0.6 + rng.normal(0, 0.07, len(dates))) \
            * (1 - np.clip(drop_w * sens, 0, 0.95))
        total[rng.random(len(dates)) < 0.01] = 0
        rows = [(mid, d.isoformat(), int(v), int(v / 100 / ticket), round(float(rng.uniform(0.5, 0.68)), 3)) for d, v in zip(dates, total)]
        db.bulk_insert("daily_sales", ["merchant_id", "date", "amount_paise", "txn_count", "paytm_share"], rows, "merchant_id, date",
                       ["amount_paise", "txn_count", "paytm_share"])
        merchants.append(m)
print(f"merchants: {len(merchants)} with daily sales {dates[0]}..{dates[-1]}")

# ---------------- 4. demo shops: loans + EMI history, and policies with premium history
demo = [m for m in merchants if m["is_demo"]]
for m in demo:
    lid = str(uuid.uuid5(simcore.NAMESPACE, f"loan/{m['id']}"))
    principal = int(rng.uniform(1.0, 3.5) * 1e5) * 100
    emi = int(principal * 1.24 / 365 / 100) * 100
    db.insert("loans", {"id": lid, "merchant_id": m["id"], "lender": "Partner NBFC (simulated)", "principal_paise": principal,
                        "daily_emi_paise": emi, "outstanding_paise": int(principal * 0.7), "status": "active",
                        "created_at": (datetime.now(timezone.utc) - timedelta(days=120)).isoformat()},
              on_conflict="id", update=["daily_emi_paise"], returning=False)
    led = [(lid, m["id"], (TODAY - timedelta(days=k)).isoformat(), emi, "bounced" if rng.random() < 0.03 else "paid") for k in range(1, 91)]
    db.bulk_insert("emi_ledger", ["loan_id", "merchant_id", "date", "amount_paise", "status"], led, "loan_id, date", ["status"])
    if not db.one("select id from policies where merchant_id = :m and status in ('active','paused')", {"m": m["id"]}):
        q = insurance.create_quote(m["id"])
        st = TODAY - timedelta(days=200)
        pid = new_id()
        p = {"id": pid, "merchant_id": m["id"], "quote_id": q["id"], "status": "active", "start_date": st.isoformat(),
             "waiting_until": (st + timedelta(days=7)).isoformat(), "end_date": (st + timedelta(days=364)).isoformat(),
             "daily_cover_paise": q["daily_cover_paise"], "premium_daily_paise": q["premium_daily_paise"], "max_days": q["max_days"],
             "days_used": 0, "emi_first": True, "created_at": datetime.combine(st, datetime.min.time(), tzinfo=timezone.utc).isoformat()}
        p["terms"] = insurance.terms_record(p, q["baseline_paise"]); p["terms_hash"] = sha256_hex(p["terms"])
        db.insert("policies", p, returning=False)
        db.bulk_insert("premiums", ["policy_id", "date", "amount_paise", "status"],
                       [(pid, (st + timedelta(days=i)).isoformat(), p["premium_daily_paise"], "deducted_from_settlement") for i in range(1, 200)],
                       "policy_id, date")
print(f"demo shops: {len(demo)} with loans, EMI history and policies")

# ---------------- 5. payouts on the hottest real days (replay mode), so the heat shop has a history
for w in WARDS:
    hot = db.all("select date, tmax_c from weather_daily where ward_code = :w and date >= '2023-01-01' and tmax_c >= 45 "
                 "order by tmax_c desc limit 3", {"w": w["code"]})
    for r in hot:
        res = trigger_engine.evaluate(w["code"], date.fromisoformat(str(r["date"])[:10]), "weather_only", replay=True)
        print(f"  {w['name']} {str(r['date'])[:10]} tmax {r['tmax_c']} C -> fired={res['trigger']['fired']} payouts={len(res['payouts'])}")

# ---------------- 6. demo login: heatshop@example.com -> first Sitabuldi kirana
if PW:
    H = {"apikey": settings.supabase_service_role_key, "Authorization": f"Bearer {settings.supabase_service_role_key}"}
    AUTH = settings.supabase_url.rstrip("/") + "/auth/v1/admin/users"
    email = "heatshop@example.com"
    r = httpx.post(AUTH, headers=H, json={"email": email, "password": PW, "email_confirm": True,
                                          "user_metadata": {"full_name": "Meena Deshmukh (demo)", "demo": True}}, timeout=30)
    if r.status_code in (200, 201):
        uid = r.json()["id"]
    else:
        u = next(x for x in httpx.get(AUTH, headers=H, params={"per_page": 1000}, timeout=30).json()["users"] if x.get("email") == email)
        uid = u["id"]
        httpx.put(f"{AUTH}/{uid}", headers=H, json={"password": PW, "email_confirm": True}, timeout=30)
    shop = demo[0]
    db.execute("update merchants set owner_user_id = :u where id = :m", {"u": uid, "m": shop["id"]})
    db.insert("profiles", {"id": uid, "role": "merchant", "merchant_id": shop["id"], "email": email, "full_name": "Meena Deshmukh (demo)",
                           "language": "hi", "created_at": datetime.now(timezone.utc).isoformat()},
              on_conflict="id", update=["role", "merchant_id", "email", "full_name"], returning=False)
    pay = db.one("select count(*) as n, coalesce(sum(amount_paise),0) as s from payouts where merchant_id = :m", {"m": shop["id"]})
    print(f"login {email} -> {shop['display_name']}: {pay['n']} heat payouts, Rs {int(pay['s']) // 100}")
