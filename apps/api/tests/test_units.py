import json
import math
from datetime import date
from pathlib import Path

import pytest

from app.services import area_detector, chain, pricing
from app.services.event_agent import Classification, keyword_classify
from app.services.hashing import canonical_json, sha256_hex
from app.services.llm import extract_json
from app.services.payout_engine import apply_ward_cap, eligible, payout_amount
from app.services.trigger_engine import decide, heat_fired

VECTORS = json.loads((Path(__file__).parent / "hash_vectors.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- hashing (same vectors as TypeScript)
@pytest.mark.parametrize("v", VECTORS)
def test_hash_vectors(v):
    assert canonical_json(v["input"]) == v["canonical"]
    assert sha256_hex(v["input"]) == v["sha256"]


def test_known_sha():
    assert sha256_hex({"b": 2, "a": 1}) == "43258cff783fe7036d8a43033f830adfc60ec037382473548ac742b888292777"


def test_hash_rejects_floats():
    with pytest.raises(ValueError):
        canonical_json({"x": 1.5})


def test_hash_key_order_irrelevant():
    assert sha256_hex({"a": 1, "b": [1, 2]}) == sha256_hex({"b": [1, 2], "a": 1})


# ---------------------------------------------------------------- payout formula
def test_payout_capped_by_cover():
    assert payout_amount(200000, 800000, 0.68) == 200000


def test_payout_rounds_down_to_rs10():
    # 543210 * 0.3 = 162963 paise -> Rs 1629.63 -> floor to Rs 1620
    assert payout_amount(500000, 543210, 0.3) == 162000


def test_payout_negative_alr_is_zero():
    assert payout_amount(200000, 800000, -0.2) == 0


POL = {"status": "active", "days_used": 0, "max_days": 5, "start_date": "2026-12-01", "waiting_until": "2026-12-08",
       "end_date": "2027-11-30"}


def test_waiting_period():
    assert eligible(POL, date(2026, 12, 5))[0] is False
    assert eligible(POL, date(2026, 12, 8))[0] is True


def test_max_days():
    assert eligible({**POL, "days_used": 5}, date(2026, 12, 20))[0] is False


def test_outside_period_and_replay():
    assert eligible(POL, date(2028, 1, 1))[0] is False
    assert eligible(POL, date(2024, 7, 8), replay=True)[0] is True


def test_ward_cap_prorata():
    out = apply_ward_cap([200000, 200000, 100000], 250000)
    assert sum(out) <= 250000 and out[0] == out[1] and all(x % 1000 == 0 for x in out)
    assert apply_ward_cap([1000, 2000], 10**9) == [1000, 2000]


# ---------------------------------------------------------------- pricing bounds
@pytest.mark.parametrize("baseline", [50000, 300000, 800000, 2000000, 10000000])
@pytest.mark.parametrize("lam", [0.0, 0.5, 1.1, 3.0, 12.0])
def test_pricing_bounds(baseline, lam):
    q = pricing.quote(baseline, lam, [0.2, 0.5, 0.8])
    assert pricing.COVER_MIN_PAISE <= q["daily_cover_paise"] <= pricing.COVER_MAX_PAISE
    assert q["daily_cover_paise"] % 10000 == 0
    assert pricing.PREMIUM_MIN_PAISE <= q["premium_daily_paise"] <= pricing.PREMIUM_MAX_PAISE
    assert q["premium_daily_paise"] % 100 == 0


def test_cover_is_35pct_rounded():
    assert pricing.daily_cover(800000) == 280000


def test_premium_formula():
    q = pricing.quote(800000, 1.0, [0.5])
    # cover 2800 Rs, loss/trigger = min(2800, 4000)=2800 Rs; annual 2800; *1.4/365 = 10.7 -> capped at Rs 9
    assert q["premium_daily_paise"] == 900
    q = pricing.quote(400000, 0.2, [0.3])
    exp = math.ceil(0.2 * min(140000, 120000) * 1.4 / 365 / 100) * 100
    assert q["premium_daily_paise"] == max(200, exp)


# ---------------------------------------------------------------- ALR and z
def test_alr():
    assert area_detector.alr(70, 100) == pytest.approx(0.30)
    assert area_detector.alr(10, 0) is None


def test_robust_z_and_fires():
    z = area_detector.robust_z(0.45, 0.0, 0.05)
    assert z == pytest.approx(9.0)
    assert area_detector.fires(0.45, z, 25)
    assert not area_detector.fires(0.45, z, 19)          # too few merchants
    assert not area_detector.fires(0.29, 10, 50)         # ALR below 0.30
    assert not area_detector.fires(0.35, 2.5, 50)        # z below 3


def test_trigger_modes():
    assert decide(True, False, "weather_only") == (True, True)
    assert decide(True, False, "dual") == (False, False)
    assert decide(True, True, "dual") == (True, False)


def test_heat_rule():
    assert heat_fired(45.2, None)
    assert heat_fired(41.0, 36.0)
    assert not heat_fired(41.0, 38.0)
    assert not heat_fired(None, 30)


# ---------------------------------------------------------------- LLM JSON validation
def test_classification_valid():
    c = Classification.model_validate({"is_disruption": True, "peril": "bandh", "locations": ["Kurla"],
                                       "confidence": 0.86, "severity": "high", "evidence": "x"})
    assert c.peril == "bandh"


@pytest.mark.parametrize("bad", [{"is_disruption": True, "peril": "tsunami", "confidence": 0.9},
                                 {"is_disruption": True, "confidence": 1.7}, {"peril": "rain"}])
def test_classification_invalid(bad):
    with pytest.raises(Exception):
        Classification.model_validate(bad)


def test_extract_json_from_fenced():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_keyword_fallback_goes_to_review():
    c = keyword_classify("Heavy rain causes waterlogging in Kurla")
    assert c.is_disruption and 0.5 <= c.confidence < 0.8


# ---------------------------------------------------------------- chain encoders
def test_discriminator():
    import hashlib
    assert chain.disc("record_payout") == hashlib.sha256(b"global:record_payout").digest()[:8]


def test_instruction_layouts():
    u = "8c0f61cd-b272-55b9-8d29-852415718e50"
    h = "ab" * 32
    assert len(chain.enc_anchor_policy(u, h, 200000, 1, 2)) == 8 + 16 + 32 + 8 + 8 + 8
    assert len(chain.enc_record_trigger(u, "L", "rain", "dual", 136900, 115600, 6800, h, "fc-2026-12-12-a")) == \
        8 + 16 + 8 + 1 + 1 + 8 + 8 + 2 + 32 + 16
    assert len(chain.enc_record_payout(u, 200000, h)) == 8 + 16 + 8 + 32


def test_chain_noop_without_program_id():
    assert chain.enqueue("policy", "8c0f61cd-b272-55b9-8d29-852415718e50")["status"] == "disabled"
    assert chain.pda("config") is None
