"""Kanıtlanmış 17 Trading Stratejisi - Mario Singh (286 sayfa) - @eseckal s.270 — Londra saatiyle 08:15 M15 mumunun kapanisi 04:15 kapanisindan dusukse 08:30'da al, yuksekse sat (ters yon); stop 30 pip, hedefler 30/60/90 pip.
Fable ekleri: 30 pip stop: 3*ATR14 (15m)
uc hedef (1R,2R,3R): tek hedef 2R
mum etiketi: mumlar acilis saatiyle etiketlenir; 08:15 mumu 08:30'da kapanir ve giris o anda yapilir
saat dilimi: Europe/London (GMT/BST)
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
META = {'kod': 'PA_8566', 'kural_no': '8566', 'yon': 'both', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'breakout', 'tf': ['15m']}
def sinyal(df):
    s = bos_sinyal(df)
    if len(df) < 2 or (df.index[1] - df.index[0]) != pd.Timedelta("15min"): return s
    idx = df.index if df.index.tz is not None else df.index.tz_localize("UTC")
    loc = idx.tz_convert("Europe/London"); mod = loc.hour * 60 + loc.minute; gun = loc.normalize()
    mA = mod == 4 * 60 + 15; mB = mod == 8 * 60 + 15
    A = pd.Series(df.c.values[mA], index=gun[mA]); A = A[~A.index.duplicated()]
    Bc = pd.Series(df.c.values, index=df.index)
    Aref = pd.Series(A.reindex(gun).values, index=df.index)
    a = atr(df, 14); c = df.c
    mBs = pd.Series(mB, index=df.index)
    s["long"] = _b(mBs & (c < Aref)); s["short"] = _b(mBs & (c > Aref))
    s["stop_long"] = c - 3 * a; s["hedef_long"] = c + 6 * a
    s["stop_short"] = c + 3 * a; s["hedef_short"] = c - 6 * a
    return s
