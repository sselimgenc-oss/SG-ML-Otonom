"""Pratik Trading ve Yatırımlar - Kendi Paranızı Karlı Bir Şekilde Yatırmak için Gerekli Stratejiler ve Psikoloji - Giacomo Probo (322 sayfa) - @eseckal s.124 — POC kırılmasına göre emir veriliyorsa stop, POC kırılmasından önceki en uzak noktaya konur.
Fable ekleri: POC hesabı: önceki UTC gününün hacim profili, 24 kutu, bar hacmi aralığına eşit dağıtılır
kırılma: POC'nin kapanışla geçilmesi
'kırılmadan önceki en uzak nokta': kırılım öncesi POC'nin karşı tarafında geçen kesintisiz bar dizisinin uç noktası
hedef: 2R
kapsam: yalnız POC; 'önemli seviyeler' tanımsız olduğu için alınmadı; yalnız 15dk/1s"""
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

def _poc(df):
    res = {}
    for d, g in df.groupby(df.index.floor("1D")):
        pdh = g.h.max(); pdl = g.l.min()
        if not pdh > pdl: continue
        edges = np.linspace(pdl, pdh, 25); lo = edges[:-1]; hi = edges[1:]; vol = np.zeros(24)
        for bl, bh, bv in zip(g.l.values, g.h.values, g.v.values):
            if bh > bl:
                ov = np.clip(np.minimum(hi, bh) - np.maximum(lo, bl), 0, None); vol += bv * ov / (bh - bl)
            else:
                k = min(23, max(0, int(np.searchsorted(edges, bl, side="right") - 1))); vol[k] += bv
        mid = (pdh + pdl) / 2; ctr = (lo + hi) / 2
        cand = np.flatnonzero(vol == vol.max()); res[d] = ctr[cand[np.argmin(np.abs(ctr[cand] - mid))]]
    return res
META = {'kod': 'PA_15711', 'kural_no': '15711', 'yon': 'both', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'breakout', 'tf': ['15m', '1h']}
def sinyal(df):
    s = bos_sinyal(df)
    if not _tf_ok(df, (15, 60)): return s
    res = _poc(df); day = df.index.floor("1D"); pday = day - pd.Timedelta(days=1)
    poc = pd.Series(pday.map(lambda d: res.get(d, np.nan)).values, df.index)
    c = df.c; cu = _b((c > poc) & (c.shift(1) <= poc)); cd = _b((c < poc) & (c.shift(1) >= poc))
    cv = c.values; lv = df.l.values; hv = df.h.values; pv = poc.values; N = len(df)
    stL = np.full(N, np.nan); stS = np.full(N, np.nan)
    for t in np.flatnonzero(cu.values):
        r = t - 1
        while r - 1 >= 0 and cv[r - 1] <= pv[t]: r -= 1
        stL[t] = lv[r:t + 1].min()
    for t in np.flatnonzero(cd.values):
        r = t - 1
        while r - 1 >= 0 and cv[r - 1] >= pv[t]: r -= 1
        stS[t] = hv[r:t + 1].max()
    stL = pd.Series(stL, df.index); stS = pd.Series(stS, df.index)
    s["long"] = cu; s["short"] = cd
    s["stop_long"] = stL; s["hedef_long"] = c + 2 * (c - stL)
    s["stop_short"] = stS; s["hedef_short"] = c - 2 * (stS - c)
    return s
