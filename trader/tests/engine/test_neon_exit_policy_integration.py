"""FAZ 1 / GOREV 004B-2A — Motor ornegine ozel cikis politikasi entegrasyon, A19 ve A20 testleri.

Kapsam:
- A19: exit_policies.py setup adi dogrulamasinin GOREV 003 ledger.py sozlesmesiyle hizalanmasi
- Secenek C: Engine.exit_policies salt-okunurlugu, global _EXIT_REGISTRY izolasyonu, coklu motor yalitimi
- Zaman stopu: Neon target setup'larinda time_stop_bars=None (DEFAULT_TIME_STOP=48 uygulanmaz)
- Resting target & LiveReconciler._targets: motor ornegine ozel cozumleyici kullanimi
- Eski (R1/T1) stratejiler, BosStrateji ve ozel Strategy.exit_policy() uyumlulugu
- A20: Yeniden baslatma guvenligi (ayni surum, eksik/bozuk politika, farkli surum, protect_first sirasi)
- A21: Tek islemli temiz Neon hedef senaryosu ve coklu Neon islem + funding finansal dogrulamasi
"""
from __future__ import annotations

import logging
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from trader_engine import position_manager as PM
from trader_engine.clock import SimClock
from trader_engine.engine import Engine, build_engine
from trader_engine.exit_policies import ExitPolicyError, ExitPolicyResolver, ExitPolicySpec
from trader_engine.marketdata.store import FundingPoint
from trader_engine.position_manager import ExitContext, ExitDecision, evaluate_exit, trail_stop_value
from trader_engine.reconcile import ReconcileReport
from trader_engine.reconcile_live import LiveReconciler
from trader_engine.strategies.base import StrategyError, StrategyInfo
from trader_engine.strategies.bos import BosStrateji
from trader_engine.strategies.neon_v1 import SETUPS as NEON_SETUPS, NeonV1Strateji
from trader_engine.types import BrokerPosition, Position

import sys
_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from neon_test_support import (  # noqa: E402
    init_fresh_neon_ledger,
    load_isolated_paper_config,
    make_1h_series,
    populate_market_store,
)
from test_neon_position_lifecycle import (  # noqa: E402
    ACTIVE_END,
    ACTIVE_START,
    SIGNAL_CLOSE,
    SIGNAL_OPEN,
    _DirectionalSignalSource,
    _assert_healthy_reconcile,
    _assert_valid_initial_stop,
    _assert_wallet_reconciliation,
    _build_continuous_neon_1h_series,
    _match_initial_stop_for_trade,
    _select_trade_by_decision,
    _write_store,
)

REAL_STARTUP_GATE = True


def _sample_pos(
    setup: str,
    *,
    side: str = "long",
    strategy_name: str = "neon_v1",
    strategy_version: str = "1.0",
    planned_target: float | None = 10400.0,
) -> Position:
    t0 = datetime(2026, 3, 11, 5, 0, tzinfo=timezone.utc)
    return Position(
        trade_id=1,
        bot="learner",
        pair="BTC/USDT",
        side=side,
        setup=setup,
        status="open",
        decision_id=1,
        signal_bar_close_ts=t0,
        entry_ts=t0,
        entry_bar_open=t0,
        entry_price=10000.0,
        qty=0.1,
        leverage=2,
        initial_stop=9850.0 if side == "long" else 10150.0,
        current_stop=9850.0 if side == "long" else 10150.0,
        stop_seq=0,
        stop_client_id="trLs-init",
        planned_target=planned_target,
        trail_atr=3.0,
        param_version_id=1,
        trigger_tf="1h",
        risk_amount=15.0,
        margin=500.0,
        rh=None,
        rl=None,
        fee_entry=0.5,
        funding_paid=0.0,
        mfe_price=10000.0,
        mae_price=10000.0,
        exit_reason=None,
        exit_client_id=None,
        closed_ts=None,
        strategy_name=strategy_name,
        strategy_version=strategy_version,
    )


def _calm_ctx(n_closed: int = 1) -> ExitContext:
    return ExitContext(
        bar_close_ts=datetime(2026, 3, 11, 6, 0, tzinfo=timezone.utc),
        highs=np.array([10050.0], dtype=float),
        lows=np.array([9950.0], dtype=float),
        atrs=np.array([40.0], dtype=float),
        regime_last="trend_up",
        last_close=10010.0,
        n_closed=n_closed,
    )


