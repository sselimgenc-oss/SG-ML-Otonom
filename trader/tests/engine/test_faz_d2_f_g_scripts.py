# trader/tests/engine/test_faz_d2_f_g_scripts.py
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import faz_d_ingest_yahoo  # noqa: E402
import faz_f_ml1_shadow  # noqa: E402
import faz_g_build_dashboard  # noqa: E402

from trader_engine.instruments import InstrumentType  # noqa: E402
from trader_engine.marketdata.adapter import MarketBar, SWING_HOLDOUT_START  # noqa: E402
from trader_engine.swing import FEATURE_IDS_R21  # noqa: E402


# ---------------------------------------------------------------------------
# 1. faz_d_ingest_yahoo.py
# ---------------------------------------------------------------------------


def test_yahoo_resolve_mapping() -> None:
    us_meta = SimpleNamespace(
        instrument_type=InstrumentType.US_EQUITY,
        symbol="BRK.B",
        instrument_id="NYSE:BRK.B:EQUITY",
        currency="USD",
    )
    assert faz_d_ingest_yahoo.resolve_yahoo_mapping(us_meta) == ("BRK-B", 1.0, "USD")

    bist_meta = SimpleNamespace(
        instrument_type=InstrumentType.BIST_EQUITY,
        symbol="THYAO",
        instrument_id="BIST:THYAO:EQUITY",
        currency="TRY",
    )
    assert faz_d_ingest_yahoo.resolve_yahoo_mapping(bist_meta) == ("THYAO.IS", 1.0, "TRY")

    wheat_meta = SimpleNamespace(
        instrument_type=InstrumentType.COMMODITY_SPOT,
        symbol="WHEAT",
        instrument_id="GLOBAL:WHEAT:SPOT",
        currency="USD",
    )
    assert faz_d_ingest_yahoo.resolve_yahoo_mapping(wheat_meta) == ("ZW=F", 0.01, "USD")

    coffee_meta = SimpleNamespace(
        instrument_type=InstrumentType.COMMODITY_SPOT,
        symbol="COFFEE",
        instrument_id="GLOBAL:COFFEE:SPOT",
        currency="USD",
    )
    assert faz_d_ingest_yahoo.resolve_yahoo_mapping(coffee_meta) == ("KC=F", 0.01, "USD")


def test_yahoo_parse_result_holdout_invalid_and_scale() -> None:
    ts_valid = int(datetime(2026, 4, 30, 10, 0, tzinfo=timezone.utc).timestamp())
    ts_none = int(datetime(2026, 4, 30, 11, 0, tzinfo=timezone.utc).timestamp())
    ts_nan = int(datetime(2026, 4, 30, 12, 0, tzinfo=timezone.utc).timestamp())
    ts_boundary = int(datetime(2026, 4, 30, 23, 0, tzinfo=timezone.utc).timestamp())
    ts_after = int(datetime(2026, 5, 1, 0, 0, tzinfo=timezone.utc).timestamp())

    fake_result = {
        "timestamp": [ts_valid, ts_none, ts_nan, ts_boundary, ts_after],
        "indicators": {
            "quote": [
                {
                    "open": [550.0, None, 560.0, 570.0, 580.0],
                    "high": [560.0, 565.0, float("nan"), 575.0, 585.0],
                    "low": [540.0, 545.0, 550.0, 565.0, 575.0],
                    "close": [555.0, 558.0, 562.0, 572.0, 582.0],
                    "volume": [None, 100.0, 200.0, 300.0, 400.0],
                }
            ]
        },
    }

    bars, dropped_invalid, dropped_holdout = faz_d_ingest_yahoo.parse_yahoo_result_to_bars(
        fake_result,
        instrument_id="GLOBAL:WHEAT:SPOT",
        timeframe="1h",
        bar_duration=timedelta(hours=1),
        price_scale=0.01,
        currency="USD",
    )

    assert len(bars) == 1
    assert dropped_invalid == 2
    assert dropped_holdout == 2

    bar = bars[0]
    assert bar.close_ts < SWING_HOLDOUT_START
    assert bar.available_ts == bar.close_ts
    assert math.isclose(bar.open, 5.50, rel_tol=1e-9)
    assert math.isclose(bar.high, 5.60, rel_tol=1e-9)
    assert math.isclose(bar.low, 5.40, rel_tol=1e-9)
    assert math.isclose(bar.close, 5.55, rel_tol=1e-9)
    assert bar.volume == 0.0


