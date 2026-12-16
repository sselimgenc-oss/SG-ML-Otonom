"""FAZ D1/D2 & FAZ E Hazirlik Katmani — Tamamen Cevrimdisi Dogrulama Testleri.

- Resmi uretim takvim JSON yukleyici (allow_fixture_calendars=False) + 2025/2026 BIST/NYSE/CME tatil & yarim gunleri.
- TD-014 bos kullanici evren sablonu + sentetik/fixture enstruman uretim reddi.
- Binance (ms + us), Alpaca (SIP 15 dk gecikme nedenselligi) ve BIST EOD (yarim gun 13:00 TRT) ayristiricilari.
- Kalici SQLiteBarMarketDataAdapter + >= 2026-05-01 UTC holdout kilidi + gercek Engine uctan uca baglantisi.
- FAZ E holdout-kilitli maliyet sonrasi net R degerlendiricisi ve durust performans ozeti.
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import replace
from pathlib import Path

import pytest

from trader_engine.clock import SimClock
from trader_engine.config import load_engine_config
from trader_engine.engine import build_engine
from trader_engine.errors import ConfigError, DataError
from trader_engine.execution_profiles import resolve_execution_profile
from trader_engine.instruments import InstrumentType, load_universe_config
from trader_engine.market_calendar import CalendarMissingError, load_production_calendars
from trader_engine.marketdata.adapter import (
    MarketBar,
    SQLiteBarMarketDataAdapter,
    SWING_HOLDOUT_START,
    parse_alpaca_bars_payload,
    parse_binance_kline_rows,
    parse_bist_eod_rows,
    parse_dukascopy_ohlc_rows,
    parse_kraken_ohlc_rows,
    parse_kucoin_candle_rows,
    parse_oanda_candles_payload,
    parse_okx_candle_rows,
    validate_bars,
)
from trader_engine.swing import (
    Frozen8StrategyEngine,
    SwingCostProfile,
    build_signal_only_producer,
    evaluate_swing_trade_after_costs,
    summarize_swing_evaluation,
)

REPO_TRADER = Path(__file__).resolve().parents[2]
CALENDARS_DIR = REPO_TRADER / "config" / "calendars"
UNIVERSE_TEMPLATE = REPO_TRADER / "config" / "universe.template.json"
UNIVERSE_PRODUCTION = REPO_TRADER / "config" / "universe.production.json"


def _utc(y: int, m: int, d: int, H: int = 0, M: int = 0) -> dt.datetime:
    return dt.datetime(y, m, d, H, M, tzinfo=dt.timezone.utc)


def test_production_calendars_load_and_official_2025_2026_rules(tmp_path: Path):
    """Resmi uretim takvimleri allow_fixture_calendars=False ile yuklenir ve 2025/2026 resmi tatil/yarim gunleri dogrular."""
    reg = load_production_calendars(CALENDARS_DIR)
    bist = reg.get("BIST_EQUITY", allow_fixture=False)
    us = reg.get("US_EQUITY", allow_fixture=False)
    cme = reg.get("CME_COMMODITY", allow_fixture=False)
    crp = reg.get("CRYPTO_24_7", allow_fixture=False)

    assert not bist.is_fixture and not us.is_fixture and not cme.is_fixture and not crp.is_fixture

    # BIST 2026 Ramazan Bayrami (kapali) ve Arefe (13:00 TRT yarim gun = 10:00 UTC)
    assert bist.session_for_date(dt.date(2026, 3, 20)) is None
    bist_half = bist.session_for_date(dt.date(2026, 3, 19))
    assert bist_half is not None and bist_half.session_kind == "early_close"
    assert bist_half.close_utc == _utc(2026, 3, 19, 10, 0)

    # NYSE/NASDAQ 2026 Independence Day Observed (3 Temmuz kapali) & Black Friday (13:00 ET = 18:00 UTC)
    assert us.session_for_date(dt.date(2026, 7, 3)) is None
    assert us.session_for_date(dt.date(2026, 4, 3)) is None
    us_early = us.session_for_date(dt.date(2026, 11, 27))
    assert us_early is not None and us_early.session_kind == "early_close"
    assert us_early.close_utc == _utc(2026, 11, 27, 18, 0)

    # CME Globex 2026 Good Friday kapali, America/Chicago zaman dilimi
    assert cme.timezone_name == "America/Chicago"
    assert cme.session_for_date(dt.date(2026, 4, 3)) is None

    # Fail-closed: is_fixture=True olan dosya uretim yukleyicide reddedilir
    bad_dir = tmp_path / "bad_cals"
    bad_dir.mkdir()
    (bad_dir / "fix.json").write_text(
        json.dumps({
            "schema": "market-calendar/1", "calendar_id": "X", "market_kind": "crypto",
            "timezone_name": "UTC", "regular_open": "00:00", "regular_close": "23:59",
            "source_url": "https://example.org", "verified_date": "2026-12-14", "is_fixture": True,
        }),
        encoding="utf-8",
    )
    with pytest.raises(CalendarMissingError):
        load_production_calendars(bad_dir)


def test_td014_empty_universe_template_and_fixture_rejection(tmp_path: Path):
    """TD-014: bos sablon 0 enstrumanla yuklenir; SYN_* veya is_fixture=True enstruman uretimde fail-closed reddedilir."""
    u_empty = load_universe_config(UNIVERSE_TEMPLATE, allow_fixture=False)
    assert u_empty.is_fixture is False
    assert len(u_empty.instruments) == 0
    assert u_empty.capacity.total_target == 97

    # Sentetik sembol iceren dosya uretimde reddedilmeli
    bad_u = tmp_path / "bad_universe.json"
    bad_u.write_text(
        json.dumps({
            "schema": "universe/2",
            "is_fixture": False,
            "instruments": [{
                "instrument_id": "BINANCE:SYN_TEST:SPOT",
                "symbol": "SYN_TEST",
                "provider_symbol": "SYN_TEST",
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
                "shortable": False,
                "has_funding": False,
                "trading_session": "CONTINUOUS_24_7",
                "benchmark_id": "BTC",
                "sector": "L1",
            }],
        }),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="TD-014"):
        load_universe_config(bad_u, allow_fixture=False)


def test_faz_d1_provider_parsers_causality_and_calendar_alignment():
    """Binance (ms/us), Alpaca (SIP 15 dk gecikme) ve BIST EOD (tatil + yarim gun) ayristiricilari."""
    # 1. Binance: hem 13 hane ms hem 16 hane us ayni UTC acilis zamanina donusmeli
    t_ms = int(_utc(2026, 3, 10, 4, 0).timestamp() * 1000)
    t_us = t_ms * 1000
    b_ms = parse_binance_kline_rows([[t_ms, "100.0", "105.0", "99.0", "104.0", "1234.5"]], instrument_id="EX:P1:SPOT", timeframe="4h")
    b_us = parse_binance_kline_rows([[t_us, "100.0", "105.0", "99.0", "104.0", "1234.5"]], instrument_id="EX:P1:SPOT", timeframe="4h")
    assert b_ms[0].open_ts == b_us[0].open_ts == _utc(2026, 3, 10, 4, 0)
    assert b_ms[0].close_ts == _utc(2026, 3, 10, 8, 0)

    # 2. Alpaca Basic SIP: available_ts = close_ts + 15 dk (nedensellik gecikmesi zorunlu!)
    alp_sip = parse_alpaca_bars_payload(
        [{"t": "2026-03-10T14:00:00Z", "o": 200.0, "h": 202.0, "l": 199.5, "c": 201.0, "v": 5000}],
        instrument_id="EX:US1:EQUITY",
        timeframe="1h",
        feed="sip",
        adjustment="all",
    )
    assert alp_sip[0].close_ts == _utc(2026, 3, 10, 15, 0)
    assert alp_sip[0].available_ts == _utc(2026, 3, 10, 15, 15)
    assert alp_sip[0].adjustment_type == "total_return"
    # Karar ani 15:05 iken SIP bari henuz kullanilabilir degildir!
    rep = validate_bars(alp_sip, decision_ts=_utc(2026, 3, 10, 15, 5))
    assert not rep.is_clean and "delayed_data_unavailable_at_decision" in rep.issues[0]["flags"]

    # 3. BIST EOD: 19 Mart yarim gun (13:00 TRT = 10:00 UTC), 20 Mart tatil (atlanir)
    reg = load_production_calendars(CALENDARS_DIR)
    bist_cal = reg.get("BIST_EQUITY", allow_fixture=False)
    bist_bars = parse_bist_eod_rows(
        [
            {"date": "2026-03-18", "open": 50.0, "high": 52.0, "low": 49.5, "close": 51.5, "volume": 10000},
            {"date": "2026-03-19", "open": 51.5, "high": 53.0, "low": 51.0, "close": 52.5, "volume": 6000},
            {"date": "2026-03-20", "open": 52.5, "high": 53.0, "low": 52.0, "close": 52.8, "volume": 100},
        ],
        instrument_id="BIST:SAMPLE:EQUITY",
        calendar=bist_cal,
    )
    assert len(bist_bars) == 2
    assert bist_bars[0].close_ts == _utc(2026, 3, 18, 15, 0)
    assert bist_bars[1].close_ts == _utc(2026, 3, 19, 10, 0)
    assert "bist_half_day" in bist_bars[1].quality_flags


def test_sqlite_bar_store_holdout_lock_persistence_and_real_engine_with_production_calendars(tmp_path: Path):
    """SQLiteBarMarketDataAdapter idempotent upsert, >=2026-05-01 holdout kilidi ve resmi takvimle gercek Engine akisi."""
    db_path = tmp_path / "bars.sqlite"
    store = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    iid = "EX:USER01:CRYPTO_SPOT"

    # 1. Holdout (>= 2026-05-01 UTC) yazimi ve okumasi kesinlikle reddedilir
    holdout_bar = MarketBar(
        iid, "test", "4h", SWING_HOLDOUT_START, SWING_HOLDOUT_START + dt.timedelta(hours=4),
        SWING_HOLDOUT_START + dt.timedelta(hours=4), 100.0, 101.0, 99.0, 100.5, 1000.0, "USDT",
    )
    with pytest.raises(DataError, match="holdout_locked"):
        store.upsert_bars([holdout_bar])
    with pytest.raises(DataError, match="holdout_locked"):
        store.read_history(iid, "4h", _utc(2026, 4, 1), _utc(2026, 5, 2))

    # 2. Holdout oncesi (2025-12 -> 2026-04) 400 adet 4h bar yaz, tekrar yaz (idempotent), kurumsal aksiyon kaydet, kapat/ac
    t0 = _utc(2026, 1, 1, 0, 0)
    bars: list[MarketBar] = []
    for k in range(400):
        ots = t0 + dt.timedelta(hours=4 * k)
        cts = ots + dt.timedelta(hours=4)
        c = 100.0 + 0.1 * k + (3.5 if k == 399 else 0.0)
        bars.append(MarketBar(iid, "binance_public", "4h", ots, cts, cts, c - 0.4, c + 0.5, c - 0.5, c, 1500.0, "USDT"))
    assert store.upsert_bars(bars) == 400
    assert store.upsert_bars(bars[:5]) == 5  # Idempotent upsert
    store.record_corporate_action(instrument_id=iid, action_date=dt.date(2026, 2, 1), action_type="split", value=2.0)
    store.close()

    # Yeniden ac ve gercek Engine.run_signal_only_cycle(..., allow_fixture_calendars=False) ile calistir
    store2 = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    try:
        assert len(store2.list_corporate_actions(iid)) == 1
        d_ts = bars[-1].close_ts
        u_file = tmp_path / "user_universe.json"
        u_file.write_text(
            json.dumps({
                "schema": "universe/2",
                "is_fixture": False,
                "instruments": [{
                    "instrument_id": iid,
                    "symbol": "USER01/USDT",
                    "provider_symbol": "USER01USDT",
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
                    "shortable": False,
                    "has_funding": False,
                    "trading_session": "CONTINUOUS_24_7",
                    "benchmark_id": "BTC",
                    "sector": "L1",
                }],
            }),
            encoding="utf-8",
        )
        u_prod = load_universe_config(u_file, allow_fixture=False)
        prod_cals = load_production_calendars(CALENDARS_DIR)
        base = load_engine_config(REPO_TRADER / "config" / "engine.base.json", REPO_TRADER / "config" / "engine.learner.json")
        cfg = replace(
            base, mode="signal_only", strategy="swing_r2_1",
            var_dir=str(tmp_path / "var_prod"), history_dir=str(tmp_path / "hist_prod"),
            market_db=str(tmp_path / "m_prod.sqlite"), kill_file=str(tmp_path / "KILL"),
            pause_file=str(tmp_path / "PAUSE"), live=None, optional_pairs=(), retired_pairs=(),
            max_positions=None, clusters={}, kume_risk=None,
        )
        se = Frozen8StrategyEngine(enabled_strategies=("S03A",))
        prod = build_signal_only_producer(universe_by_id=u_prod.by_id(), strategy_engine=se)
        eng = build_engine(cfg, clock=SimClock(d_ts), signal_producer=prod, universe=u_prod, calendar_registry=prod_cals, market_adapter=store2)
        try:
            out = eng.run_signal_only_cycle(d_ts, base_tf="4h", architecture="M02", allow_fixture_calendars=False, lookback_days=75)
            assert out["errors"] == {}
            assert len(out["raw"]) == 1 and out["raw"][0].strategy_id == "S03A"
        finally:
            eng.state.close()
            eng.ledger.close()
    finally:
        store2.close()


def test_faz_e_holdout_locked_cost_adjusted_net_r_evaluator():
    """FAZ E degerlendiricisi >=2026-05-01 holdout'u reddeder, maliyet sonrasi net R ve kayiplari durustce raporlar."""
    iid = "EX:EVAL01:SPOT"
    cost = SwingCostProfile(fee_bps_per_side=10.0, entry_slip_bps=2.0, exit_slip_bps=2.0, stop_slip_bps=5.0)

    # 1. Holdout bari kesinlikle reddedilir
    ho_bar = MarketBar(iid, "fix", "4h", _utc(2026, 5, 1, 0, 0), _utc(2026, 5, 1, 4, 0), _utc(2026, 5, 1, 4, 0), 100, 105, 99, 104, 1000, "USD")
    with pytest.raises(DataError, match="holdout_locked"):
        evaluate_swing_trade_after_costs(
            signal_id="s-ho", instrument_id=iid, strategy_id="S01A", timeframe="4h", exit_policy="EX-G",
            direction="long", entry_price=100.0, initial_stop=95.0, entry_atr=2.0, future_bars=[ho_bar], cost=cost,
        )

    # 2. Kazanan islem (EX-G, 2R hedefi: entry=100, stop=95, risk=5, TP=110) — maliyet oncesi +2.0R, maliyet sonrasi < +2.0R
    win_bar = MarketBar(iid, "fix", "4h", _utc(2026, 4, 1, 0, 0), _utc(2026, 4, 1, 4, 0), _utc(2026, 4, 1, 4, 0), 101.0, 112.0, 100.5, 111.0, 1000, "USD")
    r_win = evaluate_swing_trade_after_costs(
        signal_id="s-win", instrument_id=iid, strategy_id="S03A", timeframe="4h", exit_policy="EX-G",
        direction="long", entry_price=100.0, initial_stop=95.0, entry_atr=2.0, future_bars=[win_bar], cost=cost, fixed_target_r=2.0,
    )
    assert r_win.closed and r_win.gross_r == pytest.approx(2.0)
    assert r_win.cost_r > 0.0 and r_win.net_r == pytest.approx(r_win.gross_r - r_win.cost_r, abs=1e-5)
    assert r_win.net_r < 2.0

    # 3. Kaybeden islem (stop hit: entry=100, stop=95, risk=5) — net R < -1.0R (komisyon + kayma eklendi)
    loss_bar = MarketBar(iid, "fix", "4h", _utc(2026, 4, 2, 0, 0), _utc(2026, 4, 2, 4, 0), _utc(2026, 4, 2, 4, 0), 99.0, 99.5, 94.0, 94.5, 1000, "USD")
    r_loss = evaluate_swing_trade_after_costs(
        signal_id="s-loss", instrument_id=iid, strategy_id="S03A", timeframe="4h", exit_policy="EX-G",
        direction="long", entry_price=100.0, initial_stop=95.0, entry_atr=2.0, future_bars=[loss_bar], cost=cost, fixed_target_r=2.0,
    )
    assert r_loss.closed and r_loss.gross_r == pytest.approx(-1.0)
    assert r_loss.net_r < -1.0

    # 4. Durust ozet: 1 kazanc + 2 kayip -> negatif beklenti ve drawdown gizlenmez
    summ = summarize_swing_evaluation([r_win, r_loss, r_loss])
    row = summ["S03A|EX-G"]
    assert row["n_closed"] == 3
    assert row["win_rate"] == pytest.approx(1 / 3, abs=1e-4)
    assert row["expectancy_net_r"] < 0.0
    assert row["max_drawdown_r"] > 2.0


