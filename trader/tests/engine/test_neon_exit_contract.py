"""T02 (A02, R01, R05, R06) — Neon V1 cikis politikasi, koruyucu stop ve position_manager sozlesmesi.

- Bu dosya Neon kurulumlari icin ASLA register_exit cagirmaz.
- R05: conftest.py yuklenmeyen izole cevrimdisi Python alt surecinde _EXIT_REGISTRY izolasyonunu dogrular.
- R06: Kayitli gecerli R1 (target) ve T1 (trail) kurulumlariyla bozuk/sinir durumlarini ayri ayri sinar;
  bilinmeyen kurulum guvenli force_exit testini ayrica korur.
- R01: Gercek izole Engine + PaperBroker + State + Ledger ile (R1 bilesen testi; Neon E2E degil)
  long ve short icin gercek koruyucu stop yerlestirme, tick yuvarlama, miktar/kimlik tutarliligi,
  tetiklenme ve kapanis sonrasi temizlik yasam dongusunu dogrular.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from trader_core import exit_modes as EM
from trader_engine import position_manager as PM
from trader_engine.clock import SimClock
from trader_engine.engine import build_engine
from trader_engine.numeric import round_tight
from trader_engine.position_manager import ExitContext, ExitDecision, evaluate_exit, exit_mode_of
from trader_engine.strategy_runner import SignalFrame, SignalRow
from trader_engine.types import Position

from neon_test_support import (
    NEON_SETUPS,
    TRADER_ROOT,
    init_fresh_neon_ledger,
    load_isolated_paper_config,
    make_1h_series,
    populate_market_store,
)

REAL_STARTUP_GATE = True

ACTIVE_START = datetime(2026, 3, 11, 0, 0, tzinfo=timezone.utc)
ACTIVE_END = datetime(2026, 3, 11, 4, 0, tzinfo=timezone.utc)


def _sample_position(setup: str, *, side: str = "long") -> Position:
    stop = 9900.0 if side == "long" else 10100.0
    target = 10250.0 if side == "long" else 9750.0
    return Position(
        trade_id=1,
        bot="learner",
        pair="BTC/USDT",
        side=side,
        setup=setup,
        status="open",
        decision_id=1,
        signal_bar_close_ts=ACTIVE_START,
        entry_ts=ACTIVE_START,
        entry_bar_open=ACTIVE_START - timedelta(hours=1),
        entry_price=10000.0,
        qty=0.1,
        leverage=3,
        initial_stop=stop,
        current_stop=stop,
        stop_seq=1,
        stop_client_id="stop-1",
        planned_target=target,
        trail_atr=3.0,
        param_version_id=1,
        trigger_tf="1h",
        risk_amount=10.0,
        margin=333.33,
        rh=None,
        rl=None,
        fee_entry=0.4,
        funding_paid=0.0,
        mfe_price=10000.0,
        mae_price=10000.0,
        exit_reason=None,
        exit_client_id=None,
        closed_ts=None,
    )


def _calm_first_bar_context(bar_close_ts: datetime) -> ExitContext:
    """Stop (9900) ve hedef (10250) vurulmamis, ilk karar barina ait sakin ExitContext."""
    return ExitContext(
        bar_close_ts=bar_close_ts,
        highs=np.array([10040.0], dtype=float),
        lows=np.array([9980.0], dtype=float),
        atrs=np.array([30.0], dtype=float),
        regime_last="trend_up",
        last_close=10020.0,
        n_closed=1,
    )


def _start_real_neon_engine(tmp_path):
    pairs = ("BTC/USDT", "XAU/USDT")
    df_by_pair = {p: make_1h_series(ACTIVE_END, 1300) for p in pairs}
    db_path = tmp_path / "market.sqlite"
    populate_market_store(
        db_path,
        pairs,
        df_by_pair,
        active_start=ACTIVE_START,
        active_end=ACTIVE_END,
        now=ACTIVE_START,
    )
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path)
    init_fresh_neon_ledger(cfg)
    clock = SimClock(ACTIVE_START)
    eng = build_engine(cfg, clock=clock)
    eng.start()
    return eng


# ------------------------------------------------------------------ R05: Izole registry kontrolu
def test_isolated_subprocess_without_conftest_has_empty_exit_registry_before_startup():
    """R05: conftest.py yuklenmeyen temiz Python alt surecinde _EXIT_REGISTRY bos baslar ve Neon kaydi fixture'dan gelmez."""
    script = (
        "import json\n"
        "from trader_engine import position_manager as PM\n"
        "from trader_engine.strategies.neon_v1 import NeonV1Strateji\n"
        "neon = ['BEAR_TRAP', 'ATR_ASYM_REV', 'TREND_BAR_BRK', 'DARVAS_BRK']\n"
        "out = {\n"
        "    'initial_registry_keys': sorted(PM._EXIT_REGISTRY.keys()),\n"
        "    'neon_modes_before_startup': {s: PM.exit_mode_of(s) for s in neon},\n"
        "    'strategy_exit_policy_is_none': NeonV1Strateji().exit_policy() is None,\n"
        "}\n"
        "print(json.dumps(out))\n"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(TRADER_ROOT / "src")
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    data = json.loads(proc.stdout.strip())
    assert data["initial_registry_keys"] == [], (
        f"conftest olmadan temiz alt surecte _EXIT_REGISTRY bos olmaliydi: {data['initial_registry_keys']}"
    )
    assert all(v is None for v in data["neon_modes_before_startup"].values())


# ------------------------------------------------------------------ A02: Neon cikis politikasi
@pytest.mark.parametrize("setup", NEON_SETUPS)
def test_neon_setup_has_valid_exit_policy_after_production_startup(tmp_path, setup):
    """A02 / Secenek C: Normal uretim acilisi sonrasi her Neon kurulumu motorun kendi `eng.exit_policies`
    cozumleyicisinde target/time_stop=None olarak tanimli olmali; global `PM._EXIT_REGISTRY` temiz kalmali."""
    eng = _start_real_neon_engine(tmp_path)
    try:
        mode = eng.exit_policies.mode_of(setup)
        assert mode == "target", (
            f"Neon kurulumu {setup!r} icin eng.exit_policies.mode_of=='target' bekleniyordu, gelen: {mode!r}"
        )
        assert eng.exit_policies.time_stop_of(setup) is None, (
            f"Neon kurulumu {setup!r} icin zaman stopu kapali (None) olmali, gelen: {eng.exit_policies.time_stop_of(setup)!r}"
        )
        assert PM.exit_mode_of(setup) is None, (
            f"Secenek C ihlali: Neon kurulumu {setup!r} global PM._EXIT_REGISTRY'ye kaydedilmemeli"
        )
    finally:
        eng.shutdown("test_done")


@pytest.mark.parametrize("setup", NEON_SETUPS)
def test_neon_valid_position_not_force_exited_on_first_calm_bar(tmp_path, setup):
    """A02 / Secenek C: Stop ve hedef vurulmamisken gecerli Neon pozisyonu `eng.exit_policies` ile
    ilk karar barinda force_exit almamali; global `PM._EXIT_REGISTRY` bos kalmali."""
    eng = _start_real_neon_engine(tmp_path)
    try:
        pos = _sample_position(setup, side="long")
        ctx = _calm_first_bar_context(ACTIVE_START + timedelta(hours=1))
        dec = evaluate_exit(pos, ctx, policies=eng.exit_policies)
        assert dec.reason != "force_exit", (
            f"Neon pozisyonu ({setup}) eksik politika nedeniyle zorunlu kapanisa dustu: {dec}"
        )
        assert dec.kind != "exit", (
            f"Stop/hedef vurulmamis ilk karar barinda Neon pozisyonu ({setup}) gerekcesiz kapandi: {dec}"
        )
        assert PM.exit_mode_of(setup) is None
    finally:
        eng.shutdown("test_done")


# ------------------------------------------------------------------ R01: Gercek koruyucu stop yasam dongusu (R1 bilesen testi)
class _SingleOrderSignalSource:
    """R01 bilesen testi icin yalnizca tek bir R1 sinyali veren kontrollu kaynak (Neon E2E degildir)."""

    def __init__(self, inner, *, target_D: datetime, side: str, entry: float, stop: float, target: float):
        self._inner = inner
        self._target_D = target_D
        self._side = side
        self._entry = entry
        self._stop = stop
        self._target = target
        self.counters = inner.counters

    def frame(self, pair: str, D: datetime, params, version_id: int) -> SignalFrame:
        if pair == "BTC/USDT" and D == self._target_D:
            row = SignalRow(
                pair=pair,
                bar_open_ts=D - timedelta(hours=1),
                bar_close_ts=D,
                signal=True,
                setup="TREND_BAR_BRK",
                side=self._side,
                skip_reason=None,
                planned_entry=self._entry,
                planned_stop=self._stop,
                planned_target=self._target,
                rr=2.5,
                stop_dist_atr=2.0,
                atr_tf=25.0,
                atr_4h=50.0,
                atr_ratio=1.0,
                regime="trend_up" if self._side == "long" else "trend_down",
                rh=None,
                rl=None,
                rh_touches=0,
                rl_touches=0,
                ema_value=self._entry,
                body_ratio=0.7,
                wick_ratio=0.3,
                edge_dist_atr=0.2,
                pullback_ema=50,
                reasons="r01_component|TREND_BAR_BRK",
                param_version_id=version_id,
                arm_id="TREND_BAR_BRK",
                tf="1h",
            )
            return SignalFrame(pair=pair, status="ok", detail=None, last=row, table=None)
        return SignalFrame(pair=pair, status="ok", detail=None, last=None, table=None)

    def exit_context(self, pair: str, pos, D: datetime):
        aligned_D = D.replace(minute=0, second=0, microsecond=0)
        ctx = self._inner.exit_context(pair, pos, aligned_D)
        if ctx is None:
            return ExitContext(
                bar_close_ts=aligned_D,
                highs=np.array([], dtype=float),
                lows=np.array([], dtype=float),
                atrs=np.array([], dtype=float),
                regime_last="trend_up" if self._side == "long" else "trend_down",
                last_close=float(pos.entry_price),
                n_closed=0,
            )
        return ctx


@pytest.mark.parametrize("side", ["long", "short"])
def test_component_real_protective_stop_lifecycle_long_and_short(tmp_path, side):
    """R01 (R1 bilesen testi): Gercek Engine+PaperBroker+State+Ledger ile koruyucu stop yerlestirme, dogrulama ve tetikleme."""
    start = datetime(2026, 3, 11, 0, 0, tzinfo=timezone.utc)
    mid_check = datetime(2026, 3, 11, 6, 0, tzinfo=timezone.utc)
    end = datetime(2026, 3, 11, 9, 0, tzinfo=timezone.utc)
    entry_D = datetime(2026, 3, 11, 5, 0, tzinfo=timezone.utc)

    pairs = ("BTC/USDT", "XAU/USDT")
    df_btc = make_1h_series(end, 1320)
    sig_open = datetime(2026, 3, 11, 4, 0, tzinfo=timezone.utc)
    base = float(df_btc.loc[sig_open, "close"])

    # 05:00..06:00 sakin (ne stop ne hedef vurulur)
    calm_ts = datetime(2026, 3, 11, 5, 0, tzinfo=timezone.utc)
    df_btc.loc[calm_ts, ["open", "high", "low", "close"]] = [base, base + 12.0, base - 12.0, base + 2.0]

    # 06:00..07:00 stop tetiklenir (long icin asagi kirilim, short icin yukari kirilim)
    stop_ts = datetime(2026, 3, 11, 6, 0, tzinfo=timezone.utc)
    if side == "long":
        planned_stop = base - 100.0
        planned_target = base + 300.0
        df_btc.loc[stop_ts, ["open", "high", "low", "close"]] = [base, base + 10.0, base - 180.0, base - 150.0]
    else:
        planned_stop = base + 100.0
        planned_target = base - 300.0
        df_btc.loc[stop_ts, ["open", "high", "low", "close"]] = [base, base + 180.0, base - 10.0, base + 150.0]

    df_xau = make_1h_series(end, 1320, base_price=2800.0, drift_per_bar=0.05, bar_range=5.0)
    db_path = tmp_path / f"market_stop_{side}.sqlite"
    populate_market_store(
        db_path,
        pairs,
        {"BTC/USDT": df_btc, "XAU/USDT": df_xau},
        active_start=start,
        active_end=end,
        now=start,
    )

    # Baslangic stopunu breakeven/partial mudahalesi olmadan test etmek icin exit_modes={} override'i
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override={})
    init_fresh_neon_ledger(cfg)
    clock = SimClock(start)
    eng = build_engine(cfg, clock=clock)
    try:
        eng.start()
        eng.signals = _SingleOrderSignalSource(
            eng.signals,
            target_D=entry_D,
            side=side,
            entry=base,
            stop=planned_stop,
            target=planned_target,
        )

        # 1. Asama: Giris sonrasi sakin barda (06:00) pozisyon ve koruyucu stop acik olmali
        eng.run_range(start, mid_check, active_only=True)

        b_positions = [p for p in eng.broker.positions() if p.pair == "BTC/USDT"]
        s_positions = [p for p in eng.state.open_positions() if p.pair == "BTC/USDT"]
        l_open = [t for t in eng.ledger.list_open_trades() if t.pair == "BTC/USDT"]
        assert len(b_positions) == 1, f"Broker acik pozisyonu yok ({side})"
        assert len(s_positions) == 1, f"State acik pozisyonu yok ({side})"
        assert len(l_open) == 1, f"Ledger acik islemi yok ({side})"

        bp = b_positions[0]
        sp = s_positions[0]
        assert bp.side == side and sp.side == side
        assert bp.qty > 0 and abs(bp.qty - sp.qty) <= 1e-12

        open_stops = [
            o for o in eng.broker.open_orders()
            if o.pair == "BTC/USDT" and o.role == "stop" and o.reduce_only and o.status == "new"
        ]
        assert len(open_stops) == 1, f"Broker uzerinde 1 koruyucu stop bekleniyordu, bulunan: {open_stops}"
        stop_ord = open_stops[0]

        expected_order_side = "sell" if side == "long" else "buy"
        assert stop_ord.order_side == expected_order_side
        assert abs(stop_ord.qty - bp.qty) <= 1e-12
        assert stop_ord.trigger_price is not None
        if side == "long":
            assert stop_ord.trigger_price < bp.entry_price
        else:
            assert stop_ord.trigger_price > bp.entry_price

        tick = eng.orders.rules_tick("BTC/USDT")
        expected_tick_stop = round_tight(sp.current_stop, side, tick)
        assert abs(stop_ord.trigger_price - expected_tick_stop) <= 1e-9, (
            f"Stop tick yuvarlamasi uyusmuyor: broker={stop_ord.trigger_price}, expected={expected_tick_stop}, tick={tick}"
        )
        assert sp.stop_client_id == stop_ord.client_id, (
            f"State ve broker stop kimlikleri uyusmuyor: state={sp.stop_client_id}, broker={stop_ord.client_id}"
        )

        # 2. Asama: Stop fiyatina ulasildiginda pozisyon kapanmali ve artik koruyucu emir kalmamali
        eng.run_range(mid_check, end, active_only=True)

        closed = [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"]
        assert len(closed) == 1, f"Stop tetigi sonrasi 1 kapanan islem bekleniyordu: {closed}"
        assert closed[0].exit_reason == "stop", f"Beklenen cikis nedeni 'stop', gerceklesen: {closed[0].exit_reason}"
        assert eng.broker.positions() == []
        assert eng.state.open_positions() == []
        assert eng.ledger.list_open_trades() == []
        assert eng.broker.open_orders() == [], f"Kapanis sonrasi artik emir kaldi: {eng.broker.open_orders()}"
    finally:
        eng.shutdown("test_done")


# ------------------------------------------------------------------ R06: Kayitli R1/T1 ile bozuk ve sinir durumlar
def test_existing_target_and_trail_exit_mode_contracts_intact():
    """Kontrol: Mevcut target/trail, breakeven (BE_TRIGGER_R=1.0) ve partial (PT_TRIGGER_R=1.5) sozlesmeleri."""
    assert exit_mode_of("R1") == "target"
    assert exit_mode_of("T1") == "trail"
    assert EM.BE_TRIGGER_R == 1.0
    assert EM.BE_OFFSET_BPS == 15.0
    assert EM.PT_TRIGGER_R == 1.5
    assert EM.PT_FRAC == 0.5

    pos_r1 = _sample_position("R1", side="long")
    dec_hold = evaluate_exit(pos_r1, _calm_first_bar_context(ACTIVE_START + timedelta(hours=1)))
    assert dec_hold == ExitDecision("none", None, None, None)

    ctx_tp = ExitContext(
        bar_close_ts=ACTIVE_START + timedelta(hours=2),
        highs=np.array([10040.0, 10260.0], dtype=float),
        lows=np.array([9980.0, 10010.0], dtype=float),
        atrs=np.array([30.0, 30.0], dtype=float),
        regime_last="trend_up",
        last_close=10255.0,
        n_closed=2,
    )
    dec_tp = evaluate_exit(pos_r1, ctx_tp)
    assert dec_tp == ExitDecision("exit", "target", None, 10250.0)


@pytest.mark.parametrize("setup", ["R1", "T1"])
def test_registered_setup_corrupt_position_and_context_edges(setup):
    """R06: Kayitli R1/T1 kurulumlariyla ctx=None, gecersiz initial_stop, eksik entry_bar_open -> force_exit;
    gecerli pozisyonda n_closed=0 ve sakin kapali mum -> none (tut)."""
    assert exit_mode_of(setup) in PM.EXIT_MODES
    base_pos = _sample_position(setup, side="long")
    calm_ctx = _calm_first_bar_context(ACTIVE_START + timedelta(hours=1))

    # 1. ctx=None -> guvenli force_exit
    assert evaluate_exit(base_pos, None) == ExitDecision("exit", "force_exit", None, None)

    # 2. initial_stop gecersiz (NaN / None / inf) -> guvenli force_exit
    for bad_stop in (math.nan, None, math.inf):
        pos_bad_stop = replace(base_pos, initial_stop=bad_stop)
        assert evaluate_exit(pos_bad_stop, calm_ctx) == ExitDecision("exit", "force_exit", None, None)

    # 3. entry_bar_open eksik -> guvenli force_exit
    pos_no_bar = replace(base_pos, entry_bar_open=None)
    assert evaluate_exit(pos_no_bar, calm_ctx) == ExitDecision("exit", "force_exit", None, None)

    # 4. Gecerli pozisyon ve n_closed=0 -> henuz kapali bar yok, cikis yok (none)
    empty_ctx = ExitContext(
        bar_close_ts=ACTIVE_START + timedelta(hours=1),
        highs=np.array([], dtype=float),
        lows=np.array([], dtype=float),
        atrs=np.array([], dtype=float),
        regime_last="trend_up",
        last_close=10000.0,
        n_closed=0,
    )
    assert evaluate_exit(base_pos, empty_ctx) == ExitDecision("none", None, None, None)

    # 5. Gecerli pozisyon ve sakin kapali mum (n_closed=1) -> cikis yok (none)
    dec_calm = evaluate_exit(base_pos, calm_ctx)
    assert dec_calm.kind == "none"


@pytest.mark.parametrize("bad_trail_atr", [math.nan, None, math.inf])
def test_trail_policy_invalid_trail_atr_triggers_force_exit(bad_trail_atr):
    """R06: Trail politikasindaki (T1) gecersiz trail_atr guvenli force_exit vermeli."""
    assert exit_mode_of("T1") == "trail"
    pos_t1 = replace(_sample_position("T1", side="long"), trail_atr=bad_trail_atr)
    calm_ctx = _calm_first_bar_context(ACTIVE_START + timedelta(hours=1))
    assert evaluate_exit(pos_t1, calm_ctx) == ExitDecision("exit", "force_exit", None, None)


def test_unknown_setup_safe_force_exit_preserved():
    """Kontrol: Bilinmeyen kurulum guvenli sekilde force_exit ile kapatilmaya devam etmeli."""
    pos = _sample_position("UNKNOWN_SETUP_XYZ", side="long")
    ctx = _calm_first_bar_context(ACTIVE_START + timedelta(hours=1))
    dec = evaluate_exit(pos, ctx)
    assert dec == ExitDecision("exit", "force_exit", None, None)
