#!/usr/bin/env python3
# trader/scripts/faz_h_virtual_forward.py
from __future__ import annotations

import argparse
import bisect
import dataclasses
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from faz_e1_crypto_pilot import FastBacktestStrategyEngine, _causal_pivot_series  # noqa: E402
from trader_engine.instruments import load_universe_config
from trader_engine.marketdata.adapter import (
    SWING_HOLDOUT_START,
    MarketBar,
    SQLiteBarMarketDataAdapter,
)
from trader_engine.swing import (
    FEATURE_IDS_R21,
    NotificationStage,
    SwingCostProfile,
    build_r21_timestamps,
    compute_r21_features,
    confirmed_pivots,
    evaluate_swing_trade_after_costs,
)
from trader_engine.swing.indicators import wilder_atr
from trader_engine.swing.strategies import _extract_ohlcv

DEFAULT_UNIVERSE_PATH = Path("trader/config/universe.production.json")
DEFAULT_DB_PATH = Path("trader/var/faz_d_bars.sqlite")
DEFAULT_REPORT_JSON = Path("trader/docs/devir/FAZ_H_VIRTUAL_FORWARD_REPORT.json")
DEFAULT_REPORT_MD = Path("trader/docs/devir/FAZ_H_VIRTUAL_FORWARD_SUMMARY.md")

DEFAULT_WINDOW_START = "2026-04-01T00:00:00Z"
DEFAULT_WINDOW_END = "2026-04-30T20:00:00Z"
DEFAULT_EXIT_POLICY = "EX-D"
ENABLED_STRATEGIES: tuple[str, ...] = ("S05A", "S03A")

HTF_MAP: dict[str, str] = {
    "4h": "1d",
    "1d": "1w",
}


def _parse_ts(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, (int, float)):
        return datetime.fromtimestamp(float(raw), tzinfo=timezone.utc)
    s = str(raw).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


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
    if isinstance(obj, Path):
        return str(obj)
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


def _estimated_cost_bps(cost: SwingCostProfile) -> float:
    fee = float(getattr(cost, "fee_bps_per_side", 10.0) or 10.0)
    entry_slip = float(getattr(cost, "entry_slip_bps", 2.0) or 2.0)
    exit_slip = float(getattr(cost, "exit_slip_bps", 2.0) or 2.0)
    return 2.0 * fee + entry_slip + exit_slip


def evaluate_virtual_position(
    sig: dict[str, Any],
    future_bars: list[MarketBar],
    *,
    exit_policy: str,
    cost: SwingCostProfile,
    confirmed_hls: list[float | None] | None = None,
    confirmed_lhs: list[float | None] | None = None,
) -> dict[str, Any]:
    safe_future = [b for b in future_bars if b.close_ts < SWING_HOLDOUT_START]
    risk = abs(sig["entry_price"] - sig["initial_stop"])

    if not safe_future:
        return {
            "closed": False,
            "gross_r": 0.0,
            "cost_drag_r": 0.0,
            "net_r": 0.0,
            "unrealized_r": 0.0,
            "exit_ts": None,
            "exit_reason": "STILL_OPEN_NO_FUTURE_BARS",
            "bars_held": 0,
        }

    res = evaluate_swing_trade_after_costs(
        signal_id=sig["signal_id"],
        instrument_id=sig["instrument_id"],
        strategy_id=sig["strategy_id"],
        timeframe=sig["timeframe"],
        exit_policy=exit_policy,
        direction=sig["direction"],
        entry_price=sig["entry_price"],
        initial_stop=sig["initial_stop"],
        entry_atr=sig["entry_atr"],
        future_bars=safe_future,
        cost=cost,
        allow_holdout=False,
        confirmed_hls=confirmed_hls[: len(safe_future)] if confirmed_hls is not None else None,
        confirmed_lhs=confirmed_lhs[: len(safe_future)] if confirmed_lhs is not None else None,
    )

    closed = bool(res.closed)
    gross_r = float(res.gross_r)
    cost_drag_r = float(res.cost_r)
    net_r = float(res.net_r)
    bars_held = int(res.bars_held)
    exit_ts = safe_future[min(bars_held - 1, len(safe_future) - 1)].close_ts if (closed and bars_held > 0) else None
    exit_reason = str(res.exit_reason)

    if exit_ts is not None and exit_ts >= SWING_HOLDOUT_START:
        closed = False
        exit_ts = None
        exit_reason = "STILL_OPEN_HOLDOUT_LOCK"

    last_close = safe_future[-1].close
    if risk > 0.0:
        sign = 1.0 if sig["direction"] == "long" else -1.0
        unrealized_r = sign * (last_close - sig["entry_price"]) / risk
    else:
        unrealized_r = 0.0

    return {
        "closed": closed,
        "gross_r": gross_r,
        "cost_drag_r": cost_drag_r,
        "net_r": net_r,
        "unrealized_r": unrealized_r if not closed else 0.0,
        "exit_ts": exit_ts,
        "exit_reason": exit_reason,
        "bars_held": bars_held,
    }


