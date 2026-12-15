#!/usr/bin/env python3
from __future__ import annotations

import argparse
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
from trader_engine.swing.candidates import (
    CANDIDATE_IDS as CANDIDATE_STRATEGIES,
    COOLDOWN_BARS,
    _causal_pivot_series,
    _compute_cci,
    _compute_macd,
    _compute_mfi,
    _compute_obv,
    _compute_rolling_vwap,
    _compute_stochastic,
    compute_supertrend,
    scan_candidate_signals as scan_instrument_timeframe,
)
from trader_engine.swing.indicators import confirmed_pivots

DEFAULT_UNIVERSE_PATH = Path("trader/config/universe.production.json")
DEFAULT_DB_PATH = Path("trader/var/faz_d_bars.sqlite")
DEFAULT_REPORT_JSON = Path("trader/docs/devir/FAZ_E5_CANDIDATE_RESEARCH_REPORT.json")
DEFAULT_REPORT_MD = Path("trader/docs/devir/FAZ_E5_CANDIDATE_RESEARCH_SUMMARY.md")

SPLIT_TS = datetime(2025, 7, 1, 0, 0, tzinfo=timezone.utc)
FORWARD_BARS_LIMIT = 120
MIN_STABLE_CLOSED = 50
EXIT_POLICIES: tuple[str, ...] = ("EX-B", "EX-D", "EX-F", "EX-G")
TIMEFRAME_PAIRS: tuple[tuple[str, str], ...] = (
    ("4h", "1d"),
    ("1d", "1w"),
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
        "# FAZ E5 — 24 Stratejilik Klasik Kitap Aday Araştırması (Long-Only, Zero Lookahead)",
        "",
        f"- **Üretim (UTC):** `{report['generated_at_utc']}` | **Süre:** `{report['elapsed_seconds']}s`",
        f"- **Holdout Kilidi:** `< {report['holdout_lock_cutoff_utc']}` | **Bölünme Tarihi:** `{report['split_ts_utc']}`",
        f"- **Timeframe:** `4h (HTF=1d)` & `1d (HTF=1w)` | **Yön:** `LONG-ONLY` | **Çıkışlar:** `{', '.join(EXIT_POLICIES)}`",
        f"- **Taranan Enstrüman / Strateji / Toplam Sinyal / Kararlı Aday (`STABLE_CANDIDATE`):** "
        f"`{report['instruments_scanned']}` / `{len(report['strategies'])}` / `{report['total_signals']}` / `{len(report['stable_candidates'])}`",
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
            "## En Yüksek Beklentili İlk 25 Kombinasyon (Tüm Piyasalar)",
            "",
            "| Durum | Piyasa | Strateji | Çıkış | N | WR | Exp R | Net R | PF | H1 Exp R | H2 Exp R |",
            "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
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
    for row in all_rows[:25]:
        a, h1, h2 = row["all"], row["first_half"], row["second_half"]
        lines.append(
            f"| `{row['label']}` | `{row['market']}` | `{row['strategy_id']}` | `{row['exit_policy']}` | "
            f"{a['n_closed']} | {_fmt_pct(a['win_rate'])} | {_fmt_md(a['expectancy_net_r'], 4, 'R')} | {_fmt_md(a['net_r_sum'], 2, 'R')} | "
            f"{_fmt_md(a['profit_factor_net'], 2)} | {_fmt_md(h1['expectancy_net_r'], 4, 'R')} | "
            f"{_fmt_md(h2['expectancy_net_r'], 4, 'R')} |"
        )
    lines.append("")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Faz E5 24-Strategy Classic Long-Only Candidate Research.")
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
                    ltf_bars,
                    htf_bars,
                    instrument_id=meta.instrument_id,
                    timeframe=ltf,
                    lh_series=lh_series,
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
