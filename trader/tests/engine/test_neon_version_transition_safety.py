"""FAZ 1 / Bolum 5 — A20 Strateji Surum Gecisi Guvenligi testleri.

Kapsam:
- Eski surumden (0.9 vs 1.0) kalan acik pozisyon: otomatik goc YOK, stratejik cikis yok,
  koruyucu emirler korunur, yeni girisler bloklanir (exit_policy_version_mismatch + CRITICAL)
- Eski surum acik pozisyon + bekleyen kismi emir (pending partial) bozulmaz
- Eski surum acik pozisyon: koruyucu stop dolumu, manuel kapatma (force_exit), kill-switch ve mutabakat calisir
- Bozuk / eksik cikis politikasi: exit_policy_invalid blogu + yeni giris kapali + koruyucu stop/kill calisir
- kv('strategy') degisikligi acik pozisyon varken fail-closed StrategyError('strategy_change_with_open_positions') uretir
"""

from __future__ import annotations

import logging
import sys
from datetime import timedelta
from pathlib import Path

import pytest

from trader_engine.clock import SimClock
from trader_engine.engine import build_engine
from trader_engine.exit_policies import ExitPolicyError
from trader_engine.strategies.base import StrategyError

REAL_STARTUP_GATE = True

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from test_neon_engine_integration import (  # noqa: E402
    init_fresh_neon_ledger,
    load_isolated_paper_config,
)
from test_neon_position_lifecycle import (  # noqa: E402
    ACTIVE_END,
    ACTIVE_START,
    SIGNAL_CLOSE,
    SIGNAL_OPEN,
    _DirectionalSignalSource,
    _build_directional_component_1h_series,
    _write_store,
)


def _open_neon_position(
    tmp_path: Path,
    name: str,
    *,
    setup: str = "DARVAS_BRK",
    side: str = "long",
    stop_hit_after: bool = False,
):
    df_btc, sig_close = _build_directional_component_1h_series(side=side, target_hour_offset=3)
    if stop_hit_after:
        # 2. saatte koruyucu stopu net bicimde tetikle
        ts_drop = SIGNAL_OPEN + timedelta(hours=2)
        df_btc.loc[ts_drop, ["open", "high", "low", "close"]] = [
            sig_close,
            sig_close + 5.0,
            sig_close - 300.0,
            sig_close - 250.0,
        ]
    db_path = _write_store(tmp_path, name=name, df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path / f"run_{name}", market_db=db_path)
    init_fresh_neon_ledger(cfg)
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    eng.start()
    sgn = 1.0 if side == "long" else -1.0
    eng.signals = _DirectionalSignalSource(
        eng.signals,
        target_D=SIGNAL_CLOSE,
        setup=setup,
        side=side,
        entry=sig_close,
        stop=sig_close - sgn * 150.0,
        target=sig_close + sgn * 375.0,
    )
    eng.run_range(ACTIVE_START, SIGNAL_CLOSE, active_only=True)
    pos = eng.state.position_for_pair("BTC/USDT")
    assert pos is not None
    return eng, cfg, pos


def _mark_pos_old_version(eng, tid: int, old_ver: str = "0.9") -> None:
    with eng.state.tx():
        eng.state.update_position(tid, strategy_version=old_ver)


def test_a20_old_version_open_position_no_auto_migration_blocks_entries_preserves_protection(tmp_path, caplog):
    """Eski surumden (0.9) kalan acik pozisyon otomatik goc ettirilmez, stratejik cikis uygulanmaz,
    yeni girisler bloklanir ve koruyucu stop korunur."""
    eng, cfg, pos = _open_neon_position(tmp_path, "a20_old_ver_no_mig")
    tid = pos.trade_id
    orig_stop_cid = pos.stop_client_id
    orig_stop_px = pos.current_stop
    _mark_pos_old_version(eng, tid, "0.9")
    eng.shutdown("restart_prep")
    eng.state.close()
    eng.ledger.close()

    caplog.set_level(logging.CRITICAL, logger="engine")
    eng2 = build_engine(cfg, clock=SimClock(SIGNAL_CLOSE + timedelta(minutes=1)))
    try:
        eng2.start()
        assert "exit_policy_version_mismatch" in eng2.state.block_reasons()
        p2 = eng2.state.get_position(tid)
        assert p2 is not None and p2.strategy_version == "0.9"
        assert p2.stop_client_id == orig_stop_cid
        assert p2.current_stop == pytest.approx(orig_stop_px)
        assert eng2._can_apply_strategic_exit_policy(p2, log_block=False) is False
        assert any("farkli strateji/surume ait" in r.message for r in caplog.records)

        # Mutabakat saglikli calisir ve otomatik goc yapmaz
        rep = eng2._reconcile(SIGNAL_CLOSE + timedelta(minutes=2))
        assert rep.ok is True
        assert eng2.state.get_position(tid).strategy_version == "0.9"
    finally:
        eng2.shutdown("test_done")


