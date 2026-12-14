"""FAZ 1 / GOREV 004B-2A-R1 — A21, A22, A23, A24 ve A25 regresyon testleri.

Kapsam:
- A22: Eski R1/T1 legacy stratejisinin gercek Engine icinde global Neon kaydi olmadan dogrulanmasi
- A23: Deklaratif stratejilerde politikasiz/bildirilmemis/gecersiz-hedefli yeni girislerin reddi
  (UNKNOWN_XX, R1, eksik/ters planned_target) + 4 Neon setup x 2 yon pozitif kontrolu +
  mevcut bilinmeyen acik pozisyon icin guvenli force_exit sozlesmesi
- A24: Coklu zaman dilimi (decision_tf=15m, trigger_tf=1h, _multi_tf=True, target_mode=resting)
  V1->V2 surum uyusmazliginda basa-bas ve kismi kar almanin tamamen engellenmesi (negatif kontrol)
  ve ayni surumde gercekten tetiklenmesi (pozitif kontrol)
- A25: default_exit_policies() saglayici istisnalari (RuntimeError, ValueError, TypeError,
  gecersiz donus tipi, eksik setup, celisen politika, gecersiz mode, gecersiz time_stop),
  BaseException (KeyboardInterrupt) yutulmamasi ve gercek build_engine baslangic yolu
- A21: Gercek PaperBroker ile long ve short yonlerinde 5 kismi kapanis muhasebe senaryosu
  (A: partial sonrasi acik, B: partial + target, C: partial + stop, D: partial oncesi+sonrasi
  funding, E: partial olmadan normal kapanis) — bagimsiz 1e-6 finansal dogrulama
"""
from __future__ import annotations

import logging
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from trader_engine import engine as engine_mod
from trader_engine import position_manager as PM
from trader_engine.clock import SimClock
from trader_engine.engine import Engine, build_engine
from trader_engine.exit_policies import ExitPolicyError, ExitPolicyResolver, ExitPolicySpec
from trader_engine.marketdata.store import FundingPoint
from trader_engine.position_manager import ExitContext, evaluate_exit
from trader_engine.strategies.neon_v1 import SETUPS as NEON_SETUPS, NeonV1Strateji
from trader_engine.strategy_runner import SignalFrame, SignalRow
from trader_engine.types import Position

REAL_STARTUP_GATE = True

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from neon_test_support import (  # noqa: E402
    default_signal_params_dict,
    init_fresh_neon_ledger,
    load_isolated_paper_config,
    make_1h_series,
)
from test_neon_position_lifecycle import (  # noqa: E402
    ACTIVE_END,
    ACTIVE_START,
    PNL_TOL,
    QTY_TOL,
    SIGNAL_CLOSE,
    SIGNAL_OPEN,
    _DirectionalSignalSource,
    _assert_healthy_reconcile,
    _assert_valid_initial_stop,
    _assert_wallet_reconciliation,
    _build_continuous_neon_1h_series,
    _match_initial_stop_for_trade,
    _write_store,
)


def _make_engine(
    tmp_path: Path,
    name: str,
    *,
    df_btc: pd.DataFrame | None = None,
    funding_points: list[FundingPoint] | None = None,
    exit_modes_override: dict | None = None,
    target_mode: str | None = None,
) -> tuple[Engine, object]:
    if df_btc is None:
        df_btc, _ = _build_continuous_neon_1h_series(gap_drop=0.0)
    db_path = _write_store(tmp_path, name=name, df_btc=df_btc, funding_points=funding_points)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override=exit_modes_override)
    if target_mode is not None:
        cfg = replace(cfg, target_mode=target_mode)
    init_fresh_neon_ledger(cfg)
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    return eng, cfg


def _flat_series_offsets(
    end_ts: datetime,
    bar_offsets: list[tuple[float, float, float, float]],
    *,
    base_price: float = 10000.0,
) -> tuple[pd.DataFrame, float]:
    """p0 (SIGNAL_OPEN kapanisi) uzerine goreli (open_off, high_off, low_off, close_off) barlari yazar."""
    df = make_1h_series(end_ts, 1320, base_price=base_price, drift_per_bar=0.4, bar_range=40.0)
    p0 = float(df.loc[SIGNAL_OPEN, "close"])
    for h_offset, (oo, ho, lo, co) in enumerate(bar_offsets, start=1):
        df.loc[SIGNAL_OPEN + timedelta(hours=h_offset), ["open", "high", "low", "close"]] = [
            p0 + oo, p0 + ho, p0 + lo, p0 + co,
        ]
    return df, p0


def _capture_broker_events(eng: Engine) -> dict[str, list]:
    """PaperBroker'in gercek stop isteklerini ve poll() uzerinden gelen tum dolumlari yakalar."""
    rec: dict[str, list] = {"stops": [], "fills": []}
    orig_stop = eng.broker.place_stop
    orig_poll = eng.broker.poll

    def spy_stop(req):
        res = orig_stop(req)
        rec["stops"].append((req, res))
        return res

    def spy_poll(now):
        evs = orig_poll(now)
        for ev in evs:
            if ev.kind == "fill" and ev.fill is not None:
                rec["fills"].append(ev.fill)
        return evs

    eng.broker.place_stop = spy_stop
    eng.broker.poll = spy_poll
    return rec


