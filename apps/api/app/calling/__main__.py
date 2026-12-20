"""python -m app.calling [-v] [--no-worker]: call worker + voice agent (run next to the OpenLine gateway)."""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from ..config import settings


async def main(args) -> None:
    from . import agent, store

    problem = await store.tables_ready()
    if problem:
        sys.exit(f"cannot start: {problem}")
    server = await agent.serve()
    logging.getLogger("kavach.calling").info("agent on %s; gateway %s", settings.call_agent_ws_url, settings.openline_url)
    try:
        if args.no_worker:
            await asyncio.Future()
        else:
            from .worker import Worker
            await Worker().run()
    finally:
        server.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-v", action="store_true", help="debug logs")
    ap.add_argument("--no-worker", action="store_true", help="agent only (no dialling)")
    a = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.v else logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    for noisy in ("httpx", "httpcore", "websockets", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    if not settings.groq_api_key:
        print("warning: GROQ_API_KEY not set (speech-to-text and the LLM need it)")
    if not settings.openline_api_key:
        print("warning: OPENLINE_API_KEY not set (the gateway will refuse the worker)")
    asyncio.run(main(a))
