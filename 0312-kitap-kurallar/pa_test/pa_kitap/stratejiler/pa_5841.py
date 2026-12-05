"""7 Kazandıran Strateji - Grace Cheng (209 sayfa) - @eseckal s.108 — Sıçramayı yakalamak için aşağı trend çizgisinin birkaç pip altına (short) veya yukarı trend çizgisinin üstüne (long) emir konur; stop seviyenin 20–30 pip ötesine.
Fable ekleri: trend line construction: straight line through the two most recent confirmed 5-bar pivots (highs for a down/resistance line, lows for an up/support line), extended to the current bar; 'birkaç pip' entry offset: 0.1*ATR14 on the price side of the line; '20-30 pip' stop distance: 0.25*ATR14(daily) beyond the line (1 pip = daily ATR/100, 25 pip midpoint); order type / lifetime: limit, 1 bar, refreshed each bar with the projected line value; target: 2R"""
from ..ortak import *
import numpy as _np, pandas as _pd
def _B(x):
    return _pd.Series(x).fillna(False).astype(bool).values
def _sh(x, k):
    return _pd.Series(_np.asarray(x, float)).shift(k).fillna(0).values > 0.5
def _tick(df):
    return 10.0 ** (_np.floor(_np.log10(df.c)) - 5)
def _pv(df, N, strict_right=False):
    h = df.h; l = df.l
    lh = h.shift(1).rolling(N, min_periods=N).max().values
    rh = h[::-1].shift(1).rolling(N, min_periods=N).max()[::-1].values
    lw = l.shift(1).rolling(N, min_periods=N).min().values
    rl = l[::-1].shift(1).rolling(N, min_periods=N).min()[::-1].values
    hv = h.values; lv = l.values
    with _np.errstate(invalid="ignore"):
        ph = (hv > lh) & ((hv > rh) if strict_right else (hv >= rh))
        pl = (lv < lw) & ((lv < rl) if strict_right else (lv <= rl))
    return _np.where(ph)[0], _np.where(pl)[0]
def _nth(idx, N, n, k=1):
    out = _np.full(n, -1, dtype=_np.int64)
    if len(idx) < k: return out
    cnt = _np.searchsorted(idx + N, _np.arange(n), side="right")
    j = cnt - k; ok = j >= 0
    out[ok] = idx[j[ok]]
    return out
def _gv(arr, ix):
    arr = _np.asarray(arr, float)
    return _np.where(ix >= 0, arr[_np.clip(ix, 0, None)], _np.nan)
def _ln(v, i1, i2, x):
    y1 = _gv(v, i1); y2 = _gv(v, i2)
    with _np.errstate(all="ignore"):
        return y1 + (y2 - y1) * (x - i1) / (i2 - i1)
def _SL(s, side, entry, stop, hedef=None):
    k = "long" if side > 0 else "short"
    s["stop_" + k] = stop
    s["hedef_" + k] = (entry + 2 * (entry - stop)) if hedef is None else hedef
def _atrd(df):
    d = df.resample("1D").agg({"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
    return atr(d, 14).shift(1).reindex(df.index.floor("1D")).values
def _chan(df, i1, i2):
    n = len(df); hv = df.h.values; lv = df.l.values
    W = _np.full(n, _np.nan)
    chg = _np.r_[True, i2[1:] != i2[:-1]]
    starts = _np.where(chg)[0]; ends = _np.r_[starts[1:], n]
    for a0, b0 in zip(starts, ends):
        q1 = i1[a0]; q2 = i2[a0]
        if q1 < 0 or q2 < 0 or q2 == q1: continue
        x = _np.arange(q1, b0); line = lv[q1] + (lv[q2] - lv[q1]) * (x - q1) / (q2 - q1)
        d = _np.maximum.accumulate(hv[q1:b0] - line)
        W[a0:b0] = d[a0 - q1:]
    return W
def _retest(c, l, atr_, R, bo, tol, win, strict, sig_gt):
    n = len(c); out = _np.zeros(n, bool)
    for i0 in bo:
        r = R[i0]
        for j in range(i0 + 1, min(i0 + win, n - 1) + 1):
            if (c[j] <= r) if strict else (c[j] < r): break
            if l[j] <= r + tol * atr_[j]:
                if c[j] > r or not sig_gt:
                    out[j] = True; break
    return out
def _zone(df, N, atr_s, side):
    n = len(df); ph, pl = _pv(df, N); piv = pl if side > 0 else ph
    hv = df.h.values; lv = df.l.values; av = atr_s.values; best = _np.full(n, -1, dtype=_np.int64)
    for p in piv:
        t0 = p + N + 1
        if t0 >= n: continue
        if side > 0: dep = hv[p + 1:p + N + 1].max() - lv[p]
        else: dep = hv[p] - lv[p + 1:p + N + 1].min()
        if not (dep >= 2.0 * av[p]): continue
        end = min(p + 100, n - 1)
        seg = (lv[t0:end + 1] <= hv[p]) if side > 0 else (hv[t0:end + 1] >= lv[p])
        nz = _np.nonzero(seg)[0]
        ae = t0 + nz[0] if len(nz) else end
        best[t0:ae + 1] = p
    return best
META = {'kod': 'PA_5841', 'kural_no': '5841', 'yon': 'both', 'giris_tipi': 'limit', 'gecerlilik': 1, 'stil': 'trend_takip', 'max_birim': 1}
def sinyal(df):
    s = bos_sinyal(df)
    n = len(df); o, h, l, c = df.o, df.h, df.l, df.c
    hv, lv, cv = h.values, l.values, c.values
    a = atr(df, 14)
    with _np.errstate(all='ignore'):
        ph, pl = _pv(df, 5); x = _np.arange(n); ad = _atrd(df)
        q1 = _nth(pl, 5, n, 2); q2 = _nth(pl, 5, n, 1)
        TU = _np.where(_gv(lv, q2) > _gv(lv, q1), _ln(lv, q1, q2, x), _np.nan); TU1 = _np.where(_gv(lv, q2) > _gv(lv, q1), _ln(lv, q1, q2, x + 1), _np.nan)
        p1 = _nth(ph, 5, n, 2); p2 = _nth(ph, 5, n, 1)
        TD = _np.where(_gv(hv, p2) < _gv(hv, p1), _ln(hv, p1, p2, x), _np.nan); TD1 = _np.where(_gv(hv, p2) < _gv(hv, p1), _ln(hv, p1, p2, x + 1), _np.nan)
        s["long"] = _B((cv > TU) & ~_np.isnan(TU1) & ~_np.isnan(ad)); s["short"] = _B((cv < TD) & ~_np.isnan(TD1) & ~_np.isnan(ad))
        el = TU1 + 0.1 * a.values; es = TD1 - 0.1 * a.values
        s["seviye_long"] = el; s["seviye_short"] = es
        _SL(s, 1, el, TU1 - 0.25 * ad); _SL(s, -1, es, TD1 + 0.25 * ad)
    return s
