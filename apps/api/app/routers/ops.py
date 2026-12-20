from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..config import settings
from ..db import get_db
from ..deps import ApiError, User, current_user, not_found, require_ops
from ..services import artifacts, chain, early_warning, ingest_weather, lender_sim, replay, runtime, telegram
from .merchant import PAYOUT_SQL, payout_view

router = APIRouter()


def ops_user(user: User = Depends(current_user)) -> User:
    return require_ops(user)


@router.get("/v1/ops/kpis")
def kpis(user: User = Depends(ops_user)):
    db = get_db()
    today = date.today().isoformat()
    ap = db.scalar("select count(*) as n from policies where status = 'active' and end_date >= :d", {"d": today})
    prem = db.scalar("select coalesce(sum(amount_paise), 0) as s from premiums where status <> 'failed'") or 0
    pay = db.one("select coalesce(sum(amount_paise), 0) as s, count(*) as n, coalesce(sum(emi_covered_paise), 0) as e, "
                 "sum(case when emi_covered_paise > 0 then 1 else 0 end) as ne from payouts")
    review = db.scalar("select count(*) as n from events where status = 'detected' and confidence >= 0.5 "
                       "and confidence < 0.8")
    return {"active_policies": ap, "premium_written_paise": int(prem), "payouts_paise": int(pay["s"]),
            "payouts_count": pay["n"], "loss_ratio": round(pay["s"] / prem, 4) if prem else None,
            "emis_covered": int(pay["ne"] or 0), "emi_covered_paise": int(pay["e"]),
            "failed_emis_avoided": int(pay["ne"] or 0),
            "merchants": db.scalar("select count(*) as n from merchants"), "open_review_items": review,
            "fraud_flags_30d": db.scalar("select count(*) as n from fraud_flags"),
            "trigger_mode": runtime.trigger_mode(), "simulated": True}


@router.get("/v1/ops/map")
def ops_map(user: User = Depends(ops_user)):
    db = get_db()
    today = date.today().isoformat()
    wards = db.all("select * from wards order by code")
    counts = {r["ward_code"]: r["n"] for r in db.all("select ward_code, count(*) as n from merchants group by ward_code")}
    pols = {r["ward_code"]: r["n"] for r in db.all(
        "select m.ward_code, count(*) as n from policies p join merchants m on m.id = p.merchant_id "
        "where p.status = 'active' group by m.ward_code")}
    evs = db.all("select * from events where status <> 'rejected' and substr(cast(starts_at as text), 1, 10) >= :d "
                 "order by starts_at desc limit 100", {"d": (date.today() - timedelta(days=7)).isoformat()})
    today_w = {r["ward_code"]: r for r in db.all("select * from weather_daily where date = :d", {"d": today})}
    feats = []
    for w in wards:
        fc_max = None
        try:
            lw = ingest_weather.live(w["code"])
            fc_max = max((x["precip_mm"] or 0) for x in lw["daily"]) if lw.get("daily") else None
        except Exception:  # noqa: BLE001
            pass
        tp = float((today_w.get(w["code"]) or {}).get("precip_mm") or 0)
        base = 0.5 * float(w["flood_risk"] or 0) + 0.2 * float(w["heat_risk"] or 0)
        live_r = min(1.0, max(tp, fc_max or 0) / 115.6)
        risk = round(min(1.0, 0.4 * base + 0.6 * live_r), 3)
        active = sum(1 for e in evs if e["ward_code"] == w["code"])
        try:
            from ..services import hf_models
            nc = hf_models.nowcast(w["code"])
        except Exception:  # noqa: BLE001
            nc = None
        feats.append({"type": "Feature", "geometry": w["geojson"],
                      "properties": {"code": w["code"], "name": w["name"], "risk": risk,
                                     "risk_level": "high" if risk >= 0.66 else "medium" if risk >= 0.33 else "low",
                                     "flood_risk": w["flood_risk"], "heat_risk": w["heat_risk"],
                                     "trigger_freq_per_year": w["trigger_freq_per_year"], "today_precip_mm": tp,
                                     "forecast_max_precip_mm": fc_max, "merchants": counts.get(w["code"], 0),
                                     "active_policies": pols.get(w["code"], 0), "active_events": active,
                                     "centroid": [w["centroid_lon"], w["centroid_lat"]], "city": w.get("city") or "Mumbai",
                                     "tomorrow_rain_trigger_prob": (nc or {}).get("rain_trigger_prob"),
                                     "tomorrow_heat_prob": (nc or {}).get("heat_prob")}})
    return {"type": "FeatureCollection", "features": feats, "events": [event_view(e) for e in evs]}


