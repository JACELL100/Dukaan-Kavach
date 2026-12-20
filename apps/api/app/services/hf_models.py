"""The three Dukaan Kavach models, published on Hugging Face and loaded lazily at runtime.

  rain_nowcaster   P(tomorrow's ward rainfall >= 115.6 mm)          (real Open-Meteo/ERA5 weather, 2003..)
  heat_nowcaster   P(tomorrow's ward apparent max temp >= 40 C)
  news_classifier  headline -> none | rain | flood | heat | bandh | power   (EN/HI/MR)

Files are downloaded once from https://huggingface.co/<repo> into a temp cache. Every function returns None
if the model can't be loaded, so the product keeps working without them.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from pathlib import Path

import httpx
import joblib
import numpy as np
import pandas as pd

from ..config import settings
from ..db import get_db

log = logging.getLogger("hf_models")
REPO = os.environ.get("HF_MODELS_REPO", "JacellJamble/dukaan-kavach-models")
CACHE = Path(tempfile.gettempdir()) / "dk_models"
_lock = threading.Lock()
_models: dict[str, object] = {}
_failed: dict[str, float] = {}


def url(name: str) -> str:
    return f"https://huggingface.co/{REPO}/resolve/main/{name}"


def _fetch(name: str) -> Path | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / name
    if p.exists():
        return p
    if _failed.get(name, 0) > time.time():
        return None
    h = {"Authorization": f"Bearer {settings.hf_api_token}"} if settings.hf_api_token else {}
    try:
        r = httpx.get(url(name), headers=h, follow_redirects=True, timeout=60)
        r.raise_for_status()
        p.write_bytes(r.content)
        return p
    except Exception as e:  # noqa: BLE001
        log.warning("hf model %s unavailable: %s", name, str(e)[:120])
        _failed[name] = time.time() + 600
        return None


def _load(name: str):
    with _lock:
        if name in _models:
            return _models[name]
        p = _fetch(f"{name}.joblib")
        if not p:
            return None
        try:
            _models[name] = joblib.load(p)
        except Exception as e:  # noqa: BLE001
            log.warning("hf model %s failed to load: %s", name, str(e)[:160])
            _failed[f"{name}.joblib"] = time.time() + 600
            p.unlink(missing_ok=True)
            return None
        return _models[name]


def _features(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    for c in ["precip_mm", "tmax_c", "tmin_c", "apparent_tmax_c"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.sort_values("date").ffill().fillna(0)
    df["p3"] = df["precip_mm"].rolling(3, min_periods=1).sum()
    df["p7"] = df["precip_mm"].rolling(7, min_periods=1).sum()
    df["p14"] = df["precip_mm"].rolling(14, min_periods=1).sum()
    df["a3"] = df["apparent_tmax_c"].rolling(3, min_periods=1).mean()
    df["a7"] = df["apparent_tmax_c"].rolling(7, min_periods=1).mean()
    df["trange"] = df["tmax_c"] - df["tmin_c"]
    d = pd.to_datetime(df["date"])
    doy = d.dt.dayofyear
    df["doy_sin"], df["doy_cos"] = np.sin(2 * np.pi * doy / 365.25), np.cos(2 * np.pi * doy / 365.25)
    df["month"] = d.dt.month
    return df


_nc_cache: dict[str, tuple[float, dict]] = {}


def nowcast(ward_code: str, as_of: str | None = None) -> dict | None:
    """Tomorrow's trigger probabilities for a ward from its last 14 days of real weather (optionally as of a past date)."""
    ck = f"{ward_code}:{as_of or ''}"
    hit = _nc_cache.get(ck)
    if hit and hit[0] > time.time():
        return hit[1]
    rain, heat = _load("rain_nowcaster"), _load("heat_nowcaster")
    if not rain and not heat:
        return None
    rows = get_db().all("select date, precip_mm, tmax_c, tmin_c, apparent_tmax_c from weather_daily where ward_code = :w "
                        "and date <= :d order by date desc limit 14", {"w": ward_code, "d": as_of or "9999-12-31"})
    if not rows:
        return None
    df = _features(rows)
    out: dict = {"as_of": str(df["date"].iloc[-1])[:10], "repo": REPO, "source": "huggingface"}
    for key, m in (("rain_trigger_prob", rain), ("heat_prob", heat)):
        if m:
            x = df[m["features"]].iloc[[-1]]
            out[key] = round(float(m["model"].predict_proba(x)[0, 1]), 4)
            out[key.replace("_prob", "_model")] = m["version"]
    _nc_cache[ck] = (time.time() + 1800, out)
    return out


def classify_headline(text: str) -> dict | None:
    m = _load("news_classifier")
    if not m:
        return None
    probs = m["model"].predict_proba([text])[0]
    i = int(np.argmax(probs))
    return {"label": str(m["classes"][i]), "confidence": round(float(probs[i]), 4), "model": m["version"]}


def metrics() -> dict | None:
    p = _fetch("metrics.json")
    return json.loads(p.read_text()) if p else None
