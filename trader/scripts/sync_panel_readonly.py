#!/usr/bin/env python3
"""Salt-okunur Pano A + Telegram Kontrol Merkezi kopyalama betiği.

- Orijinal motor dosyalarına ve SQLite WAL ayarına ASLA dokunmaz.
- SQLite dosyalarını Online Backup API ile geçici kopyaya alır, kopyada
  PRAGMA journal_mode=DELETE uygular ve atomik os.replace ile hedefe taşır.
- JSON/JSONL dosyalarını atomik kopyalar.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any

PLAIN_FILES: tuple[str, ...] = (
    "status.json",
    "olcum/ozet.json",
    "ml1_ogren/durum.json",
    "ml1_ogren/model_32.json",
    "notifications_main.jsonl",
    "crypto29_scan_state.json",
    "multi_market_status.json",
)

SQLITE_FILES: tuple[str, ...] = (
    "ledger.sqlite",
    "shadow_trades.sqlite",
    "hidden_archive.sqlite",
)


def _copy_plain_atomic(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.tmp.{os.getpid()}")
    try:
        shutil.copyfile(src, tmp)
        os.chmod(tmp, 0o644)
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _copy_sqlite_backup_delete_mode(src: Path, dst: Path) -> None:
    """SQLite Backup API + geçici kopyada journal_mode=DELETE (orijinal WAL korunur)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.tmp.{os.getpid()}")
    tmp.unlink(missing_ok=True)
    src_con = sqlite3.connect(str(src), timeout=10.0)
    dst_con = sqlite3.connect(str(tmp), timeout=10.0)
    try:
        src_con.backup(dst_con)
        dst_con.execute("PRAGMA journal_mode=DELETE")
        dst_con.commit()
    except BaseException:
        dst_con.close()
        src_con.close()
        tmp.unlink(missing_ok=True)
        raise
    else:
        dst_con.close()
        src_con.close()
        os.chmod(tmp, 0o644)
        os.replace(tmp, dst)


def sync_readonly_copies(src_dir: Path, dst_dir: Path) -> dict[str, Any]:
    """src_dir (/opt/trader/var/learner) -> dst_dir (/var/lib/trader-panel/learner) güvenli kopya."""
    if src_dir.resolve() == dst_dir.resolve():
        raise ValueError("GÜVENLİK: Kaynak ve hedef dizin aynı olamaz.")

    copied: list[str] = []
    skipped: list[str] = []

    for rel in PLAIN_FILES:
        s = src_dir / rel
        if s.is_file():
            _copy_plain_atomic(s, dst_dir / rel)
            copied.append(rel)
        else:
            skipped.append(rel)

    for rel in SQLITE_FILES:
        s = src_dir / rel
        if s.is_file():
            _copy_sqlite_backup_delete_mode(s, dst_dir / rel)
            copied.append(rel)
        else:
            skipped.append(rel)

    return {
        "schema": "sync_panel_readonly/1",
        "src_dir": str(src_dir),
        "dst_dir": str(dst_dir),
        "copied": copied,
        "skipped": skipped,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Pano A + Telegram salt-okunur veri kopyalayıcı")
    ap.add_argument("--src", type=Path, default=Path("/opt/trader/var/learner"))
    ap.add_argument("--dst", type=Path, default=Path("/var/lib/trader-panel/learner"))
    args = ap.parse_args(argv)

    res = sync_readonly_copies(args.src, args.dst)
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
