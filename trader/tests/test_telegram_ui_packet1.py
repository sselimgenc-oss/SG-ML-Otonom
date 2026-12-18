"""Paket 1 Telegram ekran yeniden tasarımı regresyon testleri.

Kapsam:
- Ana Menü (2x2 Sinyaller/Portföy + Performans/Piyasalar + Diğer/Yenile, Net R yok, ayrı sayılar)
- Sinyaller & Sinyal Detayı (sayfa başına 3 kayıt, filtreli geri dönüş, kalıcı kimlik / eski buton)
- Portföy & Pozisyon Detayı (sayfa başına 3 kayıt, aynı enstrümanda çoklu strateji,
  açık işlem vs benzersiz enstrüman, doğrulanmamış toplam risk yok, bilinmeyen son fiyat zamanı)
- Piyasa Seçici (piyasa bazlı sayılar ve filtre/sayfa koruyan geri dönüş)
- Piyasalar (geciken/eksik piyasalar önde, taze/hedef + kapanmış mum + son deneme ayrı, grafik isteğe bağlı)
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from trader_telegram.config import ControlCenterConfig
from trader_telegram.menus import (
    MAIN_MENU_ROUTES,
    PORTFOLIO_PAGE_SIZE,
    SIGNALS_PAGE_SIZE,
    MenuRenderer,
    ReadOnlySnapshot,
)
from trader_telegram.reader import load_readonly_snapshot
from trader_telegram.state import BotStateStore

UTC = timezone.utc


def _make_router(tmp_path: Path, snap: ReadOnlySnapshot) -> MenuRenderer:
    state_dir = tmp_path / "state"
    data_dir = tmp_path / "data"
    state_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = ControlCenterConfig(
        token="123456:TEST_TOKEN_DO_NOT_LEAK",
        chat_id=111222,
        user_id=111222,
        state_dir=state_dir,
        data_dir=data_dir,
        strategies_path=data_dir / "strategies.yaml",
        universe_path=data_dir / "universe.yaml",
    )
    return MenuRenderer(cfg, BotStateStore(state_dir), lambda: snap)


def _flatten_buttons(reply_markup: dict) -> list[dict]:
    return [btn for row in reply_markup.get("inline_keyboard", []) for btn in row]


def test_home_menu_2x2_plus_other_refresh_no_net_r_and_separate_counts(tmp_path: Path):
    now = datetime(2026, 12, 17, 19, 0, tzinfo=UTC)
    positions = (
        {"trade_id": 1, "pair": "BTCUSDT", "market": "crypto", "side": "long", "strategy_id": "C10", "entry_price": 90000.0, "mark": 91000.0, "stop": 88000.0},
        {"trade_id": 2, "pair": "BTCUSDT", "market": "crypto", "side": "long", "strategy_id": "S04", "entry_price": 90500.0, "mark": 91000.0, "stop": 88500.0},
        {"trade_id": 3, "pair": "THYAO.IS", "market": "bist", "quote_currency": "TRY", "side": "long", "strategy_id": "C10", "entry_price": 300.0, "mark": 306.0, "stop": 290.0},
        {"trade_id": 4, "pair": "THYAO.IS", "market": "bist", "quote_currency": "TRY", "side": "long", "strategy_id": "S07", "entry_price": 301.0, "mark": 306.0, "stop": 291.0},
    )
    snap = ReadOnlySnapshot(
        generated_at=now,
        last_scan_at=now - timedelta(minutes=8),
        active_instruments=68,
        target_instruments=98,
        open_positions=positions,
        closed_trades=({"trade_id": 99, "pair": "ETHUSDT", "r_multiple": 9.42, "exit_ts": now.isoformat()},),
        performance_by_period={"all": {"n": 1, "total_r": 9.42, "avg_r": 9.42}},
    )
    router = _make_router(tmp_path, snap)
    view = router.render_screen("m:home")

    kb = view.reply_markup["inline_keyboard"]
    assert len(kb) == 3
    assert [[b["text"] for b in row] for row in kb] == [[l[0], r[0]] for l, r in MAIN_MENU_ROUTES]
    assert kb[0][0]["callback_data"] == "m:sig:all:1"
    assert kb[0][1]["callback_data"] == "m:pf:all:1"
    assert kb[1][0]["callback_data"] == "m:perf:all"
    assert kb[1][1]["callback_data"] == "m:mkt"
    assert kb[2][0]["callback_data"] == "m:more"
    assert kb[2][1]["callback_data"] == "a:ref:m:home"

    # Açık işlem (4) ve benzersiz enstrüman (2) ayrı gösterilir
    assert "Açık işlem: <b>4</b>" in view.text
    assert "Benzersiz enstrüman: <b>2</b>" in view.text
    # Ana menüye toplam Net R eklenmez
    assert "9,42" not in view.text
    assert "9.42" not in view.text
    assert "Net R" not in view.text
    assert view.media_bytes is None  # Faz 3: Özet ekranı düz HTML


def test_empty_signal_and_portfolio_lists(tmp_path: Path):
    now = datetime(2026, 12, 17, 19, 0, tzinfo=UTC)
    snap = ReadOnlySnapshot(
        generated_at=now,
        last_scan_at=now - timedelta(minutes=10),
        signals=(),
        open_positions=(),
        expired_signals_count=3,
    )
    router = _make_router(tmp_path, snap)

    sig_view = router.render_screen("m:sig:bist:1")
    assert "Yeni sinyal yok" in sig_view.text
    assert "BIST" in sig_view.text
    assert "3 eski kayıt" in sig_view.text

    pf_view = router.render_screen("m:pf:us:1")
    assert "Açık işlem yok" in pf_view.text
    assert "0 açık işlem · 0 benzersiz enstrüman" in pf_view.text
    assert "ABD" in pf_view.text
    assert "toplam risk" not in pf_view.text.lower()


def test_signals_3_per_page_filtered_return_and_old_button_persistent_id(tmp_path: Path):
    now = datetime(2026, 12, 17, 19, 0, tzinfo=UTC)
    assert SIGNALS_PAGE_SIZE == 3
    sigs = [
        {
            "selected_signal_id": f"sig-crypto-{i}",
            "symbol": f"COIN{i}USDT",
            "instrument_id": f"COIN{i}USDT",
            "market": "crypto",
            "direction": "LONG",
            "timeframe": "1d",
            "strategy_id": "C10",
            "entry_price": 100.0 + i,
            "stop": 95.0 + i,
            "last_price": 101.0 + i,
            "expiry_tsi": "18.12 03:00 TSİ",
        }
        for i in range(1, 5)
    ]
    sigs.append(
        {
            "selected_signal_id": "sig-bist-1",
            "symbol": "THYAO.IS",
            "instrument_id": "THYAO.IS",
            "market": "bist",
            "direction": "LONG",
            "timeframe": "1d",
            "strategy_id": "S04",
            "entry_price": 300.0,
            "stop": 290.0,
            "last_price": 302.0,
            "expiry_tsi": "18.12 18:10 TSİ",
        }
    )

    snap1 = ReadOnlySnapshot(generated_at=now, last_scan_at=now, signals=tuple(sigs))
    router1 = _make_router(tmp_path, snap1)

    # Piyasa seçici sayıları ve geri dönüş filtresi
    pick = router1.render_screen("m:mktpick:sig:crypto:2")
    pick_btns = _flatten_buttons(pick.reply_markup)
    assert any("Kripto (4)" in b["text"] for b in pick_btns)
    assert any("BIST (1)" in b["text"] for b in pick_btns)
    assert any(b["callback_data"] == "m:sig:crypto:2" for b in pick_btns)

    # Sayfa 1: tam 3 sinyal butonu
    p1 = router1.render_screen("m:sig:crypto:1")
    p1_sig_btns = [b for b in _flatten_buttons(p1.reply_markup) if b["callback_data"].startswith("m:sigd:")]
    assert "Sayfa 1/2" in p1.text
    assert len(p1_sig_btns) == 3

    # Sayfa 2: 4. kripto sinyali
    p2 = router1.render_screen("m:sig:crypto:2")
    p2_sig_btns = [b for b in _flatten_buttons(p2.reply_markup) if b["callback_data"].startswith("m:sigd:")]
    assert "Sayfa 2/2" in p2.text
    assert len(p2_sig_btns) == 1
    old_coin4_cb = p2_sig_btns[0]["callback_data"]
    assert old_coin4_cb.endswith(":crypto:2")

    # Detaydan geri dönüşte filtre ve sayfa korunur
    det = router1.render_screen(old_coin4_cb)
    det_btns = _flatten_buttons(det.reply_markup)
    assert "104" in det.text
    assert any(b["callback_data"] == "m:sig:crypto:2" for b in det_btns)

    # Liste sırası değişse bile eski buton aynı sinyali (COIN4USDT) açar
    reordered = [sigs[3], sigs[0], sigs[1], sigs[2], sigs[4]]
    snap2 = ReadOnlySnapshot(generated_at=now, last_scan_at=now, signals=tuple(reordered))
    router2 = _make_router(tmp_path, snap2)
    det_after_reorder = router2.render_screen(old_coin4_cb)
    assert "104" in det_after_reorder.text
    assert "artık aktif değil" not in det_after_reorder.text.lower()

    # Kayıt artık aktif değilse açıkça bildirir ve filtreyi koruyarak listeyi yeniler
    without_coin4 = [s for s in sigs if s["selected_signal_id"] != "sig-crypto-4"]
    snap3 = ReadOnlySnapshot(generated_at=now, last_scan_at=now, signals=tuple(without_coin4))
    router3 = _make_router(tmp_path, snap3)
    inactive_view = router3.render_screen(old_coin4_cb)
    assert "artık aktif değil" in inactive_view.text.lower()
    assert "artık aktif değil" in inactive_view.toast.lower()
    assert "Kripto" in inactive_view.text


def test_portfolio_3_per_page_multi_strategy_no_unverified_risk_and_unknown_mark_time(tmp_path: Path):
    now = datetime(2026, 12, 17, 19, 0, tzinfo=UTC)
    assert PORTFOLIO_PAGE_SIZE == 3
    positions = (
        {
            "trade_id": 10,
            "pair": "BTCUSDT",
            "instrument_id": "BTCUSDT",
            "market": "crypto",
            "quote_currency": "USDT",
            "side": "long",
            "strategy_id": "C10",
            "entry_price": 90000.0,
            "mark": 91800.0,
            "stop": 88000.0,
            "mark_tsi": None,
        },
        {
            "trade_id": 11,
            "pair": "BTCUSDT",
            "instrument_id": "BTCUSDT",
            "market": "crypto",
            "quote_currency": "USDT",
            "side": "long",
            "strategy_id": "S04",
            "entry_price": 90500.0,
            "mark": 91800.0,
            "stop": 88500.0,
            "mark_tsi": None,
        },
        {
            "trade_id": 12,
            "pair": "THYAO.IS",
            "instrument_id": "THYAO.IS",
            "market": "bist",
            "quote_currency": "TRY",
            "side": "long",
            "strategy_id": "C10",
            "entry_price": 300.0,
            "mark": 306.0,
            "stop": 290.0,
            "unrealized_pnl_try": 120.0,
            "unrealized_pnl_usd": None,
            "mark_tsi": None,
        },
        {
            "trade_id": 13,
            "pair": "THYAO.IS",
            "instrument_id": "THYAO.IS",
            "market": "bist",
            "quote_currency": "TRY",
            "side": "long",
            "strategy_id": "S07",
            "entry_price": 301.0,
            "mark": 306.0,
            "stop": 291.0,
            "unrealized_pnl_try": 95.0,
            "unrealized_pnl_usd": None,
            "mark_tsi": None,
        },
    )
    snap = ReadOnlySnapshot(
        generated_at=now,
        last_scan_at=now - timedelta(minutes=5),
        open_positions=positions,
    )
    router = _make_router(tmp_path, snap)

    pf1 = router.render_screen("m:pf:all:1")
    pf1_pos_btns = [b for b in _flatten_buttons(pf1.reply_markup) if b["callback_data"].startswith("m:pfd:")]
    assert len(pf1_pos_btns) == 3
    assert "4 açık işlem" in pf1.text
    assert "2 benzersiz enstrüman" in pf1.text
    assert "Sayfa 1/2" in pf1.text
    assert "Son fiyat zamanı: <b>Bilinmiyor</b>" in pf1.text
    assert "toplam risk" not in pf1.text.lower()

    # Aynı enstrümandaki iki strateji ayrı buton etiketi ve ayrı callback anahtarı alır
    btc_btns = [b for b in pf1_pos_btns if "BTC" in b["text"]]
    assert len(btc_btns) == 2
    assert btc_btns[0]["callback_data"] != btc_btns[1]["callback_data"]
    assert any("C10" in b["text"] for b in btc_btns)
    assert any("S04" in b["text"] for b in btc_btns)

    # Filtreli sayfa 2 -> detay -> geri dönüş filtre ve sayfayı korur
    pf_bist = router.render_screen("m:pf:bist:1")
    assert "2 açık işlem" in pf_bist.text
    assert "1 benzersiz enstrüman" in pf_bist.text
    bist_pos_btns = [b for b in _flatten_buttons(pf_bist.reply_markup) if b["callback_data"].startswith("m:pfd:")]
    assert len(bist_pos_btns) == 2
    det = router.render_screen(bist_pos_btns[1]["callback_data"])
    assert "Son fiyat zamanı　<b>Bilinmiyor</b>" in det.text
    det_btns = _flatten_buttons(det.reply_markup)
    assert any(b["callback_data"] == "m:pf:bist:1" for b in det_btns)

    # Genel durum saati pozisyon fiyatının kaydedildiği saat değildir.
    data_dir = tmp_path / "ro_data"
    state_dir = tmp_path / "ro_state"
    data_dir.mkdir()
    state_dir.mkdir()
    (data_dir / "status.json").write_text(
        json.dumps(
            {
                "mode": "paper",
                "loop_at": now.isoformat(),
                "mark_ts": now.isoformat(),
                "open_positions": [
                    {"pair": "BTCUSDT", "side": "long", "strategy_id": "C10", "entry_price": 90000.0, "mark": 91000.0},
                    {"pair": "ETHUSDT", "price_ts": (now - timedelta(hours=1)).isoformat()},
                ],
            }
        ),
        encoding="utf-8",
    )
    cfg = ControlCenterConfig(
        token="123456:TEST_TOKEN_DO_NOT_LEAK",
        chat_id=111222,
        user_id=111222,
        state_dir=state_dir,
        data_dir=data_dir,
        strategies_path=data_dir / "strategies.yaml",
        universe_path=data_dir / "universe.yaml",
    )
    loaded = load_readonly_snapshot(cfg, now_fn=lambda: now)
    assert len(loaded.open_positions) == 2
    assert loaded.open_positions[0].get("mark_tsi") is None
    assert loaded.open_positions[1]["mark_ts"] == (now - timedelta(hours=1)).isoformat()


def test_markets_delayed_prioritized_first_separate_fields_and_ondemand_chart(tmp_path: Path):
    now = datetime(2026, 12, 17, 22, 20, tzinfo=UTC)
    snap = ReadOnlySnapshot(
        generated_at=now,
        last_scan_at=now - timedelta(minutes=5),
        active_instruments=60,
        target_instruments=98,
        market_connected={"crypto": True, "us": True, "bist": True, "commodity": True},
        market_details={
            "crypto": {
                "target_count": 29,
                "fresh_count": 29,
                "last_scan_fresh_count": 29,
                "freshness_verified": True,
                "status": "ok",
                "is_outdated_copy": False,
                "latest_closed_bar_utc": datetime(2026, 12, 17, 0, 0, tzinfo=UTC),
                "last_attempt_utc": datetime(2026, 12, 17, 22, 15, tzinfo=UTC),
            },
            "us": {
                "target_count": 30,
                "fresh_count": 30,
                "last_scan_fresh_count": 30,
                "freshness_verified": True,
                "status": "ok",
                "is_outdated_copy": False,
                "latest_closed_bar_utc": datetime(2026, 12, 17, 21, 0, tzinfo=UTC),
                "last_attempt_utc": datetime(2026, 12, 17, 22, 15, tzinfo=UTC),
            },
            "bist": {
                "target_count": 30,
                "fresh_count": 0,
                "last_scan_fresh_count": 30,
                "freshness_verified": True,
                "status": "stale_or_delayed",
                "is_outdated_copy": True,
                "latest_closed_bar_utc": datetime(2026, 12, 16, 15, 10, tzinfo=UTC),
                "last_attempt_utc": datetime(2026, 12, 16, 18, 0, tzinfo=UTC),
            },
            "commodity": {
                "target_count": 9,
                "fresh_count": 1,
                "last_scan_fresh_count": 1,
                "freshness_verified": True,
                "status": "partial",
                "is_outdated_copy": False,
                "latest_closed_bar_utc": datetime(2026, 12, 17, 19, 20, tzinfo=UTC),
                "last_attempt_utc": datetime(2026, 12, 17, 22, 15, tzinfo=UTC),
            },
        },
    )
    router = _make_router(tmp_path, snap)
    view = router.render_screen("m:mkt")

    # Geciken BIST en önde, kısmi Emtia ikinci, güncel Kripto ve ABD arkada
    idx_bist = view.text.index("<b>BIST</b>")
    idx_comm = view.text.index("<b>Emtia</b>")
    idx_cryp = view.text.index("<b>Kripto</b>")
    idx_us = view.text.index("<b>ABD</b>")
    assert idx_bist < idx_comm < idx_cryp < idx_us

    # Buton sırası da öncelik sırasını izler
    btns = _flatten_buttons(view.reply_markup)
    mkt_cbs = [b["callback_data"] for b in btns if b["callback_data"].startswith("m:mkt:")]
    assert mkt_cbs == ["m:mkt:bist", "m:mkt:commodity", "m:mkt:crypto", "m:mkt:us"]

    # Taze/hedef, son kapanmış mum ve son tarama denemesi ayrı alanlarda görünür
    assert "Taze: <b>0/30</b>" in view.text
    assert "Taze: <b>1/9</b>" in view.text
    assert "Mum:" in view.text
    assert "Deneme:" in view.text

    # Grafik isteğe bağlı açılır (otomatik piyasa kartı değil, a:chart:mkt butonu var)
    assert any(b["callback_data"] in ("a:chart:mktcontrib", "a:chart:mkt") for b in btns)
    assert view.media_filename != "piyasalar.png"
