"""B_5 kitap kartı stratejileri (öznel TA kavramları ortak_b/ortak tanımlarıyla)."""
from ortak_b import *
from ortak_b import _ayna, _atr, _yon, _bolge_izle, _iki_yon, _t
STRATEJILER, KODLANMADI, NOT = {}, {}, {}
P = "d-kartlar#"
W = V["formasyon_bekleme"]          # "bekleme / pencere" için ortak varsayılan (20)
KISA = " | kart kısa zaman dilimi (1m-15m) için yazılmış"


def kayit(kid, nt=""):
    def d(f):
        STRATEJILER[P + kid] = f
        NOT[P + kid] = nt
        return f
    return d


def yok(kid, neden):
    KODLANMADI[P + kid] = neden


def _f(x):
    return x.fillna(False).astype(bool)


def S(l=None, s=None, **kw):
    d = {}
    if l is not None: d["long_giris"] = _f(l)
    if s is not None: d["short_giris"] = _f(s)
    for k, v in kw.items():
        d[k] = _f(v) if (hasattr(v, "dtype") and k.endswith("cikis")) else v
    return d


def kenar(x):
    x = _f(x)
    return x & ~x.shift(1, fill_value=False)


def _son(x, k):
    return _f(x).astype(float).rolling(k, min_periods=1).max() > 0


def _per(df):
    return "W" if (df.index[1] - df.index[0]) >= pd.Timedelta("1D") else "D"


def _utf(df, fonk):
    return htf_uygula(df, _per(df), fonk)


def _yk(df):
    y = yapi_kirilimi(df)
    return y.bos + y.choch


def _mum_b(df):
    return (pin_bar(df) == 1) | boga_yutan(df) | cekic(df)


def _mum_a(df):
    return (pin_bar(df) == -1) | ayi_yutan(df) | kayan_yildiz(df)


def _fitil(df):
    alt = df[["open", "close"]].min(axis=1) - df.low
    ust = df.high - df[["open", "close"]].max(axis=1)
    return alt, ust


def _ob(df):
    o = order_block(df)
    return kenar(bolgede(df, o.boga_alt, o.boga_ust)), kenar(bolgede(df, o.ayi_alt, o.ayi_ust))


def _az(df):
    z = arz_talep_bolgesi(df)
    return kenar(bolgede(df, z.boga_alt, z.boga_ust)), kenar(bolgede(df, z.ayi_alt, z.ayi_ust))


def _sahte(df, k=None):
    return sahte_kirilim(df, None, -1, k), sahte_kirilim(df, None, 1, k)


def _ikinci(df, alt, ust, arz=False):
    """Bölgeye ikinci giriş (ilk testten sonra); fitil bölgeyi deldiyse bölge tüketilmiş sayılır."""
    zid = (alt != alt.shift(1)).cumsum()
    tk = kenar(bolgede(df, alt, ust))
    sayi = tk.astype(int).groupby(zid).cumsum()
    del_ = (df.high > ust) if arz else (df.low < alt)
    del_ = _f(del_).astype(int)
    once = (del_.groupby(zid).cumsum() - del_) > 0
    return tk & (sayi == 2) & ~once


def _ilk(df, alt, ust):
    zid = (alt != alt.shift(1)).cumsum()
    tk = kenar(bolgede(df, alt, ust))
    return tk & (tk.astype(int).groupby(zid).cumsum() == 1)


def _formlar(df, kisa, uzun, hedef=True):
    """kisa/uzun: formasyon çıktıları (sinyal, hedef). Hedef: fiyat seviyesi çıkışı."""
    sg = pd.Series(False, index=df.index); lg = sg.copy(); sc = sg.copy(); lc = sg.copy()
    for o in kisa:
        sg = sg | _f(o.sinyal); sc = sc | (df.low <= o.hedef.ffill(limit=W))
    for o in uzun:
        lg = lg | _f(o.sinyal); lc = lc | (df.high >= o.hedef.ffill(limit=W))
    return S(lg, sg, long_cikis=lc, short_cikis=sc) if hedef else S(lg, sg)


def _hm(df, cols=None):
    h = harmonik(df)
    if cols: h = h[cols]
    return (h > 0).any(axis=1), (h < 0).any(axis=1)


def _fib_kume(df, oranlar, uzantilar, tol):
    z = zigzag(df); sayi = pd.Series(0, index=df.index)
    for a, b in (("p2", "p1"), ("p3", "p2"), ("p4", "p3")):
        bas, uc = z[a], z[b]; boy = uc - bas
        for r in oranlar: sayi = sayi + ((uc - r * boy - df.close).abs() <= tol).astype(int)
        for r in uzantilar: sayi = sayi + ((bas + r * boy - df.close).abs() <= tol).astype(int)
    return sayi


def _avwap(df, a):
    tp = (df.high + df.low + df.close) / 3
    pv = (tp * df.volume).cumsum().to_numpy(); vv = df.volume.cumsum().to_numpy()
    ai = a.to_numpy(float); ok = ~np.isnan(ai); k = np.where(ok, ai, 0).astype(int)
    p0 = np.where(k > 0, pv[np.maximum(k - 1, 0)], 0.0); v0 = np.where(k > 0, vv[np.maximum(k - 1, 0)], 0.0)
    with np.errstate(all="ignore"):
        out = np.where(ok, (pv - p0) / (vv - v0), np.nan)
    return pd.Series(out, index=df.index)


def _vol_at(df, i):
    v = df.volume.to_numpy(float); ii = i.to_numpy(float); ok = ~np.isnan(ii)
    return pd.Series(np.where(ok, v[np.where(ok, ii, 0).astype(int)], np.nan), index=df.index)


def _dedupe(l, s):
    """Aynı yönde art arda iki sinyal üretme; önce karşıt yönde sinyal gerekir."""
    la = l.to_numpy(); sa = s.to_numpy(); lo = np.zeros(len(la), bool); so = lo.copy(); son = 0
    for t in range(len(la)):
        if la[t] and son != 1: lo[t] = True; son = 1
        elif sa[t] and son != -1: so[t] = True; son = -1
    return pd.Series(lo, index=l.index), pd.Series(so, index=l.index)


def _onceki_hl(df):
    d = onceki_seviyeler(df, "D"); w = onceki_seviyeler(df, "W")
    return [d.yuksek, w.yuksek], [d.dusuk, w.dusuk]


# =============================================================== kartlar
@kayit("472.6", "HTF=üst periyot (1d veri->W, 4h->D) S/R; son dip/tepe kırılımı=bos+choch (pivot_n=5); FVG girişi=ilk değme; pencere W=formasyon_bekleme=20 (kartta yok → varsayılan)" + KISA)
def s_472_6(df):
    h = _utf(df, destek_direnc_seviyeleri); f = fvg(df); k = _yk(df)
    l = _son(seviyeye_yakin(df, h.destek), W) & _son(k == 1, W) & kenar(bolgede(df, f.boga_alt, f.boga_ust))
    s = _son(seviyeye_yakin(df, h.direnc), W) & _son(k == -1, W) & kenar(bolgede(df, f.ayi_alt, f.ayi_ust))
    return S(l, s)


@kayit("478.2", "ortalama türü kartta yok → SMA(ma_uzun=50) (kendi TF ve üst TF); kümelenme bandı kartın %0.5'i; destek=bölgeye değip üstünde kapanış, direnç=altında kapanış; yön kartta yok → simetrik")
def s_478_2(df):
    a = sma(df.close, V["ma_uzun"]); b = _utf(df, lambda h: sma(h.close, V["ma_uzun"]))
    kum = (a - b).abs() <= 0.005 * b
    lo = np.minimum(a, b); hi = np.maximum(a, b); t = kum & bolgede(df, lo, hi)
    return S(kenar(t & (df.close >= hi)), kenar(t & (df.close <= lo)))


yok("481.0", "filtre: giriş yok")


@kayit("481.1", "bölge=arz_talep_bolgesi (baz_n=3, baz_atr=1.5), giriş bölgeye ilk değme (limit proksimal yaklaşımı); stop distal yerine varsayılan 2×ATR (kartta yok)")
def s_481_1(df):
    l, s = _az(df); return S(l, s)


@kayit("481.2", "bölge=arz_talep_bolgesi; ikinci test girişi; fitil bölgeyi delerse tüketilmiş; 'tepki' ilk testten sonra bölge dışına çıkış olarak ima")
def s_481_2(df):
    z = arz_talep_bolgesi(df)
    return S(_ikinci(df, z.boga_alt, z.boga_ust), _ikinci(df, z.ayi_alt, z.ayi_ust, True))


@kayit("481.3", "yalnız dönüş kalıbı: bölge oluşumunda baz_n+1 bar önceki kapanış, direk_n=10 bar öncesinden düşük (DBR) / yüksek (RBD); önceki ayak ölçüsü kartta yok → direk_n")
def s_481_3(df):
    z = arz_talep_bolgesi(df); n = V["baz_n"] + 1; m = V["direk_n"]
    dus = df.close.shift(n) < df.close.shift(n + m); yuk = df.close.shift(n) > df.close.shift(n + m)
    ob = z.boga_alt.notna() & (z.boga_alt != z.boga_alt.shift(1)); oa = z.ayi_alt.notna() & (z.ayi_alt != z.ayi_alt.shift(1))
    dbr = (dus & ob).where(ob).ffill().fillna(False).astype(bool)
    rbd = (yuk & oa).where(oa).ffill().fillna(False).astype(bool)
    l, s = _az(df); return S(l & dbr, s & rbd)


@kayit("481.4", "momentum mumu=itki_mumu (aralık>=1.5ATR, gövde>=%60), taban=arz_talep_bolgesi bazı (3 bar); giriş bölgeye ilk dönüş" + KISA)
def s_481_4(df):
    l, s = _az(df); return S(l, s)


@kayit("482.2", "birincil trend=üst TF trend_yonu; ikincil tepki=son bacağın geri çekilmesi; %50 kartta örnek → [0,0.5] geri çekilme bandı; yön trend yönünde; giriş bandın ilk değmesi")
def s_482_2(df):
    u = _utf(df, trend_yonu); fb = fib_bolgesinde(df, 0.0, 0.5)
    return S(kenar((u == 1) & (fb > 0)), kenar((u == -1) & (fb < 0)))


@kayit("482.4", "yatay hat=range_tespit (20 bar, 5ATR, ADX<25); hacimli=hacim_teyidi; ana trend=trend_yonu; kırılım trend yönünde")
def s_482_4(df):
    r = range_tespit(df); t = trend_yonu(df); h = hacim_teyidi(df)
    return S(r.aktif & (df.close > r.ust) & h & (t == 1), r.aktif & (df.close < r.alt) & h & (t == -1))


@kayit("482.5", "çift tepe/dip=cift_tepe/cift_dip (boyun kırılımı); ikinci tepede hacim azalıyor = ikinci tepe barı hacmi < ilk tepe barı hacmi (sinyal barındaki zigzag p1/p3); iki yön")
def s_482_5(df):
    zt = zigzag(df); zd = zigzag(_ayna(df))
    st = cift_tepe(df).sinyal & (_vol_at(df, zt.i1) < _vol_at(df, zt.i3))
    ld = cift_dip(df).sinyal & (_vol_at(df, zd.i1) < _vol_at(df, zd.i3))
    return S(ld, st)


