from b1 import B, EX
EX["6981"] = {"max_birim": 1}
B["6981"] = r'''
def sinyal(df):
    s = bos_sinyal(df); N = len(df)
    o = df.o.values; h = df.h.values; l = df.l.values; c = df.c.values
    adim = 10.0 ** (np.floor(np.log10(c)) - 1)
    NN = (np.floor(c / adim) + 1) * adim
    s["long"] = np.isfinite(NN)
    s["seviye_long"] = NN; s["stop_long"] = NN - adim
    # iz suren stop: motor yalniz sabit baslangic stopunu bilir; ilerleyen stop burada simule edilir,
    # bar ici temas olan barin kapanisinda cik_long verilir.
    cik = np.zeros(N, bool); pos = False
    for t in range(1, N):
        if not pos:
            lv = NN[t - 1]
            if h[t] >= lv:
                ad = adim[t - 1]; stp = lv - ad; hm = h[t]
                if l[t] <= stp: continue
                pos = True
        else:
            stp = max(stp, np.floor(hm / ad) * ad - ad)
            if l[t] <= stp:
                cik[t] = True; pos = False; continue
            hm = max(hm, h[t])
    s["cik_long"] = cik
    return s
'''
B["13596"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c
    RH, RL = donchian(df, 20); ok = adx(df, 14)[0].shift(1) < 20
    s["long"] = _b(ok & (c > RH)); s["short"] = _b(ok & (c < RL))
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + (RH - RL)
    s["stop_short"] = c + 1.5 * a; s["hedef_short"] = c - (RH - RL)
    return s
'''
B["13701"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); N = len(df); c = df.c.values; t = np.arange(N)
    sh, kh, sl, kl = _swings(df, 5)
    a1, b1, ya, yb = _cizgi(df, sl, kl, False)
    Y = _dogru(a1, b1, ya, yb, t); Y1 = _dogru(a1, b1, ya, yb, t - 1); c1 = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        s["short"] = _b((yb > ya) & (c < Y) & (c1 >= Y1))
    s["stop_short"] = df.c + 1.5 * a; s["hedef_short"] = df.c - 3 * a
    return s
'''
B["7551"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); N = len(df); c = df.c.values; h = df.h.values; t = np.arange(N)
    sh, kh, sl, kl = _swings(df, 5)
    a1, b1, ya, yb = _cizgi(df, sh, kh, True)
    D = _dogru(a1, b1, ya, yb, t); D1 = _dogru(a1, b1, ya, yb, t - 1); c1 = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        brk = (yb < ya) & (c > D) & (c1 <= D1)
    sh2 = _swings(df, 2)[0]; sig = np.zeros(N, bool)
    for b in np.flatnonzero(brk):
        j = np.searchsorted(sh2, b, "left")
        if j >= len(sh2): continue
        p = sh2[j]; lo = max(p + 2, 1); hi = min(b + 30, N - 1)
        for tt in range(lo, hi + 1):
            if c[tt] > h[p] and c[tt - 1] <= h[p]:
                sig[tt] = True; break
    s["long"] = sig
    s["stop_long"] = df.c - 1.5 * a; s["hedef_long"] = df.c + 3 * a
    return s
'''
EX["8566"] = {"tf": ["15m"]}
B["8566"] = r'''
def sinyal(df):
    s = bos_sinyal(df)
    if len(df) < 2 or (df.index[1] - df.index[0]) != pd.Timedelta("15min"): return s
    idx = df.index if df.index.tz is not None else df.index.tz_localize("UTC")
    loc = idx.tz_convert("Europe/London"); mod = loc.hour * 60 + loc.minute; gun = loc.normalize()
    mA = mod == 4 * 60 + 15; mB = mod == 8 * 60 + 15
    A = pd.Series(df.c.values[mA], index=gun[mA]); A = A[~A.index.duplicated()]
    Bc = pd.Series(df.c.values, index=df.index)
    Aref = pd.Series(A.reindex(gun).values, index=df.index)
    a = atr(df, 14); c = df.c
    mBs = pd.Series(mB, index=df.index)
    s["long"] = _b(mBs & (c < Aref)); s["short"] = _b(mBs & (c > Aref))
    s["stop_long"] = c - 3 * a; s["hedef_long"] = c + 6 * a
    s["stop_short"] = c + 3 * a; s["hedef_short"] = c - 6 * a
    return s
'''
B["9409"] = r'''
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df); a = atr(df, 14)
    sh, kh, sl, kl = _swings(df, 2)
    m = pd.Series(_al(df.l.values, _son(sl, kl, 1)), index=df.index)
    lv = m - tik
    s["short"] = _b(df.c > m)
    s["seviye_short"] = lv; s["stop_short"] = lv + 1.5 * a; s["hedef_short"] = lv - 3 * a
    return s
