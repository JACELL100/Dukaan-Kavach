"""Real weather from Open-Meteo (forecast + GloFAS flood). Ingest job + 15-minute cached live view."""
from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import date, datetime, timedelta, timezone

import httpx

from ..db import get_db
from . import runtime

_cache: dict[str, tuple[float, dict]] = {}
_lock = threading.Lock()
EVENT_NS = uuid.UUID("5a1c2d3e-4f50-4617-8293-a4b5c6d7e8f9")
IST = timezone(timedelta(hours=5, minutes=30))


HEADERS = {"User-Agent": "dukaan-kavach/1.0 (hackathon prototype)"}
FORECAST_FIELDS = {
    "timezone": "Asia/Kolkata", "past_days": 2, "forecast_days": 7,
    "current": "temperature_2m,apparent_temperature,precipitation",
    "hourly": "precipitation,temperature_2m,apparent_temperature,precipitation_probability",
    "daily": "precipitation_sum,temperature_2m_max,temperature_2m_min,apparent_temperature_max,"
             "precipitation_probability_max"}


def _get(url: str, params: dict, attempts: int = 4):
    """GET with backoff. Shared hosting IPs (e.g. Render) are often rate-limited by Open-Meteo (429)."""
    last = "no response"
    for i in range(attempts):
        try:
            r = httpx.get(url, params=params, timeout=20, headers=HEADERS)
            if r.status_code == 429:
                last = "rate limited (429)"
                wait = r.headers.get("Retry-After")
                time.sleep(min(float(wait), 20) if wait and wait.isdigit() else 3 * (2 ** i))
                continue
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            last = str(e)[:160]
            time.sleep(1 + i)
    raise RuntimeError(f"Open-Meteo unavailable: {last}")


def fetch_ward(ward: dict) -> dict:
    return _get("https://api.open-meteo.com/v1/forecast",
                {"latitude": ward["centroid_lat"], "longitude": ward["centroid_lon"], **FORECAST_FIELDS})


WARDS_SQL = "select code, name, centroid_lat, centroid_lon from wards order by code"
RAW_KEY = "openmeteo_forecast_raw"
RAW_FRESH_S = 45 * 60


def request_spec(wards: list[dict]) -> dict:
    """The exact Open-Meteo request for all wards. GitHub Actions fetches it (Render's shared IP is rate-limited)."""
    return {"url": "https://api.open-meteo.com/v1/forecast",
            "params": {"latitude": ",".join(str(w["centroid_lat"]) for w in wards),
                       "longitude": ",".join(str(w["centroid_lon"]) for w in wards), **FORECAST_FIELDS},
            "wards": [w["code"] for w in wards]}


def _store_raw(forecasts: list[dict], via: str) -> None:
    get_db().insert("app_settings", {"key": RAW_KEY, "value": json.dumps(
        {"fetched_at": time.time(), "via": via, "forecasts": forecasts}),
        "updated_at": datetime.now(timezone.utc).isoformat()}, on_conflict="key", update=["value", "updated_at"],
        returning=False)


def _load_raw() -> dict | None:
    try:
        v = get_db().scalar("select value from app_settings where key = :k", {"k": RAW_KEY})
    except Exception:  # noqa: BLE001
        return None
    if isinstance(v, str):
        v = json.loads(v)
    return v if isinstance(v, dict) and v.get("forecasts") else None


def fetch_wards(wards: list[dict], attempts: int = 4, allow_stale: bool = True) -> list[dict]:
    """Real Open-Meteo forecast for all wards in one request. Falls back to the last stored real fetch."""
    spec = request_spec(wards)
    try:
        js = _get(spec["url"], spec["params"], attempts=attempts)
        out = js if isinstance(js, list) else [js]
        _store_raw(out, "api")
        return out
    except RuntimeError:
        stored = _load_raw()
        if allow_stale and stored and len(stored["forecasts"]) == len(wards):
            return stored["forecasts"]
        raise


