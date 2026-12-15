#!/usr/bin/env python3
from __future__ import annotations

import argparse
import bisect
import dataclasses
import inspect
import json
import math
import os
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
from trader_engine.instruments import load_universe_config  # noqa: E402
from trader_engine.marketdata.adapter import (  # noqa: E402
    SWING_HOLDOUT_START,
    MarketBar,
    SQLiteBarMarketDataAdapter,
)
from trader_engine.swing import (  # noqa: E402
    Frozen8StrategyEngine,
    SwingCostProfile,
    evaluate_swing_trade_after_costs,
    summarize_swing_evaluation,
)
from trader_engine.swing.indicators import confirmed_pivots, is_finite_num, wilder_atr  # noqa: E402

DEFAULT_UNIVERSE_PATH = Path("trader/config/universe.production.json")
DEFAULT_LONG_DB_PATH = Path("trader/var/faz_d_long_bars.sqlite")
DEFAULT_REPORT_JSON = Path("trader/docs/devir/FAZ_E6_ERA_BACKTEST_REPORT.json")
DEFAULT_REPORT_MD = Path("trader/docs/devir/FAZ_E6_ERA_BACKTEST_SUMMARY.md")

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
FORWARD_BARS_LIMIT = 120
COOLDOWN_BARS = 3
MIN_ERA_CLOSED = 30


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


class _CachedFrozen8Engine(Frozen8StrategyEngine):
    """Precomputes causal indicator series once per (instrument, timeframe) and slices [end-len:end]."""

    def __init__(self, *, enabled_strategies: Any) -> None:
        super().__init__(enabled_strategies=enabled_strategies)
        self._full_bars: dict[tuple[str, str], list[MarketBar]] = {}
        self._end_idx: dict[tuple[str, str, datetime], int] = {}
        self._full_series: dict[tuple[str, str, str, tuple[Any, ...]], Any] = {}

    def register_bars(self, iid: str, tf: str, bars: list[MarketBar]) -> None:
        self._full_bars[(iid, tf)] = bars
        for idx, b in enumerate(bars):
            self._end_idx[(iid, tf, b.close_ts)] = idx + 1

    def _compute_full(self, full_bars: list[MarketBar], name: str, params: tuple[Any, ...]) -> Any:
        from trader_engine.swing.indicators import bollinger_bands, donchian_channel, ema, sma, volume_sma, wilder_atr

        lh = [b.high for b in full_bars]
        ll = [b.low for b in full_bars]
        lc = [b.close for b in full_bars]
        lv = [b.volume for b in full_bars]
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

    def _get_series(self, iid: str, tf: str, bars: Any, name: str, params: tuple[Any, ...], fn: Any) -> Any:
        full_bars = self._full_bars.get((iid, tf))
        if not full_bars or not bars:
            return super()._get_series(iid, tf, bars, name, params, fn)
        end = self._end_idx.get((iid, tf, bars[-1].close_ts))
        if end is None or end < len(bars):
            return super()._get_series(iid, tf, bars, name, params, fn)
        key = (iid, tf, name, params)
        full = self._full_series.get(key)
        if full is None:
            full = self._compute_full(full_bars, name, params)
            if full is None:
                return super()._get_series(iid, tf, bars, name, params, fn)
            self._full_series[key] = full
        start = end - len(bars)
        if isinstance(full, tuple):
            return tuple(s[start:end] for s in full)
        return full[start:end]


