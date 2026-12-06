"""B_4 kitap kartı stratejileri (öznel TA kavramları ortak_b.py / ortak.py tanımlarıyla)."""
from ortak_b import *
from ortak_b import _ayna, _bolge_izle
STRATEJILER, KODLANMADI, NOT = {}, {}, {}


def K(kid, nt=""):
    def d(f):
        STRATEJILER[kid] = f
        NOT[kid] = nt
        return f
    return d


def RED(kid, neden):
    KODLANMADI[kid] = neden


# ------------------------------------------------------------------ yardımcılar
def _f(x):
    return x.fillna(False).astype(bool)


def _ilk(x):
    x = _f(x)
    return x & ~x.shift(1, fill_value=False)


def _son(x, k):
    """Son k barda (şimdiki dahil) en az bir kez doğru."""
    return _f(x).astype(float).rolling(k, min_periods=1).max() > 0


def _o(lg=None, sg=None, lc=None, sc=None, **kw):
    r = {}
    for ad, x in (("long_giris", lg), ("short_giris", sg), ("long_cikis", lc), ("short_cikis", sc)):
        if x is not None:
            r[ad] = _f(x)
    r.update(kw)
    return r


def _per(df):
    """Üst zaman dilimi: 4h verisi için günlük, 1d verisi için haftalık."""
    return "D" if (df.index[1] - df.index[0]) < pd.Timedelta("1D") else "W"


def _htf(df, fonk):
    return htf_uygula(df, _per(df), fonk)


def _htf_trend(df):
    return _htf(df, trend_yonu)


def _sr(df):
    return destek_direnc_seviyeleri(df)


def _yak(df, s):
    return seviyeye_yakin(df, s)


def _boga_mum(df):
    return boga_yutan(df) | cekic(df)


def _ayi_mum(df):
    return ayi_yutan(df) | kayan_yildiz(df)


def _hacim_dusuk(df):
    return df.volume < sma(df.volume, V["hacim_n"])


def _bek():
    return V["formasyon_bekleme"]


def _hedef_cikis(df, giris, hedef, yon):
    """Girişte bilinen hedef fiyatı bekleme süresi boyunca tutar (ileriye bakmaz)."""
    h = hedef.where(_ilk(giris)).ffill(limit=2 * _bek())
    return (df.high >= h) if yon == 1 else (df.low <= h)


def _atr_zigzag(df, k, donus=1.0):
    """ATR eşikli zamandan bağımsız dönüş filtresi / nokta-şekil sütunları (nedensel).
    kutu = k*ATR(14); sütun, tersine donus*kutu hareket edince değişir (kapanış bazlı)."""
    c = df.close.to_numpy(float); a = atr(df, V["atr_n"]).to_numpy(); n = len(c)
    d = 0; ref = np.nan; ext = np.nan; lut = np.nan; ldb = np.nan
    fu = np.zeros(n, bool); fd = np.zeros(n, bool); ub = np.zeros(n, bool); db = np.zeros(n, bool)
    for t in range(n):
        if np.isnan(a[t]):
            continue
        b = k * a[t]
        if d == 0:
            if np.isnan(ref):
                ref = c[t]; continue
            if c[t] >= ref + donus * b:
                d = 1; ext = c[t]; fu[t] = True
            elif c[t] <= ref - donus * b:
                d = -1; ext = c[t]; fd[t] = True
        elif d == 1:
            if c[t] > ext:
                if not np.isnan(lut) and ext <= lut < c[t]:
                    ub[t] = True
                ext = c[t]
            elif c[t] <= ext - donus * b:
                lut = ext; d = -1; ext = c[t]; fd[t] = True
        else:
            if c[t] < ext:
                if not np.isnan(ldb) and ext >= ldb > c[t]:
                    db[t] = True
                ext = c[t]
            elif c[t] >= ext + donus * b:
                ldb = ext; d = 1; ext = c[t]; fu[t] = True
    S = lambda x: pd.Series(x, index=df.index)
    return {"flip_up": S(fu), "flip_dn": S(fd), "kir_up": S(ub), "kir_dn": S(db)}


def _fib_giris(df, oranlar=None, band=None, onay=False, guclu=False, hacim=False):
    """Fibonacci geri çekilme girişi. oranlar: seviyeye yakın (g382...), band: (alt, ust) bölgeye değme.
    Yön = son zigzag bacağının yönü (yukarı bacak -> long)."""
    f = fib_seviyeleri(df)
    if band is not None:
        fb = fib_bolgesinde(df, band[0], band[1])
        yak_l = fb == 1; yak_s = fb == -1
    else:
        near = pd.Series(False, index=df.index)
        for r in oranlar:
            near = near | _yak(df, f[f"g{int(round(r * 1000))}"])
        yak_l = near & (f.yon == 1); yak_s = near & (f.yon == -1)
    lg, sg = yak_l, yak_s
    if guclu:
        g = guclu_trend(df); lg = lg & (g == 1); sg = sg & (g == -1)
    if onay:
        lg = lg & _boga_mum(df); sg = sg & _ayi_mum(df)
    if hacim:
        lg = lg & hacim_teyidi(df); sg = sg & hacim_teyidi(df)
    return lg, sg


def _fib_pivot(df, tol_atr, onay):
    f = fib_seviyeleri(df); os_ = onceki_seviyeler(df, _per(df)); a = atr(df, V["atr_n"])
    conf = pd.Series(False, index=df.index)
    for r in (382, 500, 618):
        gl = f[f"g{r}"]; pv = pd.Series(False, index=df.index)
        for ad in ("P", "R1", "S1", "R2", "S2"):
            pv = pv | ((gl - os_[ad]).abs() <= tol_atr * a)
        conf = conf | (_yak(df, gl) & pv)
    lg = conf & (f.yon == 1); sg = conf & (f.yon == -1)
    if onay:
        lg = lg & _boga_mum(df); sg = sg & _ayi_mum(df)
    return lg, sg


def _yuv(df):
    yr = yuvarlak_sayi(df); pc = df.close.shift(1)
    up = (pc < yr.alt) & (df.close >= yr.alt)
    dn = (pc >= yr.ust) & (df.close < yr.ust)
    return yr, up, dn


def _yuv_sahte(df):
    """Yuvarlak seviyenin kapanışla aşılıp en geç sahte_k barda geri alınması. (boğa, ayı)"""
    yr, up, dn = _yuv(df); k = V["sahte_k"]
    lu = yr.alt.where(up).ffill(limit=k); ld = yr.ust.where(dn).ffill(limit=k)
    ayi = (df.close < lu) & (df.close.shift(1) >= lu)
    boga = (df.close > ld) & (df.close.shift(1) <= ld)
    return _f(boga), _f(ayi)


def _yuv_kir_red(df):
    yr, up, dn = _yuv(df); pb = pin_bar(df)
    lg = up | ((pb == 1) & _yak(df, yr.alt))
    sg = dn | ((pb == -1) & _yak(df, yr.ust))
    return lg, sg


def _desen(df):
    """Genel 'desen kırılımı': üçgen, kama, bayrak, range, çift dip/tepe, (ters) baş-omuz."""
    r = range_tespit(df); u = ucgen(df).kirilim; k = kama(df).kirilim; b = bayrak(df).yon
    up = (u == 1) | (k == 1) | (b == 1) | (r.aktif & (df.close > r.ust)) | cift_dip(df).sinyal | ters_bas_omuz(df).sinyal
    dn = (u == -1) | (k == -1) | (b == -1) | (r.aktif & (df.close < r.alt)) | cift_tepe(df).sinyal | bas_omuz(df).sinyal
    return _f(up), _f(dn)


def _bayrak_v(df, direk_atr=None):
    eski = V["direk_atr"]
    if direk_atr is not None:
        V["direk_atr"] = direk_atr
    try:
        return bayrak(df)
    finally:
        V["direk_atr"] = eski


def _kesik5(d):
    z = zigzag(d); w1 = z.p5 - z.p6; w3 = z.p3 - z.p4; w5 = z.p1 - z.p2
    yeni = (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1))
    return ((z.yon == 1) & yeni & (z.p4 > z.p6) & (z.p3 > z.p5) & (z.p2 > z.p5)
            & (w3 > w1) & (w3 > w5) & (z.p1 < z.p3))


def _avwap(df, idx):
    """Çıpalı VWAP: çıpa bar sırası idx (Series, NaN olabilir) .. şimdiki bar, tipik fiyat x hacim."""
    tp = ((df.high + df.low + df.close) / 3).to_numpy(float); v = df.volume.to_numpy(float)
    PV = np.concatenate([[0.0], np.cumsum(tp * v)]); VV = np.concatenate([[0.0], np.cumsum(v)])
    ia = idx.to_numpy(float); n = len(df); out = np.full(n, np.nan)
    ok = ~np.isnan(ia)
    i = np.where(ok, ia, 0).astype(int); t = np.arange(n)
    den = VV[t + 1] - VV[i]
    good = ok & (i <= t) & (den > 0)
    out[good] = (PV[t + 1][good] - PV[i][good]) / den[good]
    return pd.Series(out, index=df.index)


def _ha_renk(df):
    hc = ((df.open + df.high + df.low + df.close) / 4).to_numpy(float); o = df.open.to_numpy(float)
    ho = np.empty(len(df)); ho[0] = (o[0] + df.close.iloc[0]) / 2
    for t in range(1, len(df)):
        ho[t] = (ho[t - 1] + hc[t - 1]) / 2
    return pd.Series(hc > ho, index=df.index)


def _cmf(df, n):
    mfm = ((df.close - df.low) - (df.high - df.close)) / (df.high - df.low).replace(0, np.nan)
    return (mfm * df.volume).rolling(n).sum() / df.volume.rolling(n).sum()


def _seri_div(df, N):
    """N ardışık tepede (dipte) osilatör (RSI) teyit etmiyor: N-1 ardışık uyumsuzluk."""
    n = V["pivot_n"]; dv = divergence(df, "rsi"); out = {}
    for ad, pf, flag in (("ayi", pivot_tepe, dv.ayi), ("boga", pivot_dip, dv.boga)):
        ev = pf(df, n).dropna().index
        fl = flag.reindex(ev, fill_value=False).astype(int)
        run = fl.groupby((fl == 0).cumsum()).cumsum()
        out[ad] = (run >= N - 1).reindex(df.index, fill_value=False)
    return out["boga"], out["ayi"]


# ================================================================== KARTLAR
# ---- 235.4 zamandan bağımsız ATR eşikli dönüş filtresi
@K("c-kartlar#235.4", "kartta eşik yok -> atr_kat=2.0 x ATR(14) dönüş eşiği; giriş = sütun/yön değişimi (dönüş kaydı); kart kısa zaman dilimi")
def _(df):
    d = _atr_zigzag(df, V["atr_kat"], 1.0)
    return _o(d["flip_up"], d["flip_dn"])


# ---- 1.1
@K("d-kartlar#1.1", "seviye = en yakın S/R (kartta yok); yeniden test 20 bar (retest_bakis), sahte kırılım 3 bar (sahte_k); retest veya sahte kırılım dönüşü giriş")
def _(df):
    lg = retest(df, None, 1) | sahte_kirilim(df, None, -1)
    sg = retest(df, None, -1) | sahte_kirilim(df, None, 1)
    return _o(lg, sg)


# ---- 1.6
@K("d-kartlar#1.6", "RSI(14), pivot_n=5 onaylı pivotlar, div_max_bar=60 (kartta yok -> varsayılan); boğa uyumsuzluk long, ayı short")
def _(df):
    dv = divergence(df, "rsi")
    return _o(dv.boga, dv.ayi)


# ---- 3.3
@K("d-kartlar#3.3", "kırılım = kapanışla en yakın S/R kırılımı; üst TF trend = htf trend_yonu (4h->günlük, 1d->haftalık); hizalanmayan sinyal alınmaz; kart kısa zaman dilimi")
def _(df):
    t = _htf_trend(df)
    return _o(kirilim(df, None, 1) & (t == 1), kirilim(df, None, -1) & (t == -1))


