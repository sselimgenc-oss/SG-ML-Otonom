"""Öncelik 4 — ABD 30 (Alpaca), BIST 30 (EOD) ve Emtia 9 (OANDA/Dukascopy) Testleri (mock)."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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


def test_blocks_live_mode_and_research_db(tmp_path: Path):
    mod = _load_mod()
    now = datetime(2026, 12, 15, 16, 0, tzinfo=UTC)
    with pytest.raises(LiveExecutionDisabledError):
        mod.run_multi_market_update(
            bars_db_path=tmp_path / "paper_live_bars.sqlite",
            status_out_path=tmp_path / "status.json",
            env={},
            now_override=now,
            mode="live",
        )
    with pytest.raises(ValueError, match="faz_d_bars.sqlite"):
        mod.run_multi_market_update(
            bars_db_path=tmp_path / "faz_d_bars.sqlite",
            status_out_path=tmp_path / "status.json",
            env={},
            now_override=now,
            mode="paper",
        )


def test_missing_credentials_and_eod_reported_honestly(tmp_path: Path):
    mod = _load_mod()
    now = datetime(2026, 12, 15, 16, 0, tzinfo=UTC)
    res = mod.run_multi_market_update(
        bars_db_path=tmp_path / "paper_live_bars.sqlite",
        status_out_path=tmp_path / "multi_status.json",
        env={},
        now_override=now,
    )
    assert res["markets"]["us"]["target"] == 30
    assert res["markets"]["us"]["status"] == "missing_credentials"
    assert res["markets"]["bist"]["target"] == 30
    assert res["markets"]["bist"]["status"] == "awaiting_eod_source"
    assert res["markets"]["commodity"]["target"] == 9
    assert res["markets"]["commodity"]["status"] == "missing_credentials_and_eod"


def test_mock_alpaca_oanda_and_licensed_eod_update_without_secret_leak(tmp_path: Path):
    mod = _load_mod()
    now = datetime(2026, 12, 15, 16, 0, tzinfo=UTC)
    secret_key = "SUPER_SECRET_ALPACA_999"
    oanda_tok = "SUPER_SECRET_OANDA_888"

    # İzinli yerel BIST EOD (THYAO) ve Dukascopy (COFFEECMDUSX -> price_scale=0.01)
    bist_dir = tmp_path / "bist_eod"
    bist_dir.mkdir()
    (bist_dir / "THYAO.IS.csv").write_text(
        "date,open,high,low,close,volume\n2026-12-14,290,302,288,300,1500000\n",
        encoding="utf-8",
    )
    duka_dir = tmp_path / "duka_eod"
    duka_dir.mkdir()
    (duka_dir / "COFFEECMDUSX.csv").write_text(
        "date,open,high,low,close,volume\n2026-12-14,25000,25500,24800,25200,500\n",
        encoding="utf-8",
    )

    def _mock_http(url: str, *, params=None, headers=None, timeout=None):
        if "data.alpaca.markets" in url:
            return 200, {
                "bars": [
                    {"t": "2026-12-14T00:00:00Z", "o": 210.0, "h": 215.0, "l": 209.0, "c": 214.0, "v": 100000},
                ]
            }
        if "api-fxpractice.oanda.com" in url:
            return 200, {
                "candles": [
                    {"time": "2026-12-14T00:00:00Z", "complete": True, "volume": 400, "mid": {"o": "5.5", "h": "5.7", "l": "5.4", "c": "5.6"}},
                    {"time": "2026-12-15T00:00:00Z", "complete": False, "volume": 10, "mid": {"o": "5.6", "h": "5.7", "l": "5.5", "c": "5.65"}},
                ]
            }
        return 404, {}

    db_path = tmp_path / "paper_live_bars.sqlite"
    status_path = tmp_path / "multi_status.json"
    res = mod.run_multi_market_update(
        bars_db_path=db_path,
        status_out_path=status_path,
        bist_eod_dir=bist_dir,
        dukascopy_eod_dir=duka_dir,
        env={
            "APCA_API_KEY_ID": "PK_TEST",
            "APCA_API_SECRET_KEY": secret_key,
            "OANDA_API_TOKEN": oanda_tok,
        },
        now_override=now,
        http_get=_mock_http,
    )

    assert res["markets"]["us"]["updated"] == 30
    assert res["markets"]["bist"]["updated"] == 1
    assert res["markets"]["commodity"]["updated"] == 2  # WHEAT_USD + COFFEECMDUSX

    # Sır sızıntısı kontrolü
    status_raw = status_path.read_text(encoding="utf-8")
    assert secret_key not in status_raw
    assert oanda_tok not in status_raw

    # COFFEECMDUSX price_scale=0.01 doğrulaması (25200 -> 252.0)
    con = sqlite3.connect(str(db_path))
    try:
        coffee_close = con.execute(
            "SELECT close FROM market_bars WHERE instrument_id LIKE '%COFFEE%'"
        ).fetchone()[0]
        assert abs(coffee_close - 252.0) < 1e-6
    finally:
        con.close()
