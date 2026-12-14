#!/usr/bin/env python3
# trader/scripts/faz_g_telegram_digest.py
from __future__ import annotations

import argparse
import dataclasses
import json
import math
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from trader_engine.swing import (
    STRATEGY_VERSION,
    NotificationStage,
    build_r21_timestamps,
    format_dry_run_telegram,
    group_multi_strategy_signals,
)

DEFAULT_REPORT_PATH = Path("trader/docs/devir/FAZ_E1_CRYPTO_PILOT_REPORT.json")
DEFAULT_ML_REPORT_PATH = Path("trader/docs/devir/FAZ_F_ML1_SHADOW_REPORT.json")
DEFAULT_OUT_JSON = Path("trader/var/telegram_dry_run_digest.json")
DEFAULT_OUT_TXT = Path("trader/var/telegram_dry_run_digest.txt")

SAFETY_BANNER = "LIVE EXECUTION DISABLED (sent_over_network=False)"


def _fmt_ts(dt: Any) -> str:
    if isinstance(dt, datetime):
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(dt) if dt is not None else "-"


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


def _fmt_int(v: Any) -> str:
    try:
        return f"{int(round(float(v))):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "-"


def _fmt_num(v: Any, digits: int = 2, signed: bool = False, suffix: str = "") -> str:
    if v is None:
        return "-"
    try:
        num = float(v)
    except (TypeError, ValueError):
        return "-"
    if not math.isfinite(num):
        return "-"
    prefix = "+" if (signed and num > 0) else ""
    return f"{prefix}{num:.{digits}f}{suffix}"


def _fmt_pct(v: Any, digits: int = 1) -> str:
    if v is None:
        return "-"
    try:
        num = float(v)
    except (TypeError, ValueError):
        return "-"
    if not math.isfinite(num):
        return "-"
    pct = num * 100.0 if num <= 1.0 else num
    return f"{pct:.{digits}f}%"


def _acceptance_line(delay_stats: dict[str, Any], delay_key: str) -> str:
    bucket = delay_stats.get(delay_key)
    if not isinstance(bucket, dict):
        return f"{delay_key} dk: veri yok"
    acc = int(bucket.get("ACCEPTED", 0) or 0)
    late = int(bucket.get("LATE_ENTRY_REJECTED", 0) or 0)
    inv = int(bucket.get("INVALIDATED_STOP_BROKEN", 0) or 0)
    total = acc + late + inv
    rate = (acc / total * 100.0) if total > 0 else 0.0
    return f"{delay_key} dk: %{rate:.1f} ({acc}/{total} kabul, {late} geç, {inv} stop)"


def _top_strategy_exits(
    report: dict[str, Any],
    *,
    preferred_delay: str = "15",
    top_k: int = 3,
) -> tuple[str, list[dict[str, Any]]]:
    summaries = report.get("summaries_by_delay_minutes") or {}
    if not isinstance(summaries, dict) or not summaries:
        return preferred_delay, []

    if preferred_delay in summaries:
        delay_used = preferred_delay
    else:
        delay_used = sorted(summaries.keys(), key=lambda k: int(k) if str(k).isdigit() else 9999)[0]

    bucket = summaries.get(delay_used) or {}
    rows: list[dict[str, Any]] = []
    for pair, metrics in bucket.items():
        if not isinstance(metrics, dict):
            continue
        net_r = metrics.get("net_r_sum")
        if net_r is None or not math.isfinite(float(net_r)):
            continue
        rows.append(
            {
                "pair": str(pair),
                "n_closed": int(metrics.get("n_closed", 0) or 0),
                "net_r_sum": float(net_r),
                "expectancy_net_r": metrics.get("expectancy_net_r"),
                "win_rate": metrics.get("win_rate"),
                "profit_factor_net": metrics.get("profit_factor_net"),
            }
        )

    rows.sort(key=lambda r: (r["net_r_sum"], r["n_closed"]), reverse=True)
    return delay_used, rows[:top_k]


