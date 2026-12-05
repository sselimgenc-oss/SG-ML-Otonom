"""Kripto Trading Stratejileri - Wealth Wise Publications (294 sayfa) - @eseckal s.152 — Yükselen dipleri birleştiren trend çizgisi yukarı trendi gösterir; fiyat çizgiye dokunmak üzere geri çekildiğinde alım fırsatı doğar.
Fable ekleri: swing tepe/dip tanımı: 5 barlık fraktal (2 sol + 2 sağ bar), i+2 kapanışında teyit
stop/hedef: stop = giriş ∓ 1.5×ATR14, hedef = 2R
trend çizgisi: son iki teyitli yükselen swing dibinden geçen doğru
dokunma: barın düşüğü çizgiye değer, kapanış çizginin altında değil"""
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

META = {'kod': 'PA_3387', 'kural_no': '3387', 'yon': 'long', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'pullback'}
def sinyal(df):
    s = bos_sinyal(df)
    a = atr(df, 14)
    SL = _conf(df.l, _piv(df.l, False)); N = len(df)
    slope = (SL.v1 - SL.v0) / (SL.b1 - SL.b0)
    x = pd.Series(np.arange(N, dtype=float), df.index)
    TL = SL.v1 + slope * (x - SL.b1)
    c = df.c.values; l = df.l.values; tl = TL.values; b1 = SL.b1.values; b0 = SL.b0.values; v1 = SL.v1.values; v0 = SL.v0.values
    sig = np.zeros(N, bool); bad = False; prev = (np.nan, np.nan)
    for t in range(N):
        if np.isnan(b1[t]) or np.isnan(b0[t]) or not v1[t] > v0[t]: prev = (np.nan, np.nan); continue
        pair = (b1[t], b0[t])
        if pair != prev:
            p2 = int(b1[t]); k = np.arange(p2 + 1, t); bad = bool((c[k] < tl[t] + slope.values[t] * (k - t)).any()) if len(k) else False
            prev = pair
        else:
            bad = bad or (c[t - 1] < tl[t - 1])
        if not bad and l[t] <= tl[t] and c[t] >= tl[t]: sig[t] = True
    s["long"] = sig; s["stop_long"] = df.c - 1.5 * a; s["hedef_long"] = df.c + 3 * a
    return s
