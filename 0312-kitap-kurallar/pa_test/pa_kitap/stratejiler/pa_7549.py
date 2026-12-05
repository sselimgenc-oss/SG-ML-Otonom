"""Trading Stratejileri - Andrew Elder (1034 sayfa) - @eseckal s.445 — Yerel zirvelerin kirilmasi: seviye uc kez test edilmisse yukselis genellikle ucuncu dokunustan sonra hizlanir.
Fable ekleri: swing tanimi: 5 bar sol / 5 bar sag fraktal, sag taraf tamamlaninca onayli
seviye ve uc dokunus: ardisik son uc swing tepe birbirine 0.5*ATR14 mesafede
giris: ucuncu dokunustan sonra seviye ustunde kapanis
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
META = {'kod': 'PA_7549', 'kural_no': '7549', 'yon': 'long', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'ortalamaya_donus'}
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c; N = len(df); t = np.arange(N)
    sh, kh, sl, kl = _swings(df, 5); h = df.h.values
    i1 = _son(sh, kh, 1); i2 = _son(sh, kh, 2); i3 = _son(sh, kh, 3)
    H = np.vstack([_al(h, i1), _al(h, i2), _al(h, i3)])
    with np.errstate(invalid="ignore"):
        ok = (i3 >= 0) & (i3 >= t - 100) & ((H.max(axis=0) - H.min(axis=0)) <= 0.5 * a.values)
    Lv = pd.Series(np.where(ok, H.max(axis=0), np.nan), index=df.index)
    s["long"] = _b((c > Lv) & (c.shift(1) <= Lv))
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    return s
