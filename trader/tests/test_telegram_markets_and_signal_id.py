"""Telegram Piyasalar tazelik ekranı ve kalıcı sinyal detay kimliği testleri."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import sync_panel_readonly as SYNC
from trader_telegram.config import ControlCenterConfig
from trader_telegram.menus import MenuRenderer, ReadOnlySnapshot, _signal_key
from trader_telegram.reader import load_readonly_snapshot
from trader_telegram.state import BotStateStore

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[1]


def _make_cfg(tmp_path: Path, data_dir: Path) -> ControlCenterConfig:
    state_dir = tmp_path / "tg_state"
    state_dir.mkdir(parents=True, exist_ok=True)
    return ControlCenterConfig(
        token="123456:TESTTOKEN_NEVER_SENT",
        chat_id=101,
        user_id=101,
        data_dir=data_dir,
        state_dir=state_dir,
        universe_path=REPO_TRADER / "config" / "universe.production.json",
        strategies_path=REPO_TRADER / "config" / "paper_strategies.json",
    )


def _write_json(path: Path, obj: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def _all_buttons(markup: dict[str, Any]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for row in markup.get("inline_keyboard", []):
        for btn in row:
            out.append((str(btn.get("text", "")), str(btn.get("callback_data", ""))))
    return out


def test_markets_screen_shows_closed_bar_fresh_count_and_attempt_separately(tmp_path: Path):
    data_dir = tmp_path / "panel_learner"
    now = datetime(2026, 12, 17, 15, 30, tzinfo=UTC)

    _write_json(
        data_dir / "crypto29_scan_state.json",
        {
            "freshness_ok": True,
            "fresh_4h_count": 35,
            "total_crypto": 35,
            "last_processed_4h_close_utc": "2026-12-17T12:00:00Z",
            "updated_at_utc": "2026-12-17T12:03:00Z",
        },
    )
    _write_json(
        data_dir / "multi_market_status.json",
        {
            "schema": "multi_market_paper_updater/4",
            "updated_at_utc": "2026-12-17T15:20:00Z",
            "last_attempt_utc": "2026-12-17T15:20:00Z",
            "last_successful_data_utc": "2026-12-17T15:20:00Z",
            "markets": {
                "bist": {
                    "target": 30,
                    "updated": 30,
                    "fresh_ready_count": 30,
                    "stale_or_missing_count": 0,
                    "latest_closed_bar_utc": "2026-12-17T15:10:00Z",
                    "last_attempt_utc": "2026-12-17T15:20:00Z",
                    "last_successful_data_utc": "2026-12-17T15:20:00Z",
                    "status": "ok",
                },
                "us": {
                    "target": 30,
                    "updated": 28,
                    "fresh_ready_count": 28,
                    "stale_or_missing_count": 2,
                    "latest_closed_bar_utc": "2026-12-16T21:00:00Z",
                    "last_attempt_utc": "2026-12-17T00:15:00Z",
                    "last_successful_data_utc": "2026-12-17T00:15:00Z",
                    "status": "ok",
                },
                "commodity": {
                    "target": 9,
                    "updated": 9,
                    "fresh_ready_count": 9,
                    "stale_or_missing_count": 0,
                    "latest_closed_bar_utc": "2026-12-16T22:00:00Z",
                    "last_attempt_utc": "2026-12-17T01:15:00Z",
                    "last_successful_data_utc": "2026-12-17T01:15:00Z",
                    "status": "ok",
                },
            },
        },
    )

    cfg = _make_cfg(tmp_path, data_dir)
    snap = load_readonly_snapshot(cfg, now_fn=lambda: now)
    router = MenuRenderer(cfg, BotStateStore(cfg.state_dir), snapshot_fn=lambda: snap)

    # Genel Piyasalar ekranında her piyasa için taze/hedef, son kapanmış mum ve son deneme ayrı görünür
    overview = router.render_screen("m:mkt")
    assert "30/30" in overview.text
    assert "28/30" in overview.text
    assert "Mum:" in overview.text
    assert "Deneme:" in overview.text
    # BIST kapanışı 15:10 UTC = 18:10 TSİ, tarama denemesi 15:20 UTC = 18:20 TSİ (ayrı değerler!)
    assert "18:10" in overview.text
    assert "18:20" in overview.text

    # BIST detay ekranında tüm alanlar ayrı satırlarda
    bist_detail = router.render_screen("m:mkt:bist")
    assert "Taze / Hedef" in bist_detail.text
    assert "30/30" in bist_detail.text
    assert "Son kapanmış mum" in bist_detail.text
    assert "18:10" in bist_detail.text
    assert "Son tarama denemesi" in bist_detail.text
    assert "18:20" in bist_detail.text


def test_markets_screen_handles_delayed_data_explicitly(tmp_path: Path):
    data_dir = tmp_path / "panel_learner"
    now = datetime(2026, 12, 17, 15, 30, tzinfo=UTC)

    _write_json(
        data_dir / "multi_market_status.json",
        {
            "schema": "multi_market_paper_updater/4",
            "updated_at_utc": "2026-12-17T15:20:00Z",
            "last_attempt_utc": "2026-12-17T15:20:00Z",
            "last_successful_data_utc": "2026-12-16T15:20:00Z",
            "markets": {
                "bist": {
                    "target": 30,
                    "updated": 30,
                    "fresh_ready_count": 0,
                    "stale_or_missing_count": 30,
                    "latest_closed_bar_utc": None,
                    "last_attempt_utc": "2026-12-17T15:20:00Z",
                    "last_successful_data_utc": "2026-12-16T15:20:00Z",
                    "status": "stale_or_delayed",
                },
            },
        },
    )

    cfg = _make_cfg(tmp_path, data_dir)
    snap = load_readonly_snapshot(cfg, now_fn=lambda: now)
    assert snap.market_connected["bist"] is False
    assert snap.market_details["bist"]["status"] == "stale_or_delayed"

    router = MenuRenderer(cfg, BotStateStore(cfg.state_dir), snapshot_fn=lambda: snap)
    overview = router.render_screen("m:mkt")
    assert "0/30" in overview.text
    assert "Gecikmiş" in overview.text
    assert "Doğrulanamadı" in overview.text

    bist_detail = router.render_screen("m:mkt:bist")
    assert "Gecikmiş / eksik veri" in bist_detail.text
    assert "0/30" in bist_detail.text
    assert "Son kapanmış mum" in bist_detail.text
    assert "Doğrulanamadı" in bist_detail.text
    assert "Son tarama denemesi" in bist_detail.text
    assert "17.12" in bist_detail.text
    assert "Son başarılı veri" in bist_detail.text
    assert "16.12" in bist_detail.text


def test_markets_screen_backward_compatible_with_legacy_status_and_flags_unverified(tmp_path: Path):
    data_dir = tmp_path / "panel_learner"
    now = datetime(2026, 12, 17, 16, 0, tzinfo=UTC)

    # Eski şema: fresh_ready_count, latest_closed_bar_utc ve last_attempt_utc alanları yok
    _write_json(
        data_dir / "multi_market_status.json",
        {
            "schema": "multi_market_paper_updater/3",
            "updated_at_utc": "2026-12-17T15:20:00Z",
            "markets": {
                "bist": {"target": 30, "updated": 30, "status": "ok"},
                "us": {"target": 30, "updated": 30, "status": "ok"},
                "commodity": {"target": 9, "updated": 9, "status": "ok"},
            },
        },
    )

    cfg = _make_cfg(tmp_path, data_dir)
    snap = load_readonly_snapshot(cfg, now_fn=lambda: now)
    assert snap.market_connected["bist"] is False
    assert snap.market_details["bist"]["last_scan_fresh_count"] == 30
    assert snap.market_details["bist"]["freshness_verified"] is False
    assert snap.market_details["bist"]["schema_legacy"] is True

    router = MenuRenderer(cfg, BotStateStore(cfg.state_dir), snapshot_fn=lambda: snap)
    overview = router.render_screen("m:mkt")
    assert "Güncellik doğrulanamadı" in overview.text
    assert "Mum: Doğrulanamadı" in overview.text
    assert "18:20" in overview.text  # eski updated_at_utc -> deneme zamanı olarak korunur

    bist_detail = router.render_screen("m:mkt:bist")
    assert "Güncellik doğrulanamadı" in bist_detail.text
    assert "eski durum dosyası" in bist_detail.text
    assert "Son kapanmış mum" in bist_detail.text
    assert "Doğrulanamadı" in bist_detail.text


def test_source_updated_while_telegram_readonly_copy_stays_stale_until_synced(tmp_path: Path):
    """Kaynak learner dosyası güncellenirken --sync-dest yoksa Telegram kopyası eski kalır; senkron sonrası güncellenir."""
    source_dir = tmp_path / "var_learner"
    telegram_copy_dir = tmp_path / "panel_learner"
    now = datetime(2026, 12, 17, 15, 25, tzinfo=UTC)

    # T0 (16 Aralık): Kaynak güncel ve Telegram kopyasına senkronlanmış
    _write_json(
        source_dir / "multi_market_status.json",
        {
            "schema": "multi_market_paper_updater/4",
            "updated_at_utc": "2026-12-16T15:20:00Z",
            "last_attempt_utc": "2026-12-16T15:20:00Z",
            "last_successful_data_utc": "2026-12-16T15:20:00Z",
            "markets": {
                "bist": {
                    "target": 30,
                    "updated": 30,
                    "fresh_ready_count": 30,
                    "stale_or_missing_count": 0,
                    "latest_closed_bar_utc": "2026-12-16T15:10:00Z",
                    "last_attempt_utc": "2026-12-16T15:20:00Z",
                    "last_successful_data_utc": "2026-12-16T15:20:00Z",
                    "status": "ok",
                },
            },
        },
    )
    SYNC.sync_readonly_copies(source_dir, telegram_copy_dir)

    # T1 (17 Aralık): Günlük servis --sync-dest olmadan yalnızca source_dir'i günceller
    _write_json(
        source_dir / "multi_market_status.json",
        {
            "schema": "multi_market_paper_updater/4",
            "updated_at_utc": "2026-12-17T15:20:00Z",
            "last_attempt_utc": "2026-12-17T15:20:00Z",
            "last_successful_data_utc": "2026-12-17T15:20:00Z",
            "markets": {
                "bist": {
                    "target": 30,
                    "updated": 30,
                    "fresh_ready_count": 30,
                    "stale_or_missing_count": 0,
                    "latest_closed_bar_utc": "2026-12-17T15:10:00Z",
                    "last_attempt_utc": "2026-12-17T15:20:00Z",
                    "last_successful_data_utc": "2026-12-17T15:20:00Z",
                    "status": "ok",
                },
            },
        },
    )

    cfg_src = _make_cfg(tmp_path / "src_cfg", source_dir)
    cfg_tg = _make_cfg(tmp_path / "tg_cfg", telegram_copy_dir)

    snap_src = load_readonly_snapshot(cfg_src, now_fn=lambda: now)
    snap_tg_stale = load_readonly_snapshot(cfg_tg, now_fn=lambda: now)

    # Kaynak 17 Aralık'ı görürken Telegram salt-okunur kopyası hâlâ 16 Aralık'ta kalır -> BIST güncel SAYILMAMALI!
    assert snap_src.market_connected["bist"] is True
    assert snap_src.market_details["bist"]["fresh_count"] == 30
    assert snap_src.market_details["bist"]["latest_closed_bar_utc"] == datetime(2026, 12, 17, 15, 10, tzinfo=UTC)

    assert snap_tg_stale.market_details["bist"]["latest_closed_bar_utc"] == datetime(2026, 12, 16, 15, 10, tzinfo=UTC)
    assert snap_tg_stale.market_connected["bist"] is False
    assert snap_tg_stale.market_details["bist"]["fresh_count"] == 0
    assert snap_tg_stale.market_details["bist"]["last_scan_fresh_count"] == 30
    assert snap_tg_stale.market_details["bist"]["is_outdated_copy"] is True
    assert snap_tg_stale.active_instruments == 0

    stale_router = MenuRenderer(cfg_tg, BotStateStore(cfg_tg.state_dir), snapshot_fn=lambda: snap_tg_stale)
    stale_overview = stale_router.render_screen("m:mkt")
    assert "0/30" in stale_overview.text
    assert "Yeni tarama bekleniyor" in stale_overview.text
    stale_bist = stale_router.render_screen("m:mkt:bist")
    assert "Güncel değil" in stale_bist.text
    assert "Son tarama sonucu" in stale_bist.text
    assert "30/30" in stale_bist.text

    # Senkron çalıştırıldığında Telegram kopyası 17 Aralık verisiyle tekrar güncel görünür
    SYNC.sync_readonly_copies(source_dir, telegram_copy_dir)
    snap_tg_fresh = load_readonly_snapshot(cfg_tg, now_fn=lambda: now)
    assert snap_tg_fresh.market_details["bist"]["latest_closed_bar_utc"] == datetime(2026, 12, 17, 15, 10, tzinfo=UTC)
    assert snap_tg_fresh.market_connected["bist"] is True
    assert snap_tg_fresh.market_details["bist"]["fresh_count"] == 30
    assert snap_tg_fresh.market_details["bist"]["is_outdated_copy"] is False
    fresh_router = MenuRenderer(cfg_tg, BotStateStore(cfg_tg.state_dir), snapshot_fn=lambda: snap_tg_fresh)
    fresh_bist = fresh_router.render_screen("m:mkt:bist")
    assert "<b>Güncel</b>" in fresh_bist.text


def test_signal_detail_button_uses_persistent_id_across_reordered_list_and_reports_inactive(tmp_path: Path):
    data_dir = tmp_path / "panel_learner"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = _make_cfg(tmp_path, data_dir)
    now = datetime(2026, 12, 17, 15, 30, tzinfo=UTC)

    sig_btc = {
        "group_id": "grp_btc_20261217",
        "selected_signal_id": "sig_btc_001",
        "instrument_id": "BINANCE:BTCUSDT:SPOT",
        "symbol": "BTCUSDT",
        "market": "crypto",
        "direction": "long",
        "timeframe": "4h",
        "strategies": ["C10"],
        "strategy_id": "C10",
        "entry_price": 95000.0,
        "stop": 92000.0,
        "last_price": 95100.0,
        "exit_policy": "EX-B",
        "risk_pct": 0.005,
        "ml1_skor": 0.62,
        "expiry_tsi": "18.12 12:00 TSİ",
    }
    sig_eth = {
        "group_id": "grp_eth_20261217",
        "selected_signal_id": "sig_eth_002",
        "instrument_id": "BINANCE:ETHUSDT:SPOT",
        "symbol": "ETHUSDT",
        "market": "crypto",
        "direction": "long",
        "timeframe": "4h",
        "strategies": ["C14"],
        "strategy_id": "C14",
        "entry_price": 3400.0,
        "stop": 3250.0,
        "last_price": 3420.0,
        "exit_policy": "EX-D",
        "risk_pct": 0.005,
        "ml1_skor": 0.71,
        "expiry_tsi": "18.12 12:00 TSİ",
    }
    sig_thyao = {
        "group_id": "grp_thyao_20261217",
        "selected_signal_id": "sig_thyao_003",
        "instrument_id": "BIST:THYAO:EQUITY",
        "symbol": "THYAO",
        "market": "bist",
        "direction": "long",
        "timeframe": "1d",
        "strategies": ["C09"],
        "strategy_id": "C09",
        "entry_price": 305.0,
        "stop": 290.0,
        "last_price": 306.0,
        "exit_policy": "EX-B",
        "risk_pct": 0.01,
        "ml1_skor": 0.66,
        "expiry_tsi": "18.12 18:10 TSİ",
    }
    sig_aapl = {
        "group_id": "grp_aapl_20261217",
        "selected_signal_id": "sig_aapl_004",
        "instrument_id": "NASDAQ:AAPL:EQUITY",
        "symbol": "AAPL",
        "market": "us",
        "direction": "long",
        "timeframe": "1d",
        "strategies": ["C10"],
        "strategy_id": "C10",
        "entry_price": 235.0,
        "stop": 225.0,
        "last_price": 236.0,
        "exit_policy": "EX-B",
        "risk_pct": 0.01,
        "ml1_skor": 0.59,
        "expiry_tsi": "18.12 21:00 TSİ",
    }

    current_signals: list[dict[str, Any]] = [sig_btc, sig_eth, sig_thyao]

    def _snap_fn() -> ReadOnlySnapshot:
        return ReadOnlySnapshot(generated_at=now, signals=tuple(current_signals))

    router = MenuRenderer(cfg, BotStateStore(cfg.state_dir), snapshot_fn=_snap_fn)
    list_view = router.render_screen("m:sig:all:1")
    sig_btns = [(lbl, cb) for lbl, cb in _all_buttons(list_view.reply_markup) if cb.startswith("m:sigd:")]
    assert len(sig_btns) == 3

    # Callback data liste sırası (0, 1, 2) yerine kalıcı kayıt kimliği kullanmalı ve <= 64 bayt olmalı
    eth_cb = next(cb for lbl, cb in sig_btns if "ETH" in lbl)
    assert eth_cb == f"m:sigd:{_signal_key(sig_eth)}:all:1"
    for _, cb in sig_btns:
        assert len(cb.encode("utf-8")) <= 64
        token = cb.split(":")[2]
        assert not token.isdigit()

    # Liste tamamen değişir: başa AAPL eklenir, sıra tersine döner (THYAO, BTCUSDT, ETHUSDT)
    current_signals[:] = [sig_aapl, sig_thyao, sig_btc, sig_eth]
    detail_after_reorder = router.render_screen(eth_cb)
    assert "3.400" in detail_after_reorder.text  # ETHUSDT giriş fiyatı
    assert "3.250" in detail_after_reorder.text  # ETHUSDT stop fiyatı
    assert not detail_after_reorder.toast
    # Detay ekranındaki favori/yenile butonları da <= 64 bayt sınırında kalmalı
    for _, cb in _all_buttons(detail_after_reorder.reply_markup):
        assert len(cb.encode("utf-8")) <= 64

    # ETHUSDT sinyali artık aktif değil (süresi dolmuş/kapanmış) -> açıkça bildirilmeli
    current_signals[:] = [sig_aapl, sig_thyao, sig_btc]
    inactive_view = router.render_screen(eth_cb)
    assert inactive_view.toast is not None
    assert "artık aktif değil" in inactive_view.toast.lower()
    assert "artık aktif değil" in inactive_view.text.lower()
def test_markets_screen_no_false_alarm_on_weekend_and_holiday(tmp_path: Path):
    """Hafta sonu (Cumartesi) ve resmi tatilde (ABD Thanksgiving) son kapanmış seans verisi güncel kalmalı."""
    data_dir = tmp_path / "panel_learner"
    cfg = _make_cfg(tmp_path, data_dir)

    # 1) Cumartesi 19 Aralık 2026 12:00 UTC: Cuma 18 Aralık kapanışları hâlâ güncel olmalı
    sat_now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    _write_json(
        data_dir / "multi_market_status.json",
        {
            "schema": "multi_market_paper_updater/4",
            "updated_at_utc": "2026-12-18T22:15:00Z",
            "last_attempt_utc": "2026-12-18T22:15:00Z",
            "last_successful_data_utc": "2026-12-18T22:15:00Z",
            "markets": {
                "bist": {
                    "target": 30,
                    "updated": 30,
                    "fresh_ready_count": 30,
                    "latest_closed_bar_utc": "2026-12-18T15:10:00Z",
                    "last_attempt_utc": "2026-12-18T15:20:00Z",
                    "status": "ok",
                },
                "us": {
                    "target": 30,
                    "updated": 30,
                    "fresh_ready_count": 30,
                    "latest_closed_bar_utc": "2026-12-18T21:00:00Z",
                    "last_attempt_utc": "2026-12-18T21:15:00Z",
                    "status": "ok",
                },
            },
        },
    )
    snap_sat = load_readonly_snapshot(cfg, now_fn=lambda: sat_now)
    assert snap_sat.market_connected["bist"] is True
    assert snap_sat.market_details["bist"]["fresh_count"] == 30
    assert snap_sat.market_details["bist"]["is_outdated_copy"] is False
    assert snap_sat.market_connected["us"] is True
    assert snap_sat.market_details["us"]["fresh_count"] == 30

    # 2) ABD Resmi Tatili: 26 Kasım 2026 (Thanksgiving) 22:00 UTC -> Çarşamba 25 Kasım mumu hâlâ güncel!
    holiday_now = datetime(2026, 11, 26, 22, 0, tzinfo=UTC)
    _write_json(
        data_dir / "multi_market_status.json",
        {
            "schema": "multi_market_paper_updater/4",
            "updated_at_utc": "2026-11-25T21:15:00Z",
            "last_attempt_utc": "2026-11-25T21:15:00Z",
            "last_successful_data_utc": "2026-11-25T21:15:00Z",
            "markets": {
                "us": {
                    "target": 30,
                    "updated": 30,
                    "fresh_ready_count": 30,
                    "latest_closed_bar_utc": "2026-11-25T21:00:00Z",
                    "last_attempt_utc": "2026-11-25T21:15:00Z",
                    "status": "ok",
                },
            },
        },
    )
    snap_hol = load_readonly_snapshot(cfg, now_fn=lambda: holiday_now)
    assert snap_hol.market_connected["us"] is True
    assert snap_hol.market_details["us"]["fresh_count"] == 30
    assert snap_hol.market_details["us"]["is_outdated_copy"] is False


def test_markets_screen_shows_unverified_when_calendar_or_time_insufficient(tmp_path: Path):
    """Takvim dosyası eksik veya kapsam dışı yılda (ör. 2027) güncellik doğrulanamadı olarak gösterilir."""
    data_dir = tmp_path / "panel_learner"
    cfg = _make_cfg(tmp_path, data_dir)

    # 2030 yılı takvimde (years_covered=[2025, 2026, 2027]) kapsanmıyor -> güncellik doğrulanamaz!
    future_now = datetime(2030, 1, 7, 16, 0, tzinfo=UTC)
    _write_json(
        data_dir / "multi_market_status.json",
        {
            "schema": "multi_market_paper_updater/4",
            "updated_at_utc": "2030-01-07T15:20:00Z",
            "last_attempt_utc": "2030-01-07T15:20:00Z",
            "last_successful_data_utc": "2030-01-07T15:20:00Z",
            "markets": {
                "bist": {
                    "target": 30,
                    "updated": 30,
                    "fresh_ready_count": 30,
                    "latest_closed_bar_utc": "2030-01-07T15:10:00Z",
                    "last_attempt_utc": "2030-01-07T15:20:00Z",
                    "status": "ok",
                },
            },
        },
    )
    snap = load_readonly_snapshot(cfg, now_fn=lambda: future_now)
    assert snap.market_connected["bist"] is False
    assert snap.market_details["bist"]["status"] == "unverified"
    assert snap.market_details["bist"]["freshness_verified"] is False
    assert snap.market_details["bist"]["last_scan_fresh_count"] == 30

    router = MenuRenderer(cfg, BotStateStore(cfg.state_dir), snapshot_fn=lambda: snap)
    overview = router.render_screen("m:mkt")
    assert "Güncellik doğrulanamadı" in overview.text
    detail = router.render_screen("m:mkt:bist")
    assert "Güncellik doğrulanamadı" in detail.text
    assert "Son tarama sonucu" in detail.text
    assert "30/30" in detail.text
def test_commodity_distinct_session_close_preserves_partial_fresh_and_flags_stale_or_unverified(tmp_path: Path):
    """Emtialarda tek CME saatiyle 1/9 buğday sıfırlanmaz; eski kopya taze sayılmaz; belirsiz durumda doğrulanamadı gösterilir."""
    source_dir = tmp_path / "var_learner"
    telegram_dir = tmp_path / "panel_learner"
    now = datetime(2026, 12, 17, 22, 20, tzinfo=UTC)

    # 1) Eski 16 Aralık senkron kopyası (9/9) -> 17 Aralık 22:20 UTC'de taze görünmemeli!
    _write_json(
        source_dir / "multi_market_status.json",
        {
            "schema": "multi_market_paper_updater/4",
            "updated_at_utc": "2026-12-16T22:15:00Z",
            "last_attempt_utc": "2026-12-16T22:15:00Z",
            "last_successful_data_utc": "2026-12-16T22:15:00Z",
            "markets": {
                "commodity": {
                    "target": 9,
                    "updated": 9,
                    "fresh_ready_count": 9,
                    "stale_or_missing_count": 0,
                    "latest_closed_bar_utc": "2026-12-16T22:00:00Z",
                    "last_attempt_utc": "2026-12-16T22:15:00Z",
                    "last_successful_data_utc": "2026-12-16T22:15:00Z",
                    "status": "ok",
                },
            },
        },
    )
    SYNC.sync_readonly_copies(source_dir, telegram_dir)

    cfg_tg = _make_cfg(tmp_path / "tg_cfg", telegram_dir)
    snap_old = load_readonly_snapshot(cfg_tg, now_fn=lambda: now)
    assert snap_old.market_connected["commodity"] is False
    assert snap_old.market_details["commodity"]["fresh_count"] == 0
    assert snap_old.market_details["commodity"]["last_scan_fresh_count"] == 9
    assert snap_old.market_details["commodity"]["is_outdated_copy"] is True

    # 2) 17 Aralık 22:15 UTC taraması tamamlandı: 9 emtiadan yalnız buğdayın 19:20 UTC mumu taze (1/9)
    _write_json(
        source_dir / "multi_market_status.json",
        {
            "schema": "multi_market_paper_updater/4",
            "updated_at_utc": "2026-12-17T22:15:00Z",
            "last_attempt_utc": "2026-12-17T22:15:00Z",
            "last_successful_data_utc": "2026-12-17T22:15:00Z",
            "markets": {
                "commodity": {
                    "target": 9,
                    "updated": 9,
                    "fresh_ready_count": 1,
                    "stale_or_missing_count": 8,
                    "latest_closed_bar_utc": "2026-12-17T19:20:00Z",
                    "last_attempt_utc": "2026-12-17T22:15:00Z",
                    "last_successful_data_utc": "2026-12-17T22:15:00Z",
                    "status": "ok",
                },
            },
        },
    )
    SYNC.sync_readonly_copies(source_dir, telegram_dir)

    snap_wheat = load_readonly_snapshot(cfg_tg, now_fn=lambda: now)
    assert snap_wheat.market_connected["commodity"] is True
    assert snap_wheat.market_details["commodity"]["fresh_count"] == 1
    assert snap_wheat.market_details["commodity"]["last_scan_fresh_count"] == 1
    assert snap_wheat.market_details["commodity"]["is_outdated_copy"] is False
    assert snap_wheat.market_details["commodity"]["status"] == "ok"

    router = MenuRenderer(cfg_tg, BotStateStore(cfg_tg.state_dir), snapshot_fn=lambda: snap_wheat)
    overview = router.render_screen("m:mkt")
    assert "1/9" in overview.text
    detail = router.render_screen("m:mkt:commodity")
    assert "1/9" in detail.text
    assert "22:20" in detail.text  # 19:20 UTC = 22:20 TSİ (buğday son kapanmış mum)
    assert "01:15" in detail.text  # 22:15 UTC = 01:15 TSİ (son tarama denemesi)

    # 3) Kesin güncellik doğrulanamıyorsa (aynı gün 19:30 UTC erken tarama; 22:00 UTC sonrası teyit yok):
    # son tarama sonucu (1/9) ayrı gösterilir, mevcut tazelik "Doğrulanamadı" olarak işaretlenir.
    _write_json(
        telegram_dir / "multi_market_status.json",
        {
            "schema": "multi_market_paper_updater/4",
            "updated_at_utc": "2026-12-17T19:30:00Z",
            "last_attempt_utc": "2026-12-17T19:30:00Z",
            "last_successful_data_utc": "2026-12-17T19:30:00Z",
            "markets": {
                "commodity": {
                    "target": 9,
                    "updated": 9,
                    "fresh_ready_count": 1,
                    "stale_or_missing_count": 8,
                    "latest_closed_bar_utc": "2026-12-17T19:20:00Z",
                    "last_attempt_utc": "2026-12-17T19:30:00Z",
                    "last_successful_data_utc": "2026-12-17T19:30:00Z",
                    "status": "ok",
                },
            },
        },
    )
    snap_unv = load_readonly_snapshot(cfg_tg, now_fn=lambda: now)
    assert snap_unv.market_connected["commodity"] is False
    assert snap_unv.market_details["commodity"]["status"] == "unverified"
    assert snap_unv.market_details["commodity"]["freshness_verified"] is False
    assert snap_unv.market_details["commodity"]["fresh_count"] is None
    assert snap_unv.market_details["commodity"]["last_scan_fresh_count"] == 1

    router_unv = MenuRenderer(cfg_tg, BotStateStore(cfg_tg.state_dir), snapshot_fn=lambda: snap_unv)
    detail_unv = router_unv.render_screen("m:mkt:commodity")
    assert "Doğrulanamadı" in detail_unv.text
    assert "Son tarama sonucu" in detail_unv.text
    assert "1/9" in detail_unv.text
