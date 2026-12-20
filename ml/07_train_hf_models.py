"""Train the three Dukaan Kavach models on REAL data and publish them to Hugging Face.

  1. rain_nowcaster   P(tomorrow's ward rainfall >= 115.6 mm, the IMD 'very heavy' payout threshold)
  2. heat_nowcaster   P(tomorrow's ward apparent max temperature >= 40 C)
  3. news_classifier  headline -> {none, rain, flood, heat, bandh, power}  (EN / HI / MR)

Data: ward-level daily weather 2003..today (Open-Meteo / ERA5 archive, real) and real news headlines
collected by the event agent (GDELT + Google News RSS). Headline labels are produced once by Llama (Groq)
and cached in ml/data/news_labels.json, then distilled into a small TF-IDF model that runs with no API.

Run from apps/api:  python ../../ml/07_train_hf_models.py
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, classification_report, f1_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

API = Path(__file__).resolve().parents[1] / "apps" / "api"
sys.path.insert(0, str(API))
from app.db import get_db  # noqa: E402
from app.services import llm  # noqa: E402

OUT = Path(__file__).resolve().parent / "artifacts" / "hf"
OUT.mkdir(parents=True, exist_ok=True)
LABELS = Path(__file__).resolve().parent / "data" / "news_labels.json"
REPO = "JacellJamble/dukaan-kavach-models"
db = get_db()
metrics: dict = {"trained_at": datetime.now(timezone.utc).isoformat(), "repo": REPO}

# ----------------------------------------------------------------- weather nowcasters
FEATURES = ["precip_mm", "p3", "p7", "p14", "tmax_c", "tmin_c", "apparent_tmax_c", "a3", "a7", "trange",
            "doy_sin", "doy_cos", "month"]


def weather_features(df: pd.DataFrame) -> pd.DataFrame:
    """Features for predicting day t+1 from data up to day t (one ward at a time). Used at inference too."""
    df = df.sort_values("date").copy()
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


w = pd.DataFrame(db.all("select ward_code, date, precip_mm, tmax_c, tmin_c, apparent_tmax_c from weather_daily order by ward_code, date"))
w["date"] = pd.to_datetime(w["date"])
for c in ["precip_mm", "tmax_c", "tmin_c", "apparent_tmax_c"]:
    w[c] = pd.to_numeric(w[c], errors="coerce")
w = w.dropna()
frames = []
for code, g in w.groupby("ward_code"):
    g = weather_features(g)
    g["next_precip"] = g["precip_mm"].shift(-1)
    g["next_app"] = g["apparent_tmax_c"].shift(-1)
    frames.append(g.dropna(subset=["next_precip", "next_app"]))
data = pd.concat(frames)
train, test = data[data["date"] < "2022-01-01"], data[data["date"] >= "2022-01-01"]  # time split: no leakage
print(f"weather rows: train {len(train)}  test {len(test)}  ({data['date'].min().date()} .. {data['date'].max().date()})")


def fit_nowcaster(name: str, target: pd.Series, test_target: pd.Series, threshold_desc: str):
    pos = target.mean()
    m = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0,
                                       class_weight={0: 1.0, 1: float(min(20, 0.5 / max(pos, 1e-4)))}, random_state=7)
    m.fit(train[FEATURES], target)
    p = m.predict_proba(test[FEATURES])[:, 1]
    base = float(test_target.mean())
    res = {"target": threshold_desc, "train_rows": int(len(train)), "test_rows": int(len(test)), "test_period": "2022-01-01..",
           "positives_train": int(target.sum()), "positives_test": int(test_target.sum()),
           "roc_auc": round(float(roc_auc_score(test_target, p)), 4),
           "pr_auc": round(float(average_precision_score(test_target, p)), 4), "base_rate": round(base, 5),
           "brier": round(float(brier_score_loss(test_target, p)), 5), "features": FEATURES}
    joblib.dump({"model": m, "features": FEATURES, "target": threshold_desc, "version": f"{name}-{time.strftime('%Y%m%d')}"},
                OUT / f"{name}.joblib", compress=3)
    print(name, json.dumps({k: v for k, v in res.items() if k != "features"}))
    metrics[name] = res


fit_nowcaster("rain_nowcaster", (train["next_precip"] >= 115.6).astype(int), (test["next_precip"] >= 115.6).astype(int),
              "next-day ward rainfall >= 115.6 mm (IMD very heavy rain; payout threshold)")
fit_nowcaster("heat_nowcaster", (train["next_app"] >= 40).astype(int), (test["next_app"] >= 40).astype(int),
              "next-day ward apparent max temperature >= 40 C")

# ----------------------------------------------------------------- news classifier
CLASSES = ["none", "rain", "flood", "heat", "bandh", "power"]
heads = {r["title"].strip() for r in db.all("select title from news_items where title is not null")}
heads |= {r["title"].strip() for r in db.all("select title from replay_headlines where title is not null")}
extra = Path(__file__).resolve().parent / "data" / "extra_headlines.json"  # real Google News RSS headlines
if extra.exists():
    heads |= set(json.loads(extra.read_text(encoding="utf-8")))
heads = sorted(h for h in heads if len(h) > 12)
labels: dict[str, str] = json.loads(LABELS.read_text(encoding="utf-8")) if LABELS.exists() else {}
todo = [h for h in heads if h not in labels]
SYS = ("Label each Indian news headline for a Mumbai shop-closure insurance product. Use exactly one of: "
       "none, rain, flood, heat, bandh, power. Use a peril only if the headline reports a CURRENT disruption of that "
       "kind (heavy rain/waterlogging=rain, flooding=flood, heatwave=heat, bandh/strike/curfew/shutdown=bandh, "
       "power cut/outage=power); forecasts, politics, opinion, sports and unrelated news are none. "
       'Input is a JSON object of numbered headlines. Return JSON {"labels": {"<number>": "<label>", ...}} covering every number.')
for i in range(0, len(todo), 25):
    batch = todo[i:i + 25]
    for attempt in range(3):
        r = llm.chat([{"role": "system", "content": SYS},
                      {"role": "user", "content": json.dumps({str(j + 1): h for j, h in enumerate(batch)}, ensure_ascii=False)}],
                     json_mode=True, smart=True, max_tokens=900, use_cache=attempt == 0)
        try:
            out = llm.extract_json(r["text"])["labels"] if r else None
            if isinstance(out, dict) and len(out) >= len(batch) * 0.9:
                for j, h in enumerate(batch):
                    l = str(out.get(str(j + 1), "")).strip().lower()
                    if l in CLASSES:
                        labels[h] = l
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2)
    LABELS.write_text(json.dumps(labels, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"labelled {len(labels)}/{len(heads)}")

X = [h for h in heads if h in labels]
y = [labels[h] for h in X]
print("label counts:", pd.Series(y).value_counts().to_dict())
clf = Pipeline([
    ("tfidf", FeatureUnion([("w", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True, lowercase=True)),
                            ("c", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True))])),
    ("lr", LogisticRegression(max_iter=2000, C=4.0, class_weight="balanced")),
])
strat = y if min(pd.Series(y).value_counts()) >= 2 else None
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=7, stratify=strat)
clf.fit(Xtr, ytr)
pred = clf.predict(Xte)
dis_true = [v != "none" for v in yte]
dis_pred = [v != "none" for v in pred]
metrics["news_classifier"] = {
    "classes": CLASSES, "examples": len(X), "test_examples": len(Xte), "label_source": "Llama (Groq) labels on real headlines",
    "macro_f1": round(float(f1_score(yte, pred, average="macro")), 4),
    "disruption_f1": round(float(f1_score(dis_true, dis_pred)), 4),
    "label_counts": pd.Series(y).value_counts().to_dict(),
}
print(classification_report(yte, pred, zero_division=0))
clf.fit(X, y)  # final model on all labelled data
joblib.dump({"model": clf, "classes": list(clf.classes_), "version": f"news-{time.strftime('%Y%m%d')}"}, OUT / "news_classifier.joblib", compress=3)
(OUT / "metrics.json").write_text(json.dumps(metrics, indent=1, default=str))
print("news_classifier", json.dumps(metrics["news_classifier"]))
