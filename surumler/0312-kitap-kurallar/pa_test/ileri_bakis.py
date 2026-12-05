import sys, importlib, warnings, os, numpy as np, pandas as pd
from multiprocessing import Pool
warnings.filterwarnings("ignore"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pa_kitap import veri
from kos_hepsi import moduller
KOL = ["long", "short", "seviye_long", "seviye_short", "stop_long", "stop_short", "hedef_long", "hedef_short", "cik_long", "cik_short"]
def kontrol(mn, tf="4h"):
    m = importlib.import_module(f"pa_kitap.stratejiler.{mn}")
    df = veri.yukle("BTCUSDT", tf).iloc[:6000]
    tam = m.sinyal(df.copy())
    bad = []
    for k in range(300 if len(df) < 6000 else 1500, len(df), 97 if len(df) < 6000 else 113):
        kes = m.sinyal(df.iloc[:k].copy())
        a = tam.iloc[k - 1]; b = kes.iloc[-1]
        for c in KOL:
            yon = 'long' if c.endswith('long') else 'short'
            if c.split('_')[0] in ('seviye','stop','hedef') and not (bool(a[yon]) or bool(b[yon])): continue
            x, y = a[c], b[c]
            if (pd.isna(x) and pd.isna(y)): continue
            if isinstance(x, (bool, np.bool_)) or c in ("long","short","cik_long","cik_short"):
                if bool(x) != bool(y): bad.append(c)
            elif pd.isna(x) != pd.isna(y) or abs(float(x) - float(y)) > 1e-6 * max(1, abs(float(x))): bad.append(c)
    return mn, tf, sorted(set(bad))
def is_(a): 
    try: return kontrol(*a)
    except Exception as e: return a[0], a[1], ["HATA " + str(e)[:80]]
if __name__ == "__main__":
    isler = [(m, tf) for m in moduller() for tf in (sys.argv[1:] or ["4h", "1h"])]
    with Pool(4) as p: r = p.map(is_, isler)
    kotu = [x for x in r if x[2]]
    print(len(isler), "kontrol,", len(kotu), "sorunlu")
    for x in kotu: print(*x)
