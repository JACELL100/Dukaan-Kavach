"""Telegram Bot API notifications (optional, fire-and-forget).

Never raises into request/job flows: if TELEGRAM_BOT_TOKEN or chat IDs are unset,
or Telegram is unreachable, calls log a warning and return a structured status dict.
"""
from __future__ import annotations

import html
import logging
import threading
from typing import Any

import httpx

from ..config import settings

log = logging.getLogger("telegram")
TIMEOUT_S = 8.0


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


def _rs(paise: Any) -> str:
    try:
        return f"₹{int(paise or 0) // 100:,}"
    except (TypeError, ValueError):
        return "₹0"


def _ops_chat() -> str:
    return settings.telegram_ops_chat_id.strip() or settings.telegram_merchant_chat_id.strip()


def _merchant_chat() -> str:
    return settings.telegram_merchant_chat_id.strip() or settings.telegram_ops_chat_id.strip()


def health() -> dict:
    return {
        "enabled": settings.telegram_enabled,
        "ops_chat_configured": bool(settings.telegram_ops_chat_id.strip()),
        "merchant_chat_configured": bool(settings.telegram_merchant_chat_id.strip()),
    }


def send_message(text: str, chat_id: str | None = None, *, parse_mode: str = "HTML",
                 disable_preview: bool = True) -> dict:
    token = settings.telegram_bot_token.strip()
    target = (chat_id or _ops_chat()).strip()
    if not token:
        return {"ok": False, "skipped": True, "reason": "TELEGRAM_BOT_TOKEN unset"}
    if not target:
        return {"ok": False, "skipped": True, "reason": "No Telegram chat_id configured"}
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": target,
        "text": text[:4096],
        "parse_mode": parse_mode,
        "disable_web_page_preview": disable_preview,
    }
    try:
        r = httpx.post(url, json=payload, timeout=TIMEOUT_S)
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            msg_id = (data.get("result") or {}).get("message_id")
            return {"ok": True, "chat_id": target, "message_id": msg_id}
        desc = data.get("description") or r.text[:200]
        log.warning("telegram sendMessage failed (%s): %s", r.status_code, desc)
        return {"ok": False, "status": r.status_code, "error": desc}
    except httpx.HTTPError as e:
        log.warning("telegram unreachable: %s", e)
        return {"ok": False, "error": str(e)[:200]}


def _post_async(text: str, chat_id: str) -> dict:
    """Notifications run in a daemon thread so a slow Telegram API never delays a policy, payout or replay."""
    threading.Thread(target=send_message, args=(text, chat_id), daemon=True).start()
    return {"ok": True, "queued": True, "chat_id": chat_id}


def notify_policy_purchased(policy: dict, merchant: dict | None = None) -> dict:
    chat = _merchant_chat()
    if not settings.telegram_enabled or not chat:
        return {"ok": False, "skipped": True}
    shop = _esc((merchant or {}).get("display_name") or policy.get("merchant_id"))
    ward = _esc((merchant or {}).get("ward_name") or (merchant or {}).get("ward_code") or "—")
    text = (
        "🛡️ <b>Dukaan Kavach — Policy Activated</b>\n"
        f"Shop: <b>{shop}</b> ({ward})\n"
        f"Daily Cover: <b>{_rs(policy.get('daily_cover_paise'))}</b>\n"
        f"Premium: <b>{_rs(policy.get('premium_daily_paise'))}/day</b>\n"
        f"Max Payout Days: <b>{_esc(policy.get('max_days'))}/year</b>\n"
        f"Waiting Until: <code>{_esc(str(policy.get('waiting_until') or '')[:10])}</code>\n"
        f"EMI First Shield: <b>{'ON' if policy.get('emi_first') else 'OFF'}</b>\n"
        f"Policy ID: <code>{_esc(str(policy.get('id') or '')[:8])}</code>"
    )
    return _post_async(text, chat)


