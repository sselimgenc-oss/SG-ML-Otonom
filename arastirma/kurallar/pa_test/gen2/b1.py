B = {}
EX = {}   # kural_no -> extra META dict literal text

B["3042"] = r'''
def sinyal(df):
    s = bos_sinyal(df); N = 40
    mx = df.c.shift(1).rolling(N, min_periods=N).max(); mn = df.c.shift(1).rolling(N, min_periods=N).min()
    s["long"] = _b(df.c > mx); s["short"] = _b(df.c < mn)
    s["cik_long"] = s["short"]; s["cik_short"] = s["long"]
    return s
'''
B["9554"] = B["3042"].replace("N = 40", "N = 5")

B["16060"] = r'''
def sinyal(df):
    s = bos_sinyal(df); cm = camarilla(df)
    s["short"] = _b((df.h >= cm.H3) & (df.c < cm.H3))
    s["stop_short"] = cm.H4; s["hedef_short"] = cm.L3
    return s
'''
B["16061"] = r'''
def sinyal(df):
    s = bos_sinyal(df); cm = camarilla(df)
    s["long"] = _b((df.l <= cm.L3) & (df.c > cm.L3))
    s["stop_long"] = cm.L4; s["hedef_long"] = cm.H3
    return s
'''
B["7056"] = r'''
def sinyal(df):
    s = bos_sinyal(df); c = df.c; N = 12
    s["long"] = _b((c > c.shift(N)) & (c.shift(1) <= c.shift(N + 1)))
    s["short"] = _b((c < c.shift(N)) & (c.shift(1) >= c.shift(N + 1)))
    s["cik_long"] = s["short"]; s["cik_short"] = s["long"]
    return s
'''
B["PA-SDR-08"] = r'''
def _uzun(df, tik, Tk):
    o = df.o.values; h = df.h.values; l = df.l.values; c = df.c.values; N = len(df)
    a = atr(df, 14).values
    mn3 = pd.Series(np.minimum(o, c)).rolling(3).min().values
    lmax3 = df.l.rolling(3).max().values; lmin3 = df.l.rolling(3).min().values
    rng = (df.h.rolling(10).max() - df.l.rolling(10).min()).values
    with np.errstate(invalid="ignore"):
        ok = ((mn3 - lmax3) >= Tk * a) & (rng > 3 * a)
    zones = []; sig = np.zeros(N, bool)
    for t in range(N):
        if zones:
            keep = []
            for (k, zl, zh) in zones:
                if c[t] < zl: continue
                if c[t] > o[t] and l[t] <= zh and h[t] >= zl and c[t] > zh:
                    sig[t] = True; continue
                if t - k >= 20: continue
                keep.append((k, zl, zh))
            zones = keep
        if ok[t]: zones.append((t, lmin3[t], mn3[t]))
    sev = h + tik; stop = l - tik
    return dict(sig=sig, sev=sev, stop=stop, hed=sev + 2 * (sev - stop))
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df)
    Tk = 0.10 if (df.index[1] - df.index[0]) <= pd.Timedelta("15min") else 0.20
    return _yaz(s, _uzun(df, tik, Tk), _uzun(_ayna(df), tik, Tk))
'''
B["PA-KIR-07"] = r'''
def _uzun(df, tik):
    N = len(df); h = df.h.values; l = df.l.values; c = df.c.values; a = atr(df, 14).values
    sh, kh, sl, kl = _swings(df, 3)
    pole = h - df.l.rolling(21).min().values
    sig = np.zeros(N, bool); sev = np.full(N, np.nan); stp = sev.copy(); hed = sev.copy()
    def dg(P, x): return P[2] + (P[3] - P[2]) / (P[1] - P[0]) * (x - P[0])
    pats = []
    for t in range(N):
        yeni = []
        for p in pats:
            A = p["A"]
            if p["st"] == 0:
                if t - A > 40 or l[A:t + 1].min() <= h[A] - 0.5 * p["pole"]: continue
                i0 = np.searchsorted(sh, A); j0 = np.searchsorted(sl, A, "right")
                if kh[t] - i0 >= 2 and kl[t] - j0 >= 2:
                    a1, b1 = sh[kh[t] - 2], sh[kh[t] - 1]; a2, b2 = sl[kl[t] - 2], sl[kl[t] - 1]
                    U = (a1, b1, h[a1], h[b1]); Lw = (a2, b2, l[a2], l[b2])
                    if c[t] > dg(U, t) and c[t - 1] <= dg(U, t - 1):
                        p["st"] = 1; p["b"] = t; p["U"] = U; p["L"] = Lw
                        p["rng"] = h[A:t + 1].max() - l[A:t + 1].min()
                yeni.append(p)
            else:
                if t - p["b"] > 10: continue
                Ut = dg(p["U"], t); Lt = dg(p["L"], t)
                if c[t] < Lt: continue
                if l[t] <= Ut + 0.2 * a[t] and c[t] > Ut:
                    sig[t] = True; sev[t] = h[t] + 0.1 * a[t]; stp[t] = l[A:t + 1].min() - 0.2 * a[t]
                    hed[t] = sev[t] + p["rng"]; continue
                yeni.append(p)
        pats = yeni
        if t > 0 and kh[t] > kh[t - 1]:
            A = sh[kh[t] - 1]
            if A >= 20 and pole[A] >= 3 * a[A]: pats.append({"A": A, "st": 0, "pole": pole[A]})
    return dict(sig=sig, sev=sev, stop=stp, hed=hed)
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df)
    return _yaz(s, _uzun(df, tik), _uzun(_ayna(df), tik))
'''
B["16056"] = r'''
def sinyal(df):
    s = bos_sinyal(df); P = klasik_pivot(df).P; c = df.c; a = atr(df, 14)
    day = pd.Series(df.index.floor("1D"), index=df.index); same = (day == day.shift(1))
    cl = c > P; cs = c < P
    s["long"] = _b(cl & ~(same & cl.shift(1, fill_value=False)))
    s["short"] = _b(cs & ~(same & cs.shift(1, fill_value=False)))
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    s["stop_short"] = c + 1.5 * a; s["hedef_short"] = c - 3 * a
    return s
'''
B["14941"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); r = df.h - df.l
    Lv = df.h.shift(1).rolling(20, min_periods=20).max()
    cond = (r >= 2 * r.shift(1)) & (df.c > Lv) & ((df.h - Lv) >= 0.5 * r)
    s["long"] = _b(cond)
    s["stop_long"] = df.c - 1.5 * a; s["hedef_long"] = df.c + 3 * a
    lvf = Lv.where(cond).ffill()   # giris anindaki Lv sabit (son sinyal barinin Lv'si)
    s["cik_long"] = _b(df.c < lvf)
    return s
