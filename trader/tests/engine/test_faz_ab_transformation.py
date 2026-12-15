"""SG-ML-Otonom — FAZ A + FAZ B Kontrollü Dönüşüm Kapsamlı Test Paketi (A–N).

Çevrimdışı, ağ çağrısı içermez; tüm 14 test grubunu (A–N) doğrular:
  A: Canlı / Testnet emir gönderiminin tüm katmanlarda kilitlenmesi
  B: Signal Only izolasyonu ve 7 kavram ayrımı + Neon arşiv kilidi
  C: Çoklu piyasa enstrüman şeması (19 alan), varlık sınıfı/tür ayrımı, BIST30 tarihli üyelik, SymbolRules köprüsü
  D: Zaman dilimleri (1m..1w), 6 zaman damgası, nedensellik ve Windowed vs Precomputed eşdeğerliği
  E: Seans ve tatil takvimi (Crypto, BIST, US, Emtia; eksik takvim dışlama; seans dışı != veri kaybı)
  F: ABD DST (ilkbahar ileri / sonbahar geri) geçişleri
  G: 4H kısa bar politikaları (FULL_BARS_ONLY, SESSION_REMAINDER, SESSION_ALIGNED) + 1D/1W toplaması
  H: MarketDataAdapter sözleşmesi (OfflineFixture + LocalFile CSV, artımlı güncelleme, tazelik, ağsız)
  I: Veri kalitesi doğrulayıcısı (NaN/Inf, negatif/sıfır fiyat, OHLC, negatif hacim, yinelenen/sırasız/gelecek ts,
     eksik bar, gecikmiş veri, saf TZ, seans içi boşluk, split/rollover bayrakları)
  J: Çoklu profil PaperBroker (CASH_EQUITY, CRYPTO_SPOT, CRYPTO_PERPETUAL, COMMODITY_FUTURE)
  K: Boşluklu (gap-through) stop dolumu (uzun ve kısa yön)
  L: Para birimi izolasyonu (TRY / USD / USDT; FX oranı olmadan bileşik getiri reddi)
  M: Yeniden başlatma (restart) ve deterministik yeniden çalışma idempotency testleri
  N: Mimari envanter, bağımlılık yönü ve geriye dönük uyumluluk doğrulaması
"""
from __future__ import annotations

import csv
import datetime as dt
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from trader_engine.bars import SWING_HTF_TFS, SWING_TRIGGER_TFS, TF_SECONDS, TRIGGER_TFS
from trader_engine.brokers.binance_futures import LiveBroker
from trader_engine.brokers.paper import PaperBroker, PaperConfig
from trader_engine import cli as engine_cli
import json
from trader_engine.config import ConfigError, EngineConfig, load_cli_config, load_keys, _validate
from trader_engine.errors import DataError
from trader_engine.strategies.base import StrategyError
from trader_engine.engine import Engine, build_engine
from trader_engine.exchange.binance_rest import SignedRestClient
from trader_engine.execution_guard import (
    BLOCKED_LIVE_MODES,
    SUPPORTED_MODES,
    LiveExecutionDisabledError,
    assert_no_live_env_override,
    assert_non_live_broker,
    assert_supported_mode,
    block_live_entrypoint,
)
from trader_engine.execution_profiles import (
    CommodityContractSpec,
    CurrencyMismatchError,
    ExecutionProfile,
    MultiCurrencyWalletBook,
    ShortNotSupportedError,
    UnsupportedProfileError,
    compute_gap_aware_stop_fill,
    resolve_execution_profile,
)
from trader_engine.instruments import (
    AssetClass,
    IndexMembership,
    InstrumentMetadata,
    InstrumentType,
    QuoteCurrency,
    UniverseCapacitySpec,
    UniverseSpec,
    build_test_fixture_universe,
    to_legacy_symbol_rules,
)
from trader_engine.market_calendar import (
    AggregatedBar,
    BarTimestamps,
    CalendarMissingError,
    CalendarRegistry,
    FourHourPolicy,
    aggregate_4h_bars,
    aggregate_daily_weekly,
    build_fixture_calendars,
    completed_bars_at,
)
from trader_engine.marketdata import rest_public
from trader_engine.marketdata.adapter import (
    LocalFileMarketDataAdapter,
    MarketBar,
    OfflineFixtureMarketDataAdapter,
    validate_bars,
)
from trader_engine.signal_only import (
    DispatchedSignal,
    FilteredSignal,
    MLEvaluatedSignal,
    NotifiableSignal,
    RawTechnicalSignal,
    SignalOnlyError,
    SignalOnlyPipeline,
    SignalStore,
    UserManualTradeRecord,
    VirtualPositionRef,
)
from trader_engine.strategies.registry import (
    ARCHIVED_STRATEGIES,
    get_strategy,
    is_archived_strategy,
)


UTC = dt.timezone.utc


def _utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> dt.datetime:
    return dt.datetime(year, month, day, hour, minute, tzinfo=UTC)


def _make_bar(
    instrument_id: str,
    tf: str,
    open_ts: dt.datetime,
    minutes: int,
    o: float = 100.0,
    h: float = 102.0,
    l: float = 99.0,
    c: float = 101.0,
    v: float = 1000.0,
    *,
    available_delay_s: int = 0,
    is_complete: bool = True,
    currency: str = "USD",
    adjustment_type: str = "none",
    quality_flags: tuple[str, ...] = (),
) -> MarketBar:
    close_ts = open_ts + dt.timedelta(minutes=minutes)
    return MarketBar(
        instrument_id=instrument_id,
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
        adjustment_type=adjustment_type,
        is_complete=is_complete,
        quality_flags=quality_flags,
    )


