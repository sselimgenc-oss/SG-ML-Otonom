#!/usr/bin/env python3
from __future__ import annotations

import argparse
import bisect
import dataclasses
import gzip
import heapq
import json
import math
import random
import sqlite3
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    import numpy as np  # type: ignore
except ImportError:  # pragma: no cover - fallback when numpy unavailable
    np = None  # type: ignore

DEFAULT_TRADES_1X = Path("/tmp/e8_trades_next_open_1x.jsonl.gz")
DEFAULT_TRADES_2X = Path("/tmp/e8_trades_next_open_2x.jsonl.gz")
DEFAULT_TRADES_DELAY_2X = Path("/tmp/e8_trades_next_open_delay_2x.jsonl.gz")
DEFAULT_TRADES_BIST_USD = Path("/tmp/e8_trades_bist_usd_1x.jsonl.gz")
DEFAULT_DB_PATH = Path("trader/var/faz_d_long_bars.sqlite")
DEFAULT_USDTRY_PATH = Path("/tmp/usdtry_daily.json")
DEFAULT_BH_MONTHLY_PATH = Path("/tmp/e8_bh_monthly.json")
DEFAULT_REPORT_JSON = Path("trader/docs/devir/FAZ_E8_PORTFOLIO_WF_REPORT.json")
DEFAULT_REPORT_MD = Path("trader/docs/devir/FAZ_E8_PORTFOLIO_WF_SUMMARY.md")

HOLDOUT_CUTOFF_ISO = "2026-05-01T00:00:00Z"
DEFAULT_PORTFOLIO_END_YM = "2026-04"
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
BIST_USD_MARKET = "bist_equity_usd"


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
    entry_price: float | None
    initial_stop: float | None
    direction: str
    entry_epoch: float
    exit_epoch: float
    entry_ym: str
    exit_ym: str


@dataclasses.dataclass(slots=True)
class OpenPosition:
    instrument_id: str
    entry_ts: str
    exit_ts: str
    entry_price: float
    initial_stop: float
    direction: str
    qty: float
    notional: float
    net_r: float
    risk_dollars: float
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


def _opt_finite_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _make_trade_record(
    raw: Mapping[str, Any],
    *,
    force_market: str | None = None,
) -> TradeRecord | None:
    try:
        dec_iso, _ = _parse_iso_utc(str(raw["decision_ts"]))
        ent_iso, ent_dt = _parse_iso_utc(str(raw["entry_ts"]))
        ex_iso, ex_dt = _parse_iso_utc(str(raw["exit_ts"]))
        net_r = float(raw["net_r"])
    except (KeyError, TypeError, ValueError):
        return None
    if not math.isfinite(net_r) or ex_iso < ent_iso:
        return None

    direction = str(raw.get("direction", "long") or "long").strip().lower()
    if direction not in ("long", "short"):
        direction = "long"

    market = force_market if force_market is not None else str(raw["market"])
    return TradeRecord(
        decision_ts=dec_iso,
        entry_ts=ent_iso,
        exit_ts=ex_iso,
        instrument_id=str(raw["instrument_id"]),
        market=market,
        strategy_id=str(raw["strategy_id"]),
        timeframe=str(raw.get("timeframe", "")),
        exit_policy=str(raw["exit_policy"]),
        net_r=net_r,
        entry_price=_opt_finite_float(raw.get("entry_price")),
        initial_stop=_opt_finite_float(raw.get("initial_stop")),
        direction=direction,
        entry_epoch=ent_dt.timestamp(),
        exit_epoch=ex_dt.timestamp(),
        entry_ym=ent_iso[:7],
        exit_ym=ex_iso[:7],
    )


def load_trades_jsonl_gz(
    path: Path,
    *,
    holdout_cutoff: str = HOLDOUT_CUTOFF_ISO,
    force_market: str | None = None,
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
            rec = _make_trade_record(raw, force_market=force_market)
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


def load_causal_fx_table(fx_path: Path) -> tuple[list[str], list[float]]:
    if not fx_path.exists():
        return [], []
    raw = json.loads(fx_path.read_text(encoding="utf-8"))
    items = sorted(
        (str(k), float(v))
        for k, v in raw.items()
        if str(k) < "2026-05-01" and v is not None and math.isfinite(float(v)) and float(v) > 0.0
    )
    return [k for k, _ in items], [v for _, v in items]


def _fast_utc_iso(ts_str: str) -> str:
    s = ts_str.strip()
    if len(s) == 25 and s.endswith("+00:00") and s[10] == "T":
        return s[:19] + "Z"
    if len(s) == 20 and s.endswith("Z") and s[10] == "T":
        return s
    iso, _ = _parse_iso_utc(s)
    return iso


def load_month_end_closes(
    db_path: Path,
    *,
    fx_path: Path | None = None,
    holdout_cutoff: str = HOLDOUT_CUTOFF_ISO,
) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]]]:
    """Load strict pre-holdout 1d closes into {instrument_id: {YYYY-MM: close_price}}.

    Returns (raw_closes_by_inst, bist_usd_closes_by_inst).
    """
    raw_best: dict[tuple[str, str], tuple[str, float]] = {}
    usd_best: dict[tuple[str, str], tuple[str, float]] = {}

    fx_dates, fx_rates = load_causal_fx_table(fx_path) if fx_path is not None else ([], [])
    has_fx = bool(fx_dates)

    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.execute(
            """
            SELECT instrument_id, open_ts, close_ts, close
            FROM market_bars
            WHERE timeframe = '1d'
              AND is_complete = 1
              AND open_ts < ?
              AND close_ts < ?
            """,
            (holdout_cutoff, holdout_cutoff),
        )
        for iid, open_ts_s, close_ts_s, close_val in cur:
            try:
                open_iso = _fast_utc_iso(str(open_ts_s))
                close_iso = _fast_utc_iso(str(close_ts_s))
                c_f = float(close_val)
            except (TypeError, ValueError):
                continue
            if open_iso >= holdout_cutoff or close_iso >= holdout_cutoff:
                continue
            if not math.isfinite(c_f) or c_f <= 0.0:
                continue

            iid_s = str(iid)
            ym = open_iso[:7]
            key = (iid_s, ym)
            prev = raw_best.get(key)
            if prev is None or open_iso >= prev[0]:
                raw_best[key] = (open_iso, c_f)

            if has_fx and iid_s.startswith("BIST:"):
                d_str = open_iso[:10]
                idx = bisect.bisect_right(fx_dates, d_str) - 1
                if idx >= 0:
                    fx = fx_rates[idx]
                    if fx > 0.0 and math.isfinite(fx):
                        usd_c = c_f / fx
                        prev_u = usd_best.get(key)
                        if prev_u is None or open_iso >= prev_u[0]:
                            usd_best[key] = (open_iso, usd_c)
    finally:
        conn.close()

    raw_closes: dict[str, dict[str, float]] = defaultdict(dict)
    for (iid_s, ym), (_, px) in sorted(raw_best.items()):
        raw_closes[iid_s][ym] = px

    bist_usd_closes: dict[str, dict[str, float]] = defaultdict(dict)
    for (iid_s, ym), (_, px) in sorted(usd_best.items()):
        bist_usd_closes[iid_s][ym] = px

    return dict(raw_closes), dict(bist_usd_closes)


def load_bh_monthly_returns(
    path: Path,
    *,
    holdout_cutoff_ym: str = DEFAULT_PORTFOLIO_END_YM,
) -> dict[str, dict[str, float]]:
    """Load equal-weight Buy-and-Hold monthly returns per market (strictly <= 2026-04)."""
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return {}

    root: dict[str, Any]
    if "markets" in raw and isinstance(raw["markets"], dict):
        root = raw["markets"]
    elif "monthly_returns" in raw and isinstance(raw["monthly_returns"], dict):
        root = raw["monthly_returns"]
    else:
        root = raw

    out: dict[str, dict[str, float]] = {}
    for mkt, payload in root.items():
        if not isinstance(payload, dict):
            continue
        series_raw = payload.get("monthly_returns", payload) if "monthly_returns" in payload else payload
        if not isinstance(series_raw, dict):
            continue
        cleaned: dict[str, float] = {}
        for ym, val in series_raw.items():
            ym_s = str(ym)
            if len(ym_s) != 7 or ym_s[4] != "-" or ym_s > holdout_cutoff_ym:
                continue
            f = _opt_finite_float(val)
            if f is not None:
                cleaned[ym_s] = f
        if cleaned:
            out[str(mkt)] = dict(sorted(cleaned.items()))
    return out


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


