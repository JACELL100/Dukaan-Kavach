"""Minimal client for the OpenLine gateway REST API (calling/openline/server, default http://127.0.0.1:8787)."""

from __future__ import annotations

import httpx

from ..config import settings

FINAL_STATES = ("ended", "failed", "rejected")
LIVE_STATES = ("queued", "dialing", "ringing", "active", "held")


class GatewayError(Exception):
    """The gateway answered with an error, or couldn't be reached (`unreachable=True`)."""

    def __init__(self, msg: str, status: int | None = None, code: str | None = None, unreachable: bool = False):
        super().__init__(msg)
        self.status, self.code, self.unreachable = status, code, unreachable


class DeviceOffline(GatewayError):
    pass


def audio_state(device: dict) -> str | None:
    """'running' | 'stopped' | 'pairing_required' | 'unsupported' | None (app didn't report it)."""
    return (device.get("health") or {}).get("audio")


def pick_device(devices: list[dict], wanted: str | None = None) -> dict | None:
    """The configured phone if it's connected, else the first connected one (preferring one with call audio)."""
    live = [d for d in devices if d.get("connected")]
    if wanted:
        return next((d for d in live if d.get("id") == wanted), None)
    ready = [d for d in live if audio_state(d) == "running"]
    return (ready or live or [None])[0]


class Gateway:
    def __init__(self, base_url: str | None = None, api_key: str | None = None, timeout: float = 5.0):
        self.base_url = (base_url or settings.openline_url).rstrip("/")
        key = api_key if api_key is not None else settings.openline_api_key
        self._http = httpx.AsyncClient(base_url=self.base_url, timeout=timeout,
                                       headers={"Authorization": f"Bearer {key or ''}"})

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _req(self, method: str, path: str, **kw) -> dict:
        try:
            r = await self._http.request(method, path, **kw)
        except httpx.HTTPError as e:
            raise GatewayError(f"Phone gateway not reachable at {self.base_url} ({type(e).__name__})",
                               unreachable=True) from e
        try:
            body = r.json() if r.content else {}
        except ValueError:
            body = {}
        if r.status_code >= 400:
            err = body.get("error") if isinstance(body, dict) else None
            code = err.get("code") if isinstance(err, dict) else None
            msg = (err.get("message") if isinstance(err, dict) else None) or r.text[:200]
            if code == "DEVICE_OFFLINE":
                raise DeviceOffline(msg or "device is offline", r.status_code, code)
            raise GatewayError(f"gateway {method} {path}: {r.status_code} {msg}", r.status_code, code)
        return body

    async def devices(self) -> list[dict]:
        return (await self._req("GET", "/v1/devices")).get("devices", [])

    async def create_call(self, device_id: str, to: str, mohalla_call_id: str, metadata: dict | None = None) -> dict:
        body = {"deviceId": device_id, "to": to,
                "stream": {"url": settings.call_agent_ws_url, "format": "raw",
                           "parameters": {"mohallaCallId": mohalla_call_id, "kavachCallId": mohalla_call_id}},
                "metadata": {"mohallaCallId": mohalla_call_id, "kavachCallId": mohalla_call_id, **(metadata or {})}}
        return (await self._req("POST", "/v1/calls", json=body))["call"]

    async def get_call(self, gateway_call_id: str) -> dict:
        return (await self._req("GET", f"/v1/calls/{gateway_call_id}"))["call"]

    async def hangup(self, gateway_call_id: str) -> None:
        await self._req("POST", f"/v1/calls/{gateway_call_id}/hangup")
