"""Öncelik 2 — Kripto 29 Otomatik 4H+1D Tarayıcı güvenlik, tazelik ve çift-kayıt testleri (mock)."""
from __future__ import annotations

import importlib.util
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from trader_engine.errors import LiveExecutionDisabledError

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_TRADER / "scripts" / "crypto29_auto_scanner.py"


def _load_scanner():
    spec = importlib.util.spec_from_file_location("crypto29_auto_scanner", SCRIPT_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["crypto29_auto_scanner"] = mod
    spec.loader.exec_module(mod)
    return mod


def _make_mock_http(now_utc: datetime, *, stale: bool = False):
    """Binance Spot/UM, OKX ve KuCoin için 1 kapanmış + 1 kapanmamış mum döndüren sahte HTTP."""
    # Kapanmış son 4H ve 1D barları
    shift = timedelta(hours=12) if stale else timedelta(minutes=10)
    closed_4h_end = (now_utc - shift).replace(minute=0, second=0, microsecond=0)
    closed_4h_start = closed_4h_end - timedelta(hours=4)
    open_4h_start = closed_4h_end
    open_4h_end = open_4h_start + timedelta(hours=4)

    closed_1d_end = (now_utc - shift).replace(hour=0, minute=0, second=0, microsecond=0)
    closed_1d_start = closed_1d_end - timedelta(days=1)

    def _http_get(url: str, params: dict[str, Any] | None = None, timeout=None):
        p = params or {}
        if "binance.com" in url:
            iv = p.get("interval")
            if iv == "4h":
                rows = [
                    # kapanmış 4H
                    [int(closed_4h_start.timestamp() * 1000), "100", "105", "98", "103", "500", int(closed_4h_end.timestamp() * 1000) - 1],
                    # henüz kapanmamış (gelecekte biten) 4H -> atılmalı!
                    [int(open_4h_start.timestamp() * 1000), "103", "106", "101", "104", "100", int(open_4h_end.timestamp() * 1000) - 1],
                ]
            else:
                rows = [
                    [int(closed_1d_start.timestamp() * 1000), "95", "105", "94", "103", "2000", int(closed_1d_end.timestamp() * 1000) - 1],
                ]
            return 200, rows

        if "okx.com" in url:
            bar = p.get("bar")
            if bar == "4H":
                return 200, {
                    "code": "0",
                    "data": [
                        [str(int(closed_4h_start.timestamp() * 1000)), "10", "11", "9", "10.5", "300", "0", "0", "1"],
                        [str(int(open_4h_start.timestamp() * 1000)), "10.5", "11", "10", "10.8", "50", "0", "0", "0"],  # unconfirmed
                    ],
                }
            return 200, {
                "code": "0",
                "data": [[str(int(closed_1d_start.timestamp() * 1000)), "9.5", "11", "9", "10.5", "1000", "0", "0", "1"]],
            }

        if "kucoin.com" in url:
            ktype = p.get("type")
            if ktype == "4hour":
                return 200, {
                    "code": "200000",
                    "data": [
                        [str(int(closed_4h_start.timestamp())), "200", "205", "208", "198", "120", "24000"],
                        [str(int(open_4h_start.timestamp())), "205", "206", "207", "204", "20", "4000"],
                    ],
                }
            return 200, {
                "code": "200000",
                "data": [[str(int(closed_1d_start.timestamp())), "195", "205", "208", "190", "900", "180000"]],
            }

        return 404, {}

    return _http_get


def test_crypto29_blocks_live_mode_and_research_db(tmp_path: Path):
    mod = _load_scanner()
    now = datetime(2026, 12, 15, 16, 15, tzinfo=UTC)

    with pytest.raises(LiveExecutionDisabledError):
        mod.run_crypto29_cycle(
            bars_db_path=tmp_path / "paper_live_bars.sqlite",
            state_path=tmp_path / "state.json",
            now_override=now,
            mode="live",
            http_get=_make_mock_http(now),
        )

    with pytest.raises(ValueError, match="faz_d_bars.sqlite"):
        mod.run_crypto29_cycle(
            bars_db_path=tmp_path / "faz_d_bars.sqlite",
            state_path=tmp_path / "state.json",
            now_override=now,
            mode="paper",
            http_get=_make_mock_http(now),
        )


def test_crypto29_closed_candles_only_and_no_duplicates_on_rerun(tmp_path: Path):
    mod = _load_scanner()
    now = datetime(2026, 12, 15, 16, 15, tzinfo=UTC)
    db_path = tmp_path / "paper_live_bars.sqlite"
    state_path = tmp_path / "crypto29_scan_state.json"
    http = _make_mock_http(now, stale=False)

    # 1. çalıştırma: 29 coin taze -> sinyal üretimine izin verilir
    res1 = mod.run_crypto29_cycle(
        bars_db_path=db_path,
        state_path=state_path,
        now_override=now,
        http_get=http,
    )
    assert res1["total_crypto"] == 30
    assert res1["fresh_4h_count"] == 30
    assert res1["fresh_1d_count"] == 30
    assert res1["freshness_ok"] is True
    assert res1["already_processed_bar"] is False
    assert res1["should_emit_signals"] is True
    assert res1["errors"] == 0

    con = sqlite3.connect(str(db_path))
    try:
        # 29 coin x (1 kapanmış 4h + 1 kapanmış 1d) = 58 bar; kapanmamış mumlar yazılmadı!
        count1 = con.execute("SELECT COUNT(*) FROM market_bars").fetchone()[0]
        assert count1 == 60
    finally:
        con.close()

    # 2. çalıştırma (aynı kapanmış 4H barı): çift kayıt oluşmaz, tekrar sinyal tetiklenmez
    res2 = mod.run_crypto29_cycle(
        bars_db_path=db_path,
        state_path=state_path,
        now_override=now + timedelta(minutes=5),
        http_get=http,
    )
    assert res2["already_processed_bar"] is True
    assert res2["should_emit_signals"] is False

    con = sqlite3.connect(str(db_path))
    try:
        count2 = con.execute("SELECT COUNT(*) FROM market_bars").fetchone()[0]
        assert count2 == count1
    finally:
        con.close()


def test_crypto29_stale_data_blocks_signal_emission(tmp_path: Path):
    mod = _load_scanner()
    now = datetime(2026, 12, 15, 16, 15, tzinfo=UTC)
    res = mod.run_crypto29_cycle(
        bars_db_path=tmp_path / "paper_live_bars.sqlite",
        state_path=tmp_path / "state.json",
        now_override=now,
        http_get=_make_mock_http(now, stale=True),
    )
    assert res["total_crypto"] == 30
    assert res["fresh_4h_count"] == 0
    assert res["freshness_ok"] is False
    assert res["should_emit_signals"] is False
