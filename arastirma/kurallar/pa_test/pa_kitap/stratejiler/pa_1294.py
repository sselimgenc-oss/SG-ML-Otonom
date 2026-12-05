"""Borsada Rastgele Seyir - Başarılı Yatırımlar için Denenmiş Stratejiler - Burton G. Malkiel - 50. Yıl Dönümü Baskısı (400 sayfa) - @eseckal s.247 — Momentum, en son ay haric son on iki ayin getirisiyle olculur; en iyi performans gosterenlerde long, en kotulerde short.
Fable ekleri: kac varlik: 6 icinden en iyi 2 long, en kotu 2 short
yeniden dengeleme: her bar
cikis: siralamadan dusunce
motor gereksinimi: coklu sembol (kesitsel) veri"""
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
META = {'kod': 'PA_1294', 'kural_no': '1294', 'yon': 'both', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'momentum'}
from ..veri import yukle, SEMBOLLER
def sinyal(df):
    s = bos_sinyal(df)
    if len(df) < 2: return s
    dk = int(round((df.index[1] - df.index[0]).total_seconds() / 60))
    tf = {15: "15m", 60: "1h", 240: "4h", 1440: "1d"}.get(dk)
    if tf is None: return s
    cs = {sem: yukle(sem, tf).c.reindex(df.index) for sem in SEMBOLLER}
    me = None
    for sem in SEMBOLLER:
        d = yukle(sem, tf)
        if len(d) == len(df) and d.index[0] == df.index[0] and d.index[-1] == df.index[-1] and np.array_equal(d.c.values, df.c.values):
            me = sem; break
    if me is None: return s
    M = pd.DataFrame({k: v.shift(1) / v.shift(12) - 1 for k, v in cs.items()})
    ok = M.notna().all(axis=1)
    top = (M.rank(axis=1, ascending=False, method="first")[me] <= 2) & ok
    bot = (M.rank(axis=1, ascending=True, method="first")[me] <= 2) & ok
    s["long"] = _b(top & ~top.shift(1, fill_value=False)); s["short"] = _b(bot & ~bot.shift(1, fill_value=False))
    s["cik_long"] = _b(~top); s["cik_short"] = _b(~bot)
    return s
