"""GÖREV-12B güvenlik, yetki, salt-okunur izolasyon ve 12 butonlu menü testleri (tamamen mock)."""
from __future__ import annotations

import ast
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from trader_telegram.bot import ControlCenterBot
from trader_telegram.config import ConfigError, ControlCenterConfig
from trader_telegram.menus import MAIN_MENU_ROUTES, ReadOnlySnapshot

UTC = timezone.utc
FAKE_TOKEN = "123456:ABC-DEF_fake_test_token_999"
OWNER_CHAT_ID = 900111222
OWNER_USER_ID = 900111222
REPO_TRADER = Path(__file__).resolve().parents[1]


class FakeTelegramTransport:
    """Gerçek ağ çağrısı yapmadan Telegram Bot API çağrılarını kaydeder."""

    def __init__(self, fail_not_modified: bool = False) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.fail_not_modified = fail_not_modified
        self._msg_seq = 100

    def __call__(self, url: str, json: Any = None, timeout: Any = None, files: Any = None):
        method = url.rsplit("/", 1)[-1]
        payload = dict(json or {})
        self.calls.append((method, payload))
        if method == "sendMessage":
            self._msg_seq += 1
            return 200, {"ok": True, "result": {"message_id": self._msg_seq}}
        if method == "editMessageText":
            if self.fail_not_modified:
                return 400, {"ok": False, "description": "Bad Request: message is not modified"}
            return 200, {"ok": True, "result": True}
        if method == "answerCallbackQuery":
            return 200, {"ok": True, "result": True}
        if method == "getUpdates":
            return 200, {"ok": True, "result": []}
        return 200, {"ok": True, "result": {}}


def _make_cfg(tmp_path: Path) -> ControlCenterConfig:
    data_dir = tmp_path / "ro_data"
    state_dir = tmp_path / "bot_state"
    data_dir.mkdir(parents=True, exist_ok=True)
    return ControlCenterConfig(
        token=FAKE_TOKEN,
        chat_id=OWNER_CHAT_ID,
        user_id=OWNER_USER_ID,
        data_dir=data_dir,
        state_dir=state_dir,
        strategies_path=REPO_TRADER / "config" / "paper_strategies.json",
        universe_path=REPO_TRADER / "config" / "universe.production.json",
    )


def _msg_update(
    uid: int,
    text: str,
    *,
    chat_id: int = OWNER_CHAT_ID,
    user_id: int = OWNER_USER_ID,
    chat_type: str = "private",
    is_bot: bool = False,
    msg_ts: int,
) -> dict[str, Any]:
    return {
        "update_id": uid,
        "message": {
            "message_id": uid,
            "date": msg_ts,
            "text": text,
            "chat": {"id": chat_id, "type": chat_type},
            "from": {"id": user_id, "is_bot": is_bot},
        },
    }


def _cb_update(
    uid: int,
    data: str,
    *,
    chat_id: int = OWNER_CHAT_ID,
    user_id: int = OWNER_USER_ID,
    chat_type: str = "private",
    is_bot: bool = False,
    msg_ts: int,
    message_id: int = 101,
) -> dict[str, Any]:
    return {
        "update_id": uid,
        "callback_query": {
            "id": f"cb-{uid}",
            "data": data,
            "from": {"id": user_id, "is_bot": is_bot},
            "message": {
                "message_id": message_id,
                "date": msg_ts,
                "chat": {"id": chat_id, "type": chat_type},
            },
        },
    }


# ---------------------------------------------------------------------------
# 1. Fail-closed yapılandırma ve dizin izolasyonu
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "env",
    [
        {},
        {"TELEGRAM_BOT_TOKEN": FAKE_TOKEN, "TELEGRAM_CHAT_ID": "123"},  # USER_ID eksik
        {"TELEGRAM_BOT_TOKEN": FAKE_TOKEN, "TELEGRAM_USER_ID": "123"},  # CHAT_ID eksik
        {"TELEGRAM_CHAT_ID": "123", "TELEGRAM_USER_ID": "123"},  # TOKEN eksik
        {"TELEGRAM_BOT_TOKEN": FAKE_TOKEN, "TELEGRAM_CHAT_ID": "-100123", "TELEGRAM_USER_ID": "123"},  # grup chat_id
        {"TELEGRAM_BOT_TOKEN": FAKE_TOKEN, "TELEGRAM_CHAT_ID": "abc", "TELEGRAM_USER_ID": "123"},
    ],
)
def test_config_from_env_fail_closed(env: dict[str, str]):
    assert ControlCenterConfig.from_env(env, repo_trader_dir=REPO_TRADER) is None


