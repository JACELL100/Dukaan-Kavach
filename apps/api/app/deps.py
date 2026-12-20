"""Auth (Supabase JWT via JWKS, HS256 secret or /auth/v1/user fallback), roles, dev bypass, errors."""
from __future__ import annotations

import logging
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx
from fastapi import Header, HTTPException, Query, Request

from .config import settings
from .db import get_db

log = logging.getLogger("auth")
DEV_NS = uuid.UUID("0b7f4c1e-7d55-4f53-9a4b-0d7c0a6c2f10")


class ApiError(HTTPException):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(status_code=status, detail={"code": code, "message": message})


def not_found(what: str) -> ApiError:
    return ApiError(404, "not_found", f"{what} not found")


@dataclass
class User:
    id: str
    email: str | None
    role: str
    merchant_id: str | None
    full_name: str | None = None
    language: str = "hi"


_jwks = None
_jwks_lock = threading.Lock()
_user_cache: dict[str, tuple[float, dict]] = {}


def _jwks_client():
    global _jwks
    with _jwks_lock:
        if _jwks is None:
            import jwt
            _jwks = jwt.PyJWKClient(f"{settings.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json",
                                    cache_keys=True, lifespan=3600, timeout=10)
    return _jwks


def verify_token(token: str) -> dict:
    """-> claims {sub, email, ...}. Raises ApiError(401)."""
    import jwt
    if not settings.supabase_url:
        raise ApiError(401, "unauthorized", "Auth is not configured on the server (SUPABASE_URL unset). "
                                            "For local testing set DEV_AUTH=1 and send X-Dev-User.")
    try:
        alg = jwt.get_unverified_header(token).get("alg", "")
    except jwt.PyJWTError as e:
        raise ApiError(401, "unauthorized", f"Malformed token: {e}") from e
    try:
        if alg.startswith(("ES", "RS")):
            key = _jwks_client().get_signing_key_from_jwt(token).key
            return jwt.decode(token, key, algorithms=[alg], audience="authenticated")
        if alg == "HS256" and settings.supabase_jwt_secret:
            return jwt.decode(token, settings.supabase_jwt_secret, algorithms=["HS256"], audience="authenticated")
    except jwt.ExpiredSignatureError as e:
        raise ApiError(401, "unauthorized", "Token expired") from e
    except jwt.PyJWTError as e:
        log.info("jwt verify failed (%s), trying /auth/v1/user", e)
    # fallback: ask Supabase Auth
    hit = _user_cache.get(token)
    if hit and hit[0] > time.time():
        return hit[1]
    apikey = settings.supabase_publishable_key or settings.supabase_anon_key or settings.supabase_service_role_key
    try:
        r = httpx.get(f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
                      headers={"Authorization": f"Bearer {token}", "apikey": apikey}, timeout=10)
    except httpx.HTTPError as e:
        raise ApiError(503, "upstream_unavailable", "Supabase Auth unreachable") from e
    if r.status_code != 200:
        raise ApiError(401, "unauthorized", "Invalid token")
    u = r.json()
    claims = {"sub": u["id"], "email": u.get("email"), "user_metadata": u.get("user_metadata", {})}
    _user_cache[token] = (time.time() + 300, claims)
    return claims


def _ensure_profile(uid: str, email: str | None, name: str | None, default_role: str | None = None) -> dict:
    db = get_db()
    p = db.one("select * from profiles where id = :id", {"id": uid})
    if p is None:
        role = default_role or ("ops" if (email or "").lower() in settings.ops_email_set else "merchant")
        p = db.insert("profiles", {"id": uid, "role": role, "email": email, "full_name": name, "language": "hi",
                                   "created_at": datetime.now(timezone.utc).isoformat()},
                      on_conflict="id", update=["email"])
    elif (email or "").lower() in settings.ops_email_set and p["role"] != "ops":
        db.update("profiles", {"id": uid}, {"role": "ops"})
        p["role"] = "ops"
    return p


def _dev_user(kind: str) -> User:
    kind = kind.strip().lower()
    if kind not in ("merchant", "ops", "insurer"):
        raise ApiError(401, "unauthorized", "X-Dev-User must be 'merchant', 'ops' or 'insurer'")
    uid = str(uuid.uuid5(DEV_NS, kind))
    p = _ensure_profile(uid, f"dev-{kind}@local", f"Dev {kind}", default_role=kind)
    if kind == "merchant" and not p.get("merchant_id"):
        db = get_db()
        m = db.one("select id from merchants where is_demo = :t and (owner_user_id is null or owner_user_id = :u) "
                   "order by case when ward_code = 'L' and category = 'kirana' then 0 else 1 end, display_name limit 1",
                   {"t": True, "u": uid})
        if m:
            db.update("profiles", {"id": uid}, {"merchant_id": m["id"]})
            db.update("merchants", {"id": m["id"]}, {"owner_user_id": uid})
            p["merchant_id"] = m["id"]
    return User(uid, p.get("email"), p["role"], p.get("merchant_id"), p.get("full_name"), p.get("language") or "hi")


def resolve_user(authorization: str | None, x_dev_user: str | None, access_token: str | None = None,
                 dev_user: str | None = None) -> User:
    if settings.dev_auth and (x_dev_user or dev_user):
        return _dev_user(x_dev_user or dev_user or "")
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    token = token or access_token
    if not token:
        hint = " (dev: send X-Dev-User: merchant|ops)" if settings.dev_auth else ""
        raise ApiError(401, "unauthorized", "Missing Authorization: Bearer <token>" + hint)
    c = verify_token(token)
    meta = c.get("user_metadata") or {}
    p = _ensure_profile(c["sub"], c.get("email"), meta.get("full_name") or meta.get("name"))
    return User(c["sub"], c.get("email"), p["role"], p.get("merchant_id"), p.get("full_name"), p.get("language") or "hi")


def current_user(request: Request, authorization: str | None = Header(None), x_dev_user: str | None = Header(None),
                 access_token: str | None = Query(None), dev_user: str | None = Query(None)) -> User:
    u = resolve_user(authorization, x_dev_user, access_token, dev_user)
    request.state.user = u
    return u


def require_ops(user: User) -> User:
    if user.role != "ops":
        raise ApiError(403, "forbidden", "ops role required")
    return user


def require_insurer(user: User) -> User:
    """Insurer console: insurer accounts (read-only portfolio view); ops can see it too."""
    if user.role not in ("insurer", "ops"):
        raise ApiError(403, "forbidden", "insurer role required")
    return user


def require_merchant(user: User) -> User:
    if user.role not in ("merchant", "ops"):
        raise ApiError(403, "forbidden", "merchant role required")
    return user


def check_owner(user: User, merchant_id: str | None) -> None:
    if user.role == "ops":
        return
    if not merchant_id or str(merchant_id) != str(user.merchant_id):
        raise ApiError(403, "forbidden", "You can only access your own merchant data")


def check_cron(x_cron_secret: str | None = Header(None)) -> None:
    if not settings.cron_secret:
        if settings.dev_auth:
            return
        raise ApiError(503, "upstream_unavailable", "CRON_SECRET is not configured on the server")
    if x_cron_secret != settings.cron_secret:
        raise ApiError(401, "unauthorized", "Bad or missing X-Cron-Secret")
