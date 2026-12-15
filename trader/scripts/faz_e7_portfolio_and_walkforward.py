#!/usr/bin/env python3
from __future__ import annotations

import argparse
import dataclasses
import gzip
import heapq
import json
import math
import random
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

try:
    import numpy as np  # type: ignore
except ImportError:  # pragma: no cover - fallback when numpy unavailable
    np = None  # type: ignore

DEFAULT_TRADES_1X = Path("/tmp/e7_trades_next_open_1x.jsonl.gz")
DEFAULT_TRADES_2X = Path("/tmp/e7_trades_next_open_2x.jsonl.gz")
DEFAULT_REPORT_JSON = Path("trader/docs/devir/FAZ_E7_PORTFOLIO_WF_REPORT.json")
DEFAULT_REPORT_MD = Path("trader/docs/devir/FAZ_E7_PORTFOLIO_WF_SUMMARY.md")

HOLDOUT_CUTOFF_ISO = "2026-05-01T00:00:00Z"
INITIAL_EQUITY = 100_000.0
EPS = 1e-12
WF_OOS_YEARS: tuple[int, ...] = (2019, 2020, 2021, 2022, 2023, 2024, 2025)
PORTFOLIO_CONFIGS: tuple[tuple[str, float, int, int], ...] = (
    ("risk_1.0pct_pos_10", 0.01, 10, 1),
    ("risk_0.5pct_pos_10", 0.005, 10, 1),
    ("risk_1.0pct_pos_5", 0.01, 5, 1),
    ("risk_0.5pct_pos_5", 0.005, 5, 1),
)
BASELINE_CONFIG_NAME = "risk_1.0pct_pos_10"


@dataclasses.dataclass(slots=True, frozen=True)
class TradeRecord:
    decision_ts: str
    entry_ts: str
    exit_ts: str
    instrument_id: str
    market: str
    strategy_id: str
    timeframe: str
    exit_policy: str
    net_r: float
    entry_epoch: float
    exit_epoch: float
    entry_ym: str
    exit_ym: str


def _parse_iso_utc(ts_str: str) -> tuple[str, datetime]:
    s = ts_str.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ"), dt


def _make_trade_record(raw: dict[str, Any]) -> TradeRecord | None:
    dec_iso, _ = _parse_iso_utc(str(raw["decision_ts"]))
    ent_iso, ent_dt = _parse_iso_utc(str(raw["entry_ts"]))
    ex_iso, ex_dt = _parse_iso_utc(str(raw["exit_ts"]))
    net_r = float(raw["net_r"])
    if not math.isfinite(net_r) or ex_iso < ent_iso:
        return None
    return TradeRecord(
        decision_ts=dec_iso,
        entry_ts=ent_iso,
        exit_ts=ex_iso,
        instrument_id=str(raw["instrument_id"]),
        market=str(raw["market"]),
        strategy_id=str(raw["strategy_id"]),
        timeframe=str(raw.get("timeframe", "")),
        exit_policy=str(raw["exit_policy"]),
        net_r=net_r,
        entry_epoch=ent_dt.timestamp(),
        exit_epoch=ex_dt.timestamp(),
        entry_ym=ent_iso[:7],
        exit_ym=ex_iso[:7],
    )


def load_trades_jsonl_gz(
    path: Path,
    *,
    holdout_cutoff: str = HOLDOUT_CUTOFF_ISO,
) -> tuple[list[TradeRecord], dict[str, int]]:
    trades: list[TradeRecord] = []
    stats = {
        "lines_read": 0,
        "loaded": 0,
        "filtered_holdout": 0,
        "filtered_invalid": 0,
    }
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            stats["lines_read"] += 1
            raw = json.loads(line)
            rec = _make_trade_record(raw)
            if rec is None:
                stats["filtered_invalid"] += 1
                continue
            if (
                rec.decision_ts >= holdout_cutoff
                or rec.entry_ts >= holdout_cutoff
                or rec.exit_ts >= holdout_cutoff
            ):
                stats["filtered_holdout"] += 1
                continue
            trades.append(rec)
            stats["loaded"] += 1
    return trades, stats


def _to_jsonable(obj: Any) -> Any:
    if obj is None or isinstance(obj, (str, bool, int)):
        return obj
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return _to_jsonable(dataclasses.asdict(obj))
    if isinstance(obj, dict):
        return {str(k): _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_to_jsonable(v) for v in obj]
    return str(obj)


def _iter_months(start_ym: str, end_ym: str) -> list[str]:
    sy, sm = int(start_ym[:4]), int(start_ym[5:7])
    ey, em = int(end_ym[:4]), int(end_ym[5:7])
    if (sy, sm) > (ey, em):
        return []
    out: list[str] = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def _percentile_linear(sorted_vals: Sequence[float], q: float) -> float | None:
    if not sorted_vals:
        return None
    n = len(sorted_vals)
    if n == 1:
        return float(sorted_vals[0])
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - lo
    return float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac)


def compute_raw_trade_metrics(trades: Sequence[TradeRecord]) -> dict[str, Any]:
    if not trades:
        return {
            "n_trades": 0,
            "win_rate": None,
            "net_r_sum": 0.0,
            "expectancy_net_r": None,
            "profit_factor": None,
            "max_drawdown_r": 0.0,
        }
    ordered = sorted(
        trades,
        key=lambda t: (t.exit_ts, t.decision_ts, t.instrument_id, t.strategy_id, t.exit_policy, t.timeframe),
    )
    n = len(ordered)
    wins = 0
    net_sum = 0.0
    pos_sum = 0.0
    neg_sum = 0.0
    eq = 0.0
    peak = 0.0
    max_dd = 0.0
    for t in ordered:
        r = t.net_r
        if r > 0.0:
            wins += 1
            pos_sum += r
        elif r < 0.0:
            neg_sum += -r
        net_sum += r
        eq += r
        if eq > peak:
            peak = eq
        dd = peak - eq
        if dd > max_dd:
            max_dd = dd

    pf = (pos_sum / neg_sum) if neg_sum > EPS else (999.0 if pos_sum > 0.0 else 0.0)
    return {
        "n_trades": n,
        "win_rate": round(wins / n, 4),
        "net_r_sum": round(net_sum, 4),
        "expectancy_net_r": round(net_sum / n, 4),
        "profit_factor": round(pf, 4),
        "max_drawdown_r": round(max_dd, 4),
    }