@kayit("483.0", "seviyeler: önceki gün/hafta yüksek-düşük + yuvarlak_sayi; iğne=fitil>0.6×gövde (kart); geri dönüş=seviyenin içinde kapanış; yön geri dönüş yönünde" + KISA)
def s_483_0(df):
    ust_s, alt_s = _onceki_hl(df); yr = yuvarlak_sayi(df); a, u = _fitil(df); g = govde(df)
    l = pd.Series(False, index=df.index); s = l.copy()
    for lv in alt_s + [yr.alt.shift(1)]: l = l | ((df.low < lv) & (df.close > lv))
    for lv in ust_s + [yr.ust.shift(1)]: s = s | ((df.high > lv) & (df.close < lv))
    return S(l & (a > 0.6 * g), s & (u > 0.6 * g))


yok("483.3", "filtre: giriş yok")
yok("486.2", "filtre: giriş yok")


@kayit("487.0", "kutu=range_tespit; üst bant kırılımı girişi (yalnız long); çıkış: yükselen dip bozulunca = kapanışın son pivot dibin altına inmesi")
def s_487_0(df):
    r = range_tespit(df); s = son_pivotlar(df)
    return S(r.aktif & (df.close > r.ust), long_cikis=kirilim(df, s.dip1, -1))


yok("487.2", "çoklu varlık (M)")
yok("497.3", "çoklu varlık (M)")


@kayit("500.1", "baş-omuz→short, ters baş-omuz→long (boyun kırılımı); hedef=formasyon hedef kolonu, çıkış fiyat seviyesiyle (W=20 bar geçerli)")
def s_500_1(df):
    return _formlar(df, [bas_omuz(df)], [ters_bas_omuz(df)])


@kayit("534.2", "yeni yapı=BOS/CHoCH yönü (yapi_kirilimi.yon); geri çekilme derinliği fib_bolgesinde(.382,.618); yön yapı yönünde")
def s_534_2(df):
    y = yapi_kirilimi(df).yon; fb = fib_bolgesinde(df, 0.382, 0.618)
    return S(kenar((y == 1) & (fb > 0)), kenar((y == -1) & (fb < 0)))


yok("541.0", "filtre: giriş yok")


@kayit("541.5", "üst TF=üst periyot trend_yonu; ilk geri çekilme=geri_cekilme (EMA20/50) son W=20 barda; dürtü=itki_mumu; yalnız long (impulse buy)" + KISA)
def s_541_5(df):
    u = _utf(df, trend_yonu)
    return S((u == 1) & _son(geri_cekilme(df) == 1, W) & (itki_mumu(df) == 1))


yok("541.6", "filtre: giriş yok")
yok("552.2", "filtre: giriş yok")


@kayit("558.0", "trend=trend_yonu; RSI(14) geri çekilip dönüş = RSI[t-1] yerel dip/tepe ve RSI[t] yön değiştirir (seviye kartta yok)")
def s_558_0(df):
    r = rsi(df.close, V["rsi_n"]); t = trend_yonu(df)
    l = (t == 1) & (r.shift(1) < r.shift(2)) & (r > r.shift(1))
    s = (t == -1) & (r.shift(1) > r.shift(2)) & (r < r.shift(1))
    return S(l, s)


@kayit("558.1", "divergence(rsi) boğa→long, ayı→short (dönüş adayı)")
def s_558_1(df):
    d = divergence(df, "rsi"); return S(d.boga, d.ayi)


yok("560.3", "tanımsız kavram: Elliott köşegen üçgen (3-3-3-3-3 dalga sayımı)")
yok("562.4", "tanımsız kavram: nokta ve şekil grafiği (sütun/kutu dönüş eşiği ortak tanımda yok)")
yok("562.5", "saat penceresi (Z)")


@kayit("563.0", "order_block (BOS sonrası son karşıt mum) bölgesine ilk dönüş; trend yönü=son yapı kırılım yönü")
def s_563_0(df):
    l, s = _ob(df); y = yapi_kirilimi(df).yon
    return S(l & (y == 1), s & (y == -1))


@kayit("563.1", "likidite_supurme sonra W=20 bar içinde karşı yönde BOS/CHoCH (kırılım yönü) → dönüş yönünde giriş" + KISA)
def s_563_1(df):
    sp = likidite_supurme(df); k = _yk(df)
    return S(kenar(_son(sp == 1, W) & (k == 1)), kenar(_son(sp == -1, W) & (k == -1)))


yok("568.1", "saat penceresi (Z)")


@kayit("568.6", "çapa=üst TF trend_yonu; sıkışma=sikisma (BB/KC) bitişinde Donchian(20) kırılımı yönünde giriş (ek giriş/küçük pozisyon boyutu uygulanmadı)")
def s_568_6(df):
    u = _utf(df, trend_yonu); sk = _son(sikisma(df).shift(1), 1); n = V["kanal_n"]
    up, dn = donchian(df, n)
    return S((u == 1) & sk & (df.close > up), (u == -1) & sk & (df.close < dn))


@kayit("570.6", "güçlü trend=guclu_trend (ADX>=25); geri çekilme=geri_cekilme (EMA20/50); geri çekilme tepesi/dibinin kapanışla kırılımı, bekleme W=20" + KISA)
def s_570_6(df):
    g = geri_cekilme(df); ph = df.high.where(g == 1).ffill(limit=W); pl = df.low.where(g == -1).ffill(limit=W)
    t = guclu_trend(df)
    return S((t == 1) & kirilim(df, ph, 1), (t == -1) & kirilim(df, pl, -1))


@kayit("573.0", "trend=trend_yonu; seviye=S/R yakını; formasyon=çekiç/boğa yutan (ayı: kayan yıldız/ayı yutan; delici/yıldız ortak tanımda yok); gövde>önceki n_bar=20 ort. gövde")
def s_573_0(df):
    t = trend_yonu(df); big = govde(df) > sma(govde(df).shift(1), V["n_bar"]); sr = destek_direnc_seviyeleri(df)
    return S((t == 1) & seviyeye_yakin(df, sr.destek) & (cekic(df) | boga_yutan(df)) & big,
             (t == -1) & seviyeye_yakin(df, sr.direnc) & (kayan_yildiz(df) | ayi_yutan(df)) & big)


@kayit("573.1", "seviye=S/R; iki ardışık barın seviye bölgesine değmesi, ikincinin kapanışı daha yüksek (dip)/düşük (tepe)")
def s_573_1(df):
    sr = destek_direnc_seviyeleri(df)
    l = seviyeye_yakin(df, sr.destek) & seviyeye_yakin(df, sr.destek).shift(1, fill_value=False) & (df.close > df.close.shift(1))
    s = seviyeye_yakin(df, sr.direnc) & seviyeye_yakin(df, sr.direnc).shift(1, fill_value=False) & (df.close < df.close.shift(1))
    return S(l, s)


@kayit("577.0", "order_block bölgesine ilk dönüş (itki eşiği/bölge genişliği: ortak_b varsayılanları)")
def s_577_0(df):
    l, s = _ob(df); return S(l, s)


@kayit("577.4", "4 seviye ölçütü kartta yok → 'güçlü' = dokunuş>=3 (ortak tanım); güçlü bölgede kırılım yerine tepki (long destekte, short dirençte)")
def s_577_4(df):
    sr = destek_direnc_seviyeleri(df)
    return S(kenar(seviyeye_yakin(df, sr.destek) & (sr.destek_dokunus >= 3)), kenar(seviyeye_yakin(df, sr.direnc) & (sr.direnc_dokunus >= 3)))


@kayit("579.1", "3 gün düşüş=art arda 3 düşük kapanış; 4. gün dip sweep=likidite_supurme ve yukarı dönüş; yükseliş için simetrik")
def s_579_1(df):
    c = df.close; d3 = (c.shift(1) < c.shift(2)) & (c.shift(2) < c.shift(3)) & (c.shift(3) < c.shift(4))
    u3 = (c.shift(1) > c.shift(2)) & (c.shift(2) > c.shift(3)) & (c.shift(3) > c.shift(4)); sp = likidite_supurme(df)
    return S(d3 & (sp == 1), u3 & (sp == -1))


yok("579.2", "saat penceresi (Z)")


@kayit("581.0", "sweep=önceki gün/hafta yüksek-düşük aşıp içeride kapanış + uzun fitil (pin_bar); onay=sonraki 3 barda sweep ucu aşılmadan ters yönde kapanış (kırmızı/yeşil mum); limit giriş yerine kapanışta giriş" + KISA)
def s_581_0(df):
    ust_s, alt_s = _onceki_hl(df); pb = pin_bar(df)
    sl = pd.Series(False, index=df.index); ss = sl.copy()
    for lv in alt_s: sl = sl | ((df.low < lv) & (df.close > lv) & (pb == 1))
    for lv in ust_s: ss = ss | ((df.high > lv) & (df.close < lv) & (pb == -1))
    lo = df.low.where(sl).ffill(limit=2).shift(1); hi = df.high.where(ss).ffill(limit=2).shift(1)
    return S(lo.notna() & (df.close > df.open) & (df.low >= lo), hi.notna() & (df.close < df.open) & (df.high <= hi))


@kayit("581.3", "kama=kama (daralan, yukselen/dusen); kırılım önceki pivot tepe/dibi de aşar ve sahte_k=3 bar içinde kapanışla geri alınırsa kırılımın tersine; kırılan çizgi seviyesi=kırılım barındaki çizgi" + KISA)
def s_581_3(df):
    def f(d):
        k = kama(d); s = son_pivotlar(d); kir = (k.kirilim == 1) & (d.high > s.tepe1.shift(1))
        lv = k.ust.where(kir).ffill(limit=V["sahte_k"])
        return (d.close < lv) & (d.close.shift(1) >= lv)
    return S(f(_ayna(df)), f(df))


@kayit("583.0", "arz çizgisi=trend_cizgisi.ust (eğim<0) yukarı kapanış kırılımı→long; talep çizgisi=trend_cizgisi.alt (eğim>0) aşağı kırılım→short (pivot_n=5)")
def s_583_0(df):
    tc = trend_cizgisi(df)
    return S((tc.ust_egim < 0) & kirilim(df, tc.ust, 1, tc.ust_egim), (tc.alt_egim > 0) & kirilim(df, tc.alt, -1, tc.alt_egim))


@kayit("585.0", "range_tespit kenarı: alt kenar→long, üst kenar→short; çıkış: kırılım (kapanış range dışında). Zaman aşımı çıkışı (sabit bar sayısı kartta yok, motor desteklemiyor) uygulanmadı")
def s_585_0(df):
    r = range_tespit(df); k = range_kenari(df)
    return S(kenar(k == 1), kenar(k == -1), long_cikis=df.close < r.alt, short_cikis=df.close > r.ust)


@kayit("607.0", "likidite_supurme (swing high üstü, -1) sonra W+retest_bakis=40 bar içinde boğa order block'un kırılması ve kırılan bölgeye geri test (breaker); long için ayna")
def s_607_0(df):
    o = order_block(df); sp = likidite_supurme(df); w = W + V["retest_bakis"]
    s = retest(df, o.boga_alt.ffill(), -1) & _son(sp == -1, w)
    l = retest(df, o.ayi_ust.ffill(), 1) & _son(sp == 1, w)
    return S(l, s)


