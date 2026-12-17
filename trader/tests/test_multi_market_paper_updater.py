"""Öncelik 4 — Anahtarsız ABD 30, BIST 30 ve Emtia 9 (69 Enstrüman) Güncelleyici Testleri."""
from __future__ import annotations

import importlib.util
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from trader_engine.errors import LiveExecutionDisabledError

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[1]


def _load_mod():
    spec = importlib.util.spec_from_file_location(
        "multi_market_paper_updater", REPO_TRADER / "scripts" / "multi_market_paper_updater.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["multi_market_paper_updater"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_keyless_blocks_live_mode_and_research_db(tmp_path: Path):
    mod = _load_mod()
    now = datetime(2026, 12, 15, 16, 0, tzinfo=UTC)
    with pytest.raises(LiveExecutionDisabledError):
        mod.run_multi_market_update(
            bars_db_path=tmp_path / "paper_live_bars.sqlite",
            learner_dir=tmp_path / "learner",
            status_out_path=tmp_path / "status.json",
            now_override=now,
            mode="live",
        )
    with pytest.raises(ValueError, match="faz_d_bars.sqlite"):
        mod.run_multi_market_update(
            bars_db_path=tmp_path / "faz_d_bars.sqlite",
            learner_dir=tmp_path / "learner",
            status_out_path=tmp_path / "status.json",
            now_override=now,
            mode="paper",
        )


def test_keyless_updates_all_69_us_bist_commodity_with_closed_bars_only(tmp_path: Path):
    mod = _load_mod()
    now = datetime(2026, 12, 15, 16, 0, tzinfo=UTC)
    closed_ts = int(datetime(2026, 12, 14, 0, 0, tzinfo=UTC).timestamp())
    open_today_ts = int(datetime(2026, 12, 15, 0, 0, tzinfo=UTC).timestamp())  # henüz kapanmadı -> atılmalı

    def _mock_yahoo(url: str, *, params=None, timeout=None):
        return 200, {
            "chart": {
                "result": [
                    {
                        "timestamp": [closed_ts, open_today_ts],
                        "indicators": {
                            "quote": [
                                {
                                    "open": [200.0, 205.0],
                                    "high": [210.0, 212.0],
                                    "low": [195.0, 202.0],
                                    "close": [205.0, 208.0],
                                    "volume": [100000, 50000],
                                }
                            ]
                        },
                    }
                ]
            }
        }

    db_path = tmp_path / "paper_live_bars.sqlite"
    res = mod.run_multi_market_update(
        bars_db_path=db_path,
        learner_dir=tmp_path / "learner",
        status_out_path=tmp_path / "multi_status.json",
        now_override=now,
        http_get=_mock_yahoo,
    )

    assert res["api_key_required"] is False
    assert res["markets"]["us"]["updated"] == 30
    assert res["markets"]["bist"]["updated"] == 30
    assert res["markets"]["commodity"]["updated"] == 9

    # 69 enstrüman x 1 kapanmış bar = 69 bar (bugünün açık barı atıldı!) + COFFEE/WHEAT 0.01 ölçekli
    con = sqlite3.connect(str(db_path))
    try:
        total = con.execute("SELECT COUNT(*) FROM market_bars").fetchone()[0]
        assert total == 69
        coffee_c = con.execute(
            "SELECT close FROM market_bars WHERE instrument_id = 'GLOBAL:COFFEE:SPOT'"
        ).fetchone()[0]
        assert abs(coffee_c - 2.05) < 1e-6
    finally:
        con.close()