def simulate_calendar_portfolio(
    trades: Sequence[TradeRecord],
    *,
    initial_equity: float = INITIAL_EQUITY,
    risk_pct: float = 0.01,
    max_concurrent_positions: int = 10,
    max_per_instrument: int = 1,
    already_sorted: bool = False,
    period_start_ym: str | None = None,
    period_end_ym: str | None = None,
    include_monthly_series: bool = False,
) -> dict[str, Any]:
    if not trades:
        monthly_returns: dict[str, float] = {}
        if period_start_ym and period_end_ym:
            monthly_returns = {ym: 0.0 for ym in _iter_months(period_start_ym, period_end_ym)}
        res: dict[str, Any] = {
            "total_input_trades": 0,
            "accepted_trades": 0,
            "rejected_same_instrument": 0,
            "rejected_capacity": 0,
            "initial_equity": round(initial_equity, 2),
            "final_equity": round(initial_equity, 2),
            "total_return_pct": 0.0,
            "cagr_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "annualized_sharpe": 0.0,
            "calmar_ratio": None,
            "win_rate": None,
            "expectancy_net_r": None,
            "profit_factor": None,
            "n_months": len(monthly_returns),
            "start_ym": period_start_ym,
            "end_ym": period_end_ym,
        }
        if include_monthly_series:
            res["_monthly_returns"] = monthly_returns
        return res

    ordered = (
        trades
        if already_sorted
        else sorted(
            trades,
            key=lambda t: (t.entry_ts, t.decision_ts, t.instrument_id, t.strategy_id, t.exit_policy, t.timeframe),
        )
    )

    equity = float(initial_equity)
    peak_equity = float(initial_equity)
    max_drawdown_pct = 0.0

    # Min-heap items: (exit_ts, entry_ts, decision_ts, instrument_id, seq_idx, TradeRecord)
    open_positions: list[tuple[str, str, str, str, int, TradeRecord]] = []
    open_instrument_counts: dict[str, int] = {}

    accepted_trades = 0
    rejected_same_instrument = 0
    rejected_capacity = 0
    wins = 0
    net_r_sum = 0.0
    pos_r_sum = 0.0
    neg_r_sum = 0.0

    first_accepted_entry_epoch: float | None = None
    first_accepted_entry_ym: str | None = None
    last_closed_exit_epoch: float | None = None
    last_closed_exit_ym: str | None = None
    month_end_equity: dict[str, float] = {}

    def _close_trade(tr: TradeRecord) -> None:
        nonlocal equity, peak_equity, max_drawdown_pct, last_closed_exit_epoch, last_closed_exit_ym
        cnt = open_instrument_counts.get(tr.instrument_id, 0)
        if cnt <= 1:
            open_instrument_counts.pop(tr.instrument_id, None)
        else:
            open_instrument_counts[tr.instrument_id] = cnt - 1

        equity = max(0.0, equity * (1.0 + risk_pct * tr.net_r))
        if equity > peak_equity:
            peak_equity = equity
        if peak_equity > 0.0:
            dd_pct = ((peak_equity - equity) / peak_equity) * 100.0
            if dd_pct > max_drawdown_pct:
                max_drawdown_pct = dd_pct
        month_end_equity[tr.exit_ym] = equity
        last_closed_exit_epoch = tr.exit_epoch
        last_closed_exit_ym = tr.exit_ym

    for seq_idx, t in enumerate(ordered):
        while open_positions and open_positions[0][0] <= t.entry_ts:
            _, _, _, _, _, closed_tr = heapq.heappop(open_positions)
            _close_trade(closed_tr)

        if open_instrument_counts.get(t.instrument_id, 0) >= max_per_instrument:
            rejected_same_instrument += 1
            continue
        if len(open_positions) >= max_concurrent_positions:
            rejected_capacity += 1
            continue

        accepted_trades += 1
        if first_accepted_entry_epoch is None:
            first_accepted_entry_epoch = t.entry_epoch
            first_accepted_entry_ym = t.entry_ym

        r = t.net_r
        if r > 0.0:
            wins += 1
            pos_r_sum += r
        elif r < 0.0:
            neg_r_sum += -r
        net_r_sum += r

        open_instrument_counts[t.instrument_id] = open_instrument_counts.get(t.instrument_id, 0) + 1
        heapq.heappush(
            open_positions,
            (t.exit_ts, t.entry_ts, t.decision_ts, t.instrument_id, seq_idx, t),
        )

    while open_positions:
        _, _, _, _, _, closed_tr = heapq.heappop(open_positions)
        _close_trade(closed_tr)

    total_return_pct = ((equity / initial_equity) - 1.0) * 100.0 if initial_equity > 0.0 else 0.0

    cagr_pct: float | None
    if accepted_trades == 0:
        cagr_pct = 0.0
    elif equity <= 0.0:
        cagr_pct = -100.0
    elif first_accepted_entry_epoch is not None and last_closed_exit_epoch is not None:
        years = (last_closed_exit_epoch - first_accepted_entry_epoch) / (365.25 * 86400.0)
        if years >= (1.0 / 365.25):
            ratio = equity / initial_equity
            try:
                val = (math.pow(ratio, 1.0 / years) - 1.0) * 100.0
                cagr_pct = val if math.isfinite(val) else None
            except OverflowError:
                cagr_pct = None
        else:
            cagr_pct = None
    else:
        cagr_pct = None

    start_ym = first_accepted_entry_ym
    end_ym = last_closed_exit_ym
    if period_start_ym is not None:
        start_ym = period_start_ym if start_ym is None else min(start_ym, period_start_ym)
    if period_end_ym is not None:
        end_ym = period_end_ym if end_ym is None else max(end_ym, period_end_ym)

    monthly_returns = {}
    if start_ym and end_ym:
        prev_eq = float(initial_equity)
        for ym in _iter_months(start_ym, end_ym):
            cur_eq = month_end_equity.get(ym, prev_eq)
            ret = ((cur_eq / prev_eq) - 1.0) if prev_eq > 0.0 else 0.0
            monthly_returns[ym] = ret
            prev_eq = cur_eq

    m_vals = list(monthly_returns.values())
    if len(m_vals) >= 2:
        mean_m = sum(m_vals) / len(m_vals)
        var_m = sum((x - mean_m) ** 2 for x in m_vals) / (len(m_vals) - 1)
        std_m = math.sqrt(var_m)
        annualized_sharpe = (mean_m / std_m) * math.sqrt(12.0) if std_m > EPS else 0.0
    else:
        annualized_sharpe = 0.0

    calmar_ratio = (
        round(cagr_pct / max_drawdown_pct, 4)
        if (cagr_pct is not None and max_drawdown_pct > 1e-9)
        else None
    )
    win_rate = round(wins / accepted_trades, 4) if accepted_trades > 0 else None
    expectancy_net_r = round(net_r_sum / accepted_trades, 4) if accepted_trades > 0 else None
    if accepted_trades == 0:
        profit_factor = None
    elif neg_r_sum > EPS:
        profit_factor = round(pos_r_sum / neg_r_sum, 4)
    else:
        profit_factor = 999.0 if pos_r_sum > 0.0 else 0.0

    out: dict[str, Any] = {
        "total_input_trades": len(ordered),
        "accepted_trades": accepted_trades,
        "rejected_same_instrument": rejected_same_instrument,
        "rejected_capacity": rejected_capacity,
        "initial_equity": round(initial_equity, 2),
        "final_equity": round(equity, 2),
        "total_return_pct": round(total_return_pct, 4),
        "cagr_pct": round(cagr_pct, 4) if cagr_pct is not None else None,
        "max_drawdown_pct": round(max_drawdown_pct, 4),
        "annualized_sharpe": round(annualized_sharpe, 4),
        "calmar_ratio": calmar_ratio,
        "win_rate": win_rate,
        "expectancy_net_r": expectancy_net_r,
        "profit_factor": profit_factor,
        "n_months": len(m_vals),
        "start_ym": start_ym,
        "end_ym": end_ym,
    }
    if include_monthly_series:
        out["_monthly_returns"] = monthly_returns
    return out


def run_portfolio_grid(
    trades: Sequence[TradeRecord],
    *,
    min_trades: int = 30,
    configs: Sequence[tuple[str, float, int, int]] = PORTFOLIO_CONFIGS,
) -> tuple[dict[str, Any], dict[tuple[str, str, str], dict[str, Any]]]:
    buckets: dict[tuple[str, str, str], list[TradeRecord]] = defaultdict(list)
    for t in trades:
        buckets[(t.market, t.strategy_id, t.exit_policy)].append(t)

    eligible_keys = sorted(k for k, v in buckets.items() if len(v) >= min_trades)
    sorted_buckets: dict[tuple[str, str, str], list[TradeRecord]] = {
        k: sorted(
            buckets[k],
            key=lambda t: (t.entry_ts, t.decision_ts, t.instrument_id, t.strategy_id, t.exit_policy, t.timeframe),
        )
        for k in eligible_keys
    }

    configs_out: dict[str, Any] = {}
    baseline_sims_with_series: dict[tuple[str, str, str], dict[str, Any]] = {}

    for cfg_name, risk_pct, max_pos, max_inst in configs:
        rows: list[dict[str, Any]] = []
        is_baseline = cfg_name == BASELINE_CONFIG_NAME
        for k in eligible_keys:
            market, strategy_id, exit_policy = k
            sim = simulate_calendar_portfolio(
                sorted_buckets[k],
                initial_equity=INITIAL_EQUITY,
                risk_pct=risk_pct,
                max_concurrent_positions=max_pos,
                max_per_instrument=max_inst,
                already_sorted=True,
                include_monthly_series=is_baseline,
            )
            if is_baseline:
                baseline_sims_with_series[k] = sim
            clean_sim = {sk: sv for sk, sv in sim.items() if not sk.startswith("_")}
            rows.append(
                {
                    "market": market,
                    "strategy_id": strategy_id,
                    "exit_policy": exit_policy,
                    **clean_sim,
                }
            )

        rows.sort(
            key=lambda r: (
                r["annualized_sharpe"] if r["annualized_sharpe"] is not None else -1e9,
                r["cagr_pct"] if r["cagr_pct"] is not None else -1e9,
                r["total_return_pct"],
                r["accepted_trades"],
            ),
            reverse=True,
        )
        configs_out[cfg_name] = {
            "risk_pct": risk_pct,
            "max_concurrent_positions": max_pos,
            "max_per_instrument": max_inst,
            "combinations_tested": len(rows),
            "results": rows,
        }

    return {
        "min_trades_threshold": min_trades,
        "total_combinations_in_input": len(buckets),
        "eligible_combinations": len(eligible_keys),
        "configs": configs_out,
    }, baseline_sims_with_series


