"""Kısa Vadeli Yüksek Kazançlı Trading Stratejileri - Laurence A. Connors ve Linda Bradford Raschke (211 sayfa) - @eseckal s.40 — Dün aralığın üst %20'sinde açılıp alt %20'sinde kapandıysa ve bugün dünkü düşüğün 5-15 tik altına inildiyse dünkü düşüğe alım stop emri konur; stop bugünün dibine yakın, satışlar tersi.
Fable ekleri: bekleyen emrin ömrü: koşul sağlandığı her bar kapanışında 1 bar geçerli emir yeniden verilir
5-15 tik delme: 0.1×ATR14
gün sonu çıkış: UTC günü son barının kapanışı
iz süren stop: kodlanmadı
zaman dilimi: 1g hariç"""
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

META = {'kod': 'PA_12453', 'kural_no': '12453', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'sahte_kirilim', 'tf': ['15m', '1h', '4h']}
def sinyal(df):
    s = bos_sinyal(df)
    if not _tf_ok(df, (15, 60, 240)): return s
    a = atr(df, 14); p = _gun_sonraki(df); N = len(df)
    PDH, PDL, PDO, PDC = p.h, p.l, p.o, p.c; rng = PDH - PDL
    day = df.index.floor("1D"); dnext = (df.index + _dt(df)).floor("1D")
    same = np.asarray(day == dnext)
    dlow = df.l.groupby(day).cummin(); dhigh = df.h.groupby(day).cummax()
    setL = (PDO >= PDL + 0.8 * rng) & (PDC <= PDL + 0.2 * rng)
    setS = (PDO <= PDL + 0.2 * rng) & (PDC >= PDL + 0.8 * rng)
    cL = _b(setL & (dlow <= PDL - 0.1 * a) & (df.c < PDL)).values & same
    cS = _b(setS & (dhigh >= PDH + 0.1 * a) & (df.c > PDH)).values & same
    hv = df.h.values; lv = df.l.values; pdl = PDL.values; pdh = PDH.values
    L = np.zeros(N, bool); S = np.zeros(N, bool); curd = None; fL = fS = pL = pS = False
    for t in range(N):
        if day[t] != curd: curd = day[t]; fL = fS = pL = pS = False
        if pL and hv[t] >= pdl[t - 1]: fL = True
        if pS and lv[t] <= pdh[t - 1]: fS = True
        pL = pS = False
        if cL[t] and not fL: L[t] = True; pL = True
        if cS[t] and not fS: S[t] = True; pS = True
    last = pd.Series(~same, df.index)
    s["long"] = L; s["short"] = S
    s["seviye_long"] = PDL; s["seviye_short"] = PDH
    s["stop_long"] = dlow; s["stop_short"] = dhigh
    s["cik_long"] = last; s["cik_short"] = last.copy()
    return s