# ================================================================== 1. A22: LEGACY R1/T1 ENGINE ENTEGRASYONU
def test_a22_legacy_r1_t1_strategy_engine_integration_without_global_neon_registration(tmp_path):
    """A22: Eski (deklaratif olmayan) R1/T1 stratejisi kendi Engine orneginde R1 target ve T1 trail
    olarak calisir; global PM._EXIT_REGISTRY icine hicbir Neon setup kaydedilmez."""
    df_btc, p0 = _flat_series_offsets(
        ACTIVE_END,
        [
            (0.0, 25.0, -25.0, 15.0),
            (15.0, 460.0, 5.0, 420.0),
            (420.0, 430.0, 400.0, 410.0),
            (410.0, 420.0, 390.0, 405.0),
            (405.0, 415.0, 385.0, 400.0),
        ],
    )
    from trader_core import ledger as L

    db_path = _write_store(tmp_path, name="legacy_r1_t1", df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override={})
    base_neon = NeonV1Strateji()
    Path(cfg.ledger_path).parent.mkdir(parents=True, exist_ok=True)
    led = L.open_ledger(cfg.ledger_path, cfg.bot, create=True, migrate=False)
    try:
        led.init_params(default_signal_params_dict(), reason="strategy:legacy_r1t1@1.0")
    finally:
        led.close()
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        legacy_info = replace(
            base_neon.info,
            name="legacy_r1t1",
            version="1.0",
            setups=("R1", "T1"),
        )

        class _LegacyR1T1Strategy:
            info = legacy_info

            def exit_policy(self):
                return None

            def warmup_bars(self):
                return base_neon.warmup_bars()

            def default_params(self):
                return base_neon.default_params()

            def validate_params(self, params):
                return base_neon.validate_params(params)

        legacy_strat = _LegacyR1T1Strategy()
        eng.strategy = legacy_strat
        eng._init_exit_policies()
        eng.start()

        assert eng._exit_policy_error is None
        assert eng.exit_policies.mode_of("R1") == "target"
        assert eng.exit_policies.mode_of("T1") == "trail"
        assert eng.exit_policies.time_stop_of("T1") is None
        for ns in NEON_SETUPS:
            assert PM.exit_mode_of(ns) is None

        eng.signals = _DirectionalSignalSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            setup="R1",
            side="long",
            entry=p0,
            stop=p0 - 180.0,
            target=p0 + 380.0,
        )
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        closed = [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"]
        assert len(closed) == 1
        assert closed[0].setup == "R1"
        assert closed[0].exit_reason == "target"
        _assert_healthy_reconcile(eng, ACTIVE_END, expect_open_count=0)
    finally:
        eng.shutdown("test_done")


# ================================================================== 2. A23: POLITIKASIZ YENI GIRIS
@pytest.mark.parametrize("bad_setup", ["UNKNOWN_XX", "R1"])
def test_a23_declarative_neon_rejects_undeclared_setup_entry_without_order_or_position(tmp_path, caplog, bad_setup):
    """A23: Neon motoruna UNKNOWN_XX veya R1 enjekte edildiginde broker emri, entered defter
    kaydi ve yeni pozisyon olusmaz; gorunur CRITICAL log, sayac ve giris engeli uretilir."""
    df_btc, p0 = _flat_series_offsets(
        ACTIVE_END,
        [(0.0, 25.0, -25.0, 10.0) for _ in range(5)],
    )
    eng, _ = _make_engine(tmp_path, f"a23_bad_{bad_setup}", df_btc=df_btc, exit_modes_override={})
    try:
        caplog.set_level(logging.CRITICAL, logger="engine")
        eng.start()
        market_orders = []
        orig_mkt = eng.broker.market_order

        def spy_mkt(req):
            market_orders.append(req)
            return orig_mkt(req)

        eng.broker.market_order = spy_mkt
        eng.signals = _DirectionalSignalSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            setup=bad_setup,
            side="long",
            entry=p0,
            stop=p0 - 180.0,
            target=p0 + 380.0,
        )
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        assert market_orders == [], f"A23 ihlali: {bad_setup} icin broker emri gonderildi: {market_orders}"
        assert eng.state.open_positions() == []
        assert eng.ledger.list_closed_trades() == []
        decisions = [d for d in eng.ledger.list_decisions() if d.setup == bad_setup]
        assert len(decisions) >= 1
        assert all(d.final_action == "skipped" and d.skip_reason == "entry_gate_closed" for d in decisions)
        assert not any(d.final_action == "entered" for d in eng.ledger.list_decisions())
        assert eng.counters()["entry_exit_policy_rejected"] >= 1
        assert eng.counters()["entry_setup_undeclared"] >= 1
        assert "entry_setup_undeclared" in eng.state.block_reasons()
        assert any("A23 yeni giris reddedildi" in r.getMessage() for r in caplog.records)
    finally:
        eng.shutdown("test_done")


