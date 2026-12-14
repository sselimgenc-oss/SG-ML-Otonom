#!/usr/bin/env python3
from __future__ import annotations

import argparse
import bisect
import dataclasses
import json
import math
import time
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from trader_engine.instruments import InstrumentType, load_universe_config
from trader_engine.marketdata.adapter import (
    SWING_HOLDOUT_START,
    MarketBar,
    SQLiteBarMarketDataAdapter,
)
from trader_engine.swing import (
    SwingCostProfile,
    SwingTradeEvalResult,
    evaluate_swing_trade_after_costs,
    summarize_swing_evaluation,
)
from trader_engine.swing.indicators import (
    adx_dmi,
    confirmed_pivots,
    ema,
    is_finite_num,
    volume_sma,
    wilder_atr,
    wilder_rsi,
)

DEFAULT_UNIVERSE_PATH = Path("trader/config/universe.production.json")
DEFAULT_DB_PATH = Path("trader/var/faz_d_bars.sqlite")
DEFAULT_REPORT_JSON = Path("trader/docs/devir/FAZ_E5_CANDIDATE_RESEARCH_REPORT.json")
DEFAULT_REPORT_MD = Path("trader/docs/devir/FAZ_E5_CANDIDATE_RESEARCH_SUMMARY.md")

SPLIT_TS = datetime(2025, 7, 1, 0, 0, tzinfo=timezone.utc)
FORWARD_BARS_LIMIT = 120
COOLDOWN_BARS = 3
MIN_STABLE_CLOSED = 50
EXIT_POLICIES: tuple[str, ...] = ("EX-B", "EX-D", "EX-F", "EX-G")
TIMEFRAME_PAIRS: tuple[tuple[str, str], ...] = (
    ("4h", "1d"),
    ("1d", "1w"),
)
CANDIDATE_STRATEGIES: tuple[str, ...] = (
    "C01_EMA_CROSS_PULLBACK",
    "C02_RSI5_CONNORS_PULLBACK",
    "C03_KELTNER_BREAKOUT",
    "C04_SUPERTREND_FLIP",
    "C05_TURTLE_55_BREAKOUT",
    "C06_PINBAR_EMA_REJECTION",
)

MARKET_COSTS: dict[str, SwingCostProfile] = {
    "crypto": SwingCostProfile(10.0, 2.0, 2.0, 5.0),
    "us_equity": SwingCostProfile(1.0, 1.5, 1.5, 4.0),
    "commodity_spot": SwingCostProfile(3.0, 2.0, 2.0, 5.0),
    "bist_equity": SwingCostProfile(10.0, 3.0, 3.0, 6.0),
}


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
    instruments = universe.instruments
    if isinstance(instruments, dict):
        return list(instruments.values())
    return list(instruments)


def classify_market_key(meta: Any) -> str:
    itype = getattr(meta, "instrument_type", None)
    if itype == InstrumentType.US_EQUITY:
        return "us_equity"
    if itype == InstrumentType.BIST_EQUITY:
        return "bist_equity"
    if itype == InstrumentType.COMMODITY_SPOT:
        return "commodity_spot"
    return "crypto"


def compute_supertrend(
    highs: list[float],
    lows: list[float],
    closes: list[float],
    atr14: list[float],
    multiplier: float = 3.0,
) -> tuple[list[float | None], list[int]]:
    n = len(closes)
    final_upper: list[float | None] = [None] * n
    final_lower: list[float | None] = [None] * n
    st_line: list[float | None] = [None] * n
    st_dir: list[int] = [0] * n

    for i in range(n):
        a = atr14[i]
        if not is_finite_num(a):
            continue
        hl2 = 0.5 * (highs[i] + lows[i])
        b_up = hl2 + multiplier * float(a)
        b_lo = hl2 - multiplier * float(a)

        if i == 0 or final_upper[i - 1] is None or final_lower[i - 1] is None:
            final_upper[i] = b_up
            final_lower[i] = b_lo
            st_dir[i] = 1 if closes[i] >= hl2 else -1
            st_line[i] = final_lower[i] if st_dir[i] == 1 else final_upper[i]
            continue

        prev_up = float(final_upper[i - 1])
        prev_lo = float(final_lower[i - 1])
        prev_c = closes[i - 1]

        fu = b_up if (b_up < prev_up or prev_c > prev_up) else prev_up
        fl = b_lo if (b_lo > prev_lo or prev_c < prev_lo) else prev_lo
        final_upper[i] = fu
        final_lower[i] = fl

        prev_dir = st_dir[i - 1]
        if prev_dir == 1:
            cur_dir = -1 if closes[i] < fl else 1
        elif prev_dir == -1:
            cur_dir = 1 if closes[i] > fu else -1
        else:
            cur_dir = 1 if closes[i] >= hl2 else -1

        st_dir[i] = cur_dir
        st_line[i] = fl if cur_dir == 1 else fu

    return st_line, st_dir