def build_sample_entry_ready_notifications() -> list[dict[str, Any]]:
    single_ts = datetime(2026, 4, 30, 0, 0, tzinfo=timezone.utc)
    conf_ts = datetime(2026, 4, 29, 20, 0, tzinfo=timezone.utc)

    signal_specs: list[dict[str, Any]] = [
        {
            "signal_id": "DRYRUN|S05A|BINANCE:BTCUSDT:SPOT|1d|2026-04-30T00:00:00Z|long",
            "instrument_id": "BINANCE:BTCUSDT:SPOT",
            "decision_ts": single_ts,
            "direction": "long",
            "strategy_id": "S05A",
            "timeframe": "1d",
            "signal_close": 84250.0,
            "initial_stop": 80900.0,
            "entry_zone": (83900.0, 84600.0),
            "exit_policy": "EX-C",
            "reason": "20-bar Donchian kırılımı + HTF trend uyumu [DRY-RUN]",
            "expected_group_kind": "SINGLE",
        },
        {
            "signal_id": "DRYRUN|S05A|NASDAQ:AAPL:EQUITY|1d|2026-04-29T20:00:00Z|long",
            "instrument_id": "NASDAQ:AAPL:EQUITY",
            "decision_ts": conf_ts,
            "direction": "long",
            "strategy_id": "S05A",
            "timeframe": "1d",
            "signal_close": 214.50,
            "initial_stop": 207.20,
            "entry_zone": (213.80, 215.40),
            "exit_policy": "EX-B",
            "reason": "Çoklu strateji aynı yön konfluansı (S05A+S03A) [DRY-RUN]",
            "expected_group_kind": "CONFLUENCE_SAME_DIR",
        },
        {
            "signal_id": "DRYRUN|S03A|NASDAQ:AAPL:EQUITY|1d|2026-04-29T20:00:00Z|long",
            "instrument_id": "NASDAQ:AAPL:EQUITY",
            "decision_ts": conf_ts,
            "direction": "long",
            "strategy_id": "S03A",
            "timeframe": "1d",
            "signal_close": 214.50,
            "initial_stop": 207.20,
            "entry_zone": (213.80, 215.40),
            "exit_policy": "EX-B",
            "reason": "Pullback devam kırılımı + S05A konfluansı [DRY-RUN]",
            "expected_group_kind": "CONFLUENCE_SAME_DIR",
        },
    ]

    spec_by_id = {s["signal_id"]: s for s in signal_specs}
    grouping_inputs = [
        {
            "instrument_id": s["instrument_id"],
            "decision_ts": s["decision_ts"],
            "direction": s["direction"],
            "strategy_id": s["strategy_id"],
            "signal_id": s["signal_id"],
        }
        for s in signal_specs
    ]

    groups = group_multi_strategy_signals(grouping_inputs)
    notifications: list[dict[str, Any]] = []

    for idx, grp in enumerate(groups, start=1):
        grp_id = getattr(grp, "group_id", None) or f"GRP-{idx:02d}"
        grp_raw_kind = (
            getattr(grp, "group_type", None)
            or getattr(grp, "kind", None)
            or getattr(grp, "relation", None)
        )
        if isinstance(grp_raw_kind, Enum):
            grp_kind = str(grp_raw_kind.value)
        elif grp_raw_kind:
            grp_kind = str(grp_raw_kind)
        else:
            grp_kind = ""

        grp_signals = getattr(grp, "signals", None) or getattr(grp, "signal_ids", None) or []
        member_specs: list[dict[str, Any]] = []
        for item in grp_signals:
            if isinstance(item, str) and item in spec_by_id:
                member_specs.append(spec_by_id[item])
            elif isinstance(item, dict) and item.get("signal_id") in spec_by_id:
                member_specs.append(spec_by_id[item["signal_id"]])
            else:
                sid = getattr(item, "signal_id", None)
                if sid in spec_by_id:
                    member_specs.append(spec_by_id[sid])

        if not member_specs:
            continue

        primary = member_specs[0]
        if not grp_kind:
            grp_kind = "CONFLUENCE_SAME_DIR" if len(member_specs) > 1 else "SINGLE"

        strategy_label = "+".join(dict.fromkeys(m["strategy_id"] for m in member_specs))
        ts_obj = build_r21_timestamps(
            bar_close_ts=primary["decision_ts"],
            timeframe=primary["timeframe"],
        )
        expiry_ts = getattr(ts_obj, "expiry_ts", None)

        payload = format_dry_run_telegram(
            stage=NotificationStage.ENTRY_READY,
            instrument_id=primary["instrument_id"],
            strategy_id=strategy_label,
            strategy_version=STRATEGY_VERSION,
            timeframe=primary["timeframe"],
            direction=primary["direction"],
            signal_close=primary["signal_close"],
            initial_stop=primary["initial_stop"],
            entry_zone=primary["entry_zone"],
            exit_policy=primary["exit_policy"],
            timestamps=ts_obj,
            reason=primary["reason"],
            group_id=str(grp_id),
            session_closed_pending_open=False,
        )

        ez = primary["entry_zone"]
        preview_lines = [
            f"[DRY-RUN] ENTRY_READY · {grp_kind} ({grp_id})",
            f"• Enstrüman: {primary['instrument_id']} ({primary['timeframe']})",
            f"• Strateji: {strategy_label} ({STRATEGY_VERSION}) | Yön: {primary['direction'].upper()}",
            f"• Giriş Bölgesi: {ez[0]:.2f} – {ez[1]:.2f} (Kapanış: {primary['signal_close']:.2f})",
            f"• Stop: {primary['initial_stop']:.2f} | Çıkış: {primary['exit_policy']}",
            f"• Son Geçerlilik (expiry_ts): {_fmt_ts(expiry_ts)}",
            f"• Not: {primary['reason']}",
        ]

        notifications.append(
            {
                "sent_over_network": False,
                "dry_run": True,
                "group_id": str(grp_id),
                "group_kind": grp_kind,
                "signal_ids": [m["signal_id"] for m in member_specs],
                "expiry_ts": _fmt_ts(expiry_ts),
                "telegram_payload": _to_jsonable(payload),
                "preview_text": "\n".join(preview_lines),
            }
        )

    return notifications


