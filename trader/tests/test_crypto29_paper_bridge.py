"""Kripto 29 -> Ana 5 Sinyal -> Salt-Okunur Sync -> Telegram 12C Uçtan Uca Köprü Testleri."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from trader_engine.errors import LiveExecutionDisabledError
from trader_telegram.config import ControlCenterConfig
from trader_telegram.reader import load_readonly_snapshot

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[1]


def _load_mod(name: str, rel: str):
    path = REPO_TRADER / rel
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_sync_panel_readonly_preserves_wal_and_converts_copy_to_delete(tmp_path: Path):
    sync_mod = _load_mod("sync_panel_readonly", "scripts/sync_panel_readonly.py")
    src = tmp_path / "motor_learner"
    dst = tmp_path / "ro_panel_learner"
    (src / "ml1_ogren").mkdir(parents=True)
    (src / "olcum").mkdir(parents=True)

    # Orijinal SQLite WAL modunda
    db_src = src / "ledger.sqlite"
    con = sqlite3.connect(str(db_src))
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, val TEXT)")
        con.execute("INSERT INTO t VALUES (1, 'ok')")
        con.commit()
    finally:
        con.close()

    (src / "status.json").write_text('{"mode":"paper"}\n', encoding="utf-8")
    (src / "notifications_main.jsonl").write_text('{"group_id":"G1"}\n', encoding="utf-8")
    (src / "ml1_ogren" / "model_32.json").write_text('{"trained":true,"n_samples":47401}\n', encoding="utf-8")

    # Kaynak == hedef reddedilir
    with pytest.raises(ValueError):
        sync_mod.sync_readonly_copies(src, src)

    res = sync_mod.sync_readonly_copies(src, dst)
    assert "ledger.sqlite" in res["copied"]
    assert "notifications_main.jsonl" in res["copied"]
    assert "ml1_ogren/model_32.json" in res["copied"]

    # Orijinal hâlâ WAL, kopya ise DELETE modunda!
    c_src = sqlite3.connect(str(db_src))
    c_dst = sqlite3.connect(str(dst / "ledger.sqlite"))
    try:
        assert c_src.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert c_dst.execute("PRAGMA journal_mode").fetchone()[0].lower() == "delete"
        assert c_dst.execute("SELECT val FROM t WHERE id=1").fetchone()[0] == "ok"
    finally:
        c_src.close()
        c_dst.close()


def test_bridge_end_to_end_updates_status_syncs_and_telegram_reads_it(tmp_path: Path):
    bridge_mod = _load_mod("crypto29_paper_bridge", "scripts/crypto29_paper_bridge.py")
    scanner_test = _load_mod("test_crypto29_auto_scanner", "tests/test_crypto29_auto_scanner.py")

    now = datetime(2026, 12, 15, 16, 15, tzinfo=UTC)
    learner_dir = tmp_path / "motor_learner"
    sync_dest = tmp_path / "ro_panel_learner"
    state_dir = tmp_path / "tg_state"
    bars_db = tmp_path / "paper_live_bars.sqlite"
    http = scanner_test._make_mock_http(now, stale=False)

    # Canlı mod reddedilir
    with pytest.raises(LiveExecutionDisabledError):
        bridge_mod.run_bridge_cycle(
            bars_db_path=bars_db,
            learner_dir=learner_dir,
            sync_dest_dir=sync_dest,
            now_override=now,
            mode="live",
            http_get=http,
        )

    # 1. döngü: Kripto 29 taze -> status.json güncellenir -> sync_dest'e kopyalanır
    res = bridge_mod.run_bridge_cycle(
        bars_db_path=bars_db,
        learner_dir=learner_dir,
        sync_dest_dir=sync_dest,
        now_override=now,
        mode="paper",
        http_get=http,
    )
    assert res["live_execution_disabled"] is True
    assert res["scan"]["freshness_ok"] is True
    assert res["scan"]["total_crypto"] == 29
    assert res["synced"] is True
    assert (sync_dest / "status.json").is_file()

    # Telegram 12C okuyucusu senkronize edilen salt-okunur kopyayı sorunsuz okur
    cfg = ControlCenterConfig(
        token="123456:FAKE_BRIDGE_TOKEN",
        chat_id=900111222,
        user_id=900111222,
        data_dir=sync_dest,
        state_dir=state_dir,
        strategies_path=REPO_TRADER / "config" / "paper_strategies.json",
        universe_path=REPO_TRADER / "config" / "universe.production.json",
    )
    snap = load_readonly_snapshot(cfg, now_fn=lambda: now + timedelta(minutes=1))
    assert snap.mode == "paper"
    assert snap.live_execution_disabled is True
    assert snap.last_scan_at is not None
