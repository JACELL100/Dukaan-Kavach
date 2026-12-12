"""Fetch all REAL inputs and cache them in ml/data/.

Sources (all free, no key):
  - DataMeet Municipal Spatial Data: BMC ward boundaries (GeoJSON)
  - OpenStreetMap Overpass: real shop coordinates (names are NOT kept; plan decision 9)
  - Open-Meteo elevation API: ground elevation at shop points (flood-risk input)
  - India Post pincode API: pincodes -> locality names (news location matching)
  - Open-Meteo archive (ERA5 / best_match): daily 2003->now, hourly 2023->now per ward centroid
  - Open-Meteo flood API (GloFAS): river discharge per ward centroid
  - GDELT DOC 2.0: real headlines for the heaviest rain days (replay feed)
  - `holidays` package: Indian (Maharashtra) public holidays and festivals

Usage:  python ml/01_fetch_real_data.py [--skip-gdelt] [--refresh]
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter
from datetime import date, datetime, timedelta

import pandas as pd

from common import (ARCHIVE_END, DATA, ERA5_START, SALES_START, SEED, WARDS, get_json)

DATAMEET = "https://raw.githubusercontent.com/datameet/Municipal_Spatial_Data/master/Mumbai/BMC_Wards.geojson"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
MERCHANTS_PER_WARD = 85


# ---------------------------------------------------------------- geometry helpers
def rings(geom: dict):
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    for poly in polys:
        yield poly


def point_in_ring(x: float, y: float, ring) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-15) + xi:
            inside = not inside
        j = i
    return inside


def point_in_geom(lon: float, lat: float, geom: dict) -> bool:
    for poly in rings(geom):
        if point_in_ring(lon, lat, poly[0]) and not any(point_in_ring(lon, lat, h) for h in poly[1:]):
            return True
    return False


def ring_area_centroid(ring):
    a = cx = cy = 0.0
    for i in range(len(ring) - 1):
        x0, y0 = ring[i][0], ring[i][1]
        x1, y1 = ring[i + 1][0], ring[i + 1][1]
        cross = x0 * y1 - x1 * y0
        a += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    a *= 0.5
    if abs(a) < 1e-12:
        return 0.0, ring[0][0], ring[0][1]
    return abs(a), cx / (6 * a), cy / (6 * a)


def centroid(geom: dict):
    best = max((ring_area_centroid(p[0]) for p in rings(geom)), key=lambda t: t[0])
    return best[2], best[1]  # lat, lon


def bbox(geom: dict):
    xs, ys = [], []
    for p in rings(geom):
        for x, y in p[0]:
            xs.append(x)
            ys.append(y)
    return min(ys), min(xs), max(ys), max(xs)


# ---------------------------------------------------------------- steps
def fetch_wards() -> dict:
    print("[wards] DataMeet BMC ward boundaries")
    gj = get_json(DATAMEET)
    by_name = {f["properties"]["name"]: f for f in gj["features"]}
    out = {}
    for code, (bmc, name) in WARDS.items():
        f = by_name[bmc]
        lat, lon = centroid(f["geometry"])
        out[code] = {"code": code, "bmc_ward": bmc, "name": name, "geometry": f["geometry"],
                     "centroid_lat": round(lat, 5), "centroid_lon": round(lon, 5), "bbox": bbox(f["geometry"])}
        print(f"   {code:3} {bmc:4} {name:16} centroid=({lat:.4f},{lon:.4f})")
    (DATA / "wards.json").write_text(json.dumps(out))
    return out


def category_of(tags: dict) -> str | None:
    shop, amenity = tags.get("shop"), tags.get("amenity")
    if shop in ("convenience", "supermarket", "general", "grocery", "greengrocer", "dairy", "variety_store"):
        return "kirana"
    if shop == "chemist" or amenity == "pharmacy":
        return "chemist"
    if shop in ("bakery", "confectionery", "pastry"):
        return "bakery_sweets"
    if shop in ("tea", "kiosk") or amenity in ("cafe", "fast_food"):
        return "tea_snacks"
    if shop in ("mobile_phone", "telecommunication"):
        return "mobile_recharge"
    return None


def fetch_shops(wards: dict) -> pd.DataFrame:
    print("[shops] OSM Overpass")
    s = min(w["bbox"][0] for w in wards.values())
    w_ = min(w["bbox"][1] for w in wards.values())
    n = max(w["bbox"][2] for w in wards.values())
    e = max(w["bbox"][3] for w in wards.values())
    q = f"""[out:json][timeout:180];
