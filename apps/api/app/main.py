"""Dukaan Kavach API. Run: uvicorn app.main:app --reload --port 8000 (from apps/api)."""
from __future__ import annotations

import os

# Keep numeric libs single-threaded: small memory footprint (Render free = 512 MB) and no OpenBLAS buffer blowups.
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import json
import logging
import sys
import time
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from .config import settings
from .db import get_db
from .ratelimit import limiter
from .routers import assistant, calls, insurer, jobs, merchant, ops, proof
from .services import artifacts, chain, llm, runtime, telegram


class JsonFormatter(logging.Formatter):
    def format(self, r: logging.LogRecord) -> str:
        d = {"ts": datetime.now(timezone.utc).isoformat(), "level": r.levelname, "logger": r.name, "msg": r.getMessage()}
        for k in ("path", "method", "status", "ms"):
            if hasattr(r, k):
                d[k] = getattr(r, k)
        return json.dumps(d)


_h = logging.StreamHandler(sys.stdout)
_h.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[_h], force=True)
for noisy in ("httpx", "openai", "httpcore"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
log = logging.getLogger("api")

app = FastAPI(title="Dukaan Kavach API", version="1.0.0",
              description="Parametric income cover for Paytm merchants. See API_CONTRACT.md.")
app.state.limiter = limiter
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list or ["http://localhost:3000"],
                   allow_origin_regex=r"https://.*\.vercel\.app", allow_credentials=True, allow_methods=["*"],
                   allow_headers=["*"])


def err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


@app.exception_handler(HTTPException)
async def http_exc(_: Request, e: HTTPException):
    if isinstance(e.detail, dict) and "code" in e.detail:
        return err(e.status_code, e.detail["code"], e.detail["message"])
    code = {401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed"}.get(e.status_code, "error")
    return err(e.status_code, code, str(e.detail))


@app.exception_handler(RequestValidationError)
async def validation_exc(_: Request, e: RequestValidationError):
    msg = "; ".join(f"{'.'.join(str(x) for x in er['loc'])}: {er['msg']}" for er in e.errors()[:5])
    return err(422, "validation_error", msg)


@app.exception_handler(RateLimitExceeded)
async def rate_exc(_: Request, e: RateLimitExceeded):
    return err(429, "rate_limited", f"Too many requests: {e.detail}")


@app.exception_handler(Exception)
async def unhandled(request: Request, e: Exception):
    log.exception("unhandled error on %s", request.url.path)
    return err(500, "internal", "Internal error. It has been logged.")


@app.middleware("http")
async def access_log(request: Request, call_next):
    t0 = time.time()
    resp = await call_next(request)
    log.info("request", extra={"path": request.url.path, "method": request.method, "status": resp.status_code,
                               "ms": int((time.time() - t0) * 1000)})
    return resp


@app.on_event("startup")
def startup() -> None:
    db = get_db()
    log.info("startup db=%s model=%s llm=%s chain=%s dev_auth=%s", db.kind, artifacts.model_version(),
             llm.configured() or "none (templates)", "on" if settings.chain_enabled else "off (PROGRAM_ID unset)",
             settings.dev_auth)


@app.get("/health")
def health():
    db = get_db()
    return {"status": "ok" if db.ping() else "degraded", "time": datetime.now(timezone.utc).isoformat(),
            "model_version": artifacts.model_version(), "db": db.kind, "trigger_mode": runtime.trigger_mode(),
            "chain": chain.health(), "llm": {"providers": llm.order(), "configured": llm.configured()},
            "stt": {"configured": bool(settings.groq_api_key)}, "telegram": telegram.health(), "dev_auth": settings.dev_auth}


for r in (merchant.router, ops.router, insurer.router, calls.router, proof.router, assistant.router, jobs.router):
    app.include_router(r)

if settings.call_embedded:
    # the calling line (OpenLine gateway + voice agent + call worker) lives in this process on Render
    from .calling import embedded
    from .routers import openline_proxy

    app.include_router(openline_proxy.router)

    @app.on_event("startup")
    async def start_calling_line() -> None:
        await embedded.start()

    @app.on_event("shutdown")
    async def stop_calling_line() -> None:
        await embedded.stop()
