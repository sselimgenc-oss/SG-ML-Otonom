"""PLAN §14.1 göç (yalnız Actions işi paper-durum'a itebilir): dal kökünde state.json ledger_version 2 değilse
state/ -> archive/ledger_v1/state/ ve state_v4/ -> archive/ledger_v1/state_v4/ taşınır (git mv). Sonra catchup paper.start'tan taze dizinlere oynatır.
Kullanım: python scripts/ledger_v2_migrate.py <dal_kökü>   (çıktı: 'migrated' | 'ok')"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

DIRS = ("state", "state_v4")


def is_v2(root: Path) -> bool:
    sj = root / "state" / "state.json"
    return sj.exists() and json.loads(sj.read_text()).get("ledger_version") == 2


def migrate(root: Path) -> bool:
    """True = taşıma yapıldı. Eski defter yoksa (boş dal) veya zaten v2 ise dokunmaz."""
    if is_v2(root) or not any((root / d).exists() for d in DIRS):
        return False
    dst = root / "archive" / "ledger_v1"
    dst.mkdir(parents=True, exist_ok=True)
    for d in DIRS:
        if not (root / d).exists():
            continue
        if (dst / d).exists():
            raise SystemExit(f"{dst / d} zaten var: göç yarım kalmış, elle bak")
        r = subprocess.run(["git", "-C", str(root), "mv", d, f"archive/ledger_v1/{d}"], capture_output=True)
        if r.returncode:  # git deposu değil / izlenmiyor
            shutil.move(str(root / d), str(dst / d))
    return True


if __name__ == "__main__":
    print("migrated" if migrate(Path(sys.argv[1])) else "ok")
