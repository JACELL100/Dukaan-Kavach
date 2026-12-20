"""LLM event agent (plan 7.7): real news (GDELT DOC 2.0 + Google News RSS) -> strict-JSON classification ->
location match (ward names + OSM/India Post localities, rapidfuzz) -> events with confidence routing.
confidence >= 0.8 confirmed; 0.5-0.8 detected (human review queue); < 0.5 dropped."""
from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.parse import quote_plus

import httpx
from pydantic import BaseModel, Field, ValidationError

from ..db import get_db
from . import llm, telegram

log = logging.getLogger("event_agent")
NEWS_NS = uuid.UUID("7d3e9f10-2a4b-4c5d-8e6f-7a8b9c0d1e2f")
QUERIES_RSS = [
    ("en", "Mumbai (flood OR waterlogging OR bandh OR curfew OR \"power cut\" OR heatwave OR \"heavy rain\")"),
    ("hi", "मुंबई (बारिश OR बाढ़ OR बंद OR जलभराव OR बिजली)"),
    ("mr", "मुंबई (पाऊस OR पूर OR बंद OR वीज)"),
]
GDELT_Q = ('(mumbai OR kurla OR andheri OR chembur OR malad OR dharavi OR sion) '
           '(flood OR waterlogging OR bandh OR curfew OR "power cut" OR heatwave OR "heavy rain")')


class Classification(BaseModel):
    is_disruption: bool
    peril: Literal["rain", "heat", "bandh", "power", "flood", "other"] = "other"
    locations: list[str] = Field(default_factory=list)
    starts_at: str | None = None
    ends_at: str | None = None
    severity: Literal["low", "medium", "high"] = "medium"
    confidence: float = Field(ge=0, le=1)
    evidence: str = ""


SYSTEM = ("You classify Indian news headlines for a parametric insurance product for small shops in Mumbai. "
          "Decide if the item reports a CURRENT disruption that would stop customers reaching shops (heavy rain, "
          "waterlogging, flood, bandh/strike, curfew, power cut, heatwave). Output ONLY strict JSON with keys: "
          'is_disruption (bool), peril (one of rain, heat, bandh, power, flood, other), locations (list of Mumbai '
          'localities named in the text), starts_at (ISO-8601 with +05:30 or null), ends_at (or null), severity '
          '(low|medium|high), confidence (0..1), evidence (one short quote from the text). Do not guess locations '
          "that are not in the text.")


def classify(title: str, summary: str = "", published_at: str | None = None) -> Classification | None:
    msgs = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": json.dumps({"title": title, "summary": summary[:600],
                                                    "published_at": published_at}, ensure_ascii=False)}]
    for attempt in range(2):  # invalid JSON is retried once, then dropped
        r = llm.chat(msgs, json_mode=True, smart=False, max_tokens=400, use_cache=attempt == 0)
        if r is None:
            return model_classify(title) or keyword_classify(title + " " + summary)
        try:
            return Classification.model_validate(llm.extract_json(r["text"]))
        except (ValueError, ValidationError) as e:
            log.info("invalid LLM JSON (attempt %d): %s", attempt + 1, str(e)[:120])
    return model_classify(title)


def model_classify(title: str) -> Classification | None:
    """Fallback when the LLM is unavailable: our TF-IDF headline classifier from Hugging Face.
    Capped confidence -> anything it flags goes to the human review queue, never straight to a payout."""
    from . import hf_models
    try:
        r = hf_models.classify_headline(title)
    except Exception:  # noqa: BLE001
        r = None
    if not r:
        return None
    if r["label"] == "none":
        return Classification(is_disruption=False, confidence=min(0.7, r["confidence"]), evidence=r["model"])
    return Classification(is_disruption=True, peril=r["label"], confidence=min(0.7, r["confidence"]), severity="medium",
                          evidence=f"{title[:120]} [{r['model']}]", locations=[])


KEYWORDS = {"flood": "flood", "waterlog": "rain", "heavy rain": "rain", "बारिश": "rain", "पाऊस": "rain",
            "bandh": "bandh", "बंद": "bandh", "curfew": "bandh", "power cut": "power", "outage": "power",
            "बिजली": "power", "heatwave": "heat", "heat wave": "heat", "बाढ़": "flood", "पूर": "flood"}


def keyword_classify(text: str) -> Classification | None:
    """Deterministic fallback when no LLM key is configured: low confidence -> always goes to human review."""
    t = text.lower()
    hit = next((p for k, p in KEYWORDS.items() if k in t), None)
    if hit is None:
        return Classification(is_disruption=False, confidence=0.3)
    return Classification(is_disruption=True, peril=hit, confidence=0.55, severity="medium",
                          evidence=text[:140], locations=[])


