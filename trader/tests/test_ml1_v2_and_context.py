"""Faz 2/3 — Piyasa Bağlamı (F10/F13/F14/F23), ML1 v2 R-Ağırlıklı Eğitim ve Gölge Tanı Testleri."""
from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import faz_h_paper_runner as FHR
import train_ml1_v2 as TRAIN_CLI
from trader_engine.swing.features import compute_r21_features
from trader_engine.swing.market_context import compute_market_feature_context
from trader_engine.swing.ml1_v2 import compute_shadow_diagnostics, train_ml1_v2_model

UTC = timezone.utc


@dataclass
class _Bar:
    close_ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


def _make_bars(start_px: float, drift: float, n: int = 80, base_ts: datetime | None = None) -> list[_Bar]:
    t0 = base_ts or datetime(2026, 1, 1, tzinfo=UTC)
    out: list[_Bar] = []
    px = start_px
    for i in range(n):
        px = max(1.0, px * (1.0 + drift + (0.004 if i % 2 == 0 else -0.002)))
        out.append(
            _Bar(
                close_ts=t0 + timedelta(days=i),
                open=px * 0.995,
                high=px * 1.01,
                low=px * 0.99,
                close=px,
                volume=10_000.0 + i * 50.0,
            )
        )
    return out


def test_market_context_populates_f10_f13_f14_f23_causally() -> None:
    btc = _make_bars(50000.0, drift=0.006, n=80)
    eth = _make_bars(3000.0, drift=0.012, n=80)
    sol = _make_bars(150.0, drift=-0.004, n=80)
    bars_map = {
        "CRYPTO:BTCUSDT:PERP": btc,
        "CRYPTO:ETHUSDT:PERP": eth,
        "CRYPTO:SOLUSDT:PERP": sol,
    }
    dts = eth[-1].close_ts
    ctx = compute_market_feature_context(
        instrument_id="CRYPTO:ETHUSDT:PERP",
        direction="long",
        decision_ts=dts,
        market="crypto",
        market_bars_by_inst=bars_map,
    )
    assert ctx.peer_count == 3
    assert ctx.benchmark_source == "CRYPTO:BTCUSDT:PERP"
    assert ctx.universe_rs_percentile == pytest.approx(100.0)
    assert ctx.sector_rs_value is not None and ctx.sector_rs_value > 0.0
    assert ctx.benchmark_closes is not None and len(ctx.benchmark_closes) == 80
    assert ctx.index_trend_alignment == pytest.approx(1.0)

    fv = compute_r21_features(
        signal_id="sig_1",
        instrument_id="CRYPTO:ETHUSDT:PERP",
        timeframe="4h",
        direction="long",
        decision_ts=dts,
        opens=[b.open for b in eth],
        highs=[b.high for b in eth],
        lows=[b.low for b in eth],
        closes=[b.close for b in eth],
        volumes=[b.volume for b in eth],
        initial_stop=eth[-1].close * 0.95,
        estimated_cost_bps=24.0,
        benchmark_closes=ctx.benchmark_closes,
        sector_rs_value=ctx.sector_rs_value,
        universe_rs_percentile=ctx.universe_rs_percentile,
        index_trend_alignment=ctx.index_trend_alignment,
    )
    for fid in ("F10", "F13", "F14", "F23"):
        assert fv.values[fid] is not None, f"{fid} bos kalmamali"
        assert fid not in fv.missing_reasons


def test_market_context_returns_none_with_insufficient_peers() -> None:
    only_one = {"US:AAPL:EQ": _make_bars(180.0, 0.003, n=80)}
    ctx = compute_market_feature_context(
        instrument_id="US:AAPL:EQ",
        direction="long",
        decision_ts=only_one["US:AAPL:EQ"][-1].close_ts,
        market="us",
        market_bars_by_inst=only_one,
    )
    assert ctx.universe_rs_percentile is None
    assert ctx.sector_rs_value is None
    assert ctx.benchmark_closes is None
    assert ctx.index_trend_alignment is None


