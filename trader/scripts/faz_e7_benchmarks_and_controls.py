#!/usr/bin/env python3
from __future__ import annotations

import argparse
import bisect
import dataclasses
import json
import math
import os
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
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from faz_e5_candidate_research import (  # noqa: E402
    CANDIDATE_STRATEGIES,
    MARKET_COSTS,
    classify_market_key,
    scan_instrument_timeframe,
)
from faz_e6_era_backtest import (  # noqa: E402
    ALL_32_STRATEGIES,
    CORE_8_STRATEGIES,
    ERA1_END,
    ERA1_START,
    ERA2_END,
    ERA2_START,
    EXIT_POLICIES,
    FORWARD_BARS_LIMIT,
    HISTORY_START,
    MIN_ERA_CLOSED,
    TIMEFRAME_PAIRS,
    _CachedFrozen8Engine,
    _is_dual_era_winner,
    build_forward_filled_pivot_series,
    scan_core8_long_signals,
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
    summarize_swing_evaluation,
)
from trader_engine.swing.indicators import ema, is_finite_num, wilder_atr  # noqa: E402
from trader_engine.swing.strategies import FROZEN_8_SPECS  # noqa: E402

DEFAULT_UNIVERSE_PATH = Path("trader/config/universe.production.json")
DEFAULT_LONG_DB_PATH = Path("trader/var/faz_d_long_bars.sqlite")
DEFAULT_USDTRY_PATH = Path("/tmp/usdtry_daily.json")
DEFAULT_E6_REPORT_PATH = Path("trader/docs/devir/FAZ_E6_ERA_BACKTEST_REPORT.json")
DEFAULT_REPORT_JSON = Path("trader/docs/devir/FAZ_E7_CONTROLS_REPORT.json")
DEFAULT_REPORT_MD = Path("trader/docs/devir/FAZ_E7_CONTROLS_SUMMARY.md")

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


def _fmt_ts(dt: Any) -> str | None:
    if dt is None:
        return None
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
            # No prior causal FX rate exists; skip rather than looking forward.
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


def _summarize_chronological(
    items: list[tuple[datetime, str, str, Any]],
    strat_id: str,
    exit_policy: str,
) -> dict[str, Any]:
    empty = {
        "n_closed": 0,
        "win_rate": None,
        "net_r_sum": 0.0,
        "expectancy_net_r": None,
        "profit_factor_net": None,
        "max_drawdown_r": 0.0,
    }
    if not items:
        return empty
    ordered = sorted(items, key=lambda x: (x[0], x[1], x[2]))
    results = [x[3] for x in ordered]
    raw = summarize_swing_evaluation(results)
    pair_key = f"{strat_id}|{exit_policy}"
    s = raw.get(pair_key)
    if not s:
        return empty
    return {
        "n_closed": int(s.get("n_closed", 0) or 0),
        "win_rate": s.get("win_rate"),
        "net_r_sum": float(s.get("net_r_sum", 0.0) or 0.0),
        "expectancy_net_r": s.get("expectancy_net_r"),
        "profit_factor_net": s.get("profit_factor_net"),
        "max_drawdown_r": float(s.get("max_drawdown_r", 0.0) or 0.0),
    }


def _eval_signals_next_open(
    signals: list[dict[str, Any]],
    ltf_bars: list[MarketBar],
    hl_series: list[float | None],
    lh_series: list[float | None],
    cost: SwingCostProfile,
    exit_policies: tuple[str, ...] = EXIT_POLICIES,
) -> list[tuple[datetime, str, str, str, bool, bool, str, Any]]:
    """Evaluate signals under next_open_1x + force_close_at_end=True."""
    out: list[tuple[datetime, str, str, str, bool, bool, str, Any]] = []
    for sig in signals:
        ts = sig["decision_ts"]
        if ts < ERA1_START or ts >= ERA2_END:
            continue
        t_idx = sig["bar_index"]
        win_start = t_idx + 1
        fut = [
            b
            for b in ltf_bars[win_start : win_start + FORWARD_BARS_LIMIT]
            if b.close_ts < SWING_HOLDOUT_START
        ]
        if not fut:
            continue
        next_open = float(fut[0].open)
        init_stop = float(sig["initial_stop"])
        entry_atr = float(sig["entry_atr"])
        if not is_finite_num(next_open) or not is_finite_num(init_stop) or entry_atr <= 0.0:
            continue
        if next_open <= init_stop:
            continue

        hls_slice = hl_series[win_start : win_start + len(fut)]
        lhs_slice = lh_series[win_start : win_start + len(fut)]
        in_era1 = ERA1_START <= ts < ERA1_END
        in_era2 = ERA2_START <= ts < ERA2_END

        for exit_policy in exit_policies:
            res = evaluate_swing_trade_after_costs(
                signal_id=sig["signal_id"],
                instrument_id=sig["instrument_id"],
                strategy_id=sig["strategy_id"],
                timeframe=sig["timeframe"],
                exit_policy=exit_policy,
                direction="long",
                entry_price=next_open,
                initial_stop=init_stop,
                entry_atr=entry_atr,
                future_bars=fut,
                cost=cost,
                allow_holdout=False,
                confirmed_hls=hls_slice,
                confirmed_lhs=lhs_slice,
                force_close_at_end=True,
            )
            out.append(
                (
                    ts,
                    sig["instrument_id"],
                    sig["signal_id"],
                    sig["strategy_id"],
                    in_era1,
                    in_era2,
                    exit_policy,
                    res,
                )
            )
    return out


