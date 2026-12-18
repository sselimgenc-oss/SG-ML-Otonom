#!/usr/bin/env python3
"""FAZ OPS — Tek Komutlu Sistem Sağlığı, Holdout Kilidi ve Güvenlik Denetim Scripti."""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from trader_engine.errors import LiveExecutionDisabledError
from trader_engine.instruments import InstrumentType, load_universe_config
from trader_engine.marketdata.adapter import SWING_HOLDOUT_START

DEFAULT_UNIVERSE = Path("trader/config/universe.production.json")
DEFAULT_DB = Path("trader/var/faz_d_bars.sqlite")
DEFAULT_OUT = Path("trader/docs/devir/OPS_AUDIT_REPORT.json")


def run_audit(*, universe_path: Path, db_path: Path, out_path: Path, devir_dir: Path = Path("trader/docs/devir"), var_dir: Path = Path("trader/var")) -> tuple[int, dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    exit_code = 0

    # 1. Evren kontrolü (98 enstrüman: 30 BIST, 30 ABD, 29 Kripto, 9 Emtia)
    u = load_universe_config(universe_path, allow_fixture=False)
    counts = {
        "total": len(u.instruments),
        "bist": sum(1 for m in u.instruments if m.instrument_type == InstrumentType.BIST_EQUITY),
        "us": sum(1 for m in u.instruments if m.instrument_type == InstrumentType.US_EQUITY),
        "crypto": sum(1 for m in u.instruments if m.instrument_type in (InstrumentType.CRYPTO_SPOT, InstrumentType.CRYPTO_PERPETUAL)),
        "commodity": sum(1 for m in u.instruments if m.instrument_type == InstrumentType.COMMODITY_SPOT),
    }
    u_ok = counts == {"total": 104, "bist": 30, "us": 30, "crypto": 35, "commodity": 9}
    checks.append({"name": "universe_104", "status": "PASS" if u_ok else "FAIL", "detail": counts})
    if not u_ok:
        exit_code = 1

    # 2. SQLite holdout kilidi (< 2026-05-01T00:00:00)
    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute("SELECT COUNT(*), COUNT(DISTINCT instrument_id), MAX(close_ts) FROM market_bars").fetchone()
            n_bars, n_inst, max_cts = int(row[0] or 0), int(row[1] or 0), str(row[2] or "")
            cutoff = SWING_HOLDOUT_START.strftime("%Y-%m-%dT%H:%M:%S")
            viol = conn.execute("SELECT COUNT(*) FROM market_bars WHERE close_ts >= ?", (cutoff,)).fetchone()[0]
        finally:
            conn.close()
        if int(viol) > 0:
            checks.append({"name": "sqlite_holdout_lock", "status": "FAIL", "detail": {"violations": int(viol), "max_close_ts": max_cts}})
            exit_code = 2
        else:
            checks.append({"name": "sqlite_holdout_lock", "status": "PASS", "detail": {"bars": n_bars, "instruments": n_inst, "max_close_ts": max_cts}})
    else:
        checks.append({"name": "sqlite_holdout_lock", "status": "WARN", "detail": "db_not_found"})

    # 3. Canlı yürütme kilidi sınıfı mevcut ve istisna fırlatır
    from trader_engine.execution_guard import assert_supported_mode
    try:
        assert_supported_mode("live", context="faz_ops_health_check")
        checks.append({"name": "live_execution_disabled", "status": "FAIL", "detail": "live_mode_allowed"})
        exit_code = 2
    except LiveExecutionDisabledError:
        checks.append({"name": "live_execution_disabled", "status": "PASS", "detail": "live_rejected"})

    # 4. Çıktı/rapor varlığı ve sent_over_network=False kontrolü
    expected_artifacts = [
        devir_dir / "FAZ_E1_CRYPTO_PILOT_REPORT.json",
        var_dir / "dashboard.html",
        var_dir / "telegram_dry_run_digest.json",
    ]
    missing = [str(p) for p in expected_artifacts if not p.exists()]
    net_safe = True
    tg_json = var_dir / "telegram_dry_run_digest.json"
    if tg_json.exists():
        tg_data = json.loads(tg_json.read_text(encoding="utf-8"))
        net_safe = tg_data.get("sent_over_network") is False
    if not net_safe:
        exit_code = 2
    checks.append({
        "name": "artifacts_and_dry_run",
        "status": "PASS" if (not missing and net_safe) else ("FAIL" if not net_safe else "WARN"),
        "detail": {"missing": missing, "telegram_sent_over_network": not net_safe},
    })

    report = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "exit_code": exit_code,
        "checks": checks,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for c in checks:
        print(f"[{c['status']}] {c['name']}: {c['detail']}")
    return exit_code, report


def main() -> None:
    p = argparse.ArgumentParser(description="SG-ML-Otonom Ops Health & Holdout Audit")
    p.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE)
    p.add_argument("--db", type=Path, default=DEFAULT_DB)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = p.parse_args()
    code, _ = run_audit(universe_path=args.universe, db_path=args.db, out_path=args.out)
    raise SystemExit(code)


if __name__ == "__main__":
    main()
