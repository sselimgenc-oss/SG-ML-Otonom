"""FAZ 2A — Tasinabilir DEV_ROOT Veri Hazirlama ve Referans Backtest Calistiricisi testleri."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import faz2a_dev_runner as R  # noqa: E402


def _make_1m_df(start: datetime, n_minutes: int) -> pd.DataFrame:
    ts = [start + timedelta(minutes=i) for i in range(n_minutes)]
    return pd.DataFrame(
        {
            "timestamp": ts,
            "open": [10000.0 + i * 0.1 for i in range(n_minutes)],
            "high": [10002.0 + i * 0.1 for i in range(n_minutes)],
            "low": [9998.0 + i * 0.1 for i in range(n_minutes)],
            "close": [10001.0 + i * 0.1 for i in range(n_minutes)],
            "volume": [10.0] * n_minutes,
        }
    )


def test_faz2a_cutoff_and_holdout_guardrails(tmp_path):
    """2026-05-01 sonrasi tarihler ve holdout yollari kesin olarak reddedilir."""
    with pytest.raises(ValueError, match="2026-05-01"):
        R.clamp_dev_window(
            datetime(2024, 9, 1, tzinfo=timezone.utc),
            datetime(2026, 5, 2, tzinfo=timezone.utc),
        )
    with pytest.raises(ValueError, match="gelistirme siniri"):
        R.clamp_dev_window(
            datetime(2021, 8, 31, tzinfo=timezone.utc),
            datetime(2026, 5, 1, tzinfo=timezone.utc),
        )
    with pytest.raises(ValueError, match="Holdout"):
        R.assert_dev_path_safe(tmp_path / "holdout_data" / "BTCUSDT_1m.parquet")


def test_faz2a_1m_completed_utc_aggregation_drops_partial_windows(tmp_path):
    """1m verisinden 15m/1h/4h YALNIZCA eksiksiz tamamlanmis UTC araliklarindan uretilir."""
    t0 = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
    # 250 dakika = 1 tam 4h (240m) + 10 dakika yarim 15m/1h/4h -> yarim pencereler DUSMELI
    df = _make_1m_df(t0, 250)
    dev_root = tmp_path / "dev_data"
    dev_root.mkdir()
    df.to_parquet(dev_root / "BTCUSDT_1m.parquet", index=False)

    dfs, audit = R.prepare_dev_dataset(dev_root, t0, t0 + timedelta(hours=5))
    assert len(dfs["15m"]) == 16  # 240 / 15 = 16 tam 15m (kalan 10m dahil edilmez!)
    assert len(dfs["1h"]) == 4    # 240 / 60 = 4 tam 1h
    assert len(dfs["4h"]) == 1    # 240 / 240 = 1 tam 4h
    assert audit["ohlcv_audits"]["15m_from_1m"]["rows_in_window"] == 16


def test_faz2a_never_fabricates_15m_1h_from_4h(tmp_path):
    """Yalnizca 4h verisi varsa yapay 15m/1h ASLA uretilmez."""
    t0 = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
    df4 = pd.DataFrame(
        {
            "timestamp": [t0 + timedelta(hours=4 * i) for i in range(6)],
            "open": [10000.0] * 6,
            "high": [10100.0] * 6,
            "low": [9900.0] * 6,
            "close": [10050.0] * 6,
            "volume": [100.0] * 6,
        }
    )
    dev_root = tmp_path / "dev_only_4h"
    dev_root.mkdir()
    df4.to_csv(dev_root / "BTCUSDT_4h.csv", index=False)

    dfs, audit = R.prepare_dev_dataset(dev_root, t0, t0 + timedelta(hours=24))
    assert "4h" in dfs
    assert "15m" not in dfs and "1h" not in dfs
    assert audit["ohlcv_audits"]["15m"]["status"] == "MISSING_NO_FABRICATION"
    assert audit["ohlcv_audits"]["1h"]["status"] == "MISSING_NO_FABRICATION"


def test_faz2a_data_quality_audit_detects_duplicates_gaps_ohlc_and_post_cutoff(tmp_path):
    """Eksik mum, duplicate timestamp, OHLC tutarsizligi, 2026-05-01 sonrasi satir ve funding boslugu tespit edilir."""
    t0 = datetime(2026, 4, 30, 20, 0, tzinfo=timezone.utc)
    rows = [
        # 20:00 normal
        (t0, 100.0, 105.0, 95.0, 102.0, 50.0),
        # 20:00 duplicate
        (t0, 100.0, 105.0, 95.0, 103.0, 55.0),
        # 21:00 OHLC tutarsiz (high < close)
        (t0 + timedelta(hours=1), 102.0, 101.0, 99.0, 104.0, 40.0),
        # 22:00 EKSIK (bosluk)
        # 23:00 normal
        (t0 + timedelta(hours=3), 104.0, 108.0, 100.0, 106.0, 60.0),
        # 2026-05-01 00:00 SINIR DISI (haric tutulmali)
        (datetime(2026, 5, 1, 0, 0, tzinfo=timezone.utc), 106.0, 110.0, 105.0, 109.0, 70.0),
    ]
    df1h = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
    dev_root = tmp_path / "dev_audit"
    dev_root.mkdir()
    df1h.to_csv(dev_root / "BTCUSDT_1h.csv", index=False)

    dfs, audit = R.prepare_dev_dataset(dev_root, t0, datetime(2026, 5, 1, 0, 0, tzinfo=timezone.utc))
    a1h = audit["ohlcv_audits"]["1h"]
    assert a1h["duplicate_timestamps_raw"] == 1
    assert a1h["ohlc_inconsistent_rows"] == 1
    assert a1h["missing_bars"] == 1
    assert a1h["post_cutoff_rows_excluded"] == 1
    assert all(ts < pd.Timestamp(R.DEV_HARD_END) for ts in dfs["1h"].index)
    assert audit["series_audits"]["mark_price"]["present"] is False
    assert audit["series_audits"]["funding_8h"]["present"] is False


def test_faz2a_compute_backtest_metrics_complete():
    """Tum 13 performans metrigi (PF, WR, Expectancy, AvgR, DD, Sharpe, Sortino, aylik/setup/yon/ML1) dogru hesaplanir."""
    trades = [
        SimpleNamespace(
            setup="DARVAS_BRK", side="long", realized_pnl=200.0, gross_pnl=210.0,
            fee_entry=5.0, fee_exit=5.0, funding_paid=0.0, risk_amount=100.0,
            slippage_entry=1.0, slippage_exit=1.0, exit_ts=datetime(2025, 1, 10, tzinfo=timezone.utc),
        ),
        SimpleNamespace(
            setup="BEAR_TRAP", side="short", realized_pnl=-100.0, gross_pnl=-90.0,
            fee_entry=4.0, fee_exit=4.0, funding_paid=2.0, risk_amount=100.0,
            slippage_entry=0.5, slippage_exit=0.5, exit_ts=datetime(2025, 1, 20, tzinfo=timezone.utc),
        ),
        SimpleNamespace(
            setup="TREND_BAR_BRK", side="long", realized_pnl=150.0, gross_pnl=160.0,
            fee_entry=5.0, fee_exit=5.0, funding_paid=0.0, risk_amount=100.0,
            slippage_entry=1.0, slippage_exit=1.0, exit_ts=datetime(2025, 2, 5, tzinfo=timezone.utc),
        ),
    ]
    decs = [
        SimpleNamespace(final_action="entered", skip_reason=None),
        SimpleNamespace(final_action="entered", skip_reason=None),
        SimpleNamespace(final_action="entered", skip_reason=None),
        SimpleNamespace(final_action="skipped", skip_reason="ml_filter"),
    ]
    m = R.compute_backtest_metrics(trades, decs, wallet_start=10000.0, wallet_end=10250.0)
    assert m["total_trades"] == 3
    assert m["net_pnl"] == pytest.approx(250.0)
    assert m["gross_pnl"] == pytest.approx(280.0)
    assert m["profit_factor"] == pytest.approx(3.5)
    assert m["win_rate_pct"] == pytest.approx(66.67, abs=0.05)
    assert m["avg_r"] == pytest.approx(0.8333, abs=1e-3)
    assert m["total_fees"] == pytest.approx(28.0)
    assert m["total_funding"] == pytest.approx(2.0)
    assert m["total_slippage"] == pytest.approx(5.0)
    assert m["ml1_veto_rate_pct"] == pytest.approx(25.0)
    assert m["ml1_accept_rate_pct"] == pytest.approx(75.0)
    assert set(m["monthly"].keys()) == {"2025-01", "2025-02"}
    assert set(m["by_setup"].keys()) == {"BEAR_TRAP", "DARVAS_BRK", "TREND_BAR_BRK"}
    assert set(m["by_side"].keys()) == {"long", "short"}
