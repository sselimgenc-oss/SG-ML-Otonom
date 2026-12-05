# ORNEK (test icin): kapanis 40 barin en yuksek kapanisi -> long; 1.5 ATR stop, 2R hedef
from ..ortak import *
META = {"kod": "PA_ORNEK", "yon": "long", "giris_tipi": "kapanis", "gecerlilik": 1}
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14)
    s["long"] = df.c >= hh(df.c, 40)
    s["stop_long"] = df.c - 1.5 * a; s["hedef_long"] = df.c + 2 * 1.5 * a
    return s