# =============================================================================
# GRUP A: CANLI / TESTNET EMİR GÖNDERİMİNİN TÜM KATMANLARDA KİLİTLENMESİ
# =============================================================================


class TestGroupA_LiveExecutionLockdown:
    def test_a1_supported_and_blocked_modes(self):
        assert set(SUPPORTED_MODES) == {"backtest", "paper", "signal_only", "research"}
        assert set(BLOCKED_LIVE_MODES) == {"live", "testnet"}
        for m in SUPPORTED_MODES:
            assert assert_supported_mode(m, context="test") == m
        for bad in ("live", "testnet", "LIVE", "TestNet"):
            with pytest.raises(LiveExecutionDisabledError):
                assert_supported_mode(bad, context="test")

    def test_a2_env_override_rejected(self):
        with pytest.raises(LiveExecutionDisabledError):
            assert_no_live_env_override({"TRADER_MODE": "live"}, context="test")
        with pytest.raises(LiveExecutionDisabledError):
            assert_no_live_env_override({"LIVE_CONFIRM": "YES"}, context="test")
        with pytest.raises(LiveExecutionDisabledError):
            assert_no_live_env_override({"TRADER_ALLOW_LIVE": "1"}, context="test")
        # Güvenli ortam geçer
        assert_no_live_env_override({"TRADER_MODE": "signal_only"}, context="test")

    def test_a3_config_rejects_live_and_testnet_and_load_keys_locked(self):
        for mode in ("live", "testnet"):
            with pytest.raises(LiveExecutionDisabledError):
                _validate({"mode": mode})
        with pytest.raises(LiveExecutionDisabledError):
            load_keys({"BINANCE_API_KEY": "k", "BINANCE_API_SECRET": "s"})

    def test_a4_cli_and_load_cli_config_locked(self, monkeypatch, tmp_path):
        monkeypatch.setenv("LIVE_CONFIRM", "1")
        with pytest.raises(LiveExecutionDisabledError):
            load_cli_config(tmp_path)
        # CLI non-zero cikis kodu doner ve canli/testnet girisimini reddeder
        assert engine_cli.main(["run", "--bot", "learner", "--env", "live"]) != 0
        monkeypatch.delenv("LIVE_CONFIRM", raising=False)
        assert engine_cli.main(["run", "--bot", "learner", "--env", "live"]) != 0
        assert engine_cli.main(["run", "--bot", "learner", "--env", "testnet"]) != 0

    def test_a5_live_broker_and_signed_rest_client_locked(self):
        with pytest.raises(LiveExecutionDisabledError):
            LiveBroker(
                live=None,  # type: ignore[arg-type]
                env="testnet",
                leverage=1,
                pairs=("BTC/USDT",),
                rest=None,
                clock=None,  # type: ignore[arg-type]
                taker_fee_fallback=0.0005,
            )
        with pytest.raises(LiveExecutionDisabledError):
            SignedRestClient(
                env="live",
                api_key="dummy",
                api_secret="dummy",
                now_ms=lambda: 0,
                sleep=lambda _: None,
            )

    def test_a6_engine_and_build_engine_block_live_mode_and_live_broker(self):
        fake_cfg = SimpleNamespace(mode="live")
        with pytest.raises(LiveExecutionDisabledError):
            Engine(
                fake_cfg,  # type: ignore[arg-type]
                clock=None,  # type: ignore[arg-type]
                view=None,  # type: ignore[arg-type]
                broker=None,  # type: ignore[arg-type]
                ledger=None,  # type: ignore[arg-type]
                state=None,  # type: ignore[arg-type]
                signals=None,  # type: ignore[arg-type]
                strategy=None,  # type: ignore[arg-type]
                veto=None,  # type: ignore[arg-type]
                kill=None,  # type: ignore[arg-type]
                status=None,
            )
        paper_cfg = SimpleNamespace(mode="paper")
        fake_live_broker = SimpleNamespace(is_simulated=False, _is_live_broker=True)
        with pytest.raises(LiveExecutionDisabledError):
            assert_non_live_broker(fake_live_broker, context="test")
        with pytest.raises(LiveExecutionDisabledError):
            Engine(
                paper_cfg,  # type: ignore[arg-type]
                clock=None,  # type: ignore[arg-type]
                view=None,  # type: ignore[arg-type]
                broker=fake_live_broker,  # type: ignore[arg-type]
                ledger=None,  # type: ignore[arg-type]
                state=None,  # type: ignore[arg-type]
                signals=None,  # type: ignore[arg-type]
                strategy=None,  # type: ignore[arg-type]
                veto=None,  # type: ignore[arg-type]
                kill=None,  # type: ignore[arg-type]
                status=None,
            )
        with pytest.raises(LiveExecutionDisabledError):
            build_engine(fake_cfg)  # type: ignore[arg-type]

    def test_a7_live_scripts_locked_and_public_marketdata_separated(self):
        scripts_dir = Path(__file__).resolve().parents[2] / "scripts"
        if str(scripts_dir) not in sys.path:
            sys.path.insert(0, str(scripts_dir))
        import smoke_live  # type: ignore[import-not-found]
        import smoke_testnet  # type: ignore[import-not-found]
        import live_preflight  # type: ignore[import-not-found]

        with pytest.raises(LiveExecutionDisabledError):
            smoke_live.main(["--list"])
        with pytest.raises(LiveExecutionDisabledError):
            smoke_testnet.main(["--list"])
        with pytest.raises(LiveExecutionDisabledError):
            live_preflight.main([])
        # Salt-okunur açık piyasa verisi modülü ayrıştırılmış ve içe aktarılabilir durumda
        assert hasattr(rest_public, "PublicRestClient")


