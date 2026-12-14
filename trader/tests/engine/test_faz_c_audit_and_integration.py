"""PAKET 2 — FAZ C Gercek Motor Entegrasyonu, 15 Strateji-TF, 7 Cikis, FSM Restart ve 97 Enstruman Denetimi.

Sifir ag cagrisi, tamamen cevrimdisi. Her strateji (S01A..S05A), her 15 TF cifti, her 7 cikis politikasi
(EX-A..EX-G), F01-F26 ozellik zinciri, StateStore uzerinden Retest/Darvas FSM restart kaliciligi,
gunlukten 4H/1H upsampling engeli, zaman damgasi sizintisi korumasi ve 8 stratejinin tamamini
tetikleyen coklu-rejimli 97 enstruman yuk testi gercek Engine uzerinden dogrulanir.
"""
from __future__ import annotations

import datetime as dt
import math
import time
from dataclasses import replace
from pathlib import Path

import pytest

from trader_core.filelock import peak_rss_mib
from trader_engine.clock import SimClock
from trader_engine.config import load_engine_config
from trader_engine.engine import build_engine
from trader_engine.errors import DataError
from trader_engine.instruments import (
    AssetClass,
    InstrumentMetadata,
    InstrumentType,
    QuoteCurrency,
    UniverseCapacitySpec,
    UniverseSpec,
    build_test_fixture_universe,
)
from trader_engine.market_calendar import (
    aggregate_1h_bars,
    aggregate_4h_bars,
    build_fixture_calendars,
)
from trader_engine.marketdata.adapter import MarketBar, OfflineFixtureMarketDataAdapter
from trader_engine.precomputed import MultiMarketPrecomputedSource
from trader_engine.signal_only import (
    FilteredSignal,
    MLEvaluatedSignal,
    SignalStore,
    UserManualTradeRecord,
)
from trader_engine.strategy_runner import MultiMarketWindowedSource
from trader_engine.swing import (
    FEATURE_IDS_R21,
    FROZEN_8_SPECS,
    SUPPORTED_15_PAIRS,
    Frozen8StrategyEngine,
    NotificationStage,
    build_signal_only_producer,
)
from trader_engine.swing.indicators import bollinger_bands, ema, sma

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


def _utc(y: int, m: int, d: int, H: int = 0, M: int = 0) -> dt.datetime:
    return dt.datetime(y, m, d, H, M, tzinfo=dt.timezone.utc)


def _mbar(
    iid: str,
    tf: str,
    open_ts: dt.datetime,
    minutes: int,
    o: float,
    h: float,
    l: float,
    c: float,
    v: float = 1000.0,
    cur: str = "USD",
    is_complete: bool = True,
) -> MarketBar:
    close_ts = open_ts + dt.timedelta(minutes=minutes)
    return MarketBar(
        instrument_id=iid,
        provider="fixture",
        timeframe=tf,
        open_ts=open_ts,
        close_ts=close_ts,
        available_ts=close_ts,
        open=o,
        high=h,
        low=l,
        close=c,
        volume=v,
        currency=cur,
        adjustment_type="none",
        is_complete=is_complete,
        quality_flags=(),
    )


def _step_min(tf: str) -> int:
    return {"1h": 60, "4h": 240, "1d": 1440, "1w": 10080}[tf]


def _make_signal_only_cfg(tmp_path: Path, tag: str):
    base = load_engine_config(CONFIG_DIR / "engine.base.json", CONFIG_DIR / "engine.learner.json")
    return replace(
        base,
        mode="signal_only",
        strategy="swing_r2_1",
        var_dir=str(tmp_path / f"var_{tag}"),
        history_dir=str(tmp_path / f"hist_{tag}"),
        market_db=str(tmp_path / f"m_{tag}.sqlite"),
        kill_file=str(tmp_path / f"KILL_{tag}"),
        pause_file=str(tmp_path / f"PAUSE_{tag}"),
        live=None,
        optional_pairs=(),
        retired_pairs=(),
        max_positions=None,
        clusters={},
        kume_risk=None,
    )


def _align_htf(iid: str, htf: str, n_htf: int, end_ts: dt.datetime, *, direction: str = "up", slope: float = 1.0) -> list[MarketBar]:
    hm = _step_min(htf)
    bars: list[MarketBar] = []
    for i in range(n_htf):
        ots = end_ts - dt.timedelta(minutes=hm * (n_htf - i))
        c = (100.0 + slope * i) if direction == "up" else (500.0 - slope * i)
        o = c - (0.3 if direction == "up" else -0.3)
        bars.append(_mbar(iid, htf, ots, hm, o, max(o, c) + 0.6, min(o, c) - 0.6, c, 3000.0))
    return bars


