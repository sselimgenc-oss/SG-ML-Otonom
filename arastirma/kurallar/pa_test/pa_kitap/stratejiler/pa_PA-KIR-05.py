"""katalog: Çift tepe / çift dip s.08a-K8 s.552–605; 02a-K13 s.983–1036; 05a-K7 s.3524–3634; 23a-K7 s.327–345,533–543; 02c-K10 s.3047–3069. — Birbirine yakin iki swing tepe (dip) ve aradaki boyun; boyun otesinde ilk kapanista girilir, stop ikinci tepe/dip otesi + 0,2xATR, hedef olculen hareket.
Fable ekleri:
  - varyant: PA: boyun otesinde ilk kapanis, tolerans 0.3xATR, stop T2 + 0.2xATR
  - swing tepe/dip tanimi: her iki yanda 5 bar (fraktal), teyit 5 bar sonra
  - 'trend sonu' rejimi: ilk tepe/dip kendi anindaki 20 barin ekstremi
  - T (hedef formulu): iki tepenin yuksegi / iki dibin dusugu"""
from ..ortak import *
META = {'kod': 'PA_PA-KIR-05', 'kural_no': 'PA-KIR-05', 'yon': 'both', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'pullback'}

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
    ish, isl = swings(df, 5); ar = np.arange(N)
    topx = h == rmax(h, 21); botx = l == rmin(l, 21)
    def blk(is_, hi):
        P = np.flatnonzero(is_)
        if len(P) < 2: return None
        BN = np.full(len(P), np.nan)
        for k in range(1, len(P)):
            seg = (l if hi else h)[P[k - 1] + 1:P[k]]
            if len(seg): BN[k] = seg.min() if hi else seg.max()
        kk = np.searchsorted(P, ar - 5, side="right") - 1
        bn = np.where(kk >= 1, BN[np.clip(kk, 0, None)], np.nan)
        return swk(is_, 5, 2), swk(is_, 5, 1), bn
    r = blk(ish, True)
    if r is not None:
        i1, i2, bn = r; v1 = val(h, i1); v2 = val(h, i2)
        cond = (i1 >= 0) & (np.abs(v1 - v2) <= 0.3 * a) & np.where(i1 >= 0, topx[np.clip(i1, 0, None)], False) & (c < bn) & (runmin_since(i2, c, 1) >= bn)
        put(s, "short", cond, None, v2 + 0.2 * a, bn - (np.maximum(v1, v2) - bn))
    r = blk(isl, False)
    if r is not None:
        i1, i2, bn = r; v1 = val(l, i1); v2 = val(l, i2)
        cond = (i1 >= 0) & (np.abs(v1 - v2) <= 0.3 * a) & np.where(i1 >= 0, botx[np.clip(i1, 0, None)], False) & (c > bn) & (runmax_since(i2, c, 1) <= bn)
        put(s, "long", cond, None, v2 - 0.2 * a, bn + (bn - np.minimum(v1, v2)))
    return fin(s)
