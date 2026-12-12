"""Tiny SQL layer with two backends:

* Postgres (Supabase) when DATABASE_URL is set -- psycopg 3 + pool, prepared statements OFF (transaction pooler).
* SQLite fallback (LOCAL_DB_PATH, default apps/api/data/local.db) -- schema generated from the Supabase migration.

SQL is written once with named params (`:name`) and portable syntax (ON CONFLICT ... DO NOTHING/UPDATE).
Rows come back as plain dicts with JSON decoded, dates/times as ISO strings, Decimals as float, UUIDs as str.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

from .config import settings

SCHEMA_FILE = Path(__file__).resolve().parents[3] / "supabase" / "migrations" / "20261212000001_schema.sql"
_SCHEMA_FALLBACK = Path(__file__).resolve().parent / "schema_snapshot.sql"


def _schema_sql() -> str:
    p = SCHEMA_FILE if SCHEMA_FILE.exists() else _SCHEMA_FALLBACK
    return p.read_text(encoding="utf-8")


def _column_types() -> tuple[set[str], set[str]]:
    js, bools = set(), set()
    for line in _schema_sql().splitlines():
        m = re.match(r"\s+([a-z_0-9]+)\s+(jsonb|boolean)\b", line)
        if m:
            (js if m.group(2) == "jsonb" else bools).add(m.group(1))
    return js, bools


JSON_COLS, BOOL_COLS = _column_types()


def sqlite_ddl() -> list[str]:
    sql = _schema_sql()
    sql = re.sub(r"--[^\n]*", "", sql)
    out = []
    for stmt in sql.split(";"):
        s = stmt.strip()
        if not s or s.startswith("create extension"):
            continue
        s = s.replace("public.", "")
        s = s.replace("bigserial primary key", "integer primary key autoincrement")
        s = s.replace("default gen_random_uuid()", "").replace("default now()", "default CURRENT_TIMESTAMP")
        out.append(s)
    return out


def _named_to_pyformat(sql: str) -> str:
    # :name -> %(name)s ; leave ::casts alone; escape literal %
    sql = sql.replace("%", "%%")
    return re.sub(r"(?<!:):([a-zA-Z_][a-zA-Z0-9_]*)", r"%(\1)s", sql)


def _norm_val(k: str, v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, uuid.UUID):
        return str(v)
    if k in JSON_COLS and isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return v
    if k in BOOL_COLS and isinstance(v, int):
        return bool(v)
    return v


def _norm_row(d: dict) -> dict:
    return {k: _norm_val(k, v) for k, v in d.items()}


class DB:
    def __init__(self) -> None:
        self.kind = "postgres" if settings.database_url else "sqlite"
        self._lock = threading.RLock()
        if self.kind == "postgres":
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool
            self.pool = ConnectionPool(settings.database_url, min_size=1, max_size=settings.db_pool_size,
                                       kwargs={"prepare_threshold": None, "row_factory": dict_row, "autocommit": True},
                                       open=False, timeout=20)
            self.pool.open(wait=False)
        else:
            path = Path(settings.local_db_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("pragma journal_mode=wal")
            self.conn.execute("pragma synchronous=normal")
            for s in sqlite_ddl():
                self.conn.execute(s)

    # ---------------------------------------------------------------- params
    def _params(self, params: dict | None) -> dict:
        out = {}
        for k, v in (params or {}).items():
            if isinstance(v, (dict, list)):
                if self.kind == "postgres":
                    from psycopg.types.json import Jsonb
                    v = Jsonb(v)
                else:
                    v = json.dumps(v, separators=(",", ":"), default=str)
            elif isinstance(v, bool) and self.kind == "sqlite":
                v = int(v)
            elif isinstance(v, (datetime, date)) and self.kind == "sqlite":
                v = v.isoformat()
            elif isinstance(v, uuid.UUID):
                v = str(v)
            out[k] = v
        return out

    # ---------------------------------------------------------------- core
    def all(self, sql: str, params: dict | None = None) -> list[dict]:
        p = self._params(params)
        if self.kind == "postgres":
            with self.pool.connection() as c:
                cur = c.execute(_named_to_pyformat(sql), p)
                rows = cur.fetchall() if cur.description else []
            return [_norm_row(r) for r in rows]
        with self._lock:
            cur = self.conn.execute(sql, p)
            rows = cur.fetchall() if cur.description else []
        return [_norm_row(dict(r)) for r in rows]

    def one(self, sql: str, params: dict | None = None) -> dict | None:
        r = self.all(sql, params)
        return r[0] if r else None

    def scalar(self, sql: str, params: dict | None = None) -> Any:
        r = self.one(sql, params)
        return next(iter(r.values())) if r else None

    def execute(self, sql: str, params: dict | None = None) -> int:
        p = self._params(params)
        if self.kind == "postgres":
            with self.pool.connection() as c:
                return c.execute(_named_to_pyformat(sql), p).rowcount
        with self._lock:
            return self.conn.execute(sql, p).rowcount

    def insert(self, table: str, row: dict, on_conflict: str | None = None, update: Iterable[str] | None = None,
               returning: bool = True) -> dict | None:
        cols = list(row)
        sql = f"insert into {table} ({', '.join(cols)}) values ({', '.join(':' + c for c in cols)})"
        if on_conflict:
            if update:
                sets = ", ".join(f"{c} = excluded.{c}" for c in update)
                sql += f" on conflict ({on_conflict}) do update set {sets}"
            else:
                sql += f" on conflict ({on_conflict}) do nothing"
        if returning:
            sql += " returning *"
            return self.one(sql, row)
        self.execute(sql, row)
        return None

    def update(self, table: str, where: dict, values: dict) -> int:
        sets = ", ".join(f"{k} = :v_{k}" for k in values)
        cond = " and ".join(f"{k} = :w_{k}" for k in where)
        params = {**{f"v_{k}": v for k, v in values.items()}, **{f"w_{k}": v for k, v in where.items()}}
        return self.execute(f"update {table} set {sets} where {cond}", params)

    def bulk_insert(self, table: str, cols: list[str], rows: list[tuple], on_conflict: str | None = None,
                    update: Iterable[str] | None = None) -> int:
        """Fast path for the loader. Postgres: COPY into a temp table then upsert."""
        if not rows:
            return 0
        if self.kind == "postgres":
            with self.pool.connection() as c:
                with c.transaction():
                    c.execute(f"create temp table _tmp (like {table} including defaults) on commit drop")
                    with c.cursor().copy(f"copy _tmp ({', '.join(cols)}) from stdin") as cp:
                        for r in rows:
                            cp.write_row([json.dumps(v) if isinstance(v, (dict, list)) else v for v in r])
                    conflict = ""
                    if on_conflict:
                        conflict = (f" on conflict ({on_conflict}) do update set "
                                    + ", ".join(f"{u} = excluded.{u}" for u in update)) if update else \
                            f" on conflict ({on_conflict}) do nothing"
                    n = c.execute(f"insert into {table} ({', '.join(cols)}) select {', '.join(cols)} from _tmp"
                                  + conflict).rowcount
            return n
        verb = "insert or replace" if update else "insert or ignore"
        sql = f"{verb} into {table} ({', '.join(cols)}) values ({', '.join('?' for _ in cols)})"
        conv = [tuple(json.dumps(v) if isinstance(v, (dict, list)) else (int(v) if isinstance(v, bool) else v)
                      for v in r) for r in rows]
        with self._lock:
            self.conn.execute("begin")
            self.conn.executemany(sql, conv)
            self.conn.execute("commit")
        return len(rows)

    @contextmanager
    def tx(self):
        """Best-effort transaction scope (SQLite: real; Postgres: autocommit per statement, writes are idempotent)."""
        if self.kind == "sqlite":
            with self._lock:
                yield self
        else:
            yield self

    def ping(self) -> bool:
        try:
            return self.scalar("select 1 as ok") == 1
        except Exception:  # noqa: BLE001
            return False


_db: DB | None = None
_db_lock = threading.Lock()


def get_db() -> DB:
    global _db
    with _db_lock:
        if _db is None:
            _db = DB()
    return _db


def new_id() -> str:
    return str(uuid.uuid4())
