"""katalog: Seviye + tetikleyici mum birleşimi (konfluens, MAEE) s.10b-K21 s.1918–2005; 12a-K1,K7,K8 s.255–258,806–1019; 02a-K4,K11 s.249–305; 31b-K6 s.6009–6033. — Yapı filtresi + değer alanı (S/R, MA veya fib) + tetikleyici mum birlikte olduğunda tetikleyici mumun ucu dışına stop emriyle girilir; stop değer alanı dışı − 1 ATR, hedef yakın swing.
Fable ekleri: structure filter (PA-YAP-02 reference): higher highs + higher lows of 5-bar pivots (mirror for short); definition of swing high/low: 5-bar fractal pivot (N=5 bars each side), usable only after confirmation at p+5; value area: zone between EMA20 and EMA50; trigger candle (PA-MUM-01..04 reference): engulfing or pin bar (wick >= 2x body, opposite wick <= body); confluence requirement: all 3 components required; 'just above/below' buffer: 1 tick (exchange tickSize); target: nearest swing (last confirmed pivot), fallback 2R; no partial exit; order lifetime: 1 bar"""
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
META = {'kod': 'PA_PA-TRD-05', 'kural_no': 'PA-TRD-05', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'pullback'}
def sinyal(df):
    s = bos_sinyal(df)
    n = len(df); o, h, l, c = df.o, df.h, df.l, df.c
    hv, lv, cv = h.values, l.values, c.values
    a = atr(df, 14)
    with _np.errstate(all='ignore'):
        e20 = ema(c, 20); e50 = ema(c, 50); tk = _tick(df)
        ph, pl = _pv(df, 5)
        H1 = _nth(ph, 5, n, 1); H2 = _nth(ph, 5, n, 2); L1 = _nth(pl, 5, n, 1); L2 = _nth(pl, 5, n, 2)
        vH1 = _gv(hv, H1); vH2 = _gv(hv, H2); vL1 = _gv(lv, L1); vL2 = _gv(lv, L2)
        st_up = (vH1 > vH2) & (vL1 > vL2); st_dn = (vH1 < vH2) & (vL1 < vL2)
        va_up = (e20 > e50) & (l <= e20) & (c > e50); va_dn = (e20 < e50) & (h >= e20) & (c < e50)
        body = (c - o).abs(); lo_b = df[["o", "c"]].min(axis=1); hi_b = df[["o", "c"]].max(axis=1)
        eng_b = (c.shift(1) < o.shift(1)) & (c > o) & (o <= c.shift(1)) & (c >= o.shift(1))
        pin_b = ((lo_b - l) >= 2 * body) & ((h - hi_b) <= body) & (h > l)
        eng_s = (c.shift(1) > o.shift(1)) & (c < o) & (o >= c.shift(1)) & (c <= o.shift(1))
        pin_s = ((h - hi_b) >= 2 * body) & ((lo_b - l) <= body) & (h > l)
        s["long"] = _B(st_up & va_up & (eng_b | pin_b)); s["short"] = _B(st_dn & va_dn & (eng_s | pin_s))
        el = h + tk; es = l - tk
        s["seviye_long"] = el; s["seviye_short"] = es
        stl = _np.minimum(l, e50) - a; sts = _np.maximum(h, e50) + a
        _SL(s, 1, el, stl, _np.where(vH1 > el, vH1, el + 2 * (el - stl)))
        _SL(s, -1, es, sts, _np.where(vL1 < es, vL1, es - 2 * (sts - es)))
    return s