def scan_core8_long_signals(
    engine: Frozen8StrategyEngine,
    meta: Any,
    ltf_bars: list[MarketBar],
    htf_bars: list[MarketBar],
    *,
    timeframe: str,
    atr14: list[float],
) -> list[dict[str, Any]]:
    if len(ltf_bars) < 60 or not htf_bars:
        return []

    from trader_engine.swing.strategies import FROZEN_8_SPECS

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
        if bar.close_ts < ERA1_START or bar.close_ts >= ERA2_END:
            continue
        a_t = atr14[t]
        if not is_finite_num(a_t) or float(a_t) <= 0.0:
            continue

        h_end = bisect.bisect_right(htf_close_ts, bar.close_ts)
        if h_end <= 0:
            continue
        htf_slice = htf_bars[max(0, h_end - 300) : h_end]
        ltf_slice = ltf_bars[max(0, t - 300) : t + 1]

        for strat_id in eligible_strats:
            if t - last_fired[strat_id] < COOLDOWN_BARS:
                continue
            outcome = engine.evaluate_strategy(
                strat_id,
                meta=meta,
                timeframe=timeframe,
                ltf_bars=ltf_slice,
                htf_bars=htf_slice,
                decision_ts=bar.close_ts,
                has_open_long=False,
            )
            if str(getattr(outcome, "direction", "")).lower() != "long":
                continue
            stage = getattr(outcome, "stage", None)
            stage_name = getattr(stage, "name", str(stage))
            initial_stop = getattr(outcome, "initial_stop", None)
            if initial_stop is None or not is_finite_num(initial_stop):
                continue
            if stage_name != "ENTRY_READY":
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
                    "entry_price": float(bar.close),
                    "initial_stop": float(initial_stop),
                    "entry_atr": float(a_t),
                }
            )

    return signals


def evaluate_exit_with_series(
    *,
    sig: dict[str, Any],
    future_bars: list[MarketBar],
    exit_policy: str,
    cost: SwingCostProfile,
    confirmed_hls: list[float | None],
    confirmed_lhs: list[float | None],
) -> Any:
    if not future_bars:
        return None
    fn_sig = inspect.signature(evaluate_swing_trade_after_costs)
    cands: dict[str, Any] = {
        "signal_id": sig["signal_id"],
        "instrument_id": sig["instrument_id"],
        "strategy_id": sig["strategy_id"],
        "timeframe": sig["timeframe"],
        "direction": "long",
        "side": "long",
        "decision_ts": sig["decision_ts"],
        "entry_ts": future_bars[0].open_ts,
        "entry_price": sig["entry_price"],
        "signal_close": sig["entry_price"],
        "initial_stop": sig["initial_stop"],
        "stop_price": sig["initial_stop"],
        "stop_loss": sig["initial_stop"],
        "entry_atr": sig["entry_atr"],
        "future_bars": future_bars,
        "bars": future_bars,
        "forward_bars": future_bars,
        "exit_policy": exit_policy,
        "cost": cost,
        "cost_profile": cost,
        "confirmed_hls": confirmed_hls,
        "confirmed_lhs": confirmed_lhs,
        "allow_holdout": False,
    }
    kwargs = {p: cands[p] for p in fn_sig.parameters if p in cands}
    return evaluate_swing_trade_after_costs(**kwargs)


def _extract_summary(results: list[Any], strat_id: str, exit_policy: str) -> dict[str, Any]:
    empty = {
        "n_closed": 0,
        "win_rate": None,
        "net_r_sum": 0.0,
        "expectancy_net_r": None,
        "profit_factor_net": None,
        "max_drawdown_r": 0.0,
    }
    if not results:
        return empty

    raw = summarize_swing_evaluation(results)
    pair_key = f"{strat_id}|{exit_policy}"
    if isinstance(raw, dict):
        if pair_key in raw and isinstance(raw[pair_key], dict):
            s = raw[pair_key]
        elif "n_closed" in raw:
            s = raw
        elif raw:
            first_val = next(iter(raw.values()))
            s = first_val if isinstance(first_val, dict) else empty
        else:
            s = empty
    elif dataclasses.is_dataclass(raw) and not isinstance(raw, type):
        s = dataclasses.asdict(raw)
    else:
        s = empty

    return {
        "n_closed": int(s.get("n_closed", 0) or 0),
        "win_rate": s.get("win_rate"),
        "net_r_sum": float(s.get("net_r_sum", 0.0) or 0.0),
        "expectancy_net_r": s.get("expectancy_net_r"),
        "profit_factor_net": s.get("profit_factor_net"),
        "max_drawdown_r": float(s.get("max_drawdown_r", 0.0) or 0.0),
    }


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