# ---- 6.1
@K("d-kartlar#6.1", "ADX 20 yukarı kesişi ve +DI/-DI kesişi kırılımla aynı 3 barlık pencerede (sahte_k, kartta pencere yok); kırılım = üçgen kırılımı veya sıkışma sonrası Donchian(20) kırılımı; ADX 20 kartta")
def _(df):
    a, p, m = adx(df, V["adx_n"]); k = V["sahte_k"]; dc = donchian(df, V["kanal_n"])
    sk = sikisma(df).shift(1, fill_value=False); u = ucgen(df).kirilim
    bu = (u == 1) | (sk & (df.close > dc[0])); bd = (u == -1) | (sk & (df.close < dc[1]))
    ac = _son(yukari_kesti(a, 20), k)
    lg = _ilk(_son(bu, k) & ac & _son(yukari_kesti(p, m), k) & (p > m))
    sg = _ilk(_son(bd, k) & ac & _son(yukari_kesti(m, p), k) & (m > p))
    return _o(lg, sg)


# ---- 6.3
@K("d-kartlar#6.3", "ADX<20 (kartta); 'DI düşük' kartta sayı yok -> DI < adx_esik(25); range kenarı = range_kenari; hedef range ortası; ADX 20 yukarı kesince çıkış; stop 'range dışı' yerine varsayılan 2xATR")
def _(df):
    a, p, m = adx(df, V["adx_n"]); r = range_tespit(df)
    dus = (a < 20) & (p < V["adx_esik"]) & (m < V["adx_esik"]); kn = range_kenari(df)
    cik = yukari_kesti(a, 20)
    return _o(dus & (kn == 1), dus & (kn == -1), (df.close >= r.orta) | cik, (df.close <= r.orta) | cik)


# ---- 8.1
@K("d-kartlar#8.1", "tek dereceli zigzag 0-1-2-3-4-5: itki kuralları + 3. bacak en uzun + 5. bacak 3. bacak ucunu aşamıyor (kesik 5); kartta işlem yönü yok -> zayıflama sonrası ters yön (yukarı itki -> short)")
def _(df):
    return _o(_kesik5(_ayna(df)), _kesik5(df))


# ---- 8.2
@K("d-kartlar#8.2", "üst TF itki yönü = htf elliott itki5 son yönü; alt TF'de aynı yönde tamamlanan 5 bacak (elliott itki5) işlem sinyali (kartta yön yok -> aynı yön)")
def _(df):
    yon = _htf(df, lambda h: elliott(h).itki5.replace(0, np.nan).ffill().fillna(0))
    e = elliott(df).itki5
    return _o((e == 1) & (yon == 1), (e == -1) & (yon == -1))


RED("d-kartlar#8.6", "tanımsız kavram: tam Elliott sayımı (3 bacaklı düzeltme sayımı, fraktal dalga sayımı)")
RED("d-kartlar#20.4", "çoklu varlık (M)")
RED("d-kartlar#30.0", "vadeli verisi yok (F); çoklu varlık (M)")


# ---- 30.1
@K("d-kartlar#30.1", "olağandışı hacim = asiri_hacim (1.5x SMA20); tek yönlü sert hareket = itki_mumu; tersine giriş (ilk hareketin geri alınması); kart kısa zaman dilimi")
def _(df):
    it = itki_mumu(df); hv = asiri_hacim(df)
    return _o((it == -1) & hv, (it == 1) & hv)


# ---- 38.4
@K("d-kartlar#38.4", "Fib geri çekilme bandı 0.382-0.618 (kartta); yön = son zigzag bacağı")
def _(df):
    return _o(*_fib_giris(df, band=(0.382, 0.618)))


# ---- 41.0
@K("d-kartlar#41.0", "EMA eğimi = trend_yonu (kartta EMA periyodu yok); S/R yakınlığı = seviyeye_yakin(0.5 ATR); long: boğa yutan + trend yukarı + destek yakın; short aynası")
def _(df):
    t = trend_yonu(df); sr = _sr(df)
    return _o(boga_yutan(df) & (t == 1) & _yak(df, sr.destek), ayi_yutan(df) & (t == -1) & _yak(df, sr.direnc))


# ---- 46.5
@K("d-kartlar#46.5", "yuvarlak seviye = yuvarlak_sayi (fiyat ölçeğine göre normalize); üst gölgeli = kayan_yildiz seviyenin altında short, alt gölgeli = cekic seviyenin üstünde long")
def _(df):
    yr = yuvarlak_sayi(df)
    return _o(cekic(df) & _yak(df, yr.alt), kayan_yildiz(df) & _yak(df, yr.ust))


RED("d-kartlar#49.0", "filtre: giriş yok")


# ---- 49.6
@K("d-kartlar#49.6", "kırılan seviyeye geri çekilmede limit giriş = retest (en yakın S/R, 20 bar içinde gelmezse iptal = retest_bakis); iki yön simetrik; kart kısa zaman dilimi")
def _(df):
    return _o(retest(df, None, 1), retest(df, None, -1))


RED("d-kartlar#54.5", "filtre: giriş yok")


# ---- 55.0
@K("d-kartlar#55.0", "rejim = rejim() (SMA50/200); boğa: RSI(14) önceki bar 40-50'de ve yukarı dönüş long, RSI>=80 kâr al; ayı: önceki bar 55-65'te ve aşağı dönüş short, RSI<=30 kapat")
def _(df):
    r = rsi(df.close, V["rsi_n"]); rj = rejim(df); p = r.shift(1)
    lg = (rj == 1) & (p >= 40) & (p <= 50) & (r > p)
    sg = (rj == -1) & (p >= 55) & (p <= 65) & (r < p)
    return _o(lg, sg, r >= 80, r <= 30)


# ---- 55.1
@K("d-kartlar#55.1", "RSI(14) uyumsuzluk onay barında RSI ayı bölgesi 55-65 (short) / boğa bölgesi 40-50 (long) içinde")
def _(df):
    dv = divergence(df, "rsi"); r = rsi(df.close, V["rsi_n"])
    return _o(dv.boga & (r >= 40) & (r <= 50), dv.ayi & (r >= 55) & (r <= 65))


RED("d-kartlar#63.0", "saat penceresi (Z)")
RED("d-kartlar#63.2", "filtre: giriş yok")


# ---- 63.5
@K("d-kartlar#63.5", "'önceki yapı seviyesi' = son onaylı pivot tepe/dip; sahte kırılım 3 bar (sahte_k); ters yönde giriş")
def _(df):
    sp = son_pivotlar(df)
    return _o(sahte_kirilim(df, sp.dip1, -1), sahte_kirilim(df, sp.tepe1, 1))


RED("d-kartlar#63.6", "filtre: giriş yok")


# ---- 66.0
@K("d-kartlar#66.0", "güçlü trend = guclu_trend (ADX>=25); seviyeler 0.382/0.5/0.618 (kartta) seviyeye yakın 0.5 ATR; dönüş mumu = yutan veya çekiç/kayan yıldız (kartta tanım yok)")
def _(df):
    return _o(*_fib_giris(df, oranlar=(0.382, 0.5, 0.618), onay=True, guclu=True))


# ---- 66.1
@K("d-kartlar#66.1", "geri çekilme seviyeleri (son bacak p2->p1) ile uzantı seviyeleri (aynı yönlü önceki bacak p4->p3, 1.272/1.618) %1 (kartta) fiyat toleransında çakışır; çakışma seviyesine değen bar giriş; sinyal ölçekleme yok")
def _(df):
    z = zigzag(df); tol = 0.01 * df.close; conf = pd.Series(False, index=df.index)
    for r in V["fib_geri"]:
        gl = z.p1 - r * (z.p1 - z.p2); cf = pd.Series(False, index=df.index)
        for q in V["fib_uzanti"]:
            cf = cf | ((gl - (z.p4 + q * (z.p3 - z.p4))).abs() <= tol)
        conf = conf | (_yak(df, gl) & cf)
    return _o(conf & (z.yon == 1), conf & (z.yon == -1))


RED("d-kartlar#66.2", "filtre: giriş yok")


# ---- 66.3
@K("d-kartlar#66.3", "pivot = önceki günlük (4h) / haftalık (1d) klasik pivotlar (P,R1,S1,R2,S2); fib 0.382/0.5/0.618; çakışma toleransı kartta yok -> yakin_atr 0.5 ATR; yön = son bacak")
def _(df):
    return _o(*_fib_pivot(df, V["yakin_atr"], False))


# ---- 66.5
@K("d-kartlar#66.5", "range = range_tespit; iç seviyeler %38.2 (alt kenardan, long) ve %61.8 (short) (kartta yön yok -> ortalamaya dönüş); hedef dış kenar, stop dış kenarın ötesi (kapanışla)")
def _(df):
    r = range_tespit(df); h = r.ust - r.alt
    l38 = r.alt + 0.382 * h; l62 = r.alt + 0.618 * h
    return _o(r.aktif & _yak(df, l38), r.aktif & _yak(df, l62),
              (df.high >= r.ust) | (df.close < r.alt), (df.low <= r.alt) | (df.close > r.ust))


# ---- 66.6
@K("d-kartlar#66.6", "fib 0.382/0.618 seviyesine değen + hacim_teyidi (1.5x); yön = son bacak; kart kısa zaman dilimi (gün içi swing yerine zigzag bacağı)")
def _(df):
    return _o(*_fib_giris(df, oranlar=(0.382, 0.618), hacim=True))


# ---- 67.0
@K("d-kartlar#67.0", "dar konsolidasyon = range_tespit; kırılım mumu = itki_mumu + hacim_teyidi; yalnız kırılım yönünde")
def _(df):
    r = range_tespit(df); it = itki_mumu(df); hv = hacim_teyidi(df)
    return _o(r.aktif & (df.close > r.ust) & (it == 1) & hv, r.aktif & (df.close < r.alt) & (it == -1) & hv)


# ---- 67.3
@K("d-kartlar#67.3", "bayrak() (direk 4 ATR varsayılan); hedef = sinyal kapanışı +/- direk boyu (formasyon_bekleme 20 bar x2 içinde)")
def _(df):
    b = bayrak(df); gl = b.yon == 1; gs = b.yon == -1
    return _o(gl, gs, _hedef_cikis(df, gl, df.close + b.direk, 1), _hedef_cikis(df, gs, df.close - b.direk, -1))


# ---- 67.4
@K("d-kartlar#67.4", "stop-buy 'birkaç tik' kartta sayı yok: tampon 0; giriş = kapanışla en yakın direnç/destek kırılımı (iki yön simetrik); kart kısa zaman dilimi")
def _(df):
    return _o(kirilim(df, None, 1), kirilim(df, None, -1))


RED("d-kartlar#76.1", "filtre: giriş yok")


# ---- 76.3
@K("d-kartlar#76.3", "yutan mum + bağlam: önceki trend ters (trend_yonu) ve en yakın destek/direnç yakınında (0.5 ATR)")
def _(df):
    t = trend_yonu(df); sr = _sr(df)
    return _o(boga_yutan(df) & (t == -1) & _yak(df, sr.destek), ayi_yutan(df) & (t == 1) & _yak(df, sr.direnc))


# ---- 78.1
@K("d-kartlar#78.1", "kutu = atr_kat(2.0) x ATR(14), dönüş 3 kutu (kartta sayı yok; klasik 3 kutu); X sütunu önceki X tepesini aşınca long, O sütunu önceki O dibini aşınca short")
def _(df):
    d = _atr_zigzag(df, V["atr_kat"], 3.0)
    return _o(d["kir_up"], d["kir_dn"])


# ---- 78.4
@K("d-kartlar#78.4", "harmonik() Gartley (b=.618, d=.786, c=.382-.886), oran toleransı harmonik_tol=%8 (walk-forward yok); D onay barında ters yön")
def _(df):
    h = harmonik(df).gartley
    return _o(h == 1, h == -1)


# ---- 79.2
@K("d-kartlar#79.2", "bayrak() ortak tanımı (direk 4 ATR, 5-15 bar, hacim düşük); kırılım direk yönünde")
def _(df):
    b = bayrak(df).yon
    return _o(b == 1, b == -1)


RED("d-kartlar#84.3", "vadeli verisi yok (F); çoklu varlık (M)")