# =============================================================================
# TEST 1A: EQUAL-WEIGHT BUY & HOLD BENCHMARKS
# =============================================================================


def compute_buy_and_hold_benchmarks(
    instruments: list[Any],
    db: SQLiteBarMarketDataAdapter,
    fx_dates: list[str],
    fx_rates: list[float],
) -> dict[str, Any]:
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

    all_series: dict[str, list[tuple[str, list[MarketBar]]]] = {
        **market_bars_1d,
        "bist_equity_usd": bist_usd_bars_1d,
    }

    out: dict[str, Any] = {}
    for mk, inst_series in all_series.items():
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
            ew_ann_avg_span = ((1.0 + mean_ret) ** (1.0 / avg_yrs) - 1.0) if (1.0 + mean_ret > 0.0 and avg_yrs > 0.0) else None
            ew_ann_era_span = ((1.0 + mean_ret) ** (1.0 / era_years) - 1.0) if (1.0 + mean_ret > 0.0 and era_years > 0.0) else None
            mk_res[p_name] = {
                "n_instruments": len(rets),
                "equal_weight_total_return_pct": round(100.0 * mean_ret, 2),
                "equal_weight_annualized_return_pct": round(100.0 * ew_ann_avg_span, 2) if ew_ann_avg_span is not None else None,
                "portfolio_era_span_annualized_return_pct": round(100.0 * ew_ann_era_span, 2) if ew_ann_era_span is not None else None,
                "mean_inst_annualized_return_pct": round(100.0 * (sum(inst_cagrs) / len(inst_cagrs)), 2) if inst_cagrs else None,
                "median_total_return_pct": round(100.0 * statistics.median(rets), 2),
                "avg_active_years": round(avg_yrs, 2),
            }
        out[mk] = mk_res
    return out


# =============================================================================
# TEST 1B: RANDOM-ENTRY MONTE CARLO PLACEBO
# =============================================================================


def _run_placebo_for_market(args_tuple: tuple[str, list[Any], str, int]) -> tuple[str, dict[str, Any]]:
    market_key, inst_metas, db_path_str, m_idx = args_tuple
    db = SQLiteBarMarketDataAdapter(Path(db_path_str), enforce_holdout_lock=True)
    cost = MARKET_COSTS[market_key]

    # Preload series and build eligible entry pools per (mode, era).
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
                    if not is_finite_num(next_open) or not is_finite_num(init_stop) or next_open <= init_stop:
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

    # Memoize individual trade evaluations by (iid, ltf, t_idx, exit_policy).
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
                if (
                    m1 is not None
                    and m2 is not None
                    and len(r1) >= MIN_ERA_CLOSED
                    and len(r2) >= MIN_ERA_CLOSED
                    and m1 > 0.0
                    and m2 > 0.0
                ):
                    dual_passes += 1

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
                        "p95_exp_r": round(_percentile(e1_exps, 95.0), 4) if e1_exps else None,
                    },
                    "era2": {
                        "mean_exp_r": round(statistics.mean(e2_exps), 4) if e2_exps else None,
                        "median_exp_r": round(statistics.median(e2_exps), 4) if e2_exps else None,
                        "p95_exp_r": round(_percentile(e2_exps, 95.0), 4) if e2_exps else None,
                    },
                    "dual_era_winner_count": dual_passes,
                    "dual_era_winner_pct": round(100.0 * dual_passes / PLACEBO_REPLICATIONS, 2),
                }
            )

    return market_key, market_out


