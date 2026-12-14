# trader/tests/engine/test_faz_g_h_suite.py
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import faz_g_telegram_digest  # noqa: E402
import faz_h_virtual_forward  # noqa: E402
import faz_ops_health_check  # noqa: E402

from trader_engine.marketdata.adapter import MarketBar, SQLiteBarMarketDataAdapter, SWING_HOLDOUT_START  # noqa: E402


def test_telegram_digest_dry_run_groups_and_safety() -> None:
    notifs = faz_g_telegram_digest.build_sample_entry_ready_notifications()
    kinds = {n["group_kind"] for n in notifs}
    assert "SINGLE" in kinds
    assert "CONFLUENCE_SAME_DIR" in kinds
    assert all(n["sent_over_network"] is False for n in notifs)

    txt = faz_g_telegram_digest.build_daily_digest_text(
        {
            "phase": "FAZ_E1",
            "holdout_lock_cutoff_utc": "2026-05-01T00:00:00Z",
            "total_bars_scanned": 1000,
            "coins_processed": 29,
            "delay_acceptance_stats": {"15": {"ACCEPTED": 9, "LATE_ENTRY_REJECTED": 1, "INVALIDATED_STOP_BROKEN": 0}},
            "summaries_by_delay_minutes": {"15": {"S05A|EX-D": {"n_closed": 10, "net_r_sum": 5.0, "expectancy_net_r": 0.5, "win_rate": 0.5, "profit_factor_net": 2.0}}},
        },
        None,
    )
    assert "LIVE EXECUTION DISABLED" in txt


def test_virtual_forward_holdout_lock_and_schema(tmp_path: Path) -> None:
    db_path = tmp_path / "bars.sqlite"
    store = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    t0 = datetime(2026, 3, 20, 0, 0, tzinfo=timezone.utc)
    bars = [
        MarketBar(
            "BINANCE:BTCUSDT:SPOT", "test", "1d",
            t0 + timedelta(days=k), t0 + timedelta(days=k + 1), t0 + timedelta(days=k + 1),
            100.0 + k, 102.0 + k, 99.0 + k, 101.0 + k, 1000.0, "USDT",
        )
        for k in range(30)
    ]
    store.upsert_bars(bars)
    store.close()

    uni = Path("trader/config/universe.production.json")
    rep = faz_h_virtual_forward.run_virtual_forward(
        universe_path=uni,
        db_path=db_path,
        window_start=datetime(2026, 4, 1, 0, 0, tzinfo=timezone.utc),
        window_end=datetime(2026, 4, 30, 20, 0, tzinfo=timezone.utc),
    )
    assert rep["live_execution_disabled"] is True
    assert rep["holdout_lock_cutoff_utc"].startswith("2026-05-01")
    assert "summary_closed" in rep and "summary_still_open" in rep


def test_ops_health_check_detects_holdout_violation(tmp_path: Path) -> None:
    db_path = tmp_path / "bad.sqlite"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE market_bars (instrument_id TEXT, timeframe TEXT, open_ts TEXT, close_ts TEXT)")
    conn.execute(
        "INSERT INTO market_bars VALUES (?, ?, ?, ?)",
        ("BINANCE:BTCUSDT:SPOT", "1d", "2026-05-01T00:00:00+00:00", SWING_HOLDOUT_START.isoformat()),
    )
    conn.commit()
    conn.close()

    code, rep = faz_ops_health_check.run_audit(
        universe_path=Path("trader/config/universe.production.json"),
        db_path=db_path,
        out_path=tmp_path / "audit.json",
        devir_dir=tmp_path,
        var_dir=tmp_path,
    )
    assert code == 2
    assert any(c["name"] == "sqlite_holdout_lock" and c["status"] == "FAIL" for c in rep["checks"])
