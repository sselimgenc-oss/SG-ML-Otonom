"""Price Action Scalping Stratejisi - Christopher (121 sayfa) - @eseckal s.63 — Proksimal cizginin biraz ustunden giris, stop distal cizginin biraz altinda (talep bolgesine donus).
Fable ekleri: talep bolgesi tanimi: 1-3 kucuk govdeli taban mumu + genis govdeli yukari cikis mumu
proksimal/distal: taban govdelerinin ustu / taban fitillerinin dibi
'biraz ustu/alti' tamponu: 0.1*ATR14
bolge omru: 50 bar, tek kullanim
hedef: 2R
zaman dilimi: kitap 5 dakikalik; test dilimlerinde ayni kural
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
META = {'kod': 'PA_14768', 'kural_no': '14768', 'yon': 'long', 'giris_tipi': 'limit', 'gecerlilik': 50, 'stil': 'pullback'}
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); N = len(df)
    o = df.o; c = df.c; h = df.h; l = df.l
    base = ((c - o).abs() <= 0.5 * (h - l))
    run = base.groupby((~base).cumsum()).cumsum(); k = np.minimum(run.shift(1), 3)
    exitc = (c > o) & ((h - l) >= 1.5 * a.shift(1)) & ((c - o) >= 0.6 * (h - l))
    prox = np.full(N, np.nan); dist = np.full(N, np.nan)
    mx = pd.concat([o, c], axis=1).max(axis=1)
    for kk in (1, 2, 3):
        ok = (k == kk) & exitc & (c > h.shift(1).rolling(kk).max())
        prox = np.where(ok, mx.shift(1).rolling(kk).max(), prox); dist = np.where(ok, l.shift(1).rolling(kk).min(), dist)
    sev = prox + 0.1 * a.values; stop = dist - 0.1 * a.values
    s["long"] = _b(np.isfinite(sev) & np.isfinite(stop))
    s["seviye_long"] = sev; s["stop_long"] = stop; s["hedef_long"] = sev + 2 * (sev - stop)
    return s