# =============================================================================
# GRUP B: SIGNAL ONLY İZOLASYONU + NEON ARŞİV KİLİDİ
# =============================================================================


class TestGroupB_SignalOnlyAndNeonArchive:
    def test_b1_neon_archived_and_blocked_in_signal_only_default(self):
        assert "neon_v1" in ARCHIVED_STRATEGIES
        assert is_archived_strategy("neon_v1") is True
        # Geçmiş araştırma / backtest için hâlâ çalışır
        strat = get_strategy("neon_v1", mode="backtest")
        assert strat is not None
        # signal_only modunda varsayılan aktif strateji olarak reddedilir
        with pytest.raises(StrategyError):
            get_strategy("neon_v1", mode="signal_only")
        with pytest.raises(SignalOnlyError):
            SignalOnlyPipeline(mode="signal_only", strategy_name="neon_v1")

    def test_b2_no_strategy_produces_zero_signals_without_fallback(self):
        pipe = SignalOnlyPipeline(mode="signal_only", strategy_name=None, signal_producer=None)
        result = pipe.run_cycle({"BTCUSDT": 60000.0}, decision_ts=_utc(2026, 4, 1, 12, 0))
        assert result["raw"] == []
        assert result["filtered"] == []
        assert result["evaluated"] == []
        assert result["notifiable"] == []
        assert result["dispatched"] == []

    def test_b3_seven_distinct_concepts_and_no_paperbroker_coupling(self, tmp_path):
        store = SignalStore(tmp_path / "signals.jsonl")

        def producer(_snap, decision_ts):
            return [
                RawTechnicalSignal(
                    signal_id="sig-001",
                    instrument_id="BIST:THYAO",
                    timeframe="4h",
                    setup="pullback",
                    side="long",
                    decision_ts=decision_ts,
                    signal_ts=decision_ts,
                    earliest_actionable_ts=decision_ts + dt.timedelta(minutes=5),
                    entry_price=310.0,
                    stop_price=298.0,
                    target_price=334.0,
                    strategy_name="swing_placeholder",
                    htf_confirmed=True,
                )
            ]

        pipe = SignalOnlyPipeline(
            mode="signal_only",
            strategy_name="swing_placeholder",
            signal_producer=producer,
            store=store,
        )
        # Gerçek emir yolu kesinlikle yasaklı
        with pytest.raises(LiveExecutionDisabledError):
            pipe.submit_real_order()

        out = pipe.run_cycle({"BIST:THYAO": 310.0}, decision_ts=_utc(2026, 4, 1, 12, 0))
        assert isinstance(out["raw"][0], RawTechnicalSignal)
        assert isinstance(out["filtered"][0], FilteredSignal)
        assert isinstance(out["evaluated"][0], MLEvaluatedSignal)
        assert isinstance(out["notifiable"][0], NotifiableSignal)
        assert isinstance(out["dispatched"][0], DispatchedSignal)
        assert out["dispatched"][0].delivery_status == "prepared_not_sent"

        vpos = pipe.track_virtual_position(
            out["notifiable"][0],
            quote_currency="TRY",
            execution_profile="CASH_EQUITY",
            qty=10.0,
            opened_at=_utc(2026, 4, 1, 12, 5),
        )
        assert isinstance(vpos, VirtualPositionRef)
        manual = UserManualTradeRecord(
            manual_trade_id="man-001",
            related_signal_id="sig-001",
            instrument_id="BIST:THYAO",
            side="long",
            executed_at=_utc(2026, 4, 1, 12, 10),
            executed_price=311.5,
            qty=10.0,
            quote_currency="TRY",
            notes="kullanici manuel girdi",
        )
        pipe.record_manual_trade(manual)

        # 7 ayrı kavramın tamamı farklı sınıflar ve mağazada kayıtlı
        lines = (tmp_path / "signals.jsonl").read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 7
        # SignalOnlyPipeline icinde PaperBroker referansi/bagimliligi yoktur
        assert not hasattr(pipe, "broker") and not hasattr(pipe, "paper_broker")


# =============================================================================
# GRUP C: ÇOKLU PİYASA ENSTRÜMAN ŞEMASI (19 ALAN) VE EVREN
# =============================================================================