# ---- 91.1
@K("d-kartlar#91.1", "%50 = fib g500; 'tutunma' = bar seviye bandına değer ve bacak yönünde kapanır; yön = son bacak")
def _(df):
    f = fib_seviyeleri(df); n = _yak(df, f.g500)
    return _o(n & (f.yon == 1) & (df.close > f.g500), n & (f.yon == -1) & (df.close < f.g500))


RED("d-kartlar#91.2", "filtre: giriş yok")


# ---- 91.3
@K("d-kartlar#91.3", "kutu = atr_kat(2.0) x ATR(14), dönüş 3 kutu (kartta yok); yeni X sütunu önceki X'in üstüne çıkınca long, tersi short")
def _(df):
    d = _atr_zigzag(df, V["atr_kat"], 3.0)
    return _o(d["kir_up"], d["kir_dn"])


RED("d-kartlar#91.5", "tanımsız kavram: tam Elliott sayımı (4. dalga tahmini)")


# ---- 94.0
@K("d-kartlar#94.0", "önemli seviye = en yakın S/R; hacim artışı = hacim_teyidi (1.5x SMA20); kırılım yönünde giriş, çıkış varsayılan; kart kısa zaman dilimi")
def _(df):
    hv = hacim_teyidi(df)
    return _o(kirilim(df, None, 1) & hv, kirilim(df, None, -1) & hv)


# ---- 94.2
@K("d-kartlar#94.2", "gösterge = RSI(14) (kartta yok); tetik kartta tanımsız: uyumsuzluğun pivot onay barı (momentum dönüşünün teyidi) tetik sayıldı")
def _(df):
    dv = divergence(df, "rsi")
    return _o(dv.boga, dv.ayi)


RED("d-kartlar#99.1", "filtre: giriş yok")


# ---- 100.0
@K("d-kartlar#100.0", "range_kenari() (alt kenar +1); 'reddedildi' = kapanış yönü (long: kapanış>açılış, short: kapanış<açılış); çıkış varsayılan; kart kısa zaman dilimi (15m scalp)")
def _(df):
    kn = range_kenari(df)
    return _o((kn == 1) & (df.close > df.open), (kn == -1) & (df.close < df.open))


# ---- 104.0
@K("d-kartlar#104.0", "RSI(14) uyumsuzluk + kırılım onayı = uyumsuzluktan sonra 20 bar (formasyon_bekleme) içinde son pivot tepe (dip) kapanışla kırılır")
def _(df):
    dv = divergence(df, "rsi"); sp = son_pivotlar(df)
    return _o(_son(dv.boga, _bek()) & kirilim(df, sp.tepe1, 1), _son(dv.ayi, _bek()) & kirilim(df, sp.dip1, -1))


# ---- 104.1
@K("d-kartlar#104.1", "RSI(14) gizli uyumsuzluk; trend = trend_yonu (gizli boğa + trend yukarı long, tersi short)")
def _(df):
    dv = divergence(df, "rsi"); t = trend_yonu(df)
    return _o(dv.gizli_boga & (t == 1), dv.gizli_ayi & (t == -1))


RED("d-kartlar#105.1", "filtre: giriş yok")


# ---- 105.2
@K("d-kartlar#105.2", "kanal() paralel kanal; hızlı hareket = itki_mumu; kanal dışı kapanış yükselen kanal üstünde short, düşen kanal altında long (karşı yön)")
def _(df):
    ch = kanal(df); it = itki_mumu(df)
    sg = (ch.yon == 1) & kirilim(df, ch.ust, 1) & (it == 1)
    lg = (ch.yon == -1) & kirilim(df, ch.alt, -1) & (it == -1)
    return _o(lg, sg)


# ---- 105.4
@K("d-kartlar#105.4", "trend çizgisi = trend_cizgisi (düşen: ust, yükselen: alt); hız = |close.diff(roc_n=10)| önceki 10 barlık hızdan küçük; kapanış çizgiye yakın (0.5 ATR) -> sahte kırılım, ters yönde giriş")
def _(df):
    tc = trend_cizgisi(df); hiz = df.close.diff(V["roc_n"]).abs()
    zayif = hiz.shift(1) < hiz.shift(1 + V["roc_n"]); a = atr(df, V["atr_n"]); yk = V["yakin_atr"] * a
    ust = tc.ust.where(tc.ust_egim < 0); alt = tc.alt.where(tc.alt_egim > 0)
    sg = kirilim(df, ust, 1, tc.ust_egim) & zayif & ((df.close - ust).abs() <= yk)
    lg = kirilim(df, alt, -1, tc.alt_egim) & zayif & ((df.close - alt).abs() <= yk)
    return _o(lg, sg)


# ---- 105.6
@K("d-kartlar#105.6", "hız = |fiyat farkı|/bar; mevcut hareket (son pivottan) hızı, önceki aynı yönlü bacaktan (p3->p2) düşük ve fiyat o bacağın ucuna (p2) yaklaşıyor (0.5 ATR) -> karşı yönde giriş; 'belirgin' kartta sayı yok (düşük olması yeter); kart kısa zaman dilimi")
def _(df):
    z = zigzag(df); t = pd.Series(np.arange(len(df), dtype=float), index=df.index)
    now = (df.close - z.p1).abs() / (t - z.i1).replace(0, np.nan)
    prev = (z.p2 - z.p3).abs() / (z.i2 - z.i3)
    yak = _yak(df, z.p2); h = now < prev
    return _o((z.yon == 1) & h & yak, (z.yon == -1) & h & yak)


# ---- 110.0
@K("d-kartlar#110.0", "pin_bar; seviye = en yakın S/R, yükselen/düşen trend çizgisi veya son swing dip/tepe (0.5 ATR yakınlık); giriş pin bar kapanışında")
def _(df):
    pb = pin_bar(df); sr = _sr(df); tc = trend_cizgisi(df); sp = son_pivotlar(df)
    sl = _yak(df, sr.destek) | _yak(df, tc.alt.where(tc.alt_egim > 0)) | _yak(df, sp.dip1)
    ss = _yak(df, sr.direnc) | _yak(df, tc.ust.where(tc.ust_egim < 0)) | _yak(df, sp.tepe1)
    return _o((pb == 1) & sl, (pb == -1) & ss)


RED("d-kartlar#111.4", "vadeli verisi yok (F)")


# ---- 116.3
@K("d-kartlar#116.3", "dikdörtgen = SMA20, SMA200, önceki kapanış ve gün içi aralık (önceki bar H/L) seviyelerinin zarfı; kapanışla yukarı/aşağı kırılım; stop 'önceki mum karşısı' yerine varsayılan 2xATR; kart kısa zaman dilimi")
def _(df):
    m20 = sma(df.close, V["ma_kisa"]); m200 = sma(df.close, V["ma_cok_uzun"])
    ust = pd.concat([m20, m200, df.high], axis=1).max(axis=1); alt = pd.concat([m20, m200, df.low], axis=1).min(axis=1)
    return _o(kirilim(df, ust, 1), kirilim(df, alt, -1))


RED("d-kartlar#119.0", "filtre: giriş yok")


# ---- 119.1
@K("d-kartlar#119.1", "kırılan direnç(arz) bölgesi = en yakın S/R +/- 0.5 ATR (retest tanımı); yalnız long (kart alıcı tarafı)")
def _(df):
    return _o(retest(df, None, 1))


RED("d-kartlar#119.2", "saat penceresi (Z)")


# ---- 119.5
@K("d-kartlar#119.5", "bölge = arz_talep_bolgesi; reddetme = pin_bar; talep bölgesinde alt fitil long, arz bölgesinde üst fitil short")
def _(df):
    az = arz_talep_bolgesi(df); pb = pin_bar(df)
    return _o((pb == 1) & bolgede(df, az.boga_alt, az.boga_ust), (pb == -1) & bolgede(df, az.ayi_alt, az.ayi_ust))


# ---- 121.0
@K("d-kartlar#121.0", "mum = yutan veya çekiç/kayan yıldız; trend = trend_yonu aynı yönde; seviye = en yakın destek/direnç (0.5 ATR)")
def _(df):
    t = trend_yonu(df); sr = _sr(df)
    return _o(_boga_mum(df) & (t == 1) & _yak(df, sr.destek), _ayi_mum(df) & (t == -1) & _yak(df, sr.direnc))


# ---- 122.0
@K("d-kartlar#122.0", "hacim >= 2x son N=20 (hacim_n) bar ortalaması (kartta 2 kat, N yok); aksi halde girilmez; kırılım = en yakın S/R kapanış kırılımı; iki yön")
def _(df):
    hv = df.volume >= 2 * df.volume.shift(1).rolling(V["hacim_n"]).mean()
    return _o(kirilim(df, None, 1) & hv, kirilim(df, None, -1) & hv)


# ---- 122.2
@K("d-kartlar#122.2", "kırılım mumu kendi aralığının üst %25'inde (short: alt %25) kapanır ve gövde yönü kırılım yönünde; kırılım = en yakın S/R")
def _(df):
    rg = df.high - df.low
    ust = (df.close >= df.low + 0.75 * rg) & (df.close > df.open)
    alt = (df.close <= df.low + 0.25 * rg) & (df.close < df.open)
    return _o(kirilim(df, None, 1) & ust, kirilim(df, None, -1) & alt)


# ---- 130.4
@K("d-kartlar#130.4", "N = sahte_k 3 bar; seviye = en yakın S/R; kırılım geri alınırsa ters yönde giriş (fade)")
def _(df):
    return _o(sahte_kirilim(df, None, -1), sahte_kirilim(df, None, 1))


RED("d-kartlar#131.0", "filtre: giriş yok")
RED("d-kartlar#131.1", "filtre: giriş yok")
RED("d-kartlar#131.2", "filtre: giriş yok")
RED("d-kartlar#131.3", "saat penceresi (Z)")


# ---- 138.3
@K("d-kartlar#138.3", "başarısız kırılım = sahte_kirilim (en yakın S/R, 3 bar); ters yönde giriş; 'mutasyon' kategorileri kodlanmadı")
def _(df):
    return _o(sahte_kirilim(df, None, -1), sahte_kirilim(df, None, 1))


# ---- 138.4
@K("d-kartlar#138.4", "ikinci/üçüncü test = kırılan S/R kümesinde kırılım öncesi dokunuş sayısı 2 veya 3 (destek_direnc dokunus kolonu); kapanış kırılımı")
def _(df):
    sr = _sr(df)
    dd = sr.direnc_dokunus.shift(1).isin([2, 3]); ds = sr.destek_dokunus.shift(1).isin([2, 3])
    return _o(kirilim(df, sr.direnc, 1) & dd, kirilim(df, sr.destek, -1) & ds)


# ---- 138.5
@K("d-kartlar#138.5", "desen = üçgen/kama/bayrak/range/çift dip-tepe/baş-omuz kırılımı (ortak tanımlar); üst TF (4h->günlük, 1d->haftalık) trend_yonu aynı yönde")
def _(df):
    up, dn = _desen(df); t = _htf_trend(df)
    return _o(up & (t == 1), dn & (t == -1))


# ---- 142.3
@K("d-kartlar#142.3", "eşit tepe/dip tolerans 0.2 ATR (kartta); süpürme + geri kapanış = likidite_supurme; yuvarlak seviye süpürmesi = yuvarlak_sayi seviyesinin aşılıp 3 barda geri alınması; getiri dağılımı ölçümü yerine giriş")
def _(df):
    e = esit_tepe_dip(df, tol_atr=0.2); sw = likidite_supurme(df); yb, ya = _yuv_sahte(df)
    lg = ((sw == 1) & e.dip.shift(1, fill_value=False)) | yb
    sg = ((sw == -1) & e.tepe.shift(1, fill_value=False)) | ya
    return _o(lg, sg)


# ---- 144.3
@K("d-kartlar#144.3", "yapı tepe-dip sırasını bozan kapanış = CHoCH (yapi_kirilimi); trend çizgisi ayrıca kodlanmadı")
def _(df):
    c = choch(df)
    return _o(c == 1, c == -1)


