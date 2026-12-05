"""katalog: Range kenarında ters yön (ortalamaya dönüş) girişi s.12a-K10 s.601–652; 10a-K3 s.847–862; 10c-K16 s.2859–2914; 08a-K3 s.857–924; 05a-K6,K7,K8,K11 s.3349–4017; 02a-K11 s.278–305; 02b-K3,K5 s.1479–1487,2148–2180. — Range kenar bolgesinde (alt kenar long, ust kenar short) onay deseni (pin bar, yutan vb.) gorulunce kapanista ters yonde girilir; stop kenar disi + tampon, hedef karsi kenar.
Fable ekleri:
  - varyant: PA: onay bari kapanisinda giris, stop kenar disi + 0.2xATR, hedef karsi kenar
  - range siniri (PA-SDR-01 atfi): son 40 barin en yuksegi/en dusugu, her kenarda >= 2 swing dokunusu
  - kenar bolgesi genisligi w: 0.5xATR14
  - onay deseni: pin bar (fitil >= araligin %66'si) veya yutan mum
  - stop: kenar ve sinyal bari ucundan uzak olani - 0.2xATR"""
from ..ortak import *
META = {'kod': 'PA_PA-YTY-02', 'kural_no': 'PA-YTY-02', 'yon': 'both', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'sahte_kirilim'}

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

def range_ok(h, l, tl, th, ish, isl):
    nl = np.zeros(len(h)); nh = np.zeros(len(h))
    for m in range(3, 41):
        nl += (sb(isl, m) & (sh(l, m) <= tl)); nh += (sb(ish, m) & (sh(h, m) >= th))
    return (nl >= 2) & (nh >= 2)

def sinyal(df):
    s = bos_sinyal(df); N = len(df)
    o, h, l, c, v = (df[k].values.astype(float) for k in "ohlcv"); a = atr(df, 14).values; tk = tick(c)
    ish, isl = swings(df, 2)
    RH = sh(rmax(h, 40), 1); RL = sh(rmin(l, 40), 1); w = 0.5 * a
    ok = range_ok(h, l, RL + w, RH - w, ish, isl); rg = h - l
    pinL = (np.minimum(o, c) - l) >= 0.66 * rg
    engL = (sh(c, 1) < sh(o, 1)) & (c > o) & (c >= sh(o, 1)) & (o <= sh(c, 1))
    lg = ok & (l <= RL + w) & (c > RL) & (pinL | engL)
    pinS = (h - np.maximum(o, c)) >= 0.66 * rg
    engS = (sh(c, 1) > sh(o, 1)) & (c < o) & (c <= sh(o, 1)) & (o >= sh(c, 1))
    sg = ok & (h >= RH - w) & (c < RH) & (pinS | engS)
    put(s, "long", lg, None, np.minimum(RL, l) - 0.2 * a, RH)
    put(s, "short", sg, None, np.maximum(RH, h) + 0.2 * a, RL)
    return fin(s)
