"""katalog: Basınç bölgesi ve kurulumu (Woods) s.31a-K17–K20 s.3654–3854. — Uc ardisik barin alt (ust) golgeleri en az T kadar kesisiyorsa basinc bolgesi olusur; bolgeyi kesip zh ustunde kapanan boga bari sonrasi high+tik buy-stop, stop low-tik, hedef 2R (ust golge icin ayna).
Fable ekleri: ATR periyodu: ATR14 (Wilder)
tik: tik = sembolun Binance tickSize degeri
tikaniklik tanimi: son 10 barin toplam araligi <= 3*ATR14
bolge omru: 20 bar, ilk kurulumda tuketilir
'bolgeyi kesen bar': low[j] <= zh ve high[j] >= zl, j bolge barlarindan sonra"""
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
META = {'kod': 'PA_PA-SDR-08', 'kural_no': 'PA-SDR-08', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'ortalamaya_donus'}
def _uzun(df, tik, Tk):
    o = df.o.values; h = df.h.values; l = df.l.values; c = df.c.values; N = len(df)
    a = atr(df, 14).values
    mn3 = pd.Series(np.minimum(o, c)).rolling(3).min().values
    lmax3 = df.l.rolling(3).max().values; lmin3 = df.l.rolling(3).min().values
    rng = (df.h.rolling(10).max() - df.l.rolling(10).min()).values
    with np.errstate(invalid="ignore"):
        ok = ((mn3 - lmax3) >= Tk * a) & (rng > 3 * a)
    zones = []; sig = np.zeros(N, bool)
    for t in range(N):
        if zones:
            keep = []
            for (k, zl, zh) in zones:
                if c[t] < zl: continue
                if c[t] > o[t] and l[t] <= zh and h[t] >= zl and c[t] > zh:
                    sig[t] = True; continue
                if t - k >= 20: continue
                keep.append((k, zl, zh))
            zones = keep
        if ok[t]: zones.append((t, lmin3[t], mn3[t]))
    sev = h + tik; stop = l - tik
    return dict(sig=sig, sev=sev, stop=stop, hed=sev + 2 * (sev - stop))
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df)
    Tk = 0.10 if (df.index[1] - df.index[0]) <= pd.Timedelta("15min") else 0.20
    return _yaz(s, _uzun(df, tik, Tk), _uzun(_ayna(df), tik, Tk))
