"""FAZ 1 / Bolum 6 & 7 + FAZ 2A — Veri Butunlugu, Nedensellik (Causality) ve 32 Kombinasyonlu E2E Dogrulamasi.

Kapsam:
- Bolum 6 (Nedensellik ve Veri Butunlugu):
  1. NeonV1Strateji.compute gelecek-bar pertubasyon (lookahead) testi (15m ve 1h)
  2. ML1 ozellik izin listesi (assert_no_leak) + gelecek-bar pertubasyon testi (bar_features)
  3. NaN/Inf/eksik bar dayaniklilik testi (NeonV1Strateji.compute sonlu olmayan giris/stop uretmez)
  4. WindowedSignalSource vs PrecomputedSignalSource birebir esitlik (parity) testi
- Bolum 7 / FAZ 2A (32 Kombinasyonlu Uctan Uca Motor Dogrulamasi — build_engine + PaperBroker + Ledger + State):
  5. Kontrollu enjekte sinyaller (32 kombinasyon):
     4 Neon setup (ATR_ASYM_REV, BEAR_TRAP, DARVAS_BRK, TREND_BAR_BRK)
     x 2 yon (long, short)
     x 2 zaman dilimi (15m, 1h)
     x 2 ML1 durumu (acik, kapali)
     Her biri icin bagimsiz PnL, komisyon, cuzdan mutabakati, defter, mutabakat, ogrenme etiketi ve restart dogrulamasi.
  6. Gercek NeonV1Strateji sinyali (enjekte edilmemis):
     WindowedSignalSource -> Ml1Gate -> PaperBroker -> Ledger -> saglikli mutabakat.
"""

from __future__ import annotations

import math
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from trader_core import ledger as L
from trader_engine.clock import SimClock
from trader_engine.engine import build_engine
from trader_engine.precomputed import PrecomputedSignalSource
from trader_engine.strategies.base import StrategyContext
from trader_engine.strategies.neon_v1 import NeonV1Strateji
from trader_engine.strategy_runner import SignalFrame, SignalRow, WindowedSignalSource
from trader_ml.ml1 import features as F
from trader_ml.ml1 import model as M

REAL_STARTUP_GATE = True

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from neon_test_support import default_signal_params_dict  # noqa: E402
from test_neon_engine_integration import (  # noqa: E402
    init_fresh_neon_ledger,
    load_isolated_paper_config,
)
from test_neon_position_lifecycle import (  # noqa: E402
    ACTIVE_END,
    ACTIVE_START,
    PNL_TOL,
    SIGNAL_CLOSE,
    _assert_trade_financials,
    _build_continuous_neon_1h_series,
    _build_directional_component_1h_series,
    _write_store,
)


def _init_neon_ledger_for_tf(cfg, tf: str) -> int:
    Path(cfg.ledger_path).parent.mkdir(parents=True, exist_ok=True)
    led = L.open_ledger(cfg.ledger_path, cfg.bot, create=True, migrate=False)
    try:
        params = dict(default_signal_params_dict())
        params["trigger_tf"] = tf
        return led.init_params(params, reason="strategy:neon_v1@1.0 init")
    finally:
        led.close()


