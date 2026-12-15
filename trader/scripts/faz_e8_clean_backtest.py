#!/usr/bin/env python3
from __future__ import annotations

import argparse
import bisect
import csv
import dataclasses
import gzip
import hashlib
import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Sequence

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from faz_e5_candidate_research import (  # noqa: E402
    CANDIDATE_STRATEGIES,
    MARKET_COSTS,
    classify_market_key,
    scan_instrument_timeframe,
)
from trader_engine.instruments import load_universe_config  # noqa: E402
from trader_engine.marketdata.adapter import (  # noqa: E402
    SWING_HOLDOUT_START,
    MarketBar,
    SQLiteBarMarketDataAdapter,
)
from trader_engine.swing import (  # noqa: E402
    FROZEN_8_SPECS,
    STRATEGY_VERSION,
    Frozen8StrategyEngine,
    NotificationStage,
    StrategyOutcome,
    SwingCostProfile,
    evaluate_swing_trade_after_costs,
)
from trader_engine.swing.indicators import (  # noqa: E402
    EPS,
    bollinger_bands,
    confirmed_pivots,
    donchian_channel,
    ema,
    is_finite_num,
    sma,
    volume_sma,
    wilder_atr,
)
from trader_engine.swing.strategies import _apply_short_policy, _extract_ohlcv  # noqa: E402

DEFAULT_UNIVERSE_PATH = Path("trader/config/universe.production.json")
DEFAULT_LONG_DB_PATH = Path("trader/var/faz_d_long_bars.sqlite")
DEFAULT_REPORT_JSON = Path("trader/docs/devir/FAZ_E8_CLEAN_BACKTEST_REPORT.json")
DEFAULT_REPORT_MD = Path("trader/docs/devir/FAZ_E8_CLEAN_BACKTEST_SUMMARY.md")
DEFAULT_REPORT_CSV = Path("trader/docs/devir/AUDIT_FAZ_E8_ALL_RESULTS.csv")
DEFAULT_TRADES_1X = Path("/tmp/e8_trades_next_open_1x.jsonl.gz")
DEFAULT_TRADES_2X = Path("/tmp/e8_trades_next_open_2x.jsonl.gz")
DEFAULT_TRADES_DELAY_2X = Path("/tmp/e8_trades_next_open_delay_2x.jsonl.gz")

HISTORY_START = datetime(2014, 1, 1, 0, 0, tzinfo=timezone.utc)
ERA1_START = datetime(2015, 1, 1, 0, 0, tzinfo=timezone.utc)
ERA1_END = datetime(2020, 1, 1, 0, 0, tzinfo=timezone.utc)
ERA2_START = datetime(2020, 1, 1, 0, 0, tzinfo=timezone.utc)
ERA2_END = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)

CORE_8_STRATEGIES: tuple[str, ...] = (
    "S01A",
    "S01B",
    "S02A",
    "S02B",
    "S03A",
    "S03B",
    "S04A",
    "S05A",
)
ALL_32_STRATEGIES: tuple[str, ...] = CORE_8_STRATEGIES + CANDIDATE_STRATEGIES
EXIT_POLICIES: tuple[str, ...] = ("EX-B", "EX-D", "EX-F", "EX-G")
TIMEFRAME_PAIRS: tuple[tuple[str, str], ...] = (("4h", "1d"), ("1d", "1w"))
SCENARIO_NAMES: tuple[str, ...] = ("next_open_1x", "next_open_2x_cost", "next_open_delay_2x")
FORWARD_BARS_LIMIT = 120
COOLDOWN_BARS = 3
MIN_ERA_CLOSED = 30
MIN_RISK_ATR_MULT = 0.25
DELAY_SLIP_ATR_MULT = 0.25
MAX_LATE_ENTRY_DRIFT_ATR = 1.0
OUTLIER_ABS_R_THRESHOLD = 20.0

MARKET_COSTS_2X: dict[str, SwingCostProfile] = {
    k: SwingCostProfile(
        fee_bps_per_side=v.fee_bps_per_side * 2.0,
        entry_slip_bps=v.entry_slip_bps * 2.0,
        exit_slip_bps=v.exit_slip_bps * 2.0,
        stop_slip_bps=v.stop_slip_bps * 2.0,
    )
    for k, v in MARKET_COSTS.items()
}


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


def build_forward_filled_pivot_series(
    highs: list[float],
    lows: list[float],
    *,
    n: int = 3,
) -> tuple[list[float | None], list[float | None]]:
    """Build causal forward-filled confirmed_hls (pivot lows) and confirmed_lhs (pivot highs) series."""
    length = len(highs)
    hl_series: list[float | None] = [None] * length
    lh_series: list[float | None] = [None] * length
    if length < 2 * n + 1:
        return hl_series, lh_series

    ph_list, pl_list = confirmed_pivots(highs, lows, n=n)
    pl_sorted = sorted([(int(p), float(price)) for p, price in pl_list], key=lambda x: x[0])
    ph_sorted = sorted([(int(p), float(price)) for p, price in ph_list], key=lambda x: x[0])

    pl_ptr = 0
    cur_hl: float | None = None
    ph_ptr = 0
    cur_lh: float | None = None

    for i in range(length):
        while pl_ptr < len(pl_sorted) and pl_sorted[pl_ptr][0] + n <= i:
            cur_hl = pl_sorted[pl_ptr][1]
            pl_ptr += 1
        while ph_ptr < len(ph_sorted) and ph_sorted[ph_ptr][0] + n <= i:
            cur_lh = ph_sorted[ph_ptr][1]
            ph_ptr += 1
        hl_series[i] = cur_hl
        lh_series[i] = cur_lh

    return hl_series, lh_series


class _SeqSlice(Sequence[Any]):
    """Zero-copy prefix view over a precomputed list supporting negative indexing and slicing."""

    __slots__ = ("_seq", "_len")

    def __init__(self, seq: Sequence[Any], length: int) -> None:
        self._seq = seq
        self._len = length

    def __len__(self) -> int:
        return self._len

    def __getitem__(self, idx: int | slice) -> Any:
        if isinstance(idx, slice):
            start, stop, step = idx.indices(self._len)
            return self._seq[start:stop:step]
        if idx < 0:
            idx += self._len
        if idx < 0 or idx >= self._len:
            raise IndexError("index out of range")
        return self._seq[idx]


