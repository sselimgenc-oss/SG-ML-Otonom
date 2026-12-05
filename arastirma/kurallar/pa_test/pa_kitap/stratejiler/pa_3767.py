"""Karlı Kısa Vadeli Trading Stratejileri - Rakesh Bansal (193 sayfa) - @eseckal s.58 — Yukselis trend cizgisinin ilk kirilmasi silkeleme sayilir; birkac gun icinde cizgi ustunde tekrar kapanista al, stop cizgi altinda yapilan son dusuklerin alti, kirilma noktasindan %17-20 yukseliste kar al.
Fable ekleri: swing tanimi: 5 bar sol / 5 bar sag fraktal, sag taraf tamamlaninca onayli
trend cizgisi: son iki onayli swing dipten gecen yukselen dogru, kirilim aninda dondurulur
'birkac gun': en cok 3 bar
hedef: +%17 (kitabin %17-20 araliginin alt siniri, ilk ulasilan)
tik: tik = sembolun Binance tickSize degeri"""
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
META = {'kod': 'PA_3767', 'kural_no': '3767', 'yon': 'long', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'trend_takip'}
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df); N = len(df); c = df.c.values; l = df.l.values; t = np.arange(N)
    sl, kl = _swings(df, 5)[2:]
    a1, b1, ya, yb = _cizgi(df, sl, kl, False)
    Y = _dogru(a1, b1, ya, yb, t); Y1 = _dogru(a1, b1, ya, yb, t - 1); c1 = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        brk = (yb > ya) & (c < Y) & (c1 >= Y1)
    sig = np.zeros(N, bool); stop = np.full(N, np.nan); hed = np.full(N, np.nan); seen = set()
    for b in np.flatnonzero(brk):
        key = (a1[b], b1[b])
        if key in seen: continue
        seen.add(key)
        sg = (yb[b] - ya[b]) / (b1[b] - a1[b])
        for tt in range(b + 1, min(b + 3, N - 1) + 1):
            if c[tt] > ya[b] + sg * (tt - a1[b]):
                sig[tt] = True; stop[tt] = l[b:tt + 1].min() - tik; hed[tt] = Y[b] * 1.17; break
    s["long"] = sig; s["stop_long"] = stop; s["hedef_long"] = hed
    return s
