"""archive/ledger_v1 (kilitli, eski) ile defter v2 (yeniden oynatılmış) işlemlerini karşılaştırır -> archive/ledger_v1/DIFF.md.
Kullanım: python scripts/ledger_diff.py <dal_kökü> <v2_kök> state state_v4
v1 sınırı: v1 state.json last_bar; v2 yalnız exit_t <= o sınır olan işlemler (aynı pencere). Yalnız sayı ve toplam R; yorum yok."""
import json
import sys
from pathlib import Path

import pandas as pd


def _tr(p: Path) -> pd.DataFrame:
    return pd.read_csv(p) if p.exists() and p.stat().st_size else pd.DataFrame(columns=["exit_t", "r", "r_ex_funding"])


def _last_bar(p: Path):
    return json.loads(p.read_text()).get("last_bar") if p.exists() else None


def compare(v1: Path, v2: Path) -> list[tuple]:
    """Satırlar: (ledger/enstrüman, n_v1, sum_R_v1, n_v2, sum_R_v2, v1_son_bar)."""
    rows = []
    for ref in sorted(v1.rglob("trades.csv")):
        rel = ref.parent.relative_to(v1)
        last = _last_bar(ref.with_name("state.json"))
        a, b = _tr(ref), _tr(v2 / rel / "trades.csv")
        if last is not None:
            b = b[b["exit_t"] <= last]
        rows.append((str(rel), len(a), float(a["r"].sum()), len(b), float(b["r"].sum()), last))
    return rows


def render(rows: list[tuple]) -> str:
    out = ["# Defter v1 -> v2 karşılaştırma (PLAN §14.1)", "",
           "v1: DD/günlük zarar kilitli, `fund` özellikli model. v2: kilitsiz, `fund`suz. v2 yalnız v1'in son barına (v1 last_bar) kadar kapanan işlemler. Toplam R = trades.csv `r` (v1 ve v2 koşu anındaki funding durumuyla).", "",
           "| defter/enstrüman | v1 n | v1 toplam R | v2 n | v2 toplam R |", "|--|--|--|--|--|"]
    out += [f"| {n} | {n1} | {s1:+.3f} | {n2} | {s2:+.3f} |" for n, n1, s1, n2, s2, _ in rows]
    if rows:
        out.append(f"| **toplam** | {sum(r[1] for r in rows)} | {sum(r[2] for r in rows):+.3f} | {sum(r[3] for r in rows)} | {sum(r[4] for r in rows):+.3f} |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    br, v2, rows = Path(sys.argv[1]), Path(sys.argv[2]), []
    a = br / "archive" / "ledger_v1"
    if not a.exists():
        print("arşiv yok: karşılaştırma atlandı")
        sys.exit(0)
    for d in sys.argv[3:]:
        rows += [(f"{d}/{n}" if n != "." else d, *r) for n, *r in compare(a / d, v2 / d)]
    (a / "DIFF.md").write_text(render(rows))
    print(render(rows))
