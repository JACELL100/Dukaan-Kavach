"""Load real + simulated data from ml/data and ml/artifacts into the database.

Target selection (same rule as the API, apps/api/app/db.py):
  * DATABASE_URL set (env or apps/api/.env)  -> Supabase Postgres (bulk COPY + upsert)
  * otherwise                                 -> local SQLite at apps/api/data/local.db (LOCAL_DB_PATH)
  --sqlite forces the local SQLite target even when DATABASE_URL is set.
When SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY are set, model artifacts are also uploaded to Storage bucket `models/`.
Idempotent: re-running upserts.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pandas as pd

from common import ART, DATA

API = Path(__file__).resolve().parents[1] / "apps" / "api"
sys.path.insert(0, str(API))

if "--sqlite" in sys.argv:
    os.environ["DATABASE_URL"] = ""


def rows(df: pd.DataFrame, cols: list[str]) -> list[tuple]:
    out = df[cols].astype(object).where(df[cols].notna(), None)
    return [tuple(r) for r in out.itertuples(index=False, name=None)]


def main() -> None:
    from app.config import settings
    if "--sqlite" in sys.argv:
        settings.database_url = ""
    from app.db import get_db
    db = get_db()
    print("target:", db.kind)
    t0 = time.time()
    if "--headlines-only" in sys.argv:
        load_headlines(db)
        return
    wards = json.loads((DATA / "wards.json").read_text())
    tables = json.loads((ART / "pricing_tables.json").read_text())
    pins = pd.read_csv(DATA / "pincodes.csv", dtype={"pincode": str})
    wr = []
    for code, w in wards.items():
        tw = tables["wards"][code]
        loc = sorted(set(pins[pins.ward_code == code].post_office)) + [w["name"]]
        wr.append((code, w["name"], w["bmc_ward"], w["geometry"], w["centroid_lat"], w["centroid_lon"],
                   tw["flood_risk"], tw["heat_risk"], tw["lambda"], loc))
    cols = ["code", "name", "bmc_ward", "geojson", "centroid_lat", "centroid_lon", "flood_risk", "heat_risk",
            "trigger_freq_per_year", "localities"]
    db.bulk_insert("wards", cols, wr, "code", cols[1:])
    print("wards", len(wr))

    m = pd.read_parquet(DATA / "merchants.parquet")
    m["created_at"] = "2023-01-01T00:00:00+00:00"
    mc = ["id", "display_name", "category", "ward_code", "lat", "lon", "pincode", "osm_id", "is_demo", "is_gamer",
          "created_at"]
    db.bulk_insert("merchants", mc, rows(m, mc), "id", [c for c in mc if c != "id"])
    print("merchants", len(m))

    def load(name: str, table: str, cols: list[str], key: str, update: list[str], chunk: int = 100_000,
             transform=None) -> None:
        df = pd.read_parquet(DATA / name)
        if transform:
            df = transform(df)
        n = 0
        for i in range(0, len(df), chunk):
            n += db.bulk_insert(table, cols, rows(df.iloc[i:i + chunk], cols), key, update)
        print(f"{table:15} {len(df):>8,} rows ({time.time() - t0:.0f}s)")

    def ds(df):
        df["date"] = df["date"].astype(str)
        return df
    load("daily_sales.parquet", "daily_sales", ["merchant_id", "date", "amount_paise", "txn_count", "paytm_share"],
         "merchant_id, date", ["amount_paise", "txn_count", "paytm_share"], transform=ds)
    load("hourly_sales.parquet", "hourly_sales", ["merchant_id", "ts", "amount_paise"], "merchant_id, ts",
         ["amount_paise"])

    def wdt(df):
        df["date"] = df["date"].astype(str)
        df["source"] = df["source"].fillna("open-meteo-archive")
        return df
    load("weather_daily.parquet", "weather_daily",
         ["ward_code", "date", "precip_mm", "tmax_c", "tmin_c", "apparent_tmax_c", "source"], "ward_code, date",
         ["precip_mm", "tmax_c", "tmin_c", "apparent_tmax_c", "source"], transform=wdt)

    def wht(df):
        df["ts"] = pd.to_datetime(df.ts_local).dt.tz_localize("Asia/Kolkata").dt.tz_convert("UTC").map(
            lambda x: x.isoformat())
        return df
    load("weather_hourly.parquet", "weather_hourly", ["ward_code", "ts", "precip_mm", "temp_c", "apparent_temp_c"],
         "ward_code, ts", ["precip_mm", "temp_c", "apparent_temp_c"], transform=wht)
    load("forecasts.parquet", "forecasts",
         ["merchant_id", "date", "expected_paise", "p10_paise", "p90_paise", "model_version"],
         "merchant_id, date, model_version", ["expected_paise", "p10_paise", "p90_paise"], transform=ds)
    load("loans.parquet", "loans", ["id", "merchant_id", "lender", "principal_paise", "daily_emi_paise",
                                    "outstanding_paise", "status", "created_at"], "id",
         ["daily_emi_paise", "outstanding_paise", "status"])
    load("emi_ledger.parquet", "emi_ledger", ["loan_id", "merchant_id", "date", "amount_paise", "status"],
         "loan_id, date", ["amount_paise", "status"], transform=ds)

    load_headlines(db)
    db.bulk_insert("app_settings", ["key", "value"], [("trigger_mode", json.dumps("weather_only"))], "key")
    print(f"done in {time.time() - t0:.0f}s")
    upload_artifacts(settings)


def load_headlines(db) -> None:
    hp = DATA / "replay_headlines.csv"
    if hp.exists():
        import uuid
        h = pd.read_csv(hp).dropna(subset=["url"]).drop_duplicates("url")
        h["id"] = [str(uuid.uuid5(uuid.NAMESPACE_URL, u)) for u in h.url]
        h["ward_code"] = None
        h["published_at"] = pd.to_datetime(h.published_at, format="%Y%m%dT%H%M%SZ", errors="coerce", utc=True).map(
            lambda x: None if pd.isna(x) else x.isoformat())
        c = ["id", "date", "ward_code", "title", "url", "source", "published_at"]
        db.bulk_insert("replay_headlines", c, rows(h, c), "url", ["title", "date"])
        print("replay_headlines", len(h))


def upload_artifacts(settings) -> None:
    if not (settings.supabase_url and settings.supabase_service_role_key):
        print("storage upload skipped (SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY not set)")
        return
    import httpx
    key = settings.supabase_service_role_key
    h = {"apikey": key, "Authorization": f"Bearer {key}", "x-upsert": "true"}
    version = json.loads((ART / "metrics.json").read_text())["model_version"]
    for f in ("forecaster.joblib", "loss_model.joblib", "metrics.json", "pricing_tables.json", "backtest.json",
              "area_stats.json"):
        p = ART / f
        if not p.exists():
            continue
        url = f"{settings.supabase_url.rstrip('/')}/storage/v1/object/models/{version}/{f}"
        r = httpx.post(url, headers={**h, "Content-Type": "application/octet-stream"}, content=p.read_bytes(),
                       timeout=120)
        print("storage", f, r.status_code if r.status_code >= 300 else "ok")


if __name__ == "__main__":
    main()