'''
B["10617"] = r'''
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df); a = atr(df, 14); c = df.c; o = df.o
    sh, kh, sl, kl = _swings(df, 5)
    R = pd.Series(_al(df.h.values, _son(sh, kh, 1)), index=df.index); Sup = pd.Series(_al(df.l.values, _son(sl, kl, 1)), index=df.index)
    s["long"] = _b((c < Sup) & (c.shift(1) >= Sup) & (c < o))
    s["short"] = _b((c > R) & (c.shift(1) <= R) & (c > o))
    sl_ = df.h + tik; ss_ = df.l - tik
    s["seviye_long"] = sl_; s["stop_long"] = sl_ - 1.5 * a; s["hedef_long"] = sl_ + 3 * a
    s["seviye_short"] = ss_; s["stop_short"] = ss_ + 1.5 * a; s["hedef_short"] = ss_ - 3 * a
    return s
'''
B["1294"] = r'''
from ..veri import yukle, SEMBOLLER
def sinyal(df):
    s = bos_sinyal(df)
    if len(df) < 2: return s
    dk = int(round((df.index[1] - df.index[0]).total_seconds() / 60))
    tf = {15: "15m", 60: "1h", 240: "4h", 1440: "1d"}.get(dk)
    if tf is None: return s
    cs = {sem: yukle(sem, tf).c.reindex(df.index) for sem in SEMBOLLER}
    me = None
    for sem in SEMBOLLER:
        d = yukle(sem, tf)
        if len(d) == len(df) and d.index[0] == df.index[0] and d.index[-1] == df.index[-1] and np.array_equal(d.c.values, df.c.values):
            me = sem; break
    if me is None: return s
    M = pd.DataFrame({k: v.shift(1) / v.shift(12) - 1 for k, v in cs.items()})
    ok = M.notna().all(axis=1)
    top = (M.rank(axis=1, ascending=False, method="first")[me] <= 2) & ok
    bot = (M.rank(axis=1, ascending=True, method="first")[me] <= 2) & ok
    s["long"] = _b(top & ~top.shift(1, fill_value=False)); s["short"] = _b(bot & ~bot.shift(1, fill_value=False))
    s["cik_long"] = _b(~top); s["cik_short"] = _b(~bot)
    return s
'''
B["7605"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c
    hi, lo = donchian(df, 20); vo = df.v >= 1.5 * sma(df.v, 20).shift(1)
    s["long"] = _b((c > hi) & vo); s["short"] = _b((c < lo) & vo)
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    s["stop_short"] = c + 1.5 * a; s["hedef_short"] = c - 3 * a
    return s
'''
B["15437"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); o = df.o; c = df.c; h = df.h; l = df.l
    o1 = o.shift(1); c1 = c.shift(1)
    s["long"] = _b((c1 < o1) & (c > o) & (o <= c1) & (c >= o1) & ((c - o) > (o1 - c1)) & (np.minimum(l.shift(1), l) == l.rolling(5).min()))
    s["short"] = _b((c1 > o1) & (c < o) & (o >= c1) & (c <= o1) & ((o - c) > (c1 - o1)) & (np.maximum(h.shift(1), h) == h.rolling(5).max()))
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    s["stop_short"] = c + 1.5 * a; s["hedef_short"] = c - 3 * a
    return s
