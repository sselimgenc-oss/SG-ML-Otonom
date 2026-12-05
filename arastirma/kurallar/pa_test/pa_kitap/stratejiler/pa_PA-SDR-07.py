"""katalog: Sıkışıklık bölgesi ve kurulumu (Woods) s.31a-K6,K7,K8,K9 s.1077–1298. — Tıkanıklık bölgesinden (kapanışların max/min'i) boğa barıyla çıkıp bölge üst sınırına dönen fiyatta tetik boğa barının üstüne stop-buy; short ayna, stop tetik barı ucu, hedef 2R.
Fable ekleri: tıkanıklık barı (PA-YTY-05) tanımı: ölçüm barı s'nin [low,high] aralığı içinde açılıp kapanan ardışık barlar; en az 3 bar
tik: 0.1×ATR14
işlenen bölge: yalnız en son tamamlanan, birleşmemiş bölge; bölge/yön başına tek tetik"""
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

def _zonlar(o, h, l, c, a):
    N = len(c); zones = []; i = 0
    while i < N - 1:
        j = i + 1
        while j < N and l[i] <= o[j] <= h[i] and l[i] <= c[j] <= h[i]: j += 1
        if j >= N: break
        if j - i >= 3:   # (e-1)-s+1 >= 3
            zh = c[i:j].max(); zl = c[i:j].min(); ok = True
            if zones:
                ph, pl = zones[-1][3], zones[-1][4]
                if zl <= ph and zh >= pl: ok = False
                else:
                    gap = max(zl - ph, pl - zh)
                    if not (gap > 0.25 * a[j]): ok = False   # NaN ATR -> no trade
            zones.append((i, j, ok, zh, zl)); i = j
        else: i += 1
    return zones
META = {'kod': 'PA_PA-SDR-07', 'kural_no': 'PA-SDR-07', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'ortalamaya_donus'}
def sinyal(df):
    s = bos_sinyal(df)
    a = atr(df, 14)
    av = a.values; o = df.o.values; h = df.h.values; l = df.l.values; c = df.c.values; N = len(df)
    zones = _zonlar(o, h, l, c, av)
    L = np.zeros(N, bool); S = np.zeros(N, bool)
    zi = -1; st = None
    for t in range(N):
        while zi + 1 < len(zones) and zones[zi + 1][1] <= t:
            zi += 1; st = dict(kL=-1, mL=-1, dL=False, oL=False, kS=-1, mS=-1, dS=False, oS=False)
        if zi < 0 or not zones[zi][2]: continue
        zh, zl = zones[zi][3], zones[zi][4]
        # long
        if not st["dL"]:
            if st["kL"] < 0 and c[t] > o[t] and l[t] > zh: st["kL"] = t
            if st["kL"] >= 0 and st["mL"] < 0 and t > st["kL"] and l[t] <= zh: st["mL"] = t
            if c[t] < zl or (st["mL"] >= 0 and l[t] <= zl): st["dL"] = True
            elif not st["oL"] and st["mL"] >= 0 and c[t] > o[t]: L[t] = True; st["oL"] = True
        if not st["dS"]:
            if st["kS"] < 0 and c[t] < o[t] and h[t] < zl: st["kS"] = t
            if st["kS"] >= 0 and st["mS"] < 0 and t > st["kS"] and h[t] >= zl: st["mS"] = t
            if c[t] > zh or (st["mS"] >= 0 and h[t] >= zh): st["dS"] = True
            elif not st["oS"] and st["mS"] >= 0 and c[t] < o[t]: S[t] = True; st["oS"] = True
    tik = 0.1 * a
    sevL = df.h + tik; stL = df.l - tik; sevS = df.l - tik; stS = df.h + tik
    s["long"] = L; s["short"] = S
    s["seviye_long"] = sevL; s["stop_long"] = stL; s["hedef_long"] = sevL + 2 * (sevL - stL)
    s["seviye_short"] = sevS; s["stop_short"] = stS; s["hedef_short"] = sevS - 2 * (stS - sevS)
    return s
