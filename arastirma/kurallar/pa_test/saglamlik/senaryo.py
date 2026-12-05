"""Secili configlerin tum kombolarini senaryolarda kosar; islem + gunluk eq saklar (sec.0.7)."""
import sys, os
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from saglamlik.ortak import *

def yol(kind, sc, kod, sembol, tf):
    return f"{OUT}/{kind}/{sc}/{kod}__{sembol}__{tf}.parquet"

def mod_adi(kod): return "pa_" + kod[3:]

def _is(args):
    sembol, tf, kodlar, scens = args
    df = veri.yukle(sembol, tf); fon = fon_dizi(sembol, df) if "S2" in scens or "S2b" in scens else None
    err = []
    for kod in kodlar:
        try:
            m = mod_yukle(mod_adi(kod)); s = m.sinyal(df.copy())
            for sc in scens:
                eq, r, y, g, c = kos_sc(df, s, m.META, sc, fon)
                objs = [("islem", islem_df(df, r, y, g, c)), ("eq", gunluk_eq(df, eq).to_frame())]
                if sc == "S2": objs.append(("eqbar", pd.DataFrame({"eq": eq}, index=df.index)))
                for kind, obj in objs:
                    p = yol(kind, sc, kod, sembol, tf); os.makedirs(os.path.dirname(p), exist_ok=True); obj.to_parquet(p)
        except Exception as e:
            err.append((kod, sembol, tf, f"{type(e).__name__}: {e}"[:200]))
    return err

def kos(configs, scens):
    """configs: DataFrame(kod, tf, sinif)"""
    isler = {}
    for kod, tf, sinif in configs[["kod", "tf", "sinif"]].itertuples(index=False):
        for s in SEMBOLLER[sinif]: isler.setdefault((s, tf), []).append(kod)
    args = [(s, tf, k, scens) for (s, tf), k in isler.items()]
    errs = []
    with Pool(4) as p:
        for e in p.imap_unordered(_is, args): errs += e
    return errs

def yukle_config(sc, kod, tf, sinif):
    """Config icin birlesik islem tablosu (sembol sutunuyla)."""
    L = []
    for s in SEMBOLLER[sinif]:
        d = pd.read_parquet(yol("islem", sc, kod, s, tf)); d["sembol"] = s; L.append(d)
    return pd.concat(L, ignore_index=True)

if __name__ == "__main__":
    import sys
    # kullanim: senaryo.py <csv(kod,tf,sinif)> S0,S1,...
    c = pd.read_csv(sys.argv[1]); print(kos(c, sys.argv[2].split(",")))