def _build_positive_series(
    sid: str, iid: str, tf: str, htf: str, t0: dt.datetime
) -> tuple[list[MarketBar], list[MarketBar], list[int]]:
    """Her strateji icin gercek OHLCV uzerinden ENTRY_READY ureten (ltf, htf, step_end_indices) dondurur.

    FSM stratejileri (S02A, S02B, S03B) cok adimli bar ilerleyisi gerektirir -> step_end_indices bu adimlari verir.
    """
    sm = _step_min(tf)
    spec = FROZEN_8_SPECS[sid]
    n_ltf = max(spec.ltf_min_bars + 25, 160)
    n_htf = max(spec.htf_min_bars + 15, 70)

    if sid in ("S01A", "S01B"):
        bars: list[MarketBar] = []
        for i in range(n_ltf - 1):
            c = 100.0 + 0.35 * i + (0.2 if i % 2 == 0 else -0.2)
            o = c - 0.25
            bars.append(_mbar(iid, tf, t0 + dt.timedelta(minutes=sm * i), sm, o, c + 0.8, o - 0.8, c, 1500.0))
        e20_val = ema([b.close for b in bars] + [bars[-1].close], 20)[-1]
        # Son bar: EMA20'ye dokunup guclu yukari kapanis (close_pos >= 0.80, stop mesafesi 0.5..2.5 ATR icinde)
        ots = t0 + dt.timedelta(minutes=sm * (n_ltf - 1))
        lo = e20_val - 0.3
        cl = e20_val + 1.0
        hi = cl + 0.15
        op = e20_val + 0.1
        bars.append(_mbar(iid, tf, ots, sm, op, hi, lo, cl, 1800.0))
        htf_bars = _align_htf(iid, htf, n_htf, bars[-1].close_ts, direction="up", slope=1.2)
        return bars, htf_bars, [len(bars)]

    if sid in ("S02A", "S02B"):
        bars = []
        # Yatay kanal (100..102) -> kirilim bari (index n_ltf-2) -> dar/dusuk hacimli retest bari (index n_ltf-1)
        for i in range(n_ltf - 2):
            c = 100.0 + (0.8 if (i % 4) in (1, 2) else -0.4)
            o = c - 0.15
            bars.append(_mbar(iid, tf, t0 + dt.timedelta(minutes=sm * i), sm, o, c + 1.1, c - 1.1, c, 1000.0))
        # Kirilim bari: 20-bar Donchian ustunu (101.9) guclu hacimle (2200 >= 1.5*1000) kirar
        idx_bo = n_ltf - 2
        bars.append(_mbar(iid, tf, t0 + dt.timedelta(minutes=sm * idx_bo), sm, 101.5, 104.2, 101.2, 104.0, 2200.0))
        # Retest bari (t_bo + 1): L_bo ~ 101.9 seviyesine dokunur, Range < ATR (~2.2), Vol < 0.85*1000, close_pos >= 0.65
        idx_rt = n_ltf - 1
        bars.append(_mbar(iid, tf, t0 + dt.timedelta(minutes=sm * idx_rt), sm, 102.2, 103.5, 102.0, 103.35, 600.0))
        htf_bars = _align_htf(iid, htf, n_htf, bars[-1].close_ts, direction="up", slope=0.8)
        return bars, htf_bars, [len(bars) - 1, len(bars)]

    if sid == "S03A":
        bars = []
        for i in range(n_ltf - 1):
            c = 100.0 + 0.1 * i
            bars.append(_mbar(iid, tf, t0 + dt.timedelta(minutes=sm * i), sm, c - 0.3, c + 0.6, c - 0.6, c, 1200.0))
        last_c = bars[-1].close + 2.5
        bars.append(_mbar(iid, tf, t0 + dt.timedelta(minutes=sm * (n_ltf - 1)), sm, last_c - 1.0, last_c + 0.3, last_c - 1.2, last_c, 2200.0))
        htf_bars = _align_htf(iid, htf, n_htf, bars[-1].close_ts, direction="up", slope=0.8)
        return bars, htf_bars, [len(bars)]

    if sid == "S03B":
        # Darvas 9-durumlu FSM: 255 bar yukselis -> yeni zirve -> 3 bar tavan onay -> 3 bar taban onay -> 4 bar kutu -> hacimli kirilim
        bars = []
        n_base = 255
        for i in range(n_base):
            c = 100.0 + 0.25 * i
            bars.append(_mbar(iid, tf, t0 + dt.timedelta(minutes=sm * i), sm, c - 0.4, c + 0.9, c - 0.9, c, 1000.0))
        top_anchor = bars[-1].high + 3.0
        bot_anchor = top_anchor - 4.0  # Kutu yuksekligi = 4.0 (~2.2 ATR, [0.8..4.0] ATR icinde)
        step_ends: list[int] = []
        # 1 bar: yeni zirve (BOX_TOP_CANDIDATE)
        seq = [(top_anchor - 1.0, top_anchor, bot_anchor + 0.5, top_anchor - 0.6, 1000.0)]
        # 3 bar: tavan asilmaz (BOX_BOTTOM_CANDIDATE; frozen_top=top_anchor)
        for _ in range(3):
            seq.append((top_anchor - 1.5, top_anchor - 0.5, bot_anchor, top_anchor - 1.2, 1000.0))
        # 3 bar: taban kirilmaz (BOX_ACTIVE; frozen_bottom=bot_anchor)
        for _ in range(3):
            seq.append((bot_anchor + 1.0, top_anchor - 0.8, bot_anchor + 0.3, bot_anchor + 1.5, 1000.0))
        # 3 bar: kutu icinde bekleme (box_bars=1,2,3)
        for _ in range(3):
            seq.append((bot_anchor + 1.5, top_anchor - 0.4, bot_anchor + 0.6, top_anchor - 0.8, 1000.0))
        # 4. bar BOX_ACTIVE: hacimli kirilim (c > frozen_top, vol >= 1.5*vol_sma) -> BREAKOUT (ENTRY_READY)
        seq.append((top_anchor - 0.2, top_anchor + 1.6, top_anchor - 0.4, top_anchor + 1.1, 2200.0))
        for k, (o, h, l, c, v) in enumerate(seq):
            idx = n_base + k
            bars.append(_mbar(iid, tf, t0 + dt.timedelta(minutes=sm * idx), sm, o, h, l, c, v))
            step_ends.append(len(bars))
        htf_bars = _align_htf(iid, htf, n_htf, bars[-1].close_ts, direction="up", slope=1.0)
        return bars, htf_bars, step_ends

    if sid == "S04A":
        # Once yuksek volatilite (bbw genis), son 15 bar dar sikisma (bbw <= p20), son bar ust bandi kirarak genisler
        bars = []
        for i in range(n_ltf - 1):
            if i < n_ltf - 16:
                amp = 3.2 if (i % 2 == 0) else -3.2
                c = 100.0 + 0.05 * i + amp
            else:
                # Dar sikisma
                amp = 0.08 if (i % 2 == 0) else -0.08
                c = 108.0 + amp
            o = c - 0.05
            bars.append(_mbar(iid, tf, t0 + dt.timedelta(minutes=sm * i), sm, o, c + 0.5, c - 0.5, c, 1200.0))
        _, up, _, _ = bollinger_bands([b.close for b in bars], 20, 2.0)
        brk_c = up[-1] + 1.8
        bars.append(_mbar(iid, tf, t0 + dt.timedelta(minutes=sm * (n_ltf - 1)), sm, up[-1] - 0.1, brk_c + 0.3, up[-1] - 0.2, brk_c, 2200.0))
        htf_bars = _align_htf(iid, htf, n_htf, bars[-1].close_ts, direction="up", slope=0.6)
        return bars, htf_bars, [len(bars)]

    if sid == "S05A":
        # Weinstein 1D -> 1W: yukselen 1D SMA50'ye dokunup ustunde kapanis + 1W Stage 2 (SMA10 > SMA40, ikisi de yukselen)
        bars = []
        for i in range(n_ltf - 1):
            c = 100.0 + 0.5 * i
            bars.append(_mbar(iid, tf, t0 + dt.timedelta(minutes=sm * i), sm, c - 0.4, c + 1.4, c - 1.4, c, 1500.0))
        s50 = sma([b.close for b in bars] + [bars[-1].close], 50)[-1]
        bars.append(_mbar(iid, tf, t0 + dt.timedelta(minutes=sm * (n_ltf - 1)), sm, s50 + 0.2, s50 + 3.0, s50 - 0.6, s50 + 2.2, 1800.0))
        htf_bars = _align_htf(iid, htf, n_htf, bars[-1].close_ts, direction="up", slope=1.5)
        return bars, htf_bars, [len(bars)]

    raise ValueError(f"bilinmeyen strateji: {sid}")