class _CachedFrozen8Engine(Frozen8StrategyEngine):
    """Exact prefix-equivalent cached Frozen8StrategyEngine."""

    def __init__(self, *, enabled_strategies: Sequence[str] | None = None, s03a_channel_mode: str = "DC_CLOSE") -> None:
        super().__init__(enabled_strategies=enabled_strategies, s03a_channel_mode=s03a_channel_mode)  # type: ignore[arg-type]
        self._raw_bars: dict[tuple[str, str], list[MarketBar]] = {}
        self._complete_bars: dict[tuple[str, str], list[MarketBar]] = {}
        self._complete_close_ts: dict[tuple[str, str], list[datetime]] = {}
        self._complete_ohlcv: dict[tuple[str, str], tuple[list[float], list[float], list[float], list[float], list[float]]] = {}
        self._raw_prefix_complete: dict[tuple[str, str], list[int]] = {}
        self._is_strictly_sorted: dict[tuple[str, str], bool] = {}
        self._full_series: dict[tuple[str, str, str, tuple[Any, ...]], Any] = {}

    def register_bars(self, iid: str, tf: str, bars: Sequence[MarketBar]) -> None:
        tf_l = tf.lower()
        raw = list(bars)
        self._raw_bars[(iid, tf_l)] = raw
        strictly_sorted = all(raw[i].close_ts < raw[i + 1].close_ts for i in range(len(raw) - 1))
        self._is_strictly_sorted[(iid, tf_l)] = strictly_sorted

        complete_bars: list[MarketBar] = []
        prefix_complete: list[int] = []
        cnt = 0
        for b in raw:
            if b.is_complete:
                complete_bars.append(b)
                cnt += 1
            prefix_complete.append(cnt)

        self._complete_bars[(iid, tf_l)] = complete_bars
        self._complete_close_ts[(iid, tf_l)] = [b.close_ts for b in complete_bars]
        self._complete_ohlcv[(iid, tf_l)] = _extract_ohlcv(complete_bars)
        self._raw_prefix_complete[(iid, tf_l)] = prefix_complete

    def _compute_full_from_ohlcv(
        self,
        ohlcv: tuple[list[float], list[float], list[float], list[float], list[float]],
        name: str,
        params: tuple[Any, ...],
    ) -> Any:
        _, lh, ll, lc, lv = ohlcv
        if name == "atr":
            return wilder_atr(lh, ll, lc, int(params[0]))
        if name == "ema":
            return ema(lc, int(params[0]))
        if name == "sma":
            return sma(lc, int(params[0]))
        if name == "vsma":
            return volume_sma(lv, int(params[0]))
        if name == "bb":
            return bollinger_bands(lc, int(params[0]), float(params[1]))
        if name.startswith("dc_"):
            suffix = name[3:]
            mode = "DC_HIGH_LOW" if suffix == "hl" else suffix
            return donchian_channel(lh, ll, lc, int(params[0]), mode)
        return None

    def _get_series(self, iid: str, tf: str, bars: Sequence[MarketBar], name: str, params: tuple[Any, ...], fn):
        tf_l = tf.lower()
        ohlcv = self._complete_ohlcv.get((iid, tf_l))
        if ohlcv is None or not bars:
            return super()._get_series(iid, tf, bars, name, params, fn)

        if isinstance(bars, _SeqSlice):
            end = len(bars)
            key = (iid, tf_l, name, params)
            full = self._full_series.get(key)
            if full is None:
                full = self._compute_full_from_ohlcv(ohlcv, name, params)
                if full is None:
                    return super()._get_series(iid, tf, bars, name, params, fn)
                self._full_series[key] = full
            if isinstance(full, tuple):
                return tuple(_SeqSlice(s, end) for s in full)
            return _SeqSlice(full, end)

        complete_bars = self._complete_bars.get((iid, tf_l))
        if (
            complete_bars
            and len(bars) <= len(complete_bars)
            and bars[0] == complete_bars[0]
            and bars[-1] == complete_bars[len(bars) - 1]
        ):
            end = len(bars)
            key = (iid, tf_l, name, params)
            full = self._full_series.get(key)
            if full is None:
                full = self._compute_full_from_ohlcv(ohlcv, name, params)
                if full is None:
                    return super()._get_series(iid, tf, bars, name, params, fn)
                self._full_series[key] = full
            if isinstance(full, tuple):
                return tuple(s[:end] for s in full)
            return full[:end]

        return super()._get_series(iid, tf, bars, name, params, fn)

    def _is_raw_prefix(self, iid: str, tf_l: str, bars: Sequence[MarketBar], *, allow_empty: bool) -> bool:
        raw = self._raw_bars.get((iid, tf_l))
        if raw is None or not self._is_strictly_sorted.get((iid, tf_l), False):
            return False
        n = len(bars)
        if n == 0:
            return allow_empty
        if n > len(raw):
            return False
        return (bars[0] is raw[0] or bars[0] == raw[0]) and (bars[-1] is raw[n - 1] or bars[-1] == raw[n - 1])

    def evaluate_strategy(
        self,
        strategy_id: str,
        *,
        meta: Any,
        timeframe: str,
        ltf_bars: Sequence[MarketBar],
        htf_bars: Sequence[MarketBar],
        decision_ts: datetime,
        has_open_long: bool = False,
    ) -> StrategyOutcome:
        spec = FROZEN_8_SPECS[strategy_id]
        tf = timeframe.lower()
        if tf not in spec.trigger_tfs:
            return StrategyOutcome(
                strategy_id, STRATEGY_VERSION, meta.instrument_id, tf, "",
                NotificationStage.WATCHLIST, None, decision_ts, reason="unsupported_timeframe",
            )
        htf = spec.htf_map[tf]
        iid = meta.instrument_id

        if not (
            self._is_raw_prefix(iid, tf, ltf_bars, allow_empty=False)
            and self._is_raw_prefix(iid, htf, htf_bars, allow_empty=True)
        ):
            return super().evaluate_strategy(
                strategy_id,
                meta=meta,
                timeframe=timeframe,
                ltf_bars=ltf_bars,
                htf_bars=htf_bars,
                decision_ts=decision_ts,
                has_open_long=has_open_long,
            )

        ltf_prefix_complete = self._raw_prefix_complete[(iid, tf)][len(ltf_bars) - 1]
        ltf_ts_end = bisect.bisect_right(self._complete_close_ts[(iid, tf)], decision_ts)
        end_ltf = min(ltf_prefix_complete, ltf_ts_end)

        if len(htf_bars) == 0:
            end_htf = 0
        else:
            htf_prefix_complete = self._raw_prefix_complete[(iid, htf)][len(htf_bars) - 1]
            htf_ts_end = bisect.bisect_right(self._complete_close_ts[(iid, htf)], decision_ts)
            end_htf = min(htf_prefix_complete, htf_ts_end)

        if end_ltf < spec.ltf_min_bars or (spec.htf_min_bars > 0 and end_htf < spec.htf_min_bars):
            return StrategyOutcome(
                strategy_id, STRATEGY_VERSION, iid, tf, htf,
                NotificationStage.WATCHLIST, None, decision_ts, reason="insufficient_warmup_history",
            )

        ltf_c = _SeqSlice(self._complete_bars[(iid, tf)], end_ltf)
        htf_c = _SeqSlice(self._complete_bars[(iid, htf)], end_htf)
        lo_f, lh_f, ll_f, lc_f, lv_f = self._complete_ohlcv[(iid, tf)]
        _, hh_f, hl_f, hc_f, _ = self._complete_ohlcv[(iid, htf)]
        lo = _SeqSlice(lo_f, end_ltf)
        lh = _SeqSlice(lh_f, end_ltf)
        ll = _SeqSlice(ll_f, end_ltf)
        lc = _SeqSlice(lc_f, end_ltf)
        lv = _SeqSlice(lv_f, end_ltf)
        hh = _SeqSlice(hh_f, end_htf)
        hl = _SeqSlice(hl_f, end_htf)
        hc = _SeqSlice(hc_f, end_htf)

        t = end_ltf - 1
        atr14 = self._get_series(iid, tf, ltf_c, "atr", (14,), lambda: wilder_atr(lh, ll, lc, 14))
        atr_t = atr14[t]
        if not is_finite_num(atr_t) or atr_t <= 0 or not is_finite_num(lc[t]):
            return StrategyOutcome(
                strategy_id, STRATEGY_VERSION, iid, tf, htf,
                NotificationStage.WATCHLIST, None, decision_ts, reason="zero_or_nan_atr",
            )

        if strategy_id == "S01A":
            out = self._eval_s01a(iid, tf, htf, ltf_c, htf_c, lo, lh, ll, lc, hc, atr_t, decision_ts, meta.tick_size)
        elif strategy_id == "S01B":
            out = self._eval_s01b(iid, tf, htf, ltf_c, htf_c, lo, lh, ll, lc, hh, hl, hc, atr_t, decision_ts, meta.tick_size)
        elif strategy_id in ("S02A", "S02B"):
            out = self._eval_s02(strategy_id, iid, tf, htf, ltf_c, htf_c, lo, lh, ll, lc, lv, hc, atr_t, decision_ts, meta.tick_size)
        elif strategy_id == "S03A":
            out = self._eval_s03a(iid, tf, htf, ltf_c, lh, ll, lc, atr_t, decision_ts, meta.tick_size)
        elif strategy_id == "S03B":
            out = self._eval_s03b(iid, tf, htf, ltf_c, lh, ll, lc, lv, atr_t, decision_ts, meta.tick_size)
        elif strategy_id == "S04A":
            out = self._eval_s04a(iid, tf, htf, ltf_c, htf_c, lc, hc, atr_t, decision_ts, meta.tick_size)
        elif strategy_id == "S05A":
            out = self._eval_s05a(iid, tf, htf, ltf_c, htf_c, lh, ll, lc, hc, atr_t, decision_ts, meta.tick_size)
        else:
            raise ValueError(f"Bilinmeyen strateji: {strategy_id}")

        out = dataclasses.replace(out, signal_bar_close_ts=ltf_c[t].close_ts, atr14=float(atr_t))
        return _apply_short_policy(meta, out, has_open_long=has_open_long)


