"""Replay a REAL historical day for a ward, hour by hour (plan 9.3 /ops/replay), as Server-Sent Events.

Hourly rain/temperature are the real Open-Meteo archive values for that day. Area sales are the SIMULATED
daily_sales for that day split across hours by the real hourly weather; expected = counterfactual forecast.
At the end the trigger engine runs for (ward, date) and pays every currently-active policy in the ward
(replay=True treats the past day as "today"). Rows are written so Realtime subscribers see them. Idempotent.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import AsyncIterator

import numpy as np

from ..db import get_db
from . import event_agent, forecaster, runtime, simcore, simulator, trigger_engine

IST = timezone(timedelta(hours=5, minutes=30))
REPLAY_NS = uuid.UUID("1f2e3d4c-5b6a-4978-8695-a4b3c2d1e0f9")
_pending: dict[str, dict] = {}


def register(d: str, ward: str, speed: float) -> str:
    rid = str(uuid.uuid4())
    _pending[rid] = {"date": d, "ward_code": ward, "speed": speed}
    return rid


def lookup(rid: str) -> dict | None:
    return _pending.get(rid)


def is_heat_ward(ward: str) -> bool:
    w = get_db().one("select flood_risk, heat_risk from wards where code = :c", {"c": ward}) or {}
    return float(w.get("heat_risk") or 0) > float(w.get("flood_risk") or 0)


def top_days(ward: str, n: int = 10) -> list[dict]:
    """Heaviest real rain days, or hottest real days for heat-belt wards."""
    col = "tmax_c" if is_heat_ward(ward) else "precip_mm"
    return get_db().all(f"select date, precip_mm, apparent_tmax_c, tmax_c from weather_daily where ward_code = :w and "
                        f"date >= '2023-01-01' order by {col} desc limit :n", {"w": ward, "n": n})


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n"


def _area_hours(ward: str, d: date) -> tuple[list[dict], int]:
    db = get_db()
    ms = db.all("select m.id, m.category, s.amount_paise from merchants m join daily_sales s on s.merchant_id = m.id "
                "where m.ward_code = :w and s.date = :d", {"w": ward, "d": d.isoformat()})
    exp = forecaster.expected([m["id"] for m in ms], d)
    p, a, _ = simulator.hourly_weather(ward, d)
    e_tot = np.zeros(24)
    a_tot = np.zeros(24)
    for m in ms:
        e = exp.get(m["id"])
        if not e:
            continue
        rng = np.random.default_rng(simcore.stable_seed(m["id"], d.isoformat()))
        ex, act = simcore.split_hourly(e["expected_paise"], m["category"], p, a, rng)
        if act.sum() > 0:
            act = act / act.sum() * m["amount_paise"]  # hourly actual sums to the day's simulated total
        e_tot += ex
        a_tot += act
    hours, ce, ca, cp = [], 0.0, 0.0, 0.0
    for h in range(24):
        ce += e_tot[h]
        ca += a_tot[h]
        cp += p[h]
        hours.append({"hour": h, "ts": datetime(d.year, d.month, d.day, h, tzinfo=IST).astimezone(timezone.utc).isoformat(),
                      "precip_mm": round(p[h], 2), "cum_precip_mm": round(cp, 2), "temp_c": round(a[h], 1),
                      "expected_paise": int(e_tot[h]), "actual_paise": int(a_tot[h]),
                      "cum_expected_paise": int(ce), "cum_actual_paise": int(ca),
                      "alr": round(1 - ca / ce, 4) if ce > 0 else None})
    return hours, len(ms)


async def stream(d_str: str, ward: str, speed: float = 3600.0) -> AsyncIterator[str]:
    try:
        d = date.fromisoformat(d_str)
    except ValueError:
        yield sse("error", {"code": "validation_error", "message": "date must be YYYY-MM-DD"})
        return
    db = get_db()
    wrow = db.one("select code, name from wards where code = :c", {"c": ward})
    if not wrow:
        yield sse("error", {"code": "not_found", "message": f"ward {ward} not found"})
        return
    mode = runtime.trigger_mode()
    hours, n = await asyncio.to_thread(_area_hours, ward, d)
    if n == 0:
        yield sse("error", {"code": "not_found", "message": "no sales history for that date"})
        return
    yield sse("start", {"date": d.isoformat(), "ward_code": ward, "ward_name": wrow["name"], "n_merchants": n,
                        "threshold": runtime.HEAT_ABS if is_heat_ward(ward) else runtime.RAIN_MM,
                        "peril": "heat" if is_heat_ward(ward) else "rain", "mode": mode, "simulated_sales": True, "weather": "open-meteo"})
    delay = max(0.05, 3600.0 / max(1.0, float(speed)))
    heads = db.all("select * from replay_headlines where date = :d order by published_at limit 5", {"d": d.isoformat()})
    sent_heavy = False
    for h in hours:
        yield sse("hour", h)
        if not sent_heavy and h["cum_precip_mm"] >= 64.5:
            sent_heavy = True
            ev = _replay_event(wrow, d, h)
            yield sse("event", ev)
        if h["hour"] in (9, 12, 15) and heads:
            item = heads.pop(0)
            ev = await asyncio.to_thread(_headline_event, item, wrow, d)
            if ev:
                yield sse("event", ev)
        await asyncio.sleep(delay)
    res = await asyncio.to_thread(trigger_engine.evaluate, ward, d, mode, True)
    t = res["trigger"]
    yield sse("trigger", t)
    total = 0
    for p in res["payouts"]:
        total += p["amount_paise"]
        yield sse("payout", p)
    if not res["payouts"] and t["fired"]:  # already paid on an earlier replay: re-emit existing rows
        for p in db.all("select * from payouts where trigger_id = :t", {"t": t["id"]}):
            total += p["amount_paise"]
            yield sse("payout", p)
    yield sse("done", {"trigger_id": t["id"], "fired": t["fired"], "payouts": len(res["payouts"]), "total_paise": total})


def _replay_event(w: dict, d: date, h: dict) -> dict:
    key = f"replay:{w['code']}:{d.isoformat()}:rain"
    row = {"id": str(uuid.uuid5(REPLAY_NS, key)), "ward_code": w["code"], "peril": "rain",
           "starts_at": h["ts"], "ends_at": None, "source": "replay", "confidence": 1.0, "status": "confirmed",
           "dedupe_key": key, "details": {"title": f"{w['name']}: {h['cum_precip_mm']} mm rain by {h['hour']}:00 IST "
                                                   f"(Open-Meteo archive)", "severity": "high"},
           "explanation_en": f"Real recorded rain in {w['name']} passed 64.5 mm (IMD heavy) by {h['hour']}:00.",
           "explanation_hi": f"{w['name']} mein {h['hour']} baje tak {h['cum_precip_mm']} mm baarish.",
           "created_at": datetime.now(timezone.utc).isoformat()}
    return get_db().insert("events", row, on_conflict="dedupe_key", update=["details"]) or row


def _headline_event(item: dict, w: dict, d: date) -> dict | None:
    """A real GDELT headline from that date, classified by the event agent (cached; template if no LLM)."""
    c = event_agent.classify(item["title"] or "", "", item.get("published_at"))
    key = f"replay-news:{item['id']}:{w['code']}"
    row = {"id": str(uuid.uuid5(REPLAY_NS, key)), "ward_code": w["code"], "peril": (c.peril if c else "other"),
           "starts_at": item.get("published_at") or datetime(d.year, d.month, d.day, tzinfo=IST).isoformat(),
           "ends_at": None, "source": "gdelt", "confidence": round(c.confidence, 3) if c else 0.5,
           "status": "detected", "dedupe_key": key,
           "details": {"title": item["title"], "url": item["url"], "evidence": c.evidence if c else "",
                       "locations": c.locations if c else [], "severity": c.severity if c else "medium",
                       "replay": True},
           "explanation_en": f"Real headline from {d.isoformat()}: {item['title']}", "explanation_hi": item["title"],
           "created_at": datetime.now(timezone.utc).isoformat()}
    if c and c.is_disruption and c.confidence >= 0.8:
        row["status"] = "confirmed"
    return get_db().insert("events", row, on_conflict="dedupe_key", update=["details", "confidence", "peril"]) or row
