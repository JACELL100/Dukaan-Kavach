"""Build supabase/all.sql from migrations/ + seed/, and optionally apply it to DATABASE_URL.

  python supabase/apply.py            # rebuild all.sql only
  python supabase/apply.py --apply    # rebuild and apply (reads DATABASE_URL from env or apps/api/.env)

Works with the Supabase transaction pooler (port 6543): prepared statements are disabled.
Equivalent alternatives: `supabase db push`, or paste all.sql into the SQL editor.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def build() -> str:
    parts = []
    for f in sorted((ROOT / "migrations").glob("*.sql")) + sorted((ROOT / "seed").glob("*.sql")):
        parts.append(f"-- ===== {f.relative_to(ROOT).as_posix()} =====\n{f.read_text(encoding='utf-8')}\n")
    sql = "\n".join(parts)
    (ROOT / "all.sql").write_text(sql, encoding="utf-8")
    return sql


def load_env() -> None:
    env = ROOT.parent / "apps" / "api" / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main() -> None:
    sql = build()
    print("wrote", ROOT / "all.sql")
    if "--apply" not in sys.argv:
        return
    load_env()
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL is not set")
    import psycopg
    with psycopg.connect(url, prepare_threshold=None, autocommit=True) as conn:
        conn.execute(sql)
        n = conn.execute("select count(*) from information_schema.tables where table_schema='public'").fetchone()[0]
        pubs = conn.execute("select count(*) from pg_publication_tables where pubname='supabase_realtime'").fetchone()[0]
        rls = conn.execute("select count(*) from pg_policies where schemaname='public'").fetchone()[0]
    print(f"applied: {n} public tables/views, {rls} RLS policies, {pubs} realtime tables")


if __name__ == "__main__":
    main()