@pytest.mark.parametrize(
    ("side", "bad_target"),
    [
        ("long", None),
        ("long", -100.0),
        ("long", 9500.0),   # long icin entry'nin altinda
        ("short", None),
        ("short", 15000.0), # short icin entry'nin ustunde
    ],
)
def test_a23_target_mode_rejects_missing_or_wrong_direction_planned_target(tmp_path, caplog, side, bad_target):
    """A23: Target kipindeki Neon kurulumunda eksik, sonlu olmayan veya yanlis yonde planned_target reddedilir."""
    df_btc, p0 = _flat_series_offsets(
        ACTIVE_END,
        [(0.0, 20.0, -20.0, 5.0) for _ in range(5)],
    )
    eng, _ = _make_engine(tmp_path, f"a23_tgt_{side}_{bad_target}", df_btc=df_btc, exit_modes_override={})
    try:
        caplog.set_level(logging.CRITICAL, logger="engine")
        eng.start()
        stop_px = p0 - 180.0 if side == "long" else p0 + 180.0
        target_px = bad_target

        class _BadTargetSource:
            def __init__(self, inner):
                self._inner = inner

            def frame(self, pair, D, params, version_id):
                if pair == "BTC/USDT" and D == SIGNAL_CLOSE:
                    row = SignalRow(
                        pair=pair, bar_open_ts=D - timedelta(hours=1), bar_close_ts=D,
                        signal=True, setup="TREND_BAR_BRK", side=side, skip_reason=None,
                        planned_entry=round(p0, 2), planned_stop=round(stop_px, 2),
                        planned_target=target_px, rr=2.0, stop_dist_atr=2.0, atr_tf=40.0,
                        atr_4h=80.0, atr_ratio=1.0,
                        regime="trend_up" if side == "long" else "trend_down",
                        rh=None, rl=None, rh_touches=0, rl_touches=0, ema_value=round(p0, 2),
                        body_ratio=0.7, wick_ratio=0.2, edge_dist_atr=0.2, pullback_ema=50,
                        reasons="a23_bad_target", param_version_id=version_id,
                        arm_id="TREND_BAR_BRK", tf="1h",
                    )
                    return SignalFrame(pair=pair, status="ok", detail=None, last=row, table=None)
                return SignalFrame(pair=pair, status="ok", detail=None, last=None, table=None)

            def exit_context(self, pair, pos, D):
                return self._inner.exit_context(pair, pos, D)

        eng.signals = _BadTargetSource(eng.signals)
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        assert eng.state.open_positions() == []
        assert eng.ledger.list_closed_trades() == []
        assert not any(d.final_action == "entered" for d in eng.ledger.list_decisions())
        assert eng.counters()["entry_target_invalid"] >= 1
        assert "entry_target_invalid" in eng.state.block_reasons()
    finally:
        eng.shutdown("test_done")


def test_a23_existing_unknown_position_still_triggers_safe_force_exit_separately_from_entry_rejection(tmp_path):
    """A23: Yeni giris reddi ile mevcut gercekten bilinmeyen pozisyonun guvenli force_exit
    sozlesmesi birbirinden ayridir ve her ikisi de korunur."""
    eng, _ = _make_engine(tmp_path, "a23_existing_unknown", exit_modes_override={})
    try:
        eng.start()
        t0 = ACTIVE_START
        unknown_pos = Position(
            trade_id=99, bot="learner", pair="BTC/USDT", side="long", setup="UNKNOWN_XX",
            status="open", decision_id=99, signal_bar_close_ts=t0, entry_ts=t0,
            entry_bar_open=t0, entry_price=10000.0, qty=0.1, leverage=2,
            initial_stop=9850.0, current_stop=9850.0, stop_seq=0, stop_client_id="trLs-u",
            planned_target=10400.0, trail_atr=3.0, param_version_id=1, trigger_tf="1h",
            risk_amount=15.0, margin=500.0, rh=None, rl=None, fee_entry=0.5,
            funding_paid=0.0, mfe_price=10000.0, mae_price=10000.0,
            exit_reason=None, exit_client_id=None, closed_ts=None,
            strategy_name="neon_v1", strategy_version="1.0",
        )
        ctx = ExitContext(
            bar_close_ts=t0 + timedelta(hours=1),
            highs=np.array([10050.0], dtype=float),
            lows=np.array([9950.0], dtype=float),
            atrs=np.array([40.0], dtype=float),
            regime_last="trend_up",
            last_close=10010.0,
            n_closed=1,
        )
        dec = evaluate_exit(unknown_pos, ctx, policies=eng.exit_policies)
        assert dec.kind == "exit" and dec.reason == "force_exit"
    finally:
        eng.shutdown("test_done")