def _evaluate_selection_oos(
    oos_trades: Sequence[TradeRecord],
    selected_keys: Sequence[tuple[str, str]],
    *,
    period_start_ym: str,
    period_end_ym: str,
    risk_pct: float = 0.01,
    max_concurrent_positions: int = 10,
    max_per_instrument: int = 1,
) -> tuple[dict[str, Any], list[TradeRecord]]:
    key_set = set(selected_keys)
    filtered = [t for t in oos_trades if (t.strategy_id, t.exit_policy) in key_set] if key_set else []
    raw_metrics = compute_raw_trade_metrics(filtered)
    port_metrics = simulate_calendar_portfolio(
        filtered,
        initial_equity=INITIAL_EQUITY,
        risk_pct=risk_pct,
        max_concurrent_positions=max_concurrent_positions,
        max_per_instrument=max_per_instrument,
        period_start_ym=period_start_ym,
        period_end_ym=period_end_ym,
        include_monthly_series=False,
    )
    return {"raw": raw_metrics, "portfolio": port_metrics}, filtered


def _aggregate_wf_mode(
    per_year_rows: Sequence[dict[str, Any]],
    chained_trades: Sequence[TradeRecord],
    mode_key: str,
    *,
    wf_years: Sequence[int],
    risk_pct: float = 0.01,
    max_concurrent_positions: int = 10,
    max_per_instrument: int = 1,
) -> dict[str, Any]:
    raw_agg = compute_raw_trade_metrics(chained_trades)
    port_agg = simulate_calendar_portfolio(
        chained_trades,
        initial_equity=INITIAL_EQUITY,
        risk_pct=risk_pct,
        max_concurrent_positions=max_concurrent_positions,
        max_per_instrument=max_per_instrument,
        period_start_ym=f"{wf_years[0]}-01",
        period_end_ym=f"{wf_years[-1]}-12",
        include_monthly_series=False,
    )
    annual_returns = [
        r[mode_key]["portfolio"]["total_return_pct"]
        for r in per_year_rows
        if r[mode_key]["selected"]
    ]
    annual_exp_rs = [
        r[mode_key]["raw"]["expectancy_net_r"]
        for r in per_year_rows
        if r[mode_key]["raw"]["expectancy_net_r"] is not None
    ]
    years_active = sum(1 for r in per_year_rows if r[mode_key]["raw"]["n_trades"] > 0)
    years_selected = sum(1 for r in per_year_rows if bool(r[mode_key]["selected"]))
    positive_return_years = sum(1 for ret in annual_returns if ret > 0.0)
    positive_exp_r_years = sum(1 for ex in annual_exp_rs if ex > 0.0)

    return {
        "years_total": len(wf_years),
        "years_selected": years_selected,
        "years_active": years_active,
        "positive_return_years": positive_return_years,
        "positive_exp_r_years": positive_exp_r_years,
        "mean_annual_return_pct": round(sum(annual_returns) / len(annual_returns), 4) if annual_returns else None,
        "worst_annual_return_pct": round(min(annual_returns), 4) if annual_returns else None,
        "best_annual_return_pct": round(max(annual_returns), 4) if annual_returns else None,
        "raw_oos_total": raw_agg,
        "portfolio_oos_chained": port_agg,
    }


def run_expanding_walk_forward(
    trades: Sequence[TradeRecord],
    *,
    wf_years: Sequence[int] = WF_OOS_YEARS,
    min_train: int = 30,
    risk_pct: float = 0.01,
    max_concurrent_positions: int = 10,
    max_per_instrument: int = 1,
) -> dict[str, Any]:
    by_market: dict[str, list[TradeRecord]] = defaultdict(list)
    for t in trades:
        by_market[t.market].append(t)

    markets_out: dict[str, Any] = {}
    for market in sorted(by_market.keys()):
        m_trades = by_market[market]
        yearly_rows: list[dict[str, Any]] = []
        chained_top1: list[TradeRecord] = []
        chained_top3: list[TradeRecord] = []

        for year in wf_years:
            train_cutoff = f"{year}-01-01T00:00:00Z"
            oos_start = f"{year}-01-01T00:00:00Z"
            oos_end = f"{year + 1}-01-01T00:00:00Z"

            train_trades = [t for t in m_trades if t.exit_ts < train_cutoff]
            oos_trades = [t for t in m_trades if oos_start <= t.decision_ts < oos_end]

            train_buckets: dict[tuple[str, str], list[TradeRecord]] = defaultdict(list)
            for t in train_trades:
                train_buckets[(t.strategy_id, t.exit_policy)].append(t)

            candidates: list[dict[str, Any]] = []
            for (sid, ep), tr_list in train_buckets.items():
                n_tr = len(tr_list)
                if n_tr < min_train:
                    continue
                exp_r = sum(x.net_r for x in tr_list) / n_tr
                if exp_r <= 0.0:
                    continue
                wins = sum(1 for x in tr_list if x.net_r > 0.0)
                pos_r = sum(x.net_r for x in tr_list if x.net_r > 0.0)
                neg_r = sum(-x.net_r for x in tr_list if x.net_r < 0.0)
                pf = (pos_r / neg_r) if neg_r > EPS else 999.0
                candidates.append(
                    {
                        "strategy_id": sid,
                        "exit_policy": ep,
                        "n_train": n_tr,
                        "train_exp_r": exp_r,
                        "train_win_rate": round(wins / n_tr, 4),
                        "train_profit_factor": round(pf, 4),
                    }
                )

            candidates.sort(
                key=lambda c: (c["train_exp_r"], c["n_train"], c["strategy_id"], c["exit_policy"]),
                reverse=True,
            )

            top1_sel = candidates[:1]
            top3_sel = candidates[:3]
            top1_keys = [(c["strategy_id"], c["exit_policy"]) for c in top1_sel]
            top3_keys = [(c["strategy_id"], c["exit_policy"]) for c in top3_sel]

            p_start = f"{year}-01"
            p_end = f"{year}-12"
            eval_top1, oos_t1 = _evaluate_selection_oos(
                oos_trades,
                top1_keys,
                period_start_ym=p_start,
                period_end_ym=p_end,
                risk_pct=risk_pct,
                max_concurrent_positions=max_concurrent_positions,
                max_per_instrument=max_per_instrument,
            )
            eval_top3, oos_t3 = _evaluate_selection_oos(
                oos_trades,
                top3_keys,
                period_start_ym=p_start,
                period_end_ym=p_end,
                risk_pct=risk_pct,
                max_concurrent_positions=max_concurrent_positions,
                max_per_instrument=max_per_instrument,
            )
            chained_top1.extend(oos_t1)
            chained_top3.extend(oos_t3)

            yearly_rows.append(
                {
                    "year": year,
                    "train_cutoff_exclusive": train_cutoff,
                    "oos_decision_range": [oos_start, oos_end],
                    "n_train_trades_total": len(train_trades),
                    "n_oos_trades_total": len(oos_trades),
                    "qualifying_combinations": len(candidates),
                    "top1": {
                        "selected": [
                            {
                                "strategy_id": c["strategy_id"],
                                "exit_policy": c["exit_policy"],
                                "n_train": c["n_train"],
                                "train_exp_r": round(c["train_exp_r"], 4),
                                "train_win_rate": c["train_win_rate"],
                                "train_profit_factor": c["train_profit_factor"],
                            }
                            for c in top1_sel
                        ],
                        **eval_top1,
                    },
                    "top3": {
                        "selected": [
                            {
                                "strategy_id": c["strategy_id"],
                                "exit_policy": c["exit_policy"],
                                "n_train": c["n_train"],
                                "train_exp_r": round(c["train_exp_r"], 4),
                                "train_win_rate": c["train_win_rate"],
                                "train_profit_factor": c["train_profit_factor"],
                            }
                            for c in top3_sel
                        ],
                        **eval_top3,
                    },
                }
            )

        markets_out[market] = {
            "years": yearly_rows,
            "aggregate_oos": {
                "top1": _aggregate_wf_mode(
                    yearly_rows,
                    chained_top1,
                    "top1",
                    wf_years=wf_years,
                    risk_pct=risk_pct,
                    max_concurrent_positions=max_concurrent_positions,
                    max_per_instrument=max_per_instrument,
                ),
                "top3": _aggregate_wf_mode(
                    yearly_rows,
                    chained_top3,
                    "top3",
                    wf_years=wf_years,
                    risk_pct=risk_pct,
                    max_concurrent_positions=max_concurrent_positions,
                    max_per_instrument=max_per_instrument,
                ),
            },
        }

    return {
        "oos_years": list(wf_years),
        "min_train_trades": min_train,
        "portfolio_params": {
            "initial_equity": INITIAL_EQUITY,
            "risk_pct": risk_pct,
            "max_concurrent_positions": max_concurrent_positions,
            "max_per_instrument": max_per_instrument,
        },
        "markets": markets_out,
    }


