"""Yeni Emtia Trading Rehberi - Piyasa Karlarını Yakalamak İçin Yenilikçi Stratejiler - George Kleinman (170 sayfa) - @eseckal s.117 — Bir sonraki daha yuksek dogal sayida (690) buy-stop ile long; piyasa her yeni daha yuksek dogal sayiya ulastiginda stop 10 sent yukseltilir, 10 sentlik geri cekilme pozisyondan cikarir.
Fable ekleri: dogal sayi adimi: fiyatin basamak degerinin onda biri: 10^(floor(log10(fiyat))-1)
10 sentlik stop/iz: 1 adim
yon: yalniz long"""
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
META = {'kod': 'PA_6981', 'kural_no': '6981', 'yon': 'long', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'breakout', 'max_birim': 1}
def sinyal(df):
    s = bos_sinyal(df); N = len(df)
    o = df.o.values; h = df.h.values; l = df.l.values; c = df.c.values
    adim = 10.0 ** (np.floor(np.log10(c)) - 1)
    NN = (np.floor(c / adim) + 1) * adim
    s["long"] = np.isfinite(NN)
    s["seviye_long"] = NN; s["stop_long"] = NN - adim
    # iz suren stop: motor yalniz sabit baslangic stopunu bilir; ilerleyen stop burada simule edilir,
    # bar ici temas olan barin kapanisinda cik_long verilir.
    cik = np.zeros(N, bool); pos = False
    for t in range(1, N):
        if not pos:
            lv = NN[t - 1]
            if h[t] >= lv:
                ad = adim[t - 1]; stp = lv - ad; hm = h[t]
                if l[t] <= stp: continue
                pos = True
        else:
            stp = max(stp, np.floor(hm / ad) * ad - ad)
            if l[t] <= stp:
                cik[t] = True; pos = False; continue
            hm = max(hm, h[t])
    s["cik_long"] = cik
    return s
