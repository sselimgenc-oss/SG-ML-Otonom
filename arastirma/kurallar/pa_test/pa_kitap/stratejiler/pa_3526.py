"""Swing Trading Stratejileri - Razaq Adekunle (113 sayfa) - @eseckal s.8 — Sinyal, fiyatın en düşük günün en yükseğinin 5 sent üzerine çıkmasıyla oluşur.
Fable ekleri: stop/hedef: stop = giriş ∓ 1.5×ATR14, hedef = 2R
bekleyen emrin ömrü: koşul sağlandığı her bar kapanışında 1 bar geçerli emir yeniden verilir
'en düşük gün': son 5 barın en düşük dipli barı
5 sent: 0.1×ATR14"""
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

META = {'kod': 'PA_3526', 'kural_no': '3526', 'yon': 'long', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'breakout'}
def sinyal(df):
    s = bos_sinyal(df)
    a = atr(df, 14)
    lv = df.l.values; hv = df.h.values; N = len(df)
    Lidx = np.full(N, -1)
    for t in range(4, N):
        w = lv[t - 4:t + 1]
        if not np.isnan(w).any(): Lidx[t] = t - 4 + (4 - int(np.argmin(w[::-1])))
    ok = Lidx >= 0
    lvl = pd.Series(np.where(ok, hv[np.where(ok, Lidx, 0)], np.nan), df.index) + 0.1 * a
    sig = np.zeros(N, bool); av = lvl.values
    for t in np.flatnonzero(ok):
        L = Lidx[t]
        if np.isnan(av[t]): continue
        if L == t or hv[L + 1:t + 1].max() < av[t]: sig[t] = True
    st = lvl - 1.5 * a
    s["long"] = sig; s["seviye_long"] = lvl; s["stop_long"] = st; s["hedef_long"] = lvl + 2 * (lvl - st)
    return s