# ---- 146.0
@K("d-kartlar#146.0", "son zigzag bacağı süresi x (0.618, 1.0, 1.618) (kartta örnek oranlar); pencere genişliği kartta yok -> pivot_n=5 bar; dönüş günü adayında trend çizgisi kırılımı veya sahte kırılım (pivot) ile giriş")
def _(df):
    z = zigzag(df); t = pd.Series(np.arange(len(df), dtype=float), index=df.index)
    dist = t - z.i1; dur = z.i1 - z.i2; cand = pd.Series(False, index=df.index)
    for r in (0.618, 1.0, 1.618):
        cand = cand | ((dist - r * dur).abs() <= V["pivot_n"])
    tc = trend_cizgisi(df); sp = son_pivotlar(df)
    kl = kirilim(df, tc.ust.where(tc.ust_egim < 0), 1, tc.ust_egim)
    ks = kirilim(df, tc.alt.where(tc.alt_egim > 0), -1, tc.alt_egim)
    return _o(cand & (kl | sahte_kirilim(df, sp.dip1, -1)), cand & (ks | sahte_kirilim(df, sp.tepe1, 1)))


# ---- 146.1
@K("d-kartlar#146.1", "projeksiyon: son 3 zigzag üçlüsü (A,B,C) için C + r x (B-A), r = 0.618/1.0/1.618 (kartta örnek); en az 2 projeksiyon 0.5 ATR içinde çakışırsa küme; kümeye değince projeksiyon yönünün tersine giriş; sinyal gücü ölçeklenmedi")
def _(df):
    z = zigzag(df); tol = V["yakin_atr"] * atr(df, V["atr_n"]); P = []
    for A, B, C in ((z.p3, z.p2, z.p1), (z.p4, z.p3, z.p2), (z.p5, z.p4, z.p3)):
        for r in (0.618, 1.0, 1.618):
            P.append((C + r * (B - A), np.sign(B - A)))
    lg = pd.Series(False, index=df.index); sg = lg.copy()
    for j, (Lj, sj) in enumerate(P):
        cnt = pd.Series(0, index=df.index)
        for k, (Lk, _s) in enumerate(P):
            if k != j:
                cnt = cnt + ((Lk - Lj).abs() <= tol).astype(int)
        t = _yak(df, Lj) & (cnt >= 1)
        lg = lg | (t & (sj < 0)); sg = sg | (t & (sj > 0))
    return _o(lg, sg)


# ---- 146.4
@K("d-kartlar#146.4", "pivot onayı için pivot_n=5 bar beklenir; onaylı dipte long, onaylı tepede short (gecikme maliyeti ölçümü kodlanmadı)")
def _(df):
    n = V["pivot_n"]
    return _o(pivot_dip(df, n).notna(), pivot_tepe(df, n).notna())


# ---- 149.2
@K("d-kartlar#149.2", "yuvarlak_sayi seviyesi (ölçeğe normalize); kırılım = kapanışla seviye aşımı, reddetme = pin_bar + seviyeye yakın; rastgele seviye karşılaştırması kodlanmadı")
def _(df):
    return _o(*_yuv_kir_red(df))


# ---- 150.2
@K("d-kartlar#150.2", "harmonik() Gartley/Yarasa/Kelebek/Yengeç (AB=CD hariç), tolerans %8; D onay barında ters yön")
def _(df):
    h = harmonik(df)[["gartley", "yarasa", "kelebek", "yengec"]]
    return _o((h == 1).any(axis=1), (h == -1).any(axis=1))


# ---- 151.3
@K("d-kartlar#151.3", "1h filtre = üst TF trend_yonu (4h->günlük, 1d->haftalık); geri çekilme = geri_cekilme(EMA20/50); momentum dönüşü = mum yönü (long: kapanış>açılış); kart kısa zaman dilimi")
def _(df):
    t = _htf_trend(df); gc = geri_cekilme(df)
    return _o((t == 1) & (gc == 1) & (df.close > df.open), (t == -1) & (gc == -1) & (df.close < df.open))


# ---- 152.0
@K("d-kartlar#152.0", "yalnız long (alım): dip alımı = destek yakın + kapanış açılış üstü; momentum = yeni zirve/direnç kapanış kırılımı; iki aile tek sinyalde birleşik (ayrı rapor kodlanmadı)")
def _(df):
    sr = _sr(df)
    return _o((_yak(df, sr.destek) & (df.close > df.open)) | kirilim(df, None, 1))


RED("d-kartlar#153.1", "filtre: giriş yok")


# ---- 153.0
@K("d-kartlar#153.0", "likidite_supurme: dip altına sarkıp geri kapanış long, tepe üstüne sarkıp geri kapanış short")
def _(df):
    s = likidite_supurme(df)
    return _o(s == 1, s == -1)


# ---- 153.4
@K("d-kartlar#153.4", "FVG bölgesine ilk değme; kademeli yaklaşım = son baz_n=3 barda itki_mumu yok (ani hareket = itki_mumu)")
def _(df):
    fv = fvg(df); kad = itki_mumu(df).abs().rolling(V["baz_n"]).max() == 0
    return _o(_ilk(bolgede(df, fv.boga_alt, fv.boga_ust) & kad), _ilk(bolgede(df, fv.ayi_alt, fv.ayi_ust) & kad))


# ---- 153.5
@K("d-kartlar#153.5", "likidite_supurme sonrası 20 bar (formasyon_bekleme) içinde oluşan ilk FVG (süpürme yönünün tersi: dip süpürmesi sonrası boğa FVG); fiyat FVG'ye dönünce giriş; stop varsayılan")
def _(df):
    sw = likidite_supurme(df); fv = fvg(df); ar = pd.Series(np.arange(len(df), dtype=float), index=df.index)
    out = []
    for yon, alt, ust in ((1, fv.boga_alt, fv.boga_ust), (-1, fv.ayi_alt, fv.ayi_ust)):
        yeni = alt.notna() & (alt != alt.shift(1)); cnt = yeni.cumsum()
        si = ar.where(sw == yon).ffill(); c0 = cnt.where(sw == yon).ffill()
        ilk = (cnt - c0 == 1) & ((ar - si) <= _bek())
        out.append(_ilk(bolgede(df, alt, ust) & ilk))
    return _o(out[0], out[1])


RED("d-kartlar#166.0", "çoklu varlık (M)")


# ---- 167.3
@K("d-kartlar#167.3", "aday kırılım = en yakın S/R kapanış kırılımı; ilk 3 bar (kartta) içinde geri alınırsa ters sinyal")
def _(df):
    return _o(sahte_kirilim(df, None, -1, k=3), sahte_kirilim(df, None, 1, k=3))


# ---- 169.0
@K("d-kartlar#169.0", "likidite_supurme sonrası 20 bar içinde order_block bölgesinin orta eşiğine (alt+üst)/2 dönüş ve bölge üstünde kapanış (tepki); stop blok ucu yerine varsayılan; kart kısa zaman dilimi")
def _(df):
    sw = likidite_supurme(df); ob = order_block(df); b = _bek()
    lg = _son(sw == 1, b) & ob.boga_alt.notna() & (df.low <= (ob.boga_alt + ob.boga_ust) / 2) & (df.close > ob.boga_alt) & (df.close > df.open)
    sg = _son(sw == -1, b) & ob.ayi_alt.notna() & (df.high >= (ob.ayi_alt + ob.ayi_ust) / 2) & (df.close < ob.ayi_ust) & (df.close < df.open)
    return _o(lg, sg)


def _propulsion(df):
    ob = order_block(df); oa = ob.boga_alt.to_numpy(); ou = ob.boga_ust.to_numpy()
    o = df.open.to_numpy(float); h = df.high.to_numpy(float); l = df.low.to_numpy(float); c = df.close.to_numpy(float)
    n = len(df); sig = np.zeros(n, bool); faz = 0; t0 = 0; pa = pu = np.nan; ust0 = np.nan; yukari = False; b = _bek()
    for t in range(n):
        if faz == 0:
            if not np.isnan(oa[t]) and l[t] <= ou[t]:
                faz = 1; t0 = t; ust0 = ou[t]; yukari = False
        elif faz == 1:
            if t - t0 > b:
                faz = 0; continue
            if c[t] > ust0:
                yukari = True
            if yukari and c[t] < o[t]:
                pa = l[t]; pu = h[t]; faz = 2; t0 = t
        else:
            if t - t0 > b or c[t] < pa:
                faz = 0; continue
            if l[t] <= pu and c[t] > pu:
                sig[t] = True; faz = 0
    return pd.Series(sig, index=df.index)


# ---- 169.3
@K("d-kartlar#169.3", "order_block'a ilk dönüş sonrası, yukarı hareketten sonraki ilk aşağı kapanan mum = propulsion blok [low,high]; bloğa ikinci dönüşte üst seviyeden tepki (düşük bloğa değip üstünde kapanış) long; her aşama 20 bar (formasyon_bekleme) içinde; ayı simetriği ayna ile")
def _(df):
    return _o(_propulsion(df), _propulsion(_ayna(df)))


# ---- 169.5
@K("d-kartlar#169.5", "breaker = kapanışla geçersizleşen order_block bölgesine karşı yönden retest (retest_bakis 20): ayı OB yukarı kırılınca üstünden dönüş long, boğa OB aşağı kırılınca short")
def _(df):
    ob = order_block(df)
    return _o(retest(df, ob.ayi_ust.ffill(), 1), retest(df, ob.boga_alt.ffill(), -1))


RED("d-kartlar#171.2", "filtre: giriş yok")
RED("d-kartlar#171.3", "çoklu varlık (M)")
RED("d-kartlar#171.4", "filtre: giriş yok")


# ---- 175.2
@K("d-kartlar#175.2", "seviyeler 0.382/0.5/0.618 (kartta) seviyeye yakın 0.5 ATR; yön = son bacak; onay mumu kartta yok")
def _(df):
    return _o(*_fib_giris(df, oranlar=(0.382, 0.5, 0.618)))


# ---- 179.0
@K("d-kartlar#179.0", "bayrak() ortak tanımı (direk 4 ATR, 5-15 bar, hacim düşük); kırılım trend yönünde")
def _(df):
    b = bayrak(df).yon
    return _o(b == 1, b == -1)


# ---- 179.1
@K("d-kartlar#179.1", "bayrak() girişi; yuvarlak tepe = yuvarlak_dip'in ayna tanımı (long bayrakta tepe, short bayrakta dip) varsa işlem alınmaz")
def _(df):
    b = bayrak(df).yon; yt = yuvarlak_dip(_ayna(df)).olusum; yd = yuvarlak_dip(df).olusum
    return _o((b == 1) & ~yt, (b == -1) & ~yd)


# ---- 180.0
@K("d-kartlar#180.0", "kutu = range_tespit (20 bar, <=5 ATR, ADX<25); 'zirve sonrası' = kutudan önceki 20 barlık zirve kutu tepesinden yüksek/eşit (kutu içinde yeni zirve yok); kutu üstü kapanış long; stop kutu altı yerine varsayılan; yalnız long")
def _(df):
    r = range_tespit(df); n = V["range_n"]; zirve = df.high.shift(1 + n).rolling(n).max()
    return _o(r.aktif & (r.ust <= zirve) & (df.close > r.ust))


RED("d-kartlar#180.5", "saat penceresi (Z)")
RED("d-kartlar#185.1", "filtre: giriş yok")
RED("d-kartlar#185.2", "filtre: giriş yok")
RED("d-kartlar#186.1", "vadeli verisi yok (F)")
RED("d-kartlar#187.4", "vadeli verisi yok (F)")


# ---- 188.0
@K("d-kartlar#188.0", "göreli eşit tepe/dip = esit_tepe_dip (0.25 ATR); kısa kırılım + geri kapanış = likidite_supurme; hacim artışı = hacim_teyidi (1.5x SMA20); ters yönde giriş")
def _(df):
    e = esit_tepe_dip(df); sw = likidite_supurme(df); hv = hacim_teyidi(df)
    return _o((sw == 1) & e.dip.shift(1, fill_value=False) & hv, (sw == -1) & e.tepe.shift(1, fill_value=False) & hv)