def scan_core8_long_signals(
    engine: Frozen8StrategyEngine,
    meta: Any,
    ltf_bars: list[MarketBar],
    htf_bars: list[MarketBar],
    *,
    timeframe: str,
    atr14: list[float],
) -> list[dict[str, Any]]:
    """Scan Core-8 long signals causally, stepping FSMs on every bar (including warmup & cooldown)."""
    if len(ltf_bars) < 60 or not htf_bars:
        return []

    eligible_strats = [s for s in CORE_8_STRATEGIES if timeframe in FROZEN_8_SPECS[s].trigger_tfs]
    if not eligible_strats:
        return []

    htf_close_ts = [b.close_ts for b in htf_bars]
    last_fired: dict[str, int] = {s: -10_000 for s in eligible_strats}
    signals: list[dict[str, Any]] = []

    for t in range(55, len(ltf_bars) - 1):
        bar = ltf_bars[t]
        if bar.close_ts >= SWING_HOLDOUT_START:
            break

        h_end = bisect.bisect_right(htf_close_ts, bar.close_ts)
        ltf_prefix = ltf_bars[: t + 1]
        htf_prefix = htf_bars[:h_end]
        in_era_window = ERA1_START <= bar.close_ts < ERA2_END
        a_t = atr14[t]

        for strat_id in eligible_strats:
            outcome = engine.evaluate_strategy(
                strat_id,
                meta=meta,
                timeframe=timeframe,
                ltf_bars=ltf_prefix,
                htf_bars=htf_prefix,
                decision_ts=bar.close_ts,
                has_open_long=False,
            )
            if not in_era_window:
                continue
            if t - last_fired[strat_id] < COOLDOWN_BARS:
                continue
            if str(getattr(outcome, "direction", "")).lower() != "long":
                continue
            stage = getattr(outcome, "stage", None)
            if getattr(stage, "name", str(stage)) != "ENTRY_READY":
                continue
            initial_stop = getattr(outcome, "initial_stop", None)
            if initial_stop is None or not is_finite_num(initial_stop):
                continue
            if not is_finite_num(a_t) or float(a_t) <= 0.0:
                continue

            last_fired[strat_id] = t
            signals.append(
                {
                    "bar_index": t,
                    "signal_id": f"{strat_id}|{meta.instrument_id}|{timeframe}|{_fmt_ts(bar.close_ts)}|long",
                    "instrument_id": meta.instrument_id,
                    "strategy_id": strat_id,
                    "timeframe": timeframe,
                    "decision_ts": bar.close_ts,
                    "signal_close": float(bar.close),
                    "initial_stop": float(initial_stop),
                    "entry_atr": float(a_t),
                }
            )

    return signals


def summarize_chronological_trades(trades: list[tuple[str, str, str, float, bool]]) -> dict[str, Any]:
    """Compute summary metrics with MaxDD in chronological order, plus trimmed expectancy and outlier count."""
    if not trades:
        return {
            "n_closed": 0,
            "win_rate": None,
            "net_r_sum": 0.0,
            "expectancy_net_r": None,
            "trimmed_exp_r_1pct": None,
            "n_outliers_gt_20r": 0,
            "profit_factor_net": None,
            "max_drawdown_r": 0.0,
            "n_forced_mtm": 0,
        }

    ordered = sorted(trades, key=lambda x: (x[0], x[1], x[2]))
    n = len(ordered)
    wins = 0
    net_sum = 0.0
    pos_sum = 0.0
    neg_sum = 0.0
    n_forced_mtm = 0
    n_outliers_gt_20r = 0
    eq = 0.0
    peak = 0.0
    max_dd = 0.0
    net_rs: list[float] = []

    for _, _, _, net_r, is_mtm in ordered:
        net_rs.append(net_r)
        if abs(net_r) > OUTLIER_ABS_R_THRESHOLD:
            n_outliers_gt_20r += 1
        if net_r > 0.0:
            wins += 1
            pos_sum += net_r
        elif net_r < 0.0:
            neg_sum += -net_r
        net_sum += net_r
        if is_mtm:
            n_forced_mtm += 1
        eq += net_r
        if eq > peak:
            peak = eq
        dd = peak - eq
        if dd > max_dd:
            max_dd = dd

    if n >= 20:
        k = max(1, int(n * 0.01))
        sorted_rs = sorted(net_rs)
        trimmed_slice = sorted_rs[k : n - k]
        trimmed_exp = sum(trimmed_slice) / len(trimmed_slice)
    else:
        trimmed_exp = net_sum / n

    pf = (pos_sum / neg_sum) if neg_sum > EPS else (999.0 if pos_sum > 0.0 else 0.0)
    return {
        "n_closed": n,
        "win_rate": round(wins / n, 4),
        "net_r_sum": round(net_sum, 4),
        "expectancy_net_r": round(net_sum / n, 4),
        "trimmed_exp_r_1pct": round(trimmed_exp, 4),
        "n_outliers_gt_20r": n_outliers_gt_20r,
        "profit_factor_net": round(pf, 4),
        "max_drawdown_r": round(max_dd, 4),
        "n_forced_mtm": n_forced_mtm,
    }


def _compute_equal_era_exp_r(era1: dict[str, Any], era2: dict[str, Any]) -> float | None:
    e1_n = int(era1.get("n_closed", 0))
    e2_n = int(era2.get("n_closed", 0))
    e1 = era1.get("expectancy_net_r")
    e2 = era2.get("expectancy_net_r")
    if e1_n < MIN_ERA_CLOSED or e2_n < MIN_ERA_CLOSED or e1 is None or e2 is None:
        return None
    return round((float(e1) + float(e2)) / 2.0, 4)


