"""katalog: Trend çubuğu arızası s.31a-K11,K12 s.1850–1931. — Ayı trend çubuğundan (A) sonra daha düşük dip yapan ama trend çubuğu olmayan B barının üstüne yalnız C barında stop-buy; stop B'nin dibi altı, hedef 2R; short ayna.
Fable ekleri: trend çubuğu (PA-MUM-06): gövde/aralık > 0.5 ve yön
tik: 0.1×ATR14
stop: B barının ucu ∓ tik"""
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

META = {'kod': 'PA_PA-MUM-08', 'kural_no': 'PA-MUM-08', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'ortalamaya_donus'}
def sinyal(df):
    s = bos_sinyal(df)
    a = atr(df, 14)
    o, h, l, c = df.o, df.h, df.l, df.c; rg = (h - l).where((h - l) > 0)
    bear = _b((c < o) & ((o - c) / rg > 0.5)); bull = _b((c > o) & ((c - o) / rg > 0.5))
    sl = _b(bear.shift(1, fill_value=False) & (l < l.shift(1)) & ~bear)
    ss = _b(bull.shift(1, fill_value=False) & (h > h.shift(1)) & ~bull)
    tik = 0.1 * a
    sevL = h + tik; stL = l - tik; sevS = l - tik; stS = h + tik
    s["long"] = sl; s["short"] = ss
    s["seviye_long"] = sevL; s["stop_long"] = stL; s["hedef_long"] = sevL + 2 * (sevL - stL)
    s["seviye_short"] = sevS; s["stop_short"] = stS; s["hedef_short"] = sevS - 2 * (stS - sevS)
    return s
