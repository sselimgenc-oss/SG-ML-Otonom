#!/usr/bin/env python3
"""SG-ML-Otonom — ML1 v2 R-Ağırlıklı & Kuyruk-Riski Duyarlı Model Eğitim Aracı.

Kullanım:
  python3 scripts/train_ml1_v2.py --data-dir /opt/trader/var/learner

Güvenlik:
- Yalnızca canlı paper kapanmış işlemlerini (shadow_trades.sqlite) okur.
- Holdout araştırma deposuna (faz_d_bars.sqlite) ASLA dokunmaz.
- Üretilen model observation_only=True bayrağı taşır (sinyalleri veto etmez).
- OOS doğrulama kapısını (AUC >= 0.55 ve yüksek skor ort. R > düşük skor ort. R)
  geçemeyen model varsayılan olarak mevcut model_32.json'un üzerine yazılmaz.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
_SRC = _HERE.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from trader_engine.swing.ml1_v2 import train_ml1_v2_model  # noqa: E402

UTC = timezone.utc


def load_closed_shadow_rows(shadow_db: Path) -> list[dict[str, Any]]:
    if not shadow_db.is_file():
        return []
    con = sqlite3.connect(f"file:{shadow_db}?mode=ro", uri=True)
    try:
        cur = con.execute(
            """
            SELECT short_strategy_id, decision_ts, net_r, features_json
            FROM shadow_trades
            WHERE status = 'closed' AND net_r IS NOT NULL AND features_json IS NOT NULL
            ORDER BY decision_ts ASC
            """
        )
        out: list[dict[str, Any]] = []
        for sid, dts, net_r, fjson in cur.fetchall():
            out.append(
                {
                    "short_strategy_id": str(sid or ""),
                    "decision_ts": str(dts or ""),
                    "net_r": float(net_r),
                    "features": fjson,
                }
            )
        return out
    finally:
        con.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ML1 v2 R-ağırlıklı model eğitimi (gözlem modu)")
    parser.add_argument("--data-dir", type=Path, required=True, help="Learner veri dizini (shadow_trades.sqlite)")
    parser.add_argument("--out-model", type=Path, default=None, help="Çıktı model_32.json yolu")
    parser.add_argument("--min-train", type=int, default=60, help="Minimum eğitim satırı")
    parser.add_argument("--min-oos", type=int, default=20, help="Minimum OOS doğrulama satırı")
    parser.add_argument(
        "--force-write",
        action="store_true",
        help="OOS kapısı geçmese bile gözlem amaçlı model_32.json yaz",
    )
    args = parser.parse_args(argv)

    shadow_db = args.data_dir / "shadow_trades.sqlite"
    out_path = args.out_model or (args.data_dir / "ml1_ogren" / "model_32.json")
    rows = load_closed_shadow_rows(shadow_db)
    model = train_ml1_v2_model(
        rows,
        min_train_rows=args.min_train,
        min_oos_rows=args.min_oos,
        now_utc=datetime.now(UTC),
    )

    meta = model.get("v2_meta") or {}
    publishable = bool(meta.get("publishable"))
    written = False
    if model.get("trained") and (publishable or args.force_write):
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = out_path.with_name(f".{out_path.name}.tmp.{os.getpid()}")
        tmp.write_text(json.dumps(model, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, out_path)
        written = True

    summary = {
        "rows_loaded": len(rows),
        "trained": bool(model.get("trained")),
        "publishable": publishable,
        "written": written,
        "out_path": str(out_path),
        "reason": model.get("reason"),
        "v2_meta": meta,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