@kayit("607.2", "başarısız likidite toplama=son pivot tepe alçak (tepe1<tepe2)/dip yüksek; yapı kırılımı yönünde ve fib %50 geri çekilme (kart) bölgesine değme" + " | 'hareketin %50'si' = son bacağın 0.5 geri çekilmesi")
def s_607_2(df):
    s = son_pivotlar(df); y = yapi_kirilimi(df).yon; fb = fib_bolgesinde(df, 0.5, 0.5)
    return S(kenar((s.dip1 > s.dip2) & (y == 1) & (fb > 0)), kenar((s.tepe1 < s.tepe2) & (y == -1) & (fb < 0)))


@kayit("607.5", "likidite_supurme son 2 bar içinde; geri test=son karşıt mumun %50 seviyesi (high+low)/2; giriş: bar o seviyeye değip yön tarafında kapanır" + KISA)
def s_607_5(df):
    sp = likidite_supurme(df); mid = ((df.high + df.low) / 2)
    ml = mid.where(df.close < df.open).ffill().shift(1); ms = mid.where(df.close > df.open).ffill().shift(1)
    return S(_son(sp.shift(1) == 1, 2) & (df.low <= ml) & (df.close >= ml), _son(sp.shift(1) == -1, 2) & (df.high >= ms) & (df.close <= ms))


yok("609.0", "filtre: giriş yok")


@kayit("609.2", "OB bölgesi, S/R (destek/direnç), önceki gün/hafta düşük-yüksek veya yuvarlak sayı ile örtüşürse giriş (örtüşme tolerance=yakin_atr×ATR)")
def s_609_2(df):
    o = order_block(df); tol = V["yakin_atr"] * _atr(df); sr = destek_direnc_seviyeleri(df); yr = yuvarlak_sayi(df)
    ust_s, alt_s = _onceki_hl(df)
    def ort(alt, ust, lv): return (alt <= lv + tol) & (ust >= lv - tol)
    lb = ort(o.boga_alt, o.boga_ust, sr.destek) | ort(o.boga_alt, o.boga_ust, yr.yakin)
    sb = ort(o.ayi_alt, o.ayi_ust, sr.direnc) | ort(o.ayi_alt, o.ayi_ust, yr.yakin)
    for lv in alt_s: lb = lb | ort(o.boga_alt, o.boga_ust, lv)
    for lv in ust_s: sb = sb | ort(o.ayi_alt, o.ayi_ust, lv)
    l, s = _ob(df); return S(l & lb, s & sb)


@kayit("609.5", "15m OB=order_block bölgesine W=20 bar içinde değme + mikro MSB=BOS/CHoCH yönü" + KISA)
def s_609_5(df):
    o = order_block(df); k = _yk(df)
    return S(kenar(_son(bolgede(df, o.boga_alt, o.boga_ust), W) & (k == 1)), kenar(_son(bolgede(df, o.ayi_alt, o.ayi_ust), W) & (k == -1)))


@kayit("617.0", "bayrak(df) (flama dahil; direk 10 bar>=4ATR, konsolidasyon 5-15 bar) kırılımı trend yönünde; stop karşı uç yerine varsayılan 2×ATR")
def s_617_0(df):
    b = bayrak(df).yon; return S(b == 1, b == -1)


@kayit("617.1", "cift_tepe/bas_omuz boyun kırılımı→short; cift_dip/ters_bas_omuz→long; stop varsayılan 2×ATR")
def s_617_1(df):
    return _formlar(df, [cift_tepe(df), bas_omuz(df)], [cift_dip(df), ters_bas_omuz(df)], hedef=False)


@kayit("617.3", "1h trend=üst periyot trend_yonu; küçük duraklama=range_tespit kırılımı trend yönünde" + KISA)
def s_617_3(df):
    u = _utf(df, trend_yonu); r = range_tespit(df)
    return S((u == 1) & r.aktif & (df.close > r.ust), (u == -1) & r.aktif & (df.close < r.alt))


@kayit("623.0", "Fib hedef kümesi: son 3 bacağın geri çekilme (V fib_geri) ve uzantı (V fib_uzanti) seviyelerinden >=3'ü kapanışın yakin_atr(0.5)×ATR içinde; mum onayı=pin/yutan/çekiç; yön=son bacak yönü")
def s_623_0(df):
    tol = V["yakin_atr"] * _atr(df); n = _fib_kume(df, V["fib_geri"], V["fib_uzanti"], tol); y = fib_seviyeleri(df).yon
    return S(kenar((n >= 3) & (y == 1) & _mum_b(df)), kenar((n >= 3) & (y == -1) & _mum_a(df)))


@kayit("623.1", "B oranına göre sınıf=harmonik (Gartley b=.618, Yarasa b=.382-.50 + D oranı); sınıfa özel stop/hedef kartta yok → varsayılan; D onayında giriş")
def s_623_1(df):
    l, s = _hm(df, ["gartley", "yarasa"]); return S(l, s)


@kayit("626.1", "harmonik abcd (C=.382-.886, CD=AB, tolerans %8); D onayında ters yönde giriş" + KISA)
def s_626_1(df):
    l, s = _hm(df, ["abcd"]); return S(l, s)


@kayit("631.4", "seviye=önceki ay/gün yüksek-düşük (tampon=yakin_atr 0.5×ATR kart); pin_bar veya doji; alt seviye→long, üst→short")
def s_631_4(df):
    m = onceki_seviyeler(df, "M"); d = onceki_seviyeler(df, "D"); pb = pin_bar(df); dj = doji(df)
    yl = seviyeye_yakin(df, m.dusuk) | seviyeye_yakin(df, d.dusuk); ys = seviyeye_yakin(df, m.yuksek) | seviyeye_yakin(df, d.yuksek)
    return S(yl & ((pb == 1) | dj), ys & ((pb == -1) | dj))


@kayit("631.5", "1h trend=üst TF trend_yonu; yerel kırılım=son pivot tepe/dip kapanışla kırılımı" + KISA)
def s_631_5(df):
    u = _utf(df, trend_yonu); s = son_pivotlar(df)
    return S((u == 1) & kirilim(df, s.tepe1, 1), (u == -1) & kirilim(df, s.dip1, -1))


@kayit("633.0", "üst TF trend_yonu; geri çekilme=geri_cekilme (son W=20 bar); momentum dönüşü=MACD(12,26,9) sinyal kesişimi (kartta tanım yok)")
def s_633_0(df):
    u = _utf(df, trend_yonu); m, sg, _ = macd(df.close, *V["macd"]); g = geri_cekilme(df)
    return S((u == 1) & _son(g == 1, W) & yukari_kesti(m, sg), (u == -1) & _son(g == -1, W) & asagi_kesti(m, sg))


@kayit("652.0", "trend=trend_yonu; geri çekilme fib_bolgesinde(.382,.618); trend yönünde ilk değme")
def s_652_0(df):
    t = trend_yonu(df); fb = fib_bolgesinde(df, 0.382, 0.618)
    return S(kenar((t == 1) & (fb > 0)), kenar((t == -1) & (fb < 0)))


@kayit("656.0", "Andrews çatalı (catal) orta çizgisinin kapanışla yukarı/aşağı kırılması (delme) ile yön; eğim=orta çizgi farkı; dokunma/sekme kolu kartta belirsiz → kodlanmadı")
def s_656_0(df):
    c = catal(df); e = c.orta.diff()
    return S(kirilim(df, c.orta, 1, e), kirilim(df, c.orta, -1, e))


yok("662.5", "vadeli verisi yok (F)")
yok("662.6", "vadeli verisi yok (F)")


@kayit("663.1", "uzun fitil: fitil>=2×gövde (kart); seviye=S/R yakını; fitilin tersine giriş (alt fitil+destek→long)")
def s_663_1(df):
    a, u = _fitil(df); g = govde(df); sr = destek_direnc_seviyeleri(df)
    return S((a >= 2 * g) & (a > 0) & seviyeye_yakin(df, sr.destek), (u >= 2 * g) & (u > 0) & seviyeye_yakin(df, sr.direnc))


yok("670.0", "filtre: giriş yok")


@kayit("670.1", "ayı rejimi=rejim()==-1; yükseliş tepkisi=geri_cekilme()==-1; göreli güç ölçütü kartta tanımsız → uygulanmadı; yalnız short")
def s_670_1(df):
    return S(s=(rejim(df) == -1) & (geri_cekilme(df) == -1))


@kayit("670.4", "dar bant=range_tespit (20 bar, 5ATR, ADX<25); bant kırılımı iki yön")
def s_670_4(df):
    r = range_tespit(df); return S(r.aktif & (df.close > r.ust), r.aktif & (df.close < r.alt))


@kayit("670.5", "uzun ortalama=SMA(ma_cok_uzun=200); yukarı kesişim son W=20 barda + daha yüksek dip (dip1>dip2); yalnız long; 1w kart → uygulama test TF'sinde")
def s_670_5(df):
    s = son_pivotlar(df); k = yukari_kesti(df.close, sma(df.close, V["ma_cok_uzun"]))
    return S(kenar(_son(k, W) & (s.dip1 > s.dip2)))


@kayit("673.0", "iki tepe arası vadinin kapanışla kırılması=cift_tepe sinyali; yalnız short; 10 gün geri dönüş ölçümü giriş değil")
def s_673_0(df):
    return S(s=cift_tepe(df).sinyal)


@kayit("673.1", "cift_tepe (short) / cift_dip (long) boyun kırılımı; hedef=boyun ∓ (tepe-boyun) fiyat seviyesinde çıkış")
def s_673_1(df):
    return _formlar(df, [cift_tepe(df)], [cift_dip(df)])


@kayit("673.2", "cift_tepe boyun kırılımı sonrası (W=20 bar) kapanış tepe seviyesi (=2×boyun-hedef) üstüne çıkarsa long (bozulmuş desen)")
def s_673_2(df):
    o = cift_tepe(df); lv = 2 * o.boyun - o.hedef
    return S(kirilim(df, lv, 1) & _son(o.sinyal.shift(1), W))


@kayit("673.6", "cift_tepe vadi (boyun) kırılımı → short" + KISA)
def s_673_6(df):
    return S(s=cift_tepe(df).sinyal)


@kayit("679.2", "yeniden zirve = yükselen yapıda BOS (bos==1); yalnız long; sert yükseliş/kısmi düzeltme ölçütü kartta yok → BOS yapısı")
def s_679_2(df):
    return S(bos(df) == 1)


yok("679.5", "filtre: giriş yok")


@kayit("680.0", "geri çekilme oranı band kartın %33-%67'si (fib_bolgesinde .33,.67); son bacak yönünde ilk değme; band dışına taşan 'trend bozulması' etiketi giriş değil")
def s_680_0(df):
    fb = fib_bolgesinde(df, 0.33, 0.67); return S(kenar(fb > 0), kenar(fb < 0))


@kayit("681.0", "referans=son onaylı pivot dip/tepe barı, kurulum=sonraki bar; onay=ref ve kurulum barlarının en yüksek (en düşük) değerinin üstünde (altında) ilk kapanış (pivot onaylandığı barda zaten üstteyse o bar); art arda aynı yön üretilmez")
def s_681_0(df):
    s = son_pivotlar(df); N = len(df); H = df.high.to_numpy(); L = df.low.to_numpy()
    def seviye(idx, tepe):
        i = idx.to_numpy(float); ok = ~np.isnan(i); a = np.where(ok, i, 0).astype(int); b = np.minimum(a + 1, N - 1)
        v = np.minimum(L[a], L[b]) if tepe else np.maximum(H[a], H[b])
        return pd.Series(np.where(ok, v, np.nan), index=df.index)
    lv_l = seviye(s.dip1_i, False); lv_s = seviye(s.tepe1_i, True)
    cl = (df.close > lv_l); cs = (df.close < lv_s)
    gl = (lv_l != lv_l.shift(1)).cumsum(); gs = (lv_s != lv_s.shift(1)).cumsum()
    l = cl & (cl.astype(int).groupby(gl).cumsum() == 1); sh = cs & (cs.astype(int).groupby(gs).cumsum() == 1)
    l, sh = _dedupe(l, sh)
    return S(l, sh)