@pytest.mark.parametrize("setup", NEON_SETUPS)
@pytest.mark.parametrize("side", ["long", "short"])
def test_a23_all_four_valid_neon_setups_and_both_sides_enter_cleanly(tmp_path, setup, side):
    """A23 pozitif kontrol: 4 gecerli Neon setup x 2 yon (long/short) yeni giris on-dogrulamasini
    gecer, pozisyon acar ve koruyucu stop yerlestirir."""
    end_1h = SIGNAL_CLOSE + timedelta(hours=1)
    df_btc, p0 = _flat_series_offsets(
        end_1h,
        [(0.0, 25.0, -25.0, 5.0)],
    )
    eng, _ = _make_engine(tmp_path, f"a23_pos_{setup}_{side}", df_btc=df_btc, exit_modes_override={})
    try:
        eng.start()
        rec = _capture_broker_events(eng)
        stop_px = p0 - 180.0 if side == "long" else p0 + 180.0
        target_px = p0 + 400.0 if side == "long" else p0 - 400.0
        eng.signals = _DirectionalSignalSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            setup=setup,
            side=side,
            entry=p0,
            stop=stop_px,
            target=target_px,
        )
        eng.run_range(ACTIVE_START, end_1h, active_only=True)

        opens = eng.state.open_positions()
        assert len(opens) == 1
        assert opens[0].setup == setup and opens[0].side == side
        assert eng.counters().get("entry_exit_policy_rejected", 0) == 0
        s_req, s_res = _match_initial_stop_for_trade(eng.state, opens[0].trade_id, rec["stops"])
        assert s_res.status == "accepted"
        _assert_valid_initial_stop(s_req, side=side, entry_price=opens[0].entry_price, qty=opens[0].qty)
    finally:
        eng.shutdown("test_done")


# ================================================================== 3. A24: COKLU TF SURUM BLOGU VE POZITIF KONTROL
class _MultiTfNeonStrategy(NeonV1Strateji):
    """Gercek Engine icinde `_multi_tf=True` ureten kontrollu strateji (decision_tf=15m, trigger_tf=1h)."""

    decision_tf = "15m"

    def __init__(self, *, version: str = "1.0"):
        super().__init__()
        self.info = replace(
            self.info,
            name="neon_v1",
            version=version,
            allowed_trigger_tfs=("1h",),
        )

    def arms_at(self, D):
        return ()


def _build_a24_1h_series() -> tuple[pd.DataFrame, float]:
    """05:00 giris -> 06:00 sakin -> 07:00 1.5R ustu ama hedef (3.0R) alti -> 08:00 sakin."""
    # R = 180 -> 1R = +180, 1.5R = +270, target = +540 (3R), initial stop = -180
    return _flat_series_offsets(
        ACTIVE_END,
        [
            (0.0, 40.0, -20.0, 25.0),        # 05:00 -> 06:00 (sakin, < 1R)
            (25.0, 340.0, 20.0, 300.0),      # 06:00 -> 07:00 (1R ve 1.5R asilir, 3R hedefe ulasmaz)
            (300.0, 330.0, 280.0, 310.0),
            (310.0, 325.0, 290.0, 305.0),
            (305.0, 320.0, 285.0, 300.0),
        ],
    )