def test_config_rejects_shared_state_and_data_dir(tmp_path: Path):
    shared = tmp_path / "same"
    shared.mkdir()
    with pytest.raises(ConfigError):
        ControlCenterConfig(
            token=FAKE_TOKEN,
            chat_id=OWNER_CHAT_ID,
            user_id=OWNER_USER_ID,
            data_dir=shared,
            state_dir=shared / "sub",
            strategies_path=REPO_TRADER / "config" / "paper_strategies.json",
            universe_path=REPO_TRADER / "config" / "universe.production.json",
        )


# ---------------------------------------------------------------------------
# 2. Yetki, grup/kanal, bot gönderici ve eski buton reddi
# ---------------------------------------------------------------------------
def test_unauthorized_group_channel_and_other_user_rejected(tmp_path: Path):
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    transport = FakeTelegramTransport()
    bot = ControlCenterBot(_make_cfg(tmp_path), http_post=transport, now_fn=lambda: now)
    ts = int(now.timestamp())

    updates = [
        _msg_update(1, "/start", chat_type="group", msg_ts=ts),
        _msg_update(2, "/start", chat_type="supergroup", msg_ts=ts),
        _msg_update(3, "/start", chat_type="channel", msg_ts=ts),
        _msg_update(4, "/start", chat_id=999999, msg_ts=ts),
        _msg_update(5, "/start", user_id=888888, msg_ts=ts),
        _msg_update(6, "/start", is_bot=True, msg_ts=ts),
        _cb_update(7, "m:home", chat_type="group", msg_ts=ts),
        _cb_update(8, "m:home", user_id=777777, msg_ts=ts),
        {"update_id": 9, "channel_post": {"chat": {"id": -1001, "type": "channel"}, "text": "/start"}},
    ]
    bot.process_updates(updates)

    assert transport.calls == []
    assert bot.state.get_offset() == 10


def test_stale_command_and_stale_button_rejected(tmp_path: Path):
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    transport = FakeTelegramTransport()
    bot = ControlCenterBot(_make_cfg(tmp_path), http_post=transport, now_fn=lambda: now)

    old_cmd_ts = int((now - timedelta(seconds=300)).timestamp())
    old_btn_ts = int((now - timedelta(hours=30)).timestamp())

    bot.process_updates(
        [
            _msg_update(10, "/start", msg_ts=old_cmd_ts),
            _cb_update(11, "m:sig:all:1", msg_ts=old_btn_ts),
        ]
    )

    methods = [m for m, _ in transport.calls]
    assert "sendMessage" not in methods
    assert "editMessageText" not in methods
    assert methods == ["answerCallbackQuery"]
    assert "süresi doldu" in transport.calls[0][1]["text"].lower()


def test_trading_or_mutation_commands_blocked(tmp_path: Path):
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    transport = FakeTelegramTransport()
    bot = ControlCenterBot(_make_cfg(tmp_path), http_post=transport, now_fn=lambda: now)
    ts = int(now.timestamp())

    for idx, cmd in enumerate(["/buy BTC", "/hepsini_kapat", "/durdur", "/risk 2"], start=20):
        bot.process_updates([_msg_update(idx, cmd, msg_ts=ts)])

    assert len(transport.calls) == 4
    for method, payload in transport.calls:
        assert method == "sendMessage"
        assert "salt-okunur" in payload["text"].lower()


