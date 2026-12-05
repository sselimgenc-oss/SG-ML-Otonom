"""katalog: Baş-omuz / ters baş-omuz s.08a-K9 s.607–662; 02a-K13 s.1099–1124; 05a-K7 s.3524–3634. — Uc swing tepe S1, H, S2 (H en yuksek, omuzlar 0.5 ATR icinde); boyun alti ilk kapanista gir; stop sag omuz ustu + 0.2 ATR; hedef boyun - (H - boyun).
Fable ekleri: swing tepe/dip tanimi = 5-bar fraktal, p+5 barinda onayli
giris varyanti = boyun cizgisi otesinde ilk kapanista piyasa (PA)
boyun kirilimi icin azami bekleme = sag omuzdan sonra 50 bar
ters bas-omuz = simetrik tanim"""
from ..ortak import *
META = {"kod": "PA_PA-KIR-06", "kural_no": "PA-KIR-06", "yon": "both", "giris_tipi": "kapanis", "gecerlilik": 1, "stil": "pullback"}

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
    n = 5; shp, slp = _piv(df, n); hh_, ll_, cc = h.to_numpy(), l.to_numpy(), c.to_numpy(); an = a.to_numpy()
    lg = np.zeros(N, bool); sg = np.zeros(N, bool); stL = np.full(N, np.nan); stS = stL.copy(); hdL = stL.copy(); hdS = stL.copy()
    for j in range(2, len(slp)):    # inverse H&S: swing lows S1, Hd, S2
        S1, Hd, S2 = slp[j - 2], slp[j - 1], slp[j]; t0 = S2 + n
        if not (ll_[Hd] < ll_[S1] and ll_[Hd] < ll_[S2] and abs(ll_[S1] - ll_[S2]) <= 0.5 * an[t0]): continue
        if Hd - S1 < 2 or S2 - Hd < 2: continue
        P1 = S1 + 1 + int(np.argmax(hh_[S1 + 1:Hd])); P2 = Hd + 1 + int(np.argmax(hh_[Hd + 1:S2]))
        if P2 == P1: continue
        t1 = min(S2 + 50, N - 1)
        if t0 > t1: continue
        ts = np.arange(t0, t1 + 1); sl_ = (hh_[P2] - hh_[P1]) / (P2 - P1); NL = hh_[P1] + sl_ * (ts - P1)
        mn = np.minimum.accumulate(ll_[S2 + 1:t1 + 1])[ts - S2 - 1]
        ok = (cc[ts] > NL) & (mn >= ll_[S2])
        if ok.any():
            q = int(np.argmax(ok)); t = ts[q]; NLHd = hh_[P1] + sl_ * (Hd - P1)
            lg[t] = True; stL[t] = ll_[S2] - 0.2 * an[t]; hdL[t] = NL[q] + (NLHd - ll_[Hd])
    for j in range(2, len(shp)):    # H&S: swing highs S1, Hd, S2
        S1, Hd, S2 = shp[j - 2], shp[j - 1], shp[j]; t0 = S2 + n
        if not (hh_[Hd] > hh_[S1] and hh_[Hd] > hh_[S2] and abs(hh_[S1] - hh_[S2]) <= 0.5 * an[t0]): continue
        if Hd - S1 < 2 or S2 - Hd < 2: continue
        T1 = S1 + 1 + int(np.argmin(ll_[S1 + 1:Hd])); T2 = Hd + 1 + int(np.argmin(ll_[Hd + 1:S2]))
        if T2 == T1: continue
        t1 = min(S2 + 50, N - 1)
        if t0 > t1: continue
        ts = np.arange(t0, t1 + 1); sl_ = (ll_[T2] - ll_[T1]) / (T2 - T1); NL = ll_[T1] + sl_ * (ts - T1)
        mx = np.maximum.accumulate(hh_[S2 + 1:t1 + 1])[ts - S2 - 1]
        ok = (cc[ts] < NL) & (mx <= hh_[S2])
        if ok.any():
            q = int(np.argmax(ok)); t = ts[q]; NLHd = ll_[T1] + sl_ * (Hd - T1)
            sg[t] = True; stS[t] = hh_[S2] + 0.2 * an[t]; hdS[t] = NL[q] - (hh_[Hd] - NLHd)
    s["long"] = lg; s["short"] = sg; s["stop_long"] = stL; s["stop_short"] = stS; s["hedef_long"] = hdL; s["hedef_short"] = hdS
    return s
