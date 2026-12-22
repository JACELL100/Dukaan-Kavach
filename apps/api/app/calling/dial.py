"""Dial a number RIGHT NOW: python -m app.calling.dial <number> [--purpose payout] [--merchant M-1253] [--lang hi]

Cloud line (default when no local gateway answers): writes the call straight into the shared queue with no
consent/hours checks; the worker inside the Render API picks it up within ~2 s. Then follows it and prints
the transcript.

Local line (a gateway on this machine, OPENLINE_URL): creates the call row already in 'dialing' (so the worker's queue never touches it), places the call through the
OpenLine gateway immediately, follows it to the end (same state handling as the worker) and prints the transcript.
The voice agent must be running (python -m app.calling, ws://127.0.0.1:9101/agent) to talk when it's answered.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from datetime import datetime, timezone

from ..db import get_db, new_id
from .gateway import Gateway, GatewayError, audio_state, pick_device
from ..config import settings


def normalize(n: str) -> str:
    d = re.sub(r"\D", "", n)
    if len(d) < 10:
        sys.exit(f"not a phone number: {n}")
    return "+" + d if n.strip().startswith("+") else "+91" + d[-10:]


def find_merchant(q: str | None) -> dict | None:
    db = get_db()
    if q:
        return db.one("select id, display_name from merchants where display_name like :q or id = :id order by is_demo desc limit 1",
                      {"q": f"%{q}%", "id": q if len(q) == 36 else "00000000-0000-0000-0000-000000000000"})
    return db.one("select id, display_name from merchants where display_name like '%M-1253%' limit 1") or \
        db.one("select id, display_name from merchants where is_demo = true order by display_name limit 1")


async def main(a) -> int:
    if not (a.number or settings.demo_call_number):
        sys.exit("no number given and DEMO_CALL_NUMBER is not set")
    number = normalize(a.number or settings.demo_call_number)
    m = find_merchant(a.merchant)
    ctx: dict = {}
    if m:
        try:
            from ..routers.calls import _context
            ctx = _context(m["id"], a.purpose)
        except Exception as e:  # noqa: BLE001 - e.g. no payout yet: fall back to a general help call
            print(f"note: {getattr(e, 'message', e)}; using a general help call")
            a.purpose, ctx = "assist", {}
    gw = Gateway()
    try:
        devices = await gw.devices()
    except GatewayError:
        await gw.aclose()
        return await via_cloud(a, number, m, ctx)
    dev = pick_device(devices, settings.openline_device_id or None)
    if dev is None:
        sys.exit("no phone connected to the gateway")
    if audio_state(dev) not in (None, "running"):
        sys.exit(f"phone call audio is '{audio_state(dev)}': open the OpenLine app (Call audio -> Start)")
    cid = new_id()
    now = datetime.now(timezone.utc).isoformat()
    get_db().insert("calls", {"id": cid, "merchant_id": m["id"] if m else None, "purpose": a.purpose, "ref_id": None,
                              "channel": "phone", "status": "dialing", "lang": a.lang, "to_number": number, "attempts": 1,
                              "context": {"shop": m["display_name"] if m else None, **ctx}, "outcome": {},
                              "created_by": "chat", "created_at": now, "updated_at": now}, returning=False)
    print(f"dialing {number} now ({a.purpose}, {a.lang}{', as ' + m['display_name'] if m else ''}) via {dev.get('name')}  call {cid}")
    try:
        g = await gw.create_call(dev["id"], number, cid, metadata={"purpose": a.purpose, "source": "chat"})
    except GatewayError as e:
        get_db().execute("update calls set status = 'failed', error = :e, ended_at = :n where id = :id",
                         {"e": str(e)[:300], "n": datetime.now(timezone.utc).isoformat(), "id": cid})
        sys.exit(f"gateway refused the call: {e}")
    get_db().execute("update calls set gateway_call_id = :g where id = :id", {"g": str(g["id"]), "id": cid})
    from .worker import Worker
    status = await Worker(gw, prefetch=False).monitor(cid, str(g["id"]))
    c = get_db().one("select status, error, outcome from calls where id = :id", {"id": cid})
    out = json.loads(c["outcome"]) if isinstance(c["outcome"], str) else (c["outcome"] or {})
    print(f"\nresult: {c['status']}{' (' + c['error'] + ')' if c.get('error') else ''}")
    if out.get("summary"):
        print("summary:", out["summary"])
    for t in get_db().all("select role, text from call_turns where call_id = :id order by at", {"id": cid}):
        print(f"  {t['role']}: {t['text']}")
    await gw.aclose()
    return 0 if status == "completed" else 1


def _line_status() -> tuple[bool, dict]:
    r = get_db().one("select data, updated_at from worker_status where id = 1")
    if not r:
        return False, {}
    data = json.loads(r["data"]) if isinstance(r["data"], str) else (r["data"] or {})
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(str(r["updated_at"]).replace("Z", "+00:00"))).total_seconds()
    return age < 20, data


async def via_cloud(a, number: str, m: dict | None, ctx: dict) -> int:
    online, data = _line_status()
    if not online:
        sys.exit("cloud call worker is offline (Render API asleep or restarting); try again in a minute")
    if not data.get("phone_connected"):
        sys.exit("cloud worker is up but the phone is not connected: open OpenLine on the phone / pair it on the Calls page")
    cid = new_id()
    now = datetime.now(timezone.utc).isoformat()
    get_db().insert("calls", {"id": cid, "merchant_id": m["id"] if m else None, "purpose": a.purpose, "ref_id": None,
                              "channel": "phone", "status": "queued", "lang": a.lang, "to_number": number, "attempts": 0,
                              "context": {"shop": m["display_name"] if m else None, **ctx}, "outcome": {},
                              "created_by": "chat", "created_at": now, "updated_at": now}, returning=False)
    print(f"calling {number} now via the cloud line ({a.purpose}, {a.lang}{', as ' + m['display_name'] if m else ''})  call {cid}")
    last, seen = None, 0
    for _ in range(600):  # up to ~10 min
        c = get_db().one("select status, error, outcome from calls where id = :id", {"id": cid})
        if c["status"] != last:
            print(f"  status: {c['status']}")
            last = c["status"]
        turns = get_db().all("select role, text from call_turns where call_id = :id order by at", {"id": cid})
        for t in turns[seen:]:
            print(f"  {t['role']}: {t['text']}")
        seen = len(turns)
        if c["status"] in ("completed", "no_answer", "failed", "cancelled"):
            out = json.loads(c["outcome"]) if isinstance(c["outcome"], str) else (c["outcome"] or {})
            print(f"\nresult: {c['status']}{' (' + c['error'] + ')' if c.get('error') else ''}")
            if out.get("summary"):
                print("summary:", out["summary"])
            return 0 if c["status"] == "completed" else 1
        await asyncio.sleep(1)
    print("still running after 10 minutes; check the Calls page")
    return 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("number", nargs="?", default=None, help="default: DEMO_CALL_NUMBER from .env")
    ap.add_argument("--purpose", default="assist", choices=["warning", "payout", "premium", "renewal", "assist", "test"])
    ap.add_argument("--merchant", help="shop name fragment or id (default: Kirana M-1253 Kurla)")
    ap.add_argument("--lang", default="hi", choices=["hi", "en"])
    sys.exit(asyncio.run(main(ap.parse_args())))
