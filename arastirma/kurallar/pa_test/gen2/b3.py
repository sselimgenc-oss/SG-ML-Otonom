from b2 import B, EX
B["12957"] = r'''
from numpy.lib.stride_tricks import sliding_window_view
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); N = len(df); c = df.c
    hv = df.h.values; lv = df.l.values; t = np.arange(N)
    if N < 25: return s
    w = sliding_window_view(hv, 20)               # w[i] = h[i..i+19]
    am = 19 - np.argmax(w[:, ::-1], axis=1)       # penceredeki en son maksimumun yeri
    iB = np.full(N, -1); iB[20:] = np.arange(N - 20) + am[:N - 20]   # t icin pencere t-20..t-1
    B_ = _al(hv, iB); A_ = _al(df.l.rolling(21).min().values, iB)
    P = np.full(N, np.inf)
    for d in range(0, 21):
        ld = np.r_[np.full(d, np.inf), lv[:N - d]]
        P = np.where((iB >= 0) & (t - d > iB), np.minimum(P, ld), P)
    with np.errstate(all="ignore"):
        r = (B_ - P) / (B_ - A_)
        sig = (iB >= 0) & (iB <= t - 2) & (r >= 0.382) & (r <= 0.5) & (c.values > df.h.shift(1).values)
    s["long"] = _b(sig)
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    return s
'''
B["13657"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c; N = len(df)
    sh, kh, sl, kl = _swings(df, 5); h = df.h.values; t = np.arange(N)
    iL = _son(sl, kl, 1); Ls = _al(df.l.values, iL)
    if len(sh) == 0: return s
    p = np.searchsorted(sh, iL, "left") - 1
    Hs = np.where((iL >= 0) & (p >= 0), h[sh[np.clip(p, 0, None)]], np.nan)
    F = pd.Series(Ls + 0.25 * (Hs - Ls), index=df.index)
    filt = (ema(c, 20) < sma(c, 50)) & (rsi(c, 14) < 50)
    s["short"] = _b((df.h < F) & (df.h.shift(1) >= F) & (t > iL) & filt)
    s["stop_short"] = c + 1.5 * a; s["hedef_short"] = c - 3 * a
    return s
'''
B["PA-SDR-06"] = r'''
def _uzun(df):
    N = len(df); h = df.h.values; c = df.c.values; t = np.arange(N); at = atr(df, 14).values
    sl, kl = _swings(df, 5)[2:]
    a1, b1, ya, yb = _cizgi(df, sl, kl, False)
    Y = _dogru(a1, b1, ya, yb, t); Y1 = _dogru(a1, b1, ya, yb, t - 1)
    c1 = np.r_[np.nan, c[:-1]]; at1 = np.r_[np.nan, at[:-1]]
    with np.errstate(invalid="ignore"):
        sig = (yb > ya) & (np.abs(c - Y) <= 0.2 * at) & (np.abs(c1 - Y1) > 0.2 * at1)
    stop = Y - 0.3 * at
    cik = np.zeros(N, bool)
    for tt in np.flatnonzero(sig):
        a_, b_ = a1[tt], b1[tt]; m = a_ + int(np.argmax(h[a_:b_ + 1])); sg = (yb[tt] - ya[tt]) / (b_ - a_)
        off = h[m] - (ya[tt] + sg * (m - a_))
        xs = np.arange(tt + 1, min(N, tt + 1001))
        hit = np.flatnonzero(h[xs] >= ya[tt] + sg * (xs - a_) + off)   # karsi kanal cizgisi (sinyalde dondurulmus)
        if len(hit): cik[xs[hit[0]]] = True
    return dict(sig=sig, stop=stop, cik=cik)
def sinyal(df):
    s = bos_sinyal(df)
    return _yaz(s, _uzun(df), _uzun(_ayna(df)))
'''
EX["PA-TRD-04"] = {"max_birim": 1}
B["PA-TRD-04"] = r'''
def _uzun(df, tik):
    N = len(df); h = df.h.values; l = df.l.values; a = atr(df, 14).values
    BH = df.h.rolling(10).max().values; BL = df.l.rolling(10).min().values
    sm = sma(df.c, 20).values; sm10 = np.r_[np.full(10, np.nan), sm[:-10]]
    with np.errstate(invalid="ignore"):
        sig = ((BH - BL) <= 3 * a) & (sm > sm10) & (np.abs(sm - BL) <= 0.5 * a)
    sev = BH + tik; stop = BL - a
    # 3*ATR iz suren stop simulasyonu (motor yalniz sabit baslangic stopunu bilir): temas olan barin kapanisinda cik
    cik = np.zeros(N, bool); pos = False
    for t in range(1, N):
        if not pos:
            if sig[t - 1] and h[t] >= sev[t - 1]:
                stp = stop[t - 1]; hm = h[t]
                if l[t] <= stp: continue
                if l[t] <= hm - 3 * a[t]: cik[t] = True; continue
                pos = True
        else:
            hm = max(hm, h[t])
            if l[t] <= stp: pos = False; continue
            if l[t] <= hm - 3 * a[t]: cik[t] = True; pos = False
    return dict(sig=sig, sev=sev, stop=stop, hed=None, cik=cik)
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df)
    return _yaz(s, _uzun(df, tik), _uzun(_ayna(df), tik))
