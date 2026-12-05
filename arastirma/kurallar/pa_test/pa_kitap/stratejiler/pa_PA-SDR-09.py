"""katalog: Kaygı bölgesi ve kurulumu (Woods) s.31a-K21–K25 s.4352–4619. — Karsi-trend kurulum bari tetiklenince barin araligi kaygi bolgesi olur; fiyat bolgeye dondugunde bolgeyle kesisen boga barinin yuksegi + tik stop-buy, stop barin dibi - tik, hedef 2R (short ayna).
Fable ekleri:
  - 'karsi-trend' tanimi: boga bari + kapanis EMA20 altinda + EMA20 dusuyor (short ayna)
  - gecersizlik kosulu: yalniz bolgenin uzak kenari (zl) asilirsa
  - ikinci saldiri: fiyat bolgeden tamamen cikmis olmali, sonra bolgeyle kesisen ilk trend yonlu bar
  - tik: borsa tickSize"""
from ..ortak import *
META = {'kod': 'PA_PA-SDR-09', 'kural_no': 'PA-SDR-09', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'ortalamaya_donus'}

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
    e20 = ema(df.c, 20).values; outside = (h > sh(h, 1)) & (l < sh(l, 1))
    candL = (c > o) & (c < e20) & (e20 < sh(e20, 1)) & ~outside
    candS = (c < o) & (c > e20) & (e20 > sh(e20, 1)) & ~outside
    LS = np.zeros(N, bool); SS = np.zeros(N, bool)
    lvL = np.full(N, np.nan); stL = lvL.copy(); lvS = lvL.copy(); stS = lvL.copy()
    zL = None; zS = None
    for t in range(1, N):
        if candL[t - 1] and h[t] > h[t - 1]:
            zL = [l[t - 1], h[t - 1], l[t] > h[t - 1]]
            if l[t] < zL[0]: zL = None
        elif zL is not None:
            if l[t] < zL[0]: zL = None
            elif zL[2] and l[t] <= zL[1] and h[t] >= zL[0] and c[t] > o[t]:
                LS[t] = True; lvL[t] = h[t] + tk[t]; stL[t] = l[t] - tk[t]; zL = None
            elif l[t] > zL[1]: zL[2] = True
        if candS[t - 1] and l[t] < l[t - 1]:
            zS = [l[t - 1], h[t - 1], h[t] < l[t - 1]]
            if h[t] > zS[1]: zS = None
        elif zS is not None:
            if h[t] > zS[1]: zS = None
            elif zS[2] and l[t] <= zS[1] and h[t] >= zS[0] and c[t] < o[t]:
                SS[t] = True; lvS[t] = l[t] - tk[t]; stS[t] = h[t] + tk[t]; zS = None
            elif h[t] < zS[0]: zS[2] = True
    put(s, "long", LS, lvL, stL, lvL + 2 * (lvL - stL))
    put(s, "short", SS, lvS, stS, lvS - 2 * (stS - lvS))
    return fin(s)
