"""Trend Çizgileri Trade Stratejisi (114 sayfa) - @eseckal s.46 — Agresif giris: trend cizgisine dokunuldugunda veya neredeyse dokunuldugunda hemen gir; stop giristen 10-30 pip uzakta.
Fable ekleri: swing tanimi: 5 bar sol / 5 bar sag fraktal, sag taraf tamamlaninca onayli
trend cizgisi: son iki onayli swingden gecen dogru (yukselen cizgide long, alcalan cizgide short)
'neredeyse dokunma': cizgiye 0.1*ATR14 kala limit emir
10-30 pip stop: 1.0*ATR14 (girişten)
hedef: 2R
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
META = {'kod': 'PA_14580', 'kural_no': '14580', 'yon': 'both', 'giris_tipi': 'limit', 'gecerlilik': 1, 'stil': 'trend_takip'}
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14).values; N = len(df); t = np.arange(N); c = df.c.values
    sh, kh, sl, kl = _swings(df, 5)
    a1, b1, ya, yb = _cizgi(df, sl, kl, False); lvL = _dogru(a1, b1, ya, yb, t + 1) + 0.1 * a
    a2, b2, ha, hb = _cizgi(df, sh, kh, True); lvS = _dogru(a2, b2, ha, hb, t + 1) - 0.1 * a
    with np.errstate(invalid="ignore"):
        s["long"] = _b((yb > ya) & (c > lvL)); s["short"] = _b((hb < ha) & (c < lvS))
    s["seviye_long"] = lvL; s["stop_long"] = lvL - a; s["hedef_long"] = lvL + 2 * a
    s["seviye_short"] = lvS; s["stop_short"] = lvS + a; s["hedef_short"] = lvS - 2 * a
    return s
