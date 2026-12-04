"""Tek state.json (atomik) + trades.csv (ekleme). Yol yalnız config'ten (state_dir)."""
import csv
import json
import os
from pathlib import Path

FRESH = {"position": None, "pending": None, "eq_r": 0.0, "peak_r": 0.0, "day": None, "day_r": 0.0, "errors": 0,
         "ok_streak": 0, "halted": None, "last_bar": None, "n_trades": 0, "heartbeat": None, "skipped_cap": 0, "gate": None,
         "feed_src": None, "last_error": None, "lag_h": None}


def paths(cfg: dict) -> tuple[Path, Path]:
    d = Path(cfg["state_dir"])
    return d / "state.json", d / "trades.csv"


def load(path) -> dict:
    p = Path(path)
    if not p.exists():
        return dict(FRESH)
    return {**FRESH, **json.loads(p.read_text())}


def save(path, s: dict) -> None:
    """tmp + fsync + os.replace: yazma ortasında çökme eski dosyayı bozmaz."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(s, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def append_trade(path, row: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    new = not p.exists()
    with open(p, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