def _is_dual_era_winner(era1: dict[str, Any], era2: dict[str, Any]) -> bool:
    e1 = era1.get("expectancy_net_r")
    e2 = era2.get("expectancy_net_r")
    if e1 is None or e2 is None:
        return False
    return (
        int(era1.get("n_closed", 0)) >= MIN_ERA_CLOSED
        and int(era2.get("n_closed", 0)) >= MIN_ERA_CLOSED
        and float(e1) > 0.0
        and float(e2) > 0.0
    )


def _process_instrument(args_tuple: tuple[Any, str]) -> dict[str, Any]:
    meta, db_path_str = args_tuple
    db = SQLiteBarMarketDataAdapter(Path(db_path_str), enforce_holdout_lock=True)
    engine = _CachedFrozen8Engine(enabled_strategies=CORE_8_STRATEGIES)
    market_key = classify_market_key(meta)
    cost_1x = MARKET_COSTS[market_key]
    cost_2x = MARKET_COSTS_2X[market_key]
    end_read = SWING_HOLDOUT_START - timedelta(seconds=1)

    bars_scanned = 0
    core8_signals_cnt = 0
    cand_signals_cnt = 0
    skip_counts = {
        "skipped_no_future": 0,
        "skipped_gap_below_stop": 0,
        "skipped_min_risk_dist": 0,
        "skipped_late_entry_drift": 0,
        "skipped_delay_below_stop": 0,
        "skipped_zero_risk": 0,
        "evaluated_signals": 0,
    }
    boundary_counts: dict[str, dict[str, int]] = {
        sc: {"era1_trades": 0, "crosses_era_boundary": 0} for sc in SCENARIO_NAMES
    }
    # Compact tuples per scenario for summary aggregation:
    # (market_key, era, strat_id, exit_policy, exit_ts_iso, decision_ts_iso, iid, net_r, is_forced_mtm)
    summary_tuples: dict[str, list[tuple[str, str, str, str, str, str, str, float, bool]]] = {
        sc: [] for sc in SCENARIO_NAMES
    }
    export_1x: list[dict[str, Any]] = []
    export_2x: list[dict[str, Any]] = []
    export_delay_2x: list[dict[str, Any]] = []

    try:
        tf_cache: dict[str, list[MarketBar]] = {}
        for tf in ("4h", "1d", "1w"):
            bars = [
                b
                for b in db.read_history(meta.instrument_id, tf, HISTORY_START, end_read)
                if b.close_ts < SWING_HOLDOUT_START
            ]
            tf_cache[tf] = bars
            engine.register_bars(meta.instrument_id, tf, bars)
            bars_scanned += len(bars)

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

            core_signals = scan_core8_long_signals(
                engine,
                meta,
                ltf_bars,
                htf_bars,
                timeframe=ltf,
                atr14=atr14,
            )
            cand_signals = [
                s
                for s in scan_instrument_timeframe(
                    ltf_bars,
                    htf_bars,
                    instrument_id=meta.instrument_id,
                    timeframe=ltf,
                    lh_series=lh_series,
                )
                if ERA1_START <= s["decision_ts"] < ERA2_END
            ]

            core8_signals_cnt += len(core_signals)
            cand_signals_cnt += len(cand_signals)
            combined_signals = core_signals + cand_signals

            for sig in combined_signals:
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
                initial_stop = float(sig["initial_stop"])
                raw_atr = atr14[t_idx] if t_idx < len(atr14) else sig["entry_atr"]
                entry_atr = float(raw_atr) if is_finite_num(raw_atr) and float(raw_atr) > 0.0 else float(sig["entry_atr"])
                signal_close = float(sig.get("signal_close", sig.get("entry_price", ltf_bars[t_idx].close)))

                if next_open <= initial_stop:
                    skip_counts["skipped_gap_below_stop"] += 1
                    continue
                if not is_finite_num(entry_atr) or entry_atr <= 0.0 or abs(next_open - initial_stop) <= EPS:
                    skip_counts["skipped_zero_risk"] += 1
                    continue
                if next_open - initial_stop < MIN_RISK_ATR_MULT * entry_atr:
                    skip_counts["skipped_min_risk_dist"] += 1
                    continue

                skip_counts["evaluated_signals"] += 1

                # Zero look-ahead causal delay scenario
                delay_valid = False
                delay_entry = next_open + DELAY_SLIP_ATR_MULT * entry_atr
                if next_open - signal_close > MAX_LATE_ENTRY_DRIFT_ATR * entry_atr:
                    skip_counts["skipped_late_entry_drift"] += 1
                elif delay_entry <= initial_stop or (delay_entry - initial_stop < MIN_RISK_ATR_MULT * entry_atr):
                    skip_counts["skipped_delay_below_stop"] += 1
                else:
                    delay_valid = True

                hls_slice = hl_series[win_start : win_start + len(fut)]
                lhs_slice = lh_series[win_start : win_start + len(fut)]
                atr_slice = atr14[win_start : win_start + len(fut)]

                decision_ts: datetime = sig["decision_ts"]
                decision_ts_iso = _fmt_ts(decision_ts)
                entry_ts_iso = _fmt_ts(fut[0].open_ts)
                era = "ERA1" if decision_ts < ERA1_END else "ERA2"
                strat_id = str(sig["strategy_id"])
                tf_str = str(sig["timeframe"])

                scenario_configs: list[tuple[str, float, SwingCostProfile]] = [
                    ("next_open_1x", next_open, cost_1x),
                    ("next_open_2x_cost", next_open, cost_2x),
                ]
                if delay_valid:
                    scenario_configs.append(("next_open_delay_2x", delay_entry, cost_2x))

                for exit_policy in EXIT_POLICIES:
                    for sc_name, sc_entry_px, sc_cost in scenario_configs:
                        res = evaluate_swing_trade_after_costs(
                            signal_id=sig["signal_id"],
                            instrument_id=meta.instrument_id,
                            strategy_id=strat_id,
                            timeframe=tf_str,
                            exit_policy=exit_policy,
                            direction="long",
                            entry_price=sc_entry_px,
                            initial_stop=initial_stop,
                            entry_atr=entry_atr,
                            future_bars=fut,
                            cost=sc_cost,
                            allow_holdout=False,
                            atr14_series=atr_slice,
                            confirmed_hls=hls_slice,
                            confirmed_lhs=lhs_slice,
                            force_close_at_end=True,
                        )
                        if not res.closed or res.bars_held <= 0:
                            continue
                        exit_dt = fut[res.bars_held - 1].close_ts
                        exit_ts_iso = _fmt_ts(exit_dt)
                        crosses = (era == "ERA1") and (exit_dt >= ERA1_END)
                        if era == "ERA1":
                            boundary_counts[sc_name]["era1_trades"] += 1
                            if crosses:
                                boundary_counts[sc_name]["crosses_era_boundary"] += 1
                        is_mtm = res.exit_reason == "forced_mtm_end"
                        summary_tuples[sc_name].append(
                            (
                                market_key,
                                era,
                                strat_id,
                                exit_policy,
                                exit_ts_iso,
                                decision_ts_iso,
                                meta.instrument_id,
                                float(res.net_r),
                                is_mtm,
                            )
                        )
                        rec = {
                            "decision_ts": decision_ts_iso,
                            "entry_ts": entry_ts_iso,
                            "exit_ts": exit_ts_iso,
                            "instrument_id": meta.instrument_id,
                            "market": market_key,
                            "strategy_id": strat_id,
                            "timeframe": tf_str,
                            "exit_policy": exit_policy,
                            "entry_price": float(res.entry_price),
                            "initial_stop": float(res.initial_stop),
                            "net_r": float(res.net_r),
                            "gross_r": float(res.gross_r),
                            "cost_r": float(res.cost_r),
                            "bars_held": int(res.bars_held),
                            "exit_reason": str(res.exit_reason),
                            "era": era,
                        }
                        if sc_name == "next_open_1x":
                            export_1x.append(rec)
                        elif sc_name == "next_open_2x_cost":
                            export_2x.append(rec)
                        else:
                            export_delay_2x.append(rec)
    finally:
        if hasattr(db, "close"):
            db.close()

    return {
        "instrument_id": meta.instrument_id,
        "bars_scanned": bars_scanned,
        "core8_signals": core8_signals_cnt,
        "candidate_signals": cand_signals_cnt,
        "skip_counts": skip_counts,
        "boundary_counts": boundary_counts,
        "summary_tuples": summary_tuples,
        "export_1x": export_1x,
        "export_2x": export_2x,
        "export_delay_2x": export_delay_2x,
    }