'''
ZZ = r'''
def _zigzag(df, n):
    """Zigzag: onayli SH/SL sirasi; ardisik ayni tur swingden daha uc olan tutulur. Z[t, -6:] = t anindaki son 6 donus indeksi (eskiden yeniye)."""
    N = len(df); sh, kh, sl, kl = _swings(df, n)
    ev = sorted([(i + n, i, 1) for i in sh] + [(i + n, i, -1) for i in sl])
    if not ev: return np.full((N, 6), -1), np.zeros(N, int)
    h = df.h.values; l = df.l.values; pts = []
    snaps = np.full((len(ev), 6), -1); typ = np.zeros(len(ev), int); conf = np.array([e[0] for e in ev])
    for j, (cf, i, ty) in enumerate(ev):
        if pts and pts[-1][1] == ty:
            if (ty == 1 and h[i] > h[pts[-1][0]]) or (ty == -1 and l[i] < l[pts[-1][0]]): pts[-1] = (i, ty)
        else: pts.append((i, ty))
        for q, (ii, _) in enumerate(reversed(pts[-6:])): snaps[j, 5 - q] = ii
        typ[j] = pts[-1][1]
    jj = np.searchsorted(conf, np.arange(N), "right") - 1; jc = np.clip(jj, 0, None)
    return np.where(jj[:, None] >= 0, snaps[jc], -1), np.where(jj >= 0, typ[jc], 0)
'''
EX["3748"] = {"max_birim": 1}
B["3748"] = ZZ + r'''
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df); N = len(df)
    h = df.h.values; l = df.l.values; c = df.c.values
    Z, tp = _zigzag(df, 3)
    Hm1, H0, L0, H1, L1 = Z[:, 0], Z[:, 2], Z[:, 3], Z[:, 4], Z[:, 5]
    with np.errstate(invalid="ignore"):
        c0 = (tp == -1) & (Z.min(axis=1) >= 0) & (_al(h, H0) < _al(h, Hm1)) & (_al(h, H1) > _al(h, H0)) & (_al(l, L1) > _al(l, L0))
    rm = np.full(N, np.nan); prev = -2; cur = np.nan
    for t in range(N):
        L = L1[t]
        if L < 0: continue
        if L != prev: cur = l[L:t + 1].min(); prev = L
        else: cur = min(cur, l[t])
        rm[t] = cur
    with np.errstate(invalid="ignore"):
        sig = c0 & (c <= _al(h, H1)) & (rm >= _al(l, L1))
    sev = _al(h, H1) + tik; stop0 = _al(l, L1) - tik
    s["long"] = sig; s["seviye_long"] = sev; s["stop_long"] = stop0
    # iz suren stop simulasyonu: giristen sonra onaylanan her yeni SL(3) daha yuksekse stop = dip - 1 tik;
    # stop temasi olan barin kapanisinda cik_long
    sl, kl = _swings(df, 3)[2:]
    cik = np.zeros(N, bool); pos = False
    for t in range(1, N):
        if not pos:
            if sig[t - 1] and h[t] >= sev[t - 1]:
                stp = stop0[t - 1]
                if l[t] <= stp: continue
                pos = True
        else:
            if l[t] <= stp: cik[t] = True; pos = False; continue
            if kl[t] > kl[t - 1]:
                nv = l[sl[kl[t] - 1]] - tik
                if nv > stp: stp = nv
    s["cik_long"] = cik
    return s
