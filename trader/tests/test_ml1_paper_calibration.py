"""Öncelik 5 — ML1 Paper Kalibrasyon ve Telegram 12C Entegrasyon Testleri."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from trader_core import ledger as L
from trader_telegram.config import ControlCenterConfig
from trader_telegram.reader import load_readonly_snapshot

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[1]


def _load_cal_mod():
    spec = importlib.util.spec_from_file_location(
        "ml1_paper_calibration", REPO_TRADER / "scripts" / "ml1_paper_calibration.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ml1_paper_calibration"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_calibration_insufficient_sample_fails_closed():
    mod = _load_cal_mod()
    # Yalnız 5 örnek (< 30) -> gecti=False, sahte başarı üretmez
    cal = mod.compute_ml1_calibration([(0.7, 1.5), (0.6, 1.0), (0.4, -1.0), (0.55, 0.8), (0.65, 2.0)], min_islem=30)
    assert cal["n"] == 5
    assert cal["yeterli_orneklem"] is False
    assert cal["gecti"] is False
    assert cal["otomatik_degisiklik"] is False
    assert cal["lift_r"] is not None


def test_calibration_updates_durum_and_telegram_reads_it(tmp_path: Path):
    mod = _load_cal_mod()
    now = datetime(2026, 12, 15, 16, 0, tzinfo=UTC)
    learner_dir = tmp_path / "learner"
    learner_dir.mkdir(parents=True)

    # 30 kapanmış puanlı Ana işlem üret (yüksek skorlar daha çok kazanıyor)
    led = L.open_ledger(str(learner_dir / "ledger.sqlite"), "learner", clock=lambda: now)
    try:
        pvid = led.init_params(
            {
                "range_width_atr": 4.0,
                "vol_ratio_max": 1.5,
                "edge_zone_atr": 0.25,
                "pullback_ema": 50,
                "stop_buffer_atr": 0.3,
                "trail_atr": 3.0,
                "range_target_frac": 0.75,
                "rr_min": 1.5,
                "trigger_tf": "1h",
            },
            reason="test_cal",
        )
        for idx in range(1, 31):
            is_high = idx <= 15
            score = 0.70 if is_high else 0.35
            # Yüksek skorlarda %73 kazanç, düşük skorlarda %33 kazanç (kalibre!)
            win = (idx % 4 != 0) if is_high else (idx % 3 == 0)
            r_mult = 1.6 if win else -1.0
            exit_ts = now - timedelta(hours=idx * 4)
            entry_ts = exit_ts - timedelta(hours=8)
            did = led.record_decision(
                L.DecisionEvent(
                    bar_close_ts=entry_ts.replace(minute=0, second=0, microsecond=0),
                    trigger_tf="4h",
                    pair="BTCUSDT",
                    side="long",
                    setup="C10",
                    regime="trend_up",
                    atr_ratio=0.02,
                    rh=None,
                    rl=None,
                    rh_touches=0,
                    rl_touches=0,
                    features={"stop_dist_atr": 1.0, "atr_4h": 5.0, "atr_1h": 2.5, "ml1_skor": score, "ml1_esik": 0.5},
                    planned_entry=100.0,
                    planned_stop=95.0,
                    planned_target=None,
                    param_version_id=pvid,
                    veto_status="not_evaluated",
                    veto_reason=None,
                    risk_allowed=True,
                    risk_reason="ok",
                    size_qty=20.0,
                    size_notional=2000.0,
                    size_margin=2000.0,
                    size_risk_amount=100.0,
                    leverage=1,
                    final_action="entered",
                    skip_reason=None,
                    ml_score=score,
                    arm_id="C10@4h",
                    session_tag="open",
                    source="arm",
                )
            )
            led.record_trade_entry(
                L.TradeEntry(
                    trade_id=idx,
                    decision_id=did,
                    entry_ts=entry_ts,
                    entry_price=100.0,
                    qty=20.0,
                    leverage=1,
                    fee_entry=0.5,
                )
            )
            exit_px = 100.0 + (r_mult * 5.0)
            led.record_trade_exit(
                L.TradeExit(
                    trade_id=idx,
                    exit_ts=exit_ts,
                    exit_price=exit_px,
                    exit_reason="target" if win else "stop",
                    planned_exit=None,
                    fee_exit=0.5,
                    funding_paid=0.0,
                    leg_exit_price=exit_px,
                )
            )
    finally:
        led.close()

    con = sqlite3.connect(str(learner_dir / "ledger.sqlite"))
    try:
        con.execute("PRAGMA journal_mode=DELETE")
    finally:
        con.close()

    res = mod.run_calibration_update(learner_dir=learner_dir, min_islem=30, ece_maks=0.10, now_override=now)
    cal = res["kalibrasyon"]
    assert cal["n"] == 30
    assert cal["yeterli_orneklem"] is True
    assert cal["ece"] is not None and cal["ece"] <= 0.10
    assert cal["lift_r"] > 0.0
    assert cal["gecti"] is True
    assert cal["otomatik_degisiklik"] is False

    # Telegram 12C okuyucusu güncellenmiş durum.json'dan kalibrasyon sonucunu okur
    cfg = ControlCenterConfig(
        token="123456:FAKE_CAL_TOKEN",
        chat_id=900111222,
        user_id=900111222,
        data_dir=learner_dir,
        state_dir=tmp_path / "tg_state",
        strategies_path=REPO_TRADER / "config" / "paper_strategies.json",
        universe_path=REPO_TRADER / "config" / "universe.production.json",
    )
    snap = load_readonly_snapshot(cfg, now_fn=lambda: now)
    assert "Geçti" in snap.ml1_summary["calibration"]
    assert "n=30" in snap.ml1_summary["calibration"]
