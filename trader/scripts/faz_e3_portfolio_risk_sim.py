#!/usr/bin/env python3
# trader/scripts/faz_e3_portfolio_risk_sim.py
from __future__ import annotations

import argparse
import heapq
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_INPUT_PATH = Path("trader/docs/devir/FAZ_H_VIRTUAL_FORWARD_REPORT.json")
DEFAULT_REPORT_JSON = Path("trader/docs/devir/FAZ_E3_PORTFOLIO_RISK_REPORT.json")
DEFAULT_REPORT_MD = Path("trader/docs/devir/FAZ_E3_PORTFOLIO_RISK_SUMMARY.md")

CRYPTO_EXCHANGES = {"BINANCE", "OKX", "KUCOIN"}
US_EXCHANGES = {"NASDAQ", "NYSE", "AMEX", "ARCA"}
BIST_EXCHANGES = {"BIST"}
COMMODITY_EXCHANGES = {"GLOBAL"}


def _parse_ts(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, (int, float)):
        return datetime.fromtimestamp(float(raw), tzinfo=timezone.utc)
    s = str(raw).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _fmt_ts(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sanitize_json(value: Any) -> Any:
    if isinstance(value, float):
        return None if (math.isnan(value) or math.isinf(value)) else value
    if isinstance(value, dict):
        return {str(k): _sanitize_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_json(v) for v in value]
    return value


def classify_market(instrument_id: str) -> str:
    prefix = str(instrument_id or "").split(":", 1)[0].strip().upper()
    if prefix in CRYPTO_EXCHANGES:
        return "crypto"
    if prefix in BIST_EXCHANGES:
        return "bist"
    if prefix in US_EXCHANGES:
        return "us"
    if prefix in COMMODITY_EXCHANGES:
        return "commodity"
    return "other"


def simulate_portfolio(
    closed_positions: list[dict[str, Any]],
    *,
    max_open_positions: int = 8,
    max_per_market: int = 3,
    risk_per_trade_pct: float = 0.75,
    initial_capital: float = 10000.0,
    sizing_mode: str = "compound",
) -> dict[str, Any]:
    if max_open_positions < 1:
        raise ValueError("max_open_positions must be >= 1")
    if max_per_market < 1:
        raise ValueError("max_per_market must be >= 1")
    if risk_per_trade_pct <= 0.0:
        raise ValueError("risk_per_trade_pct must be > 0")
    if initial_capital <= 0.0:
        raise ValueError("initial_capital must be > 0")
    if sizing_mode not in ("compound", "fixed"):
        raise ValueError("sizing_mode must be 'compound' or 'fixed'")

    parsed_trades: list[dict[str, Any]] = []
    for idx, row in enumerate(closed_positions):
        if not isinstance(row, dict):
            continue
        dec_raw = row.get("decision_ts")
        exit_raw = row.get("exit_ts")
        net_r_raw = row.get("net_r")
        if dec_raw is None or exit_raw is None or net_r_raw is None:
            continue
        try:
            dec_ts = _parse_ts(dec_raw)
            exit_ts = _parse_ts(exit_raw)
            net_r = float(net_r_raw)
        except Exception:
            continue
        if not math.isfinite(net_r):
            continue
        if exit_ts < dec_ts:
            exit_ts = dec_ts

        inst_id = str(row.get("instrument_id", ""))
        parsed_trades.append(
            {
                "signal_id": str(row.get("signal_id", f"SIG-{idx}")),
                "instrument_id": inst_id,
                "strategy_id": str(row.get("strategy_id", "UNKNOWN")),
                "timeframe": str(row.get("timeframe", "-")),
                "market": classify_market(inst_id),
                "decision_ts": dec_ts,
                "exit_ts": exit_ts,
                "net_r": net_r,
            }
        )

    parsed_trades.sort(key=lambda t: (t["decision_ts"], t["exit_ts"], t["signal_id"]))

    equity = float(initial_capital)
    peak_equity = equity
    max_dd_pct = 0.0
    max_dd_abs = 0.0
    max_concurrent_open = 0

    open_heap: list[tuple[datetime, int, dict[str, Any]]] = []
    open_by_market: dict[str, int] = {}
    market_stats: dict[str, dict[str, Any]] = {}
    strategy_stats: dict[str, dict[str, Any]] = {}
    equity_curve: list[dict[str, Any]] = []
    trade_log: list[dict[str, Any]] = []
    accepted_net_rs: list[float] = []

    def _ensure_market(mkt: str) -> dict[str, Any]:
        return market_stats.setdefault(
            mkt,
            {
                "total_signals": 0,
                "accepted": 0,
                "skipped_capacity": 0,
                "skipped_max_open": 0,
                "skipped_max_per_market": 0,
                "net_r_sum": 0.0,
                "pnl_sum": 0.0,
            },
        )

    def _ensure_strategy(strat: str) -> dict[str, Any]:
        return strategy_stats.setdefault(
            strat,
            {"accepted": 0, "skipped_capacity": 0, "net_r_sum": 0.0, "pnl_sum": 0.0},
        )

    def _settle_position(pos: dict[str, Any]) -> None:
        nonlocal equity, peak_equity, max_dd_pct, max_dd_abs
        mkt = pos["market"]
        strat = pos["strategy_id"]
        open_by_market[mkt] = max(0, open_by_market.get(mkt, 0) - 1)

        pnl = pos["risk_amount"] * pos["net_r"]
        equity += pnl
        if equity > peak_equity:
            peak_equity = equity
        dd_abs = peak_equity - equity
        dd_pct = (dd_abs / peak_equity * 100.0) if peak_equity > 0.0 else 0.0
        if dd_abs > max_dd_abs:
            max_dd_abs = dd_abs
        if dd_pct > max_dd_pct:
            max_dd_pct = dd_pct

        mstat = _ensure_market(mkt)
        mstat["net_r_sum"] += pos["net_r"]
        mstat["pnl_sum"] += pnl

        sstat = _ensure_strategy(strat)
        sstat["net_r_sum"] += pos["net_r"]
        sstat["pnl_sum"] += pnl

        accepted_net_rs.append(pos["net_r"])
        equity_curve.append(
            {
                "ts": _fmt_ts(pos["exit_ts"]),
                "signal_id": pos["signal_id"],
                "instrument_id": pos["instrument_id"],
                "strategy_id": strat,
                "market": mkt,
                "net_r": pos["net_r"],
                "risk_amount": pos["risk_amount"],
                "pnl": pnl,
                "equity": equity,
                "drawdown_pct": dd_pct,
            }
        )

    def _flush_closed_up_to(cutoff_ts: datetime | None) -> None:
        while open_heap and (cutoff_ts is None or open_heap[0][0] <= cutoff_ts):
            _, _, pos = heapq.heappop(open_heap)
            _settle_position(pos)

    for seq, tr in enumerate(parsed_trades):
        _flush_closed_up_to(tr["decision_ts"])

        mkt = tr["market"]
        strat = tr["strategy_id"]
        mstat = _ensure_market(mkt)
        sstat = _ensure_strategy(strat)
        mstat["total_signals"] += 1

        cur_open = len(open_heap)
        cur_mkt_open = open_by_market.get(mkt, 0)

        if cur_open >= max_open_positions:
            mstat["skipped_capacity"] += 1
            mstat["skipped_max_open"] += 1
            sstat["skipped_capacity"] += 1
            trade_log.append(
                {
                    "signal_id": tr["signal_id"],
                    "instrument_id": tr["instrument_id"],
                    "strategy_id": strat,
                    "timeframe": tr["timeframe"],
                    "market": mkt,
                    "decision_ts": _fmt_ts(tr["decision_ts"]),
                    "exit_ts": _fmt_ts(tr["exit_ts"]),
                    "net_r": tr["net_r"],
                    "status": "SKIPPED_CAPACITY",
                    "skip_reason": "MAX_OPEN_POSITIONS",
                }
            )
            continue

        if cur_mkt_open >= max_per_market:
            mstat["skipped_capacity"] += 1
            mstat["skipped_max_per_market"] += 1
            sstat["skipped_capacity"] += 1
            trade_log.append(
                {
                    "signal_id": tr["signal_id"],
                    "instrument_id": tr["instrument_id"],
                    "strategy_id": strat,
                    "timeframe": tr["timeframe"],
                    "market": mkt,
                    "decision_ts": _fmt_ts(tr["decision_ts"]),
                    "exit_ts": _fmt_ts(tr["exit_ts"]),
                    "net_r": tr["net_r"],
                    "status": "SKIPPED_CAPACITY",
                    "skip_reason": "MAX_PER_MARKET",
                }
            )
            continue

        base_capital = equity if sizing_mode == "compound" else float(initial_capital)
        risk_amount = max(0.0, base_capital) * (risk_per_trade_pct / 100.0)

        pos = {
            **tr,
            "risk_amount": risk_amount,
        }
        heapq.heappush(open_heap, (tr["exit_ts"], seq, pos))
        open_by_market[mkt] = cur_mkt_open + 1
        if len(open_heap) > max_concurrent_open:
            max_concurrent_open = len(open_heap)

        mstat["accepted"] += 1
        sstat["accepted"] += 1
        trade_log.append(
            {
                "signal_id": tr["signal_id"],
                "instrument_id": tr["instrument_id"],
                "strategy_id": strat,
                "timeframe": tr["timeframe"],
                "market": mkt,
                "decision_ts": _fmt_ts(tr["decision_ts"]),
                "exit_ts": _fmt_ts(tr["exit_ts"]),
                "net_r": tr["net_r"],
                "risk_amount": risk_amount,
                "status": "ACCEPTED",
                "skip_reason": None,
            }
        )

    _flush_closed_up_to(None)

    n_total = len(parsed_trades)
    n_accepted = len(accepted_net_rs)
    n_skipped = n_total - n_accepted
    total_return_pct = ((equity - initial_capital) / initial_capital) * 100.0

    if n_accepted > 0:
        net_r_sum = sum(accepted_net_rs)
        avg_r = net_r_sum / n_accepted
        wins = sum(1 for r in accepted_net_rs if r > 0.0)
        win_rate: float | None = wins / n_accepted
        gross_pos = sum(r for r in accepted_net_rs if r > 0.0)
        gross_neg = abs(sum(r for r in accepted_net_rs if r < 0.0))
        pf: float | None = (gross_pos / gross_neg) if gross_neg > 0.0 else (None if gross_pos > 0.0 else 0.0)
        if n_accepted > 1:
            var_r = sum((r - avg_r) ** 2 for r in accepted_net_rs) / (n_accepted - 1)
            std_r: float | None = math.sqrt(var_r)
        else:
            std_r = 0.0
        r_mean_over_std: float | None = (avg_r / std_r) if (std_r and std_r > 1e-12) else None
        sharpe_like_r_ratio: float | None = (
            (avg_r / std_r) * math.sqrt(n_accepted) if (std_r and std_r > 1e-12) else None
        )
    else:
        net_r_sum = 0.0
        avg_r = None
        win_rate = None
        pf = None
        std_r = None
        r_mean_over_std = None
        sharpe_like_r_ratio = None

    return _sanitize_json(
        {
            "phase": "FAZ_E3_PORTFOLIO_RISK_SIM",
            "generated_at_utc": _fmt_ts(datetime.now(timezone.utc)),
            "constraints": {
                "max_open_positions": max_open_positions,
                "max_per_market": max_per_market,
                "risk_per_trade_pct": risk_per_trade_pct,
                "initial_capital": initial_capital,
                "sizing_mode": sizing_mode,
            },
            "summary": {
                "total_signals": n_total,
                "accepted_trades": n_accepted,
                "skipped_capacity": n_skipped,
                "acceptance_rate": (n_accepted / n_total) if n_total > 0 else None,
                "max_concurrent_open": max_concurrent_open,
                "initial_capital": initial_capital,
                "final_capital": equity,
                "net_pnl": equity - initial_capital,
                "total_return_pct": total_return_pct,
                "max_drawdown_pct": max_dd_pct,
                "max_drawdown_abs": max_dd_abs,
                "net_r_sum": net_r_sum,
                "avg_net_r": avg_r,
                "std_net_r": std_r,
                "win_rate": win_rate,
                "profit_factor_net": pf,
                "r_mean_over_std": r_mean_over_std,
                "sharpe_like_r_ratio": sharpe_like_r_ratio,
            },
            "by_market": dict(sorted(market_stats.items())),
            "by_strategy": dict(sorted(strategy_stats.items())),
            "equity_curve": equity_curve,
            "trade_log": trade_log,
        }
    )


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


def _fmt_md_pct(v: Any, digits: int = 1) -> str:
    if v is None:
        return "-"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "-"
    if not math.isfinite(f):
        return "-"
    return f"{f * 100.0:.{digits}f}%"


def render_summary_markdown(report: dict[str, Any]) -> str:
    c = report["constraints"]
    s = report["summary"]
    lines: list[str] = [
        "# FAZ E3 — Portföy & Küme Risk Simülasyonu Özeti",
        "",
        f"- **Üretim (UTC):** `{report['generated_at_utc']}`",
        f"- **Kısıtlar:** `max_open={c['max_open_positions']}`, `max_per_market={c['max_per_market']}`, "
        f"`risk/trade={c['risk_per_trade_pct']}%` (`{c['sizing_mode']}`), `initial_capital={c['initial_capital']}`",
        "",
        "## Portföy Performans & Risk Özeti",
        "",
        "| Metrik | Değer |",
        "| --- | ---: |",
        f"| Toplam Sinyal / Kabul / Kota Ret (`SKIPPED_CAPACITY`) | {s['total_signals']} / {s['accepted_trades']} / {s['skipped_capacity']} ({_fmt_md_pct(s['acceptance_rate'])}) |",
        f"| Maksimum Eşzamanlı Açık Pozisyon | {s['max_concurrent_open']} |",
        f"| Başlangıç / Bitiş Sermayesi | {_fmt_md(s['initial_capital'], 2)} / {_fmt_md(s['final_capital'], 2)} |",
        f"| Toplam Getiri (%) | {_fmt_md(s['total_return_pct'], 2, '%')} |",
        f"| Maksimum Drawdown (%) | {_fmt_md(s['max_drawdown_pct'], 2, '%')} ({_fmt_md(s['max_drawdown_abs'], 2)}) |",
        f"| Net R Toplam / Ortalama | {_fmt_md(s['net_r_sum'], 2, 'R')} / {_fmt_md(s['avg_net_r'], 3, 'R')} |",
        f"| Win Rate / Profit Factor | {_fmt_md_pct(s['win_rate'])} / {_fmt_md(s['profit_factor_net'], 2)} |",
        f"| Sharpe Benzeri R-Oranı (`mean/std * sqrt(N)`) | {_fmt_md(s['sharpe_like_r_ratio'], 3)} (per-trade `{_fmt_md(s['r_mean_over_std'], 3)}`) |",
        "",
        "## Piyasa Grubu Bazlı Kabul / Ret Dağılımı",
        "",
        "| Piyasa | Toplam | Kabul | Kota Ret | Max-Open Ret | Max-Market Ret | Net R | PnL |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for mkt, ms in (report.get("by_market") or {}).items():
        lines.append(
            f"| `{mkt}` | {ms['total_signals']} | {ms['accepted']} | {ms['skipped_capacity']} | "
            f"{ms['skipped_max_open']} | {ms['skipped_max_per_market']} | "
            f"{_fmt_md(ms['net_r_sum'], 2, 'R')} | {_fmt_md(ms['pnl_sum'], 2)} |"
        )

    lines.append("")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Faz E3 Portfolio & Cluster Risk Simulator.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_PATH)
    parser.add_argument("--max-open-positions", type=int, default=8)
    parser.add_argument("--max-per-market", type=int, default=3)
    parser.add_argument("--risk-per-trade-pct", type=float, default=0.75)
    parser.add_argument("--initial-capital", type=float, default=10000.0)
    parser.add_argument("--sizing-mode", choices=("compound", "fixed"), default="compound")
    parser.add_argument("--report-json", type=Path, default=DEFAULT_REPORT_JSON)
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not args.input.exists():
        raise SystemExit(f"FAIL-CLOSED: Input report file not found: {args.input}")

    raw = json.loads(args.input.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        closed_positions = raw
    elif isinstance(raw, dict):
        closed_positions = raw.get("closed_positions") or []
    else:
        closed_positions = []

    report = simulate_portfolio(
        closed_positions,
        max_open_positions=args.max_open_positions,
        max_per_market=args.max_per_market,
        risk_per_trade_pct=args.risk_per_trade_pct,
        initial_capital=args.initial_capital,
        sizing_mode=args.sizing_mode,
    )
    report["input_source"] = str(args.input)

    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    args.report_md.parent.mkdir(parents=True, exist_ok=True)
    args.report_md.write_text(render_summary_markdown(report), encoding="utf-8")


if __name__ == "__main__":
    main()
