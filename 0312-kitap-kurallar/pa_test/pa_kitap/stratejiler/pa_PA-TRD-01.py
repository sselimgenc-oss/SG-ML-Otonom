"""katalog: Trendde hareketli ortalamaya geri çekilme s.08a-K6 s.402–507,994–998; 02a-K5,K7,K8,K10 s.704–881; 10a-K7 s.1045–1052; 23a-K4 s.443–448 (EMA20 filtresi). — Trendde hareketli ortalamaya (EMA21) geri çekilmede, EMA9 üstünde kapanan boğa sinyal barıyla girilir; stop son yüksek dip/EMA21'in 0.2×ATR altı, iki kapanış EMA21 altında ise çıkılır, hedef 2R; short ayna.
Fable ekleri: swing tepe/dip tanımı: 5 barlık fraktal (2 sol + 2 sağ bar), i+2 kapanışında teyit
varyant seçimi: PA varyantı (EMA21 geri çekilme, EMA9 sinyal barı)
yükseliş rejimi (PA-FLT-02): close > SMA200 (short için altı)
dokunuş penceresi: EMA21 dokunuşu son 3 bar içinde
hedef: 2R"""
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

META = {'kod': 'PA_PA-TRD-01', 'kural_no': 'PA-TRD-01', 'yon': 'both', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'pullback'}
def sinyal(df):
    s = bos_sinyal(df)
    a = atr(df, 14)
    o, h, l, c = df.o, df.h, df.l, df.c
    SH = _conf(h, _piv(h, True)); SL = _conf(l, _piv(l, False))
    e9 = ema(c, 9); e21 = ema(c, 21); s200 = sma(c, 200)
    touchL = (l <= e21).astype(float).rolling(3, min_periods=3).max() > 0
    touchS = (h >= e21).astype(float).rolling(3, min_periods=3).max() > 0
    sl = _b((c > s200) & (SL.v1 > SL.v0) & touchL & (c > o) & (c > e9))
    ss = _b((c < s200) & (SH.v1 < SH.v0) & touchS & (c < o) & (c < e9))
    stL = np.minimum(SL.v1, e21) - 0.2 * a; stS = np.maximum(SH.v1, e21) + 0.2 * a
    s["long"] = sl; s["short"] = ss
    s["stop_long"] = stL; s["hedef_long"] = c + 2 * (c - stL)
    s["stop_short"] = stS; s["hedef_short"] = c - 2 * (stS - c)
    s["cik_long"] = _b((c < e21) & (c.shift(1) < e21.shift(1)))
    s["cik_short"] = _b((c > e21) & (c.shift(1) > e21.shift(1)))
    return s
