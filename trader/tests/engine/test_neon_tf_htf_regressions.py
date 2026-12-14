"""FAZ 1 / GOREV 004B-2B — A03 (step_tf / _multi_tf) ve A10 (4h HTF nedenselligi) regresyon testleri.

Kapsam:
1. 1h stratejide 24 saat boyunca 24 degerlendirme ve eksiksiz veride sifir sahte gap.
2. 15m trigger ile 4h kapanis sinirlari (03:45 -> 20:00-00:00, 04:00 -> 00:00-04:00, 07:45 -> 00:00-04:00, 08:00 -> 04:00-08:00).
3. 1h trigger ile 4h kapanis sinirlari ve tek-barlik DataFrame ile acik trigger_tf destegi.
4. Gelecek mum fiyatlari degistirilince gecmis kararlarin degismemesi (15m ve 1h tam compute lookahead kontrolu).
5. Restart sonrasi step_tf tutarliligi (acik pozisyon yokken 1h, acik pozisyon varken kv_tf korunumu).
6. Bilesik stratejilerde ozel decision_tf ve _multi_tf korunmasi.
7. Runtime parametre aktivasyonu sirasinda trigger_tf degisim guvenligi.
"""
from __future__ import annotations

import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from trader_engine.clock import SimClock
from trader_engine.engine import build_engine
from trader_engine.strategies.base import StrategyContext
from trader_engine.strategies.neon_v1 import NeonV1Strateji, _htf_direction

REAL_STARTUP_GATE = True

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from neon_test_support import (  # noqa: E402
    default_signal_params_dict,
    init_fresh_neon_ledger,
    load_isolated_paper_config,
    make_1h_series,
    populate_market_store,
)
from test_neon_htf_contract import DAY, EXPECTED_DIR_BY_D, _make_htf_flip_series  # noqa: E402
from test_neon_timeframe_contract import ACTIVE_END, ACTIVE_START, _build_24h_paper_engine  # noqa: E402


def _make_15m_from_1h(df_1h: pd.DataFrame) -> pd.DataFrame:
    """1h serisinden her saat icin 4 adet 15m bar uretir (etiket=sol acilis zamani)."""
    rows = []
    idx = []
    for ts, r in df_1h.iterrows():
        for k in range(4):
            t15 = ts + timedelta(minutes=15 * k)
            idx.append(t15)
            rows.append({
                "open": float(r["open"]),
                "high": float(r["high"]),
                "low": float(r["low"]),
                "close": float(r["close"]),
                "volume": float(r["volume"]) / 4.0,
            })
    return pd.DataFrame(rows, index=pd.DatetimeIndex(idx, tz=timezone.utc))


def test_a03_1h_24h_exact_24_evals_zero_fake_gaps_and_step_tf_aligned(tmp_path):
    """A03: 1h stratejide 24 saat boyunca parite basina tam 24 degerlendirme, 0 sahte gap ve step_tf == tf == '1h'."""
    eng, _, _ = _build_24h_paper_engine(tmp_path)
    try:
        eng.start()
        assert eng.tf == "1h"
        assert eng.step_tf == "1h"
        assert eng._multi_tf is False

        calls = []
        orig = eng.signals.frame

        def spy(pair, D, params, vid):
            fr = orig(pair, D, params, vid)
            calls.append((pair, D, fr.status, fr.detail))
            return fr

        eng.signals.frame = spy
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        counts = Counter(p for p, _, _, _ in calls)
        fake_gaps = [c for c in calls if c[2] == "data_gap" and c[3] == "trigger_bar_missing"]
        assert fake_gaps == []
        assert counts["BTC/USDT"] == 24
        assert counts["XAU/USDT"] == 24
    finally:
        eng.shutdown("test_done")


