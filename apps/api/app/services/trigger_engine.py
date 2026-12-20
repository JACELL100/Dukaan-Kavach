"""Trigger engine (plan 7.9).

index_fired = precip >= 115.6 mm (IMD very heavy) OR heat rule OR confirmed bandh/curfew/power/flood event
area_fired  = ALR >= 0.30 AND z >= 3 AND n >= 20
fired       = index_fired (weather_only; area logged as shadow)  |  index_fired AND area_fired (dual)
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from ..db import get_db
from . import area_detector, artifacts, chain, explainer, payout_engine, runtime, telegram
from .hashing import bps, milli, sha256_hex

TRIGGER_NS = uuid.UUID("9e0c3f7a-1b2d-4e5f-8a9b-c0d1e2f3a4b5")
WARD_CODES = ["L", "FN", "GN", "KE", "MW", "PN"]


def heat_fired(tmax: float | None, normal: float | None) -> bool:
    if tmax is None:
        return False
    if tmax >= runtime.HEAT_ABS:
        return True
    return normal is not None and tmax >= runtime.HEAT_MIN and tmax - normal >= runtime.HEAT_ANOM


def decide(index_fired: bool, area_fired: bool, mode: str) -> tuple[bool, bool]:
    """-> (fired, shadow). shadow=True means the area signal was only logged."""
    if mode == "dual":
        return index_fired and area_fired, False
    return index_fired, True


def evidence_record(t: dict) -> dict:
    return {"trigger_id": t["id"], "ward_code": t["ward_code"], "date": t["date"], "mode": t["mode"],
            "peril": t["peril"], "index_name": t["index_name"], "index_value_milli": milli(t["index_value"]),
            "threshold_milli": milli(t["threshold"]), "area_loss_ratio_bps": bps(t["area_loss_ratio"] or 0),
            "area_z_milli": milli(t["area_z"] or 0), "predicted_alr_bps": bps(t["predicted_alr"] or 0),
            "area_expected_paise": int(t["area_expected_paise"] or 0), "area_actual_paise": int(t["area_actual_paise"] or 0),
            "n_merchants": int(t["n_merchants"] or 0), "area_fired": bool(t["area_fired"]), "fired": bool(t["fired"]),
            "event_id": t.get("event_id"), "model_version": t["model_version"], "weather_source": "open-meteo"}


def _weather(ward: str, d: date) -> dict:
    db = get_db()
    w = db.one("select * from weather_daily where ward_code = :w and date = :d", {"w": ward, "d": d.isoformat()}) or {}
    prev = db.one("select precip_mm from weather_daily where ward_code = :w and date < :d order by date desc limit 1",
                  {"w": ward, "d": d.isoformat()}) or {}
    doy = d.timetuple().tm_yday
    normal = db.scalar("select avg(tmax_c) as n from weather_daily where ward_code = :w and date < '2023-01-01' and "
                       + ("cast(strftime('%j', date) as integer)" if db.kind == "sqlite" else "extract(doy from date)")
                       + " between :a and :b", {"w": ward, "a": doy - 7, "b": doy + 7})
    return {"precip_mm": float(w.get("precip_mm") or 0), "tmax_c": w.get("tmax_c"),
            "apparent_tmax_c": float(w.get("apparent_tmax_c") or 30), "prev_precip_mm": float(prev.get("precip_mm") or 0),
            "tmax_normal": normal, "has_weather": bool(w)}


def evaluate(ward: str, d: date, mode: str | None = None, replay: bool = False, pay: bool = True) -> dict:
    db = get_db()
    mode = mode or runtime.trigger_mode()
    ward_row = db.one("select name from wards where code = :c", {"c": ward}) or {"name": ward}
    w = _weather(ward, d)
    ev = db.one("select * from events where ward_code = :w and status = 'confirmed' and peril in "
                "('bandh','power','flood') and substr(cast(starts_at as text), 1, 10) <= :d and "
                "substr(cast(coalesce(ends_at, starts_at) as text), 1, 10) >= :d order by confidence desc limit 1",
                {"w": ward, "d": d.isoformat()})
    rain = w["precip_mm"] >= runtime.RAIN_MM
    heat = heat_fired(w["tmax_c"], w["tmax_normal"])
    if rain or not (heat or ev):
        peril, index_name, index_value, threshold = "rain", "precip_mm", w["precip_mm"], runtime.RAIN_MM
    elif heat:
        peril, index_name, index_value, threshold = "heat", "tmax_c", float(w["tmax_c"]), runtime.HEAT_MIN
    else:
        peril, index_name, index_value, threshold = ev["peril"], "event_confidence", float(ev["confidence"]), 0.8
    index_fired = rain or heat or ev is not None
    area = area_detector.ward_day(ward, d)
    fired, shadow = decide(index_fired, area["fired"], mode)
    pred = area_detector.predicted_alr(w["precip_mm"], w["apparent_tmax_c"], w["prev_precip_mm"])
    tid = str(uuid.uuid5(TRIGGER_NS, f"{ward}:{d.isoformat()}:{mode}"))
    t = {"id": tid, "event_id": ev["id"] if ev else None, "ward_code": ward, "date": d.isoformat(), "mode": mode,
         "peril": peril, "index_name": index_name, "index_value": round(index_value, 3), "threshold": threshold,
         "area_expected_paise": area["expected_paise"], "area_actual_paise": area["actual_paise"],
         "area_loss_ratio": None if area["alr"] is None else round(area["alr"], 4),
         "area_z": None if area["z"] is None else round(area["z"], 3), "area_fired": area["fired"],
         "predicted_alr": round(pred, 4), "n_merchants": area["n"], "fired": fired, "shadow": shadow,
         "model_version": artifacts.model_version(), "created_at": datetime.now(timezone.utc).isoformat()}
    ev_rec = evidence_record(t)
    ev_rec["weather"] = {"precip_mm_milli": milli(w["precip_mm"]), "prev_precip_mm_milli": milli(w["prev_precip_mm"]),
                         "apparent_tmax_c_milli": milli(w["apparent_tmax_c"])}
    t["evidence"] = ev_rec
    t["evidence_hash"] = sha256_hex(ev_rec)
    n = {"ward_name": ward_row["name"], "date": d.isoformat(), "index_name": index_name, "index_value": index_value,
         "threshold": threshold, "mode": mode, "fired": fired, "alr": area["alr"], "n": area["n"]}
    t["explanation_en"], t["explanation_hi"] = explainer.trigger_template(n)
    existing = db.one("select * from triggers where id = :id", {"id": tid})
    # A fired trigger is immutable once written (its hash may be on chain / payouts reference it).
    if existing and (existing.get("evidence_hash") == t["evidence_hash"] or existing.get("fired")):
        row = existing
    else:
        upd = [k for k in t if k not in ("id", "created_at")]
        row = db.insert("triggers", t, on_conflict="ward_code, date, mode", update=upd)
    # Record fired triggers on chain, including ones created before the program was deployed.
    if row.get("fired") and not row.get("chain_signature"):
        chain.enqueue("trigger", row["id"])
    payouts = payout_engine.pay_trigger(row, ward_row["name"], replay=replay) if (row["fired"] and pay) else []
    if row["fired"] and (payouts or not (existing and existing.get("fired"))):
        telegram.notify_trigger_fired(row, ward_row["name"], n_payouts=len(payouts), replay=replay)
    row["payouts_created"] = len(payouts)
    row["chain"] = chain.status_block(row.get("chain_signature"), row.get("chain_pda"), bool(row["fired"]))
    return {"trigger": row, "payouts": payouts, "area": area}


def run(d: date | None = None, wards: list[str] | None = None, mode: str | None = None) -> dict:
    d = d or date.today()
    out = []
    for w in wards or [r["code"] for r in get_db().all("select code from wards order by code")]:
        r = evaluate(w, d, mode)
        out.append({"ward_code": w, "fired": r["trigger"]["fired"], "index_value": r["trigger"]["index_value"],
                    "alr": r["trigger"]["area_loss_ratio"], "payouts": len(r["payouts"])})
    return {"date": d.isoformat(), "mode": mode or runtime.trigger_mode(), "wards": out}
