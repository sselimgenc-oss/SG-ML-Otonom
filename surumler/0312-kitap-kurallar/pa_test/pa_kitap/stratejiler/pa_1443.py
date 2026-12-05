"""Trendlerin Doğası - Başarılı Yatırım ve Ticaret için Stratejiler ve Kavramlar - Ray Barros (259 sayfa) - @eseckal s.6 — Rotasyonel günde piyasa Değer Alanı içindeki fiyatları kabul ederse %80 olasılıkla Değer Alanının karşı sınırına gider.
Fable ekleri: Değer Alanı hesabı: önceki UTC gününün TPO profili, %70, 24 fiyat kutusu
'kabul' tanımı: Değer Alanı içinde ardışık 2 periyot kapanışı
açılış koşulu ve yön: gün VA dışında açılır, içeri kabul edilirse karşı sınıra işlem (alttan long, üstten short)
rotasyonel gün filtresi: ayrıca kodlanmadı
stop: 1.5×ATR14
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

def _va(df):
    if _dkm(df) == 15: g = df.resample("30min").agg({"h": "max", "l": "min"}).dropna()
    else: g = df[["h", "l"]]
    res = {}
    for d, grp in g.groupby(g.index.floor("1D")):
        pdh = grp.h.max(); pdl = grp.l.min()
        if not pdh > pdl: continue
        edges = np.linspace(pdl, pdh, 25); lo = edges[:-1]; hi = edges[1:]
        gl = grp.l.values; gh = grp.h.values
        cnt = np.array([((gl <= hi[k]) & (gh >= lo[k])).sum() for k in range(24)])
        mid = (pdh + pdl) / 2; ctr = (lo + hi) / 2
        cand = np.flatnonzero(cnt == cnt.max()); poc = cand[np.argmin(np.abs(ctr[cand] - mid))]
        tot = cnt.sum(); inc = cnt[poc]; bt = tp = poc
        while inc < 0.7 * tot:
            up = cnt[tp + 1] if tp + 1 < 24 else -1; dn = cnt[bt - 1] if bt - 1 >= 0 else -1
            if up < 0 and dn < 0: break
            if up > dn: tp += 1; inc += up
            elif dn > up: bt -= 1; inc += dn
            else: tp += 1; bt -= 1; inc += up + dn
        res[d] = (lo[bt], hi[tp])
    return res
META = {'kod': 'PA_1443', 'kural_no': '1443', 'yon': 'both', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'breakout', 'tf': ['15m', '1h']}
def sinyal(df):
    s = bos_sinyal(df)
    if not _tf_ok(df, (15, 60)): return s
    a = atr(df, 14); res = _va(df); N = len(df)
    day = df.index.floor("1D"); pday = day - pd.Timedelta(days=1)
    VAL = pd.Series(pday.map(lambda d: res.get(d, (np.nan, np.nan))[0]).values, df.index)
    VAH = pd.Series(pday.map(lambda d: res.get(d, (np.nan, np.nan))[1]).values, df.index)
    dopen = df.o.groupby(day).transform("first")
    inn = _b((df.c >= VAL) & (df.c <= VAH))
    dser = pd.Series(day, df.index)
    if _dkm(df) == 15:
        acc = (df.index.minute % 30 == 15) & inn & inn.shift(2, fill_value=False) & (dser == dser.shift(2))
    else:
        acc = inn & inn.shift(1, fill_value=False) & (dser == dser.shift(1))
    acc = _b(acc)
    sl = acc & (dopen < VAL); ss = acc & (dopen > VAH)
    sl = sl & (sl.groupby(day).cumsum() == 1); ss = ss & (ss.groupby(day).cumsum() == 1)
    s["long"] = sl; s["short"] = ss
    s["stop_long"] = df.c - 1.5 * a; s["hedef_long"] = VAH
    s["stop_short"] = df.c + 1.5 * a; s["hedef_short"] = VAL
    return s
