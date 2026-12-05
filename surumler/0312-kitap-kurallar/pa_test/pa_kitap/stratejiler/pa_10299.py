"""Neredeyse Kurşun Geçirmez Kurulumlar - Kanıtlanmış 29 Hisse Senedi Piyasası Trading Yöntemi ve Stratejisi - Matt Giannino (124 sayfa) - @eseckal s.29 — Boşluktan sonra ilk kırmızı mum oluşunca short girilir, stop o mumun açılışına konur, boşluk dolunca kâr alınır.
Fable ekleri: boşluk tanımı: UTC günü açılışı önceki günün yükseğinin üstünde (tam boşluk)
boşluğun dolması: önceki günün kapanışı
uyarı: kriptoda seans boşluğu neredeyse hiç oluşmaz"""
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

META = {'kod': 'PA_10299', 'kural_no': '10299', 'yon': 'short', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'ortalamaya_donus', 'tf': ['15m', '1h', '4h']}
def sinyal(df):
    s = bos_sinyal(df)
    if not _tf_ok(df, (15, 60, 240)): return s
    p = gunluk(df); day = df.index.floor("1D"); N = len(df)
    o = df.o.values; c = df.c.values; l = df.l.values; pdh = p.h.values; pdc = p.c.values
    sig = np.zeros(N, bool); curd = None; g = -1; done = False
    for t in range(N):
        if day[t] != curd: curd = day[t]; g = -1; done = False
        if done: continue
        if g < 0 and o[t] > pdh[t]: g = t
        if g >= 0 and c[t] < o[t]:
            done = True
            if l[g:t + 1].min() > pdc[t]: sig[t] = True
    s["short"] = sig; s["stop_short"] = df.o; s["hedef_short"] = p.c
    return s
