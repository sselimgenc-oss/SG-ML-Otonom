"""2015-2026-04 XAU, BRENT, SPX, XU100 3-Donemli (D1: 2015-19, D2: 2020-23, D3: 2024-26.04) Eleme Hunisi."""
from __future__ import annotations

import glob
import importlib.util
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
ADIL = RESEARCH / "adil_test"
KITAP = RESEARCH / "kitap_test"
MA = RESEARCH / "ma_test"
SPOT = RESEARCH / "spot_2015"

sys.path.insert(0, str(ADIL))
sys.path.insert(0, str(SPOT))
import cekirdek as C  # noqa: E402
from kos_spot import PERIODS, PreInd, eval_periods, load_uncoded_ohlcv, period_bounds, translate_rule  # noqa: E402

SERIES_COST = [
    ("XAU_1d", 0.0003),
    ("BRENT_1d", 0.0003),
    ("SPX_1d", 0.0003),
    ("XU100_1d", 0.0005),
]


def load_trad(name: str) -> pd.DataFrame:
    df = pd.read_csv(HERE / "veri" / f"{name}.csv.gz", index_col=0, parse_dates=True)
    for c in ("open", "high", "low", "close", "volume"):
        df[c] = df[c].astype(float)
    return df


def main():
    t0 = time.time()
    sys.path.insert(0, str(KITAP))
    from motor import kos as kos_kitap

    veri = {s: load_trad(s) for s, _ in SERIES_COST}
    sinirlar = {s: {p: period_bounds(veri[s].index, p) for p in PERIODS} for s, _ in SERIES_COST}

    kitap_mods = []
    coded_ids = set()
    for yol in sorted(glob.glob(str(KITAP / "stratejiler/[ab][0-9]*.py"))):
        spec = importlib.util.spec_from_file_location(Path(yol).stem, yol)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        kitap_mods.append(m.STRATEJILER)
        coded_ids.update(m.STRATEJILER.keys())

    uncoded_ohlcv = load_uncoded_ohlcv(coded_ids)
    rows = []

    for sname, mal in SERIES_COST:
        df = veri[sname]
        close = df["close"].to_numpy(float)
        ind = PreInd(df)
        sn = sinirlar[sname]
        for strats in kitap_mods:
            for sid, fn in strats.items():
                try:
                    sig = fn(df)
                    kay, egri, pf2 = {}, {}, {}
                    for p, (b, e) in PERIODS.items():
                        kay[p], egri[p] = [], []
                        i0_p, _ = sn[p]
                        kos_kitap(df, sig, mal, df.index[i0_p].tz_localize(None).isoformat(), e, kayit=kay[p], egri=egri[p])
                        g = np.array([k[4] for k in kay[p]], float)
                        pf2[p] = C.pf_hesapla(g - 2 * mal) if len(g) else np.nan
                    r = {"id": sid, "kume": "KITAP", "seri": sname, "pf2_D2": pf2["D2"], "pf2_D3": pf2["D3"]}
                    r.update(eval_periods(kay, egri, close, sn))
                    rows.append(r)
                except Exception:
                    continue

        sig_cache = {}
        for sid, blob in uncoded_ohlcv:
            sig = translate_rule(blob, ind)
            key = (sig["long_giris"].to_numpy().tobytes(), sig["short_giris"].to_numpy().tobytes())
            if key not in sig_cache:
                kay, egri, pf2 = {}, {}, {}
                for p, (b, e) in PERIODS.items():
                    kay[p], egri[p] = [], []
                    i0_p, _ = sn[p]
                    kos_kitap(df, sig, mal, df.index[i0_p].tz_localize(None).isoformat(), e, kayit=kay[p], egri=egri[p])
                    g = np.array([k[4] for k in kay[p]], float)
                    pf2[p] = C.pf_hesapla(g - 2 * mal) if len(g) else np.nan
                sig_cache[key] = (eval_periods(kay, egri, close, sn), pf2["D2"], pf2["D3"])
            ev, p2d2, p2d3 = sig_cache[key]
            r = {"id": sid, "kume": "OTO_OHLCV", "seri": sname, "pf2_D2": p2d2, "pf2_D3": p2d3}
            r.update(ev)
            rows.append(r)
        print(f"Kitap+Oto done for {sname}: {len(rows)} rows ({time.time()-t0:.1f}s)", flush=True)

    # MA (121)
    def _load_mod(name, path):
        sp = importlib.util.spec_from_file_location(name, str(path))
        md = importlib.util.module_from_spec(sp)
        sys.modules[name] = md
        sp.loader.exec_module(md)
        return md

    sys.path.insert(0, str(MA))
    sys.modules.pop("motor", None)
    sys.modules.pop("strateji", None)
    _ma_motor = _load_mod("motor", MA / "motor.py")
    sim_ma = _ma_motor.simulate
    _ma_strat = _load_mod("strateji", MA / "strateji.py")
    ma_build_all = _ma_strat.build_all
    ma_s100 = _load_mod("ma_s100", MA / "s100.py")
    kartlar = json.loads((MA / "periyotlu_100.json").read_text(encoding="utf-8"))

    for sname, mal in SERIES_COST:
        df = veri[sname].copy()
        df.index = df.index.tz_localize(None)
        o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
        sn = sinirlar[sname]
        sigs = {k: v for k, v in ma_build_all(df).items()}
        I = ma_s100.Ind(df)
        for s in kartlar:
            if s["no"] in ma_s100.NOT_TESTABLE:
                continue
            try:
                sigs[s["no"]] = ma_s100.build(s, I)[0]
            except Exception:
                continue
        for sid, sig in sigs.items():
            try:
                kay, egri, pf2 = {}, {}, {}
                for p in PERIODS:
                    i0, i1 = sn[p]
                    kay[p], egri[p] = [], []
                    sim_ma(o, h, l, c, sig, mal, i0, i1, kayit=kay[p], egri=egri[p])
                    pf2[p] = sim_ma(o, h, l, c, sig, mal * 2, i0, i1).pf
                r = {"id": sid, "kume": "MA", "seri": sname, "pf2_D2": pf2["D2"], "pf2_D3": pf2["D3"]}
                r.update(eval_periods(kay, egri, c, sn))
                rows.append(r)
            except Exception:
                continue
        print(f"MA done for {sname}: {len(rows)} rows ({time.time()-t0:.1f}s)", flush=True)

    res = pd.DataFrame(rows)
    res.to_csv(HERE / "geleneksel_sonuc.csv", index=False)

    f1 = res[(res["n_D1"] >= 20) & (res["pf_D1"] > 1.1)]
    f2 = f1[(f1["n_D2"] >= 20) & (f1["pf_D2"] > 1.2) & (f1["pf2_D2"] > 1.0) & (f1["arin_D2"] > 0)]
    f3 = f2[(f2["n_D3"] >= 15) & (f2["pf_D3"] > 1.2) & (f2["pf2_D3"] > 1.0) & (f2["arin_D3"] > 0) & (f2["p_D3"] < 0.05)]
    bh_ok = C.bh_kabul(res["p_D3"].to_numpy(float), 0.10)
    f_bh = res[bh_ok & (res["n_D1"] >= 20) & (res["pf_D1"] > 1.1) & (res["n_D2"] >= 20) & (res["pf_D2"] > 1.2) & (res["arin_D2"] > 0) & (res["n_D3"] >= 15) & (res["pf_D3"] > 1.2) & (res["arin_D3"] > 0)]

    summary = {
        "total_rows": len(res),
        "unique_strategies": int(res["id"].nunique()),
        "D1_pass_rows": len(f1),
        "D1_pass_unique": int(f1["id"].nunique()),
        "D2_pass_rows": len(f2),
        "D2_pass_unique": int(f2["id"].nunique()),
        "D3_pass_rows": len(f3),
        "D3_pass_unique": int(f3["id"].nunique()),
        "BH_q10_pass_rows": len(f_bh),
        "elapsed_s": round(time.time() - t0, 1),
    }
    (HERE / "geleneksel_ozet.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    f3.sort_values(["pf_D3", "p_D3"], ascending=[False, True]).to_csv(HERE / "geleneksel_gecenler.csv", index=False)
    print("SUMMARY:", json.dumps(summary))
    print("TOP D3 PASSERS:")
    print(f3[["id", "kume", "seri", "n_D1", "pf_D1", "n_D2", "pf_D2", "n_D3", "pf_D3", "p_D3"]].to_string(index=False))


if __name__ == "__main__":
    main()
