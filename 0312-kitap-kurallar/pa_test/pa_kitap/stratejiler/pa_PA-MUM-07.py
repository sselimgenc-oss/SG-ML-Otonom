"""katalog: Yavaşlama ve doruk karşıtı (4 bar) s.31a-K13–K16 s.2344–3054. — Ardisik 4 barda uc farklari azalan (yavaslama) veya artan (doruk karsiti) yapi; kurulum barinin ters ucuna stop emri, yalniz izleyen 1 barda; stop kurulum bari ucu, hedef 2R.
Fable ekleri: p0..p3 = ardisik 4 bar
'ilk uygun bar' = p3'ten sonraki en fazla 3 bar icinde kurulum yonunde kapanan (close>open / close<open) ilk bar
long icin gecersizlik = bar high < L
tampon ('hemen ustu/alti') = 1 tick (Binance tickSize)"""
from ..ortak import *
META = {"kod": "PA_PA-MUM-07", "kural_no": "PA-MUM-07", "yon": "both", "giris_tipi": "stop", "gecerlilik": 1, "stil": "ortalamaya_donus"}

from numpy.lib.stride_tricks import sliding_window_view as _swv
def _tick(df):
    u = np.unique(df.c.to_numpy()); d = np.diff(u); d = d[d > 1e-9]
    return float(round(d.min(), 8)) if len(d) else 0.01
def _tfmin(df): return (df.index[1] - df.index[0]).total_seconds() / 60
def _piv(df, n):
    """strict fractal pivot indices (shp, slp); a pivot at p is confirmed at bar p+n"""
    h, l = df.h, df.l
    pm = h.shift(1).rolling(n, min_periods=n).max(); fm = h[::-1].shift(1).rolling(n, min_periods=n).max()[::-1]
    shp = np.flatnonzero(((h > pm) & (h > fm)).to_numpy())
    pm = l.shift(1).rolling(n, min_periods=n).min(); fm = l[::-1].shift(1).rolling(n, min_periods=n).min()[::-1]
    slp = np.flatnonzero(((l < pm) & (l < fm)).to_numpy())
    N = len(df)
    return shp[shp + n < N], slp[slp + n < N]
def _last(N, p, n, k=0):
    """pivot index of the k-th most recent CONFIRMED pivot (k=0 latest) as of each bar (nan if none)"""
    a = np.full(N, np.nan)
    if len(p) > k: a[p[k:] + n] = p[:len(p) - k]
    return pd.Series(a).ffill().to_numpy()
def _at(x, P):
    x = np.asarray(x, float); out = np.full(len(P), np.nan); m = ~np.isnan(P); out[m] = x[P[m].astype(int)]; return out
def _since(x, p, n, fn, off=0):
    """running fn (np.minimum / np.maximum) of x over bars p_i+off .. t for t >= p_i+n, latest confirmed pivot i"""
    x = np.asarray(x, float); N = len(x); out = np.full(N, np.nan); ce = p + n
    for i in range(len(p)):
        a = ce[i]; b = ce[i + 1] if i + 1 < len(p) else N
        seg = fn.accumulate(x[a:b]); pre = x[p[i] + off:a]
        if len(pre): seg = fn(seg, fn.reduce(pre))
        out[a:b] = seg
    return out
def _tl(df, n, kind):
    """trend line through last two confirmed swings: kind 'l' rising lows, 'h' falling highs; returns line(off)->Series of TL[t-off]"""
    shp, slp = _piv(df, n); p = shp if kind == 'h' else slp; x = (df.h if kind == 'h' else df.l).to_numpy(); N = len(df)
    P2 = _last(N, p, n, 0); P1 = _last(N, p, n, 1); v2 = _at(x, P2); v1 = _at(x, P1)
    with np.errstate(all="ignore"):
        sl = (v2 - v1) / (P2 - P1); ok = (v2 < v1) if kind == 'h' else (v2 > v1); idx = np.arange(N)
        def line(off=0):
            r = v2 + sl * ((idx - off) - P2)
            return pd.Series(np.where(ok, r, np.nan), df.index)
    return line
def _last_of_day(df):
    d = df.index.floor("1D"); return np.r_[np.asarray(d[1:] != d[:-1]), False]
