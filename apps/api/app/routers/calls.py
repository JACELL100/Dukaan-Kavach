"""AI calling agent console API. Read: ops + insurer. Act (place / end calls, phone & consent): ops only."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..config import settings
from ..db import get_db
from ..deps import ApiError, User, current_user, not_found, require_insurer, require_ops
from ..services import calls as svc

router = APIRouter()


def reader(user: User = Depends(current_user)) -> User:
    return require_insurer(user)  # insurer or ops


def actor(user: User = Depends(current_user)) -> User:
    return require_ops(user)


def _row(r: dict) -> dict:
    for k in ("context", "outcome"):
        if isinstance(r.get(k), str):
            try:
                r[k] = json.loads(r[k])
            except ValueError:
                r[k] = {}
    return r


@router.get("/v1/calls")
def list_calls(limit: int = 50, user: User = Depends(reader)):
    rows = get_db().all("""select c.*, m.display_name, m.ward_code from calls c left join merchants m on m.id = c.merchant_id
                           order by c.created_at desc limit :n""", {"n": min(limit, 200)})
    return {"items": [_row(r) for r in rows], "can_place": user.role == "ops"}


@router.get("/v1/calls/status")
def worker_status(user: User = Depends(reader)):
    r = get_db().one("select data, updated_at from worker_status where id = 1")
    if not r:
        return {"online": False, "reason": "Call worker has never run (start it on the venue laptop: python -m app.calling)"}
    data = json.loads(r["data"]) if isinstance(r["data"], str) else (r["data"] or {})
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(str(r["updated_at"]).replace("Z", "+00:00"))).total_seconds()
    except ValueError:
        age = 1e9
    return {"online": age < 20, "last_seen_s": round(age), **data}


@router.get("/v1/calls/shops")
def shops(user: User = Depends(reader)):
    rows = get_db().all("""select m.id, m.display_name, m.ward_code, m.phone, m.call_consent_at,
                           (select count(*) from policies p where p.merchant_id = m.id and p.status in ('active','paused')) as policies
                           from merchants m where m.is_demo = true order by m.display_name""")
    return {"items": [{**r, "phone": (r["phone"] if user.role == "ops" else (r["phone"][:3] + "•••••" + r["phone"][-2:] if r.get("phone") else None))}
                      for r in rows]}


class ShopPhone(BaseModel):
    phone: str = Field(min_length=10, max_length=16)
    consent: bool = True


@router.put("/v1/calls/shops/{merchant_id}")
def set_shop_phone(merchant_id: str, body: ShopPhone, user: User = Depends(actor)):
    phone = re.sub(r"[^\d+]", "", body.phone)
    if len(re.sub(r"\D", "", phone)) < 10:
        raise ApiError(400, "validation_error", "Enter a 10-digit mobile number")
    if not phone.startswith("+"):
        phone = "+91" + phone[-10:]
    db = get_db()
    if not db.one("select id from merchants where id = :id", {"id": merchant_id}):
        raise not_found("merchant")
    db.execute("update merchants set phone = :p, call_consent_at = :c where id = :id",
               {"p": phone, "c": datetime.now(timezone.utc).isoformat() if body.consent else None, "id": merchant_id})
    return {"ok": True, "phone": phone, "consent": body.consent}


class PlaceCall(BaseModel):
    merchant_id: str
    purpose: str = Field(pattern="^(warning|payout|premium|renewal|assist|test)$")
    lang: str = Field(default="hi", pattern="^(hi|en)$")
    to_number: str | None = None  # number typed by ops for this one call; default: the shop's saved phone


def _phone(raw: str) -> str:
    d = re.sub(r"\D", "", raw or "")
    if len(d) == 11 and d.startswith("0"):  # 0 + 10-digit Indian mobile
        d = d[1:]
    if len(d) == 10:
        return "+91" + d
    if 11 <= len(d) <= 15:
        return "+" + d
    raise ApiError(422, "invalid_phone", "Enter a valid mobile number (10 digits, or with country code).")


def _context(merchant_id: str, purpose: str) -> dict:
    db = get_db()
    m = db.one("select ward_code from merchants where id = :id", {"id": merchant_id}) or {}
    ward = db.one("select name from wards where code = :c", {"c": m.get("ward_code")}) or {}
    if purpose == "payout":
        y = db.one("""select y.*, t.date as t_date, t.peril, t.index_value, t.threshold from payouts y join triggers t on t.id = y.trigger_id
                      where y.merchant_id = :m order by y.created_at desc limit 1""", {"m": merchant_id})
        if not y:
            raise ApiError(409, "conflict", "This shop has no payout yet")
        return {"amount_paise": y["amount_paise"], "emi_paise": y["emi_covered_paise"], "net_paise": y["net_to_merchant_paise"],
                "peril": y["peril"], "date": str(y["t_date"])[:10], "date_spoken": svc._date_hi(y["t_date"]), "ward_name": ward.get("name"),
                "index_value": y["index_value"], "threshold": y["threshold"], "baseline_paise": y["baseline_paise"],
                "area_loss_ratio": y["area_loss_ratio"], "explanation_hi": y["explanation_hi"], "explanation_en": y["explanation_en"]}
    if purpose == "warning":
        w = db.one("select * from early_warnings where ward_code = :w order by created_at desc limit 1", {"w": m.get("ward_code")})
        return {"ward_name": ward.get("name"), "peril": (w or {}).get("peril", "rain"),
                "chance_pct": round(float((w or {}).get("prob") or 0) * 100, 1), "for_date": (w or {}).get("for_date")}
    p = db.one("select * from policies where merchant_id = :m and status in ('active','paused') order by created_at desc limit 1", {"m": merchant_id})
    if purpose == "premium":
        return {"premium_paise": (p or {}).get("premium_daily_paise"), "failed_days": 2}
    if purpose == "renewal":
        return {"end_date": svc._date_hi((p or {}).get("end_date")) or str((p or {}).get("end_date"))[:10]}
    return {"ward_name": ward.get("name"), "daily_cover_paise": (p or {}).get("daily_cover_paise")}


@router.post("/v1/calls", status_code=201)
def place_call(body: PlaceCall, user: User = Depends(actor)):
    m = get_db().one("select phone, call_consent_at from merchants where id = :id", {"id": body.merchant_id})
    if not m:
        raise not_found("merchant")
    # an ops person dialling a number they typed is an explicit, one-off manual call; automatic calls still go
    # only to the shop's saved, opted-in phone
    number = _phone(body.to_number) if body.to_number and body.to_number.strip() else None
    if not number and (not m.get("phone") or not m.get("call_consent_at")):
        raise ApiError(409, "conflict", "Add the shop's phone number and record call consent first")
    row = svc.queue_call(body.merchant_id, body.purpose, context=_context(body.merchant_id, body.purpose), lang=body.lang,
                         to_number=number, created_by=user.email or "ops", system=False)
    if not row:
        raise ApiError(409, "conflict", "Call not queued")
    return {"id": row["id"], "status": "queued", "to_number": row.get("to_number")}


@router.get("/v1/calls/{call_id}")
def get_call(call_id: str, user: User = Depends(reader)):
    db = get_db()
    c = db.one("""select c.*, m.display_name, m.ward_code from calls c left join merchants m on m.id = c.merchant_id
                  where c.id = :id""", {"id": call_id})
    if not c:
        raise not_found("call")
    turns = db.all("select role, text, at from call_turns where call_id = :id order by at", {"id": call_id})
    c = _row(c)
    if user.role != "ops" and c.get("to_number"):
        c["to_number"] = c["to_number"][:3] + "•••••" + c["to_number"][-2:]
    return {**c, "turns": turns}


@router.post("/v1/calls/pairing")
def pairing(user: User = Depends(actor)):
    """One-time QR for the OpenLine app on the calling phone (needed once; the pairing survives redeploys)."""
    import httpx

    try:
        r = httpx.post(f"{settings.openline_url}/v1/pairing", json={}, timeout=10,
                       headers={"Authorization": f"Bearer {settings.openline_api_key}"})
    except httpx.HTTPError:
        raise ApiError(503, "gateway_down", "The calling gateway is not running yet. Try again in a minute.")
    if r.status_code >= 300:
        raise ApiError(502, "gateway_error", f"Gateway refused pairing ({r.status_code}).")
    d = r.json()
    return {"qr_svg": d.get("qrSvg"), "expires_at": d.get("expiresAt"), "public_url": d.get("publicUrl")}


@router.post("/v1/calls/{call_id}/hangup")
def hangup(call_id: str, user: User = Depends(actor)):
    db = get_db()
    c = db.one("select status, context from calls where id = :id", {"id": call_id})
    if not c:
        raise not_found("call")
    now = datetime.now(timezone.utc).isoformat()
    if c["status"] == "queued":
        db.execute("update calls set status = 'cancelled', ended_at = :n, updated_at = :n where id = :id", {"n": now, "id": call_id})
    elif c["status"] in ("dialing", "ringing", "in_call"):
        ctx = json.loads(c["context"]) if isinstance(c["context"], str) else (c["context"] or {})
        db.execute("update calls set context = :c, updated_at = :n where id = :id",
                   {"c": json.dumps({**ctx, "hangup_requested": True}), "n": now, "id": call_id})
    return {"ok": True}
