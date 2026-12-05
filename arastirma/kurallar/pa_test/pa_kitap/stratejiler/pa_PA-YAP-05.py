"""katalog: Geri çekilme derinliği ve trend gücü sınıflaması s.10c-K2,K3,K21 s.2463–2570; 31a-K26 s.5144–5220; 31b-K1 s.5222–5398. — Geri çekilme oranına göre trend sınıflanır (güçlü ≤0.38, sağlıklı ≤0.50, zayıf ≥0.62); güçlü trendde kırılım, sağlıklıda MA50, zayıfta MA200 geri çekilmesinden girilir.
Fable ekleri: swing tepe/dip tanımı: 5 barlık fraktal (2 sol + 2 sağ bar), i+2 kapanışında teyit
varyant: TE (oran bazlı) sınıflama kodlandı; WO mum sayımı varyantı kodlanmadı
bacak tanımı: son teyitli swing dip→tepe (short için tepe→dip)
giriş tetikleri: güçlü: bacak ucunun kapanışla kırılımı; sağlıklı: SMA50'ye 0.5×ATR yakınlık ve üstünde kapanış; zayıf: aynısı SMA200
stop/hedef: 1.5×ATR14 ve 2R
%50–62 arası: işlem yok"""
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

META = {'kod': 'PA_PA-YAP-05', 'kural_no': 'PA-YAP-05', 'yon': 'both', 'giris_tipi': 'kapanis', 'gecerlilik': 1, 'stil': 'pullback'}
def sinyal(df):
    s = bos_sinyal(df)
    a = atr(df, 14)
    c, h, l = df.c, df.h, df.l
    SH = _conf(h, _piv(h, True)); SL = _conf(l, _piv(l, False))
    s50 = sma(c, 50); s200 = sma(c, 200)
    # yukari bacak
    upleg = SL.b1 < SH.b1
    B = SH.b1.where(upleg); A_low = SL.v1.where(upleg); Bh = SH.v1
    C = _since(l, B + 1, np.minimum)
    retr = (Bh - C) / (Bh - A_low)
    ok = upleg & (C > A_low)
    r1 = ok & (retr <= 0.38) & (c > Bh) & (c.shift(1) <= Bh)
    r2 = ok & (retr > 0.38) & (retr <= 0.5) & (l <= s50 + 0.5 * a) & (c > s50)
    r3 = ok & (retr >= 0.62) & (l <= s200 + 0.5 * a) & (c > s200)
    sl = pd.Series(False, df.index)
    for r in (r1, r2, r3):
        r = _b(r); sl |= r & (r.groupby(B).cumsum() == 1)
    # asagi bacak
    dnleg = SH.b1 < SL.b1
    B2 = SL.b1.where(dnleg); A_hi = SH.v1.where(dnleg); Bl = SL.v1
    C2 = _since(h, B2 + 1, np.maximum)
    retr2 = (C2 - Bl) / (A_hi - Bl)
    ok2 = dnleg & (C2 < A_hi)
    q1 = ok2 & (retr2 <= 0.38) & (c < Bl) & (c.shift(1) >= Bl)
    q2 = ok2 & (retr2 > 0.38) & (retr2 <= 0.5) & (h >= s50 - 0.5 * a) & (c < s50)
    q3 = ok2 & (retr2 >= 0.62) & (h >= s200 - 0.5 * a) & (c < s200)
    ss = pd.Series(False, df.index)
    for r in (q1, q2, q3):
        r = _b(r); ss |= r & (r.groupby(B2).cumsum() == 1)
    s["long"] = sl; s["short"] = ss
    s["stop_long"] = c - 1.5 * a; s["hedef_long"] = c + 3 * a
    s["stop_short"] = c + 1.5 * a; s["hedef_short"] = c - 3 * a
    return s