def notify_trigger_fired(trigger: dict, ward_name: str, n_payouts: int = 0, replay: bool = False) -> dict:
    chat = _ops_chat()
    if not settings.telegram_enabled or not chat:
        return {"ok": False, "skipped": True}
    alr = trigger.get("area_loss_ratio")
    alr_txt = f"{float(alr) * 100:.1f}%" if alr is not None else "n/a"
    tag = " [REPLAY]" if replay else ""
    text = (
        f"🚨 <b>Trigger Fired{tag} — {_esc(ward_name)}</b>\n"
        f"Peril: <b>{_esc(trigger.get('peril'))}</b> | Mode: <code>{_esc(trigger.get('mode'))}</code>\n"
        f"Date: <code>{_esc(str(trigger.get('date') or '')[:10])}</code>\n"
        f"Index ({_esc(trigger.get('index_name'))}): <b>{_esc(trigger.get('index_value'))}</b> "
        f"(threshold {_esc(trigger.get('threshold'))})\n"
        f"Area Loss Ratio: <b>{alr_txt}</b> ({_esc(trigger.get('n_merchants'))} shops)\n"
        f"Payouts Created: <b>{n_payouts}</b>\n"
        f"Trigger ID: <code>{_esc(str(trigger.get('id') or '')[:8])}</code>"
    )
    return _post_async(text, chat)


def notify_payout(payout: dict, merchant_name: str | None = None, trigger: dict | None = None) -> dict:
    chat = _merchant_chat()
    if not settings.telegram_enabled or not chat:
        return {"ok": False, "skipped": True}
    shop = _esc(merchant_name or payout.get("merchant_id"))
    peril = _esc((trigger or {}).get("peril") or "disruption")
    d = _esc(str((trigger or {}).get("date") or payout.get("created_at") or "")[:10])
    emi_line = (
        f"EMI Covered: <b>{_rs(payout.get('emi_covered_paise'))}</b>\n"
        if int(payout.get("emi_covered_paise") or 0) > 0
        else ""
    )
    text = (
        "💸 <b>Dukaan Kavach — Payout Sent</b>\n"
        f"Shop: <b>{shop}</b>\n"
        f"Event: <b>{peril}</b> ({d})\n"
        f"Total Payout: <b>{_rs(payout.get('amount_paise'))}</b>\n"
        f"{emi_line}"
        f"Net to Merchant: <b>{_rs(payout.get('net_to_merchant_paise'))}</b>\n"
        f"Payout ID: <code>{_esc(str(payout.get('id') or '')[:8])}</code>"
    )
    return _post_async(text, chat)


def notify_event_alert(event: dict) -> dict:
    chat = _ops_chat()
    if not settings.telegram_enabled or not chat:
        return {"ok": False, "skipped": True}
    status = event.get("status")
    header = "⚠️ <b>Event Needs Review</b>" if status == "detected" else "📢 <b>Disruption Event Confirmed</b>"
    details = event.get("details") or {}
    title = _esc(details.get("title") or event.get("explanation_en") or "")
    text = (
        f"{header}\n"
        f"Ward: <b>{_esc(event.get('ward_code'))}</b> | Peril: <b>{_esc(event.get('peril'))}</b>\n"
        f"Confidence: <b>{_esc(event.get('confidence'))}</b> | Source: <code>{_esc(event.get('source'))}</code>\n"
        f"{title}"
    )
    return _post_async(text, chat)


def send_early_warning(ward: str, peril: str, level: str, prob: float, lift: float, for_date: str, tag: str,
                       en: str, hi: str) -> dict:
    """Evening heads-up to merchants (and ops), from the Hugging Face nowcast models."""
    chat = _merchant_chat()
    if not settings.telegram_enabled or not chat:
        return {"ok": False, "skipped": True}
    icon = "🌧️" if peril == "rain" else "🌡️"
    text = (
        f"{icon} <b>AI Early Warning{_esc(tag)} — {_esc(ward)}</b>\n"
        f"For <code>{_esc(for_date)}</code> · level <b>{_esc(level.upper())}</b> · "
        f"chance <b>{prob * 100:.1f}%</b> (~{lift:.0f}x normal)\n\n"
        f"{_esc(en)}\n\n<i>{_esc(hi)}</i>"
    )
    return _post_async(text, chat)


def notify_test(chat_id: str | None = None, message: str | None = None) -> dict:
    body = _esc(message) if message else "Telegram notifications are connected and working for Dukaan Kavach."
    text = f"✅ <b>Dukaan Kavach — Test Alert</b>\n{body}"
    return send_message(text, chat_id)