def _next_month_start_iso(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    m += 1
    if m > 12:
        m = 1
        y += 1
    return f"{y:04d}-{m:02d}-01T00:00:00Z"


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


def _compute_stop_pct(
    entry_price: float | None,
    initial_stop: float | None,
    direction: str,
) -> float | None:
    if entry_price is None or initial_stop is None:
        return None
    if not (math.isfinite(entry_price) and math.isfinite(initial_stop)):
        return None
    if entry_price <= 0.0:
        return None
    if direction == "short":
        stop_pct = (initial_stop - entry_price) / entry_price
    else:
        stop_pct = (entry_price - initial_stop) / entry_price
    return stop_pct if (math.isfinite(stop_pct) and stop_pct > 0.0) else None


def simulate_spot_portfolio(
    trades: Sequence[TradeRecord],
    *,
    month_end_closes: Mapping[str, Mapping[str, float]] | None = None,
    initial_equity: float = INITIAL_EQUITY,
    risk_pct: float = 0.01,
    max_concurrent_positions: int = 10,
    max_per_instrument: int = 1,
    already_sorted: bool = False,
    period_start_ym: str | None = None,
    period_end_ym: str | None = None,
    include_monthly_series: bool = False,
) -> dict[str, Any]:
    """Spot-realistic, zero-leverage, entry-locked-risk, true month-end MTM simulator."""
    if not trades:
        grid_months = _iter_months(period_start_ym, period_end_ym) if (period_start_ym and period_end_ym) else []
        monthly_returns = {ym: 0.0 for ym in grid_months}
        res: dict[str, Any] = {
            "total_input_trades": 0,
            "accepted_trades": 0,
            "rejected_same_instrument": 0,
            "rejected_capacity": 0,
            "rejected_cash_or_stop": 0,
            "cash_constrained_trades": 0,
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
            "start_ym": grid_months[0] if grid_months else period_start_ym,
            "end_ym": grid_months[-1] if grid_months else period_end_ym,
        }
        if include_monthly_series:
            res["_monthly_returns"] = monthly_returns
            res["_month_end_mtm_equity"] = {ym: float(initial_equity) for ym in grid_months}
        return res

    ordered = (
        trades
        if already_sorted
        else sorted(
            trades,
            key=lambda t: (t.entry_ts, t.decision_ts, t.instrument_id, t.strategy_id, t.exit_policy, t.timeframe),
        )
    )

    min_entry_ym = ordered[0].entry_ym
    max_entry_ym = ordered[-1].entry_ym
    max_exit_ym = max(t.exit_ym for t in ordered)

    start_ym = min(min_entry_ym, period_start_ym) if period_start_ym is not None else min_entry_ym
    end_ym = max(max_entry_ym, max_exit_ym, period_end_ym) if period_end_ym is not None else max(max_entry_ym, max_exit_ym)
    grid_months = _iter_months(start_ym, end_ym)

    cash = float(initial_equity)
    # Min-heap items: (exit_ts, entry_ts, decision_ts, instrument_id, seq_idx, OpenPosition)
    open_positions: list[tuple[str, str, str, str, int, OpenPosition]] = []
    open_instrument_counts: dict[str, int] = {}

    accepted_trades = 0
    rejected_same_instrument = 0
    rejected_capacity = 0
    rejected_cash_or_stop = 0
    cash_constrained_trades = 0
    wins = 0
    net_r_sum = 0.0
    pos_r_sum = 0.0
    neg_r_sum = 0.0

    def _close_position(pos: OpenPosition) -> None:
        nonlocal cash
        cnt = open_instrument_counts.get(pos.instrument_id, 0)
        if cnt <= 1:
            open_instrument_counts.pop(pos.instrument_id, None)
        else:
            open_instrument_counts[pos.instrument_id] = cnt - 1

        pnl = max(-pos.notional, pos.risk_dollars * pos.net_r)
        cash = max(0.0, cash + pos.notional + pnl)

    month_end_mtm_equity: dict[str, float] = {}
    trade_idx = 0
    n_trades = len(ordered)

    for ym in grid_months:
        cutoff_iso = _next_month_start_iso(ym)

        while trade_idx < n_trades and ordered[trade_idx].entry_ts < cutoff_iso:
            t = ordered[trade_idx]
            seq_idx = trade_idx
            trade_idx += 1

            while open_positions and open_positions[0][0] <= t.entry_ts:
                _, _, _, _, _, closed_pos = heapq.heappop(open_positions)
                _close_position(closed_pos)

            if open_instrument_counts.get(t.instrument_id, 0) >= max_per_instrument:
                rejected_same_instrument += 1
                continue
            if len(open_positions) >= max_concurrent_positions:
                rejected_capacity += 1
                continue

            stop_pct = _compute_stop_pct(t.entry_price, t.initial_stop, t.direction)
            if stop_pct is None or cash <= EPS:
                rejected_cash_or_stop += 1
                continue

            total_equity = cash + sum(item[5].notional for item in open_positions)
            target_risk_dollars = total_equity * risk_pct
            desired_notional = target_risk_dollars / stop_pct
            actual_notional = min(desired_notional, cash)
            if actual_notional <= EPS:
                rejected_cash_or_stop += 1
                continue

            if actual_notional + 1e-9 < desired_notional:
                cash_constrained_trades += 1

            risk_dollars = actual_notional * stop_pct
            entry_px = float(t.entry_price)  # type: ignore[arg-type]
            qty = actual_notional / entry_px
            cash = max(0.0, cash - actual_notional)

            accepted_trades += 1
            r = t.net_r
            if r > 0.0:
                wins += 1
                pos_r_sum += r
            elif r < 0.0:
                neg_r_sum += -r
            net_r_sum += r

            pos = OpenPosition(
                instrument_id=t.instrument_id,
                entry_ts=t.entry_ts,
                exit_ts=t.exit_ts,
                entry_price=entry_px,
                initial_stop=float(t.initial_stop),  # type: ignore[arg-type]
                direction=t.direction,
                qty=qty,
                notional=actual_notional,
                net_r=r,
                risk_dollars=risk_dollars,
                entry_ym=t.entry_ym,
                exit_ym=t.exit_ym,
            )
            open_instrument_counts[t.instrument_id] = open_instrument_counts.get(t.instrument_id, 0) + 1
            heapq.heappush(
                open_positions,
                (t.exit_ts, t.entry_ts, t.decision_ts, t.instrument_id, seq_idx, pos),
            )

        while open_positions and open_positions[0][0] < cutoff_iso:
            _, _, _, _, _, closed_pos = heapq.heappop(open_positions)
            _close_position(closed_pos)

        open_mtm_val = 0.0
        for _, _, _, _, _, pos in open_positions:
            px: float | None = None
            if month_end_closes is not None:
                inst_map = month_end_closes.get(pos.instrument_id)
                if inst_map is not None:
                    px = inst_map.get(ym)
            if px is not None and math.isfinite(px) and px > 0.0:
                if pos.direction == "short":
                    open_mtm_val += max(0.0, pos.notional + pos.qty * (pos.entry_price - px))
                else:
                    open_mtm_val += pos.qty * px
            else:
                open_mtm_val += pos.notional

        month_end_mtm_equity[ym] = max(0.0, cash + open_mtm_val)

    # Safety drain in case any trailing position remained (should already be empty)
    while open_positions:
        _, _, _, _, _, closed_pos = heapq.heappop(open_positions)
        _close_position(closed_pos)

    final_equity = max(0.0, cash)
    total_return_pct = ((final_equity / initial_equity) - 1.0) * 100.0 if initial_equity > 0.0 else 0.0

    monthly_returns: dict[str, float] = {}
    prev_eq = float(initial_equity)
    peak_eq = float(initial_equity)
    max_drawdown_pct = 0.0

    for ym in grid_months:
        cur_eq = month_end_mtm_equity[ym]
        ret = ((cur_eq / prev_eq) - 1.0) if prev_eq > 0.0 else 0.0
        monthly_returns[ym] = ret
        prev_eq = cur_eq
        if cur_eq > peak_eq:
            peak_eq = cur_eq
        if peak_eq > 0.0:
            dd_pct = ((peak_eq - cur_eq) / peak_eq) * 100.0
            if dd_pct > max_drawdown_pct:
                max_drawdown_pct = dd_pct

    m_vals = list(monthly_returns.values())
    if len(m_vals) >= 2:
        mean_m = sum(m_vals) / len(m_vals)
        var_m = sum((x - mean_m) ** 2 for x in m_vals) / (len(m_vals) - 1)
        std_m = math.sqrt(var_m)
        annualized_sharpe = (mean_m / std_m) * math.sqrt(12.0) if std_m > EPS else 0.0
    else:
        annualized_sharpe = 0.0

    cagr_pct: float | None
    if accepted_trades == 0:
        cagr_pct = 0.0
    elif final_equity <= 0.0:
        cagr_pct = -100.0
    elif len(grid_months) >= 1 and initial_equity > 0.0:
        years = len(grid_months) / 12.0
        ratio = final_equity / initial_equity
        try:
            val = (math.pow(ratio, 1.0 / years) - 1.0) * 100.0
            cagr_pct = val if math.isfinite(val) else None
        except OverflowError:
            cagr_pct = None
    else:
        cagr_pct = None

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
        "rejected_cash_or_stop": rejected_cash_or_stop,
        "cash_constrained_trades": cash_constrained_trades,
        "initial_equity": round(initial_equity, 2),
        "final_equity": round(final_equity, 2),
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
        out["_month_end_mtm_equity"] = month_end_mtm_equity
    return out


def _closes_for_market(
    market: str,
    raw_closes: Mapping[str, Mapping[str, float]] | None,
    bist_usd_closes: Mapping[str, Mapping[str, float]] | None,
) -> Mapping[str, Mapping[str, float]] | None:
    if market == BIST_USD_MARKET and bist_usd_closes is not None:
        return bist_usd_closes
    return raw_closes


def run_portfolio_grid(
    trades: Sequence[TradeRecord],
    *,
    raw_closes: Mapping[str, Mapping[str, float]] | None = None,
    bist_usd_closes: Mapping[str, Mapping[str, float]] | None = None,
    min_trades: int = 30,
    configs: Sequence[tuple[str, float, int, int]] = PORTFOLIO_CONFIGS,
    period_end_ym: str | None = DEFAULT_PORTFOLIO_END_YM,
) -> tuple[dict[str, Any], dict[tuple[str, str, str], dict[str, Any]]]:
    buckets: dict[tuple[str, str, str], list[TradeRecord]] = defaultdict(list)
    market_first_ym: dict[str, str] = {}
    market_last_ym: dict[str, str] = {}
    for t in trades:
        buckets[(t.market, t.strategy_id, t.exit_policy)].append(t)
        prev_first = market_first_ym.get(t.market)
        if prev_first is None or t.entry_ym < prev_first:
            market_first_ym[t.market] = t.entry_ym
        prev_last = market_last_ym.get(t.market)
        if prev_last is None or t.exit_ym > prev_last:
            market_last_ym[t.market] = t.exit_ym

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
            m_closes = _closes_for_market(market, raw_closes, bist_usd_closes)
            p_start = market_first_ym[market]
            p_end = max(period_end_ym, market_last_ym[market]) if period_end_ym is not None else market_last_ym[market]
            sim = simulate_spot_portfolio(
                sorted_buckets[k],
                month_end_closes=m_closes,
                initial_equity=INITIAL_EQUITY,
                risk_pct=risk_pct,
                max_concurrent_positions=max_pos,
                max_per_instrument=max_inst,
                already_sorted=True,
                period_start_ym=p_start,
                period_end_ym=p_end,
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


def _select_walk_forward_candidates(
    train_trades: Sequence[TradeRecord],
    *,
    min_train: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """Select Top-1 and Top-3 (strictly DISTINCT strategy_ids) on training trades."""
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
    top3_sel: list[dict[str, Any]] = []
    seen_strats: set[str] = set()
    for c in candidates:
        sid = c["strategy_id"]
        if sid in seen_strats:
            continue
        seen_strats.add(sid)
        top3_sel.append(c)
        if len(top3_sel) >= 3:
            break

    return top1_sel, top3_sel, len(candidates)


def _format_selected_meta(sel: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "strategy_id": c["strategy_id"],
            "exit_policy": c["exit_policy"],
            "n_train": c["n_train"],
            "train_exp_r": round(float(c["train_exp_r"]), 4),
            "train_win_rate": c["train_win_rate"],
            "train_profit_factor": c["train_profit_factor"],
        }
        for c in sel
    ]


def _evaluate_selection_oos(
    oos_trades: Sequence[TradeRecord],
    selected_keys: Sequence[tuple[str, str]],
    *,
    month_end_closes: Mapping[str, Mapping[str, float]] | None,
    period_start_ym: str,
    period_end_ym: str,
    risk_pct: float = 0.01,
    max_concurrent_positions: int = 10,
    max_per_instrument: int = 1,
) -> tuple[dict[str, Any], list[TradeRecord]]:
    key_set = set(selected_keys)
    filtered = [t for t in oos_trades if (t.strategy_id, t.exit_policy) in key_set] if key_set else []
    raw_metrics = compute_raw_trade_metrics(filtered)
    port_metrics = simulate_spot_portfolio(
        filtered,
        month_end_closes=month_end_closes,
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
    month_end_closes: Mapping[str, Mapping[str, float]] | None,
    wf_years: Sequence[int],
    risk_pct: float = 0.01,
    max_concurrent_positions: int = 10,
    max_per_instrument: int = 1,
) -> dict[str, Any]:
    raw_agg = compute_raw_trade_metrics(chained_trades)
    port_agg = simulate_spot_portfolio(
        chained_trades,
        month_end_closes=month_end_closes,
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


def build_frozen_wf_selections(
    trades_1x: Sequence[TradeRecord],
    *,
    wf_years: Sequence[int] = WF_OOS_YEARS,
    min_train: int = 30,
) -> dict[str, dict[int, dict[str, Any]]]:
    """Compute expanding WF Top-1 and distinct Top-3 selections strictly from 1x training trades."""
    by_market: dict[str, list[TradeRecord]] = defaultdict(list)
    for t in trades_1x:
        by_market[t.market].append(t)

    selections: dict[str, dict[int, dict[str, Any]]] = {}
    for market in sorted(by_market.keys()):
        m_trades = by_market[market]
        selections[market] = {}
        for year in wf_years:
            train_cutoff = f"{year}-01-01T00:00:00Z"
            train_trades = [t for t in m_trades if t.exit_ts < train_cutoff]
            top1_sel, top3_sel, n_qual = _select_walk_forward_candidates(
                train_trades,
                min_train=min_train,
            )
            selections[market][year] = {
                "train_cutoff_exclusive": train_cutoff,
                "n_train_trades_total": len(train_trades),
                "qualifying_combinations": n_qual,
                "top1_sel": _format_selected_meta(top1_sel),
                "top3_sel": _format_selected_meta(top3_sel),
                "top1_keys": [(c["strategy_id"], c["exit_policy"]) for c in top1_sel],
                "top3_keys": [(c["strategy_id"], c["exit_policy"]) for c in top3_sel],
            }
    return selections


def run_expanding_walk_forward(
    trades: Sequence[TradeRecord],
    *,
    raw_closes: Mapping[str, Mapping[str, float]] | None = None,
    bist_usd_closes: Mapping[str, Mapping[str, float]] | None = None,
    frozen_selections: Mapping[str, Mapping[int, Mapping[str, Any]]] | None = None,
    wf_years: Sequence[int] = WF_OOS_YEARS,
    min_train: int = 30,
    risk_pct: float = 0.01,
    max_concurrent_positions: int = 10,
    max_per_instrument: int = 1,
) -> dict[str, Any]:
    by_market: dict[str, list[TradeRecord]] = defaultdict(list)
    for t in trades:
        by_market[t.market].append(t)

    all_markets = sorted(set(by_market.keys()) | (set(frozen_selections.keys()) if frozen_selections else set()))
    markets_out: dict[str, Any] = {}

    for market in all_markets:
        m_trades = by_market.get(market, [])
        m_closes = _closes_for_market(market, raw_closes, bist_usd_closes)
        yearly_rows: list[dict[str, Any]] = []
        chained_top1: list[TradeRecord] = []
        chained_top3: list[TradeRecord] = []

        for year in wf_years:
            train_cutoff = f"{year}-01-01T00:00:00Z"
            oos_start = f"{year}-01-01T00:00:00Z"
            oos_end = f"{year + 1}-01-01T00:00:00Z"
            oos_trades = [t for t in m_trades if oos_start <= t.decision_ts < oos_end]

            frozen_yr = frozen_selections.get(market, {}).get(year) if frozen_selections is not None else None
            if frozen_yr is not None:
                top1_meta = list(frozen_yr["top1_sel"])
                top3_meta = list(frozen_yr["top3_sel"])
                top1_keys = list(frozen_yr["top1_keys"])
                top3_keys = list(frozen_yr["top3_keys"])
                n_train_total = int(frozen_yr["n_train_trades_total"])
                n_qual = int(frozen_yr["qualifying_combinations"])
            else:
                train_trades = [t for t in m_trades if t.exit_ts < train_cutoff]
                top1_sel, top3_sel, n_qual = _select_walk_forward_candidates(
                    train_trades,
                    min_train=min_train,
                )
                top1_meta = _format_selected_meta(top1_sel)
                top3_meta = _format_selected_meta(top3_sel)
                top1_keys = [(c["strategy_id"], c["exit_policy"]) for c in top1_sel]
                top3_keys = [(c["strategy_id"], c["exit_policy"]) for c in top3_sel]
                n_train_total = len(train_trades)

            p_start = f"{year}-01"
            p_end = f"{year}-12"
            eval_top1, oos_t1 = _evaluate_selection_oos(
                oos_trades,
                top1_keys,
                month_end_closes=m_closes,
                period_start_ym=p_start,
                period_end_ym=p_end,
                risk_pct=risk_pct,
                max_concurrent_positions=max_concurrent_positions,
                max_per_instrument=max_per_instrument,
            )
            eval_top3, oos_t3 = _evaluate_selection_oos(
                oos_trades,
                top3_keys,
                month_end_closes=m_closes,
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
                    "n_train_trades_total": n_train_total,
                    "n_oos_trades_total": len(oos_trades),
                    "qualifying_combinations": n_qual,
                    "top1": {
                        "selected": top1_meta,
                        **eval_top1,
                    },
                    "top3": {
                        "selected": top3_meta,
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
                    month_end_closes=m_closes,
                    wf_years=wf_years,
                    risk_pct=risk_pct,
                    max_concurrent_positions=max_concurrent_positions,
                    max_per_instrument=max_per_instrument,
                ),
                "top3": _aggregate_wf_mode(
                    yearly_rows,
                    chained_top3,
                    "top3",
                    month_end_closes=m_closes,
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
        "selection_rule": "frozen_1x_training_top1_and_3_distinct_strategies",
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
    idx_matrix: list[list[int]] | None = None,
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
    if idx_matrix is None:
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
            boot_num = math.sqrt(t_len) * boot_c_means
            boot_t = np.divide(boot_num, boot_c_stds, out=np.zeros_like(boot_num), where=(boot_c_stds > EPS))
        else:
            boot_t = np.zeros(n_boot, dtype=np.float64)
        sorted_means = sorted(float(x) for x in boot_means)
        exceedances = int(np.sum(boot_t >= t_obs))
    else:
        sorted_means = []
        exceedances = 0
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
                exceedances += 1
        sorted_means.sort()

    # Finite-sample p-value: (exceedances + 1) / (B + 1), never 0.0
    p_indiv = float(exceedances + 1) / float(n_boot + 1)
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
        "individual_boot_p_value": p_indiv,
    }


def run_excess_bootstrap_and_wrc(
    baseline_sims: Mapping[tuple[str, str, str], dict[str, Any]],
    *,
    bh_monthly_by_market: Mapping[str, Mapping[str, float]] | None = None,
    n_boot: int = 1000,
    block_size: int = 3,
    seed: int = 2026,
    top_k: int = 10,
) -> dict[str, Any]:
    """Excess-Return (Strategy MTM - Buy&Hold) CBB and White's Reality Check with (exceedances+1)/(B+1)."""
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
                "bh_benchmark_available": False,
                "common_grid_months": 0,
                "bh_mean_monthly_return_pct": None,
                "wrc_critical_95_t_stat": None,
                "wrc_critical_99_t_stat": None,
                "wrc_family_max_excess_t_obs": None,
                "wrc_family_p_value": None,
                "top_10": [],
            }
            continue

        grid_start = min(start_yms)
        grid_end = max(end_yms)
        bh_map = bh_monthly_by_market.get(market) if bh_monthly_by_market is not None else None
        bh_available = bool(bh_map)
        if bh_map:
            bh_months = sorted(bh_map.keys())
            grid_start = max(grid_start, bh_months[0])
            grid_end = min(grid_end, bh_months[-1])
        grid_months = _iter_months(grid_start, grid_end)

        if not grid_months:
            markets_out[market] = {
                "combinations_in_family": len(items),
                "bh_benchmark_available": bh_available,
                "common_grid_months": 0,
                "bh_mean_monthly_return_pct": None,
                "wrc_critical_95_t_stat": None,
                "wrc_critical_99_t_stat": None,
                "wrc_family_max_excess_t_obs": None,
                "wrc_family_p_value": None,
                "top_10": [],
            }
            continue

        t_len = len(grid_months)
        m_cnt = len(items)
        bh_vec = [float(bh_map.get(ym, 0.0)) if bh_map else 0.0 for ym in grid_months]
        bh_mean = sum(bh_vec) / t_len

        excess_rows: list[list[float]] = []
        raw_rows: list[list[float]] = []
        for _, sim in items:
            m_ret_map: dict[str, float] = sim.get("_monthly_returns", {})
            raw_r = [float(m_ret_map.get(ym, 0.0)) for ym in grid_months]
            raw_rows.append(raw_r)
            excess_rows.append([raw_r[i] - bh_vec[i] for i in range(t_len)])

        idx_matrix = _generate_cbb_index_matrix(t_len, n_boot, block_size, seed)

        if np is not None:
            mat = np.asarray(excess_rows, dtype=np.float64)  # (M, T)
            means = mat.mean(axis=1)
            if t_len >= 2:
                stds = mat.std(axis=1, ddof=1)
                obs_num = math.sqrt(t_len) * means
                t_obs_vec = np.divide(obs_num, stds, out=np.zeros_like(obs_num), where=(stds > EPS))
            else:
                t_obs_vec = np.zeros(m_cnt, dtype=np.float64)

            mat_null = mat - means[:, None]
            max_t_boot: list[float] = []
            for seq in idx_matrix:
                b_mat = mat_null[:, seq]
                b_mean = b_mat.mean(axis=1)
                if t_len >= 2:
                    b_std = b_mat.std(axis=1, ddof=1)
                    b_num = math.sqrt(t_len) * b_mean
                    b_t = np.divide(b_num, b_std, out=np.zeros_like(b_num), where=(b_std > EPS))
                    max_t_boot.append(float(np.max(b_t)))
                else:
                    max_t_boot.append(0.0)
            t_obs_list = [float(x) for x in t_obs_vec]
        else:
            t_obs_list = []
            mat_null_rows: list[list[float]] = []
            for row in excess_rows:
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
        family_exceed = sum(1 for x in max_t_boot if x >= family_max_t_obs)
        family_p_val = float(family_exceed + 1) / float(n_boot + 1)

        top10_rows: list[dict[str, Any]] = []
        for idx0, ((mkt, sid, ep), sim) in enumerate(items[:top_k]):
            rank_idx = idx0 + 1
            excess_series = excess_rows[idx0]
            raw_series = raw_rows[idx0]
            raw_mean = sum(raw_series) / t_len
            indiv_boot = _individual_block_bootstrap(
                excess_series,
                n_boot=n_boot,
                block_size=block_size,
                seed=seed,
                idx_matrix=idx_matrix,
            )
            t_obs_common = t_obs_list[idx0]
            row_exceed = sum(1 for x in max_t_boot if x >= t_obs_common)
            wrc_p_val = float(row_exceed + 1) / float(n_boot + 1)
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
                    "raw_mean_monthly_return_pct": round(raw_mean * 100.0, 4),
                    "bh_mean_monthly_return_pct": round(bh_mean * 100.0, 4),
                    "excess_mean_monthly_return_pct": indiv_boot["mean_monthly_return_pct"],
                    "excess_std_monthly_return_pct": indiv_boot["std_monthly_return_pct"],
                    "ci95_excess_mean_monthly_return_pct": indiv_boot["ci95_mean_monthly_return_pct"],
                    "excess_individual_t_stat": indiv_boot["individual_t_stat"],
                    "excess_individual_boot_p_value": indiv_boot["individual_boot_p_value"],
                    "common_grid_months": t_len,
                    "excess_common_grid_t_stat": round(t_obs_common, 4),
                    "excess_wrc_family_p_value": wrc_p_val,
                    "passes_excess_wrc_5pct": bool(wrc_p_val < 0.05),
                }
            )

        markets_out[market] = {
            "combinations_in_family": m_cnt,
            "bh_benchmark_available": bh_available,
            "common_grid_start_ym": grid_months[0],
            "common_grid_end_ym": grid_months[-1],
            "common_grid_months": t_len,
            "bh_mean_monthly_return_pct": round(bh_mean * 100.0, 4),
            "wrc_family_max_excess_t_obs": round(family_max_t_obs, 4),
            "wrc_family_p_value": family_p_val,
            "wrc_critical_95_t_stat": round(wrc_crit_95, 4) if wrc_crit_95 is not None else None,
            "wrc_critical_99_t_stat": round(wrc_crit_99, 4) if wrc_crit_99 is not None else None,
            "top_10": top10_rows,
        }

    return {
        "n_boot": n_boot,
        "block_size_months": block_size,
        "seed": seed,
        "p_value_formula": "(exceedances + 1) / (B + 1)",
        "bootstrap_type": "excess_over_bh_circular_block_bootstrap_studentized_max_t",
        "ranking_metric": "annualized_sharpe_mtm",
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


def render_summary_markdown(report: Mapping[str, Any]) -> str:
    lines: list[str] = [
        "# FAZ E8 — Spot-Gerçekçi Portföy (0x Kaldıraç, Gerçek Ay-Sonu MTM), Sabitlenmis Walk-Forward ve B&H-Üstü Excess WRC Özeti",
        "",
        f"- **Üretim (UTC):** `{report['generated_at_utc']}` | **Süre:** `{report['elapsed_seconds']} sn`",
        f"- **Holdout Kilidi:** `< {report['holdout_cutoff_utc']}` | **Başlangıç Sermayesi:** `{INITIAL_EQUITY:,.0f}`",
        "- **Portföy Kuralları:** `%100 Spot Nakit Tavanı (0x kaldıraç)`, `Girişte Kilitli Dolar Riski`, `Gerçek Ay-Sonu MTM MaxDD & Sharpe`",
    ]
    for sc_name, meta in report.get("inputs", {}).items():
        lines.append(
            f"- **Girdi `{sc_name}`:** `{meta.get('loaded', 0)}` işlem (holdout filtrelenen: `{meta.get('filtered_holdout', 0)}`)"
        )
    lines.append("")

    # Section 1: Portfolio Simulator Top 20 (next_open_1x baseline)
    psim = report.get("portfolio_simulator", {})
    p1x = psim.get("next_open_1x", {}).get("configs", {})
    p2x = psim.get("next_open_2x_cost", {}).get("configs", {})
    pd2x = psim.get("next_open_delay_2x", {}).get("configs", {})
    base_1x = p1x.get(BASELINE_CONFIG_NAME, {}).get("results", [])
    base_2x_map = {
        (r["market"], r["strategy_id"], r["exit_policy"]): r
        for r in p2x.get(BASELINE_CONFIG_NAME, {}).get("results", [])
    }
    base_d2x_map = {
        (r["market"], r["strategy_id"], r["exit_policy"]): r
        for r in pd2x.get(BASELINE_CONFIG_NAME, {}).get("results", [])
    }
    half_risk_map = {
        (r["market"], r["strategy_id"], r["exit_policy"]): r
        for r in p1x.get("risk_0.5pct_pos_10", {}).get("results", [])
    }

    lines.extend(
        [
            "## 1. Spot Portföy Simülatörü (Gerçek MTM) — En İyi 20 (`next_open_1x`, Risk %1.0, MaxPos 10, Spot Cap %100)",
            "",
            "| Piyasa | Strateji | Çıkış | Kabul | NakitKısıt | WR | ExpR | PF | Ret % | CAGR % | MTM MaxDD % | Sharpe | 2x CAGR % | Delay2x CAGR % | 0.5%R CAGR % |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    if base_1x:
        for r in base_1x[:20]:
            k = (r["market"], r["strategy_id"], r["exit_policy"])
            r2 = base_2x_map.get(k, {})
            rd2 = base_d2x_map.get(k, {})
            rh = half_risk_map.get(k, {})
            lines.append(
                f"| `{r['market']}` | `{r['strategy_id']}` | `{r['exit_policy']}` | {r['accepted_trades']} | "
                f"{r['cash_constrained_trades']} | {_fmt_pct_ratio(r['win_rate'])} | "
                f"{_fmt_md(r['expectancy_net_r'], 4, 'R')} | {_fmt_md(r['profit_factor'], 2)} | "
                f"{_fmt_md(r['total_return_pct'], 1, '%')} | {_fmt_md(r['cagr_pct'], 2, '%')} | "
                f"{_fmt_md(r['max_drawdown_pct'], 2, '%')} | {_fmt_md(r['annualized_sharpe'], 2)} | "
                f"{_fmt_md(r2.get('cagr_pct'), 2, '%')} | {_fmt_md(rd2.get('cagr_pct'), 2, '%')} | "
                f"{_fmt_md(rh.get('cagr_pct'), 2, '%')} |"
            )
    else:
        lines.append("| - | Yeterli işlem sayısına ulaşan kombinasyon yok | - | 0 | 0 | - | - | - | - | - | - | - | - | - | - |")

    # Section 2: Expanding Walk-Forward
    lines.extend(
        [
            "",
            "## 2. Sabitlenmiş Genişleyen Walk-Forward Doğrulama (OOS: 2019–2025, 1x Sabit Seçim + 3 Farklı Strateji)",
            "",
            "| Senaryo | Piyasa | Mod | Seçili Yıl | Pozitif Yıl | OOS N | OOS WR | OOS ExpR | OOS PF | Zincir Ret % | Zincir CAGR % | MTM MaxDD % | Zincir Sharpe |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    wf = report.get("walk_forward", {})
    for sc_name in ("next_open_1x", "next_open_2x_cost", "next_open_delay_2x", "bist_usd_1x"):
        if sc_name not in wf:
            continue
        mkts = wf[sc_name].get("markets", {})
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

    # Section 3: Excess-Return Block Bootstrap & WRC across scenarios
    wrc_all = report.get("excess_bootstrap_and_wrc", {})
    lines.extend(
        [
            "",
            "## 3. B&H-Üstü Excess-Return Blok-Bootstrap & White's Reality Check (`(exceedances+1)/(B+1)`)",
            "",
        ]
    )
    for sc_name in ("next_open_1x", "next_open_2x_cost", "next_open_delay_2x", "bist_usd_1x"):
        boot = wrc_all.get(sc_name)
        if not boot:
            continue
        lines.append(
            f"### Senaryo: `{sc_name}` (B={boot['n_boot']}, Blok={boot['block_size_months']} ay, Seed={boot['seed']})"
        )
        lines.append("")
        for mkt in sorted(boot.get("markets", {}).keys()):
            mboot = boot["markets"][mkt]
            lines.extend(
                [
                    f"#### Piyasa: `{mkt}` (Aile: `{mboot['combinations_in_family']}` | Ay: `{mboot['common_grid_months']}` | B&H Ort Aylık: `{_fmt_md(mboot['bh_mean_monthly_return_pct'], 2, '%')}` | WRC %95 t: `{_fmt_md(mboot['wrc_critical_95_t_stat'], 3)}` | Aile Excess WRC p: `{_fmt_md(mboot['wrc_family_p_value'], 4)}`)",
                    "",
                    "| Sıra | Strateji | Çıkış | Kabul | MTM Sharpe | MTM CAGR % | MTM MaxDD % | Ham Aylık % | Excess Ort % | Excess %95 GA | Excess t-stat | Excess WRC p |",
                    "| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |",
                ]
            )
            for row in mboot.get("top_10", []):
                ci = row["ci95_excess_mean_monthly_return_pct"]
                ci_str = f"[{_fmt_md(ci[0], 2, '%')}, {_fmt_md(ci[1], 2, '%')}]"
                lines.append(
                    f"| {row['rank']} | `{row['strategy_id']}` | `{row['exit_policy']}` | {row['accepted_trades']} | "
                    f"{_fmt_md(row['annualized_sharpe'], 2)} | {_fmt_md(row['cagr_pct'], 2, '%')} | "
                    f"{_fmt_md(row['max_drawdown_pct'], 2, '%')} | {_fmt_md(row['raw_mean_monthly_return_pct'], 2, '%')} | "
                    f"{_fmt_md(row['excess_mean_monthly_return_pct'], 2, '%')} | {ci_str} | "
                    f"{_fmt_md(row['excess_common_grid_t_stat'], 3)} | {_fmt_md(row['excess_wrc_family_p_value'], 4)} |"
                )
            lines.append("")

    return "\n".join(lines)


def run_self_test() -> dict[str, Any]:
    import tempfile

    # 1. Auditor #2's EXACT counterexample:
    #    Initial cash 100,000, risk_pct=0.01, overlapping Trade 1 (+2R, wide stop) & Trade 2 (-1R, wide stop)
    #    -> final equity MUST be EXACT 101,000.00 (NOT 100,980.00)!
    auditor2_trades = [
        _make_trade_record(
            {
                "decision_ts": "2018-01-04T00:00:00Z",
                "entry_ts": "2018-01-05T00:00:00Z",
                "exit_ts": "2018-01-20T00:00:00Z",
                "instrument_id": "SYN_A",
                "market": "SYN_MKT",
                "strategy_id": "S01A",
                "timeframe": "1d",
                "exit_policy": "EX-B",
                "entry_price": 100.0,
                "initial_stop": 80.0,  # 20% wide stop -> desired_notional = 5,000
                "net_r": 2.0,
            }
        ),
        _make_trade_record(
            {
                "decision_ts": "2018-01-09T00:00:00Z",
                "entry_ts": "2018-01-10T00:00:00Z",
                "exit_ts": "2018-01-25T00:00:00Z",
                "instrument_id": "SYN_B",
                "market": "SYN_MKT",
                "strategy_id": "S01A",
                "timeframe": "1d",
                "exit_policy": "EX-B",
                "entry_price": 100.0,
                "initial_stop": 80.0,  # 20% wide stop -> desired_notional = 5,000
                "net_r": -1.0,
            }
        ),
    ]
    sim_aud2 = simulate_spot_portfolio(
        [t for t in auditor2_trades if t is not None],
        initial_equity=100_000.0,
        risk_pct=0.01,
        max_concurrent_positions=10,
        max_per_instrument=1,
    )
    assert sim_aud2["accepted_trades"] == 2
    assert sim_aud2["cash_constrained_trades"] == 0
    assert sim_aud2["final_equity"] == 101_000.00, f"Expected exact 101000.00, got {sim_aud2['final_equity']}"

    # 2. 100% Spot Cash Cap + proportional risk_dollars scaling + cash==0 rejection
    #    Tight stop: entry=100, stop=99.5 -> stop_pct=0.005 (0.5%)
    #    desired_notional = 1,000 / 0.005 = 200,000 > cash (100,000) -> capped to 100,000!
    #    risk_dollars scales down to 100,000 * 0.005 = 500!
    #    Overlapping Trade 2 sees cash=0 -> rejected_cash_or_stop == 1!
    #    Trade 1 closes at +2R -> pnl = 500 * 2 = +1,000 -> final_equity = 101,000.00!
    spot_cap_trades = [
        _make_trade_record(
            {
                "decision_ts": "2018-03-01T00:00:00Z",
                "entry_ts": "2018-03-02T00:00:00Z",
                "exit_ts": "2018-03-20T00:00:00Z",
                "instrument_id": "SYN_TIGHT",
                "market": "SYN_MKT",
                "strategy_id": "S01A",
                "timeframe": "1d",
                "exit_policy": "EX-B",
                "entry_price": 100.0,
                "initial_stop": 99.5,
                "net_r": 2.0,
            }
        ),
        _make_trade_record(
            {
                "decision_ts": "2018-03-05T00:00:00Z",
                "entry_ts": "2018-03-06T00:00:00Z",
                "exit_ts": "2018-03-22T00:00:00Z",
                "instrument_id": "SYN_SECOND",
                "market": "SYN_MKT",
                "strategy_id": "S01A",
                "timeframe": "1d",
                "exit_policy": "EX-B",
                "entry_price": 50.0,
                "initial_stop": 45.0,
                "net_r": 3.0,
            }
        ),
    ]
    sim_cap = simulate_spot_portfolio(
        [t for t in spot_cap_trades if t is not None],
        initial_equity=100_000.0,
        risk_pct=0.01,
        max_concurrent_positions=10,
        max_per_instrument=1,
    )
    assert sim_cap["accepted_trades"] == 1
    assert sim_cap["rejected_cash_or_stop"] == 1
    assert sim_cap["cash_constrained_trades"] == 1
    assert sim_cap["final_equity"] == 101_000.00, f"Expected 101000.00, got {sim_cap['final_equity']}"

    # Also verify partial cash constraint when cash > 0 but cash < desired_notional:
    # Trade 1 takes 60,000 notional (stop=1/60 -> wait: 1000 / (1/60) = 60,000, cash left=40,000)
    # Trade 2 desires 80,000 (stop=0.0125), capped to 40,000 -> risk_dollars = 500 -> +2R yields +1,000!
    partial_cap_trades = [
        _make_trade_record(
            {
                "decision_ts": "2018-04-01T00:00:00Z",
                "entry_ts": "2018-04-02T00:00:00Z",
                "exit_ts": "2018-04-20T00:00:00Z",
                "instrument_id": "SYN_P1",
                "market": "SYN_MKT",
                "strategy_id": "S01A",
                "timeframe": "1d",
                "exit_policy": "EX-B",
                "entry_price": 60.0,
                "initial_stop": 59.0,  # stop_pct = 1/60 -> desired_notional = 60,000
                "net_r": 1.0,  # +1,000
            }
        ),
        _make_trade_record(
            {
                "decision_ts": "2018-04-03T00:00:00Z",
                "entry_ts": "2018-04-04T00:00:00Z",
                "exit_ts": "2018-04-22T00:00:00Z",
                "instrument_id": "SYN_P2",
                "market": "SYN_MKT",
                "strategy_id": "S01A",
                "timeframe": "1d",
                "exit_policy": "EX-B",
                "entry_price": 100.0,
                "initial_stop": 98.75,  # stop_pct = 0.0125 -> desired_notional = 80,000 > cash(40,000)
                "net_r": 2.0,  # scaled risk=500 -> +1,000
            }
        ),
    ]
    sim_pcap = simulate_spot_portfolio(
        [t for t in partial_cap_trades if t is not None],
        initial_equity=100_000.0,
        risk_pct=0.01,
    )
    assert sim_pcap["accepted_trades"] == 2
    assert sim_pcap["cash_constrained_trades"] == 1
    assert sim_pcap["final_equity"] == 102_000.00, sim_pcap["final_equity"]

    # 3. True Month-End MTM reflects unrealized drawdown on an open losing trade!
    #    Enter 2020-01-10 at 100.0, stop 80.0 -> notional=5,000, qty=50, cash=95,000.
    #    At 2020-01 month end, price drops to 60.0 -> MTM = 95,000 + 50*60 = 98,000 (-2.0% DD!).
    #    Exits 2020-02-15 at +1R -> final_equity = 101,000.00.
    mtm_trade = _make_trade_record(
        {
            "decision_ts": "2020-01-09T00:00:00Z",
            "entry_ts": "2020-01-10T00:00:00Z",
            "exit_ts": "2020-02-15T00:00:00Z",
            "instrument_id": "SYN_MTM",
            "market": "SYN_MKT",
            "strategy_id": "S01A",
            "timeframe": "1d",
            "exit_policy": "EX-B",
            "entry_price": 100.0,
            "initial_stop": 80.0,
            "net_r": 1.0,
        }
    )
    assert mtm_trade is not None
    mtm_closes = {"SYN_MTM": {"2020-01": 60.0, "2020-02": 120.0}}
    sim_mtm = simulate_spot_portfolio(
        [mtm_trade],
        month_end_closes=mtm_closes,
        initial_equity=100_000.0,
        risk_pct=0.01,
        include_monthly_series=True,
    )
    assert sim_mtm["final_equity"] == 101_000.00
    assert abs(sim_mtm["_monthly_returns"]["2020-01"] - (-0.02)) <= 1e-9, sim_mtm["_monthly_returns"]
    assert abs(sim_mtm["max_drawdown_pct"] - 2.0) <= 1e-4, sim_mtm["max_drawdown_pct"]

    # 4. Excess-Return WRC p-value is strictly >= 1 / (B + 1) (never 0.0), and excess subtracts B&H!
    fake_months = _iter_months("2020-01", "2023-12")
    # Strategy makes +2% every month with small deterministic wobble so std > 0
    strat_series_a = {ym: (0.02 + (0.002 if i % 2 == 0 else -0.001)) for i, ym in enumerate(fake_months)}
    strat_series_b = {ym: (0.005 + (0.001 if i % 3 == 0 else -0.001)) for i, ym in enumerate(fake_months)}
    bh_zero = {"SYN_MKT": {ym: 0.0 for ym in fake_months}}
    bh_match = {"SYN_MKT": dict(strat_series_a)}
    fake_sims = {
        ("SYN_MKT", "S01A", "EX-B"): {
            "accepted_trades": 50,
            "annualized_sharpe": 5.0,
            "cagr_pct": 25.0,
            "total_return_pct": 150.0,
            "max_drawdown_pct": 1.0,
            "calmar_ratio": 25.0,
            "start_ym": fake_months[0],
            "end_ym": fake_months[-1],
            "_monthly_returns": strat_series_a,
        },
        ("SYN_MKT", "S02A", "EX-D"): {
            "accepted_trades": 50,
            "annualized_sharpe": 2.0,
            "cagr_pct": 6.0,
            "total_return_pct": 25.0,
            "max_drawdown_pct": 2.0,
            "calmar_ratio": 3.0,
            "start_ym": fake_months[0],
            "end_ym": fake_months[-1],
            "_monthly_returns": strat_series_b,
        },
    }
    n_boot_test = 50
    wrc_res = run_excess_bootstrap_and_wrc(
        fake_sims,
        bh_monthly_by_market=bh_zero,
        n_boot=n_boot_test,
        block_size=3,
        seed=2026,
        top_k=10,
    )
    m_wrc = wrc_res["markets"]["SYN_MKT"]
    min_p = 1.0 / (n_boot_test + 1)
    assert m_wrc["wrc_family_p_value"] >= min_p and m_wrc["wrc_family_p_value"] > 0.0, m_wrc["wrc_family_p_value"]
    for row in m_wrc["top_10"]:
        assert row["excess_wrc_family_p_value"] >= min_p and row["excess_wrc_family_p_value"] > 0.0
        assert row["excess_individual_boot_p_value"] >= min_p and row["excess_individual_boot_p_value"] > 0.0

    # Verify subtracting identical B&H zeros out excess return and t-stat for S01A/EX-B
    wrc_match = run_excess_bootstrap_and_wrc(
        fake_sims,
        bh_monthly_by_market=bh_match,
        n_boot=n_boot_test,
        block_size=3,
        seed=2026,
        top_k=10,
    )
    row_s01a = next(r for r in wrc_match["markets"]["SYN_MKT"]["top_10"] if r["strategy_id"] == "S01A")
    assert abs(row_s01a["excess_mean_monthly_return_pct"]) <= 1e-9
    assert abs(row_s01a["excess_common_grid_t_stat"]) <= 1e-9

    # 5. Walk-Forward: 3 DISTINCT strategy_ids in Top-3 + Frozen 1x selection under 2x & delay_2x + no exit_ts leakage
    wf_1x_rows = [
        # 2018 training: S01A/EX-B (2.5R), S01A/EX-D (2.2R), S02A/EX-D (1.5R), S03A/EX-F (1.0R), S04A/EX-G (0.4R)
        {"decision_ts": "2018-02-01T00:00:00Z", "entry_ts": "2018-02-02T00:00:00Z", "exit_ts": "2018-02-10T00:00:00Z", "instrument_id": "A", "market": "SYN_MKT", "strategy_id": "S01A", "timeframe": "1d", "exit_policy": "EX-B", "entry_price": 100.0, "initial_stop": 90.0, "net_r": 2.5},
        {"decision_ts": "2018-03-01T00:00:00Z", "entry_ts": "2018-03-02T00:00:00Z", "exit_ts": "2018-03-10T00:00:00Z", "instrument_id": "B", "market": "SYN_MKT", "strategy_id": "S01A", "timeframe": "1d", "exit_policy": "EX-B", "entry_price": 100.0, "initial_stop": 90.0, "net_r": 2.5},
        {"decision_ts": "2018-02-01T00:00:00Z", "entry_ts": "2018-02-02T00:00:00Z", "exit_ts": "2018-02-10T00:00:00Z", "instrument_id": "A", "market": "SYN_MKT", "strategy_id": "S01A", "timeframe": "1d", "exit_policy": "EX-D", "entry_price": 100.0, "initial_stop": 90.0, "net_r": 2.2},
        {"decision_ts": "2018-03-01T00:00:00Z", "entry_ts": "2018-03-02T00:00:00Z", "exit_ts": "2018-03-10T00:00:00Z", "instrument_id": "B", "market": "SYN_MKT", "strategy_id": "S01A", "timeframe": "1d", "exit_policy": "EX-D", "entry_price": 100.0, "initial_stop": 90.0, "net_r": 2.2},
        {"decision_ts": "2018-04-01T00:00:00Z", "entry_ts": "2018-04-02T00:00:00Z", "exit_ts": "2018-04-10T00:00:00Z", "instrument_id": "C", "market": "SYN_MKT", "strategy_id": "S02A", "timeframe": "1d", "exit_policy": "EX-D", "entry_price": 100.0, "initial_stop": 90.0, "net_r": 1.5},
        {"decision_ts": "2018-05-01T00:00:00Z", "entry_ts": "2018-05-02T00:00:00Z", "exit_ts": "2018-05-10T00:00:00Z", "instrument_id": "D", "market": "SYN_MKT", "strategy_id": "S02A", "timeframe": "1d", "exit_policy": "EX-D", "entry_price": 100.0, "initial_stop": 90.0, "net_r": 1.5},
        {"decision_ts": "2018-06-01T00:00:00Z", "entry_ts": "2018-06-02T00:00:00Z", "exit_ts": "2018-06-10T00:00:00Z", "instrument_id": "E", "market": "SYN_MKT", "strategy_id": "S03A", "timeframe": "1d", "exit_policy": "EX-F", "entry_price": 100.0, "initial_stop": 90.0, "net_r": 1.0},
        {"decision_ts": "2018-07-01T00:00:00Z", "entry_ts": "2018-07-02T00:00:00Z", "exit_ts": "2018-07-10T00:00:00Z", "instrument_id": "F", "market": "SYN_MKT", "strategy_id": "S03A", "timeframe": "1d", "exit_policy": "EX-F", "entry_price": 100.0, "initial_stop": 90.0, "net_r": 1.0},
        # Boundary-crossing S04A trade exiting in 2019 -> MUST NOT leak into 2019 training!
        {"decision_ts": "2018-12-20T00:00:00Z", "entry_ts": "2018-12-21T00:00:00Z", "exit_ts": "2019-01-10T00:00:00Z", "instrument_id": "G", "market": "SYN_MKT", "strategy_id": "S04A", "timeframe": "1d", "exit_policy": "EX-G", "entry_price": 100.0, "initial_stop": 90.0, "net_r": 99.0},
        # 2019 OOS trades
        {"decision_ts": "2019-02-01T00:00:00Z", "entry_ts": "2019-02-02T00:00:00Z", "exit_ts": "2019-02-15T00:00:00Z", "instrument_id": "A", "market": "SYN_MKT", "strategy_id": "S01A", "timeframe": "1d", "exit_policy": "EX-B", "entry_price": 100.0, "initial_stop": 90.0, "net_r": 1.0},
        {"decision_ts": "2019-03-01T00:00:00Z", "entry_ts": "2019-03-02T00:00:00Z", "exit_ts": "2019-03-15T00:00:00Z", "instrument_id": "B", "market": "SYN_MKT", "strategy_id": "S02A", "timeframe": "1d", "exit_policy": "EX-D", "entry_price": 100.0, "initial_stop": 90.0, "net_r": 2.0},
        {"decision_ts": "2019-04-01T00:00:00Z", "entry_ts": "2019-04-02T00:00:00Z", "exit_ts": "2019-04-15T00:00:00Z", "instrument_id": "C", "market": "SYN_MKT", "strategy_id": "S04A", "timeframe": "1d", "exit_policy": "EX-G", "entry_price": 100.0, "initial_stop": 90.0, "net_r": -1.0},
    ]
    wf_1x = [t for r in wf_1x_rows if (t := _make_trade_record(r)) is not None]
    # In 2x, make S04A look artificially better on 2018 training AND give S01A/EX-B a lower OOS net_r=0.5
    wf_2x_rows = [dict(r) for r in wf_1x_rows]
    wf_2x_rows[0]["net_r"] = -5.0  # would drop S01A if re-selected on 2x!
    wf_2x_rows[1]["net_r"] = -5.0
    wf_2x_rows[9]["net_r"] = 0.5   # 2019 OOS 2x cost sensitivity
    wf_2x = [t for r in wf_2x_rows if (t := _make_trade_record(r)) is not None]

    frozen = build_frozen_wf_selections(wf_1x, wf_years=(2019,), min_train=2)
    wf_res_1x = run_expanding_walk_forward(wf_1x, frozen_selections=frozen, wf_years=(2019,), min_train=2)
    wf_res_2x = run_expanding_walk_forward(wf_2x, frozen_selections=frozen, wf_years=(2019,), min_train=2)

    y19_1x = wf_res_1x["markets"]["SYN_MKT"]["years"][0]
    y19_2x = wf_res_2x["markets"]["SYN_MKT"]["years"][0]
    t3_1x_pairs = [(s["strategy_id"], s["exit_policy"]) for s in y19_1x["top3"]["selected"]]
    t3_2x_pairs = [(s["strategy_id"], s["exit_policy"]) for s in y19_2x["top3"]["selected"]]
    assert t3_1x_pairs == [("S01A", "EX-B"), ("S02A", "EX-D"), ("S03A", "EX-F")], t3_1x_pairs
    assert len({s for s, _ in t3_1x_pairs}) == 3
    assert t3_2x_pairs == t3_1x_pairs, "2x WF must evaluate exact frozen 1x selections!"
    assert y19_2x["top1"]["selected"][0]["strategy_id"] == "S01A"
    assert abs(y19_2x["top1"]["raw"]["expectancy_net_r"] - 0.5) <= 1e-4

    # 6. Verify JSONL.GZ holdout lock & SQLite month-end close loader & Markdown rendering
    with tempfile.NamedTemporaryFile(suffix=".jsonl.gz") as tmp_gz:
        tmp_path = Path(tmp_gz.name)
        with gzip.open(tmp_path, "wt", encoding="utf-8") as fh:
            for t in wf_1x:
                fh.write(json.dumps({
                    "decision_ts": t.decision_ts, "entry_ts": t.entry_ts, "exit_ts": t.exit_ts,
                    "instrument_id": t.instrument_id, "market": t.market, "strategy_id": t.strategy_id,
                    "timeframe": t.timeframe, "exit_policy": t.exit_policy,
                    "entry_price": t.entry_price, "initial_stop": t.initial_stop, "net_r": t.net_r,
                }) + "\n")
            fh.write(json.dumps({
                "decision_ts": "2026-04-28T00:00:00Z", "entry_ts": "2026-04-29T00:00:00Z",
                "exit_ts": "2026-05-02T00:00:00Z", "instrument_id": "SYN_H", "market": "SYN_MKT",
                "strategy_id": "S01A", "timeframe": "1d", "exit_policy": "EX-B",
                "entry_price": 100.0, "initial_stop": 90.0, "net_r": 99.0,
            }) + "\n")
        loaded_gz, load_stats = load_trades_jsonl_gz(tmp_path, holdout_cutoff=HOLDOUT_CUTOFF_ISO)
        assert load_stats["loaded"] == len(wf_1x) and load_stats["filtered_holdout"] == 1
        assert len(loaded_gz) == len(wf_1x)

    if DEFAULT_DB_PATH.exists():
        raw_cl, bist_usd_cl = load_month_end_closes(
            DEFAULT_DB_PATH,
            fx_path=DEFAULT_USDTRY_PATH if DEFAULT_USDTRY_PATH.exists() else None,
            holdout_cutoff=HOLDOUT_CUTOFF_ISO,
        )
        assert len(raw_cl) > 0
        for iid_map in raw_cl.values():
            for ym in iid_map:
                assert ym < "2026-05", f"Holdout month leaked: {ym}"
        for iid_map in bist_usd_cl.values():
            for ym in iid_map:
                assert ym < "2026-05", f"Holdout USD month leaked: {ym}"

    grid_res, _ = run_portfolio_grid(wf_1x, min_trades=2, period_end_ym="2019-12")
    dummy_report = _to_jsonable(
        {
            "phase": "FAZ_E8_PORTFOLIO_AND_WALKFORWARD",
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "elapsed_seconds": 0.01,
            "holdout_cutoff_utc": HOLDOUT_CUTOFF_ISO,
            "inputs": {"next_open_1x": {"loaded": len(wf_1x), "filtered_holdout": 0}},
            "portfolio_simulator": {"next_open_1x": grid_res},
            "walk_forward": {"next_open_1x": wf_res_1x, "next_open_2x_cost": wf_res_2x},
            "excess_bootstrap_and_wrc": {"next_open_1x": wrc_res},
        }
    )
    json_text = json.dumps(dummy_report, indent=2, allow_nan=False)
    md_text = render_summary_markdown(dummy_report)
    assert len(json_text) > 100 and "WRC" in md_text

    return {
        "self_test": "PASS",
        "auditor2_final_equity": sim_aud2["final_equity"],
        "spot_cap_final_equity": sim_cap["final_equity"],
        "spot_cap_cash_constrained": sim_cap["cash_constrained_trades"],
        "spot_cap_rejected_cash_or_stop": sim_cap["rejected_cash_or_stop"],
        "partial_cap_final_equity": sim_pcap["final_equity"],
        "mtm_jan_ret": round(sim_mtm["_monthly_returns"]["2020-01"], 6),
        "mtm_max_dd_pct": sim_mtm["max_drawdown_pct"],
        "wrc_min_p_bound": round(min_p, 6),
        "wrc_family_p_value": round(m_wrc["wrc_family_p_value"], 6),
        "wf_top3_distinct_1x": [f"{s}/{e}" for s, e in t3_1x_pairs],
        "wf_top3_frozen_2x_match": t3_2x_pairs == t3_1x_pairs,
        "gz_holdout_filtered": load_stats["filtered_holdout"],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="FAZ E8 Spot-Realistic MTM Portfolio Simulator, Frozen Expanding Walk-Forward, and Excess-Return WRC."
    )
    parser.add_argument("--trades-1x", type=Path, default=DEFAULT_TRADES_1X)
    parser.add_argument("--trades-2x", type=Path, default=DEFAULT_TRADES_2X)
    parser.add_argument("--trades-delay-2x", type=Path, default=DEFAULT_TRADES_DELAY_2X)
    parser.add_argument("--trades-bist-usd", type=Path, default=DEFAULT_TRADES_BIST_USD)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--usdtry", type=Path, default=DEFAULT_USDTRY_PATH)
    parser.add_argument("--bh-monthly", type=Path, default=DEFAULT_BH_MONTHLY_PATH)
    parser.add_argument("--report-json", type=Path, default=DEFAULT_REPORT_JSON)
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD)
    parser.add_argument("--min-trades", type=int, default=30)
    parser.add_argument("--wf-min-train", type=int, default=30)
    parser.add_argument("--n-boot", type=int, default=1000)
    parser.add_argument("--block-size", type=int, default=3)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test and exit.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.self_test:
        res = run_self_test()
        print(json.dumps(res, indent=2), flush=True)
        return

    t0 = time.monotonic()

    raw_closes, bist_usd_closes = load_month_end_closes(
        args.db,
        fx_path=args.usdtry if args.usdtry.exists() else None,
        holdout_cutoff=HOLDOUT_CUTOFF_ISO,
    )
    bh_monthly = load_bh_monthly_returns(args.bh_monthly, holdout_cutoff_ym=DEFAULT_PORTFOLIO_END_YM)

    trades_by_scenario: dict[str, list[TradeRecord]] = {}
    inputs_meta: dict[str, dict[str, Any]] = {}

    for sc_name, path in (
        ("next_open_1x", args.trades_1x),
        ("next_open_2x_cost", args.trades_2x),
        ("next_open_delay_2x", args.trades_delay_2x),
    ):
        if path.exists():
            tr, st = load_trades_jsonl_gz(path, holdout_cutoff=HOLDOUT_CUTOFF_ISO)
            trades_by_scenario[sc_name] = tr
            inputs_meta[sc_name] = {"path": str(path), **st}

    # Resolve bist_usd_1x either from dedicated file or from bist_equity_usd rows inside next_open_1x
    if args.trades_bist_usd.exists():
        bist_usd_tr, bist_usd_st = load_trades_jsonl_gz(
            args.trades_bist_usd,
            holdout_cutoff=HOLDOUT_CUTOFF_ISO,
            force_market=BIST_USD_MARKET,
        )
        trades_by_scenario["bist_usd_1x"] = bist_usd_tr
        inputs_meta["bist_usd_1x"] = {"path": str(args.trades_bist_usd), **bist_usd_st}
    elif "next_open_1x" in trades_by_scenario:
        bist_usd_rows = [t for t in trades_by_scenario["next_open_1x"] if t.market == BIST_USD_MARKET]
        if bist_usd_rows:
            trades_by_scenario["bist_usd_1x"] = bist_usd_rows
            inputs_meta["bist_usd_1x"] = {
                "path": f"{args.trades_1x}#[market={BIST_USD_MARKET}]",
                "lines_read": len(bist_usd_rows),
                "loaded": len(bist_usd_rows),
                "filtered_holdout": 0,
                "filtered_invalid": 0,
            }

    if "next_open_1x" not in trades_by_scenario:
        raise FileNotFoundError(f"Missing required 1x trades file: {args.trades_1x}")

    portfolio_out: dict[str, Any] = {}
    wrc_out: dict[str, Any] = {}
    for sc_name, sc_trades in trades_by_scenario.items():
        grid_res, base_sims = run_portfolio_grid(
            sc_trades,
            raw_closes=raw_closes,
            bist_usd_closes=bist_usd_closes,
            min_trades=args.min_trades,
            period_end_ym=DEFAULT_PORTFOLIO_END_YM,
        )
        portfolio_out[sc_name] = grid_res
        wrc_out[sc_name] = run_excess_bootstrap_and_wrc(
            base_sims,
            bh_monthly_by_market=bh_monthly,
            n_boot=args.n_boot,
            block_size=args.block_size,
            seed=args.seed,
            top_k=10,
        )

    # Expanding Walk-Forward: build frozen 1x selections (including bist_equity_usd if present)
    wf_1x_source = list(trades_by_scenario["next_open_1x"])
    if "bist_usd_1x" in trades_by_scenario and not any(t.market == BIST_USD_MARKET for t in wf_1x_source):
        wf_1x_source.extend(trades_by_scenario["bist_usd_1x"])
    frozen_selections = build_frozen_wf_selections(
        wf_1x_source,
        wf_years=WF_OOS_YEARS,
        min_train=args.wf_min_train,
    )

    wf_out: dict[str, Any] = {}
    for sc_name in ("next_open_1x", "next_open_2x_cost", "next_open_delay_2x", "bist_usd_1x"):
        if sc_name not in trades_by_scenario:
            continue
        sc_wf_trades = trades_by_scenario[sc_name]
        sc_markets = {t.market for t in sc_wf_trades}
        sc_frozen = {m: frozen_selections[m] for m in sc_markets if m in frozen_selections}
        wf_out[sc_name] = run_expanding_walk_forward(
            sc_wf_trades,
            raw_closes=raw_closes,
            bist_usd_closes=bist_usd_closes,
            frozen_selections=sc_frozen,
            wf_years=WF_OOS_YEARS,
            min_train=args.wf_min_train,
        )

    elapsed = round(time.monotonic() - t0, 3)
    report = _to_jsonable(
        {
            "phase": "FAZ_E8_PORTFOLIO_AND_WALKFORWARD",
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "elapsed_seconds": elapsed,
            "holdout_cutoff_utc": HOLDOUT_CUTOFF_ISO,
            "month_end_closes_instruments": len(raw_closes),
            "bist_usd_closes_instruments": len(bist_usd_closes),
            "bh_markets_loaded": sorted(bh_monthly.keys()),
            "inputs": inputs_meta,
            "portfolio_simulator": portfolio_out,
            "walk_forward": wf_out,
            "excess_bootstrap_and_wrc": wrc_out,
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
        f"FAZ E8 PORTFOLIO + WF COMPLETE in {elapsed}s | "
        f"1x_trades={inputs_meta['next_open_1x']['loaded']} | "
        f"scenarios={list(trades_by_scenario.keys())}",
        flush=True,
    )


if __name__ == "__main__":
    main()