yok("689.5", "çoklu varlık (M)")


@kayit("692.0", "onaylı yükseliş=swing_yapisi==1; %38.2 seviyesine (g382) ilk değme; çıkış: kapanış son pivot dibin altı (stop); yalnız long")
def s_692_0(df):
    s = son_pivotlar(df)
    return S(kenar((swing_yapisi(df) == 1) & (fib_bolgesinde(df, 0.382, 0.382) > 0)), long_cikis=kirilim(df, s.dip1, -1))


yok("694.4", "çoklu varlık (M)")


@kayit("698.1", "alt fitil>=2×gövde (kartta 2-3 → alt sınır 2); destek bölgesi=S/R destek yakını; 'önceki birkaç kırmızı mum'→ önceki baz_n=3 mum kırmızı (kartta sayı yok); yalnız long")
def s_698_1(df):
    a, _ = _fitil(df); g = govde(df); sr = destek_direnc_seviyeleri(df); k = V["baz_n"]
    kirmizi = pd.Series(True, index=df.index)
    for i in range(1, k + 1): kirmizi = kirmizi & (df.close.shift(i) < df.open.shift(i))
    return S((a >= 2 * g) & (g > 0) & seviyeye_yakin(df, sr.destek) & kirmizi)


yok("702.0", "filtre: giriş yok")


@kayit("706.0", "bayrak(df) kırılımı; hedef=kırılım barı kapanışı ± direk boyu (kırılım noktası yaklaşığı), çıkış fiyat seviyesinde (W=20)")
def s_706_0(df):
    b = bayrak(df); hl = (df.close + b.direk).where(b.yon == 1).ffill(limit=W); hs = (df.close - b.direk).where(b.yon == -1).ffill(limit=W)
    return S(b.yon == 1, b.yon == -1, long_cikis=df.high >= hl, short_cikis=df.low <= hs)


@kayit("706.3", "bayrak(df) kırılımı" + KISA)
def s_706_3(df):
    b = bayrak(df).yon; return S(b == 1, b == -1)


yok("714.1", "filtre: giriş yok")
yok("714.6", "filtre: giriş yok")


@kayit("717.1", "aralık=range_tespit; üst/alt sınır kapanış kırılımı (stop-entry yaklaşığı); emir iptal süresi uygulanmadı")
def s_717_1(df):
    r = range_tespit(df); return S(r.aktif & (df.close > r.ust), r.aktif & (df.close < r.alt))


@kayit("726.0", "arz_talep_bolgesi (baz_n=3, baz_atr=1.5, itki mumu); bölgeye ilk dönüşte giriş (kartta giriş açık değil → bölge girişi)")
def s_726_0(df):
    l, s = _az(df); return S(l, s)


@kayit("726.2", "sıkışma bölgesi=range_tespit; en yakın kenar=range_kenari (alt→long, üst→short); katmanlı emir uygulanmadı")
def s_726_2(df):
    k = range_kenari(df); return S(kenar(k == 1), kenar(k == -1))


@kayit("726.3", "yutan mum son W=20 barda + FVG bölgesine ilk dönüş (boğa yutan→boğa FVG long; ayı yutan→ayı FVG short)")
def s_726_3(df):
    f = fvg(df)
    return S(kenar(_son(boga_yutan(df), W) & bolgede(df, f.boga_alt, f.boga_ust)), kenar(_son(ayi_yutan(df), W) & bolgede(df, f.ayi_alt, f.ayi_ust)))


@kayit("726.5", "seviye 3+ test = S/R dokunuş>=3; kırılım sonrası geri dönüş=sahte_kirilim (k=3); ters yön")
def s_726_5(df):
    sr = destek_direnc_seviyeleri(df).shift(1)
    l, s = _sahte(df)
    return S(l & (sr.destek_dokunus >= 3), s & (sr.direnc_dokunus >= 3))


@kayit("729.0", "cift_tepe/bas_omuz boyun kırılımı→short, cift_dip/ters_bas_omuz→long (formasyonun çıktığı trendin tersi)")
def s_729_0(df):
    return _formlar(df, [cift_tepe(df), bas_omuz(df)], [cift_dip(df), ters_bas_omuz(df)], hedef=False)


@kayit("729.1", "cift_tepe/bas_omuz (short) ve cift_dip/ters_bas_omuz (long) boyun kırılımı; hedef=boyun ∓ yükseklik seviyesi; kısmi kapama yok")
def s_729_1(df):
    return _formlar(df, [cift_tepe(df), bas_omuz(df)], [cift_dip(df), ters_bas_omuz(df)])


@kayit("729.2", "ucgen kırılımı yalnız formasyonun son 1/3'ünde: bölünme (t-başlangıç)/(tepe noktası-başlangıç)>=2/3; tepe noktası=çizgilerin kesişimi")
def s_729_2(df):
    u = ucgen(df); tc = trend_cizgisi(df); s = son_pivotlar(df); t = _t(df)
    bas = np.maximum(s.tepe2_i, s.dip2_i)
    with np.errstate(all="ignore"):
        apex = t + (tc.ust - tc.alt) / (tc.alt_egim - tc.ust_egim)
        frac = (t - bas) / (apex - bas)
    return S((u.kirilim == 1) & (frac >= 2 / 3), (u.kirilim == -1) & (frac >= 2 / 3))


@kayit("729.3", "yükselen kama alt çizgi kapanış kırılımı→short; düşen kama üst çizgi kırılımı→long (kama.kirilim, tip bir önceki bar)")
def s_729_3(df):
    k = kama(df)
    return S((k.kirilim == 1) & k.dusen.shift(1, fill_value=False), (k.kirilim == -1) & k.yukselen.shift(1, fill_value=False))


@kayit("729.4", "dikdörtgen=range_tespit kırılımı; önceki trend=range başlangıcındaki (range_n bar önce) trend_yonu; yalnız aynı yönlü kırılım")
def s_729_4(df):
    r = range_tespit(df); t = trend_yonu(df).shift(V["range_n"])
    return S(r.aktif & (df.close > r.ust) & (t == 1), r.aktif & (df.close < r.alt) & (t == -1))


@kayit("729.5", "bayrak(df) kırılımı trend yönünde; hedef=kırılım kapanışı ± direk boyu seviyesi")
def s_729_5(df):
    b = bayrak(df); hl = (df.close + b.direk).where(b.yon == 1).ffill(limit=W); hs = (df.close - b.direk).where(b.yon == -1).ffill(limit=W)
    return S(b.yon == 1, b.yon == -1, long_cikis=df.high >= hl, short_cikis=df.low <= hs)


@kayit("729.6", "ucgen/bayrak kırılımı + hacim_teyidi + trend_yonu (kart: son 20-40 mum daralma → ortak üçgen tanımı)" + KISA)
def s_729_6(df):
    u = ucgen(df).kirilim; b = bayrak(df).yon; t = trend_yonu(df); h = hacim_teyidi(df)
    return S(((u == 1) | (b == 1)) & h & (t == 1), ((u == -1) | (b == -1)) & h & (t == -1))


yok("730.1", "filtre: giriş yok")


@kayit("730.2", "order_block (BOS sonrası son karşıt mum) bölgesine ilk dönüş; bölge kırılınca iptal ortak tanımda")
def s_730_2(df):
    l, s = _ob(df); return S(l, s)


@kayit("730.3", "eşit tepe/dip (esit_tepe_dip, tol 0.25 ATR) bir önceki barda var + likidite_supurme (kapanış içeride)")
def s_730_3(df):
    e = esit_tepe_dip(df).shift(1); sp = likidite_supurme(df)
    return S((sp == 1) & e.dip.fillna(False).astype(bool), (sp == -1) & e.tepe.fillna(False).astype(bool))


@kayit("730.5", "HTF OB=order_block bölgesi son W=20 barda değdi + ilk BOS/CHoCH yönü" + KISA)
def s_730_5(df):
    o = order_block(df); k = _yk(df)
    return S(kenar(_son(bolgede(df, o.boga_alt, o.boga_ust), W) & (k == 1)), kenar(_son(bolgede(df, o.ayi_alt, o.ayi_ust), W) & (k == -1)))


yok("735.1", "filtre: giriş yok")


@kayit("744.3", "formasyon=boğa: çekiç/boğa yutan (ayı: kayan yıldız/ayı yutan); RSI<30 (>70) kart; 'destek/EMA üzerinde kapanış'=kapanış EMA(ma_kisa=20) üstünde/altında (EMA periyodu kartta yok)")
def s_744_3(df):
    r = rsi(df.close, V["rsi_n"]); e = ema(df.close, V["ma_kisa"])
    return S((cekic(df) | boga_yutan(df)) & (r < V["rsi_alt"]) & (df.close > e), (kayan_yildiz(df) | ayi_yutan(df)) & (r > V["rsi_ust"]) & (df.close < e))


@kayit("758.3", "son onaylı pivottan 9/18/26 bar sonra + tepki=kapanışın Ichimoku kijun'u (26) kesmesi; dip pivot→long, tepe pivot→short")
def s_758_3(df):
    s = son_pivotlar(df); t = _t(df); k = ichimoku(df).kijun
    return S((t - s.dip1_i).isin([9, 18, 26]) & yukari_kesti(df.close, k), (t - s.tepe1_i).isin([9, 18, 26]) & asagi_kesti(df.close, k))


@kayit("761.2", "başarısız geri çekilme=trend yönünün tersi son pivot kırılımı kapanışla geri alınır (sahte_kirilim, k=3); trend=trend_yonu; iki yön")
def s_761_2(df):
    s = son_pivotlar(df); t = trend_yonu(df)
    return S((t == 1) & sahte_kirilim(df, s.dip1, -1), (t == -1) & sahte_kirilim(df, s.tepe1, 1))


@kayit("761.5", "trend değişimi=CHoCH; yeni yönde geri_cekilme (EMA20/50) ilk görülen bar")
def s_761_5(df):
    y = yapi_kirilimi(df); g = geri_cekilme(df); grp = (y.choch != 0).cumsum()
    def ilk(h): return h & (h.astype(int).groupby(grp).cumsum() == 1) & (grp > 0)
    return S(ilk((g == 1) & (y.yon == 1)), ilk((g == -1) & (y.yon == -1)))


@kayit("767.0", "ilk ters kırılım=CHoCH sayılmaz; ikinci aynı yönlü kırılım (BOS) kendinden önceki olay CHoCH iken giriş")
def s_767_0(df):
    y = yapi_kirilimi(df); tur = pd.Series(np.where(y.choch != 0, 1.0, np.where(y.bos != 0, 2.0, np.nan)), index=df.index)
    onceki = tur.ffill().shift(1)
    return S((y.bos == 1) & (onceki == 1), (y.bos == -1) & (onceki == 1))