def event_view(e: dict) -> dict:
    e = dict(e)
    e.pop("dedupe_key", None)
    c = float(e.get("confidence") or 0)
    e["needs_review"] = e.get("status") == "detected" and 0.5 <= c < 0.8
    return e


@router.get("/v1/events")
def list_events(status: str | None = None, ward_code: str | None = None, limit: int = Query(50, le=500),
                user: User = Depends(ops_user)):
    where, p = ["1=1"], {"n": limit}
    if status == "review":
        where.append("status = 'detected' and confidence >= 0.5 and confidence < 0.8")
    elif status:
        if status not in ("detected", "confirmed", "rejected"):
            raise ApiError(422, "validation_error", "status must be detected|confirmed|rejected|review")
        where.append("status = :s")
        p["s"] = status
    if ward_code:
        where.append("ward_code = :w")
        p["w"] = ward_code
    rows = get_db().all(f"select * from events where {' and '.join(where)} order by created_at desc limit :n", p)
    return {"items": [event_view(r) for r in rows]}


class ReviewBody(BaseModel):
    action: str = Field(pattern="^(confirm|reject)$")
    note: str | None = None


@router.post("/v1/events/{event_id}/review")
def review_event(event_id: str, body: ReviewBody, user: User = Depends(ops_user)):
    db = get_db()
    e = db.one("select * from events where id = :id", {"id": event_id})
    if not e:
        raise not_found("event")
    status = "confirmed" if body.action == "confirm" else "rejected"
    details = dict(e.get("details") or {})
    details["review"] = {"by": user.email or user.id, "action": body.action, "note": body.note,
                         "at": datetime.now(timezone.utc).isoformat()}
    db.update("events", {"id": event_id}, {"status": status, "details": details})
    db.insert("audit_log", {"actor": user.email or user.id, "action": f"event.{body.action}",
                            "payload": {"event_id": event_id, "note": body.note},
                            "created_at": datetime.now(timezone.utc).isoformat()}, returning=False)
    return event_view(db.one("select * from events where id = :id", {"id": event_id}))


def trigger_view(t: dict) -> dict:
    t = dict(t)
    t["chain"] = chain.status_block(t.get("chain_signature"), t.get("chain_pda"), bool(t.get("fired")))
    return t


@router.get("/v1/triggers")
def list_triggers(ward_code: str | None = None, fired: bool | None = None, limit: int = Query(50, le=500),
                  user: User = Depends(ops_user)):
    where, p = ["1=1"], {"n": limit}
    if ward_code:
        where.append("ward_code = :w")
        p["w"] = ward_code
    if fired is not None:
        where.append("fired = :f")
        p["f"] = fired
    rows = get_db().all(f"select * from triggers where {' and '.join(where)} order by date desc, created_at desc "
                        f"limit :n", p)
    return {"items": [trigger_view(r) for r in rows]}


@router.get("/v1/triggers/{trigger_id}")
def get_trigger(trigger_id: str, user: User = Depends(ops_user)):
    db = get_db()
    t = db.one("select * from triggers where id = :id", {"id": trigger_id})
    if not t:
        raise not_found("trigger")
    ev = db.one("select * from events where id = :id", {"id": t["event_id"]}) if t.get("event_id") else None
    from ..services import area_detector
    area = area_detector.ward_day(t["ward_code"], t["date"])
    names = {r["id"]: r["display_name"] for r in db.all("select id, display_name from merchants where ward_code = :w",
                                                         {"w": t["ward_code"]})}
    ms = [{**m, "display_name": names.get(m["merchant_id"])} for m in area["merchants"]]
    pays = db.all(PAYOUT_SQL + "where p.trigger_id = :t order by p.amount_paise desc", {"t": trigger_id})
    return {"trigger": trigger_view(t), "event": event_view(ev) if ev else None, "merchants": ms,
            "payouts": [payout_view(p) for p in pays], "explanation_en": t.get("explanation_en"),
            "explanation_hi": t.get("explanation_hi"), "simulated": True}


# ------------------------------------------------------------------ replay
class ReplayBody(BaseModel):
    date: str
    ward_code: str
    speed: float = 3600.0


