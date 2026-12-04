"""Replay bütünlüğü: sıfırdan üretilen trades.csv (yerel state*/) ile paper-durum dalındaki defteri karşılaştırır.
Kullanım: python scripts/replay_diff.py <replay_kök> <dal_kök> state state_v4
Karşılaştırılan sütunlar: entry_t, exit_t, side, entry, stop, exit, kind, risk, r_ex_funding, tf, setup.
Yok sayılanlar: r, funding_final (funding sonradan kesinleşebilir; r funding içerir), ml_score, model_ver (model yeniden eğitimi).
Her defter klasörü (state/, state_v4/ ve alt enstrüman klasörleri) için replay ve dal trades.csv BİRLEŞİMİ kıyaslanır; bir tarafta dosya yoksa
boş küme sayılır ("replay'de işlem var, dalda yok" ya da tersi HATA). Replay yalnız dal state.json'daki last_bar'a (exit_t <= last_bar)
kadar kıyaslanır; dalın her işlemi replay'de olmalı ve tersi."""
import json
import sys
from pathlib import Path

import pandas as pd

COLS = ["entry_t", "exit_t", "side", "entry", "stop", "exit", "kind", "risk", "r_ex_funding", "tf", "setup"]
NUM = ["entry", "stop", "exit", "risk", "r_ex_funding"]


def _load(p: Path) -> pd.DataFrame:
    df = pd.read_csv(p) if p.exists() and p.stat().st_size else pd.DataFrame(columns=COLS)
    return df[COLS].sort_values(["entry_t", "exit_t"]).reset_index(drop=True)


def diff(replay: Path, branch: Path) -> list[str]:
    errs = []
    rels = sorted({p.relative_to(root) for root in (branch, replay) for p in root.rglob("trades.csv")})
    for rel in rels:
        ref = branch / rel  # yoksa: boş küme (state.json da yok -> meta {})
        sj = ref.with_name("state.json")
        meta = json.loads(sj.read_text()) if sj.exists() else {}
        if sj.exists() and meta.get("ledger_version") != 2:  # PLAN §14.1: yalnız v2 state kıyaslanır (v1 arşivlenecek)
            print(f"{rel}: ledger_version != 2, atlandı")
            continue
        last = meta.get("last_bar")
        b, r = _load(ref), _load(replay / rel)
        if last is not None:
            r = r[r["exit_t"] <= last].reset_index(drop=True)
        if len(b) != len(r):
            errs.append(f"{rel}: işlem sayısı dal={len(b)} replay={len(r)}")
            continue
        if not len(b):
            continue
        for c in COLS:
            ok = ((b[c] - r[c]).abs() < 1e-9).all() if c in NUM else (b[c].astype(str) == r[c].astype(str)).all()
            if not ok:
                errs.append(f"{rel}: sütun {c} uyuşmuyor")
    return errs


if __name__ == "__main__":
    rep, br, errs = Path(sys.argv[1]), Path(sys.argv[2]), []
    for d in sys.argv[3:]:
        errs += diff(rep / d, br / d)
    print("\n".join(errs) or "replay == paper-durum (karşılaştırılan sütunlar: " + ", ".join(COLS) + ")")
    sys.exit(1 if errs else 0)
