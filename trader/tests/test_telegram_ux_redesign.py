"""Telegram Kontrol Merkezi yeni HTML UX tasarımı, görsel kartlar ve 2 UI hata düzeltmesi testleri."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from trader_telegram.bot import ControlCenterBot
from trader_telegram.charts import (
    _render_cumulative_r_stdlib,
    render_cumulative_r_png,
    render_markets_card_png,
    render_ml1_card_png,
    render_strategy_card_png,
)
from trader_telegram.config import ControlCenterConfig
from trader_telegram.menus import ReadOnlySnapshot

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[1]


class FakePhotoTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any], Any]] = []
        self._seq = 100

    def __call__(self, url: str, json: Any = None, timeout: Any = None, files: Any = None):
        method = url.rsplit("/", 1)[-1]
        self.calls.append((method, dict(json or {}), files))
        if method in ("sendMessage", "sendPhoto", "sendDocument"):
            self._seq += 1
            return 200, {"ok": True, "result": {"message_id": self._seq}}
        return 200, {"ok": True, "result": True}


def _cfg(tmp_path: Path) -> ControlCenterConfig:
    data_dir = tmp_path / "ro_data"
    state_dir = tmp_path / "bot_state"
    data_dir.mkdir(parents=True, exist_ok=True)
    return ControlCenterConfig(
        token="123456:FAKE_UX_TOKEN",
        chat_id=900111222,
        user_id=900111222,
        data_dir=data_dir,
        state_dir=state_dir,
        strategies_path=REPO_TRADER / "config" / "paper_strategies.json",
        universe_path=REPO_TRADER / "config" / "universe.production.json",
    )


def _sample_snapshot(now: datetime) -> ReadOnlySnapshot:
    return ReadOnlySnapshot(
        generated_at=now,
        last_scan_at=now - timedelta(minutes=4),
        next_scan_note="Aktif — Kripto 4H (03/07/11/15/19/23 TSİ) · ABD/BIST/Emtia 1D (00:30 TSİ)",
        active_instruments=97,
        target_instruments=98,
        market_connected={"crypto": True, "us": True, "bist": True, "commodity": True},
        market_notes={
            "crypto": "28/29 güncel · Son 4H: 16.12 11:00 TSİ",
            "us": "30/30 güncel · Son 1D: 16.12 00:30 TSİ",
            "bist": "30/30 güncel · Son 1D: 16.12 00:30 TSİ",
            "commodity": "9/9 güncel · Son 1D: 16.12 00:30 TSİ",
        },
        open_positions=(
            {
                "pair": "AEFES/TRY",
                "market": "bist",
                "quote_currency": "TRY",
                "side": "long",
                "strategy_id": "C10",
                "entry_price": 18.953791,
                "mark": 18.610001,
                "stop": 17.215843,
                "unrealized_pnl_try": -3.96,
                "unrealized_pnl_usd": -0.08,
            },
        ),
        closed_trades=(
            {"pair": "AKBNK/TRY", "strategy_id": "C10", "r_multiple": -1.02, "exit_reason": "stop"},
            {"pair": "XMR/USDT", "strategy_id": "C16", "r_multiple": 0.82, "exit_reason": "regime_flip"},
            {"pair": "ETH/USDT", "strategy_id": "C20", "r_multiple": 1.45, "exit_reason": "target"},
        ),
        performance_by_period={
            "all": {"n": 3, "win_rate": 66.7, "total_r": 1.25, "avg_r": 0.42, "profit_factor": 2.23, "max_dd_r": -1.02},
        },
        ml1_summary={
            "status": "Aktif (Puanlama / Süzme)",
            "train_samples": "47.401",
            "calibration": "Geçmedi (n=78, sapma=%18.2)",
            "buckets": [
                "0,60+: Veri yok (n=0)",
                "0,50–0,60: Veri yok (n=0)",
                "< 0,50: %16.7 (13/78) · ort. -0.56 R",
            ],
        },
        strategy_details={
            "C10": {
                "open": 1,
                "closed": 2,
                "win_rate": 50.0,
                "net_r": 0.55,
                "avg_r": 0.28,
                "open_trades": [],
                "closed_trades": [
                    {"symbol": "ETHUSDT", "direction": "long", "timeframe": "4h", "net_r": 1.55, "exit_reason": "target"},
                    {"symbol": "BTCUSDT", "direction": "long", "timeframe": "4h", "net_r": -1.00, "exit_reason": "stop"},
                ],
            }
        },
    )


def test_html_screens_rounded_prices_untruncated_buttons_and_system_schedule(tmp_path: Path):
    now = datetime(2026, 12, 16, 11, 7, tzinfo=UTC)
    snap = _sample_snapshot(now)
    tr = FakePhotoTransport()
    bot = ControlCenterBot(_cfg(tmp_path), http_post=tr, now_fn=lambda: now, snapshot_fn=lambda: snap)
    ts = int(now.timestamp())

    # 1) Portföy: yuvarlatılmış fiyat (ham 18.610001 görünmemeli) ve HTML parse_mode
    bot.process_updates(
        [
            {
                "update_id": 1,
                "callback_query": {
                    "id": "cb-pf",
                    "data": "m:pf:all:1",
                    "from": {"id": 900111222, "is_bot": False},
                    "message": {"message_id": 10, "date": ts, "chat": {"id": 900111222, "type": "private"}},
                },
            }
        ]
    )
    pf_call = [c for c in tr.calls if c[0] == "editMessageText"][-1][1]
    assert pf_call["parse_mode"] == "HTML"
    assert "<pre>" in pf_call["text"]
    assert "18.610001" not in pf_call["text"]
    assert "18.61" in pf_call["text"]

    # 2) ML1: '< 0,50' HTML içinde '&lt; 0,50' olarak güvenli kaçırılmalı
    bot.process_updates(
        [
            {
                "update_id": 2,
                "callback_query": {
                    "id": "cb-ai",
                    "data": "m:ai",
                    "from": {"id": 900111222, "is_bot": False},
                    "message": {"message_id": 10, "date": ts, "chat": {"id": 900111222, "type": "private"}},
                },
            }
        ]
    )
    ai_call = [c for c in tr.calls if c[0] == "editMessageText"][-1][1]
    assert "&lt; 0,50" in ai_call["text"]

    # 3) Bildirim Tercihleri: buton yazıları ortadan kesilmemeli
    bot.process_updates(
        [
            {
                "update_id": 3,
                "callback_query": {
                    "id": "cb-nt",
                    "data": "m:notif",
                    "from": {"id": 900111222, "is_bot": False},
                    "message": {"message_id": 10, "date": ts, "chat": {"id": 900111222, "type": "private"}},
                },
            }
        ]
    )
    nt_call = [c for c in tr.calls if c[0] == "editMessageText"][-1][1]
    btn_texts = [btn["text"] for row in nt_call["reply_markup"]["inline_keyboard"] for btn in row]
    assert all("Yeni sinyal (5 Ana" not in t for t in btn_texts)
    assert all("Veri kesintisi / s" not in t for t in btn_texts)
    assert any("Yeni Sinyal" in t for t in btn_texts)
    assert any("Sistem Uyarı" in t for t in btn_texts)

    # 4) Sistem Durumu: canlı planlı tarama metni görünmeli
    bot.process_updates(
        [
            {
                "update_id": 4,
                "callback_query": {
                    "id": "cb-sys",
                    "data": "m:sys",
                    "from": {"id": 900111222, "is_bot": False},
                    "message": {"message_id": 10, "date": ts, "chat": {"id": 900111222, "type": "private"}},
                },
            }
        ]
    )
    sys_call = [c for c in tr.calls if c[0] == "editMessageText"][-1][1]
    assert "henüz etkinleştirilmedi" not in sys_call["text"]
    assert "Kripto 4H" in sys_call["text"]


def test_all_four_dark_mode_png_cards_and_stdlib_fallback(tmp_path: Path):
    now = datetime(2026, 12, 16, 11, 7, tzinfo=UTC)
    snap = _sample_snapshot(now)

    # Doğrudan üreticiler + saf Python stdlib yedek
    p_perf = render_cumulative_r_png([-1.02, 0.82, 1.45])
    p_std = _render_cumulative_r_stdlib([-1.02, 0.82, 1.45])
    p_ai = render_ml1_card_png(snap.ml1_summary)
    p_mkt = render_markets_card_png(
        snap.market_targets, snap.market_connected, snap.market_notes, snap.risk_pct_by_market
    )
    p_str = render_strategy_card_png("Ana Strateji", "C10", snap.strategy_details["C10"])

    for png in (p_perf, p_std, p_ai, p_mkt, p_str):
        assert png is not None
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        assert len(png) > 500

    # Bot üzerinden tüm görsel kart callback'leri sendPhoto ile gönderilmeli
    tr = FakePhotoTransport()
    bot = ControlCenterBot(_cfg(tmp_path), http_post=tr, now_fn=lambda: now, snapshot_fn=lambda: snap)
    ts = int(now.timestamp())
    for uid, route in enumerate(("a:chart:perf", "a:chart:ai", "a:chart:mkt", "a:chart:str:main:C10"), start=10):
        bot.process_updates(
            [
                {
                    "update_id": uid,
                    "callback_query": {
                        "id": f"cb-{uid}",
                        "data": route,
                        "from": {"id": 900111222, "is_bot": False},
                        "message": {"message_id": 10, "date": ts, "chat": {"id": 900111222, "type": "private"}},
                    },
                }
            ]
        )
    photo_calls = [c for c in tr.calls if c[0] == "sendPhoto"]
    assert len(photo_calls) == 4
    for _, payload, files in photo_calls:
        assert payload["parse_mode"] == "HTML"
        assert files["photo"][1].startswith(b"\x89PNG\r\n\x1a\n")