def _generate_cbb_index_matrix(
    length_t: int,
    n_boot: int,
    block_size: int,
    seed: int,
) -> list[list[int]]:
    if length_t <= 0:
        return [[] for _ in range(n_boot)]
    rng = random.Random(seed)
    eff_block = max(1, min(block_size, length_t))
    n_blocks = (length_t + eff_block - 1) // eff_block
    all_idx: list[list[int]] = []
    for _ in range(n_boot):
        seq: list[int] = []
        for _b in range(n_blocks):
            start = rng.randrange(length_t)
            for off in range(eff_block):
                seq.append((start + off) % length_t)
        all_idx.append(seq[:length_t])
    return all_idx


def _individual_block_bootstrap(
    series: Sequence[float],
    *,
    n_boot: int = 1000,
    block_size: int = 3,
    seed: int = 2026,
) -> dict[str, Any]:
    t_len = len(series)
    if t_len == 0:
        return {
            "n_months": 0,
            "mean_monthly_return_pct": None,
            "std_monthly_return_pct": None,
            "ci95_mean_monthly_return_pct": [None, None],
            "individual_t_stat": None,
            "individual_boot_p_value": None,
        }

    mean_obs = sum(series) / t_len
    if t_len >= 2:
        var_obs = sum((x - mean_obs) ** 2 for x in series) / (t_len - 1)
        std_obs = math.sqrt(var_obs)
    else:
        std_obs = 0.0
    t_obs = (math.sqrt(t_len) * mean_obs / std_obs) if std_obs > EPS else 0.0
    centered = [x - mean_obs for x in series]
    idx_matrix = _generate_cbb_index_matrix(t_len, n_boot, block_size, seed)

    if np is not None:
        arr = np.asarray(series, dtype=np.float64)
        arr_c = np.asarray(centered, dtype=np.float64)
        idx_arr = np.asarray(idx_matrix, dtype=np.int64)
        boot_vals = arr[idx_arr]
        boot_means = boot_vals.mean(axis=1)
        boot_c_vals = arr_c[idx_arr]
        boot_c_means = boot_c_vals.mean(axis=1)
        if t_len >= 2:
            boot_c_stds = boot_c_vals.std(axis=1, ddof=1)
            boot_t = np.where(boot_c_stds > EPS, math.sqrt(t_len) * boot_c_means / boot_c_stds, 0.0)
        else:
            boot_t = np.zeros(n_boot, dtype=np.float64)
        sorted_means = sorted(float(x) for x in boot_means)
        p_indiv = float(np.sum(boot_t >= t_obs)) / float(n_boot)
    else:
        sorted_means = []
        exceed = 0
        for seq in idx_matrix:
            b_vals = [series[i] for i in seq]
            b_mean = sum(b_vals) / t_len
            sorted_means.append(b_mean)
            b_c = [centered[i] for i in seq]
            bc_mean = sum(b_c) / t_len
            if t_len >= 2:
                bc_var = sum((x - bc_mean) ** 2 for x in b_c) / (t_len - 1)
                bc_std = math.sqrt(bc_var)
                bt = (math.sqrt(t_len) * bc_mean / bc_std) if bc_std > EPS else 0.0
            else:
                bt = 0.0
            if bt >= t_obs:
                exceed += 1
        sorted_means.sort()
        p_indiv = exceed / float(n_boot)

    ci_lo = _percentile_linear(sorted_means, 0.025)
    ci_hi = _percentile_linear(sorted_means, 0.975)
    return {
        "n_months": t_len,
        "mean_monthly_return_pct": round(mean_obs * 100.0, 4),
        "std_monthly_return_pct": round(std_obs * 100.0, 4),
        "ci95_mean_monthly_return_pct": [
            round(ci_lo * 100.0, 4) if ci_lo is not None else None,
            round(ci_hi * 100.0, 4) if ci_hi is not None else None,
        ],
        "individual_t_stat": round(t_obs, 4),
        "individual_boot_p_value": round(p_indiv, 4),
    }


