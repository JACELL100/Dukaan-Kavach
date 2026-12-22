"""Phone-facing routes of the embedded OpenLine gateway, passed through the API's single public port.

Only the four routes the phone itself uses are exposed (pairing, event fallback, control channel, call audio).
The gateway's operator API (/v1/calls, /v1/pairing...) stays on 127.0.0.1 behind its API key.
Included only when CALL_EMBEDDED=true.
"""
from __future__ import annotations

import asyncio
import logging

import httpx
from fastapi import APIRouter, Request, WebSocket
from fastapi.responses import Response

from ..calling.embedded import GATEWAY_PORT

log = logging.getLogger("kavach.calling.proxy")
router = APIRouter()
UPSTREAM = f"http://127.0.0.1:{GATEWAY_PORT}"
DEVICE_HEADERS = ("x-device-id", "x-device-token", "content-type")


async def _forward(request: Request, path: str) -> Response:
    headers = {k: v for k in DEVICE_HEADERS if (v := request.headers.get(k))}
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.request(request.method, f"{UPSTREAM}{path}", content=await request.body(), headers=headers,
                                params=dict(request.query_params))
    except httpx.HTTPError:
        return Response('{"error":{"code":"GATEWAY_STARTING","message":"calling gateway is starting"}}',
                        status_code=503, media_type="application/json")
    return Response(r.content, status_code=r.status_code, media_type=r.headers.get("content-type"))


@router.post("/v1/pair", include_in_schema=False)
async def pair(request: Request):
    return await _forward(request, "/v1/pair")


@router.post("/v1/devices/{device_id}/events", include_in_schema=False)
async def device_events(device_id: str, request: Request):
    return await _forward(request, f"/v1/devices/{device_id}/events")


async def _relay(ws: WebSocket, path: str) -> None:
    from websockets.asyncio.client import connect
    from websockets.exceptions import InvalidStatus

    headers = {k: v for k in ("x-device-id", "x-device-token") if (v := ws.headers.get(k))}
    url = f"ws://127.0.0.1:{GATEWAY_PORT}{path}" + (f"?{ws.url.query}" if ws.url.query else "")
    try:
        up = await connect(url, additional_headers=headers, max_size=None, compression=None,
                           ping_interval=None, open_timeout=10)
    except InvalidStatus as e:
        code = e.response.status_code
        await ws.close(code=4401 if code == 401 else 4404 if code == 404 else 1011)
        return
    except Exception as e:  # noqa: BLE001
        log.warning("gateway %s unreachable: %s", path, e)
        await ws.close(code=1013)  # try again later
        return
    await ws.accept()

    async def phone_to_gateway() -> None:
        while True:
            m = await ws.receive()
            if m["type"] == "websocket.disconnect":
                return
            if m.get("bytes") is not None:
                await up.send(m["bytes"])
            elif m.get("text") is not None:
                await up.send(m["text"])

    async def gateway_to_phone() -> None:
        async for m in up:
            if isinstance(m, bytes):
                await ws.send_bytes(m)
            else:
                await ws.send_text(m)

    tasks = [asyncio.create_task(phone_to_gateway()), asyncio.create_task(gateway_to_phone())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in tasks:
            t.cancel()
        code = up.close_code or 1000
        await up.close()
        try:
            await ws.close(code=code if code in (1000, 1001) or 3000 <= code < 5000 else 1000)
        except Exception:  # noqa: BLE001
            pass


@router.websocket("/v1/device-channel")
async def device_channel(ws: WebSocket):
    await _relay(ws, "/v1/device-channel")


@router.websocket("/v1/device-media")
async def device_media(ws: WebSocket):
    await _relay(ws, "/v1/device-media")
