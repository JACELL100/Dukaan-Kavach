"""End-to-end through FastAPI on a temp SQLite DB with a tiny fixture world (one ward, 25 merchants)."""
import json
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

M = {"X-Dev-User": "merchant"}
O = {"X-Dev-User": "ops"}
CRON = {"X-Cron-Secret": "test-secret"}
RAIN_DAY = "2024-07-08"


@pytest.fixture(scope="module")
def client():
    from app.db import get_db
    from app.main import app
    db = get_db()
    db.insert("wards", {"code": "L", "name": "Kurla", "geojson": {"type": "Point", "coordinates": [72.88, 19.08]},
                        "centroid_lat": 19.08, "centroid_lon": 72.88, "flood_risk": 0.9, "heat_risk": 0.1,
                        "trigger_freq_per_year": 1.1, "localities": ["Kurla", "Nehru Nagar"]}, returning=False)
    d0 = date.fromisoformat(RAIN_DAY)
    for i in range(25):
        mid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"m{i}"))
        db.insert("merchants", {"id": mid, "display_name": f"Kirana · M-{i}", "category": "kirana", "ward_code": "L",
                                "lat": 19.08, "lon": 72.88, "is_demo": i < 3}, returning=False)
        rows = []
        for k in range(40, -1, -1):
            d = d0 - timedelta(days=k)
            rows.append((mid, d.isoformat(), 300000 if d != d0 else 90000, 100, 0.6))
        db.bulk_insert("daily_sales", ["merchant_id", "date", "amount_paise", "txn_count", "paytm_share"], rows)
        if i == 0:
            db.insert("loans", {"id": str(uuid.uuid4()), "merchant_id": mid, "lender": "NBFC (simulated)",
                                "principal_paise": 10_000_00, "daily_emi_paise": 30000, "outstanding_paise": 10_000_00,
                                "status": "active", "created_at": "2024-01-01T00:00:00+00:00"}, returning=False)
    db.insert("weather_daily", {"ward_code": "L", "date": RAIN_DAY, "precip_mm": 186.4, "tmax_c": 29.0, "tmin_c": 24.0,
                                "apparent_tmax_c": 31.0, "source": "test"}, returning=False)
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["db"] == "sqlite" and r.json()["chain"]["enabled"] is False


def test_auth_required(client):
    r = client.get("/v1/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"


def test_role_enforced(client):
    assert client.get("/v1/ops/kpis", headers=M).status_code == 403
    assert client.get("/v1/ops/kpis", headers=O).status_code == 200


def test_cron_secret(client):
    assert client.post("/jobs/chain-retry").status_code == 401
    assert client.post("/jobs/chain-retry", headers=CRON).status_code == 200


def test_quote_policy_trigger_payout_proof(client):
    me = client.get("/v1/me", headers=M).json()
    mid = me["merchant"]["id"]
    q = client.post("/v1/quotes", headers=M, json={}).json()
    assert q["explanation_source"] == "template"   # no LLM key -> deterministic template
    assert 100000 <= q["daily_cover_paise"] <= 500000
    hdr = {**M, "Idempotency-Key": "k1"}
    p1 = client.post("/v1/policies", headers=hdr, json={"quote_id": q["id"], "consent": True})
    p2 = client.post("/v1/policies", headers=hdr, json={"quote_id": q["id"], "consent": True})
    assert p1.status_code == 201 and p1.json()["id"] == p2.json()["id"]
    pol = p1.json()
    # replay-style evaluation of a past real rain day pays active policies (waiting period bypassed for replay)
    from app.services import trigger_engine
    r1 = trigger_engine.evaluate("L", date.fromisoformat(RAIN_DAY), "weather_only", replay=True)
    assert r1["trigger"]["fired"] and len(r1["payouts"]) == 1
    r2 = trigger_engine.evaluate("L", date.fromisoformat(RAIN_DAY), "weather_only", replay=True)
    assert len(r2["payouts"]) == 0                  # idempotent: never pays twice
    pays = client.get(f"/v1/payouts?merchant_id={mid}", headers=M).json()["items"]
    assert len(pays) == 1
    pay = pays[0]
    assert pay["amount_paise"] <= pol["daily_cover_paise"] and pay["amount_paise"] % 1000 == 0
    assert pay["emi_covered_paise"] == 30000 and pay["net_to_merchant_paise"] == pay["amount_paise"] - 30000
    loans = client.get(f"/v1/loans?merchant_id={mid}", headers=M).json()["items"]
    assert loans[0]["emi_ledger"][0]["status"] == "covered_by_kavach"
    for kind, rid in (("payout", pay["id"]), ("policy", pol["id"]), ("trigger", r1["trigger"]["id"])):
        pr = client.get(f"/v1/proof/{kind}/{rid}").json()
        assert pr["match"] is True and len(pr["hash"]) == 64
    # dual mode: same day, area ALR = 0.70 over 25 merchants; z depends on ward stats -> evaluated, not asserted
    assert client.get(f"/v1/triggers/{r1['trigger']['id']}", headers=O).status_code == 200


def test_waiting_period_blocks_live_payout(client):
    from app.services import trigger_engine
    r = trigger_engine.evaluate("L", date.fromisoformat(RAIN_DAY), "dual", replay=False)
    assert r["payouts"] == []                       # policy bought today; 2024 is outside its period


def test_merchant_cannot_read_other_merchant(client):
    other = str(uuid.uuid5(uuid.NAMESPACE_DNS, "m20"))
    assert client.get(f"/v1/merchants/{other}/history", headers=M).status_code == 403
    assert client.get(f"/v1/merchants/{other}/history", headers=O).status_code == 200


def test_consent_required(client):
    q = client.post("/v1/quotes", headers=M, json={}).json()
    r = client.post("/v1/policies", headers=M, json={"quote_id": q["id"], "consent": False})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_assistant_template(client):
    r = client.post("/v1/assistant/chat", headers=M, json={"message": "Baarish mein paisa kab milega?"}).json()
    assert r["source"] == "template" and "115.6" in r["answer"] and r["lang"] == "hi"


def test_voice_without_key_is_clear_503(client):
    r = client.post("/v1/assistant/voice", headers=M, files={"audio": ("a.webm", b"\x1aE\xdf\xa3", "audio/webm")})
    assert r.status_code == 503 and "GROQ_API_KEY" in r.json()["error"]["message"]


def test_settings_switch(client):
    assert client.post("/v1/ops/settings", headers=O, json={"trigger_mode": "dual"}).json()["trigger_mode"] == "dual"
    assert client.post("/v1/ops/settings", headers=O, json={"trigger_mode": "bogus"}).status_code == 422
    client.post("/v1/ops/settings", headers=O, json={"trigger_mode": "weather_only"})


def test_proof_unknown(client):
    assert client.get(f"/v1/proof/payout/{uuid.uuid4()}").status_code == 404
    assert client.get(f"/v1/proof/nope/{uuid.uuid4()}").status_code == 422


def test_ml_metrics_gate():
    """CI gate (plan 12): fail if WAPE > 20%."""
    p = Path(__file__).resolve().parents[3] / "ml" / "artifacts" / "metrics.json"
    if not p.exists():
        pytest.skip("metrics.json not built")
    m = json.loads(p.read_text())
    assert m["wape"] <= 0.20, m["wape"]
