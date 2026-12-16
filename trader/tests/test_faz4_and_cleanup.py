"""Faz 4 Karne Raporu ve Kırık Test / Ölü Script Temizlik Aracı Testleri."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import clean_legacy_repo as CLEAN
import faz4_karne_raporu as FAZ4


def test_faz4_karne_raporu_evaluates_and_ranks_strategies(tmp_path: Path) -> None:
    db = tmp_path / "shadow_trades.sqlite"
    con = sqlite3.connect(str(db))
    con.execute(
        """
        CREATE TABLE shadow_trades (
            short_strategy_id TEXT,
            market TEXT,
            status TEXT,
            decision_ts TEXT,
            exit_ts TEXT,
            net_r REAL,
            net_r_usd REAL,
            pnl_usd REAL,
            ml1_skor REAL,
            features_json TEXT
        )
        """
    )
    for i in range(25):
        con.execute(
            "INSERT INTO shadow_trades VALUES (?, ?, 'closed', ?, ?, ?, ?, ?, ?, ?)",
            (
                "C16",
                "bist" if i < 10 else "crypto",
                f"2026-12-{(i % 20) + 1:02d}T00:00:00Z",
                f"2026-12-{(i % 20) + 2:02d}T00:00:00Z",
                1.2 if i % 3 != 0 else -0.5,
                0.4 if i < 10 else None,
                30.0 if i < 10 else None,
                0.70 if i % 3 != 0 else 0.35,
                json.dumps({"F23": 1.0 if i % 3 != 0 else -1.0}),
            ),
        )
    for i in range(25):
        con.execute(
            "INSERT INTO shadow_trades VALUES (?, ?, 'closed', ?, ?, ?, ?, ?, ?, ?)",
            (
                "C01",
                "crypto",
                f"2026-12-{(i % 20) + 1:02d}T00:00:00Z",
                f"2026-12-{(i % 20) + 2:02d}T00:00:00Z",
                -0.8,
                None,
                None,
                0.30,
                json.dumps({"F23": -1.0}),
            ),
        )
    con.commit()
    con.close()

    rows = FAZ4._read_virtual_db(db, "shadow_trades", "shadow")
    rep = FAZ4.evaluate_strategies(rows, min_closed=20)
    assert rep["strategy_count"] == 2
    by_s = {c["strategy"]: c for c in rep["strategies"]}
    assert by_s["C16"]["verdict"] == "TERFI / KORU"
    assert by_s["C16"]["bist_usd_r"] == 4.0
    assert by_s["C01"]["verdict"] == "ARSIV ADAYI"


def test_clean_legacy_repo_dry_run_and_archive_with_bloat(tmp_path: Path) -> None:
    t1 = tmp_path / "tests" / "test_panel_pano.py"
    d1 = tmp_path / "deploy" / "trader-telegram.service"
    r1 = tmp_path / "research" / "old_exp.py"
    s1 = tmp_path / "scripts" / "faz_e8_clean_backtest.py"
    keep_test = tmp_path / "tests" / "test_live_paper_tracker.py"
    keep_live = tmp_path / "scripts" / "faz_h_paper_runner.py"
    for p in (t1, d1, r1, s1, keep_test, keep_live):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# sample\nx = 1\n", encoding="utf-8")

    # Dry-run hiçbir şeye dokunmaz
    assert CLEAN.main(["--trader-root", str(tmp_path), "--include-bloat"]) == 0
    assert all(p.is_file() for p in (t1, d1, r1, s1, keep_test, keep_live))

    # Apply + include-bloat sadece ölü hedefleri taşır, aktife dokunmaz
    assert CLEAN.main(["--trader-root", str(tmp_path), "--apply", "--include-bloat"]) == 0
    assert not t1.exists() and not d1.exists() and not r1.exists() and not s1.exists()
    assert keep_test.is_file() and keep_live.is_file()
    assert (tmp_path / "_legacy_quarantine" / "research" / "old_exp.py").is_file()
    assert (tmp_path / "_legacy_quarantine" / "scripts" / "faz_e8_clean_backtest.py").is_file()