def _run_a24_scenario(tmp_path: Path, monkeypatch, *, restart_version: str) -> dict[str, object]:
    df_btc, p0 = _build_a24_1h_series()
    db_path = _write_store(tmp_path, name=f"a24_v{restart_version}", df_btc=df_btc)
    modes_cfg = {"default": {"breakeven": {"trigger_r": 1.0, "offset_bps": 15.0}, "partial": {"trigger_r": 1.5, "frac": 0.5}}}
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override=modes_cfg)
    cfg = replace(cfg, target_mode="resting")
    init_fresh_neon_ledger(cfg)

    mid_ts = SIGNAL_CLOSE + timedelta(hours=1)               # 06:00 UTC (V1 pozisyon acik, < 1R)
    check_ts = SIGNAL_CLOSE + timedelta(hours=2, minutes=15) # 07:15 UTC (15m adimlari 1R ve 1.5R'den gecti)

    # Faz 1: Gercek build_engine ile V1 multi-TF strateji (_multi_tf=True dogal olarak uretilir)
    monkeypatch.setattr(engine_mod, "get_strategy", lambda *a, **kw: _MultiTfNeonStrategy(version="1.0"))
    eng1 = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng1.start()
        assert eng1._multi_tf is True
        eng1.signals = _DirectionalSignalSource(
            eng1.signals,
            target_D=SIGNAL_CLOSE,
            setup="TREND_BAR_BRK",
            side="long",
            entry=p0,
            stop=p0 - 180.0,
            target=p0 + 540.0,
        )
        eng1.run_range(ACTIVE_START, mid_ts, active_only=True)
        opens1 = eng1.state.open_positions()
        assert len(opens1) == 1
        p1 = opens1[0]
        init_qty = float(p1.qty)
        init_stop = float(p1.current_stop)
        tid = int(p1.trade_id)
        assert eng1._target_active(tid) is True
        if restart_version != "1.0":
            # Sadece pozisyon uzerindeki strategy_version="1.0" farkini izole et (A20 3b yontemi)
            with eng1.state.tx():
                eng1.state.kv_set("strategy", f"strategy:neon_v1@{restart_version}")
    finally:
        eng1.shutdown("a24_restart")
        eng1.state.close()
        eng1.ledger.close()

    # Faz 2: Gercek build_engine ile restart (V2 negatif kontrol veya V1 pozitif kontrol)
    monkeypatch.setattr(engine_mod, "get_strategy", lambda *a, **kw: _MultiTfNeonStrategy(version=restart_version))
    eng2 = build_engine(cfg, clock=SimClock(mid_ts))
    try:
        eng2.start()
        assert eng2._multi_tf is True
        eng2.signals = _DirectionalSignalSource(
            eng2.signals,
            target_D=SIGNAL_CLOSE,
            setup="TREND_BAR_BRK",
            side="long",
            entry=p0,
            stop=p0 - 180.0,
            target=p0 + 540.0,
        )
        eng2.run_range(mid_ts, check_ts, active_only=True)

        p2 = eng2.state.get_position(tid)
        assert p2 is not None and p2.status == "open"
        open_orders = list(eng2.broker.open_orders())
        result = {
            "tid": tid,
            "init_qty": init_qty,
            "after_qty": float(p2.qty),
            "init_stop": init_stop,
            "after_stop": float(p2.current_stop),
            "partial_kv": eng2.state.kv_get(f"partial:{tid}"),
            "be_moves_15m": int(eng2.counters().get("be_moves_15m", 0)),
            "partial_submitted": int(eng2.counters().get("partial_submitted", 0)),
            "partial_fills": int(eng2.counters().get("partial_fills", 0)),
            "blocks": set(eng2.state.block_reasons()),
            "has_stop_order": any(o.role == "stop" and o.pair == "BTC/USDT" for o in open_orders),
            "has_target_order": any(o.role == "target" and o.pair == "BTC/USDT" for o in open_orders),
        }

        # Manuel kapatma her iki senaryoda da calismali
        eng2._submit_exit(p2, "manual", check_ts, quote=False)
        eng2.run_range(check_ts, check_ts + timedelta(minutes=5), active_only=True)
        closed = [t for t in eng2.ledger.list_closed_trades() if t.trade_id == tid]
        result["manual_closed"] = len(closed) == 1 and closed[0].exit_reason == "manual"
        return result
    finally:
        eng2.shutdown("test_done")


def test_a24_version_mismatch_blocks_15m_breakeven_and_partial_and_preserves_orders_and_manual_close(
    tmp_path, monkeypatch
):
    """A24 negatif kontrol: V1 acik pozisyonla V2 multi-TF (15m/1h, resting) restart sonrasinda
    fiyat 1R ve 1.5R'den gecse bile miktar, stop, partial ve hedef degismez; manuel kapanis calisir."""
    res = _run_a24_scenario(tmp_path, monkeypatch, restart_version="2.0")
    assert res["after_qty"] == pytest.approx(res["init_qty"], abs=QTY_TOL)
    assert res["after_stop"] == pytest.approx(res["init_stop"], abs=PNL_TOL)
    assert res["partial_kv"] is None
    assert res["be_moves_15m"] == 0
    assert res["partial_submitted"] == 0
    assert res["partial_fills"] == 0
    assert res["has_stop_order"] is True
    assert res["has_target_order"] is True
    assert "exit_policy_version_mismatch" in res["blocks"]
    assert res["manual_closed"] is True


def test_a24_same_version_positive_control_triggers_15m_breakeven_and_partial(tmp_path, monkeypatch):
    """A24 pozitif kontrol: Ayni surum (1.0) ve gecerli politikayla ayni fiyat yolunda
    15m basa-bas ve kismi kar alma gercekten tetiklenir."""
    res = _run_a24_scenario(tmp_path, monkeypatch, restart_version="1.0")
    assert res["after_qty"] < res["init_qty"] - 1e-6
    assert res["after_stop"] > res["init_stop"] + 1e-6
    assert isinstance(res["partial_kv"], dict) and res["partial_kv"].get("state") == "done"
    assert res["be_moves_15m"] >= 1
    assert res["partial_fills"] == 1
    assert res["has_stop_order"] is True
    assert res["has_target_order"] is True
    assert "exit_policy_version_mismatch" not in res["blocks"]
    assert res["manual_closed"] is True