'''
B["16377"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c
    sh, kh, sl, kl = _swings(df, 5)
    R = pd.Series(_al(df.h.values, _son(sh, kh, 1)), index=df.index)
    s["long"] = _b((c > R) & (c.shift(1) <= R))
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    return s
'''
B["6218"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c
    cond = (c > sma(c, 50)) & (c > sma(c, 150))
    s["long"] = _b(cond & ~cond.shift(1, fill_value=False))
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    return s
'''
B["7549"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); c = df.c; N = len(df); t = np.arange(N)
    sh, kh, sl, kl = _swings(df, 5); h = df.h.values
    i1 = _son(sh, kh, 1); i2 = _son(sh, kh, 2); i3 = _son(sh, kh, 3)
    H = np.vstack([_al(h, i1), _al(h, i2), _al(h, i3)])
    with np.errstate(invalid="ignore"):
        ok = (i3 >= 0) & (i3 >= t - 100) & ((H.max(axis=0) - H.min(axis=0)) <= 0.5 * a.values)
    Lv = pd.Series(np.where(ok, H.max(axis=0), np.nan), index=df.index)
    s["long"] = _b((c > Lv) & (c.shift(1) <= Lv))
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    return s
'''
B["10328"] = r'''
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df); a = atr(df, 14); c = df.c; N = len(df)
    sh, kh, sl, kl = _swings(df, 5)
    if len(sh) == 0 or len(sl) == 0: return s
    iS = _son(sl, kl, 1); Sup = pd.Series(_al(df.l.values, iS), index=df.index)
    ret = (df.l <= Sup + 0.25 * a) & (c > Sup) & ((np.minimum(df.o, c) - df.l) >= 2 * (c - df.o).abs())
    pos = np.minimum(np.searchsorted(sh, iS, "left") - 1, kh - 1)
    SHp = pd.Series(np.where((iS >= 0) & (pos >= 0), df.h.values[sh[np.clip(pos, 0, None)]], np.nan), index=df.index)
    hf = Sup + 0.5 * (SHp - Sup)
    s["long"] = _b(ret & (hf > c))
    s["stop_long"] = np.minimum(df.l, Sup) - tik; s["hedef_long"] = hf
    return s
'''
B["14768"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); N = len(df)
    o = df.o; c = df.c; h = df.h; l = df.l
    base = ((c - o).abs() <= 0.5 * (h - l))
    run = base.groupby((~base).cumsum()).cumsum(); k = np.minimum(run.shift(1), 3)
    exitc = (c > o) & ((h - l) >= 1.5 * a.shift(1)) & ((c - o) >= 0.6 * (h - l))
    prox = np.full(N, np.nan); dist = np.full(N, np.nan)
    mx = pd.concat([o, c], axis=1).max(axis=1)
    for kk in (1, 2, 3):
        ok = (k == kk) & exitc & (c > h.shift(1).rolling(kk).max())
        prox = np.where(ok, mx.shift(1).rolling(kk).max(), prox); dist = np.where(ok, l.shift(1).rolling(kk).min(), dist)
    sev = prox + 0.1 * a.values; stop = dist - 0.1 * a.values
    s["long"] = _b(np.isfinite(sev) & np.isfinite(stop))
    s["seviye_long"] = sev; s["stop_long"] = stop; s["hedef_long"] = sev + 2 * (sev - stop)
    return s
'''
B["15639"] = r'''
def sinyal(df):
    s = bos_sinyal(df); a = atr(df, 14); N = len(df); h = df.h.values; l = df.l.values; c = df.c.values
    sh, kh, sl, kl = _swings(df, 3)
    sig = np.zeros(N, bool); hed = np.full(N, np.nan)
    for j in range(1, len(sl)):
        L2 = sl[j]; L1 = sl[j - 1]; t = L2 + 3
        if t >= N: break
        if not l[L2] > l[L1]: continue
        p = np.searchsorted(sh, L1, "left") - 1
        if p < 0: continue
        hf = l[L1] + 0.5 * (h[sh[p]] - l[L1])
        if c[t] < hf: sig[t] = True; hed[t] = hf
    s["long"] = sig; s["stop_long"] = df.c - 1.5 * a; s["hedef_long"] = hed
    return s
'''
