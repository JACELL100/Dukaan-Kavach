"""Idempotency-Key storage (idempotency_keys table): a repeated key returns the first response."""
from __future__ import annotations

from datetime import datetime, timezone

from ..db import get_db


def get(scope: str, key: str):
    r = get_db().one("select response from idempotency_keys where key = :k", {"k": f"{scope}:{key}"})
    return r["response"] if r else None


def put(scope: str, key: str, response) -> None:
    get_db().insert("idempotency_keys", {"key": f"{scope}:{key}", "scope": scope, "response": response,
                                         "created_at": datetime.now(timezone.utc).isoformat()},
                    on_conflict="key", returning=False)