def test_yahoo_derive_4h_bars_and_holdout_lock() -> None:
    def _mk_1h(open_dt: datetime, o: float, h: float, l: float, c: float, v: float) -> MarketBar:
        close_dt = open_dt + timedelta(hours=1)
        return MarketBar(
            instrument_id="NASDAQ:AAPL:EQUITY",
            provider="yahoo_finance",
            timeframe="1h",
            open_ts=open_dt,
            close_ts=close_dt,
            available_ts=close_dt,
            open=o,
            high=h,
            low=l,
            close=c,
            volume=v,
            currency="USD",
            adjustment_type="total_return",
            is_complete=True,
            quality_flags=(),
        )

    b1 = _mk_1h(datetime(2026, 4, 30, 4, 0, tzinfo=timezone.utc), 100.0, 105.0, 99.0, 102.0, 10.0)
    b2 = _mk_1h(datetime(2026, 4, 30, 6, 0, tzinfo=timezone.utc), 102.0, 108.0, 101.0, 107.0, 25.0)
    b_holdout_bucket = _mk_1h(
        datetime(2026, 4, 30, 21, 0, tzinfo=timezone.utc), 107.0, 109.0, 106.0, 108.0, 15.0
    )

    derived, dropped_holdout = faz_d_ingest_yahoo.derive_4h_bars([b2, b_holdout_bucket, b1])

    assert dropped_holdout == 1
    assert len(derived) == 1
    bar_4h = derived[0]
    assert bar_4h.timeframe == "4h"
    assert bar_4h.open_ts == datetime(2026, 4, 30, 4, 0, tzinfo=timezone.utc)
    assert bar_4h.close_ts == datetime(2026, 4, 30, 8, 0, tzinfo=timezone.utc)
    assert bar_4h.close_ts < SWING_HOLDOUT_START
    assert bar_4h.open == 100.0
    assert bar_4h.high == 108.0
    assert bar_4h.low == 99.0
    assert bar_4h.close == 107.0
    assert bar_4h.volume == 35.0


# ---------------------------------------------------------------------------
# 2. faz_f_ml1_shadow.py
# ---------------------------------------------------------------------------


def _mk_sample(
    idx: int,
    decision_ts: datetime,
    net_r: float,
    features: dict[str, float | None],
) -> faz_f_ml1_shadow.LabeledSample:
    return faz_f_ml1_shadow.LabeledSample(
        signal_id=f"S05A|TEST|1d|{idx}",
        instrument_id="TEST:SYM:EQUITY",
        strategy_id="S05A",
        timeframe="1d",
        direction="long",
        decision_ts=decision_ts,
        exit_ts=decision_ts + timedelta(days=1),
        net_r=net_r,
        y=1 if net_r > 0.0 else 0,
        features=features,
    )