def _fmt_md(v: Any, digits: int = 4, suffix: str = "") -> str:
    if v is None:
        return "-"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "-"
    return "-" if not math.isfinite(f) else f"{f:.{digits}f}{suffix}"


def _fmt_pct(v: Any) -> str:
    if v is None:
        return "-"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "-"
    return "-" if not math.isfinite(f) else f"{f * 100.0:.1f}%"


def _fmt_csv_num(v: Any, digits: int = 4) -> str:
    if v is None:
        return ""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return ""
    return "" if not math.isfinite(f) else f"{f:.{digits}f}"


def render_summary_markdown(report: dict[str, Any]) -> str:
    skips = report["skip_counts"]
    bc = report["boundary_crossing_counts"]
    sc1 = report["scenarios"]["next_open_1x"]
    sc2 = report["scenarios"]["next_open_2x_cost"]
    sc3 = report["scenarios"]["next_open_delay_2x"]

    lines: list[str] = [
        "# FAZ E8 — Temizlenmiş & Denetlenmiş Çift Dönem (2015–2020 vs 2020–2026) Backtest Özeti",
        "",
        f"- **Üretim (UTC):** `{report['generated_at_utc']}` | **Süre:** `{report['elapsed_seconds']} sn`",
        f"- **Enstrüman:** `{report['instruments_scanned']}` / `{report['instruments_requested']}` | **Taranan Bar:** `{report['total_bars_scanned']}`",
        f"- **Holdout Kilidi:** `< {report['holdout_lock_cutoff_utc']}` | **ERA1:** `2015–2020` | **ERA2:** `2020–2026`",
        f"- **Ham Sinyal:** `{report['total_raw_signals']}` (Çekirdek 8: `{report['core8_signals']}`, Aday 24: `{report['candidate_signals']}`)",
        (
            f"- **Atlanan Sinyaller:** `no_future={skips['skipped_no_future']}`, "
            f"`gap_below_stop={skips['skipped_gap_below_stop']}`, "
            f"`min_risk_dist={skips['skipped_min_risk_dist']}`, "
            f"`late_entry_drift={skips['skipped_late_entry_drift']}`, "
            f"`delay_below_stop={skips['skipped_delay_below_stop']}`, "
            f"`zero_risk={skips['skipped_zero_risk']}` | "
            f"**Değerlendirilen (1x/2x):** `{skips['evaluated_signals']}`"
        ),
        "",
        "## Senaryo Karşılaştırma Özeti",
        "",
        "| Senaryo | Giriş Fiyatı | Maliyet | İşlem Sayısı | Out>20R | Forced MTM | ERA1→ERA2 Sınır Geçen | DUAL_ERA_WINNER |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
        f"| `next_open_1x` | `fut[0].open` | `1x` | {sc1['total_trades_evaluated']} | {sc1['total_outliers_gt_20r']} | {sc1['total_forced_mtm']} | {bc['next_open_1x']['crosses_era_boundary']} ({_fmt_pct(bc['next_open_1x']['crosses_era_boundary_pct'])}) | **{sc1['dual_era_winner_count']}** |",
        f"| `next_open_2x_cost` | `fut[0].open` | `2x` | {sc2['total_trades_evaluated']} | {sc2['total_outliers_gt_20r']} | {sc2['total_forced_mtm']} | {bc['next_open_2x_cost']['crosses_era_boundary']} ({_fmt_pct(bc['next_open_2x_cost']['crosses_era_boundary_pct'])}) | **{sc2['dual_era_winner_count']}** |",
        f"| `next_open_delay_2x` | `open+0.25*ATR (drift<=1.0*ATR)` | `2x` | {sc3['total_trades_evaluated']} | {sc3['total_outliers_gt_20r']} | {sc3['total_forced_mtm']} | {bc['next_open_delay_2x']['crosses_era_boundary']} ({_fmt_pct(bc['next_open_delay_2x']['crosses_era_boundary_pct'])}) | **{sc3['dual_era_winner_count']}** |",
        "",
        "## İlk 30 DUAL_ERA_WINNER (`next_open_1x` Sıralı — 3 Senaryo Karşılaştırmalı)",
        "",
        "| Piyasa | Strateji | Çıkış | N | WR | 1x ExpR | Trim1% | EqEra ExpR | 2x ExpR | Delay+2x ExpR | Out>20R | 1x PF | 1x MaxDD | ERA1 ExpR (N) | ERA2 ExpR (N) |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
    ]

    r2_map = {(r["market"], r["strategy_id"], r["exit_policy"]): r for r in sc2["results"]}
    r3_map = {(r["market"], r["strategy_id"], r["exit_policy"]): r for r in sc3["results"]}
    winners = sc1.get("dual_era_winners") or []
    if winners:
        for r in winners[:30]:
            k = (r["market"], r["strategy_id"], r["exit_policy"])
            a, e1, e2 = r["all"], r["era1_2015_2020"], r["era2_2020_2026"]
            exp2 = r2_map[k]["all"]["expectancy_net_r"]
            exp3 = r3_map[k]["all"]["expectancy_net_r"]
            lines.append(
                f"| `{r['market']}` | `{r['strategy_id']}` | `{r['exit_policy']}` | {a['n_closed']} | "
                f"{_fmt_pct(a['win_rate'])} | {_fmt_md(a['expectancy_net_r'], 4, 'R')} | "
                f"{_fmt_md(a['trimmed_exp_r_1pct'], 4, 'R')} | {_fmt_md(r.get('equal_era_exp_r'), 4, 'R')} | "
                f"{_fmt_md(exp2, 4, 'R')} | {_fmt_md(exp3, 4, 'R')} | {a['n_outliers_gt_20r']} | "
                f"{_fmt_md(a['profit_factor_net'], 2)} | {_fmt_md(a['max_drawdown_r'], 2, 'R')} | "
                f"{_fmt_md(e1['expectancy_net_r'], 4, 'R')} ({e1['n_closed']}) | "
                f"{_fmt_md(e2['expectancy_net_r'], 4, 'R')} ({e2['n_closed']}) |"
            )
    else:
        lines.append("| - | Kriteri geçen kombinasyon bulunamadı | - | 0 | - | - | - | - | - | - | 0 | - | - | - | - |")

    lines.extend(
        [
            "",
            "## En Dayanıklı İlk 20 (`next_open_delay_2x` DUAL_ERA_WINNER)",
            "",
            "| Piyasa | Strateji | Çıkış | N | WR | Delay+2x ExpR | Trim1% | EqEra ExpR | Out>20R | PF | MaxDD | ERA1 ExpR (N) | ERA2 ExpR (N) |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
        ]
    )
    w3 = sc3.get("dual_era_winners") or []
    if w3:
        for r in w3[:20]:
            a, e1, e2 = r["all"], r["era1_2015_2020"], r["era2_2020_2026"]
            lines.append(
                f"| `{r['market']}` | `{r['strategy_id']}` | `{r['exit_policy']}` | {a['n_closed']} | "
                f"{_fmt_pct(a['win_rate'])} | {_fmt_md(a['expectancy_net_r'], 4, 'R')} | "
                f"{_fmt_md(a['trimmed_exp_r_1pct'], 4, 'R')} | {_fmt_md(r.get('equal_era_exp_r'), 4, 'R')} | "
                f"{a['n_outliers_gt_20r']} | {_fmt_md(a['profit_factor_net'], 2)} | {_fmt_md(a['max_drawdown_r'], 2, 'R')} | "
                f"{_fmt_md(e1['expectancy_net_r'], 4, 'R')} ({e1['n_closed']}) | "
                f"{_fmt_md(e2['expectancy_net_r'], 4, 'R')} ({e2['n_closed']}) |"
            )
    else:
        lines.append("| - | Kriteri geçen kombinasyon bulunamadı | - | 0 | - | - | - | - | 0 | - | - | - | - |")

    lines.append("")
    return "\n".join(lines)


