"""7 Kazandıran Strateji - Grace Cheng (209 sayfa) - @eseckal s.131 — Fiyatin trend cizgisinin otesinde kapanmasini bekle; fiyat kirilma seviyesini birkac pip astiginda piyasa/stop emriyle gir; hedef bir sonraki engel (trend cizgisi veya S/R).
Fable ekleri: swing tanimi: 5 bar sol / 5 bar sag fraktal, sag taraf tamamlaninca onayli
trend cizgisi: son iki onayli swingden gecen dogru; alcalan cizgi yukari kirilirsa long, yukselen cizgi asagi kirilirsa short
'birkac pip' tamponu: kirilim barinin ucundan 0.1*ATR14
emir omru: 3 bar
stop: 1.5*ATR14
hedef: bir sonraki swing S/R, yoksa 2R
ATR periyodu: ATR14 (Wilder)"""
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
META = {'kod': 'PA_5861', 'kural_no': '5861', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 3, 'stil': 'breakout'}
def _uzun(df):
    N = len(df); h = df.h.values; c = df.c.values; a = atr(df, 14).values; t = np.arange(N)
    sh, kh, sl, kl = _swings(df, 5)
    a1, b1, ya, yb = _cizgi(df, sh, kh, True)
    D = _dogru(a1, b1, ya, yb, t); D1 = _dogru(a1, b1, ya, yb, t - 1); c1 = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        sig = (yb < ya) & (c > D) & (c1 <= D1)
    sev = h + 0.1 * a; stop = sev - 1.5 * a; hed = sev + 2 * (sev - stop)
    for i in np.flatnonzero(sig):
        lo = np.searchsorted(sh, i - 200, "left"); v = h[sh[lo:kh[i]]]; v = v[v > sev[i]]
        if len(v): hed[i] = v.min()
    return dict(sig=sig, sev=sev, stop=stop, hed=hed)
def sinyal(df):
    s = bos_sinyal(df)
    return _yaz(s, _uzun(df), _uzun(_ayna(df)))