def summarize_closed(positions: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(positions)
    if n == 0:
        return {
            "n_closed": 0,
            "win_rate": None,
            "gross_r_sum": 0.0,
            "cost_drag_r": 0.0,
            "net_r_sum": 0.0,
            "avg_net_r": None,
            "profit_factor_net": None,
            "max_drawdown_r": 0.0,
        }

    net_rs = [float(p["net_r"]) for p in positions]
    gross_sum = sum(float(p["gross_r"]) for p in positions)
    cost_sum = sum(float(p["cost_drag_r"]) for p in positions)
    net_sum = sum(net_rs)
    wins = sum(1 for r in net_rs if r > 0.0)
    gross_pos = sum(r for r in net_rs if r > 0.0)
    gross_neg = abs(sum(r for r in net_rs if r < 0.0))
    pf = (gross_pos / gross_neg) if gross_neg > 0.0 else (None if gross_pos > 0.0 else 0.0)

    equity = 0.0
    peak = 0.0
    max_dd = 0.0
    for r in net_rs:
        equity += r
        if equity > peak:
            peak = equity
        dd = peak - equity
        if dd > max_dd:
            max_dd = dd

    return {
        "n_closed": n,
        "win_rate": wins / n,
        "gross_r_sum": gross_sum,
        "cost_drag_r": cost_sum,
        "net_r_sum": net_sum,
        "avg_net_r": net_sum / n,
        "profit_factor_net": pf,
        "max_drawdown_r": max_dd,
    }


def summarize_still_open(positions: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(positions)
    if n == 0:
        return {"n_open": 0, "unrealized_r_sum": 0.0, "avg_unrealized_r": None}
    u_sum = sum(float(p["unrealized_r"]) for p in positions)
    return {
        "n_open": n,
        "unrealized_r_sum": u_sum,
        "avg_unrealized_r": u_sum / n,
    }


def _fmt_md(v: Any, digits: int = 2, suffix: str = "") -> str:
    if v is None:
        return "-"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "-"
    if not math.isfinite(f):
        return "-"
    return f"{f:.{digits}f}{suffix}"


def _fmt_md_pct(v: Any) -> str:
    if v is None:
        return "-"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "-"
    if not math.isfinite(f):
        return "-"
    return f"{f * 100.0:.1f}%"


def render_summary_markdown(report: dict[str, Any]) -> str:
    sc = report["summary_closed"]
    so = report["summary_still_open"]
    lines: list[str] = [
        "# FAZ H — Sanal İleri Test (Virtual Forward Shadow) Özeti",
        "",
        "- **Güvenlik:** `LIVE EXECUTION DISABLED (live_execution_disabled=True)`",
        f"- **Holdout Kilidi:** `< {report['holdout_lock_cutoff_utc']}`",
        f"- **Simülasyon Penceresi:** `{report['window_start_utc']}` .. `{report['window_end_utc']}` (`4h` adım, `{report['steps_simulated']}` adım)",
        f"- **Stratejiler / Çıkış:** `{', '.join(report['enabled_strategies'])}` / `{report['exit_policy']}`",
        f"- **Taranan Enstrüman / ENTRY_READY Sinyal:** `{report['instruments_scanned']}` / `{report['signals_entry_ready']}`",
        "",
        "## Kapanan vs Halen Açık Pozisyon Özeti",
        "",
        "| Durum | Adet | Net / Unrealized R | Ortalama R | Win Rate | PF | Max DD R |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        f"| Kapalı (`closed`) | {sc['n_closed']} | {_fmt_md(sc['net_r_sum'], 2, 'R')} | {_fmt_md(sc['avg_net_r'], 3, 'R')} | {_fmt_md_pct(sc['win_rate'])} | {_fmt_md(sc['profit_factor_net'], 2)} | {_fmt_md(sc['max_drawdown_r'], 2, 'R')} |",
        f"| Halen Açık (`still_open`) | {so['n_open']} | {_fmt_md(so['unrealized_r_sum'], 2, 'R')} | {_fmt_md(so['avg_unrealized_r'], 3, 'R')} | - | - | - |",
        "",
        "## Strateji | Zaman Dilimi Kırılımı",
        "",
        "| Çift | Kapalı | Net R | Avg R | Win Rate | PF | Halen Açık | Unrealized R |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for pair, stats in sorted((report.get("by_strategy_timeframe") or {}).items()):
        c = stats["closed"]
        o = stats["still_open"]
        lines.append(
            f"| `{pair}` | {c['n_closed']} | {_fmt_md(c['net_r_sum'], 2, 'R')} | {_fmt_md(c['avg_net_r'], 3, 'R')} | "
            f"{_fmt_md_pct(c['win_rate'])} | {_fmt_md(c['profit_factor_net'], 2)} | {o['n_open']} | {_fmt_md(o['unrealized_r_sum'], 2, 'R')} |"
        )

    lines.append("")
    return "\n".join(lines)


def run_virtual_forward(
    *,
    universe_path: Path,
    db_path: Path,
    window_start: datetime,
    window_end: datetime,
    exit_policy: str = DEFAULT_EXIT_POLICY,
    report_json: Path | None = None,
    report_md: Path | None = None,
) -> dict[str, Any]:
    if window_end >= SWING_HOLDOUT_START:
        raise SystemExit(
            f"FAIL-CLOSED: window_end ({_fmt_ts(window_end)}) must be strictly before SWING_HOLDOUT_START ({_fmt_ts(SWING_HOLDOUT_START)})."
        )
    if window_start >= window_end:
        raise SystemExit("FAIL-CLOSED: start must be before end.")

    universe = load_universe_config(universe_path, allow_fixture=False)
    instruments = _iter_instruments(universe)
    db = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    engine = FastBacktestStrategyEngine(enabled_strategies=ENABLED_STRATEGIES)
    cost_profile = SwingCostProfile()
    est_cost_bps = _estimated_cost_bps(cost_profile)

    start_hist = datetime(2024, 1, 1, tzinfo=timezone.utc)
    end_hist = SWING_HOLDOUT_START - timedelta(seconds=1)
    bars_by_inst: dict[str, dict[str, list[MarketBar]]] = {}
    ohlcv_by_inst: dict[str, dict[str, tuple[list[float], list[float], list[float], list[float], list[float]]]] = {}
    cts_by_inst: dict[str, dict[str, list[datetime]]] = {}
    atr_by_inst: dict[str, dict[str, list[float]]] = {}
    piv_hl_by_inst: dict[str, dict[str, list[float | None]]] = {}
    piv_lh_by_inst: dict[str, dict[str, list[float | None]]] = {}
    try:
        for meta in instruments:
            iid = meta.instrument_id
            bars_by_inst[iid] = {}
            ohlcv_by_inst[iid] = {}
            cts_by_inst[iid] = {}
            atr_by_inst[iid] = {}
            piv_hl_by_inst[iid] = {}
            piv_lh_by_inst[iid] = {}
            for tf in ("4h", "1d", "1w"):
                b_list = db.read_history(iid, tf, start_hist, end_hist)
                bars_by_inst[iid][tf] = b_list
                ohlcv_by_inst[iid][tf] = _extract_ohlcv(b_list)
                cts_by_inst[iid][tf] = [b.close_ts for b in b_list]
                if tf in ("4h", "1d") and b_list:
                    _, lh, ll, lc, _ = ohlcv_by_inst[iid][tf]
                    atr_by_inst[iid][tf] = wilder_atr(lh, ll, lc, 14)
                    ph, pl = confirmed_pivots(lh, ll, n=3)
                    piv_hl_by_inst[iid][tf] = _causal_pivot_series(pl, len(b_list), n=3)
                    piv_lh_by_inst[iid][tf] = _causal_pivot_series(ph, len(b_list), n=3)
    finally:
        db.close()

    for meta in instruments:
        iid = meta.instrument_id
        for tf, strats in (("4h", ("S03A",)), ("1d", ("S03A", "S05A"))):
            ltf_b = bars_by_inst[iid][tf]
            htf_b = bars_by_inst[iid][HTF_MAP[tf]]
            for st in strats:
                engine.prewarm_series(
                    st, meta=meta, tf=tf,
                    full_ltf=ltf_b, ltf_ohlcv=ohlcv_by_inst[iid][tf],
                    full_htf=htf_b, htf_ohlcv=ohlcv_by_inst[iid][HTF_MAP[tf]],
                )

    evaluated_bar_keys: set[tuple[str, str, datetime]] = set()
    active_until: dict[tuple[str, str, str], datetime] = {}
    closed_positions: list[dict[str, Any]] = []
    still_open_positions: list[dict[str, Any]] = []
    total_signals = 0

    step_ts = window_start
    steps_simulated = 0
    while step_ts <= window_end:
        steps_simulated += 1
        for meta in instruments:
            inst_id = meta.instrument_id
            tf_map = bars_by_inst[inst_id]

            for tf, allowed_strats in (("4h", ("S03A",)), ("1d", ("S03A", "S05A"))):
                bars = tf_map.get(tf) or []
                if not bars:
                    continue

                end_idx = bisect.bisect_right(cts_by_inst[inst_id][tf], step_ts)
                if end_idx <= 0:
                    continue
                t_idx = end_idx - 1
                latest_bar = bars[t_idx]
                if latest_bar.close_ts < window_start:
                    continue

                bar_key = (inst_id, tf, latest_bar.close_ts)
                if bar_key in evaluated_bar_keys:
                    continue
                evaluated_bar_keys.add(bar_key)

                htf_name = HTF_MAP[tf]
                htf_bars = tf_map.get(htf_name) or []
                htf_end_idx = bisect.bisect_right(cts_by_inst[inst_id][htf_name], latest_bar.close_ts)
                if htf_end_idx <= 0:
                    continue
                ht_idx = htf_end_idx - 1

                future_bars = [
                    b for b in bars[end_idx:] if b.close_ts < SWING_HOLDOUT_START
                ]

                for strat in allowed_strats:
                    out = engine.eval_at(
                        strat,
                        meta=meta,
                        tf=tf,
                        full_ltf=bars,
                        ltf_ohlcv=ohlcv_by_inst[inst_id][tf],
                        full_htf=htf_bars,
                        htf_ohlcv=ohlcv_by_inst[inst_id][htf_name],
                        t=t_idx,
                        ht=ht_idx,
                        decision_ts=latest_bar.close_ts,
                    )
                    if out is None or out.stage != NotificationStage.ENTRY_READY:
                        continue
                    if out.direction is None or out.signal_close is None or out.initial_stop is None:
                        continue

                    pos_key = (inst_id, strat, tf)
                    busy_until = active_until.get(pos_key)
                    if busy_until is not None and latest_bar.close_ts < busy_until:
                        continue

                    atr_val = atr_by_inst[inst_id][tf][t_idx]
                    if not math.isfinite(atr_val) or atr_val <= 0:
                        continue

                    total_signals += 1
                    sig_id = f"FWD|{strat}|{inst_id}|{tf}|{_fmt_ts(latest_bar.close_ts)}|{out.direction}"
                    ts_obj = build_r21_timestamps(bar_close_ts=latest_bar.close_ts, timeframe=tf)
                    hist_win = bars[max(0, t_idx - 299) : t_idx + 1]
                    htf_win = htf_bars[max(0, ht_idx - 199) : ht_idx + 1]
                    fv = compute_r21_features(
                        signal_id=sig_id,
                        instrument_id=inst_id,
                        timeframe=tf,
                        direction=out.direction,
                        decision_ts=latest_bar.close_ts,
                        opens=[b.open for b in hist_win],
                        highs=[b.high for b in hist_win],
                        lows=[b.low for b in hist_win],
                        closes=[b.close for b in hist_win],
                        volumes=[b.volume for b in hist_win],
                        htf_closes=[b.close for b in htf_win],
                        htf_highs=[b.high for b in htf_win],
                        htf_lows=[b.low for b in htf_win],
                        initial_stop=out.initial_stop,
                        breakout_level=out.breakout_level,
                        estimated_cost_bps=est_cost_bps,
                    )
                    raw_feats = getattr(fv, "values", {})
                    non_null_feats = sum(
                        1
                        for fid in FEATURE_IDS_R21
                        if isinstance(raw_feats.get(fid), (int, float))
                        and not isinstance(raw_feats.get(fid), bool)
                        and math.isfinite(float(raw_feats[fid]))
                    )

                    sig_dict = {
                        "signal_id": sig_id,
                        "instrument_id": inst_id,
                        "strategy_id": strat,
                        "timeframe": tf,
                        "direction": out.direction,
                        "decision_ts": latest_bar.close_ts,
                        "entry_price": float(out.signal_close),
                        "initial_stop": float(out.initial_stop),
                        "entry_atr": float(atr_val),
                    }
                    outcome = evaluate_virtual_position(
                        sig_dict,
                        future_bars,
                        exit_policy=exit_policy,
                        cost=cost_profile,
                        confirmed_hls=piv_hl_by_inst[inst_id][tf][end_idx:],
                        confirmed_lhs=piv_lh_by_inst[inst_id][tf][end_idx:],
                    )

                    record = {
                        "signal_id": sig_id,
                        "instrument_id": inst_id,
                        "strategy_id": strat,
                        "timeframe": tf,
                        "direction": out.direction,
                        "decision_ts": _fmt_ts(latest_bar.close_ts),
                        "expiry_ts": _fmt_ts(getattr(ts_obj, "expiry_ts", None)),
                        "entry_price": float(out.signal_close),
                        "initial_stop": float(out.initial_stop),
                        "exit_policy": exit_policy,
                        "feature_non_null_count": non_null_feats,
                        "feature_total_count": len(FEATURE_IDS_R21),
                        **outcome,
                    }
                    if outcome["closed"]:
                        closed_positions.append(record)
                        if outcome["exit_ts"] is not None:
                            active_until[pos_key] = outcome["exit_ts"]
                    else:
                        still_open_positions.append(record)
                        active_until[pos_key] = SWING_HOLDOUT_START

        step_ts += timedelta(hours=4)

    by_pair_closed: dict[str, list[dict[str, Any]]] = {}
    by_pair_open: dict[str, list[dict[str, Any]]] = {}
    for p in closed_positions:
        by_pair_closed.setdefault(f"{p['strategy_id']}|{p['timeframe']}", []).append(p)
    for p in still_open_positions:
        by_pair_open.setdefault(f"{p['strategy_id']}|{p['timeframe']}", []).append(p)

    all_pairs = sorted(set(by_pair_closed.keys()) | set(by_pair_open.keys()))
    by_strategy_timeframe = {
        pair: {
            "closed": summarize_closed(by_pair_closed.get(pair, [])),
            "still_open": summarize_still_open(by_pair_open.get(pair, [])),
        }
        for pair in all_pairs
    }

    report = _to_jsonable(
        {
            "phase": "FAZ_H_VIRTUAL_FORWARD",
            "live_execution_disabled": True,
            "generated_at_utc": _fmt_ts(datetime.now(timezone.utc)),
            "holdout_lock_cutoff_utc": _fmt_ts(SWING_HOLDOUT_START),
            "window_start_utc": _fmt_ts(window_start),
            "window_end_utc": _fmt_ts(window_end),
            "step_hours": 4,
            "steps_simulated": steps_simulated,
            "enabled_strategies": list(ENABLED_STRATEGIES),
            "exit_policy": exit_policy,
            "instruments_scanned": len(instruments),
            "signals_entry_ready": total_signals,
            "summary_closed": summarize_closed(closed_positions),
            "summary_still_open": summarize_still_open(still_open_positions),
            "by_strategy_timeframe": by_strategy_timeframe,
            "closed_positions": closed_positions,
            "still_open_positions": still_open_positions,
        }
    )

    if report_json is not None:
        report_json.parent.mkdir(parents=True, exist_ok=True)
        report_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if report_md is not None:
        report_md.parent.mkdir(parents=True, exist_ok=True)
        report_md.write_text(render_summary_markdown(report), encoding="utf-8")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Faz H Virtual Forward Shadow Runner (4h step simulation).")
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--start", type=str, default=DEFAULT_WINDOW_START)
    parser.add_argument("--end", type=str, default=DEFAULT_WINDOW_END)
    parser.add_argument("--exit-policy", type=str, default=DEFAULT_EXIT_POLICY)
    parser.add_argument("--report-json", type=Path, default=DEFAULT_REPORT_JSON)
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    rep = run_virtual_forward(
        universe_path=args.universe,
        db_path=args.db,
        window_start=_parse_ts(args.start),
        window_end=_parse_ts(args.end),
        exit_policy=args.exit_policy,
        report_json=args.report_json,
        report_md=args.report_md,
    )
    print(f"FAZ H COMPLETE: signals={rep['signals_entry_ready']} closed={rep['summary_closed']['n_closed']} open={rep['summary_still_open']['n_open']}")


if __name__ == "__main__":
    main()
