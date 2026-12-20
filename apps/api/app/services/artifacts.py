"""Model artifacts + precomputed tables, loaded lazily once (small: fits Render's 512 MB)."""
from __future__ import annotations

import json
import threading
from functools import lru_cache
from pathlib import Path

from ..config import settings

_lock = threading.Lock()


def path(name: str) -> Path:
    return Path(settings.artifacts_dir) / name


@lru_cache(maxsize=None)
def load_json(name: str) -> dict | None:
    p = path(name)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


@lru_cache(maxsize=None)
def load_joblib(name: str):
    p = path(name)
    if not p.exists():
        return None
    import joblib
    with _lock:
        return joblib.load(p)


def model_version() -> str:
    if settings.model_version:
        return settings.model_version
    m = load_json("metrics.json")
    return (m or {}).get("model_version", "untrained")


def pricing_table(ward: str) -> dict:
    t = load_json("pricing_tables.json") or {"wards": {}}
    if ward in t["wards"]:
        return t["wards"][ward]
    # wards added after the pricing run (e.g. the Nagpur heat-belt wards): use the ward's real trigger frequency
    from ..db import get_db
    w = get_db().one("select trigger_freq_per_year, flood_risk, heat_risk from wards where code = :c", {"c": ward}) or {}
    return {"lambda": float(w.get("trigger_freq_per_year") or 1.0), "alr_samples": [0.15, 0.18, 0.2],
            "flood_risk": float(w.get("flood_risk") or 0.1), "heat_risk": float(w.get("heat_risk") or 0.5)}


def area_stats(ward: str) -> dict:
    return (load_json("area_stats.json") or {}).get(ward) or {"median": 0.0, "mad": 0.05}
