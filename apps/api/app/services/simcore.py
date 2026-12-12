"""Deterministic core of the weather-driven sales simulator (plan 7.1).

Merchant sales have no public source, so they are SIMULATED. The disruption effect is driven by REAL Open-Meteo
weather. This module is pure (numpy only) and is shared by ml/02_generate_sales.py, the live tick job and the replay.
"""
from __future__ import annotations

import hashlib
import math
import uuid

import numpy as np

NAMESPACE = uuid.UUID("6f1d8a52-3c1e-4b8a-9f0e-6b6f5d0c1a11")

# category: (median daily sales in rupees, lognormal sigma across merchants, avg ticket rupees, display label)
CATEGORY = {
    "kirana": (7500, 0.45, 120, "Kirana"),
    "chemist": (9000, 0.45, 260, "Chemist"),
    "bakery_sweets": (6000, 0.45, 90, "Bakery"),
    "tea_snacks": (3500, 0.40, 35, "Tea stall"),
    "mobile_recharge": (5000, 0.50, 210, "Mobile"),
}
# Mon..Sun multipliers
WEEKDAY = {
    "kirana": [0.97, 0.95, 0.96, 0.98, 1.02, 1.08, 1.10],
    "chemist": [1.03, 1.00, 1.00, 1.00, 1.00, 0.98, 0.92],
    "bakery_sweets": [0.94, 0.93, 0.95, 0.97, 1.03, 1.10, 1.15],
    "tea_snacks": [1.04, 1.04, 1.03, 1.03, 1.03, 0.95, 0.85],
    "mobile_recharge": [1.00, 0.98, 0.98, 0.99, 1.01, 1.05, 1.00],
}
# share of the day's sales by IST hour (0..23); shops open ~7:00-22:30
_BASE_HOURS = np.array([0, 0, 0, 0, 0, 0, 0.2, 0.8, 1.2, 1.3, 1.2, 1.1, 1.1, 1.0, 0.8, 0.8, 0.9, 1.2, 1.6, 1.8,
                        1.6, 1.1, 0.5, 0.1])
_TEA_HOURS = np.array([0, 0, 0, 0, 0, 0.3, 1.2, 1.8, 1.8, 1.4, 1.1, 1.0, 1.0, 0.9, 0.9, 1.1, 1.4, 1.6, 1.5, 1.2,
                       0.8, 0.4, 0.1, 0])
HOUR_PROFILE = {c: (_TEA_HOURS if c == "tea_snacks" else _BASE_HOURS) / (_TEA_HOURS if c == "tea_snacks"
                                                                          else _BASE_HOURS).sum() for c in CATEGORY}


def merchant_uuid(osm_id: str) -> str:
    return str(uuid.uuid5(NAMESPACE, osm_id))


def stable_seed(*parts) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


def rain_drop(precip_mm):
    """Area-wide fractional sales drop from daily rain: ~10% at 64 mm, ~45% at 115 mm, ~78% at 200 mm+."""
    x = np.asarray(precip_mm, dtype=float)
    return 0.80 / (1.0 + np.exp(-(x - 109.2) / 23.2))


def heat_drop(apparent_tmax_c):
    x = np.asarray(apparent_tmax_c, dtype=float)
    return np.clip((x - 39.0) * 0.025, 0.0, 0.20)


def area_drop(precip_mm, apparent_tmax_c, prev_precip_mm):
    """Combined area disruption (0..0.85) incl. a 30% hangover from yesterday's rain."""
    r = rain_drop(precip_mm)
    h = heat_drop(apparent_tmax_c)
    hang = 0.3 * rain_drop(prev_precip_mm)
    return np.clip(1 - (1 - r) * (1 - h) * (1 - hang), 0, 0.85)


def hourly_rain_drop(precip_mm_hour):
    """Intra-day: fraction of that hour's footfall lost to rain falling in that hour (and waterlogging)."""
    x = np.asarray(precip_mm_hour, dtype=float)
    return 0.92 / (1.0 + np.exp(-(x - 9.0) / 3.5))


def hourly_heat_drop(apparent_temp_c, hour):
    x = np.asarray(apparent_temp_c, dtype=float)
    afternoon = np.isin(np.asarray(hour), np.arange(12, 17))
    return np.where(afternoon, np.clip((x - 38.0) * 0.04, 0, 0.35), 0.0)


def split_hourly(daily_expected_paise: float, category: str, precip_by_hour, apparent_by_hour,
                 rng: np.random.Generator | None = None, carry_waterlogging: bool = True):
    """Split a counterfactual daily amount into 24 hourly amounts (expected) and weather-hit amounts (actual).

    Waterlogging: once cumulative rain passes 60 mm the street stays slow for the rest of the day.
    """
    prof = HOUR_PROFILE.get(category, HOUR_PROFILE["kirana"])
    expected = daily_expected_paise * prof
    p = np.asarray(precip_by_hour, dtype=float)
    hrs = np.arange(24)
    drop = hourly_rain_drop(p)
    if carry_waterlogging:
        cum = np.cumsum(p)
        drop = np.maximum(drop, 0.85 / (1 + np.exp(-(cum - 110) / 25)))
    drop = 1 - (1 - drop) * (1 - hourly_heat_drop(apparent_by_hour, hrs))
    noise = rng.lognormal(0, 0.08, 24) if rng is not None else 1.0
    actual = expected * (1 - drop) * noise
    return expected, actual


def display_name(category: str, seq: int, ward_name: str) -> str:
    return f"{CATEGORY[category][3]} · M-{1000 + seq} · {ward_name.split('/')[0].strip()}"


def round_half(x: float) -> int:
    return int(math.floor(x + 0.5))
