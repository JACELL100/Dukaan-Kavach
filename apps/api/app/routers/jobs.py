"""CRON_SECRET-protected jobs, called by GitHub Actions cron (plan 11.4). Each is safe to run repeatedly."""
from __future__ import annotations

import logging
import time
from datetime import date, timedelta

from fastapi import APIRouter, Body, Depends, Header, Query

from ..db import get_db
from ..deps import ApiError, check_cron
from ..services import (anti_gaming, chain, early_warning, event_agent, forecaster, idempotency, ingest_weather, insurance,
                        simulator, trigger_engine)

router = APIRouter(prefix="/jobs", dependencies=[Depends(check_cron)])
log = logging.getLogger("jobs")


def _run(name: str, fn, key: str | None):
    if key:
        hit = idempotency.get(f"job:{name}", key)
        if hit is not None:
            return hit
    t0 = time.time()
    try:
        stats = fn()
    except RuntimeError as e:
        raise ApiError(502, "upstream_unavailable", str(e)) from e
    out = {"job": name, "ok": True, "stats": stats, "duration_ms": int((time.time() - t0) * 1000)}
    log.info("job %s done in %d ms", name, out["duration_ms"])
    if key:
        idempotency.put(f"job:{name}", key, out)
    return out


@router.get("/weather-request")
def weather_request_job():
    """The Open-Meteo request the cron runner should fetch and POST back to /jobs/ingest-weather."""
    return ingest_weather.request_spec(get_db().all(ingest_weather.WARDS_SQL))


@router.post("/ingest-weather")
def ingest_weather_job(body: dict | None = Body(None), idempotency_key: str | None = Header(None)):
    forecasts = body.get("forecasts") if isinstance(body, dict) else None
    return _run("ingest-weather", lambda: ingest_weather.ingest(forecasts), idempotency_key)


@router.post("/early-warning")
def early_warning_job(idempotency_key: str | None = Header(None)):
    return _run("early-warning", lambda: {k: v for k, v in early_warning.run().items() if k != "scored"}, idempotency_key)


@router.post("/call-sweep")
def call_sweep_job(idempotency_key: str | None = Header(None)):
    from ..services import calls
    return _run("call-sweep", calls.premium_and_renewal_sweep, idempotency_key)


@router.post("/ingest-news")
def ingest_news_job(idempotency_key: str | None = Header(None)):
    return _run("ingest-news", event_agent.ingest, idempotency_key)


@router.post("/tick-sales")
def tick_sales_job(idempotency_key: str | None = Header(None)):
    return _run("tick-sales", simulator.tick, idempotency_key)


@router.post("/run-triggers")
def run_triggers_job(date_: str | None = Query(None, alias="date"), ward_code: str | None = None,
                     idempotency_key: str | None = Header(None)):
    d = date.fromisoformat(date_) if date_ else simulator.ist_today()
    return _run("run-triggers", lambda: trigger_engine.run(d, [ward_code] if ward_code else None), idempotency_key)


@router.post("/daily")
def daily_job(idempotency_key: str | None = Header(None)):
    def work():
        db = get_db()
        today = simulator.ist_today()
        last = db.scalar("select max(date) as d from daily_sales")
        closed = []
        d = date.fromisoformat(str(last)[:10]) + timedelta(days=1) if last else today - timedelta(days=1)
        while d < today and len(closed) < 14:  # close every finished day since the last one (real weather)
            closed.append(simulator.close_day(d))
            d += timedelta(days=1)
        ids = [r["id"] for r in db.all("select id from merchants")]
        n_fc = len(forecaster.expected(ids, today)) + len(forecaster.expected(ids, today + timedelta(days=1)))
        return {"closed_days": closed, "forecasts": n_fc, "premiums": insurance.deduct_premiums(today),
                "anti_gaming": anti_gaming.run(today - timedelta(days=1)), "chain": chain.retry_pending()}
    return _run("daily", work, idempotency_key)


@router.post("/chain-retry")
def chain_retry_job():
    return _run("chain-retry", chain.retry_pending, None)