def _make_engine(tmp_path: Path, name: str, *, df_btc: pd.DataFrame | None = None,
                 funding_points: list[FundingPoint] | None = None,
                 exit_modes_override: dict | None = None,
                 target_mode: str | None = None) -> tuple[Engine, object]:
    if df_btc is None:
        df_btc, _ = _build_continuous_neon_1h_series(gap_drop=0.0)
    db_path = _write_store(tmp_path, name=name, df_btc=df_btc, funding_points=funding_points)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override=exit_modes_override)
    if target_mode is not None:
        cfg = replace(cfg, target_mode=target_mode)
    init_fresh_neon_ledger(cfg)
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    return eng, cfg


# ================================================================== 1. A19: SETUP DOGRULAMASI
@pytest.mark.parametrize(
    "bad_setup",
    [
        "lower",
        "BAD__SETUP",
        "ABCDEFGHI",              # 9 karakter duz kod (eski sinir 2..8)
        "BEAR_TRAP@1h",           # kol anahtari setup anahtari degildir
        "A\x00B",
        "T1\n",
        "_BEAR_TRAP",
        "BEAR_TRAP_",
        "A_BCDEFGHIJKLMNOPQRS",   # 20 karakter (> 19)
        "T1-BAD_MIX",             # tire ve alt cizgi birlikte
        "",
        "T",                      # 1 karakter (< 2)
    ],
)
def test_a19_exit_policies_rejects_invalid_setup_names(bad_setup):
    """A19: GOREV 003 ledger.py sozlesmesine aykiri tum setup adlari ExitPolicyError ile reddedilir."""
    with pytest.raises(ExitPolicyError) as ei:
        ExitPolicyResolver.from_entries({bad_setup: ExitPolicySpec("target", None)})
    assert ei.value.code == "invalid_setup_name"


@pytest.mark.parametrize(
    "good_setup",
    [
        "T1",
        "R1",
        "MF1-YUTAN",
        "ABCDEFGH-1234567890",
        "BEAR_TRAP",
        "ATR_ASYM_REV",
        "TREND_BAR_BRK",
        "DARVAS_BRK",
    ],
)
def test_a19_exit_policies_accepts_valid_legacy_and_neon_setups(good_setup):
    """A19: Gecerli eski ve Neon setup kodlari kabul edilir."""
    res = ExitPolicyResolver.from_entries({good_setup: ExitPolicySpec("target", None)})
    assert res.mode_of(good_setup) == "target"
    assert res.time_stop_of(good_setup) is None


def test_a19_invalid_policy_provider_and_return_types_raise_clear_error():
    """A19: Bozuk default_exit_policies saglayicisi veya gecersiz donus tipi ExitPolicyError uretir."""
    info = StrategyInfo(
        name="broken_s", version="1.0", setups=("TREND_BAR_BRK",),
        timeframes=("trigger",), allowed_trigger_tfs=("1h",),
        warmup_bars={}, window_bars={}, min_contiguous={}, param_specs=(), paper_allowed=True,
    )
    bad_non_callable = SimpleNamespace(info=info, default_exit_policies={"TREND_BAR_BRK": ExitPolicySpec("target", None)})
    with pytest.raises(ExitPolicyError) as ei1:
        ExitPolicyResolver.from_strategy(bad_non_callable)
    assert ei1.value.code == "invalid_policy_provider"

    bad_str_return = SimpleNamespace(info=info, default_exit_policies=lambda: "target")
    with pytest.raises(ExitPolicyError) as ei2:
        ExitPolicyResolver.from_strategy(bad_str_return)
    assert ei2.value.code == "invalid_policy_collection"

    bad_int_return = SimpleNamespace(info=info, default_exit_policies=lambda: 123)
    with pytest.raises(ExitPolicyError) as ei3:
        ExitPolicyResolver.from_strategy(bad_int_return)
    assert ei3.value.code == "invalid_policy_collection"


