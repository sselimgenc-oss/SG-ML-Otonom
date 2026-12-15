#!/usr/bin/env python3
from __future__ import annotations

import argparse
import bisect
import dataclasses
import gzip
import hashlib
import json
import math
import os
import pickle
import random
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
_SRC_DIR = _SCRIPTS_DIR.parent / "src"
for _p in (str(_SRC_DIR), str(_SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from faz_e5_candidate_research import (  # noqa: E402
    CANDIDATE_STRATEGIES,
    MARKET_COSTS,
    classify_market_key,
    scan_instrument_timeframe,
)
from faz_e7_audited_backtest import (  # noqa: E402
    ALL_32_STRATEGIES,
    CORE_8_STRATEGIES,
    ERA1_END,
    ERA1_START,
    ERA2_END,
    ERA2_START,
    EXIT_POLICIES,
    FORWARD_BARS_LIMIT,
    HISTORY_START,
    MARKET_COSTS_2X,
    MIN_ERA_CLOSED,
    TIMEFRAME_PAIRS,
    _CachedFrozen8Engine,
    _is_dual_era_winner,
    build_forward_filled_pivot_series,
    scan_core8_long_signals,
    summarize_chronological_trades,
)
from trader_engine.instruments import load_universe_config  # noqa: E402
from trader_engine.marketdata.adapter import (  # noqa: E402
    SWING_HOLDOUT_START,
    MarketBar,
    SQLiteBarMarketDataAdapter,
)
from trader_engine.swing import (  # noqa: E402
    SwingCostProfile,
    evaluate_swing_trade_after_costs,
)
from trader_engine.swing.indicators import ema, is_finite_num, wilder_atr  # noqa: E402
from trader_engine.swing.strategies import FROZEN_8_SPECS  # noqa: E402

DEFAULT_UNIVERSE_PATH = Path("trader/config/universe.production.json")
DEFAULT_LONG_DB_PATH = Path("trader/var/faz_d_long_bars.sqlite")
DEFAULT_USDTRY_PATH = Path("/tmp/usdtry_daily.json")
DEFAULT_REPORT_JSON = Path("trader/docs/devir/FAZ_E8_CONTROLS_REPORT.json")
DEFAULT_REPORT_MD = Path("trader/docs/devir/FAZ_E8_CONTROLS_SUMMARY.md")
DEFAULT_BH_MONTHLY_JSON = Path("/tmp/e8_bh_monthly.json")
DEFAULT_BIST_USD_TRADES_1X = Path("/tmp/e8_trades_bist_usd_1x.jsonl.gz")
DEFAULT_BIST_USD_TRADES_2X = Path("/tmp/e8_trades_bist_usd_2x.jsonl.gz")
DEFAULT_CKPT_ROOT = Path("/tmp/faz_e8_ctrl_ckpt")

MIN_RISK_ATR_MULT = 0.25
OUTLIER_NET_R_THRESHOLD = 20.0
BH_START_YM = "2015-01"
BH_END_YM = "2026-04"

CRYPTO_COMMON_7: tuple[str, ...] = (
    "BINANCE:BTCUSDT:SPOT",
    "BINANCE:ETHUSDT:SPOT",
    "BINANCE:BNBUSDT:SPOT",
    "BINANCE:LTCUSDT:SPOT",
    "BINANCE:ADAUSDT:SPOT",
    "BINANCE:XRPUSDT:SPOT",
    "BINANCE:XLMUSDT:SPOT",
)

PLACEBO_REPLICATIONS = 100
PLACEBO_TRADES_PER_ERA = 300
PLACEBO_SEED = 2026
PLACEBO_MODES: tuple[str, ...] = ("unfiltered_random", "htf_trend_random")
BIST_ELIGIBLE_STRATEGIES: tuple[str, ...] = tuple(
    s for s in CORE_8_STRATEGIES if "1d" in FROZEN_8_SPECS[s].trigger_tfs
) + CANDIDATE_STRATEGIES


def _fmt_ts(dt: Any) -> str:
    if isinstance(dt, datetime):
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(dt)


def _to_jsonable(obj: Any) -> Any:
    if obj is None or isinstance(obj, (str, bool, int)):
        return obj
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, datetime):
        return _fmt_ts(obj)
    if isinstance(obj, Enum):
        return obj.value
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return _to_jsonable(dataclasses.asdict(obj))
    if isinstance(obj, dict):
        return {str(k): _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_to_jsonable(v) for v in obj]
    return str(obj)


def _iter_instruments(universe: Any) -> list[Any]:
    insts = universe.instruments
    return list(insts.values()) if isinstance(insts, dict) else list(insts)


def _iter_months(start_ym: str, end_ym: str) -> list[str]:
    sy, sm = int(start_ym[:4]), int(start_ym[5:7])
    ey, em = int(end_ym[:4]), int(end_ym[5:7])
    out: list[str] = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def _prev_ym(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    if m == 1:
        return f"{y - 1:04d}-12"
    return f"{y:04d}-{m - 1:02d}"


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return float(s[0])
    pos = (q / 100.0) * (len(s) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(s[lo])
    frac = pos - lo
    return float(s[lo] + frac * (s[hi] - s[lo]))


def _compute_trimmed_1pct_and_outliers(net_rs: list[float]) -> tuple[float | None, int]:
    n = len(net_rs)
    if n == 0:
        return None, 0
    n_outliers = sum(1 for r in net_rs if r > OUTLIER_NET_R_THRESHOLD)
    rs_sorted = sorted(net_rs)
    k = int(math.floor(0.01 * n))
    trimmed = rs_sorted[k : n - k] if (2 * k < n) else rs_sorted
    trimmed_mean = round(sum(trimmed) / len(trimmed), 4)
    return trimmed_mean, n_outliers


def _summarize_chronological_e8(
    trades: list[tuple[str, str, str, float, bool]],
) -> dict[str, Any]:
    base = summarize_chronological_trades(trades)
    net_rs = [float(t[3]) for t in trades]
    trimmed_1pct, n_outliers = _compute_trimmed_1pct_and_outliers(net_rs)
    base["trimmed_1pct_exp_r"] = trimmed_1pct
    base["n_outliers_gt_20r"] = n_outliers
    return base


def _compute_equal_era_metric(e1_val: Any, e2_val: Any) -> float | None:
    if e1_val is None or e2_val is None:
        return None
    return round(0.5 * (float(e1_val) + float(e2_val)), 4)


def _load_strict_pre_holdout_bars(
    db: SQLiteBarMarketDataAdapter,
    instrument_id: str,
    tf: str,
) -> list[MarketBar]:
    end_read = SWING_HOLDOUT_START - timedelta(seconds=1)
    bars = db.read_history(instrument_id, tf, HISTORY_START, end_read)
    return [
        b
        for b in bars
        if b.open_ts < SWING_HOLDOUT_START and b.close_ts < SWING_HOLDOUT_START
    ]


def _load_causal_fx_table(fx_path: Path) -> tuple[list[str], list[float]]:
    raw = json.loads(fx_path.read_text(encoding="utf-8"))
    items = sorted(
        (str(k), float(v))
        for k, v in raw.items()
        if str(k) < "2026-05-01" and v is not None and math.isfinite(float(v)) and float(v) > 0.0
    )
    return [k for k, _ in items], [v for _, v in items]


def _convert_bars_to_usd(
    bars: list[MarketBar],
    fx_dates: list[str],
    fx_rates: list[float],
) -> list[MarketBar]:
    out: list[MarketBar] = []
    for b in bars:
        d_str = b.open_ts.astimezone(timezone.utc).strftime("%Y-%m-%d")
        idx = bisect.bisect_right(fx_dates, d_str) - 1
        if idx < 0:
            continue
        fx = fx_rates[idx]
        if fx <= 0.0 or not math.isfinite(fx):
            continue
        out.append(
            dataclasses.replace(
                b,
                open=b.open / fx,
                high=b.high / fx,
                low=b.low / fx,
                close=b.close / fx,
                currency="USD",
            )
        )
    return out


def _eval_signals_next_open_e8(
    signals: list[dict[str, Any]],
    ltf_bars: list[MarketBar],
    atr14: list[float],
    hl_series: list[float | None],
    lh_series: list[float | None],
    cost_profiles: dict[str, SwingCostProfile],
    *,
    market_label: str,
    exit_policies: tuple[str, ...] = EXIT_POLICIES,
    collect_trade_exports: bool = False,
) -> tuple[
    dict[str, int],
    dict[str, list[tuple[str, str, str, str, str, str, str, float, bool]]],
    dict[str, list[dict[str, Any]]],
]:
    """Evaluate signals under E8 rules:
    - Mandatory min risk distance: next_open - initial_stop >= 0.25 * entry_atr
    - Bar-by-bar atr14_series passed to evaluate_swing_trade_after_costs(..., force_close_at_end=True, atr14_series=atr_slice)
    """
    skip_counts = {
        "skipped_no_future": 0,
        "skipped_invalid": 0,
        "skipped_gap_below_stop": 0,
        "skipped_min_risk_floor": 0,
        "evaluated_signals": 0,
    }
    records_by_profile: dict[str, list[tuple[str, str, str, str, str, str, str, float, bool]]] = {
        pname: [] for pname in cost_profiles
    }
    exports_by_profile: dict[str, list[dict[str, Any]]] = {
        pname: [] for pname in cost_profiles
    }

    for sig in signals:
        ts: datetime = sig["decision_ts"]
        if ts < ERA1_START or ts >= ERA2_END:
            continue
        t_idx = int(sig["bar_index"])
        win_start = t_idx + 1
        fut = [
            b
            for b in ltf_bars[win_start : win_start + FORWARD_BARS_LIMIT]
            if b.close_ts < SWING_HOLDOUT_START
        ]
        if not fut:
            skip_counts["skipped_no_future"] += 1
            continue

        next_open = float(fut[0].open)
        init_stop = float(sig["initial_stop"])
        entry_atr = float(sig["entry_atr"])
        if (
            not is_finite_num(next_open)
            or not is_finite_num(init_stop)
            or not is_finite_num(entry_atr)
            or entry_atr <= 0.0
        ):
            skip_counts["skipped_invalid"] += 1
            continue
        if next_open <= init_stop:
            skip_counts["skipped_gap_below_stop"] += 1
            continue
        if (next_open - init_stop) < MIN_RISK_ATR_MULT * entry_atr:
            skip_counts["skipped_min_risk_floor"] += 1
            continue

        skip_counts["evaluated_signals"] += 1
        hls_slice = hl_series[win_start : win_start + len(fut)]
        lhs_slice = lh_series[win_start : win_start + len(fut)]
        atr_slice = atr14[win_start : win_start + len(fut)]
        decision_ts_iso = _fmt_ts(ts)
        entry_ts_iso = _fmt_ts(fut[0].open_ts)
        era = "ERA1" if ts < ERA1_END else "ERA2"
        strat_id = str(sig["strategy_id"])
        tf_str = str(sig["timeframe"])
        iid = str(sig["instrument_id"])

        for pname, cost in cost_profiles.items():
            for exit_policy in exit_policies:
                res = evaluate_swing_trade_after_costs(
                    signal_id=sig["signal_id"],
                    instrument_id=iid,
                    strategy_id=strat_id,
                    timeframe=tf_str,
                    exit_policy=exit_policy,
                    direction="long",
                    entry_price=next_open,
                    initial_stop=init_stop,
                    entry_atr=entry_atr,
                    future_bars=fut,
                    cost=cost,
                    allow_holdout=False,
                    atr14_series=atr_slice,
                    confirmed_hls=hls_slice,
                    confirmed_lhs=lhs_slice,
                    force_close_at_end=True,
                )
                if not res.closed or res.bars_held <= 0:
                    continue
                exit_dt = fut[res.bars_held - 1].close_ts
                if exit_dt >= SWING_HOLDOUT_START:
                    continue
                exit_ts_iso = _fmt_ts(exit_dt)
                is_mtm = res.exit_reason == "forced_mtm_end"
                records_by_profile[pname].append(
                    (
                        era,
                        strat_id,
                        exit_policy,
                        exit_ts_iso,
                        decision_ts_iso,
                        iid,
                        tf_str,
                        float(res.net_r),
                        is_mtm,
                    )
                )
                if collect_trade_exports:
                    exports_by_profile[pname].append(
                        {
                            "decision_ts": decision_ts_iso,
                            "entry_ts": entry_ts_iso,
                            "exit_ts": exit_ts_iso,
                            "instrument_id": iid,
                            "market": market_label,
                            "strategy_id": strat_id,
                            "timeframe": tf_str,
                            "exit_policy": exit_policy,
                            "entry_price": float(next_open),
                            "initial_stop": float(init_stop),
                            "net_r": float(res.net_r),
                            "gross_r": float(res.gross_r),
                            "cost_r": float(res.cost_r),
                            "bars_held": int(res.bars_held),
                            "exit_reason": str(res.exit_reason),
                            "era": era,
                        }
                    )

    return skip_counts, records_by_profile, exports_by_profile


# =============================================================================
# TEST 1A: EQUAL-WEIGHT BUY & HOLD BENCHMARKS + MONTHLY RETURN SERIES
# =============================================================================


def compute_buy_and_hold_benchmarks(
    instruments: list[Any],
    db: SQLiteBarMarketDataAdapter,
    fx_dates: list[str],
    fx_rates: list[float],
) -> tuple[dict[str, Any], dict[str, dict[str, float]]]:
    periods = (
        ("era1_2015_2020", ERA1_START, ERA1_END),
        ("era2_2020_2026", ERA2_START, ERA2_END),
        ("all_2015_2026", ERA1_START, ERA2_END),
    )
    market_bars_1d: dict[str, list[tuple[str, list[MarketBar]]]] = {
        mk: [] for mk in sorted(MARKET_COSTS.keys())
    }
    bist_usd_bars_1d: list[tuple[str, list[MarketBar]]] = []

    for meta in instruments:
        mk = classify_market_key(meta)
        bars_1d = _load_strict_pre_holdout_bars(db, meta.instrument_id, "1d")
        if bars_1d:
            market_bars_1d[mk].append((meta.instrument_id, bars_1d))
            if mk == "bist_equity":
                usd_1d = _convert_bars_to_usd(bars_1d, fx_dates, fx_rates)
                if usd_1d:
                    bist_usd_bars_1d.append((meta.instrument_id, usd_1d))

    ordered_markets = ("bist_equity", "bist_equity_usd", "us_equity", "crypto", "commodity_spot")
    all_series: dict[str, list[tuple[str, list[MarketBar]]]] = {
        "bist_equity": market_bars_1d["bist_equity"],
        "bist_equity_usd": bist_usd_bars_1d,
        "us_equity": market_bars_1d["us_equity"],
        "crypto": market_bars_1d["crypto"],
        "commodity_spot": market_bars_1d["commodity_spot"],
    }

    months_grid = _iter_months(BH_START_YM, BH_END_YM)
    bh_monthly: dict[str, dict[str, float]] = {}
    out: dict[str, Any] = {}

    for mk in ordered_markets:
        inst_series = all_series[mk]
        mk_res: dict[str, Any] = {}
        for p_name, p_start, p_end in periods:
            era_years = (p_end - p_start).total_seconds() / (365.25 * 86400.0)
            rets: list[float] = []
            inst_cagrs: list[float] = []
            spans: list[float] = []
            for _, bars in inst_series:
                sub = [b for b in bars if p_start <= b.close_ts < p_end]
                if len(sub) < 2:
                    continue
                p0 = float(sub[0].open)
                p1 = float(sub[-1].close)
                if p0 <= 0.0 or p1 <= 0.0:
                    continue
                ret = (p1 / p0) - 1.0
                yrs = (sub[-1].close_ts - sub[0].open_ts).total_seconds() / (365.25 * 86400.0)
                if yrs <= 0.0:
                    continue
                rets.append(ret)
                spans.append(yrs)
                if 1.0 + ret > 0.0:
                    inst_cagrs.append((1.0 + ret) ** (1.0 / yrs) - 1.0)
            if not rets:
                mk_res[p_name] = {
                    "n_instruments": 0,
                    "equal_weight_total_return_pct": None,
                    "equal_weight_annualized_return_pct": None,
                    "portfolio_era_span_annualized_return_pct": None,
                    "mean_inst_annualized_return_pct": None,
                    "median_total_return_pct": None,
                    "avg_active_years": 0.0,
                }
                continue
            mean_ret = sum(rets) / len(rets)
            avg_yrs = sum(spans) / len(spans)
            ew_ann_avg_span = (
                ((1.0 + mean_ret) ** (1.0 / avg_yrs) - 1.0)
                if (1.0 + mean_ret > 0.0 and avg_yrs > 0.0)
                else None
            )
            ew_ann_era_span = (
                ((1.0 + mean_ret) ** (1.0 / era_years) - 1.0)
                if (1.0 + mean_ret > 0.0 and era_years > 0.0)
                else None
            )
            mk_res[p_name] = {
                "n_instruments": len(rets),
                "equal_weight_total_return_pct": round(100.0 * mean_ret, 2),
                "equal_weight_annualized_return_pct": round(100.0 * ew_ann_avg_span, 2) if ew_ann_avg_span is not None else None,
                "portfolio_era_span_annualized_return_pct": round(100.0 * ew_ann_era_span, 2) if ew_ann_era_span is not None else None,
                "mean_inst_annualized_return_pct": round(100.0 * (sum(inst_cagrs) / len(inst_cagrs)), 2) if inst_cagrs else None,
                "median_total_return_pct": round(100.0 * statistics.median(rets), 2),
                "avg_active_years": round(avg_yrs, 2),
            }

        # Monthly equal-weight simple returns (2015-01 .. 2026-04) using strictly < 2026-05-01 month-end closes
        inst_month_closes: list[dict[str, float]] = []
        for _, bars in inst_series:
            mc: dict[str, float] = {}
            for b in bars:
                if b.open_ts >= SWING_HOLDOUT_START or b.close_ts >= SWING_HOLDOUT_START:
                    continue
                if not is_finite_num(b.close) or float(b.close) <= 0.0:
                    continue
                ym = b.open_ts.astimezone(timezone.utc).strftime("%Y-%m")
                mc[ym] = float(b.close)
            if mc:
                inst_month_closes.append(mc)

        monthly_map: dict[str, float] = {}
        active_months = 0
        cum_equity = 1.0
        for ym in months_grid:
            pym = _prev_ym(ym)
            m_rets: list[float] = []
            for mc in inst_month_closes:
                c_prev = mc.get(pym)
                c_cur = mc.get(ym)
                if c_prev is not None and c_cur is not None and c_prev > 0.0:
                    m_rets.append((c_cur / c_prev) - 1.0)
            if m_rets:
                ew_m = sum(m_rets) / len(m_rets)
                monthly_map[ym] = round(ew_m, 10)
                active_months += 1
                cum_equity *= (1.0 + ew_m)
            else:
                monthly_map[ym] = 0.0

        bh_monthly[mk] = monthly_map
        mk_res["monthly_series_summary"] = {
            "start_ym": BH_START_YM,
            "end_ym": BH_END_YM,
            "total_months": len(months_grid),
            "active_months": active_months,
            "compounded_total_return_pct": round((cum_equity - 1.0) * 100.0, 2),
        }
        out[mk] = mk_res

    return out, bh_monthly


# =============================================================================
# TEST 1B: RANDOM-ENTRY MONTE CARLO PLACEBO (E8: atr14_series + min_risk >= 0.25 ATR + equal_era_p95)
# =============================================================================


def _run_placebo_for_market(args_tuple: tuple[str, list[Any], str, int]) -> tuple[str, dict[str, Any]]:
    market_key, inst_metas, db_path_str, m_idx = args_tuple
    db = SQLiteBarMarketDataAdapter(Path(db_path_str), enforce_holdout_lock=True)
    cost = MARKET_COSTS[market_key]

    series_store: dict[tuple[str, str], tuple[list[MarketBar], list[float], list[float | None], list[float | None]]] = {}
    pools: dict[tuple[str, str], list[tuple[str, str, int]]] = {
        (mode, era): [] for mode in PLACEBO_MODES for era in ("era1", "era2")
    }

    try:
        for meta in inst_metas:
            iid = meta.instrument_id
            tf_cache = {tf: _load_strict_pre_holdout_bars(db, iid, tf) for tf in ("4h", "1d", "1w")}
            for ltf, htf in TIMEFRAME_PAIRS:
                ltf_bars = tf_cache[ltf]
                htf_bars = tf_cache[htf]
                if len(ltf_bars) < 205 or len(htf_bars) < 52:
                    continue
                highs = [b.high for b in ltf_bars]
                lows = [b.low for b in ltf_bars]
                closes = [b.close for b in ltf_bars]
                atr14 = wilder_atr(highs, lows, closes, 14)
                hl_series, lh_series = build_forward_filled_pivot_series(highs, lows, n=3)
                series_store[(iid, ltf)] = (ltf_bars, atr14, hl_series, lh_series)

                htf_closes = [b.close for b in htf_bars]
                htf_close_ts = [b.close_ts for b in htf_bars]
                htf_ema20 = ema(htf_closes, 20)
                htf_ema50 = ema(htf_closes, 50)

                n = len(ltf_bars)
                for t in range(200, n - 1):
                    bar = ltf_bars[t]
                    cts = bar.close_ts
                    if cts < ERA1_START or cts >= ERA2_END or cts >= SWING_HOLDOUT_START:
                        continue
                    a_t = atr14[t]
                    if not is_finite_num(a_t) or float(a_t) <= 0.0:
                        continue
                    next_bar = ltf_bars[t + 1]
                    if next_bar.close_ts >= SWING_HOLDOUT_START:
                        continue
                    next_open = float(next_bar.open)
                    init_stop = next_open - 1.5 * float(a_t)
                    if (
                        not is_finite_num(next_open)
                        or not is_finite_num(init_stop)
                        or (next_open - init_stop) < MIN_RISK_ATR_MULT * float(a_t)
                    ):
                        continue

                    era_key = "era1" if cts < ERA1_END else "era2"
                    entry = (iid, ltf, t)
                    pools[("unfiltered_random", era_key)].append(entry)

                    h_idx = bisect.bisect_right(htf_close_ts, cts) - 1
                    if (
                        h_idx >= 0
                        and is_finite_num(htf_ema20[h_idx])
                        and is_finite_num(htf_ema50[h_idx])
                        and float(htf_ema20[h_idx]) > float(htf_ema50[h_idx])
                    ):
                        pools[("htf_trend_random", era_key)].append(entry)
    finally:
        db.close()

    eval_cache: dict[tuple[str, str, int, str], float] = {}

    def _eval_one(iid: str, tf: str, t_idx: int, exit_policy: str) -> float:
        ck = (iid, tf, t_idx, exit_policy)
        cached = eval_cache.get(ck)
        if cached is not None:
            return cached
        ltf_bars, atr14, hl_series, lh_series = series_store[(iid, tf)]
        win_start = t_idx + 1
        fut = [
            b
            for b in ltf_bars[win_start : win_start + FORWARD_BARS_LIMIT]
            if b.close_ts < SWING_HOLDOUT_START
        ]
        next_open = float(fut[0].open)
        atr_val = float(atr14[t_idx])
        init_stop = next_open - 1.5 * atr_val
        atr_slice = atr14[win_start : win_start + len(fut)]
        res = evaluate_swing_trade_after_costs(
            signal_id=f"PLACEBO|{iid}|{tf}|{t_idx}|{exit_policy}",
            instrument_id=iid,
            strategy_id="PLACEBO",
            timeframe=tf,
            exit_policy=exit_policy,
            direction="long",
            entry_price=next_open,
            initial_stop=init_stop,
            entry_atr=atr_val,
            future_bars=fut,
            cost=cost,
            allow_holdout=False,
            atr14_series=atr_slice,
            confirmed_hls=hl_series[win_start : win_start + len(fut)],
            confirmed_lhs=lh_series[win_start : win_start + len(fut)],
            force_close_at_end=True,
        )
        val = float(res.net_r)
        eval_cache[ck] = val
        return val

    market_out: dict[str, Any] = {
        "pool_sizes": {
            mode: {
                "era1": len(pools[(mode, "era1")]),
                "era2": len(pools[(mode, "era2")]),
            }
            for mode in PLACEBO_MODES
        },
        "combinations": [],
    }

    for mode_idx, mode in enumerate(PLACEBO_MODES):
        rng = random.Random(PLACEBO_SEED + m_idx * 100 + mode_idx)
        e1_pool = pools[(mode, "era1")]
        e2_pool = pools[(mode, "era2")]
        k1 = min(PLACEBO_TRADES_PER_ERA, len(e1_pool))
        k2 = min(PLACEBO_TRADES_PER_ERA, len(e2_pool))

        sampled_reps: list[tuple[list[tuple[str, str, int]], list[tuple[str, str, int]]]] = []
        for _ in range(PLACEBO_REPLICATIONS):
            s1 = rng.sample(e1_pool, k1) if k1 > 0 else []
            s2 = rng.sample(e2_pool, k2) if k2 > 0 else []
            sampled_reps.append((s1, s2))

        for exit_policy in EXIT_POLICIES:
            all_exps: list[float] = []
            e1_exps: list[float] = []
            e2_exps: list[float] = []
            eq_exps: list[float] = []
            dual_passes = 0

            for s1, s2 in sampled_reps:
                r1 = [_eval_one(iid, tf, t_idx, exit_policy) for iid, tf, t_idx in s1]
                r2 = [_eval_one(iid, tf, t_idx, exit_policy) for iid, tf, t_idx in s2]
                m1 = (sum(r1) / len(r1)) if r1 else None
                m2 = (sum(r2) / len(r2)) if r2 else None
                mall = ((sum(r1) + sum(r2)) / (len(r1) + len(r2))) if (r1 or r2) else None
                if mall is not None:
                    all_exps.append(mall)
                if m1 is not None:
                    e1_exps.append(m1)
                if m2 is not None:
                    e2_exps.append(m2)
                if m1 is not None and m2 is not None:
                    eq_exps.append(0.5 * (m1 + m2))
                if (
                    m1 is not None
                    and m2 is not None
                    and len(r1) >= MIN_ERA_CLOSED
                    and len(r2) >= MIN_ERA_CLOSED
                    and m1 > 0.0
                    and m2 > 0.0
                ):
                    dual_passes += 1

            era1_p95 = round(_percentile(e1_exps, 95.0), 4) if e1_exps else None
            era2_p95 = round(_percentile(e2_exps, 95.0), 4) if e2_exps else None
            equal_era_p95 = round(_percentile(eq_exps, 95.0), 4) if eq_exps else None

            market_out["combinations"].append(
                {
                    "market": market_key,
                    "exit_policy": exit_policy,
                    "mode": mode,
                    "replications": PLACEBO_REPLICATIONS,
                    "trades_per_era": {"era1": k1, "era2": k2},
                    "all": {
                        "mean_exp_r": round(statistics.mean(all_exps), 4) if all_exps else None,
                        "median_exp_r": round(statistics.median(all_exps), 4) if all_exps else None,
                        "p95_exp_r": round(_percentile(all_exps, 95.0), 4) if all_exps else None,
                    },
                    "era1": {
                        "mean_exp_r": round(statistics.mean(e1_exps), 4) if e1_exps else None,
                        "median_exp_r": round(statistics.median(e1_exps), 4) if e1_exps else None,
                        "p95_exp_r": era1_p95,
                    },
                    "era2": {
                        "mean_exp_r": round(statistics.mean(e2_exps), 4) if e2_exps else None,
                        "median_exp_r": round(statistics.median(e2_exps), 4) if e2_exps else None,
                        "p95_exp_r": era2_p95,
                    },
                    "equal_era": {
                        "mean_exp_r": round(statistics.mean(eq_exps), 4) if eq_exps else None,
                        "median_exp_r": round(statistics.median(eq_exps), 4) if eq_exps else None,
                        "p95_exp_r": equal_era_p95,
                    },
                    "equal_era_p95": equal_era_p95,
                    "era1_p95": era1_p95,
                    "era2_p95": era2_p95,
                    "dual_era_winner_count": dual_passes,
                    "dual_era_winner_pct": round(100.0 * dual_passes / PLACEBO_REPLICATIONS, 2),
                }
            )

    return market_key, market_out


def _run_placebo_for_market_cached(
    args_tuple: tuple[str, list[Any], str, int, str, bool],
) -> tuple[str, dict[str, Any]]:
    market_key, inst_metas, db_path_str, m_idx, cache_dir_str, use_cache = args_tuple
    cpath = Path(cache_dir_str) / f"placebo_{market_key}.pkl"
    if use_cache and cpath.exists():
        with cpath.open("rb") as fh:
            return pickle.load(fh)
    res = _run_placebo_for_market((market_key, inst_metas, db_path_str, m_idx))
    if use_cache:
        cpath.parent.mkdir(parents=True, exist_ok=True)
        tmp = cpath.with_suffix(".tmp")
        with tmp.open("wb") as fh:
            pickle.dump(res, fh, protocol=pickle.HIGHEST_PROTOCOL)
        tmp.replace(cpath)
    return res


def run_placebo_suite(
    instruments: list[Any],
    db_path: Path,
    *,
    workers: int,
    cache_dir: Path,
    use_cache: bool,
) -> dict[str, Any]:
    by_market: dict[str, list[Any]] = {mk: [] for mk in sorted(MARKET_COSTS.keys())}
    for meta in instruments:
        by_market[classify_market_key(meta)].append(meta)

    w = max(1, min(workers, os.cpu_count() or 1))
    tasks = [
        (mk, by_market[mk], str(db_path), m_idx, str(cache_dir), use_cache)
        for m_idx, mk in enumerate(sorted(MARKET_COSTS.keys()))
    ]

    market_results: dict[str, Any] = {}
    all_rows: list[dict[str, Any]] = []
    if w == 1:
        for t in tasks:
            mk, res = _run_placebo_for_market_cached(t)
            market_results[mk] = res
            all_rows.extend(res["combinations"])
    else:
        with ProcessPoolExecutor(max_workers=w) as pool:
            futs = [pool.submit(_run_placebo_for_market_cached, t) for t in tasks]
            for fut in as_completed(futs):
                mk, res = fut.result()
                market_results[mk] = res
                all_rows.extend(res["combinations"])

    all_rows.sort(key=lambda r: (r["market"], r["mode"], r["exit_policy"]))
    return {
        "seed": PLACEBO_SEED,
        "replications": PLACEBO_REPLICATIONS,
        "target_trades_per_era": PLACEBO_TRADES_PER_ERA,
        "modes": list(PLACEBO_MODES),
        "exit_policies": list(EXIT_POLICIES),
        "execution_model": "next_open_1x_force_close_at_end_dynamic_atr14_min_risk_0.25atr",
        "stop_rule": "next_open - 1.5 * atr14[t]",
        "pool_sizes_by_market": {mk: market_results[mk]["pool_sizes"] for mk in sorted(market_results)},
        "results": all_rows,
    }


# =============================================================================
# TEST 2: CRYPTO COMMON-7 UNIVERSE CHECK (E8 RULES)
# =============================================================================


def _process_crypto_common7_inst(
    args_tuple: tuple[Any, str],
) -> tuple[int, int, dict[str, int], list[tuple[str, str, str, str, str, str, str, float, bool]]]:
    meta, db_path_str = args_tuple
    db = SQLiteBarMarketDataAdapter(Path(db_path_str), enforce_holdout_lock=True)
    cost = MARKET_COSTS["crypto"]
    engine = _CachedFrozen8Engine(enabled_strategies=CORE_8_STRATEGIES)
    total_bars = 0
    total_signals = 0
    skip_totals = {
        "skipped_no_future": 0,
        "skipped_invalid": 0,
        "skipped_gap_below_stop": 0,
        "skipped_min_risk_floor": 0,
        "evaluated_signals": 0,
    }
    out_records: list[tuple[str, str, str, str, str, str, str, float, bool]] = []
    try:
        tf_cache: dict[str, list[MarketBar]] = {}
        for tf in ("4h", "1d", "1w"):
            bars = _load_strict_pre_holdout_bars(db, meta.instrument_id, tf)
            tf_cache[tf] = bars
            engine.register_bars(meta.instrument_id, tf, bars)
            total_bars += len(bars)

        for ltf, htf in TIMEFRAME_PAIRS:
            ltf_bars = tf_cache[ltf]
            htf_bars = tf_cache[htf]
            if not ltf_bars or not htf_bars:
                continue
            highs = [b.high for b in ltf_bars]
            lows = [b.low for b in ltf_bars]
            closes = [b.close for b in ltf_bars]
            atr14 = wilder_atr(highs, lows, closes, 14)
            hl_series, lh_series = build_forward_filled_pivot_series(highs, lows, n=3)

            core_sigs = scan_core8_long_signals(
                engine, meta, ltf_bars, htf_bars, timeframe=ltf, atr14=atr14
            )
            cand_sigs = scan_instrument_timeframe(
                ltf_bars, htf_bars, instrument_id=meta.instrument_id, timeframe=ltf, lh_series=lh_series
            )
            combined = [s for s in (core_sigs + cand_sigs) if ERA1_START <= s["decision_ts"] < ERA2_END]
            total_signals += len(combined)
            skips, recs, _ = _eval_signals_next_open_e8(
                combined,
                ltf_bars,
                atr14,
                hl_series,
                lh_series,
                {"1x": cost},
                market_label="crypto",
                collect_trade_exports=False,
            )
            for k, v in skips.items():
                skip_totals[k] += v
            out_records.extend(recs["1x"])
    finally:
        db.close()
    return total_bars, total_signals, skip_totals, out_records


def run_crypto_common7_check(
    instruments: list[Any],
    db_path: Path,
    *,
    workers: int,
) -> dict[str, Any]:
    common7_set = set(CRYPTO_COMMON_7)
    common7_metas = [m for m in instruments if m.instrument_id in common7_set]

    buckets_all: dict[tuple[str, str], list[tuple[str, str, str, float, bool]]] = {}
    buckets_e1: dict[tuple[str, str], list[tuple[str, str, str, float, bool]]] = {}
    buckets_e2: dict[tuple[str, str], list[tuple[str, str, str, float, bool]]] = {}
    total_signals = 0
    total_bars = 0
    skip_totals = {
        "skipped_no_future": 0,
        "skipped_invalid": 0,
        "skipped_gap_below_stop": 0,
        "skipped_min_risk_floor": 0,
        "evaluated_signals": 0,
    }

    w = max(1, min(workers, os.cpu_count() or 1, len(common7_metas) or 1))
    if w == 1:
        results_iter = [_process_crypto_common7_inst((m, str(db_path))) for m in common7_metas]
    else:
        with ProcessPoolExecutor(max_workers=w) as pool:
            futs = [pool.submit(_process_crypto_common7_inst, (m, str(db_path))) for m in common7_metas]
            results_iter = [fut.result() for fut in as_completed(futs)]

    for b_cnt, s_cnt, skips, evaluated in results_iter:
        total_bars += b_cnt
        total_signals += s_cnt
        for k, v in skips.items():
            skip_totals[k] += v
        for era, strat_id, exit_policy, exit_ts_iso, decision_ts_iso, iid, _tf, net_r, is_mtm in evaluated:
            k = (strat_id, exit_policy)
            item = (exit_ts_iso, decision_ts_iso, iid, net_r, is_mtm)
            buckets_all.setdefault(k, []).append(item)
            if era == "ERA1":
                buckets_e1.setdefault(k, []).append(item)
            else:
                buckets_e2.setdefault(k, []).append(item)

    rows: list[dict[str, Any]] = []
    dual_era_winners: list[dict[str, Any]] = []
    dual_positive_any_n = 0
    e1_exps_all: list[float] = []
    e2_exps_all: list[float] = []
    e1_exps_min30: list[float] = []
    e2_exps_min30: list[float] = []
    eq_exps_min30: list[float] = []
    n1_list: list[int] = []
    n2_list: list[int] = []
    total_outliers_gt_20r = 0

    for strat_id in ALL_32_STRATEGIES:
        for exit_policy in EXIT_POLICIES:
            k = (strat_id, exit_policy)
            all_m = _summarize_chronological_e8(buckets_all.get(k, []))
            e1_m = _summarize_chronological_e8(buckets_e1.get(k, []))
            e2_m = _summarize_chronological_e8(buckets_e2.get(k, []))
            winner = _is_dual_era_winner(e1_m, e2_m)
            eq_exp_r = _compute_equal_era_metric(e1_m["expectancy_net_r"], e2_m["expectancy_net_r"])
            eq_trim_r = _compute_equal_era_metric(e1_m["trimmed_1pct_exp_r"], e2_m["trimmed_1pct_exp_r"])
            total_outliers_gt_20r += int(all_m["n_outliers_gt_20r"])

            n1 = int(e1_m["n_closed"])
            n2 = int(e2_m["n_closed"])
            n1_list.append(n1)
            n2_list.append(n2)
            if e1_m["expectancy_net_r"] is not None:
                e1_exps_all.append(float(e1_m["expectancy_net_r"]))
            if e2_m["expectancy_net_r"] is not None:
                e2_exps_all.append(float(e2_m["expectancy_net_r"]))
            if n1 >= MIN_ERA_CLOSED and n2 >= MIN_ERA_CLOSED:
                if e1_m["expectancy_net_r"] is not None:
                    e1_exps_min30.append(float(e1_m["expectancy_net_r"]))
                if e2_m["expectancy_net_r"] is not None:
                    e2_exps_min30.append(float(e2_m["expectancy_net_r"]))
                if eq_exp_r is not None:
                    eq_exps_min30.append(eq_exp_r)
            if (
                n1 > 0
                and n2 > 0
                and e1_m["expectancy_net_r"] is not None
                and e2_m["expectancy_net_r"] is not None
                and float(e1_m["expectancy_net_r"]) > 0.0
                and float(e2_m["expectancy_net_r"]) > 0.0
            ):
                dual_positive_any_n += 1

            row = {
                "market": "crypto_common7",
                "strategy_id": strat_id,
                "exit_policy": exit_policy,
                "label": "DUAL_ERA_WINNER" if winner else "REJECTED",
                "equal_era_exp_r": eq_exp_r,
                "equal_era_trimmed_1pct_exp_r": eq_trim_r,
                "all": all_m,
                "era1_2015_2020": e1_m,
                "era2_2020_2026": e2_m,
            }
            rows.append(row)
            if winner:
                dual_era_winners.append(row)

    dual_era_winners.sort(
        key=lambda r: (
            r["equal_era_exp_r"] if r["equal_era_exp_r"] is not None else -1e9,
            r["all"]["expectancy_net_r"] if r["all"]["expectancy_net_r"] is not None else -1e9,
            r["all"]["n_closed"],
        ),
        reverse=True,
    )
    ranked_top = sorted(
        [r for r in rows if r["all"]["n_closed"] >= MIN_ERA_CLOSED],
        key=lambda r: (
            r["equal_era_exp_r"] if r["equal_era_exp_r"] is not None else -1e9,
            r["all"]["expectancy_net_r"] if r["all"]["expectancy_net_r"] is not None else -1e9,
            r["all"]["n_closed"],
        ),
        reverse=True,
    )

    return {
        "universe": list(CRYPTO_COMMON_7),
        "instrument_count": len(common7_metas),
        "execution_model": "next_open_1x_force_close_at_end_dynamic_atr14_min_risk_0.25atr_chronological_maxdd",
        "total_bars_scanned": total_bars,
        "total_signals": total_signals,
        "skip_counts": skip_totals,
        "total_outliers_gt_20r": total_outliers_gt_20r,
        "combinations_total": len(rows),
        "median_era1_exp_r_all": round(statistics.median(e1_exps_all), 4) if e1_exps_all else None,
        "median_era2_exp_r_all": round(statistics.median(e2_exps_all), 4) if e2_exps_all else None,
        "median_era1_exp_r_n30": round(statistics.median(e1_exps_min30), 4) if e1_exps_min30 else None,
        "median_era2_exp_r_n30": round(statistics.median(e2_exps_min30), 4) if e2_exps_min30 else None,
        "median_equal_era_exp_r_n30": round(statistics.median(eq_exps_min30), 4) if eq_exps_min30 else None,
        "median_n1": round(statistics.median(n1_list), 1) if n1_list else 0,
        "median_n2": round(statistics.median(n2_list), 1) if n2_list else 0,
        "total_n1": sum(n1_list),
        "total_n2": sum(n2_list),
        "dual_era_winner_count": len(dual_era_winners),
        "dual_positive_any_n_count": dual_positive_any_n,
        "dual_era_winners": dual_era_winners,
        "top_25": ranked_top[:25],
        "results": rows,
    }


# =============================================================================
# TEST 3: BIST USD-BASED (1x & 2x + EXPORTS) vs NOMINAL BIST-TRY (1x)
# =============================================================================


def _process_bist_inst_batch(
    args_tuple: tuple[list[Any], str, bool, list[str], list[float]],
) -> tuple[
    int,
    int,
    dict[str, int],
    dict[str, list[tuple[str, str, str, str, str, str, str, float, bool]]],
    dict[str, list[dict[str, Any]]],
]:
    bist_metas, db_path_str, usd_convert, fx_dates, fx_rates = args_tuple
    db = SQLiteBarMarketDataAdapter(Path(db_path_str), enforce_holdout_lock=True)
    cost_profiles: dict[str, SwingCostProfile] = (
        {"1x": MARKET_COSTS["bist_equity"], "2x": MARKET_COSTS_2X["bist_equity"]}
        if usd_convert
        else {"1x": MARKET_COSTS["bist_equity"]}
    )
    market_label = "bist_equity_usd" if usd_convert else "bist_equity"
    engine = _CachedFrozen8Engine(enabled_strategies=CORE_8_STRATEGIES)
    total_signals = 0
    total_bars = 0
    skip_totals = {
        "skipped_no_future": 0,
        "skipped_invalid": 0,
        "skipped_gap_below_stop": 0,
        "skipped_min_risk_floor": 0,
        "evaluated_signals": 0,
    }
    records_all: dict[str, list[tuple[str, str, str, str, str, str, str, float, bool]]] = {
        pname: [] for pname in cost_profiles
    }
    exports_all: dict[str, list[dict[str, Any]]] = {
        pname: [] for pname in cost_profiles
    }

    try:
        for meta in bist_metas:
            eval_meta = dataclasses.replace(meta, tick_size=1e-6) if usd_convert else meta
            bars_1d = _load_strict_pre_holdout_bars(db, meta.instrument_id, "1d")
            bars_1w = _load_strict_pre_holdout_bars(db, meta.instrument_id, "1w")
            if usd_convert:
                bars_1d = _convert_bars_to_usd(bars_1d, fx_dates, fx_rates)
                bars_1w = _convert_bars_to_usd(bars_1w, fx_dates, fx_rates)
            engine.register_bars(meta.instrument_id, "1d", bars_1d)
            engine.register_bars(meta.instrument_id, "1w", bars_1w)
            total_bars += len(bars_1d) + len(bars_1w)
            if not bars_1d or not bars_1w:
                continue

            highs = [b.high for b in bars_1d]
            lows = [b.low for b in bars_1d]
            closes = [b.close for b in bars_1d]
            atr14 = wilder_atr(highs, lows, closes, 14)
            hl_series, lh_series = build_forward_filled_pivot_series(highs, lows, n=3)

            core_sigs = scan_core8_long_signals(
                engine, eval_meta, bars_1d, bars_1w, timeframe="1d", atr14=atr14
            )
            cand_sigs = scan_instrument_timeframe(
                bars_1d, bars_1w, instrument_id=meta.instrument_id, timeframe="1d", lh_series=lh_series
            )
            combined = [s for s in (core_sigs + cand_sigs) if ERA1_START <= s["decision_ts"] < ERA2_END]
            total_signals += len(combined)
            skips, recs_map, exps_map = _eval_signals_next_open_e8(
                combined,
                bars_1d,
                atr14,
                hl_series,
                lh_series,
                cost_profiles,
                market_label=market_label,
                collect_trade_exports=usd_convert,
            )
            for k, v in skips.items():
                skip_totals[k] += v
            for pname in cost_profiles:
                records_all[pname].extend(recs_map[pname])
                if usd_convert:
                    exports_all[pname].extend(exps_map[pname])
    finally:
        db.close()

    return total_bars, total_signals, skip_totals, records_all, exports_all


def _summarize_bist_records(
    n_insts: int,
    total_bars: int,
    total_signals: int,
    skip_totals: dict[str, int],
    evaluated: list[tuple[str, str, str, str, str, str, str, float, bool]],
    *,
    market_name: str,
) -> dict[str, Any]:
    buckets_all: dict[tuple[str, str], list[tuple[str, str, str, float, bool]]] = {}
    buckets_e1: dict[tuple[str, str], list[tuple[str, str, str, float, bool]]] = {}
    buckets_e2: dict[tuple[str, str], list[tuple[str, str, str, float, bool]]] = {}

    for era, strat_id, exit_policy, exit_ts_iso, decision_ts_iso, iid, _tf, net_r, is_mtm in evaluated:
        k = (strat_id, exit_policy)
        item = (exit_ts_iso, decision_ts_iso, iid, net_r, is_mtm)
        buckets_all.setdefault(k, []).append(item)
        if era == "ERA1":
            buckets_e1.setdefault(k, []).append(item)
        else:
            buckets_e2.setdefault(k, []).append(item)

    rows: list[dict[str, Any]] = []
    dual_era_winners: list[dict[str, Any]] = []
    e1_exps: list[float] = []
    e2_exps: list[float] = []
    all_exps: list[float] = []
    eq_exps: list[float] = []
    total_outliers_gt_20r = 0

    for strat_id in BIST_ELIGIBLE_STRATEGIES:
        for exit_policy in EXIT_POLICIES:
            k = (strat_id, exit_policy)
            all_m = _summarize_chronological_e8(buckets_all.get(k, []))
            e1_m = _summarize_chronological_e8(buckets_e1.get(k, []))
            e2_m = _summarize_chronological_e8(buckets_e2.get(k, []))
            winner = _is_dual_era_winner(e1_m, e2_m)
            eq_exp_r = _compute_equal_era_metric(e1_m["expectancy_net_r"], e2_m["expectancy_net_r"])
            eq_trim_r = _compute_equal_era_metric(e1_m["trimmed_1pct_exp_r"], e2_m["trimmed_1pct_exp_r"])
            total_outliers_gt_20r += int(all_m["n_outliers_gt_20r"])

            if all_m["expectancy_net_r"] is not None:
                all_exps.append(float(all_m["expectancy_net_r"]))
            if e1_m["expectancy_net_r"] is not None:
                e1_exps.append(float(e1_m["expectancy_net_r"]))
            if e2_m["expectancy_net_r"] is not None:
                e2_exps.append(float(e2_m["expectancy_net_r"]))
            if eq_exp_r is not None:
                eq_exps.append(eq_exp_r)

            row = {
                "market": market_name,
                "strategy_id": strat_id,
                "exit_policy": exit_policy,
                "label": "DUAL_ERA_WINNER" if winner else "REJECTED",
                "equal_era_exp_r": eq_exp_r,
                "equal_era_trimmed_1pct_exp_r": eq_trim_r,
                "all": all_m,
                "era1_2015_2020": e1_m,
                "era2_2020_2026": e2_m,
            }
            rows.append(row)
            if winner:
                dual_era_winners.append(row)

    dual_era_winners.sort(
        key=lambda r: (
            r["equal_era_exp_r"] if r["equal_era_exp_r"] is not None else -1e9,
            r["all"]["expectancy_net_r"] if r["all"]["expectancy_net_r"] is not None else -1e9,
            r["all"]["n_closed"],
        ),
        reverse=True,
    )
    ranked_top = sorted(
        [r for r in rows if r["all"]["n_closed"] >= MIN_ERA_CLOSED],
        key=lambda r: (
            r["equal_era_exp_r"] if r["equal_era_exp_r"] is not None else -1e9,
            r["all"]["expectancy_net_r"] if r["all"]["expectancy_net_r"] is not None else -1e9,
            r["all"]["n_closed"],
        ),
        reverse=True,
    )
    return {
        "instrument_count": n_insts,
        "eligible_strategies": list(BIST_ELIGIBLE_STRATEGIES),
        "combinations_total": len(rows),
        "total_bars_scanned": total_bars,
        "total_signals": total_signals,
        "skip_counts": skip_totals,
        "total_outliers_gt_20r": total_outliers_gt_20r,
        "median_all_exp_r": round(statistics.median(all_exps), 4) if all_exps else None,
        "median_era1_exp_r": round(statistics.median(e1_exps), 4) if e1_exps else None,
        "median_era2_exp_r": round(statistics.median(e2_exps), 4) if e2_exps else None,
        "median_equal_era_exp_r": round(statistics.median(eq_exps), 4) if eq_exps else None,
        "dual_era_winner_count": len(dual_era_winners),
        "dual_era_winners": dual_era_winners,
        "top_15": ranked_top[:15],
        "results": rows,
    }


def _write_trade_exports_gz(path: Path, records: list[dict[str, Any]]) -> int:
    ordered = sorted(
        records,
        key=lambda r: (
            r["decision_ts"],
            r["instrument_id"],
            r["strategy_id"],
            r["exit_policy"],
            r["timeframe"],
        ),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=3) as gz:
        for rec in ordered:
            gz.write(json.dumps(rec, separators=(",", ":")) + "\n")
    tmp.replace(path)
    return len(ordered)


def run_bist_usd_vs_try_check(
    instruments: list[Any],
    db_path: Path,
    fx_dates: list[str],
    fx_rates: list[float],
    *,
    workers: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    bist_metas = [m for m in instruments if classify_market_key(m) == "bist_equity"]
    w = max(1, min(workers, os.cpu_count() or 1))
    if w == 1:
        u_bars, u_sigs, u_skips, u_recs, u_exps = _process_bist_inst_batch(
            (bist_metas, str(db_path), True, fx_dates, fx_rates)
        )
        t_bars, t_sigs, t_skips, t_recs, _ = _process_bist_inst_batch(
            (bist_metas, str(db_path), False, fx_dates, fx_rates)
        )
    else:
        with ProcessPoolExecutor(max_workers=w) as pool:
            f_usd = pool.submit(_process_bist_inst_batch, (bist_metas, str(db_path), True, fx_dates, fx_rates))
            f_try = pool.submit(_process_bist_inst_batch, (bist_metas, str(db_path), False, fx_dates, fx_rates))
            u_bars, u_sigs, u_skips, u_recs, u_exps = f_usd.result()
            t_bars, t_sigs, t_skips, t_recs, _ = f_try.result()

    usd_1x_res = _summarize_bist_records(
        len(bist_metas), u_bars, u_sigs, u_skips, u_recs["1x"], market_name="bist_equity_usd"
    )
    usd_2x_res = _summarize_bist_records(
        len(bist_metas), u_bars, u_sigs, u_skips, u_recs["2x"], market_name="bist_equity_usd"
    )
    try_res = _summarize_bist_records(
        len(bist_metas), t_bars, t_sigs, t_skips, t_recs["1x"], market_name="bist_equity_try"
    )

    usd_2x_lookup = {(r["strategy_id"], r["exit_policy"]): r for r in usd_2x_res["results"]}
    try_lookup = {(r["strategy_id"], r["exit_policy"]): r for r in try_res["results"]}
    top15_comparison: list[dict[str, Any]] = []
    for r in usd_1x_res["top_15"]:
        key = (r["strategy_id"], r["exit_policy"])
        u2 = usd_2x_lookup[key]
        t = try_lookup[key]
        top15_comparison.append(
            {
                "strategy_id": r["strategy_id"],
                "exit_policy": r["exit_policy"],
                "usd_label": r["label"],
                "usd_2x_label": u2["label"],
                "try_label": t["label"],
                "usd_all_exp_r": r["all"]["expectancy_net_r"],
                "usd_trimmed_1pct_exp_r": r["all"]["trimmed_1pct_exp_r"],
                "usd_equal_era_exp_r": r["equal_era_exp_r"],
                "usd_era1_exp_r": r["era1_2015_2020"]["expectancy_net_r"],
                "usd_era2_exp_r": r["era2_2020_2026"]["expectancy_net_r"],
                "usd_2x_all_exp_r": u2["all"]["expectancy_net_r"],
                "usd_2x_equal_era_exp_r": u2["equal_era_exp_r"],
                "usd_n": r["all"]["n_closed"],
                "usd_maxdd_r": r["all"]["max_drawdown_r"],
                "try_all_exp_r": t["all"]["expectancy_net_r"],
                "try_equal_era_exp_r": t["equal_era_exp_r"],
                "try_era1_exp_r": t["era1_2015_2020"]["expectancy_net_r"],
                "try_era2_exp_r": t["era2_2020_2026"]["expectancy_net_r"],
                "try_n": t["all"]["n_closed"],
                "try_maxdd_r": t["all"]["max_drawdown_r"],
            }
        )

    bist_summary = {
        "execution_model": "next_open_1x_and_2x_force_close_at_end_dynamic_atr14_min_risk_0.25atr_chronological_maxdd",
        "fx_source": str(DEFAULT_USDTRY_PATH),
        "fx_date_range": [fx_dates[0], fx_dates[-1]],
        "bist_usd": usd_1x_res,
        "bist_usd_2x": usd_2x_res,
        "bist_try_same_protocol": try_res,
        "top_15_usd_vs_try": top15_comparison,
    }
    return bist_summary, u_exps["1x"], u_exps["2x"]


# =============================================================================
# MARKDOWN RENDERER
# =============================================================================


def _fmt_num(v: Any, digits: int = 4, suffix: str = "") -> str:
    if v is None:
        return "-"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "-"
    return "-" if not math.isfinite(f) else f"{f:.{digits}f}{suffix}"


def _fmt_pct(v: Any, digits: int = 1) -> str:
    if v is None:
        return "-"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "-"
    return "-" if not math.isfinite(f) else f"{f * 100.0:.{digits}f}%"


def render_summary_markdown(report: dict[str, Any]) -> str:
    bh = report["test1_buy_and_hold"]
    pl = report["test1_placebo_monte_carlo"]
    c7 = report["test2_crypto_common7"]
    bist = report["test3_bist_usd_vs_try"]
    busd = bist["bist_usd"]
    busd2 = bist["bist_usd_2x"]
    btry = bist["bist_try_same_protocol"]

    lines: list[str] = [
        "# FAZ E8 — Denetlenmiş Kontrol ve Benchmark Paketi Özeti",
        "",
        f"- **Üretim (UTC):** `{report['generated_at_utc']}` | **Süre:** `{report['elapsed_seconds']} sn` | **Content Hash:** `{report['content_hash']}`",
        f"- **Holdout Kilidi:** `< {report['holdout_lock_cutoff_utc']}` | **E8 Motoru:** `next_open` + `force_close_at_end=True` + bar-bazlı `atr14_series` + `min_risk_dist >= 0.25*ATR` + **Kronolojik MaxDD**",
        f"- **Aylık B&H Çıktısı:** `{report['artifacts']['bh_monthly_json']}` | **BIST-USD İşlemler:** `1x={report['artifacts']['bist_usd_trades_1x_count']}`, `2x={report['artifacts']['bist_usd_trades_2x_count']}`",
        "",
        "## 1A. Eşit Ağırlıklı Buy-and-Hold Benchmark (1D, < 2026-05-01, Aylık Seri: `2015-01..2026-04`)",
        "",
        "| Piyasa | ERA1 Toplam (%) | ERA1 Yıllık (%) | N1 | ERA2 Toplam (%) | ERA2 Yıllık (%) | N2 | ALL Toplam (%) | ALL Yıllık (%) | Aylık Bileşik (%) | Aktif Ay |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for mk in ("bist_equity", "bist_equity_usd", "us_equity", "crypto", "commodity_spot"):
        e1 = bh[mk]["era1_2015_2020"]
        e2 = bh[mk]["era2_2020_2026"]
        ea = bh[mk]["all_2015_2026"]
        ms = bh[mk]["monthly_series_summary"]
        lines.append(
            f"| `{mk}` | {_fmt_num(e1['equal_weight_total_return_pct'], 1, '%')} | "
            f"{_fmt_num(e1['equal_weight_annualized_return_pct'], 1, '%')} | {e1['n_instruments']} | "
            f"{_fmt_num(e2['equal_weight_total_return_pct'], 1, '%')} | "
            f"{_fmt_num(e2['equal_weight_annualized_return_pct'], 1, '%')} | {e2['n_instruments']} | "
            f"{_fmt_num(ea['equal_weight_total_return_pct'], 1, '%')} | "
            f"{_fmt_num(ea['equal_weight_annualized_return_pct'], 1, '%')} | "
            f"{_fmt_num(ms['compounded_total_return_pct'], 1, '%')} | {ms['active_months']}/{ms['total_months']} |"
        )

    lines.extend(
        [
            "",
            "## 1B. Rastgele Giriş Placebo Monte Carlo (100 Tekrar, `seed=2026`, `atr14_series`, `>=0.25*ATR`)",
            "",
            "| Piyasa | Mod | Çıkış | Ort ExpR | Pooled p95 | Equal-Era p95 | ERA1 p95 | ERA2 p95 | DUAL_ERA_WINNER % |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in pl["results"]:
        lines.append(
            f"| `{r['market']}` | `{r['mode']}` | `{r['exit_policy']}` | "
            f"{_fmt_num(r['all']['mean_exp_r'], 4, 'R')} | {_fmt_num(r['all']['p95_exp_r'], 4, 'R')} | "
            f"{_fmt_num(r['equal_era_p95'], 4, 'R')} | {_fmt_num(r['era1_p95'], 4, 'R')} | "
            f"{_fmt_num(r['era2_p95'], 4, 'R')} | {r['dual_era_winner_pct']:.1f}% ({r['dual_era_winner_count']}/100) |"
        )

    lines.extend(
        [
            "",
            "## 2. Kripto Common-7 (2018-06-01 Öncesi Sabit 7 Coin — E8 Motoru)",
            "",
            f"- **Evren (`7` Coin):** `{', '.join(c7['universe'])}`",
            f"- **Atlanan Sinyaller:** `gap_below_stop={c7['skip_counts']['skipped_gap_below_stop']}`, `min_risk_floor(<0.25ATR)={c7['skip_counts']['skipped_min_risk_floor']}`, `no_future={c7['skip_counts']['skipped_no_future']}` | **Değerlendirilen:** `{c7['skip_counts']['evaluated_signals']}` | **>20R Uç Değer:** `{c7['total_outliers_gt_20r']}`",
            f"- **Medyan ERA1 / ERA2 / Equal-Era ExpR (N>=30):** `{_fmt_num(c7['median_era1_exp_r_n30'], 4, 'R')}` / `{_fmt_num(c7['median_era2_exp_r_n30'], 4, 'R')}` / `{_fmt_num(c7['median_equal_era_exp_r_n30'], 4, 'R')}`",
            f"- **DUAL_ERA_WINNER:** `{c7['dual_era_winner_count']}` / `{c7['combinations_total']}` (Herhangi N>0 ile çift-pozitif: `{c7['dual_positive_any_n_count']}`)",
            "",
            "| Durum | Strateji | Çıkış | N_all | WR | Equal-Era ExpR | Pooled ExpR | 1% Trim ExpR | >20R | MaxDD | ERA1 ExpR (N1) | ERA2 ExpR (N2) |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
        ]
    )
    for r in c7["top_25"][:15]:
        a, e1, e2 = r["all"], r["era1_2015_2020"], r["era2_2020_2026"]
        lines.append(
            f"| `{r['label']}` | `{r['strategy_id']}` | `{r['exit_policy']}` | {a['n_closed']} | "
            f"{_fmt_pct(a['win_rate'])} | {_fmt_num(r['equal_era_exp_r'], 4, 'R')} | "
            f"{_fmt_num(a['expectancy_net_r'], 4, 'R')} | {_fmt_num(a['trimmed_1pct_exp_r'], 4, 'R')} | "
            f"{a['n_outliers_gt_20r']} | {_fmt_num(a['max_drawdown_r'], 2, 'R')} | "
            f"{_fmt_num(e1['expectancy_net_r'], 4, 'R')} ({e1['n_closed']}) | "
            f"{_fmt_num(e2['expectancy_net_r'], 4, 'R')} ({e2['n_closed']}) |"
        )

    lines.extend(
        [
            "",
            "## 3. BIST 30 USD Bazlı (`1x` & `2x`) vs Nominal BIST-TRY (`1x`, E8 Motoru)",
            "",
            f"- **BIST-USD (`1x`):** Medyan ERA1 `{_fmt_num(busd['median_era1_exp_r'], 4, 'R')}` | Medyan ERA2 `{_fmt_num(busd['median_era2_exp_r'], 4, 'R')}` | Equal-Era `{_fmt_num(busd['median_equal_era_exp_r'], 4, 'R')}` | **DUAL_ERA_WINNER:** `{busd['dual_era_winner_count']}` / `{busd['combinations_total']}` | **>20R:** `{busd['total_outliers_gt_20r']}` | `min_risk_floor` atlanan: `{busd['skip_counts']['skipped_min_risk_floor']}`",
            f"- **BIST-USD (`2x`):** Medyan ERA1 `{_fmt_num(busd2['median_era1_exp_r'], 4, 'R')}` | Medyan ERA2 `{_fmt_num(busd2['median_era2_exp_r'], 4, 'R')}` | Equal-Era `{_fmt_num(busd2['median_equal_era_exp_r'], 4, 'R')}` | **DUAL_ERA_WINNER:** `{busd2['dual_era_winner_count']}` / `{busd2['combinations_total']}`",
            f"- **Nominal BIST-TRY (`1x`):** Medyan ERA1 `{_fmt_num(btry['median_era1_exp_r'], 4, 'R')}` | Medyan ERA2 `{_fmt_num(btry['median_era2_exp_r'], 4, 'R')}` | Equal-Era `{_fmt_num(btry['median_equal_era_exp_r'], 4, 'R')}` | **DUAL_ERA_WINNER:** `{btry['dual_era_winner_count']}` / `{btry['combinations_total']}` | **>20R:** `{btry['total_outliers_gt_20r']}`",
            "",
            "### BIST-USD En İyi 15 Strateji (`equal_era_exp_r` Sıralı — `1x` / `2x` / `TRY` Karşılaştırması)",
            "",
            "| Strateji | Çıkış | USD1x Durum | USD Eq-Era | USD Trim1% | USD2x Eq-Era | USD N | USD MaxDD | TRY Durum | TRY Eq-Era | TRY ERA1 | TRY ERA2 |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |",
        ]
    )
    for r in bist["top_15_usd_vs_try"]:
        lines.append(
            f"| `{r['strategy_id']}` | `{r['exit_policy']}` | `{r['usd_label']}` | "
            f"{_fmt_num(r['usd_equal_era_exp_r'], 4, 'R')} | {_fmt_num(r['usd_trimmed_1pct_exp_r'], 4, 'R')} | "
            f"{_fmt_num(r['usd_2x_equal_era_exp_r'], 4, 'R')} | {r['usd_n']} | {_fmt_num(r['usd_maxdd_r'], 2, 'R')} | "
            f"`{r['try_label']}` | {_fmt_num(r['try_equal_era_exp_r'], 4, 'R')} | "
            f"{_fmt_num(r['try_era1_exp_r'], 4, 'R')} | {_fmt_num(r['try_era2_exp_r'], 4, 'R')} |"
        )
    lines.append("")
    return "\n".join(lines)


def _compute_run_content_hash(db_path: Path, universe_path: Path, fx_path: Path) -> str:
    h = hashlib.sha256()
    code_files = [
        Path(__file__).resolve(),
        _SCRIPTS_DIR / "faz_e5_candidate_research.py",
        _SCRIPTS_DIR / "faz_e7_audited_backtest.py",
        _SCRIPTS_DIR.parent / "src" / "trader_engine" / "swing" / "strategies.py",
        _SCRIPTS_DIR.parent / "src" / "trader_engine" / "swing" / "lifecycle.py",
        _SCRIPTS_DIR.parent / "src" / "trader_engine" / "swing" / "exit_policies.py",
        _SCRIPTS_DIR.parent / "src" / "trader_engine" / "swing" / "indicators.py",
        universe_path.resolve(),
    ]
    for p in code_files:
        h.update(str(p.name).encode("utf-8"))
        if p.exists():
            h.update(p.read_bytes())
    for p in (db_path.resolve(), fx_path.resolve()):
        if p.exists():
            st = p.stat()
            h.update(f"{p.name}:{st.st_size}:{int(st.st_mtime)}".encode("utf-8"))
    return h.hexdigest()[:16]


def _load_or_run_step(name: str, cache_dir: Path, use_cache: bool, fn: Any) -> Any:
    cpath = cache_dir / f"{name}.pkl"
    if use_cache and cpath.exists():
        with cpath.open("rb") as fh:
            return pickle.load(fh)
    val = fn()
    if use_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)
        tmp = cpath.with_suffix(".tmp")
        with tmp.open("wb") as fh:
            pickle.dump(val, fh, protocol=pickle.HIGHEST_PROTOCOL)
        tmp.replace(cpath)
    return val


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="FAZ E8 Controls: E8-fixed B&H Monthly, Placebo Equal-Era, Crypto Common-7, BIST-USD 1x/2x.")
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--db", type=Path, default=DEFAULT_LONG_DB_PATH)
    parser.add_argument("--usdtry", type=Path, default=DEFAULT_USDTRY_PATH)
    parser.add_argument("--report-json", type=Path, default=DEFAULT_REPORT_JSON)
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD)
    parser.add_argument("--bh-monthly-json", type=Path, default=DEFAULT_BH_MONTHLY_JSON)
    parser.add_argument("--bist-usd-trades-1x", type=Path, default=DEFAULT_BIST_USD_TRADES_1X)
    parser.add_argument("--bist-usd-trades-2x", type=Path, default=DEFAULT_BIST_USD_TRADES_2X)
    parser.add_argument("--ckpt-root", type=Path, default=DEFAULT_CKPT_ROOT)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument(
        "--steps",
        type=str,
        default="bh,c7,bist,placebo,assemble",
        help="Comma-separated steps: bh,c7,bist,placebo,assemble",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    t0 = time.monotonic()
    use_cache = not args.no_cache
    steps = {s.strip().lower() for s in args.steps.split(",") if s.strip()}

    content_hash = _compute_run_content_hash(args.db, args.universe, args.usdtry)
    cache_dir = args.ckpt_root / content_hash
    print(f"FAZ E8 CONTROLS START | hash={content_hash} | workers={args.workers} | cache={use_cache}", flush=True)

    universe = load_universe_config(args.universe, allow_fixture=False)
    instruments = _iter_instruments(universe)
    fx_dates, fx_rates = _load_causal_fx_table(args.usdtry)

    bh_res = None
    bh_monthly = None
    c7_res = None
    bist_res = None
    bist_usd_1x_count = 0
    bist_usd_2x_count = 0
    placebo_res = None

    if "bh" in steps or "assemble" in steps:
        print("[1/4] Equal-Weight Buy-and-Hold benchmarks + monthly series...", flush=True)

        def _do_bh() -> tuple[dict[str, Any], dict[str, dict[str, float]]]:
            db = SQLiteBarMarketDataAdapter(args.db, enforce_holdout_lock=True)
            try:
                return compute_buy_and_hold_benchmarks(instruments, db, fx_dates, fx_rates)
            finally:
                db.close()

        bh_res, bh_monthly = _load_or_run_step("step1_bh", cache_dir, use_cache, _do_bh)
        args.bh_monthly_json.parent.mkdir(parents=True, exist_ok=True)
        tmp_bh = args.bh_monthly_json.with_name(args.bh_monthly_json.name + ".tmp")
        tmp_bh.write_text(json.dumps(bh_monthly, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp_bh.replace(args.bh_monthly_json)
        print(f"      Done ({time.monotonic() - t0:.1f}s) | saved {args.bh_monthly_json}", flush=True)

    if "c7" in steps or "assemble" in steps:
        print("[2/4] Crypto Common-7 ERA1 vs ERA2 check (E8 rules)...", flush=True)
        c7_res = _load_or_run_step(
            "step2_c7",
            cache_dir,
            use_cache,
            lambda: run_crypto_common7_check(instruments, args.db, workers=args.workers),
        )
        print(
            f"      Done ({time.monotonic() - t0:.1f}s) | winners={c7_res['dual_era_winner_count']} | "
            f"med_eq_n30={c7_res['median_equal_era_exp_r_n30']} | outliers>20R={c7_res['total_outliers_gt_20r']}",
            flush=True,
        )

    if "bist" in steps or "assemble" in steps:
        print("[3/4] BIST-USD (1x & 2x + trade exports) vs nominal BIST-TRY check (E8 rules)...", flush=True)
        bist_res, exp_1x, exp_2x = _load_or_run_step(
            "step3_bist",
            cache_dir,
            use_cache,
            lambda: run_bist_usd_vs_try_check(
                instruments, args.db, fx_dates, fx_rates, workers=args.workers
            ),
        )
        bist_usd_1x_count = _write_trade_exports_gz(args.bist_usd_trades_1x, exp_1x)
        bist_usd_2x_count = _write_trade_exports_gz(args.bist_usd_trades_2x, exp_2x)
        print(
            f"      Done ({time.monotonic() - t0:.1f}s) | USD1x winners={bist_res['bist_usd']['dual_era_winner_count']} | "
            f"USD2x winners={bist_res['bist_usd_2x']['dual_era_winner_count']} | "
            f"TRY winners={bist_res['bist_try_same_protocol']['dual_era_winner_count']} | "
            f"exported={bist_usd_1x_count}/{bist_usd_2x_count}",
            flush=True,
        )

    if "placebo" in steps or "assemble" in steps:
        print("[4/4] Random-Entry Placebo Monte Carlo (100 reps x 4 markets x 4 exits x 2 modes, equal-era p95)...", flush=True)
        placebo_res = _load_or_run_step(
            "step4_placebo",
            cache_dir,
            use_cache,
            lambda: run_placebo_suite(
                instruments,
                args.db,
                workers=args.workers,
                cache_dir=cache_dir,
                use_cache=use_cache,
            ),
        )
        print(f"      Done ({time.monotonic() - t0:.1f}s)", flush=True)

    if "assemble" not in steps:
        print(f"Partial steps {sorted(steps)} complete in {round(time.monotonic() - t0, 3)}s", flush=True)
        return

    report = _to_jsonable(
        {
            "phase": "FAZ_E8_CONTROLS",
            "direction": "long",
            "generated_at_utc": _fmt_ts(datetime.now(timezone.utc)),
            "elapsed_seconds": round(time.monotonic() - t0, 3),
            "content_hash": content_hash,
            "db_path": str(args.db),
            "universe_path": str(args.universe),
            "holdout_lock_cutoff_utc": _fmt_ts(SWING_HOLDOUT_START),
            "era1_range_utc": [_fmt_ts(ERA1_START), _fmt_ts(ERA1_END)],
            "era2_range_utc": [_fmt_ts(ERA2_START), _fmt_ts(ERA2_END)],
            "execution_model": "next_open_force_close_at_end_dynamic_atr14_min_risk_0.25atr_chronological_maxdd",
            "min_risk_atr_mult": MIN_RISK_ATR_MULT,
            "artifacts": {
                "bh_monthly_json": str(args.bh_monthly_json),
                "bist_usd_trades_1x": str(args.bist_usd_trades_1x),
                "bist_usd_trades_2x": str(args.bist_usd_trades_2x),
                "bist_usd_trades_1x_count": bist_usd_1x_count,
                "bist_usd_trades_2x_count": bist_usd_2x_count,
            },
            "test1_buy_and_hold": bh_res,
            "test1_placebo_monte_carlo": placebo_res,
            "test2_crypto_common7": c7_res,
            "test3_bist_usd_vs_try": bist_res,
        }
    )

    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    args.report_md.parent.mkdir(parents=True, exist_ok=True)
    args.report_md.write_text(render_summary_markdown(report), encoding="utf-8")
    print(f"FAZ E8 CONTROLS COMPLETE in {report['elapsed_seconds']}s", flush=True)


if __name__ == "__main__":
    main()