def test_a03_restart_preserves_step_tf_without_and_with_open_position(tmp_path):
    """A03: Restart sonrasi acik pozisyon yokken step_tf=1h korunur; acik pozisyon varken eski kv_tf (15m) korunur."""
    eng, _, db_path = _build_24h_paper_engine(tmp_path)
    cfg = eng.cfg
    try:
        eng.start()
        assert eng.tf == "1h" and eng.step_tf == "1h" and eng._multi_tf is False
    finally:
        eng.shutdown("restart_1")
        eng.state.close()
        eng.ledger.close()

    # 1) Acik pozisyon yokken restart -> tf=step_tf='1h'
    eng2 = build_engine(cfg, clock=SimClock(ACTIVE_START + timedelta(hours=1)))
    try:
        eng2.start()
        assert eng2.tf == "1h"
        assert eng2.step_tf == "1h"
        assert eng2._multi_tf is False

        # 2) Acik pozisyon + kv trigger_tf='15m' simule et, sonra restart -> step_tf='15m' korunmali
        from trader_engine.state import Position
        pos = Position(
            trade_id=99, bot=cfg.bot, pair="BTC/USDT", side="long", setup="TREND_BAR_BRK",
            status="open", decision_id=1, signal_bar_close_ts=ACTIVE_START,
            entry_ts=ACTIVE_START, entry_bar_open=ACTIVE_START, entry_price=10500.0,
            qty=0.05, leverage=3, initial_stop=10300.0, current_stop=10300.0, stop_seq=0,
            stop_client_id="st-99", planned_target=11000.0, trail_atr=50.0,
            param_version_id=1, trigger_tf="15m", risk_amount=10.0, margin=175.0,
            rh=None, rl=None, fee_entry=0.25, funding_paid=0.0,
            mfe_price=10500.0, mae_price=10500.0, exit_reason=None, exit_client_id=None,
            closed_ts=None, strategy_name="neon_v1", strategy_version="1.0",
        )
        with eng2.state.tx():
            eng2.state.insert_position(pos)
            eng2.state.kv_set("trigger_tf", "15m")
    finally:
        eng2.shutdown("restart_2")
        eng2.state.close()
        eng2.ledger.close()

    eng3 = build_engine(cfg, clock=SimClock(ACTIVE_START + timedelta(hours=2)))
    try:
        eng3.start()
        assert eng3.tf == "15m"
        assert eng3.step_tf == "15m"
        assert eng3._multi_tf is False
        pre = eng3.gate.pre(ACTIVE_START + timedelta(hours=2), eng3.tf, eng3._params_ok, eng3._active_tf or eng3.tf)
        assert pre.ok is False and (pre.code == "trigger_tf_changed" or pre.skip_reason == "trigger_tf_changed")
    finally:
        eng3.shutdown("test_done")


def test_a03_composite_strategy_preserves_decision_tf_and_multi_tf(tmp_path):
    """A03: Ozel decision_tf='15m' tanimli bilesik stratejide aktif tf='1h' olsa bile step_tf='15m' ve _multi_tf=True korunur."""
    eng, _, _ = _build_24h_paper_engine(tmp_path)
    try:
        eng.strategy.decision_tf = "15m"  # type: ignore[attr-defined]
        eng.signals.position_fn = None    # type: ignore[attr-defined]
        eng.start()
        assert eng.tf == "1h"
        assert eng.step_tf == "15m"
        assert eng._multi_tf is True
        assert eng.signals.position_fn == eng._position_for_arms  # type: ignore[attr-defined]
    finally:
        eng.shutdown("test_done")


def test_a03_runtime_param_activation_tf_change_keeps_step_tf_pinned_and_blocks_entries(tmp_path):
    """A03: Calisma zamaninda farkli trigger_tf aktive edilirse self.tf/step_tf sabit kalir ve gate yeni girisi engeller."""
    eng, _, _ = _build_24h_paper_engine(tmp_path)
    try:
        eng.start()
        assert eng.tf == "1h" and eng.step_tf == "1h"

        p15 = default_signal_params_dict()
        p15["trigger_tf"] = "15m"
        v2 = eng.ledger.create_user_version(p15, reason="neon_v1@1.0")
        eng.ledger.activate_version(v2, actor="user", reason="runtime_tf_change_test")

        eng._refresh_params()
        assert eng._active_tf == "15m"
        assert eng.tf == "1h"
        assert eng.step_tf == "1h"
        pre = eng.gate.pre(ACTIVE_START + timedelta(hours=1), eng.tf, eng._params_ok, eng._active_tf or eng.tf)
        assert pre.ok is False and (pre.code == "trigger_tf_changed" or pre.skip_reason == "trigger_tf_changed")
    finally:
        eng.shutdown("test_done")


