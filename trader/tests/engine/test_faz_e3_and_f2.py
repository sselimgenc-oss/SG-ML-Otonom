# trader/tests/engine/test_faz_e3_and_f2.py
from __future__ import annotations

import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import faz_e3_portfolio_risk_sim as e3  # noqa: E402
import faz_f2_ml1_ensemble as f2  # noqa: E402
import faz_f_ml1_shadow as f1  # noqa: E402
from trader_engine.swing import FEATURE_IDS_R21  # noqa: E402


def test_e3_max_open_positions_and_max_per_market() -> None:
    trades = [
        {"signal_id": "1", "instrument_id": "BINANCE:BTCUSDT:SPOT", "strategy_id": "S05A", "timeframe": "1d", "decision_ts": "2026-04-01T00:00:00Z", "exit_ts": "2026-04-05T00:00:00Z", "net_r": 1.0},
        {"signal_id": "2", "instrument_id": "BINANCE:ETHUSDT:SPOT", "strategy_id": "S05A", "timeframe": "1d", "decision_ts": "2026-04-01T04:00:00Z", "exit_ts": "2026-04-05T00:00:00Z", "net_r": 1.0},
        {"signal_id": "3", "instrument_id": "BIST:THYAO:EQUITY", "strategy_id": "S03A", "timeframe": "1d", "decision_ts": "2026-04-01T08:00:00Z", "exit_ts": "2026-04-05T00:00:00Z", "net_r": 1.0},
    ]
    rep = e3.simulate_portfolio(trades, max_open_positions=2, max_per_market=1)
    assert rep["summary"]["accepted_trades"] == 2
    assert rep["summary"]["skipped_capacity"] == 1
    assert rep["by_market"]["crypto"]["skipped_max_per_market"] == 1
    assert rep["by_market"]["bist"]["accepted"] == 1
    assert rep["trade_log"][1]["skip_reason"] == "MAX_PER_MARKET"

    rep_open = e3.simulate_portfolio(trades, max_open_positions=2, max_per_market=3)
    assert rep_open["trade_log"][2]["skip_reason"] == "MAX_OPEN_POSITIONS"


def test_e3_compound_vs_fixed_and_drawdown() -> None:
    trades = [
        {"signal_id": "1", "instrument_id": "BIST:THYAO:EQUITY", "strategy_id": "S05A", "timeframe": "1d", "decision_ts": "2026-04-01T00:00:00Z", "exit_ts": "2026-04-02T00:00:00Z", "net_r": 2.0},
        {"signal_id": "2", "instrument_id": "BIST:AKBNK:EQUITY", "strategy_id": "S05A", "timeframe": "1d", "decision_ts": "2026-04-03T00:00:00Z", "exit_ts": "2026-04-04T00:00:00Z", "net_r": -1.0},
    ]
    comp = e3.simulate_portfolio(trades, risk_per_trade_pct=1.0, initial_capital=10000.0, sizing_mode="compound")
    fix = e3.simulate_portfolio(trades, risk_per_trade_pct=1.0, initial_capital=10000.0, sizing_mode="fixed")
    assert comp["summary"]["final_capital"] < fix["summary"]["final_capital"]
    assert comp["summary"]["max_drawdown_pct"] > 0.0


def test_f2_ridge_stumps_and_ensemble_walk_forward() -> None:
    rng = np.random.default_rng(7)
    X_neg = rng.normal(-1.8, 0.5, size=(30, 3))
    X_pos = rng.normal(1.8, 0.5, size=(30, 3))
    X = np.vstack([X_neg, X_pos])
    y_bin = np.concatenate([np.zeros(30), np.ones(30)])
    y_r = np.where(y_bin > 0.5, 1.5, -1.0)

    w_r = f2.fit_ridge_regression(X, y_r, l2_reg=5.0)
    p_r = f2.predict_ridge(X, w_r)
    assert f1.compute_roc_auc(y_bin.astype(np.int64), p_r) > 0.85

    stump = f2.fit_boosted_stumps(X, y_bin, n_estimators=15, lr=0.2)
    p_s = f2.predict_stumps_proba(X, stump)
    assert f1.compute_roc_auc(y_bin.astype(np.int64), p_s) > 0.85

    t0 = datetime(2025, 1, 1, tzinfo=timezone.utc)
    fids = list(FEATURE_IDS_R21)
    samples = []
    for i in range(40):
        win = (i % 2) == 0
        feats = {fid: (1.5 if win else -1.5) for fid in fids}
        samples.append(f1.LabeledSample(
            signal_id=f"S|{i}", instrument_id="BINANCE:BTCUSDT:SPOT" if i % 3 else "BIST:THYAO:EQUITY",
            strategy_id="S05A", timeframe="1d", direction="long",
            decision_ts=t0 + timedelta(days=2 * i), exit_ts=t0 + timedelta(days=2 * i + 1),
            net_r=1.2 if win else -1.0, y=1 if win else 0, features=feats,
        ))
    folds, pooled = f2.run_ensemble_walk_forward(samples, n_folds=4, purge_days=5)
    assert len(folds) == 4
    for mkey in f2.MODEL_KEYS:
        assert mkey in pooled and pooled[mkey]["baseline_all"]["n"] == 24