# ---- 188.1
@K("d-kartlar#188.1", "HTF POI = üst TF (4h->günlük, 1d->haftalık) arz_talep_bolgesi; bölgeye son 20 bar içinde değme + alt TF yerine aynı veride CHoCH (talepte yukarı, arzda aşağı); ek teyit kartta tanımsız")
def _(df):
    h = _htf(df, arz_talep_bolgesi); c = choch(df); b = _bek()
    return _o(_son(bolgede(df, h.boga_alt, h.boga_ust), b) & (c == 1), _son(bolgede(df, h.ayi_alt, h.ayi_ust), b) & (c == -1))


RED("d-kartlar#190.1", "filtre: giriş yok")


# ---- 190.2
@K("d-kartlar#190.2", "kanal = kanal() trend kanalı (kartta tanım yok); kapanış kanal dışında -> kırılım yönünde giriş; ATR offset kartta sayı yok, tampon 0")
def _(df):
    ch = kanal(df)
    return _o(kirilim(df, ch.ust, 1), kirilim(df, ch.alt, -1))


RED("d-kartlar#190.4", "saat penceresi (Z)")
RED("d-kartlar#192.4", "filtre: giriş yok")


# ---- 194.2
@K("d-kartlar#194.2", "iç bar = ic_mum; destek/direnç = en yakın S/R (0.5 ATR); onay = kapanışın ana mumun (iç barın bir önceki barı) tepesini/dibini aşması")
def _(df):
    ib = ic_mum(df).shift(1, fill_value=False); sr = _sr(df)
    sl = _yak(df, sr.destek).shift(1, fill_value=False); ss = _yak(df, sr.direnc).shift(1, fill_value=False)
    return _o(ib & sl & (df.close > df.high.shift(2)), ib & ss & (df.close < df.low.shift(2)))


RED("d-kartlar#197.3", "filtre: giriş yok")


# ---- 197.5
@K("d-kartlar#197.5", "seviyeler 0.382/0.618 (kartta) seviyeye yakın 0.5 ATR; yön = son bacak")
def _(df):
    return _o(*_fib_giris(df, oranlar=(0.382, 0.618)))


# ---- 198.0
@K("d-kartlar#198.0", "range kenarı = range_kenari; hacim belirgin artış = hacim_teyidi (1.5x); bar aralığı daralıyor = nr(7); alt kenarda long, üst kenarda short (karşı yön)")
def _(df):
    kn = range_kenari(df); ok = hacim_teyidi(df) & nr(df, 7)
    return _o((kn == 1) & ok, (kn == -1) & ok)


# ---- 198.2
@K("d-kartlar#198.2", "range kırılımı sonrası retest (retest_bakis 20); retest barında hacim ve aralık bir öncekinden küçük -> devam girişi; başarısızlık kolu kodlanmadı")
def _(df):
    r = range_tespit(df); rg = df.high - df.low
    dev = (df.volume < df.volume.shift(1)) & (rg < rg.shift(1))
    return _o(retest(df, r.ust, 1) & dev, retest(df, r.alt, -1) & dev)


# ---- 198.3
@K("d-kartlar#198.3", "yay = range sınırının dışına iğne/kısa aşım ve içeride kapanış (spring/upthrust veya sahte_kirilim 3 bar) + hacim ortalamanın altı (SMA20); ters yönde giriş")
def _(df):
    b = birikim(df); r = range_tespit(df); hd = _hacim_dusuk(df)
    lg = (b.spring | (r.aktif.shift(1, fill_value=False) & sahte_kirilim(df, r.alt, -1))) & hd
    sg = (b.upthrust | (r.aktif.shift(1, fill_value=False) & sahte_kirilim(df, r.ust, 1))) & hd
    return _o(lg, sg)


RED("d-kartlar#201.3", "filtre: giriş yok")


# ---- 208.0
@K("d-kartlar#208.0", "dikdörtgen = range_tespit; kapanışla kırılım yönünde giriş; sahte kırılım filtresi kartta yok")
def _(df):
    r = range_tespit(df)
    return _o(r.aktif & (df.close > r.ust), r.aktif & (df.close < r.alt))


# ---- 208.1
@K("d-kartlar#208.1", "ucgen() kırılımı + hacim_teyidi (1.5x SMA20)")
def _(df):
    k = ucgen(df).kirilim; hv = hacim_teyidi(df)
    return _o((k == 1) & hv, (k == -1) & hv)


RED("d-kartlar#210.2", "çoklu varlık (M)")


# ---- 210.3
@K("d-kartlar#210.3", "üst TF trend_yonu (4h->günlük, 1d->haftalık) yönünde, geri_cekilme (EMA20/50) tetikli giriş; 'alt TF tetik' aynı veride geri çekilme barı")
def _(df):
    t = _htf_trend(df); gc = geri_cekilme(df)
    return _o((t == 1) & (gc == 1), (t == -1) & (gc == -1))


# ---- 212.0
@K("d-kartlar#212.0", "gölge >= 2x gövde (kartta 2) = cekic/kayan_yildiz(oran=2); seviye = en yakın S/R (0.5 ATR); stop gölge ucu yerine varsayılan")
def _(df):
    sr = _sr(df)
    return _o(cekic(df, 2.0) & _yak(df, sr.destek), kayan_yildiz(df, 2.0) & _yak(df, sr.direnc))


# ---- 218.2
@K("d-kartlar#218.2", "aşırı tek yönlü ani hareket = itki_mumu; tersine giriş; kart kısa zaman dilimi")
def _(df):
    it = itki_mumu(df)
    return _o(it == -1, it == 1)


RED("d-kartlar#219.0", "çoklu varlık (M)")


# ---- 220.2
@K("d-kartlar#220.2", "yuvarlak seviyeler (yuvarlak_sayi) kırılım veya reddetme (pin_bar); 'önceki kritik seviyeler' ayrıca kodlanmadı")
def _(df):
    return _o(*_yuv_kir_red(df))


# ---- 225.4
@K("d-kartlar#225.4", "yatay rejim = range_tespit.aktif; Bollinger(20,2) bandına değip içeride kapanış: alt bantta long, üst bantta short; trend rejiminde kapalı")
def _(df):
    r = range_tespit(df); lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    return _o(r.aktif & (df.low <= lo) & (df.close > lo), r.aktif & (df.high >= up) & (df.close < up))


RED("d-kartlar#225.5", "filtre: giriş yok")


# ---- 229.2
@K("d-kartlar#229.2", "range = range_tespit; kapanış aralık dışında ve hacim > SMA(hacim,20) (kartta 'ortalamanın üzeri')")
def _(df):
    r = range_tespit(df); hv = df.volume > sma(df.volume, V["hacim_n"])
    return _o(r.aktif & (df.close > r.ust) & hv, r.aktif & (df.close < r.alt) & hv)


RED("d-kartlar#232.1", "filtre: giriş yok")


# ---- 252.0
@K("d-kartlar#252.0", "seviye = en yakın S/R (önceki tepe/dip kümeleri, 0.5 ATR yakınlık); destekte long, dirençte short; kart kısa zaman dilimi")
def _(df):
    sr = _sr(df)
    return _o(_yak(df, sr.destek), _yak(df, sr.direnc))


# ---- 252.1
@K("d-kartlar#252.1", "yalnız short: trend_yonu yukarı + direnç yakını + ayı mumu (kayan_yildiz veya üst fitil pin_bar); teyit = aynı barda hacim_teyidi veya sonraki barın kapanışının mum dibini kırması")
def _(df):
    sig = (kayan_yildiz(df) | (pin_bar(df) == -1)) & _yak(df, _sr(df).direnc) & (trend_yonu(df) == 1)
    return _o(None, (sig & hacim_teyidi(df)) | (sig.shift(1, fill_value=False) & (df.close < df.low.shift(1))))


RED("d-kartlar#255.3", "tanımsız kavram: haber (haber bülteni öncesi koşul)")


# ---- 255.4
@K("d-kartlar#255.4", "giriş = geri_cekilme (EMA20/50) + son bacak yönü; hedef = fib 1.272 uzantısı (kartta 1.272, 1.618; ilki alındı, kısmi kapama yok), 20 bar x2 geçerli; kart kısa zaman dilimi")
def _(df):
    gc = geri_cekilme(df); f = fib_seviyeleri(df)
    lg = (gc == 1) & (f.yon == 1); sg = (gc == -1) & (f.yon == -1)
    return _o(lg, sg, _hedef_cikis(df, lg, f.u1272, 1), _hedef_cikis(df, sg, f.u1272, -1))


# ---- 256.1
@K("d-kartlar#256.1", "kırılım = sıkışma sonrası Donchian(20) üst kırılımı; ilk geri çekilme = kırılım sonrası en az bir düşüş barı; giriş = kapanışın önceki 2 barın en yükseğini aşması (kırılımdan sonra ilk kez, 20 bar içinde); yalnız long; stop konsolidasyon dibi ve 'yarısından uzun sürerse yeni zirve' koşulu kodlanmadı (varsayılan stop)")
def _(df):
    brk = _ilk(sikisma(df).shift(1, fill_value=False) & (df.close > donchian(df, V["kanal_n"])[0]))
    grp = brk.cumsum(); ar = pd.Series(np.arange(len(df), dtype=float), index=df.index)
    since = ar - ar.where(brk).ffill()
    dn = (df.close < df.close.shift(1)).astype(int)
    dn_cum = dn.groupby(grp).cumsum().shift(1).fillna(0)
    cond = (df.close > np.maximum(df.high.shift(1), df.high.shift(2))) & (dn_cum >= 1) & (grp > 0) & (since <= _bek())
    return _o(cond & (cond.astype(int).groupby(grp).cumsum() == 1))


# ---- 261.0
@K("d-kartlar#261.0", "C = bacağın ~%50 geri çekilmesi (g500'e yakın 0.5 ATR, yön = son bacak); hedef D = B + AB (bacak ucundan bacak boyu kadar ileri)")
def _(df):
    f = fib_seviyeleri(df); n = _yak(df, f.g500); boy = f.uc - f.bas
    lg = n & (f.yon == 1); sg = n & (f.yon == -1); hd = f.uc + boy
    return _o(lg, sg, _hedef_cikis(df, lg, hd, 1), _hedef_cikis(df, sg, hd, -1))


# ---- 261.1
@K("d-kartlar#261.1", "bacak geri çekilmesi %61.8 seviyesinin ötesinde kapanış (g618 kırılımı); üst TF trend_yonu aynı yönde uyumluysa devam yönünde (itki yönünde) kısa vadeli giriş: yukarı bacak %61.8 aşağı kırılınca short, ayı simetriği long; kartta 'itkinin ters yönü' = geri çekilme yönü")
def _(df):
    f = fib_seviyeleri(df); t = _htf_trend(df)
    sg = (f.yon == 1) & kirilim(df, f.g618, -1) & (t == -1)
    lg = (f.yon == -1) & kirilim(df, f.g618, 1) & (t == 1)
    return _o(lg, sg)


# ---- 263.1
@K("d-kartlar#263.1", "iki çapa = son pivot dip ve son pivot tepe (kartta olay yok -> varsayılan pivot_n=5); pinch = AVWAP'lar arası <= sr_tol_atr(0.5) ATR; bandın dışına çıkış sonrası bant kenarına geri çekilme = retest (20 bar)")
def _(df):
    sp = son_pivotlar(df); a = _avwap(df, sp.dip1_i); b = _avwap(df, sp.tepe1_i)
    ust = pd.concat([a, b], axis=1).max(axis=1, skipna=False); alt = pd.concat([a, b], axis=1).min(axis=1, skipna=False)
    pinch = _son((ust - alt) <= V["sr_tol_atr"] * atr(df, V["atr_n"]), _bek())
    return _o(pinch & retest(df, ust, 1), pinch & retest(df, alt, -1))


# ---- 263.2
@K("d-kartlar#263.2", "yükselen trend = trend_yonu; çapa = son pivot dip (yeni pivotta devir); giriş = yeni AVWAP'a ilk değme ve üstünde kapanış; eski (önceki pivot dip) AVWAP altında kapanış iptal; yalnız long")
def _(df):
    sp = son_pivotlar(df); av = _avwap(df, sp.dip1_i); old = _avwap(df, sp.dip2_i)
    yeni = (sp.dip1_i != sp.dip1_i.shift(1)); grp = yeni.cumsum()
    tch = (df.low <= av) & (df.close > av)
    ilk = tch.astype(int).groupby(grp).cumsum() == 1
    return _o((trend_yonu(df) == 1) & tch & ilk & ~(df.close < old))


