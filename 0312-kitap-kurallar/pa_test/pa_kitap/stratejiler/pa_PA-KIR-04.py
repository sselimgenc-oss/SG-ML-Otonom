"""katalog: 1-2-3, Ross Hook, Trader's Trick Entry, başarısızlık (MI) s.02a-K12 s.1042–1066; 02c-K1,K2,K3,K9 s.2625–2992. — 1-2-3 formasyonunda nokta 2'nin 0.1×ATR ötesine stop emirle girilir, stop nokta 1/3 ötesinde, hedef 2R; short ayna.
Fable ekleri: swing tepe/dip tanımı: 5 barlık fraktal (2 sol + 2 sağ bar), i+2 kapanışında teyit
bekleyen emrin ömrü: koşul sağlandığı her bar kapanışında 1 bar geçerli emir yeniden verilir
nokta 3 tanımı: nokta 3, nokta 1'i aşmayan (daha yüksek) dip
stop noktası: nokta 3 ötesi + 0.1×ATR
kapsam: yalnız ana 1-2-3 girişi; Ross Hook/TTE/başarısızlık varyantları ayrı kurulum sayılıp kodlanmadı"""
from ..ortak import *
def _b(x): return x.fillna(False).astype(bool)
def _dt(df): return df.index[1] - df.index[0]
def _dkm(df): return int(round(_dt(df).total_seconds() / 60))
def _tf_ok(df, allowed): return _dkm(df) in allowed
def _gun_sonraki(df):
    """t+1 barinin UTC gununun ONCEKI gununun o/h/l/c'si (t kapanisinda bilinir)."""
    d = df.resample("1D").agg({"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
    nxt = (df.index + _dt(df)).floor("1D")
    p = d.shift(1).reindex(nxt); p.index = df.index
    return p
def _ny(idx):
    if idx.tz is None: idx = idx.tz_localize("UTC")
    return idx.tz_convert("America/New_York")
def _piv(x, hi, n=2):
    """n-bar strict fraktal pivot maskesi (pivot bar i; ONAY t>=i+n -> yalniz _conf / shift>=n ile kullan)."""
    ok = pd.Series(True, index=x.index)
    for k in range(1, n + 1):
        a = x.shift(k); b = x.shift(-k)
        ok &= ((x > a) & (x > b)) if hi else ((x < a) & (x < b))
    return ok
def _conf(x, ok, n=2):
    """Onaylanmis pivotlar: v1/b1 = en son, v0/b0 = bir onceki (deger / pivot bar indeksi); t>=i+n'den itibaren."""
    xv = x.values.astype(float); idx = np.flatnonzero(ok.values); N = len(xv)
    out = {k: np.full(N, np.nan) for k in ("v1", "b1", "v0", "b0")}
    for j, i in enumerate(idx):
        t0 = i + n
        if t0 >= N: break
        t1 = min(idx[j + 1] + n, N) if j + 1 < len(idx) else N
        out["v1"][t0:t1] = xv[i]; out["b1"][t0:t1] = i
        if j > 0: out["v0"][t0:t1] = xv[idx[j - 1]]; out["b0"][t0:t1] = idx[j - 1]
    return pd.DataFrame(out, index=x.index)
def _since(x, b, fn=np.minimum):
    """Her t icin fn-birikimi x[b[t]..t] (b sabit parcalar halinde; b NaN -> NaN)."""
    xv = x.values.astype(float); bv = np.asarray(b, float); N = len(xv); out = np.full(N, np.nan); t = 0
    while t < N:
        if np.isnan(bv[t]): t += 1; continue
        t1 = t
        while t1 < N and bv[t1] == bv[t]: t1 += 1
        s0 = int(bv[t])
        if s0 <= t:
            seg = fn.accumulate(xv[s0:t1]); out[t:t1] = seg[t - s0:]
        t = t1
    return pd.Series(out, index=x.index)

def _uclu(df, long_):
    """1-2-3: her P1 icin P2 (P1 sonrasi ilk karsi pivot), P3 (P2 sonrasi ilk uygun ayni-tip pivot). En guncel P3 -> t'de aktif (onay P3+2)."""
    h = df.h.values; l = df.l.values; N = len(df)
    pl = np.flatnonzero(_piv(df.l, False).values); ph = np.flatnonzero(_piv(df.h, True).values)
    if long_: A, B, va, vb = pl, ph, l, h
    else: A, B, va, vb = ph, pl, h, l
    best = {}
    for p1 in A:
        jb = np.searchsorted(B, p1, side="right")
        if jb >= len(B): continue
        p2 = B[jb]; ja = np.searchsorted(A, p2, side="right"); p3 = -1
        for q in A[ja:]:
            ok = (va[q] > va[p1] and va[q] < vb[p2]) if long_ else (va[q] < va[p1] and va[q] > vb[p2])
            if ok: p3 = q; break
        if p3 < 0: continue
        if p3 not in best or p1 > best[p3][0]: best[p3] = (p1, p2)
    keys = sorted(best); P2 = np.full(N, np.nan); P3 = np.full(N, np.nan)
    for n_, k in enumerate(keys):
        t0 = k + 2
        if t0 >= N: break
        t1 = min(keys[n_ + 1] + 2, N) if n_ + 1 < len(keys) else N
        P3[t0:t1] = k; P2[t0:t1] = best[k][1]
    return P2, P3
META = {'kod': 'PA_PA-KIR-04', 'kural_no': 'PA-KIR-04', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'pullback'}
def sinyal(df):
    s = bos_sinyal(df)
    a = atr(df, 14)
    h = df.h.values; l = df.l.values
    P2, P3 = _uclu(df, True)
    ok = ~np.isnan(P3); i2 = np.where(ok, P2, 0).astype(int); i3 = np.where(ok, P3, 0).astype(int)
    hmax = _since(df.h, P3 + 1, np.maximum); lmin = _since(df.l, P3 + 1, np.minimum)
    lvl = pd.Series(h[i2], df.index) + 0.1 * a; stp = pd.Series(l[i3], df.index) - 0.1 * a
    sig = _b(pd.Series(ok, df.index) & (hmax < lvl) & (lmin > pd.Series(l[i3], df.index)))
    s["long"] = sig; s["seviye_long"] = lvl; s["stop_long"] = stp; s["hedef_long"] = lvl + 2 * (lvl - stp)
    P2, P3 = _uclu(df, False)
    ok = ~np.isnan(P3); i2 = np.where(ok, P2, 0).astype(int); i3 = np.where(ok, P3, 0).astype(int)
    hmax = _since(df.h, P3 + 1, np.maximum); lmin = _since(df.l, P3 + 1, np.minimum)
    lvl = pd.Series(l[i2], df.index) - 0.1 * a; stp = pd.Series(h[i3], df.index) + 0.1 * a
    sig = _b(pd.Series(ok, df.index) & (lmin > lvl) & (hmax < pd.Series(h[i3], df.index)))
    s["short"] = sig; s["seviye_short"] = lvl; s["stop_short"] = stp; s["hedef_short"] = lvl - 2 * (stp - lvl)
    return s
