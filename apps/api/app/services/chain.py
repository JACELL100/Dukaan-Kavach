"""Solana devnet client for the kavach_ledger Anchor program (plan 8.5).

* Anchor instructions are built by hand: discriminator = sha256("global:<ix>")[:8] + Borsh args (little-endian).
* PDAs: ["config"], ["policy", id16], ["trigger", id16], ["payout", id16].
* Non-blocking: `enqueue()` writes a chain_receipts row (status pending) and returns immediately; a background
  thread tries to send. `retry_pending()` (job) re-sends anything still pending. The DB write never waits on chain.
* When PROGRAM_ID or SOLANA_KEYPAIR_JSON is unset every call is a no-op and status is "disabled".
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import struct
import threading
import uuid
from datetime import date, datetime, timezone

import httpx

from ..config import settings
from ..db import get_db, new_id

log = logging.getLogger("chain")
PERILS = {"rain": 1, "heat": 2, "bandh": 3, "power": 4, "flood": 5, "other": 9}
MODES = {"weather_only": 1, "dual": 2}
SYSTEM_PROGRAM = "11111111111111111111111111111111"
ONCHAIN_POLICY_SCOPE = "demo"  # only demo merchants' policies/payouts go on-chain (devnet rent budget, plan 8.6)


def disc(name: str) -> bytes:
    return hashlib.sha256(f"global:{name}".encode()).digest()[:8]


def id16(u: str) -> bytes:
    return uuid.UUID(str(u)).bytes


def fixed(s: str, n: int) -> bytes:
    b = s.encode("utf-8")[:n]
    return b + b"\0" * (n - len(b))


def ts(d) -> int:
    if isinstance(d, str):
        d = datetime.fromisoformat(d) if "T" in d else date.fromisoformat(d)
    if isinstance(d, datetime):
        return int(d.timestamp())
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


# ------------------------------------------------------------------ encoders (pure, unit tested)
def enc_anchor_policy(policy_id: str, terms_hash_hex: str, cover: int, start_ts: int, end_ts: int) -> bytes:
    return disc("anchor_policy") + id16(policy_id) + bytes.fromhex(terms_hash_hex) + struct.pack("<Qqq", cover, start_ts, end_ts)


def enc_record_trigger(trigger_id: str, ward: str, peril: str, mode: str, index_milli: int, threshold_milli: int,
                       alr_bps: int, evidence_hash_hex: str, model_version: str) -> bytes:
    return (disc("record_trigger") + id16(trigger_id) + fixed(ward, 8)
            + struct.pack("<BBqqH", PERILS.get(peril, 9), MODES.get(mode, 1), index_milli, threshold_milli,
                          max(0, min(10000, alr_bps)))
            + bytes.fromhex(evidence_hash_hex) + fixed(model_version, 16))


def enc_record_payout(payout_id: str, amount: int, calc_hash_hex: str) -> bytes:
    return disc("record_payout") + id16(payout_id) + struct.pack("<Q", amount) + bytes.fromhex(calc_hash_hex)


# ------------------------------------------------------------------ solders helpers
def _program():
    from solders.pubkey import Pubkey
    return Pubkey.from_string(settings.program_id)


def pda(seed: str, ref_id: str | None = None) -> str | None:
    if not settings.program_id:
        return None
    from solders.pubkey import Pubkey
    seeds = [seed.encode()] + ([id16(ref_id)] if ref_id else [])
    return str(Pubkey.find_program_address(seeds, _program())[0])


def _keypair():
    from solders.keypair import Keypair
    return Keypair.from_bytes(bytes(json.loads(settings.solana_keypair_json)))


def _rpc(method: str, params: list) -> dict:
    r = httpx.post(settings.solana_rpc_url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                   timeout=20)
    r.raise_for_status()
    js = r.json()
    if "error" in js:
        raise RuntimeError(f"rpc {method}: {js['error']}")
    return js["result"]


def _send(data: bytes, accounts: list[tuple[str, bool, bool]]) -> str:
    from solders.hash import Hash
    from solders.instruction import AccountMeta, Instruction
    from solders.message import Message
    from solders.pubkey import Pubkey
    from solders.transaction import Transaction
    kp = _keypair()
    metas = [AccountMeta(Pubkey.from_string(a), is_signer=s, is_writable=w) for a, s, w in accounts]
    ix = Instruction(_program(), data, metas)
    bh = _rpc("getLatestBlockhash", [{"commitment": "confirmed"}])["value"]["blockhash"]
    tx = Transaction([kp], Message([ix], kp.pubkey()), Hash.from_string(bh))
    raw = base64.b64encode(bytes(tx)).decode()
    return _rpc("sendTransaction", [raw, {"encoding": "base64", "preflightCommitment": "confirmed"}])


def _accounts_common(target_pda: str) -> list[tuple[str, bool, bool]]:
    kp = _keypair()
    return [(pda("config"), False, False), (target_pda, False, True), (str(kp.pubkey()), True, True),
            (SYSTEM_PROGRAM, False, False)]


def account_exists(address: str) -> bool:
    res = _rpc("getAccountInfo", [address, {"encoding": "base64", "commitment": "confirmed"}])
    return res.get("value") is not None


# ------------------------------------------------------------------ public API
def status_block(signature: str | None, pda_addr: str | None, eligible: bool = True) -> dict:
    if not settings.chain_enabled:
        st = "disabled"
    elif not eligible:
        st = "offchain"
    else:
        st = "recorded" if signature else "pending"
    return {"status": st, "signature": signature, "pda": pda_addr, "cluster": settings.solana_cluster,
            "program_id": settings.program_id or None,
            "explorer_url": (f"https://explorer.solana.com/tx/{signature}?cluster={settings.solana_cluster}"
                             if signature else None),
            "account_url": (f"https://explorer.solana.com/address/{pda_addr}?cluster={settings.solana_cluster}"
                            if pda_addr else None)}


def health() -> dict:
    out = {"enabled": settings.chain_enabled, "reachable": None, "cluster": settings.solana_cluster,
           "program_id": settings.program_id or None}
    if settings.chain_enabled:
        try:
            _rpc("getHealth", [])
            out["reachable"] = True
        except Exception:  # noqa: BLE001
            out["reachable"] = False
    return out


def _table(kind: str) -> str:
    return {"policy": "policies", "trigger": "triggers", "payout": "payouts"}[kind]


def _send_for(kind: str, ref_id: str) -> tuple[str, str]:
    db = get_db()
    row = db.one(f"select * from {_table(kind)} where id = :id", {"id": ref_id})
    if row is None:
        raise RuntimeError(f"{kind} {ref_id} not found")
    if kind == "policy":
        addr = pda("policy", ref_id)
        data = enc_anchor_policy(ref_id, row["terms_hash"], int(row["daily_cover_paise"]), ts(row["start_date"]),
                                 ts(row["end_date"]))
        accts = _accounts_common(addr)
    elif kind == "trigger":
        addr = pda("trigger", ref_id)
        from .hashing import bps, milli
        data = enc_record_trigger(ref_id, row["ward_code"], row.get("peril") or "rain", row["mode"],
                                  milli(row["index_value"]) or 0, milli(row["threshold"]) or 0,
                                  bps(row.get("area_loss_ratio") or 0) or 0, row["evidence_hash"],
                                  row.get("model_version") or "")
        accts = _accounts_common(addr)
    else:
        addr = pda("payout", ref_id)
        pol_pda, trig_pda = pda("policy", row["policy_id"]), pda("trigger", row["trigger_id"])
        # dependencies must exist on chain first
        for k, rid, a in (("policy", row["policy_id"], pol_pda), ("trigger", row["trigger_id"], trig_pda)):
            if not account_exists(a):
                sig, _ = _send_for(k, rid)
                db.execute(f"update {_table(k)} set chain_signature = :s, chain_pda = :p where id = :id",
                           {"s": sig, "p": a, "id": rid})
        data = enc_record_payout(ref_id, int(row["amount_paise"]), row["calc_hash"])
        kp = _keypair()
        accts = [(pda("config"), False, False), (pol_pda, False, False), (trig_pda, False, False), (addr, False, True),
                 (str(kp.pubkey()), True, True), (SYSTEM_PROGRAM, False, False)]
    if account_exists(addr):  # already recorded (idempotent): reuse
        return row.get("chain_signature") or "already-recorded", addr
    return _send(data, accts), addr


def _attempt(receipt_id: str, kind: str, ref_id: str) -> None:
    db = get_db()
    try:
        sig, addr = _send_for(kind, ref_id)
        db.execute(f"update {_table(kind)} set chain_signature = :s, chain_pda = :p where id = :id",
                   {"s": sig, "p": addr, "id": ref_id})
        db.execute("update chain_receipts set status = 'recorded', signature = :s, pda = :p, attempts = attempts + 1 "
                   "where id = :id", {"s": sig, "p": addr, "id": receipt_id})
    except Exception as e:  # noqa: BLE001
        log.warning("chain write %s %s failed: %s", kind, ref_id, str(e)[:200])
        db.execute("update chain_receipts set attempts = attempts + 1, last_error = :e where id = :id",
                   {"e": str(e)[:500], "id": receipt_id})


def enqueue(kind: str, ref_id: str, background: bool = True) -> dict:
    """Queue a chain write. Never raises; never blocks the caller (unless background=False, used by tests)."""
    if not settings.chain_enabled:
        return status_block(None, None)
    db = get_db()
    addr = pda(kind, ref_id)
    if db.scalar("select count(*) as n from chain_receipts where kind = :k and ref_id = :r and status = 'pending'",
                 {"k": kind, "r": ref_id}):
        return status_block(None, addr)  # already queued; the retry job will finish it
    rid = new_id()
    db.insert("chain_receipts", {"id": rid, "kind": kind, "ref_id": ref_id, "pda": addr,
                                 "cluster": settings.solana_cluster, "status": "pending", "attempts": 0,
                                 "created_at": datetime.now(timezone.utc).isoformat()}, returning=False)
    db.execute(f"update {_table(kind)} set chain_pda = :p where id = :id", {"p": addr, "id": ref_id})
    if background:
        threading.Thread(target=_attempt, args=(rid, kind, ref_id), daemon=True).start()
    else:
        _attempt(rid, kind, ref_id)
    return status_block(None, addr)


def retry_pending(limit: int = 50) -> dict:
    if not settings.chain_enabled:
        return {"enabled": False, "retried": 0}
    db = get_db()
    # Backfill records created before the program was deployed (never queued).
    # Policies/payouts go on chain only for demo merchants (same rule as insurance.py / payout_engine.py).
    demo = "merchant_id in (select id from merchants where is_demo = true)"
    backfill = (("trigger", "fired = true"), ("policy", demo),
                ("payout", f"policy_id in (select id from policies where {demo})"))
    for kind, cond in backfill:
        for r in db.all(f"select id from {_table(kind)} where {cond} and chain_signature is null "
                        "and id not in (select ref_id from chain_receipts where kind = :k) limit :n",
                        {"k": kind, "n": limit}):
            enqueue(kind, r["id"], background=False)
    rows = db.all("select * from chain_receipts where status = 'pending' and attempts < 10 order by created_at "
                  "limit :n", {"n": limit})
    for r in rows:
        _attempt(r["id"], r["kind"], r["ref_id"])
    left = db.scalar("select count(*) as n from chain_receipts where status = 'pending'")
    return {"enabled": True, "retried": len(rows), "still_pending": left}
