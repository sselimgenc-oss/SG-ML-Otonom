"""Forex_te Operasyonel Trading - Döviz Piyasasında Kazanmak için Başarılı Stratejiler - Giacomo Probo (246 sayfa) - @eseckal s.202 — Piyasanin minimumu kaydettigi seansin maksimumu, seans sonunda teyitli olarak asilirsa (alim) sinyali olusur.
Fable ekleri:
  - 'minimum' bakis periyodu: son 20 bar
  - teyit: dip barinin yuksegi ustunde ilk kapanis"""
from ..ortak import *
META = {'kod': 'PA_8031', 'kural_no': '8031', 'yon': 'long', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'breakout'}

def sh(x, k):
    y = np.full(len(x), np.nan)
    if k < len(x): y[k:] = x[:len(x) - k]
    return y
def sb(x, k):
    y = np.zeros(len(x), bool)
    if k < len(x): y[k:] = x[:len(x) - k]
    return y
def rmax(x, n): return pd.Series(x).rolling(n, min_periods=n).max().values
def rmin(x, n): return pd.Series(x).rolling(n, min_periods=n).min().values
def rmean(x, n): return pd.Series(x).rolling(n, min_periods=n).mean().values
def tick(c): return 10.0 ** (np.floor(np.log10(c)) - 5)   # ~ borsa tickSize (BTC 95000 -> 0.1)
def val(x, idx): return np.where(idx >= 0, x[np.clip(idx, 0, len(x) - 1)], np.nan)
def swings(df, n):
    h = df.h.values; l = df.l.values; N = len(h); w = 2 * n + 1
    ish = np.zeros(N, bool); isl = np.zeros(N, bool)
    if N > w:
        from numpy.lib.stride_tricks import sliding_window_view as swv
        A = swv(h, w); o = np.concatenate([A[:, :n], A[:, n + 1:]], axis=1); ish[n:N - n] = A[:, n] > o.max(axis=1)
        B = swv(l, w); o = np.concatenate([B[:, :n], B[:, n + 1:]], axis=1); isl[n:N - n] = B[:, n] < o.min(axis=1)
    return ish, isl
def swk(is_, lag, m=1):
    """t icin: j <= t-lag olan is_ indekslerinin sondan m'incisi (yoksa -1)."""
    N = len(is_); P = np.flatnonzero(is_); out = np.full(N, -1, np.int64)
    if len(P) == 0: return out
    k = np.searchsorted(P, np.arange(N) - lag, side="right") - m
    ok = k >= 0; out[ok] = P[k[ok]]; return out
def before(is_, idx):
    P = np.flatnonzero(is_); out = np.full(len(idx), -1, np.int64)
    if len(P) == 0: return out
    k = np.searchsorted(P, idx, side="left") - 1; ok = (idx >= 0) & (k >= 0); out[ok] = P[k[ok]]; return out
def runmax_since(idx, x, eo=0):
    """out[t] = max(x[idx[t]+1 .. t-eo]); pencere bos ise -inf; idx<0 ise NaN."""
    N = len(x); out = np.full(N, np.nan); cur = -2; m = -np.inf
    for t in range(N):
        j = idx[t]
        if j < 0: continue
        if j != cur:
            cur = j; w = x[j + 1:t + 1 - eo]; m = w.max() if len(w) else -np.inf
        elif t - eo > j: m = max(m, x[t - eo])
        out[t] = m
    return out
def runmin_since(idx, x, eo=0): return -runmax_since(idx, -x, eo)
def gun_sonraki(df):
    """t+1 barinin UTC gunu D icin: D'den onceki gunun o/h/l/c'si ve ATRD14 (D'den onceki gunun son degeri)."""
    d = df.resample("1D").agg({"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
    dt = df.index[1] - df.index[0]; Dn = (df.index + dt).floor("1D")
    pv = d.shift(1).reindex(Dn); ad = atr(d, 14).shift(1).reindex(Dn)
    pv.index = df.index
    return pv, ad.values
def put(s, d, cond, lvl=None, stop=None, hedef=None):
    s[d] = np.asarray(cond, bool)
    if lvl is not None: s["seviye_" + d] = lvl
    if stop is not None: s["stop_" + d] = stop
    if hedef is not None: s["hedef_" + d] = hedef
def fin(s):
    for d in ("long", "short"):
        m = s[d].values.copy()
        for k in ("seviye_", "stop_", "hedef_"):
            col = s[k + d]
            if col.notna().any(): m &= col.notna().values
        s[d] = m
    return s

def sinyal(df):
    s = bos_sinyal(df); N = len(df)
    o, h, l, c, v = (df[k].values.astype(float) for k in "ohlcv"); a = atr(df, 14).values; tk = tick(c)
    M_ = np.zeros(N, int); minv = np.full(N, np.inf)
    for d in range(20, 0, -1):
        v_ = sh(l, d); better = v_ <= minv; M_[better] = d; minv = np.where(better, v_, minv)
    hm = np.where(M_ > 0, h[np.clip(np.arange(N) - M_, 0, None)], np.nan)
    cond = np.zeros(N, bool)
    for d in range(1, 21):
        sel = M_ == d
        cond |= sel if d == 1 else (sel & (sh(rmax(c, d - 1), 1) <= hm))
    cond &= (c > hm); cond[:21] = False
    put(s, "long", cond, None, c - 1.5 * a, c + 3 * a)
    return fin(s)