@kayit("767.1", "eşit tepe/dip (esit_tepe_dip, tolerans 0.25 ATR kartta yok) önceki barda var + likidite_supurme (kapanış içeride)")
def s_767_1(df):
    e = esit_tepe_dip(df).shift(1); sp = likidite_supurme(df)
    return S((sp == 1) & e.dip.fillna(False).astype(bool), (sp == -1) & e.tepe.fillna(False).astype(bool))


@kayit("767.3", "fvg bölgesine ilk dönüş; 'yapı yönünde tepki'=yapı yönü (yapi_kirilimi.yon) + tepki mumu (kapanış>açılış / <)")
def s_767_3(df):
    f = fvg(df); y = yapi_kirilimi(df).yon
    return S(kenar(bolgede(df, f.boga_alt, f.boga_ust)) & (y == 1) & (df.close > df.open), kenar(bolgede(df, f.ayi_alt, f.ayi_ust)) & (y == -1) & (df.close < df.open))


@kayit("767.5", "order_block (yapı kırılımından önceki son karşıt mum) bölgesine ilk dönüş")
def s_767_5(df):
    l, s = _ob(df); return S(l, s)


@kayit("767.6", "1h yapı=üst TF swing_yapisi; FVG bölgesine ilk dönüş yapı yönünde" + KISA)
def s_767_6(df):
    f = fvg(df); u = _utf(df, swing_yapisi)
    return S(kenar(bolgede(df, f.boga_alt, f.boga_ust)) & (u == 1), kenar(bolgede(df, f.ayi_alt, f.ayi_ust)) & (u == -1))


@kayit("771.2", "aşırı hareket=itki_mumu + asiri_hacim; sonrasında geri dönüş (fade): düşüş itkisi→long, yükseliş itkisi→short; ek filtre olarak kullanım kartta belirsiz → bağımsız sinyal")
def s_771_2(df):
    i = itki_mumu(df); a = asiri_hacim(df); return S((i == -1) & a, (i == 1) & a)


@kayit("777.0", "dalga 2 sonrası onay=elliott().dalga3 (0-1-2 kurulu, kapanış 1. dalga tepesini aşar); dalga 4 ortak tanımda yok → yalnız dalga 2; ilk stop kırılım ucunda yerine varsayılan 2×ATR")
def s_777_0(df):
    d = elliott(df).dalga3; return S(d == 1, d == -1)


yok("777.3", "filtre: giriş yok")


@kayit("777.4", "düşüş trendi=trend_yonu==-1; önceki dibin kapanışla kırılımı (son pivot dip); yalnız short")
def s_777_4(df):
    s = son_pivotlar(df); return S(s=(trend_yonu(df) == -1) & kirilim(df, s.dip1, -1))


@kayit("779.4", "harmonik (gartley/yarasa/kelebek/yengec/abcd) D onayında giriş; PRZ yaklaşımı ortak tanımın D oranlarıyla")
def s_779_4(df):
    l, s = _hm(df); return S(l, s)


@kayit("779.5", "kırılım kapanışı seviyenin 0.25 ATR ötesinde (kart); seviye=en yakın S/R; iki yön")
def s_779_5(df):
    return S(kirilim(df, None, 1, tampon_atr=0.25), kirilim(df, None, -1, tampon_atr=0.25))


@kayit("779.6", "Andrews çatalı (catal) alt çizgisine ilk değme→long, üst çizgisine→short (destek/direnç); hedef kartta yok → varsayılan")
def s_779_6(df):
    c = catal(df)
    return S(kenar(seviyeye_yakin(df, c.alt)), kenar(seviyeye_yakin(df, c.ust)))


@kayit("781.2", "range_kenari: alt kenar→long, üst kenar→short; kırılımda rejim değişimi: çıkış kapanış range dışında")
def s_781_2(df):
    r = range_tespit(df); k = range_kenari(df)
    return S(kenar(k == 1), kenar(k == -1), long_cikis=df.close < r.alt, short_cikis=df.close > r.ust)


@kayit("785.0", "taban mum=gövde<fitillerin(aralık-gövde)%50'si (kart); zone=taban mumunun [low,high]'ı, kendisinden önce ve sonra itki_mumu bacağı; bölgeye ilk dönüş; kapanış bölge altında→geçersiz" + KISA)
def s_785_0(df):
    g = govde(df); fit = (df.high - df.low) - g; taban = (g < 0.5 * fit)
    it = itki_mumu(df)
    def f(d, it_):
        m = (it_ == 1) & taban.shift(1) & (it_.shift(2) != 0)
        return _bolge_izle(d, m, d.low.shift(1), d.high.shift(1))
    b = f(df, it); a = f(_ayna(df), -it)
    return S(kenar(bolgede(df, b.alt, b.ust)), kenar(bolgede(df, -a.ust, -a.alt)))


@kayit("785.1", "DBR/RBR ayrımı etiket olarak uygulanmadı (kartta yalnız ölçüm); bölge=arz_talep_bolgesi girişi")
def s_785_1(df):
    l, s = _az(df); return S(l, s)


@kayit("786.2", "sahte_kirilim (S/R veya yuvarlak sayı seviyesi) + kırılım sonrası hacim patlaması yok (son sahte_k=3 barda hacim_teyidi yok)")
def s_786_2(df):
    yr = yuvarlak_sayi(df); hv = ~_son(hacim_teyidi(df), V["sahte_k"])
    l0, s0 = _sahte(df)
    s1 = sahte_kirilim(df, yr.ust, 1); l1 = sahte_kirilim(df, yr.alt, -1)
    return S((l0 | l1) & hv, (s0 | s1) & hv)


yok("794.0", "filtre: giriş yok")


@kayit("795.1", "yutan mum + anahtar seviye çakışması: range kenarı (range_kenari), EMA(ma_uzun=50) yakını veya son pivot dip/tepe yakını (EMA periyodu kartta yok)")
def s_795_1(df):
    k = range_kenari(df); e = ema(df.close, V["ma_uzun"]); s = son_pivotlar(df)
    l = (k == 1) | seviyeye_yakin(df, e) | seviyeye_yakin(df, s.dip1); sh = (k == -1) | seviyeye_yakin(df, e) | seviyeye_yakin(df, s.tepe1)
    return S(boga_yutan(df) & l, ayi_yutan(df) & sh)


@kayit("795.4", "doji=gövde<=aralığın %10'u (kart) range kenarında; sonraki barın kırılım yönünde giriş (sonraki kapanış doji yüksek/düşüğünü aşar)")
def s_795_4(df):
    d = doji(df, 0.1) & (range_kenari(df) != 0)
    return S(d.shift(1, fill_value=False) & (df.close > df.high.shift(1)), d.shift(1, fill_value=False) & (df.close < df.low.shift(1)))


@kayit("800.0", "impuls sonrası geri çekilme fib_bolgesinde(.382,.618) (0.786 'gerekirse' uygulanmadı); onay=pin/yutan/çekiç mumu; yön son bacak yönünde")
def s_800_0(df):
    fb = fib_bolgesinde(df, 0.382, 0.618)
    return S((fb > 0) & _mum_b(df), (fb < 0) & _mum_a(df))


@kayit("800.2", "son 3 bacağın Fib geri çekilme seviyelerinden >=2'si kapanışın %0.5 fiyat bandında (kart); yön son bacak yönünde" )
def s_800_2(df):
    n = _fib_kume(df, V["fib_geri"], (), 0.005 * df.close); y = fib_seviyeleri(df).yon
    return S(kenar((n >= 2) & (y == 1)), kenar((n >= 2) & (y == -1)))


@kayit("800.5", "son bacağın 0.618 geri çekilmesi (fib_bolgesinde .618) + hacim_teyidi; yön bacak yönünde" + KISA)
def s_800_5(df):
    fb = fib_bolgesinde(df, 0.618, 0.618); h = hacim_teyidi(df)
    return S(kenar((fb > 0) & h), kenar((fb < 0) & h))


@kayit("800.6", "elliott().dalga3 ve 2. dalga geri çekilmesi 0.618'e yakın (±harmonik_tol %8 göreli)")
def s_800_6(df):
    def f(d):
        z = zigzag(d); g = (z.p2 - z.p1) / (z.p2 - z.p3)
        return elliott(d).dalga3 == 1, (g - 0.618).abs() <= V["harmonik_tol"] * 0.618
    a, ga = f(df); b, gb = f(_ayna(df))
    return S(a & ga, b & gb)


yok("805.0", "saat penceresi (Z)")


@kayit("805.2", "boğa order_block (süpürmeden önceki son düşüş mumu bölgesi) bölgesine ilk dönüş; likidite_supurme son W+retest_bakis=40 barda" + KISA)
def s_805_2(df):
    o = order_block(df); sp = likidite_supurme(df); w = W + V["retest_bakis"]
    return S(kenar(bolgede(df, o.boga_alt, o.boga_ust) & _son(sp == 1, w)), kenar(bolgede(df, o.ayi_alt, o.ayi_ust) & _son(sp == -1, w)))


yok("807.0", "saat penceresi (Z)")
yok("807.1", "saat penceresi (Z)")
yok("807.3", "tanımsız kavram: TPO/tek fiyat seviyesi (profil kuyruğu)")


@kayit("807.4", "denge alanı=range_tespit; kabul=kopuş seviyesinin ötesinde iki ardışık kapanış; kopuş yönünde giriş")
def s_807_4(df):
    r = range_tespit(df); bu = r.aktif & (df.close > r.ust); bd = r.aktif & (df.close < r.alt)
    return S(bu.shift(1, fill_value=False) & (df.close > r.ust.shift(1)), bd.shift(1, fill_value=False) & (df.close < r.alt.shift(1)))


@kayit("807.5", "kırılım=kirilim() S/R; HTF değer alanı=üst periyot hacim_profili (50 bar, %70); kapanış HTF VAH üstünde→long, VAL altında→short")
def s_807_5(df):
    h = _utf(df, hacim_profili)
    return S(kirilim(df, None, 1) & (df.close > h.vah), kirilim(df, None, -1) & (df.close < h.val))


@kayit("810.3", "sahte_kirilim (S/R) dönüş sinyali; kalabalık pozisyon birikimi ölçütü kartta yok → ek filtre uygulanmadı")
def s_810_3(df):
    l, s = _sahte(df); return S(l, s)


yok("811.0", "filtre: giriş yok")


@kayit("811.4", "sahte_kirilim + dönüş barında hacim < SMA(hacim,20) (hacim düşüşü; eşik kartta yok)")
def s_811_4(df):
    l, s = _sahte(df); d = df.volume < sma(df.volume, V["hacim_n"])
    return S(l & d, s & d)


@kayit("814.2", "sahte_kirilim (S/R, k=3) ters yön")
def s_814_2(df):
    l, s = _sahte(df); return S(l, s)


@kayit("814.6", "S/R kapanış kırılımı girişi; stop=kırılan seviyenin hemen karşı tarafı: çıkış kapanışın kırılan seviyeye geri dönmesi")
def s_814_6(df):
    sr = destek_direnc_seviyeleri(df); kl = kirilim(df, None, 1); ks = kirilim(df, None, -1)
    lv_l = sr.direnc.shift(1).where(kl).ffill(); lv_s = sr.destek.shift(1).where(ks).ffill()
    return S(kl, ks, long_cikis=df.close < lv_l, short_cikis=df.close > lv_s)


yok("818.2", "vadeli verisi yok (F)")