def build_daily_digest_text(
    report: dict[str, Any],
    ml_report: dict[str, Any] | None,
) -> str:
    phase = str(report.get("phase") or "FAZ_E")
    cutoff = str(report.get("holdout_lock_cutoff_utc") or "2026-05-01T00:00:00Z")[:10]
    bars_scanned = _fmt_int(report.get("total_bars_scanned"))
    inst_count = _fmt_int(
        report.get("coins_processed")
        if report.get("coins_processed") is not None
        else report.get("instruments_processed")
    )

    delay_stats = report.get("delay_acceptance_stats") or {}
    acc_15 = _acceptance_line(delay_stats, "15")
    acc_60 = _acceptance_line(delay_stats, "60")

    delay_used, top3 = _top_strategy_exits(report, preferred_delay="15", top_k=3)

    lines: list[str] = [
        f"[DRY-RUN] SG-ML-Otonom Günlük Özet ({phase})",
        f"• Holdout Kilidi: < {cutoff} | Taranan Bar: {bars_scanned} ({inst_count} enstrüman)",
        "• Gecikme Kabul Oranları:",
        f"  - {acc_15}",
        f"  - {acc_60}",
        f"• Maliyet Sonrası En İyi 3 Çift ({delay_used} dk):",
    ]

    if top3:
        for rank, row in enumerate(top3, start=1):
            lines.append(
                f"  {rank}) {row['pair']}: Net {_fmt_num(row['net_r_sum'], 2, signed=True, suffix='R')} | "
                f"Exp {_fmt_num(row['expectancy_net_r'], 3, signed=True, suffix='R')} | "
                f"WR {_fmt_pct(row['win_rate'])} | PF {_fmt_num(row['profit_factor_net'], 2)} (n={row['n_closed']})"
            )
    else:
        lines.append("  - Özet performans kaydı bulunamadı.")

    if isinstance(ml_report, dict):
        pooled = ml_report.get("pooled_oos_metrics") or {}
        base = pooled.get("baseline_all") or {}
        top30 = pooled.get("top_30_pct") or {}
        auc = _fmt_num(pooled.get("roc_auc"), 3)
        lines.extend(
            [
                "• ML1 Gölge Sıralama (Purged WF OOS):",
                f"  - ROC-AUC: {auc}",
                f"  - Top %30: Avg {_fmt_num(top30.get('avg_net_r'), 3, signed=True, suffix='R')} "
                f"(WR {_fmt_pct(top30.get('win_rate'))}, PF {_fmt_num(top30.get('profit_factor'), 2)}, n={top30.get('n', 0)})",
                f"  - Baseline: Avg {_fmt_num(base.get('avg_net_r'), 3, signed=True, suffix='R')} "
                f"(WR {_fmt_pct(base.get('win_rate'))}, PF {_fmt_num(base.get('profit_factor'), 2)}, n={base.get('n', 0)})",
            ]
        )
    else:
        lines.append("• ML1 Gölge Sıralama: Rapor sağlanmadı / bulunamadı.")

    lines.append(f"⚠️ {SAFETY_BANNER}")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate dry-run Telegram swing signal & daily digest previews (no network)."
    )
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--ml-report", type=Path, default=DEFAULT_ML_REPORT_PATH)
    parser.add_argument("--out-json", type=Path, default=DEFAULT_OUT_JSON)
    parser.add_argument("--out-txt", type=Path, default=DEFAULT_OUT_TXT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not args.report.exists():
        raise SystemExit(f"FAIL-CLOSED: Report file not found: {args.report}")

    report = json.loads(args.report.read_text(encoding="utf-8"))
    ml_report: dict[str, Any] | None = None
    if args.ml_report and args.ml_report.exists():
        ml_report = json.loads(args.ml_report.read_text(encoding="utf-8"))

    notifications = build_sample_entry_ready_notifications()
    daily_digest_text = build_daily_digest_text(report, ml_report)

    digest_payload = {
        "sent_over_network": False,
        "dry_run": True,
        "safety_notice": SAFETY_BANNER,
        "generated_at_utc": _fmt_ts(datetime.now(timezone.utc)),
        "report_source": str(args.report),
        "ml_report_source": str(args.ml_report) if ml_report is not None else None,
        "strategy_version": str(STRATEGY_VERSION),
        "daily_digest_text": daily_digest_text,
        "entry_ready_notifications": notifications,
    }

    txt_sections = [daily_digest_text]
    for notif in notifications:
        txt_sections.append("-" * 48)
        txt_sections.append(notif["preview_text"])
    txt_output = "\n".join(txt_sections) + "\n"

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(
        json.dumps(_to_jsonable(digest_payload), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    args.out_txt.parent.mkdir(parents=True, exist_ok=True)
    args.out_txt.write_text(txt_output, encoding="utf-8")


if __name__ == "__main__":
    main()
