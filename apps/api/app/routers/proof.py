"""Public proof endpoint (plan 8.4): canonical JSON, recomputed hash, stored hash, PDA, signature."""
from __future__ import annotations

from fastapi import APIRouter

from ..db import get_db
from ..deps import ApiError, not_found
from ..services import chain
from ..services.hashing import canonical_json, sha256_hex

router = APIRouter()
KINDS = {"policy": ("policies", "terms", "terms_hash", "PolicyAnchor"),
         "trigger": ("triggers", "evidence", "evidence_hash", "TriggerRecord"),
         "payout": ("payouts", "calc", "calc_hash", "PayoutRecord")}


@router.get("/v1/proof/{kind}/{ref_id}")
def proof(kind: str, ref_id: str):
    if kind not in KINDS:
        raise ApiError(422, "validation_error", "kind must be policy|trigger|payout")
    table, rec_col, hash_col, layout = KINDS[kind]
    db = get_db()
    row = db.one(f"select * from {table} where id = :id", {"id": ref_id})
    if not row:
        raise not_found(kind)
    record = row.get(rec_col)
    if not isinstance(record, dict):
        raise ApiError(404, "not_found", f"{kind} has no hashed record")
    is_demo = True
    if kind != "trigger":
        is_demo = bool(db.scalar("select is_demo from merchants where id = :id", {"id": row["merchant_id"]}))
    canon = canonical_json(record)
    h = sha256_hex(record)
    if kind == "trigger":
        eligible = bool(row.get("fired"))
    else:
        eligible = is_demo
    out = {"kind": kind, "id": ref_id, "record": record, "canonical_json": canon, "hash": h,
           "stored_hash": row.get(hash_col), "match": h == row.get(hash_col), "hash_field": hash_col,
           "explanation_en": row.get("explanation_en"), "explanation_hi": row.get("explanation_hi"),
           "chain": {**chain.status_block(row.get("chain_signature"), row.get("chain_pda"), eligible),
                     "account_layout": layout}}
    if kind == "payout":
        out["simulated"] = True
    return out