class _TfDirectionalSignalSource:
    """Kontrollu 32 kombinasyonlu E2E matrisi icin TF-duyarli (15m / 1h) enjekte SignalFrame ureticisi."""

    def __init__(self, inner, *, target_D: datetime, setup: str, side: str, tf: str, entry: float, stop: float, target: float):
        self._inner = inner
        self._target_D = target_D
        self._setup = setup
        self._side = side
        self._tf = tf
        self._entry = entry
        self._stop = stop
        self._target = target
        self.counters = inner.counters
        self.ml1 = getattr(inner, "ml1", None)

    def frame(self, pair: str, D: datetime, params, version_id: int) -> SignalFrame:
        if pair == "BTC/USDT" and D == self._target_D:
            delta = timedelta(minutes=15) if self._tf == "15m" else timedelta(hours=1)
            row = SignalRow(
                pair=pair,
                bar_open_ts=D - delta,
                bar_close_ts=D,
                signal=True,
                setup=self._setup,
                side=self._side,
                skip_reason=None,
                planned_entry=self._entry,
                planned_stop=self._stop,
                planned_target=self._target,
                rr=2.5,
                stop_dist_atr=2.4,
                atr_tf=60.0,
                atr_4h=120.0,
                atr_ratio=1.0,
                regime="trend_up" if self._side == "long" else "trend_down",
                rh=None,
                rl=None,
                rh_touches=0,
                rl_touches=0,
                ema_value=self._entry - 50.0 if self._side == "long" else self._entry + 50.0,
                body_ratio=0.7,
                wick_ratio=0.3,
                edge_dist_atr=0.2,
                pullback_ema=50,
                reasons=f"e2e_32|{self._setup}|{self._side}|{self._tf}",
                param_version_id=version_id,
                arm_id=f"{self._setup}@{self._tf}",
                tf=self._tf,
            )
            return SignalFrame(pair=pair, status="ok", detail=None, last=row, table=None)
        return SignalFrame(pair=pair, status="ok", detail=None, last=None, table=None)

    def exit_context(self, pair: str, pos, D: datetime):
        if self._tf == "15m":
            return self._inner.exit_context(pair, pos, D)
        aligned_D = D.replace(minute=0, second=0, microsecond=0)
        return self._inner.exit_context(pair, pos, aligned_D)


# ================================================================== BOLUM 6: NEDENSELLIK VE VERI BUTUNLUGU
@pytest.mark.parametrize("tf", ["15m", "1h"])
def test_causality_neon_strategy_zero_future_lookahead(tf):
    """Bolum 6: T anindan sonraki gelecek barlarin asiri bozulmasi T anindaki Neon sinyalini
    ve gostergelerini (signal, setup, side, entry, stop, target, atr_tf) ASLA degistirmemelidir."""
    df_1h, _ = _build_continuous_neon_1h_series()
    if tf == "15m":
        rows = []
        for ts, r in df_1h.iterrows():
            for q in range(4):
                rows.append((ts + timedelta(minutes=15 * q), r["open"], r["high"], r["low"], r["close"], r["volume"] / 4.0))
        trig_full = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"]).set_index("ts")
    else:
        trig_full = df_1h.copy()

    h4_full = (
        df_1h.resample("4h", label="left", closed="left")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        .dropna()
    )

    strat = NeonV1Strateji()
    params = {sp.name: sp.default for sp in strat.info.param_specs}
    params["trigger_tf"] = tf

    cut_idx = len(trig_full) - 20
    cut_ts = trig_full.index[cut_idx]
    D = cut_ts.to_pydatetime() + (timedelta(minutes=15) if tf == "15m" else timedelta(hours=1))

    trig_trunc = trig_full.iloc[: cut_idx + 1].copy()
    h4_trunc = h4_full[h4_full.index + pd.Timedelta(hours=4) <= pd.Timestamp(D)].copy()
    res_trunc = strat.compute(StrategyContext(pair="BTC/USDT", D=D, tf=tf, params=params, bars={tf: trig_trunc, "4h": h4_trunc}, last_exit=None))

    trig_pert = trig_full.copy()
    trig_pert.iloc[cut_idx + 1 :, trig_pert.columns.get_indexer(["open", "high", "low", "close"])] *= 10.0
    h4_pert = h4_full.copy()
    h4_pert.loc[h4_pert.index + pd.Timedelta(hours=4) > pd.Timestamp(D), ["open", "high", "low", "close"]] *= 0.1
    res_full_pert = strat.compute(StrategyContext(pair="BTC/USDT", D=D, tf=tf, params=params, bars={tf: trig_pert, "4h": h4_pert}, last_exit=None))

    r1 = res_trunc.loc[cut_ts]
    r2 = res_full_pert.loc[cut_ts]
    assert bool(r1["signal"]) == bool(r2["signal"])
    assert r1["setup"] == r2["setup"]
    assert r1["side"] == r2["side"]
    for col in ("planned_entry", "planned_stop", "planned_target", "atr_tf"):
        v1, v2 = r1[col], r2[col]
        if pd.isna(v1):
            assert pd.isna(v2), f"{col} uyumsuz: {v1} vs {v2}"
        else:
            assert float(v1) == pytest.approx(float(v2), rel=1e-9, abs=1e-9)