# =============================================================================
# 1. TUM 15 STRATEJI-TF CIFTINDE POZITIF ENTRY_READY + POZITIF GELECEK VERI DEGISMEZLIGI
# =============================================================================


@pytest.mark.parametrize("sid,tf", SUPPORTED_15_PAIRS)
def test_each_15_strategy_tf_positive_entry_and_positive_lookahead_invariance(sid: str, tf: str):
    """Her 15 strateji-TF kombinasyonu gercek pozitif ENTRY_READY uretir ve gelecek bar eklenince degismez."""
    spec = FROZEN_8_SPECS[sid]
    htf = spec.htf_map[tf]
    u = build_test_fixture_universe().by_id()
    btc = u["BINANCE:BTCUSDT:PERP"]
    t0 = _utc(2024, 1, 1, 0, 0)

    ltf, htf_bars, step_ends = _build_positive_series(sid, btc.instrument_id, tf, htf, t0)

    # A. Normal calistirma -> gercek ENTRY_READY uretmeli (WATCHLIST degil!)
    eng_clean = Frozen8StrategyEngine()
    out_clean = None
    for end_idx in step_ends:
        d_ts = ltf[end_idx - 1].close_ts
        out_clean = eng_clean.evaluate_strategy(
            sid, meta=btc, timeframe=tf, ltf_bars=ltf[:end_idx], htf_bars=htf_bars, decision_ts=d_ts
        )
    assert out_clean is not None
    assert out_clean.stage == NotificationStage.ENTRY_READY, f"{sid}@{tf} ENTRY_READY uretmedi: {out_clean}"
    assert out_clean.direction == "long"
    assert out_clean.initial_stop is not None and out_clean.signal_close is not None
    assert out_clean.initial_stop < out_clean.signal_close
    assert out_clean.signal_bar_close_ts == ltf[-1].close_ts

    # B. Pozitif sinyal uzerinde gelecek veri + kapanmamis bar pertürbasyonu degismezligi
    sm = _step_min(tf)
    hm = _step_min(htf)
    future_ltf = _mbar(btc.instrument_id, tf, ltf[-1].close_ts, sm, 99999.0, 99999.0, 1.0, 1.0, 999999.0)
    incomplete_ltf = _mbar(
        btc.instrument_id, tf, ltf[-1].open_ts, sm, 50.0, 5000.0, 1.0, 1.0, 999999.0, is_complete=False
    )
    future_htf = _mbar(btc.instrument_id, htf, htf_bars[-1].close_ts, hm, 1.0, 1.0, 0.1, 0.1, 999999.0)

    eng_fut = Frozen8StrategyEngine()
    out_fut = None
    for end_idx in step_ends:
        d_ts = ltf[end_idx - 1].close_ts
        out_fut = eng_fut.evaluate_strategy(
            sid,
            meta=btc,
            timeframe=tf,
            ltf_bars=ltf[:end_idx] + [incomplete_ltf, future_ltf],
            htf_bars=htf_bars + [future_htf],
            decision_ts=d_ts,
        )
    assert out_fut is not None
    assert out_fut.stage == NotificationStage.ENTRY_READY
    assert out_fut.direction == out_clean.direction
    assert out_fut.signal_close == pytest.approx(out_clean.signal_close)
    assert out_fut.initial_stop == pytest.approx(out_clean.initial_stop)
    assert out_fut.signal_bar_close_ts == out_clean.signal_bar_close_ts


