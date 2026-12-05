"""ETF Stratejileri ve Taktikleri - Değişen Piyasalarda Portföyünüzü Koruyun - Laurence M. Rosenberg, Neal Weintraub ve Andrew S. Hyman (356 sayfa) - @eseckal s.154 — R1'in üzerindeki kırılmada (saat 11:00 civarı) long alınır; pozisyonun bir kısmı R2'de, kalanı R3'te kapatılır.
Fable ekleri: 'üzerine çıkma/kırılma' = kapanışla geçiş: close[t] seviyeyi geçer, close[t-1] geçmemiş
saat 11:00 şartı: uygulanmadı
kısmi kâr oranı: R2'de %50
stop: 1.5×ATR14"""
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

META = {'kod': 'PA_12930', 'kural_no': '12930', 'yon': 'long', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'breakout'}
def sinyal(df):
    s = bos_sinyal(df)
    a = atr(df, 14)
    pv = klasik_pivot(df)
    sig = _b((df.c > pv.R1) & (df.c.shift(1) <= pv.R1) & (df.c < pv.R2))
    s["long"] = sig; s["stop_long"] = df.c - 1.5 * a
    s["hedef_long"] = (pv.R2 + pv.R3) / 2   # %50 R2 + %50 R3 -> tek hedef: ortalama
    return s