@kayit("821.0", "yuvarlak seviye=yuvarlak_sayi (alt/üst, bir önceki bardaki); dokunup geri dönüş: low<=alt ve kapanış üstünde→long; high>=üst ve kapanış altında→short")
def s_821_0(df):
    yr = yuvarlak_sayi(df); a = yr.alt.shift(1); u = yr.ust.shift(1)
    return S((df.low <= a) & (df.close > a), (df.high >= u) & (df.close < u))


@kayit("824.0", "BOS sonrası referans=kırılımdan önceki pivot dip/tepe (BOS barındaki dip1/tepe1); geri çekilme bu seviyeye yakın (0.5 ATR) → giriş; BOS penceresi retest_bakis=20")
def s_824_0(df):
    s = son_pivotlar(df); b = bos(df); n = V["retest_bakis"]
    lv_l = s.dip1.shift(1).where(b == 1).ffill(limit=n); lv_s = s.tepe1.shift(1).where(b == -1).ffill(limit=n)
    return S(kenar(seviyeye_yakin(df, lv_l)), kenar(seviyeye_yakin(df, lv_s)))


@kayit("824.1", "order_block (kırılımdan önceki son karşıt mum) bölgesine ilk dönüş; yutma=son ob_bakis=10 barda yutan mum")
def s_824_1(df):
    l, s = _ob(df); n = V["ob_bakis"]
    return S(l & _son(boga_yutan(df), n), s & _son(ayi_yutan(df), n))


yok("824.2", "filtre: giriş yok")


@kayit("824.3", "bölge=arz_talep_bolgesi son W=20 barda değdi + CHoCH yönü (alt TF karakter değişimi) → giriş" + KISA)
def s_824_3(df):
    z = arz_talep_bolgesi(df); c = choch(df)
    return S(kenar(_son(bolgede(df, z.boga_alt, z.boga_ust), W) & (c == 1)), kenar(_son(bolgede(df, z.ayi_alt, z.ayi_ust), W) & (c == -1)))


@kayit("824.5", "talep/arz bölgesine değme + son W=20 barda hem düşüş hem yükseliş itki mumu (V şekli, ayrıntı kartta yok) → ilk dönüş girişi" + KISA)
def s_824_5(df):
    z = arz_talep_bolgesi(df); i = itki_mumu(df); v = _son(i == -1, W) & _son(i == 1, W)
    return S(kenar(bolgede(df, z.boga_alt, z.boga_ust) & v), kenar(bolgede(df, z.ayi_alt, z.ayi_ust) & v))


@kayit("828.0", "günlük boğa/ayı yutan + seviye=S/R destek/direnç yakını (sr_min_dokunus=2 ≥ kart '2-3')")
def s_828_0(df):
    sr = destek_direnc_seviyeleri(df)
    return S(boga_yutan(df) & seviyeye_yakin(df, sr.destek), ayi_yutan(df) & seviyeye_yakin(df, sr.direnc))


@kayit("828.5", "rol değişimi=retest() (kırılan direnç destek / kırılan destek direnç) yönünde giriş")
def s_828_5(df):
    return S(retest(df, None, 1), retest(df, None, -1))


@kayit("828.6", "yutan mum + önceki gün yüksek/düşük yakınlığı (yakin_atr=0.5 ATR)" + KISA)
def s_828_6(df):
    d = onceki_seviyeler(df, "D")
    return S(boga_yutan(df) & seviyeye_yakin(df, d.dusuk), ayi_yutan(df) & seviyeye_yakin(df, d.yuksek))


yok("829.1", "filtre: giriş yok")


@kayit("831.0", "çakışma=Fib geri çekilme (.382/.5/.618), klasik günlük/haftalık pivot (P,R1,S1,R2,S2) ve swing seviyesi (pivot dip/tepe) hepsi kapanışa 0.25 ATR (esit_tol_atr; 'küçük kesir') içinde; yön son bacak yönü")
def s_831_0(df):
    tol = V["esit_tol_atr"] * _atr(df); nf = _fib_kume(df, (0.382, 0.5, 0.618), (), tol) > 0
    pn = pivot_noktalari(df); ow = onceki_seviyeler(df, "W"); npv = pd.Series(False, index=df.index)
    for lv in [pn.P, pn.R1, pn.S1, pn.R2, pn.S2, ow.P, ow.R1, ow.S1, ow.R2, ow.S2]: npv = npv | ((lv - df.close).abs() <= tol)
    s = son_pivotlar(df); ns = ((s.dip1 - df.close).abs() <= tol) | ((s.tepe1 - df.close).abs() <= tol)
    y = fib_seviyeleri(df).yon; k = nf & npv & ns
    return S(kenar(k & (y == 1)), kenar(k & (y == -1)))


yok("832.2", "çoklu varlık (M)")


@kayit("838.0", "fib geri çekilme bandı fib_bolgesinde(.382,.618) (0.5 içinde); son bacak yönünde ilk değme")
def s_838_0(df):
    fb = fib_bolgesinde(df, 0.382, 0.618); return S(kenar(fb > 0), kenar(fb < 0))


yok("838.1", "filtre: giriş yok")
yok("839.0", "saat penceresi (Z)")
yok("839.3", "filtre: giriş yok")


@kayit("841.0", "likidite_supurme (son pivot ötesine taşıp içeride kapanış) → ters yön")
def s_841_0(df):
    sp = likidite_supurme(df); return S(sp == 1, sp == -1)


@kayit("841.1", "order_block (son karşıt mum) bölgesine ilk dönüş; bölge korunursa=kapanış bölge ötesine geçmez (ortak geçersizleşme)")
def s_841_1(df):
    l, s = _ob(df); return S(l, s)


yok("841.2", "filtre: giriş yok")


@kayit("841.3", "yapı kırılımı (son onaylı pivot tepe/dip kapanışla aşımı = BOS/CHoCH yönü) yönünde giriş")
def s_841_3(df):
    k = _yk(df); return S(k == 1, k == -1)


@kayit("843.1", "range_tespit kırılımı; hedef=kırılım seviyesi ± range genişliği (olculen_hedef), çıkış fiyat seviyesinde W=20")
def s_843_1(df):
    r = range_tespit(df); w = r.ust - r.alt; bl = r.aktif & (df.close > r.ust); bs = r.aktif & (df.close < r.alt)
    hl = olculen_hedef(r.ust, w, 1).where(bl).ffill(limit=W); hs = olculen_hedef(r.alt, w, -1).where(bs).ffill(limit=W)
    return S(bl, bs, long_cikis=df.high >= hl, short_cikis=df.low <= hs)


@kayit("843.2", "birikim().spring→long, upthrust→short")
def s_843_2(df):
    b = birikim(df); return S(b.spring, b.upthrust)


@kayit("843.5", "dağıtım (birikim().dagitim) + düşük tepe (tepe1<tepe2, LPSY) + range alt kenarının kapanışla kırılması → short; yalnız short")
def s_843_5(df):
    r = range_tespit(df); b = birikim(df); s = son_pivotlar(df)
    return S(s=r.aktif & (df.close < r.alt) & (s.tepe1 < s.tepe2) & b.dagitim)


@kayit("844.1", "RSI(14) serisine trend_cizgisi: düşen RSI tepe çizgisinin yukarı kırılması→long; yükselen dip çizgisinin aşağı kırılması→short (simetri); 'aşağı sekme' kolu uygulanmadı")
def s_844_1(df):
    r = rsi(df.close, V["rsi_n"]); d = pd.DataFrame({"open": r, "high": r, "low": r, "close": r, "volume": df.volume}); tc = trend_cizgisi(d)
    return S((tc.ust_egim < 0) & kirilim(d, tc.ust, 1, tc.ust_egim), (tc.alt_egim > 0) & kirilim(d, tc.alt, -1, tc.alt_egim))


@kayit("846.1", "çapa=son pivot dip (long) / tepe (short) barı; trend=trend_yonu; fiyat VWAP'a değip trend yönünde kapanış; stop VWAP'ın diğer tarafı yerine varsayılan 2×ATR")
def s_846_1(df):
    s = son_pivotlar(df); t = trend_yonu(df); al = _avwap(df, s.dip1_i); au = _avwap(df, s.tepe1_i)
    return S((t == 1) & (df.low <= al) & (df.close > al), (t == -1) & (df.high >= au) & (df.close < au))


@kayit("846.2", "çapa=son itki_mumu ∧ asiri_hacim barı (haber anı yaklaşığı); çapa yönü (itki yönü) ile VWAP'a geri test: değip yönde kapanış" + KISA)
def s_846_2(df):
    m = (itki_mumu(df) != 0) & asiri_hacim(df); pos = pd.Series(np.arange(len(df), dtype=float), index=df.index).where(m).ffill()
    yn = itki_mumu(df).where(m).ffill(); a = _avwap(df, pos)
    return S((yn == 1) & (df.low <= a) & (df.close > a) & ~m, (yn == -1) & (df.high >= a) & (df.close < a) & ~m)


@kayit("846.3", "çapa=son profil_n=50 barda en yüksek hacimli bar (kartta N yok → V profil_n); VWAP'a değip üstünde kapanış→long, altında→short")
def s_846_3(df):
    n = V["profil_n"]; am = df.volume.rolling(n).apply(np.argmax, raw=True)
    pos = pd.Series(np.arange(len(df), dtype=float), index=df.index) - (n - 1) + am; a = _avwap(df, pos)
    return S((df.low <= a) & (df.close > a), (df.high >= a) & (df.close < a))


@kayit("853.0", "yutan mum + önceki trend (bir bar önceki trend_yonu) ters + S/R yakını")
def s_853_0(df):
    t = trend_yonu(df).shift(1); sr = destek_direnc_seviyeleri(df)
    return S(boga_yutan(df) & (t == -1) & seviyeye_yakin(df, sr.destek), ayi_yutan(df) & (t == 1) & seviyeye_yakin(df, sr.direnc))


@kayit("853.2", "dragonfly=doji ve pin_bar==1; gravestone=doji ve pin_bar==-1; S/R yakınında; ek gösterge doğrulaması uygulanmadı")
def s_853_2(df):
    sr = destek_direnc_seviyeleri(df); d = doji(df); p = pin_bar(df)
    return S(d & (p == 1) & seviyeye_yakin(df, sr.destek), d & (p == -1) & seviyeye_yakin(df, sr.direnc))


@kayit("860.0", "hacim_profili (50 bar, 24 dilim, %70): kapanış VAL altından içeri dönerse long, VAH üstünden içeri dönerse short; hedef POC (çıkış kapanış POC'a ulaşınca)" + KISA)
def s_860_0(df):
    h = hacim_profili(df); hp = h.shift(1)
    return S((df.close.shift(1) < hp.val) & (df.close > h.val), (df.close.shift(1) > hp.vah) & (df.close < h.vah),
             long_cikis=df.close >= h.poc, short_cikis=df.close <= h.poc)


@kayit("860.1", "arz_talep_bolgesi ilk dokunuş + ters mum onayı (boğa: pin/yutan; ayı: pin/yutan); dokunuş arttıkça zayıf → yalnız ilk dokunuş")
def s_860_1(df):
    z = arz_talep_bolgesi(df)
    return S(_ilk(df, z.boga_alt, z.boga_ust) & ((pin_bar(df) == 1) | boga_yutan(df)), _ilk(df, z.ayi_alt, z.ayi_ust) & ((pin_bar(df) == -1) | ayi_yutan(df)))


yok("863.0", "filtre: giriş yok")
yok("863.5", "filtre: giriş yok")


