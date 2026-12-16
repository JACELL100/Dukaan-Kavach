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
if not cands:
    raise SystemExit("no free demo merchant with a loan and no policy")
m = cands[0]
db.execute("update merchants set owner_user_id = null where owner_user_id = :u", {"u": uid})
db.execute("update merchants set owner_user_id = :u where id = :m", {"u": uid, "m": m["id"]})
db.execute("update profiles set merchant_id = :m where id = :u", {"u": uid, "m": m["id"]})
print("bound dev merchant ->", m["display_name"], m["id"])
