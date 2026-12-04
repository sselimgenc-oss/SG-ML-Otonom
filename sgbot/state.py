"""Tek state.json (atomik) + trades.csv (ekleme). Yol yalnız config'ten (state_dir)."""
import csv
import json
import math
import os
from pathlib import Path

FRESH = {"position": None, "pending": None, "eq_r": 0.0, "peak_r": 0.0, "day": None, "day_r": 0.0, "errors": 0,
         "ok_streak": 0, "halted": None, "last_bar": None, "n_trades": 0, "heartbeat": None, "skipped_cap": 0, "gate": None,
         "feed_src": None, "last_error": None, "lag_h": None, "err_consec": 0, "ledger_version": None,
         "last_adv": None, "stale_since": None}


def paths(cfg: dict) -> tuple[Path, Path]:
    d = Path(cfg["state_dir"])
    return d / "state.json", d / "trades.csv"


def load(path) -> dict:
    p = Path(path)
    if not p.exists():
        return dict(FRESH)
    return {**FRESH, **json.loads(p.read_text())}  # eski NaN/Infinity dosyaları da okunur (python json toleranslı)


def _clean(x):
    """NaN/inf -> None (katı JSON); numpy skalerleri düz Python'a."""
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if hasattr(x, "item") and not isinstance(x, (str, bytes)):
        x = x.item()
    return None if isinstance(x, float) and not math.isfinite(x) else x


def save(path, s: dict) -> None:
    """tmp + fsync + os.replace: yazma ortasında çökme eski dosyayı bozmaz."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(_clean(s), f, allow_nan=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def append_trade(path, row: dict) -> None:
    """Ekleme-yalnız: geçmiş satırlar/başlık asla yeniden yazılmaz. Başlığı eski (yeni sütunlardan yoksun) bir dosyada
    satır MEVCUT başlığa göre yazılır, fazladan alanlar `<ad>_ext.csv` yan dosyasına eklenir (entry_t, exit_t anahtarlı)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    head = None
    if p.exists() and p.stat().st_size:
        with open(p, newline="") as f:
            rd = csv.reader(f)
            head = next(rd, None)
            key = (str(row.get("entry_t")), str(row.get("exit_t")), str(row.get("side")))
            if head and {"entry_t", "exit_t", "side"} <= set(head):
                ix = [head.index(k) for k in ("entry_t", "exit_t", "side")]
                if any(tuple(r[i] for i in ix) == key for r in rd if len(r) == len(head)):
                    return  # aynı işlem zaten yazılmış (state.save hatası sonrası bar yeniden denendi): çift satır yok
    if head is not None and head != list(row):
        extra = {k: v for k, v in row.items() if k not in head}
        if extra:
            append_trade(p.with_name(p.stem + "_ext.csv"), {"entry_t": row.get("entry_t"), "exit_t": row.get("exit_t"), **extra})
        row = {k: row.get(k) for k in head}
    with open(p, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if head is None:
            w.writeheader()
        w.writerow(row)
