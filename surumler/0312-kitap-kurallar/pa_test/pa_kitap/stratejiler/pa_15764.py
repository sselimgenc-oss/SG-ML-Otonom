"""En Üst Düzey Forex Trading Sistemi - _92 Kazanma Oranı ile Yenilmez Strateji - Mostafa Afshari (132 sayfa) - @eseckal s.100 — 1 saatlik grafikte onemli destek/direnc; fiyat daha yuksek tepe / daha dusuk dip seviyesine ulasir ulasmaz gir, stop seviyeden 10-15 pip, hedef 1. veya 2. en yakin onemli S/R, odul/risk 2'den iyi olmali.
Fable ekleri: swing tanimi: 3 bar sol / 3 bar sag fraktal, sag taraf tamamlaninca onayli
10-15 pip stop: 1.0*ATR14 (seviyeden)
hedef S/R: giris yonundeki en yakin 1. veya 2. swing seviyesi, odul/risk >= 2 sarti
haber kosulu: uygulanmadi
zaman dilimi: kitap 1 saatlik; diger test dilimlerinde ayni kural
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
META = {'kod': 'PA_15764', 'kural_no': '15764', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'breakout'}
def _uzun(df):
    N = len(df); h = df.h.values; c = df.c.values; a = atr(df, 14).values
    sh, kh, sl, kl = _swings(df, 3)
    R = _al(h, _son(sh, kh, 1))
    sig = np.zeros(N, bool); hed = np.full(N, np.nan)
    for t in range(N):
        if not (c[t] < R[t]) or np.isnan(a[t]): continue
        lo = np.searchsorted(sh, t - 200, "left"); cand = h[sh[lo:kh[t]]]
        cand = np.sort(cand[cand > R[t]])[:2]
        for x in cand:
            if (x - R[t]) >= 2 * a[t]:
                hed[t] = x; sig[t] = True; break
    return dict(sig=sig, sev=R, stop=R - a, hed=hed)
def sinyal(df):
    s = bos_sinyal(df)
    return _yaz(s, _uzun(df), _uzun(_ayna(df)))
