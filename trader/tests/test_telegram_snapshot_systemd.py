from __future__ import annotations

import fcntl
import subprocess
from pathlib import Path


DEPLOY = Path(__file__).resolve().parents[1] / "deploy" / "systemd"


def test_snapshot_service_wiring_and_flock_contract(tmp_path: Path) -> None:
    publisher = (DEPLOY / "sg-telegram-snapshot.service").read_text()
    assert "sync_panel_readonly.py --publish-snapshot" in publisher
    assert "multi_market_paper_updater.py" not in publisher
    assert "flock -s -n -E 75" in publisher
    lock = tmp_path / ".paper-state.lock"
    with lock.open("w") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        conflict = subprocess.run(
            ["/usr/bin/flock", "-s", "-n", "-E", "75", str(lock), "/bin/true"],
            check=False,
        )
        assert conflict.returncode == 75
        fcntl.flock(f, fcntl.LOCK_UN)
    acquired = subprocess.run(
        ["/usr/bin/flock", "-s", "-n", "-E", "75", str(lock), "/bin/true"],
        check=False,
    )
    assert acquired.returncode == 0

    lock_path = "/opt/trader/var/learner/.paper-state.lock"
    for name in ("sg-bist-daily.service", "sg-us-daily.service", "sg-commodity-daily.service"):
        assert f"--state-lock {lock_path}" in (DEPLOY / name).read_text()
    for name in ("sg-live-stop-watcher.service", "sg-crypto29-bridge.service"):
        unit = (DEPLOY / name).read_text()
        assert f"flock -x {lock_path}" in unit or f"--state-lock {lock_path}" in unit
        assert "--sync-dest" not in unit