'''
B["15180"] = ZZ + r'''
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df); a = atr(df, 14); N = len(df)
    h = df.h.values; l = df.l.values; c = df.c.values
    Z, tp = _zigzag(df, 3)
    P1, P2, P3, RH = Z[:, 2], Z[:, 3], Z[:, 4], Z[:, 5]
    rm = np.full(N, np.nan); prev = -2; cur = np.nan
    for t in range(N):
        L = RH[t]
        if L < 0: continue
        if L != prev: cur = h[L:t + 1].max(); prev = L
        else: cur = max(cur, h[t])
        rm[t] = cur
    with np.errstate(invalid="ignore"):
        sig = (tp == -1) & (Z[:, 2:].min(axis=1) >= 0) & (_al(h, P3) < _al(h, P1)) & (_al(l, RH) < _al(l, P2)) & (c > _al(l, RH)) & (rm < _al(h, P3))
    sev = _al(l, RH) - tik
    s["short"] = sig; s["seviye_short"] = sev; s["stop_short"] = sev + 1.5 * a; s["hedef_short"] = sev - 3 * a
    return s
'''
B["3767"] = r'''
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df); N = len(df); c = df.c.values; l = df.l.values; t = np.arange(N)
    sl, kl = _swings(df, 5)[2:]
    a1, b1, ya, yb = _cizgi(df, sl, kl, False)
    Y = _dogru(a1, b1, ya, yb, t); Y1 = _dogru(a1, b1, ya, yb, t - 1); c1 = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        brk = (yb > ya) & (c < Y) & (c1 >= Y1)
    sig = np.zeros(N, bool); stop = np.full(N, np.nan); hed = np.full(N, np.nan); seen = set()
    for b in np.flatnonzero(brk):
        key = (a1[b], b1[b])
        if key in seen: continue
        seen.add(key)
        sg = (yb[b] - ya[b]) / (b1[b] - a1[b])
        for tt in range(b + 1, min(b + 3, N - 1) + 1):
            if c[tt] > ya[b] + sg * (tt - a1[b]):
                sig[tt] = True; stop[tt] = l[b:tt + 1].min() - tik; hed[tt] = Y[b] * 1.17; break
    s["long"] = sig; s["stop_long"] = stop; s["hedef_long"] = hed
    return s
'''
B["5831"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); N = len(df); t = np.arange(N)
    sl, kl = _swings(df, 5)[2:]
    a1, b1, ya, yb = _cizgi(df, sl, kl, False)
    lv = _dogru(a1, b1, ya, yb, t + 1) + 0.1 * a.values
    with np.errstate(invalid="ignore"):
        s["long"] = _b((yb > ya) & (df.c.values > lv))
    s["seviye_long"] = lv; s["stop_long"] = lv - 1.5 * a; s["hedef_long"] = lv + 3 * a
    return s
'''
B["14580"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14).values; N = len(df); t = np.arange(N); c = df.c.values
    sh, kh, sl, kl = _swings(df, 5)
    a1, b1, ya, yb = _cizgi(df, sl, kl, False); lvL = _dogru(a1, b1, ya, yb, t + 1) + 0.1 * a
    a2, b2, ha, hb = _cizgi(df, sh, kh, True); lvS = _dogru(a2, b2, ha, hb, t + 1) - 0.1 * a
    with np.errstate(invalid="ignore"):
        s["long"] = _b((yb > ya) & (c > lvL)); s["short"] = _b((hb < ha) & (c < lvS))
    s["seviye_long"] = lvL; s["stop_long"] = lvL - a; s["hedef_long"] = lvL + 2 * a
    s["seviye_short"] = lvS; s["stop_short"] = lvS + a; s["hedef_short"] = lvS - 2 * a
    return s
'''