def test_a20_old_version_open_position_with_pending_partial_not_corrupted(tmp_path):
    """Eski surum acik pozisyonda bekleyen kismi emir (pending partial) bozulmaz ve
    stratejik cikis uygulanmadan pozisyon korunur."""
    eng, cfg, pos = _open_neon_position(tmp_path, "a20_pending_partial")
    tid = pos.trade_id
    _mark_pos_old_version(eng, tid, "0.9")
    with eng.state.tx():
        eng.state.kv_set(f"partial:{tid}", {"state": "pending", "cid": "trLx-old-partial-1", "qty": 0.04})
    try:
        eng._check_exit_policies_health()
        assert "exit_policy_version_mismatch" in eng.state.block_reasons()
        assert eng._can_apply_strategic_exit_policy(eng.state.get_position(tid), log_block=False) is False
        pk = eng.state.kv_get(f"partial:{tid}")
        assert pk is not None and pk["state"] == "pending" and pk["cid"] == "trLx-old-partial-1"
    finally:
        eng.shutdown("test_done")


def test_a20_old_version_open_position_protective_stop_closes_cleanly(tmp_path):
    """Eski surum acik pozisyonun mevcut koruyucu stop emri gerceklesince temizce kapanir
    (stratejik cikis kapali kalsa bile koruyucu stop calisir)."""
    eng, cfg, pos = _open_neon_position(tmp_path, "a20_protective_close", stop_hit_after=True)
    tid = pos.trade_id
    _mark_pos_old_version(eng, tid, "0.9")
    try:
        eng._check_exit_policies_health()
        assert "exit_policy_version_mismatch" in eng.state.block_reasons()

        # Fiyat koruyucu stopa ulastiginda broker koruyucu stop emri pozisyonu kapatir
        eng.run_range(SIGNAL_CLOSE, ACTIVE_END, active_only=True)
        assert eng.state.position_for_pair("BTC/USDT") is None
        closed = [t for t in eng.ledger.list_closed_trades() if t.trade_id == tid]
        assert len(closed) == 1
        assert closed[0].exit_reason == "stop"

        # Pozisyon kapandiktan sonra saglik kontrolu surum uyusmazligi blogunu temizler
        eng._check_exit_policies_health()
        assert "exit_policy_version_mismatch" not in eng.state.block_reasons()
    finally:
        eng.shutdown("test_done")


def test_a20_old_version_open_position_kill_switch_closes_safely(tmp_path):
    """Eski surum acik pozisyonda kill-switch (KILL) guvenle kapatma yapar."""
    eng, cfg, pos = _open_neon_position(tmp_path, "a20_kill_switch")
    tid = pos.trade_id
    _mark_pos_old_version(eng, tid, "0.9")
    try:
        eng._check_exit_policies_health()
        assert "exit_policy_version_mismatch" in eng.state.block_reasons()

        kill_file = Path(cfg.kill_file)
        kill_file.parent.mkdir(parents=True, exist_ok=True)
        kill_file.write_text("operator_a20_kill", encoding="utf-8")

        eng.run_range(SIGNAL_CLOSE, SIGNAL_CLOSE + timedelta(hours=1), active_only=True)
        assert eng.state.position_for_pair("BTC/USDT") is None
        closed = [t for t in eng.ledger.list_closed_trades() if t.trade_id == tid]
        assert len(closed) == 1
    finally:
        eng.shutdown("test_done")


def test_a20_broken_exit_policy_blocks_entries_but_keeps_protective_stop_alive(tmp_path):
    """Bozuk/eksik cikis politikasinda yeni girisler exit_policy_invalid ile bloklanir,
    acik pozisyon koruyucu stopu calismaya devam eder."""
    eng, cfg, pos = _open_neon_position(tmp_path, "a20_broken_policy", stop_hit_after=True)
    tid = pos.trade_id
    try:
        eng._exit_policy_error = ExitPolicyError("exit_policy_missing", "test bozuk politika")
        eng._check_exit_policies_health()
        assert "exit_policy_invalid" in eng.state.block_reasons()
        assert eng._can_apply_strategic_exit_policy(eng.state.get_position(tid), log_block=False) is False

        eng.run_range(SIGNAL_CLOSE, ACTIVE_END, active_only=True)
        assert eng.state.position_for_pair("BTC/USDT") is None
        closed = [t for t in eng.ledger.list_closed_trades() if t.trade_id == tid]
        assert len(closed) == 1
        assert closed[0].exit_reason == "stop"
        assert "exit_policy_invalid" in eng.state.block_reasons()
    finally:
        eng.shutdown("test_done")


def test_a20_strategy_kv_change_with_open_positions_fails_closed(tmp_path):
    """kv('strategy') farkli surum/strateji gosterirken acik pozisyon varsa start()
    otomatik goc yapmaz, fail-closed StrategyError('strategy_change_with_open_positions') firlatir."""
    eng, cfg, pos = _open_neon_position(tmp_path, "a20_kv_change")
    with eng.state.tx():
        eng.state.kv_set("strategy", "strategy:neon_v1@0.9")
    eng.shutdown("restart_prep")
    eng.state.close()
    eng.ledger.close()

    eng2 = build_engine(cfg, clock=SimClock(SIGNAL_CLOSE + timedelta(minutes=1)))
    try:
        with pytest.raises(StrategyError) as ei:
            eng2.start()
        assert ei.value.code == "strategy_change_with_open_positions"
        assert eng2.state.kv_get("strategy") == "strategy:neon_v1@0.9"
    finally:
        eng2.shutdown("test_done")
