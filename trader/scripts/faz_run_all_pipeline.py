#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_REPORT_PATH = Path("trader/docs/devir/PIPELINE_RUN_REPORT.json")
SCRIPTS_DIR = Path("trader/scripts")
TESTS_DIR = Path("trader/tests/engine")


def _fmt_ts(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _tail(text: str, max_chars: int = 1200) -> str:
    if not text:
        return ""
    return text[-max_chars:]


def build_steps(
    mode: str,
    *,
    python_exe: str,
    skip_ingest: bool = False,
) -> list[tuple[str, list[str]]]:
    def _py(script_name: str) -> tuple[str, list[str]]:
        return (script_name, [python_exe, str(SCRIPTS_DIR / script_name)])

    if mode == "quick":
        test_files = sorted(str(p) for p in TESTS_DIR.glob("test_faz_*.py"))
        pytest_cmd = [python_exe, "-m", "pytest", "-q", *(test_files if test_files else [str(TESTS_DIR)])]
        return [
            _py("faz_ops_health_check.py"),
            _py("faz_g_build_dashboard.py"),
            _py("faz_g_telegram_digest.py"),
            ("pytest:test_faz_*.py", pytest_cmd),
        ]

    if mode == "full":
        steps: list[tuple[str, list[str]]] = []
        if not skip_ingest:
            steps.extend(
                [
                    _py("faz_d_ingest_crypto.py"),
                    _py("faz_d_ingest_yahoo.py"),
                ]
            )
        steps.extend(
            [
                _py("faz_e1_crypto_pilot.py"),
                _py("faz_e2_full_universe.py"),
                _py("faz_f_ml1_shadow.py"),
                _py("faz_f2_ml1_ensemble.py"),
                _py("faz_h_virtual_forward.py"),
                _py("faz_e3_portfolio_risk_sim.py"),
                _py("faz_g_build_dashboard.py"),
                _py("faz_g_telegram_digest.py"),
                _py("faz_ops_health_check.py"),
            ]
        )
        return steps

    raise ValueError(f"Unsupported mode: {mode}")


def run_pipeline(
    *,
    mode: str,
    python_exe: str,
    skip_ingest: bool = False,
    dry_run: bool = False,
) -> tuple[dict[str, Any], int]:
    steps = build_steps(mode, python_exe=python_exe, skip_ingest=skip_ingest)
    pipeline_start = datetime.now(timezone.utc)
    t0_all = time.monotonic()

    env = os.environ.copy()
    existing_pp = env.get("PYTHONPATH", "")
    extra_pp = f"trader/src{os.pathsep}trader/paket"
    env["PYTHONPATH"] = f"{extra_pp}{os.pathsep}{existing_pp}" if existing_pp else extra_pp

    results: list[dict[str, Any]] = []
    failed_step: str | None = None
    final_exit_code = 0

    for idx, (name, cmd) in enumerate(steps, start=1):
        step_start = datetime.now(timezone.utc)
        t0 = time.monotonic()
        print(f"[{idx:02d}/{len(steps):02d}] START {name} -> {' '.join(cmd)}", flush=True)

        if dry_run:
            results.append(
                {
                    "step": idx,
                    "name": name,
                    "command": cmd,
                    "status": "DRY_RUN",
                    "exit_code": 0,
                    "duration_seconds": 0.0,
                    "started_at_utc": _fmt_ts(step_start),
                    "finished_at_utc": _fmt_ts(step_start),
                    "stdout_tail": "",
                    "stderr_tail": "",
                }
            )
            continue

        try:
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
            rc = int(proc.returncode)
            stdout_tail = _tail(proc.stdout)
            stderr_tail = _tail(proc.stderr)
        except Exception as exc:
            rc = 127
            stdout_tail = ""
            stderr_tail = str(exc)

        duration = round(time.monotonic() - t0, 3)
        step_end = datetime.now(timezone.utc)
        status = "PASS" if rc == 0 else "FAIL"

        results.append(
            {
                "step": idx,
                "name": name,
                "command": cmd,
                "status": status,
                "exit_code": rc,
                "duration_seconds": duration,
                "started_at_utc": _fmt_ts(step_start),
                "finished_at_utc": _fmt_ts(step_end),
                "stdout_tail": stdout_tail,
                "stderr_tail": stderr_tail,
            }
        )
        print(f"[{idx:02d}/{len(steps):02d}] {status} {name} (exit={rc}, {duration:.2f}s)", flush=True)

        if rc != 0:
            failed_step = name
            final_exit_code = rc
            break

    pipeline_end = datetime.now(timezone.utc)
    report = {
        "phase": "PIPELINE_RUN",
        "mode": mode,
        "skip_ingest": bool(skip_ingest),
        "dry_run": bool(dry_run),
        "overall_status": "FAIL" if failed_step else ("DRY_RUN" if dry_run else "PASS"),
        "failed_step": failed_step,
        "exit_code": final_exit_code,
        "started_at_utc": _fmt_ts(pipeline_start),
        "finished_at_utc": _fmt_ts(pipeline_end),
        "total_duration_seconds": round(time.monotonic() - t0_all, 3),
        "steps_planned": len(steps),
        "steps_executed": len(results),
        "steps": results,
    }
    return report, final_exit_code


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SG-ML-Otonom FAZ D-H Pipeline Orchestrator.")
    parser.add_argument("--mode", choices=("quick", "full"), default="quick")
    parser.add_argument("--skip-ingest", action="store_true", help="Skip FAZ D ingestion steps in full mode.")
    parser.add_argument("--python", type=str, default=sys.executable)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--dry-run", action="store_true", help="Print planned commands without executing.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report, exit_code = run_pipeline(
        mode=args.mode,
        python_exe=args.python,
        skip_ingest=args.skip_ingest,
        dry_run=args.dry_run,
    )

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Pipeline report written to {args.report} (status={report['overall_status']}, exit={exit_code})", flush=True)
    if exit_code != 0:
        raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
