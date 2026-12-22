"""Run the whole calling line inside the API process (Render): OpenLine gateway (Node, internal port),
voice agent and call worker, with the phone pairing backed up to Postgres so redeploys keep it.

Enabled with CALL_EMBEDDED=true. The phone reaches the gateway through app.routers.openline_proxy, because
Render exposes a single port. Locally (CALL_EMBEDDED unset) nothing here runs; use `python -m app.calling`
next to a local gateway instead.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import os
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import httpx

from ..config import settings
from ..db import get_db

log = logging.getLogger("kavach.calling.embedded")

API_DIR = Path(__file__).resolve().parents[2]  # apps/api
GATEWAY_PORT = 8787
DATA_DIR = Path(os.environ.get("OPENLINE_DATA_DIR") or (Path(tempfile.gettempdir()) / "openline-data"))
DB_FILE = DATA_DIR / "gateway.db"
# tables worth keeping across restarts: the paired phone, gateway settings and console users. Call history
# (calls, events, transcripts...) lives in our own `calls` tables, so it is dropped from the backup.
KEEP_TABLES = ("settings", "devices", "api_keys", "users")
TRANSIENT_TABLES = ("calls", "call_events", "transcripts", "messages", "webhook_deliveries", "sessions")

_tasks: list[asyncio.Task] = []
state: dict = {"gateway": "stopped", "restarts": 0, "last_backup": None, "error": None}


def server_dir() -> Path:
    return Path(settings.openline_dir) if settings.openline_dir else API_DIR / ".openline" / "server"


def node_bin() -> str | None:
    if settings.openline_node:
        return settings.openline_node
    local = API_DIR / ".node" / "bin" / "node"
    return str(local) if local.exists() else shutil.which("node")


# ------------------------------------------------------------------ pairing backup
def _fingerprint(path: Path) -> str | None:
    """Hash of the rows that matter (a paired/unpaired phone or a settings change alters it)."""
    if not path.exists():
        return None
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    try:
        h = hashlib.sha256()
        for t in KEEP_TABLES:
            try:
                cols = "id, token_hash" if t == "devices" else "*"
                for row in con.execute(f"select {cols} from {t} order by 1"):
                    h.update(repr(row).encode())
            except sqlite3.Error:
                pass
        return h.hexdigest()
    finally:
        con.close()


def _snapshot(path: Path) -> bytes:
    """A small, consistent copy of the gateway DB: pairing kept, call history dropped."""
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "snap.db"
        src = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
        dst = sqlite3.connect(out)
        try:
            src.backup(dst)
            for t in TRANSIENT_TABLES:
                try:
                    dst.execute(f"delete from {t}")
                except sqlite3.Error:
                    pass
            dst.commit()
            dst.execute("vacuum")
        finally:
            src.close()
            dst.close()
        return out.read_bytes()


def backup_now(force: bool = False) -> bool:
    fp = _fingerprint(DB_FILE)
    if fp is None or (fp == state.get("fingerprint") and not force):
        return False
    blob = base64.b64encode(_snapshot(DB_FILE)).decode()
    now = datetime.now(timezone.utc).isoformat()
    get_db().insert("gateway_state", {"id": 1, "db": blob, "fingerprint": fp, "updated_at": now},
                    on_conflict="id", update=["db", "fingerprint", "updated_at"])
    state.update(fingerprint=fp, last_backup=now)
    log.info("gateway pairing backed up (%d KB)", len(blob) * 3 // 4 // 1024)
    return True


def restore() -> bool:
    row = get_db().one("select db, fingerprint, updated_at from gateway_state where id = 1")
    if not row or not row.get("db"):
        log.info("no saved gateway pairing yet: the phone must be paired once from the Calls page")
        return False
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for f in (DB_FILE, DB_FILE.with_name("gateway.db-wal"), DB_FILE.with_name("gateway.db-shm")):
        f.unlink(missing_ok=True)
    DB_FILE.write_bytes(base64.b64decode(row["db"]))
    state["fingerprint"] = row.get("fingerprint")
    log.info("gateway pairing restored (saved %s)", row.get("updated_at"))
    return True


async def _backup_loop() -> None:
    while True:
        await asyncio.sleep(20)
        try:
            await asyncio.to_thread(backup_now)
        except Exception as e:  # noqa: BLE001
            log.warning("gateway backup failed: %s", e)


# ------------------------------------------------------------------ gateway process
def _gateway_env() -> dict:
    env = dict(os.environ)
    env.update(PORT=str(GATEWAY_PORT), HOST="127.0.0.1", DATA_DIR=str(DATA_DIR),
               PUBLIC_URL=settings.openline_public_url or settings.openline_url,
               HTTP_GATEWAY_API_KEY=settings.openline_api_key, AGENT_OWNER_NAME="Dukaan Kavach")
    env.pop("GEMINI_API_KEY", None)  # the gateway's own assistant stays off; our agent does the talking
    return env


async def _pipe(stream: asyncio.StreamReader) -> None:
    glog = logging.getLogger("kavach.calling.gateway.node")
    while line := await stream.readline():
        glog.info(line.decode(errors="replace").rstrip()[:300])


async def _supervise_gateway() -> None:
    node, sdir = node_bin(), server_dir()
    if not node or not (sdir / "dist" / "index.js").exists():
        state.update(gateway="missing", error=f"node={node} dist={(sdir / 'dist' / 'index.js').exists()}")
        log.error("cannot start the OpenLine gateway: %s", state["error"])
        return
    while True:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        proc = await asyncio.create_subprocess_exec(
            node, "--disable-warning=ExperimentalWarning", "dist/index.js", cwd=str(sdir), env=_gateway_env(),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        state.update(gateway="running", pid=proc.pid)
        log.info("OpenLine gateway started (pid %s, public %s)", proc.pid, settings.openline_public_url)
        try:
            await asyncio.gather(_pipe(proc.stdout), proc.wait())
        except asyncio.CancelledError:
            proc.terminate()
            raise
        state.update(gateway="restarting", restarts=state["restarts"] + 1)
        log.warning("OpenLine gateway exited with %s; restarting in 3 s", proc.returncode)
        await asyncio.sleep(3)


async def _wait_gateway(timeout: float = 60) -> bool:
    async with httpx.AsyncClient(timeout=2) as c:
        for _ in range(int(timeout * 2)):
            try:
                if (await c.get(f"http://127.0.0.1:{GATEWAY_PORT}/health")).status_code == 200:
                    return True
            except httpx.HTTPError:
                pass
            await asyncio.sleep(0.5)
    return False


async def _run_worker() -> None:
    from . import agent, store
    from .worker import Worker

    if not await _wait_gateway():
        log.error("OpenLine gateway did not come up; calls will wait in the queue")
    problem = await store.tables_ready()
    if problem:
        state["error"] = problem
        log.error("call worker not started: %s", problem)
        return
    server = await agent.serve()
    try:
        await Worker().run()
    finally:
        server.close()


async def start() -> None:
    """Called from the API's startup hook when CALL_EMBEDDED=true."""
    for name in ("kavach.calling", "kavach.calling.gateway.node"):
        logging.getLogger(name).setLevel(logging.INFO)
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    try:
        await asyncio.to_thread(restore)
    except Exception as e:  # noqa: BLE001
        log.warning("could not restore gateway pairing: %s", e)
    for coro in (_supervise_gateway(), _run_worker(), _backup_loop()):
        _tasks.append(asyncio.create_task(coro))


async def stop() -> None:
    try:
        await asyncio.to_thread(backup_now)
    except Exception:  # noqa: BLE001
        pass
    for t in _tasks:
        t.cancel()
