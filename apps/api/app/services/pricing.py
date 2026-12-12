"""Pricing (plan 7.5). Pure functions; inputs come from pricing_tables.json (real ERA5 trigger frequency)."""
from __future__ import annotations

import math

LOADING = 0.40
MAX_DAYS = 5
COVER_SHARE = 0.35
COVER_MIN_PAISE = 1000_00
COVER_MAX_PAISE = 5000_00
PREMIUM_MIN_PAISE = 2_00
PREMIUM_MAX_PAISE = 9_00


def daily_cover(baseline_paise: int) -> int:
    raw = COVER_SHARE * baseline_paise
    rounded = int(round(raw / 100_00) * 100_00)  # nearest Rs 100
    return max(COVER_MIN_PAISE, min(COVER_MAX_PAISE, rounded))


def expected_payout_per_trigger(baseline_paise: int, cover_paise: int, alr_samples: list[float]) -> float:
    if not alr_samples:
        return 0.0
    return sum(min(cover_paise, baseline_paise * max(0.0, a)) for a in alr_samples) / len(alr_samples)


def quote(baseline_paise: int, lam: float, alr_samples: list[float], max_days: int = MAX_DAYS,
          loading: float = LOADING) -> dict:
    cover = daily_cover(baseline_paise)
    e_loss = expected_payout_per_trigger(baseline_paise, cover, alr_samples)
    cap = min(1.0, max_days / lam) if lam > 0 else 1.0
    annual = lam * e_loss * cap
    prem = math.ceil(annual * (1 + loading) / 365 / 100) * 100  # round UP to Rs 1
    prem = max(PREMIUM_MIN_PAISE, min(PREMIUM_MAX_PAISE, prem))
    return {"baseline_paise": int(baseline_paise), "daily_cover_paise": cover, "premium_daily_paise": int(prem),
            "max_days": max_days, "lambda_per_year": round(lam, 3), "loading": loading,
            "expected_loss_per_trigger_paise": int(round(e_loss)),
            "expected_annual_payout_paise": int(round(annual)),
            "risk_score": round(1 - math.exp(-lam / 2), 3)}
