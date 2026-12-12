"""Canonical JSON + SHA-256 (plan 8.4). Must match apps/web/lib/hash.ts byte-for-byte.

Canonical JSON: UTF-8, keys sorted, separators ',' ':' with no whitespace, non-ASCII kept as UTF-8,
integers only (floats are rejected: use paise, milli-units, basis points), timestamps as ISO-8601 UTC strings.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any


def _check(o: Any, path: str = "$") -> None:
    if isinstance(o, bool) or o is None or isinstance(o, (int, str)):
        return
    if isinstance(o, float):
        raise ValueError(f"float not allowed in canonical JSON at {path}; use integer units")
    if isinstance(o, dict):
        for k, v in o.items():
            if not isinstance(k, str):
                raise ValueError(f"non-string key at {path}")
            _check(v, f"{path}.{k}")
        return
    if isinstance(o, (list, tuple)):
        for i, v in enumerate(o):
            _check(v, f"{path}[{i}]")
        return
    raise ValueError(f"unsupported type {type(o).__name__} at {path}")


def canonical_json(obj: Any) -> str:
    _check(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(obj: Any) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def milli(x: float | None) -> int | None:
    return None if x is None else int(round(float(x) * 1000))


def bps(x: float | None) -> int | None:
    return None if x is None else int(round(float(x) * 10000))
