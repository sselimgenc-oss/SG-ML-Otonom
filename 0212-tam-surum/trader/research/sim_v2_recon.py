#!/usr/bin/env python3
"""sim_v2 mutabakat KAPISI: gercek kagit islemleri (ledger) ile sim_v2'nin R'si karsilastirilir.

Cikis kodu 0 = GECTI (ort |dR| <= --max-mean-dr ve karsilastirilan kapali islem >= --min-trades); 1 = KALDI; 2 = girdi hatasi.
Adaylar bu depodaki kodla uretilir (trader_ml.ml1.scan.scan_pair_tf; motorun aday uretimiyle ayni), pickle okunmaz.
Uyusmayan islem (aday yok/birden cok, giris bari farkli, bar verisi yok, sim kapanmadi) cokmez: tabloda durumuyla raporlanir ve
karsilastirmaya dahil edilmez.

Kullanim:
  PYTHONPATH=src:paket python research/sim_v2_recon.py --ledger var/learner/ledger.sqlite --data-dir var/history
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim_v2 as M  # noqa: E402

ROOT = M.ROOT
FLOOR_FROM_REAL = pd.Timestamp("2026-11-27T00:41:00", tz="UTC")   # stop tabani canliya girdigi an (botun o anki davranisi)


def read_ledger(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        ent = pd.read_sql("select e.*,d.bar_close_ts,d.trigger_tf from trade_entries e join decision_events d on d.id=e.decision_id order by e.entry_ts", c)
        ext = pd.read_sql("select * from trade_exits", c).set_index("trade_id")
    finally:
        c.close()
    return ent, ext


def build_candidates(ent: pd.DataFrame, data_dir: Path, cfg, cut, grid_start, after=None, cache=None) -> pd.DataFrame:
    """Ledgerdeki (cift, tf) icin motorun tarayicisiyla aday tablosu (CAND_COLUMNS). Veri yoksa bos."""
    from trader_ml.ml1 import scan as SCN
    cache = {} if cache is None else cache
    if after is None:
        after = pd.Timestamp(ent.bar_close_ts.min()).tz_convert("UTC") - pd.Timedelta(days=1) if len(ent) else pd.Timestamp("2000-01-01", tz="UTC")
    parts = []
    for (pair, tf), _ in ent.groupby(["pair", "trigger_tf"]):
        b = cache.get((pair, tf)) or cache.setdefault((pair, tf), M.load_bars(data_dir, pair, tf, with_sub=False, cut=cut, grid_start=grid_start, cfg=cfg))
        if b is None:
            continue
        _, trig, h4 = b
        ids = [x for x in cfg.arms if x.endswith("@" + tf)]
        parts.append(SCN.scan_pair_tf(pair, tf, trig, h4, ids, after=after))
    parts = [p for p in parts if len(p)]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def reconcile(ent, ext, data_dir, cfg, cut, grid_start, floor_from=None, cand=None):
    """-> DataFrame (islem basina bir satir; `durum`: ok | acik_gercek | <uyusmazlik kodu>)."""
    cache: dict = {}
    if cand is None:
        cand = build_candidates(ent, data_dir, cfg, cut, grid_start, cache=cache)
    if len(cand):
        cand = cand.assign(dts=pd.to_datetime(cand.decision_ts, utc=True))
    rows = []
    for r in ent.itertuples():
        d = dict(id=r.trade_id, pair=r.pair.split("/")[0], tf=r.trigger_tf, setup=r.setup, side=r.side, stop_real=r.planned_stop, durum="ok")
        rows.append(d)
        try:
            k = (r.pair, r.trigger_tf)
            b = cache.get(k) or cache.setdefault(k, M.load_bars(data_dir, r.pair, r.trigger_tf, with_sub=False, cut=cut, grid_start=grid_start, cfg=cfg))
            if b is None:
                d["durum"] = "bar_verisi_yok"
                continue
            b, trig, _ = b
            ts = pd.Timestamp(r.bar_close_ts)
            ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
            m = cand[(cand.pair == r.pair) & (cand.tf == r.trigger_tf) & (cand.setup == r.setup) & (cand.dts == ts)] if len(cand) else cand
            if len(m) == 0:
                d["durum"] = "aday_yok"
                continue
            st: dict = {}
            pr = M.prep_rows(b, r.pair, m, st, floor_from, cfg)
            reds = [x for x in st if x not in ("cand", "genisletildi")]
            d["floor"] = ("RED:" + reds[0]) if reds else ("genis" if st.get("genisletildi") else "-")
            got = pr.get(r.setup, [])
            if not got:
                d["durum"] = "elendi_stop_tabani"
                continue
            if len(got) > 1:
                d["durum"] = f"birden_cok_aday({len(got)})"
                continue
            t, sgn, stop, tg, eref, side = got[0]
            d["stop_sim"] = stop
            if t + 1 >= len(b.t_ns) or b.t_ns[t + 1] != pd.Timestamp(r.entry_ts).value:
                d["durum"] = "giris_bari_farkli"
                continue
            emode = M.find_arm(r.setup).EXIT_MODE
            rule = M.rule_array(b, trig, r.trigger_tf, r.setup, side) if emode == "target" and M.exit_rule_of(r.setup) is not None else None
            x = M.sim2(b, t, sgn, stop, tg, emode, M.VARS["A"], M.time_stop_of(r.setup), M.PARAMS.trail_atr, eref, rule, cfg)
            if x is None or x == "skip":
                d["durum"] = "sim_acik" if x is None else "sim_gecersiz_dolum"
            else:
                d.update(sim_exit=pd.Timestamp(x[0], tz="UTC"), sim_R=x[1])
            if r.trade_id in ext.index:
                xx = ext.loc[r.trade_id]
                d.update(real_exit=pd.Timestamp(xx.exit_ts), real_why=xx.exit_reason, real_R=xx.r_multiple,
                         real_R_exf=(xx.gross_pnl - xx.fee_exit - r.fee_entry) / r.planned_risk)
            elif d["durum"] == "ok":
                d["durum"] = "acik_gercek"
        except Exception as e:  # noqa: BLE001 - tek islem kapiyi dusurmesin; uyusmazlik olarak raporlanir
            d["durum"] = f"hata:{type(e).__name__}:{str(e)[:80]}"
    return pd.DataFrame(rows)


def evaluate(D: pd.DataFrame, max_mean_dr: float, min_trades: int) -> tuple[bool, str, pd.DataFrame]:
    cl = D[(D.durum == "ok") & D.get("real_R", pd.Series(dtype=float)).notna() & D.get("sim_R", pd.Series(dtype=float)).notna()].copy() if len(D) and "real_R" in D and "sim_R" in D else D.iloc[0:0].copy()
    if len(cl):
        cl["dR"] = cl.sim_R - cl.real_R
        cl["dR_exf"] = cl.sim_R - cl.real_R_exf
    n = len(cl)
    mean_abs = float(cl.dR.abs().mean()) if n else float("nan")
    if n < min_trades:
        return False, f"KALDI: karsilastirilan kapali islem {n} < {min_trades} (ort |dR| {mean_abs:.4f})", cl
    if not mean_abs <= max_mean_dr:
        return False, f"KALDI: ort |dR| {mean_abs:.4f} > {max_mean_dr} (n={n})", cl
    return True, f"GECTI: ort |dR| {mean_abs:.4f} <= {max_mean_dr} (n={n})", cl


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ledger", type=Path, default=ROOT / "var" / "learner" / "ledger.sqlite")
    ap.add_argument("--data-dir", type=Path, default=ROOT / "var" / "history")
    ap.add_argument("--config-dir", type=Path, default=M.CONFIG_DIR)
    ap.add_argument("--cut", default=str(M.DEFAULT_CUT.date()), help="veri kesimi (bu andan onceki mumlar), UTC")
    ap.add_argument("--grid-start", default=str(M.DEFAULT_GRID_START.date()))
    ap.add_argument("--after", default=None, help="aday taramasi baslangici (varsayilan: ilk islem karar zamani - 1 gun)")
    ap.add_argument("--floor-mode", choices=("tum", "gercek"), default="gercek", help="gercek: stop tabani yalniz 27.11 00:41Z sonrasi (botun o anki davranisi; kapi varsayilani); tum: tum gecmiste")
    ap.add_argument("--max-mean-dr", type=float, default=0.03)
    ap.add_argument("--min-trades", type=int, default=10)
    a = ap.parse_args(argv)
    if not a.ledger.exists():
        print(f"HATA: ledger yok: {a.ledger}", file=sys.stderr)
        return 2
    if not a.data_dir.is_dir():
        print(f"HATA: veri dizini yok: {a.data_dir}", file=sys.stderr)
        return 2
    cut, g0 = (pd.Timestamp(x, tz="UTC") if pd.Timestamp(x).tzinfo is None else pd.Timestamp(x) for x in (a.cut, a.grid_start))
    after = None if a.after is None else pd.Timestamp(a.after, tz="UTC")
    cfg = M.SimCfg(a.config_dir)
    ent, ext = read_ledger(a.ledger)
    cand = build_candidates(ent, a.data_dir, cfg, cut, g0, after=after)
    D = reconcile(ent, ext, a.data_dir, cfg, cut, g0, None if a.floor_mode == "tum" else FLOOR_FROM_REAL, cand=cand)
    ok, msg, cl = evaluate(D, a.max_mean_dr, a.min_trades)
    pd.set_option("display.width", 300)
    pd.set_option("display.max_columns", 40)
    if len(cl):
        cols = ["id", "pair", "tf", "setup", "side", "floor", "stop_real", "stop_sim", "real_exit", "real_why", "sim_exit", "real_R", "sim_R", "dR", "dR_exf"]
        print(cl[cols].to_string(float_format=lambda x: f"{x:.4f}"))
    other = D[D.durum != "ok"] if len(D) else D
    print(f"islem: {len(D)}  karsilastirilan kapali: {len(cl)}  uyusmayan/acik: {len(other)}")
    if len(other):
        print(other[["id", "pair", "tf", "setup", "durum"]].to_string())
    if len(cl):
        print(f"ort |dR| {cl.dR.abs().mean():.4f}  isaretli {cl.dR.mean():.4f}  max |dR| {cl.dR.abs().max():.4f}  funding'siz ort |dR| {cl.dR_exf.abs().mean():.4f}")
    print(msg)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