(
  nwr["shop"~"^(convenience|supermarket|general|grocery|greengrocer|dairy|variety_store|chemist|bakery|confectionery|pastry|tea|kiosk|mobile_phone|telecommunication)$"]({s},{w_},{n},{e});
  nwr["amenity"~"^(pharmacy|cafe|fast_food)$"]({s},{w_},{n},{e});
);
out center tags;"""
    js = None
    for url in OVERPASS:
        try:
            js = get_json(url, method="POST", data={"data": q}, timeout=200, tries=2)
            break
        except Exception as ex:  # noqa: BLE001
            print("   overpass mirror failed:", url, ex)
    if js is None:
        sys.exit("Overpass unavailable; retry later")
    rows = []
    for el in js["elements"]:
        tags = el.get("tags", {})
        cat = category_of(tags)
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lon = el.get("lon") or (el.get("center") or {}).get("lon")
        if cat is None or lat is None:
            continue
        ward = next((c for c, w in wards.items() if point_in_geom(lon, lat, w["geometry"])), None)
        if ward is None:
            continue
        # Real business names are deliberately NOT stored (plan decision 9).
        rows.append({"osm_id": f"{el['type']}/{el['id']}", "lat": lat, "lon": lon, "category": cat,
                     "ward_code": ward, "osm_postcode": (tags.get("addr:postcode") or "").replace(" ", "")[:6]})
    df = pd.DataFrame(rows).drop_duplicates("osm_id")
    print("   shops found per ward:", df.groupby("ward_code").size().to_dict())
    rng = random.Random(SEED)
    picked = []
    for code in WARDS:
        sub = df[df.ward_code == code].sort_values("osm_id")
        idx = list(sub.index)
        rng.shuffle(idx)
        picked.append(sub.loc[idx[:MERCHANTS_PER_WARD]])
    out = pd.concat(picked).reset_index(drop=True)
    out.to_csv(DATA / "osm_shops.csv", index=False)
    print(f"   kept {len(out)} shops; categories:", out.category.value_counts().to_dict())
    return out


def fetch_elevation(shops: pd.DataFrame) -> pd.DataFrame:
    print("[elevation] Open-Meteo elevation API")
    elev = []
    for i in range(0, len(shops), 100):
        chunk = shops.iloc[i:i + 100]
        js = get_json("https://api.open-meteo.com/v1/elevation",
                      {"latitude": ",".join(f"{x:.5f}" for x in chunk.lat),
                       "longitude": ",".join(f"{x:.5f}" for x in chunk.lon)})
        elev += js["elevation"]
    shops["elevation_m"] = elev
    return shops


def fetch_pincodes(wards: dict, shops: pd.DataFrame) -> pd.DataFrame:
    print("[pincodes] India Post API")
    loc = {}
    ward_pins: dict[str, Counter] = {c: Counter() for c in wards}
    for code, pin in shops[shops.osm_postcode.str.len() == 6][["ward_code", "osm_postcode"]].itertuples(index=False):
        ward_pins[code][pin] += 1
    # also search post offices by the ward's locality name (e.g. "Kurla")
    for code, w in wards.items():
        for term in w["name"].replace("/", " ").split():
            if len(term) < 4 or term.lower() in ("east", "west"):
                continue
            try:
                js = get_json(f"https://api.postalpincode.in/postoffice/{term}", timeout=30, tries=2)
            except Exception as ex:  # noqa: BLE001
                print("   india post failed", term, ex)
                continue
            for po in (js[0].get("PostOffice") or []) if js else []:
                if po.get("District", "").lower().startswith("mumbai"):
                    ward_pins[code][po["Pincode"]] += 0  # register, low weight
    rows = []
    for code, pins in ward_pins.items():
        names = set()
        for pin in list(pins)[:12]:
            try:
                js = get_json(f"https://api.postalpincode.in/pincode/{pin}", timeout=30, tries=2)
            except Exception as ex:  # noqa: BLE001
                print("   india post failed", pin, ex)
                continue
            for po in (js[0].get("PostOffice") or []) if js else []:
                names.add(po["Name"])
                rows.append({"ward_code": code, "pincode": pin, "post_office": po["Name"],
                             "district": po.get("District"), "count_in_osm": pins[pin]})
            time.sleep(0.3)
        print(f"   {code}: {len(pins)} pincodes, {len(names)} localities")
    df = pd.DataFrame(rows)
    df.to_csv(DATA / "pincodes.csv", index=False)
    return df


def fetch_weather(wards: dict) -> None:
    print("[weather] Open-Meteo archive daily 2003->", ARCHIVE_END)
    daily, hourly, flood = [], [], []
    for code, w in wards.items():
        p = {"latitude": w["centroid_lat"], "longitude": w["centroid_lon"], "timezone": "Asia/Kolkata"}
        js = get_json("https://archive-api.open-meteo.com/v1/archive",
                      {**p, "start_date": ERA5_START.isoformat(), "end_date": ARCHIVE_END.isoformat(),
                       "daily": "precipitation_sum,temperature_2m_max,temperature_2m_min,apparent_temperature_max"})
        d = pd.DataFrame(js["daily"]).rename(columns={"time": "date", "precipitation_sum": "precip_mm",
                                                      "temperature_2m_max": "tmax_c", "temperature_2m_min": "tmin_c",
                                                      "apparent_temperature_max": "apparent_tmax_c"})
        d["ward_code"] = code
        daily.append(d)
        js = get_json("https://archive-api.open-meteo.com/v1/archive",
                      {**p, "start_date": SALES_START.isoformat(), "end_date": ARCHIVE_END.isoformat(),
                       "hourly": "precipitation,temperature_2m,apparent_temperature"})
        h = pd.DataFrame(js["hourly"]).rename(columns={"time": "ts_local", "precipitation": "precip_mm",
                                                       "temperature_2m": "temp_c", "apparent_temperature": "apparent_temp_c"})
        h["ward_code"] = code
        # The archive lags ~5 days. Fill ARCHIVE_END+1 .. yesterday from the forecast API's past_days (real
        # observations-assimilated model output), tagged with a different source.
        js = get_json("https://api.open-meteo.com/v1/forecast",
                      {**p, "past_days": 14, "forecast_days": 1,
                       "daily": "precipitation_sum,temperature_2m_max,temperature_2m_min,apparent_temperature_max",
                       "hourly": "precipitation,temperature_2m,apparent_temperature"})
        yday = (date.today() - timedelta(days=1)).isoformat()
        d2 = pd.DataFrame(js["daily"]).rename(columns={"time": "date", "precipitation_sum": "precip_mm",
                                                       "temperature_2m_max": "tmax_c", "temperature_2m_min": "tmin_c",
                                                       "apparent_temperature_max": "apparent_tmax_c"})
        d2 = d2[(d2.date > ARCHIVE_END.isoformat()) & (d2.date <= yday)].copy()
        d2["ward_code"] = code
        d["source"] = "open-meteo-archive"
        d2["source"] = "open-meteo-forecast-past"
        d = pd.concat([d, d2], ignore_index=True)
        h2 = pd.DataFrame(js["hourly"]).rename(columns={"time": "ts_local", "precipitation": "precip_mm",
                                                        "temperature_2m": "temp_c",
                                                        "apparent_temperature": "apparent_temp_c"})
        h2 = h2[(h2.ts_local.str[:10] > ARCHIVE_END.isoformat()) & (h2.ts_local.str[:10] <= yday)].copy()
        h2["ward_code"] = code
        h = pd.concat([h, h2], ignore_index=True)
        daily[-1] = d
        hourly.append(h)
        try:
            js = get_json("https://flood-api.open-meteo.com/v1/flood",
                          {"latitude": w["centroid_lat"], "longitude": w["centroid_lon"], "daily": "river_discharge",
                           "start_date": ERA5_START.isoformat(), "end_date": ARCHIVE_END.isoformat()})
            f = pd.DataFrame(js["daily"]).rename(columns={"time": "date"})
            f["ward_code"] = code
            flood.append(f)
        except Exception as ex:  # noqa: BLE001
            print("   flood api failed", code, ex)
        print(f"   {code}: daily={len(d)} hourly={len(h)} max_rain={d.precip_mm.max():.1f}mm")
        time.sleep(20)
    pd.concat(daily).to_parquet(DATA / "weather_daily.parquet", index=False)
    pd.concat(hourly).to_parquet(DATA / "weather_hourly.parquet", index=False)
    if flood:
        pd.concat(flood).to_parquet(DATA / "flood_daily.parquet", index=False)


def fetch_holidays() -> None:
    import holidays as hol
    years = range(SALES_START.year, date.today().year + 2)
    h = hol.India(years=years, subdiv="MH")
    rows = [{"date": d.isoformat(), "name": n} for d, n in sorted(h.items())]
    pd.DataFrame(rows).to_csv(DATA / "holidays.csv", index=False)
    print(f"[holidays] {len(rows)} India/MH holidays {years.start}-{years.stop - 1}")


def fetch_gdelt_headlines(top_n: int = 10) -> None:
    """Real headlines around the heaviest rain days (used by the replay event feed)."""
    print("[gdelt] headlines for top rain days")
    d = pd.read_parquet(DATA / "weather_daily.parquet")
    d = d[pd.to_datetime(d.date).dt.date >= SALES_START]
    days = sorted(set(d.sort_values("precip_mm", ascending=False).groupby("ward_code").head(top_n).date))
    out_p = DATA / "replay_headlines.csv"
    prev = pd.read_csv(out_p) if out_p.exists() else pd.DataFrame(columns=["date", "title", "url", "source", "published_at"])
    done = set(prev.date.astype(str))
    rows = prev.to_dict("records")
    for day in days:
        if day in done:
            continue
        dt = datetime.fromisoformat(day)
        params = {"query": '(mumbai OR kurla OR andheri OR chembur OR malad OR dharavi OR sion) '
                           '(rain OR waterlogging OR flood OR "heavy rain")',
                  "mode": "artlist", "format": "json", "maxrecords": 15, "sort": "hybridrel",
                  "startdatetime": (dt - timedelta(days=0)).strftime("%Y%m%d000000"),
                  "enddatetime": (dt + timedelta(days=1)).strftime("%Y%m%d235959")}
        try:
            js = get_json("https://api.gdeltproject.org/api/v2/doc/doc", params, tries=3, timeout=40)
        except Exception as ex:  # noqa: BLE001
            print("   gdelt failed", day, str(ex)[:120])
            time.sleep(12)
            continue
        arts = js.get("articles", []) if isinstance(js, dict) else []
        for a in arts:
            if a.get("language", "English") not in ("English", "Hindi", "Marathi"):
                continue
            rows.append({"date": day, "title": a.get("title"), "url": a.get("url"), "source": a.get("domain"),
                         "published_at": a.get("seendate")})
        print(f"   {day}: {len(arts)} articles")
        time.sleep(12)  # GDELT asks for <= 1 request / 5 s
        pd.DataFrame(rows, columns=["date", "title", "url", "source", "published_at"]).to_csv(out_p, index=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-gdelt", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    if a.refresh or not (DATA / "wards.json").exists():
        wards = fetch_wards()
    else:
        wards = json.loads((DATA / "wards.json").read_text())
    if a.refresh or not (DATA / "osm_shops.csv").exists():
        shops = fetch_elevation(fetch_shops(wards))
        shops.to_csv(DATA / "osm_shops.csv", index=False)
    else:
        shops = pd.read_csv(DATA / "osm_shops.csv", dtype={"osm_postcode": str}).fillna({"osm_postcode": ""})
    if a.refresh or not (DATA / "pincodes.csv").exists():
        fetch_pincodes(wards, shops)
    if a.refresh or not (DATA / "weather_daily.parquet").exists():
        fetch_weather(wards)
    fetch_holidays()
    if not a.skip_gdelt:
        fetch_gdelt_headlines()
    print("done ->", DATA)


if __name__ == "__main__":
    main()
