"""katalog: Bayrak / üçgen / flama / kama (devam formasyonları) s.02a-K14,K15 s.1125–1284. — Guclu trend bacagindan sonra her birine en az 2 dokunuslu iki cizgi arasinda konsolidasyon; trend yonunde kapanisla kirilim, kirilan cizginin retesti ve tutunma sonrasi stop emriyle giris; stop konsolidasyonun karsi ucu - 0.2 ATR, hedef cizgiler arasi mesafe.
Fable ekleri: ATR periyodu: ATR14 (Wilder)
swing tanimi: 3 bar sol / 3 bar sag fraktal, sag taraf tamamlaninca onayli
'guclu trend bacagi': 20 bar icinde >= 3*ATR14 hareket
konsolidasyon siniri: direk geri alimi < %50, uzunluk <= 40 bar
retest tanimi: 10 bar icinde cizgiye 0.2*ATR yaklasip disinda kapanis
emir omru: 3 bar
hedef secimi: konsolidasyon yuksekligi (cizgiler arasi mesafe)
varyant: yalniz ana varyant (retest girisi); dar kama/NR ve erken giris kodlanmadi"""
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
META = {'kod': 'PA_PA-KIR-07', 'kural_no': 'PA-KIR-07', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 3, 'stil': 'pullback'}
def _uzun(df, tik):
    N = len(df); h = df.h.values; l = df.l.values; c = df.c.values; a = atr(df, 14).values
    sh, kh, sl, kl = _swings(df, 3)
    pole = h - df.l.rolling(21).min().values
    sig = np.zeros(N, bool); sev = np.full(N, np.nan); stp = sev.copy(); hed = sev.copy()
    def dg(P, x): return P[2] + (P[3] - P[2]) / (P[1] - P[0]) * (x - P[0])
    pats = []
    for t in range(N):
        yeni = []
        for p in pats:
            A = p["A"]
            if p["st"] == 0:
                if t - A > 40 or l[A:t + 1].min() <= h[A] - 0.5 * p["pole"]: continue
                i0 = np.searchsorted(sh, A); j0 = np.searchsorted(sl, A, "right")
                if kh[t] - i0 >= 2 and kl[t] - j0 >= 2:
                    a1, b1 = sh[kh[t] - 2], sh[kh[t] - 1]; a2, b2 = sl[kl[t] - 2], sl[kl[t] - 1]
                    U = (a1, b1, h[a1], h[b1]); Lw = (a2, b2, l[a2], l[b2])
                    if c[t] > dg(U, t) and c[t - 1] <= dg(U, t - 1):
                        p["st"] = 1; p["b"] = t; p["U"] = U; p["L"] = Lw
                        p["rng"] = h[A:t + 1].max() - l[A:t + 1].min()
                yeni.append(p)
            else:
                if t - p["b"] > 10: continue
                Ut = dg(p["U"], t); Lt = dg(p["L"], t)
                if c[t] < Lt: continue
                if l[t] <= Ut + 0.2 * a[t] and c[t] > Ut:
                    sig[t] = True; sev[t] = h[t] + 0.1 * a[t]; stp[t] = l[A:t + 1].min() - 0.2 * a[t]
                    hed[t] = sev[t] + p["rng"]; continue
                yeni.append(p)
        pats = yeni
        if t > 0 and kh[t] > kh[t - 1]:
            A = sh[kh[t] - 1]
            if A >= 20 and pole[A] >= 3 * a[A]: pats.append({"A": A, "st": 0, "pole": pole[A]})
    return dict(sig=sig, sev=sev, stop=stp, hed=hed)
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df)
    return _yaz(s, _uzun(df, tik), _uzun(_ayna(df), tik))