def _dday(df):
    d = df.resample("1D").agg({"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
    cur = d.reindex(df.index.floor("1D")); cur.index = df.index
    return d, cur   # cur = full current-UTC-day OHLC, ONLY to be read at the last bar of the day
def _tod(df): return (df.index.hour * 60 + df.index.minute).to_numpy()
def _box_break(df, b0, b1, w0, w1):
    day = df.index.floor("1D"); tod = _tod(df); inbox = (tod >= b0) & (tod < b1)
    bh = df.h.where(inbox).groupby(day).transform("max"); bl = df.l.where(inbox).groupby(day).transform("min")
    win = (tod >= w0) & (tod < w1); up = win & (df.c > bh); dn = win & (df.c < bl); out = up | dn
    prior = out.astype(int).groupby(day).cumsum() - out.astype(int); first = out & (prior == 0)
    return first & up, first & dn
def _dir_series(d2, n):
    shp, slp = _piv(d2, n); N = len(d2)
    SHv = _at(d2.h, _last(N, shp, n)); SLv = _at(d2.l, _last(N, slp, n)); c = d2.c.to_numpy()
    with np.errstate(all="ignore"):
        st = np.where(c > SHv, 1.0, np.where(c < SLv, -1.0, np.nan))
    return pd.Series(st, d2.index).ffill().fillna(0).to_numpy()
def _htf_dir(df, rule, n):
    """swing-BOS direction (+1/-1/0) of a higher timeframe, read on its last fully closed bar at each bar's close"""
    r = df.resample(rule, label="left", closed="left").agg({"o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}).dropna()
    if len(r) < 4: return np.zeros(len(df))
    ends = r.index[1:]; r2 = r.iloc[:-1]; d = _dir_series(r2, n)
    close_t = df.index + pd.Timedelta(minutes=_tfmin(df))
    pos = ends.searchsorted(close_t, side="right") - 1
    return np.where(pos >= 0, d[np.clip(pos, 0, len(d) - 1)], 0.0)

def sinyal(df):
    s = bos_sinyal(df); c, h, l, o, v = df.c, df.h, df.l, df.o, df.v; a = atr(df, 14); N = len(df)
    tk = _tick(df); hh_, ll_, cc, oo = h.to_numpy(), l.to_numpy(), c.to_numpy(), o.to_numpy()
    lg = np.zeros(N, bool); sg = np.zeros(N, bool); sevL = np.full(N, np.nan); sevS = sevL.copy(); stL = sevL.copy(); stS = sevL.copy(); hdL = sevL.copy(); hdS = sevL.copy()
    def setL(b):
        lv = hh_[b] + tk; sp = ll_[b] - tk; lg[b] = True; sevL[b] = lv; stL[b] = sp; hdL[b] = lv + 2 * (lv - sp)
    def setS(b):
        lv = ll_[b] - tk; sp = hh_[b] + tk; sg[b] = True; sevS[b] = lv; stS[b] = sp; hdS[b] = lv - 2 * (sp - lv)
    for t in range(3, N):
        e1 = ll_[t - 3] - ll_[t - 2]; e2 = ll_[t - 2] - ll_[t - 1]; e3 = ll_[t - 1] - ll_[t]
        if e1 > 0 and e2 > 0 and e3 > 0 and (e1 > e2 > e3 or e1 < e2 < e3):
            L = ll_[t]
            if cc[t] > oo[t]: setL(t)
            else:
                for b in range(t + 1, min(t + 3, N - 1) + 1):
                    if hh_[b] < L: break
                    if cc[b] > oo[b]: setL(b); break
        d1 = hh_[t - 2] - hh_[t - 3]; d2 = hh_[t - 1] - hh_[t - 2]; d3 = hh_[t] - hh_[t - 1]
        if d1 > 0 and d2 > 0 and d3 > 0 and (d1 > d2 > d3 or d1 < d2 < d3):
            L = hh_[t]
            if cc[t] < oo[t]: setS(t)
            else:
                for b in range(t + 1, min(t + 3, N - 1) + 1):
                    if ll_[b] > L: break
                    if cc[b] < oo[b]: setS(b); break
    s["long"] = lg; s["short"] = sg; s["seviye_long"] = sevL; s["seviye_short"] = sevS
    s["stop_long"] = stL; s["stop_short"] = stS; s["hedef_long"] = hdL; s["hedef_short"] = hdS
    return s