# ================================================================== 2. SECENEK C: IZOLASYON VE ZAMAN STOPU
def test_neon_engine_exit_policies_readonly_no_global_leak_and_no_48_bar_time_stop(tmp_path):
    """Neon motoru kendi salt-okunur cozumleyicisini tasir; global kaydi kirletmez; 500 barda time_stop uretmez."""
    before = dict(PM._EXIT_REGISTRY)
    eng, _ = _make_engine(tmp_path, "ro_neon")
    try:
        eng.start()
        assert dict(PM._EXIT_REGISTRY) == before
        for s in NEON_SETUPS:
            assert eng.exit_policies.mode_of(s) == "target"
            assert eng.exit_policies.time_stop_of(s) is None
            assert PM.exit_mode_of(s) is None
            # 500 kapanmis bar sonra bile time_stop OLMAMALI (DEFAULT_TIME_STOP=48 asla uygulanmaz)
            pos = _sample_pos(s, side="long")
            dec = evaluate_exit(pos, _calm_ctx(n_closed=500), policies=eng.exit_policies)
            assert dec == ExitDecision("none", None, None, None)

        # Salt-okunurluk kaniti
        with pytest.raises(TypeError):
            eng.exit_policies.specs["TREND_BAR_BRK"] = ExitPolicySpec("trail", None)  # type: ignore[index]
        with pytest.raises(AttributeError):
            eng.exit_policies = ExitPolicyResolver.from_entries({})  # type: ignore[misc]

        # Bilinmeyen setup hala guvenli force_exit uretir
        dec_unk = evaluate_exit(_sample_pos("UNKNOWN_XX"), _calm_ctx(n_closed=1), policies=eng.exit_policies)
        assert dec_unk == ExitDecision("exit", "force_exit", None, None)
    finally:
        eng.shutdown("test_done")


def test_position_manager_trail_and_explicit_time_stop_with_resolver():
    """PositionManager.evaluate_exit ve trail_stop_value dis resolver ile calisir; global kayda bakmaz."""
    res = ExitPolicyResolver.from_entries({
        "CUSTOM_TGT": ExitPolicySpec("target", 5),
        "CUSTOM_TRL": ExitPolicySpec("trail", None),
    })
    assert PM.exit_mode_of("CUSTOM_TGT") is None
    assert PM.exit_mode_of("CUSTOM_TRL") is None

    pos_tgt = _sample_pos("CUSTOM_TGT")
    assert evaluate_exit(pos_tgt, _calm_ctx(n_closed=4), policies=res).kind == "none"
    assert evaluate_exit(pos_tgt, _calm_ctx(n_closed=5), policies=res) == ExitDecision("exit", "time_stop", None, None)

    pos_trl = _sample_pos("CUSTOM_TRL", planned_target=None)
    ctx_trl = ExitContext(
        bar_close_ts=datetime(2026, 3, 11, 6, 0, tzinfo=timezone.utc),
        highs=np.array([10300.0], dtype=float),
        lows=np.array([10000.0], dtype=float),
        atrs=np.array([50.0], dtype=float),
        regime_last="trend_up",
        last_close=10250.0,
        n_closed=1,
    )
    stop_val, armed = trail_stop_value(pos_trl, ctx_trl, policies=res)
    assert armed is True and stop_val > pos_trl.initial_stop


def test_two_engines_have_isolated_resolvers_and_declarative_gap_not_masked_by_global(tmp_path):
    """Iki motor birbirini etkilemez; deklaratif stratejinin eksigi global _EXIT_REGISTRY ile maskelenmez."""
    # R1 global _EXIT_REGISTRY'de kayitli olmasina ragmen, deklaratif strateji R1'i bildirmezse hata alir
    assert PM.exit_mode_of("R1") == "target"

    class _IncompleteDeclarativeNeon(NeonV1Strateji):
        def __init__(self):
            super().__init__()
            self.info = replace(self.info, name="incomplete_decl", version="1.0", setups=("R1", "TREND_BAR_BRK"))

        def default_exit_policies(self):
            return {"TREND_BAR_BRK": ExitPolicySpec("target", None)}  # R1 bilerek eksik!

    eng_ok, _ = _make_engine(tmp_path / "e1", "e1_ok")
    eng_bad, _ = _make_engine(tmp_path / "e2", "e2_bad")
    try:
        # eng_bad stratejisini eksik deklaratif stratejiyle degistirip yeniden baslat
        eng_bad.strategy = _IncompleteDeclarativeNeon()
        eng_bad._init_exit_policies()
        assert eng_bad._exit_policy_error is not None
        assert eng_bad._exit_policy_error.code == "missing_setup_policies"
        assert eng_bad.exit_policies.mode_of("R1") is None

        # eng_ok bundan hic etkilenmez
        assert eng_ok._exit_policy_error is None
        assert eng_ok.exit_policies.mode_of("TREND_BAR_BRK") == "target"
    finally:
        eng_ok.shutdown("test_done")
        eng_bad.shutdown("test_done")