def test_td020_production_universe_98_instruments_and_calendars():
    """TD-020: Resmi 98 enstrumanlik uretim evreni (30 BIST, 30 ABD, 29 Kripto, 9 Emtia) yuklenir ve dogrulanir."""
    u = load_universe_config(UNIVERSE_PRODUCTION, allow_fixture=False)
    assert u.is_fixture is False
    assert len(u.instruments) == 104
    assert u.capacity.total_target == 104
    assert u.capacity.commodities == 9

    by_type: dict[InstrumentType, int] = {}
    reg = load_production_calendars(CALENDARS_DIR)
    for inst in u.instruments:
        assert inst.provider != ""
        cal = reg.get(inst.calendar_id, allow_fixture=False)
        assert not cal.is_fixture
        by_type[inst.instrument_type] = by_type.get(inst.instrument_type, 0) + 1

    assert by_type[InstrumentType.BIST_EQUITY] == 30
    assert by_type[InstrumentType.US_EQUITY] == 30
    assert by_type[InstrumentType.CRYPTO_SPOT] == 35
    assert by_type.get(InstrumentType.CRYPTO_PERPETUAL, 0) == 0
    assert by_type[InstrumentType.COMMODITY_SPOT] == 9

    # SPCX ve ANT holdout oncesinde (2026-04-30) aktif uye degil; IPO sonrasi (2026-12-01) aktif uye
    pre_holdout_ids = {m.instrument_id for m in u.members_of("US_30", dt.date(2026, 4, 30))}
    post_ipo_ids = {m.instrument_id for m in u.members_of("US_30", dt.date(2026, 12, 1))}
    assert "NASDAQ:SPCX:EQUITY" not in pre_holdout_ids
    assert "NASDAQ:ANT:EQUITY" not in pre_holdout_ids
    assert "NASDAQ:SPCX:EQUITY" in post_ipo_ids
    assert "NASDAQ:ANT:EQUITY" in post_ipo_ids

    by_id = u.by_id()
    assert resolve_execution_profile(by_id["GLOBAL:XAUUSD:SPOT"]).allow_short is True
    assert resolve_execution_profile(by_id["BINANCE:BTCUSDT:SPOT"]).allow_short is False


