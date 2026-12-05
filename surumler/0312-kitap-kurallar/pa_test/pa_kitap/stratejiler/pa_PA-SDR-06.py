"""katalog: Trend çizgisi ve kanal s.02a-K3 s.133–141,309–340,629–631; 05a-K9 s.3636–4072. — Yukselis: son 2 swing dipten trend cizgisi, karsi uctan paraleli kanal; cizgi testinde (|c-cizgi| <= 0.2 ATR) trend yonunde gir, stop cizginin 0.3 ATR otesi, hedef karsi kanal cizgisi (dusus icin ayna).
Fable ekleri: varyant: MI varyanti: cizgi testinde trend yonunde giris (DA kirilim+onay filtresi kodlanmadi)
swing tanimi: 5 bar sol / 5 bar sag fraktal, sag taraf tamamlaninca onayli
'karsi uctan paralel': iki swing arasindaki en uc noktadan gecen paralel
ilk test: onceki bar tolerans disinda (kenar tetikli)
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
META = {'kod': 'PA_PA-SDR-06', 'kural_no': 'PA-SDR-06', 'yon': 'both', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'pullback'}
def _uzun(df):
    N = len(df); h = df.h.values; c = df.c.values; t = np.arange(N); at = atr(df, 14).values
    sl, kl = _swings(df, 5)[2:]
    a1, b1, ya, yb = _cizgi(df, sl, kl, False)
    Y = _dogru(a1, b1, ya, yb, t); Y1 = _dogru(a1, b1, ya, yb, t - 1)
    c1 = np.r_[np.nan, c[:-1]]; at1 = np.r_[np.nan, at[:-1]]
    with np.errstate(invalid="ignore"):
        sig = (yb > ya) & (np.abs(c - Y) <= 0.2 * at) & (np.abs(c1 - Y1) > 0.2 * at1)
    stop = Y - 0.3 * at
    cik = np.zeros(N, bool)
    for tt in np.flatnonzero(sig):
        a_, b_ = a1[tt], b1[tt]; m = a_ + int(np.argmax(h[a_:b_ + 1])); sg = (yb[tt] - ya[tt]) / (b_ - a_)
        off = h[m] - (ya[tt] + sg * (m - a_))
        xs = np.arange(tt + 1, min(N, tt + 1001))
        hit = np.flatnonzero(h[xs] >= ya[tt] + sg * (xs - a_) + off)   # karsi kanal cizgisi (sinyalde dondurulmus)
        if len(hit): cik[xs[hit[0]]] = True
    return dict(sig=sig, stop=stop, cik=cik)
def sinyal(df):
    s = bos_sinyal(df)
    return _yaz(s, _uzun(df), _uzun(_ayna(df)))
