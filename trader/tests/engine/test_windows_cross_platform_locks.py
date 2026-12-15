"""PAKET 1 — Capraz Platform (Windows + Linux) Dosya Kilidi, Disk Alani ve Coklu Surec Guvenlik Testleri.

Iki bagimsiz OS surecinin ayni StateStore'u es zamanli acamadigini, surec kapaninca/dusunce kilidin
guvenle serbest kaldigini ve EntryPause / RiskLadderLog / ban_store / Ledger disk denetiminin
Windows + POSIX uzerinde deterministik calistigini dogrular.
"""
from __future__ import annotations

import datetime as dt
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from trader_core import ban_store, risk_ladder
from trader_core.filelock import LOCK_EX, LOCK_NB, LOCK_SH, LOCK_UN, disk_free_bytes, flock, peak_rss_mib
from trader_engine.clock import SimClock
from trader_engine.errors import StateError
from trader_engine.pause import EntryPause
from trader_engine.state import StateStore

SRC_DIR = str(Path(__file__).resolve().parents[2] / "src")


def _subproc_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = SRC_DIR + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


def test_two_independent_processes_cannot_open_same_statestore(tmp_path: Path):
    """Iki ayri Python sureci ayni StateStore'u es zamanli acamaz; ilk surec kapaninca ikincisi acabilir."""
    db_path = tmp_path / "state_learner.sqlite"
    ready_file = tmp_path / "holder_ready.txt"
    release_file = tmp_path / "holder_release.txt"

    holder_code = (
        "import time\n"
        "from pathlib import Path\n"
        "from trader_engine.state import StateStore\n"
        f"st = StateStore({str(db_path)!r}, bot='learner')\n"
        f"Path({str(ready_file)!r}).write_text('READY', encoding='utf-8')\n"
        f"deadline = time.monotonic() + 15.0\n"
        f"while not Path({str(release_file)!r}).exists() and time.monotonic() < deadline:\n"
        "    time.sleep(0.05)\n"
        "st.close()\n"
    )
    probe_code = (
        "import sys\n"
        "from trader_engine.errors import StateError\n"
        "from trader_engine.state import StateStore\n"
        "try:\n"
        f"    st = StateStore({str(db_path)!r}, bot='learner')\n"
        "    st.close()\n"
        "    print('OPENED')\n"
        "    sys.exit(0)\n"
        "except StateError as e:\n"
        "    print('LOCKED:', e)\n"
        "    sys.exit(42)\n"
    )

    holder = subprocess.Popen(
        [sys.executable, "-c", holder_code],
        env=_subproc_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 10.0
        while not ready_file.exists() and time.monotonic() < deadline:
            assert holder.poll() is None, f"holder erken cikti: {holder.stderr.read() if holder.stderr else ''}"
            time.sleep(0.05)
        assert ready_file.exists(), "holder hazir sinyali vermedi"

        # 1. Ayni anda baska surec StateStore acamamali -> exit 42 (StateError)
        probe1 = subprocess.run(
            [sys.executable, "-c", probe_code],
            env=_subproc_env(),
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert probe1.returncode == 42, f"beklenen kilit reddi (42), gelen {probe1.returncode}: {probe1.stdout} {probe1.stderr}"
        assert "LOCKED:" in probe1.stdout

        # 2. Ayni surecten de acilamamali
        with pytest.raises(StateError):
            StateStore(str(db_path), bot="learner")

        # 3. Ilk surec temizce kapaninca ikinci surec acabilmeli
        release_file.write_text("GO", encoding="utf-8")
        holder.wait(timeout=10)
        assert holder.returncode == 0
    finally:
        if holder.poll() is None:
            holder.kill()
            holder.wait(timeout=5)

    probe2 = subprocess.run(
        [sys.executable, "-c", probe_code],
        env=_subproc_env(),
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert probe2.returncode == 0 and "OPENED" in probe2.stdout


def test_crashed_process_releases_statestore_lock(tmp_path: Path):
    """Kilidi tutan surec aniden os._exit(99) ile dusunce OS kilidi serbest birakir ve yeni motor acilabilir."""
    db_path = tmp_path / "crash_state.sqlite"
    ready_file = tmp_path / "crash_ready.txt"
    crash_trigger = tmp_path / "crash_now.txt"
    holder_code = (
        "import os, time\n"
        "from pathlib import Path\n"
        "from trader_engine.state import StateStore\n"
        f"st = StateStore({str(db_path)!r}, bot='learner')\n"
        f"Path({str(ready_file)!r}).write_text('READY', encoding='utf-8')\n"
        f"deadline = time.monotonic() + 15.0\n"
        f"while not Path({str(crash_trigger)!r}).exists() and time.monotonic() < deadline:\n"
        "    time.sleep(0.05)\n"
        "os._exit(99)\n"  # st.close() cagrilmadan ani surec dususu
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", holder_code],
        env=_subproc_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 10.0
        while not ready_file.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert ready_file.exists()
        with pytest.raises(StateError):
            StateStore(str(db_path), bot="learner")
        crash_trigger.write_text("CRASH", encoding="utf-8")
        proc.wait(timeout=10)
        assert proc.returncode == 99
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)

    # OS ani dususte kilidi serbest birakti -> yeniden acilabilmeli
    st = StateStore(str(db_path), bot="learner")
    st.close()


def test_cross_platform_lock_primitives_pause_ban_ladder_and_metrics(tmp_path: Path):
    """flock (EX/SH/NB/UN), EntryPause, ban_store, RiskLadderLog, disk_free_bytes ve peak_rss_mib."""
    lk_path = tmp_path / "raw.lock"
    fd1 = os.open(str(lk_path), os.O_RDWR | os.O_CREAT, 0o644)
    fd2 = os.open(str(lk_path), os.O_RDWR | os.O_CREAT, 0o644)
    try:
        flock(fd1, LOCK_EX | LOCK_NB)
        with pytest.raises(OSError):
            flock(fd2, LOCK_EX | LOCK_NB)
        flock(fd1, LOCK_UN)
        flock(fd2, LOCK_SH | LOCK_NB)
        flock(fd1, LOCK_SH | LOCK_NB)
        flock(fd1, LOCK_UN)
        flock(fd2, LOCK_UN)
    finally:
        os.close(fd1)
        os.close(fd2)

    clk = SimClock(dt.datetime(2026, 4, 1, 12, 0, tzinfo=dt.timezone.utc))
    pause = EntryPause(str(tmp_path / "PAUSE.learner"), clk, audit_path=str(tmp_path / "pause_audit.jsonl"), bot="learner")
    assert pause.add("manual", "audit", "test") is True
    assert pause.active() is True
    assert pause.remove("manual", "audit") is True
    assert pause.active() is False

    bp = ban_store.ban_path(str(tmp_path), "https://fapi.binance.com")
    assert ban_store.write_ban(bp, until_ms=1_800_000_100_000, http=418, source="test", now_ms=1_800_000_000_000) is True
    rec = ban_store.read_ban(bp, now_ms=1_800_000_001_000)
    assert rec is not None and rec.until_ms == 1_800_000_100_000

    lg = risk_ladder.LadderLog(str(tmp_path / "ladder.jsonl"))
    lg.append("initial", "audit", clk.now(), amount=10_000.0)
    assert lg.state() is not None and lg.state().dep_net == pytest.approx(10_000.0)

    assert disk_free_bytes(str(tmp_path)) > 0
    assert peak_rss_mib() > 0.0