@kayit("869.4", "cift_dip boyun kırılımı + dip benzerliği |dip2-dip1|<=%1 (kart) + ikinci dip hacmi < ilk dip hacmi (hacim eşiği kartta yok); yalnız long")
def s_869_4(df):
    z = zigzag(_ayna(df)); yak = (z.p1 - z.p3).abs() <= 0.01 * df.close
    return S(cift_dip(df).sinyal & yak & (_vol_at(df, z.i1) < _vol_at(df, z.i3)))


@kayit("869.5", "fincan_kulp sinyali (kulp tepesi kapanış kırılımı) long; yuvarlak tabanlı sıkışma kırılımı bu sinyalle")
def s_869_5(df):
    return S(fincan_kulp(df).sinyal)


yok("873.0", "filtre: giriş yok")
yok("874.4", "filtre: giriş yok")
yok("883.2", "tanımsız kavram: Elliott kesik 5. dalga (ortak tanım 5>3 şartlı)")


@kayit("883.3", "kama (daralan, diyagonal yaklaşığı) kırılımı + hacim_teyidi: düşen kama yukarı kırılım→long, yükselen kama aşağı kırılım→short; kama içi hacim düşüşü ve 'fırlatma' geri dönüşü ortak tanımda yok → uygulanmadı")
def s_883_3(df):
    k = kama(df); h = hacim_teyidi(df)
    return S((k.kirilim == 1) & k.dusen.shift(1, fill_value=False) & h, (k.kirilim == -1) & k.yukselen.shift(1, fill_value=False) & h)


@kayit("884.1", "geri çekilme band %33-%66 (fib_bolgesinde .33,.66) son W=20 barda değdi + yapı kırılımı (BOS/CHoCH) yönünde tetik")
def s_884_1(df):
    fb = fib_bolgesinde(df, 0.33, 0.66); k = _yk(df)
    return S(kenar(_son(fb > 0, W) & (k == 1)), kenar(_son(fb < 0, W) & (k == -1)))


@kayit("891.0", "range geçerlilik=range_tespit (20 bar, <=5 ATR, ADX<25); range_kenari: alt→long, üst→short; band genişleyince range pasif (sinyal yok)")
def s_891_0(df):
    k = range_kenari(df); return S(kenar(k == 1), kenar(k == -1))


@kayit("892.3", "güçlü seviye=S/R dokunuş>=3 (kart: 3 kez temas); seviyeden ters yöne giriş (dirençte short, destekte long)")
def s_892_3(df):
    sr = destek_direnc_seviyeleri(df)
    return S(kenar(seviyeye_yakin(df, sr.destek) & (sr.destek_dokunus >= 3)), kenar(seviyeye_yakin(df, sr.direnc) & (sr.direnc_dokunus >= 3)))


@kayit("897.0", "son 3 bacakta {0.5,0.618,1.0} geri çekilme ve {1.272,1.618} uzantı seviyelerinden >=3'ü kapanışın 0.3 ATR içinde (kart); yön son bacak yönünde, ilk değme")
def s_897_0(df):
    n = _fib_kume(df, (0.5, 0.618, 1.0), (1.272, 1.618), 0.3 * _atr(df)); y = fib_seviyeleri(df).yon
    return S(kenar((n >= 3) & (y == 1)), kenar((n >= 3) & (y == -1)))


@kayit("897.2", "A=C eşitliği=harmonik abcd (CD=AB, tolerans %8); ters çubuk onayı=pin/yutan/çekiç mumu son pivot_n+1=6 barda")
def s_897_2(df):
    h = harmonik(df).abcd; w = V["pivot_n"] + 1
    return S((h > 0) & _son(_mum_b(df), w), (h < 0) & _son(_mum_a(df), w))


@kayit("897.3", "son bacağın %50 geri çekilmesine ±0.1 ATR (kart) yakın + ters çubuk (pin/yutan/çekiç); yön son bacak yönünde")
def s_897_3(df):
    f = fib_seviyeleri(df); n = seviyeye_yakin(df, f.g500, 0.1)
    return S(n & (f.yon == 1) & _mum_b(df), n & (f.yon == -1) & _mum_a(df))


@kayit("897.6", "897.0 ile aynı Fib kümesi (>=3 seviye, 0.3 ATR)" + KISA)
def s_897_6(df):
    n = _fib_kume(df, (0.5, 0.618, 1.0), (1.272, 1.618), 0.3 * _atr(df)); y = fib_seviyeleri(df).yon
    return S(kenar((n >= 3) & (y == 1)), kenar((n >= 3) & (y == -1)))


yok("901.1", "filtre: giriş yok")


@kayit("901.2", "trend onayı=trend_yonu (EMA50 üstü ve eğim) değişimi; onay barında trend yönünde giriş (stop-entry emri kapanış girişi olarak)")
def s_901_2(df):
    t = trend_yonu(df); return S((t == 1) & (t.shift(1) != 1), (t == -1) & (t.shift(1) != -1))


yok("902.4", "filtre: giriş yok")


@kayit("909.0", "likidite_supurme (stop kümesi ötesi geri dönüş) yönünde giriş; stop yeni uç yerine varsayılan 2×ATR")
def s_909_0(df):
    sp = likidite_supurme(df); return S(sp == 1, sp == -1)


@kayit("913.0", "büyük boşluk=bosluk() ve boşluk >= yakin_atr(0.5)×ATR (kartta eşik yok); trend sonunda=bir önceki bar trend_yonu aynı yön; boşluğun kapanması (kapanış önceki bar yüksek/düşüğüne dönüşü)=zayıflık → ters yön")
def s_913_0(df):
    b = bosluk(df); t = trend_yonu(df).shift(1); a = _atr(df).shift(1)
    gu = (df.open - df.high.shift(1)) >= V["yakin_atr"] * a; gd = (df.low.shift(1) - df.open) >= V["yakin_atr"] * a
    return S((b == -1) & gd & (t == -1) & (df.close >= df.low.shift(1)), (b == 1) & gu & (t == 1) & (df.close <= df.high.shift(1)))


@kayit("913.1", "S/R kırılımı en geç 3 barda (kartta 2-3 → sahte_k=3) geri alınırsa ters yön; kırılma yönündeki pozisyonun kapanışı ters sinyalle (motor varsayılanı)")
def s_913_1(df):
    l, s = _sahte(df); return S(l, s)


yok("913.5", "tanımsız kavram: 3/5 adımlı geri çekilme dalga sayımı")


@kayit("914.1", "aylık güçlü boğa mumu=önceki tamamlanmış ay itki_mumu==1; düzeltme='bir kısmı' kartta yok → ay gövdesinin %50'si (V fib 0.5)'ne değme; yalnız long")
def s_914_1(df):
    h = htf_uygula(df, "M", lambda x: pd.DataFrame({"it": itki_mumu(x), "mid": (x.open + x.close) / 2}))
    return S(kenar((h.it == 1) & (df.low <= h.mid)))


yok("926.3", "çoklu varlık (M)")
yok("952.1", "çoklu varlık (M)")


@kayit("927.6", "geri çekilme 0.618 seviyesinde tepki: fib_bolgesinde(.618,.618) ilk değme, son bacak yönünde; harmonik kolu kartta kural vermiyor")
def s_927_6(df):
    fb = fib_bolgesinde(df, 0.618, 0.618); return S(kenar(fb > 0), kenar(fb < 0))


@kayit("932.0", "order_block bölgesine ilk dönüş (imbalance/BOS şartı ortak tanımdaki yapı kırılımı)")
def s_932_0(df):
    l, s = _ob(df); return S(l, s)


@kayit("932.1", "kırılan seviyeye geri test = retest() (rol değişimi), kırılım yönünde giriş")
def s_932_1(df):
    return S(retest(df, None, 1), retest(df, None, -1))


@kayit("932.3", "likidite_supurme (fitille aşıp içeride kapanış) → ters yön" + KISA)
def s_932_3(df):
    sp = likidite_supurme(df); return S(sp == 1, sp == -1)


yok("932.5", "filtre: giriş yok")


@kayit("936.0", "S/R yakınına ilk değme: destek→long, direnç→short; sabit risk/ödül oranı kartta yok → varsayılan stop 2×ATR, hedef yok")
def s_936_0(df):
    sr = destek_direnc_seviyeleri(df)
    return S(kenar(seviyeye_yakin(df, sr.destek)), kenar(seviyeye_yakin(df, sr.direnc)))


@kayit("936.3", "günlük trend=üst periyot trend_yonu; yapı kırılımı=BOS/CHoCH yönü; trend yönünde giriş" + KISA)
def s_936_3(df):
    u = _utf(df, trend_yonu); k = _yk(df); return S((u == 1) & (k == 1), (u == -1) & (k == -1))


@kayit("938.0", "kanal=kanal() (trend çizgisi + paralel; regresyon yerine ortak tanım); üst sınır yakını→short, alt sınır yakını→long")
def s_938_0(df):
    k = kanal(df); a = k.yon != 0
    return S(kenar(a & seviyeye_yakin(df, k.alt)), kenar(a & seviyeye_yakin(df, k.ust)))


@kayit("938.1", "kanal() eğimi yukarı (yon=1) → yalnız alt sınır alımı; aşağı (yon=-1) → yalnız üst sınır satışı")
def s_938_1(df):
    k = kanal(df)
    return S(kenar((k.yon == 1) & seviyeye_yakin(df, k.alt)), kenar((k.yon == -1) & seviyeye_yakin(df, k.ust)))


@kayit("938.2", "kanal() sınırına ilk değme (alt→long, üst→short); çıkış: kapanış kanal dışına ya da karşı sınıra değme")
def s_938_2(df):
    k = kanal(df); a = k.yon != 0
    return S(kenar(a & seviyeye_yakin(df, k.alt)), kenar(a & seviyeye_yakin(df, k.ust)),
             long_cikis=(df.close < k.alt) | (df.high >= k.ust), short_cikis=(df.close > k.ust) | (df.low <= k.alt))


@kayit("945.2", "S/R bandı=seviyeye_yakin (±0.5 ATR); bandı ilk kez test edip dönüş: destek→long, direnç→short")
def s_945_2(df):
    sr = destek_direnc_seviyeleri(df)
    return S(kenar(seviyeye_yakin(df, sr.destek)), kenar(seviyeye_yakin(df, sr.direnc)))


@kayit("947.2", "çapalar=yuvarlak_sayi üst/alt ve önceki gün kapanışı; kırılım sonrası retest() (kapanış kırılım tarafında) → kırılım yönünde giriş")
def s_947_2(df):
    yr = yuvarlak_sayi(df); pk = onceki_seviyeler(df, "D").kapanis
    return S(retest(df, yr.ust, 1) | retest(df, pk, 1), retest(df, yr.alt, -1) | retest(df, pk, -1))


@kayit("948.2", "bant=range_tespit; bandın dışına çıkıp kapanışla geri dönüş=sahte_kirilim (k=3) + reddetme mumu (pin_bar son 3 barda); bant içine dönüş yönünde giriş" + KISA)
def s_948_2(df):
    r = range_tespit(df); pb = pin_bar(df)
    return S(sahte_kirilim(df, r.alt, -1) & _son(pb == 1, 3), sahte_kirilim(df, r.ust, 1) & _son(pb == -1, 3))


yok("949.1", "filtre: giriş yok")