# =============================================================================
# 2. GUNLUK BARDAN 4H / 1H UPSAMPLING ENGELI + S05A 1D/1W ENTEGRASYONU
# =============================================================================


def test_no_upsampling_from_daily_to_4h_or_1h_and_s05a_1d_1w_engine_integration(tmp_path: Path):
    """1D barindan 4H veya 1H bar uretilmesi engellenir; S05A 1D->1W gercek Engine uzerinden sinyal uretir."""
    cals = build_fixture_calendars()
    u = build_test_fixture_universe()
    btc = u.by_id()["BINANCE:BTCUSDT:PERP"]
    cal = cals.get(btc.calendar_id, allow_fixture=True)

    # 380 gunluk bar (~54 tam hafta >= 50 haftalik warmup) + son barda SMA50 pullback
    t0 = _utc(2024, 1, 1, 0, 0)
    daily_bars: list[MarketBar] = []
    for i in range(380):
        c = 100.0 + 0.5 * i
        daily_bars.append(_mbar(btc.instrument_id, "1d", t0 + dt.timedelta(days=i), 1440, c - 0.5, c + 1.5, c - 1.5, c, 2000.0, "USDT"))
    s50 = sma([b.close for b in daily_bars] + [daily_bars[-1].close], 50)[-1]
    last_open = t0 + dt.timedelta(days=380)
    daily_bars.append(_mbar(btc.instrument_id, "1d", last_open, 1440, s50 + 0.2, s50 + 3.0, s50 - 0.6, s50 + 2.2, 2400.0, "USDT"))

    # 1. Dogrudan aggregate_4h_bars ve aggregate_1h_bars 1D veriyi reddetmeli
    with pytest.raises(DataError, match="upsampling yasak"):
        aggregate_4h_bars(daily_bars[:5], cal)
    with pytest.raises(DataError, match="upsampling yasak"):
        aggregate_1h_bars(daily_bars[:5], cal)

    # 2. MultiMarketWindowedSource & MultiMarketPrecomputedSource 1D tabanindan 4h/1h uretmemeli
    adapter = OfflineFixtureMarketDataAdapter(daily_bars)
    d_ts = daily_bars[-1].close_ts
    win = MultiMarketWindowedSource(adapter, cals, allow_fixture_calendars=True)
    snap_m04 = win.build_frames(btc, base_tf="1d", start_utc=t0, decision_ts=d_ts, architecture="M04")
    assert "4h" not in snap_m04["frames"] and "1h" not in snap_m04["frames"]
    assert "1d" in snap_m04["frames"] and "1w" in snap_m04["frames"]
    assert len(snap_m04["frames"]["1w"]) >= 50

    pre = MultiMarketPrecomputedSource(adapter, cals, allow_fixture_calendars=True)
    pre.precompute(btc, base_tf="1d", start_utc=t0, end_utc=d_ts, architecture="M05")
    psnap = pre.slice_at(btc, base_tf="1d", decision_ts=d_ts, architecture="M05")
    assert "4h" not in psnap and "1h" not in psnap
    assert len(psnap["1d"]) == len(snap_m04["frames"]["1d"])
    assert len(psnap["1w"]) == len(snap_m04["frames"]["1w"])

    # 3. Gercek Engine uzerinden S05A (1d -> 1w) uctan uca calistirma
    u_one = UniverseSpec(schema="s05a_test", capacity=UniverseCapacitySpec(0, 0, 1, 0), instruments=(btc,), is_fixture=True)
    strat_eng = Frozen8StrategyEngine(enabled_strategies=("S05A",))
    producer = build_signal_only_producer(universe_by_id=u_one.by_id(), strategy_engine=strat_eng)
    cfg = _make_signal_only_cfg(tmp_path, "s05a")
    eng = build_engine(cfg, clock=SimClock(d_ts), signal_producer=producer, universe=u_one, calendar_registry=cals, market_adapter=adapter)
    try:
        out = eng.run_signal_only_cycle(d_ts, base_tf="1d", architecture="M06", allow_fixture_calendars=True, lookback_days=400)
        assert len(out["raw"]) == 1
        sig = out["raw"][0]
        assert sig.strategy_id == "S05A" and sig.timeframe == "1d" and sig.higher_timeframes == ("1w",)
        assert sig.metadata["features_r21"]["values"]["F01"] is not None
        assert sig.metadata["features_r21"]["values"]["F13"] is None
        assert "external_data_required" in sig.metadata["features_r21"]["missing_reasons"]["F13"]
    finally:
        eng.state.close()
        eng.ledger.close()


# =============================================================================
# 3. build_signal_only_producer ZAMAN DAMGASI SIZINTISI & F01-F26 ENTEGRASYONU
# =============================================================================