def test_ml1_v2_trainer_learns_r_signal_and_is_scorer_compatible() -> None:
    rows = []
    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(140):
        good = (i % 2 == 0)
        f10 = 82.0 + (i % 7) if good else 18.0 + (i % 7)
        f23 = 1.0 if good else -1.0
        f01 = 1.8 if good else 0.3
        net_r = 1.6 if good else (-2.0 if i % 6 == 1 else -0.8)
        rows.append(
            {
                "short_strategy_id": "C16",
                "decision_ts": (t0 + timedelta(hours=4 * i)).isoformat(),
                "net_r": net_r,
                "features": {"F01": f01, "F10": f10, "F13": 4.0 if good else -4.0, "F23": f23},
            }
        )

    model = train_ml1_v2_model(rows, min_train_rows=60, min_oos_rows=20)
    assert model["trained"] is True
    assert model["observation_only"] is True
    meta = model["v2_meta"]
    assert meta["publishable"] is True
    assert meta["oos_auc"] >= 0.90
    assert meta["oos_high_mean_r"] > meta["oos_low_mean_r"]

    # faz_h_paper_runner.score_features_from_model ile tam uyumluluk
    p_good = FHR.score_features_from_model({"F01": 1.8, "F10": 85.0, "F13": 4.0, "F23": 1.0}, model)
    p_bad = FHR.score_features_from_model({"F01": 0.3, "F10": 15.0, "F13": -4.0, "F23": -1.0}, model)
    assert p_good is not None and p_bad is not None
    assert 0.5 < p_good <= 1.0
    assert 0.0 <= p_bad < 0.5


def test_ml1_v2_insufficient_rows_fails_safely() -> None:
    model = train_ml1_v2_model([], min_train_rows=60, min_oos_rows=20)
    assert model["trained"] is False
    assert model["observation_only"] is True
    assert model["v2_meta"]["publishable"] is False


def test_shadow_diagnostics_ml1_bist_usd_trim_and_f23() -> None:
    rows = []
    for i in range(12):
        hi = i < 6
        rows.append(
            {
                "short_strategy_id": "C16",
                "market": "bist" if i < 4 else "crypto",
                "status": "closed",
                "net_r": 2.0 if hi else (-1.8 if i == 6 else -0.5),
                "net_r_usd": 0.4 if i < 4 else None,
                "net_r_try": 1.0 if i < 4 else None,
                "pnl_usd": 40.0 if i < 4 else None,
                "ml1_skor": 0.72 if hi else 0.31,
                "features_json": json.dumps({"F23": 1.0 if hi else -1.0}),
            }
        )
    diag = compute_shadow_diagnostics(rows)
    assert diag["ml1"]["scored_closed"] == 12
    assert diag["ml1"]["high_mean_r"] == pytest.approx(2.0)
    assert diag["ml1"]["low_mean_r"] < 0.0
    assert diag["ml1"]["tail_loss_rate"] == pytest.approx(1.0 / 12.0, abs=1e-4)
    assert diag["bist_usd"]["usd_n"] == 4
    assert diag["bist_usd"]["total_net_r_usd"] == pytest.approx(1.6)
    assert diag["bist_usd"]["total_pnl_usd"] == pytest.approx(160.0)
    # 12 işlemde %1 trim = en iyi 1 işlem (2.0 R) çıkarılır
    expected_trim = sum(sorted(r["net_r"] for r in rows)[:-1])
    assert diag["tail_and_regime"]["trim_1pct_total_r"] == pytest.approx(expected_trim)
    assert diag["tail_and_regime"]["aligned_mean_r"] == pytest.approx(2.0)
    assert diag["tail_and_regime"]["counter_mean_r"] < 0.0


def test_train_ml1_v2_cli_end_to_end(tmp_path: Path) -> None:
    db = tmp_path / "shadow_trades.sqlite"
    con = sqlite3.connect(str(db))
    con.execute(
        """
        CREATE TABLE shadow_trades (
            short_strategy_id TEXT,
            decision_ts TEXT,
            status TEXT,
            net_r REAL,
            features_json TEXT
        )
        """
    )
    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(100):
        good = (i % 2 == 0)
        con.execute(
            "INSERT INTO shadow_trades VALUES (?, ?, 'closed', ?, ?)",
            (
                "C14",
                (t0 + timedelta(hours=4 * i)).isoformat(),
                1.5 if good else -1.0,
                json.dumps({"F01": 2.0 if good else 0.2, "F10": 85.0 if good else 15.0, "F23": 1.0 if good else -1.0}),
            ),
        )
    con.commit()
    con.close()

    rc = TRAIN_CLI.main(["--data-dir", str(tmp_path)])
    assert rc == 0
    out_model = tmp_path / "ml1_ogren" / "model_32.json"
    assert out_model.is_file()
    doc = json.loads(out_model.read_text(encoding="utf-8"))
    assert doc["trained"] is True
    assert doc["observation_only"] is True
    assert doc["v2_meta"]["publishable"] is True
