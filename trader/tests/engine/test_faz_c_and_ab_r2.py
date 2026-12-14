"""SG-ML-OTONOM — FAZ A+B R2 Finansal Denetim + FAZ C Tam Uygulama Test Matrisi (Bölüm 1, 3–9).

Çevrimdışı, ağ çağrısı içermez; gerçek Engine, build_engine, PaperBroker, Ledger, StateStore,
MultiMarketWindowedSource, MultiMarketPrecomputedSource, SignalOnlyPipeline, SignalStore ve
8 dondurulmuş R2.1 stratejisini (15 strateji-TF kombinasyonu) doğrular.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import time
from pathlib import Path

import pytest

from trader_core import ledger as L
from trader_core.filelock import peak_rss_mib
from trader_engine.brokers.paper import PaperBroker, PaperConfig
from trader_engine.clock import SimClock
from dataclasses import replace
from trader_engine.config import CostModel, EngineConfig, load_engine_config
from trader_engine.engine import build_engine
from trader_engine.execution_profiles import (
    CommodityContractSpec,
    CurrencyMismatchError,
    MultiCurrencyWalletBook,
)
from trader_engine.instruments import (
    AssetClass,
    InstrumentMetadata,
    InstrumentType,
    QuoteCurrency,
    UniverseCapacitySpec,
    UniverseSpec,
    build_test_fixture_universe,
    to_legacy_symbol_rules,
)
from trader_engine.market_calendar import build_fixture_calendars
from trader_engine.marketdata.adapter import MarketBar, OfflineFixtureMarketDataAdapter
from trader_engine.precomputed import MultiMarketPrecomputedSource
from trader_engine.state import StateStore
from trader_engine.strategy_runner import MultiMarketWindowedSource
from trader_engine.swing import (
    FEATURE_IDS_R21,
    FROZEN_8_SPECS,
    SUPPORTED_15_PAIRS,
    DarvasFSMState,
    Frozen8StrategyEngine,
    IndicatorCache,
    LearningRecordLedger,
    NotificationStage,
    RetestFSMState,
    bollinger_bands,
    build_r21_timestamps,
    build_signal_only_producer,
    compute_r21_features,
    confirmed_pivots,
    donchian_channel,
    evaluate_delay_grid,
    evaluate_exit_bar,
    evaluate_manual_entry_delay,
    format_dry_run_telegram,
    group_multi_strategy_signals,
    init_exit_state,
    is_actionable_entry_stage,
    step_darvas_fsm,
    step_retest_fsm,
    wilder_atr,
    wilder_rsi,
    adx_dmi,
)
from trader_engine.types import FundingPoint, MinuteBar, OrderRequest


def _utc(y: int, m: int, d: int, H: int = 0, M: int = 0) -> dt.datetime:
    return dt.datetime(y, m, d, H, M, tzinfo=dt.timezone.utc)


def _min_bar(ts: dt.datetime, o: float, h: float, l: float, c: float, pair: str = "SYN") -> MinuteBar:
    return MinuteBar(
        pair=pair, open_ts=ts, step_s=60,
        last_o=o, last_h=h, last_l=l, last_c=c,
        mark_o=o, mark_h=h, mark_l=l, mark_c=c,
    )


def _step_pb(pb: PaperBroker, clock: SimClock, ts: dt.datetime, bars: dict[str, MinuteBar]) -> None:
    clock.advance(int((ts - clock.now()).total_seconds()))
    pb.advance(bars, "fills")
    pb.advance(bars, "triggers")


def _mbar(
    iid: str, tf: str, open_ts: dt.datetime, minutes: int,
    o: float, h: float, l: float, c: float, v: float = 1000.0, cur: str = "USD",
) -> MarketBar:
    close_ts = open_ts + dt.timedelta(minutes=minutes)
    return MarketBar(
        instrument_id=iid, provider="fixture", timeframe=tf, open_ts=open_ts,
        close_ts=close_ts, available_ts=close_ts,
        open=o, high=h, low=l, close=c, volume=v,
        currency=cur, adjustment_type="none", is_complete=True, quality_flags=(),
    )


def _synth_trend_bars(
    iid: str, tf: str, n: int, *,
    start_ts: dt.datetime, step_min: int,
    direction: str = "up", base: float = 100.0, slope: float = 0.5, vol: float = 1000.0,
) -> list[MarketBar]:
    bars: list[MarketBar] = []
    for i in range(n):
        c = base + (slope * i if direction == "up" else -slope * i)
        o = c - (0.3 if direction == "up" else -0.3)
        h = max(o, c) + 0.5
        l = min(o, c) - 0.5
        bars.append(_mbar(iid, tf, start_ts + dt.timedelta(minutes=step_min * i), step_min, o, h, l, c, vol))
    return bars


# =============================================================================
# BÖLÜM 1 — AB-R2-01 (DÖVİZ İZOLASYONU) & AB-R2-02 (KOMİSYON VE MUHASEBE)
# =============================================================================


class TestABR2_FinancialAudit:
    def _cost(self, *, taker_fee: float = 0.0, slip_stop_bps: float = 0.0) -> CostModel:
        return CostModel(
            taker_fee=taker_fee, slip_entry_bps=0.0,
            slip_exit_bps=0.0, slip_stop_bps=slip_stop_bps,
        )

    def test_ab_r2_01_strict_currency_isolation_and_restart_persistence(self, tmp_path: Path):
        """TRY=123456, USD=23456, USDT=3456 ile aynı oturumda BIST/ABD/Kripto/Emtia izolasyonu + StateStore restart."""
        u = build_test_fixture_universe().by_id()
        thyao = u["BIST:THYAO:EQUITY"]
        aapl = u["NASDAQ:AAPL:EQUITY"]
        btc_perp = u["BINANCE:BTCUSDT:PERP"]
        gc_fut = u["CME:GC_FIXTURE:FUTURE"]
        metas = {"THYAO": thyao, "AAPL": aapl, "BTC/USDT": btc_perp, "GC": gc_fut}
        specs = {"GC": CommodityContractSpec(100.0, 0.1, 10.0, "2026-06-26", "back_adjusted")}

        # 1. Çoklu dövizli enstrümanlarda wallet_book olmadan PaperBroker reddedilir (fail-closed)
        with pytest.raises(CurrencyMismatchError):
            PaperBroker(
                PaperConfig(cost=self._cost(), mmr=0.005, wallet_start=100_000.0),
                rules_fn=lambda p: to_legacy_symbol_rules(metas[p]),
                funding_fn=lambda p, a, b: [],
                clock=SimClock(_utc(2026, 4, 1, 7, 0)),
                instrument_meta=metas,
                commodity_specs=specs,
                wallet_book=None,
            )

        # 2. Tamamen farklı başlangıç bakiyeleri: TRY=123456, USD=23456, USDT=3456
        book = MultiCurrencyWalletBook({"TRY": 123_456.0, "USD": 23_456.0, "USDT": 3_456.0})
        clock = SimClock(_utc(2026, 4, 1, 7, 0))
        pb = PaperBroker(
            PaperConfig(cost=self._cost(taker_fee=0.001), mmr=0.005, wallet_start=123_456.0),
            rules_fn=lambda p: to_legacy_symbol_rules(metas[p]),
            funding_fn=lambda p, a, b: [],
            clock=clock,
            instrument_meta=metas,
            commodity_specs=specs,
            wallet_book=book,
        )

        # İşlem 1: BIST THYAO (100 adet 300 -> 330 TRY; net +2937 TRY) — USD ve USDT DEĞİŞMEMELİ
        pb.prepare("THYAO", 1)
        assert pb.market_order(OrderRequest(client_id="t1", pair="THYAO", role="entry", order_side="buy", trigger_price=None, qty=100.0, reduce_only=False, leverage=1)).status == "accepted"
        _step_pb(pb, clock, _utc(2026, 4, 1, 7, 1), {"THYAO": _min_bar(_utc(2026, 4, 1, 7, 1), 300.0, 301.0, 299.0, 300.0)})
        assert pb.market_order(OrderRequest(client_id="t2", pair="THYAO", role="exit", order_side="sell", trigger_price=None, qty=100.0, reduce_only=True, leverage=None)).status == "accepted"
        _step_pb(pb, clock, _utc(2026, 4, 1, 7, 2), {"THYAO": _min_bar(_utc(2026, 4, 1, 7, 2), 330.0, 331.0, 329.0, 330.0)})
        assert book.wallet("TRY").balance == pytest.approx(123_456.0 + 2_937.0)
        assert book.wallet("USD").balance == pytest.approx(23_456.0)
        assert book.wallet("USDT").balance == pytest.approx(3_456.0)

        # İşlem 2: ABD AAPL (10 adet 200 -> 210 USD; net +95.90 USD) — TRY ve USDT DEĞİŞMEMELİ
        pb.prepare("AAPL", 1)
        assert pb.market_order(OrderRequest(client_id="a1", pair="AAPL", role="entry", order_side="buy", trigger_price=None, qty=10.0, reduce_only=False, leverage=1)).status == "accepted"
        _step_pb(pb, clock, _utc(2026, 4, 1, 13, 31), {"AAPL": _min_bar(_utc(2026, 4, 1, 13, 31), 200.0, 201.0, 199.0, 200.0)})
        assert pb.market_order(OrderRequest(client_id="a2", pair="AAPL", role="exit", order_side="sell", trigger_price=None, qty=10.0, reduce_only=True, leverage=None)).status == "accepted"
        _step_pb(pb, clock, _utc(2026, 4, 1, 13, 32), {"AAPL": _min_bar(_utc(2026, 4, 1, 13, 32), 210.0, 211.0, 209.0, 210.0)})
        assert book.wallet("TRY").balance == pytest.approx(126_393.0)
        assert book.wallet("USD").balance == pytest.approx(23_456.0 + 95.90)
        assert book.wallet("USDT").balance == pytest.approx(3_456.0)

        # İşlem 3: Kripto BTC/USDT (0.01 adet 100000 -> 105000 USDT; net +47.95 USDT) — TRY ve USD DEĞİŞMEMELİ
        pb.prepare("BTC/USDT", 2)
        assert pb.market_order(OrderRequest(client_id="c1", pair="BTC/USDT", role="entry", order_side="buy", trigger_price=None, qty=0.01, reduce_only=False, leverage=2)).status == "accepted"
        _step_pb(pb, clock, _utc(2026, 4, 1, 14, 0), {"BTC/USDT": _min_bar(_utc(2026, 4, 1, 14, 0), 100_000.0, 100_100.0, 99_900.0, 100_000.0)})
        assert pb.market_order(OrderRequest(client_id="c2", pair="BTC/USDT", role="exit", order_side="sell", trigger_price=None, qty=0.01, reduce_only=True, leverage=None)).status == "accepted"
        _step_pb(pb, clock, _utc(2026, 4, 1, 14, 1), {"BTC/USDT": _min_bar(_utc(2026, 4, 1, 14, 1), 105_000.0, 105_100.0, 104_900.0, 105_000.0)})
        assert book.wallet("TRY").balance == pytest.approx(126_393.0)
        assert book.wallet("USD").balance == pytest.approx(23_551.90)
        assert book.wallet("USDT").balance == pytest.approx(3_456.0 + 47.95)

        # İşlem 4: Emtia GC (1 kontrat x 100 çarpan, lev=5 [COMMODITY_FUTURE tavanı]: 1000->1010 USD;
        # notional=100000, margin=20000 < 23551.90; brüt +1000, %0.1 çift yön komisyon 100+101=201, net +799 USD.
        # Not: Önceki 2300->2310 (+539 USD) senaryosu notional=230000 / lev=5 => 46000 USD marjin gerektirdiğinden kasaya sığmaz.)
        pb.prepare("GC", 5)
        assert pb.market_order(OrderRequest(client_id="g1", pair="GC", role="entry", order_side="buy", trigger_price=None, qty=1.0, reduce_only=False, leverage=5)).status == "accepted"
        _step_pb(pb, clock, _utc(2026, 4, 1, 14, 10), {"GC": _min_bar(_utc(2026, 4, 1, 14, 10), 1000.0, 1001.0, 999.0, 1000.0)})
        assert pb.market_order(OrderRequest(client_id="g2", pair="GC", role="exit", order_side="sell", trigger_price=None, qty=1.0, reduce_only=True, leverage=None)).status == "accepted"
        _step_pb(pb, clock, _utc(2026, 4, 1, 14, 11), {"GC": _min_bar(_utc(2026, 4, 1, 14, 11), 1010.0, 1011.0, 1009.0, 1010.0)})
        assert book.wallet("TRY").balance == pytest.approx(126_393.0)
        assert book.wallet("USD").balance == pytest.approx(23_551.90 + 799.0)
        assert book.wallet("USDT").balance == pytest.approx(3_503.95)

        # FX kuru olmadan birleşik sermaye/getiri engellenir
        with pytest.raises(CurrencyMismatchError):
            book.combined_return_pct(base_currency="USD", fx_rates_to_base=None)

        # Gerçek StateStore kapatma ve build_engine restart sonrası bakiye korunumu
        base = load_engine_config(Path(__file__).resolve().parents[2] / "config" / "engine.base.json", Path(__file__).resolve().parents[2] / "config" / "engine.learner.json")
        cfg = replace(base, mode="signal_only", strategy="bos", var_dir=str(tmp_path / "var_r2"), history_dir=str(tmp_path / "hist"), market_db=str(tmp_path / "m.sqlite"), kill_file=str(tmp_path / "KILL"), pause_file=str(tmp_path / "PAUSE"), live=None, optional_pairs=(), retired_pairs=(), max_positions=None, clusters={}, kume_risk=None)
        eng1 = build_engine(cfg, clock=SimClock(_utc(2026, 4, 1, 14, 15)))
        with eng1.state.tx():
            eng1.state.kv_set("wallet_book_snapshot", json.dumps({c: book.wallet(c).balance for c in ("TRY", "USD", "USDT")}))
        eng1.state.close()
        eng1.ledger.close()

        eng2 = build_engine(cfg, clock=SimClock(_utc(2026, 4, 1, 14, 20)))
        try:
            restored = json.loads(eng2.state.kv_get("wallet_book_snapshot"))
            assert restored["TRY"] == pytest.approx(126_393.0)
            assert restored["USD"] == pytest.approx(24_350.90)
            assert restored["USDT"] == pytest.approx(3_503.95)
        finally:
            eng2.state.close()
            eng2.ledger.close()

    def test_ab_r2_02_gap_stop_exact_commission_accounting_and_zero_fee_separation(self, tmp_path: Path):
        """Long gap (%0.1 çift yön komisyon -> net -102.7991) ve Short gap (%0.1 çift yön komisyon -> net -10.4102)."""
        u = build_test_fixture_universe().by_id()
        aapl = u["NASDAQ:AAPL:EQUITY"]
        btc_perp = u["BINANCE:BTCUSDT:PERP"]

        # A. Komisyonlu uçtan uca test (taker_fee=0.001, slip_stop_bps=10.0)
        book_fee = MultiCurrencyWalletBook({"USD": 23_456.0, "USDT": 3_456.0})
        clk = SimClock(_utc(2026, 4, 1, 13, 30))
        pb_fee = PaperBroker(
            PaperConfig(cost=self._cost(taker_fee=0.001, slip_stop_bps=10.0), mmr=0.005, wallet_start=23_456.0),
            rules_fn=lambda p: to_legacy_symbol_rules(aapl if p == "AAPL" else btc_perp),
            funding_fn=lambda p, a, b: [FundingPoint(pair=p, ts=_utc(2026, 4, 2, 16, 0), rate=0.0001, mark=100.0)],
            clock=clk,
            instrument_meta={"AAPL": aapl, "BTC/USDT": btc_perp},
            wallet_book=book_fee,
        )
        # Long Gap: qty=10, entry=100 (fee=1.0), stop=95, open=90 -> fill=89.91 (fee=0.8991), gross=-100.90, net=-102.7991
        pb_fee.prepare("AAPL", 1)
        pb_fee.market_order(OrderRequest(client_id="l-in", pair="AAPL", role="entry", order_side="buy", trigger_price=None, qty=10.0, reduce_only=False, leverage=1))
        _step_pb(pb_fee, clk, _utc(2026, 4, 1, 13, 31), {"AAPL": _min_bar(_utc(2026, 4, 1, 13, 31), 100.0, 100.5, 99.5, 100.0)})
        pb_fee.place_stop(OrderRequest(client_id="l-st", pair="AAPL", role="stop", order_side="sell", trigger_price=95.0, qty=10.0, reduce_only=True, leverage=None))
        _step_pb(pb_fee, clk, _utc(2026, 4, 2, 13, 30), {"AAPL": _min_bar(_utc(2026, 4, 2, 13, 30), 90.0, 91.0, 89.0, 90.5)})
        assert book_fee.wallet("USD").balance == pytest.approx(23_456.0 - 102.7991, abs=1e-6)
        assert book_fee.wallet("USDT").balance == pytest.approx(3_456.0, abs=1e-6)  # USDT etkilenmedi!

        # Short Gap: qty=1, entry=100 (fee=0.10), stop=105, open=110 -> fill=110.20 (tick=0.1, fee=0.1102), gross=-10.20, net=-10.4102
        pb_fee.prepare("BTC/USDT", 2)
        pb_fee.market_order(OrderRequest(client_id="s-in", pair="BTC/USDT", role="entry", order_side="sell", trigger_price=None, qty=1.0, reduce_only=False, leverage=2))
        _step_pb(pb_fee, clk, _utc(2026, 4, 2, 13, 31), {"BTC/USDT": _min_bar(_utc(2026, 4, 2, 13, 31), 100.0, 100.5, 99.5, 100.0)})
        pb_fee.place_stop(OrderRequest(client_id="s-st", pair="BTC/USDT", role="stop", order_side="buy", trigger_price=105.0, qty=1.0, reduce_only=True, leverage=None))
        _step_pb(pb_fee, clk, _utc(2026, 4, 2, 14, 0), {"BTC/USDT": _min_bar(_utc(2026, 4, 2, 14, 0), 110.0, 111.0, 109.0, 110.5)})
        assert book_fee.wallet("USDT").balance == pytest.approx(3_456.0 - 10.4102, abs=1e-6)
        assert book_fee.wallet("USD").balance == pytest.approx(23_456.0 - 102.7991, abs=1e-6)  # USD etkilenmedi!

        # Ledger kaydı ve mutabakatı
        led = L.open_ledger(str(tmp_path / "ab_r2_02.sqlite"), "learner", create=True, clock=clk.now)
        try:
            u_bal = book_fee.wallet("USD").balance
            led.record_equity_mark(L.EquityMark(ts=_utc(2026, 4, 2, 14, 5), wallet=u_bal, equity=u_bal, equity_low=u_bal, n_open=0, src="sim"))
            assert led.list_equity_marks()[0].wallet == pytest.approx(23_456.0 - 102.7991, abs=1e-6)
        finally:
            led.close()

        # B. Sıfır komisyonlu izole test (taker_fee=0.0) — açıkça ayrılmış
        book_zero = MultiCurrencyWalletBook({"USD": 50_000.0})
        clk0 = SimClock(_utc(2026, 4, 1, 13, 30))
        pb_zero = PaperBroker(
            PaperConfig(cost=self._cost(taker_fee=0.0, slip_stop_bps=10.0), mmr=0.005, wallet_start=50_000.0),
            rules_fn=lambda p: to_legacy_symbol_rules(aapl),
            funding_fn=lambda p, a, b: [],
            clock=clk0,
            instrument_meta={"AAPL": aapl},
            wallet_book=book_zero,
        )
        pb_zero.prepare("AAPL", 1)
        pb_zero.market_order(OrderRequest(client_id="z-in", pair="AAPL", role="entry", order_side="buy", trigger_price=None, qty=10.0, reduce_only=False, leverage=1))
        _step_pb(pb_zero, clk0, _utc(2026, 4, 1, 13, 31), {"AAPL": _min_bar(_utc(2026, 4, 1, 13, 31), 100.0, 100.5, 99.5, 100.0)})
        pb_zero.place_stop(OrderRequest(client_id="z-st", pair="AAPL", role="stop", order_side="sell", trigger_price=95.0, qty=10.0, reduce_only=True, leverage=None))
        _step_pb(pb_zero, clk0, _utc(2026, 4, 2, 13, 30), {"AAPL": _min_bar(_utc(2026, 4, 2, 13, 30), 90.0, 91.0, 89.0, 90.5)})
        assert book_zero.wallet("USD").balance == pytest.approx(50_000.0 - 100.90, abs=1e-6)


# =============================================================================
# BÖLÜM 3 — ORTAK GÖSTERGE MOTORU, ÖNBELLEK İZOLASYONU VE NEDENSELLİK
# =============================================================================


class TestFazC_IndicatorsAndCache:
    def test_indicators_math_invariants_and_cache_isolation(self):
        closes = [100.0 + i * 0.5 for i in range(60)]
        highs = [c + 1.0 for c in closes]
        lows = [c - 1.0 for c in closes]

        # Donchian [t-N:t] bar t'yi dahil etmez
        dc_hi, dc_lo = donchian_channel(highs, lows, closes, 20, "DC_CLOSE")
        assert math.isnan(dc_hi[19])
        assert dc_hi[20] == pytest.approx(max(closes[0:20]))
        assert closes[20] > dc_hi[20]

        # Bollinger Bands ddof=0
        mid, up, lo, bbw = bollinger_bands([10.0] * 19 + [12.0], n=20, k=2.0)
        mu = (19 * 10.0 + 12.0) / 20.0
        sd_pop = math.sqrt((19 * (10.0 - mu) ** 2 + (12.0 - mu) ** 2) / 20.0)
        assert up[19] == pytest.approx(mu + 2.0 * sd_pop)

        # RSI & ADX & ATR finite after warmup
        assert all(math.isfinite(x) for x in (wilder_atr(highs, lows, closes, 14)[-1], wilder_rsi(closes, 14)[-1], adx_dmi(highs, lows, closes, 14)[0][-1]))

        # Confirmed pivots strictly causal (p + 3 <= t)
        h_piv = [10, 11, 12, 20, 12, 11, 10]
        l_piv = [10, 9, 8, 5, 8, 9, 10]
        sh5, _ = confirmed_pivots(h_piv, l_piv, n=3, up_to_idx=5)
        sh6, sl6 = confirmed_pivots(h_piv, l_piv, n=3, up_to_idx=6)
        assert sh5 == [] and sh6 == [(3, 20.0)] and sl6 == [(3, 5.0)]

        # Önbellek izolasyonu: aynı anahtar -> hit, farklı veri sürümü -> miss
        cache = IndicatorCache()
        v1 = cache.get_or_compute(instrument_id="A", timeframe="1h", indicator="ema", params=(20,), data_version="v1", compute_fn=lambda: [1.0])
        v2 = cache.get_or_compute(instrument_id="A", timeframe="1h", indicator="ema", params=(20,), data_version="v1", compute_fn=lambda: [999.0])
        v3 = cache.get_or_compute(instrument_id="A", timeframe="1h", indicator="ema", params=(20,), data_version="v2", compute_fn=lambda: [2.0])
        assert v1 == v2 == [1.0] and v3 == [2.0] and cache.hits == 1 and cache.misses == 2


# =============================================================================
# BÖLÜM 6 — 7 BAĞIMSIZ ÇIKIŞ POLİTİKASI (EX-A .. EX-G)
# =============================================================================


class TestFazC_ExitPolicies:
    def test_all_7_exit_policies_and_monotonic_conservative_invariants(self):
        # EX-A: EMA20 kapanış çıkışı
        st_a = init_exit_state(policy="EX-A", direction="long", entry_price=100.0, entry_bar_idx=0, entry_atr=2.0, initial_stop=96.0)
        ev_a = evaluate_exit_bar(st_a, bar_idx=1, bar_open=101.0, bar_high=102.0, bar_low=98.0, bar_close=98.5, atr14=2.0, close_exit_ref=99.0)
        assert ev_a.action == "EXIT" and ev_a.reason == "ex_a_close_below_ref"

        # EX-B: Monoton Chandelier (asla geriye gevşemez)
        st_b = init_exit_state(policy="EX-B", direction="long", entry_price=100.0, entry_bar_idx=0, entry_atr=2.0, initial_stop=96.0, chandelier_n=3.0)
        ev_b1 = evaluate_exit_bar(st_b, bar_idx=1, bar_open=105.0, bar_high=110.0, bar_low=104.0, bar_close=109.0, atr14=2.0)
        assert ev_b1.action == "STOP_UPDATE" and ev_b1.state.active_stop == pytest.approx(104.0)
        # Yüksek ATR ile aday stop düşse bile aktif stop geriye gevşemez
        ev_b2 = evaluate_exit_bar(ev_b1.state, bar_idx=2, bar_open=109.0, bar_high=109.5, bar_low=106.0, bar_close=107.0, atr14=10.0)
        assert ev_b2.state.active_stop == pytest.approx(104.0)

        # EX-C: Kısmi kâr (%40 @ 2R) + BE; aynı barda hem SL hem TP vurulursa SL kazanır
        st_c = init_exit_state(policy="EX-C", direction="long", entry_price=100.0, entry_bar_idx=0, entry_atr=2.0, initial_stop=95.0, partial_r=2.0, partial_frac=0.40)
        ev_c_conflict = evaluate_exit_bar(st_c, bar_idx=1, bar_open=100.0, bar_high=112.0, bar_low=94.0, bar_close=111.0, atr14=2.0)
        assert ev_c_conflict.action == "EXIT" and ev_c_conflict.exit_price == pytest.approx(95.0)
        ev_c_part = evaluate_exit_bar(st_c, bar_idx=1, bar_open=101.0, bar_high=111.0, bar_low=100.0, bar_close=110.0, atr14=2.0)
        assert ev_c_part.action == "PARTIAL_EXIT" and ev_c_part.closed_qty_frac == pytest.approx(0.40) and ev_c_part.state.remaining_qty_frac == pytest.approx(0.60) and ev_c_part.state.active_stop >= 100.0

        # EX-D: Onaylı HL kırılımı
        st_d = init_exit_state(policy="EX-D", direction="long", entry_price=100.0, entry_bar_idx=0, entry_atr=2.0, initial_stop=95.0)
        assert evaluate_exit_bar(st_d, bar_idx=1, bar_open=100.0, bar_high=101.0, bar_low=97.0, bar_close=97.5, atr14=2.0, confirmed_hl=98.0).action == "EXIT"

        # EX-E: Zaman stopu (8 bar sonra kâr < 0.5*ATR)
        st_e = init_exit_state(policy="EX-E", direction="long", entry_price=100.0, entry_bar_idx=0, entry_atr=2.0, initial_stop=95.0, time_stop_bars=8)
        assert evaluate_exit_bar(st_e, bar_idx=8, bar_open=100.2, bar_high=100.8, bar_low=99.5, bar_close=100.5, atr14=2.0).action == "EXIT"

        # EX-F: Break-Even (>=1.0R MFE) + Chandelier
        st_f = init_exit_state(policy="EX-F", direction="long", entry_price=100.0, entry_bar_idx=0, entry_atr=2.0, initial_stop=96.0)
        ev_f = evaluate_exit_bar(st_f, bar_idx=1, bar_open=101.0, bar_high=104.5, bar_low=100.5, bar_close=104.0, atr14=2.0)
        assert ev_f.state.break_even_activated and ev_f.state.active_stop >= 100.0

        # EX-G: Sabit R hedefi (gap-through stop öncelikli)
        st_g = init_exit_state(policy="EX-G", direction="long", entry_price=100.0, entry_bar_idx=0, entry_atr=2.0, initial_stop=95.0, fixed_target_r=2.0)
        ev_g_gap = evaluate_exit_bar(st_g, bar_idx=1, bar_open=92.0, bar_high=93.0, bar_low=91.0, bar_close=92.5, atr14=2.0)
        assert ev_g_gap.action == "EXIT" and ev_g_gap.exit_price == pytest.approx(92.0)
        ev_g_tp = evaluate_exit_bar(st_g, bar_idx=1, bar_open=102.0, bar_high=111.0, bar_low=101.0, bar_close=110.0, atr14=2.0)
        assert ev_g_tp.action == "EXIT" and ev_g_tp.exit_price == pytest.approx(110.0)


# =============================================================================
# BÖLÜM 4, 5, 7, 8 & 9 — 8 STRATEJİ × 15 TF MATRİSİ, FSM, YAŞAM DÖNGÜSÜ, ML & 97 ENSTRÜMAN
# =============================================================================


class TestFazC_StrategiesLifecycleMLAndCapacity:
    def test_all_15_strategy_tf_pairs_warmup_bist_short_block_and_future_invariance(self):
        """15 strateji-TF kombinasyonunun tamamında ısınma, BIST short yasağı ve gelecek veri değişmezliği."""
        assert len(SUPPORTED_15_PAIRS) == 15
        u = build_test_fixture_universe().by_id()
        thyao = u["BIST:THYAO:EQUITY"]  # shortable=False
        btc = u["BINANCE:BTCUSDT:PERP"]  # shortable=True
        eng = Frozen8StrategyEngine()

        t0 = _utc(2025, 1, 1, 0, 0)
        for sid, tf in SUPPORTED_15_PAIRS:
            spec = FROZEN_8_SPECS[sid]
            htf = spec.htf_map[tf]
            step_m = {"1h": 60, "4h": 240, "1d": 1440}[tf]
            hstep_m = {"4h": 240, "1d": 1440, "1w": 10080}[htf]

            # 1. Yetersiz geçmiş -> sinyal yok
            short_ltf = _synth_trend_bars(btc.instrument_id, tf, 10, start_ts=t0, step_min=step_m)
            short_htf = _synth_trend_bars(btc.instrument_id, htf, 10, start_ts=t0, step_min=hstep_m)
            out_short = eng.evaluate_strategy(sid, meta=btc, timeframe=tf, ltf_bars=short_ltf, htf_bars=short_htf, decision_ts=short_ltf[-1].close_ts)
            assert out_short.stage == NotificationStage.WATCHLIST and out_short.reason == "insufficient_warmup_history"

            # 2. Yeterli geçmiş + gelecek bar pertürbasyonu değişmezliği
            n_ltf = spec.ltf_min_bars + 5
            n_htf = spec.htf_min_bars + 5
            ltf_bars = _synth_trend_bars(btc.instrument_id, tf, n_ltf, start_ts=t0, step_min=step_m, direction="up")
            htf_bars = _synth_trend_bars(btc.instrument_id, htf, n_htf, start_ts=t0, step_min=hstep_m, direction="up")
            d_ts = ltf_bars[-1].close_ts
            # HTF kapanışlarını d_ts <= olacak şekilde hizala
            htf_aligned = [_mbar(btc.instrument_id, htf, d_ts - dt.timedelta(minutes=hstep_m * (n_htf - i)), hstep_m, b.open, b.high, b.low, b.close, b.volume) for i, b in enumerate(htf_bars)]

            eng_a = Frozen8StrategyEngine()
            eng_b = Frozen8StrategyEngine()
            res_a = eng_a.evaluate_strategy(sid, meta=btc, timeframe=tf, ltf_bars=ltf_bars, htf_bars=htf_aligned, decision_ts=d_ts)
            # Geleceğe aşırı uçuk barlar ekle -> d_ts anındaki karar birebir aynı kalmalı
            future_bar = _mbar(btc.instrument_id, tf, d_ts, step_m, 99999.0, 99999.0, 1.0, 1.0, 999999.0)
            res_b = eng_b.evaluate_strategy(sid, meta=btc, timeframe=tf, ltf_bars=ltf_bars + [future_bar], htf_bars=htf_aligned, decision_ts=d_ts)
            assert res_a.stage == res_b.stage and res_a.direction == res_b.direction and res_a.initial_stop == res_b.initial_stop

            # 3. BIST nakit hissede düşüş trendinde asla Short ENTRY_READY üretilmez
            dn_ltf = _synth_trend_bars(thyao.instrument_id, tf, n_ltf, start_ts=t0, step_min=step_m, direction="down", base=500.0)
            dn_htf = [_mbar(thyao.instrument_id, htf, dn_ltf[-1].close_ts - dt.timedelta(minutes=hstep_m * (n_htf - i)), hstep_m, b.open, b.high, b.low, b.close, b.volume) for i, b in enumerate(_synth_trend_bars(thyao.instrument_id, htf, n_htf, start_ts=t0, step_min=hstep_m, direction="down", base=500.0))]
            bist_out = Frozen8StrategyEngine().evaluate_strategy(sid, meta=thyao, timeframe=tf, ltf_bars=dn_ltf, htf_bars=dn_htf, decision_ts=dn_ltf[-1].close_ts)
            assert not (bist_out.stage == NotificationStage.ENTRY_READY and bist_out.direction == "short")

    def test_retest_fsm_priority_same_bar_ban_and_restart_persistence(self):
        """S02A/S02B: Kırılım mumunda retest yasak, L_bo dondurulur, öncelik INVALIDATED > EXPIRED > ENTRY_READY, restart korunumu."""
        fsm = RetestFSMState(symbol="BTC", timeframe="4h", strategy_id="S02B", direction="long")
        st1, _, _ = step_retest_fsm(
            fsm, bar_idx=20, bar_ts_iso="2026-04-01T04:00:00+00:00",
            o=100.0, h=106.0, l=99.0, c=105.0, vol=2000.0,
            dc_hi=102.0, dc_lo=95.0, atr_t=2.0, vol_sma_t=1000.0,
            htf_ok=True, require_volume_and_narrow=True,
        )
        assert st1 == "BREAKOUT_DETECTED" and fsm.L_bo == pytest.approx(102.0) and fsm.state == "WAITING_RETEST"

        # Restart serileştirme -> aynı durumdan devam
        restored = RetestFSMState.from_dict(json.loads(json.dumps(fsm.to_dict())))
        assert restored.state == "WAITING_RETEST" and restored.L_bo == pytest.approx(102.0)

        # Öncelik testi: hem zaman aşımı (>12) hem invalidation (Close < L_bo - 0.5*ATR) -> INVALIDATED kazanır
        st_pri, _, _ = step_retest_fsm(
            restored, bar_idx=35, bar_ts_iso="2026-04-03T16:00:00+00:00",
            o=102.0, h=102.5, l=99.0, c=100.0, vol=500.0,
            dc_hi=108.0, dc_lo=98.0, atr_t=2.0, vol_sma_t=1000.0,
            htf_ok=True, require_volume_and_narrow=True,
        )
        assert st_pri == "INVALIDATED"

        # Pozitif S02B retest: Range < ATR (1.5 < 2.0), Vol < 0.85*1000, Close > L_bo, close_pos >= 0.65
        fsm_ok = RetestFSMState.from_dict(fsm.to_dict())
        st_ok, sl_ok, _ = step_retest_fsm(
            fsm_ok, bar_idx=22, bar_ts_iso="2026-04-01T12:00:00+00:00",
            o=102.0, h=103.5, l=102.0, c=103.4, vol=600.0,
            dc_hi=106.0, dc_lo=96.0, atr_t=2.0, vol_sma_t=1000.0,
            htf_ok=True, require_volume_and_narrow=True,
        )
        assert st_ok == "ENTRY_READY" and sl_ok == pytest.approx(101.0)

    def test_darvas_9state_fsm_frozen_box_vs_donchian_and_restart(self):
        """S03B: 9 durumlu Darvas FSM kutuyu BOX_ACTIVE'de dondurur ve restart sonrası korur."""
        fsm = DarvasFSMState(symbol="BTC", timeframe="4h", direction="long")
        # Bar 20: yeni zirve 110 -> BOX_TOP_CANDIDATE
        st, _, _ = step_darvas_fsm(fsm, bar_idx=20, bar_ts_iso="t20", h=110.0, l=106.0, c=109.0, vol=1000.0, prev_L_high=108.0, prev_L_low=100.0, ema200_t=95.0, atr_t=2.0, vol_sma_t=1000.0)
        assert st == "BOX_TOP_CANDIDATE"
        # 3 bar tavan aşılmaz -> BOX_BOTTOM_CANDIDATE (frozen_top=110)
        for i in (21, 22, 23):
            st, _, _ = step_darvas_fsm(fsm, bar_idx=i, bar_ts_iso=f"t{i}", h=109.0, l=106.0, c=107.0, vol=1000.0, prev_L_high=109.0, prev_L_low=100.0, ema200_t=95.0, atr_t=2.0, vol_sma_t=1000.0)
        assert st == "BOX_BOTTOM_CANDIDATE" and fsm.frozen_top == pytest.approx(110.0)
        # 3 bar taban kırılmaz -> BOX_ACTIVE (frozen_bottom=106)
        for i in (24, 25, 26):
            st, _, _ = step_darvas_fsm(fsm, bar_idx=i, bar_ts_iso=f"t{i}", h=109.0, l=106.5, c=108.0, vol=1000.0, prev_L_high=109.0, prev_L_low=100.0, ema200_t=95.0, atr_t=2.0, vol_sma_t=1000.0)
        assert st == "BOX_ACTIVE" and fsm.frozen_top == pytest.approx(110.0) and fsm.frozen_bottom == pytest.approx(106.0)

        # Restart sonrası kutu sabit kalır
        fsm2 = DarvasFSMState.from_dict(json.loads(json.dumps(fsm.to_dict())))
        assert fsm2.state == "BOX_ACTIVE" and fsm2.frozen_top == pytest.approx(110.0) and fsm2.frozen_bottom == pytest.approx(106.0)

        # 4 bar bekleme sonrası hacimli kırılım -> BREAKOUT, sl = frozen_bottom = 106
        st_bo, sl_bo, _ = step_darvas_fsm(fsm2, bar_idx=30, bar_ts_iso="t30", h=112.0, l=108.0, c=111.0, vol=1800.0, prev_L_high=110.0, prev_L_low=100.0, ema200_t=95.0, atr_t=2.0, vol_sma_t=1000.0)
        assert st_bo == "BREAKOUT" and sl_bo == pytest.approx(106.0)

    def test_lifecycle_12_stages_9_timestamps_manual_delays_and_ml_features(self):
        """Bölüm 7 & 8: 12 aşama, 9 zaman damgası, 5/15/30/60 dk gecikme, çoklu strateji gruplama ve F01–F26."""
        assert len(list(NotificationStage)) == 12
        assert [s for s in NotificationStage if is_actionable_entry_stage(s)] == [NotificationStage.ENTRY_READY]

        ts9 = build_r21_timestamps(bar_close_ts=_utc(2026, 4, 1, 12, 0), timeframe="4h")
        assert ts9.expiry_ts == _utc(2026, 4, 1, 16, 0)
        assert ts9.earliest_actionable_ts > ts9.decision_ts > ts9.data_available_ts > ts9.bar_close_ts

        # 5, 15, 30, 60 dk manuel gecikme değerlendirmesi
        grid = evaluate_delay_grid(
            direction="long", signal_close=100.0, initial_stop=96.0, atr14=2.0, max_drift_atr=0.35,
            delay_prices={
                5: (100.4, 99.8, 100.5),    # ACCEPTED
                15: (101.2, 100.0, 101.3),  # LATE_ENTRY_REJECTED (drift 0.6 > 0.35)
                30: (99.0, 95.5, 100.0),    # INVALIDATED_STOP_BROKEN
                60: (100.2, 99.5, 100.4),   # ACCEPTED
            },
        )
        assert grid[5].status == "ACCEPTED"
        assert grid[15].status == "LATE_ENTRY_REJECTED"
        assert grid[30].status == "INVALIDATED_STOP_BROKEN"
        assert grid[60].status == "ACCEPTED"

        # INVALIDATED_LOW_RR ve GAP_INVALIDATED
        assert evaluate_manual_entry_delay(delay_minutes=5, direction="long", signal_close=100.0, delayed_price=100.2, path_low=99.9, path_high=100.3, initial_stop=96.0, atr14=2.0, max_drift_atr=0.35, htf_sr_distance_price=2.0).status == "INVALIDATED_LOW_RR"
        assert evaluate_manual_entry_delay(delay_minutes=5, direction="long", signal_close=100.0, delayed_price=102.0, path_low=101.5, path_high=102.2, initial_stop=96.0, atr14=2.0, max_drift_atr=0.35, session_open_gap_price=102.0).status == "GAP_INVALIDATED"

        # Çoklu strateji aynı yön / zıt yön gruplama
        groups = group_multi_strategy_signals([
            {"instrument_id": "BTC", "decision_ts": _utc(2026, 4, 1, 12, 0), "direction": "long", "strategy_id": "S01A", "signal_id": "sig1"},
            {"instrument_id": "BTC", "decision_ts": _utc(2026, 4, 1, 12, 0), "direction": "long", "strategy_id": "S03A", "signal_id": "sig2"},
            {"instrument_id": "AAPL", "decision_ts": _utc(2026, 4, 1, 12, 0), "direction": "long", "strategy_id": "S01A", "signal_id": "sig3"},
            {"instrument_id": "AAPL", "decision_ts": _utc(2026, 4, 1, 12, 0), "direction": "short", "strategy_id": "S04A", "signal_id": "sig4"},
        ])
        rel_map = {g.instrument_id: g.relation for g in groups}
        assert rel_map == {"AAPL": "CONFLICT_OPPOSITE_DIR", "BTC": "CONFLUENCE_SAME_DIR"}

        # Dry-run Telegram (ağ çağrısı yok)
        tg = format_dry_run_telegram(stage=NotificationStage.ENTRY_READY, instrument_id="BTC", strategy_id="S01A", strategy_version="2.1.0", timeframe="4h", direction="long", signal_close=100.0, initial_stop=96.0, entry_zone=(99.7, 100.7), exit_policy="EX-A", timestamps=ts9, reason="test")
        assert tg["dry_run"] is True and tg["sent_over_network"] is False and tg["actionable_entry"] is True

        # F01–F26 özellik katmanı & harici veri eksikliği (sahte değer yok) & 7 öğrenme kaydı
        bars = _synth_trend_bars("BTC", "4h", 130, start_ts=_utc(2026, 1, 1), step_min=240)
        fv = compute_r21_features(
            signal_id="sig1", instrument_id="BTC", timeframe="4h", direction="long",
            decision_ts=bars[-1].close_ts,
            opens=[b.open for b in bars], highs=[b.high for b in bars], lows=[b.low for b in bars],
            closes=[b.close for b in bars], volumes=[b.volume for b in bars],
            initial_stop=bars[-1].close - 2.0, estimated_cost_bps=10.0,
        )
        assert set(fv.values.keys()) == set(FEATURE_IDS_R21)
        assert fv.values["F01"] is not None and fv.values["F17"] is not None and fv.values["F18"] is not None
        assert fv.values["F13"] is None and "external_data_required" in fv.missing_reasons["F13"]
        assert fv.values["F24"] is None and "external_data_required" in fv.missing_reasons["F24"]

        ledger = LearningRecordLedger()
        ledger.record_raw("sig1", {"side": "long"})
        ledger.record_tech_filtered("sig1", {"ok": True})
        ledger.record_ml_decision("sig1", ml_active=False, accepted=True, ml_score=0.99)
        assert ledger.ml_accepted["sig1"]["ml_score"] is None  # ML pasif -> None zorunlu
        ledger.record_ml_decision("sig2", ml_active=True, accepted=False, ml_score=0.31, reason="below_threshold")
        ledger.record_virtual_outcome("sig2", {"r_multiple": 1.8})  # Reddedilen sinyal de araştırma için izlenir
        assert "sig2" in ledger.ml_rejected and "sig2" in ledger.virtual_outcomes_all

    def test_real_engine_end_to_end_and_97_instrument_8_strategy_benchmark(self, tmp_path: Path):
        """Gerçek build_engine -> marketdata -> calendar -> Frozen8StrategyEngine -> SignalOnlyPipeline -> SignalStore + 97 enstrüman yük testi."""
        cals = build_fixture_calendars()
        instruments: list[InstrumentMetadata] = []
        bars: list[MarketBar] = []
        t0 = _utc(2026, 1, 1, 0, 0)

        def add_grp(prefix, n, ac, it, ex, qc, tz, cal_id):
            for i in range(1, n + 1):
                iid = f"{ex}:{prefix}{i:02d}:{it.value}"
                instruments.append(InstrumentMetadata(
                    instrument_id=iid, symbol=f"{prefix}{i:02d}", provider_symbol=f"SYN_{prefix}{i:02d}",
                    asset_class=ac, instrument_type=it, exchange=ex, quote_currency=qc,
                    exchange_timezone=tz, calendar_id=cal_id, tick_size=0.01, lot_size=1.0,
                    minimum_quantity=1.0, contract_multiplier=1.0, shortable=(ac != AssetClass.EQUITY),
                    has_funding=False, trading_session="SYN", benchmark_id="SYN", sector="SYN",
                    active=True, is_fixture=True,
                ))
                if prefix == "BIST" and i == 1:
                    continue  # Kasıtlı eksik veri izolasyonu
                # 400 adet 4h bar (~66 gün -> 1d HTF >= 60 bar warmup + son barda kırılım)
                for k in range(400):
                    c = 100.0 + 0.1 * k + (4.0 if k == 399 else 0.0)
                    bars.append(_mbar(iid, "4h", t0 + dt.timedelta(hours=4 * k), 240, c - 0.4, c + 0.5, c - 0.5, c, 1500.0 if k < 399 else 2500.0, qc.value))

        add_grp("BIST", 30, AssetClass.EQUITY, InstrumentType.BIST_EQUITY, "BIST", QuoteCurrency.TRY, "Europe/Istanbul", "BIST_EQUITY_FIXTURE")
        add_grp("US", 30, AssetClass.EQUITY, InstrumentType.US_EQUITY, "NASDAQ", QuoteCurrency.USD, "America/New_York", "US_EQUITY_FIXTURE")
        add_grp("CRP", 30, AssetClass.CRYPTO, InstrumentType.CRYPTO_SPOT, "BINANCE", QuoteCurrency.USDT, "UTC", "CRYPTO_24_7")
        add_grp("CMD", 7, AssetClass.COMMODITY, InstrumentType.COMMODITY_FUTURE, "CME", QuoteCurrency.USD, "America/New_York", "CME_COMMODITY_FIXTURE")

        u97 = UniverseSpec(schema="faz_c_97", capacity=UniverseCapacitySpec(30, 30, 30, 7), instruments=tuple(instruments), memberships=(), is_fixture=True)
        adapter = OfflineFixtureMarketDataAdapter(bars)
        d_ts = t0 + dt.timedelta(hours=4 * 400)

        base = load_engine_config(Path(__file__).resolve().parents[2] / "config" / "engine.base.json", Path(__file__).resolve().parents[2] / "config" / "engine.learner.json")
        cfg = replace(base, mode="signal_only", strategy="swing_r2_1", var_dir=str(tmp_path / "var_97"), history_dir=str(tmp_path / "hist97"), market_db=str(tmp_path / "m97.sqlite"), kill_file=str(tmp_path / "KILL97"), pause_file=str(tmp_path / "PAUSE97"), live=None, optional_pairs=(), retired_pairs=(), max_positions=None, clusters={}, kume_risk=None)
        strat_eng = Frozen8StrategyEngine()
        dry_sink: list[dict] = []
        producer = build_signal_only_producer(universe_by_id=u97.by_id(), strategy_engine=strat_eng, dry_run_sink=dry_sink)

        t_wall0 = time.perf_counter()
        t_cpu0 = time.process_time()
        eng = build_engine(cfg, clock=SimClock(d_ts), signal_producer=producer, universe=u97, calendar_registry=cals, market_adapter=adapter)
        try:
            out1 = eng.run_signal_only_cycle(d_ts, base_tf="4h", architecture="M02", allow_fixture_calendars=True, lookback_days=75)
            wall_s = time.perf_counter() - t_wall0
            cpu_s = time.process_time() - t_cpu0
            rss_mib = peak_rss_mib()

            # Aynı d_ts ile tekrar çalıştır -> SignalStore dedup nedeniyle yeni dispatched = 0
            out2 = eng.run_signal_only_cycle(d_ts, base_tf="4h", architecture="M02", allow_fixture_calendars=True, lookback_days=75)
            assert len(out1["raw"]) >= 96  # 96 geçerli enstrümanda gerçek OHLCV sinyali üretildi
            assert len({r.instrument_id for r in out1["raw"]}) == 96
            assert len(out1["dispatched"]) == len(out1["raw"])
            assert len(out2["dispatched"]) == 0  # Çift teslim engellendi!
            assert strat_eng.cache.hits > 0  # Ortak gösterge önbelleği kullanıldı!
            assert wall_s < 15.0 and cpu_s >= 0.0 and rss_mib > 0.0
        finally:
            eng.state.close()
            eng.ledger.close()

        # Windowed == Precomputed eşliği kontrolü (MultiMarketWindowedSource vs MultiMarketPrecomputedSource)
        sample_inst = u97.by_id()["BINANCE:CRP01:crypto_spot"]
        sample_bars = [b for b in bars if b.instrument_id == sample_inst.instrument_id]
        ad_s = OfflineFixtureMarketDataAdapter(sample_bars)
        win = MultiMarketWindowedSource(ad_s, cals, allow_fixture_calendars=True)
        pre = MultiMarketPrecomputedSource(ad_s, cals, allow_fixture_calendars=True)
        w_snap = win.build_frames(sample_inst, base_tf="4h", start_utc=t0, decision_ts=d_ts, architecture="M02")["frames"]
        pre.precompute(sample_inst, base_tf="4h", start_utc=t0, end_utc=d_ts, architecture="M02")
        p_snap = pre.slice_at(sample_inst, base_tf="4h", decision_ts=d_ts, architecture="M02")
        assert len(w_snap["4h"]) == len(p_snap["4h"]) and len(w_snap["1d"]) == len(p_snap["1d"])
