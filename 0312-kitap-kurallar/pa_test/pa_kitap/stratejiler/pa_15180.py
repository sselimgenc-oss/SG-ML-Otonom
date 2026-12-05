"""Kazançlı Trading - Forex, Hisse Senetleri ve Operasyonel Stratejiler - Giacomo Probo (310 sayfa) - @eseckal s.188 — 1-2-3 tepe sonrasinda nokta 2'nin altinda olusan goreli minimum (Ross Kancasi) seviyesinden teknik toparlanma, trend takip mantigiyla yeni short firsati yaratir.
Fable ekleri: swing tanimi: 3 bar sol / 3 bar sag fraktal, sag taraf tamamlaninca onayli
1-2-3 tepe ve Ross Kancasi: P3 < P1 (dusen tepe), kanca dibi P2'nin altinda
giris tetikleyicisi: toparlanma sonrasi kanca dibinin 1 tik alti sell-stop
gecersizlik: toparlanma nokta 3'u asarsa
tik: tik = sembolun Binance tickSize degeri
stop ve hedef: stop 1.5*ATR14, hedef 2R
ATR periyodu: ATR14 (Wilder)"""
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
META = {'kod': 'PA_15180', 'kural_no': '15180', 'yon': 'short', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'trend_takip'}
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
    s = bos_sinyal(df); tik = _tik(df); a = atr(df, 14); N = len(df)
    h = df.h.values; l = df.l.values; c = df.c.values
    Z, tp = _zigzag(df, 3)
    P1, P2, P3, RH = Z[:, 2], Z[:, 3], Z[:, 4], Z[:, 5]
    rm = np.full(N, np.nan); prev = -2; cur = np.nan
    for t in range(N):
        L = RH[t]
        if L < 0: continue
        if L != prev: cur = h[L:t + 1].max(); prev = L
        else: cur = max(cur, h[t])
        rm[t] = cur
    with np.errstate(invalid="ignore"):
        sig = (tp == -1) & (Z[:, 2:].min(axis=1) >= 0) & (_al(h, P3) < _al(h, P1)) & (_al(l, RH) < _al(l, P2)) & (c > _al(l, RH)) & (rm < _al(h, P3))
    sev = _al(l, RH) - tik
    s["short"] = sig; s["seviye_short"] = sev; s["stop_short"] = sev + 1.5 * a; s["hedef_short"] = sev - 3 * a
    return s