def run_bootstrap_and_wrc(
    baseline_sims: dict[tuple[str, str, str], dict[str, Any]],
    *,
    n_boot: int = 1000,
    block_size: int = 3,
    seed: int = 2026,
    top_k: int = 10,
) -> dict[str, Any]:
    by_market: dict[str, list[tuple[tuple[str, str, str], dict[str, Any]]]] = defaultdict(list)
    for k, sim in baseline_sims.items():
        by_market[k[0]].append((k, sim))

    markets_out: dict[str, Any] = {}
    for market in sorted(by_market.keys()):
        items = by_market[market]
        items.sort(
            key=lambda kv: (
                kv[1]["annualized_sharpe"] if kv[1]["annualized_sharpe"] is not None else -1e9,
                kv[1]["cagr_pct"] if kv[1]["cagr_pct"] is not None else -1e9,
                kv[1]["total_return_pct"],
                kv[1]["accepted_trades"],
            ),
            reverse=True,
        )

        start_yms = [kv[1]["start_ym"] for kv in items if kv[1].get("start_ym")]
        end_yms = [kv[1]["end_ym"] for kv in items if kv[1].get("end_ym")]
        if not start_yms or not end_yms:
            markets_out[market] = {
                "combinations_in_family": len(items),
                "common_grid_months": 0,
                "wrc_critical_95_t_stat": None,
                "wrc_family_max_t_obs": None,
                "wrc_family_p_value": None,
                "top_10": [],
            }
            continue

        grid_months = _iter_months(min(start_yms), max(end_yms))
        t_len = len(grid_months)
        m_cnt = len(items)

        # Build aligned M x T return matrix across all tested combinations in this market
        mat_rows: list[list[float]] = []
        for _, sim in items:
            m_ret_map: dict[str, float] = sim.get("_monthly_returns", {})
            mat_rows.append([float(m_ret_map.get(ym, 0.0)) for ym in grid_months])

        idx_matrix = _generate_cbb_index_matrix(t_len, n_boot, block_size, seed)

        if np is not None:
            mat = np.asarray(mat_rows, dtype=np.float64)  # (M, T)
            means = mat.mean(axis=1)
            if t_len >= 2:
                stds = mat.std(axis=1, ddof=1)
                t_obs_vec = np.where(stds > EPS, math.sqrt(t_len) * means / stds, 0.0)
            else:
                t_obs_vec = np.zeros(m_cnt, dtype=np.float64)

            mat_null = mat - means[:, None]
            max_t_boot: list[float] = []
            for seq in idx_matrix:
                b_mat = mat_null[:, seq]
                b_mean = b_mat.mean(axis=1)
                if t_len >= 2:
                    b_std = b_mat.std(axis=1, ddof=1)
                    b_t = np.where(b_std > EPS, math.sqrt(t_len) * b_mean / b_std, 0.0)
                    max_t_boot.append(float(np.max(b_t)))
                else:
                    max_t_boot.append(0.0)
            t_obs_list = [float(x) for x in t_obs_vec]
        else:
            t_obs_list = []
            mat_null_rows: list[list[float]] = []
            for row in mat_rows:
                mu = sum(row) / t_len
                if t_len >= 2:
                    var = sum((x - mu) ** 2 for x in row) / (t_len - 1)
                    sd = math.sqrt(var)
                    t_obs_list.append((math.sqrt(t_len) * mu / sd) if sd > EPS else 0.0)
                else:
                    t_obs_list.append(0.0)
                mat_null_rows.append([x - mu for x in row])

            max_t_boot = []
            for seq in idx_matrix:
                best_t = -1e18
                for row_n in mat_null_rows:
                    b_vals = [row_n[i] for i in seq]
                    b_mu = sum(b_vals) / t_len
                    if t_len >= 2:
                        b_var = sum((x - b_mu) ** 2 for x in b_vals) / (t_len - 1)
                        b_sd = math.sqrt(b_var)
                        bt = (math.sqrt(t_len) * b_mu / b_sd) if b_sd > EPS else 0.0
                    else:
                        bt = 0.0
                    if bt > best_t:
                        best_t = bt
                max_t_boot.append(best_t if m_cnt > 0 else 0.0)

        sorted_max_t = sorted(max_t_boot)
        wrc_crit_95 = _percentile_linear(sorted_max_t, 0.95)
        wrc_crit_99 = _percentile_linear(sorted_max_t, 0.99)
        family_max_t_obs = max(t_obs_list) if t_obs_list else 0.0
        family_p_val = sum(1 for x in max_t_boot if x >= family_max_t_obs) / float(n_boot)

        top10_rows: list[dict[str, Any]] = []
        for rank_idx, ((mkt, sid, ep), sim) in enumerate(items[:top_k], start=1):
            own_series = list(sim.get("_monthly_returns", {}).values())
            indiv_boot = _individual_block_bootstrap(
                own_series,
                n_boot=n_boot,
                block_size=block_size,
                seed=seed,
            )
            t_obs_common = t_obs_list[rank_idx - 1]
            wrc_p_val = sum(1 for x in max_t_boot if x >= t_obs_common) / float(n_boot)
            top10_rows.append(
                {
                    "rank": rank_idx,
                    "market": mkt,
                    "strategy_id": sid,
                    "exit_policy": ep,
                    "accepted_trades": sim["accepted_trades"],
                    "annualized_sharpe": sim["annualized_sharpe"],
                    "cagr_pct": sim["cagr_pct"],
                    "total_return_pct": sim["total_return_pct"],
                    "max_drawdown_pct": sim["max_drawdown_pct"],
                    "calmar_ratio": sim["calmar_ratio"],
                    **indiv_boot,
                    "common_grid_months": t_len,
                    "common_grid_t_stat": round(t_obs_common, 4),
                    "wrc_family_p_value": round(wrc_p_val, 4),
                    "passes_wrc_5pct": bool(wrc_p_val < 0.05),
                }
            )

        markets_out[market] = {
            "combinations_in_family": m_cnt,
            "common_grid_start_ym": grid_months[0],
            "common_grid_end_ym": grid_months[-1],
            "common_grid_months": t_len,
            "wrc_family_max_t_obs": round(family_max_t_obs, 4),
            "wrc_family_p_value": round(family_p_val, 4),
            "wrc_critical_95_t_stat": round(wrc_crit_95, 4) if wrc_crit_95 is not None else None,
            "wrc_critical_99_t_stat": round(wrc_crit_99, 4) if wrc_crit_99 is not None else None,
            "top_10": top10_rows,
        }

    return {
        "n_boot": n_boot,
        "block_size_months": block_size,
        "seed": seed,
        "bootstrap_type": "circular_block_bootstrap_studentized_max_t",
        "ranking_metric": "annualized_sharpe_next_open_1x_baseline",
        "markets": markets_out,
    }


def _fmt_md(v: Any, digits: int = 2, suffix: str = "") -> str:
    if v is None:
        return "-"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "-"
    return "-" if not math.isfinite(f) else f"{f:.{digits}f}{suffix}"


def _fmt_pct_ratio(v: Any) -> str:
    if v is None:
        return "-"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "-"
    return "-" if not math.isfinite(f) else f"{f * 100.0:.1f}%"


