"""ETF Stratejileri ve Taktikleri - Değişen Piyasalarda Portföyünüzü Koruyun - Laurence M. Rosenberg, Neal Weintraub ve Andrew S. Hyman (356 sayfa) - @eseckal s.206 — Yeni yuksekten hemen almak yerine fiyatin yaklasik %38 veya %50 geri cekilmesini bekle, ardindan tersine donuste al.
Fable ekleri: bacak olcumu: son 20 barin zirvesi B ve ondan onceki 20 barin dibi A
geri cekilme bandi: %38.2 - %50
'tersine donus' tetikleyicisi: onceki barin high'i ustunde kapanis
stop ve hedef: stop 1.5*ATR14, hedef 2R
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
META = {'kod': 'PA_12957', 'kural_no': '12957', 'yon': 'long', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'pullback'}
from numpy.lib.stride_tricks import sliding_window_view
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); N = len(df); c = df.c
    hv = df.h.values; lv = df.l.values; t = np.arange(N)
    if N < 25: return s
    w = sliding_window_view(hv, 20)               # w[i] = h[i..i+19]
    am = 19 - np.argmax(w[:, ::-1], axis=1)       # penceredeki en son maksimumun yeri
    iB = np.full(N, -1); iB[20:] = np.arange(N - 20) + am[:N - 20]   # t icin pencere t-20..t-1
    B_ = _al(hv, iB); A_ = _al(df.l.rolling(21).min().values, iB)
    P = np.full(N, np.inf)
    for d in range(0, 21):
        ld = np.r_[np.full(d, np.inf), lv[:N - d]]
        P = np.where((iB >= 0) & (t - d > iB), np.minimum(P, ld), P)
    with np.errstate(all="ignore"):
        r = (B_ - P) / (B_ - A_)
        sig = (iB >= 0) & (iB <= t - 2) & (r >= 0.382) & (r <= 0.5) & (c.values > df.h.shift(1).values)
    s["long"] = _b(sig)
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    return s