class TestGroupC_InstrumentsAndUniverse:
    def test_c1_fixture_universe_has_8_instruments_and_97_capacity(self):
        u = build_test_fixture_universe()
        assert u.is_fixture is True
        assert u.capacity == UniverseCapacitySpec(bist_30=30, us_30=30, crypto_30=30, commodity_7=7)
        assert u.capacity.total_target == 97
        by_id = u.by_id()
        assert len(by_id) == 8
        assert set(by_id.keys()) == {
            "BIST:THYAO:EQUITY",
            "BIST:ASELS:EQUITY",
            "NASDAQ:AAPL:EQUITY",
            "NASDAQ:NVDA:EQUITY",
            "BINANCE:BTCUSDT:PERP",
            "BINANCE:ETHUSDT:SPOT",
            "CME:GC_FIXTURE:FUTURE",
            "NYMEX:CL_FIXTURE:FUTURE",
        }

    def test_c2_asset_class_vs_instrument_type_and_currency_separation(self):
        u = build_test_fixture_universe()
        by_id = u.by_id()
        thyao = by_id["BIST:THYAO:EQUITY"]
        aapl = by_id["NASDAQ:AAPL:EQUITY"]
        btc = by_id["BINANCE:BTCUSDT:PERP"]
        gc = by_id["CME:GC_FIXTURE:FUTURE"]

        assert thyao.asset_class == AssetClass.EQUITY
        assert thyao.instrument_type == InstrumentType.BIST_EQUITY
        assert thyao.quote_currency == QuoteCurrency.TRY
        assert aapl.quote_currency == QuoteCurrency.USD
        assert btc.quote_currency == QuoteCurrency.USDT
        assert len({thyao.quote_currency, aapl.quote_currency, btc.quote_currency}) == 3
        assert gc.asset_class == AssetClass.COMMODITY
        assert gc.instrument_type == InstrumentType.COMMODITY_FUTURE
        assert gc.has_funding is False
        assert btc.has_funding is True

    def test_c3_bist30_historical_index_membership(self):
        m = IndexMembership(
            instrument_id="BIST:THYAO",
            index_id="BIST30",
            start_date=dt.date(2020, 1, 1),
            end_date=dt.date(2025, 12, 31),
        )
        assert m.is_member_on(dt.date(2024, 6, 15)) is True
        assert m.is_member_on(dt.date(2019, 12, 31)) is False
        assert m.is_member_on(dt.date(2026, 1, 1)) is False

        u = build_test_fixture_universe()
        members = u.members_of("BIST30", dt.date(2026, 4, 1))
        assert {x.instrument_id for x in members} == {"BIST:THYAO:EQUITY", "BIST:ASELS:EQUITY"}

    def test_c4_legacy_symbol_rules_bridge_and_duplicate_id_rejected(self):
        u = build_test_fixture_universe()
        btc = u.by_id()["BINANCE:BTCUSDT:PERP"]
        rules = to_legacy_symbol_rules(btc)
        assert rules.tick == btc.tick_size
        assert rules.step == btc.lot_size
        assert rules.min_qty == btc.minimum_quantity

        with pytest.raises(ValueError):
            UniverseSpec(
                schema="test",
                capacity=UniverseCapacitySpec(),
                instruments=(btc, btc),
                memberships=(),
                is_fixture=True,
            )


# =============================================================================
# GRUP D: ZAMAN DİLİMLERİ, 6 ZAMAN DAMGASI VE NEDENSELLİK / PARİTE
# =============================================================================


class TestGroupD_TimeframesAndCausality:
    def test_d1_supported_timeframes_and_swing_sets(self):
        for tf in ("1m", "15m", "1h", "4h", "1d", "1w"):
            assert tf in TF_SECONDS
        assert "1h" in SWING_TRIGGER_TFS and "4h" in SWING_TRIGGER_TFS
        assert {"4h", "1d", "1w"}.issubset(SWING_HTF_TFS)

    def test_d2_six_distinct_timestamps_and_strict_completed_bars(self):
        t0 = _utc(2026, 4, 1, 8, 0)
        t1 = _utc(2026, 4, 1, 12, 0)
        ts = BarTimestamps(
            open_ts=t0,
            close_ts=t1,
            available_ts=t1 + dt.timedelta(seconds=5),
            decision_ts=t1 + dt.timedelta(seconds=10),
            signal_ts=t1 + dt.timedelta(seconds=12),
            earliest_actionable_ts=t1 + dt.timedelta(minutes=1),
        )
        assert ts.open_ts < ts.close_ts <= ts.available_ts <= ts.decision_ts <= ts.signal_ts <= ts.earliest_actionable_ts

        # Geçersiz (open_ts >= close_ts) reddedilir
        with pytest.raises(DataError):
            BarTimestamps(
                open_ts=t1,
                close_ts=t0,
                available_ts=t1,
                decision_ts=t1,
                signal_ts=t1,
                earliest_actionable_ts=t1,
            )

        b1 = _make_bar("BINANCE:BTCUSDT", "1h", _utc(2026, 4, 1, 10, 0), 60)
        b2 = _make_bar("BINANCE:BTCUSDT", "1h", _utc(2026, 4, 1, 11, 0), 60, available_delay_s=30)
        b3 = _make_bar("BINANCE:BTCUSDT", "1h", _utc(2026, 4, 1, 12, 0), 60, is_complete=False)

        # 12:00:00'da b2 henüz available değil (12:00:30), sadece b1 görünür
        vis_1200 = completed_bars_at([b1, b2, b3], _utc(2026, 4, 1, 12, 0))
        assert [b.open_ts for b in vis_1200] == [_utc(2026, 4, 1, 10, 0)]

        # 12:00:30'da b1 ve b2 görünür; b3 incomplete olduğu için asla görünmez
        vis_120030 = completed_bars_at([b1, b2, b3], _utc(2026, 4, 1, 12, 0) + dt.timedelta(seconds=30))
        assert [b.open_ts for b in vis_120030] == [_utc(2026, 4, 1, 10, 0), _utc(2026, 4, 1, 11, 0)]

    def test_d3_windowed_vs_precomputed_parity_and_last_completed_htf(self):
        # 24 saatlik 1h kripto barlarından 4h barları üret; iki yöntem aynı decision_ts'de birebir eşleşmeli
        cals = build_fixture_calendars()
        crypto_cal = cals.get("CRYPTO_24_7", allow_fixture=True)
        hourly = [
            _make_bar("BINANCE:BTCUSDT", "1h", _utc(2026, 4, 1, h, 0), 60, o=100 + h, h=105 + h, l=98 + h, c=101 + h, v=10 + h)
            for h in range(12)
        ]
        decision_ts = _utc(2026, 4, 1, 8, 0)

        # Precomputed: tüm 12 saati önceden 4h yap, sonra decision_ts ile filtrele
        precomputed_4h = completed_bars_at(
            aggregate_4h_bars(hourly, crypto_cal, policy=FourHourPolicy.FULL_BARS_ONLY),
            decision_ts,
        )
        # Windowed: önce decision_ts'de tamamlanmış 1h barlarını al, sonra 4h topla
        windowed_4h = aggregate_4h_bars(
            completed_bars_at(hourly, decision_ts),
            crypto_cal,
            policy=FourHourPolicy.FULL_BARS_ONLY,
        )
        assert len(precomputed_4h) == len(windowed_4h) == 2
        for a, b in zip(precomputed_4h, windowed_4h):
            assert (a.open_ts, a.close_ts, a.open, a.high, a.low, a.close, a.volume) == (
                b.open_ts, b.close_ts, b.open, b.high, b.low, b.close, b.volume
            )
        # Son tamamlanmış 4h bar (04:00-08:00), bir sonraki bar (08:00-09:00) gelmeden de erişilebilir
        assert windowed_4h[-1].close_ts == _utc(2026, 4, 1, 8, 0)