def test_ml1_preprocess_fold_train_median_drop_and_missing_mask() -> None:
    t0 = datetime(2025, 1, 1, tzinfo=timezone.utc)
    train_samples = [
        _mk_sample(0, t0 + timedelta(days=0), 1.0, {"F01": 10.0, "F02": 1.0, "F03": None}),
        _mk_sample(1, t0 + timedelta(days=1), -1.0, {"F01": 20.0, "F02": None, "F03": None}),
        _mk_sample(2, t0 + timedelta(days=2), 1.0, {"F01": 30.0, "F02": 3.0, "F03": None}),
        _mk_sample(3, t0 + timedelta(days=3), -1.0, {"F01": 40.0, "F02": 5.0, "F03": 99.0}),
    ]
    test_samples = [
        _mk_sample(4, t0 + timedelta(days=10), 1.0, {"F01": 900.0, "F02": 100.0, "F03": 1.0}),
        _mk_sample(5, t0 + timedelta(days=11), -1.0, {"F01": None, "F02": None, "F03": 2.0}),
    ]

    X_tr, X_te, col_names, dropped_cols = faz_f_ml1_shadow.preprocess_fold(
        train_samples,
        test_samples,
        ["F01", "F02", "F03"],
        max_missing_ratio=0.50,
    )

    assert "F03" in dropped_cols
    assert "F03" not in col_names
    assert "F01" in col_names
    assert "F02" in col_names
    assert "F02__is_missing" in col_names
    assert "F01__is_missing" not in col_names

    f01_col = col_names.index("F01")
    assert math.isclose(float(X_te[1, f01_col]), 0.0, abs_tol=1e-9)

    f02_miss_col = col_names.index("F02__is_missing")
    assert list(X_tr[:, f02_miss_col]) == [0.0, 1.0, 0.0, 0.0]
    assert list(X_te[:, f02_miss_col]) == [0.0, 1.0]


def test_ml1_logistic_regression_and_roc_auc() -> None:
    rng = np.random.default_rng(42)
    n_per_class = 30
    X_neg = rng.normal(loc=-2.0, scale=0.6, size=(n_per_class, 2))
    X_pos = rng.normal(loc=2.0, scale=0.6, size=(n_per_class, 2))
    X = np.vstack([X_neg, X_pos])
    y = np.concatenate([np.zeros(n_per_class), np.ones(n_per_class)])

    w = faz_f_ml1_shadow.fit_l2_logistic_regression(X, y, l2_reg=1.0)
    probs = faz_f_ml1_shadow.predict_proba(X, w)
    auc = faz_f_ml1_shadow.compute_roc_auc(y.astype(np.int64), probs)

    assert probs.shape == (2 * n_per_class,)
    assert np.all((probs > 0.0) & (probs < 1.0))
    assert auc is not None and auc > 0.85


def test_ml1_run_walk_forward_purge_gap_and_pooled_metrics() -> None:
    base_ts = datetime(2025, 1, 1, tzinfo=timezone.utc)
    fids = list(FEATURE_IDS_R21)
    samples: list[faz_f_ml1_shadow.LabeledSample] = []

    for i in range(40):
        is_win = (i % 2) == 0
        net_r = 1.5 if is_win else -1.0
        feat_dict: dict[str, float | None] = {fid: 0.0 for fid in fids}
        feat_dict[fids[0]] = 2.0 if is_win else -2.0
        feat_dict[fids[1]] = 1.0 + 0.05 * i if is_win else -1.0 - 0.05 * i
        samples.append(_mk_sample(i, base_ts + timedelta(days=2 * i), net_r, feat_dict))

    fold_reports, pooled_metrics = faz_f_ml1_shadow.run_walk_forward(
        samples,
        n_folds=4,
        init_train_frac=0.40,
        purge_days=5,
        l2_reg=1.0,
    )

    assert len(fold_reports) == 4
    active_folds = [f for f in fold_reports if not f.get("skipped")]
    assert len(active_folds) == 4

    for fr in active_folds:
        train_end = datetime.fromisoformat(fr["train_end_utc"].replace("Z", "+00:00"))
        test_start = datetime.fromisoformat(fr["test_start_utc"].replace("Z", "+00:00"))
        assert train_end < test_start
        assert (test_start - train_end) >= timedelta(days=5)

    for key in ("baseline_all", "top_30_pct", "top_50_pct", "p_win_ge_050"):
        assert key in pooled_metrics
    assert pooled_metrics["baseline_all"]["n"] == 24


# ---------------------------------------------------------------------------
# 3. faz_g_build_dashboard.py
# ---------------------------------------------------------------------------


