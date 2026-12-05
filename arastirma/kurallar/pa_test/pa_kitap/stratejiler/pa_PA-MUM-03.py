"""katalog: Delici, kara bulut örtüsü, cımbız tepe/dip s.10b-K5–K8 s.1243–1444. — Delici / cımbız dibi (short: kara bulut / cımbız tepe) sonrası sinyal barının ucunun bir tik ötesine stop emri; stop 1 ATR, hedef swing.
Fable ekleri: 'trend sonu' context: pattern extreme is the lowest low (highest high) of the last 10 bars; stop reference: pattern extreme -/+ 1 ATR; target: last confirmed 5-bar swing, fallback 2R; order lifetime: 1 bar; extra confirmation (PA-MUM-06): not applied"""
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
META = {'kod': 'PA_PA-MUM-03', 'kural_no': 'PA-MUM-03', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'trend_takip'}
def sinyal(df):
    s = bos_sinyal(df)
    n = len(df); o, h, l, c = df.o, df.h, df.l, df.c
    hv, lv, cv = h.values, l.values, c.values
    a = atr(df, 14)
    with _np.errstate(all='ignore'):
        tk = _tick(df); ph, pl = _pv(df, 5)
        vH1 = _gv(hv, _nth(ph, 5, n, 1)); vL1 = _gv(lv, _nth(pl, 5, n, 1))
        mn2 = _np.minimum(l, l.shift(1)); mx2 = _np.maximum(h, h.shift(1))
        ctx_l = mn2 == l.rolling(10, min_periods=10).min(); ctx_s = mx2 == h.rolling(10, min_periods=10).max()
        A = (c.shift(1) < o.shift(1)) & (c > o) & (c > (o.shift(1) + c.shift(1)) / 2) & (c < o.shift(1))
        Bp = ((l - l.shift(1)).abs() <= 0.10 * a) & (c > c.shift(1)) & (c > o)
        As = (c.shift(1) > o.shift(1)) & (c < o) & (c < (o.shift(1) + c.shift(1)) / 2) & (c > o.shift(1))
        Bs = ((h - h.shift(1)).abs() <= 0.10 * a) & (c < c.shift(1)) & (c < o)
        s["long"] = _B(ctx_l & (A | Bp)); s["short"] = _B(ctx_s & (As | Bs))
        el = h + tk; es = l - tk
        s["seviye_long"] = el; s["seviye_short"] = es
        stl = mn2 - a; sts = mx2 + a
        _SL(s, 1, el, stl, _np.where(vH1 > el, vH1, el + 2 * (el - stl)))
        _SL(s, -1, es, sts, _np.where(vL1 < es, vL1, es - 2 * (sts - es)))
    return s
