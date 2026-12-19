"""GÖREV-12B güvenlik, yetki, salt-okunur izolasyon ve v3 tek sabit fotoğraf mesajlı menü testleri."""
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
        if method in ("sendMessage", "sendPhoto"):
            self._msg_seq += 1
            res: dict[str, Any] = {"message_id": self._msg_seq}
            if method == "sendPhoto":
                res["photo"] = [{"file_id": f"fid_{self._msg_seq}"}]
            return 200, {"ok": True, "result": res}
        if method in ("editMessageText", "editMessageMedia"):
            if self.fail_not_modified:
                return 400, {"ok": False, "description": "Bad Request: message is not modified"}
            if method == "editMessageMedia":
                return 200, {"ok": True, "result": {"message_id": payload.get("message_id", 101), "photo": [{"file_id": f"fid_edit_{len(self.calls)}"}]}}
            return 200, {"ok": True, "result": True}
        if method == "answerCallbackQuery":
            return 200, {"ok": True, "result": True}
        if method == "getUpdates":
            return 200, {"ok": True, "result": []}
        return 200, {"ok": True, "result": {}}


def _extract_view_text(payload: dict[str, Any]) -> str:
    if "caption" in payload:
        return str(payload["caption"])
    if isinstance(payload.get("media"), dict) and "caption" in payload["media"]:
        return str(payload["media"]["caption"])
    return str(payload.get("text") or "")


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
    assert "sendPhoto" not in methods
    assert "editMessageText" not in methods
    assert "editMessageMedia" not in methods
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
# 3. 3x2 Ana Menü, fotoğraf-tabanlı navigasyon, tıklanabilir Portföy + BIST TRY/USD, Gizli Arşiv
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
        hidden_strategies=("S01A",),
    )
    transport = FakeTelegramTransport()
    bot = ControlCenterBot(cfg, http_post=transport, now_fn=lambda: now, snapshot_fn=lambda: snap)
    ts = int(now.timestamp())

    # 1) /start -> 3x2 = 6 butonlu Özet (sendPhoto + koyu lacivert kart)
    bot.process_updates([_msg_update(100, "/start", msg_ts=ts)])
    method, payload = transport.calls[-1]
    assert method in ("sendPhoto", "sendMessage")
    kb = payload["reply_markup"]["inline_keyboard"]
    assert len(kb) == 3
    assert all(len(row) == 2 for row in kb)
    expected_labels = [[l[0], r[0]] for l, r in MAIN_MENU_ROUTES]
    actual_labels = [[row[0]["text"], row[1]["text"]] for row in kb]
    assert actual_labels == expected_labels
    home_txt = _extract_view_text(payload)
    assert "TSİ" in home_txt
    fallback = bot.renderer.render_screen("m:home").fallback_text
    assert fallback and "otomatik emir kapalı" in fallback.lower()
    if method == "sendPhoto":
        assert "otomatik emir kapalı" not in home_txt.lower()

    # 2) Portföy sayfa 1 (5 tıklanabilir pozisyon butonu, anlık % K/Z görünür)
    bot.process_updates([_cb_update(101, "m:pf:all:1", msg_ts=ts)])
    edit_call = [c for c in transport.calls if c[0] in ("editMessageMedia", "editMessageText")][-1]
    pf_text = _extract_view_text(edit_call[1])
    pf_btns = [b for row in edit_call[1]["reply_markup"]["inline_keyboard"] for b in row]
    pf_btn_texts = [b["text"] for b in pf_btns]
    assert "Sayfa 1/3" in pf_text
    assert any("THYAO" in t and "%" in t for t in pf_btn_texts)
    assert not any("COIN6" in t for t in pf_btn_texts)

    # 2b) THYAO.IS pozisyon detay ekranı: BIST TRY/USD kur bilgisi görünür
    thyao_cb = next(b["callback_data"] for b in pf_btns if "THYAO" in b["text"])
    bot.process_updates([_cb_update(1010, thyao_cb, msg_ts=ts)])
    det_call = [c for c in transport.calls if c[0] in ("editMessageMedia", "editMessageText")][-1]
    det_text = _extract_view_text(det_call[1])
    assert "C10" in det_text and "+150,00 TRY" in det_text
    assert "Veri yok (kur kaynağı bağlı değil)" in det_text

    # 3) Portföy sayfa 2
    bot.process_updates([_cb_update(102, "m:pf:all:2", msg_ts=ts)])
    pf2_call = [c for c in transport.calls if c[0] in ("editMessageMedia", "editMessageText")][-1]
    pf_text_2 = _extract_view_text(pf2_call[1])
    pf2_btn_texts = [b["text"] for row in pf2_call[1]["reply_markup"]["inline_keyboard"] for b in row]
    assert "Sayfa 2/3" in pf_text_2
    assert any("COIN6" in t for t in pf2_btn_texts)

    # 4) ML1 ekranı: model kaynağı boşsa tek durum satırı gösterilir
    bot.process_updates([_cb_update(103, "m:ai", msg_ts=ts)])
    ai_call = [c for c in transport.calls if c[0] in ("editMessageMedia", "editMessageText")][-1]
    ai_text = _extract_view_text(ai_call[1])
    assert "Model verisi yok." in ai_text

    # 5) Stratejiler -> Gizli Arşiv varsayılan gizli, yalnızca açık seçimde listelenir
    bot.process_updates([_cb_update(104, "m:str", msg_ts=ts)])
    str_call = [c for c in transport.calls if c[0] in ("editMessageMedia", "editMessageText")][-1]
    str_text = _extract_view_text(str_call[1])
    str_btns = [b["text"] for row in str_call[1]["reply_markup"]["inline_keyboard"] for b in row]
    assert "S01A" not in str_text
    assert all("S01A" not in t for t in str_btns)
    bot.process_updates([_cb_update(105, "m:str:hidden", msg_ts=ts)])
    hid_call = [c for c in transport.calls if c[0] in ("editMessageMedia", "editMessageText")][-1]
    hid_text = _extract_view_text(hid_call[1])
    hid_btns = [b["text"] for row in hid_call[1]["reply_markup"]["inline_keyboard"] for b in row]
    assert any("S01A" in t for t in hid_btns)
    assert "otomatik terfi yoktur" in hid_text.lower()

    # 6) Bildirim tercihi aç/kapa yalnızca state_dir içine yazar, ro_data temiz kalır
    assert bot.state.get_prefs()["signals"] is True
    bot.process_updates([_cb_update(106, "a:nt:signals", msg_ts=ts)])
    assert bot.state.get_prefs()["signals"] is False
    assert list(cfg.data_dir.iterdir()) == []