RED("d-kartlar#263.3", "filtre: giriş yok")
RED("d-kartlar#263.4", "saat penceresi (Z)")


# ---- 265.5
@K("d-kartlar#265.5", "%50 = g500'e son 7 bar (kartta 7) içinde değme; HA (Heikin Ashi) renk değişimi bacak yönünde -> düzeltme tamam, bacak yönünde giriş; kart kısa zaman dilimi")
def _(df):
    f = fib_seviyeleri(df); n = _son(_yak(df, f.g500), 7); ha = _ha_renk(df)
    return _o(n & (f.yon == 1) & ha & ~ha.shift(1, fill_value=False), n & (f.yon == -1) & ~ha & ha.shift(1, fill_value=True))


# ---- 266.0
@K("d-kartlar#266.0", "dönüş kalıbı = yutan veya çekiç/kayan yıldız; öncesinde net trend = bir önceki barda trend_yonu ters yönde (düşüş sonrası boğa kalıbı long)")
def _(df):
    t = trend_yonu(df).shift(1)
    return _o(_boga_mum(df) & (t == -1), _ayi_mum(df) & (t == 1))


# ---- 270.4
@K("d-kartlar#270.4", "stop kümesi = son onaylı pivot tepe/dip; tetiklenme + hızlı geri dönüş = likidite_supurme; ters yönde giriş")
def _(df):
    s = likidite_supurme(df)
    return _o(s == 1, s == -1)


# ---- 281.0
@K("d-kartlar#281.0", "POC = üst TF (4h->günlük, 1d->haftalık) hacim_profili(50 bar, 24 dilim) tamamlanmış periyot POC'si; dokunulmamış (bakir) POC'ye 0.5 ATR içinde ilk değmede dönüş (aşağıdan yaklaşıyorsa short, yukarıdan long); kırılım kolu kodlanmadı")
def _(df):
    poc = _htf(df, lambda h: hacim_profili(h).poc).to_numpy(float); a = atr(df, V["atr_n"]).to_numpy()
    h = df.high.to_numpy(float); l = df.low.to_numpy(float); c = df.close.to_numpy(float); n = len(df)
    lg = np.zeros(n, bool); sg = np.zeros(n, bool); vir = []; prev = np.nan
    for t in range(n):
        p = poc[t]
        if not np.isnan(p) and p != prev:
            vir.append(p); prev = p; vir = vir[-30:]
        if np.isnan(a[t]):
            continue
        tol = V["yakin_atr"] * a[t]; kal = []
        for v in vir:
            if l[t] <= v + tol and h[t] >= v - tol:
                if t > 0 and c[t - 1] < v: sg[t] = True
                else: lg[t] = True
            else:
                kal.append(v)
        vir = kal
    S = lambda x: pd.Series(x, index=df.index)
    return _o(S(lg & ~sg), S(sg & ~lg))


RED("d-kartlar#281.1", "saat penceresi (Z)")
RED("d-kartlar#281.5", "saat penceresi (Z)")


# ---- 282.3
@K("d-kartlar#282.3", "trend yönü ve gücü = guclu_trend (ADX>=25); 'kısa vadeli grubun içine çekilme' = geri_cekilme (EMA20 değme, EMA50 üstü kapanış)")
def _(df):
    g = guclu_trend(df); gc = geri_cekilme(df)
    return _o((g == 1) & (gc == 1), (g == -1) & (gc == -1))


# ---- 283.2
@K("d-kartlar#283.2", "küçük gövde = gövde < SMA(gövde, n_bar=20); çok yüksek hacim = asiri_hacim; seviye = en yakın S/R; destekte long, dirençte short (karşı yön dönüş)")
def _(df):
    kg = govde(df) < sma(govde(df), V["n_bar"]); hv = asiri_hacim(df); sr = _sr(df)
    return _o(kg & hv & _yak(df, sr.destek), kg & hv & _yak(df, sr.direnc))


RED("d-kartlar#283.5", "saat penceresi (Z)")


# ---- 285.0
@K("d-kartlar#285.0", "direk >= 2 ATR (kartta, direk_atr=2), geri çekilme <= direğin yarısı (kartta = bayrak_geri 0.5); kırılımda giriş, hedef direk boyu")
def _(df):
    b = _bayrak_v(df, 2.0); gl = b.yon == 1; gs = b.yon == -1
    return _o(gl, gs, _hedef_cikis(df, gl, df.close + b.direk, 1), _hedef_cikis(df, gs, df.close - b.direk, -1))


# ---- 285.2
@K("d-kartlar#285.2", "bas_omuz() (omuz tolerans %30, boyun = iki dipten çizgi); boyun kırılımı sonrası boyuna geri test (retest, 20 bar) short; hedef = boyun - yükseklik; yalnız short (kart)")
def _(df):
    h = bas_omuz(df); sg = retest(df, h.boyun, -1)
    return _o(None, sg, None, _hedef_cikis(df, sg, h.hedef, -1))


# ---- 285.4
@K("d-kartlar#285.4", "parabol eğrilik yerine fincan_kulp() ortak tanımı (U + kulp üst yarıda); sinyal kulp tepesi kırılımı; yalnız long")
def _(df):
    return _o(fincan_kulp(df).sinyal)


# ---- 285.5
@K("d-kartlar#285.5", "cift_tepe() (tepe farkı <= cift_tol_atr 0.5 ATR); ara dip kapanışla kırılınca short; hedef = tepe-boyun mesafesi aşağı; yalnız short")
def _(df):
    c = cift_tepe(df); sg = c.sinyal
    return _o(None, sg, None, _hedef_cikis(df, sg, c.hedef, -1))


# ---- 286.0
@K("d-kartlar#286.0", "Fib bandı 0.382-0.618 (kartta); yön = son bacak")
def _(df):
    return _o(*_fib_giris(df, band=(0.382, 0.618)))


RED("d-kartlar#286.2", "filtre: giriş yok")


# ---- 286.6
@K("d-kartlar#286.6", "seviye gücü skoru = küme dokunuş sayısı; yüksek skor = >=3 (güçlü seviye tanımı); güçlü destekte long, güçlü dirençte short; kart kısa zaman dilimi")
def _(df):
    sr = _sr(df)
    return _o(_yak(df, sr.destek) & (sr.destek_dokunus >= 3), _yak(df, sr.direnc) & (sr.direnc_dokunus >= 3))


# ---- 294.2
@K("d-kartlar#294.2", "yerel zirve (dip) = son onaylı pivot tepe (dip) veya en yakın S/R; kapanışla kırılım + ilk geri çekilmede tutunma = retest (20 bar); iki yön simetrik")
def _(df):
    sp = son_pivotlar(df)
    return _o(retest(df, sp.tepe1, 1) | retest(df, None, 1), retest(df, sp.dip1, -1) | retest(df, None, -1))


# ---- 295.0
@K("d-kartlar#295.0", "harmonik() abcd (C = AB'nin .382-.886'sı, CD = AB, tolerans %8; kartta %100-127 yerine ortak tanım); D onay barında ters yön")
def _(df):
    h = harmonik(df).abcd
    return _o(h == 1, h == -1)


# ---- 295.1
@K("d-kartlar#295.1", "kama() kırılımı: üst çizgi yukarı kırılırsa long, alt çizgi aşağı kırılırsa short; teyit kuralı kartta yok")
def _(df):
    k = kama(df).kirilim
    return _o(k == 1, k == -1)


# ---- 297.3
@K("d-kartlar#297.3", "yuvarlak seviye (yuvarlak_sayi) kapanışla aşılıp 3 barda (sahte_k) geri alınırsa ters yönde giriş; kart kısa zaman dilimi")
def _(df):
    yb, ya = _yuv_sahte(df)
    return _o(yb, ya)


# ---- 318.0
@K("d-kartlar#318.0", "ERC = itki_mumu; taban 1-6 mum (kartta): baz_n 1..6 için arz_talep_bolgesi (baz yüksekliği <= 1.5 ATR); bölgeye dönüşte bölge yönünde giriş (talep long, arz short); limit emir yerine bölgeye değme barı")
def _(df):
    lg = pd.Series(False, index=df.index); sg = lg.copy(); eski = V["baz_n"]
    try:
        for k in range(1, 7):
            V["baz_n"] = k; z = arz_talep_bolgesi(df)
            lg = lg | bolgede(df, z.boga_alt, z.boga_ust); sg = sg | bolgede(df, z.ayi_alt, z.ayi_ust)
    finally:
        V["baz_n"] = eski
    return _o(_ilk(lg & ~sg), _ilk(sg & ~lg))


RED("d-kartlar#318.2", "filtre: giriş yok")


# ---- 318.4
@K("d-kartlar#318.4", "trend çizgisi = trend_cizgisi (düşen: ust, yükselen: alt); çizgi kapanışla kırılıp 3 barda (sahte_k) geri alınırsa (sahte kırılım) ters yönde giriş")
def _(df):
    tc = trend_cizgisi(df)
    return _o(sahte_kirilim(df, tc.alt.where(tc.alt_egim > 0), -1), sahte_kirilim(df, tc.ust.where(tc.ust_egim < 0), 1))


RED("d-kartlar#318.5", "saat penceresi (Z)")


# ---- 324.0
@K("d-kartlar#324.0", "dokunuş = S/R kümesindeki pivot sayısı; 3. dokunuşta kırılım = kırılım öncesi dokunuş >= 3; 1.-2. dokunuş tepkisi = dokunuş==2 kümeye değip kapanış yönünde dönüş")
def _(df):
    sr = _sr(df)
    bl = kirilim(df, sr.direnc, 1) & (sr.direnc_dokunus.shift(1) >= 3)
    bs = kirilim(df, sr.destek, -1) & (sr.destek_dokunus.shift(1) >= 3)
    tl = _yak(df, sr.destek) & (sr.destek_dokunus == 2) & (df.close > df.open)
    ts = _yak(df, sr.direnc) & (sr.direnc_dokunus == 2) & (df.close < df.open)
    return _o(bl | tl, bs | ts)


# ---- 324.1
@K("d-kartlar#324.1", "seviye = en yakın S/R (0.5 ATR); boğa/ayı yutan mum onayı barında giriş (15-30 dk gecikme kodlanmadı); kart kısa zaman dilimi")
def _(df):
    sr = _sr(df)
    return _o(boga_yutan(df) & _yak(df, sr.destek), ayi_yutan(df) & _yak(df, sr.direnc))


# ---- 324.2
@K("d-kartlar#324.2", "çekiç (alt fitil >= 2x gövde) destek yakınında / asılı adam (aynı şekil) direnç yakınında; giriş = sonraki barın kapanışının mum tepesini (dibini) aşması")
def _(df):
    sr = _sr(df); ck = cekic(df)
    sl = (ck & _yak(df, sr.destek)).shift(1, fill_value=False); ss = (ck & _yak(df, sr.direnc)).shift(1, fill_value=False)
    return _o(sl & (df.close > df.high.shift(1)), ss & (df.close < df.low.shift(1)))


# ---- 324.3
@K("d-kartlar#324.3", "yüksek TF = üst TF (4h->günlük, 1d->haftalık) S/R seviyesi; yakınlaşınca aynı yönde tepki = mum yönü (long: destek yakın + kapanış>açılış); kart kısa zaman dilimi")
def _(df):
    h = _htf(df, destek_direnc_seviyeleri)
    return _o(_yak(df, h.destek) & (df.close > df.open), _yak(df, h.direnc) & (df.close < df.open))


# ---- 324.4
@K("d-kartlar#324.4", "rol değişimi = retest (kırılan direnç destek olur, kırılan destek direnç); retest barı kırılım yönünde kapanır; iki yön")
def _(df):
    return _o(retest(df, None, 1), retest(df, None, -1))


# ---- 324.5
@K("d-kartlar#324.5", "yakın tarihli S/R'de ilk iki dokunuş tepkisi: dokunuş sayısı 2 olan kümeye değip kapanış yönünde dönüş; kart kısa zaman dilimi")
def _(df):
    sr = _sr(df)
    return _o(_yak(df, sr.destek) & (sr.destek_dokunus == 2) & (df.close > df.open),
              _yak(df, sr.direnc) & (sr.direnc_dokunus == 2) & (df.close < df.open))


