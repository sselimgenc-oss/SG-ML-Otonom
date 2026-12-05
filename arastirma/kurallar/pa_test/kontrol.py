import sys, importlib, warnings, os
warnings.filterwarnings("ignore"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pa_kitap import veri, motor
def gec(meta, df):
    if meta.get("gecerlilik_dk"):
        dk = (df.index[1] - df.index[0]).total_seconds() / 60
        return max(1, int(-(-meta["gecerlilik_dk"] // dk)))
    return meta.get("gecerlilik", 1)
for k in sys.argv[1:]:
    for tf in ("4h", "15m"):
        try:
            m = importlib.import_module(f"pa_kitap.stratejiler.pa_{k}"); df = veri.yukle("BTCUSDT", tf)
            s = m.sinyal(df.copy()); assert len(s) == len(df)
            eq, r, y, g, c = motor.kos(df, s, m.META.get("giris_tipi", "kapanis"), gec(m.META, df), m.META.get("max_birim", motor.MAX_BIRIM))
            print(k, tf, "sinyalL", int(s.long.sum()), "sinyalS", int(s.short.sum()), "islem", len(r))
        except Exception as e:
            print(k, tf, "HATA", type(e).__name__, str(e)[:200])
