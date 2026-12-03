"""katalog: Sahte kırılım / SFP (seviyeyi delip geri kapanış, ters yön girişi) s.12a-K5 s.362–499; 12b-K2 s.1130–1296; 10b-K13 s.1592–1616; 10c-K17 s.2859–2868; 08a-K5 s.759–811; 02a-K9 s.807–832; 02b-K8 s.2504–2552; 02c-K9 s.2941–2992; 23a-K8 s.363–377; 31a-K4,K5 s.512–601; 31b-K9 s.6022–6217. — Fiyat seviyeyi tamponla delip seviyenin gerisinde kapanirsa (sahte kirilim) ters yonde girilir; stop sinyal bari ucu otesi, hedef onceki swing/karsi kenar.
Fable ekleri:
  - varyant secimi: PA (kapanista giris, buffer 0.1xATR, 2 bar donus penceresi, stop tamponu 0.2xATR)
  - swing tepe/dip tanimi: her iki yanda 5 bar (fraktal), teyit 5 bar sonra
  - seviye L: en son teyitli ve henuz delinmemis swing dip/tepe
  - hedef yedegi: onceki swing giris fiyatinin otesinde degilse 2R"""
from ..ortak import *
META = {'kod': 'PA_PA-KIR-03', 'kural_no': 'PA-KIR-03', 'yon': 'both', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'sahte_kirilim'}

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

def ust_yigin(l, h, ish, isl, n, low):
    """Her bar k islendikten sonra: en son teyitli ve henuz delinmemis swing dip (low) / tepe (not low) seviyesi."""
    N = len(l); top = np.full(N, np.nan); st = []
    for k in range(N):
        if low:
            while st and st[-1] > l[k]: st.pop()
            if k - n >= 0 and isl[k - n]: st.append(l[k - n])
        else:
            while st and st[-1] < h[k]: st.pop()
            if k - n >= 0 and ish[k - n]: st.append(h[k - n])
        if st: top[k] = st[-1]
    return top

def sinyal(df):
    s = bos_sinyal(df); N = len(df)
    o, h, l, c, v = (df[k].values.astype(float) for k in "ohlcv"); a = atr(df, 14).values; tk = tick(c)
    ish, isl = swings(df, 5)
    Lt = ust_yigin(l, h, ish, isl, 5, True); Ht = ust_yigin(l, h, ish, isl, 5, False)
    buf = 0.1 * a
    LA = sh(Lt, 1); LB = sh(Lt, 2)
    A = (l < LA - buf) & (c > LA)
    Bc = (sh(l, 1) < LB - buf) & (sh(c, 1) <= LB) & (c > LB)
    stp = np.where(A, l, np.minimum(sh(l, 1), l)) - 0.2 * a
    hs = val(h, swk(ish, 5)); hd = np.where(hs > c, hs, c + 2 * (c - stp))
    put(s, "long", A | Bc, None, stp, hd)
    HA = sh(Ht, 1); HB = sh(Ht, 2)
    A2 = (h > HA + buf) & (c < HA)
    B2 = (sh(h, 1) > HB + buf) & (sh(c, 1) >= HB) & (c < HB)
    stp2 = np.where(A2, h, np.maximum(sh(h, 1), h)) + 0.2 * a
    ls = val(l, swk(isl, 5)); hd2 = np.where(ls < c, ls, c - 2 * (stp2 - c))
    put(s, "short", A2 | B2, None, stp2, hd2)
    return fin(s)