RED("d-kartlar#325.3", "saat penceresi (Z)")


# ---- 331.0
@K("d-kartlar#331.0", "2B = likidite_supurme (önceki pivot zirve/dibin aşılıp geri dönmesi); trend değişimi yönünde giriş")
def _(df):
    s = likidite_supurme(df)
    return _o(s == 1, s == -1)


RED("d-kartlar#333.5", "filtre: giriş yok")


# ---- 334.2
@K("d-kartlar#334.2", "Fib bandı 0.382-0.618 (kartta); yön = son bacak")
def _(df):
    return _o(*_fib_giris(df, band=(0.382, 0.618)))


RED("d-kartlar#338.3", "saat penceresi (Z)")
RED("d-kartlar#338.4", "saat penceresi (Z)")
RED("d-kartlar#341.0", "vadeli verisi yok (F)")


# ---- 341.1
@K("d-kartlar#341.1", "dar aralık = range_tespit; hacim düşük = aralık boyunca ort. hacim < SMA(hacim, ma_uzun=50); kademeli yükseliş = aralık başına göre kapanış daha yüksek; kırılım yukarı kapanışla long; yalnız long (kart)")
def _(df):
    r = range_tespit(df); n = V["range_n"]
    sessiz = df.volume.shift(1).rolling(n).mean() < sma(df.volume, V["ma_uzun"]).shift(1)
    yuk = df.close.shift(1) > df.close.shift(1 + n)
    return _o(r.aktif & sessiz & yuk & (df.close > r.ust))


RED("d-kartlar#341.2", "filtre: giriş yok")
RED("d-kartlar#341.3", "filtre: giriş yok")
RED("d-kartlar#344.2", "filtre: giriş yok")


# ---- 347.0
@K("d-kartlar#347.0", "seviyeler 0.382/0.5/0.618/0.786 (kartta); dönüş mumu = yutan veya çekiç/kayan yıldız; yön = son bacak (trend yönü)")
def _(df):
    return _o(*_fib_giris(df, oranlar=(0.382, 0.5, 0.618, 0.786), onay=True))


# ---- 347.2
@K("d-kartlar#347.2", "bacak 1.272/1.618 uzantısına (fib_seviyeleri.u1272/u1618, 0.5 ATR yakınlık) ulaşıp ters dönüş mumu: yukarı bacakta ayı mumu short, aşağıda boğa mumu long (karşı trend)")
def _(df):
    f = fib_seviyeleri(df); n = _yak(df, f.u1272) | _yak(df, f.u1618)
    return _o(n & (f.yon == -1) & _boga_mum(df), n & (f.yon == 1) & _ayi_mum(df))


RED("d-kartlar#349.3", "saat penceresi (Z)")
RED("d-kartlar#350.2", "filtre: giriş yok")
RED("d-kartlar#355.0", "filtre: giriş yok")


# ---- 358.0
@K("d-kartlar#358.0", "yapı kırılımı = kapanışla (fitil değil) son pivot kırılımı, BOS (yapi_kirilimi); onaylı trend = swing_yapisi (son 2 tepe/dip); yön trend yönünde")
def _(df):
    b = bos(df); sw = swing_yapisi(df)
    return _o((b == 1) & (sw == 1), (b == -1) & (sw == -1))


RED("d-kartlar#359.1", "filtre: giriş yok")


# ---- 359.2
@K("d-kartlar#359.2", "zarf = SMA(20) +/- p, p = |kapanış/SMA-1|'in son 250 bar (sr_bakis) %90 yüzdeliği (verinin %90'ı içinde); yatay rejim ADX<20 (rejim_adx_zayif); dış banda değip içeride kapanış + en yakın S/R yakını: alt bantta long, üst bantta short; hedef/R:R kodlanmadı")
def _(df):
    m = sma(df.close, V["ma_kisa"]); p = (df.close / m - 1).abs().rolling(V["sr_bakis"]).quantile(0.9)
    alt = m * (1 - p); ust = m * (1 + p); yat = adx(df, V["adx_n"])[0] < V["rejim_adx_zayif"]; sr = _sr(df)
    lg = yat & (df.low <= alt.shift(1)) & (df.close > alt.shift(1)) & _yak(df, sr.destek)
    sg = yat & (df.high >= ust.shift(1)) & (df.close < ust.shift(1)) & _yak(df, sr.direnc)
    return _o(lg, sg)


RED("d-kartlar#365.0", "filtre: giriş yok")


# ---- 368.0
@K("d-kartlar#368.0", "Fib bandı 0.382-0.618; dönüş mumu = yutan veya çekiç/kayan yıldız; yön = son bacak")
def _(df):
    return _o(*_fib_giris(df, band=(0.382, 0.618), onay=True))


RED("d-kartlar#368.1", "filtre: giriş yok")


# ---- 368.6
@K("d-kartlar#368.6", "çift penetrasyon = seviye (son pivot) aşımı + geri kapanış (likidite_supurme) iki kez 20 bar (formasyon_bekleme) içinde; ikinci süpürmede ters yönde giriş (kart kriteri yok, kendi yorum)")
def _(df):
    s = likidite_supurme(df); b = _bek()
    pl = (s == 1); ps = (s == -1)
    lg = pl & (pl.shift(1, fill_value=False).astype(float).rolling(b, min_periods=1).max() > 0)
    sg = ps & (ps.shift(1, fill_value=False).astype(float).rolling(b, min_periods=1).max() > 0)
    return _o(lg, sg)


# ---- 368.7
@K("d-kartlar#368.7", ".618 geri çekilmede (seviyeye yakın 0.5 ATR) giriş; yön = son bacak; kart kısa zaman dilimi")
def _(df):
    return _o(*_fib_giris(df, oranlar=(0.618,)))


# ---- 369.0
@K("d-kartlar#369.0", "kutu = atr_kat(2.0) x ATR(14), dönüş 3 kutu (kartta); giriş kartta yok -> sütun yönü değişimi (yukarı dönüşte long, aşağıda short)")
def _(df):
    d = _atr_zigzag(df, V["atr_kat"], 3.0)
    return _o(d["flip_up"], d["flip_dn"])


RED("d-kartlar#369.1", "filtre: giriş yok")


# ---- 369.2
@K("d-kartlar#369.2", "fulcrum = düşüş sonrası yatay taban (birikim().birikim: range aktif + önceki düşüş + OBV artışı); taban üstüne ilk kapanış kırılımı long; catapult/büyütme kodlanmadı; yalnız long")
def _(df):
    b = birikim(df); r = range_tespit(df)
    return _o(b.birikim & (df.close > r.ust))


RED("d-kartlar#369.5", "saat penceresi (Z)")


# ---- 370.0
@K("d-kartlar#370.0", "kapanış bazlı pivot kümelenmesi: open/high/low = close ile destek_direnc_seviyeleri (küme genişliği <= 0.5 x ATR(kapanış değişimi), >=2 pivot); güvenilir mum = yutan veya çekiç/kayan yıldız; seviye yakınında giriş")
def _(df):
    dc = df.assign(open=df.close, high=df.close, low=df.close); sr = destek_direnc_seviyeleri(dc)
    return _o(_boga_mum(df) & _yak(df, sr.destek), _ayi_mum(df) & _yak(df, sr.direnc))


# ---- 374.4
@K("d-kartlar#374.4", "yüksek TF (4h->günlük, 1d->haftalık) trend_yonu yönünde geri_cekilme (EMA20/50) girişi; dönüş sınıfı işlem dışı")
def _(df):
    t = _htf_trend(df); gc = geri_cekilme(df)
    return _o((t == 1) & (gc == 1), (t == -1) & (gc == -1))


# ---- 381.1
@K("d-kartlar#381.1", "güçlü düşüş = guclu_trend (ADX>=25, -DI) son 20 barda; onay = son pivot tepenin kapanışla yukarı kırılması veya retest; yalnız long")
def _(df):
    sp = son_pivotlar(df); dus = _son(guclu_trend(df) == -1, _bek())
    return _o(dus & (kirilim(df, sp.tepe1, 1) | retest(df, sp.tepe1, 1)))


RED("d-kartlar#385.0", "filtre: giriş yok")


# ---- 385.2
@K("d-kartlar#385.2", "güçlü trend = guclu_trend (range_n=20 bar önce); duraklama = range_tespit; bant trend yönünde kırılırsa devam girişi; ters kırılım etiketi kodlanmadı")
def _(df):
    r = range_tespit(df); g = guclu_trend(df).shift(V["range_n"])
    return _o(r.aktif & (df.close > r.ust) & (g == 1), r.aktif & (df.close < r.alt) & (g == -1))


RED("d-kartlar#385.5", "saat penceresi (Z)")


# ---- 395.0
@K("d-kartlar#395.0", "4S sinyal: MACD veya Stokastik %K uyumsuzluk; 1S onay aynı veride: RSI(14) rsi_alt/ust (30/70) kesişi veya Williams %R(14) -80/-20 kesişi, uyumsuzluktan sonra 20 bar içinde; ters uyumsuzlukta çıkış (ters sinyal); alt TF verisi yok")
def _(df):
    dm = divergence(df, "macd"); ds = divergence(df, stoch(df, V["sto_k"], V["sto_d"])[0]); b = _bek()
    bg = dm.boga | ds.boga; ay = dm.ayi | ds.ayi
    r = rsi(df.close, V["rsi_n"]); w = williams_r(df, V["wr_n"]); wa = -100 + V["sto_alt"]; wu = -V["sto_alt"]
    ol = yukari_kesti(r, V["rsi_alt"]) | yukari_kesti(w, wa); os_ = asagi_kesti(r, V["rsi_ust"]) | asagi_kesti(w, wu)
    return _o(ol & _son(bg, b), os_ & _son(ay, b), ay, bg)


# ---- 395.4
@K("d-kartlar#395.4", "osilatör = RSI(14) (kartta yok); üç ardışık pivot tepe/dipte osilatör teyit etmiyor = 2 ardışık uyumsuzluk; ayı -> short, boğa -> long")
def _(df):
    b, a = _seri_div(df, 3)
    return _o(b, a)


# ---- 395.5
@K("d-kartlar#395.5", "eşik kartta 3/5/7 aday, optimize etmeden orta değer N=5 ardışık tepe/dip alındı; osilatör RSI(14)")
def _(df):
    b, a = _seri_div(df, 5)
    return _o(b, a)


# ---- 403.2
@K("d-kartlar#403.2", "yükselen trend = trend_yonu; geri çekilme = geri_cekilme (EMA20/50); kâr = girişte bilinen son pivot tepe (önceki tepe) seviyesi; yalnız long")
def _(df):
    lg = (trend_yonu(df) == 1) & (geri_cekilme(df) == 1)
    return _o(lg, None, _hedef_cikis(df, lg, son_pivotlar(df).tepe1, 1))


# ---- 403.3
@K("d-kartlar#403.3", "range_kenari: alt kenarda long, üst kenarda short; aralık kapanışla kırılırsa çıkış; dokunuş sayısı koşulu kartta sayı yok (uygulanmadı)")
def _(df):
    r = range_tespit(df); kn = range_kenari(df)
    return _o(kn == 1, kn == -1, df.close < r.alt, df.close > r.ust)


# ---- 403.4
@K("d-kartlar#403.4", "cift_dip() (dip eşitliği cift_tol_atr 0.5 ATR, boyun kapanış kırılımı); yalnız long")
def _(df):
    return _o(cift_dip(df).sinyal)


# ---- 403.5
@K("d-kartlar#403.5", "bulut alt sınırı = min(span_a, span_b) (ichimoku 9/26/52); fib 0.382/0.5/0.618 seviyesi bulut alt sınırına 0.5 ATR (çakışma toleransı kartta yok) içinde ve bar o seviyeye değer; yukarı bacak long; yalnız long (dip)")
def _(df):
    f = fib_seviyeleri(df); ic = ichimoku(df); ba = pd.concat([ic.span_a, ic.span_b], axis=1).min(axis=1, skipna=False)
    tol = V["yakin_atr"] * atr(df, V["atr_n"]); k = pd.Series(False, index=df.index)
    for r in (382, 500, 618):
        k = k | (_yak(df, f[f"g{r}"]) & ((f[f"g{r}"] - ba).abs() <= tol))
    return _o(k & (f.yon == 1))


