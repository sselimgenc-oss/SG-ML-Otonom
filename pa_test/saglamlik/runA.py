"""T1 Run A: tum kombolar, S0, yalniz agregalar + regresyon kaydi."""
import sys, os, traceback
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from saglamlik.ortak import *

def agreg(r, y, g, c, m):
    d = dict(n=int(m.sum()))
    rr = r[m]
    d["top"] = float(rr.sum()); d["top_poz"] = float(rr[rr > 0].sum()); d["top_neg"] = float(rr[rr < 0].sum())
    d["n_long"] = int((y[m] == 1).sum()); d["n_short"] = int((y[m] == -1).sum())
    d["tutma_bar_top"] = int((c[m] - g[m]).sum())
    return d

def is_(args):
    sembol, tf, mods = args
    df = veri.yukle(sembol, tf); split = split_of(sembol, tf); b = b_index(df, split)
    out, err = [], []
    for mn in mods:
        try:
            m = mod_yukle(mn)
            s = m.sinyal(df.copy())
            assert len(s) == len(df) and (s.index == df.index).all()
            eq, r, y, g, c = motor.kos(df, s, m.META.get("giris_tipi", "kapanis"), gec(m.META, df), m.META.get("max_birim", motor.MAX_BIRIM))
            o = motor.ozet(df, eq, r, y)
            row = dict(kod=m.META["kod"], sembol=sembol, tf=tf, sinif=sinif_of(sembol), split=str(split.date()), bar=len(df),
                       max_birim=int(m.META.get("max_birim", motor.MAX_BIRIM)))
            is_m, oos_m, sark = donem_maskeleri(df, g, c, split)
            row["n_sarkan"] = int(sark.sum()); row["en_uzun_bar"] = int((c - g).max()) if len(r) else 0
            nI, nO, nF = donem_net(eq, b)
            for suf, mk, net in (("IS", is_m, nI), ("OOS", oos_m, nO), ("FULL", np.ones(len(r), bool), nF)):
                a = agreg(r, y, g, c, mk); a["net"] = float(net)
                for k, v in a.items(): row[f"{k}_{suf}"] = v
            row["reg_islem"] = o["islem"]; row["reg_net"] = o["net_getiri_%"]; row["reg_dd"] = o["max_dd_%"]
            row["reg_long"] = o["long"]; row["reg_short"] = o["short"]
            out.append(row)
        except Exception as e:
            err.append({"kod": mn, "sembol": sembol, "tf": tf, "hata": f"{type(e).__name__}: {e}"[:300]})
    return out, err

if __name__ == "__main__":
    mods = moduller()
    sem = veri.KRIPTO + veri.HISSE + veri.EMTIA
    isler = [(s, tf, mods) for s in sem for tf in veri.tfler(s)]
    rows, errs = [], []
    with Pool(4) as p:
        for i, (o, e) in enumerate(p.imap_unordered(is_, isler)):
            rows += o; errs += e
            print(i + 1, len(isler), flush=True)
    pd.DataFrame(rows).to_parquet(f"{OUT}/runA_raw.parquet")
    pd.DataFrame(errs).to_csv(f"{OUT}/runA_hata.csv", index=False)
    print("done", len(rows), len(errs))
