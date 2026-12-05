"""Ortak gostergeler. Hepsi yalniz gecmis/simdiki bari kullanir (ileriye bakma yok).
df: index UTC zaman, kolonlar o h l c v."""
import numpy as np, pandas as pd

def sma(s, n): return s.rolling(n, min_periods=n).mean()
def ema(s, n): return s.ewm(span=n, adjust=False, min_periods=n).mean()
def wma(s, n):
    w = np.arange(1, n + 1); return s.rolling(n, min_periods=n).apply(lambda x: np.dot(x, w) / w.sum(), raw=True)
def tr(df):
    pc = df.c.shift(1)
    return pd.concat([df.h - df.l, (df.h - pc).abs(), (df.l - pc).abs()], axis=1).max(axis=1)
def atr(df, n=14):  # Wilder
    return tr(df).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
def rsi(s, n=14):
    d = s.diff(); up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    return 100 - 100 / (1 + up / dn)
def stoch(df, k=14, d=3, smooth=3):
    ll = df.l.rolling(k).min(); hh = df.h.rolling(k).max()
    kf = 100 * (df.c - ll) / (hh - ll); ks = kf.rolling(smooth).mean(); return ks, ks.rolling(d).mean()
def macd(s, f=12, sl=26, sig=9):
    m = ema(s, f) - ema(s, sl); sg = ema(m, sig); return m, sg, m - sg
def bollinger(s, n=20, k=2.0):
    m = sma(s, n); sd = s.rolling(n, min_periods=n).std(ddof=0); return m, m + k * sd, m - k * sd
def adx(df, n=14):
    up = df.h.diff(); dn = -df.l.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0); mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    a = atr(df, n)
    pdi = 100 * pd.Series(pdm, df.index).ewm(alpha=1 / n, adjust=False, min_periods=n).mean() / a
    mdi = 100 * pd.Series(mdm, df.index).ewm(alpha=1 / n, adjust=False, min_periods=n).mean() / a
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi)
    return dx.ewm(alpha=1 / n, adjust=False, min_periods=n).mean(), pdi, mdi
def cci(df, n=20):
    tp = (df.h + df.l + df.c) / 3; m = sma(tp, n)
    md = tp.rolling(n).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True); return (tp - m) / (0.015 * md)
def williams_r(df, n=14):
    hh = df.h.rolling(n).max(); ll = df.l.rolling(n).min(); return -100 * (hh - df.c) / (hh - ll)
def donchian(df, n):  # onceki n barin (simdiki haric) en yuksek yuksek / en dusuk dusuk
    return df.h.shift(1).rolling(n, min_periods=n).max(), df.l.shift(1).rolling(n, min_periods=n).min()
def hh(s, n): return s.rolling(n, min_periods=n).max()   # simdiki dahil
def ll(s, n): return s.rolling(n, min_periods=n).min()
def cross_up(a, b): return (a > b) & (a.shift(1) <= b.shift(1))
def cross_dn(a, b): return (a < b) & (a.shift(1) >= b.shift(1))
def gunluk(df):
    """Gercek UTC gunluk OHLC'nin ONCEKI gun degerleri, her bara hizali (o gun icinde sabit)."""
    d = df.resample("1D").agg({"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
    p = d.shift(1).reindex(df.index.floor("1D"))
    p.index = df.index
    return p  # kolonlar o h l c = onceki UTC gun
def klasik_pivot(df):
    p = gunluk(df); P = (p.h + p.l + p.c) / 3
    return pd.DataFrame({"P": P, "R1": 2 * P - p.l, "S1": 2 * P - p.h, "R2": P + (p.h - p.l), "S2": P - (p.h - p.l),
                         "R3": p.h + 2 * (P - p.l), "S3": p.l - 2 * (p.h - P)}, index=df.index)
def camarilla(df):
    p = gunluk(df); r = p.h - p.l; c = p.c
    out = {}
    for k, f in ((1, 1.1 / 12), (2, 1.1 / 6), (3, 1.1 / 4), (4, 1.1 / 2)):
        out[f"H{k}"] = c + r * f; out[f"L{k}"] = c - r * f
    out["H5"] = p.h / p.l * c; out["L5"] = c - (out["H5"] - c)
    return pd.DataFrame(out, index=df.index)
def fraktal_tepe(df, n=2):
    """n-bar fraktal tepe; ONAYLANDIGI bara (n bar sonra) kaydirilmis seviye (ileriye bakma yok). Son onayli tepe ffill."""
    h = df.h; w = 2 * n + 1
    is_p = h.rolling(w, center=True).max() == h
    lvl = h.where(is_p).shift(n)
    return lvl.ffill()
def fraktal_dip(df, n=2):
    l = df.l; w = 2 * n + 1
    is_p = l.rolling(w, center=True).min() == l
    return l.where(is_p).shift(n).ffill()
def govde(df): return (df.c - df.o).abs()
def menzil(df): return df.h - df.l
def ust_fitil(df): return df.h - df[["o", "c"]].max(axis=1)
def alt_fitil(df): return df[["o", "c"]].min(axis=1) - df.l
def bos_sinyal(df):
    """Strateji ciktisi sablonu."""
    n = len(df); f = np.zeros(n, bool); na = np.full(n, np.nan)
    return pd.DataFrame({"long": f, "short": f.copy(), "seviye_long": na, "seviye_short": na.copy(),
                         "stop_long": na.copy(), "stop_short": na.copy(), "hedef_long": na.copy(), "hedef_short": na.copy(),
                         "cik_long": f.copy(), "cik_short": f.copy()}, index=df.index)
