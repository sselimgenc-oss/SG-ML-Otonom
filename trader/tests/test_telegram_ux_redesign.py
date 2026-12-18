"""Telegram Kontrol Merkezi v3 koyu lacivert/turkuaz görsel sistem, canlı Portföy K/Z ve temiz bildirim testleri."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from trader_telegram.bot import ControlCenterBot
from trader_telegram.charts import (
    _render_cumulative_r_stdlib,
    render_cumulative_r_png,
    render_header_banner_png,
    render_home_card_png,
    render_markets_card_png,
    render_ml1_card_png,
    render_performance_card_png,
    render_strategy_card_png,
)
from trader_telegram.config import ControlCenterConfig
from trader_telegram.menus import ReadOnlySnapshot
from trader_telegram.notifier import (
    build_periodic_summary,
    format_close_notification,
    format_signal_notification,
)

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
            res: dict[str, Any] = {"message_id": self._seq}
            if method == "sendPhoto":
                res["photo"] = [{"file_id": f"fid_{self._seq}"}]
            return 200, {"ok": True, "result": res}
        if method == "editMessageMedia":
            return 200, {
                "ok": True,
                "result": {
                    "message_id": (json or {}).get("message_id", 10),
                    "photo": [{"file_id": f"fid_banner_{len(self.calls)}"}],
                },
            }
        return 200, {"ok": True, "result": True}


def _extract_caption_or_text(payload: dict[str, Any]) -> str:
    if "caption" in payload:
        return str(payload["caption"])
    if isinstance(payload.get("media"), dict) and "caption" in payload["media"]:
        return str(payload["media"]["caption"])
    return str(payload.get("text") or "")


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
                "entry_ts": "2026-12-10T09:00:00Z",
            },
            {
                "pair": "ASELS/TRY",
                "market": "bist",
                "quote_currency": "TRY",
                "side": "long",
                "strategy_id": "C14",
                "entry_price": 324.10,
                "mark": 425.50,
                "stop": 297.72,
                "unrealized_pnl_try": 101.40,
                "unrealized_pnl_usd": 2.95,
            },
        ),
        closed_trades=(
            {"pair": "AKBNK/TRY", "strategy_id": "C10", "r_multiple": -1.02, "exit_reason": "stop"},
            {"pair": "XMR/USDT", "strategy_id": "C16", "r_multiple": 0.82, "exit_reason": "regime_flip"},
            {"pair": "ETH/USDT", "strategy_id": "C20", "r_multiple": 1.45, "exit_reason": "target", "entry_ts": "2026-12-12T08:00:00Z", "exit_ts": "2026-12-15T08:00:00Z"},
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


def _cb(uid: int, data: str, ts: int) -> dict[str, Any]:
    return {
        "update_id": uid,
        "callback_query": {
            "id": f"cb-{uid}",
            "data": data,
            "from": {"id": 900111222, "is_bot": False},
            "message": {"message_id": 10, "date": ts, "chat": {"id": 900111222, "type": "private"}},
        },
    }


def test_v3_no_pre_boxes_live_portfolio_pnl_position_detail_and_limits(tmp_path: Path):
    now = datetime(2026, 12, 16, 11, 7, tzinfo=UTC)
    snap = _sample_snapshot(now)
    tr = FakePhotoTransport()
    bot = ControlCenterBot(_cfg(tmp_path), http_post=tr, now_fn=lambda: now, snapshot_fn=lambda: snap)
    ts = int(now.timestamp())

    # Tüm ana ve alt ekranlar: sıfır <pre>, caption <= 1024, callback_data <= 64 byte
    routes = [
        "m:home",
        "m:more",
        "m:sig:all:1",
        "m:pf:all:1",
        "m:mktpick:pf:all",
        "m:perf:all",
        "m:mkt",
        "m:str",
        "m:str:main",
        "m:shw:1",
        "m:str:hidden:1",
        "m:strd:main:C10:1",
        "m:ai",
        "m:hist:closed:1",
        "m:notif",
        "m:sys",
    ]
    for idx, route in enumerate(routes, start=1):
        view = bot.renderer.render_screen(route)
        assert "<pre>" not in view.text, f"<pre> bulundu: {route}"
        assert len(view.text) <= 1024, f"caption 1024 karakteri aştı: {route} ({len(view.text)})"
        for row in view.reply_markup["inline_keyboard"]:
            for btn in row:
                assert len(btn["callback_data"].encode("utf-8")) <= 64, f"callback_data > 64B: {btn['callback_data']}"

    # 1) Portföy: düz HTML editMessageText + canlı 🟢/🔴 % K/Z pozisyon butonlarında
    bot.process_updates([_cb(1, "m:pf:all:1", ts)])
    pf_payload = [c for c in tr.calls if c[0] == "editMessageText"][-1][1]
    pf_cap = _extract_caption_or_text(pf_payload)
    assert "1 kârda" in pf_cap and "1 zararda" in pf_cap
    pf_btns = [b for row in pf_payload["reply_markup"]["inline_keyboard"] for b in row]
    asels_btn = next(b for b in pf_btns if "ASELS" in b["text"])
    aefes_btn = next(b for b in pf_btns if "AEFES" in b["text"])
    assert "🟢" in asels_btn["text"] and "%" in asels_btn["text"]
    assert "🔴" in aefes_btn["text"] and "%" in aefes_btn["text"]

    # 2) Pozisyon detay ekranı: yuvarlatılmış fiyat (ham 18.610001 yok), BIST TRY & USD K/Z görünür
    bot.process_updates([_cb(2, aefes_btn["callback_data"], ts)])
    det_payload = [c for c in tr.calls if c[0] == "editMessageText"][-1][1]
    det_cap = _extract_caption_or_text(det_payload)
    assert "18.610001" not in det_cap
    assert "18,61" in det_cap
    assert "TRY" in det_cap and "USD" in det_cap
    assert "Açılış" in det_cap and "10.12.2026" in det_cap and "gün" in det_cap
    hist_view = bot.renderer.render_screen("m:hist:closed:1")
    assert "12.12.2026 → 15.12.2026 (3 gün)" in hist_view.text

    # 3) ML1: '< 0,50' HTML içinde '&lt; 0,50' olarak kaçırılmalı
    bot.process_updates([_cb(3, "m:ai", ts)])
    ai_cap = _extract_caption_or_text([c for c in tr.calls if c[0] == "editMessageText"][-1][1])
    assert "&lt; 0,50" in ai_cap

    # 4) Bildirim Tercihleri: geriye dönük çalışır, kesilmiş yazı yok
    bot.process_updates([_cb(4, "m:notif", ts)])
    nt_payload = [c for c in tr.calls if c[0] == "editMessageText"][-1][1]
    btn_texts = [btn["text"] for row in nt_payload["reply_markup"]["inline_keyboard"] for btn in row]
    assert all("Günlük özet" not in t and "Haftalık özet" not in t for t in btn_texts)
    assert all("Sistem uyarısı" not in t for t in btn_texts)

    # 5) Sistem Durumu: canlı planlı tarama metni görünmeli (düz HTML editMessageText)
    bot.process_updates([_cb(5, "m:sys", ts)])
    sys_cap = _extract_caption_or_text([c for c in tr.calls if c[0] == "editMessageText"][-1][1])
    assert "henüz etkinleştirilmedi" not in sys_cap
    assert "Kripto 4H" in sys_cap

    # 6) Standart ekran geçişlerinde multipart upload / editMessageMedia yapılmaz
    bot.process_updates([_cb(6, "m:sys", ts)])
    last_method, last_payload, last_files = [c for c in tr.calls if c[0] == "editMessageText"][-1]
    assert last_method == "editMessageText"
    assert last_files is None


def test_clean_notifications_without_pre_boxes(tmp_path: Path):
    now = datetime(2026, 12, 16, 11, 7, tzinfo=UTC)
    snap = _sample_snapshot(now)

    sig_txt = format_signal_notification(
        {
            "instrument_id": "BINANCE:ETHUSDT:SPOT",
            "decision_ts": "2026-12-16T11:00:00Z",
            "ml1_skor": 0.64,
            "payload": {
                "direction": "long",
                "timeframe": "4h",
                "signal_close": 3420.5,
                "initial_stop": 3310.0,
                "exit_policy": "EX-D",
                "timestamps": {"expiry_ts": "2026-12-16T15:00:00Z"},
            },
        },
        main_strategies=["C10", "C14"],
        risk_pct=0.005,
    )
    close_txt = format_close_notification(
        {
            "symbol": "ETHUSDT",
            "direction": "long",
            "timeframe": "4h",
            "entry_price": 3420.5,
            "exit_price": 3695.0,
            "exit_reason": "target",
            "exit_policy": "EX-D",
            "bars_held": 9,
            "net_r": 2.48,
            "exit_ts": "2026-12-17T23:00:00Z",
        },
        main_strategies=["C10"],
    )
    sum_txt = build_periodic_summary(snap, period="all")

    for msg in (sig_txt, close_txt, sum_txt):
        assert "<pre>" not in msg
    assert "%3.2 mesafe" in sig_txt
    assert "+2.48 R" in close_txt and "+8.03%" in close_txt


def test_all_v3_dark_mode_png_cards_and_stdlib_fallback(tmp_path: Path):
    now = datetime(2026, 12, 16, 11, 7, tzinfo=UTC)
    snap = _sample_snapshot(now)

    p_home = render_home_card_png(
        signals_count=0,
        open_count=2,
        closed_count=3,
        net_r=1.25,
    )
    p_banner = render_header_banner_png("PORTFÖY")
    p_perf_card = render_performance_card_png(
        period_label="Tüm dönem",
        perf_data=snap.performance_by_period["all"],
        r_values=[-1.02, 0.82, 1.45],
    )
    p_perf = render_cumulative_r_png([-1.02, 0.82, 1.45])
    p_std = _render_cumulative_r_stdlib([-1.02, 0.82, 1.45])
    p_ai = render_ml1_card_png(snap.ml1_summary)
    p_mkt = render_markets_card_png(
        snap.market_targets, snap.market_connected, snap.market_notes, snap.risk_pct_by_market
    )
    p_str = render_strategy_card_png("Ana Strateji", "C10", snap.strategy_details["C10"])

    for png in (p_home, p_banner, p_perf_card, p_perf, p_std, p_ai, p_mkt, p_str):
        assert png is not None
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        assert len(png) > 500

    # Bot üzerinden 3 yeni mobil grafik sendPhoto, eski a:chart:ai temiz HTML sendMessage ile gönderilir
    tr = FakePhotoTransport()
    bot = ControlCenterBot(_cfg(tmp_path), http_post=tr, now_fn=lambda: now, snapshot_fn=lambda: snap)
    ts = int(now.timestamp())
    for uid, route in enumerate(("a:chart:perf", "a:chart:rank", "a:chart:mkt", "a:chart:str:main:C10", "a:chart:ai"), start=10):
        bot.process_updates([_cb(uid, route, ts)])
    photo_calls = [c for c in tr.calls if c[0] == "sendPhoto"]
    assert len(photo_calls) == 4
    for _, payload, files in photo_calls:
        assert payload["parse_mode"] == "HTML"
        assert files["photo"][1].startswith(b"\x89PNG\r\n\x1a\n")
    msg_calls = [c for c in tr.calls if c[0] == "sendMessage"]
    assert len(msg_calls) == 1