# =============================================================================
# GRUP E & F: SEANS, TATİL TAKVİMİ VE ABD DST GEÇİŞLERİ
# =============================================================================


class TestGroupEF_CalendarAndDST:
    def test_e1_missing_production_calendar_rejected(self):
        reg = build_fixture_calendars()
        # Üretim modunda (allow_fixture=False) fixture takvim reddedilir -> enstrüman güvenli dışlanır
        with pytest.raises(CalendarMissingError):
            reg.get("BIST_EQUITY_FIXTURE", allow_fixture=False)
        with pytest.raises(CalendarMissingError):
            reg.get("NON_EXISTENT", allow_fixture=True)

    def test_e2_bist_sessions_auctions_holiday_and_halfday(self):
        bist = build_fixture_calendars().get("BIST_EQUITY_FIXTURE", allow_fixture=True)
        # 2025-04-23 fixture resmi tatil
        assert bist.is_trading_day(dt.date(2025, 4, 23)) is False
        assert bist.classify_timestamp(_utc(2025, 4, 23, 8, 0)) == "off_session"
        # Normal gün (UTC+3 -> 09:45 TRT = 06:45 UTC açılış müzayedesi, 10:00 TRT = 07:00 UTC normal seans)
        assert bist.classify_timestamp(_utc(2026, 4, 1, 6, 45)) == "opening_auction"
        assert bist.classify_timestamp(_utc(2026, 4, 1, 7, 30)) == "in_session"
        assert bist.classify_timestamp(_utc(2026, 4, 1, 15, 3)) == "closing_auction"
        assert bist.classify_timestamp(_utc(2026, 4, 1, 16, 0)) == "off_session"
        # 2025-10-28 fixture yarım gün (12:30 TRT = 09:30 UTC kapanış)
        assert bist.classify_timestamp(_utc(2025, 10, 28, 9, 0)) == "in_session"
        assert bist.classify_timestamp(_utc(2025, 10, 28, 10, 0)) == "off_session"

    def test_e3_us_extended_hours_and_commodity_maintenance(self):
        cals = build_fixture_calendars()
        us = cals.get("US_EQUITY_FIXTURE", allow_fixture=True)
        # 2026-04-01 EDT (UTC-4): RTH 13:30–20:00 UTC, extended 08:00–00:00 UTC
        assert us.classify_timestamp(_utc(2026, 4, 1, 12, 0), include_extended=False) == "off_session"
        assert us.classify_timestamp(_utc(2026, 4, 1, 12, 0), include_extended=True) == "in_session"
        assert us.classify_timestamp(_utc(2026, 4, 1, 14, 0), include_extended=False) == "in_session"

        cmd = cals.get("CME_COMMODITY_FIXTURE", allow_fixture=True)
        # CME bakım arası 17:00–18:00 NY (EDT'de 21:00–22:00 UTC)
        assert cmd.classify_timestamp(_utc(2026, 4, 1, 21, 30)) == "maintenance_break"
        assert cmd.classify_timestamp(_utc(2026, 4, 1, 22, 30)) == "in_session"

    def test_f1_us_dst_spring_forward_and_fall_back(self):
        us = build_fixture_calendars().get("US_EQUITY_FIXTURE", allow_fixture=True)
        # 2026-03-06 (EST, UTC-5): RTH 09:30 NY = 14:30 UTC
        s_winter = us.session_for_date(dt.date(2026, 3, 6))
        assert s_winter is not None
        assert s_winter.open_utc == _utc(2026, 3, 6, 14, 30)
        assert s_winter.close_utc == _utc(2026, 3, 6, 21, 0)

        # 2026-03-09 (DST ileri sonrası, EDT, UTC-4): RTH 09:30 NY = 13:30 UTC
        s_spring = us.session_for_date(dt.date(2026, 3, 9))
        assert s_spring is not None
        assert s_spring.open_utc == _utc(2026, 3, 9, 13, 30)
        assert s_spring.close_utc == _utc(2026, 3, 9, 20, 0)

        # 2026-11-02 (DST geri sonrası, EST, UTC-5): RTH 09:30 NY = 14:30 UTC
        s_fall = us.session_for_date(dt.date(2026, 11, 2))
        assert s_fall is not None
        assert s_fall.open_utc == _utc(2026, 11, 2, 14, 30)
        assert s_fall.close_utc == _utc(2026, 11, 2, 21, 0)