def _causal_pivot_series(pivots: list[tuple[int, float]], length: int, n: int = 3) -> list[float | None]:
    out: list[float | None] = [None] * length
    for p_idx, px in pivots:
        c_idx = p_idx + n
        if 0 <= c_idx < length and is_finite_num(px):
            out[c_idx] = float(px)
    last: float | None = None
    for i in range(length):
        if out[i] is not None:
            last = out[i]
        else:
            out[i] = last
    return out


def scan_instrument_timeframe(
    ltf_bars: list[MarketBar],
    htf_bars: list[MarketBar],
    *,
    instrument_id: str,
    timeframe: str,
) -> list[dict[str, Any]]:
    n = len(ltf_bars)
    if n < 205 or len(htf_bars) < 52:
        return []

    opens = [b.open for b in ltf_bars]
    highs = [b.high for b in ltf_bars]
    lows = [b.low for b in ltf_bars]
    closes = [b.close for b in ltf_bars]
    volumes = [b.volume for b in ltf_bars]

    ema20 = ema(closes, 20)
    ema50 = ema(closes, 50)
    ema100 = ema(closes, 100)
    ema200 = ema(closes, 200)
    atr14 = wilder_atr(highs, lows, closes, 14)
    rsi5 = wilder_rsi(closes, 5)
    adx14, _, _ = adx_dmi(highs, lows, closes, 14)
    vol_sma20 = volume_sma(volumes, 20)
    st_line, st_dir = compute_supertrend(highs, lows, closes, atr14, multiplier=3.0)

    htf_closes = [b.close for b in htf_bars]
    htf_close_ts = [b.close_ts for b in htf_bars]
    htf_ema20 = ema(htf_closes, 20)
    htf_ema50 = ema(htf_closes, 50)

    last_fired: dict[str, int] = {s: -10_000 for s in CANDIDATE_STRATEGIES}
    signals: list[dict[str, Any]] = []

    for t in range(200, n - 1):
        bar = ltf_bars[t]
        if bar.close_ts >= SWING_HOLDOUT_START:
            break

        a_t = atr14[t]
        if not is_finite_num(a_t) or float(a_t) <= 0.0:
            continue
        atr_val = float(a_t)

        htf_idx = bisect.bisect_right(htf_close_ts, bar.close_ts) - 1
        if htf_idx < 0:
            continue
        h_c = htf_closes[htf_idx]
        h_e20 = htf_ema20[htf_idx]
        h_e50 = htf_ema50[htf_idx]
        htf_trend_ok = is_finite_num(h_e20) and is_finite_num(h_e50) and float(h_e20) > float(h_e50)
        htf_above_e20 = is_finite_num(h_e20) and h_c > float(h_e20)
        htf_above_e50 = is_finite_num(h_e50) and h_c > float(h_e50)

        c_t = closes[t]
        o_t = opens[t]
        l_t = lows[t]
        min_low_3 = min(lows[t - 2 : t + 1])

        candidates_at_t: list[tuple[str, float]] = []

        # C01_EMA_CROSS_PULLBACK
        if (
            t - last_fired["C01_EMA_CROSS_PULLBACK"] >= COOLDOWN_BARS
            and htf_trend_ok
            and is_finite_num(ema20[t])
            and is_finite_num(ema50[t])
            and is_finite_num(ema200[t])
            and float(ema20[t]) > float(ema50[t]) > float(ema200[t])
            and min_low_3 <= float(ema20[t]) * 1.005
            and c_t > float(ema20[t])
            and c_t > o_t
        ):
            candidates_at_t.append(("C01_EMA_CROSS_PULLBACK", min_low_3 - 0.5 * atr_val))

        # C02_RSI5_CONNORS_PULLBACK
        if (
            t - last_fired["C02_RSI5_CONNORS_PULLBACK"] >= COOLDOWN_BARS
            and htf_trend_ok
            and is_finite_num(ema100[t])
            and is_finite_num(rsi5[t - 1])
            and is_finite_num(rsi5[t])
            and c_t > float(ema100[t])
            and float(rsi5[t - 1]) < 25.0
            and float(rsi5[t]) > float(rsi5[t - 1])
            and c_t > highs[t - 1]
        ):
            candidates_at_t.append(("C02_RSI5_CONNORS_PULLBACK", min_low_3 - 0.75 * atr_val))

        # C03_KELTNER_BREAKOUT
        if (
            t - last_fired["C03_KELTNER_BREAKOUT"] >= COOLDOWN_BARS
            and htf_above_e20
            and is_finite_num(ema20[t])
            and is_finite_num(ema20[t - 1])
            and is_finite_num(atr14[t - 1])
            and is_finite_num(adx14[t])
        ):
            upper_kc = float(ema20[t]) + 2.0 * atr_val
            prev_upper_kc = float(ema20[t - 1]) + 2.0 * float(atr14[t - 1])
            if c_t > upper_kc and closes[t - 1] <= prev_upper_kc and float(adx14[t]) > 20.0:
                candidates_at_t.append(("C03_KELTNER_BREAKOUT", float(ema20[t]) - 0.5 * atr_val))

        # C04_SUPERTREND_FLIP
        if (
            t - last_fired["C04_SUPERTREND_FLIP"] >= COOLDOWN_BARS
            and htf_trend_ok
            and st_dir[t] == 1
            and st_dir[t - 1] == -1
            and is_finite_num(st_line[t])
        ):
            candidates_at_t.append(("C04_SUPERTREND_FLIP", float(st_line[t])))

        # C05_TURTLE_55_BREAKOUT
        if (
            t - last_fired["C05_TURTLE_55_BREAKOUT"] >= COOLDOWN_BARS
            and htf_above_e50
            and t >= 55
            and is_finite_num(adx14[t])
            and float(adx14[t]) > 18.0
        ):
            dc_high_55 = max(highs[t - 55 : t])
            vol_ok = True
            if volumes[t] > 0.0 and is_finite_num(vol_sma20[t]) and float(vol_sma20[t]) > 0.0:
                vol_ok = volumes[t] >= 1.2 * float(vol_sma20[t])
            if c_t > dc_high_55 and vol_ok:
                candidates_at_t.append(("C05_TURTLE_55_BREAKOUT", c_t - 2.0 * atr_val))

        # C06_PINBAR_EMA_REJECTION
        if (
            t - last_fired["C06_PINBAR_EMA_REJECTION"] >= COOLDOWN_BARS
            and htf_trend_ok
            and is_finite_num(ema20[t])
            and is_finite_num(ema50[t])
            and float(ema20[t]) > float(ema50[t])
            and l_t <= float(ema20[t]) * 1.003
            and c_t > float(ema20[t])
        ):
            lower_wick = min(o_t, c_t) - l_t
            body_floor = max(abs(c_t - o_t), 0.1 * atr_val)
            if lower_wick >= 1.5 * body_floor:
                candidates_at_t.append(("C06_PINBAR_EMA_REJECTION", l_t - 0.5 * atr_val))

        for strat_id, stop_price in candidates_at_t:
            if not is_finite_num(stop_price):
                continue
            stop_dist = c_t - stop_price
            if not (0.4 * atr_val <= stop_dist <= 3.5 * atr_val):
                continue
            last_fired[strat_id] = t
            signals.append(
                {
                    "bar_index": t,
                    "signal_id": f"{strat_id}|{instrument_id}|{timeframe}|{_fmt_ts(bar.close_ts)}|long",
                    "instrument_id": instrument_id,
                    "strategy_id": strat_id,
                    "timeframe": timeframe,
                    "decision_ts": bar.close_ts,
                    "entry_price": c_t,
                    "initial_stop": stop_price,
                    "entry_atr": atr_val,
                }
            )

    return signals