@kayit("949.3", "küçük TF fib seviyelerinden biri üst periyot fib seviyeleriyle yakin_atr×ATR içinde örtüşür ve bar o seviyeye değer; yön son bacak yönünde")
def s_949_3(df):
    f = fib_seviyeleri(df); h = _utf(df, fib_seviyeleri); tol = V["yakin_atr"] * _atr(df)
    cols = [f"g{int(round(r * 1000))}" for r in V["fib_geri"]]; hiz = pd.Series(False, index=df.index)
    for a in cols:
        for b in cols: hiz = hiz | (((f[a] - h[b]).abs() <= tol) & seviyeye_yakin(df, f[a]))
    return S(kenar(hiz & (f.yon == 1)), kenar(hiz & (f.yon == -1)))


@kayit("950.0", "konsolidasyon=range_tespit (gövde kapanışı ayrımı yerine high/low); güçlü gövdeli çıkış=itki_mumu; talep (yukarı)/arz (aşağı) bölge=[range alt, range üst]; bölgeye ilk dönüş")
def s_950_0(df):
    def f(d):
        r = range_tespit(d); return _bolge_izle(d, r.aktif & (itki_mumu(d) == 1) & (d.close > r.ust), r.alt, r.ust)
    z = _iki_yon(df, f)
    return S(kenar(bolgede(df, z.boga_alt, z.boga_ust)), kenar(bolgede(df, z.ayi_alt, z.ayi_ust)))


@kayit("950.1", "arz_talep_bolgesi ikinci dönüşte giriş (ilk dokunuş senaryosu 860.1'de); reddetme mumu kartta tanımsız → ikinci dokunuşun kendisi")
def s_950_1(df):
    z = arz_talep_bolgesi(df)
    return S(_ikinci(df, z.boga_alt, z.boga_ust), _ikinci(df, z.ayi_alt, z.ayi_ust, True))


@kayit("954.1", "range_tespit kırılımı; hedef=kırılım seviyesi ± kutu yüksekliği, çıkış fiyat seviyesinde; kısmi kapama/izleyen stop uygulanmadı")
def s_954_1(df):
    r = range_tespit(df); w = r.ust - r.alt; bl = r.aktif & (df.close > r.ust); bs = r.aktif & (df.close < r.alt)
    hl = olculen_hedef(r.ust, w, 1).where(bl).ffill(limit=W); hs = olculen_hedef(r.alt, w, -1).where(bs).ffill(limit=W)
    return S(bl, bs, long_cikis=df.high >= hl, short_cikis=df.low <= hs)


@kayit("954.4", "kutu=range_tespit; kırılım 1-3 mum içinde geri dönerse (sahte_k=3) kutuya dönüş yönünde ters sinyal" + KISA)
def s_954_4(df):
    r = range_tespit(df)
    return S(sahte_kirilim(df, r.alt, -1), sahte_kirilim(df, r.ust, 1))


@kayit("956.0", "iki dokunmalı S/R (sr_min_dokunus=2, sr_bakis=250 bar; kartta N gün yok); seviyeye ilk değme: destek→long, direnç→short")
def s_956_0(df):
    sr = destek_direnc_seviyeleri(df)
    return S(kenar(seviyeye_yakin(df, sr.destek)), kenar(seviyeye_yakin(df, sr.direnc)))


@kayit("958.0", "order_block bölgesine ilk dönüş (bölgenin sonraki bir mumun tepesinin kırılmasıyla doğrulanması=yapı kırılımı ortak tanımda)")
def s_958_0(df):
    l, s = _ob(df); return S(l, s)


@kayit("958.2", "breaker=kırılmış order_block: boğa OB aşağı kırılınca geri testte short, ayı OB yukarı kırılınca geri testte long (retest)")
def s_958_2(df):
    o = order_block(df)
    return S(retest(df, o.ayi_ust.ffill(), 1), retest(df, o.boga_alt.ffill(), -1))


@kayit("958.3", "mitigation=MSB aşağı kırıldıktan sonra son yukarı mum bölgesi (ayı order_block) geri dönüşünde short; simetrik long")
def s_958_3(df):
    l, s = _ob(df); return S(l, s)


@kayit("960.0", "süpürülen seviye=likidite_supurme barındaki son pivot dip/tepe; sonra BOS/CHoCH yönü (W=20 bar); seviyeye geri dönüşte giriş; pencere sweep→BOS→dönüş W+retest_bakis=40")
def s_960_0(df):
    s = son_pivotlar(df).shift(1); sp = likidite_supurme(df); k = _yk(df); w = W + V["retest_bakis"]
    lv_l = s.dip1.where(sp == 1).ffill(limit=w); lv_s = s.tepe1.where(sp == -1).ffill(limit=w)
    return S(kenar(_son(k == 1, w) & seviyeye_yakin(df, lv_l)), kenar(_son(k == -1, w) & seviyeye_yakin(df, lv_s)))


@kayit("960.3", "likidite_supurme (fitil aşar, gövde kapanışı içeride) → ters yön")
def s_960_3(df):
    sp = likidite_supurme(df); return S(sp == 1, sp == -1)


@kayit("963.0", "sahte_kirilim (S/R seviyesi geri alınır, k=3) → ters yön; stop uç noktası yerine varsayılan")
def s_963_0(df):
    l, s = _sahte(df); return S(l, s)


@kayit("963.1", "BOS yönünde giriş (trend devamı); CHoCH yalnız üst periyot S/R bölgesinden çıkışta (son W=20 bar HTF destek/direnç yakını) geçerli")
def s_963_1(df):
    y = yapi_kirilimi(df); h = _utf(df, destek_direnc_seviyeleri)
    zl = _son(seviyeye_yakin(df, h.destek), W); zs = _son(seviyeye_yakin(df, h.direnc), W)
    return S((y.bos == 1) | ((y.choch == 1) & zl), (y.bos == -1) | ((y.choch == -1) & zs))


@kayit("966.2", "fvg bölgesine ilk dönüş; 'hacim azalarak'=hacim<önceki bar hacmi; boğa FVG→long, ayı FVG→short" + KISA)
def s_966_2(df):
    f = fvg(df); v = df.volume < df.volume.shift(1)
    return S(kenar(bolgede(df, f.boga_alt, f.boga_ust)) & v, kenar(bolgede(df, f.ayi_alt, f.ayi_ust)) & v)


@kayit("975.1", "emilim yaklaşığı: asiri_hacim barı S/R seviyesine değip aşamadan kapanır (kapanış seviyenin içinde) → ters yön" + KISA)
def s_975_1(df):
    sr = destek_direnc_seviyeleri(df); a = asiri_hacim(df)
    return S(a & seviyeye_yakin(df, sr.destek) & (df.close > sr.destek), a & seviyeye_yakin(df, sr.direnc) & (df.close < sr.direnc))


@kayit("984.3", "seviye-tepki=S/R (sr_min_dokunus=2) ilk değme tepkisi: destek→long, direnç→short")
def s_984_3(df):
    sr = destek_direnc_seviyeleri(df)
    return S(kenar(seviyeye_yakin(df, sr.destek)), kenar(seviyeye_yakin(df, sr.direnc)))


@kayit("984.4", "range_kenari: alt kenar→long, üst kenar→short" + KISA)
def s_984_4(df):
    k = range_kenari(df); return S(kenar(k == 1), kenar(k == -1))


@kayit("993.1", "kanal() alt sınıra değme→long, üst sınır→short; çıkış kanal dışı kapanış ya da karşı sınır" + KISA)
def s_993_1(df):
    k = kanal(df); a = k.yon != 0
    return S(kenar(a & seviyeye_yakin(df, k.alt)), kenar(a & seviyeye_yakin(df, k.ust)),
             long_cikis=(df.close < k.alt) | (df.high >= k.ust), short_cikis=(df.close > k.ust) | (df.low <= k.alt))


@kayit("993.3", "S/R seviyesi (sr_bakis=250 bar; çok yıllık veri testte yok) tepkisi: destek→long, direnç→short")
def s_993_3(df):
    sr = destek_direnc_seviyeleri(df)
    return S(kenar(seviyeye_yakin(df, sr.destek)), kenar(seviyeye_yakin(df, sr.direnc)))


@kayit("995.0", "alt (üst) fitil>=2×gövde (kart); kapanış aralığın üst (alt) üçte birinde (pin_bar ile aynı eşik 2/3); range_kenari alt→long, üst→short")
def s_995_0(df):
    a, u = _fitil(df); g = govde(df); k = range_kenari(df); r = (df.high - df.low).replace(0, np.nan)
    return S((k == 1) & (a >= 2 * g) & (a > 0) & ((df.close - df.low) / r >= 2 / 3), (k == -1) & (u >= 2 * g) & (u > 0) & ((df.high - df.close) / r >= 2 / 3))


@kayit("995.6", "range_kenari + pin_bar (uzun gölge) → dönüş yönünde; gölge ucu stop yerine varsayılan 2×ATR" + KISA)
def s_995_6(df):
    k = range_kenari(df); p = pin_bar(df); return S((k == 1) & (p == 1), (k == -1) & (p == -1))


yok("997.5", "filtre: giriş yok")
yok("998.3", "filtre: giriş yok")
yok("1003.2", "filtre: giriş yok")


@kayit("1014.0", "BOS/CHoCH (kapanışla pivot aşımı; ortak tanımda gölge kırılımı sayılmaz) yönünde giriş")
def s_1014_0(df):
    k = _yk(df); return S(k == 1, k == -1)


@kayit("1014.1", "likidite_supurme (gölge aşar, gövde içeride kapanır) + onay mumu=sonraki barın kapanışı süpürme barının yüksek/düşüğünü aşar (alt TF onayı yaklaşığı)")
def s_1014_1(df):
    sp = likidite_supurme(df).shift(1); h = df.high.shift(1); l = df.low.shift(1)
    return S((sp == 1) & (df.close > h), (sp == -1) & (df.close < l))


@kayit("1014.4", "önceki gün yüksek/düşük gölgeyle aşılıp içeride kapanış + ilk iç yapı kırılımı (BOS/CHoCH yönü) sonraki W=20 barda" + KISA)
def s_1014_4(df):
    d = onceki_seviyeler(df, "D"); k = _yk(df)
    sl = (df.low < d.dusuk) & (df.close > d.dusuk); ss = (df.high > d.yuksek) & (df.close < d.yuksek)
    return S(kenar(_son(sl, W) & (k == 1)), kenar(_son(ss, W) & (k == -1)))


@kayit("1014.6", "ana yapı=swing_yapisi; IDM=iç pivot süpürmesi (likidite_supurme) son W=20 barda; iç yapı kırılımı (BOS/CHoCH yönü) onayı; ana yapı yönünde giriş")
def s_1014_6(df):
    y = swing_yapisi(df); sp = likidite_supurme(df); k = _yk(df)
    return S(kenar((y == 1) & _son(sp == 1, W) & (k == 1)), kenar((y == -1) & _son(sp == -1, W) & (k == -1)))


yok("1022.1", "filtre: giriş yok")


@kayit("1022.5", "düşen yapı (swing_yapisi==-1) iken yükseliş tepkisi sonu (geri_cekilme==-1) → short; hızlı çıkış süresi kartta yok; yalnız short")
def s_1022_5(df):
    return S(s=(swing_yapisi(df) == -1) & (geri_cekilme(df) == -1))


@kayit("1025.3", "kırılım kısa sürede geri dönerse (sahte_kirilim, k=3) ters yönde 'kopma' sinyali" + KISA)
def s_1025_3(df):
    l, s = _sahte(df); return S(l, s)