def _run_placebo_for_market_cached(
    args_tuple: tuple[str, list[Any], str, int, str, bool],
) -> tuple[str, dict[str, Any]]:
    import pickle

    market_key, inst_metas, db_path_str, m_idx, cache_dir_str, use_cache = args_tuple
    cpath = Path(cache_dir_str) / f"placebo_{market_key}.pkl"
    if use_cache and cpath.exists():
        with cpath.open("rb") as fh:
            return pickle.load(fh)
    res = _run_placebo_for_market((market_key, inst_metas, db_path_str, m_idx))
    if use_cache:
        cpath.parent.mkdir(parents=True, exist_ok=True)
        with cpath.open("wb") as fh:
            pickle.dump(res, fh, protocol=pickle.HIGHEST_PROTOCOL)
    return res


def run_placebo_suite(
    instruments: list[Any],
    db_path: Path,
    *,
    cache_dir: Path,
    use_cache: bool,
) -> dict[str, Any]:
    by_market: dict[str, list[Any]] = {mk: [] for mk in sorted(MARKET_COSTS.keys())}
    for meta in instruments:
        by_market[classify_market_key(meta)].append(meta)

    workers = min(2, os.cpu_count() or 1)
    tasks = [
        (mk, by_market[mk], str(db_path), m_idx, str(cache_dir), use_cache)
        for m_idx, mk in enumerate(sorted(MARKET_COSTS.keys()))
    ]

    market_results: dict[str, Any] = {}
    all_rows: list[dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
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
        "execution_model": "next_open_1x_force_close_at_end",
        "stop_rule": "next_open - 1.5 * atr14[t]",
        "pool_sizes_by_market": {mk: market_results[mk]["pool_sizes"] for mk in sorted(market_results)},
        "results": all_rows,
    }


# =============================================================================
# TEST 2: CRYPTO COMMON-7 UNIVERSE CHECK
# =============================================================================


def _process_crypto_common7_inst(
    args_tuple: tuple[Any, str],
) -> tuple[int, int, list[tuple[datetime, str, str, str, bool, bool, str, Any]]]:
    meta, db_path_str = args_tuple
    db = SQLiteBarMarketDataAdapter(Path(db_path_str), enforce_holdout_lock=True)
    cost = MARKET_COSTS["crypto"]
    engine = _CachedFrozen8Engine(enabled_strategies=CORE_8_STRATEGIES)
    total_bars = 0
    total_signals = 0
    out_records: list[tuple[datetime, str, str, str, bool, bool, str, Any]] = []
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
            out_records.extend(_eval_signals_next_open(combined, ltf_bars, hl_series, lh_series, cost))
    finally:
        db.close()
    return total_bars, total_signals, out_records