def _fmt_md(v: Any, digits: int = 3, suffix: str = "") -> str:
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


def render_summary_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = [
        "# FAZ E6 — Çift Dönem (2015–2020 vs 2020–2026) Karşılaştırmalı Backtest Özeti",
        "",
        f"- **Üretim (UTC):** `{report['generated_at_utc']}` | **Süre:** `{report['elapsed_seconds']} sn`",
        f"- **Holdout Kilidi:** `< {report['holdout_lock_cutoff_utc']}` | **Yön:** `LONG-ONLY` | **Strateji Sayısı:** `{len(ALL_32_STRATEGIES)}` (8 Çekirdek + 24 Aday)",
        f"- **ERA1:** `2015-01-01 .. 2020-01-01` | **ERA2:** `2020-01-01 .. 2026-01-01` | **DUAL_ERA_WINNER:** `{report['dual_era_winner_count']}`",
        "",
        "## DUAL_ERA_WINNER Listesi (ERA1 & ERA2: n_closed >= 30 ve Exp R > 0)",
        "",
        "| Piyasa | Strateji | Çıkış | N | WR (%) | Exp R | Net R | PF | MaxDD | ERA1 Exp R (N, WR) | ERA2 Exp R (N, WR) |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
    ]

    winners = report.get("dual_era_winners") or []
    if winners:
        for r in winners:
            a, e1, e2 = r["all"], r["era1_2015_2020"], r["era2_2020_2026"]
            lines.append(
                f"| `{r['market']}` | `{r['strategy_id']}` | `{r['exit_policy']}` | {a['n_closed']} | "
                f"{_fmt_pct(a['win_rate'])} | {_fmt_md(a['expectancy_net_r'], 4, 'R')} | "
                f"{_fmt_md(a['net_r_sum'], 2, 'R')} | {_fmt_md(a['profit_factor_net'], 2)} | "
                f"{_fmt_md(a['max_drawdown_r'], 2, 'R')} | "
                f"{_fmt_md(e1['expectancy_net_r'], 4, 'R')} ({e1['n_closed']}, {_fmt_pct(e1['win_rate'])}) | "
                f"{_fmt_md(e2['expectancy_net_r'], 4, 'R')} ({e2['n_closed']}, {_fmt_pct(e2['win_rate'])}) |"
            )
    else:
        lines.append("| - | Her iki dönemde kriteri geçen kombinasyon bulunamadı | - | 0 | - | - | - | - | - | - | - |")

    lines.extend(
        [
            "",
            "## En Yüksek Beklentili İlk 25 Kombinasyon (n_closed >= 30)",
            "",
            "| Durum | Piyasa | Strateji | Çıkış | N | WR (%) | Exp R | Net R | PF | MaxDD | ERA1 Exp R (N, WR) | ERA2 Exp R (N, WR) |",
            "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
        ]
    )

    ranked = sorted(
        [r for r in (report.get("results") or []) if r["all"]["n_closed"] >= 30],
        key=lambda r: (
            r["all"]["expectancy_net_r"] if r["all"]["expectancy_net_r"] is not None else -1e9,
            r["all"]["n_closed"],
        ),
        reverse=True,
    )
    for r in ranked[:25]:
        a, e1, e2 = r["all"], r["era1_2015_2020"], r["era2_2020_2026"]
        lines.append(
            f"| `{r['label']}` | `{r['market']}` | `{r['strategy_id']}` | `{r['exit_policy']}` | {a['n_closed']} | "
            f"{_fmt_pct(a['win_rate'])} | {_fmt_md(a['expectancy_net_r'], 4, 'R')} | "
            f"{_fmt_md(a['net_r_sum'], 2, 'R')} | {_fmt_md(a['profit_factor_net'], 2)} | "
            f"{_fmt_md(a['max_drawdown_r'], 2, 'R')} | "
            f"{_fmt_md(e1['expectancy_net_r'], 4, 'R')} ({e1['n_closed']}, {_fmt_pct(e1['win_rate'])}) | "
            f"{_fmt_md(e2['expectancy_net_r'], 4, 'R')} ({e2['n_closed']}, {_fmt_pct(e2['win_rate'])}) |"
        )

    lines.append("")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Faz E6 Dual-Era (2015-2020 vs 2020-2026) Long-Only Backtest.")
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--db", type=Path, default=DEFAULT_LONG_DB_PATH)
    parser.add_argument("--report-json", type=Path, default=DEFAULT_REPORT_JSON)
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD)
    parser.add_argument("--limit", type=int, default=0, help="Process at most N uncached instruments (0=all).")
    return parser.parse_args()