# ---------------------------------------------------------------------------
# 3. 12 butonlu Ana Menü, ekran geçişleri, sayfalama, BIST TRY/USD, Gizli Arşiv
# ---------------------------------------------------------------------------
def test_main_menu_layout_and_navigation(tmp_path: Path):
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    cfg = _make_cfg(tmp_path)
    # 7 açık pozisyon (sayfa başına 5 -> 2 sayfa) + BIST TRY/USD
    positions = tuple(
        {
            "pair": f"COIN{i}USDT" if i != 2 else "THYAO.IS",
            "market": "bist" if i == 2 else "crypto",
            "quote_currency": "TRY" if i == 2 else "USDT",
            "side": "long",
            "strategy_id": "C10",
            "entry_price": 100.0 + i,
            "mark": 105.0 + i,
            "stop": 95.0 + i,
            "unrealized_pnl_try": 150.0 if i == 2 else None,
            "unrealized_pnl_usd": None,
        }
        for i in range(1, 8)
    )
    snap = ReadOnlySnapshot(
        generated_at=now,
        last_scan_at=now - timedelta(minutes=5),
        open_positions=positions,
    )
    transport = FakeTelegramTransport()
    bot = ControlCenterBot(cfg, http_post=transport, now_fn=lambda: now, snapshot_fn=lambda: snap)
    ts = int(now.timestamp())

    # 1) /start -> 6x2 = 12 butonlu Ana Menü
    bot.process_updates([_msg_update(100, "/start", msg_ts=ts)])
    method, payload = transport.calls[-1]
    assert method == "sendMessage"
    kb = payload["reply_markup"]["inline_keyboard"]
    assert len(kb) == 6
    assert all(len(row) == 2 for row in kb)
    expected_labels = [[l[0], r[0]] for l, r in MAIN_MENU_ROUTES]
    actual_labels = [[row[0]["text"], row[1]["text"]] for row in kb]
    assert actual_labels == expected_labels
    assert "TSİ" in payload["text"]
    assert "Otomatik Emir Kapalı" in payload["text"]

    # 2) Portföy sayfa 1 (5 satır + BIST TRY/USD) -> editMessageText
    bot.process_updates([_cb_update(101, "m:pf:all:1", msg_ts=ts)])
    edit_call = [c for c in transport.calls if c[0] == "editMessageText"][-1]
    pf_text = edit_call[1]["text"]
    assert "Sayfa 1/2" in pf_text
    assert "THYAO.IS" in pf_text
    assert "Veri yok (kur kaynağı bağlı değil)" in pf_text
    assert "COIN6USDT" not in pf_text  # 6. işlem 2. sayfada

    # 3) Portföy sayfa 2
    bot.process_updates([_cb_update(102, "m:pf:all:2", msg_ts=ts)])
    pf_text_2 = [c for c in transport.calls if c[0] == "editMessageText"][-1][1]["text"]
    assert "Sayfa 2/2" in pf_text_2
    assert "COIN6USDT" in pf_text_2

    # 4) ML1 ekranı: skorun kazanma olasılığı olmadığı açıkça belirtilir
    bot.process_updates([_cb_update(103, "m:ai", msg_ts=ts)])
    ai_text = [c for c in transport.calls if c[0] == "editMessageText"][-1][1]["text"]
    assert "kazanma olasılığı" in ai_text.lower()

    # 5) Stratejiler -> Gizli Arşiv varsayılan gizli, yalnızca açık seçimde listelenir
    bot.process_updates([_cb_update(104, "m:str", msg_ts=ts)])
    str_text = [c for c in transport.calls if c[0] == "editMessageText"][-1][1]["text"]
    assert "S01A" not in str_text
    bot.process_updates([_cb_update(105, "m:str:hidden", msg_ts=ts)])
    hid_text = [c for c in transport.calls if c[0] == "editMessageText"][-1][1]["text"]
    assert "S01A" in hid_text
    assert "otomatik terfi yoktur" in hid_text.lower()

    # 6) Bildirim tercihi aç/kapa yalnızca state_dir içine yazar, ro_data temiz kalır
    assert bot.state.get_prefs()["signals"] is True
    bot.process_updates([_cb_update(106, "a:nt:signals", msg_ts=ts)])
    assert bot.state.get_prefs()["signals"] is False
    assert list(cfg.data_dir.iterdir()) == []


def test_token_never_leaks_to_audit_and_no_engine_import(tmp_path: Path):
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    cfg = _make_cfg(tmp_path)
    transport = FakeTelegramTransport()
    bot = ControlCenterBot(cfg, http_post=transport, now_fn=lambda: now)
    bot.state.append_audit("test_mask", info=f"sızıntı testi {FAKE_TOKEN} bot999:SECRET_XYZ")

    audit_raw = (cfg.state_dir / "audit.jsonl").read_text(encoding="utf-8")
    assert FAKE_TOKEN not in audit_raw
    assert "SECRET_XYZ" not in audit_raw

    # Statik izolasyon: trader_telegram hiçbir dosyasında trader_engine import etmez
    pkg_dir = REPO_TRADER / "src" / "trader_telegram"
    for py_file in pkg_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("trader_engine"), f"{py_file.name} imports {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("trader_engine"), f"{py_file.name} imports {node.module}"
