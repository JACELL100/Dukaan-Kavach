"""Live mode of the SIMULATED sales (plan 7.1): hourly ticks for today driven by REAL current weather, and
closing past days into daily_sales so the history keeps growing with real weather."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import numpy as np

from ..db import get_db
from . import forecaster, simcore

IST = timezone(timedelta(hours=5, minutes=30))


def ist_today() -> date:
    return datetime.now(IST).date()


def hourly_weather(ward: str, d: date) -> tuple[list[float], list[float], int]:
    """-> (precip[24], apparent[24], hours_available) from weather_hourly (UTC ts) for IST day d."""
    start = datetime(d.year, d.month, d.day, tzinfo=IST).astimezone(timezone.utc)
    end = start + timedelta(days=1)
    rows = get_db().all("select ts, precip_mm, apparent_temp_c from weather_hourly where ward_code = :w and ts >= :a "
                        "and ts < :b order by ts", {"w": ward, "a": start.isoformat(), "b": end.isoformat()})
    p, a = [0.0] * 24, [30.0] * 24
    for r in rows:
        h = datetime.fromisoformat(str(r["ts"]).replace("Z", "+00:00")).astimezone(IST).hour
        p[h] = float(r["precip_mm"] or 0)
        a[h] = float(r["apparent_temp_c"] or 30)
    return p, a, len(rows)


def hourly_for(merchant: dict, d: date, expected_daily: int) -> tuple[np.ndarray, np.ndarray]:
    p, a, _ = hourly_weather(merchant["ward_code"], d)
    rng = np.random.default_rng(simcore.stable_seed(merchant["id"], d.isoformat()))
    return simcore.split_hourly(expected_daily, merchant["category"], p, a, rng)


def tick(now: datetime | None = None) -> dict:
    db = get_db()
    now = (now or datetime.now(IST)).astimezone(IST)
    d = now.date()
    ms = db.all("select id, category, ward_code from merchants where is_demo = :t", {"t": True})
    exp = forecaster.expected([m["id"] for m in ms], d)
    rows = []
    for m in ms:
        e = exp.get(m["id"])
        if not e:
            continue
        _, act = hourly_for(m, d, e["expected_paise"])
        for h in range(now.hour + 1):
            ts = datetime(d.year, d.month, d.day, h, tzinfo=IST).astimezone(timezone.utc).isoformat()
            rows.append((m["id"], ts, int(round(act[h]))))
    n = db.bulk_insert("hourly_sales", ["merchant_id", "ts", "amount_paise"], rows, "merchant_id, ts", ["amount_paise"])
    return {"date": d.isoformat(), "hour": now.hour, "merchants": len(ms), "rows": n, "simulated": True}


def close_day(d: date) -> dict:
    """Write daily_sales for day d for merchants that don't have it yet (weather-driven, seeded)."""
    db = get_db()
    have = {r["merchant_id"] for r in db.all("select merchant_id from daily_sales where date = :d", {"d": d.isoformat()})}
    ms = [m for m in db.all("select id, category, ward_code from merchants") if m["id"] not in have]
    if not ms:
        return {"date": d.isoformat(), "written": 0}
    exp = forecaster.expected([m["id"] for m in ms], d)
    weather = {r["ward_code"]: r for r in db.all("select * from weather_daily where date = :d", {"d": d.isoformat()})}
    prev = {r["ward_code"]: r for r in db.all("select * from weather_daily where date = :d",
                                              {"d": (d - timedelta(days=1)).isoformat()})}
    rows = []
    for m in ms:
        e = exp.get(m["id"])
        if not e:
            continue
        w, pw = weather.get(m["ward_code"], {}), prev.get(m["ward_code"], {})
        drop = float(simcore.area_drop(float(w.get("precip_mm") or 0), float(w.get("apparent_tmax_c") or 30),
                                       float(pw.get("precip_mm") or 0)))
        rng = np.random.default_rng(simcore.stable_seed("close", m["id"], d.isoformat()))
        amt = e["expected_paise"] * (1 - min(0.95, drop * rng.uniform(0.8, 1.2))) * rng.lognormal(0, 0.08)
        if rng.random() < 0.01:
            amt = 0
        ticket = simcore.CATEGORY[m["category"]][2] * 100
        rows.append((m["id"], d.isoformat(), int(round(amt)), int(rng.poisson(max(amt / ticket, 0))), None))
    n = db.bulk_insert("daily_sales", ["merchant_id", "date", "amount_paise", "txn_count", "paytm_share"], rows,
                       "merchant_id, date")
    return {"date": d.isoformat(), "written": n, "simulated": True}