def write_results_csv(
    csv_path: Path,
    scenarios: dict[str, dict[str, Any]],
) -> None:
    r1_map = {(r["market"], r["strategy_id"], r["exit_policy"]): r for r in scenarios["next_open_1x"]["results"]}
    r2_map = {(r["market"], r["strategy_id"], r["exit_policy"]): r for r in scenarios["next_open_2x_cost"]["results"]}
    r3_map = {(r["market"], r["strategy_id"], r["exit_policy"]): r for r in scenarios["next_open_delay_2x"]["results"]}

    header = [
        "market", "strategy", "exit", "label",
        "all_N", "all_WR", "all_NetR_sum", "all_ExpR", "trimmed_exp_r_1pct", "n_outliers_gt_20r",
        "all_PF", "all_MaxDD_R", "n_forced_mtm", "equal_era_exp_r",
        "era1_2015_2020_N", "era1_2015_2020_WR", "era1_2015_2020_NetR_sum", "era1_2015_2020_ExpR",
        "era1_2015_2020_trimmed_exp_r_1pct", "era1_2015_2020_n_outliers_gt_20r",
        "era1_2015_2020_PF", "era1_2015_2020_MaxDD_R", "era1_2015_2020_n_forced_mtm",
        "era2_2020_2026_N", "era2_2020_2026_WR", "era2_2020_2026_NetR_sum", "era2_2020_2026_ExpR",
        "era2_2020_2026_trimmed_exp_r_1pct", "era2_2020_2026_n_outliers_gt_20r",
        "era2_2020_2026_PF", "era2_2020_2026_MaxDD_R", "era2_2020_2026_n_forced_mtm",
        "next_open_2x_N", "next_open_2x_ExpR", "next_open_2x_trimmed_exp_r_1pct",
        "next_open_2x_n_outliers_gt_20r", "next_open_2x_equal_era_exp_r",
        "next_open_2x_ERA1_ExpR", "next_open_2x_ERA2_ExpR", "next_open_2x_label",
        "next_open_delay_2x_N", "next_open_delay_2x_ExpR", "next_open_delay_2x_trimmed_exp_r_1pct",
        "next_open_delay_2x_n_outliers_gt_20r", "next_open_delay_2x_equal_era_exp_r",
        "next_open_delay_2x_ERA1_ExpR", "next_open_delay_2x_ERA2_ExpR", "next_open_delay_2x_label",
    ]
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        for market_key in sorted(MARKET_COSTS.keys()):
            for strat_id in ALL_32_STRATEGIES:
                for exit_policy in EXIT_POLICIES:
                    k = (market_key, strat_id, exit_policy)
                    r1 = r1_map[k]
                    r2 = r2_map[k]
                    r3 = r3_map[k]
                    a, e1, e2 = r1["all"], r1["era1_2015_2020"], r1["era2_2020_2026"]
                    writer.writerow([
                        market_key, strat_id, exit_policy, r1["label"],
                        a["n_closed"], _fmt_csv_num(a["win_rate"]), _fmt_csv_num(a["net_r_sum"]),
                        _fmt_csv_num(a["expectancy_net_r"]), _fmt_csv_num(a["trimmed_exp_r_1pct"]),
                        a["n_outliers_gt_20r"], _fmt_csv_num(a["profit_factor_net"]),
                        _fmt_csv_num(a["max_drawdown_r"]), a["n_forced_mtm"],
                        _fmt_csv_num(r1.get("equal_era_exp_r")),
                        e1["n_closed"], _fmt_csv_num(e1["win_rate"]), _fmt_csv_num(e1["net_r_sum"]),
                        _fmt_csv_num(e1["expectancy_net_r"]), _fmt_csv_num(e1["trimmed_exp_r_1pct"]),
                        e1["n_outliers_gt_20r"], _fmt_csv_num(e1["profit_factor_net"]),
                        _fmt_csv_num(e1["max_drawdown_r"]), e1["n_forced_mtm"],
                        e2["n_closed"], _fmt_csv_num(e2["win_rate"]), _fmt_csv_num(e2["net_r_sum"]),
                        _fmt_csv_num(e2["expectancy_net_r"]), _fmt_csv_num(e2["trimmed_exp_r_1pct"]),
                        e2["n_outliers_gt_20r"], _fmt_csv_num(e2["profit_factor_net"]),
                        _fmt_csv_num(e2["max_drawdown_r"]), e2["n_forced_mtm"],
                        r2["all"]["n_closed"],
                        _fmt_csv_num(r2["all"]["expectancy_net_r"]),
                        _fmt_csv_num(r2["all"]["trimmed_exp_r_1pct"]),
                        r2["all"]["n_outliers_gt_20r"],
                        _fmt_csv_num(r2.get("equal_era_exp_r")),
                        _fmt_csv_num(r2["era1_2015_2020"]["expectancy_net_r"]),
                        _fmt_csv_num(r2["era2_2020_2026"]["expectancy_net_r"]),
                        r2["label"],
                        r3["all"]["n_closed"],
                        _fmt_csv_num(r3["all"]["expectancy_net_r"]),
                        _fmt_csv_num(r3["all"]["trimmed_exp_r_1pct"]),
                        r3["all"]["n_outliers_gt_20r"],
                        _fmt_csv_num(r3.get("equal_era_exp_r")),
                        _fmt_csv_num(r3["era1_2015_2020"]["expectancy_net_r"]),
                        _fmt_csv_num(r3["era2_2020_2026"]["expectancy_net_r"]),
                        r3["label"],
                    ])