# ================================================================== 4. A25: POLITIKA SAGLAYICISI ISTISNALARI
@pytest.mark.parametrize(
    ("exc_cls", "msg"),
    [
        (RuntimeError, "provider_error"),
        (ValueError, "bad_value"),
        (TypeError, "bad_type"),
    ],
)
def test_a25_provider_exceptions_wrapped_as_exit_policy_error_preserving_cause(exc_cls, msg):
    """A25: RuntimeError, ValueError ve TypeError istisnalari orijinal zinciri (__cause__)
    koruyarak ExitPolicyError('policy_provider_error') olarak sarmalanir."""
    info = NeonV1Strateji().info

    def _boom():
        raise exc_cls(msg)

    strat = SimpleNamespace(info=info, default_exit_policies=_boom)
    with pytest.raises(ExitPolicyError) as ei:
        ExitPolicyResolver.from_strategy(strat, require_complete=True)
    assert ei.value.code == "policy_provider_error"
    assert isinstance(ei.value.__cause__, exc_cls)
    assert msg in str(ei.value.__cause__)


def test_a25_base_exception_keyboard_interrupt_is_not_swallowed():
    """A25: KeyboardInterrupt gibi BaseException turleri ASLA yutulmaz."""
    info = NeonV1Strateji().info

    def _kb():
        raise KeyboardInterrupt("stop_now")

    strat = SimpleNamespace(info=info, default_exit_policies=_kb)
    with pytest.raises(KeyboardInterrupt):
        ExitPolicyResolver.from_strategy(strat, require_complete=True)


@pytest.mark.parametrize(
    ("provider_fn", "expected_code"),
    [
        (lambda: "invalid_string", "invalid_policy_collection"),
        (lambda: {"TREND_BAR_BRK": ExitPolicySpec("target", None)}, "missing_setup_policies"),
        (
            lambda: [
                ("TREND_BAR_BRK", ExitPolicySpec("target", None)),
                ("TREND_BAR_BRK", ExitPolicySpec("trail", None)),
            ],
            "conflicting_setup_policy",
        ),
        (lambda: {"TREND_BAR_BRK": ExitPolicySpec("bogus_mode", None)}, "invalid_exit_mode"),
        (lambda: {"TREND_BAR_BRK": ExitPolicySpec("target", 0)}, "invalid_time_stop_value"),
        (lambda: {"TREND_BAR_BRK": ExitPolicySpec("trail", 12)}, "trail_time_stop_not_allowed"),
    ],
)
def test_a25_all_invalid_policy_shapes_raise_clear_exit_policy_error(provider_fn, expected_code):
    """A25: Gecersiz donus tipi, eksik setup, celisen politika, gecersiz mode ve gecersiz time_stop."""
    info = NeonV1Strateji().info
    strat = SimpleNamespace(info=info, default_exit_policies=provider_fn)
    with pytest.raises(ExitPolicyError) as ei:
        ExitPolicyResolver.from_strategy(strat, require_complete=True)
    assert ei.value.code == expected_code


def test_a25_real_build_engine_survives_provider_runtime_error_protects_open_position_and_allows_manual_close(
    tmp_path, monkeypatch, caplog
):
    """A25 gercek build_engine kaniti: default_exit_policies() RuntimeError firlatirken bile
    build_engine() cokmez, start()/protect_first calisir, girisler bloklanir, CRITICAL loglanir,
    acik pozisyon stopu korunur ve manuel kapanis calisir."""
    df_btc, _ = _build_continuous_neon_1h_series(gap_drop=0.0)
    db_path = _write_store(tmp_path, name="a25_build_engine", df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path)
    init_fresh_neon_ledger(cfg)

    mid_ts = SIGNAL_CLOSE + timedelta(hours=1)
    eng1 = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng1.start()
        eng1.run_range(ACTIVE_START, mid_ts, active_only=True)
        assert len(eng1.state.open_positions()) == 1
        open_tid = eng1.state.open_positions()[0].trade_id
    finally:
        eng1.shutdown("a25_stop")
        eng1.state.close()
        eng1.ledger.close()

    # Gercek build_engine yolu oncesinde NeonV1Strateji.default_exit_policies'i RuntimeError firlatacak sekilde boz
    def _failing_provider(self):
        raise RuntimeError("provider_error")

    monkeypatch.setattr(NeonV1Strateji, "default_exit_policies", _failing_provider)
    caplog.set_level(logging.CRITICAL, logger="engine")

    eng2 = build_engine(cfg, clock=SimClock(mid_ts))
    try:
        assert eng2._exit_policy_error is not None
        assert eng2._exit_policy_error.code == "policy_provider_error"
        assert isinstance(eng2._exit_policy_error.__cause__, RuntimeError)

        eng2.start()
        assert "exit_policy_invalid" in eng2.state.block_reasons()
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)

        # Acik pozisyon koruyucu stopu brokerda korunur; korlemesine kapanmaz
        eng2.run_range(mid_ts, mid_ts + timedelta(hours=1), active_only=True)
        still_open = [p for p in eng2.state.open_positions() if p.trade_id == open_tid]
        assert len(still_open) == 1
        assert any(o.role == "stop" and o.pair == "BTC/USDT" for o in eng2.broker.open_orders())

        # Manuel kapanis calisir
        eng2._submit_exit(still_open[0], "manual", mid_ts + timedelta(hours=1), quote=False)
        eng2.run_range(mid_ts + timedelta(hours=1), mid_ts + timedelta(hours=1, minutes=5), active_only=True)
        assert eng2.state.open_positions() == []
        closed = [t for t in eng2.ledger.list_closed_trades() if t.trade_id == open_tid]
        assert len(closed) == 1 and closed[0].exit_reason == "manual"
    finally:
        eng2.shutdown("test_done")


