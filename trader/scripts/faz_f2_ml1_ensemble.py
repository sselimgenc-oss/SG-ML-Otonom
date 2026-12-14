#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from faz_f_ml1_shadow import (  # noqa: E402
    FEATURE_IDS_R21,
    LabeledSample,
    _fmt_ts,
    _iter_instruments,
    _sanitize_json,
    build_labeled_dataset,
    evaluate_shadow_slices,
    fit_l2_logistic_regression,
    predict_proba,
    preprocess_fold,
)
from trader_engine.instruments import load_universe_config  # noqa: E402
from trader_engine.marketdata.adapter import (  # noqa: E402
    SWING_HOLDOUT_START,
    SQLiteBarMarketDataAdapter,
)

DEFAULT_UNIVERSE_PATH = Path("trader/config/universe.production.json")
DEFAULT_DB_PATH = Path("trader/var/faz_d_bars.sqlite")
DEFAULT_REPORT_JSON = Path("trader/docs/devir/FAZ_F2_ML1_ENSEMBLE_REPORT.json")
DEFAULT_REPORT_MD = Path("trader/docs/devir/FAZ_F2_ML1_ENSEMBLE_SUMMARY.md")

MARKET_GROUPS: tuple[str, ...] = ("crypto", "us", "bist", "commodity")
MODEL_KEYS: tuple[str, ...] = ("logistic", "ridge", "boosted_stumps", "ensemble")


def classify_market(instrument_id: str) -> str:
    prefix = str(instrument_id or "").split(":", 1)[0].strip().upper()
    if prefix in {"BINANCE", "OKX", "KUCOIN"}:
        return "crypto"
    if prefix in {"NASDAQ", "NYSE", "AMEX", "ARCA"}:
        return "us"
    if prefix == "BIST":
        return "bist"
    if prefix == "GLOBAL":
        return "commodity"
    return "other"


def market_one_hot(samples: list[LabeledSample]) -> np.ndarray:
    mat = np.zeros((len(samples), len(MARKET_GROUPS)), dtype=np.float64)
    idx_map = {m: i for i, m in enumerate(MARKET_GROUPS)}
    for r, s in enumerate(samples):
        col = idx_map.get(classify_market(s.instrument_id))
        if col is not None:
            mat[r, col] = 1.0
    return mat


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -35.0, 35.0)))


def fit_ridge_regression(
    X: np.ndarray,
    y_net_r: np.ndarray,
    l2_reg: float = 10.0,
) -> np.ndarray:
    n, d = X.shape
    X_aug = np.hstack([np.ones((n, 1), dtype=np.float64), X])
    reg = np.full(d + 1, float(l2_reg), dtype=np.float64)
    reg[0] = 0.0
    A = (X_aug.T @ X_aug) + np.diag(reg)
    b = X_aug.T @ y_net_r.astype(np.float64)
    try:
        return np.linalg.solve(A, b)
    except np.linalg.LinAlgError:
        return np.linalg.lstsq(A + 1e-6 * np.eye(d + 1), b, rcond=None)[0]


def predict_ridge(X: np.ndarray, w: np.ndarray) -> np.ndarray:
    X_aug = np.hstack([np.ones((X.shape[0], 1), dtype=np.float64), X])
    return X_aug @ w


def fit_boosted_stumps(
    X: np.ndarray,
    y_bin: np.ndarray,
    n_estimators: int = 25,
    lr: float = 0.1,
) -> dict[str, Any]:
    n, d = X.shape
    y = y_bin.astype(np.float64)
    p0 = float(np.clip(np.mean(y), 1e-4, 1.0 - 1e-4))
    base_score = math.log(p0 / (1.0 - p0))
    f = np.full(n, base_score, dtype=np.float64)
    stumps: list[tuple[int, float, float, float]] = []

    if d == 0 or np.all(y == y[0]):
        return {"base_score": base_score, "lr": float(lr), "stumps": stumps}

    reg_lambda = 1.0
    quantiles = np.linspace(0.1, 0.9, 9)
    thresholds_per_col: list[np.ndarray] = []
    for j in range(d):
        col = X[:, j]
        uniq = np.unique(col)
        if len(uniq) <= 1:
            thresholds_per_col.append(np.empty(0, dtype=np.float64))
        elif len(uniq) <= 12:
            thresholds_per_col.append(0.5 * (uniq[:-1] + uniq[1:]))
        else:
            thresholds_per_col.append(np.unique(np.quantile(col, quantiles)))

    for _ in range(n_estimators):
        p = _sigmoid(f)
        g = y - p
        h = np.clip(p * (1.0 - p), 1e-6, 0.25)
        g_tot = float(np.sum(g))
        h_tot = float(np.sum(h))
        parent_score = (g_tot * g_tot) / (h_tot + reg_lambda)

        best_gain = 0.0
        best_stump: tuple[int, float, float, float] | None = None

        for j in range(d):
            thrs = thresholds_per_col[j]
            if thrs.size == 0:
                continue
            col = X[:, j]
            for thr in thrs:
                left = col <= thr
                n_left = int(np.sum(left))
                if n_left == 0 or n_left == n:
                    continue
                g_l = float(np.sum(g[left]))
                h_l = float(np.sum(h[left]))
                g_r = g_tot - g_l
                h_r = h_tot - h_l
                gain = (g_l * g_l) / (h_l + reg_lambda) + (g_r * g_r) / (h_r + reg_lambda) - parent_score
                if gain > best_gain:
                    best_gain = gain
                    left_val = g_l / (h_l + reg_lambda)
                    right_val = g_r / (h_r + reg_lambda)
                    best_stump = (j, float(thr), float(left_val), float(right_val))

        if best_stump is None:
            break
        j, thr, lv, rv = best_stump
        stumps.append(best_stump)
        f += lr * np.where(X[:, j] <= thr, lv, rv)

    return {"base_score": base_score, "lr": float(lr), "stumps": stumps}


