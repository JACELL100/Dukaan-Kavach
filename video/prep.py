"""Run from apps/api: bind the dev 'merchant' login to a fresh demo kirana in Kurla (no policy yet) so onboarding can be shown."""
import uuid
from app.db import get_db
from app.deps import DEV_NS
db = get_db()
uid = str(uuid.uuid5(DEV_NS, "merchant"))
cands = db.all("""select m.id, m.display_name from merchants m
  where m.is_demo = true and m.ward_code = 'L' and m.category = 'kirana' and m.owner_user_id is null
    and not exists (select 1 from policies p where p.merchant_id = m.id)
    and exists (select 1 from loans l where l.merchant_id = m.id) order by m.display_name limit 3""")
print("candidates", cands)
if not cands:  # free up one of OUR seeded dummy policies (no payouts, nothing on chain) so onboarding can be shown again
    v = db.one("""select p.id, p.merchant_id from policies p join merchants m on m.id = p.merchant_id
      where m.is_demo = true and m.ward_code = 'L' and m.category = 'kirana' and p.chain_signature is null
        and not exists (select 1 from payouts y where y.policy_id = p.id)
        and exists (select 1 from loans l where l.merchant_id = m.id) order by m.display_name limit 1""")
    if not v:
        raise SystemExit("no free demo merchant with a loan and no policy")
    db.execute("delete from premiums where policy_id = :p", {"p": v["id"]})
    db.execute("delete from policies where id = :p", {"p": v["id"]})
    cands = db.all("select id, display_name from merchants where id = :m", {"m": v["merchant_id"]})
    print("freed seeded dummy policy for", cands)
m = cands[0]
db.execute("update merchants set owner_user_id = null where owner_user_id = :u", {"u": uid})
db.execute("update merchants set owner_user_id = :u where id = :m", {"u": uid, "m": m["id"]})
db.execute("update profiles set merchant_id = :m where id = :u", {"u": uid, "m": m["id"]})
print("bound dev merchant ->", m["display_name"], m["id"])

# ---- dummy portfolio so the ops dashboard looks like a running book (simulated, labelled so in the UI)
from datetime import date, datetime, timedelta, timezone
from app.db import new_id
from app.services import insurance
from app.services.hashing import sha256_hex

DAYS = 300
today = date.today()
start = today - timedelta(days=DAYS)
free = db.all("""select m.id from merchants m where m.is_demo = true and m.id <> :me
    and not exists (select 1 from policies p where p.merchant_id = m.id and p.status = 'active') order by m.display_name limit 26""",
              {"me": m["id"]})
made = 0
for r in free:
    try:
        q = insurance.create_quote(r["id"])
        if not q or not q.get("id"):
            continue
        pid = new_id()
        p = {"id": pid, "merchant_id": r["id"], "quote_id": q["id"], "status": "active", "start_date": start.isoformat(),
             "waiting_until": (start + timedelta(days=7)).isoformat(), "end_date": (start + timedelta(days=364)).isoformat(),
             "daily_cover_paise": q["daily_cover_paise"], "premium_daily_paise": q["premium_daily_paise"],
             "max_days": q["max_days"], "days_used": 0, "emi_first": True,
             "created_at": datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc).isoformat()}
        terms = insurance.terms_record(p, q["baseline_paise"])
        p["terms"], p["terms_hash"] = terms, sha256_hex(terms)
        db.insert("policies", p, returning=False)
        rows = [(pid, (start + timedelta(days=i)).isoformat(), p["premium_daily_paise"], "deducted_from_settlement")
                for i in range(1, DAYS)]
        db.bulk_insert("premiums", ["policy_id", "date", "amount_paise", "status"], rows, "policy_id, date")
        made += 1
    except Exception as e:  # noqa: BLE001
        print("seed skip", r["id"], str(e)[:120])
print("seeded policies:", made)
