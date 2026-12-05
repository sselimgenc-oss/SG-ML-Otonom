"""SIMPLE STRATEGY…………………………………………………………………………………………… s.53 — Pivotu ciz, pivot-acilis iliskisine bak; onceki gun kapanisinin 200 pip ustune buy stop, altina sell stop; hedef sonraki 200 pip veya sonraki pivot (hangisi yakinsa).
Fable ekleri: 200 pip karsiligi = 0.5 x gunluk ATR14
pivot-acilis filtresi = acilis > pivot ise yalniz long, acilis < pivot ise yalniz short
emir omru = UTC gun sonu"""
from ..ortak import *
META = {"kod": "PA_7339", "kural_no": "7339", "yon": "both", "giris_tipi": "stop", "gecerlilik": 96, "stil": "breakout", "gecerlilik_dk": 1440}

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
    d = df.index.floor("1D"); return np.asarray((df.index + (df.index[1] - df.index[0])).floor("1D") != d)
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
    lod = pd.Series(_last_of_day(df), df.index); d, cur = _dday(df); da = atr(d, 14)
    dA = pd.Series(da.reindex(df.index.floor("1D")).to_numpy(), df.index); D = 0.5 * dA
    H_, L_, C_ = cur.h, cur.l, cur.c; P = (H_ + L_ + C_) / 3   # completed day d -> pivots valid for day d+1 (read at last bar of day d only)
    R1 = 2 * P - L_; R2 = P + (H_ - L_); R3 = H_ + 2 * (P - L_); S1 = 2 * P - H_; S2 = P - (H_ - L_); S3 = L_ - 2 * (H_ - P)
    O = c  # open of next day ~ close of last bar
    lg = lod & (O > P) & dA.notna(); sh = lod & (O < P) & dA.notna()
    lvl_l = C_ + D; lvl_s = C_ - D
    up = np.where(np.stack([P, R1, R2, R3]) > lvl_l.to_numpy(), np.stack([P, R1, R2, R3]), np.inf).min(0)
    dn = np.where(np.stack([P, S1, S2, S3]) < lvl_s.to_numpy(), np.stack([P, S1, S2, S3]), -np.inf).max(0)
    s["long"] = lg; s["short"] = sh; s["seviye_long"] = lvl_l.where(lg); s["seviye_short"] = lvl_s.where(sh)
    s["stop_long"] = lvl_l - 1.5 * a; s["stop_short"] = lvl_s + 1.5 * a
    s["hedef_long"] = np.minimum(lvl_l + D, up); s["hedef_short"] = np.maximum(lvl_s - D, dn)
    return s