def test_legacy_strategy_snapshot_immutable_and_bos_and_custom_exit_policy(tmp_path, monkeypatch):
    """Eski (R1/T1) strateji salt-okunur kopya alir; BosStrateji ve ozel exit_policy() korunur."""
    eng, _ = _make_engine(tmp_path, "legacy_compat")
    try:
        # 1) BosStrateji (setups=()) -> bos salt-okunur cozumleyici, hata yok
        eng.strategy = BosStrateji()
        eng._init_exit_policies()
        assert eng._exit_policy_error is None
        assert len(eng.exit_policies) == 0

        # 2) Eski (default_exit_policies olmayan) strateji -> PM._EXIT_REGISTRY'nin degistirilemez kopyasi
        legacy_info = replace(NeonV1Strateji().info, name="legacy_s", version="1.0", setups=("R1", "T1"))
        legacy_strat = SimpleNamespace(info=legacy_info, exit_policy=lambda: None)
        eng.strategy = legacy_strat
        eng._init_exit_policies()
        assert eng._exit_policy_error is None
        assert eng.exit_policies.mode_of("R1") == "target"
        assert eng.exit_policies.mode_of("T1") == "trail"
        assert eng.exit_policies.time_stop_of("T1") is None

        # Global _EXIT_REGISTRY sonradan degisse de eng.exit_policies degismez
        monkeypatch.setitem(PM._EXIT_REGISTRY, "R1", ("trail", 10))
        assert eng.exit_policies.mode_of("R1") == "target"

        # 3) Ozel Strategy.exit_policy() korunur
        custom_dec = ExitDecision("exit", "manual", None, None)
        custom_pol = SimpleNamespace(evaluate=lambda pos, ctx: custom_dec)
        custom_strat = SimpleNamespace(
            info=replace(NeonV1Strateji().info, name="custom_p", version="1.0", setups=("CUSTOM_X",)),
            exit_policy=lambda: custom_pol,
        )
        eng.strategy = custom_strat
        eng._init_exit_policies()
        assert eng._exit_policy_error is None
        assert eng.strategy.exit_policy().evaluate(_sample_pos("CUSTOM_X"), _calm_ctx()) == custom_dec
    finally:
        eng.shutdown("test_done")


# ================================================================== 3. RESTING TARGET & LIVERECONCILER._TARGETS
def test_resting_target_and_live_reconciler_use_engine_exit_policies(tmp_path):
    """Engine._target_wanted ve LiveReconciler._targets global _EXIT_REGISTRY yerine eng.exit_policies kullanir."""
    eng, cfg = _make_engine(tmp_path, "resting_neon", target_mode="resting")
    try:
        eng.start()
        pos_neon = _sample_pos("TREND_BAR_BRK", strategy_name="neon_v1", strategy_version="1.0")
        assert PM.exit_mode_of("TREND_BAR_BRK") is None
        assert eng._target_wanted(pos_neon) is True

        # Surum uyumsuz pozisyonda resting target kurulmaz
        pos_old_ver = _sample_pos("TREND_BAR_BRK", strategy_name="neon_v1", strategy_version="0.9")
        assert eng._target_wanted(pos_old_ver) is False

        # LiveReconciler._targets motorun exit_mode_fn'ini kullanir
        placed_targets: list[tuple] = []

        class _StubReconciler(LiveReconciler):
            def _rules(self, pair):
                return (0.1, 0.001)

            def _reinstall_target(self, cur, qty, now, acts, finds, *, why, replace_ids):
                placed_targets.append((cur.trade_id, cur.setup, qty, why))
                acts.append(f"target_reinstalled:{cur.trade_id}")
                return "ok"

        with eng.state.tx():
            eng.state.insert_position(pos_neon)
        rec = _StubReconciler(
            cfg, eng.broker, eng.state, eng.ledger, eng.orders, eng.clock, eng.kill, eng.pause,
            exit_mode_fn=eng._position_exit_mode,
        )
        bp = BrokerPosition(
            pair="BTC/USDT", side="long", qty=0.1, entry_price=10000.0,
            leverage=2, margin=500.0, liq_price=5000.0, funding_paid=0.0,
            fee_paid_entry=0.5, opened_ts=ACTIVE_START,
        )
        acts: list[str] = []
        finds: list[str] = []
        rec._targets(pos_neon, bp, [], ACTIVE_START + timedelta(hours=1), acts, finds)
        assert len(placed_targets) == 1 and placed_targets[0][1] == "TREND_BAR_BRK"

        # Surum uyumsuz pozisyonda LiveReconciler._targets yeni hedef kurmaz
        placed_targets.clear()
        pos_old2 = replace(pos_old_ver, trade_id=2, pair="XAU/USDT")
        with eng.state.tx():
            eng.state.insert_position(pos_old2)
        rec._targets(pos_old2, replace(bp, pair="XAU/USDT"), [], ACTIVE_START + timedelta(hours=1), acts, finds)
        assert placed_targets == []
    finally:
        eng.shutdown("test_done")


