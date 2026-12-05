"""Kanıtlanmış 17 Trading Stratejisi - Mario Singh (286 sayfa) - @eseckal s.264 — ABD piyasası kapanışından sonraki ilk üç saatin en yüksek/en düşüğü belirlenir; en yükseğe alım stop emri, stop en düşüğe konur.
Fable ekleri: bekleyen emrin ömrü: koşul sağlandığı her bar kapanışında 1 bar geçerli emir yeniden verilir
ABD kapanış saati: 17:00 New York (forex günü kapanışı)
emir geçerliliği: bir sonraki aralık başlangıcına kadar, aralık başına tek giriş
hedef: 2R
zaman dilimi: yalnız 15dk ve 1s"""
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

META = {'kod': 'PA_14139', 'kural_no': '14139', 'yon': 'long', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'breakout', 'tf': ['15m', '1h']}
def sinyal(df):
    s = bos_sinyal(df)
    if not _tf_ok(df, (15, 60)): return s
    dt = _dt(df); N = len(df)
    ny = _ny(df.index); sh = ny - pd.Timedelta(hours=17)
    sess = np.asarray(sh.date); tod = pd.Series(sh.hour * 60 + sh.minute, df.index)
    dmin = int(dt.total_seconds() // 60)
    rngb = (tod < 180)
    RH = df.h.where(rngb).groupby(sess).transform("max"); RL = df.l.where(rngb).groupby(sess).transform("min")
    after = tod >= 180
    mh = df.h.where(after).groupby(sess).cummax().fillna(-np.inf)
    win = (tod >= 180 - dmin) & (tod < 1440 - dmin)
    sig = _b(win & (mh < RH))
    s["long"] = sig; s["seviye_long"] = RH; s["stop_long"] = RL; s["hedef_long"] = RH + 2 * (RH - RL)
    return s