def _process_instrument(args_tuple: tuple[Any, str]) -> tuple[str, int, int, list[tuple[str, bool, bool, str, str, Any]]]:
    meta, db_path_str = args_tuple
    db = SQLiteBarMarketDataAdapter(Path(db_path_str), enforce_holdout_lock=True)
    engine = _CachedFrozen8Engine(enabled_strategies=CORE_8_STRATEGIES)
    market_key = classify_market_key(meta)
    cost = MARKET_COSTS[market_key]
    end_read = SWING_HOLDOUT_START - timedelta(seconds=1)
    bars_scanned = 0
    sigs_count = 0
    records: list[tuple[str, bool, bool, str, str, Any]] = []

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
            cand_signals = scan_instrument_timeframe(
                ltf_bars,
                htf_bars,
                instrument_id=meta.instrument_id,
                timeframe=ltf,
                lh_series=lh_series,
            )

            combined_signals = [
                s
                for s in (core_signals + cand_signals)
                if ERA1_START <= s["decision_ts"] < ERA2_END
            ]
            sigs_count += len(combined_signals)

            for sig in combined_signals:
                t_idx = sig["bar_index"]
                win_start = t_idx + 1
                fut = [
                    b
                    for b in ltf_bars[win_start : win_start + FORWARD_BARS_LIMIT]
                    if b.close_ts < SWING_HOLDOUT_START
                ]
                if not fut:
                    continue

                hls_slice = hl_series[win_start : win_start + len(fut)]
                lhs_slice = lh_series[win_start : win_start + len(fut)]
                in_era1 = ERA1_START <= sig["decision_ts"] < ERA1_END
                in_era2 = ERA2_START <= sig["decision_ts"] < ERA2_END

                for exit_policy in EXIT_POLICIES:
                    res = evaluate_exit_with_series(
                        sig=sig,
                        future_bars=fut,
                        exit_policy=exit_policy,
                        cost=cost,
                        confirmed_hls=hls_slice,
                        confirmed_lhs=lhs_slice,
                    )
                    if res is not None:
                        records.append((market_key, in_era1, in_era2, sig["strategy_id"], exit_policy, res))
    finally:
        if hasattr(db, "close"):
            db.close()

    return meta.instrument_id, bars_scanned, sigs_count, records