def test_production_single_tier_strategy_ui_and_legacy_routes(tmp_path: Path):
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    cfg = _make_cfg(tmp_path)
    contract = json.loads((REPO_TRADER / "config" / "paper_strategies.json").read_text())
    tiers = contract["tiers"]
    main_ids = tuple(tiers["main"]["strategies"])
    assert len(main_ids) == 32
    assert not tiers["shadow"]["strategies"] and not tiers["hidden_archive"]["strategies"]
    snap = ReadOnlySnapshot(generated_at=now, main_strategies=main_ids,
                            shadow_strategies=(), hidden_strategies=(),
                            strategy_notifications_enabled=False)
    transport = FakeTelegramTransport()
    bot = ControlCenterBot(cfg, http_post=transport, now_fn=lambda: now, snapshot_fn=lambda: snap)

    more = bot.renderer.render_screen("m:more")
    more_labels = [b["text"] for row in more.reply_markup["inline_keyboard"] for b in row]
    assert "🧪 Stratejiler" in more_labels
    assert not any("Gölge" in label for label in more_labels)
    strategy = bot.renderer.render_screen("m:str")
    assert "32 strateji" in strategy.text
    assert "Stratejiler" in strategy.text and strategy.media_bytes is None

    found = []
    for page in range(1, 5):
        view = bot.renderer.render_screen(f"m:str:main:{page}")
        found.extend(b["callback_data"].split(":")[3] for row in view.reply_markup["inline_keyboard"]
                     for b in row if b["callback_data"].startswith("m:strd:main:"))
    assert tuple(found) == main_ids

    home = bot.renderer.render_screen("m:home")
    home_labels = [b["text"] for row in home.reply_markup["inline_keyboard"] for b in row]
    assert len(home_labels) == 6

    for route in ("m:shw:1", "m:str:shadow:1", "m:str:hidden:1",
                  "m:strd:shadow:S03A:1:1", "m:strd:hidden:S01A:1:1"):
        view = bot.renderer.render_screen(route)
        assert "paper strateji listesi açıldı" in view.toast.lower()
        assert any(b["callback_data"].startswith("m:strd:main:")
                   for row in view.reply_markup["inline_keyboard"] for b in row)

    ts = int(now.timestamp())
    for uid, route in ((201, "a:chart:str:shadow:S03A:all"), (202, "a:chart:str:hidden:S01A:all")):
        bot.process_updates([_cb_update(uid, route, msg_ts=ts)])
        cb_answers = [c[1] for c in transport.calls if c[0] == "answerCallbackQuery"]
        assert cb_answers
        assert "paper strateji listesi açıldı" in cb_answers[-1]["text"].lower()

    prefs_before = bot.state.get_prefs()
    legacy_pref = bot.renderer.render_screen("a:nt:daily_summary")
    assert "artık desteklenmiyor" in legacy_pref.toast.lower()
    assert bot.state.get_prefs() == prefs_before
    notif = bot.renderer.render_screen("m:notif")
    assert "sistem genelinde kapalı" in notif.text
    assert "Günlük özet" not in notif.text and "Haftalık özet" not in notif.text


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