def test_causality_ml1_feature_allowlist_and_bar_features_no_lookahead():
    """Bolum 6: ML1 ozellik listesi yasakli gelecek/etiket oneklerini icermez ve
    F.bar_features gelecek bar pertubasyonundan etkilenmez."""
    names = M.feature_names()
    M.assert_no_leak(names)
    for bad in ("exit_price", "r_net", "mfe_R", "mae_R", "bars_held", "label_y", "gross_pnl"):
        with pytest.raises(ValueError):
            M.assert_no_leak(names + [bad])

    df_1h, _ = _build_continuous_neon_1h_series()
    h4 = (
        df_1h.resample("4h", label="left", closed="left")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        .dropna()
    )
    cut_idx = len(df_1h) - 20
    bar_ts = df_1h.index[cut_idx]
    dec_ts = bar_ts + pd.Timedelta(hours=1)
    cand = pd.DataFrame(
        [
            {
                "bar_ts": bar_ts,
                "decision_ts": dec_ts,
                "pair": "BTC/USDT",
                "tf": "1h",
                "arm_id": "DARVAS_BRK@1h",
                "setup": "DARVAS_BRK",
                "group": "SQUEEZE_BREAK",
                "side": "long",
                "entry_ref": float(df_1h.loc[bar_ts, "close"]),
                "stop": float(df_1h.loc[bar_ts, "close"]) - 150.0,
                "target": float(df_1h.loc[bar_ts, "close"]) + 375.0,
                "stop_dist_atr": 2.4,
            }
        ]
    )

    bf_trunc = F.bar_features(cand, lambda p, t: (df_1h.iloc[: cut_idx + 1], h4[h4.index + pd.Timedelta(hours=4) <= dec_ts]))
    df_pert = df_1h.copy()
    df_pert.iloc[cut_idx + 1 :, df_pert.columns.get_indexer(["open", "high", "low", "close"])] *= 15.0
    h4_pert = h4.copy()
    h4_pert.loc[h4_pert.index + pd.Timedelta(hours=4) > dec_ts, ["open", "high", "low", "close"]] *= 0.05
    bf_pert = F.bar_features(cand, lambda p, t: (df_pert, h4_pert))

    for col in bf_trunc.columns:
        v1, v2 = bf_trunc.iloc[0][col], bf_pert.iloc[0][col]
        if pd.isna(v1):
            assert pd.isna(v2), f"ML1 bar_feature lookahead tespit edildi: {col}"
        else:
            assert float(v1) == pytest.approx(float(v2), rel=1e-9, abs=1e-9), f"ML1 bar_feature farki: {col}"


def test_data_integrity_nan_inf_bars_never_emit_invalid_neon_signal():
    """Bolum 6: NaN/Inf bar verisinde NeonV1Strateji cokmez ve sonlu olmayan giris/stop sinyali uretmez."""
    df_1h, _ = _build_continuous_neon_1h_series()
    df_bad = df_1h.copy()
    df_bad.iloc[-10, df_bad.columns.get_loc("close")] = float("nan")
    df_bad.iloc[-5, df_bad.columns.get_loc("high")] = float("inf")
    h4_bad = (
        df_1h.resample("4h", label="left", closed="left")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        .dropna()
    )
    strat = NeonV1Strateji()
    params = {sp.name: sp.default for sp in strat.info.param_specs}
    params["trigger_tf"] = "1h"
    D = df_bad.index[-1].to_pydatetime() + timedelta(hours=1)
    out = strat.compute(StrategyContext(pair="BTC/USDT", D=D, tf="1h", params=params, bars={"1h": df_bad, "4h": h4_bad}, last_exit=None))
    sigs = out[out["signal"] == True]  # noqa: E712
    for _, r in sigs.iterrows():
        assert math.isfinite(float(r["planned_entry"]))
        assert math.isfinite(float(r["planned_stop"]))