def risk_level(precip_mm: float | None) -> str:
    p = precip_mm or 0
    return "high" if p >= runtime.RAIN_MM else "medium" if p >= 64.5 else "low"


_raw: dict[str, tuple[float, dict]] = {}


def _raw_for(code: str, db) -> dict:
    """Raw forecast for one ward; a miss refreshes ALL wards in a single Open-Meteo call (avoids 429s)."""
    with _lock:
        hit = _raw.get(code)
        if hit and hit[0] > time.time():
            return hit[1]
    wards = db.all(WARDS_SQL)
    stored = _load_raw()
    if stored and time.time() - stored["fetched_at"] < RAW_FRESH_S and len(stored["forecasts"]) == len(wards):
        data = stored["forecasts"]
    else:
        data = fetch_wards(wards, attempts=1)
    exp = time.time() + 900
    with _lock:
        for w, js in zip(wards, data):
            _raw[w["code"]] = (exp, js)
        return _raw[code][1]


def live(ward_code: str) -> dict:
    with _lock:
        hit = _cache.get(ward_code)
        if hit and hit[0] > time.time():
            return hit[1]
    db = get_db()
    w = db.one("select code, name, centroid_lat, centroid_lon from wards where code = :c", {"c": ward_code})
    if not w:
        return {}
    js = _raw_for(w["code"], db)
    now_ist = datetime.now(IST).strftime("%Y-%m-%dT%H:00")
    h = js["hourly"]
    nxt = [{"ts": datetime.fromisoformat(t).replace(tzinfo=IST).astimezone(timezone.utc).isoformat(),
            "precip_mm": p, "temp_c": tc, "precip_prob": pp}
           for t, p, tc, pp in zip(h["time"], h["precipitation"], h["temperature_2m"], h["precipitation_probability"])
           if t >= now_ist][:24]
    d = js["daily"]
    today = date.today().isoformat()
    daily = [{"date": t, "precip_mm": p, "tmax_c": mx, "tmin_c": mn, "apparent_tmax_c": ap, "precip_prob_max": pp,
              "risk": risk_level(p)}
             for t, p, mx, mn, ap, pp in zip(d["time"], d["precipitation_sum"], d["temperature_2m_max"],
                                             d["temperature_2m_min"], d["apparent_temperature_max"],
                                             d["precipitation_probability_max"]) if t >= today]
    flood = None
    try:
        f = _get("https://flood-api.open-meteo.com/v1/flood", {"latitude": w["centroid_lat"],
                                                               "longitude": w["centroid_lon"],
                                                               "daily": "river_discharge", "forecast_days": 7})
        flood = {"river_discharge_m3s": [{"date": t, "value": v} for t, v in
                                         zip(f["daily"]["time"], f["daily"]["river_discharge"])]}
    except Exception:  # noqa: BLE001
        pass
    cur = js.get("current", {})
    out = {"ward_code": w["code"], "ward_name": w["name"], "lat": w["centroid_lat"], "lon": w["centroid_lon"],
           "source": "open-meteo", "fetched_at": datetime.now(timezone.utc).isoformat(),
           "current": {"time": cur.get("time"), "temp_c": cur.get("temperature_2m"),
                       "apparent_temp_c": cur.get("apparent_temperature"), "precip_mm": cur.get("precipitation")},
           "hourly_next_24h": nxt, "daily": daily, "flood": flood,
           "rain_risk": max((x["risk"] for x in daily), key=["low", "medium", "high"].index, default="low")}
    with _lock:
        _cache[ward_code] = (time.time() + 900, out)
    return out