@router.get("/v1/ops/replay/days")
def replay_days(ward_code: str = "L", user: User = Depends(ops_user)):
    return {"ward_code": ward_code, "peril": "heat" if replay.is_heat_ward(ward_code) else "rain",
            "items": [{"date": str(r["date"])[:10], "precip_mm": r["precip_mm"], "apparent_tmax_c": r["apparent_tmax_c"],
                       "tmax_c": r.get("tmax_c")} for r in replay.top_days(ward_code)]}


@router.post("/v1/ops/replay")
def start_replay(body: ReplayBody, user: User = Depends(ops_user)):
    try:
        date.fromisoformat(body.date)
    except ValueError as e:
        raise ApiError(422, "validation_error", "date must be YYYY-MM-DD") from e
    if not get_db().one("select code from wards where code = :c", {"c": body.ward_code}):
        raise not_found("ward")
    rid = replay.register(body.date, body.ward_code, body.speed)
    return {"replay_id": rid, "stream_url": f"/v1/ops/replay/stream?replay_id={rid}", "date": body.date,
            "ward_code": body.ward_code, "hours": 24, "speed": body.speed}


@router.get("/v1/ops/replay/stream")
def replay_stream(replay_id: str | None = None, date_: str | None = Query(None, alias="date"),
                  ward_code: str | None = None, speed: float = 3600.0, user: User = Depends(ops_user)):
    if replay_id:
        r = replay.lookup(replay_id)
        if not r:
            raise not_found("replay")
        date_, ward_code, speed = r["date"], r["ward_code"], r["speed"]
    if not (date_ and ward_code):
        raise ApiError(422, "validation_error", "pass replay_id, or date and ward_code")
    return StreamingResponse(replay.stream(date_, ward_code, speed), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/v1/ops/backtest")
def backtest(user: User = Depends(ops_user)):
    b = artifacts.load_json("backtest.json")
    if not b:
        raise ApiError(404, "not_found", "backtest.json missing: run ml/04_backtest.py")
    return b


@router.get("/v1/ops/lender-sim")
def lender(user: User = Depends(ops_user)):
    return lender_sim.compute()


class SettingsBody(BaseModel):
    trigger_mode: str = Field(pattern="^(weather_only|dual)$")


@router.get("/v1/ops/settings")
def get_settings(user: User = Depends(ops_user)):
    return runtime.snapshot()


@router.post("/v1/ops/settings")
def post_settings(body: SettingsBody, user: User = Depends(ops_user)):
    if settings.settings_read_only:
        raise ApiError(403, "forbidden", "Settings are read-only on this deployment")
    runtime.set_trigger_mode(body.trigger_mode)
    get_db().insert("audit_log", {"actor": user.email or user.id, "action": "settings.trigger_mode",
                                  "payload": {"trigger_mode": body.trigger_mode},
                                  "created_at": datetime.now(timezone.utc).isoformat()}, returning=False)
    return runtime.snapshot()


@router.get("/v1/ops/fraud-flags")
def fraud_flags(user: User = Depends(ops_user)):
    rows = get_db().all("select f.*, m.display_name, m.ward_code from fraud_flags f join merchants m on "
                        "m.id = f.merchant_id order by f.date desc, f.score desc limit 100")
    return {"items": rows, "simulated": True}


@router.get("/v1/ops/telegram/status")
def telegram_status(user: User = Depends(ops_user)):
    return telegram.health()


class TelegramTestBody(BaseModel):
    chat_id: str | None = None
    message: str | None = Field(default=None, max_length=500)


@router.post("/v1/ops/telegram/test")
def telegram_test(body: TelegramTestBody | None = None, user: User = Depends(ops_user)):
    res = telegram.notify_test(body.chat_id if body else None, body.message if body else None)
    if res.get("skipped"):
        raise ApiError(503, "upstream_unavailable", res.get("reason") or "Telegram is not configured")
    if not res.get("ok"):
        raise ApiError(502, "upstream_unavailable", res.get("error") or "Telegram sendMessage failed")
    return res


class EarlyWarningBody(BaseModel):
    as_of: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    send: bool = True


@router.post("/v1/ops/early-warning/run")
def early_warning_run(body: EarlyWarningBody | None = None, user: User = Depends(ops_user)):
    """Score all wards with the Hugging Face nowcasters. `as_of` = a past date to show what the model would have said."""
    b = body or EarlyWarningBody()
    return early_warning.run(b.as_of, b.send)
