"""20 Trading Stratejisi (28 sayfa) - @eseckal s.11 — 08:00 New York'ta önceki saatin yüksek/düşüğünden kutu çizilir; fiyat kutu yüksekliğinin %20'si kadar üstüne çıkarsa al (altına inerse sat), stop kutunun karşı kenarı, hedef kutu yüksekliğinin %400'ü, sinyal bir saat geçerli.
Fable ekleri: bekleyen emrin ömrü: koşul sağlandığı her bar kapanışında 1 bar geçerli emir yeniden verilir
08:00 EST: America/New_York yerel saati (yaz saati dahil)
%400 ölçüm tabanı: kutu kenarından (üst/alt) 4×kutu yüksekliği
zaman dilimi: 15dk ve 1s (kitap 5dk)"""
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

META = {'kod': 'PA_13580', 'kural_no': '13580', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'breakout', 'tf': ['15m', '1h']}
def sinyal(df):
    s = bos_sinyal(df)
    if not _tf_ok(df, (15, 60)): return s
    a = atr(df, 14); N = len(df); dt = _dt(df)
    st_ny = _ny(df.index); cl_ny = _ny(df.index + dt)
    dd = np.asarray(cl_ny.date)
    box = pd.Series(st_ny.hour == 7, df.index)
    BH = df.h.where(box).groupby(dd).transform("max"); BL = df.l.where(box).groupby(dd).transform("min")
    hgt = BH - BL
    win = (cl_ny.hour == 8)
    lvL = (BH + 0.2 * hgt).values; lvS = (BL - 0.2 * hgt).values
    hv = df.h.values; lv = df.l.values
    L = np.zeros(N, bool); curd = None; filled = False; pend = False
    for t in range(N):
        if dd[t] != curd: curd = dd[t]; filled = False; pend = False
        if pend and (hv[t] >= lvL[t - 1] or lv[t] <= lvS[t - 1]): filled = True
        pend = False
        if win[t] and not filled and not np.isnan(lvL[t]): L[t] = True; pend = True
    s["long"] = L; s["short"] = L.copy()
    s["seviye_long"] = BH + 0.2 * hgt; s["seviye_short"] = BL - 0.2 * hgt
    s["stop_long"] = BL; s["stop_short"] = BH
    s["hedef_long"] = BH + 4.0 * hgt; s["hedef_short"] = BL - 4.0 * hgt
    return s
