#!/usr/bin/env python3
"""Öncelik 5 — Paper Performans Takibi ve ML1 Kalibrasyon / Sıralama Gücü Ölçücüsü.

Güvenlik ve Dürüstlük İlkeleri:
- Tamamen gözlem amaçlıdır; strateji, risk veya eşik değişikliği ASLA yapmaz (otomatik_degisiklik=False).
- Yalnızca salt-okunur ledger.sqlite kapalı Ana 5 işlemlerini okur; araştırma holdout verisine dokunmaz.
- Örneklem yetersizse (n < min_islem) sahte kalibrasyon başarısı üretmez (gecti=False).
- ML1 skoru sıralama puanıdır; kalibrasyon sapması (ECE) ve üst %30 vs taban R farkıyla ölçülür.
- Sonuçları ml1_ogren/durum.json içindeki 'kalibrasyon' bloğuna atomik yazar (Telegram 🧠 Yapay zekâ ve Pano A okur).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
_REPO_TRADER = _HERE.parent
_SRC_DIR = _REPO_TRADER / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from trader_core import ml1_gorunum as MG  # noqa: E402
from trader_core import panel_data as P  # noqa: E402

UTC = timezone.utc
DEFAULT_MIN_SAMPLES = 30
DEFAULT_ECE_MAX = 0.10


def _finite_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def compute_ml1_calibration(
    scored_outcomes: Sequence[tuple[float, float]],
    *,
    min_islem: int = DEFAULT_MIN_SAMPLES,
    ece_maks: float = DEFAULT_ECE_MAX,
    n_bins: int = 5,
) -> dict[str, Any]:
    """(ml1_skor, realized_r) çiftlerinden ECE, kovalar ve Üst %30 vs Taban sıralama farkını hesaplar."""
    clean = [
        (max(0.0, min(1.0, float(sc))), float(r))
        for sc, r in scored_outcomes
        if _finite_float(sc) is not None and _finite_float(r) is not None
    ]
    n = len(clean)
    if n == 0:
        return {
            "n": 0,
            "min_islem": int(min_islem),
            "ece": None,
            "ece_maks": float(ece_maks),
            "gecti": False,
            "yeterli_orneklem": False,
            "otomatik_degisiklik": False,
            "top30_avg_r": None,
            "baseline_avg_r": None,
            "lift_r": None,
            "buckets": [],
        }

    # Sabit 3 kullanıcı kovası (Telegram 🧠 Yapay zekâ ekranıyla tutarlı)
    bucket_specs = (
        ("0,60+", lambda s: s >= 0.60),
        ("0,50-0,60", lambda s: 0.50 <= s < 0.60),
        ("<0,50", lambda s: s < 0.50),
    )
    buckets: list[dict[str, Any]] = []
    for label, pred in bucket_specs:
        sub = [(s, r) for s, r in clean if pred(s)]
        if not sub:
            buckets.append({"aralik": label, "n": 0, "kazanma_yuzde": None, "ort_r": None, "toplam_r": None})
            continue
        wins = sum(1 for _, r in sub if r > 0.0)
        tot_r = math.fsum(r for _, r in sub)
        buckets.append(
            {
                "aralik": label,
                "n": len(sub),
                "kazanma_yuzde": round(wins / len(sub) * 100.0, 1),
                "ort_r": round(tot_r / len(sub), 3),
                "toplam_r": round(tot_r, 3),
            }
        )

    # Üst %30 vs Taban sıralama gücü (lift)
    sorted_desc = sorted(clean, key=lambda x: x[0], reverse=True)
    k_top = max(1, int(math.ceil(n * 0.30)))
    top30 = sorted_desc[:k_top]
    baseline_avg_r = math.fsum(r for _, r in clean) / n
    top30_avg_r = math.fsum(r for _, r in top30) / len(top30)
    lift_r = top30_avg_r - baseline_avg_r

    # Beklenen Kalibrasyon Hatası (ECE) — eşit genişlikli [0,1] bölmeler
    ece_acc = 0.0
    step = 1.0 / max(1, int(n_bins))
    for i in range(max(1, int(n_bins))):
        lo = i * step
        hi = 1.0 + 1e-9 if i == n_bins - 1 else (i + 1) * step
        sub = [(s, r) for s, r in clean if lo <= s < hi]
        if not sub:
            continue
        mean_pred = math.fsum(s for s, _ in sub) / len(sub)
        emp_win = sum(1 for _, r in sub if r > 0.0) / len(sub)
        ece_acc += (len(sub) / n) * abs(mean_pred - emp_win)

    ece = round(ece_acc, 4)
    enough = n >= int(min_islem)
    passed = bool(enough and ece <= float(ece_maks) and lift_r >= 0.0)

    return {
        "n": n,
        "min_islem": int(min_islem),
        "ece": ece,
        "ece_maks": float(ece_maks),
        "gecti": passed,
        "yeterli_orneklem": enough,
        "otomatik_degisiklik": False,
        "top30_avg_r": round(top30_avg_r, 4),
        "baseline_avg_r": round(baseline_avg_r, 4),
        "lift_r": round(lift_r, 4),
        "buckets": buckets,
    }


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def run_calibration_update(
    *,
    learner_dir: Path,
    min_islem: int = DEFAULT_MIN_SAMPLES,
    ece_maks: float = DEFAULT_ECE_MAX,
    write_durum: bool = True,
    now_override: datetime | None = None,
) -> dict[str, Any]:
    """ledger.sqlite salt-okunur okunur, kalibrasyon hesaplanır ve istenirse durum.json güncellenir."""
    now_utc = (now_override or datetime.now(UTC)).astimezone(UTC)
    ledger_path = learner_dir / "ledger.sqlite"
    scored_outcomes: list[tuple[float, float]] = []

    if ledger_path.is_file():
        led = P.open_ledger_ro(str(ledger_path), "learner")
        try:
            decisions = led.list_decisions()
            closed = led.list_closed_trades(None, None, P.CLOSED_MAX)
        finally:
            led.close()
        dec_map = {d.id: d for d in decisions}
        for t in closed:
            if t.exit_ts is None:
                continue
            d = dec_map.get(t.decision_id)
            if d is None or MG.kesif_mi(d):
                continue
            sc = MG.skor(d)
            r = _finite_float(t.r_multiple)
            if sc is not None and r is not None:
                scored_outcomes.append((sc, r))

    cal = compute_ml1_calibration(scored_outcomes, min_islem=min_islem, ece_maks=ece_maks)
    cal["hesaplandi_utc"] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    durum_path = learner_dir / "ml1_ogren" / "durum.json"
    if write_durum:
        try:
            durum_doc = json.loads(durum_path.read_text(encoding="utf-8"))
            if not isinstance(durum_doc, dict):
                durum_doc = {}
        except (OSError, ValueError):
            durum_doc = {"aktif": True, "asama": "suzme" if scored_outcomes else "ogrenme"}
        durum_doc["kalibrasyon"] = cal
        durum_doc["guncellendi"] = now_utc.isoformat()
        _atomic_write_json(durum_path, durum_doc)

    return {
        "schema": "ml1_paper_calibration/1",
        "ledger_path": str(ledger_path),
        "durum_updated": bool(write_durum),
        "kalibrasyon": cal,
    }


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Paper Performans Takibi ve ML1 Kalibrasyon Ölçücüsü")
    ap.add_argument("--learner-dir", type=Path, default=_REPO_TRADER / "var" / "learner")
    ap.add_argument("--min-islem", type=int, default=DEFAULT_MIN_SAMPLES)
    ap.add_argument("--ece-maks", type=float, default=DEFAULT_ECE_MAX)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(list(argv) if argv is not None else None)

    res = run_calibration_update(
        learner_dir=args.learner_dir,
        min_islem=args.min_islem,
        ece_maks=args.ece_maks,
        write_durum=not args.dry_run,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