# ================================================================== 4. A20: YENIDEN BASLATMA GUVENLIGI
def test_a20_restart_same_strategy_and_version_rebuilds_policy_and_reaches_target(tmp_path):
    """A20 / Senaryo 1: Ayni strateji + ayni surum yeniden baslatmasinda politika deterministik kurulur ve hedefe ulasilir."""
    df_btc, _ = _build_continuous_neon_1h_series(gap_drop=0.0)
    db_path = _write_store(tmp_path, name="restart_same", df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path)
    init_fresh_neon_ledger(cfg)

    mid_ts = SIGNAL_CLOSE + timedelta(hours=1)  # 06:00 UTC (TREND_BAR_BRK acik, sakin bar)
    end_ts = SIGNAL_CLOSE + timedelta(hours=2, minutes=30)  # 07:30 UTC (hedef kapanisi tamamlanir, 2. islem oncesi)

    eng1 = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng1.start()
        eng1.run_range(ACTIVE_START, mid_ts, active_only=True)
        opens1 = eng1.state.open_positions()
        assert len(opens1) == 1 and opens1[0].setup == "TREND_BAR_BRK"
        assert (opens1[0].strategy_name, opens1[0].strategy_version) == ("neon_v1", "1.0")
    finally:
        eng1.shutdown("restart_test_stop")
        eng1.state.close()
        eng1.ledger.close()

    # Ayni strateji + ayni surum ile yeniden baslat
    eng2 = build_engine(cfg, clock=SimClock(mid_ts))
    try:
        eng2.start()
        assert eng2._exit_policy_error is None
        assert "exit_policy_invalid" not in eng2.state.block_reasons()
        assert "exit_policy_version_mismatch" not in eng2.state.block_reasons()
        assert eng2.exit_policies.mode_of("TREND_BAR_BRK") == "target"
        assert eng2.exit_policies.time_stop_of("TREND_BAR_BRK") is None

        eng2.run_range(mid_ts, end_ts, active_only=True)
        closed = [t for t in eng2.ledger.list_closed_trades() if t.pair == "BTC/USDT"]
        assert len(closed) == 1
        assert closed[0].setup == "TREND_BAR_BRK"
        assert closed[0].exit_reason == "target"
        _assert_healthy_reconcile(eng2, end_ts, expect_open_count=0)
    finally:
        eng2.shutdown("test_done")


