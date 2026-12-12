"""Runtime-mutable settings (TRIGGER_MODE switch for the live demo), stored in app_settings."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from ..config import settings
from ..db import get_db
from . import area_detector, artifacts

RAIN_MM = 115.6
HEAT_ABS, HEAT_MIN, HEAT_ANOM = 45.0, 40.0, 4.5


def trigger_mode() -> str:
    try:
        v = get_db().scalar("select value from app_settings where key = 'trigger_mode'")
    except Exception:  # noqa: BLE001
        v = None
    if isinstance(v, str) and v.startswith('"'):
        v = json.loads(v)
    return v if v in ("weather_only", "dual") else settings.trigger_mode


def set_trigger_mode(mode: str) -> None:
    get_db().insert("app_settings", {"key": "trigger_mode", "value": json.dumps(mode),
                                     "updated_at": datetime.now(timezone.utc).isoformat()},
                    on_conflict="key", update=["value", "updated_at"], returning=False)


def snapshot() -> dict:
    return {"trigger_mode": trigger_mode(),
            "thresholds": {"rain_mm": RAIN_MM, "heat_tmax_c": HEAT_ABS, "heat_tmax_min_c": HEAT_MIN,
                           "heat_anomaly_c": HEAT_ANOM, "alr": area_detector.ALR_T, "z": area_detector.Z_T,
                           "min_merchants": area_detector.N_T},
            "model_version": artifacts.model_version(), "waiting_days": settings.waiting_days,
            "per_event_ward_cap_paise": settings.per_event_ward_cap_paise, "read_only": settings.settings_read_only}
