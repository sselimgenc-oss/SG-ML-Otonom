"""SG-ML-Otonom Telegram Kontrol Merkezi (salt-okunur arayüz, long polling).

Güvenlik ilkeleri:
- Motor (trader_engine) bu pakete asla import edilmez.
- Orijinal motor veritabanlarına ve ayarlarına yazma yapılmaz.
- Canlı/testnet emir, risk veya strateji değiştirme işlevi yoktur.
- Yalnızca doğrulanmış sayısal kullanıcı ve özel sohbet kimliği erişebilir.
"""
from __future__ import annotations

from .auth import AuthResult, authorize_callback, authorize_message
from .bot import ControlCenterBot
from .config import ConfigError, ControlCenterConfig
from .menus import MAIN_MENU_ROUTES, MenuRenderer, ReadOnlySnapshot, build_default_snapshot
from .reader import load_readonly_snapshot
from .state import BotStateStore

__all__ = [
    "AuthResult",
    "BotStateStore",
    "ConfigError",
    "ControlCenterBot",
    "ControlCenterConfig",
    "MAIN_MENU_ROUTES",
    "MenuRenderer",
    "ReadOnlySnapshot",
    "authorize_callback",
    "authorize_message",
    "build_default_snapshot",
    "load_readonly_snapshot",
]
