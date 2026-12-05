"""SIMPLE STRATEGY…………………………………………………………………………………………… s.43 — Golgeleri dahil tam bir mum 0.250 Fibonacci geri cekilme seviyesinin altinda kapanirsa short; EMA/SMA trendi ve RSI (50 alti yalniz satis) filtreleriyle.
Fable ekleri: swing tanimi: 5 bar sol / 5 bar sag fraktal, sag taraf tamamlaninca onayli
fib bacagi: son onayli swing tepe -> swing dip dusus bacagi; 0.25 seviyesi dipten yukari olculur
EMA/SMA periyotlari: EMA20 ve SMA50 (EMA altta = dusus trendi)
RSI: RSI14 < 50
zaman dilimi: kitap 3-4 saatlik; test dilimlerinde ayni kural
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
META = {'kod': 'PA_13657', 'kural_no': '13657', 'yon': 'short', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'pullback'}
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c; N = len(df)
    sh, kh, sl, kl = _swings(df, 5); h = df.h.values; t = np.arange(N)
    iL = _son(sl, kl, 1); Ls = _al(df.l.values, iL)
    if len(sh) == 0: return s
    p = np.searchsorted(sh, iL, "left") - 1
    Hs = np.where((iL >= 0) & (p >= 0), h[sh[np.clip(p, 0, None)]], np.nan)
    F = pd.Series(Ls + 0.25 * (Hs - Ls), index=df.index)
    filt = (ema(c, 20) < sma(c, 50)) & (rsi(c, 14) < 50)
    s["short"] = _b((df.h < F) & (df.h.shift(1) >= F) & (t > iL) & filt)
    s["stop_short"] = c + 1.5 * a; s["hedef_short"] = c - 3 * a
    return s
