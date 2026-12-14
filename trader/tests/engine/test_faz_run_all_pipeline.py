# trader/tests/engine/test_faz_run_all_pipeline.py
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from faz_run_all_pipeline import build_steps, run_pipeline  # noqa: E402


def test_build_steps_quick_contains_expected_steps() -> None:
    steps = build_steps("quick", python_exe="python3")
    names = [name for name, _ in steps]

    assert "faz_ops_health_check.py" in names
    assert "faz_g_build_dashboard.py" in names
    assert "faz_g_telegram_digest.py" in names
    assert any("pytest" in name for name in names)
    assert all(cmd[0] == "python3" for _, cmd in steps)


def test_build_steps_full_respects_skip_ingest() -> None:
    steps_skip = build_steps("full", python_exe="python3", skip_ingest=True)
    names_skip = [name for name, _ in steps_skip]
    assert not any(name.startswith("faz_d_ingest_") for name in names_skip)
    assert "faz_e1_crypto_pilot.py" in names_skip
    assert "faz_ops_health_check.py" in names_skip

    steps_full = build_steps("full", python_exe="python3", skip_ingest=False)
    names_full = [name for name, _ in steps_full]
    assert "faz_d_ingest_crypto.py" in names_full
    assert "faz_d_ingest_yahoo.py" in names_full
    assert len(names_full) == len(names_skip) + 2


def test_run_pipeline_quick_dry_run_returns_dry_run_and_zero_exit() -> None:
    report, exit_code = run_pipeline(mode="quick", python_exe="python3", dry_run=True)

    assert exit_code == 0
    assert report["overall_status"] == "DRY_RUN"
    assert report["dry_run"] is True
    assert report["failed_step"] is None
    assert report["steps_executed"] == report["steps_planned"]
    assert all(step["status"] == "DRY_RUN" and step["exit_code"] == 0 for step in report["steps"])
