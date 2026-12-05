"""Ortak yardimcilar: TEST_PROTOKOL.md sec.0"""
import importlib, pkgutil, os, sys, zlib, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
D1 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if D1 not in sys.path: sys.path.insert(0, D1)
from pa_kitap import veri, motor, stratejiler
from kos_hepsi import gec, moduller

SEED = 20261203
OUT = f"{D1}/sonuc/saglamlik"
VERI = veri.VERI
MAL = 0.0010
SPLIT_UZUN = pd.Timestamp("2024-01-01", tz="UTC")
SPLIT_KISA = pd.Timestamp("2025-07-01", tz="UTC")
SCEN = {"S0": dict(maliyet=0.0010, stop_kayma=0.0, fon=False),
        "S1": dict(maliyet=0.0020, stop_kayma=0.0, fon=False),
        "S2": dict(maliyet=0.0010, stop_kayma=0.0010, fon=True),
        "S2b": dict(maliyet=0.0010, stop_kayma=0.0, fon=True)}

def sinif_of(sembol):
    return "kripto" if sembol in veri.KRIPTO else ("hisse" if sembol in veri.HISSE else "emtia")
SEMBOLLER = {"kripto": veri.KRIPTO, "hisse": veri.HISSE, "emtia": veri.EMTIA}
TFLER = {"kripto": ["15m", "1h", "4h", "1d"], "hisse": ["1h", "4h", "1d"], "emtia": ["1h", "4h", "1d"]}
def split_of(sembol, tf):
    return SPLIT_KISA if (sinif_of(sembol) != "kripto" and tf in ("1h", "4h")) else SPLIT_UZUN
def kisa_mi(sembol, tf):
    return split_of(sembol, tf) == SPLIT_KISA

def rng_of(test_no, key):
    return np.random.default_rng([SEED, test_no, zlib.crc32(key.encode())])

def mod_yukle(mn, paket="pa_kitap.stratejiler"):
    return importlib.import_module(f"{paket}.{mn}")

def fon_dizi(sembol, df):
    """Sec.1 fonlama dizisi. Kripto disi: sifir. Kapsam < %95 -> hata."""
    if sembol not in veri.KRIPTO: return np.zeros(len(df))
    f = pd.read_parquet(f"{VERI}/{sembol}_fonlama.parquet")
    fon = np.zeros(len(df))
    idx = df.index.values
    tau = f.index
    j = np.searchsorted(idx, tau.values, side="right") - 1
    ok = j >= 0
    np.add.at(fon, j[ok], f["oran"].to_numpy(float)[ok])
    return fon

def fon_kapsam(sembol, df):
    f = pd.read_parquet(f"{VERI}/{sembol}_fonlama.parquet")
    a = df.index[0]; b = pd.Timestamp("2026-12-01", tz="UTC")
    slots = int(((b - a.floor("8h")) / pd.Timedelta("8h")))
    n = int(((f.index >= a.ceil("8h")) & (f.index <= b)).sum())
    return n, slots, n / max(slots, 1)

def kos_sc(df, s, meta, sc, fon=None, mal_override=None):
    p = SCEN[sc]
    return motor.kos(df, s, meta.get("giris_tipi", "kapanis"), gec(meta, df), meta.get("max_birim", motor.MAX_BIRIM),
                     maliyet=p["maliyet"], stop_kayma=p["stop_kayma"], fon=(fon if p["fon"] else None))

def b_index(df, split):
    return int(np.searchsorted(df.index.values, np.datetime64(split.tz_convert(None)), side="left")) - 1

def donem_maskeleri(df, g, c, split):
    tg = df.index[g]; tc = df.index[c]
    is_ = (tg < split) & (tc < split)
    oos = tg >= split
    sark = (tg < split) & (tc >= split)
    return is_, oos, sark

def donem_net(eq, b):
    if b < 0: return 0.0, eq[-1] - 1, eq[-1] - 1
    if eq[b] <= 0: return -1.0, -1.0, eq[-1] - 1
    return eq[b] - 1, eq[-1] / eq[b] - 1, eq[-1] - 1

def pf(r):
    if len(r) == 0: return 0.0
    pos = r[r > 0].sum(); neg = -r[r < 0].sum()
    if neg == 0: return 99.0 if pos > 0 else 0.0
    return float(pos / neg)

def gunluk_eq(df, eq):
    s = pd.Series(eq, index=df.index)
    s = s.groupby(s.index.floor("D")).last()
    s.index.name = "gun"; return s.rename("eq")

def islem_df(df, r, y, g, c):
    return pd.DataFrame({"ret": r.astype(np.float64), "yon": y.astype(np.int8), "gbar": g.astype(np.int64), "cbar": c.astype(np.int64),
                         "t_giris": df.index[g].tz_convert("UTC") if len(g) else pd.DatetimeIndex([], tz="UTC"),
                         "t_cikis": df.index[c].tz_convert("UTC") if len(g) else pd.DatetimeIndex([], tz="UTC")})