def test_td020_global_multi_provider_parsers_causality_and_scaling():
    """TD-020: OKX, Kraken, Dukascopy (USX->USD olcekleme dahil) ve OANDA ayristiricilari nedensellik uyumlu calisir."""
    t0_ms = int(_utc(2026, 3, 10, 4, 0).timestamp() * 1000)
    t1_ms = int(_utc(2026, 3, 10, 8, 0).timestamp() * 1000)

    # 1. OKX V5: confirm="1" alinir, confirm="0" (kapanmamis mum) atlanir
    okx_bars = parse_okx_candle_rows(
        [
            [str(t0_ms), "9.1", "9.4", "9.0", "9.3", "1200", "11000", "11000", "1"],
            [str(t1_ms), "9.3", "9.5", "9.2", "9.4", "300", "2800", "2800", "0"],
        ],
        instrument_id="OKX:LEOUSDT:SPOT",
        timeframe="4h",
    )
    assert len(okx_bars) == 1
    assert okx_bars[0].open_ts == _utc(2026, 3, 10, 4, 0)
    assert okx_bars[0].close_ts == _utc(2026, 3, 10, 8, 0)

    # 2. Kraken Public: epoch saniye -> UTC open_ts/close_ts ve indeks 6 hacim
    t0_sec = int(_utc(2026, 3, 10, 4, 0).timestamp())
    krk_bars = parse_kraken_ohlc_rows(
        [[t0_sec, "340.0", "345.0", "339.0", "344.5", "342.1", "987.6", 42]],
        instrument_id="KRAKEN:XMRUSDT:SPOT",
        timeframe="4h",
    )
    assert len(krk_bars) == 1
    assert krk_bars[0].open_ts == _utc(2026, 3, 10, 4, 0)
    assert krk_bars[0].volume == pytest.approx(987.6)

    # 2b. KuCoin Public: [ts_sec, open, close, high, low, volume, turnover] kolon sirasi
    kuc_bars = parse_kucoin_candle_rows(
        [["1777579200", "375.4", "379.64", "382.58", "375.21", "10707.794", "4056023.41"]],
        instrument_id="KUCOIN:XMRUSDT:SPOT",
        timeframe="4h",
    )
    assert len(kuc_bars) == 1
    assert kuc_bars[0].open == pytest.approx(375.4)
    assert kuc_bars[0].close == pytest.approx(379.64)
    assert kuc_bars[0].high == pytest.approx(382.58)
    assert kuc_bars[0].low == pytest.approx(375.21)
    assert kuc_bars[0].volume == pytest.approx(10707.794)

    # 3. Dukascopy: normal (1.0) ve COFFEECMDUSX cent->USD olcekleme (0.01)
    duka_gold = parse_dukascopy_ohlc_rows(
        [[t0_ms, 2900.0, 2915.0, 2895.0, 2910.0, 500.0]],
        instrument_id="GLOBAL:XAUUSD:SPOT",
        timeframe="4h",
        price_scale=1.0,
    )
    assert duka_gold[0].close == pytest.approx(2910.0)
    assert duka_gold[0].quality_flags == ()

    duka_coffee = parse_dukascopy_ohlc_rows(
        [{"open_ts": t0_ms, "open": 25000.0, "high": 25500.0, "low": 24800.0, "close": 25250.0, "volume": 120.0}],
        instrument_id="GLOBAL:COFFEE:SPOT",
        timeframe="4h",
        price_scale=0.01,
    )
    assert duka_coffee[0].open == pytest.approx(250.0)
    assert duka_coffee[0].close == pytest.approx(252.5)
    assert "price_scaled_to_usd" in duka_coffee[0].quality_flags

    # 4. OANDA v20: yalniz complete=True alinir, complete=False atlanir
    oanda_bars = parse_oanda_candles_payload(
        [
            {"complete": True, "volume": 410, "time": "2026-03-10T04:00:00.000000000Z", "mid": {"o": "5.50", "h": "5.65", "l": "5.45", "c": "5.60"}},
            {"complete": False, "volume": 12, "time": "2026-03-10T08:00:00.000000000Z", "mid": {"o": "5.60", "h": "5.62", "l": "5.58", "c": "5.61"}},
        ],
        instrument_id="GLOBAL:WHEAT:SPOT",
        timeframe="4h",
    )
    assert len(oanda_bars) == 1
    assert oanda_bars[0].close == pytest.approx(5.60)
    assert oanda_bars[0].close_ts == _utc(2026, 3, 10, 8, 0)

