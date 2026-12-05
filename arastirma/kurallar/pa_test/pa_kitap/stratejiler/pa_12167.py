"""Follow The Money (FTM) Stratejisi (64 sayfa) - @eseckal s.12 — Haftalikta HL olustuktan sonra H4'un HH ve HL yapmaya baslamasi, yeni haftalik zirveler icin alimlari surdurme guveni verir.
Fable ekleri:
  - haftalik HL: son teyitli haftalik swing dip (N=2) bir oncekinden yuksek
  - H4 HH/HL: N=3 swing; son dip oncekinden yuksek, son tepe oncekinden yuksek
  - giris ani: H4 kapanisinin son H4 swing tepesini ilk asmasi
  - hedef 'yeni W zirveleri': son haftalik swing tepe; gecilmisse 2R
  - 1g diliminde H4: gunluk bar H4 yerine"""
from ..ortak import *
META = {'kod': 'PA_12167', 'kural_no': '12167', 'yon': 'long', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'trend_takip'}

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
    dt = df.index[1] - df.index[0]; H4 = pd.Timedelta(hours=4)
    agg = {"o": "first", "h": "max", "l": "min", "c": "last"}
    wk = df.resample("W-MON", closed="left", label="left").agg(agg).dropna()
    wh, wl, wc = wk.h.values, wk.l.values, wk.c.values
    wish, wisl = swings(wk, 2)
    WL1 = swk(wisl, 2, 1); WL2 = swk(wisl, 2, 2)
    wok = (WL1 >= 0) & (WL2 >= 0) & (val(wl, WL1) > val(wl, WL2)) & (runmin_since(WL1, wc, 0) >= val(wl, WL1))
    WHv = val(wh, swk(wish, 2, 1)); wend = wk.index + pd.Timedelta(days=7)
    if dt >= H4: h4 = df; tcl = df.index + dt
    else:
        h4 = df.resample("4h").agg(agg).dropna(); tcl = h4.index + H4
    c4, hi4, lo4 = h4.c.values, h4.h.values, h4.l.values
    ish4, isl4 = swings(h4, 3)
    SH1 = swk(ish4, 3, 1); SH2 = swk(ish4, 3, 2); SL1 = swk(isl4, 3, 1); SL2 = swk(isl4, 3, 2)
    cond4 = (SH1 >= 0) & (SH2 >= 0) & (SL1 >= 0) & (SL2 >= 0) & (val(lo4, SL1) > val(lo4, SL2)) & (val(hi4, SH1) > val(hi4, SH2)) \
        & (SL1 > SH1) & (c4 > val(hi4, SH1)) & (runmax_since(SH1, c4, 1) <= val(hi4, SH1))
    wf = pd.Series(wok.astype(float), index=wend).reindex(tcl, method="ffill").fillna(0).values > 0.5
    sig4 = cond4 & wf
    if h4 is df: sig = sig4
    else:
        sig = pd.Series(sig4, index=h4.index + H4 - dt).reindex(df.index, fill_value=False).values.astype(bool)
    WHb = pd.Series(WHv, index=wend).reindex(df.index + dt, method="ffill").values
    stp = c - 1.5 * a; hd = np.where(WHb > c, WHb, c + 2 * (c - stp))
    put(s, "long", sig, None, stp, hd)
    return fin(s)
