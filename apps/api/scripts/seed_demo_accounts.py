"""Create the email/password demo accounts and give them realistic (simulated) data.

Usage (from apps/api):  python scripts/seed_demo_accounts.py '<password>' [only@these.emails ...]

Only demo merchants (is_demo = true) are touched, so real Google-login users and their data are unaffected.
Idempotent: re-running resets the passwords and tops up the data.
"""
from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import settings  # noqa: E402
from app.db import get_db, new_id  # noqa: E402
from app.services import insurance, trigger_engine  # noqa: E402
from app.services.hashing import sha256_hex  # noqa: E402

PASSWORD = sys.argv[1]
ACCOUNTS = [
    {"email": "merchant@example.com", "name": "Sunita Patil (demo)", "role": "merchant", "kind": "covered"},
    {"email": "newshop@example.com", "name": "Ravi Yadav (demo)", "role": "merchant", "kind": "uncovered"},
    {"email": "ops@example.com", "name": "Kavach Ops (demo)", "role": "ops", "kind": None},
    {"email": "insurer@example.com", "name": "Partner Insurer (demo)", "role": "insurer", "kind": None},
]
ONLY = [a for a in sys.argv[2:] if "@" in a]  # optional: seed just these emails, e.g. insurer@example.com
H = {"apikey": settings.supabase_service_role_key, "Authorization": f"Bearer {settings.supabase_service_role_key}"}
AUTH = settings.supabase_url.rstrip("/") + "/auth/v1/admin/users"
db = get_db()


def upsert_user(a: dict) -> str:
    """Create (or reset) a confirmed Supabase Auth user; return its id."""
    r = httpx.post(AUTH, headers=H, json={"email": a["email"], "password": PASSWORD, "email_confirm": True,
                                          "user_metadata": {"full_name": a["name"], "demo": True}}, timeout=30)
    if r.status_code in (200, 201):
        return r.json()["id"]
    # already exists: find it and reset the password
    page = httpx.get(AUTH, headers=H, params={"per_page": 1000}, timeout=30).json()
    u = next(x for x in page.get("users", []) if (x.get("email") or "").lower() == a["email"])
    httpx.put(f"{AUTH}/{u['id']}", headers=H, json={"password": PASSWORD, "email_confirm": True}, timeout=30).raise_for_status()
    return u["id"]


def seed_policy(mid: str, days: int = 240) -> str:
    """Active policy started `days` ago (waiting period over) with daily premium history."""
    q = insurance.create_quote(mid)
    start = date.today() - timedelta(days=days)
    pid = new_id()
    p = {"id": pid, "merchant_id": mid, "quote_id": q["id"], "status": "active", "start_date": start.isoformat(),
         "waiting_until": (start + timedelta(days=7)).isoformat(), "end_date": (start + timedelta(days=364)).isoformat(),
         "daily_cover_paise": q["daily_cover_paise"], "premium_daily_paise": q["premium_daily_paise"], "max_days": q["max_days"],
         "days_used": 0, "emi_first": True, "created_at": datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc).isoformat()}
    p["terms"] = insurance.terms_record(p, q["baseline_paise"])
    p["terms_hash"] = sha256_hex(p["terms"])
    db.execute("update policies set status = 'replaced' where merchant_id = :m and status = 'active'", {"m": mid})
    db.insert("policies", p, returning=False)
    db.bulk_insert("premiums", ["policy_id", "date", "amount_paise", "status"],
                   [(pid, (start + timedelta(days=i)).isoformat(), p["premium_daily_paise"], "deducted_from_settlement") for i in range(1, days)],
                   "policy_id, date")
    return pid


def pick_merchant(kind: str, uid: str) -> dict:
    owned = db.one("select m.* from profiles p join merchants m on m.id = p.merchant_id where p.id = :u", {"u": uid})
    if owned:
        return owned
    return db.one("""select m.* from merchants m where m.is_demo = true and m.ward_code = 'L' and m.category = 'kirana'
                     and m.owner_user_id is null and exists (select 1 from loans l where l.merchant_id = m.id)
                     order by m.display_name desc limit 1""")


for a in ACCOUNTS:
    if ONLY and a["email"] not in ONLY:
        continue
    uid = upsert_user(a)
    mid = None
    if a["role"] == "merchant":
        m = pick_merchant(a["kind"], uid)
        mid = m["id"]
        db.execute("update merchants set owner_user_id = :u where id = :m", {"u": uid, "m": mid})
        if a["kind"] == "covered":
            if not db.one("select id from policies where merchant_id = :m and status = 'active' and start_date < :d",
                          {"m": mid, "d": (date.today() - timedelta(days=30)).isoformat()}):
                seed_policy(mid)
            # pay out on the three heaviest real rain days in Kurla (replay mode = treat as covered days)
            days = db.all("select date from weather_daily where ward_code = 'L' order by precip_mm desc nulls last limit 3")
            for d in days:
                trigger_engine.evaluate("L", date.fromisoformat(str(d["date"])[:10]), "weather_only", replay=True)
        else:  # show onboarding live: no active policy
            db.execute("update policies set status = 'replaced' where merchant_id = :m and status = 'active'", {"m": mid})
    db.insert("profiles", {"id": uid, "role": a["role"], "merchant_id": mid, "email": a["email"], "full_name": a["name"],
                           "language": "hi", "created_at": datetime.now(timezone.utc).isoformat()},
              on_conflict="id", update=["role", "merchant_id", "email", "full_name"])
    pay = db.one("select count(*) as n, coalesce(sum(amount_paise),0) as s, coalesce(sum(emi_covered_paise),0) as e from payouts "
                 "where merchant_id = :m", {"m": mid}) if mid else None
    print(f"{a['email']:24} role={a['role']:8} shop={(m['display_name'] if mid else '-'):28} "
          f"payouts={pay['n'] if pay else '-'} total=Rs{(pay['s'] // 100) if pay else '-'} emi=Rs{(pay['e'] // 100) if pay else '-'}")