def _summarize_results(results: list[SwingTradeEvalResult], key: str) -> dict[str, Any]:
    if not results:
        return {
            "n_closed": 0,
            "win_rate": None,
            "net_r_sum": 0.0,
            "expectancy_net_r": None,
            "profit_factor_net": None,
            "max_drawdown_r": 0.0,
        }
    raw = summarize_swing_evaluation(results)
    s = raw.get(key)
    if not s:
        return {
            "n_closed": 0,
            "win_rate": None,
            "net_r_sum": 0.0,
            "expectancy_net_r": None,
            "profit_factor_net": None,
            "max_drawdown_r": 0.0,
        }
    return {
        "n_closed": int(s.get("n_closed", 0) or 0),
        "win_rate": s.get("win_rate"),
        "net_r_sum": float(s.get("net_r_sum", 0.0) or 0.0),
        "expectancy_net_r": s.get("expectancy_net_r"),
        "profit_factor_net": s.get("profit_factor_net"),
        "max_drawdown_r": float(s.get("max_drawdown_r", 0.0) or 0.0),
    }


def _is_stable_candidate(all_m: dict[str, Any], h1_m: dict[str, Any], h2_m: dict[str, Any]) -> bool:
    if int(all_m.get("n_closed", 0)) < MIN_STABLE_CLOSED:
        return False
    e_all, e_h1, e_h2 = all_m.get("expectancy_net_r"), h1_m.get("expectancy_net_r"), h2_m.get("expectancy_net_r")
    if e_all is None or e_h1 is None or e_h2 is None:
        return False
    return (
        int(h1_m.get("n_closed", 0)) > 0
        and int(h2_m.get("n_closed", 0)) > 0
        and float(e_all) > 0.0
        and float(e_h1) > 0.0
        and float(e_h2) > 0.0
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
        "# FAZ E5 — Klasik Kitap Aday Strateji Araştırması (Long-Only, Zero Lookahead)",
        "",
        f"- **Üretim (UTC):** `{report['generated_at_utc']}` | **Süre:** `{report['elapsed_seconds']}s`",
        f"- **Holdout Kilidi:** `< {report['holdout_lock_cutoff_utc']}` | **Bölünme Tarihi:** `{report['split_ts_utc']}`",
        f"- **Timeframe:** `4h (HTF=1d)` & `1d (HTF=1w)` | **Yön:** `LONG-ONLY` | **Çıkışlar:** `{', '.join(EXIT_POLICIES)}`",
        f"- **Taranan Enstrüman / Toplam Sinyal / Kararlı Aday (`STABLE_CANDIDATE`):** "
        f"`{report['instruments_scanned']}` / `{report['total_signals']}` / `{len(report['stable_candidates'])}`",
        "",
        "## STABLE_CANDIDATE Listesi (Her İki Yarıda > 0 R & n_closed >= 50)",
        "",
        "| Piyasa | Strateji | Çıkış | N | Tüm Exp R | Net R | WR | PF | MaxDD | H1 Exp R (N) | H2 Exp R (N) |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    stables = report.get("stable_candidates") or []
    if stables:
        for row in stables:
            a, h1, h2 = row["all"], row["first_half"], row["second_half"]
            lines.append(
                f"| `{row['market']}` | `{row['strategy_id']}` | `{row['exit_policy']}` | {a['n_closed']} | "
                f"{_fmt_md(a['expectancy_net_r'], 4, 'R')} | {_fmt_md(a['net_r_sum'], 2, 'R')} | "
                f"{_fmt_pct(a['win_rate'])} | {_fmt_md(a['profit_factor_net'], 2)} | {_fmt_md(a['max_drawdown_r'], 2, 'R')} | "
                f"{_fmt_md(h1['expectancy_net_r'], 4, 'R')} ({h1['n_closed']}) | "
                f"{_fmt_md(h2['expectancy_net_r'], 4, 'R')} ({h2['n_closed']}) |"
            )
    else:
        lines.append("| - | Kriteri geçen kararlı aday bulunamadı | - | 0 | - | - | - | - | - | - | - |")

    lines.extend(
        [
            "",
            "## En Yüksek Beklentili İlk 20 Kombinasyon (Tüm Piyasalar)",
            "",
            "| Durum | Piyasa | Strateji | Çıkış | N | Exp R | Net R | PF | H1 Exp R | H2 Exp R |",
            "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    all_rows = sorted(
        report.get("results") or [],
        key=lambda r: (
            r["all"]["expectancy_net_r"] if r["all"]["expectancy_net_r"] is not None else -1e9,
            r["all"]["n_closed"],
        ),
        reverse=True,
    )
    for row in all_rows[:20]:
        a, h1, h2 = row["all"], row["first_half"], row["second_half"]
        lines.append(
            f"| `{row['label']}` | `{row['market']}` | `{row['strategy_id']}` | `{row['exit_policy']}` | "
            f"{a['n_closed']} | {_fmt_md(a['expectancy_net_r'], 4, 'R')} | {_fmt_md(a['net_r_sum'], 2, 'R')} | "
            f"{_fmt_md(a['profit_factor_net'], 2)} | {_fmt_md(h1['expectancy_net_r'], 4, 'R')} | "
            f"{_fmt_md(h2['expectancy_net_r'], 4, 'R')} |"
        )
    lines.append("")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Faz E5 Classic Long-Only Candidate Strategy Research.")
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--report-json", type=Path, default=DEFAULT_REPORT_JSON)
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    t0 = time.monotonic()

    universe = load_universe_config(args.universe, allow_fixture=False)
    instruments = _iter_instruments(universe)
    db = SQLiteBarMarketDataAdapter(args.db, enforce_holdout_lock=True)
    start_ts = datetime(2024, 1, 1, tzinfo=timezone.utc)
    end_ts = SWING_HOLDOUT_START - timedelta(seconds=1)

    buckets_all: dict[tuple[str, str, str], list[SwingTradeEvalResult]] = {}
    buckets_h1: dict[tuple[str, str, str], list[SwingTradeEvalResult]] = {}
    buckets_h2: dict[tuple[str, str, str], list[SwingTradeEvalResult]] = {}
    total_signals = 0
    total_bars_scanned = 0

    try:
        for meta in instruments:
            market_key = classify_market_key(meta)
            cost = MARKET_COSTS[market_key]
            tf_cache: dict[str, list[MarketBar]] = {
                tf: db.read_history(meta.instrument_id, tf, start_ts, end_ts)
                for tf in ("4h", "1d", "1w")
            }
            total_bars_scanned += sum(len(v) for v in tf_cache.values())

            for ltf, htf in TIMEFRAME_PAIRS:
                ltf_bars = tf_cache[ltf]
                htf_bars = tf_cache[htf]
                if not ltf_bars or not htf_bars:
                    continue

                lh = [b.high for b in ltf_bars]
                ll = [b.low for b in ltf_bars]
                ph, pl = confirmed_pivots(lh, ll, n=3)
                hl_series = _causal_pivot_series(pl, len(ltf_bars), n=3)
                lh_series = _causal_pivot_series(ph, len(ltf_bars), n=3)

                signals = scan_instrument_timeframe(
                    ltf_bars, htf_bars, instrument_id=meta.instrument_id, timeframe=ltf,
                )
                total_signals += len(signals)

                for sig in signals:
                    t_idx = sig["bar_index"]
                    fut = ltf_bars[t_idx + 1 : t_idx + 1 + FORWARD_BARS_LIMIT]
                    if not fut:
                        continue
                    hl_slice = hl_series[t_idx + 1 : t_idx + 1 + len(fut)]
                    lh_slice = lh_series[t_idx + 1 : t_idx + 1 + len(fut)]
                    is_h1 = sig["decision_ts"] < SPLIT_TS

                    for exit_policy in EXIT_POLICIES:
                        res = evaluate_swing_trade_after_costs(
                            signal_id=sig["signal_id"],
                            instrument_id=meta.instrument_id,
                            strategy_id=sig["strategy_id"],
                            timeframe=ltf,
                            exit_policy=exit_policy,  # type: ignore[arg-type]
                            direction="long",
                            entry_price=sig["entry_price"],
                            initial_stop=sig["initial_stop"],
                            entry_atr=sig["entry_atr"],
                            future_bars=fut,
                            cost=cost,
                            allow_holdout=False,
                            confirmed_hls=hl_slice,
                            confirmed_lhs=lh_slice,
                        )
                        key = (market_key, sig["strategy_id"], exit_policy)
                        buckets_all.setdefault(key, []).append(res)
                        if is_h1:
                            buckets_h1.setdefault(key, []).append(res)
                        else:
                            buckets_h2.setdefault(key, []).append(res)
    finally:
        db.close()

    results_list: list[dict[str, Any]] = []
    stable_candidates: list[dict[str, Any]] = []

    for market_key in sorted(MARKET_COSTS.keys()):
        for strat_id in CANDIDATE_STRATEGIES:
            for exit_policy in EXIT_POLICIES:
                key = (market_key, strat_id, exit_policy)
                s_key = f"{strat_id}|{exit_policy}"
                all_m = _summarize_results(buckets_all.get(key, []), s_key)
                h1_m = _summarize_results(buckets_h1.get(key, []), s_key)
                h2_m = _summarize_results(buckets_h2.get(key, []), s_key)
                stable = _is_stable_candidate(all_m, h1_m, h2_m)
                row = {
                    "market": market_key,
                    "strategy_id": strat_id,
                    "exit_policy": exit_policy,
                    "label": "STABLE_CANDIDATE" if stable else "REJECTED",
                    "all": all_m,
                    "first_half": h1_m,
                    "second_half": h2_m,
                }
                results_list.append(row)
                if stable:
                    stable_candidates.append(row)

    stable_candidates.sort(
        key=lambda r: (r["all"]["expectancy_net_r"] or -1e9, r["all"]["n_closed"]),
        reverse=True,
    )

    report = _to_jsonable(
        {
            "phase": "FAZ_E5_CANDIDATE_RESEARCH",
            "direction": "long",
            "generated_at_utc": _fmt_ts(datetime.now(timezone.utc)),
            "elapsed_seconds": round(time.monotonic() - t0, 3),
            "holdout_lock_cutoff_utc": _fmt_ts(SWING_HOLDOUT_START),
            "split_ts_utc": _fmt_ts(SPLIT_TS),
            "timeframes": [ltf for ltf, _ in TIMEFRAME_PAIRS],
            "exit_policies": list(EXIT_POLICIES),
            "strategies": list(CANDIDATE_STRATEGIES),
            "forward_bars_limit": FORWARD_BARS_LIMIT,
            "cooldown_bars": COOLDOWN_BARS,
            "min_stable_closed": MIN_STABLE_CLOSED,
            "instruments_scanned": len(instruments),
            "total_bars_scanned": total_bars_scanned,
            "total_signals": total_signals,
            "stable_candidate_count": len(stable_candidates),
            "stable_candidates": stable_candidates,
            "results": results_list,
        }
    )

    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    args.report_md.parent.mkdir(parents=True, exist_ok=True)
    args.report_md.write_text(render_summary_markdown(report), encoding="utf-8")
    print(f"FAZ E5 COMPLETE in {report['elapsed_seconds']}s | signals={total_signals} | stable={len(stable_candidates)}")


if __name__ == "__main__":
    main()