def test_producer_timestamp_leak_prevented_and_f01_f26_wired_without_fabrication():
    """build_signal_only_producer gelecek/kapanmamis barin close_ts'ini okumaz ve F01-F26'yi durustce baglar."""
    u = build_test_fixture_universe().by_id()
    btc = u["BINANCE:BTCUSDT:PERP"]
    t0 = _utc(2025, 1, 1, 0, 0)
    ltf, htf, _ = _build_positive_series("S03A", btc.instrument_id, "4h", "1d", t0)
    d_ts = ltf[-1].close_ts

    # Sona kapanmamis ve gelecekte kapanacak 2 bar ekle -> zaman damgasi SIZMAMALI
    trailing_future = _mbar(btc.instrument_id, "4h", d_ts, 240, 200.0, 205.0, 199.0, 204.0, 9999.0)
    trailing_incomplete = _mbar(btc.instrument_id, "4h", d_ts - dt.timedelta(hours=4), 240, 200.0, 205.0, 199.0, 204.0, 9999.0, is_complete=False)

    strat_eng = Frozen8StrategyEngine(enabled_strategies=("S03A",))
    fv_sink = {}
    producer = build_signal_only_producer(
        universe_by_id={btc.instrument_id: btc},
        strategy_engine=strat_eng,
        feature_vectors_sink=fv_sink,
        estimated_cost_bps=10.0,
    )
    snap = {btc.instrument_id: {"frames": {"4h": ltf + [trailing_incomplete, trailing_future], "1d": htf}}}
    sigs = producer(snap, d_ts)
    assert len(sigs) == 1
    sig = sigs[0]

    # Zaman damgalari trailing_future'dan degil, d_ts'teki kapanmis son bardan gelmeli
    assert sig.metadata["signal_bar_close_ts"] == d_ts.isoformat()
    assert sig.expiry_ts == d_ts + dt.timedelta(minutes=240)
    assert sig.signal_ts < trailing_future.close_ts

    # F01-F26 gercek sinyal uretim zincirinde kayitli ve dis veriler sahte degil
    feats = sig.metadata["features_r21"]
    assert set(feats["values"].keys()) == set(FEATURE_IDS_R21)
    assert sig.signal_id in fv_sink
    for local_fid in ("F01", "F02", "F03", "F04", "F05", "F06", "F07", "F08", "F11", "F12", "F15", "F16", "F17", "F18", "F19", "F20", "F21", "F22", "F25"):
        assert feats["values"][local_fid] is not None, f"{local_fid} beklenmedik bicimde None"
    for ext_fid in ("F10", "F13", "F14", "F23", "F24"):
        assert feats["values"][ext_fid] is None, f"{ext_fid} harici veri yokken sahte deger uretti"
        assert "external_data_required" in feats["missing_reasons"][ext_fid]


# =============================================================================
# 4. RETEST (S02A/S02B) & DARVAS (S03B) GERCEK STATESTORE RESTART KALICILIGI
# =============================================================================


def test_retest_and_darvas_fsm_real_statestore_restart_persistence(tmp_path: Path):
    """Retest ve Darvas FSM durumlari gercek Engine.run_signal_only_cycle -> StateStore restart sonrasinda devam eder."""
    u = build_test_fixture_universe()
    btc = u.by_id()["BINANCE:BTCUSDT:PERP"]
    u_one = UniverseSpec(schema="fsm_restart", capacity=UniverseCapacitySpec(0, 0, 1, 0), instruments=(btc,), is_fixture=True)
    t0 = _utc(2024, 1, 1, 0, 0)

    # S02B (Retest) ve S03B (Darvas) ayri motorlarda gercek StateStore restart ile dogrulanir
    for sid in ("S02A", "S02B", "S03B"):
        ltf, htf, step_ends = _build_positive_series(sid, btc.instrument_id, "4h", "1d", t0)
        cfg = _make_signal_only_cfg(tmp_path, f"fsm_{sid}")

        # 1. Oturum: son bar haric tum ara adimlari calistir -> FSM ara durumda (WAITING_RETEST / BOX_ACTIVE) StateStore'a yazilir
        eng1_strat = Frozen8StrategyEngine(enabled_strategies=(sid,))
        prod1 = build_signal_only_producer(universe_by_id=u_one.by_id(), strategy_engine=eng1_strat)
        eng1 = build_engine(cfg, clock=SimClock(ltf[step_ends[0] - 1].close_ts), signal_producer=prod1, universe=u_one)
        try:
            for end_idx in step_ends[:-1]:
                d_ts = ltf[end_idx - 1].close_ts
                snap = {btc.instrument_id: {"frames": {"4h": ltf[:end_idx], "1d": htf}}}
                out = eng1.run_signal_only_cycle(d_ts, market_snapshot=snap)
                assert out["raw"] == []
            saved = eng1.state.kv_get("swing_fsm_state")
            assert isinstance(saved, dict)
            if sid in ("S02A", "S02B"):
                assert any(v["state"] == "WAITING_RETEST" for v in saved["retest"].values())
            else:
                assert any(v["state"] == "BOX_ACTIVE" for v in saved["darvas"].values())
        finally:
            eng1.state.close()
            eng1.ledger.close()

        # 2. Oturum (GERCEK RESTART): sifir bellekle yeni Frozen8StrategyEngine -> build_engine StateStore'dan yukler
        eng2_strat = Frozen8StrategyEngine(enabled_strategies=(sid,))
        assert eng2_strat.retest_fsms == {} and eng2_strat.darvas_fsms == {}
        prod2 = build_signal_only_producer(universe_by_id=u_one.by_id(), strategy_engine=eng2_strat)
        final_ts = ltf[step_ends[-1] - 1].close_ts
        eng2 = build_engine(cfg, clock=SimClock(final_ts), signal_producer=prod2, universe=u_one)
        try:
            # Kayan pencere testi: son 260 barlik sabit boyutlu pencereyle (bar_idx artmasa bile) calismali!
            win_slice = ltf[-260:] if len(ltf) > 260 else ltf
            snap_final = {btc.instrument_id: {"frames": {"4h": win_slice, "1d": htf}}}
            out_final = eng2.run_signal_only_cycle(final_ts, market_snapshot=snap_final)
            assert len(out_final["raw"]) == 1, f"{sid} restart sonrasi ENTRY_READY uretmedi"
            assert out_final["raw"][0].strategy_id == sid
        finally:
            eng2.state.close()
            eng2.ledger.close()