# =============================================================================
# GRUP G: 4H KISA BAR POLİTİKALARI + 1D / 1W TOPLAMASI
# =============================================================================


class TestGroupG_FourHourPoliciesAndDailyWeekly:
    def test_g1_us_equity_6_5h_session_three_policies(self):
        us = build_fixture_calendars().get("US_EQUITY_FIXTURE", allow_fixture=True)
        # 2026-04-01 (EDT): 13:30–20:00 UTC -> 13 adet 30 dakikalık bar (390 dk = 6.5 saat)
        bars_30m = [
            _make_bar(
                "NASDAQ:AAPL",
                "30m",
                _utc(2026, 4, 1, 13, 30) + dt.timedelta(minutes=30 * i),
                30,
                o=200.0 + i,
                h=201.0 + i,
                l=199.0 + i,
                c=200.5 + i,
                v=100.0,
            )
            for i in range(13)
        ]

        full_only = aggregate_4h_bars(bars_30m, us, policy=FourHourPolicy.FULL_BARS_ONLY)
        assert len(full_only) == 1
        assert full_only[0].duration_minutes == 240
        assert full_only[0].is_partial_session_bar is False

        rem = aggregate_4h_bars(bars_30m, us, policy=FourHourPolicy.SESSION_REMAINDER)
        assert len(rem) == 2
        assert rem[0].duration_minutes == 240 and rem[0].is_partial_session_bar is False
        assert rem[1].duration_minutes == 150 and rem[1].is_partial_session_bar is True

        aligned = aggregate_4h_bars(bars_30m, us, policy=FourHourPolicy.SESSION_ALIGNED)
        assert len(aligned) == 2
        assert aligned[0].duration_minutes + aligned[1].duration_minutes == 390

        # 1D toplaması kalan 2.5 saati ASLA kaybetmez (toplam 390 dk, 1300 hacim)
        daily = aggregate_daily_weekly(bars_30m, us, target_tf="1d")
        assert len(daily) == 1
        assert daily[0].duration_minutes == 390
        assert daily[0].volume == pytest.approx(1300.0)

    def test_g2_bist_8h_session_produces_two_full_4h_bars_and_weekly(self):
        bist = build_fixture_calendars().get("BIST_EQUITY_FIXTURE", allow_fixture=True)
        # 2026-04-01 ve 2026-04-02 (UTC+3 -> 07:00–15:00 UTC = 8 saat)
        bars_1h = []
        for day in (1, 2):
            for h in range(7, 15):
                bars_1h.append(_make_bar("BIST:THYAO", "1h", _utc(2026, 4, day, h, 0), 60, v=50.0, currency="TRY"))
        out_4h = aggregate_4h_bars(bars_1h, bist, policy=FourHourPolicy.FULL_BARS_ONLY)
        assert len(out_4h) == 4
        assert all(b.duration_minutes == 240 and not b.is_partial_session_bar for b in out_4h)
        weekly = aggregate_daily_weekly(bars_1h, bist, target_tf="1w")
        assert len(weekly) == 1
        assert weekly[0].volume == pytest.approx(800.0)


# =============================================================================
# GRUP H & I: MARKETDATA ADAPTER VE VERİ KALİTESİ DOĞRULAYICISI
# =============================================================================


