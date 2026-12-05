"""SIMPLE STRATEGY…………………………………………………………………………………………… s.42 — Gunluk mumun ustunde/altinda kirilmadan hemen sonra 5 dk grafikte ilk ekstrem seviye isaretlenir ve 10 pip otesine alis/satis stop emri konur.
Fable ekleri:
  - gunluk mum: onceki UTC gununun yuksegi/dibi
  - 'ilk ekstrem seviye': kirilim sonrasi yuksegi bir sonraki bar tarafindan asilmayan ilk bar
  - 10 pip: 0.1 x gunluk ATR14
  - emir omru: gun sonuna kadar, gunde tek dolum"""
from ..ortak import *
META = {'kod': 'PA_13655', 'kural_no': '13655', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'breakout'}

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
    pv, ad = gun_sonraki(df); g = gunluk(df); pdh = g.h.values; pdl = g.l.values
    dt = df.index[1] - df.index[0]; day = df.index.floor("1D").values
    same = np.asarray((df.index + dt).floor("1D").values == day)
    LS = np.zeros(N, bool); SS = np.zeros(N, bool); lvl_l = np.full(N, np.nan); lvl_s = np.full(N, np.nan)
    cur = None
    for t in range(N):
        if day[t] != cur:
            cur = day[t]; sL = -1; vL = False; eL = -1; mxL = -np.inf; lowb = False
            sS = -1; vS = False; eS = -1; mnS = np.inf; highb = False
        # long
        if sL < 0 and h[t] > pdh[t]: sL = t; vL = not lowb
        elif sL >= 0 and sL < t and eL < 0 and h[t] < h[t - 1]: eL = t - 1; mxL = h[t]
        elif eL >= 0: mxL = max(mxL, h[t])
        if vL and eL >= 0 and same[t] and mxL < h[eL] + 0.1 * ad[t]:
            LS[t] = True; lvl_l[t] = h[eL] + 0.1 * ad[t]
        # short
        if sS < 0 and l[t] < pdl[t]: sS = t; vS = not highb
        elif sS >= 0 and sS < t and eS < 0 and l[t] > l[t - 1]: eS = t - 1; mnS = l[t]
        elif eS >= 0: mnS = min(mnS, l[t])
        if vS and eS >= 0 and same[t] and mnS > l[eS] - 0.1 * ad[t]:
            SS[t] = True; lvl_s[t] = l[eS] - 0.1 * ad[t]
        if l[t] < pdl[t]: lowb = True
        if h[t] > pdh[t]: highb = True
    put(s, "long", LS, lvl_l, lvl_l - 1.5 * a, lvl_l + 3 * a)
    put(s, "short", SS, lvl_s, lvl_s + 1.5 * a, lvl_s - 3 * a)
    return fin(s)