# =============================================================================
# 5. 7 BAGIMSIZ CIKIS POLITIKASI (EX-A..EX-G) + SANAL ISLEM + LEARNING LEDGER + RESTART
# =============================================================================


def test_all_7_exit_policies_wired_in_real_engine_virtual_lifecycle_and_learning_records(tmp_path: Path):
    """EX-A..EX-G gercek Engine -> SignalOnlyPipeline -> SignalStore -> StateStore -> LearningRecordLedger zincirinde calisir."""
    u = build_test_fixture_universe()
    btc = u.by_id()["BINANCE:BTCUSDT:PERP"]
    t0 = _utc(2025, 1, 1, 0, 0)
    ltf, htf, _ = _build_positive_series("S03A", btc.instrument_id, "4h", "1d", t0)
    d_ts = ltf[-1].close_ts

    policies = ("EX-A", "EX-B", "EX-C", "EX-D", "EX-E", "EX-F", "EX-G")
    for idx, pol in enumerate(policies):
        cfg = _make_signal_only_cfg(tmp_path, f"exit_{pol.replace('-', '')}")
        strat_eng = Frozen8StrategyEngine(enabled_strategies=("S03A",))
        prod = build_signal_only_producer(universe_by_id={btc.instrument_id: btc}, strategy_engine=strat_eng)

        # EX-G'de karsi-olgu (reddedilen sinyal) takibini de dogrula
        is_cf = (pol == "EX-G")
        ml_eval = (
            (lambda flt: MLEvaluatedSignal(filtered=flt, ml_model_id="shadow_v1", ml_probability=0.22, ml_status="rejected"))
            if is_cf
            else None
        )
        eng = build_engine(cfg, clock=SimClock(d_ts), signal_producer=prod, ml_evaluator=ml_eval)
        try:
            out = eng.run_signal_only_cycle(d_ts, market_snapshot={btc.instrument_id: {"frames": {"4h": ltf, "1d": htf}}})
            assert len(out["notifiable"]) == 1
            ntf = out["notifiable"][0]
            raw = out["raw"][0]
            pipe = eng.signal_only_pipeline
            assert pipe is not None

            # ML pasifken ml_score kesinlikle None; reddedilende ml_rejected kayitli
            if not is_cf:
                assert pipe.learning_ledger.ml_accepted[raw.signal_id]["ml_score"] is None
                assert raw.signal_id in pipe.learning_ledger.telegram_sent
            else:
                assert raw.signal_id in pipe.learning_ledger.ml_rejected
                assert raw.signal_id not in pipe.learning_ledger.telegram_sent

            # Sanal pozisyonu ilgili cikis politikasiyla ac ve StateStore'a kaydet
            entry_p = raw.entry_price
            stop_p = raw.stop_price
            risk = entry_p - stop_p
            pipe.track_virtual_position(
                ntf,
                quote_currency="USDT",
                execution_profile="CRYPTO_PERPETUAL",
                qty=1.0,
                opened_at=d_ts,
                exit_policy=pol,
                entry_bar_idx=0,
                entry_atr=risk / 2.0,
                counterfactual=is_cf,
            )
            eng.save_signal_only_state()

            # Manuel kullanici islemi kaydi (EX-A uzerinde dogrula)
            if pol == "EX-A":
                pipe.record_manual_trade(
                    UserManualTradeRecord(
                        manual_trade_id="man-1",
                        related_signal_id=raw.signal_id,
                        instrument_id=btc.instrument_id,
                        side="long",
                        executed_at=d_ts + dt.timedelta(minutes=5),
                        executed_price=entry_p + 0.1,
                        qty=1.0,
                        quote_currency="USDT",
                    )
                )
                assert raw.signal_id in pipe.learning_ledger.user_manual_trades

            # Her politika icin belirleyici bar adimlari (EX-C'de restart dahil)
            if pol == "EX-A":
                bar1 = _mbar(btc.instrument_id, "4h", d_ts, 240, entry_p, entry_p + 0.5, entry_p - 0.5, entry_p - 0.3)
                evs = eng.step_virtual_positions({btc.instrument_id: bar1}, bar_idx=1, close_exit_ref_by_instrument={btc.instrument_id: entry_p})
                assert any(e["action"] == "EXIT" and e["reason"] == "ex_a_close_below_ref" for e in evs)
            elif pol == "EX-B":
                # 1. bar yukselir -> Chandelier stop yukari tasinir; 2. bar yeni stopu kirar -> EXIT
                bar1 = _mbar(btc.instrument_id, "4h", d_ts, 240, entry_p, entry_p + 4.0 * risk, entry_p, entry_p + 3.5 * risk)
                evs1 = eng.step_virtual_positions({btc.instrument_id: bar1}, bar_idx=1)
                assert evs1[0]["action"] == "STOP_UPDATE" and evs1[0]["active_stop"] > stop_p
                new_sl = evs1[0]["active_stop"]
                bar2 = _mbar(btc.instrument_id, "4h", d_ts + dt.timedelta(hours=4), 240, new_sl + 0.5, new_sl + 1.0, new_sl - 0.5, new_sl - 0.2)
                evs2 = eng.step_virtual_positions({btc.instrument_id: bar2}, bar_idx=2)
                assert evs2[0]["action"] == "EXIT" and evs2[0]["exit_price"] == pytest.approx(new_sl)
            elif pol == "EX-C":
                # 1. bar 2R kismi kar al (%40) + BE -> restart -> 2. bar BE stopundan cikis (%60)
                bar1 = _mbar(btc.instrument_id, "4h", d_ts, 240, entry_p, entry_p + 2.2 * risk, entry_p, entry_p + 2.1 * risk)
                evs1 = eng.step_virtual_positions({btc.instrument_id: bar1}, bar_idx=1)
                assert evs1[0]["action"] == "PARTIAL_EXIT" and evs1[0]["closed_qty_frac"] == pytest.approx(0.40)
                # Restart testi: eng'i kapat, yeni eng_r ile StateStore'dan devralip kalan %60'i kapat
                eng.state.close()
                eng.ledger.close()
                eng = build_engine(cfg, clock=SimClock(d_ts + dt.timedelta(hours=4)), signal_producer=prod)
                pipe = eng.signal_only_pipeline
                bar2 = _mbar(btc.instrument_id, "4h", d_ts + dt.timedelta(hours=4), 240, entry_p + 0.5, entry_p + 0.6, stop_p, stop_p)
                evs2 = eng.step_virtual_positions({btc.instrument_id: bar2}, bar_idx=2)
                assert evs2[0]["action"] == "EXIT" and evs2[0]["closed_qty_frac"] == pytest.approx(0.60)
            elif pol == "EX-D":
                bar1 = _mbar(btc.instrument_id, "4h", d_ts, 240, entry_p, entry_p + 0.2, entry_p - 0.6, entry_p - 0.5)
                evs = eng.step_virtual_positions({btc.instrument_id: bar1}, bar_idx=1, confirmed_hl_by_instrument={btc.instrument_id: entry_p - 0.2})
                assert evs[0]["action"] == "EXIT" and evs[0]["reason"] == "ex_d_confirmed_hl_broken"
            elif pol == "EX-E":
                bar8 = _mbar(btc.instrument_id, "4h", d_ts + dt.timedelta(hours=32), 240, entry_p, entry_p + 0.1, entry_p - 0.1, entry_p + 0.05)
                evs = eng.step_virtual_positions({btc.instrument_id: bar8}, bar_idx=8)
                assert evs[0]["action"] == "EXIT" and evs[0]["reason"] == "ex_e_time_stop_insufficient_progress"
            elif pol == "EX-F":
                bar1 = _mbar(btc.instrument_id, "4h", d_ts, 240, entry_p, entry_p + 1.2 * risk, entry_p, entry_p + 1.1 * risk)
                evs1 = eng.step_virtual_positions({btc.instrument_id: bar1}, bar_idx=1)
                assert evs1[0]["action"] == "STOP_UPDATE" and evs1[0]["active_stop"] >= entry_p
                bar2 = _mbar(btc.instrument_id, "4h", d_ts + dt.timedelta(hours=4), 240, entry_p - 0.2, entry_p, entry_p - 0.5, entry_p - 0.4)
                evs2 = eng.step_virtual_positions({btc.instrument_id: bar2}, bar_idx=2)
                assert evs2[0]["action"] == "EXIT" and evs2[0]["reason"] == "gap_through_stop_hit"
            elif pol == "EX-G":
                bar1 = _mbar(btc.instrument_id, "4h", d_ts, 240, entry_p, entry_p + 2.5 * risk, entry_p, entry_p + 2.2 * risk)
                evs = eng.step_virtual_positions({btc.instrument_id: bar1}, bar_idx=1)
                assert evs[0]["action"] == "EXIT" and evs[0]["reason"] == "ex_g_fixed_r_target"

            # LearningRecordLedger + SignalStore sanal sonuc kaydi (reddedilen EX-G dahil)
            assert raw.signal_id in pipe.learning_ledger.virtual_outcomes_all
            vo = pipe.learning_ledger.virtual_outcomes_all[raw.signal_id]
            assert vo["policy"] == pol and vo["counterfactual"] is is_cf
            store_rows = SignalStore(Path(cfg.var_dir) / "signals.jsonl").load_all()
            assert any(r["stage"] == "virtual_outcome" and r["signal_id"] == raw.signal_id for r in store_rows)
        finally:
            eng.state.close()
            eng.ledger.close()