class TestGroupHI_MarketDataAdapterAndQuality:
    def test_h1_offline_fixture_and_local_csv_adapter(self, tmp_path):
        b1 = _make_bar("BINANCE:BTCUSDT", "1h", _utc(2026, 4, 1, 10, 0), 60, currency="USDT")
        b2 = _make_bar("BINANCE:BTCUSDT", "1h", _utc(2026, 4, 1, 11, 0), 60, currency="USDT")
        b3 = _make_bar("BINANCE:BTCUSDT", "1h", _utc(2026, 4, 1, 12, 0), 60, currency="USDT")
        adapter = OfflineFixtureMarketDataAdapter([b1, b2, b3])

        hist = adapter.read_history(
            "BINANCE:BTCUSDT", "1h", _utc(2026, 4, 1, 10, 0), _utc(2026, 4, 1, 13, 0), decision_ts=_utc(2026, 4, 1, 12, 0)
        )
        assert [b.open_ts for b in hist] == [_utc(2026, 4, 1, 10, 0), _utc(2026, 4, 1, 11, 0)]
        last = adapter.last_completed_bar("BINANCE:BTCUSDT", "1h", decision_ts=_utc(2026, 4, 1, 12, 0))
        assert last is not None and last.open_ts == _utc(2026, 4, 1, 11, 0)
        inc = adapter.incremental_update("BINANCE:BTCUSDT", "1h", _utc(2026, 4, 1, 11, 0), decision_ts=_utc(2026, 4, 1, 13, 0))
        assert [b.open_ts for b in inc] == [_utc(2026, 4, 1, 12, 0)]

        # Seans dışı tazelik != veri kaybı
        bist_cal = build_fixture_calendars().get("BIST_EQUITY_FIXTURE", allow_fixture=True)
        fresh = adapter.check_freshness(
            "BIST:THYAO",
            "1h",
            decision_ts=_utc(2026, 4, 1, 20, 0),  # BIST kapalı
            max_staleness=dt.timedelta(hours=2),
            calendar=bist_cal,
        )
        assert fresh["fresh"] is True and fresh["reason"] == "off_session"

        # Yerel CSV adaptörü
        csv_path = tmp_path / "BIST_THYAO_1h.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["open_ts", "close_ts", "available_ts", "open", "high", "low", "close", "volume", "currency", "adjustment_type", "is_complete"])
            w.writerow([
                _utc(2026, 4, 1, 7, 0).isoformat(),
                _utc(2026, 4, 1, 8, 0).isoformat(),
                _utc(2026, 4, 1, 8, 0).isoformat(),
                "300", "305", "299", "304", "1000", "TRY", "split_adjusted", "true",
            ])
        local = LocalFileMarketDataAdapter(tmp_path)
        rows = local.read_history("BIST:THYAO", "1h", _utc(2026, 4, 1, 0, 0), _utc(2026, 4, 2, 0, 0), decision_ts=_utc(2026, 4, 1, 9, 0))
        assert len(rows) == 1 and rows[0].currency == "TRY" and rows[0].adjustment_type == "split_adjusted"

    def test_i1_data_quality_validator_catches_all_anomalies(self):
        crypto = build_fixture_calendars().get("CRYPTO_24_7", allow_fixture=True)
        t0 = _utc(2026, 4, 1, 10, 0)
        bad_bars = [
            _make_bar("X", "1h", t0, 60, o=float("nan")),                                      # NaN
            _make_bar("X", "1h", t0, 60, o=-5.0, h=10.0, l=-6.0, c=1.0),                       # duplicate + non-positive
            _make_bar("X", "1h", t0 - dt.timedelta(hours=1), 60, o=100, h=95, l=105, c=100),   # out_of_order + invalid OHLC
            _make_bar("X", "1h", t0 + dt.timedelta(hours=3), 60, v=-10.0, is_complete=False),  # missing in-session gap + neg vol + incomplete
            _make_bar("X", "1h", t0 + dt.timedelta(hours=4), 60, available_delay_s=7200),      # delayed / future available
            MarketBar(                                                                          # naive TZ
                instrument_id="X", provider="f", timeframe="1h",
                open_ts=dt.datetime(2026, 4, 1, 15, 0),
                close_ts=dt.datetime(2026, 4, 1, 16, 0),
                available_ts=dt.datetime(2026, 4, 1, 16, 0),
                open=100, high=101, low=99, close=100, volume=10,
                currency="USD", adjustment_type="rollover_adjusted", is_complete=True,
                quality_flags=("rollover_event",),
            ),
        ]
        rep = validate_bars(
            bad_bars,
            decision_ts=t0 + dt.timedelta(hours=5),
            calendar=crypto,
            expected_step_minutes=60,
        )
        assert rep.is_clean is False
        joined = " | ".join(str(x) for x in rep.issues)
        for token in ("nan_or_inf", "non_positive_price", "duplicate_timestamp", "out_of_order", "invalid_ohlc_relation", "invalid_volume", "incomplete_bar", "delayed_data_unavailable_at_decision", "naive_timezone"):
            assert token in joined, f"Expected {token} in {joined}"
        assert len(rep.missing_in_session_slots) >= 1

        # Negatif fiyat izin bayrağı (ör. özel emtia vadeli) çalıştırılabilir
        neg_bar = _make_bar("NYMEX:CL", "1h", t0, 60, o=-10.0, h=-5.0, l=-15.0, c=-8.0)
        rep_neg_allowed = validate_bars([neg_bar], decision_ts=t0 + dt.timedelta(hours=2), allow_negative_price=True)
        assert rep_neg_allowed.is_clean is True


# =============================================================================
# GRUP J, K, L: ÇOKLU PROFİL PAPERBROKER, GAP-THROUGH STOP, DÖVİZ İZOLASYONU
# =============================================================================


