#!/usr/bin/env python3
"""SG-ML-Otonom — v7 Piyasa Kapanışına Göre Ayrılmış Zamanlayıcılar + 15dk Stop İzleyici Kurulumu.

Mevcut /etc/systemd/system/sg-multimarket-daily.service dosyasından gerçek yol/kullanıcı/sync
parametrelerini otomatik okur; eski 00:30 toplu zamanlayıcıyı kapatır ve şu 4 zamanlayıcıyı kurar:
  1. sg-bist-daily.timer         -> Pzt–Cum 18:20 TSİ (15:20 UTC) --markets bist
  2. sg-us-daily.timer           -> Sal–Cmt 00:15 TSİ (Pzt–Cum 21:15 UTC) --markets us
  3. sg-commodity-daily.timer    -> Sal–Cmt 01:15 TSİ (Pzt–Cum 22:15 UTC) --markets commodity
  4. sg-live-stop-watcher.timer  -> Her 15 dk (7/24) live_stop_watcher.py
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

SYSTEMD_DIR = Path("/etc/systemd/system")


def parse_existing_service_args(service_text: str) -> dict[str, str]:
    """Mevcut sg-multimarket-daily.service içinden User, Group, WorkingDirectory ve CLI flaglerini çıkarır."""
    info = {
        "user": "root",
        "group": "trader",
        "workdir": "/opt/trader",
        "python": "/opt/trader/.venv/bin/python",
        "bars_db": "/opt/trader/var/paper_live_bars.sqlite",
        "learner_dir": "/opt/trader/var/learner",
        "sync_dest": "",
    }
    for line in service_text.splitlines():
        s = line.strip()
        if s.startswith("User="):
            info["user"] = s.split("=", 1)[1].strip()
        elif s.startswith("Group="):
            info["group"] = s.split("=", 1)[1].strip()
        elif s.startswith("WorkingDirectory="):
            info["workdir"] = s.split("=", 1)[1].strip()
        elif s.startswith("ExecStart="):
            cmd = s.split("=", 1)[1].strip()
            m_py = re.search(r"(/\S*python\S*)", cmd)
            if m_py:
                info["python"] = m_py.group(1).strip("'\"")
            for flag, key in (("--bars-db", "bars_db"), ("--learner-dir", "learner_dir"), ("--sync-dest", "sync_dest")):
                m = re.search(rf"{flag}[=\s]+(\S+)", cmd)
                if m:
                    info[key] = m.group(1)
    return info


def build_unit_files(info: dict[str, str]) -> dict[str, str]:
    sync_flag = f" --sync-dest {info['sync_dest']}" if info["sync_dest"] else ""
    base_mm = (
        f"{info['python']} {info['workdir']}/scripts/multi_market_paper_updater.py "
        f"--bars-db {info['bars_db']} --learner-dir {info['learner_dir']}{sync_flag} --mode paper"
    )
    base_watch = (
        f"{info['python']} {info['workdir']}/scripts/live_stop_watcher.py "
        f"--learner-dir {info['learner_dir']}{sync_flag} --mode paper"
    )

    def _svc(desc: str, exec_cmd: str) -> str:
        return (
            f"[Unit]\nDescription={desc}\nAfter=network-online.target\nWants=network-online.target\n\n"
            f"[Service]\nType=oneshot\nUser={info['user']}\nGroup={info['group']}\n"
            f"WorkingDirectory={info['workdir']}\n"
            f"Environment=PYTHONPATH={info['workdir']}/src:{info['workdir']}/scripts\n"
            f"ExecStart={exec_cmd}\n"
        )

    def _tmr(desc: str, on_cal: str, unit: str) -> str:
        return (
            f"[Unit]\nDescription={desc}\n\n"
            f"[Timer]\nOnCalendar={on_cal}\nPersistent=true\nUnit={unit}\n\n"
            f"[Install]\nWantedBy=timers.target\n"
        )

    return {
        "sg-bist-daily.service": _svc("SG-ML-Otonom BIST 30 Günlük Tarayıcı (18:20 TSİ)", f"{base_mm} --markets bist"),
        "sg-bist-daily.timer": _tmr("SG-ML-Otonom BIST 30 Zamanlayıcı (Pzt-Cum 18:20 TSİ)", "Mon..Fri 15:20:00 UTC", "sg-bist-daily.service"),
        "sg-us-daily.service": _svc("SG-ML-Otonom ABD 30 Günlük Tarayıcı (00:15 TSİ)", f"{base_mm} --markets us"),
        "sg-us-daily.timer": _tmr("SG-ML-Otonom ABD 30 Zamanlayıcı (Sal-Cmt 00:15 TSİ)", "Mon..Fri 21:15:00 UTC", "sg-us-daily.service"),
        "sg-commodity-daily.service": _svc("SG-ML-Otonom Emtia 9 Günlük Tarayıcı (01:15 TSİ)", f"{base_mm} --markets commodity"),
        "sg-commodity-daily.timer": _tmr("SG-ML-Otonom Emtia 9 Zamanlayıcı (Sal-Cmt 01:15 TSİ)", "Mon..Fri 22:15:00 UTC", "sg-commodity-daily.service"),
        "sg-live-stop-watcher.service": _svc("SG-ML-Otonom 15dk Canlı Stop ve Fiyat İzleyici", base_watch),
        "sg-live-stop-watcher.timer": _tmr("SG-ML-Otonom 15dk Canlı Stop Zamanlayıcı", "*:00,15,30,45", "sg-live-stop-watcher.service"),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SG-ML-Otonom v7 Systemd Zamanlayıcı Kurulumu")
    ap.add_argument("--systemd-dir", type=Path, default=SYSTEMD_DIR)
    ap.add_argument("--dry-run", action="store_true", help="Dosya yazmadan sadece önizle")
    args = ap.parse_args(argv)

    existing_svc = args.systemd_dir / "sg-multimarket-daily.service"
    svc_text = existing_svc.read_text(encoding="utf-8") if existing_svc.is_file() else ""
    info = parse_existing_service_args(svc_text)
    units = build_unit_files(info)

    if args.dry_run:
        print(f"[DRY-RUN] Tespit edilen ayarlar: {info}")
        for name in sorted(units):
            print(f"--- {name} ---\n{units[name]}")
        return 0

    for name, content in units.items():
        (args.systemd_dir / name).write_text(content, encoding="utf-8")

    cmds = [
        ["systemctl", "daemon-reload"],
        ["systemctl", "disable", "--now", "sg-multimarket-daily.timer"],
        [
            "systemctl",
            "enable",
            "--now",
            "sg-bist-daily.timer",
            "sg-us-daily.timer",
            "sg-commodity-daily.timer",
            "sg-live-stop-watcher.timer",
        ],
    ]
    for cmd in cmds:
        subprocess.run(cmd, check=False)

    print("[OK] 4 yeni zamanlayıcı (BIST 18:20, ABD 00:15, Emtia 01:15, 15dk Stop İzleyici) kuruldu ve etkinleştirildi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