# =============================================================================
# 6. 97 ENSTRUMAN x 8 STRATEJI COKLU-REJIMLI GERCEK MOTOR YUK TESTI
# =============================================================================


def test_97_instruments_8_strategies_all_produce_signals_with_per_strategy_report(tmp_path: Path):
    """97 enstruman (1 eksik verili BIST izole -> 96 gecerli) x 8 strateji: her 8 strateji hem degerlendirilir hem sinyal uretir."""
    all_8 = ("S01A", "S01B", "S02A", "S02B", "S03A", "S03B", "S04A", "S05A")
    instruments: list[InstrumentMetadata] = []
    # Her enstrumana 8 rejimden biri atanir (96 / 8 = strateji basina 12 enstruman)
    regime_by_iid: dict[str, str] = {}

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

    add_grp("BIST", 30, AssetClass.EQUITY, InstrumentType.BIST_EQUITY, "BIST", QuoteCurrency.TRY, "Europe/Istanbul", "BIST_EQUITY_FIXTURE")
    add_grp("US", 30, AssetClass.EQUITY, InstrumentType.US_EQUITY, "NASDAQ", QuoteCurrency.USD, "America/New_York", "US_EQUITY_FIXTURE")
    add_grp("CRP", 30, AssetClass.CRYPTO, InstrumentType.CRYPTO_SPOT, "BINANCE", QuoteCurrency.USDT, "UTC", "CRYPTO_24_7")
    add_grp("CMD", 7, AssetClass.COMMODITY, InstrumentType.COMMODITY_FUTURE, "CME", QuoteCurrency.USD, "America/New_York", "CME_COMMODITY_FIXTURE")

    u97 = UniverseSpec(schema="faz_c_97_multi_regime", capacity=UniverseCapacitySpec(30, 30, 30, 7), instruments=tuple(instruments), is_fixture=True)
    t0 = _utc(2024, 1, 1, 0, 0)

    # 8 rejim prototip serilerini bir kez uret (her enstrumanin kendi kimligiyle kopyalanir)
    proto_series: dict[str, tuple[str, str, list[MarketBar], list[MarketBar], list[int]]] = {}
    for sid in all_8:
        tf = "1d" if sid == "S05A" else "4h"
        htf = FROZEN_8_SPECS[sid].htf_map[tf]
        ltf, htf_b, steps = _build_positive_series(sid, "PROTO", tf, htf, t0)
        proto_series[sid] = (tf, htf, ltf, htf_b, steps)

    # 96 gecerli enstrumani 8 rejime dengeli dagit (BIST01 kasti eksik veri)
    valid_idx = 0
    for meta in instruments:
        if meta.symbol == "BIST01":
            continue
        regime_by_iid[meta.instrument_id] = all_8[valid_idx % 8]
        valid_idx += 1
    assert len(regime_by_iid) == 96

    cfg = _make_signal_only_cfg(tmp_path, "bench97_8s")
    strat_eng = Frozen8StrategyEngine()
    dry_sink: list[dict] = []
    producer = build_signal_only_producer(universe_by_id=u97.by_id(), strategy_engine=strat_eng, dry_run_sink=dry_sink)

    t_wall0 = time.perf_counter()
    t_cpu0 = time.process_time()
    d_final = _utc(2026, 4, 1, 0, 0)
    eng = build_engine(cfg, clock=SimClock(d_final), signal_producer=producer, universe=u97)
    try:
        # 1. FSM isinma turlari (S02A/S02B: 1 ara adim, S03B: 10 ara adim)
        max_pre_steps = max(len(proto_series[s][4]) - 1 for s in all_8)
        for step_k in range(max_pre_steps):
            snap_step: dict[str, dict] = {}
            for iid, sid in regime_by_iid.items():
                tf, htf, ltf, htf_b, steps = proto_series[sid]
                if step_k < len(steps) - 1:
                    end_i = steps[step_k]
                    snap_step[iid] = {"frames": {tf: ltf[:end_i], htf: htf_b}}
            if snap_step:
                step_ts = t0 + dt.timedelta(days=500 + step_k)
                eng.run_signal_only_cycle(step_ts, market_snapshot=snap_step)

        # 2. Nihai karar turu: 96 enstrumanin tamami (8 rejim) ayni dongude taranir
        snap_final: dict[str, dict] = {}
        for iid, sid in regime_by_iid.items():
            tf, htf, ltf, htf_b, _ = proto_series[sid]
            snap_final[iid] = {"frames": {tf: ltf, htf: htf_b}}
        # BIST01 bos frames ile eksik veri izolasyonunu dogrular
        snap_final["BIST:BIST01:bist_equity"] = {"frames": {}}

        out1 = eng.run_signal_only_cycle(d_final, market_snapshot=snap_final)
        wall_s = time.perf_counter() - t_wall0
        cpu_s = time.process_time() - t_cpu0
        rss_mib = peak_rss_mib()

        # Tekrar kosu dedup kontrolu
        out2 = eng.run_signal_only_cycle(d_final, market_snapshot=snap_final)

        # HER 8 STRATEJI AYRI AYRI DEGERLENDIRILDI VE SINYAL URETTI MI?
        by_strat: dict[str, int] = {sid: 0 for sid in all_8}
        for r in out1["raw"]:
            by_strat[r.strategy_id] += 1

        for sid in all_8:
            assert producer.eval_stats[sid]["evaluated"] > 0, f"{sid} hic degerlendirilmedi"
            assert by_strat[sid] >= 12, f"{sid} beklenen >=12 sinyal uretmedi: {by_strat}"

        assert len({r.instrument_id for r in out1["raw"]}) == 96
        assert "BIST:BIST01:bist_equity" not in {r.instrument_id for r in out1["raw"]}
        assert len(out1["dispatched"]) == len(out1["raw"])
        assert len(out2["dispatched"]) == 0  # Dedup!
        assert strat_eng.cache.hits > 0
        assert wall_s < 30.0 and cpu_s >= 0.0 and rss_mib > 0.0
    finally:
        eng.state.close()
        eng.ledger.close()
