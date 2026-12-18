#!/usr/bin/env python3
"""Salt-okunur Pano A + Telegram Kontrol Merkezi kopyalama betiği.

- Orijinal motor dosyalarına ve SQLite WAL ayarına ASLA dokunmaz.
- SQLite dosyalarını Online Backup API ile geçici kopyaya alır, kopyada
  PRAGMA journal_mode=DELETE uygular ve atomik os.replace ile hedefe taşır.
- JSON/JSONL dosyalarını atomik kopyalar.
- Stage içinde oluşturulan alt dizinlere (olcum/, ml1_ogren/ vb.) açık 0o755 izni uygular.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import uuid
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


def _chmod_dirs_0755(root: Path) -> None:
    """root ve altındaki tüm alt dizinlere açık 0o755 izni uygular."""
    os.chmod(root, 0o755)
    for dirpath, dirnames, _ in os.walk(root):
        for dname in dirnames:
            os.chmod(Path(dirpath) / dname, 0o755)


def _ensure_parent_0755(dst: Path, stop_at: Path | None = None) -> None:
    """dst.parent dizinini oluşturur ve stop_at sınırına kadar 0o755 izni verir."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    cur = dst.parent
    stop_resolved = stop_at.resolve() if stop_at is not None else None
    while True:
        os.chmod(cur, 0o755)
        if stop_resolved is None or cur.resolve() == stop_resolved or cur.parent == cur:
            break
        cur = cur.parent


def _copy_plain_atomic(src: Path, dst: Path, *, root_dir: Path | None = None) -> None:
    _ensure_parent_0755(dst, stop_at=root_dir)
    tmp = dst.with_name(f".{dst.name}.tmp.{os.getpid()}")
    try:
        shutil.copyfile(src, tmp)
        os.chmod(tmp, 0o644)
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _copy_sqlite_backup_delete_mode(src: Path, dst: Path, *, root_dir: Path | None = None) -> None:
    """SQLite Backup API + geçici kopyada journal_mode=DELETE (orijinal WAL korunur)."""
    _ensure_parent_0755(dst, stop_at=root_dir)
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

    dst_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(dst_dir, 0o755)
    copied: list[str] = []
    skipped: list[str] = []

    for rel in PLAIN_FILES:
        s = src_dir / rel
        if s.is_file():
            _copy_plain_atomic(s, dst_dir / rel, root_dir=dst_dir)
            copied.append(rel)
        else:
            skipped.append(rel)

    for rel in SQLITE_FILES:
        s = src_dir / rel
        if s.is_file():
            _copy_sqlite_backup_delete_mode(s, dst_dir / rel, root_dir=dst_dir)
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


def publish_snapshot(src_dir: Path, dst_dir: Path) -> dict[str, Any]:
    """Publish one complete immutable copy and atomically point ``current`` at it."""
    if src_dir.resolve() == dst_dir.resolve():
        raise ValueError("GÜVENLİK: Kaynak ve hedef dizin aynı olamaz.")
    dst_dir.mkdir(parents=True, exist_ok=True)
    snapshots = dst_dir / ".snapshots"
    snapshots.mkdir(parents=True, exist_ok=True, mode=0o755)
    os.chmod(snapshots, 0o755)
    lock_path = dst_dir / ".publish.lock"
    with lock_path.open("a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        for stale in snapshots.iterdir():
            if stale.name.startswith("stage-") and stale.is_dir() and not stale.is_symlink():
                shutil.rmtree(stale, ignore_errors=True)
        for stale_link in dst_dir.glob(".current.tmp.*"):
            if stale_link.is_symlink():
                stale_link.unlink(missing_ok=True)
        fingerprint = {}
        for rel in (*PLAIN_FILES, *SQLITE_FILES):
            source = src_dir / rel
            for candidate in (source, Path(f"{source}-wal") if rel in SQLITE_FILES else source):
                key = str(candidate.relative_to(src_dir))
                if candidate.is_file():
                    stat = candidate.stat()
                    fingerprint[key] = [stat.st_ino, stat.st_mtime_ns, stat.st_size]
        current = dst_dir / "current"
        if current.is_symlink():
            previous = current.resolve()
            try:
                if json.loads((previous / ".source-fingerprint.json").read_text()) == fingerprint:
                    return {"schema": "sync_panel_snapshot/1", "generation": previous.name,
                            "current": str(current), "unchanged": True}
            except (OSError, ValueError):
                pass
            for rel in SQLITE_FILES:
                if not (src_dir / rel).is_file() and (previous / rel).is_file():
                    raise RuntimeError(f"Critical SQLite source disappeared: {rel}")
        stage = Path(tempfile.mkdtemp(prefix="stage-", dir=snapshots))
        os.chmod(stage, 0o755)
        generation = snapshots / f"generation-{uuid.uuid4().hex}"
        link_tmp = dst_dir / f".current.tmp.{os.getpid()}"
        published = False
        try:
            result = sync_readonly_copies(src_dir, stage)
            _chmod_dirs_0755(stage)
            try:
                status = json.loads((stage / "status.json").read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise RuntimeError("Snapshot status.json invalid; publication canceled.") from exc
            if not isinstance(status, dict):
                raise RuntimeError("Snapshot status.json eksik; yayın iptal edildi.")
            fp_path = stage / ".source-fingerprint.json"
            fp_path.write_text(json.dumps(fingerprint, sort_keys=True))
            os.chmod(fp_path, 0o644)
            os.replace(stage, generation)
            link_tmp.unlink(missing_ok=True)
            os.symlink(os.path.relpath(generation, dst_dir), link_tmp)
            os.replace(link_tmp, dst_dir / "current")
            published = True
            try:
                _prune_old_generations(snapshots, generation)
            except OSError as exc:
                print(f"Snapshot published; old generation cleanup failed: {exc}", file=sys.stderr)
            return {**result, "schema": "sync_panel_snapshot/1", "generation": generation.name,
                    "current": str(dst_dir / "current")}
        finally:
            if not published:
                link_tmp.unlink(missing_ok=True)
                shutil.rmtree(stage, ignore_errors=True)
                shutil.rmtree(generation, ignore_errors=True)


def _prune_old_generations(snapshots: Path, current: Path) -> None:
    """Keep current + previous generation and skip generations pinned by readers."""
    generations = sorted(
        (p for p in snapshots.iterdir() if p.name.startswith("generation-") and p.is_dir() and not p.is_symlink()),
        key=lambda p: p.stat().st_mtime_ns,
        reverse=True,
    )
    current_resolved = current.resolve()
    keep = {current_resolved}
    previous = next((p.resolve() for p in generations if p.resolve() != current_resolved), None)
    if previous is not None:
        keep.add(previous)
    for generation in generations:
        if generation.resolve() in keep:
            continue
        try:
            fd = os.open(generation, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                shutil.rmtree(generation)
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
        except OSError:
            continue


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Pano A + Telegram salt-okunur veri kopyalayıcı")
    ap.add_argument("--src", type=Path, default=Path("/opt/trader/var/learner"))
    ap.add_argument("--dst", type=Path, default=Path("/var/lib/trader-panel/learner"))
    ap.add_argument("--publish-snapshot", action="store_true", help="Komple bir sürüm yayınla ve current işaretçisini değiştir")
    args = ap.parse_args(argv)

    res = publish_snapshot(args.src, args.dst) if args.publish_snapshot else sync_readonly_copies(args.src, args.dst)
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
