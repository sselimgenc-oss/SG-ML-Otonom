"""SG-ML-OTONOM — FAZ A+B R1: Gercek Motor Entegrasyonu ve Kalite Kapisi Test Paketi (AB01–AB08).

Cevrimdisi, ag cagrisi icermez; gercek Engine, build_engine, PaperBroker, Ledger, StateStore,
MultiMarketWindowedSource (strategy_runner.py) ve MultiMarketPrecomputedSource (precomputed.py)
cagri zincirleri uzerinden entegrasyonu dogrular.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
import tracemalloc
from pathlib import Path
from types import SimpleNamespace

import pytest

from trader_core import ledger as L
from trader_engine import cli as engine_cli
from trader_engine.brokers.binance_futures import LiveBroker
from trader_engine.brokers.paper import PaperBroker, PaperConfig
from trader_engine.clock import SimClock
from trader_engine.config import CostModel, EngineConfig, load_cli_config, load_engine_config, load_keys
from trader_engine.engine import Engine, build_engine
from trader_engine.errors import ConfigError, LiveExecutionDisabledError
from trader_engine.exchange.binance_rest import SignedRestClient
from trader_engine.execution_profiles import (
    CommodityContractSpec,
    CurrencyMismatchError,
    ExecutionProfile,
    MultiCurrencyWalletBook,
    UnsupportedProfileError,
    resolve_execution_profile,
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
from trader_engine.market_calendar import (
    CalendarMissingError,
    FourHourPolicy,
    aggregate_1h_bars,
    build_fixture_calendars,
)
from trader_engine.marketdata import rest_public
from trader_engine.marketdata.adapter import MarketBar, OfflineFixtureMarketDataAdapter
from trader_engine.precomputed import MultiMarketPrecomputedSource
from trader_engine.signal_only import (
    FilteredSignal,
    RawTechnicalSignal,
    SignalLifecycleEvent,
    SignalOnlyError,
    SignalStore,
    make_signal_id,
)
from trader_engine.state import StateStore
from trader_engine.strategies.base import StrategyError
from trader_engine.strategy_runner import MultiMarketWindowedSource
from trader_engine.types import FundingPoint, MinuteBar, OrderRequest


UTC = dt.timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[2]


def _utc(y: int, m: int, d: int, hh: int = 0, mm: int = 0, ss: int = 0) -> dt.datetime:
    return dt.datetime(y, m, d, hh, mm, ss, tzinfo=UTC)


def _mbar(
    inst: str,
    tf: str,
    open_ts: dt.datetime,
    minutes: int,
    o: float,
    h: float,
    l: float,
    c: float,
    v: float = 100.0,
    *,
    available_delay_s: int = 0,
    is_complete: bool = True,
    currency: str = "USD",
) -> MarketBar:
    close_ts = open_ts + dt.timedelta(minutes=minutes)
    return MarketBar(
        instrument_id=inst,
        provider="fixture",
        timeframe=tf,
        open_ts=open_ts,
        close_ts=close_ts,
        available_ts=close_ts + dt.timedelta(seconds=available_delay_s),
        open=o,
        high=h,
        low=l,
        close=c,
        volume=v,
        currency=currency,
        adjustment_type="none",
        is_complete=is_complete,
        quality_flags=(),
    )


def _signal_only_cfg(tmp_path: Path, *, strategy: str = "bos_v1") -> EngineConfig:
    base = load_engine_config(
        REPO_TRADER / "config" / "engine.base.json",
        REPO_TRADER / "config" / "engine.learner.json",
    )
    # Temiz izole gecici dizinli signal_only yapilandirmasi
    from dataclasses import replace

    var_dir = tmp_path / "var_sig"
    return replace(
        base,
        mode="signal_only",
        strategy=strategy,
        var_dir=str(var_dir),
        history_dir=str(tmp_path / "hist"),
        market_db=str(tmp_path / "market.sqlite"),
        kill_file=str(tmp_path / "KILL"),
        pause_file=str(tmp_path / "PAUSE"),
        live=None,
        optional_pairs=(),
        retired_pairs=(),
        max_positions=None,
        clusters={},
        kume_risk=None,
        flat_bar_guard=False,
        cost_overrides={},
        contract_types=None,
        arms=(),
        exit_modes={},
        etiket_kurallari=None,
        ml1=None,
        tam_sifirla=None,
        kasa_sifirla=None,
    )


def _step_pb(pb: PaperBroker, clock: SimClock, ts: dt.datetime, bars: dict[str, MinuteBar]) -> None:
    clock.advance(max(0.0, (ts - clock.now()).total_seconds()))
    pb.advance(bars, "fills")
    pb.advance(bars, "triggers")


def _min_bar(ts: dt.datetime, o: float, h: float, l: float, c: float, pair: str = "SYN") -> MinuteBar:
    return MinuteBar(
        pair=pair,
        open_ts=ts,
        step_s=60,
        last_o=o,
        last_h=h,
        last_l=l,
        last_c=c,
        mark_o=o,
        mark_h=h,
        mark_l=l,
        mark_c=c,
    )


# =============================================================================
# AB02 & AB08: GERCEK CONFIG -> BUILD_ENGINE -> ENGINE SIGNAL ONLY YOLU
# =============================================================================


class TestAB02_AB08_RealEngineSignalOnly:
    def test_ab02_full_real_engine_chain_and_restart_dedup(self, tmp_path):
        universe = build_test_fixture_universe()
        cals = build_fixture_calendars()
        # 2026-04-01 BIST 1H barlari (07:00-15:00 UTC = 8 saat)
        bars = [
            _mbar("BIST:THYAO:EQUITY", "1h", _utc(2026, 4, 1, h, 0), 60, 300 + h, 302 + h, 299 + h, 301 + h, currency="TRY")
            for h in range(7, 15)
        ]
        adapter = OfflineFixtureMarketDataAdapter(bars)
        decision_ts = _utc(2026, 4, 1, 15, 0)

        def fixture_strategy(snapshot, d_ts):
            thyao = snapshot.get("BIST:THYAO:EQUITY")
            if not thyao or not thyao["frames"].get("4h"):
                return []
            last_4h = thyao["frames"]["4h"][-1]
            sid = make_signal_id(
                instrument_id="BIST:THYAO:EQUITY",
                strategy_id="fixture_det_swing",
                strategy_version="1.0.0",
                setup_id="pullback_v1",
                direction="long",
                trigger_tf="4h",
                decision_ts=d_ts,
            )
            return [
                RawTechnicalSignal(
                    signal_id=sid,
                    instrument_id="BIST:THYAO:EQUITY",
                    asset_class=AssetClass.EQUITY.value,
                    quote_currency=QuoteCurrency.TRY.value,
                    timeframe="4h",
                    trigger_tf="4h",
                    higher_timeframes=("1d",),
                    setup="pullback_v1",
                    setup_id="pullback_v1",
                    side="long",
                    direction="long",
                    strategy_id="fixture_det_swing",
                    strategy_version="1.0.0",
                    decision_ts=d_ts,
                    available_ts=last_4h.available_ts,
                    signal_ts=d_ts,
                    created_ts=d_ts,
                    earliest_actionable_ts=d_ts + dt.timedelta(minutes=1),
                    expiry_ts=d_ts + dt.timedelta(hours=12),
                    entry_price=last_4h.close,
                    planned_entry=last_4h.close,
                    entry_zone=(last_4h.close - 1.0, last_4h.close + 1.0),
                    stop_price=last_4h.low - 2.0,
                    initial_stop=last_4h.low - 2.0,
                    target_price=None,  # AB08: trailing cikista sabit hedef zorunlu degil
                    exit_policy="trailing_atr",
                    invalidation_price=last_4h.low - 2.5,
                    risk_distance=last_4h.close - (last_4h.low - 2.0),
                    quality_flags=(),
                    lifecycle_status=SignalLifecycleEvent.ENTRY_READY.value,
                )
            ]

        cfg = _signal_only_cfg(tmp_path)
        clock = SimClock(decision_ts)
        eng = build_engine(
            cfg,
            clock=clock,
            signal_producer=fixture_strategy,
            universe=universe,
            calendar_registry=cals,
            market_adapter=adapter,
        )
        try:
            # Gercek broker yok, emir cagrisi 0, zorlama girisimi engelli
            assert eng.broker.counters()["order_calls"] == 0
            with pytest.raises(LiveExecutionDisabledError):
                eng.broker.market_order(None)

            res1 = eng.run_signal_only_cycle(
                decision_ts, base_tf="1h", architecture="M02", allow_fixture_calendars=True
            )
            assert len(res1["raw"]) == 1
            assert len(res1["filtered"]) == 1
            assert len(res1["evaluated"]) == 1
            assert len(res1["notifiable"]) == 1
            assert len(res1["dispatched"]) == 1
            assert res1["dispatched"][0].delivery_status == "prepared_not_sent"
            # AB08: ML pasif -> sahte skor yok
            ev = res1["evaluated"][0]
            assert ev.ml_model_id is None and ev.ml_probability is None and ev.rank_score is None
            # Teknik sinyal otomatik sanal pozisyon acmaz
            assert eng.signal_only_pipeline._virtual_positions == []
            assert eng.broker.positions() == []

            # Ayni karar tekrar islendiginde ikinci sinyal uretilmez
            res2 = eng.run_signal_only_cycle(
                decision_ts, base_tf="1h", architecture="M02", allow_fixture_calendars=True
            )
            assert res2["raw"] == []

            # Isteye bagli ayri sanal takip yalniz acikca cagrildiginda olusur
            vref = eng.signal_only_pipeline.track_virtual_position(
                res1["notifiable"][0],
                quote_currency="TRY",
                execution_profile="CASH_EQUITY",
                qty=100.0,
                opened_at=decision_ts + dt.timedelta(minutes=1),
            )
            assert vref.source_signal_id == res1["raw"][0].signal_id
        finally:
            eng.state.close()
            eng.ledger.close()

        # Restart: Engine + SignalStore yeniden acildiginda ayni karar tekrar sinyal uretmez
        eng2 = build_engine(
            cfg,
            clock=SimClock(decision_ts),
            signal_producer=fixture_strategy,
            universe=universe,
            calendar_registry=cals,
            market_adapter=adapter,
        )
        try:
            res_after_restart = eng2.run_signal_only_cycle(
                decision_ts, base_tf="1h", architecture="M02", allow_fixture_calendars=True
            )
            assert res_after_restart["raw"] == []
        finally:
            eng2.state.close()
            eng2.ledger.close()

    def test_ab02_empty_strategy_zero_signals_and_no_neon_fallback(self, tmp_path):
        # Strateji yoksa 0 sinyal
        cfg_empty = _signal_only_cfg(tmp_path / "empty")
        eng = build_engine(cfg_empty, clock=SimClock(_utc(2026, 4, 1, 12, 0)), allow_empty_strategy=True)
        try:
            out = eng.run_signal_only_cycle(_utc(2026, 4, 1, 12, 0), market_snapshot={})
            assert out["raw"] == [] and out["dispatched"] == []
        finally:
            eng.state.close()
            eng.ledger.close()

        # neon_v1 varsayilan strateji olarak reddedilir (sessiz fallback yok)
        cfg_neon = _signal_only_cfg(tmp_path / "neon", strategy="neon_v1")
        with pytest.raises((StrategyError, SignalOnlyError)):
            build_engine(cfg_neon, clock=SimClock(_utc(2026, 4, 1, 12, 0)))

    def test_ab08_all_27_fields_and_12_lifecycle_events(self):
        required_events = {
            "WATCHLIST", "SETUP_FORMING", "BREAKOUT_ALERT", "PULLBACK_ALERT",
            "RETEST_ALERT", "ENTRY_READY", "ACTIVE", "STOP_UPDATE",
            "PARTIAL_EXIT", "EXIT", "INVALIDATED", "EXPIRED",
        }
        assert {e.value for e in SignalLifecycleEvent} == required_events

        sid1 = make_signal_id(
            instrument_id="NASDAQ:AAPL:EQUITY", strategy_id="s1", strategy_version="1.0",
            setup_id="brk", direction="long", trigger_tf="4h", decision_ts=_utc(2026, 4, 1, 17, 30),
        )
        sid2 = make_signal_id(
            instrument_id="NASDAQ:AAPL:EQUITY", strategy_id="s1", strategy_version="1.1",
            setup_id="brk", direction="long", trigger_tf="4h", decision_ts=_utc(2026, 4, 1, 17, 30),
        )
        assert sid1 != sid2  # strategy_version farkliysa signal_id degisir

        raw = RawTechnicalSignal(
            signal_id=sid1, instrument_id="NASDAQ:AAPL:EQUITY", asset_class="EQUITY", quote_currency="USD",
            strategy_id="s1", strategy_version="1.0", setup_id="brk", direction="long",
            trigger_tf="4h", higher_timeframes=("1d", "1w"),
            timeframe="4h", setup="brk", side="long",
            decision_ts=_utc(2026, 4, 1, 17, 30), available_ts=_utc(2026, 4, 1, 17, 30),
            signal_ts=_utc(2026, 4, 1, 17, 30), created_ts=_utc(2026, 4, 1, 17, 30),
            earliest_actionable_ts=_utc(2026, 4, 1, 17, 31), expiry_ts=_utc(2026, 4, 2, 17, 30),
            entry_price=200.0, planned_entry=200.0, entry_zone=(199.5, 200.5),
            stop_price=195.0, initial_stop=195.0, target_price=None,
            exit_policy="trailing", invalidation_price=194.5, risk_distance=5.0,
            quality_flags=(), ml_model_version=None, ml_score=None, rank_score=None,
            parent_signal_id=None, lifecycle_status=SignalLifecycleEvent.BREAKOUT_ALERT.value,
        )
        for field_name in (
            "signal_id", "instrument_id", "asset_class", "quote_currency", "strategy_id",
            "strategy_version", "setup_id", "direction", "trigger_tf", "higher_timeframes",
            "decision_ts", "available_ts", "created_ts", "earliest_actionable_ts", "expiry_ts",
            "planned_entry", "entry_zone", "initial_stop", "exit_policy", "invalidation_price",
            "risk_distance", "quality_flags", "ml_model_version", "ml_score", "rank_score",
            "parent_signal_id", "lifecycle_status",
        ):
            assert hasattr(raw, field_name)
        assert raw.target_price is None


# =============================================================================
# AB04: GERCEK WINDOWED vs PRECOMPUTED PARITESI (M01–M04) + ABD 6.5 SAAT & 1H 30DK
# =============================================================================


class TestAB04_RealTimeframeAndCalendarIntegration:
    def _build_us_30m_days(self, dates: list[dt.date]) -> list[MarketBar]:
        cals = build_fixture_calendars()
        us = cals.get("US_EQUITY_FIXTURE", allow_fixture=True)
        out: list[MarketBar] = []
        px = 200.0
        for d in dates:
            sess = us.session_for_date(d)
            if sess is None:
                continue
            cur = sess.open_utc
            while cur < sess.close_utc:
                out.append(_mbar("NASDAQ:AAPL:EQUITY", "30m", cur, 30, px, px + 1.0, px - 0.5, px + 0.5, v=100.0))
                px += 0.25
                cur += dt.timedelta(minutes=30)
        return out

    @pytest.mark.parametrize("arch", ["M01", "M02", "M03", "M04"])
    def test_ab04_windowed_vs_precomputed_parity_and_future_perturbation(self, arch):
        # 2 haftalik ABD seans verisi (DST ilkbahar gecisi icerir: 2026-03-06 -> 2026-03-13)
        days = [dt.date(2026, 3, d) for d in range(2, 14)]
        bars = self._build_us_30m_days(days)
        cals = build_fixture_calendars()
        meta = build_test_fixture_universe().by_id()["NASDAQ:AAPL:EQUITY"]

        adapter1 = OfflineFixtureMarketDataAdapter(bars)
        win = MultiMarketWindowedSource(adapter1, cals, allow_fixture_calendars=True)
        pre = MultiMarketPrecomputedSource(adapter1, cals, allow_fixture_calendars=True)
        pre.precompute(meta, base_tf="30m", start_utc=_utc(2026, 3, 1), end_utc=_utc(2026, 3, 20), architecture=arch)

        # Karar ani: 2026-03-10 17:30 UTC (EDT'de 13:30 NY -> ilk 4H bar tam kapanis siniri!)
        decision_ts = _utc(2026, 3, 10, 17, 30)
        w_frames = win.build_frames(meta, base_tf="30m", start_utc=_utc(2026, 3, 1), decision_ts=decision_ts, architecture=arch)["frames"]
        p_frames = pre.slice_at(meta, base_tf="30m", decision_ts=decision_ts, architecture=arch)

        assert set(w_frames.keys()) == set(p_frames.keys())
        for tf in w_frames:
            assert len(w_frames[tf]) == len(p_frames[tf])
            for a, b in zip(w_frames[tf], p_frames[tf]):
                assert (a.open_ts, a.close_ts, a.open, a.high, a.low, a.close, a.volume) == (
                    b.open_ts, b.close_ts, b.open, b.high, b.low, b.close, b.volume
                )

        # Gelecek mum perturbasyonu: decision_ts sonrasi barlar degistirildiginde karar degismez
        perturbed = []
        for b in bars:
            if b.open_ts >= decision_ts:
                perturbed.append(_mbar(b.instrument_id, b.timeframe, b.open_ts, 30, 999.0, 1005.0, 995.0, 1000.0, v=9999.0))
            else:
                perturbed.append(b)
        win_pert = MultiMarketWindowedSource(OfflineFixtureMarketDataAdapter(perturbed), cals, allow_fixture_calendars=True)
        w_pert = win_pert.build_frames(meta, base_tf="30m", start_utc=_utc(2026, 3, 1), decision_ts=decision_ts, architecture=arch)["frames"]
        for tf in w_frames:
            assert [(x.open_ts, x.close) for x in w_frames[tf]] == [(x.open_ts, x.close) for x in w_pert[tf]]

    def test_ab04_us_6_5h_session_4h_remainder_and_1h_30m_remainder_and_boundaries(self):
        # 2026-04-01 EDT: 13:30-20:00 UTC (390 dk = 6.5 saat)
        bars = self._build_us_30m_days([dt.date(2026, 4, 1)])
        cals = build_fixture_calendars()
        us = cals.get("US_EQUITY_FIXTURE", allow_fixture=True)
        meta = build_test_fixture_universe().by_id()["NASDAQ:AAPL:EQUITY"]

        # 1H: 6 tam 60dk bar + 1 adet 30dk kalan bar (19:30-20:00 UTC)
        h1_rem = aggregate_1h_bars(bars, us, policy=FourHourPolicy.SESSION_REMAINDER)
        assert len(h1_rem) == 7
        assert [b.duration_minutes for b in h1_rem] == [60, 60, 60, 60, 60, 60, 30]
        assert h1_rem[-1].is_partial_session_bar is True

        # Kapanistan hemen once (17:29:59 UTC): ilk 4H bar (13:30-17:30) henuz gorunmez (veya kismi degil, cunku 17:00-17:30 mumu tamamlanmadi)
        adapter = OfflineFixtureMarketDataAdapter(bars)
        win = MultiMarketWindowedSource(adapter, cals, allow_fixture_calendars=True, four_hour_policy=FourHourPolicy.FULL_BARS_ONLY)
        before = win.build_frames(meta, base_tf="30m", start_utc=_utc(2026, 4, 1), decision_ts=_utc(2026, 4, 1, 17, 29, 59), architecture="M02")["frames"]
        exact = win.build_frames(meta, base_tf="30m", start_utc=_utc(2026, 4, 1), decision_ts=_utc(2026, 4, 1, 17, 30, 0), architecture="M02")["frames"]
        after = win.build_frames(meta, base_tf="30m", start_utc=_utc(2026, 4, 1), decision_ts=_utc(2026, 4, 1, 20, 0, 1), architecture="M02")["frames"]
        assert len(before["4h"]) == 0
        assert len(exact["4h"]) == 1 and exact["4h"][0].duration_minutes == 240
        assert len(after["1d"]) == 1 and after["1d"][0].duration_minutes == 390

        # Gecikmeli veri (available_ts > decision_ts): kullanilamaz
        delayed = [_mbar("NASDAQ:AAPL:EQUITY", "30m", _utc(2026, 4, 1, 13, 30), 30, 200, 201, 199, 200.5, available_delay_s=600)]
        win_del = MultiMarketWindowedSource(OfflineFixtureMarketDataAdapter(delayed), cals, allow_fixture_calendars=True)
        res_del = win_del.build_frames(meta, base_tf="30m", start_utc=_utc(2026, 4, 1), decision_ts=_utc(2026, 4, 1, 14, 0), architecture="M01")
        assert res_del["frames"]["1h"] == []


# =============================================================================
# AB05: GERCEK PAPERBROKER + LEDGER + STATE (7 FINANSAL SENARYO)
# =============================================================================


class TestAB05_RealPaperBrokerProfilesAndReconciliation:
    def _zero_cost(self, taker_fee: float = 0.0, slip_stop_bps: float = 0.0) -> CostModel:
        return CostModel(
            taker_fee=taker_fee,
            slip_entry_bps=0.0,
            slip_exit_bps=0.0,
            slip_stop_bps=slip_stop_bps,
            trigger_source="last",
            fill_model="native",
        )

    def test_ab05_scenarios_1_to_7_real_paperbroker_ledger_state(self, tmp_path):
        u = build_test_fixture_universe().by_id()
        thyao = u["BIST:THYAO:EQUITY"]
        aapl = u["NASDAQ:AAPL:EQUITY"]
        btc_spot = InstrumentMetadata(
            instrument_id="BINANCE:BTCUSDT:SPOT",
            symbol="BTC/USDT",
            provider_symbol="BTCUSDT",
            asset_class=AssetClass.CRYPTO,
            instrument_type=InstrumentType.CRYPTO_SPOT,
            exchange="BINANCE",
            quote_currency=QuoteCurrency.USDT,
            exchange_timezone="UTC",
            calendar_id="CRYPTO_24_7",
            tick_size=0.01,
            lot_size=0.001,
            minimum_quantity=0.001,
            contract_multiplier=1.0,
            shortable=False,
            has_funding=False,
            trading_session="CONTINUOUS_24_7",
            benchmark_id="BTC",
            sector="Crypto_L1",
            active=True,
            is_fixture=True,
        )
        btc_perp = u["BINANCE:BTCUSDT:PERP"]
        gc_fut = u["CME:GC_FIXTURE:FUTURE"]

        # Senaryo 5a: Emtia future eksik kontrat spec -> acik UnsupportedProfileError
        with pytest.raises(UnsupportedProfileError):
            PaperBroker(
                PaperConfig(cost=self._zero_cost(), mmr=0.005, wallet_start=100_000.0),
                rules_fn=lambda p: to_legacy_symbol_rules(gc_fut),
                funding_fn=lambda p, a, b: [],
                clock=SimClock(_utc(2026, 4, 1, 10, 0)),
                instrument_meta={"GC": gc_fut},
            )

        # Coklu doviz izole cuzdan (Senaryo 1, 2, 3, 5b, 7)
        book = MultiCurrencyWalletBook({"TRY": 100_000.0, "USD": 100_000.0, "USDT": 10_000.0})
        metas = {"THYAO": thyao, "AAPL": aapl, "BTCSPOT": btc_spot, "GC": gc_fut}
        specs = {
            "GC": CommodityContractSpec(
                contract_multiplier=100.0, tick_size=0.1, tick_value=10.0,
                expiry_date="2026-06-26", rollover_policy="back_adjusted",
            )
        }
        clock = SimClock(_utc(2026, 4, 1, 7, 0))
        pb = PaperBroker(
            PaperConfig(cost=self._zero_cost(taker_fee=0.001), mmr=0.005, wallet_start=100_000.0),
            rules_fn=lambda p: to_legacy_symbol_rules(metas[p]),
            funding_fn=lambda p, a, b: [FundingPoint(pair=p, ts=_utc(2026, 4, 1, 8, 0), rate=0.01, mark=300.0)],
            clock=clock,
            instrument_meta=metas,
            commodity_specs=specs,
            wallet_book=book,
        )
        led = L.open_ledger(str(tmp_path / "ab05.sqlite"), "learner", create=True, clock=clock.now)
        state = StateStore(str(tmp_path / "ab05_state.json"), bot="learner", ledger_path=str(tmp_path / "ab05.sqlite"))
        try:
            # --- Senaryo 1: BIST nakit hisse THYAO 100 adet 300 -> 330 TRY (brut 3000 TRY, funding=0, short ret) ---
            pb.prepare("THYAO", 1)
            rej_short = pb.market_order(OrderRequest(client_id="thyao-short", pair="THYAO", role="entry", order_side="sell", trigger_price=None, reduce_only=False, qty=100.0, leverage=1))
            assert rej_short.status == "rejected" and rej_short.reason == "short_not_supported"

            assert pb.market_order(OrderRequest(client_id="thyao-in", pair="THYAO", role="entry", order_side="buy", trigger_price=None, reduce_only=False, qty=100.0, leverage=1)).status == "accepted"
            _step_pb(pb, clock, _utc(2026, 4, 1, 7, 1), {"THYAO": _min_bar(_utc(2026, 4, 1, 7, 1), 300.0, 301.0, 299.0, 300.0)})
            # Funding saatinden (08:00) gec -> funding = 0 olmali, likidasyon yok (liq_price=0)
            _step_pb(pb, clock, _utc(2026, 4, 1, 8, 1), {"THYAO": _min_bar(_utc(2026, 4, 1, 8, 1), 310.0, 315.0, 305.0, 310.0)})
            pos_t = [p for p in pb.positions() if p.pair == "THYAO"][0]
            assert pos_t.funding_paid == 0.0 and pos_t.liq_price == 0.0

            assert pb.market_order(OrderRequest(client_id="thyao-out", pair="THYAO", role="exit", order_side="sell", trigger_price=None, qty=100.0, reduce_only=True, leverage=None)).status == "accepted"
            _step_pb(pb, clock, _utc(2026, 4, 1, 8, 2), {"THYAO": _min_bar(_utc(2026, 4, 1, 8, 2), 330.0, 331.0, 329.0, 330.0)})
            # Fee = (30000 + 33000) * 0.001 = 63.0 TRY; Net PnL = 3000 - 63 = 2937.0 TRY
            assert book.wallet("TRY").balance == pytest.approx(102_937.0)
            assert book.wallet("TRY").total_funding == 0.0

            # --- Senaryo 2: ABD nakit hisse AAPL 10 adet 200 -> 210 USD (brut 100 USD, funding=0) ---
            pb.prepare("AAPL", 1)
            assert pb.market_order(OrderRequest(client_id="aapl-in", pair="AAPL", role="entry", order_side="buy", trigger_price=None, reduce_only=False, qty=10.0, leverage=1)).status == "accepted"
            _step_pb(pb, clock, _utc(2026, 4, 1, 13, 31), {"AAPL": _min_bar(_utc(2026, 4, 1, 13, 31), 200.0, 201.0, 199.0, 200.0)})
            assert pb.market_order(OrderRequest(client_id="aapl-out", pair="AAPL", role="exit", order_side="sell", trigger_price=None, qty=10.0, reduce_only=True, leverage=None)).status == "accepted"
            _step_pb(pb, clock, _utc(2026, 4, 1, 13, 32), {"AAPL": _min_bar(_utc(2026, 4, 1, 13, 32), 210.0, 211.0, 209.0, 210.0)})
            # Fee = (2000 + 2100) * 0.001 = 4.1 USD; Net PnL = 100 - 4.1 = 95.9 USD
            assert book.wallet("USD").balance == pytest.approx(100_095.9)

            # --- Senaryo 3: Kripto spot BTCUSDT 0.01 adet 100000 -> 105000 USDT (brut 50 USDT, funding=0) ---
            pb.prepare("BTCSPOT", 1)
            assert pb.market_order(OrderRequest(client_id="btc-in", pair="BTCSPOT", role="entry", order_side="buy", trigger_price=None, reduce_only=False, qty=0.01, leverage=1)).status == "accepted"
            _step_pb(pb, clock, _utc(2026, 4, 1, 14, 0), {"BTCSPOT": _min_bar(_utc(2026, 4, 1, 14, 0), 100_000.0, 100_500.0, 99_500.0, 100_000.0)})
            assert pb.market_order(OrderRequest(client_id="btc-out", pair="BTCSPOT", role="exit", order_side="sell", trigger_price=None, qty=0.01, reduce_only=True, leverage=None)).status == "accepted"
            _step_pb(pb, clock, _utc(2026, 4, 1, 14, 1), {"BTCSPOT": _min_bar(_utc(2026, 4, 1, 14, 1), 105_000.0, 105_100.0, 104_900.0, 105_000.0)})
            # Fee = (1000 + 1050) * 0.001 = 2.05 USDT; Net PnL = 50 - 2.05 = 47.95 USDT
            assert book.wallet("USDT").balance == pytest.approx(10_047.95)

            # --- Senaryo 5b: Emtia future GC (1 kontrat, 100x carpan, 2300 -> 2310 USD = brut 1000 USD) ---
            pb.prepare("GC", 5)
            assert pb.market_order(OrderRequest(client_id="gc-in", pair="GC", role="entry", order_side="buy", trigger_price=None, reduce_only=False, qty=1.0, leverage=5)).status == "accepted"
            _step_pb(pb, clock, _utc(2026, 4, 1, 14, 10), {"GC": _min_bar(_utc(2026, 4, 1, 14, 10), 2300.0, 2301.0, 2299.0, 2300.0)})
            assert pb.market_order(OrderRequest(client_id="gc-out", pair="GC", role="exit", order_side="sell", trigger_price=None, qty=1.0, reduce_only=True, leverage=None)).status == "accepted"
            _step_pb(pb, clock, _utc(2026, 4, 1, 14, 11), {"GC": _min_bar(_utc(2026, 4, 1, 14, 11), 2310.0, 2311.0, 2309.0, 2310.0)})
            # Fee = (230000 + 231000) * 0.001 = 461.0 USD; Net = 1000 - 461 = 539.0 USD
            assert book.wallet("USD").balance == pytest.approx(100_095.9 + 539.0)

            # --- Senaryo 7: FX kuru olmadan birlesik getiri reddedilir ---
            with pytest.raises(CurrencyMismatchError):
                book.combined_return_pct(base_currency="USD", fx_rates_to_base=None)

            # State ve Ledger mutabakat kaydi
            usd_bal = book.wallet("USD").balance
            led.record_equity_mark(L.EquityMark(ts=_utc(2026, 4, 1, 14, 12), wallet=usd_bal, equity=usd_bal, equity_low=usd_bal, n_open=0, src="sim"))
            marks = led.list_equity_marks()
            assert len(marks) == 1 and marks[0].wallet == pytest.approx(100_634.9)
            with state.tx():
                state.kv_set("wallets_json", json.dumps({k: book.wallet(k).balance for k in ("TRY", "USD", "USDT")}))
            assert json.loads(state.kv_get("wallets_json"))["TRY"] == pytest.approx(102_937.0)
            assert json.loads(state.kv_get("wallets_json"))["USD"] == pytest.approx(100_634.9)
            assert json.loads(state.kv_get("wallets_json"))["USDT"] == pytest.approx(10_047.95)
        finally:
            state.close()
            led.close()

        # --- Senaryo 4: Kripto perpetual funding ve likidasyon korunuyor ---
        perp_clock = SimClock(_utc(2026, 4, 1, 7, 50))
        pb_perp = PaperBroker(
            PaperConfig(cost=self._zero_cost(), mmr=0.005, wallet_start=10_000.0),
            rules_fn=lambda p: to_legacy_symbol_rules(btc_perp),
            funding_fn=lambda p, a, b: [FundingPoint(pair=p, ts=_utc(2026, 4, 1, 8, 0), rate=0.0001, mark=100_000.0)],
            clock=perp_clock,
            instrument_meta={"BTC/USDT": btc_perp},
        )
        pb_perp.prepare("BTC/USDT", 5)
        assert pb_perp.market_order(OrderRequest(client_id="p-in", pair="BTC/USDT", role="entry", order_side="buy", trigger_price=None, reduce_only=False, qty=0.1, leverage=5)).status == "accepted"
        _step_pb(pb_perp, perp_clock, _utc(2026, 4, 1, 7, 55), {"BTC/USDT": _min_bar(_utc(2026, 4, 1, 7, 55), 100_000.0, 100_100.0, 99_900.0, 100_000.0)})
        _step_pb(pb_perp, perp_clock, _utc(2026, 4, 1, 8, 1), {"BTC/USDT": _min_bar(_utc(2026, 4, 1, 8, 1), 100_000.0, 100_100.0, 99_900.0, 100_000.0)})
        ppos = pb_perp.positions()[0]
        assert ppos.funding_paid == pytest.approx(1.0)  # 0.1 * 100000 * 0.0001 = 1.0 USDT
        assert ppos.liq_price > 0.0

        # --- Senaryo 6: Overnight gap-through stop (Long ve Short) gercek PaperBroker uzerinden ---
        gap_clock = SimClock(_utc(2026, 4, 1, 13, 30))
        gap_book = MultiCurrencyWalletBook({"USD": 100_000.0, "USDT": 10_000.0})
        pb_gap = PaperBroker(
            PaperConfig(cost=self._zero_cost(slip_stop_bps=10.0), mmr=0.005, wallet_start=100_000.0),
            rules_fn=lambda p: to_legacy_symbol_rules(aapl if p == "AAPL" else btc_perp),
            funding_fn=lambda p, a, b: [],
            clock=gap_clock,
            instrument_meta={"AAPL": aapl, "BTC/USDT": btc_perp},
            wallet_book=gap_book,
        )
        # Long: giris 100, stop 95, ertesi seans acilisi 90 -> 90 * (1 - 0.001) = 89.91 (95'ten uydurulmaz!)
        pb_gap.prepare("AAPL", 1)
        pb_gap.market_order(OrderRequest(client_id="gl-in", pair="AAPL", role="entry", order_side="buy", trigger_price=None, reduce_only=False, qty=10.0, leverage=1))
        _step_pb(pb_gap, gap_clock, _utc(2026, 4, 1, 13, 31), {"AAPL": _min_bar(_utc(2026, 4, 1, 13, 31), 100.0, 100.5, 99.5, 100.0)})
        assert pb_gap.place_stop(OrderRequest(client_id="gl-st", pair="AAPL", role="stop", order_side="sell", qty=10.0, trigger_price=95.0, reduce_only=True, leverage=None)).status == "accepted"
        _step_pb(pb_gap, gap_clock, _utc(2026, 4, 2, 13, 30), {"AAPL": _min_bar(_utc(2026, 4, 2, 13, 30), 90.0, 91.0, 89.0, 90.5)})
        evs_l = [e for e in pb_gap.poll(_utc(2026, 4, 2, 13, 30)) if e.kind == "fill" and e.client_id == "gl-st"]
        assert len(evs_l) == 1 and evs_l[0].fill.price == pytest.approx(89.91)

        # Short: giris 100, stop 105, ertesi seans acilisi 110 -> 110 * (1 + 0.001) = 110.11 (105'ten uydurulmaz!)
        pb_gap.prepare("BTC/USDT", 2)
        pb_gap.market_order(OrderRequest(client_id="gs-in", pair="BTC/USDT", role="entry", order_side="sell", trigger_price=None, reduce_only=False, qty=1.0, leverage=2))
        _step_pb(pb_gap, gap_clock, _utc(2026, 4, 2, 13, 31), {"BTC/USDT": _min_bar(_utc(2026, 4, 2, 13, 31), 100.0, 100.5, 99.5, 100.0)})
        assert pb_gap.place_stop(OrderRequest(client_id="gs-st", pair="BTC/USDT", role="stop", order_side="buy", qty=1.0, trigger_price=105.0, reduce_only=True, leverage=None)).status == "accepted"
        _step_pb(pb_gap, gap_clock, _utc(2026, 4, 3, 13, 30), {"BTC/USDT": _min_bar(_utc(2026, 4, 3, 13, 30), 110.0, 111.0, 109.0, 110.5)})
        evs_s = [e for e in pb_gap.poll(_utc(2026, 4, 3, 13, 30)) if e.kind == "fill" and e.client_id == "gs-st"]
        assert len(evs_s) == 1 and evs_s[0].fill.price == pytest.approx(110.2)  # 110.11 -> tick_size=0.1 muhafazakar yukari yuvarlama


# =============================================================================
# AB06: CANLI EMIR KILIDI SON DENETIMI (SAHTE KIMLIK BILGILERI + ENGINE_RETRY)
# =============================================================================


class TestAB06_FinalLiveLockdownAudit:
    def test_ab06_all_live_entrypoints_blocked_before_network_with_fake_creds(self, monkeypatch):
        fake_env = {
            "BINANCE_API_KEY": "FAKE_KEY_64CHARS_0000000000000000000000000000000000000000000000",
            "BINANCE_API_SECRET": "FAKE_SEC_64CHARS_0000000000000000000000000000000000000000000000",
            "LIVE_CONFIRM": "LIVE_MAIN_ACC",
        }
        # 1. load_keys sahte anahtar olsa bile aninda reddeder
        with pytest.raises(LiveExecutionDisabledError):
            load_keys(fake_env)
        # 2. Eski engine.live.json yapilandirmasi reddedilir
        with pytest.raises(LiveExecutionDisabledError):
            load_cli_config(REPO_TRADER / "config", "learner", "live")
        # 3. SignedRestClient ve LiveBroker sahte anahtarla bile ag kurmadan reddedilir
        with pytest.raises(LiveExecutionDisabledError):
            SignedRestClient(
                env="live",
                api_key=fake_env["BINANCE_API_KEY"],
                api_secret=fake_env["BINANCE_API_SECRET"],
                now_ms=lambda: 0,
                sleep=lambda _: None,
            )
        with pytest.raises(LiveExecutionDisabledError):
            LiveBroker(
                live=None, env="live", leverage=1, pairs=("BTC/USDT",),  # type: ignore[arg-type]
                rest=None, clock=SimClock(_utc(2026, 4, 1)), taker_fee_fallback=0.0005, environ=fake_env,
            )
        # 4. engine_retry.py artik -live ve -testnet birimlerini yeniden baslatamaz
        scripts_dir = REPO_TRADER / "scripts"
        if str(scripts_dir) not in sys.path:
            sys.path.insert(0, str(scripts_dir))
        import engine_retry  # type: ignore[import-not-found]

        assert engine_retry.UNIT_RE.match("trader-engine-live.service") is None
        assert engine_retry.UNIT_RE.match("trader-engine-testnet.service") is None
        assert engine_retry.UNIT_RE.match("trader-engine@learner.service") is not None
        # 5. Public salt-okunur piyasa verisi istemcisi korunuyor
        assert hasattr(rest_public, "PublicRestClient")


# =============================================================================
# AB07: COKLU ENSTRUMAN E2E (8 FIXTURE + 97 SENTETIK KAPASITE TESTI)
# =============================================================================


class TestAB07_MultiInstrumentE2EAndCapacity97:
    def test_ab07_97_synthetic_instruments_isolation_and_capacity(self, tmp_path):
        cals = build_fixture_calendars()
        instruments: list[InstrumentMetadata] = []
        bars: list[MarketBar] = []
        t_dec = _utc(2026, 4, 1, 15, 0)

        def add_group(prefix: str, n: int, ac: AssetClass, it: InstrumentType, ex: str, qc: QuoteCurrency, tz: str, cal_id: str, has_fund: bool):
            for i in range(1, n + 1):
                iid = f"{ex}:{prefix}{i:02d}:{it.value}"
                instruments.append(
                    InstrumentMetadata(
                        instrument_id=iid, symbol=f"{prefix}{i:02d}", provider_symbol=f"SYN_{prefix}{i:02d}",
                        asset_class=ac, instrument_type=it, exchange=ex, quote_currency=qc,
                        exchange_timezone=tz, calendar_id=cal_id, tick_size=0.01, lot_size=1.0,
                        minimum_quantity=1.0, contract_multiplier=1.0, shortable=(ac != AssetClass.EQUITY),
                        has_funding=has_fund, trading_session="SYN", benchmark_id="SYN", sector="SYN",
                        active=True, is_fixture=True,
                    )
                )
                # Bir BIST sembolunde (BIST01) kasitli veri kaybi olustur -> diger 96 sembolu bozmamali
                if prefix == "BIST" and i == 1:
                    continue
                for h in range(7, 15):
                    bars.append(_mbar(iid, "1h", _utc(2026, 4, 1, h, 0), 60, 100 + i, 102 + i, 99 + i, 101 + i, currency=qc.value))

        add_group("BIST", 30, AssetClass.EQUITY, InstrumentType.BIST_EQUITY, "BIST", QuoteCurrency.TRY, "Europe/Istanbul", "BIST_EQUITY_FIXTURE", False)
        add_group("US", 30, AssetClass.EQUITY, InstrumentType.US_EQUITY, "NASDAQ", QuoteCurrency.USD, "America/New_York", "US_EQUITY_FIXTURE", False)
        add_group("CRP", 30, AssetClass.CRYPTO, InstrumentType.CRYPTO_SPOT, "BINANCE", QuoteCurrency.USDT, "UTC", "CRYPTO_24_7", False)
        add_group("CMD", 7, AssetClass.COMMODITY, InstrumentType.COMMODITY_FUTURE, "CME", QuoteCurrency.USD, "America/New_York", "CME_COMMODITY_FIXTURE", False)

        universe = UniverseSpec(
            schema="syn_97", capacity=UniverseCapacitySpec(30, 30, 30, 7),
            instruments=tuple(instruments), memberships=(), is_fixture=True,
        )
        assert len(universe.by_id()) == 97  # Sembol cakismasi yok

        adapter = OfflineFixtureMarketDataAdapter(bars)

        def syn_producer(snap, d_ts):
            sigs = []
            for iid, bundle in snap.items():
                f4 = bundle["frames"].get("4h", [])
                if not f4:
                    continue
                meta = universe.by_id()[iid]
                sigs.append(
                    RawTechnicalSignal(
                        signal_id=make_signal_id(
                            instrument_id=iid, strategy_id="syn_cap", strategy_version="1.0",
                            setup_id="cap", direction="long", trigger_tf="4h", decision_ts=d_ts,
                        ),
                        instrument_id=iid, asset_class=meta.asset_class.value, quote_currency=meta.quote_currency.value,
                        timeframe="4h", setup="cap", side="long", decision_ts=d_ts, signal_ts=d_ts,
                        earliest_actionable_ts=d_ts, entry_price=f4[-1].close, stop_price=f4[-1].low,
                    )
                )
            return sigs

        cfg = _signal_only_cfg(tmp_path)
        tracemalloc.start()
        t0 = time.perf_counter()
        eng = build_engine(
            cfg, clock=SimClock(t_dec), signal_producer=syn_producer,
            universe=universe, calendar_registry=cals, market_adapter=adapter,
        )
        try:
            out = eng.run_signal_only_cycle(t_dec, base_tf="1h", architecture="M02", allow_fixture_calendars=True)
            elapsed_s = time.perf_counter() - t0
            _cur_b, peak_b = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            # BIST01 veri eksikligine ragmen diger 96 enstrumanin tamami izole bicimde islendi
            assert len(out["raw"]) == 96
            assert len({s.signal_id for s in out["raw"]}) == 96
            assert elapsed_s < 10.0
            assert peak_b < 200 * 1024 * 1024
        finally:
            eng.state.close()
            eng.ledger.close()
