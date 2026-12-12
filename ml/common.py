"""Shared config for the ml/ pipeline. Only configuration lives here (which wards the pilot covers, thresholds);
all data is fetched from real public sources by 01_fetch_real_data.py."""
from __future__ import annotations

import json
import time
from datetime import date, timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
ART = ROOT / "artifacts"
DATA.mkdir(exist_ok=True)
ART.mkdir(exist_ok=True)

SEED = 20261220

# Pilot wards (plan 7.1). code -> (BMC ward name in DataMeet file, display name)
WARDS = {
    "L": ("L", "Kurla"),
    "FN": ("F/N", "Sion / Matunga"),
    "GN": ("G/N", "Dharavi"),
    "KE": ("K/E", "Andheri East"),
    "MW": ("M/W", "Chembur"),
    "PN": ("P/N", "Malad"),
}

# IMD thresholds (plan section 4)
RAIN_HEAVY = 64.5
RAIN_VERY_HEAVY = 115.6
RAIN_EXTREME = 204.5
HEAT_ABS = 45.0
HEAT_MIN = 40.0
HEAT_ANOM = 4.5

SALES_START = date(2023, 1, 1)
ERA5_START = date(2003, 1, 1)
# ERA5 in the Open-Meteo archive lags ~5 days behind real time.
ARCHIVE_END = date.today() - timedelta(days=6)

CATEGORIES = ["kirana", "chemist", "bakery_sweets", "tea_snacks", "mobile_recharge"]

UA = {"User-Agent": "dukaan-kavach-hackathon/0.1 (research prototype)"}


def get_json(url: str, params: dict | None = None, tries: int = 4, timeout: float = 120.0, method: str = "GET",
             data: dict | None = None) -> dict:
    last = None
    for i in range(tries):
        try:
            with httpx.Client(timeout=timeout, headers=UA, follow_redirects=True) as c:
                r = c.request(method, url, params=params, data=data)
            if r.status_code == 429 or r.status_code >= 500:
                last = RuntimeError(f"{r.status_code} {r.text[:200]}")
                time.sleep(65 if r.status_code == 429 else 5 * (i + 1))
                continue
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, json.JSONDecodeError) as e:  # noqa: PERF203
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"GET {url} failed: {last}")


def heat_flag(tmax: float, normal: float | None) -> bool:
    if tmax is None:
        return False
    if tmax >= HEAT_ABS:
        return True
    return normal is not None and tmax >= HEAT_MIN and (tmax - normal) >= HEAT_ANOM