def test_a10_15m_trigger_exact_4h_close_boundaries_full_and_truncated():
    """A10: 15m trigger ile 4h kapanis sinirlari (03:45, 04:00, 04:15, 07:45, 08:00) tam ve kesilmis gecmiste birebir."""
    df_1h, df_4h = _make_htf_flip_series(n_warmup_1h=240)
    df_15m = _make_15m_from_1h(df_1h)

    expected_15m = {
        DAY + timedelta(hours=3, minutes=45): (False, True),  # 20:00..00:00 DOWN
        DAY + timedelta(hours=4, minutes=0): (True, False),   # 00:00..04:00 UP
        DAY + timedelta(hours=4, minutes=15): (True, False),  # 00:00..04:00 UP
        DAY + timedelta(hours=7, minutes=45): (True, False),  # 00:00..04:00 UP
        DAY + timedelta(hours=8, minutes=0): (False, True),   # 04:00..08:00 DOWN
        DAY + timedelta(hours=8, minutes=15): (False, True),  # 04:00..08:00 DOWN
    }

    # Tam gecmis: acik trigger_tf='15m' ve otomatik cikarim (None) ayni sonucu vermeli
    up_full, dn_full = _htf_direction(df_4h, df_15m.index, trigger_tf="15m")
    up_auto, dn_auto = _htf_direction(df_4h, df_15m.index)
    assert up_full.equals(up_auto) and dn_full.equals(dn_auto)

    for D, exp in expected_15m.items():
        bar_open = pd.Timestamp(D - timedelta(minutes=15))
        assert (bool(up_full.loc[bar_open]), bool(dn_full.loc[bar_open])) == exp

        # Kesilmis gecmis (yalniz kapanmis 15m ve 4h barlar)
        sub_15m = df_15m.loc[df_15m.index <= bar_open]
        sub_4h = df_4h.loc[df_4h.index <= pd.Timestamp(D - timedelta(hours=4))]
        up_t, dn_t = _htf_direction(sub_4h, sub_15m.index, trigger_tf="15m")
        assert (bool(up_t.loc[bar_open]), bool(dn_t.loc[bar_open])) == exp

        # Tek barlik DataFrame ile acik trigger_tf='15m'
        one_idx = pd.DatetimeIndex([bar_open])
        up_1, dn_1 = _htf_direction(sub_4h, one_idx, trigger_tf="15m")
        assert (bool(up_1.iloc[0]), bool(dn_1.iloc[0])) == exp


def test_a10_1h_trigger_exact_boundaries_and_single_bar_explicit_tf():
    """A10: 1h trigger UTC ornekleri (03:00, 04:00, 05:00, 07:00, 08:00) ve tek-barlik indeks destegi."""
    df_1h, df_4h = _make_htf_flip_series(n_warmup_1h=240)
    up_1h, dn_1h = _htf_direction(df_4h, df_1h.index, trigger_tf="1h")

    for D, exp in EXPECTED_DIR_BY_D.items():
        bar_open = pd.Timestamp(D - timedelta(hours=1))
        assert (bool(up_1h.loc[bar_open]), bool(dn_1h.loc[bar_open])) == exp

        sub_4h = df_4h.loc[df_4h.index <= pd.Timestamp(D - timedelta(hours=4))]
        up_one, dn_one = _htf_direction(sub_4h, pd.DatetimeIndex([bar_open]), trigger_tf="1h")
        assert (bool(up_one.iloc[0]), bool(dn_one.iloc[0])) == exp


@pytest.mark.parametrize("tf", ["1h", "15m"])
def test_a10_future_bar_mutation_never_changes_past_decisions(tf):
    """A10: Gelecek mum fiyatlari degistirildiginde NeonV1Strateji.compute gecmis kararlarinin degismemesi."""
    df_1h, df_4h = _make_htf_flip_series(n_warmup_1h=240)
    df_trig = df_1h if tf == "1h" else _make_15m_from_1h(df_1h)
    delta = timedelta(hours=1) if tf == "1h" else timedelta(minutes=15)

    strat = NeonV1Strateji()
    params = default_signal_params_dict()
    params["trigger_tf"] = tf

    D_end = df_trig.index[-1].to_pydatetime() + delta
    base_sig = strat.compute(StrategyContext(
        pair="BTC/USDT", D=D_end, tf=tf, bars={tf: df_trig, "4h": df_4h}, params=params,
    ))

    cutoff_D = DAY + timedelta(hours=5)
    mut_trig = df_trig.copy()
    mut_4h = df_4h.copy()
    # cutoff_D anindan sonra kapanacak tum barlari sertce degistir
    mut_trig.loc[mut_trig.index + pd.Timedelta(delta) > pd.Timestamp(cutoff_D), ["open", "high", "low", "close"]] = 50000.0
    mut_4h.loc[mut_4h.index + pd.Timedelta(hours=4) > pd.Timestamp(cutoff_D), ["open", "high", "low", "close"]] = 50000.0

    mut_sig = strat.compute(StrategyContext(
        pair="BTC/USDT", D=D_end, tf=tf, bars={tf: mut_trig, "4h": mut_4h}, params=params,
    ))

    past_mask = df_trig.index + pd.Timedelta(delta) <= pd.Timestamp(cutoff_D)
    cols = ["signal", "setup", "side", "planned_entry", "planned_stop", "planned_target"]
    pd.testing.assert_frame_equal(base_sig.loc[past_mask, cols], mut_sig.loc[past_mask, cols])
