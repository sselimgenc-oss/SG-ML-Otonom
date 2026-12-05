"""Neredeyse Kurşun Geçirmez Kurulumlar - Kanıtlanmış 29 Hisse Senedi Piyasası Trading Yöntemi ve Stratejisi - Matt Giannino (124 sayfa) - @eseckal s.64 — Daha guvenli giris destekteki gercek ret (giris #2); stop destegin altina; en iyi kisa vadeli cikis ilk konsolidasyon bolgesi veya onceki hareketin %50 geri cekilmesi.
Fable ekleri: swing tanimi: 5 bar sol / 5 bar sag fraktal, sag taraf tamamlaninca onayli
destek: en son onayli swing dip
ret mumu: alt fitil >= 2 x govde ve destek ustunde kapanis
dokunma toleransi: 0.25*ATR14
hedef: onceki hareketin %50'si (ilk konsolidasyon bolgesi secenegi kodlanmadi)
yon: long (destekten ret)
tik: tik = sembolun Binance tickSize degeri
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
META = {'kod': 'PA_10328', 'kural_no': '10328', 'yon': 'long', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'ortalamaya_donus'}
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df); a = atr(df, 14); c = df.c; N = len(df)
    sh, kh, sl, kl = _swings(df, 5)
    if len(sh) == 0 or len(sl) == 0: return s
    iS = _son(sl, kl, 1); Sup = pd.Series(_al(df.l.values, iS), index=df.index)
    ret = (df.l <= Sup + 0.25 * a) & (c > Sup) & ((np.minimum(df.o, c) - df.l) >= 2 * (c - df.o).abs())
    pos = np.minimum(np.searchsorted(sh, iS, "left") - 1, kh - 1)
    SHp = pd.Series(np.where((iS >= 0) & (pos >= 0), df.h.values[sh[np.clip(pos, 0, None)]], np.nan), index=df.index)
    hf = Sup + 0.5 * (SHp - Sup)
    s["long"] = _b(ret & (hf > c))
    s["stop_long"] = np.minimum(df.l, Sup) - tik; s["hedef_long"] = hf
    return s
