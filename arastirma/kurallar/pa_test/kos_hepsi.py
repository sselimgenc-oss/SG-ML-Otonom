"""Tum stratejileri 6 sembol x 4 TF uzerinde kosar -> sonuc/detay.csv, sonuc/hata.csv"""
import importlib, pkgutil, sys, traceback, csv, os, warnings
from multiprocessing import Pool
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pa_kitap import veri, motor, stratejiler
def gec(meta, df):
    if meta.get("gecerlilik_dk"):
        dk = (df.index[1] - df.index[0]).total_seconds() / 60
        return max(1, int(-(-meta["gecerlilik_dk"] // dk)))
    return meta.get("gecerlilik", 1)

def moduller():
    return sorted(m.name for m in pkgutil.iter_modules(stratejiler.__path__) if m.name.startswith("pa_") and m.name != "pa_ornek")

def is_(args):
    sembol, tf, mods = args
    df = veri.yukle(sembol, tf); out = []; err = []
    for mn in mods:
        try:
            m = importlib.import_module(f"pa_kitap.stratejiler.{mn}")
            s = m.sinyal(df.copy())
            assert len(s) == len(df) and (s.index == df.index).all(), "indeks uyusmuyor"
            eq, r, y, g, c = motor.kos(df, s, m.META.get("giris_tipi", "kapanis"), gec(m.META, df), m.META.get("max_birim", motor.MAX_BIRIM))
            o = motor.ozet(df, eq, r, y); o["en_uzun_islem_bar"] = int((c - g).max()) if len(r) else 0; o["bar"] = len(df)
            out.append({"kod": m.META["kod"], "sembol": sembol, "tf": tf, "baslangic": str(df.index[0].date()), "bitis": str(df.index[-1].date()), **{k: float(v) if hasattr(v, "item") else v for k, v in o.items()}})
        except Exception as e:
            err.append({"modul": mn, "sembol": sembol, "tf": tf, "hata": f"{type(e).__name__}: {e}"[:300]})
    return out, err

if __name__ == "__main__":
    mods = sys.argv[1:] or moduller()
    evren = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ('kripto','hisse','emtia','hepsi') else 'hepsi'
    if len(sys.argv) > 1 and sys.argv[1] == evren: mods = moduller()
    sem = {'kripto': veri.KRIPTO, 'hisse': veri.HISSE, 'emtia': veri.EMTIA, 'hepsi': veri.KRIPTO + veri.HISSE + veri.EMTIA}[evren]
    isler = [(s, tf, mods) for s in sem for tf in veri.tfler(s)]
    os.makedirs("sonuc", exist_ok=True)
    rows, errs = [], []
    with Pool(4) as p:
        for o, e in p.imap_unordered(is_, isler):
            rows += o; errs += e
    for fn, data in ((f"sonuc/detay_{evren}.csv", rows), (f"sonuc/hata_{evren}.csv", errs)):
        if data:
            with open(fn, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
    print(len(mods), "strateji", len(rows), "kosu", len(errs), "hata")