def predict_stumps_proba(X: np.ndarray, model: dict[str, Any]) -> np.ndarray:
    f = np.full(X.shape[0], float(model["base_score"]), dtype=np.float64)
    lr = float(model["lr"])
    for j, thr, lv, rv in model["stumps"]:
        f += lr * np.where(X[:, j] <= thr, lv, rv)
    return _sigmoid(f)


def _rank_normalize(scores: np.ndarray) -> np.ndarray:
    n = len(scores)
    if n <= 1:
        return np.full(n, 0.5, dtype=np.float64)
    order = np.argsort(scores, kind="mergesort")
    ranks = np.empty(n, dtype=np.float64)
    sorted_s = scores[order]
    i = 0
    while i < n:
        j = i
        while j + 1 < n and sorted_s[j + 1] == sorted_s[i]:
            j += 1
        ranks[order[i : j + 1]] = 0.5 * (i + j)
        i = j + 1
    return ranks / float(n - 1)


def run_ensemble_walk_forward(
    samples: list[LabeledSample],
    *,
    n_folds: int = 4,
    init_train_frac: float = 0.40,
    purge_days: int = 5,
    l2_logistic: float = 1.0,
    l2_ridge: float = 10.0,
    n_stumps: int = 25,
    stump_lr: float = 0.1,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    n = len(samples)
    empty_pooled = {k: evaluate_shadow_slices([]) for k in MODEL_KEYS}
    if n < max(20, n_folds * 4):
        return [], empty_pooled

    feature_ids = list(FEATURE_IDS_R21)
    init_end = max(10, int(round(n * init_train_frac)))
    rem = n - init_end
    if rem < n_folds:
        return [], empty_pooled

    fold_reports: list[dict[str, Any]] = []
    pooled: dict[str, list[tuple[LabeledSample, float]]] = {k: [] for k in MODEL_KEYS}

    for fold_idx in range(n_folds):
        t_start = init_end + (fold_idx * rem) // n_folds
        t_end = init_end + ((fold_idx + 1) * rem) // n_folds
        test_samples = samples[t_start:t_end]
        if not test_samples:
            continue

        test_min_ts = test_samples[0].decision_ts
        purge_cutoff = test_min_ts - timedelta(days=purge_days)
        train_samples = [
            s
            for s in samples[:t_start]
            if s.decision_ts < purge_cutoff and (s.exit_ts is None or s.exit_ts < test_min_ts)
        ]
        purged_count = t_start - len(train_samples)

        if len(train_samples) < 5:
            fold_reports.append(
                {
                    "fold": fold_idx + 1,
                    "skipped": True,
                    "reason": "insufficient_train_samples_after_purge",
                    "n_train": len(train_samples),
                    "n_purged": purged_count,
                    "n_test": len(test_samples),
                }
            )
            continue

        X_tr_base, X_te_base, col_names, dropped_cols = preprocess_fold(
            train_samples, test_samples, feature_ids, max_missing_ratio=0.50
        )
        X_tr = np.hstack([X_tr_base, market_one_hot(train_samples)])
        X_te = np.hstack([X_te_base, market_one_hot(test_samples)])

        y_tr_bin = np.array([s.y for s in train_samples], dtype=np.float64)
        y_tr_r = np.array([s.net_r for s in train_samples], dtype=np.float64)

        w_log = fit_l2_logistic_regression(X_tr, y_tr_bin, l2_reg=l2_logistic)
        p_log = predict_proba(X_te, w_log)

        w_ridge = fit_ridge_regression(X_tr, y_tr_r, l2_reg=l2_ridge)
        p_ridge = predict_ridge(X_te, w_ridge)

        stump_model = fit_boosted_stumps(X_tr, y_tr_bin, n_estimators=n_stumps, lr=stump_lr)
        p_stump = predict_stumps_proba(X_te, stump_model)

        p_ens = (_rank_normalize(p_log) + _rank_normalize(p_ridge) + _rank_normalize(p_stump)) / 3.0

        fold_scores = {
            "logistic": p_log,
            "ridge": p_ridge,
            "boosted_stumps": p_stump,
            "ensemble": p_ens,
        }
        fold_metrics: dict[str, Any] = {}
        for mkey, arr in fold_scores.items():
            scored = [(s, float(v)) for s, v in zip(test_samples, arr)]
            pooled[mkey].extend(scored)
            fold_metrics[mkey] = evaluate_shadow_slices(scored)

        fold_reports.append(
            {
                "fold": fold_idx + 1,
                "skipped": False,
                "train_start_utc": _fmt_ts(train_samples[0].decision_ts),
                "train_end_utc": _fmt_ts(train_samples[-1].decision_ts),
                "test_start_utc": _fmt_ts(test_samples[0].decision_ts),
                "test_end_utc": _fmt_ts(test_samples[-1].decision_ts),
                "n_train": len(train_samples),
                "n_purged": purged_count,
                "n_test": len(test_samples),
                "active_feature_count": len(col_names) + len(MARKET_GROUPS),
                "dropped_high_missing_features": dropped_cols,
                "models": fold_metrics,
            }
        )

    pooled_metrics = {k: evaluate_shadow_slices(pooled[k]) for k in MODEL_KEYS}
    return fold_reports, pooled_metrics


def _fmt_md(v: Any, digits: int = 3, suffix: str = "") -> str:
    if v is None:
        return "-"
    f = float(v)
    return "-" if not math.isfinite(f) else f"{f:.{digits}f}{suffix}"


def _fmt_pct(v: Any) -> str:
    if v is None:
        return "-"
    f = float(v)
    return "-" if not math.isfinite(f) else f"{f * 100.0:.1f}%"


def render_summary_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = [
        "# FAZ F2 — ML1 Ensemble Gölge Karşılaştırma Özeti",
        "",
        f"- **Üretim (UTC):** `{report['generated_at_utc']}`",
        f"- **Holdout Kilidi:** `< {report['holdout_lock_cutoff_utc']}`",
        f"- **Stratejiler / Örnek:** `{', '.join(report['strategies'])}` / `{report['total_samples']}` (Purge: `{report['purge_days']}` gün)",
        "",
        "## Birleşik Out-of-Sample (Pooled OOS) Model Karşılaştırması",
        "",
        "| Model | ROC-AUC | Baseline Avg R | Top %30 Avg R (WR / PF) | Top %50 Avg R (WR / PF) |",
        "| --- | ---: | ---: | --- | --- |",
    ]
    pooled = report.get("pooled_oos_metrics") or {}
    for mkey in MODEL_KEYS:
        m = pooled.get(mkey) or {}
        b = m.get("baseline_all") or {}
        t30 = m.get("top_30_pct") or {}
        t50 = m.get("top_50_pct") or {}
        lines.append(
            f"| `{mkey}` | {_fmt_md(m.get('roc_auc'), 4)} | {_fmt_md(b.get('avg_net_r'), 4, 'R')} | "
            f"{_fmt_md(t30.get('avg_net_r'), 4, 'R')} ({_fmt_pct(t30.get('win_rate'))} / {_fmt_md(t30.get('profit_factor'), 2)}) | "
            f"{_fmt_md(t50.get('avg_net_r'), 4, 'R')} ({_fmt_pct(t50.get('win_rate'))} / {_fmt_md(t50.get('profit_factor'), 2)}) |"
        )
    lines.append("")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Faz F2 ML1 Ensemble (Logistic + Ridge + Boosted Stumps).")
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--strategies", type=str, default="S05A,S03A")
    parser.add_argument("--n-folds", type=int, default=4)
    parser.add_argument("--purge-days", type=int, default=5)
    parser.add_argument("--cost-bps", type=float, default=24.0)
    parser.add_argument("--report-json", type=Path, default=DEFAULT_REPORT_JSON)
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    strategies = [s.strip().upper() for s in args.strategies.split(",") if s.strip()]
    if not strategies:
        raise SystemExit("FAIL-CLOSED: --strategies cannot be empty.")

    universe = load_universe_config(args.universe, allow_fixture=False)
    instruments = _iter_instruments(universe)
    db = SQLiteBarMarketDataAdapter(args.db, enforce_holdout_lock=True)
    try:
        samples = build_labeled_dataset(
            db,
            args.db,
            instruments,
            strategies=strategies,
            estimated_cost_bps=args.cost_bps,
        )
    finally:
        db.close()

    folds, pooled = run_ensemble_walk_forward(
        samples,
        n_folds=args.n_folds,
        purge_days=args.purge_days,
    )

    report = _sanitize_json(
        {
            "phase": "FAZ_F2_ML1_ENSEMBLE",
            "generated_at_utc": _fmt_ts(datetime.now(timezone.utc)),
            "holdout_lock_cutoff_utc": _fmt_ts(SWING_HOLDOUT_START),
            "strategies": strategies,
            "purge_days": args.purge_days,
            "market_one_hot_groups": list(MARKET_GROUPS),
            "total_samples": len(samples),
            "pooled_oos_metrics": pooled,
            "folds": folds,
        }
    )

    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    args.report_md.parent.mkdir(parents=True, exist_ok=True)
    args.report_md.write_text(render_summary_markdown(report), encoding="utf-8")
    print(f"FAZ F2 ENSEMBLE COMPLETE: samples={len(samples)} ens_auc={pooled['ensemble'].get('roc_auc')}")


if __name__ == "__main__":
    main()