'''
B["1605"] = r'''
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df); a = atr(df, 14)
    ax = adx(df, 14)[0]; lv = ll(df.l, 20) - tik
    s["short"] = _b(ax < 20)
    s["seviye_short"] = lv; s["stop_short"] = lv + 1.5 * a; s["hedef_short"] = lv - 3 * a
    return s
'''
B["2120"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); hi, lo = donchian(df, 20); c = df.c
    s["long"] = _b(c > hi); s["short"] = _b(c < lo)
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    s["stop_short"] = c + 1.5 * a; s["hedef_short"] = c - 3 * a
    return s
'''
B["2393"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c
    sh, kh, sl, kl = _swings(df, 5)
    R = pd.Series(_al(df.h.values, _son(sh, kh, 1)), index=df.index); Sup = pd.Series(_al(df.l.values, _son(sl, kl, 1)), index=df.index)
    s["long"] = _b((c > R) & (c.shift(1) <= R)); s["short"] = _b((c < Sup) & (c.shift(1) >= Sup))
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    s["stop_short"] = c + 1.5 * a; s["hedef_short"] = c - 3 * a
    return s
'''
B["3115"] = r'''
from numba import njit
@njit(cache=False)
def _bs(c, cap):
    n = len(c); out = np.zeros(n)
    for t in range(n):
        ku = 0; j = t - 1
        while j >= 0 and ku < cap and c[j] < c[t]:
            ku += 1; j -= 1
        kd = 0; j = t - 1
        while j >= 0 and kd < cap and c[j] > c[t]:
            kd += 1; j -= 1
        if ku > 0: out[t] = ku
        elif kd > 0: out[t] = -kd
    return out
def sinyal(df):
    s = bos_sinyal(df)
    bs = pd.Series(_bs(df.c.values.astype(np.float64), 250), index=df.index)
    s["long"] = _b((bs > 20) & (bs > bs.shift(1).rolling(40, min_periods=40).max()))
    s["short"] = _b((bs < -20) & (bs < bs.shift(1).rolling(40, min_periods=40).min()))
    s["cik_long"] = s["short"]; s["cik_short"] = s["long"]
    return s
'''
B["15764"] = r'''
def _uzun(df):
    N = len(df); h = df.h.values; c = df.c.values; a = atr(df, 14).values
    sh, kh, sl, kl = _swings(df, 3)
    R = _al(h, _son(sh, kh, 1))
    sig = np.zeros(N, bool); hed = np.full(N, np.nan)
    for t in range(N):
        if not (c[t] < R[t]) or np.isnan(a[t]): continue
        lo = np.searchsorted(sh, t - 200, "left"); cand = h[sh[lo:kh[t]]]
        cand = np.sort(cand[cand > R[t]])[:2]
        for x in cand:
            if (x - R[t]) >= 2 * a[t]:
                hed[t] = x; sig[t] = True; break
    return dict(sig=sig, sev=R, stop=R - a, hed=hed)
def sinyal(df):
    s = bos_sinyal(df)
    return _yaz(s, _uzun(df), _uzun(_ayna(df)))
'''
B["15917"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c; a1 = a.shift(1)
    sh, kh, sl, kl = _swings(df, 5)
    R = pd.Series(_al(df.h.values, _son(sh, kh, 1)), index=df.index); Sup = pd.Series(_al(df.l.values, _son(sl, kl, 1)), index=df.index)
    s["long"] = _b((df.l <= Sup + 0.25 * a) & (c > Sup) & (df.l.shift(1) > Sup + 0.25 * a1))
    s["short"] = _b((df.h >= R - 0.25 * a) & (c < R) & (df.h.shift(1) < R - 0.25 * a1))
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    s["stop_short"] = c + 1.5 * a; s["hedef_short"] = c - 3 * a
    return s
'''
B["4140"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c; N = len(df)
    sh, kh, sl, kl = _swings(df, 5); lv = df.l.values; av = a.values
    Sup = np.full(N, np.nan)
    for t in range(N):
        k = kl[t]
        if k < 2 or np.isnan(av[t]): continue
        s1 = sl[k - 1]
        if s1 < t - 100: continue
        j = k - 2
        while j >= 0 and sl[j] >= t - 100:
            if abs(lv[s1] - lv[sl[j]]) <= 0.5 * av[t]:
                Sup[t] = min(lv[s1], lv[sl[j]]); break
            j -= 1
    Sup = pd.Series(Sup, index=df.index); m = sma(c, 20)
    s["long"] = _b((df.l <= Sup + 0.25 * a) & (c > Sup) & (df.l.shift(1) > Sup + 0.25 * a.shift(1)) & (c < m))
    s["stop_long"] = c - 1.5 * a
    s["cik_long"] = _b(c >= m)
    return s
'''
B["17114"] = r'''
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df); N = len(df); c = df.c.values; t = np.arange(N)
    sh, kh, sl, kl = _swings(df, 5)
    a1, b1, ya1, yb1 = _cizgi(df, sh, kh, True); a2, b2, ya2, yb2 = _cizgi(df, sl, kl, False)
    U = _dogru(a1, b1, ya1, yb1, t); U1 = _dogru(a1, b1, ya1, yb1, t - 1); Lw = _dogru(a2, b2, ya2, yb2, t)
    c1 = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        s["long"] = _b((U > Lw) & (c > U) & (c1 <= U1))
    stop = Lw - tik
    s["stop_long"] = stop; s["hedef_long"] = c + 2 * (c - stop)
    return s
'''
B["4553"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14)
    pdl = gunluk(df).l.shift(-1)   # t+1 barinin ait oldugu UTC gunun onceki gun low'u
    s["long"] = _b(df.c < pdl)
    s["seviye_long"] = pdl; s["stop_long"] = pdl - 1.5 * a; s["hedef_long"] = pdl + 3 * a
    return s
'''
B["12471"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c; a1 = a.shift(1)
    sh, kh, sl, kl = _swings(df, 5)
    R = pd.Series(_al(df.h.values, _son(sh, kh, 1)), index=df.index); Sup = pd.Series(_al(df.l.values, _son(sl, kl, 1)), index=df.index)
    A = (df.h >= R - 0.25 * a) & (c < R) & (df.h.shift(1) < R - 0.25 * a1)
    B_ = (c < Sup) & (c.shift(1) >= Sup)
    s["short"] = _b(A | B_)
    s["stop_short"] = c + 1.5 * a; s["hedef_short"] = c - 3 * a
    return s
'''
B["12956"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c
    s["long"] = _b(c > c.shift(1).rolling(4, min_periods=4).max())
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    return s
'''
B["5119"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c
    p = gunluk(df); P = (p.h + p.l + p.c) / 3; BC = (p.h + p.l) / 2; TC = 2 * P - BC
    UST = np.maximum(TC, BC); ALT = np.minimum(TC, BC)
    day = pd.Series(df.index.floor("1D"), index=df.index); same = (day == day.shift(1))
    ref = pd.Series(np.where(same, c.shift(1), df.o), index=df.index)
    s["long"] = _b((c > UST) & (ref <= UST)); s["short"] = _b((c < ALT) & (ref >= ALT))
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    s["stop_short"] = c + 1.5 * a; s["hedef_short"] = c - 3 * a
    return s
'''
B["5861"] = r'''
def _uzun(df):
    N = len(df); h = df.h.values; c = df.c.values; a = atr(df, 14).values; t = np.arange(N)
    sh, kh, sl, kl = _swings(df, 5)
    a1, b1, ya, yb = _cizgi(df, sh, kh, True)
    D = _dogru(a1, b1, ya, yb, t); D1 = _dogru(a1, b1, ya, yb, t - 1); c1 = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        sig = (yb < ya) & (c > D) & (c1 <= D1)
    sev = h + 0.1 * a; stop = sev - 1.5 * a; hed = sev + 2 * (sev - stop)
    for i in np.flatnonzero(sig):
        lo = np.searchsorted(sh, i - 200, "left"); v = h[sh[lo:kh[i]]]; v = v[v > sev[i]]
        if len(v): hed[i] = v.min()
    return dict(sig=sig, sev=sev, stop=stop, hed=hed)
def sinyal(df):
    s = bos_sinyal(df)
    return _yaz(s, _uzun(df), _uzun(_ayna(df)))
'''