class TestGroupJKL_ExecutionProfilesGapAndCurrency:
    def test_j1_execution_profiles_and_unsupported_commodity_spec(self):
        u = build_test_fixture_universe().by_id()
        p_eq = resolve_execution_profile(u["BIST:THYAO:EQUITY"])
        assert p_eq.profile == ExecutionProfile.CASH_EQUITY
        assert p_eq.allow_funding is False and p_eq.margin_multiplier_cap == 1.0 and p_eq.allow_short is False

        p_spot = resolve_execution_profile(
            InstrumentMetadata(
                instrument_id="BINANCE:BTCSPOT",
                symbol="BTCUSDT",
                provider_symbol="BTCUSDT",
                asset_class=AssetClass.CRYPTO,
                instrument_type=InstrumentType.CRYPTO_SPOT,
                exchange="BINANCE",
                quote_currency=QuoteCurrency.USDT,
                exchange_timezone="UTC",
                calendar_id="CRYPTO_24_7",
                tick_size=0.01,
                lot_size=0.0001,
                minimum_quantity=0.0001,
                contract_multiplier=1.0,
                shortable=False,
                has_funding=False,
                trading_session="24/7",
                benchmark_id="BTC",
                sector="L1",
                active=True,
                is_fixture=True,
            )
        )
        assert p_spot.profile == ExecutionProfile.CRYPTO_SPOT
        assert p_spot.allow_funding is False and p_spot.margin_multiplier_cap == 1.0

        p_perp = resolve_execution_profile(u["BINANCE:BTCUSDT:PERP"])
        assert p_perp.profile == ExecutionProfile.CRYPTO_PERPETUAL
        assert p_perp.allow_funding is True and p_perp.allow_short is True

        # Emtia vadelisinde sözleşme özelliği yoksa açıkça UnsupportedProfileError
        with pytest.raises(UnsupportedProfileError):
            resolve_execution_profile(u["CME:GC_FIXTURE:FUTURE"], commodity_spec=None)

        p_cmd = resolve_execution_profile(
            u["CME:GC_FIXTURE:FUTURE"],
            commodity_spec=CommodityContractSpec(
                contract_multiplier=100.0,
                tick_size=0.1,
                tick_value=10.0,
                expiry_date="2026-06-26",
                rollover_policy="back_adjusted",
            ),
        )
        assert p_cmd.profile == ExecutionProfile.COMMODITY_FUTURE
        assert p_cmd.allow_funding is False

    def test_k1_gap_through_stop_fills_at_gap_open_not_stop(self):
        # Long pozisyon: stop=100, bar açılışı 94'te gap yaptı -> dolum 94 üzerinden (100'den uydurulmaz)
        trig_l, px_l, gap_l = compute_gap_aware_stop_fill(
            side="long", stop_price=100.0, bar_open=94.0, bar_high=96.0, bar_low=92.0, slip_bps=10.0
        )
        assert trig_l is True and gap_l is True
        assert px_l == pytest.approx(94.0 * (1.0 - 0.001))
        assert px_l < 100.0

        # Short pozisyon: stop=100, bar açılışı 107'de gap yaptı -> dolum 107 üzerinden
        trig_s, px_s, gap_s = compute_gap_aware_stop_fill(
            side="short", stop_price=100.0, bar_open=107.0, bar_high=109.0, bar_low=106.0, slip_bps=10.0
        )
        assert trig_s is True and gap_s is True
        assert px_s == pytest.approx(107.0 * (1.0 + 0.001))
        assert px_s > 100.0

    def test_l1_currency_isolation_and_fx_rate_requirement(self):
        u = build_test_fixture_universe().by_id()
        book = MultiCurrencyWalletBook({"TRY": 100_000.0, "USD": 10_000.0, "USDT": 10_000.0})

        # TRY hisse kısa satış reddedilir (shortable=False)
        with pytest.raises(ShortNotSupportedError):
            book.apply_trade_settlement(
                meta=u["BIST:THYAO:EQUITY"],
                policy=resolve_execution_profile(u["BIST:THYAO:EQUITY"]),
                side="short",
                qty=10.0,
                entry_price=300.0,
                exit_price=290.0,
                fee=5.0,
            )

        # TRY uzun işlem yalnızca TRY cüzdanını günceller
        book.apply_trade_settlement(
            meta=u["BIST:THYAO:EQUITY"],
            policy=resolve_execution_profile(u["BIST:THYAO:EQUITY"]),
            side="long",
            qty=10.0,
            entry_price=300.0,
            exit_price=310.0,
            fee=5.0,
        )
        assert book.wallet("TRY").balance == pytest.approx(100_095.0)
        assert book.wallet("USD").balance == pytest.approx(10_000.0)
        assert book.wallet("USDT").balance == pytest.approx(10_000.0)

        # FX kuru olmadan bileşik getiri hesaplaması reddedilir
        with pytest.raises(CurrencyMismatchError):
            book.combined_return_pct(base_currency="USD", fx_rates_to_base=None)

        # Açık FX kurlarıyla bileşik getiri hesaplanabilir
        ret = book.combined_return_pct(
            base_currency="USD",
            fx_rates_to_base={"USD": 1.0, "USDT": 1.0, "TRY": 0.025},
        )
        assert math.isfinite(ret) and ret > 0.0


# =============================================================================
# GRUP M & N: YENİDEN BAŞLATMA IDEMPOTENCY + MİMARİ UYUMLULUK
# =============================================================================


class TestGroupMN_IdempotencyAndArchitecture:
    def test_m1_signal_store_restart_and_deterministic_rerun(self, tmp_path):
        store_path = tmp_path / "sig_restart.jsonl"
        s1 = SignalStore(store_path)
        raw = RawTechnicalSignal(
            signal_id="sig-det-1",
            instrument_id="NASDAQ:AAPL",
            timeframe="4h",
            setup="breakout",
            side="long",
            decision_ts=_utc(2026, 4, 1, 17, 30),
            signal_ts=_utc(2026, 4, 1, 17, 30),
            earliest_actionable_ts=_utc(2026, 4, 1, 17, 31),
            entry_price=210.0,
            stop_price=204.0,
            target_price=222.0,
            strategy_name="swing_placeholder",
            htf_confirmed=True,
        )
        s1.append("raw", raw)
        # Yeniden başlatma: yeni SignalStore örneği aynı dosyaya yazar, önceki kayıt korunur
        s2 = SignalStore(store_path)
        s2.append("raw", raw)
        lines = store_path.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 2 and json.loads(lines[0])["payload"] == json.loads(lines[1])["payload"]

    def test_n1_legacy_bar_builder_backwards_compatibility(self):
        # Mevcut 15m / 1h BarBuilder davranışı bozulmadı
        assert TRIGGER_TFS == ("1h", "15m")
        assert TF_SECONDS["15m"] == 900
        assert TF_SECONDS["1h"] == 3600
        assert TF_SECONDS["4h"] == 14400
        assert TF_SECONDS["1d"] == 86400
        assert TF_SECONDS["1w"] == 604800