def ingest(forecasts: list[dict] | None = None) -> dict:
    """Job: upsert real hourly + daily weather (past 2 days .. today) for all wards; create rain/heat events.
    `forecasts` = the raw Open-Meteo response for request_spec(), fetched by the cron runner and pushed here."""
    db = get_db()
    wards = db.all(WARDS_SQL)
    if forecasts is not None:
        if len(forecasts) != len(wards):
            raise RuntimeError(f"expected {len(wards)} ward forecasts, got {len(forecasts)}")
        _store_raw(forecasts, "cron-push")
        data = forecasts
    else:
        data = fetch_wards(wards, allow_stale=False)
    today = date.today().isoformat()
    stats = {"wards": 0, "hourly": 0, "daily": 0, "events": 0}
    now_ist = datetime.now(IST).strftime("%Y-%m-%dT%H:00")
    for w, js in zip(wards, data):
        h = js["hourly"]
        hrows = [(w["code"], datetime.fromisoformat(t).replace(tzinfo=IST).astimezone(timezone.utc).isoformat(), p, tc, ap)
                 for t, p, tc, ap in zip(h["time"], h["precipitation"], h["temperature_2m"], h["apparent_temperature"])
                 if t <= now_ist and p is not None]
        stats["hourly"] += db.bulk_insert("weather_hourly", ["ward_code", "ts", "precip_mm", "temp_c", "apparent_temp_c"],
                                          hrows, "ward_code, ts", ["precip_mm", "temp_c", "apparent_temp_c"])
        d = js["daily"]
        drows = []
        for t, p, mx, mn, ap in zip(d["time"], d["precipitation_sum"], d["temperature_2m_max"],
                                    d["temperature_2m_min"], d["apparent_temperature_max"]):
            if t > today:
                continue
            if t == today:  # today's precip so far = observed hours only
                p = sum((x or 0) for tt, x in zip(h["time"], h["precipitation"]) if tt.startswith(today) and tt <= now_ist)
            drows.append((w["code"], t, p, mx, mn, ap, "open-meteo-forecast"))
            if p is not None and p >= 64.5:
                stats["events"] += _weather_event(w, t, "rain", float(p))
            if mx is not None and mx >= runtime.HEAT_MIN:
                stats["events"] += _weather_event(w, t, "heat", float(mx))
        stats["daily"] += db.bulk_insert("weather_daily", ["ward_code", "date", "precip_mm", "tmax_c", "tmin_c",
                                                           "apparent_tmax_c", "source"], drows, "ward_code, date",
                                         ["precip_mm", "tmax_c", "tmin_c", "apparent_tmax_c", "source"])
        stats["wards"] += 1
        with _lock:
            _cache.pop(w["code"], None)
    return stats


def _weather_event(w: dict, day: str, peril: str, value: float) -> int:
    db = get_db()
    key = f"weather:{w['code']}:{day}:{peril}"
    very = (peril == "rain" and value >= runtime.RAIN_MM) or (peril == "heat" and value >= runtime.HEAT_ABS)
    start = datetime.fromisoformat(day).replace(tzinfo=IST)
    label = f"{value:.1f} mm rain" if peril == "rain" else f"max {value:.1f}°C"
    row = {"id": str(uuid.uuid5(EVENT_NS, key)), "ward_code": w["code"], "peril": peril,
           "starts_at": start.astimezone(timezone.utc).isoformat(),
           "ends_at": (start + timedelta(days=1)).astimezone(timezone.utc).isoformat(), "source": "open-meteo",
           "confidence": 1.0, "status": "confirmed" if very else "detected",
           "details": {"title": f"{w['name']}: {label} (Open-Meteo)", "value": value, "severity": "high" if very else "medium"},
           "dedupe_key": key, "explanation_en": f"Open-Meteo reports {label} in {w['name']} on {day}.",
           "explanation_hi": f"{w['name']} mein {day} ko {label} (Open-Meteo).",
           "created_at": datetime.now(timezone.utc).isoformat()}
    r = db.insert("events", row, on_conflict="dedupe_key", update=["details", "status", "explanation_en",
                                                                    "explanation_hi"])
    return 1 if r else 0