def _compute_run_content_hash(db_path: Path, universe_path: Path) -> str:
    h = hashlib.sha256()
    code_files = [
        Path(__file__).resolve(),
        _SCRIPTS_DIR / "faz_e5_candidate_research.py",
        _SCRIPTS_DIR.parent / "src" / "trader_engine" / "swing" / "strategies.py",
        _SCRIPTS_DIR.parent / "src" / "trader_engine" / "swing" / "lifecycle.py",
        _SCRIPTS_DIR.parent / "src" / "trader_engine" / "swing" / "exit_policies.py",
        _SCRIPTS_DIR.parent / "src" / "trader_engine" / "swing" / "indicators.py",
        _SCRIPTS_DIR.parent / "src" / "trader_engine" / "marketdata" / "adapter.py",
        universe_path.resolve(),
    ]
    for p in code_files:
        h.update(str(p.name).encode("utf-8"))
        if p.exists():
            h.update(p.read_bytes())
    db_res = db_path.resolve()
    if db_res.exists():
        st = db_res.stat()
        h.update(f"{db_res.name}:{st.st_size}:{int(st.st_mtime)}".encode("utf-8"))
    return h.hexdigest()[:16]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Faz E8 Clean Audited Dual-Era Backtest (3 scenarios, zero look-ahead).")
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--db", type=Path, default=DEFAULT_LONG_DB_PATH)
    parser.add_argument("--report-json", type=Path, default=DEFAULT_REPORT_JSON)
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD)
    parser.add_argument("--csv", type=Path, default=DEFAULT_REPORT_CSV)
    parser.add_argument("--trades-1x", type=Path, default=DEFAULT_TRADES_1X)
    parser.add_argument("--trades-2x", type=Path, default=DEFAULT_TRADES_2X)
    parser.add_argument("--trades-delay-2x", type=Path, default=DEFAULT_TRADES_DELAY_2X)
    parser.add_argument("--limit", type=int, default=0, help="Process at most N instruments (0=all).")
    parser.add_argument("--workers", type=int, default=2, help="ProcessPoolExecutor max_workers.")
    parser.add_argument("--max-new", type=int, default=0, help="Compute at most N uncached instruments in this invocation (0=all).")
    parser.add_argument("--no-ckpt", action="store_true", help="Disable content-hashed checkpointing.")
    return parser.parse_args()