def test_a20_restart_corrupt_policy_does_not_halt_protection_blocks_entries_and_keeps_stop_and_manual_close(tmp_path, caplog):
    """A20 / Senaryo 2: Eksik/bozuk politika acik pozisyon koruma dongusunu durdurmaz; girisleri bloklar,
    CRITICAL loglar, koruyucu stopu ve manuel kapatmayi calisir halde tutar."""
    df_btc, _ = _build_continuous_neon_1h_series(gap_drop=0.0)
    db_path = _write_store(tmp_path, name="restart_corrupt", df_btc=df_btc)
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
        eng1.shutdown("restart_corrupt_stop")
        eng1.state.close()
        eng1.ledger.close()

    class _CorruptNeon(NeonV1Strateji):
        def default_exit_policies(self):
            return {"TREND_BAR_BRK": ExitPolicySpec("target", None)}  # Diger 3 Neon setup eksik!

    caplog.set_level(logging.CRITICAL, logger="engine")
    eng2 = build_engine(cfg, clock=SimClock(mid_ts))
    try:
        eng2.strategy = _CorruptNeon()
        eng2._init_exit_policies()
        assert eng2._exit_policy_error is not None
        # start() cokmeden calisir; yeni girisler bloklanir
        eng2.start()
        assert "exit_policy_invalid" in eng2.state.block_reasons()
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)

        # Bar kapanisinda _exits() korlemesine force_exit veya yanlis politika uygulamaz; koruyucu stop brokerda kalir
        eng2.run_range(mid_ts, mid_ts + timedelta(hours=1), active_only=True)
        still_open = [p for p in eng2.state.open_positions() if p.trade_id == open_tid]
        assert len(still_open) == 1
        assert any(o.role == "stop" and o.pair == "BTC/USDT" for o in eng2.broker.open_orders())

        # Manuel kapatma yolu calismaya devam eder
        eng2._submit_exit(still_open[0], "manual", mid_ts + timedelta(hours=1), quote=False)
        eng2.run_range(mid_ts + timedelta(hours=1), mid_ts + timedelta(hours=1, minutes=5), active_only=True)
        assert eng2.state.open_positions() == []
        closed = [t for t in eng2.ledger.list_closed_trades() if t.trade_id == open_tid]
        assert len(closed) == 1 and closed[0].exit_reason == "manual"
    finally:
        eng2.shutdown("test_done")


def test_a20_restart_different_version_preserves_strategy_change_with_open_positions(tmp_path):
    """A20 / Senaryo 3a: State KV strateji etiketi farkli ve acik pozisyon varken mevcut strategy_change_with_open_positions korunur."""
    df_btc, _ = _build_continuous_neon_1h_series(gap_drop=0.0)
    db_path = _write_store(tmp_path, name="restart_ver_kv", df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path)
    init_fresh_neon_ledger(cfg)

    mid_ts = SIGNAL_CLOSE + timedelta(hours=1)
    eng1 = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng1.start()
        eng1.run_range(ACTIVE_START, mid_ts, active_only=True)
        assert len(eng1.state.open_positions()) == 1
    finally:
        eng1.shutdown("stop")
        eng1.state.close()
        eng1.ledger.close()

    class _NeonV2(NeonV1Strateji):
        def __init__(self):
            super().__init__()
            self.info = replace(self.info, version="2.0")

    eng2 = build_engine(cfg, clock=SimClock(mid_ts))
    try:
        eng2.strategy = _NeonV2()
        eng2._init_exit_policies()
        with pytest.raises(StrategyError) as ei:
            eng2.start()
        assert ei.value.code == "strategy_change_with_open_positions"
    finally:
        eng2.shutdown("test_done")


