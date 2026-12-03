"""Nicel Trading Stratejileri - Lars Kestner (334 sayfa) - @eseckal s.197 — Ikinci Dereceden Breakout istatistigi hem son 40 gunun en yuksek degeri hem 20'nin ustundeyse long; hem son 40 gunun en dusugu hem -20'nin altindaysa short.
Fable ekleri: Ikinci Dereceden Breakout istatistigi formulu: bugunku kapanis kac gunun en yuksek kapanisiysa +o sayi, kac gunun en dusuk kapanisiysa -o sayi
geri sayim ust siniri: 250 bar
cikis: ters sinyal"""
from ..ortak import *
import numpy as np, pandas as pd

def _b(x):
    return pd.Series(x).fillna(False).astype(bool).values
def _tik(df):
    m = float(df.c.abs().median())
    return 0.1 if m > 10000 else 0.01 if m > 1 else 0.0001 if m > 0.1 else 0.00001
def _ayna(df):
    return pd.DataFrame({"o": -df.o, "h": -df.l, "l": -df.h, "c": -df.c, "v": df.v}, index=df.index)
def _swings(df, n):
    """Onayli swing tepe/dip (kati fraktal). (sh, kh, sl, kl): swing indeksleri ve her t icin t'de onayli sayi."""
    h, l = df.h, df.l
    ph = h.shift(1).rolling(n).max(); nh = h.rolling(n).max().shift(-n)
    pl = l.shift(1).rolling(n).min(); nl = l.rolling(n).min().shift(-n)
    sh = np.flatnonzero(((h > ph) & (h > nh)).values); sl = np.flatnonzero(((l < pl) & (l < nl)).values)
    t = np.arange(len(df))
    return sh, np.searchsorted(sh + n, t, "right"), sl, np.searchsorted(sl + n, t, "right")
def _son(sw, k, j):
    i = k - j
    if len(sw) == 0: return np.full(len(k), -1)
    return np.where(i >= 0, sw[np.clip(i, 0, len(sw) - 1)], -1)
def _al(x, idx):
    x = np.asarray(x, float); return np.where(idx >= 0, x[np.clip(idx, 0, None)], np.nan)
def _dogru(xa, xb, ya, yb, xq):
    with np.errstate(all="ignore"):
        return np.where((xa >= 0) & (xb > xa), ya + (yb - ya) / (xb - xa) * (xq - xa), np.nan)
def _cizgi(df, sw, k, hi):
    """Son iki onayli swingten gecen dogru. Dondurur (a, b, ya, yb)."""
    v = df.h.values if hi else df.l.values
    a = _son(sw, k, 2); b = _son(sw, k, 1)
    return a, b, _al(v, a), _al(v, b)
def _yaz(s, a, b):
    """a: long sozlugu, b: short sozlugu (short, ayna uzerinden hesaplandiysa fiyatlar negatiflenir)."""
    if a is not None:
        s["long"] = _b(a["sig"])
        for k_s, k_a in (("seviye_long", "sev"), ("stop_long", "stop"), ("hedef_long", "hed")):
            if a.get(k_a) is not None: s[k_s] = a[k_a]
        if a.get("cik") is not None: s["cik_long"] = _b(a["cik"])
    if b is not None:
        s["short"] = _b(b["sig"])
        for k_s, k_a in (("seviye_short", "sev"), ("stop_short", "stop"), ("hedef_short", "hed")):
            if b.get(k_a) is not None: s[k_s] = -np.asarray(b[k_a], float)
        if b.get("cik") is not None: s["cik_short"] = _b(b["cik"])
    return s
META = {'kod': 'PA_3115', 'kural_no': '3115', 'yon': 'both', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'breakout'}
from numba import njit
@njit(cache=False)
def _bs(c, cap):
    n = len(c); out = np.zeros(n)
    for t in range(n):
        ku = 0; j = t - 1
        while j >= 0 and ku < cap and c[j] < c[t]:
            ku += 1; j -= 1
        kd = 0; j = t - 1
        while j >= 0 and kd < cap and c[j] > c[t]:
            kd += 1; j -= 1
        if ku > 0: out[t] = ku
        elif kd > 0: out[t] = -kd
    return out
def sinyal(df):
    s = bos_sinyal(df)
    bs = pd.Series(_bs(df.c.values.astype(np.float64), 250), index=df.index)
    s["long"] = _b((bs > 20) & (bs > bs.shift(1).rolling(40, min_periods=40).max()))
    s["short"] = _b((bs < -20) & (bs < bs.shift(1).rolling(40, min_periods=40).min()))
    s["cik_long"] = s["short"]; s["cik_short"] = s["long"]
    return s