def run_crypto_common7_check(instruments: list[Any], db_path: Path) -> dict[str, Any]:
    common7_set = set(CRYPTO_COMMON_7)
    common7_metas = [m for m in instruments if m.instrument_id in common7_set]

    buckets_all: dict[tuple[str, str], list[tuple[datetime, str, str, Any]]] = {}
    buckets_e1: dict[tuple[str, str], list[tuple[datetime, str, str, Any]]] = {}
    buckets_e2: dict[tuple[str, str], list[tuple[datetime, str, str, Any]]] = {}
    total_signals = 0
    total_bars = 0

    workers = min(2, os.cpu_count() or 1)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_process_crypto_common7_inst, (m, str(db_path))) for m in common7_metas]
        for fut in as_completed(futs):
            b_cnt, s_cnt, evaluated = fut.result()
            total_bars += b_cnt
            total_signals += s_cnt
            for ts, iid, sig_id, strat_id, in_e1, in_e2, exit_policy, res in evaluated:
                k = (strat_id, exit_policy)
                item = (ts, iid, sig_id, res)
                buckets_all.setdefault(k, []).append(item)
                if in_e1:
                    buckets_e1.setdefault(k, []).append(item)
                elif in_e2:
                    buckets_e2.setdefault(k, []).append(item)

    rows: list[dict[str, Any]] = []
    dual_era_winners: list[dict[str, Any]] = []
    dual_positive_any_n = 0
    e1_exps_all: list[float] = []
    e2_exps_all: list[float] = []
    e1_exps_min30: list[float] = []
    e2_exps_min30: list[float] = []
    n1_list: list[int] = []
    n2_list: list[int] = []

    for strat_id in ALL_32_STRATEGIES:
        for exit_policy in EXIT_POLICIES:
            k = (strat_id, exit_policy)
            all_m = _summarize_chronological(buckets_all.get(k, []), strat_id, exit_policy)
            e1_m = _summarize_chronological(buckets_e1.get(k, []), strat_id, exit_policy)
            e2_m = _summarize_chronological(buckets_e2.get(k, []), strat_id, exit_policy)
            winner = _is_dual_era_winner(e1_m, e2_m)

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
                "all": all_m,
                "era1_2015_2020": e1_m,
                "era2_2020_2026": e2_m,
            }
            rows.append(row)
            if winner:
                dual_era_winners.append(row)

    dual_era_winners.sort(
        key=lambda r: (r["all"]["expectancy_net_r"] or -1e9, r["all"]["n_closed"]),
        reverse=True,
    )
    ranked_top = sorted(
        [r for r in rows if r["all"]["n_closed"] >= MIN_ERA_CLOSED],
        key=lambda r: (r["all"]["expectancy_net_r"] or -1e9, r["all"]["n_closed"]),
        reverse=True,
    )

    return {
        "universe": list(CRYPTO_COMMON_7),
        "instrument_count": len(common7_metas),
        "execution_model": "next_open_1x_force_close_at_end_chronological_maxdd",
        "total_bars_scanned": total_bars,
        "total_signals": total_signals,
        "combinations_total": len(rows),
        "median_era1_exp_r_all": round(statistics.median(e1_exps_all), 4) if e1_exps_all else None,
        "median_era2_exp_r_all": round(statistics.median(e2_exps_all), 4) if e2_exps_all else None,
        "median_era1_exp_r_n30": round(statistics.median(e1_exps_min30), 4) if e1_exps_min30 else None,
        "median_era2_exp_r_n30": round(statistics.median(e2_exps_min30), 4) if e2_exps_min30 else None,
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
# TEST 3: BIST USD-BASED (REAL / FX-DEFLATED) CHECK vs NOMINAL BIST-TRY
# =============================================================================


def _process_bist_inst_batch(
    args_tuple: tuple[list[Any], str, bool, list[str], list[float]],
) -> tuple[int, int, list[tuple[datetime, str, str, str, bool, bool, str, Any]]]:
    bist_metas, db_path_str, usd_convert, fx_dates, fx_rates = args_tuple
    db = SQLiteBarMarketDataAdapter(Path(db_path_str), enforce_holdout_lock=True)
    cost = MARKET_COSTS["bist_equity"]
    engine = _CachedFrozen8Engine(enabled_strategies=CORE_8_STRATEGIES)
    total_signals = 0
    total_bars = 0
    out_records: list[tuple[datetime, str, str, str, bool, bool, str, Any]] = []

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
            out_records.extend(_eval_signals_next_open(combined, bars_1d, hl_series, lh_series, cost))
    finally:
        db.close()

    return total_bars, total_signals, out_records


def _summarize_bist_records(
    n_insts: int,
    total_bars: int,
    total_signals: int,
    evaluated: list[tuple[datetime, str, str, str, bool, bool, str, Any]],
    *,
    usd_convert: bool,
) -> dict[str, Any]:
    buckets_all: dict[tuple[str, str], list[tuple[datetime, str, str, Any]]] = {}
    buckets_e1: dict[tuple[str, str], list[tuple[datetime, str, str, Any]]] = {}
    buckets_e2: dict[tuple[str, str], list[tuple[datetime, str, str, Any]]] = {}

    for ts, iid, sig_id, strat_id, in_e1, in_e2, exit_policy, res in evaluated:
        k = (strat_id, exit_policy)
        item = (ts, iid, sig_id, res)
        buckets_all.setdefault(k, []).append(item)
        if in_e1:
            buckets_e1.setdefault(k, []).append(item)
        elif in_e2:
            buckets_e2.setdefault(k, []).append(item)

    rows: list[dict[str, Any]] = []
    dual_era_winners: list[dict[str, Any]] = []
    e1_exps: list[float] = []
    e2_exps: list[float] = []
    all_exps: list[float] = []

    for strat_id in BIST_ELIGIBLE_STRATEGIES:
        for exit_policy in EXIT_POLICIES:
            k = (strat_id, exit_policy)
            all_m = _summarize_chronological(buckets_all.get(k, []), strat_id, exit_policy)
            e1_m = _summarize_chronological(buckets_e1.get(k, []), strat_id, exit_policy)
            e2_m = _summarize_chronological(buckets_e2.get(k, []), strat_id, exit_policy)
            winner = _is_dual_era_winner(e1_m, e2_m)
            if all_m["expectancy_net_r"] is not None:
                all_exps.append(float(all_m["expectancy_net_r"]))
            if e1_m["expectancy_net_r"] is not None:
                e1_exps.append(float(e1_m["expectancy_net_r"]))
            if e2_m["expectancy_net_r"] is not None:
                e2_exps.append(float(e2_m["expectancy_net_r"]))

            row = {
                "market": "bist_equity_usd" if usd_convert else "bist_equity_try",
                "strategy_id": strat_id,
                "exit_policy": exit_policy,
                "label": "DUAL_ERA_WINNER" if winner else "REJECTED",
                "all": all_m,
                "era1_2015_2020": e1_m,
                "era2_2020_2026": e2_m,
            }
            rows.append(row)
            if winner:
                dual_era_winners.append(row)

    dual_era_winners.sort(
        key=lambda r: (r["all"]["expectancy_net_r"] or -1e9, r["all"]["n_closed"]),
        reverse=True,
    )
    ranked_top = sorted(
        [r for r in rows if r["all"]["n_closed"] >= MIN_ERA_CLOSED],
        key=lambda r: (r["all"]["expectancy_net_r"] or -1e9, r["all"]["n_closed"]),
        reverse=True,
    )
    return {
        "instrument_count": n_insts,
        "eligible_strategies": list(BIST_ELIGIBLE_STRATEGIES),
        "combinations_total": len(rows),
        "total_bars_scanned": total_bars,
        "total_signals": total_signals,
        "median_all_exp_r": round(statistics.median(all_exps), 4) if all_exps else None,
        "median_era1_exp_r": round(statistics.median(e1_exps), 4) if e1_exps else None,
        "median_era2_exp_r": round(statistics.median(e2_exps), 4) if e2_exps else None,
        "dual_era_winner_count": len(dual_era_winners),
        "dual_era_winners": dual_era_winners,
        "top_15": ranked_top[:15],
        "results": rows,
    }


def run_bist_usd_vs_try_check(
    instruments: list[Any],
    db_path: Path,
    fx_dates: list[str],
    fx_rates: list[float],
    e6_report_path: Path,
) -> dict[str, Any]:
    bist_metas = [m for m in instruments if classify_market_key(m) == "bist_equity"]
    workers = min(2, os.cpu_count() or 1)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        f_usd = pool.submit(_process_bist_inst_batch, (bist_metas, str(db_path), True, fx_dates, fx_rates))
        f_try = pool.submit(_process_bist_inst_batch, (bist_metas, str(db_path), False, fx_dates, fx_rates))
        u_bars, u_sigs, u_eval = f_usd.result()
        t_bars, t_sigs, t_eval = f_try.result()

    usd_res = _summarize_bist_records(len(bist_metas), u_bars, u_sigs, u_eval, usd_convert=True)
    try_res = _summarize_bist_records(len(bist_metas), t_bars, t_sigs, t_eval, usd_convert=False)

    try_lookup = {(r["strategy_id"], r["exit_policy"]): r for r in try_res["results"]}
    top15_comparison: list[dict[str, Any]] = []
    for r in usd_res["top_15"]:
        t = try_lookup[(r["strategy_id"], r["exit_policy"])]
        top15_comparison.append(
            {
                "strategy_id": r["strategy_id"],
                "exit_policy": r["exit_policy"],
                "usd_label": r["label"],
                "try_label": t["label"],
                "usd_all_exp_r": r["all"]["expectancy_net_r"],
                "usd_era1_exp_r": r["era1_2015_2020"]["expectancy_net_r"],
                "usd_era2_exp_r": r["era2_2020_2026"]["expectancy_net_r"],
                "usd_n": r["all"]["n_closed"],
                "usd_maxdd_r": r["all"]["max_drawdown_r"],
                "try_all_exp_r": t["all"]["expectancy_net_r"],
                "try_era1_exp_r": t["era1_2015_2020"]["expectancy_net_r"],
                "try_era2_exp_r": t["era2_2020_2026"]["expectancy_net_r"],
                "try_n": t["all"]["n_closed"],
                "try_maxdd_r": t["all"]["max_drawdown_r"],
            }
        )

    e6_ref: dict[str, Any] | None = None
    if e6_report_path.exists():
        e6_data = json.loads(e6_report_path.read_text(encoding="utf-8"))
        b_rows = [
            x
            for x in e6_data.get("results", [])
            if x.get("market") == "bist_equity" and x.get("strategy_id") in set(BIST_ELIGIBLE_STRATEGIES)
        ]
        b_wins = [x for x in b_rows if x.get("label") == "DUAL_ERA_WINNER"]
        e6_e1 = [x["era1_2015_2020"]["expectancy_net_r"] for x in b_rows if x["era1_2015_2020"]["expectancy_net_r"] is not None]
        e6_e2 = [x["era2_2020_2026"]["expectancy_net_r"] for x in b_rows if x["era2_2020_2026"]["expectancy_net_r"] is not None]
        e6_ref = {
            "source": str(e6_report_path),
            "execution_model": "close_1x_no_force_close",
            "dual_era_winner_count": len(b_wins),
            "median_era1_exp_r": round(statistics.median(e6_e1), 4) if e6_e1 else None,
            "median_era2_exp_r": round(statistics.median(e6_e2), 4) if e6_e2 else None,
        }

    return {
        "execution_model": "next_open_1x_force_close_at_end_chronological_maxdd",
        "fx_source": str(DEFAULT_USDTRY_PATH),
        "fx_date_range": [fx_dates[0], fx_dates[-1]],
        "bist_usd": usd_res,
        "bist_try_same_protocol": try_res,
        "bist_try_e6_reference": e6_ref,
        "top_15_usd_vs_try": top15_comparison,
    }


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
    btry = bist["bist_try_same_protocol"]

    lines: list[str] = [
        "# FAZ E7 — Kritik Denetim Kontrolleri ve Benchmark Özeti",
        "",
        f"- **Üretim (UTC):** `{report['generated_at_utc']}` | **Süre:** `{report['elapsed_seconds']} sn`",
        f"- **Holdout Kilidi:** `< {report['holdout_lock_cutoff_utc']}` | **Yürütme Modeli:** `next_open_1x` + `force_close_at_end=True` + **Kronolojik MaxDD**",
        "",
        "## 1A. Eşit Ağırlıklı Buy-and-Hold Benchmark (1D, < 2026-05-01)",
        "",
        "| Piyasa | ERA1 Toplam (%) | ERA1 Yıllık (%) | N1 | ERA2 Toplam (%) | ERA2 Yıllık (%) | N2 | ALL Toplam (%) | ALL Yıllık (%) | N_all |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for mk in ("bist_equity", "bist_equity_usd", "us_equity", "crypto", "commodity_spot"):
        e1 = bh[mk]["era1_2015_2020"]
        e2 = bh[mk]["era2_2020_2026"]
        ea = bh[mk]["all_2015_2026"]
        lines.append(
            f"| `{mk}` | {_fmt_num(e1['equal_weight_total_return_pct'], 1, '%')} | "
            f"{_fmt_num(e1['equal_weight_annualized_return_pct'], 1, '%')} | {e1['n_instruments']} | "
            f"{_fmt_num(e2['equal_weight_total_return_pct'], 1, '%')} | "
            f"{_fmt_num(e2['equal_weight_annualized_return_pct'], 1, '%')} | {e2['n_instruments']} | "
            f"{_fmt_num(ea['equal_weight_total_return_pct'], 1, '%')} | "
            f"{_fmt_num(ea['equal_weight_annualized_return_pct'], 1, '%')} | {ea['n_instruments']} |"
        )

    lines.extend(
        [
            "",
            "## 1B. Rastgele Giriş Placebo Monte Carlo (100 Tekrar, `seed=2026`, `~300` İşlem/Dönem)",
            "",
            "| Piyasa | Mod | Çıkış | Ort Exp R | Medyan Exp R | p95 Exp R | ERA1 p95 | ERA2 p95 | DUAL_ERA_WINNER % |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in pl["results"]:
        lines.append(
            f"| `{r['market']}` | `{r['mode']}` | `{r['exit_policy']}` | "
            f"{_fmt_num(r['all']['mean_exp_r'], 4, 'R')} | {_fmt_num(r['all']['median_exp_r'], 4, 'R')} | "
            f"{_fmt_num(r['all']['p95_exp_r'], 4, 'R')} | {_fmt_num(r['era1']['p95_exp_r'], 4, 'R')} | "
            f"{_fmt_num(r['era2']['p95_exp_r'], 4, 'R')} | {r['dual_era_winner_pct']:.1f}% ({r['dual_era_winner_count']}/100) |"
        )

    lines.extend(
        [
            "",
            "## 2. Kripto Common-7 (2018-06-01 Öncesi Sabit 7 Coin — Apples-to-Apples ERA1 vs ERA2)",
            "",
            f"- **Evren (`7` Coin):** `{', '.join(c7['universe'])}`",
            f"- **Medyan ERA1 Exp R (Tüm / N>=30):** `{_fmt_num(c7['median_era1_exp_r_all'], 4, 'R')}` / `{_fmt_num(c7['median_era1_exp_r_n30'], 4, 'R')}` | **Medyan N1:** `{c7['median_n1']}` (Toplam `{c7['total_n1']}`)",
            f"- **Medyan ERA2 Exp R (Tüm / N>=30):** `{_fmt_num(c7['median_era2_exp_r_all'], 4, 'R')}` / `{_fmt_num(c7['median_era2_exp_r_n30'], 4, 'R')}` | **Medyan N2:** `{c7['median_n2']}` (Toplam `{c7['total_n2']}`)",
            f"- **DUAL_ERA_WINNER (N1>=30 & N2>=30 & ExpR>0):** `{c7['dual_era_winner_count']}` / `{c7['combinations_total']}` (Herhangi N>0 ile çift-pozitif: `{c7['dual_positive_any_n_count']}`)",
            "",
            "| Durum | Strateji | Çıkış | N_all | WR | Exp R | Net R | MaxDD | ERA1 Exp R (N1) | ERA2 Exp R (N2) |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |",
        ]
    )
    for r in c7["top_25"][:15]:
        a, e1, e2 = r["all"], r["era1_2015_2020"], r["era2_2020_2026"]
        lines.append(
            f"| `{r['label']}` | `{r['strategy_id']}` | `{r['exit_policy']}` | {a['n_closed']} | "
            f"{_fmt_pct(a['win_rate'])} | {_fmt_num(a['expectancy_net_r'], 4, 'R')} | "
            f"{_fmt_num(a['net_r_sum'], 2, 'R')} | {_fmt_num(a['max_drawdown_r'], 2, 'R')} | "
            f"{_fmt_num(e1['expectancy_net_r'], 4, 'R')} ({e1['n_closed']}) | "
            f"{_fmt_num(e2['expectancy_net_r'], 4, 'R')} ({e2['n_closed']}) |"
        )

    lines.extend(
        [
            "",
            "## 3. BIST 30 USD Bazlı (Enflasyon/Kurdan Arındırılmış) vs Nominal BIST-TRY",
            "",
            f"- **BIST-USD (`next_open_1x`):** Medyan ERA1 `{_fmt_num(busd['median_era1_exp_r'], 4, 'R')}` | Medyan ERA2 `{_fmt_num(busd['median_era2_exp_r'], 4, 'R')}` | Medyan ALL `{_fmt_num(busd['median_all_exp_r'], 4, 'R')}` | **DUAL_ERA_WINNER:** `{busd['dual_era_winner_count']}` / `{busd['combinations_total']}`",
            f"- **Nominal BIST-TRY (`next_open_1x` aynı protokol):** Medyan ERA1 `{_fmt_num(btry['median_era1_exp_r'], 4, 'R')}` | Medyan ERA2 `{_fmt_num(btry['median_era2_exp_r'], 4, 'R')}` | Medyan ALL `{_fmt_num(btry['median_all_exp_r'], 4, 'R')}` | **DUAL_ERA_WINNER:** `{btry['dual_era_winner_count']}` / `{btry['combinations_total']}`",
            "",
            "### BIST-USD En İyi 15 Strateji (Nominal BIST-TRY ile Yan Yana)",
            "",
            "| Strateji | Çıkış | USD Durum | USD Exp R (N) | USD ERA1 | USD ERA2 | USD MaxDD | TRY Durum | TRY Exp R (N) | TRY ERA1 | TRY ERA2 |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |",
        ]
    )
    for r in bist["top_15_usd_vs_try"]:
        lines.append(
            f"| `{r['strategy_id']}` | `{r['exit_policy']}` | `{r['usd_label']}` | "
            f"{_fmt_num(r['usd_all_exp_r'], 4, 'R')} ({r['usd_n']}) | {_fmt_num(r['usd_era1_exp_r'], 4, 'R')} | "
            f"{_fmt_num(r['usd_era2_exp_r'], 4, 'R')} | {_fmt_num(r['usd_maxdd_r'], 2, 'R')} | "
            f"`{r['try_label']}` | {_fmt_num(r['try_all_exp_r'], 4, 'R')} ({r['try_n']}) | "
            f"{_fmt_num(r['try_era1_exp_r'], 4, 'R')} | {_fmt_num(r['try_era2_exp_r'], 4, 'R')} |"
        )
    lines.append("")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="FAZ E7 Audit Controls: Placebo, Buy&Hold, Crypto Common-7, BIST USD.")
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--db", type=Path, default=DEFAULT_LONG_DB_PATH)
    parser.add_argument("--usdtry", type=Path, default=DEFAULT_USDTRY_PATH)
    parser.add_argument("--e6-report", type=Path, default=DEFAULT_E6_REPORT_PATH)
    parser.add_argument("--report-json", type=Path, default=DEFAULT_REPORT_JSON)
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD)
    parser.add_argument("--cache-dir", type=Path, default=Path("/tmp/faz_e7_cache"))
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument(
        "--steps",
        type=str,
        default="bh,c7,bist,placebo,assemble",
        help="Comma-separated steps: bh,c7,bist,placebo,assemble",
    )
    return parser.parse_args()


def _load_or_run_step(name: str, cache_dir: Path, use_cache: bool, fn: Any) -> Any:
    import pickle

    cpath = cache_dir / f"{name}.pkl"
    if use_cache and cpath.exists():
        with cpath.open("rb") as fh:
            return pickle.load(fh)
    val = fn()
    if use_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)
        with cpath.open("wb") as fh:
            pickle.dump(val, fh, protocol=pickle.HIGHEST_PROTOCOL)
    return val


def main() -> None:
    args = parse_args()
    t0 = time.monotonic()
    use_cache = not args.no_cache
    steps = {s.strip().lower() for s in args.steps.split(",") if s.strip()}

    universe = load_universe_config(args.universe, allow_fixture=False)
    instruments = _iter_instruments(universe)
    fx_dates, fx_rates = _load_causal_fx_table(args.usdtry)

    bh_res = None
    c7_res = None
    bist_res = None
    placebo_res = None

    if "bh" in steps or "assemble" in steps:
        print("[1/4] Equal-Weight Buy-and-Hold benchmarks...", flush=True)

        def _do_bh() -> dict[str, Any]:
            db = SQLiteBarMarketDataAdapter(args.db, enforce_holdout_lock=True)
            try:
                return compute_buy_and_hold_benchmarks(instruments, db, fx_dates, fx_rates)
            finally:
                db.close()

        bh_res = _load_or_run_step("step1_bh", args.cache_dir, use_cache, _do_bh)
        print(f"      Done ({time.monotonic() - t0:.1f}s)", flush=True)

    if "c7" in steps or "assemble" in steps:
        print("[2/4] Crypto Common-7 ERA1 vs ERA2 check...", flush=True)
        c7_res = _load_or_run_step(
            "step2_c7", args.cache_dir, use_cache, lambda: run_crypto_common7_check(instruments, args.db)
        )
        print(
            f"      Done ({time.monotonic() - t0:.1f}s) | winners={c7_res['dual_era_winner_count']} | "
            f"med_e1={c7_res['median_era1_exp_r_all']} | med_e2={c7_res['median_era2_exp_r_all']}",
            flush=True,
        )

    if "bist" in steps or "assemble" in steps:
        print("[3/4] BIST-USD vs nominal BIST-TRY check...", flush=True)
        bist_res = _load_or_run_step(
            "step3_bist",
            args.cache_dir,
            use_cache,
            lambda: run_bist_usd_vs_try_check(instruments, args.db, fx_dates, fx_rates, args.e6_report),
        )
        print(
            f"      Done ({time.monotonic() - t0:.1f}s) | USD winners={bist_res['bist_usd']['dual_era_winner_count']} | "
            f"TRY winners={bist_res['bist_try_same_protocol']['dual_era_winner_count']}",
            flush=True,
        )

    if "placebo" in steps or "assemble" in steps:
        print("[4/4] Random-Entry Placebo Monte Carlo (100 reps x 4 markets x 4 exits x 2 modes)...", flush=True)
        placebo_res = _load_or_run_step(
            "step4_placebo",
            args.cache_dir,
            use_cache,
            lambda: run_placebo_suite(instruments, args.db, cache_dir=args.cache_dir, use_cache=use_cache),
        )
        print(f"      Done ({time.monotonic() - t0:.1f}s)", flush=True)

    if "assemble" not in steps:
        print(f"Partial steps {sorted(steps)} complete in {round(time.monotonic() - t0, 3)}s", flush=True)
        return

    report = _to_jsonable(
        {
            "phase": "FAZ_E7_BENCHMARKS_AND_CONTROLS",
            "direction": "long",
            "generated_at_utc": _fmt_ts(datetime.now(timezone.utc)),
            "elapsed_seconds": round(time.monotonic() - t0, 3),
            "db_path": str(args.db),
            "holdout_lock_cutoff_utc": _fmt_ts(SWING_HOLDOUT_START),
            "era1_range_utc": [_fmt_ts(ERA1_START), _fmt_ts(ERA1_END)],
            "era2_range_utc": [_fmt_ts(ERA2_START), _fmt_ts(ERA2_END)],
            "execution_model": "next_open_1x_force_close_at_end_chronological_maxdd",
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
    print(f"FAZ E7 COMPLETE in {report['elapsed_seconds']}s", flush=True)


if __name__ == "__main__":
    main()
