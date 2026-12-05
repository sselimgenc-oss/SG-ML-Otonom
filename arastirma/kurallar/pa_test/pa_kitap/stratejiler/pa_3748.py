"""Karlı Kısa Vadeli Trading Stratejileri - Rakesh Bansal (193 sayfa) - @eseckal s.25 — Ilk daha yuksek tepe - daha yuksek dip formasyonunda, duzeltmeden sonraki yukseliste ilk yuksek tepe seviyesi gecildiginde al; stop ilk yuksek dibin altinda, ardisik yuksek diplere tasinir.
Fable ekleri: swing tanimi: 3 bar sol / 3 bar sag fraktal, sag taraf tamamlaninca onayli
'ilk' daha yuksek tepe: onceki tepe dusen tepe olmali (high[H0] < high[Hm1])
giris emri: ilk yuksek tepenin 1 tik ustunde buy-stop
tik: tik = sembolun Binance tickSize degeri"""
from ..ortak import *
import numpy as np, pandas as pd

def _b(x):
    return pd.Series(x).fillna(False).astype(bool).values
def _tik(df):
    m = float(df.c.iloc[:100].abs().median())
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
META = {'kod': 'PA_3748', 'kural_no': '3748', 'yon': 'long', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'pullback', 'max_birim': 1}
def _zigzag(df, n):
    """Zigzag: onayli SH/SL sirasi; ardisik ayni tur swingden daha uc olan tutulur. Z[t, -6:] = t anindaki son 6 donus indeksi (eskiden yeniye)."""
    N = len(df); sh, kh, sl, kl = _swings(df, n)
    ev = sorted([(i + n, i, 1) for i in sh] + [(i + n, i, -1) for i in sl])
    if not ev: return np.full((N, 6), -1), np.zeros(N, int)
    h = df.h.values; l = df.l.values; pts = []
    snaps = np.full((len(ev), 6), -1); typ = np.zeros(len(ev), int); conf = np.array([e[0] for e in ev])
    for j, (cf, i, ty) in enumerate(ev):
        if pts and pts[-1][1] == ty:
            if (ty == 1 and h[i] > h[pts[-1][0]]) or (ty == -1 and l[i] < l[pts[-1][0]]): pts[-1] = (i, ty)
        else: pts.append((i, ty))
        for q, (ii, _) in enumerate(reversed(pts[-6:])): snaps[j, 5 - q] = ii
        typ[j] = pts[-1][1]
    jj = np.searchsorted(conf, np.arange(N), "right") - 1; jc = np.clip(jj, 0, None)
    return np.where(jj[:, None] >= 0, snaps[jc], -1), np.where(jj >= 0, typ[jc], 0)

def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df); N = len(df)
    h = df.h.values; l = df.l.values; c = df.c.values
    Z, tp = _zigzag(df, 3)
    Hm1, H0, L0, H1, L1 = Z[:, 0], Z[:, 2], Z[:, 3], Z[:, 4], Z[:, 5]
    with np.errstate(invalid="ignore"):
        c0 = (tp == -1) & (Z.min(axis=1) >= 0) & (_al(h, H0) < _al(h, Hm1)) & (_al(h, H1) > _al(h, H0)) & (_al(l, L1) > _al(l, L0))
    rm = np.full(N, np.nan); prev = -2; cur = np.nan
    for t in range(N):
        L = L1[t]
        if L < 0: continue
        if L != prev: cur = l[L:t + 1].min(); prev = L
        else: cur = min(cur, l[t])
        rm[t] = cur
    with np.errstate(invalid="ignore"):
        sig = c0 & (c <= _al(h, H1)) & (rm >= _al(l, L1))
    sev = _al(h, H1) + tik; stop0 = _al(l, L1) - tik
    s["long"] = sig; s["seviye_long"] = sev; s["stop_long"] = stop0
    # iz suren stop simulasyonu: giristen sonra onaylanan her yeni SL(3) daha yuksekse stop = dip - 1 tik;
    # stop temasi olan barin kapanisinda cik_long
    sl, kl = _swings(df, 3)[2:]
    cik = np.zeros(N, bool); pos = False
    for t in range(1, N):
        if not pos:
            if sig[t - 1] and h[t] >= sev[t - 1]:
                stp = stop0[t - 1]
                if l[t] <= stp: continue
                pos = True
        else:
            if l[t] <= stp: cik[t] = True; pos = False; continue
            if kl[t] > kl[t - 1]:
                nv = l[sl[kl[t] - 1]] - tik
                if nv > stp: stp = nv
    s["cik_long"] = cik
    return s
