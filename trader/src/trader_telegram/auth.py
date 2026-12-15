"""Telegram komut ve buton yetkilendirme kapısı (fail-closed)."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .config import ControlCenterConfig


@dataclass(frozen=True)
class AuthResult:
    ok: bool
    reason: str


def _is_exact_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_identity(cfg: ControlCenterConfig, chat: Mapping[str, Any], frm: Mapping[str, Any]) -> AuthResult:
    chat_type = chat.get("type")
    if chat_type != "private":
        return AuthResult(False, f"non_private_chat:{chat_type}")
    chat_id = chat.get("id")
    if not _is_exact_int(chat_id) or chat_id != cfg.chat_id:
        return AuthResult(False, "unauthorized_chat_id")
    user_id = frm.get("id")
    if not _is_exact_int(user_id) or user_id != cfg.user_id:
        return AuthResult(False, "unauthorized_user_id")
    if frm.get("is_bot") is True:
        return AuthResult(False, "bot_sender_rejected")
    return AuthResult(True, "ok")


def authorize_message(
    cfg: ControlCenterConfig,
    message: Mapping[str, Any] | None,
    *,
    now_ts: float,
    daemon_start_ts: float,
) -> AuthResult:
    """Gelen metin komutunun kimlik, sohbet türü ve tazelik doğrulaması."""
    if not isinstance(message, Mapping):
        return AuthResult(False, "invalid_message")
    chat = message.get("chat")
    frm = message.get("from")
    if not isinstance(chat, Mapping) or not isinstance(frm, Mapping):
        return AuthResult(False, "missing_chat_or_user")
    ident = _check_identity(cfg, chat, frm)
    if not ident.ok:
        return ident

    raw_date = message.get("date")
    if not isinstance(raw_date, (int, float)) or isinstance(raw_date, bool):
        return AuthResult(False, "missing_date")
    msg_ts = float(raw_date)
    if msg_ts < daemon_start_ts:
        return AuthResult(False, "before_start")
    if (now_ts - msg_ts) > cfg.max_command_age_s:
        return AuthResult(False, "stale_command")
    return AuthResult(True, "ok")


def authorize_callback(
    cfg: ControlCenterConfig,
    callback_query: Mapping[str, Any] | None,
    *,
    now_ts: float,
    min_message_ts: float | None = None,
) -> AuthResult:
    """Gelen inline buton tıklamasının kimlik, sohbet türü ve eski buton doğrulaması."""
    if not isinstance(callback_query, Mapping):
        return AuthResult(False, "invalid_callback")
    frm = callback_query.get("from")
    msg = callback_query.get("message")
    if not isinstance(frm, Mapping) or not isinstance(msg, Mapping):
        return AuthResult(False, "missing_callback_context")
    chat = msg.get("chat")
    if not isinstance(chat, Mapping):
        return AuthResult(False, "missing_callback_chat")

    ident = _check_identity(cfg, chat, frm)
    if not ident.ok:
        return ident

    raw_date = msg.get("date")
    if not isinstance(raw_date, (int, float)) or isinstance(raw_date, bool):
        return AuthResult(False, "missing_callback_date")
    msg_ts = float(raw_date)
    if (now_ts - msg_ts) > cfg.max_callback_age_s:
        return AuthResult(False, "stale_button")
    if min_message_ts is not None and msg_ts < min_message_ts:
        return AuthResult(False, "expired_session_button")

    data = callback_query.get("data")
    if not isinstance(data, str) or not data.strip() or len(data) > 64:
        return AuthResult(False, "invalid_callback_data")
    return AuthResult(True, "ok")
