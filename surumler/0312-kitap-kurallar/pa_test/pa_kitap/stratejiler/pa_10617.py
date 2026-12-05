"""Breakout Trading Stratejisi - Mark K. White (32 sayfa) - @eseckal s.16 — Seviyeden yeni cikan mumun ustune veya altina giris emri koy (ornek: short islem icin boga kirilma mumunun altina sell-stop).
Fable ekleri: swing tanimi: 5 bar sol / 5 bar sag fraktal, sag taraf tamamlaninca onayli
seviye: en son onayli swing tepe/dip
'seviyeden cikan mum': seviye disinda kapanan ilk mum
yon yorumu: kitabin ornegi aynen: short icin BOGA kirilim mumunun ALTINA sell-stop; long icin aynasi (ayi mumunun ustune buy-stop)
emir omru: 3 bar
tik: tik = sembolun Binance tickSize degeri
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
META = {'kod': 'PA_10617', 'kural_no': '10617', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 3, 'stil': 'sahte_kirilim'}
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df); a = atr(df, 14); c = df.c; o = df.o
    sh, kh, sl, kl = _swings(df, 5)
    R = pd.Series(_al(df.h.values, _son(sh, kh, 1)), index=df.index); Sup = pd.Series(_al(df.l.values, _son(sl, kl, 1)), index=df.index)
    s["long"] = _b((c < Sup) & (c.shift(1) >= Sup) & (c < o))
    s["short"] = _b((c > R) & (c.shift(1) <= R) & (c > o))
    sl_ = df.h + tik; ss_ = df.l - tik
    s["seviye_long"] = sl_; s["stop_long"] = sl_ - 1.5 * a; s["hedef_long"] = sl_ + 3 * a
    s["seviye_short"] = ss_; s["stop_short"] = ss_ + 1.5 * a; s["hedef_short"] = ss_ - 3 * a
    return s