def test_dashboard_universe_summary_and_safe_json(tmp_path: Path) -> None:
    uni_path = tmp_path / "universe.json"
    uni_payload = {
        "instruments": [
            {"instrument_type": "bist_equity", "asset_class": "equity"},
            {"instrument_type": "bist_equity", "asset_class": "equity"},
            {"instrument_type": "us_equity", "asset_class": "equity"},
            {"instrument_type": "crypto_spot", "asset_class": "crypto"},
            {"instrument_type": "commodity_spot", "asset_class": "commodity"},
        ]
    }
    uni_path.write_text(json.dumps(uni_payload), encoding="utf-8")

    summary = faz_g_build_dashboard.load_universe_summary(uni_path)
    assert summary["total"] == 5
    assert summary["bist_equity"] == 2
    assert summary["us_equity"] == 1
    assert summary["crypto"] == 1
    assert summary["commodity"] == 1

    safe_str = faz_g_build_dashboard._safe_json_for_script({"a": float("nan"), "s": "</script>"})
    assert "NaN" not in safe_str
    assert "</script>" not in safe_str
    assert "<\\/script>" in safe_str
    decoded = json.loads(safe_str.replace("<\\/", "</"))
    assert decoded["a"] is None
    assert decoded["s"] == "</script>"


def test_dashboard_main_generates_offline_readonly_html(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report_path = tmp_path / "FAZ_E1_CRYPTO_PILOT_REPORT.json"
    uni_path = tmp_path / "universe.production.json"
    out_path = tmp_path / "dashboard.html"

    report_payload = {
        "phase": "FAZ_E1_CRYPTO_PILOT",
        "generated_at_utc": "2026-04-30T12:00:00Z",
        "holdout_lock_cutoff_utc": "2026-05-01T00:00:00Z",
        "elapsed_seconds": 12.34,
        "coins_processed": 29,
        "total_bars_scanned": 123456,
        "cost_profile": {
            "fee_bps_per_side": 10.0,
            "entry_slip_bps": 2.0,
            "exit_slip_bps": 2.0,
            "stop_slip_bps": 5.0,
        },
        "signal_counts_by_pair": {"S01A|1h": 40, "S05A|1d": 25},
        "direction_counts": {"long": 35, "short": 30},
        "delay_acceptance_stats": {
            "5": {"ACCEPTED": 50, "LATE_ENTRY_REJECTED": 10, "INVALIDATED_STOP_BROKEN": 5},
            "15": {"ACCEPTED": 42, "LATE_ENTRY_REJECTED": 15, "INVALIDATED_STOP_BROKEN": 8},
        },
        "summaries_by_delay_minutes": {
            "5": {
                "S01A|EX-A": {
                    "n_closed": 30,
                    "win_rate": 0.55,
                    "gross_r_sum": 14.0,
                    "cost_drag_r": 2.5,
                    "net_r_sum": 11.5,
                    "expectancy_net_r": 0.383,
                    "profit_factor_net": 1.85,
                    "max_drawdown_r": 3.2,
                }
            },
            "15": {
                "S01A|EX-A": {
                    "n_closed": 25,
                    "win_rate": 0.52,
                    "gross_r_sum": 10.0,
                    "cost_drag_r": 2.0,
                    "net_r_sum": 8.0,
                    "expectancy_net_r": 0.32,
                    "profit_factor_net": 1.6,
                    "max_drawdown_r": 3.8,
                }
            },
        },
    }
    report_path.write_text(json.dumps(report_payload), encoding="utf-8")
    uni_path.write_text(json.dumps({"instruments": []}), encoding="utf-8")

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "faz_g_build_dashboard.py",
            "--report",
            str(report_path),
            "--universe",
            str(uni_path),
            "--out",
            str(out_path),
        ],
    )
    faz_g_build_dashboard.main()

    assert out_path.exists()
    html_text = out_path.read_text(encoding="utf-8")
    assert "READ-ONLY / LIVE EXECUTION DISABLED" in html_text
    assert "https://" not in html_text
    assert "http://" not in html_text
    assert "S01A|EX-A" in html_text
