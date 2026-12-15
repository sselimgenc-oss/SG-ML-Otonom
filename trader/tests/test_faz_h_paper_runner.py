"""Adım 4 doğrulaması: faz_h_paper_runner.py 32 stratejili 3 katmanlı kağıt koşucusu ve Pano A uyumu."""
from __future__ import annotations

import json
import math
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import faz_h_paper_runner as hpr  # noqa: E402
from trader_core import ledger as L  # noqa: E402
from trader_core import panel_pano as PP  # noqa: E402
from trader_engine.errors import LiveExecutionDisabledError  # noqa: E402
from trader_engine.marketdata.adapter import (  # noqa: E402
    SWING_HOLDOUT_START,
    MarketBar,
    SQLiteBarMarketDataAdapter,
)
from trader_engine.swing import FEATURE_IDS_R21  # noqa: E402
from trader_panel.data import PanelData, load_config  # noqa: E402

UTC = timezone.utc


def _write_test_universe(path: Path) -> Path:
    payload = {
        "schema": "universe/2",
        "is_fixture": False,
        "instruments": [
            {
                "instrument_id": "BIST:THYAO:EQUITY",
                "symbol": "THYAO",
                "provider_symbol": "THYAO",
                "asset_class": "equity",
                "instrument_type": "bist_equity",
                "exchange": "BIST",
                "quote_currency": "TRY",
                "exchange_timezone": "Europe/Istanbul",
                "calendar_id": "BIST_EQUITY",
                "tick_size": 0.05,
                "lot_size": 1.0,
                "minimum_quantity": 1.0,
                "contract_multiplier": 1.0,
                "shortable": False,
                "has_funding": False,
                "trading_session": "BIST_CONTINUOUS",
                "benchmark_id": "XU030",
                "sector": "Transportation",
                "active": True,
                "is_fixture": False,
            },
            {
                "instrument_id": "BINANCE:BTCUSDT:SPOT",
                "symbol": "BTC/USDT",
                "provider_symbol": "BTCUSDT",
                "asset_class": "crypto",
                "instrument_type": "crypto_spot",
                "exchange": "BINANCE",
                "quote_currency": "USDT",
                "exchange_timezone": "UTC",
                "calendar_id": "CRYPTO_24_7",
                "tick_size": 0.01,
                "lot_size": 0.001,
                "minimum_quantity": 0.001,
                "contract_multiplier": 1.0,
                "shortable": True,
                "has_funding": False,
                "trading_session": "CONTINUOUS_24_7",
                "benchmark_id": "BTC",
                "sector": "CRYPTO",
                "active": True,
                "is_fixture": False,
            },
            {
                "instrument_id": "NASDAQ:AAPL:EQUITY",
                "symbol": "AAPL",
                "provider_symbol": "AAPL",
                "asset_class": "equity",
                "instrument_type": "us_equity",
                "exchange": "NASDAQ",
                "quote_currency": "USD",
                "exchange_timezone": "America/New_York",
                "calendar_id": "US_EQUITY",
                "tick_size": 0.01,
                "lot_size": 1.0,
                "minimum_quantity": 1.0,
                "contract_multiplier": 1.0,
                "shortable": True,
                "has_funding": False,
                "trading_session": "US_RTH",
                "benchmark_id": "SPX",
                "sector": "Technology",
                "active": True,
                "is_fixture": False,
            },
        ],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def _gen_tf_series(
    instrument_id: str,
    *,
    tf: str,
    step: timedelta,
    start: datetime,
    count: int,
    currency: str,
    base_price: float,
) -> list[MarketBar]:
    """< 2026-05-01 tarihli, trend + geri çekilme + kırılım döngülü deterministik mum serisi."""
    out: list[MarketBar] = []
    price = base_price
    for i in range(count):
        open_ts = start + step * i
        close_ts = open_ts + step
        if close_ts >= SWING_HOLDOUT_START:
            break
        cyc = i % 36
        if cyc < 10:
            drift = -0.32
        elif cyc < 18:
            drift = 0.92
        elif cyc < 28:
            drift = 0.25
        else:
            drift = 0.42 * math.sin(i / 5.0)
        o = price
        c = max(12.0, o + drift + 0.20 * math.sin(i / 3.0))
        wick = 0.70 if cyc not in (9, 10, 11) else 0.18
        h = max(o, c) + wick + (0.65 if cyc in (12, 13, 14) else 0.05)
        l = min(o, c) - wick - (0.40 if cyc in (8, 9) else 0.05)
        vol = 700.0 + (2300.0 if cyc in (11, 12, 13, 14) else 85.0 * (i % 5))
        out.append(
            MarketBar(
                instrument_id=instrument_id,
                provider="synthetic",
                timeframe=tf,
                open_ts=open_ts,
                close_ts=close_ts,
                available_ts=close_ts,
                open=round(o, 4),
                high=round(h, 4),
                low=round(l, 4),
                close=round(c, 4),
                volume=vol,
                currency=currency,
            )
        )
        price = c
    return out


def _build_synthetic_multi_market_db(tmp_path: Path) -> tuple[Path, Path]:
    uni_path = _write_test_universe(tmp_path / "universe.json")
    db_path = tmp_path / "bars.sqlite"
    db = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    start_crypto = datetime(2026, 3, 5, 0, 0, tzinfo=UTC)
    start_daily = datetime(2025, 5, 5, 0, 0, tzinfo=UTC)
    try:
        # Kripto: 4h, 1d, 1w (ve 15dk gecikme testi için isteğe bağlı 1h)
        db.upsert_bars(
            _gen_tf_series("BINANCE:BTCUSDT:SPOT", tf="4h", step=timedelta(hours=4), start=start_crypto, count=340, currency="USDT", base_price=100.0)
        )
        db.upsert_bars(
            _gen_tf_series("BINANCE:BTCUSDT:SPOT", tf="1d", step=timedelta(days=1), start=start_daily, count=360, currency="USDT", base_price=80.0)
        )
        db.upsert_bars(
            _gen_tf_series("BINANCE:BTCUSDT:SPOT", tf="1w", step=timedelta(days=7), start=start_daily - timedelta(days=490), count=120, currency="USDT", base_price=50.0)
        )

        # BIST: 1d + 1w
        db.upsert_bars(
            _gen_tf_series("BIST:THYAO:EQUITY", tf="1d", step=timedelta(days=1), start=start_daily, count=360, currency="TRY", base_price=200.0)
        )
        db.upsert_bars(
            _gen_tf_series("BIST:THYAO:EQUITY", tf="1w", step=timedelta(days=7), start=start_daily - timedelta(days=490), count=120, currency="TRY", base_price=140.0)
        )

        # ABD: 1d + 1w
        db.upsert_bars(
            _gen_tf_series("NASDAQ:AAPL:EQUITY", tf="1d", step=timedelta(days=1), start=start_daily, count=360, currency="USD", base_price=150.0)
        )
        db.upsert_bars(
            _gen_tf_series("NASDAQ:AAPL:EQUITY", tf="1w", step=timedelta(days=7), start=start_daily - timedelta(days=490), count=120, currency="USD", base_price=110.0)
        )
    finally:
        db.close()
    return uni_path, db_path


def _write_synthetic_ml1_model(path: Path) -> Path:
    cols = ["F01", "F02", "F03", "F07", "F07__is_missing"]
    model = {
        "schema": "ml1_l2_logistic/1",
        "trained": True,
        "holdout_lock_cutoff_utc": "2026-05-01T00:00:00Z",
        "intercept": 0.15,
        "feature_columns": cols,
        "weights": [0.45, 0.10, -0.20, 0.30, -0.05],
        "standardizer": {
            "F01": {"median": 0.5, "mean": 0.5, "std": 1.0, "scale": 1.0, "has_missing_indicator": False},
            "F02": {"median": 5.0, "mean": 5.0, "std": 4.0, "scale": 4.0, "has_missing_indicator": False},
            "F03": {"median": 0.3, "mean": 0.3, "std": 0.8, "scale": 0.8, "has_missing_indicator": False},
            "F07": {"median": 0.2, "mean": 0.2, "std": 0.5, "scale": 0.5, "has_missing_indicator": True},
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(model), encoding="utf-8")
    return path


def _setup_panel_env(root: Path, run_now: datetime) -> Path:
    (root / "config").mkdir(parents=True, exist_ok=True)
    (root / "shared").mkdir(parents=True, exist_ok=True)
    (root / "var" / "learner").mkdir(parents=True, exist_ok=True)
    (root / "config" / "engine.base.json").write_text(json.dumps({"wallet_start": 2000.0}), encoding="utf-8")
    (root / "config" / "engine.paper.json").write_text(
        json.dumps({"ml1": {"aktif": True}, "max_positions": 50}),
        encoding="utf-8",
    )
    panel_cfg = root / "config" / "panel.json"
    panel_cfg.write_text(
        json.dumps(
            {
                "schema": "panel/1",
                "host": "127.0.0.1",
                "port": 8787,
                "status_path": "var/learner/status.json",
                "ledger_path": "var/learner/ledger.sqlite",
                "budget_config": "",
                "health_state": "",
                "kill_file": "shared/KILL",
                "engine_config": "config/engine.base.json",
            }
        ),
        encoding="utf-8",
    )
    return panel_cfg


def test_paper_runner_e2e_outputs_pano_a_and_bist_dual_currency(tmp_path: Path) -> None:
    uni_path, db_path = _build_synthetic_multi_market_db(tmp_path)
    model_path = _write_synthetic_ml1_model(tmp_path / "model_32.json")
    out_dir = tmp_path / "var" / "learner"
    run_now = datetime(2026, 4, 30, 18, 0, tzinfo=UTC)
    panel_cfg = _setup_panel_env(tmp_path, run_now)

    summary = hpr.run_paper_runner(
        universe_path=uni_path,
        paper_strategies_path=REPO / "config" / "paper_strategies.json",
        bars_db_path=db_path,
        out_dir=out_dir,
        ml1_model_path=model_path,
        usdtry=36.5,
        equity_start=2000.0,
        scan_bars=120,
        entry_delay_min=0,
        now_override=run_now,
    )

    assert summary["live_execution_disabled"] is True
    assert summary["holdout_cutoff_utc"] == "2026-05-01T00:00:00Z"
    assert summary["instruments_scanned"] == 3
    assert summary["ml1_model_loaded"] is True
    assert summary["main"]["decisions"] > 0
    assert summary["shadow"]["total"] > 0
    assert summary["hidden_archive"]["total"] > 0

    # Zorunlu çıktı dosyaları oluşmuş olmalı
    status_path = out_dir / "status.json"
    ledger_path = out_dir / "ledger.sqlite"
    ozet_path = out_dir / "olcum" / "ozet.json"
    durum_path = out_dir / "ml1_ogren" / "durum.json"
    shadow_db_path = out_dir / "shadow_trades.sqlite"
    hidden_db_path = out_dir / "hidden_archive.sqlite"
    notif_path = out_dir / "notifications_main.jsonl"

    for p in (status_path, ledger_path, ozet_path, durum_path, shadow_db_path, hidden_db_path, notif_path):
        assert p.exists(), f"Eksik çıktı dosyası: {p}"

    # Pano A hatasız okumalı: PanelData.pano("learner"), golge_view, ml1_view
    pd_obj = PanelData(load_config(panel_cfg), clock=lambda: run_now)
    pano = pd_obj.pano("learner")
    assert pano["ok"] is True
    assert pano["bot_durum"] == "live"
    assert pano["golge"] is not None
    assert pano["golge"]["bayat"] is False
    assert len(pano["golge"]["satirlar"]) >= 12
    assert pano["ml1"] is not None
    assert pano["ml1"]["durum"]["renk"] in ("yesil", "sari")
    assert pano["ml1"]["eleme"]["7g"]["puanlanan"] >= 0

    ozet_raw = json.loads(ozet_path.read_text(encoding="utf-8"))
    durum_raw = json.loads(durum_path.read_text(encoding="utf-8"))
    golge_v = PP.golge_view(ozet_raw, durum_raw, run_now)
    assert golge_v["bayat"] is False
    assert len(golge_v["satirlar"]) == len(ozet_raw["olcumler"])

    ctx = PP.Ctx(str(ledger_path), "learner")
    ml1_v = PP.ml1_view(ctx, run_now, aktif=True, ogr_durum=durum_raw)
    assert ml1_v["ogr"]["asama"] == "suzme"
    assert ml1_v["durum"]["renk"] in ("yesil", "sari")

    # Kripto risk %0.5, ABD/BIST %1.0 ve ML1 skor kontrolü
    crypto_risks = [d.size_risk_amount for d in ctx.decisions if d.final_action == "entered" and d.pair == "BTC/USDT"]
    other_risks = [d.size_risk_amount for d in ctx.decisions if d.final_action == "entered" and d.pair in ("AAPL/USD", "THYAO/TRY")]
    assert len(crypto_risks) > 0
    assert len(other_risks) > 0
    # Başlangıç kasasına yakın oransal kontrol (kasa değişimi içinde %0.5 vs %1.0 ayrımı net olmalı)
    assert max(crypto_risks) < min(other_risks)
    for d in ctx.decisions:
        assert d.bar_close_ts < SWING_HOLDOUT_START
        assert d.features.get("ml1_skor") is not None
        assert 0.0 <= float(d.features["ml1_skor"]) <= 1.0

    # BIST dual currency (usdtry=36.5 -> pnl_usd dolu)
    bist_decs = [d for d in ctx.decisions if d.pair == "THYAO/TRY" and d.final_action == "entered"]
    assert len(bist_decs) > 0
    assert any(d.features.get("usdtry_rate") == 36.5 for d in bist_decs)

    # Gizli arşiv yalnızca hidden_archive.sqlite içinde ve bildirim üretmez
    notifs = [json.loads(ln) for ln in notif_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(notifs) == summary["main"]["notifications"]
    hidden_set = set(summary["hidden_archive"]["strategies"])
    shadow_set = set(summary["shadow"]["strategies"])
    for n in notifs:
        assert not (set(n["short_strategy_ids"]) & hidden_set)
        assert not (set(n["short_strategy_ids"]) & shadow_set)
        assert n["payload"]["dry_run"] is True
        assert n["payload"]["sent_over_network"] is False

    con_hid = sqlite3.connect(str(hidden_db_path))
    try:
        hid_rows = con_hid.execute("SELECT short_strategy_id, net_r, pnl_try, pnl_usd, usdtry_rate FROM hidden_archive_trades").fetchall()
        assert len(hid_rows) == summary["hidden_archive"]["total"]
        assert all(r[0] in hidden_set for r in hid_rows)
        bist_hid = [r for r in hid_rows if r[2] is not None]
        if bist_hid:
            assert all(r[3] is not None and r[4] == 36.5 for r in bist_hid)
    finally:
        con_hid.close()

    # Aynı veride usdtry verilmezse BIST USD karşılığı None olmalı (sahte kur yok)
    out_dir_nofx = tmp_path / "var" / "learner_nofx"
    hpr.run_paper_runner(
        universe_path=uni_path,
        paper_strategies_path=REPO / "config" / "paper_strategies.json",
        bars_db_path=db_path,
        out_dir=out_dir_nofx,
        usdtry=None,
        scan_bars=120,
        entry_delay_min=0,
        now_override=run_now,
    )
    con_hid_nofx = sqlite3.connect(str(out_dir_nofx / "hidden_archive.sqlite"))
    try:
        nofx_bist = con_hid_nofx.execute(
            "SELECT pnl_try, pnl_usd, net_r_usd, usdtry_rate FROM hidden_archive_trades WHERE market='bist' AND status='closed'"
        ).fetchall()
        assert len(nofx_bist) > 0
        for pnl_try, pnl_usd, net_r_usd, rate in nofx_bist:
            assert pnl_try is not None
            assert pnl_usd is None and net_r_usd is None and rate is None
    finally:
        con_hid_nofx.close()

    # Idempotent tekrar çalıştırma hatasız olmalı
    summary_rerun = hpr.run_paper_runner(
        universe_path=uni_path,
        paper_strategies_path=REPO / "config" / "paper_strategies.json",
        bars_db_path=db_path,
        out_dir=out_dir,
        ml1_model_path=model_path,
        usdtry=36.5,
        scan_bars=120,
        entry_delay_min=0,
        now_override=run_now,
    )
    assert summary_rerun["main"]["decisions"] == summary["main"]["decisions"]


def test_rules_min_stop_late_entry_one_pos_and_merge_notifications(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # 1. Doğrudan kural fonksiyonu doğrulaması: 0.25 ATR altı stop reddi & drift > 0.25 geç giriş reddi
    bad_stop = hpr.check_entry_rules(
        direction="long",
        entry_price=100.0,
        initial_stop=99.80,  # 0.20 ATR < 0.25 ATR
        entry_atr=1.0,
        delayed_price=100.0,
        path_low=99.9,
        path_high=100.1,
        min_risk_atr=0.25,
        late_entry_max_drift_atr=0.25,
    )
    assert bad_stop["ok"] is False
    assert bad_stop["status"] == "min_risk_rejected"

    late_sig = hpr.check_entry_rules(
        direction="long",
        entry_price=100.0,
        initial_stop=98.5,  # 1.5 ATR >= 0.25 ATR
        entry_atr=1.0,
        delayed_price=100.35,  # 0.35 ATR > 0.25 ATR
        path_low=99.9,
        path_high=100.4,
        min_risk_atr=0.25,
        late_entry_max_drift_atr=0.25,
    )
    assert late_sig["ok"] is False
    assert late_sig["status"] == "late_entry_rejected"

    # 2. Tam akışta: aynı barda 2 ana strateji birleşimi, açık pozisyonda 2. pozisyon engeli, <0.25 ATR ve drift > 0.25 reddi
    uni_path = tmp_path / "uni_single.json"
    uni_data = {
        "schema": "universe/2",
        "is_fixture": False,
        "instruments": [
            {
                "instrument_id": "BINANCE:BTCUSDT:SPOT",
                "symbol": "BTC/USDT",
                "provider_symbol": "BTCUSDT",
                "asset_class": "crypto",
                "instrument_type": "crypto_spot",
                "exchange": "BINANCE",
                "quote_currency": "USDT",
                "exchange_timezone": "UTC",
                "calendar_id": "CRYPTO_24_7",
                "tick_size": 0.01,
                "lot_size": 0.001,
                "minimum_quantity": 0.001,
                "contract_multiplier": 1.0,
                "shortable": True,
                "has_funding": False,
                "trading_session": "CONTINUOUS_24_7",
                "benchmark_id": "BTC",
                "sector": "CRYPTO",
                "active": True,
                "is_fixture": False,
            }
        ],
    }
    uni_path.write_text(json.dumps(uni_data), encoding="utf-8")

    db_path = tmp_path / "bars.sqlite"
    db = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    start = datetime(2025, 11, 1, 0, 0, tzinfo=UTC)
    bars_4h = _gen_tf_series("BINANCE:BTCUSDT:SPOT", tf="4h", step=timedelta(hours=4), start=start, count=260, currency="USDT", base_price=100.0)
    # Bar 235'te bar 236 açılışında yüksek sıçrama yarat (+1.5 birim -> > 0.25 ATR geç giriş testi)
    b235 = bars_4h[235]
    b236 = bars_4h[236]
    bars_4h[236] = MarketBar(
        instrument_id=b236.instrument_id,
        provider=b236.provider,
        timeframe=b236.timeframe,
        open_ts=b236.open_ts,
        close_ts=b236.close_ts,
        available_ts=b236.available_ts,
        open=b235.close + 2.5,
        high=max(b236.high, b235.close + 3.0),
        low=b236.low,
        close=b236.close,
        volume=b236.volume,
        currency=b236.currency,
    )
    bars_1d = _gen_tf_series("BINANCE:BTCUSDT:SPOT", tf="1d", step=timedelta(days=1), start=start - timedelta(days=200), count=280, currency="USDT", base_price=90.0)
    try:
        db.upsert_bars(bars_4h)
        db.upsert_bars(bars_1d)
    finally:
        db.close()

    def _fake_scan(**kwargs):
        b220 = bars_4h[220]
        b235_ref = bars_4h[235]
        b250 = bars_4h[250]
        b255 = bars_4h[255]
        # 1) Bar 220: C10 ve C16 aynı barda -> 1 pozisyon + 1 birleşik bildirim
        # 2) Bar 235: C14 -> next bar open +2.5 sıçradığı için late_entry_rejected
        # 3) Bar 250: C20 -> stop mesafesi 0.1 ATR (<0.25 ATR) -> min_risk_rejected
        # 4) Bar 255: C08 -> Bar 250 reddedilip 220 kapanmış/veya açıksa: 220'de stopu çok aşağı koyalım ki 259'a kadar açık kalsın -> 255 one_position_per_instrument engeline takılsın!
        return [
            {
                "signal_id": "C10|BTC|4h|220|long",
                "bar_index": 220,
                "instrument_id": "BINANCE:BTCUSDT:SPOT",
                "strategy_id": "C10_KELTNER_BO",
                "short_strategy_id": "C10",
                "timeframe": "4h",
                "direction": "long",
                "decision_ts": b220.close_ts,
                "entry_price": b220.close,
                "initial_stop": 1.0,  # EX-D/kırılım olmazsa açık kalsın veya HL altıysa kapanabilir; alttaki testte açık tutmak için stopu 1.0 yapıyoruz
                "entry_atr": 2.0,
            },
            {
                "signal_id": "C16|BTC|4h|220|long",
                "bar_index": 220,
                "instrument_id": "BINANCE:BTCUSDT:SPOT",
                "strategy_id": "C16_120BAR_HIGH_PROX_BO",
                "short_strategy_id": "C16",
                "timeframe": "4h",
                "direction": "long",
                "decision_ts": b220.close_ts,
                "entry_price": b220.close,
                "initial_stop": 1.0,
                "entry_atr": 2.0,
            },
            {
                "signal_id": "C14|BTC|4h|235|long",
                "bar_index": 235,
                "instrument_id": "BINANCE:BTCUSDT:SPOT",
                "strategy_id": "C14_VCP_MINERVINI",
                "short_strategy_id": "C14",
                "timeframe": "4h",
                "direction": "long",
                "decision_ts": b235_ref.close_ts,
                "entry_price": b235_ref.close,
                "initial_stop": b235_ref.close - 3.0,
                "entry_atr": 2.0,
            },
            {
                "signal_id": "C20|BTC|4h|250|long",
                "bar_index": 250,
                "instrument_id": "BINANCE:BTCUSDT:SPOT",
                "strategy_id": "C20_MFI_TREND_PB",
                "short_strategy_id": "C20",
                "timeframe": "4h",
                "direction": "long",
                "decision_ts": b250.close_ts,
                "entry_price": b250.close,
                "initial_stop": b250.close - 0.1,  # 0.05 ATR < 0.25 ATR
                "entry_atr": 2.0,
            },
            {
                "signal_id": "C08|BTC|4h|255|long",
                "bar_index": 255,
                "instrument_id": "BINANCE:BTCUSDT:SPOT",
                "strategy_id": "C08_MACD_ZERO_PB",
                "short_strategy_id": "C08",
                "timeframe": "4h",
                "direction": "long",
                "decision_ts": b255.close_ts,
                "entry_price": b255.close,
                "initial_stop": b255.close - 3.0,
                "entry_atr": 2.0,
            },
        ]

    monkeypatch.setattr(hpr, "_scan_instrument_signals", _fake_scan)
    # Bar 220'de EX-D ile kapanmasın diye C10'un crypto çıkışını EX-B veya EX-D'de HL'nin üstünde tutalım
    # (sentetik seri yükseldiği için C10 EX-D ile kapanırsa diye bar 255 öncesi exit'i açık kalacak şekilde hl'yi None bırakalım)
    monkeypatch.setattr(hpr, "_causal_pivot_series", lambda pivots, length, n=3: [None] * length)

    out_dir = tmp_path / "var" / "learner"
    run_now = datetime(2026, 4, 30, 12, 0, tzinfo=UTC)
    summary = hpr.run_paper_runner(
        universe_path=uni_path,
        paper_strategies_path=REPO / "config" / "paper_strategies.json",
        bars_db_path=db_path,
        out_dir=out_dir,
        equity_start=2000.0,
        scan_bars=100,
        entry_delay_min=0,
        now_override=run_now,
    )

    # Kripto %0.5 risk + tek pozisyon + 1 birleşik bildirim + 0.25 ATR ret + late_entry_rejected doğrulamaları
    led = L.open_ledger(str(out_dir / "ledger.sqlite"), "learner", read_only=True, migrate=False)
    try:
        decs = led.list_decisions()
        open_tr = led.list_open_trades()
        closed_tr = led.list_closed_trades()
    finally:
        led.close()

    assert len(open_tr) + len(closed_tr) == 1
    entered = [d for d in decs if d.final_action == "entered"]
    assert len(entered) == 1
    assert entered[0].size_risk_amount == pytest.approx(2000.0 * 0.005, rel=1e-6)

    by_setup = {d.setup: d for d in decs}
    assert by_setup["C10"].final_action == "entered"
    assert by_setup["C16"].final_action == "skipped"
    assert by_setup["C16"].features.get("same_bar_merged") is True
    assert by_setup["C14"].final_action == "skipped"
    assert by_setup["C14"].veto_reason == "late_entry_rejected"
    assert by_setup["C14"].features.get("late_entry_rejected") is True
    assert by_setup["C20"].final_action == "skipped"
    assert by_setup["C20"].skip_reason == "stop_width"
    assert by_setup["C08"].final_action == "skipped"
    assert by_setup["C08"].skip_reason == "max_positions"
    assert by_setup["C08"].veto_reason == "one_position_per_instrument"

    notifs = [json.loads(ln) for ln in (out_dir / "notifications_main.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(notifs) == 1
    assert notifs[0]["merged_count"] == 2
    assert notifs[0]["relation"] == "CONFLUENCE_SAME_DIR"
    assert set(notifs[0]["short_strategy_ids"]) == {"C10", "C16"}
    assert summary["rules"]["late_entry_rejected_count"] >= 1
    assert summary["rules"]["min_risk_rejected_count"] >= 1


def test_holdout_lock_live_guard_and_dry_run(tmp_path: Path) -> None:
    uni_path, db_path = _build_synthetic_multi_market_db(tmp_path)

    # DB'ye holdout (>= 2026-05-01) mumları ham SQLite ile ekle ve kesinlikle reddedildiğini/atlanıp sızmadığını doğrula
    con = sqlite3.connect(str(db_path))
    try:
        for tf, step_h in (("4h", 4), ("1d", 24), ("1w", 168)):
            for k in range(30):
                ots = SWING_HOLDOUT_START + timedelta(hours=k * step_h)
                cts = ots + timedelta(hours=step_h)
                con.execute(
                    """
                    INSERT OR REPLACE INTO market_bars (
                        instrument_id, timeframe, open_ts, close_ts, available_ts, provider,
                        open, high, low, close, volume, currency, adjustment_type, is_complete, quality_flags
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "BINANCE:BTCUSDT:SPOT",
                        tf,
                        ots.isoformat(),
                        cts.isoformat(),
                        cts.isoformat(),
                        "synthetic",
                        250.0 + k,
                        255.0 + k,
                        248.0 + k,
                        253.0 + k,
                        5000.0,
                        "USDT",
                        "raw",
                        1,
                        "[]",
                    ),
                )
        con.commit()
    finally:
        con.close()

    # 1. Canlı / testnet mod kilidi korunmalı
    for bad_mode in ("live", "testnet"):
        with pytest.raises(LiveExecutionDisabledError):
            hpr.run_paper_runner(
                universe_path=uni_path,
                paper_strategies_path=REPO / "config" / "paper_strategies.json",
                bars_db_path=db_path,
                out_dir=tmp_path / "blocked",
                mode=bad_mode,
            )

    # 2. --dry-run diske hiçbir dosya yazmamalı
    dry_dir = tmp_path / "dry_out"
    dry_summary = hpr.run_paper_runner(
        universe_path=uni_path,
        paper_strategies_path=REPO / "config" / "paper_strategies.json",
        bars_db_path=db_path,
        out_dir=dry_dir,
        max_instruments=2,
        dry_run=True,
    )
    assert dry_summary["dry_run"] is True
    assert dry_summary["instruments_scanned"] == 2
    assert not dry_dir.exists()

    # 3. Normal çalıştırmada hiçbir kayıt >= 2026-05-01 tarihine taşmamalı
    out_dir = tmp_path / "var" / "learner"
    hpr.run_paper_runner(
        universe_path=uni_path,
        paper_strategies_path=REPO / "config" / "paper_strategies.json",
        bars_db_path=db_path,
        out_dir=out_dir,
        scan_bars=100,
        entry_delay_min=0,
    )
    led = L.open_ledger(str(out_dir / "ledger.sqlite"), "learner", read_only=True, migrate=False)
    try:
        for d in led.list_decisions():
            assert d.bar_close_ts < SWING_HOLDOUT_START
        for t in led.list_closed_trades() + led.list_open_trades():
            assert t.entry_ts < SWING_HOLDOUT_START
            if t.exit_ts is not None:
                assert t.exit_ts < SWING_HOLDOUT_START
    finally:
        led.close()

    for db_file, tbl in ((out_dir / "shadow_trades.sqlite", "shadow_trades"), (out_dir / "hidden_archive.sqlite", "hidden_archive_trades")):
        c2 = sqlite3.connect(str(db_file))
        try:
            for d_ts, e_ts, x_ts in c2.execute(f"SELECT decision_ts, entry_ts, exit_ts FROM {tbl}").fetchall():
                assert hpr._parse_ts(d_ts) < SWING_HOLDOUT_START
                if e_ts is not None:
                    assert hpr._parse_ts(e_ts) < SWING_HOLDOUT_START
                if x_ts is not None:
                    assert hpr._parse_ts(x_ts) < SWING_HOLDOUT_START
        finally:
            c2.close()
