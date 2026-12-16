#!/usr/bin/env python3
"""SG-ML-Otonom — Faz 4 Adil 32 Strateji Karne ve Terfi Raporu.

Kullanım:
  /opt/trader/.venv/bin/python /opt/trader/scripts/faz4_karne_raporu.py --data-dir /opt/trader/var/learner

Özellikler:
- Salt-okunur (mode=ro): ledger.sqlite, shadow_trades.sqlite, hidden_archive.sqlite okur.
- Holdout araştırma deposuna (faz_d_bars.sqlite) ASLA dokunmaz.
- Her strateji için: Kapanan/Açık sayısı, Kazanma Oranı, Toplam/Ortalama Net R,
  Maksimum Düşüş (MaxDD R), %1 Trim Net R, BIST-USD Reel R, F23 Rejim Uyumlu vs Karşıtı R,
  ML1 Yüksek (>=0.50) vs Düşük (<0.50) Ort. R ve adil Terfi/Bekle/Arşiv önerisi üretir.
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any


def _to_float(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (ValueError, TypeError):
        return None


def _read_virtual_db(db_path: Path, table: str, tier_label: str) -> list[dict[str, Any]]:
    if not db_path.is_file():
        return []
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = con.execute(
            f"""
            SELECT short_strategy_id, market, status, decision_ts, exit_ts,
                   net_r, net_r_usd, pnl_usd, ml1_skor, features_json
            FROM {table}
            ORDER BY COALESCE(exit_ts, decision_ts) ASC
            """
        ).fetchall()
        out: list[dict[str, Any]] = []
        for sid, mkt, st, dts, ets, nr, nr_usd, pnl_usd, ml1, fj in rows:
            out.append(
                {
                    "tier": tier_label,
                    "strategy": str(sid or "").upper(),
                    "market": str(mkt or "").lower(),
                    "status": str(st or "").lower(),
                    "decision_ts": str(dts or ""),
                    "exit_ts": str(ets or ""),
                    "net_r": _to_float(nr) or 0.0,
                    "net_r_usd": _to_float(nr_usd),
                    "pnl_usd": _to_float(pnl_usd),
                    "ml1_skor": _to_float(ml1),
                    "features_json": fj,
                }
            )
        return out
    except sqlite3.Error:
        return []
    finally:
        con.close()


def _max_drawdown_r(r_seq: list[float]) -> float:
    eq = 0.0
    peak = 0.0
    mdd = 0.0
    for r in r_seq:
        eq += r
        if eq > peak:
            peak = eq
        dd = peak - eq
        if dd > mdd:
            mdd = dd
    return round(mdd, 4)


def _trim_1pct_sum(r_seq: list[float]) -> float | None:
    if len(r_seq) < 10:
        return None
    s = sorted(r_seq)
    drop_k = max(1, int(math.ceil(0.01 * len(s))))
    return round(sum(s[:-drop_k]), 4)


def evaluate_strategies(rows: list[dict[str, Any]], *, min_closed: int = 20) -> dict[str, Any]:
    by_strat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        if r["strategy"]:
            by_strat[r["strategy"]].append(r)

    cards: list[dict[str, Any]] = []
    for sid, items in sorted(by_strat.items()):
        closed = [x for x in items if x["status"] == "closed"]
        opened = [x for x in items if x["status"] == "open"]
        r_vals = [x["net_r"] for x in closed]
        n_cl = len(closed)
        wins = sum(1 for v in r_vals if v > 0.0)
        tot_r = round(sum(r_vals), 4)
        mean_r = round(tot_r / n_cl, 4) if n_cl else None
        mdd = _max_drawdown_r(r_vals) if n_cl else 0.0
        trim_r = _trim_1pct_sum(r_vals)

        bist_usd = [x["net_r_usd"] for x in closed if x["market"] == "bist" and x["net_r_usd"] is not None]
        bist_usd_tot = round(sum(bist_usd), 4) if bist_usd else None

        f23_pos, f23_neg = [], []
        for x in closed:
            fj = x.get("features_json")
            if isinstance(fj, str):
                try:
                    fj = json.loads(fj)
                except ValueError:
                    fj = None
            if isinstance(fj, dict):
                f23 = _to_float(fj.get("F23"))
                if f23 is not None:
                    (f23_pos if f23 > 0 else f23_neg).append(x["net_r"])

        ml_hi = [x["net_r"] for x in closed if x["ml1_skor"] is not None and x["ml1_skor"] >= 0.50]
        ml_lo = [x["net_r"] for x in closed if x["ml1_skor"] is not None and x["ml1_skor"] < 0.50]

        if n_cl < min_closed:
            verdict = "BEKLE (Yetersiz Islem)"
        elif tot_r > 0 and (trim_r is None or trim_r > 0) and (bist_usd_tot is None or bist_usd_tot >= 0) and mdd <= 8.0:
            verdict = "TERFI / KORU"
        elif tot_r < -2.0 or (trim_r is not None and trim_r < -2.0):
            verdict = "ARSIV ADAYI"
        else:
            verdict = "GOLGEDE IZLE"

        cards.append(
            {
                "strategy": sid,
                "tier": items[0]["tier"],
                "closed": n_cl,
                "open": len(opened),
                "win_rate_pct": round(100.0 * wins / n_cl, 1) if n_cl else None,
                "total_r": tot_r,
                "mean_r": mean_r,
                "max_dd_r": mdd,
                "trim_1pct_r": trim_r,
                "bist_usd_r": bist_usd_tot,
                "f23_aligned_mean_r": round(sum(f23_pos) / len(f23_pos), 4) if f23_pos else None,
                "f23_counter_mean_r": round(sum(f23_neg) / len(f23_neg), 4) if f23_neg else None,
                "ml1_hi_mean_r": round(sum(ml_hi) / len(ml_hi), 4) if ml_hi else None,
                "ml1_lo_mean_r": round(sum(ml_lo) / len(ml_lo), 4) if ml_lo else None,
                "verdict": verdict,
            }
        )

    cards.sort(key=lambda c: (c["total_r"], c["closed"]), reverse=True)
    return {"strategy_count": len(cards), "min_closed_threshold": min_closed, "strategies": cards}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Faz 4 Adil 32 Strateji Karne Raporu")
    parser.add_argument("--data-dir", type=Path, required=True, help="Learner veri dizini")
    parser.add_argument("--min-closed", type=int, default=20, help="Karar için minimum kapalı işlem")
    parser.add_argument("--json", action="store_true", help="JSON formatında çıktı ver")
    args = parser.parse_args(argv)

    rows = []
    rows.extend(_read_virtual_db(args.data_dir / "shadow_trades.sqlite", "shadow_trades", "shadow"))
    rows.extend(_read_virtual_db(args.data_dir / "hidden_archive.sqlite", "hidden_archive_trades", "hidden"))
    report = evaluate_strategies(rows, min_closed=args.min_closed)

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    print(f"=== FAZ 4 STRATEJI KARNESI (n={report['strategy_count']}, esik={args.min_closed} islem) ===")
    print(f"{'Str':<6} {'Katman':<7} {'Kap':>4} {'Acik':>4} {'WR%':>6} {'NetR':>8} {'Trim1%':>8} {'MaxDD':>7} {'BIST$':>7}  Karar")
    for c in report["strategies"]:
        wr = f"{c['win_rate_pct']:.1f}" if c["win_rate_pct"] is not None else "-"
        tr = f"{c['trim_1pct_r']:+.2f}" if c["trim_1pct_r"] is not None else "-"
        bu = f"{c['bist_usd_r']:+.2f}" if c["bist_usd_r"] is not None else "-"
        print(
            f"{c['strategy']:<6} {c['tier']:<7} {c['closed']:>4} {c['open']:>4} {wr:>6} "
            f"{c['total_r']:>+8.2f} {tr:>8} {c['max_dd_r']:>7.2f} {bu:>7}  {c['verdict']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