def match_wards(locations: list[str], text: str) -> list[str]:
    from rapidfuzz import fuzz, process
    db = get_db()
    wards = db.all("select code, name, localities from wards")
    names: dict[str, str] = {}
    for w in wards:
        for n in [w["name"], *(w.get("localities") or [])]:
            for part in str(n).replace("/", " / ").split(" / "):
                if len(part.strip()) >= 4:
                    names[part.strip().lower()] = w["code"]
    found = set()
    for loc in locations:
        m = process.extractOne(loc.lower(), list(names), scorer=fuzz.WRatio, score_cutoff=88)
        if m:
            found.add(names[m[0]])
    low = text.lower()
    for n, code in names.items():
        if n in low:
            found.add(code)
    return sorted(found)


# ------------------------------------------------------------------ fetchers
def fetch_gdelt(hours: int = 24) -> list[dict]:
    end = datetime.now(timezone.utc)
    p = {"query": GDELT_Q, "mode": "artlist", "format": "json", "maxrecords": 50, "sort": "datedesc",
         "startdatetime": (end - timedelta(hours=hours)).strftime("%Y%m%d%H%M%S"),
         "enddatetime": end.strftime("%Y%m%d%H%M%S")}
    try:
        r = httpx.get("https://api.gdeltproject.org/api/v2/doc/doc", params=p, timeout=30)
        arts = r.json().get("articles", []) if r.status_code == 200 and r.text.strip().startswith("{") else []
    except (httpx.HTTPError, ValueError) as e:
        log.warning("gdelt failed: %s", e)
        return []
    return [{"source": "gdelt", "url": a["url"], "title": a.get("title", ""), "published_at": _gdelt_ts(a.get("seendate")),
             "raw": a} for a in arts if a.get("url")]


def _gdelt_ts(s: str | None) -> str | None:
    try:
        return datetime.strptime(s, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat()
    except (TypeError, ValueError):
        return None


def fetch_rss() -> list[dict]:
    import feedparser
    out = []
    for lang, q in QUERIES_RSS:
        url = (f"https://news.google.com/rss/search?q={quote_plus(q + ' when:2d')}&hl={lang}-IN&gl=IN"
               f"&ceid=IN:{lang}")
        try:
            r = httpx.get(url, timeout=20, follow_redirects=True)
            feed = feedparser.parse(r.content)
        except httpx.HTTPError as e:
            log.warning("rss failed: %s", e)
            continue
        for e in feed.entries[:25]:
            pub = None
            if getattr(e, "published_parsed", None):
                pub = datetime.fromtimestamp(time.mktime(e.published_parsed), tz=timezone.utc).isoformat()
            out.append({"source": "google-news", "url": e.link, "title": e.title, "published_at": pub,
                        "raw": {"lang": lang, "summary": getattr(e, "summary", "")[:500],
                                "source": getattr(getattr(e, "source", None), "title", None)}})
    return out


def ingest(max_classify: int = 15) -> dict:
    db = get_db()
    items = fetch_gdelt() + fetch_rss()
    new = 0
    for it in items:
        r = db.insert("news_items", {"id": str(uuid.uuid5(NEWS_NS, it["url"])), "source": it["source"],
                                     "url": it["url"], "title": it["title"], "published_at": it["published_at"],
                                     "raw": it["raw"], "processed": False}, on_conflict="url")
        new += 1 if r else 0
    pending = db.all("select * from news_items where processed = :f order by published_at desc limit :n",
                     {"f": False, "n": max_classify})
    stats = {"fetched": len(items), "new": new, "classified": 0, "confirmed": 0, "review": 0, "dropped": 0}
    for n in pending:
        stats["classified"] += 1
        res = process_item(n)
        stats[res] = stats.get(res, 0) + 1
        db.update("news_items", {"id": n["id"]}, {"processed": True})
    return stats


def process_item(n: dict, source: str | None = None) -> str:
    raw = n.get("raw") or {}
    c = classify(n["title"], raw.get("summary", "") if isinstance(raw, dict) else "", n.get("published_at"))
    if c is None or not c.is_disruption or c.confidence < 0.5:
        return "dropped"
    wards = match_wards(c.locations, n["title"])
    if not wards:
        return "dropped"
    status = "confirmed" if c.confidence >= 0.8 else "detected"
    db = get_db()
    for w in wards:
        key = f"news:{n['id']}:{w}"
        ev_row = {"id": str(uuid.uuid5(NEWS_NS, key)), "ward_code": w, "peril": c.peril,
                  "starts_at": c.starts_at or n.get("published_at"), "ends_at": c.ends_at,
                  "source": source or n.get("source"), "confidence": round(c.confidence, 3),
                  "status": status, "dedupe_key": key,
                  "details": {"title": n["title"], "url": n.get("url"), "evidence": c.evidence,
                              "locations": c.locations, "severity": c.severity, "news_item_id": n["id"]},
                  "explanation_en": f"News: \"{c.evidence or n['title']}\" classified as {c.peril} "
                                    f"({c.severity}, confidence {c.confidence:.2f}).",
                  "explanation_hi": f"Khabar: {c.peril} ({c.severity}), vishwas {c.confidence:.2f}.",
                  "created_at": datetime.now(timezone.utc).isoformat()}
        inserted = db.insert("events", ev_row, on_conflict="dedupe_key")
        if inserted:
            telegram.notify_event_alert(ev_row)
    return "confirmed" if status == "confirmed" else "review"