def main() -> None:
    import pickle

    args = parse_args()
    t0 = time.monotonic()

    universe = load_universe_config(args.universe, allow_fixture=False)
    instruments = _iter_instruments(universe)

    cache_dir = Path("/tmp/faz_e6_cache")
    cache_dir.mkdir(parents=True, exist_ok=True)

    buckets_all: dict[tuple[str, str, str], list[Any]] = {}
    buckets_era1: dict[tuple[str, str, str], list[Any]] = {}
    buckets_era2: dict[tuple[str, str, str], list[Any]] = {}

    total_bars_scanned = 0
    total_signals = 0
    workers = min(2, os.cpu_count() or 1)

    uncached: list[tuple[Any, str, Path]] = []
    cached_results: list[tuple[str, int, int, list[Any]]] = []
    for meta in instruments:
        cpath = cache_dir / f"{meta.instrument_id.replace(':', '_')}.pkl"
        if cpath.exists():
            with cpath.open("rb") as fh:
                cached_results.append(pickle.load(fh))
        else:
            uncached.append((meta, str(args.db), cpath))

    if args.limit > 0:
        uncached = uncached[: args.limit]

    print(f"Cached={len(cached_results)} | ToProcess={len(uncached)}", flush=True)

    if uncached:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            fmap = {pool.submit(_process_instrument, (m, db_s)): cp for m, db_s, cp in uncached}
            for idx, fut in enumerate(as_completed(fmap), start=1):
                res_tuple = fut.result()
                cpath = fmap[fut]
                with cpath.open("wb") as fh:
                    pickle.dump(res_tuple, fh, protocol=pickle.HIGHEST_PROTOCOL)
                cached_results.append(res_tuple)
                iid = res_tuple[0]
                if idx == 1 or idx % 10 == 0 or idx == len(uncached):
                    print(f"[{idx:02d}/{len(uncached):02d}] {iid} ({time.monotonic()-t0:.1f}s)", flush=True)

    if len(cached_results) < len(instruments):
        print(f"PARTIAL CHECKPOINT SAVED: {len(cached_results)}/{len(instruments)} instruments cached.", flush=True)
        return

    for iid, b_cnt, s_cnt, recs in cached_results:
        total_bars_scanned += b_cnt
        total_signals += s_cnt
        for market_key, in_era1, in_era2, strat_id, exit_policy, res in recs:
            key = (market_key, strat_id, exit_policy)
            buckets_all.setdefault(key, []).append(res)
            if in_era1:
                buckets_era1.setdefault(key, []).append(res)
            elif in_era2:
                buckets_era2.setdefault(key, []).append(res)

    results_list: list[dict[str, Any]] = []
    dual_era_winners: list[dict[str, Any]] = []

    for market_key in sorted(MARKET_COSTS.keys()):
        for strat_id in ALL_32_STRATEGIES:
            for exit_policy in EXIT_POLICIES:
                key = (market_key, strat_id, exit_policy)
                all_m = _extract_summary(buckets_all.get(key, []), strat_id, exit_policy)
                e1_m = _extract_summary(buckets_era1.get(key, []), strat_id, exit_policy)
                e2_m = _extract_summary(buckets_era2.get(key, []), strat_id, exit_policy)
                winner = _is_dual_era_winner(e1_m, e2_m)
                row = {
                    "market": market_key,
                    "strategy_id": strat_id,
                    "exit_policy": exit_policy,
                    "label": "DUAL_ERA_WINNER" if winner else "REJECTED",
                    "all": all_m,
                    "era1_2015_2020": e1_m,
                    "era2_2020_2026": e2_m,
                }
                results_list.append(row)
                if winner:
                    dual_era_winners.append(row)

    dual_era_winners.sort(
        key=lambda r: (r["all"]["expectancy_net_r"] or -1e9, r["all"]["n_closed"]),
        reverse=True,
    )

    report = _to_jsonable(
        {
            "phase": "FAZ_E6_ERA_BACKTEST",
            "direction": "long",
            "generated_at_utc": _fmt_ts(datetime.now(timezone.utc)),
            "elapsed_seconds": round(time.monotonic() - t0, 3),
            "db_path": str(args.db),
            "holdout_lock_cutoff_utc": _fmt_ts(SWING_HOLDOUT_START),
            "era1_range_utc": [_fmt_ts(ERA1_START), _fmt_ts(ERA1_END)],
            "era2_range_utc": [_fmt_ts(ERA2_START), _fmt_ts(ERA2_END)],
            "strategies_count": len(ALL_32_STRATEGIES),
            "strategies": list(ALL_32_STRATEGIES),
            "exit_policies": list(EXIT_POLICIES),
            "min_era_closed": MIN_ERA_CLOSED,
            "instruments_scanned": len(instruments),
            "total_bars_scanned": total_bars_scanned,
            "total_signals": total_signals,
            "dual_era_winner_count": len(dual_era_winners),
            "dual_era_winners": dual_era_winners,
            "results": results_list,
        }
    )

    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    args.report_md.parent.mkdir(parents=True, exist_ok=True)
    args.report_md.write_text(render_summary_markdown(report), encoding="utf-8")
    print(f"FAZ E6 COMPLETE in {report['elapsed_seconds']}s | signals={total_signals} | winners={len(dual_era_winners)}")


if __name__ == "__main__":
    main()