def test_windowed_vs_precomputed_signal_parity(tmp_path):
    """Bolum 6: Ayni veri ve parametrelerle WindowedSignalSource ve PrecomputedSignalSource
    NeonV1Strateji icin birebir ayni SignalRow (signal, setup, side, arm_id, tf, entry, stop, target) uretir."""
    df_btc, _ = _build_continuous_neon_1h_series()
    db_path = _write_store(tmp_path, name="parity", df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path / "run_parity", market_db=db_path)
    init_fresh_neon_ledger(cfg)
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng.start()
        assert isinstance(eng.signals, WindowedSignalSource)
        params = dict(eng._params_map)
        vid = int(eng._version_id)

        fr_win = eng.signals.frame("BTC/USDT", SIGNAL_CLOSE, params, vid)
        pre_src = PrecomputedSignalSource(
            eng.view,
            eng.strategy,
            pairs=("BTC/USDT",),
            tf=str(params["trigger_tf"]),
            params=params,
            version_id=vid,
            end=ACTIVE_END,
        )
        fr_pre = pre_src.frame("BTC/USDT", SIGNAL_CLOSE, params, vid)

        assert fr_win.status == fr_pre.status == "ok"
        assert fr_win.last is not None and fr_pre.last is not None
        assert fr_win.last.signal == fr_pre.last.signal
        assert fr_win.last.setup == fr_pre.last.setup
        assert fr_win.last.side == fr_pre.last.side
        assert fr_win.last.arm_id == fr_pre.last.arm_id
        assert fr_win.last.tf == fr_pre.last.tf
        if fr_win.last.signal:
            assert fr_win.last.planned_entry == pytest.approx(fr_pre.last.planned_entry, abs=1e-9)
            assert fr_win.last.planned_stop == pytest.approx(fr_pre.last.planned_stop, abs=1e-9)
            if fr_win.last.planned_target is not None:
                assert fr_win.last.planned_target == pytest.approx(fr_pre.last.planned_target, abs=1e-9)
    finally:
        eng.shutdown("test_done")