# ================================================================== 5. A21: GERCEK KISMI KAPANIS MUHASEBESI (LONG & SHORT)
@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize("scenario", ["A_open", "B_target", "C_stop", "D_funding", "E_no_partial"])
def test_a21_real_paperbroker_partial_and_funding_accounting_long_and_short(tmp_path, side, scenario):
    """A21: Gercek PaperBroker uzerinde long ve short yonlerinde 5 kismi kapanis & funding
    muhasebe senaryosunun uretim PnL/funding yardimcilari olmadan 1e-6 toleransla dogrulanmasi."""
    sgn = 1.0 if side == "long" else -1.0
    # R = 180.0; partial = 1.5R (+270), target = 3.0R (+540), initial stop = -1R (-180)
    # be_at_r = 1.0 (+180), be_offset_r = 0.05 (+9)
    df0 = make_1h_series(ACTIVE_END, 1320, base_price=10000.0, drift_per_bar=0.4, bar_range=40.0)
    p0 = float(df0.loc[SIGNAL_OPEN, "close"])
    stop_px = p0 - sgn * 180.0
    target_px = p0 + sgn * 540.0

    def _bar_off(o_off: float, fav_off: float, adv_off: float, c_off: float) -> tuple[float, float, float, float]:
        o = sgn * o_off
        c = sgn * c_off
        p_fav = sgn * fav_off
        p_adv = -sgn * adv_off
        return (o, max(o, c, p_fav, p_adv), min(o, c, p_fav, p_adv), c)

    if scenario == "A_open":
        # 06:00 sakin -> 07:00 1.5R (partial olur, target 3R vurulmaz, acik kalir)
        bar_offs = [
            _bar_off(0.0, 40.0, 20.0, 20.0),
            _bar_off(25.0, 320.0, -25.0, 290.0),
            _bar_off(290.0, 310.0, -260.0, 295.0),
        ]
        run_end = SIGNAL_CLOSE + timedelta(hours=2, minutes=15)  # 07:15 UTC
        modes_cfg = {"default": {"breakeven": {"trigger_r": 1.0, "offset_bps": 15.0}, "partial": {"trigger_r": 1.5, "frac": 0.5}}}
        fpoints = None
    elif scenario == "B_target":
        # 06:00 sakin -> 07:00 partial -> 08:00 3R hedefe ulasir
        bar_offs = [
            _bar_off(0.0, 40.0, 20.0, 20.0),
            _bar_off(25.0, 320.0, -25.0, 290.0),
            _bar_off(290.0, 580.0, -280.0, 560.0),
            _bar_off(560.0, 570.0, -540.0, 550.0),
        ]
        run_end = SIGNAL_CLOSE + timedelta(hours=3, minutes=15)  # 08:15 UTC
        modes_cfg = {"default": {"breakeven": {"trigger_r": 1.0, "offset_bps": 15.0}, "partial": {"trigger_r": 1.5, "frac": 0.5}}}
        fpoints = None
    elif scenario == "C_stop":
        # 06:00 sakin -> 07:00 partial (BE kapali) -> 08:00 geri donup kalan miktarla baslangic stopunu (-180) vurur
        bar_offs = [
            _bar_off(0.0, 40.0, 20.0, 20.0),
            _bar_off(25.0, 320.0, -25.0, 290.0),
            _bar_off(290.0, 295.0, 230.0, -210.0),
            _bar_off(-210.0, -200.0, 240.0, -220.0),
        ]
        run_end = SIGNAL_CLOSE + timedelta(hours=3, minutes=15)  # 08:15 UTC
        modes_cfg = {"default": {"breakeven": None, "partial": {"trigger_r": 1.5, "frac": 0.5}}}
        fpoints = None
    elif scenario == "D_funding":
        # 06:00 funding #1 (tam baslangic qty) -> 07:00 partial -> 08:00 funding #2 (kalan qty) -> 09:00 target
        bar_offs = [
            _bar_off(0.0, 40.0, 20.0, 20.0),
            _bar_off(25.0, 320.0, -25.0, 290.0),
            _bar_off(290.0, 310.0, -270.0, 295.0),
            _bar_off(295.0, 580.0, -285.0, 560.0),
            _bar_off(560.0, 570.0, -540.0, 550.0),
        ]
        run_end = SIGNAL_CLOSE + timedelta(hours=4, minutes=15)  # 09:15 UTC
        modes_cfg = {"default": {"breakeven": {"trigger_r": 1.0, "offset_bps": 15.0}, "partial": {"trigger_r": 1.5, "frac": 0.5}}}
        f1_ts = SIGNAL_CLOSE + timedelta(hours=1)                # 06:00 UTC (full qty)
        f2_ts = SIGNAL_CLOSE + timedelta(hours=3)                # 08:00 UTC (remaining qty after 07:00 partial)
        f1_mark = round(p0 + sgn * 20.0, 2)
        f2_mark = round(p0 + sgn * 295.0, 2)
        f1_rate = 0.0005
        f2_rate = -0.0003
        fpoints = [
            FundingPoint(pair="BTC/USDT", ts=f1_ts, rate=f1_rate, mark=f1_mark),
            FundingPoint(pair="BTC/USDT", ts=f2_ts, rate=f2_rate, mark=f2_mark),
        ]
    else:  # E_no_partial
        bar_offs = [
            _bar_off(0.0, 40.0, 20.0, 20.0),
            _bar_off(20.0, 580.0, -10.0, 560.0),
            _bar_off(560.0, 570.0, -540.0, 550.0),
        ]
        run_end = SIGNAL_CLOSE + timedelta(hours=2, minutes=15)  # 07:15 UTC
        modes_cfg = {}
        fpoints = None

    df_btc, _ = _flat_series_offsets(ACTIVE_END, bar_offs)
    eng, cfg = _make_engine(
        tmp_path,
        f"a21_{scenario}_{side}",
        df_btc=df_btc,
        funding_points=fpoints,
        exit_modes_override=modes_cfg,
        target_mode="resting",
    )
    try:
        eng.start()
        rec = _capture_broker_events(eng)
        eng.signals = _DirectionalSignalSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            setup="TREND_BAR_BRK",
            side=side,
            entry=p0,
            stop=stop_px,
            target=target_px,
        )
        eng.run_range(ACTIVE_START, run_end, active_only=True)

        entry_fills = [fl for fl in rec["fills"] if fl.role == "entry"]
        assert len(entry_fills) == 1
        init_qty = float(entry_fills[0].qty)
        exit_fills = [fl for fl in rec["fills"] if fl.role in ("exit", "stop", "target")]

        if scenario == "A_open":
            opens = eng.state.open_positions()
            assert len(opens) == 1
            pos = opens[0]
            assert len(exit_fills) == 1
            p_qty = float(exit_fills[0].qty)
            p_px = float(exit_fills[0].price)
            rem_qty = float(pos.qty)
            assert abs((rem_qty + p_qty) - init_qty) <= QTY_TOL
            assert rem_qty < init_qty - 1e-6

            # Kalan stop ve target emirlerinin miktarlari kalan miktara esit olmali
            b_stops = [o for o in eng.broker.open_orders() if o.role == "stop" and o.pair == "BTC/USDT"]
            b_tgts = [o for o in eng.broker.open_orders() if o.role == "target" and o.pair == "BTC/USDT"]
            assert len(b_stops) == 1 and abs(float(b_stops[0].qty) - rem_qty) <= QTY_TOL
            assert len(b_tgts) == 1 and abs(float(b_tgts[0].qty) - rem_qty) <= QTY_TOL

            _assert_wallet_reconciliation(
                [],
                wallet_start=cfg.wallet_start,
                actual_wallet=eng.broker.account().wallet,
                taker_fee=cfg.cost.taker_fee,
                open_positions=opens,
                open_partial_legs_by_trade={int(pos.trade_id): [(p_qty, p_px)]},
                open_initial_qty_by_trade={int(pos.trade_id): init_qty},
            )
            _assert_healthy_reconcile(eng, run_end, expect_open_count=1)
        else:
            assert eng.state.open_positions() == []
            closed = [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"]
            assert len(closed) == 1
            tr = closed[0]

            if scenario in ("B_target", "D_funding"):
                assert tr.exit_reason == "target"
                assert len(exit_fills) == 2
            elif scenario == "C_stop":
                assert tr.exit_reason == "stop"
                assert len(exit_fills) == 2
            else:
                assert tr.exit_reason == "target"
                assert len(exit_fills) == 1

            legs = [(float(fl.qty), float(fl.price)) for fl in exit_fills]
            assert abs(sum(q for q, _ in legs) - init_qty) <= QTY_TOL

            fevs: list[tuple[float, ...]] = []
            if scenario == "D_funding":
                rem_after_partial = init_qty - legs[0][0]
                fevs = [
                    (f1_mark, f1_rate, init_qty),
                    (f2_mark, f2_rate, rem_after_partial),
                ]

            _assert_wallet_reconciliation(
                closed,
                wallet_start=cfg.wallet_start,
                actual_wallet=eng.broker.account().wallet,
                taker_fee=cfg.cost.taker_fee,
                funding_events_by_trade={int(tr.trade_id): fevs},
                exit_legs_by_trade={int(tr.trade_id): legs},
            )
            _assert_healthy_reconcile(eng, run_end, expect_open_count=0)
    finally:
        eng.shutdown("test_done")