def test_a20_restart_different_position_version_blocks_entries_and_forbids_silent_policy_transfer(tmp_path, caplog):
    """A20 / Senaryo 3b: Ayni setup adi (TREND_BAR_BRK) yeni surumde (2.0) farkli politika tasisada,
    1.0 ile acilmis acik pozisyona sessizce uygulanmaz; girisler bloklanir, CRITICAL loglanir, koruyucu stop korunur."""
    df_btc, _ = _build_continuous_neon_1h_series(gap_drop=0.0)
    db_path = _write_store(tmp_path, name="restart_ver_pos", df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path)
    init_fresh_neon_ledger(cfg)

    mid_ts = SIGNAL_CLOSE + timedelta(hours=1)
    eng1 = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng1.start()
        eng1.run_range(ACTIVE_START, mid_ts, active_only=True)
        assert len(eng1.state.open_positions()) == 1
        # State KV etiketini 2.0'a esitleyip yalnizca pozisyon uzerindeki strategy_version="1.0" kontrolunu izole et
        with eng1.state.tx():
            eng1.state.kv_set("strategy", "strategy:neon_v1@2.0")
    finally:
        eng1.shutdown("stop")
        eng1.state.close()
        eng1.ledger.close()

    class _NeonV2ShortTimeStop(NeonV1Strateji):
        def __init__(self):
            super().__init__()
            self.info = replace(self.info, version="2.0")

        def default_exit_policies(self):
            # 2.0'da TREND_BAR_BRK icin 1 barlik zaman stopu tanimli; 1.0 pozisyonuna sessizce AKTARILMAMALI!
            return {
                "BEAR_TRAP": ExitPolicySpec("target", 1),
                "ATR_ASYM_REV": ExitPolicySpec("target", 1),
                "TREND_BAR_BRK": ExitPolicySpec("target", 1),
                "DARVAS_BRK": ExitPolicySpec("target", 1),
            }

    caplog.set_level(logging.CRITICAL, logger="engine")
    eng2 = build_engine(cfg, clock=SimClock(mid_ts))
    try:
        eng2.strategy = _NeonV2ShortTimeStop()
        eng2._init_exit_policies()
        eng2.start()

        assert "exit_policy_version_mismatch" in eng2.state.block_reasons()
        assert any("operator mudahalesi" in r.getMessage() for r in caplog.records)

        # 06:00 -> 07:00 barinda yeni surumun 1-barlik time_stop'u 1.0 pozisyonuna uygulanmamali!
        eng2.run_range(mid_ts, mid_ts + timedelta(hours=1), active_only=True)
        closed = eng2.ledger.list_closed_trades()
        assert not any(t.exit_reason == "time_stop" for t in closed), (
            f"A20 ihlali: 2.0 cikis politikasi 1.0 pozisyonuna sessizce uygulandi: {closed}"
        )
        assert len(eng2.state.open_positions()) == 1
        assert any(o.role == "stop" and o.pair == "BTC/USDT" for o in eng2.broker.open_orders())
    finally:
        eng2.shutdown("test_done")