# ================================================================== BOLUM 7 / FAZ 2A: 32 KOMBINASYONLU E2E DOGRULAMASI
@pytest.mark.parametrize("setup", ["ATR_ASYM_REV", "BEAR_TRAP", "DARVAS_BRK", "TREND_BAR_BRK"])
@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize("tf", ["15m", "1h"])
@pytest.mark.parametrize("ml_on", [True, False])
def test_e2e_32_combinations_4_setups_x_2_sides_x_2_tfs_x_ml_on_off(tmp_path, setup, side, tf, ml_on):
    """FAZ 2A Bolum 2 (Kontrollu enjekte sinyaller — 32 kombinasyon):
    4 Neon kurulumu x Long/Short x 15m/1h x ML1 acik/kapali.
    Gercek Engine, PaperBroker, Ledger ve State; bagimsiz PnL, komisyon, defter, mutabakat, ogrenme ve restart."""
    df_btc, sig_close = _build_directional_component_1h_series(side=side, target_hour_offset=3)
    tag = f"e2e32_{setup}_{side}_{tf}_{int(ml_on)}"
    db_path = _write_store(tmp_path, name=tag, df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path / f"run_{tag}", market_db=db_path)
    cfg.ml1["aktif"] = bool(ml_on)
    _init_neon_ledger_for_tf(cfg, tf)

    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng.start()
        assert eng.tf == tf
        wallet_start = float(eng.broker.account().wallet)
        taker_fee = float(cfg.cost.taker_fee)
        sgn = 1.0 if side == "long" else -1.0
        eng.signals = _TfDirectionalSignalSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            setup=setup,
            side=side,
            tf=tf,
            entry=sig_close,
            stop=sig_close - sgn * 150.0,
            target=sig_close + sgn * 375.0,
        )
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        closed = [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"]
        assert len(closed) == 1, f"Beklenen 1 kapanan islem ({setup}/{side}/{tf}/ml={ml_on}), gelen: {len(closed)}"
        tr = closed[0]
        assert tr.setup == setup and tr.side == side
        fin = _assert_trade_financials(tr, taker_fee=taker_fee)

        wallet_end = float(eng.broker.account().wallet)
        assert wallet_end - wallet_start == pytest.approx(fin["net_pnl"], abs=PNL_TOL)

        rep = eng._reconcile(ACTIVE_END)
        assert rep.ok is True and not rep.fatal

        decs = [d for d in eng.ledger.list_decisions() if d.final_action == "entered" and d.pair == "BTC/USDT"]
        assert len(decs) == 1
        assert decs[0].arm_id == f"{setup}@{tf}"
        assert decs[0].trigger_tf == tf

        if ml_on:
            assert eng.ml1 is not None
            assert decs[0].features.get("ml1_neden") == "ogrenme"
            jsonl_files = list((tmp_path / f"run_{tag}").rglob("*.jsonl"))
            assert len(jsonl_files) >= 1
        else:
            assert eng.ml1 is None
    finally:
        eng.shutdown("test_done")
        eng.state.close()
        eng.ledger.close()

    # Temiz restart dogrulamasi
    eng2 = build_engine(cfg, clock=SimClock(ACTIVE_END + timedelta(minutes=1)))
    try:
        eng2.start()
        assert eng2.state.open_positions() == []
        assert len(eng2.ledger.list_closed_trades()) == 1
        rep2 = eng2._reconcile(ACTIVE_END + timedelta(minutes=2))
        assert rep2.ok is True
    finally:
        eng2.shutdown("test_done")


@pytest.mark.parametrize("ml_on", [True, False])
def test_e2e_real_neon_strategy_signal_without_injection(tmp_path, ml_on):
    """FAZ 2A Bolum 2 (Gercek strateji sinyali — enjekte edilmemis, ML1 acik ve kapali ayri ayri):
    Gercek NeonV1Strateji + WindowedSignalSource + PaperBroker + Ledger -> saglikli mutabakat."""
    df_btc, _ = _build_continuous_neon_1h_series()
    db_path = _write_store(tmp_path, name=f"e2e_real_strat_{int(ml_on)}", df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path / f"run_real_strat_{int(ml_on)}", market_db=db_path)
    cfg.ml1["aktif"] = bool(ml_on)
    init_fresh_neon_ledger(cfg)

    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng.start()
        assert isinstance(eng.signals, WindowedSignalSource)
        if ml_on:
            assert eng.signals.ml1 is eng.ml1 and eng.ml1 is not None
        else:
            assert eng.ml1 is None
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        entered = [d for d in eng.ledger.list_decisions() if d.final_action == "entered" and d.pair == "BTC/USDT"]
        assert len(entered) >= 1, "Gercek NeonV1Strateji en az 1 sinyal uretip giris yapmaliydi"
        assert entered[0].arm_id is not None and "@" in entered[0].arm_id
        if ml_on:
            assert entered[0].features.get("ml1_neden") == "ogrenme"

        closed = [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"]
        assert len(closed) >= 1
        assert closed[0].exit_reason == "target"
        rep = eng._reconcile(ACTIVE_END)
        assert rep.ok is True and not rep.fatal
    finally:
        eng.shutdown("test_done")
