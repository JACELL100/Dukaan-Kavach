"""Anti-gaming (plan 7.6): merchant actual/expected vs ward ratio (7d, 28d), Paytm-share trend, and days the
merchant was down while the ward was normal. Isolation Forest + rules -> fraud_flags (blocks renewal; ops sees it).
Payouts never depend on an individual merchant's drop (area ALR), so gaming can't raise a payout."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from ..db import get_db
from . import artifacts


def features(as_of: date) -> list[dict]:
    db = get_db()
    start = (as_of - timedelta(days=28)).isoformat()
    rows = db.all("select s.merchant_id, s.date, s.amount_paise, s.paytm_share, f.expected_paise, m.ward_code "
                  "from daily_sales s join forecasts f on f.merchant_id = s.merchant_id and f.date = s.date "
                  "and f.model_version = :mv join merchants m on m.id = s.merchant_id "
                  "where s.date > :s and s.date <= :e", {"mv": artifacts.model_version(), "s": start,
                                                         "e": as_of.isoformat()})
    if not rows:
        return []
    import pandas as pd
    df = pd.DataFrame(rows)
    df["r"] = df.amount_paise / df.expected_paise.clip(lower=1)
    ward = df.groupby(["ward_code", "date"]).apply(lambda g: g.amount_paise.sum() / max(g.expected_paise.sum(), 1),
                                                   include_groups=False).rename("wr").reset_index()
    df = df.merge(ward, on=["ward_code", "date"])
    df["rel"] = df.r / df.wr.clip(lower=0.05)
    last7 = (pd.to_datetime(df.date) > pd.Timestamp(as_of - timedelta(days=7)))
    out = []
    for mid, g in df.groupby("merchant_id"):
        g7 = g[last7.loc[g.index]]
        share = g.paytm_share.dropna()
        slope = float(np.polyfit(np.arange(len(share)), share.to_numpy(float), 1)[0]) if len(share) > 5 else 0.0
        down_alone = int(((g.r < 0.5) & (g.wr > 0.85)).sum())
        out.append({"merchant_id": mid, "rel28": float(g.rel.mean()), "rel7": float(g7.rel.mean()) if len(g7) else 1.0,
                    "share_slope": slope, "down_alone_days": down_alone})
    return out


def run(as_of: date | None = None) -> dict:
    from sklearn.ensemble import IsolationForest
    as_of = as_of or date.today() - timedelta(days=1)
    feats = features(as_of)
    if len(feats) < 20:
        return {"flags": 0, "merchants": len(feats)}
    X = np.array([[f["rel28"], f["rel7"], f["share_slope"] * 100, f["down_alone_days"]] for f in feats])
    iso = IsolationForest(n_estimators=200, contamination=0.03, random_state=7).fit(X)
    scores = -iso.score_samples(X)
    db = get_db()
    flags = 0
    for f, s, pred in zip(feats, scores, iso.predict(X)):
        reasons = []
        if f["down_alone_days"] >= 3:
            reasons.append(f"down on {f['down_alone_days']} days while the ward was normal")
        if f["rel7"] < 0.7:
            reasons.append(f"7-day sales {f['rel7']:.0%} of ward-relative expectation")
        if pred == -1 and reasons:
            db.insert("fraud_flags", {"merchant_id": f["merchant_id"], "date": as_of.isoformat(),
                                      "score": round(float(s), 4), "reason": "; ".join(reasons)},
                      on_conflict="merchant_id, date", update=["score", "reason"], returning=False)
            flags += 1
    return {"flags": flags, "merchants": len(feats), "as_of": as_of.isoformat()}