RED("d-kartlar#404.5", "filtre: giriş yok")
RED("d-kartlar#410.0", "filtre: giriş yok")
RED("d-kartlar#410.1", "filtre: giriş yok")


# ---- 415.0
@K("d-kartlar#415.0", "Fib bandı 0.382-0.618 (kartta); dönüş mumu = yutan veya çekiç/kayan yıldız; yön = son bacak")
def _(df):
    return _o(*_fib_giris(df, band=(0.382, 0.618), onay=True))


# ---- 415.4
@K("d-kartlar#415.4", "RSI(14) pozitif uyumsuzluk ve sonraki 3 bar (kartta) içinde son pivot tepe kapanışla yukarı kırılırsa long (ayı simetriği short); kart kısa zaman dilimi")
def _(df):
    dv = divergence(df, "rsi"); sp = son_pivotlar(df)
    return _o(_son(dv.boga, 3) & kirilim(df, sp.tepe1, 1), _son(dv.ayi, 3) & kirilim(df, sp.dip1, -1))


RED("d-kartlar#417.3", "filtre: giriş yok")


# ---- 418.0
@K("d-kartlar#418.0", "güçlü trend = guclu_trend; seviyeler 0.382/0.5/0.618 (kartta); dönüş mumu = yutan veya çekiç/kayan yıldız; yön = son bacak")
def _(df):
    return _o(*_fib_giris(df, oranlar=(0.382, 0.5, 0.618), onay=True, guclu=True))


# ---- 419.0
@K("d-kartlar#419.0", "bölge = arz_talep_bolgesi; talep bölgesinde boğa yutan long, arz bölgesinde ayı yutan short")
def _(df):
    az = arz_talep_bolgesi(df)
    return _o(boga_yutan(df) & bolgede(df, az.boga_alt, az.boga_ust), ayi_yutan(df) & bolgede(df, az.ayi_alt, az.ayi_ust))


# ---- 419.3
@K("d-kartlar#419.3", "kırılan trend çizgisine geri test = retest (yükselen çizgi aşağı kırılınca short, düşen çizgi yukarı kırılınca long); üstünde (altında) aktif arz (talep) bölgesi var = arz_talep_bolgesi")
def _(df):
    tc = trend_cizgisi(df); az = arz_talep_bolgesi(df)
    sg = retest(df, tc.alt.where(tc.alt_egim > 0), -1) & az.ayi_alt.notna()
    lg = retest(df, tc.ust.where(tc.ust_egim < 0), 1) & az.boga_alt.notna()
    return _o(lg, sg)


# ---- 427.2
@K("d-kartlar#427.2", "SR/RS rol değişimi = retest (kırılan direnç destek, kırılan destek direnç) onayı; iki yön")
def _(df):
    return _o(retest(df, None, 1), retest(df, None, -1))


RED("d-kartlar#427.4", "filtre: giriş yok")
RED("d-kartlar#430.3", "filtre: giriş yok")


# ---- 432.1
@K("d-kartlar#432.1", "taşma = likidite_supurme (son pivot zirve/dip aşılıp içeride kapanış); sahte kırılım yönünde giriş")
def _(df):
    s = likidite_supurme(df)
    return _o(s == 1, s == -1)


# ---- 435.0
@K("d-kartlar#435.0", "seviyeler 0.382/0.5/0.618 (kartta); yön = son bacak (trend yönü); 'yapı seviyesi korunur' = kapanış bacak başının (bas) ötesine geçmez")
def _(df):
    f = fib_seviyeleri(df)
    lg, sg = _fib_giris(df, oranlar=(0.382, 0.5, 0.618))
    return _o(lg & (df.close > f.bas), sg & (df.close < f.bas))


# ---- 435.1
@K("d-kartlar#435.1", "kanal() paralel kanal (3 dokunuş koşulu kartta örnek, uygulanmadı); dış banda değip içeride kapanış: alt bantta long, üst bantta short; hedef kanalın karşı bandı")
def _(df):
    ch = kanal(df)
    return _o((ch.yon != 0) & (df.low <= ch.alt) & (df.close > ch.alt), (ch.yon != 0) & (df.high >= ch.ust) & (df.close < ch.ust),
              df.high >= ch.ust, df.low <= ch.alt)


RED("d-kartlar#439.4", "filtre: giriş yok")


# ---- 441.0
@K("d-kartlar#441.0", "cift_dip() oluşumu (tol 0.5 ATR) + destek yakınında boğa yutan mum; hedef = boyun + (boyun - dip) (ortak hedef); yalnız long; 'sonraki mum açılışı' motorun varsayılan girişi")
def _(df):
    c = cift_dip(df); sr = _sr(df); lg = c.olusum & boga_yutan(df) & _yak(df, sr.destek)
    return _o(lg, None, _hedef_cikis(df, lg, c.hedef, 1))


# ---- 441.1
@K("d-kartlar#441.1", "ters_bas_omuz() oluşumu (sağ omuz pivotu onaylanmış; sağ omuz tamamlanmadan giriş ortak tanımla yapılamaz) + boyun eğimi <= duz_egim x ATR/bar (düz/alçalan) + boğa yutan; hedef ortak hedef (boyun + yükseklik); yalnız long")
def _(df):
    h = ters_bas_omuz(df); egim = h.boyun - h.boyun.shift(1)
    lg = h.olusum & (egim <= V["duz_egim"] * atr(df, V["atr_n"])) & boga_yutan(df)
    return _o(lg, None, _hedef_cikis(df, lg, h.hedef, 1))


# ---- 445.0
@K("d-kartlar#445.0", "pivot = önceki günlük (4h) / haftalık (1d) klasik pivotlar; fib 0.382/0.5/0.618; çakışma 'ATR'nin küçük kesri' = esit_tol_atr 0.25 ATR; dönüş mumu = yutan veya çekiç/kayan yıldız")
def _(df):
    return _o(*_fib_pivot(df, V["esit_tol_atr"], True))


# ---- 445.1
@K("d-kartlar#445.1", "yeni yüksek = zigzag p1 > p3 (tepe onayında); hacim zayıflaması = son yükseliş bacağının ort. hacmi önceki yükseliş bacağınınkinden düşük ('belirgin' kartta sayı yok); sonra kapanışla önceki swing dibi (p2) kırılınca short; yalnız short")
def _(df):
    z = zigzag(df); cv = np.concatenate([[0.0], np.cumsum(df.volume.to_numpy(float))]); n = len(df)
    def vm(i0, i1):
        a = i0.to_numpy(float); b = i1.to_numpy(float); ok = ~np.isnan(a) & ~np.isnan(b) & (b > a)
        ai = np.where(ok, a, 0).astype(int); bi = np.where(ok, b, 1).astype(int)
        out = np.where(ok, (cv[bi + 1] - cv[ai]) / np.maximum(bi - ai + 1, 1), np.nan)
        return pd.Series(out, index=df.index)
    v1 = vm(z.i2, z.i1); v0 = vm(z.i4, z.i3)
    kur = (z.yon == 1) & (z.p1 > z.p3) & (v1 < v0)
    seviye = z.p2.where(kur).ffill(limit=_bek())
    return _o(None, kirilim(df, seviye, -1))


# ---- 447.2
@K("d-kartlar#447.2", "bas_omuz() boyun kırılımı short (hedef = boyun - yükseklik), ters_bas_omuz() long (ayna); 'kafadan önceki belirgin trend ve kafanın iki katı derinlik' koşulları kartta tanımsız (uygulanmadı)")
def _(df):
    b = bas_omuz(df); t = ters_bas_omuz(df); sg = b.sinyal; lg = t.sinyal
    return _o(lg, sg, _hedef_cikis(df, lg, t.hedef, 1), _hedef_cikis(df, sg, b.hedef, -1))


# ---- 447.3
@K("d-kartlar#447.3", "güçlü seviye = küme dokunuşu >= 3 (kartta üç); ayrı bir seviye üzerinde sahte kırılım (3 bar) ters yönde giriş; dokunuş 2 karşılaştırması kodlanmadı")
def _(df):
    sr = _sr(df)
    return _o(sahte_kirilim(df, sr.destek, -1) & (sr.destek_dokunus.shift(1) >= 3), sahte_kirilim(df, sr.direnc, 1) & (sr.direnc_dokunus.shift(1) >= 3))


RED("d-kartlar#447.4", "tanımsız kavram: tam Elliott sayımı (genişleyen formasyonda dalga sayımı)")


# ---- 449.0
@K("d-kartlar#449.0", "fraktal swing = son onaylı pivot (pivot_n=5); yapı = BOS/CHoCH (son pivot kapanışla kırılımı); üst TF (4h->günlük, 1d->haftalık) swing_yapisi aynı yönde olmazsa işlem yok")
def _(df):
    b = bos(df); c = choch(df); t = _htf(df, swing_yapisi)
    return _o(((b == 1) | (c == 1)) & (t == 1), ((b == -1) | (c == -1)) & (t == -1))


RED("d-kartlar#449.1", "filtre: giriş yok")
RED("d-kartlar#451.2", "saat penceresi (Z)")


# ---- 451.3
@K("d-kartlar#451.3", "belirgin direnç = en yakın S/R; kısa kırılım + kapanışla geri dönüş = sahte_kirilim (3 bar); direncin altında short; yalnız short (kart)")
def _(df):
    return _o(None, sahte_kirilim(df, None, 1))


# ---- 451.4
@K("d-kartlar#451.4", "güçlü hareket = itki_mumu, hacim = asiri_hacim (1.5x SMA20); bölge = mumun [low, high]'ı, kapanış karşı uca inince geçersiz; bölgeye dönünce bölge yönünde giriş (talep long, arz short)")
def _(df):
    hv = asiri_hacim(df); it = itki_mumu(df)
    zb = _bolge_izle(df, (it == 1) & hv, df.low, df.high); za = _bolge_izle(_ayna(df), (it == -1) & hv, -df.high, -df.low)
    lg = _ilk(bolgede(df, zb.alt.shift(1), zb.ust.shift(1)))
    sg = _ilk(bolgede(df, -za.ust.shift(1), -za.alt.shift(1)))
    return _o(lg, sg)


# ---- 455.4
@K("d-kartlar#455.4", "yatay rejim = range_tespit; kırılım yerine aralık dönüşü: range_kenari alt kenar long, üst kenar short")
def _(df):
    kn = range_kenari(df)
    return _o(kn == 1, kn == -1)


# ---- 460.2
@K("d-kartlar#460.2", "CMF(n_bar=20) (standart Chaikin formülü); uyumsuzluk = divergence(df, CMF); sıfır çizgisi geçişi (boğa: yukarı, ayı: aşağı) uyumsuzluktan sonra 20 bar içinde gelince giriş")
def _(df):
    cm = _cmf(df, V["n_bar"]); dv = divergence(df, cm); b = _bek()
    return _o(yukari_kesti(cm, 0) & _son(dv.boga, b), asagi_kesti(cm, 0) & _son(dv.ayi, b))


# ---- 468.1
@K("d-kartlar#468.1", "RSI(14) uyumsuzluk onay barında ayı -> short, boğa -> long")
def _(df):
    dv = divergence(df, "rsi")
    return _o(dv.boga, dv.ayi)


# ---- 472.0
@K("d-kartlar#472.0", "eşit dip (tepe) = esit_tepe_dip; süpürme = likidite_supurme; ardından 20 bar içinde son pivot tepe (dip) kapanışla kırılırsa yapı kayması girişi")
def _(df):
    e = esit_tepe_dip(df); sw = likidite_supurme(df); sp = son_pivotlar(df); b = _bek()
    sl = _son((sw == 1) & e.dip.shift(1, fill_value=False), b); ss = _son((sw == -1) & e.tepe.shift(1, fill_value=False), b)
    return _o(sl & kirilim(df, sp.tepe1, 1), ss & kirilim(df, sp.dip1, -1))


RED("d-kartlar#197.6", "vadeli verisi yok (F)")
