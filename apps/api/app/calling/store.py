"""Database access for the call worker and agent (calls, call_turns, worker_status, merchants).

Uses the app's own DB layer (Postgres on Supabase, SQLite in tests) in a thread, so the audio event loop never
blocks. Rows come back as attribute objects (call.status, call.purpose ...) like the ported worker/agent expect.
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from ..db import get_db, new_id

log = logging.getLogger("kavach.calling.store")
FINAL = ("completed", "no_answer", "failed", "cancelled")
JSON_COLS = ("context", "outcome")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _dt(v):
    if isinstance(v, str) and v:
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return v
    return v


def _obj(row: dict | None):
    if not row:
        return None
    d = dict(row)
    for k in JSON_COLS:
        if isinstance(d.get(k), str):
            try:
                d[k] = json.loads(d[k])
            except ValueError:
                d[k] = {}
        d[k] = d.get(k) or {}
    for k in ("created_at", "updated_at", "answered_at", "ended_at", "not_before"):
        d[k] = _dt(d.get(k))
    d["id"] = uuid.UUID(str(d["id"]))
    d["attempts"] = int(d.get("attempts") or 0)
    d.setdefault("channel", "phone")
    return SimpleNamespace(**d)


def _iso(v):
    return v.isoformat() if isinstance(v, datetime) else v


async def _t(fn, *a, attempts: int = 3, **kw):
    delay = 0.3
    for i in range(attempts):
        try:
            return await asyncio.to_thread(fn, *a, **kw)
        except Exception as e:  # noqa: BLE001 - DB blips: retry a couple of times
            if i == attempts - 1:
                raise
            log.warning("db call failed (%s), retrying", type(e).__name__)
            await asyncio.sleep(delay)
            delay *= 3


# ---------------------------------------------------------------- sync helpers
def _update(call_id, only_if_status, values: dict) -> bool:
    values = {k: (json.dumps(v) if k in JSON_COLS and v is not None else _iso(v)) for k, v in values.items()}
    values.setdefault("updated_at", utcnow().isoformat())
    sets = ", ".join(f"{k} = :{k}" for k in values)
    sql = f"update calls set {sets} where id = :_id"
    args = {**values, "_id": str(call_id)}
    if only_if_status:
        sql += " and status in (" + ", ".join(f":_s{i}" for i in range(len(only_if_status))) + ")"
        args.update({f"_s{i}": s for i, s in enumerate(only_if_status)})
    before = get_db().one("select status from calls where id = :id", {"id": str(call_id)})
    if not before or (only_if_status and before["status"] not in only_if_status):
        return False
    get_db().execute(sql, args)
    return True


def _get(call_id):
    return _obj(get_db().one("select * from calls where id = :id", {"id": str(call_id)}))


def _load(call_id):
    c = _get(call_id)
    m = get_db().one("select * from merchants where id = :id", {"id": str(c.merchant_id)}) if c and c.merchant_id else None
    return c, (SimpleNamespace(**m) if m else None)


def _add_turn(call_id, role, text):
    get_db().insert("call_turns", {"id": new_id(), "call_id": str(call_id), "role": role, "text": text[:2000],
                                   "at": utcnow().isoformat()}, returning=False)


def _merge_outcome(call_id, fields: dict) -> dict:
    c = _get(call_id)
    if c is None:
        return {}
    out = dict(c.outcome or {})
    acts = list(out.get("actions") or [])
    for a in fields.pop("actions", []) or []:
        if a not in acts:
            acts.append(a)
    out.update({k: v for k, v in fields.items() if v is not None})
    if acts:
        out["actions"] = acts
    _update(call_id, None, {"outcome": out})
    return out


def _heartbeat(data: dict):
    get_db().insert("worker_status", {"id": 1, "data": data, "updated_at": utcnow().isoformat()},
                    on_conflict="id", update=["data", "updated_at"], returning=False)


# ---------------------------------------------------------------- async API (used by worker.py / agent.py)
async def update_call(call_id, only_if_status: tuple[str, ...] | None = None, **values) -> bool:
    return await _t(_update, call_id, only_if_status, values)


async def get_call(call_id):
    return await _t(_get, call_id)


async def load_call(call_id):
    return await _t(_load, call_id)


async def add_turn(call_id, role: str, text: str) -> None:
    await _t(_add_turn, call_id, role, text)


async def merge_outcome(call_id, **fields) -> dict:
    return await _t(_merge_outcome, call_id, fields)


async def heartbeat(data: dict) -> None:
    await _t(_heartbeat, data, attempts=1)


async def next_queued():
    now = utcnow().isoformat()
    row = await _t(lambda: get_db().one(
        "select * from calls where status = 'queued' and coalesce(channel, 'phone') <> 'web' "
        "and (not_before is null or not_before <= :n) order by created_at limit 1", {"n": now}))
    return _obj(row)


async def expire_stale(ttl_minutes: int) -> None:
    from datetime import timedelta
    cutoff = (utcnow() - timedelta(minutes=ttl_minutes)).isoformat()
    await _t(lambda: get_db().execute(
        "update calls set status = 'failed', error = :e, ended_at = :n, updated_at = :n where status = 'queued' and created_at < :c",
        {"e": f"Expired: still queued after {ttl_minutes} minutes", "n": utcnow().isoformat(), "c": cutoff}))


async def live_calls(exclude=None, older_than_s: float | None = None) -> list:
    from datetime import timedelta
    sql = "select * from calls where status in ('dialing', 'ringing', 'in_call')"
    args: dict = {}
    if exclude:
        sql += " and id <> :x"
        args["x"] = str(exclude)
    if older_than_s is not None:
        sql += " and updated_at < :c"
        args["c"] = (utcnow() - timedelta(seconds=older_than_s)).isoformat()
    return [_obj(r) for r in await _t(lambda: get_db().all(sql, args))]


async def tables_ready() -> str | None:
    try:
        await _t(lambda: get_db().one("select id from calls limit 1"), attempts=2)
        await _t(lambda: get_db().one("select id from worker_status limit 1"), attempts=2)
        return None
    except Exception as e:  # noqa: BLE001
        return f"call tables missing or DB unreachable ({type(e).__name__}: {str(e)[:160]})"