# ================================================================== 5. A21: TEMIZ TEK-ISLEM NEON VE COKLU NEON + FUNDING
def test_a21_single_trade_neon_deterministic_target_clean_wallet_and_reconcile(tmp_path):
    """A21: Ikinci sinyal oncesinde biten deterministik tek islemli gercek Neon TREND_BAR_BRK senaryosu.
    0 acik pozisyon, yalniz 'target' cikisi, A18 kesin stop eslesmesi, tam cuzdan ve actions=() mutabakati."""
    df_btc, _ = _build_continuous_neon_1h_series(gap_drop=0.0)
    end_before_second = SIGNAL_CLOSE + timedelta(hours=2, minutes=30)  # 07:30 UTC -> 1. islem hedefte kapandi, 2. sinyal (08:00) oncesi
    eng, cfg = _make_engine(tmp_path, "a21_single_neon", df_btc=df_btc)
    try:
        eng.start()
        stop_orders: list[tuple] = []
        orig_place_stop = eng.broker.place_stop

        def spy_place_stop(req):
            res = orig_place_stop(req)
            stop_orders.append((req, res))
            return res

        eng.broker.place_stop = spy_place_stop

        # 06:00 sakin barinda acik kalma kontrolu
        calm_ts = SIGNAL_CLOSE + timedelta(hours=1)
        eng.run_range(ACTIVE_START, calm_ts, active_only=True)
        assert len(eng.state.open_positions()) == 1
        assert eng.ledger.list_closed_trades() == []

        eng.run_range(calm_ts, end_before_second, active_only=True)
        decisions = [d for d in eng.ledger.list_decisions() if d.pair == "BTC/USDT"]
        closed = [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"]
        assert len(closed) == 1
        assert eng.state.open_positions() == []

        _, tr = _select_trade_by_decision(decisions, closed, setup="TREND_BAR_BRK", side="long", decision_ts=SIGNAL_CLOSE)
        assert tr.exit_reason == "target"

        stop_req, stop_res = _match_initial_stop_for_trade(eng.state, tr.trade_id, stop_orders)
        assert stop_res.status == "accepted"
        _assert_valid_initial_stop(stop_req, side=tr.side, entry_price=tr.entry_price, qty=tr.qty)

        _assert_wallet_reconciliation(
            closed,
            wallet_start=cfg.wallet_start,
            actual_wallet=eng.broker.account().wallet,
            taker_fee=cfg.cost.taker_fee,
        )
        _assert_healthy_reconcile(eng, end_before_second, expect_open_count=0)
    finally:
        eng.shutdown("test_done")


def test_a21_multi_trade_neon_setups_with_funding_and_exact_stop_matching(tmp_path):
    """A21 + A18: Iki Neon setup'i (TREND_BAR_BRK long target + DARVAS_BRK short stop) ile
    funding tahakkuku, her iki islem icin kesin stop eslesmesi ve tam cuzdan mutabakati."""
    df_btc = make_1h_series(ACTIVE_END, 1320, base_price=10000.0, drift_per_bar=0.4, bar_range=60.0)
    p0 = float(df_btc.loc[SIGNAL_OPEN, "close"])
    p1 = p0 + 450.0
    p2 = p1 + 10.0
    bars = [
        (p0, p0 + 25.0, p0 - 25.0, p0 + 15.0),
        (p0 + 15.0, p1 + 40.0, p0 + 5.0, p1),
        (p1, p2 + 20.0, p1 - 15.0, p2),
        (p2, p2 + 260.0, p2 - 20.0, p2 + 220.0),
        (p2 + 220.0, p2 + 240.0, p2 + 200.0, p2 + 215.0),
    ]
    for h_offset, (o, h, l, c) in enumerate(bars, start=1):
        df_btc.loc[SIGNAL_OPEN + timedelta(hours=h_offset), ["open", "high", "low", "close"]] = [o, h, l, c]

    # 08:00 UTC funding noktasi tam 2. islem acildiktan sonra degil, 1. islem icin 06:00'da orneklenmez;
    # 08:00'da 2. islem henuz acilmadan/acilista oldugundan funding'i 06:00'da 1. islem acikken uygula
    f_ts = SIGNAL_CLOSE + timedelta(hours=1)
    f_rate = 0.0004
    f_mark = round(p0 + 15.0, 2)
    fpoints = [FundingPoint(pair="BTC/USDT", ts=f_ts, rate=f_rate, mark=f_mark)]

    eng, cfg = _make_engine(tmp_path, "a21_multi_neon", df_btc=df_btc, funding_points=fpoints, exit_modes_override={})
    try:
        eng.start()
        stop_orders: list[tuple] = []
        orig_place_stop = eng.broker.place_stop

        def spy_place_stop(req):
            res = orig_place_stop(req)
            stop_orders.append((req, res))
            return res

        eng.broker.place_stop = spy_place_stop

        d1 = SIGNAL_CLOSE
        d2 = SIGNAL_CLOSE + timedelta(hours=3)
        eng.signals = _DirectionalSignalSource.multi(
            eng.signals,
            {
                d1: ("TREND_BAR_BRK", "long", p0, p0 - 180.0, p0 + 400.0),
                d2: ("DARVAS_BRK", "short", p2, p2 + 180.0, p2 - 420.0),
            },
        )
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        decisions = [d for d in eng.ledger.list_decisions() if d.pair == "BTC/USDT"]
        closed = sorted([t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"], key=lambda t: t.trade_id)
        assert len(closed) == 2

        _, tr1 = _select_trade_by_decision(decisions, closed, setup="TREND_BAR_BRK", side="long", decision_ts=d1)
        _, tr2 = _select_trade_by_decision(decisions, closed, setup="DARVAS_BRK", side="short", decision_ts=d2)
        assert tr1.exit_reason == "target"
        assert tr2.exit_reason == "stop"

        s1_req, s1_res = _match_initial_stop_for_trade(eng.state, tr1.trade_id, stop_orders)
        s2_req, s2_res = _match_initial_stop_for_trade(eng.state, tr2.trade_id, stop_orders)
        assert s1_res.status == "accepted" and s2_res.status == "accepted"
        assert s1_req.client_id != s2_req.client_id
        _assert_valid_initial_stop(s1_req, side="long", entry_price=tr1.entry_price, qty=tr1.qty)
        _assert_valid_initial_stop(s2_req, side="short", entry_price=tr2.entry_price, qty=tr2.qty)

        _assert_wallet_reconciliation(
            closed,
            wallet_start=cfg.wallet_start,
            actual_wallet=eng.broker.account().wallet,
            taker_fee=cfg.cost.taker_fee,
            funding_events_by_trade={int(tr1.trade_id): [(f_mark, f_rate)], int(tr2.trade_id): []},
        )
        _assert_healthy_reconcile(eng, ACTIVE_END, expect_open_count=0)
    finally:
        eng.shutdown("test_done")
