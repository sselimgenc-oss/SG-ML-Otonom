"""The Ultimate Bitcoin and Ethereum Trading Strategy, With Detailed Technical Analysis And Price Action for Beginners and Dummies s.19 — Önceki günün VAH'ı üzerinde kırılma ve kabul, 30 dakikalık stop avı, VWAP'ın geri kazanılması (örnek işlem anlatımı).
Fable ekleri: VAH calculation: 70% value area of the previous UTC day's volume profile, built from 15m bars; 'kabul': 2 consecutive closes above VAH; VWAP: session VWAP anchored at 00:00 UTC; close must be above it; stop run / O-U FTR structure: not coded; stop/target: stop 1.5*ATR14 (ATR of signal bar t), target 2R"""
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
META = {'kod': 'PA_13117', 'kural_no': '13117', 'yon': 'long', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'breakout', 'tf': ['15m', '1h']}
def sinyal(df):
    s = bos_sinyal(df)
    n = len(df); o, h, l, c = df.o, df.h, df.l, df.c
    hv, lv, cv = h.values, l.values, c.values
    a = atr(df, 14)
    with _np.errstate(all='ignore'):
        dt = df.index[1] - df.index[0]
        if dt in (_pd.Timedelta("15min"), _pd.Timedelta("1h")):
            day = df.index.floor("1D").values
            ud, st = _np.unique(day, return_index=True); en = _np.r_[st[1:], n]
            tp = ((h + l + c) / 3).values; vol = df.v.values
            vah = _np.full(len(ud), _np.nan)
            for k in range(len(ud)):
                a0, b0 = st[k], en[k]; lo = lv[a0:b0].min(); hi = hv[a0:b0].max()
                if not hi > lo: continue
                bi = _np.clip(_np.floor((tp[a0:b0] - lo) / (hi - lo) * 100), 0, 99).astype(int)
                prof = _np.bincount(bi, weights=vol[a0:b0], minlength=100)
                tot = prof.sum()
                if tot <= 0: continue
                poc = int(_np.argmax(prof)); ia = ib = poc; acc = prof[poc]
                while acc < 0.7 * tot:
                    up = prof[ib + 1] if ib < 99 else -1.0; dn_ = prof[ia - 1] if ia > 0 else -1.0
                    if up >= dn_: ib += 1; acc += prof[ib]
                    else: ia -= 1; acc += prof[ia]
                vah[k] = lo + (ib + 1) * (hi - lo) / 100
            dix = _np.searchsorted(ud, day)
            VAH = _np.where(dix >= 1, vah[_np.clip(dix - 1, 0, None)], _np.nan)
            dser = _pd.Series(day, index=df.index)
            vw = (_pd.Series(tp * vol, index=df.index).groupby(dser).cumsum() / _pd.Series(vol, index=df.index).groupby(dser).cumsum()).values
            same = _np.r_[False, day[1:] == day[:-1]]
            c1 = _np.r_[_np.nan, cv[:-1]]; c2 = _np.r_[_np.nan, _np.nan, cv[:-2]]
            s["long"] = _B((cv > VAH) & (c1 > VAH) & (c2 <= VAH) & (cv > vw) & same)
            _SL(s, 1, c, c - 1.5 * a)
    return s