def main() -> None:
    import pickle

    args = parse_args()
    t0 = time.monotonic()

    universe = load_universe_config(args.universe, allow_fixture=False)
    all_instruments = _iter_instruments(universe)
    instruments = all_instruments[: args.limit] if args.limit > 0 else all_instruments

    content_hash = _compute_run_content_hash(args.db, args.universe)
    ckpt_dir = Path(f"/tmp/faz_e8_ckpt_{content_hash}")
    if not args.no_ckpt:
        ckpt_dir.mkdir(parents=True, exist_ok=True)

    def _ckpt_path(iid: str) -> Path:
        return ckpt_dir / f"{iid.replace(':', '_').replace('/', '_')}.pkl"

    pending = [m for m in instruments if args.no_ckpt or not _ckpt_path(m.instrument_id).exists()]
    to_run = pending[: args.max_new] if args.max_new > 0 else pending

    workers = max(1, min(args.workers, os.cpu_count() or 1, len(to_run) or 1))
    print(
        f"FAZ E8 START | hash={content_hash} | instruments={len(instruments)}/{len(all_instruments)} "
        f"| cached={len(instruments) - len(pending)} | run_now={len(to_run)} | workers={workers}",
        flush=True,
    )

    in_memory_results: dict[str, dict[str, Any]] = {}
    if to_run:
        if workers == 1:
            for idx, meta in enumerate(to_run, start=1):
                res = _process_instrument((meta, str(args.db)))
                if args.no_ckpt:
                    in_memory_results[res["instrument_id"]] = res
                else:
                    p = _ckpt_path(res["instrument_id"])
                    tmp = p.with_suffix(".tmp")
                    tmp.write_bytes(pickle.dumps(res, protocol=pickle.HIGHEST_PROTOCOL))
                    tmp.replace(p)
                if idx == 1 or idx % 5 == 0 or idx == len(to_run):
                    print(f"[{idx:02d}/{len(to_run):02d}] {res['instrument_id']} ({time.monotonic()-t0:.1f}s)", flush=True)
        else:
            with ProcessPoolExecutor(max_workers=workers) as pool:
                futs = [pool.submit(_process_instrument, (m, str(args.db))) for m in to_run]
                for idx, fut in enumerate(as_completed(futs), start=1):
                    res = fut.result()
                    if args.no_ckpt:
                        in_memory_results[res["instrument_id"]] = res
                    else:
                        p = _ckpt_path(res["instrument_id"])
                        tmp = p.with_suffix(".tmp")
                        tmp.write_bytes(pickle.dumps(res, protocol=pickle.HIGHEST_PROTOCOL))
                        tmp.replace(p)
                    if idx == 1 or idx % 5 == 0 or idx == len(to_run):
                        print(f"[{idx:02d}/{len(to_run):02d}] {res['instrument_id']} ({time.monotonic()-t0:.1f}s)", flush=True)

    remaining = [m for m in instruments if args.no_ckpt and m.instrument_id not in in_memory_results] if args.no_ckpt else [m for m in instruments if not _ckpt_path(m.instrument_id).exists()]
    if remaining:
        print(f"FAZ E8 BATCH PAUSED | remaining={len(remaining)}/{len(instruments)} | elapsed={time.monotonic()-t0:.1f}s", flush=True)
        return

    buckets_all: dict[str, dict[tuple[str, str, str], list[tuple[str, str, str, float, bool]]]] = {
        sc: {} for sc in SCENARIO_NAMES
    }
    buckets_era1: dict[str, dict[tuple[str, str, str], list[tuple[str, str, str, float, bool]]]] = {
        sc: {} for sc in SCENARIO_NAMES
    }
    buckets_era2: dict[str, dict[tuple[str, str, str], list[tuple[str, str, str, float, bool]]]] = {
        sc: {} for sc in SCENARIO_NAMES
    }

    total_bars_scanned = 0
    core8_signals = 0
    candidate_signals = 0
    skip_counts = {
        "skipped_no_future": 0,
        "skipped_gap_below_stop": 0,
        "skipped_min_risk_dist": 0,
        "skipped_late_entry_drift": 0,
        "skipped_delay_below_stop": 0,
        "skipped_zero_risk": 0,
        "evaluated_signals": 0,
    }
    boundary_counts: dict[str, dict[str, int]] = {
        sc: {"era1_trades": 0, "crosses_era_boundary": 0} for sc in SCENARIO_NAMES
    }

    args.trades_1x.parent.mkdir(parents=True, exist_ok=True)
    args.trades_2x.parent.mkdir(parents=True, exist_ok=True)
    args.trades_delay_2x.parent.mkdir(parents=True, exist_ok=True)

    with (
        gzip.open(args.trades_1x, "wt", encoding="utf-8", compresslevel=3) as gz1,
        gzip.open(args.trades_2x, "wt", encoding="utf-8", compresslevel=3) as gz2,
        gzip.open(args.trades_delay_2x, "wt", encoding="utf-8", compresslevel=3) as gz3,
    ):
        for meta in instruments:
            res = in_memory_results[meta.instrument_id] if args.no_ckpt else pickle.loads(_ckpt_path(meta.instrument_id).read_bytes())
            total_bars_scanned += res["bars_scanned"]
            core8_signals += res["core8_signals"]
            candidate_signals += res["candidate_signals"]
            for k, v in res["skip_counts"].items():
                skip_counts[k] += v
            for sc in SCENARIO_NAMES:
                boundary_counts[sc]["era1_trades"] += res["boundary_counts"][sc]["era1_trades"]
                boundary_counts[sc]["crosses_era_boundary"] += res["boundary_counts"][sc]["crosses_era_boundary"]
                for m_key, era, sid, ep, ex_ts, dec_ts, iid, net_r, is_mtm in res["summary_tuples"][sc]:
                    bkey = (m_key, sid, ep)
                    item = (ex_ts, dec_ts, iid, net_r, is_mtm)
                    buckets_all[sc].setdefault(bkey, []).append(item)
                    if era == "ERA1":
                        buckets_era1[sc].setdefault(bkey, []).append(item)
                    else:
                        buckets_era2[sc].setdefault(bkey, []).append(item)
            for rec in res["export_1x"]:
                gz1.write(json.dumps(rec, separators=(",", ":")) + "\n")
            for rec in res["export_2x"]:
                gz2.write(json.dumps(rec, separators=(",", ":")) + "\n")
            for rec in res["export_delay_2x"]:
                gz3.write(json.dumps(rec, separators=(",", ":")) + "\n")

    scenarios_out: dict[str, dict[str, Any]] = {}
    for sc in SCENARIO_NAMES:
        results_list: list[dict[str, Any]] = []
        dual_era_winners: list[dict[str, Any]] = []
        total_trades_sc = 0
        total_mtm_sc = 0
        total_outliers_sc = 0
        for market_key in sorted(MARKET_COSTS.keys()):
            for strat_id in ALL_32_STRATEGIES:
                for exit_policy in EXIT_POLICIES:
                    bkey = (market_key, strat_id, exit_policy)
                    all_m = summarize_chronological_trades(buckets_all[sc].get(bkey, []))
                    e1_m = summarize_chronological_trades(buckets_era1[sc].get(bkey, []))
                    e2_m = summarize_chronological_trades(buckets_era2[sc].get(bkey, []))
                    total_trades_sc += all_m["n_closed"]
                    total_mtm_sc += all_m["n_forced_mtm"]
                    total_outliers_sc += all_m["n_outliers_gt_20r"]
                    winner = _is_dual_era_winner(e1_m, e2_m)
                    equal_era = _compute_equal_era_exp_r(e1_m, e2_m)
                    row = {
                        "market": market_key,
                        "strategy_id": strat_id,
                        "exit_policy": exit_policy,
                        "label": "DUAL_ERA_WINNER" if winner else "REJECTED",
                        "equal_era_exp_r": equal_era,
                        "all": all_m,
                        "era1_2015_2020": e1_m,
                        "era2_2020_2026": e2_m,
                    }
                    results_list.append(row)
                    if winner:
                        dual_era_winners.append(row)
        dual_era_winners.sort(
            key=lambda r: (r["all"]["expectancy_net_r"] if r["all"]["expectancy_net_r"] is not None else -1e9, r["all"]["n_closed"]),
            reverse=True,
        )
        scenarios_out[sc] = {
            "total_trades_evaluated": total_trades_sc,
            "total_forced_mtm": total_mtm_sc,
            "total_outliers_gt_20r": total_outliers_sc,
            "dual_era_winner_count": len(dual_era_winners),
            "dual_era_winners": dual_era_winners,
            "results": results_list,
        }

    boundary_summary = {}
    for sc in SCENARIO_NAMES:
        e1_n = boundary_counts[sc]["era1_trades"]
        cr_n = boundary_counts[sc]["crosses_era_boundary"]
        boundary_summary[sc] = {
            "era1_trades": e1_n,
            "crosses_era_boundary": cr_n,
            "crosses_era_boundary_pct": round(cr_n / e1_n, 4) if e1_n > 0 else 0.0,
        }

    elapsed = round(time.monotonic() - t0, 3)
    report = _to_jsonable(
        {
            "phase": "FAZ_E8_CLEAN_BACKTEST",
            "direction": "long",
            "generated_at_utc": _fmt_ts(datetime.now(timezone.utc)),
            "elapsed_seconds": elapsed,
            "db_path": str(args.db),
            "universe_path": str(args.universe),
            "holdout_lock_cutoff_utc": _fmt_ts(SWING_HOLDOUT_START),
            "era1_range_utc": [_fmt_ts(ERA1_START), _fmt_ts(ERA1_END)],
            "era2_range_utc": [_fmt_ts(ERA2_START), _fmt_ts(ERA2_END)],
            "min_risk_atr_mult": MIN_RISK_ATR_MULT,
            "delay_slip_atr_mult": DELAY_SLIP_ATR_MULT,
            "max_late_entry_drift_atr": MAX_LATE_ENTRY_DRIFT_ATR,
            "outlier_abs_r_threshold": OUTLIER_ABS_R_THRESHOLD,
            "strategies_count": len(ALL_32_STRATEGIES),
            "strategies": list(ALL_32_STRATEGIES),
            "exit_policies": list(EXIT_POLICIES),
            "min_era_closed": MIN_ERA_CLOSED,
            "instruments_requested": len(all_instruments),
            "instruments_scanned": len(instruments),
            "total_bars_scanned": total_bars_scanned,
            "total_raw_signals": core8_signals + candidate_signals,
            "core8_signals": core8_signals,
            "candidate_signals": candidate_signals,
            "skip_counts": skip_counts,
            "boundary_crossing_counts": boundary_summary,
            "trade_exports": {
                "next_open_1x": str(args.trades_1x),
                "next_open_2x_cost": str(args.trades_2x),
                "next_open_delay_2x": str(args.trades_delay_2x),
            },
            "scenarios": scenarios_out,
        }
    )

    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    args.report_md.parent.mkdir(parents=True, exist_ok=True)
    args.report_md.write_text(render_summary_markdown(report), encoding="utf-8")

    write_results_csv(args.csv, scenarios_out)

    print(
        f"FAZ E8 COMPLETE in {elapsed}s | raw_signals={report['total_raw_signals']} "
        f"(core8={core8_signals}, cand={candidate_signals}) | "
        f"outliers_gt_20r(1x/2x/delay2x)="
        f"{scenarios_out['next_open_1x']['total_outliers_gt_20r']}/"
        f"{scenarios_out['next_open_2x_cost']['total_outliers_gt_20r']}/"
        f"{scenarios_out['next_open_delay_2x']['total_outliers_gt_20r']} | "
        f"winners(1x/2x/delay2x)="
        f"{scenarios_out['next_open_1x']['dual_era_winner_count']}/"
        f"{scenarios_out['next_open_2x_cost']['dual_era_winner_count']}/"
        f"{scenarios_out['next_open_delay_2x']['dual_era_winner_count']}",
        flush=True,
    )


if __name__ == "__main__":
    main()