def render_summary_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = [
        "# FAZ E7 — Takvim Zamanlı Portföy Simülatörü, Genişleyen Walk-Forward ve Çoklu Test (WRC) Özeti",
        "",
        f"- **Üretim (UTC):** `{report['generated_at_utc']}` | **Süre:** `{report['elapsed_seconds']} sn`",
        f"- **Holdout Kilidi:** `< {report['holdout_cutoff_utc']}` | **Başlangıç Sermayesi:** `{INITIAL_EQUITY:,.0f}`",
        f"- **1x İşlem Yükü:** `{report['inputs']['next_open_1x']['loaded']}` (holdout filtrelenen: `{report['inputs']['next_open_1x']['filtered_holdout']}`)",
        f"- **2x İşlem Yükü:** `{report['inputs']['next_open_2x_cost']['loaded']}` (holdout filtrelenen: `{report['inputs']['next_open_2x_cost']['filtered_holdout']}`)",
        "",
    ]

    # Section 1: Portfolio Simulator Top 20 (next_open_1x baseline) with 2x & sensitivity comparison
    p1x = report["portfolio_simulator"]["next_open_1x"]["configs"]
    p2x = report["portfolio_simulator"]["next_open_2x_cost"]["configs"]
    base_1x = p1x[BASELINE_CONFIG_NAME]["results"]
    base_2x_map = {(r["market"], r["strategy_id"], r["exit_policy"]): r for r in p2x[BASELINE_CONFIG_NAME]["results"]}
    half_risk_map = {(r["market"], r["strategy_id"], r["exit_policy"]): r for r in p1x["risk_0.5pct_pos_10"]["results"]}
    pos5_map = {(r["market"], r["strategy_id"], r["exit_policy"]): r for r in p1x["risk_1.0pct_pos_5"]["results"]}

    lines.extend(
        [
            "## 1. Takvim Zamanlı Portföy Simülatörü — En İyi 20 (`next_open_1x`, Risk %1.0, MaxPos 10, MaxInst 1)",
            "",
            "| Piyasa | Strateji | Çıkış | Kabul | Red (Aynı/Kap) | WR | ExpR | PF | Ret % | CAGR % | MaxDD % | Sharpe | Calmar | 2x CAGR % | 0.5%R CAGR % | Pos5 CAGR % |",
            "| --- | --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    if base_1x:
        for r in base_1x[:20]:
            k = (r["market"], r["strategy_id"], r["exit_policy"])
            r2 = base_2x_map.get(k, {})
            rh = half_risk_map.get(k, {})
            rp = pos5_map.get(k, {})
            lines.append(
                f"| `{r['market']}` | `{r['strategy_id']}` | `{r['exit_policy']}` | {r['accepted_trades']} | "
                f"{r['rejected_same_instrument']}/{r['rejected_capacity']} | {_fmt_pct_ratio(r['win_rate'])} | "
                f"{_fmt_md(r['expectancy_net_r'], 4, 'R')} | {_fmt_md(r['profit_factor'], 2)} | "
                f"{_fmt_md(r['total_return_pct'], 1, '%')} | {_fmt_md(r['cagr_pct'], 2, '%')} | "
                f"{_fmt_md(r['max_drawdown_pct'], 2, '%')} | {_fmt_md(r['annualized_sharpe'], 2)} | "
                f"{_fmt_md(r['calmar_ratio'], 2)} | {_fmt_md(r2.get('cagr_pct'), 2, '%')} | "
                f"{_fmt_md(rh.get('cagr_pct'), 2, '%')} | {_fmt_md(rp.get('cagr_pct'), 2, '%')} |"
            )
    else:
        lines.append("| - | Yeterli işlem sayısına ulaşan kombinasyon yok | - | 0 | - | - | - | - | - | - | - | - | - | - | - | - |")

    by_mkt_1x: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in base_1x:
        by_mkt_1x[r["market"]].append(r)

    if by_mkt_1x:
        lines.extend(
            [
                "",
                "### Piyasa Bazında En İyi 5 Kombinasyon (`next_open_1x`, Baseline)",
                "",
                "| Piyasa | Strateji | Çıkış | Kabul | WR | ExpR | PF | Ret % | CAGR % | MaxDD % | Sharpe | 2x CAGR % |",
                "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for mkt in sorted(by_mkt_1x.keys()):
            for r in by_mkt_1x[mkt][:5]:
                k = (r["market"], r["strategy_id"], r["exit_policy"])
                r2 = base_2x_map.get(k, {})
                lines.append(
                    f"| `{mkt}` | `{r['strategy_id']}` | `{r['exit_policy']}` | {r['accepted_trades']} | "
                    f"{_fmt_pct_ratio(r['win_rate'])} | {_fmt_md(r['expectancy_net_r'], 4, 'R')} | "
                    f"{_fmt_md(r['profit_factor'], 2)} | {_fmt_md(r['total_return_pct'], 1, '%')} | "
                    f"{_fmt_md(r['cagr_pct'], 2, '%')} | {_fmt_md(r['max_drawdown_pct'], 2, '%')} | "
                    f"{_fmt_md(r['annualized_sharpe'], 2)} | {_fmt_md(r2.get('cagr_pct'), 2, '%')} |"
                )

    # Section 2: Expanding Walk-Forward Aggregate OOS (2019-2025)
    lines.extend(
        [
            "",
            "## 2. Genişleyen Walk-Forward Doğrulama (OOS: 2019–2025, Sızıntısız `exit_ts < Y-01-01`)",
            "",
            "| Senaryo | Piyasa | Mod | Seçili Yıl | Pozitif Yıl | OOS N | OOS WR | OOS ExpR | OOS PF | Zincir Ret % | Zincir CAGR % | Zincir MaxDD % | Zincir Sharpe |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    wf = report["walk_forward"]
    for sc_name in ("next_open_1x", "next_open_2x_cost"):
        mkts = wf[sc_name]["markets"]
        for mkt in sorted(mkts.keys()):
            for mode in ("top1", "top3"):
                agg = mkts[mkt]["aggregate_oos"][mode]
                raw = agg["raw_oos_total"]
                port = agg["portfolio_oos_chained"]
                lines.append(
                    f"| `{sc_name}` | `{mkt}` | `{mode.upper()}` | "
                    f"{agg['years_selected']}/{agg['years_total']} | {agg['positive_return_years']}/{agg['years_selected']} | "
                    f"{raw['n_trades']} | {_fmt_pct_ratio(raw['win_rate'])} | {_fmt_md(raw['expectancy_net_r'], 4, 'R')} | "
                    f"{_fmt_md(raw['profit_factor'], 2)} | {_fmt_md(port['total_return_pct'], 1, '%')} | "
                    f"{_fmt_md(port['cagr_pct'], 2, '%')} | {_fmt_md(port['max_drawdown_pct'], 2, '%')} | "
                    f"{_fmt_md(port['annualized_sharpe'], 2)} |"
                )

    lines.extend(
        [
            "",
            "### Yıllık OOS Kırılımı (`next_open_1x` — Top-1 ve Top-3)",
            "",
            "| Piyasa | Yıl | Top-1 Seçim | T1 N | T1 ExpR | T1 Ret % | T1 MaxDD % | Top-3 Seçimler | T3 N | T3 ExpR | T3 Ret % | T3 MaxDD % |",
            "| --- | ---: | --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |",
        ]
    )
    wf1_mkts = wf["next_open_1x"]["markets"]
    for mkt in sorted(wf1_mkts.keys()):
        for yr in wf1_mkts[mkt]["years"]:
            t1_sel = ", ".join(f"{s['strategy_id']}/{s['exit_policy']}" for s in yr["top1"]["selected"]) or "-"
            t3_sel = ", ".join(f"{s['strategy_id']}/{s['exit_policy']}" for s in yr["top3"]["selected"]) or "-"
            t1r, t1p = yr["top1"]["raw"], yr["top1"]["portfolio"]
            t3r, t3p = yr["top3"]["raw"], yr["top3"]["portfolio"]
            lines.append(
                f"| `{mkt}` | {yr['year']} | `{t1_sel}` | {t1r['n_trades']} | {_fmt_md(t1r['expectancy_net_r'], 4, 'R')} | "
                f"{_fmt_md(t1p['total_return_pct'], 1, '%')} | {_fmt_md(t1p['max_drawdown_pct'], 1, '%')} | "
                f"`{t3_sel}` | {t3r['n_trades']} | {_fmt_md(t3r['expectancy_net_r'], 4, 'R')} | "
                f"{_fmt_md(t3p['total_return_pct'], 1, '%')} | {_fmt_md(t3p['max_drawdown_pct'], 1, '%')} |"
            )

    # Section 3: Block Bootstrap & WRC Multiple-Testing Check
    boot = report["bootstrap_and_wrc"]
    lines.extend(
        [
            "",
            f"## 3. Blok-Bootstrap (%95 GA) & White's Reality Check (B={boot['n_boot']}, Blok={boot['block_size_months']} ay, Seed={boot['seed']})",
            "",
        ]
    )
    for mkt in sorted(boot["markets"].keys()):
        mboot = boot["markets"][mkt]
        lines.extend(
            [
                f"### Piyasa: `{mkt}` (Test Edilen Aile: `{mboot['combinations_in_family']}` | Ortak Ay: `{mboot['common_grid_months']}` | WRC %95 Kritik t: `{_fmt_md(mboot['wrc_critical_95_t_stat'], 3)}` | Aile WRC p: `{_fmt_md(mboot['wrc_family_p_value'], 4)}`)",
                "",
                "| Sıra | Strateji | Çıkış | Kabul | Sharpe | CAGR % | MaxDD % | Ort Aylık % | %95 GA [Alt, Üst] | Bireysel Boot p | Ortak t-stat | WRC Aile p |",
                "| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |",
            ]
        )
        for row in mboot["top_10"]:
            ci = row["ci95_mean_monthly_return_pct"]
            ci_str = f"[{_fmt_md(ci[0], 2, '%')}, {_fmt_md(ci[1], 2, '%')}]"
            lines.append(
                f"| {row['rank']} | `{row['strategy_id']}` | `{row['exit_policy']}` | {row['accepted_trades']} | "
                f"{_fmt_md(row['annualized_sharpe'], 2)} | {_fmt_md(row['cagr_pct'], 2, '%')} | "
                f"{_fmt_md(row['max_drawdown_pct'], 2, '%')} | {_fmt_md(row['mean_monthly_return_pct'], 2, '%')} | "
                f"{ci_str} | {_fmt_md(row['individual_boot_p_value'], 4)} | {_fmt_md(row['common_grid_t_stat'], 3)} | "
                f"{_fmt_md(row['wrc_family_p_value'], 4)} |"
            )
        lines.append("")

    return "\n".join(lines)


def _build_synthetic_self_test_trades() -> list[TradeRecord]:
    """Build deterministic 10-trade synthetic set exercising overlap, capacity, equity floor, and WF boundaries."""
    raw_rows = [
        # 1-4: 2018 training trades for S01A/EX-B (all exit before 2019-01-01)
        {"decision_ts": "2018-01-10T00:00:00Z", "entry_ts": "2018-01-11T00:00:00Z", "exit_ts": "2018-01-20T00:00:00Z", "instrument_id": "SYN_A", "market": "SYN_MKT", "strategy_id": "S01A", "timeframe": "1d", "exit_policy": "EX-B", "net_r": 2.0},
        # Overlapping same-instrument SYN_A while #1 is open -> must be rejected_same_instrument
        {"decision_ts": "2018-01-14T00:00:00Z", "entry_ts": "2018-01-15T00:00:00Z", "exit_ts": "2018-01-25T00:00:00Z", "instrument_id": "SYN_A", "market": "SYN_MKT", "strategy_id": "S01A", "timeframe": "4h", "exit_policy": "EX-B", "net_r": 5.0},
        # Concurrent on SYN_B and SYN_C while #1 is open
        {"decision_ts": "2018-01-14T00:00:00Z", "entry_ts": "2018-01-15T00:00:00Z", "exit_ts": "2018-02-05T00:00:00Z", "instrument_id": "SYN_B", "market": "SYN_MKT", "strategy_id": "S01A", "timeframe": "1d", "exit_policy": "EX-B", "net_r": -1.0},
        # Note: SYN_A exited 2018-01-20, so entering SYN_A at 2018-01-20T00:00:00Z MUST be accepted (exit_ts <= entry_ts)
        {"decision_ts": "2018-01-19T00:00:00Z", "entry_ts": "2018-01-20T00:00:00Z", "exit_ts": "2018-03-10T00:00:00Z", "instrument_id": "SYN_A", "market": "SYN_MKT", "strategy_id": "S01A", "timeframe": "1d", "exit_policy": "EX-B", "net_r": 1.5},
        # 5-6: 2018 training trades for S02A/EX-D (lower expectancy than S01A/EX-B)
        {"decision_ts": "2018-04-01T00:00:00Z", "entry_ts": "2018-04-02T00:00:00Z", "exit_ts": "2018-04-12T00:00:00Z", "instrument_id": "SYN_C", "market": "SYN_MKT", "strategy_id": "S02A", "timeframe": "1d", "exit_policy": "EX-D", "net_r": 0.5},
        {"decision_ts": "2018-05-01T00:00:00Z", "entry_ts": "2018-05-02T00:00:00Z", "exit_ts": "2018-05-15T00:00:00Z", "instrument_id": "SYN_D", "market": "SYN_MKT", "strategy_id": "S02A", "timeframe": "1d", "exit_policy": "EX-D", "net_r": 0.5},
        # 7: Boundary-crossing trade (decision in 2018-12, exit in 2019-01) -> MUST be excluded from 2019 training!
        {"decision_ts": "2018-12-20T00:00:00Z", "entry_ts": "2018-12-21T00:00:00Z", "exit_ts": "2019-01-10T00:00:00Z", "instrument_id": "SYN_E", "market": "SYN_MKT", "strategy_id": "S02A", "timeframe": "1d", "exit_policy": "EX-D", "net_r": 10.0},
        # 8-10: 2019 OOS trades for S01A/EX-B and S02A/EX-D
        {"decision_ts": "2019-02-01T00:00:00Z", "entry_ts": "2019-02-02T00:00:00Z", "exit_ts": "2019-02-15T00:00:00Z", "instrument_id": "SYN_A", "market": "SYN_MKT", "strategy_id": "S01A", "timeframe": "1d", "exit_policy": "EX-B", "net_r": 1.0},
        {"decision_ts": "2019-06-01T00:00:00Z", "entry_ts": "2019-06-02T00:00:00Z", "exit_ts": "2019-06-15T00:00:00Z", "instrument_id": "SYN_B", "market": "SYN_MKT", "strategy_id": "S01A", "timeframe": "1d", "exit_policy": "EX-B", "net_r": 2.0},
        {"decision_ts": "2019-09-01T00:00:00Z", "entry_ts": "2019-09-02T00:00:00Z", "exit_ts": "2019-09-15T00:00:00Z", "instrument_id": "SYN_C", "market": "SYN_MKT", "strategy_id": "S02A", "timeframe": "1d", "exit_policy": "EX-D", "net_r": -0.5},
    ]
    out: list[TradeRecord] = []
    for r in raw_rows:
        rec = _make_trade_record(r)
        assert rec is not None
        out.append(rec)
    return out


def run_self_test() -> dict[str, Any]:
    import tempfile

    trades = _build_synthetic_self_test_trades()
    assert len(trades) == 10

    # 0. Verify gzipped JSONL loader + holdout lock (< 2026-05-01) using temp file
    with tempfile.NamedTemporaryFile(suffix=".jsonl.gz") as tmp_gz:
        tmp_path = Path(tmp_gz.name)
        with gzip.open(tmp_path, "wt", encoding="utf-8") as fh:
            for t in trades:
                fh.write(json.dumps({
                    "decision_ts": t.decision_ts, "entry_ts": t.entry_ts, "exit_ts": t.exit_ts,
                    "instrument_id": t.instrument_id, "market": t.market, "strategy_id": t.strategy_id,
                    "timeframe": t.timeframe, "exit_policy": t.exit_policy, "net_r": t.net_r,
                }) + "\n")
            # Add a holdout-violating record to ensure loader filters it
            fh.write(json.dumps({
                "decision_ts": "2026-04-28T00:00:00Z", "entry_ts": "2026-04-29T00:00:00Z",
                "exit_ts": "2026-05-02T00:00:00Z", "instrument_id": "SYN_H", "market": "SYN_MKT",
                "strategy_id": "S01A", "timeframe": "1d", "exit_policy": "EX-B", "net_r": 99.0,
            }) + "\n")
        loaded_gz, load_stats = load_trades_jsonl_gz(tmp_path, holdout_cutoff=HOLDOUT_CUTOFF_ISO)
        assert load_stats["loaded"] == 10 and load_stats["filtered_holdout"] == 1
        assert len(loaded_gz) == 10

    # 1. Verify chronological simulator on S01A/EX-B (6 trades total, #2 rejected same instrument)
    s01a_trades = [t for t in trades if t.strategy_id == "S01A"]
    sim_s01a = simulate_calendar_portfolio(
        s01a_trades,
        initial_equity=100_000.0,
        risk_pct=0.01,
        max_concurrent_positions=10,
        max_per_instrument=1,
        include_monthly_series=True,
    )
    assert sim_s01a["accepted_trades"] == 5, f"expected 5 accepted, got {sim_s01a['accepted_trades']}"
    assert sim_s01a["rejected_same_instrument"] == 1
    assert sim_s01a["rejected_capacity"] == 0

    # Hand-verify exact compounding in exit_ts order:
    # Close #1 (2018-01-20): * 1.02 = 102,000.0
    # Close #3 (2018-02-05): * 0.99 = 100,980.0 (DD = (102000-100980)/102000 = 1.0000%)
    # Close #4 (2018-03-10): * 1.015 = 102,494.70
    # Close #8 (2019-02-15): * 1.01 = 103,519.647
    # Close #9 (2019-06-15): * 1.02 = 105,590.03994
    expected_eq = 100_000.0 * 1.02 * 0.99 * 1.015 * 1.01 * 1.02
    assert abs(sim_s01a["final_equity"] - round(expected_eq, 2)) <= 0.01, (sim_s01a["final_equity"], expected_eq)
    assert abs(sim_s01a["max_drawdown_pct"] - 1.0) <= 1e-4, sim_s01a["max_drawdown_pct"]

    # Verify telescoping product of monthly returns matches final_equity / initial_equity
    prod = 1.0
    for mr in sim_s01a["_monthly_returns"].values():
        prod *= 1.0 + mr
    assert abs(prod * 100_000.0 - expected_eq) <= 1e-6

    # 2. Verify max_concurrent_positions=1 capacity rejection
    sim_cap1 = simulate_calendar_portfolio(
        s01a_trades,
        initial_equity=100_000.0,
        risk_pct=0.01,
        max_concurrent_positions=1,
        max_per_instrument=1,
    )
    # #1 open [Jan11..Jan20]: #2 rejected same_instrument, #3 (SYN_B at Jan15) rejected capacity, #4 (SYN_A at Jan20) accepted!
    assert sim_cap1["rejected_same_instrument"] == 1
    assert sim_cap1["rejected_capacity"] == 1
    assert sim_cap1["accepted_trades"] == 4

    # 3. Verify equity floor at 0.0
    floor_trades = [
        _make_trade_record(
            {
                "decision_ts": "2020-01-01T00:00:00Z",
                "entry_ts": "2020-01-02T00:00:00Z",
                "exit_ts": "2020-01-10T00:00:00Z",
                "instrument_id": "X",
                "market": "M",
                "strategy_id": "S",
                "timeframe": "1d",
                "exit_policy": "EX-B",
                "net_r": -150.0,
            }
        ),
        _make_trade_record(
            {
                "decision_ts": "2020-02-01T00:00:00Z",
                "entry_ts": "2020-02-02T00:00:00Z",
                "exit_ts": "2020-02-10T00:00:00Z",
                "instrument_id": "X",
                "market": "M",
                "strategy_id": "S",
                "timeframe": "1d",
                "exit_policy": "EX-B",
                "net_r": 2.0,
            }
        ),
    ]
    sim_floor = simulate_calendar_portfolio([x for x in floor_trades if x is not None], risk_pct=0.01)
    assert sim_floor["final_equity"] == 0.0
    assert sim_floor["cagr_pct"] == -100.0
    assert sim_floor["max_drawdown_pct"] == 100.0

    # 4. Verify Walk-Forward strict boundary (trade #7 exits 2019-01-10, so MUST NOT leak into 2019 training!)
    wf_res = run_expanding_walk_forward(trades, wf_years=(2019, 2020), min_train=2)
    y2019 = wf_res["markets"]["SYN_MKT"]["years"][0]
    assert y2019["year"] == 2019
    # If trade #7 (+10R) had leaked into 2019 training, S02A/EX-D ((0.5+0.5+10)/3 = 3.6667) would beat S01A/EX-B!
    # Without leakage: S01A/EX-B train_exp_r = (2.0 + 5.0 - 1.0 + 1.5)/4 = 1.875 > S02A/EX-D (0.5+0.5)/2 = 0.5
    assert y2019["top1"]["selected"][0]["strategy_id"] == "S01A"
    assert abs(y2019["top1"]["selected"][0]["train_exp_r"] - 1.875) <= 1e-4
    # Y2019 OOS for S01A/EX-B has 2 trades (+1R, +2R) -> 100000 * 1.01 * 1.02 = 103020 (+3.02%)
    assert y2019["top1"]["raw"]["n_trades"] == 2
    assert abs(y2019["top1"]["portfolio"]["total_return_pct"] - 3.02) <= 1e-3

    # 5. Verify Portfolio Grid + Bootstrap/WRC + Markdown Rendering on synthetic trades
    grid_res, base_sims = run_portfolio_grid(trades, min_trades=2)
    boot_res = run_bootstrap_and_wrc(base_sims, n_boot=50, block_size=3, seed=2026, top_k=10)
    assert boot_res["markets"]["SYN_MKT"]["combinations_in_family"] == 2

    dummy_report = _to_jsonable(
        {
            "phase": "FAZ_E7_PORTFOLIO_AND_WALKFORWARD",
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "elapsed_seconds": 0.01,
            "holdout_cutoff_utc": HOLDOUT_CUTOFF_ISO,
            "inputs": {
                "next_open_1x": {"loaded": len(trades), "filtered_holdout": 0},
                "next_open_2x_cost": {"loaded": len(trades), "filtered_holdout": 0},
            },
            "portfolio_simulator": {
                "next_open_1x": grid_res,
                "next_open_2x_cost": grid_res,
            },
            "walk_forward": {
                "next_open_1x": wf_res,
                "next_open_2x_cost": wf_res,
            },
            "bootstrap_and_wrc": boot_res,
        }
    )
    # Ensure JSON serialization succeeds with zero NaN/Inf
    json_text = json.dumps(dummy_report, indent=2, allow_nan=False)
    md_text = render_summary_markdown(dummy_report)
    assert len(json_text) > 100 and "WRC" in md_text

    return {
        "self_test": "PASS",
        "synthetic_trades": len(trades),
        "gz_holdout_filtered": load_stats["filtered_holdout"],
        "s01a_final_equity": sim_s01a["final_equity"],
        "s01a_max_dd_pct": sim_s01a["max_drawdown_pct"],
        "wf_2019_top1": y2019["top1"]["selected"][0]["strategy_id"],
        "wf_2019_top1_oos_ret_pct": y2019["top1"]["portfolio"]["total_return_pct"],
        "boot_families": boot_res["markets"]["SYN_MKT"]["combinations_in_family"],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="FAZ E7 Calendar-Time Portfolio Simulator, Expanding Walk-Forward, and WRC Block Bootstrap."
    )
    parser.add_argument("--trades-1x", type=Path, default=DEFAULT_TRADES_1X)
    parser.add_argument("--trades-2x", type=Path, default=DEFAULT_TRADES_2X)
    parser.add_argument("--report-json", type=Path, default=DEFAULT_REPORT_JSON)
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD)
    parser.add_argument("--min-trades", type=int, default=30)
    parser.add_argument("--wf-min-train", type=int, default=30)
    parser.add_argument("--n-boot", type=int, default=1000)
    parser.add_argument("--block-size", type=int, default=3)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--self-test", action="store_true", help="Run in-memory 10-trade unit test and exit.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.self_test:
        res = run_self_test()
        print(json.dumps(res, indent=2), flush=True)
        return

    t0 = time.monotonic()
    trades_1x, stats_1x = load_trades_jsonl_gz(args.trades_1x, holdout_cutoff=HOLDOUT_CUTOFF_ISO)
    trades_2x, stats_2x = load_trades_jsonl_gz(args.trades_2x, holdout_cutoff=HOLDOUT_CUTOFF_ISO)

    grid_1x, baseline_sims_1x = run_portfolio_grid(trades_1x, min_trades=args.min_trades)
    grid_2x, _ = run_portfolio_grid(trades_2x, min_trades=args.min_trades)

    wf_1x = run_expanding_walk_forward(trades_1x, wf_years=WF_OOS_YEARS, min_train=args.wf_min_train)
    wf_2x = run_expanding_walk_forward(trades_2x, wf_years=WF_OOS_YEARS, min_train=args.wf_min_train)

    boot_wrc = run_bootstrap_and_wrc(
        baseline_sims_1x,
        n_boot=args.n_boot,
        block_size=args.block_size,
        seed=args.seed,
        top_k=10,
    )

    elapsed = round(time.monotonic() - t0, 3)
    report = _to_jsonable(
        {
            "phase": "FAZ_E7_PORTFOLIO_AND_WALKFORWARD",
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "elapsed_seconds": elapsed,
            "holdout_cutoff_utc": HOLDOUT_CUTOFF_ISO,
            "inputs": {
                "next_open_1x": {"path": str(args.trades_1x), **stats_1x},
                "next_open_2x_cost": {"path": str(args.trades_2x), **stats_2x},
            },
            "portfolio_simulator": {
                "next_open_1x": grid_1x,
                "next_open_2x_cost": grid_2x,
            },
            "walk_forward": {
                "next_open_1x": wf_1x,
                "next_open_2x_cost": wf_2x,
            },
            "bootstrap_and_wrc": boot_wrc,
        }
    )

    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    args.report_md.parent.mkdir(parents=True, exist_ok=True)
    args.report_md.write_text(render_summary_markdown(report), encoding="utf-8")

    print(
        f"FAZ E7 PORTFOLIO + WF COMPLETE in {elapsed}s | "
        f"1x_trades={stats_1x['loaded']} | 2x_trades={stats_2x['loaded']} | "
        f"combos_1x={grid_1x['eligible_combinations']}",
        flush=True,
    )


if __name__ == "__main__":
    main()
