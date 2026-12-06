"""B_8 kitap kartı stratejileri (B sınıfı; öznel TA kavramları ortak_b / ortak tanımlarıyla)."""
from ortak_b import *
import contextlib
STRATEJILER, KODLANMADI, NOT = {}, {}, {}


def _tam(kid):
    if kid.startswith("ml"): return "ml-kartlar#" + kid[2:]
    return ("ml-kartlar#" + kid[1:]) if kid.startswith("m") else "d-kartlar#" + kid


def kayit(kid, nt):
    def d(f):
        STRATEJILER[_tam(kid)] = f
        NOT[_tam(kid)] = nt
        return f
    return d


def kod_yok(kid, neden):
    KODLANMADI[_tam(kid)] = neden


# ------------------------------------------------------------------ yardımcılar
def _f(x):
    return x.fillna(False).astype(bool)


def _d(l=None, s=None, **kw):
    r = dict(kw)
    if l is not None: r["long_giris"] = _f(l)
    if s is not None: r["short_giris"] = _f(s)
    return r


def _a(df):
    return atr(df, V["atr_n"])


def _bg(df):
    dt = df.index.to_series().diff().median().total_seconds()
    return max(1, int(round(86400 / dt)))


def _per(df):
    return "D" if _bg(df) > 1 else "W"


def _htf_yon(df):
    return htf_uygula(df, _per(df), lambda h: yapi_kirilimi(h).yon).fillna(0)


def _htf_trend(df):
    return htf_uygula(df, _per(df), trend_yonu).fillna(0)


def _son(m, n):
    return _f(m).astype(int).rolling(n).max() > 0


def _ilk_mask(m):
    m = _f(m)
    return m & ~m.shift(1, fill_value=False)


def _run(m):
    m = _f(m)
    return m.astype(int).groupby((~m).cumsum()).cumsum()


def _ilk(df, alt, ust):
    """Bölgeye (aynı bölge için) ilk temas."""
    t = bolgede(df, alt, ust)
    gid = alt.ne(alt.shift(1)).cumsum()
    c = t.astype(int).groupby(gid).cumsum()
    return t & (c == 1) & alt.notna()


@contextlib.contextmanager
def _V(**kw):
    eski = {k: V[k] for k in kw}
    V.update(kw)
    try:
        yield
    finally:
        V.update(eski)


def _donus_boga(df):
    return boga_yutan(df) | cekic(df) | (pin_bar(df) == 1)


def _donus_ayi(df):
    return ayi_yutan(df) | kayan_yildiz(df) | (pin_bar(df) == -1)


def _ob_giris(df, ilk=False):
    ob = order_block(df)
    if ilk:
        return _ilk(df, ob.boga_alt, ob.boga_ust), _ilk(df, ob.ayi_alt, ob.ayi_ust)
    return bolgede(df, ob.boga_alt, ob.boga_ust), bolgede(df, ob.ayi_alt, ob.ayi_ust)


def _atz_giris(df, ilk=False):
    z = arz_talep_bolgesi(df)
    if ilk:
        return _ilk(df, z.boga_alt, z.boga_ust), _ilk(df, z.ayi_alt, z.ayi_ust)
    return bolgede(df, z.boga_alt, z.boga_ust), bolgede(df, z.ayi_alt, z.ayi_ust)


def _yk(df):
    y = yapi_kirilimi(df)
    return (y.bos == 1) | (y.choch == 1), (y.bos == -1) | (y.choch == -1)


def _kanal_kir(df):
    k = kanal(df)
    return kirilim(df, k.ust, 1, k.ust.diff()), kirilim(df, k.alt, -1, k.alt.diff())


def _fib_tutunma(df, alt, ust):
    f = fib_seviyeleri(df); fb = fib_bolgesinde(df, alt, ust); tut = f.uc - ust * (f.uc - f.bas)
    return (fb == 1) & (df.close >= tut), (fb == -1) & (df.close <= tut)


def _fib_seviye_donus(df, adlar):
    f = fib_seviyeleri(df); yak = None
    for ad in adlar:
        y = seviyeye_yakin(df, f[ad]); yak = y if yak is None else (yak | y)
    return yak & (f.yon == 1) & _donus_boga(df), yak & (f.yon == -1) & _donus_ayi(df)


def _hat_dokunus(df):
    """Trend çizgisi kırılımı + çizgiye >=3 ayrı dokunuş (güçlü çizgi, tanimlar.md)."""
    tc = trend_cizgisi(df); n = V["sr_bakis"]
    da = _ilk_mask(seviyeye_yakin(df, tc.alt) & (tc.alt_egim > 0)).astype(int).rolling(n).sum()
    du = _ilk_mask(seviyeye_yakin(df, tc.ust) & (tc.ust_egim < 0)).astype(int).rolling(n).sum()
    l = kirilim(df, tc.ust, 1, tc.ust_egim) & (tc.ust_egim < 0) & (du.shift(1) >= 3)
    s = kirilim(df, tc.alt, -1, tc.alt_egim) & (tc.alt_egim > 0) & (da.shift(1) >= 3)
    return l, s


def _apex(df):
    tc = trend_cizgisi(df); a = _a(df)
    de = tc.alt_egim - tc.ust_egim; fark = tc.ust - tc.alt; kb = fark / de
    apex = tc.alt + tc.alt_egim * kb
    ok = (de > 0) & (fark > 0) & (kb > 0) & (kb <= V["retest_bakis"]) & ((df.close - apex).abs() <= V["atr_kat"] * a)
    return ok & (df.close > apex), ok & (df.close < apex)


def _bolge_ltf(df, zl, zs, zayif=False):
    s = son_pivotlar(df); n = V["retest_bakis"]
    l = _son(zl, n) & kirilim(df, s.tepe1, 1); k = _son(zs, n) & kirilim(df, s.dip1, -1)
    if zayif:
        l = l & (s.dip1 > s.dip2); k = k & (s.tepe1 < s.tepe2)
    return l, k


def _rsi_fs(df):
    r = rsi(df.close, V["rsi_n"])
    def f(x, e):
        yk = yukari_kesti(x, e); tepe = x.groupby(yk.cumsum()).cummax()
        onc = tepe.shift(1).where(yk).ffill()
        return asagi_kesti(x, e) & (tepe < onc) & (onc > e)
    return f(100 - r, 100 - V["rsi_alt"]), f(r, V["rsi_ust"])   # (long, short)


def _range_sure(df, n=None):
    r = range_tespit(df, n)
    up = r.aktif & (df.close > r.ust); dn = r.aktif & (df.close < r.alt)
    return r, up, dn


def _grid(df):
    r, up, dn = _range_sure(df); rk = range_kenari(df)
    return ((rk == 1) & ~dn) | up, ((rk == -1) & ~up) | dn, rk, r


# ================================================================== KODLANMADI
for _k in ("2090.0", "2223.4", "2350.5", "2393.0", "2393.1", "2393.6", "2440.4", "2445.3", "2477.4", "2490.1"):
    kod_yok(_k, "saat penceresi (Z)")
for _k in ("2382.0", "2382.5", "2422.0"):
    kod_yok(_k, "çoklu varlık (M)")
kod_yok("2464.5", "vadeli verisi yok (F)")
for _k, _n in (("2097.5", "uzun bellekli oynaklık rejim filtresi, kendi giriş sinyali yok"),
               ("2111.1", "yalnız çıkış/kısmi kâr hedefi, giriş yok"),
               ("2152.0", "sayım eleme filtresi, giriş yok"),
               ("2181.0", "premium/discount yalnız sinyal süzgeci, giriş yok"),
               ("2190.1", "yalnız hedef/kısmi kapama, giriş yok"),
               ("2216.2", "yalnız kaçınma filtresi, giriş yok"),
               ("2232.0", "Fibonacci bar sayısı yalnız özellik/filtre, giriş yok"),
               ("2239.4", "hedef/plan tanımı, giriş koşulu yok"),
               ("2290.0", "trend hasarı ölçümü, giriş yok"),
               ("2290.1", "trend zayıflama uyarısı/boyut azaltma, giriş yok"),
               ("2290.5", "trend hasarı ölçümü, giriş yok"),
               ("2304.0", "birleşik Fibonacci küme filtresi, giriş yok"),
               ("2310.5", "günlük yapı yön filtresi, giriş yok"),
               ("2370.2", "Fibonacci zaman çizgileri yalnız özellik, giriş yok"),
               ("2385.1", "yalnız hedef/kısmi kâr, giriş yok"),
               ("2413.0", "medyan çizgisi yalnız çerçeve/filtre, giriş yok"),
               ("2426.1", "momentum solması yalnız zayıflatma filtresi, giriş yok"),
               ("2435.1", "geri çekilme oran filtresi, giriş yok"),
               ("2449.2", "çizgi geçerlilik filtresi, giriş yok"),
               ("2454.3", "zaman-fiyat hedef tahmini, giriş yok"),
               ("2464.3", "piramitleme/boyut yönetimi, giriş yok"),
               ("2470.1", "salınım sayısı etiketleme, giriş yok"),
               ("2481.5", "kâr hedefi/kısmi kapama, giriş yok"),
               ("2520.0", "bölge kalite filtresi, giriş yok"),
               ("2520.2", "bölge yatay projeksiyonu hedef, giriş yok"),
               ("m15.5", "yön asimetrisi strateji ağırlık filtresi, giriş yok")):
    kod_yok(_k, "filtre: giriş yok (" + _n + ")")
for _k, _n in (("2147.5", "Elliott diagonal/yekun üçgen dalga içi sayımı"),
               ("2152.2", "Elliott 5. dalga truncation sayımı"),
               ("2152.4", "Elliott diagonal terminal dalga sayımı"),
               ("2152.7", "Elliott mikro dürtü sayımı"),
               ("2367.2", "Gann tarzı zaman döngüsü"),
               ("m22.1", "Elliott düzeltme (ABC) sayımı"),
               ("m22.4", "Elliott düzeltme (ABC) sayımı")):
    kod_yok(_k, "tanımsız kavram: " + _n + " (tanimlar.md Tanımlanamayanlar)")


# ================================================================== STRATEJİLER
@kayit("2066.7", "trend=trend_yonu; MACD(12,26,9) hist=MACD-sinyal; DIP=hist pozitifken azalıp tekrar artar; HOOK=hist <=sahte_k(3) bar negatife inip döner (kartta 'kısa süre' sayısı yok -> V sahte_k=3); düşüşte simetrik")
def s_2066_7(df):
    _, _, h = macd(df.close, *V["macd"]); ty = trend_yonu(df); k = V["sahte_k"]
    dl = (h.shift(1) > 0) & (h.shift(1) < h.shift(2)) & (h > h.shift(1))
    hl = yukari_kesti(h, 0) & (h.shift(k + 1) > 0)
    ds = (h.shift(1) < 0) & (h.shift(1) > h.shift(2)) & (h < h.shift(1))
    hs = asagi_kesti(h, 0) & (h.shift(k + 1) < 0)
    return _d((ty == 1) & (dl | hl), (ty == -1) & (ds | hs))


@kayit("2067.4", "elliott().itki5 (tek derece, 3 değişmez kural): 5 dalga tamamlanınca düzeltme beklenir -> ters yönde giriş (boğa itki=short); dalga 2/4 Fibonacci girişi ve tam sayım tanımsız, kodlanmadı")
def s_2067_4(df):
    i5 = elliott(df).itki5
    return _d(i5 == -1, i5 == 1)


@kayit("2071.3", "trend_yonu 3 gün sürmüş (3*günlük bar sayısı; kartta 3 gün); geri çekilme EMA50-EMA200 bölgesine değer (bolgede); son swing dibi/tepesi (pivot_n=5) kırılmaz; 'dar' için sayı yok, ek koşul konmadı")
def s_2071_3(df):
    n = 3 * _bg(df); ty = trend_yonu(df).shift(1); s = son_pivotlar(df)
    e5 = ema(df.close, V["ma_uzun"]); e2 = ema(df.close, V["ma_cok_uzun"])
    z = bolgede(df, np.minimum(e5, e2), np.maximum(e5, e2))
    l = ((ty == 1).astype(int).rolling(n).min() == 1) & z & (df.low > s.dip1.shift(1))
    k = ((ty == -1).astype(int).rolling(n).min() == 1) & z & (df.high < s.tepe1.shift(1))
    return _d(l, k)


@kayit("2077.1", "gün içi seviye=S/R (destek_direnc_seviyeleri) kırılımı; HTF S/R = üst periyot (1d veride haftalık, <1d veride günlük) S/R; çakışma = |fark|<=yakin_atr(0.5)*ATR (kartta 'aynı fiyat bandı' sayısı yok)")
def s_2077_1(df):
    sr = destek_direnc_seviyeleri(df); h = htf_uygula(df, _per(df), destek_direnc_seviyeleri); y = V["yakin_atr"] * _a(df)
    return _d(kirilim(df, sr.direnc, 1) & ((sr.direnc - h.direnc).abs() <= y),
              kirilim(df, sr.destek, -1) & ((sr.destek - h.destek).abs() <= y))


@kayit("2080.6", "kritik seviye = yuvarlak sayı (yuvarlak_sayi) veya önceki gün yüksek/düşük; kapanışla kırılım + asiri_hacim (20 bar, 1.5x varsayılan); yönde giriş (retest ölçümü sonraki aşama); kart kısa zaman dilimi")
def s_2080_6(df):
    yr = yuvarlak_sayi(df); g = onceki_seviyeler(df, "D"); hv = asiri_hacim(df)
    up = kirilim(df, yr.ust, 1) | kirilim(df, g.yuksek, 1)
    dn = kirilim(df, yr.alt, -1) | kirilim(df, g.dusuk, -1)
    return _d(up & hv, dn & hv)


@kayit("2082.0", "range_tespit (20 bar, 5 ATR, ADX<25 varsayılan) aktifken kapanışla üst/alt kırılım, yönde giriş")
def s_2082_0(df):
    r, up, dn = _range_sure(df)
    return _d(up, dn)


@kayit("2090.1", "harmonik(df).abcd (C=AB'nin .382-.886'sı, CD=AB; D dip=long, D tepe=short; kartta oran yok -> tanimlar.md oranları, tolerans %8); iki yön simetrik")
def s_2090_1(df):
    h = harmonik(df).abcd
    return _d(h == 1, h == -1)


@kayit("2090.3", "bayrak(df) boğa sinyali (direk>=4 ATR, 5-15 bar, hacim düşük) + hacim_teyidi (1.5x/20); yalnız long; yarı kâr alma ve stop konsolidasyon altı kodlanmadı (motor varsayılanı)")
def s_2090_3(df):
    return _d((bayrak(df).yon == 1) & hacim_teyidi(df))


@kayit("2102.6", "önceki gün pivotları (P,R1,S1,R2,S2; onceki_seviyeler 'D') bir seviyeye yakın (yakin_atr 0.5) + range_kenari: alt kenar=long, üst kenar=short (ters reaksiyon); kart kısa zaman dilimi")
def s_2102_6(df):
    r = onceki_seviyeler(df, "D"); y = None
    for c in ("P", "R1", "S1", "R2", "S2"):
        x = seviyeye_yakin(df, r[c]); y = x if y is None else (y | x)
    rk = range_kenari(df)
    return _d((rk == 1) & y, (rk == -1) & y)


@kayit("2102.7", "trend sonu = choch (son dönüş noktası kapanışla kırıldı); sonra son pivota retest (20 bar, 0.5 ATR varsayılan): ters yönde giriş (up trend bitti -> short)")
def s_2102_7(df):
    s = son_pivotlar(df); ch = choch(df); n = V["retest_bakis"]
    return _d(retest(df, s.tepe1, 1) & _son(ch == 1, n), retest(df, s.dip1, -1) & _son(ch == -1, n))


@kayit("2104.0", "kırılım = kapanışla yapı kırılımı (BOS/CHoCH) veya kanal kırılımı (kanal()); 1 saatlik onay = bar kapanışı (kapanış bazlı kırılım tanımı); iki yön")
def s_2104_0(df):
    yl, ys = _yk(df); kl, ks = _kanal_kir(df)
    return _d(yl | kl, ys | ks)


@kayit("2104.1", "bayrak(df) (kartta 6-8 mum: bayrak_min=6, bayrak_max=8; direk 4 ATR varsayılan) kırılım yönü = üst periyot trend_yonu (1s yön -> üst periyot); kırılış sinyali kapanışla; 'ilk bayrak' ve tik tamponu kodlanmadı; kart kısa zaman dilimi")
def s_2104_1(df):
    with _V(bayrak_min=6, bayrak_max=8):
        b = bayrak(df).yon
    ht = _htf_trend(df)
    return _d((b == 1) & (ht == 1), (b == -1) & (ht == -1))


@kayit("2104.2", "S/R seviyesine üçüncü dokunuş (destek_dokunus>=3, tanimlar güçlü) + seviyeye yakın + ters mum (boğa yutan/çekiç/pin bar; short için aynası); çift tepe/dip iptali ayrıca kodlanmadı")
def s_2104_2(df):
    sr = destek_direnc_seviyeleri(df)
    return _d(seviyeye_yakin(df, sr.destek) & (sr.destek_dokunus >= 3) & _donus_boga(df),
              seviyeye_yakin(df, sr.direnc) & (sr.direnc_dokunus >= 3) & _donus_ayi(df))


@kayit("2111.0", "fib_bolgesinde(.382-.618; kartta 0.382/0.5/0.618) boğa bacağı geri çekilmesi + 'destek gösterir' = kapanış 0.618 seviyesinin üstünde; yalnız long; stop swing dibi altı için motor varsayılanı")
def s_2111_0(df):
    l, _ = _fib_tutunma(df, 0.382, 0.618)
    return _d(l)


@kayit("2116.4", "arz_talep_bolgesi (dar baz + itki mumu; hacim yoğunlaşması itki mumunda) bölgesine temas: talep=long, arz=short")
def s_2116_4(df):
    l, s = _atz_giris(df)
    return _d(l, s)


@kayit("2127.1", "WRB = itki_mumu (1.5 ATR, gövde %60) + range_tespit üst kırılımı + hacim_teyidi (yükselen hacim) + kapanış mumun üst yarısında; yalnız long; stop konsolidasyon dibi kodlanmadı")
def s_2127_1(df):
    r, up, _ = _range_sure(df)
    return _d(up & (itki_mumu(df) == 1) & hacim_teyidi(df) & (df.close >= (df.high + df.low) / 2))


@kayit("2128.2", "bayrak(df) kırılımı yönünde, S/R direnç/destek kırılımı veya yakınlığı ile birleşik; OVI mekanizması kartta yok, sinyal = bayrak kırılımı & S/R birleşimi")
def s_2128_2(df):
    b = bayrak(df).yon; sr = destek_direnc_seviyeleri(df)
    return _d((b == 1) & (kirilim(df, sr.direnc, 1) | seviyeye_yakin(df, sr.direnc)),
              (b == -1) & (kirilim(df, sr.destek, -1) | seviyeye_yakin(df, sr.destek)))


@kayit("2138.2", "karşıt hipotez = sahte kırılım: sahte_kirilim (kapanışla kırılım en geç 3 barda geri alınır; kartta N yok -> sahte_k=3), yukarı kırılım başarısız=short, aşağı=long")
def s_2138_2(df):
    return _d(sahte_kirilim(df, None, -1), sahte_kirilim(df, None, 1))


@kayit("2140.0", "olağandışı hacim (asiri_hacim 1.5x/20) + fiyat direnci = pin_bar reddi: alt fitil=long, üst fitil=short; kartta yön yok -> simetrik")
def s_2140_0(df):
    hv = asiri_hacim(df); p = pin_bar(df)
    return _d(hv & (p == 1), hv & (p == -1))


@kayit("2145.2", "trend_yonu yönünde son pivot (pivot_n=5) tepe/dip kapanışla kırılımı; stop-emir tik tamponu ve ters dönüş stopu motor varsayılanı")
def s_2145_2(df):
    s = son_pivotlar(df); ty = trend_yonu(df)
    return _d((ty == 1) & kirilim(df, s.tepe1, 1), (ty == -1) & kirilim(df, s.dip1, -1))


@kayit("2147.1", "fib_bolgesinde(.382-.618) trend bacağı geri çekilmesi + dalga-2 kuralı: bar bacak başlangıcını aşmaz (low>bas / high<bas); iki yön")
def s_2147_1(df):
    f = fib_seviyeleri(df); fb = fib_bolgesinde(df, 0.382, 0.618)
    return _d((fb == 1) & (df.low > f.bas), (fb == -1) & (df.high < f.bas))


@kayit("2151.1", "trend_yonu yönünde, seviye=S/R; limit = seviyenin atr_kat(2.0; kartta 'belli bir kat') ATR ötesi, bar o seviyeye değerse dolmuş sayılır (kapanışta sinyal)")
def s_2151_1(df):
    sr = destek_direnc_seviyeleri(df); a = _a(df).shift(1); k = V["atr_kat"]; ty = trend_yonu(df)
    return _d((ty == 1) & (df.low <= sr.destek.shift(1) - k * a), (ty == -1) & (df.high >= sr.direnc.shift(1) + k * a))


@kayit("2156.4", "önemli seviye = Fibonacci %76.4 geri çekilme (kartta 0.764) veya kanal kenarı; seviyeye yakın pin_bar reddi (yakin_atr 0.5)")
def s_2156_4(df):
    f = fib_seviyeleri(df); k = kanal(df); p = pin_bar(df)
    n764 = seviyeye_yakin(df, f.uc - 0.764 * (f.uc - f.bas))
    return _d((p == 1) & ((n764 & (f.yon == 1)) | (seviyeye_yakin(df, k.alt) & (k.yon == 1))),
              (p == -1) & ((n764 & (f.yon == -1)) | (seviyeye_yakin(df, k.ust) & (k.yon == -1))))


@kayit("2160.1", "likidite_supurme: pivot dip/tepe altına/üstüne sarkıp içeride kapanış -> ters yön (stop sarkma ucu motor varsayılanı)")
def s_2160_1(df):
    ls = likidite_supurme(df)
    return _d(ls == 1, ls == -1)


@kayit("2177.0", "retest(df, None, 1): direnç kapanışla kırılıp 20 bar içinde 0.5 ATR yakınına dönüş ve kırılım tarafında kapanış (altına kapanırsa tanım gereği sinyal yok); yalnız long")
def s_2177_0(df):
    return _d(retest(df, None, 1))


@kayit("2177.2", "cift_tepe(adet=3).sinyal: üçlü tepe, boyun kapanışla kırılınca short (ATR toleranslı tanım)")
def s_2177_2(df):
    return _d(None, cift_tepe(df, adet=3).sinyal)


@kayit("2177.3", "range_tespit aktif süre >= range_n(20) bar (kartta 'uzun' sayısı yok) + range kırılımı kapanışla, iki yön")
def s_2177_3(df):
    r, up, dn = _range_sure(df); u = _run(r.aktif).shift(1) >= V["range_n"]
    return _d(up & u, dn & u)


@kayit("2177.4", "fib_fan (bacak başından %38.2/%50/%61.8 çizgileri) çizgilerine yakın pin_bar reddi: alt fitil=long, üst fitil=short; 'kesişim' = çizgilerin bacak başı noktası, ayrıca zaman kesişimi kodlanmadı")
def s_2177_4(df):
    f = fib_fan(df); y = None
    for c in f.columns:
        x = seviyeye_yakin(df, f[c]); y = x if y is None else (y | x)
    p = pin_bar(df)
    return _d(y & (p == 1), y & (p == -1))


@kayit("2178.0", "range_tespit aktif; kapanış kutu dışında + itki_mumu (aralık>=1.5 ATR, gövde>=%60; kartta 'belirgin büyük' sayısı yok); kırılım yönünde")
def s_2178_0(df):
    r, up, dn = _range_sure(df); im = itki_mumu(df)
    return _d(up & (im == 1), dn & (im == -1))


@kayit("2178.3", "kırılım anında giriş: kirilim(df, None, ±1) en yakın direnç/destek kapanış kırılımı, iki yön")
def s_2178_3(df):
    return _d(kirilim(df, None, 1), kirilim(df, None, -1))


@kayit("2180.0", "order_block bölgesine temas: boğa OB=long, ayı OB=short (geçerlilik: yapı kırılımı order_block tanımında)")
def s_2180_0(df):
    l, s = _ob_giris(df)
    return _d(l, s)


@kayit("2180.4", "esit_tepe_dip (0.25 ATR) + likidite_supurme (fitille aşıp içeride kapanış): eşit dip süpürülürse long, eşit tepe süpürülürse short")
def s_2180_4(df):
    eq = esit_tepe_dip(df); ls = likidite_supurme(df)
    return _d((ls == 1) & eq.dip.shift(1), (ls == -1) & eq.tepe.shift(1))


@kayit("2180.6", "OB (order_block) bölge teması + üst periyot yapı yönü (yapi_kirilimi.yon; kartta 15m onayı -> bir üst periyot) aynı yönde; hedef 1R: hedef_atr=stop_atr=atr_kat(2.0); kart kısa zaman dilimi")
def s_2180_6(df):
    l, s = _ob_giris(df); hy = _htf_yon(df); k = V["atr_kat"]
    return _d(l & (hy == 1), s & (hy == -1), stop_atr=k, hedef_atr=k)


@kayit("2181.1", "order_block bölgesine geri dönüş (limit = temas): boğa OB long, ayı OB short; stop bölge dışı motor varsayılanı")
def s_2181_1(df):
    l, s = _ob_giris(df)
    return _d(l, s)


@kayit("2183.0", "kapanışla yapı kırılımı (yapi_kirilimi: BOS veya CHoCH, son pivot tepe/dip kırılır); yukarı=long, aşağı=short; 'yeterli geri çekilme' ek kuralı pivot_n=5 onayı ile temsil")
def s_2183_0(df):
    l, s = _yk(df)
    return _d(l, s)


@kayit("2183.1", "order_block (son karşı mum + yapı kırılımı) bölgesine ilk temas; sonraki mumun yutma koşulu ve 4h/15m ayrımı kodlanmadı")
def s_2183_1(df):
    l, s = _ob_giris(df, ilk=True)
    return _d(l, s)


@kayit("2183.2", "esit_tepe_dip + likidite_supurme (stop avı) sonrası ters yön giriş; ilk hedef kısmi kâr kodlanmadı")
def s_2183_2(df):
    eq = esit_tepe_dip(df); ls = likidite_supurme(df)
    return _d((ls == 1) & eq.dip.shift(1), (ls == -1) & eq.tepe.shift(1))


@kayit("2183.3", "zayıf tepe/dip kırılımı = choch (trend yönü değişir): choch yönünde giriş")
def s_2183_3(df):
    c = choch(df)
    return _d(c == 1, c == -1)


@kayit("2183.4", "CHoCH sonrası (20 bar içinde) order_block bölgesine geri dönüş: choch yukarı + boğa OB teması=long, aşağı + ayı OB=short")
def s_2183_4(df):
    c = choch(df); l, s = _ob_giris(df); n = V["retest_bakis"]
    return _d(l & _son(c == 1, n), s & _son(c == -1, n))


@kayit("2183.6", "arz/talep bölgesinde (20 bar içinde temas) zayıf itme (son tepe önceki tepenin altında / son dip önceki dibin üstünde) + pivot kırılımı; kart kısa zaman dilimi")
def s_2183_6(df):
    zl, zs = _atz_giris(df); l, s = _bolge_ltf(df, zl, zs, zayif=True)
    return _d(l, s)


@kayit("2184.4", "retest(df, None, ±1): kırılım sonrası bölgeye dönüş (limit=temas, kapanış kırılım tarafında); iki yön")
def s_2184_4(df):
    return _d(retest(df, None, 1), retest(df, None, -1))


@kayit("2186.3", "ön-rutin = son bayrak_min(5) bar boyunca sikisma (BB/Keltner; 'küçük benzer mum sayısı' kartta yok); sonra donchian(20) kırılımı, iki yön")
def s_2186_3(df):
    sk = sikisma(df).shift(1).fillna(False).astype(int).rolling(V["bayrak_min"]).min() == 1
    u, d_ = donchian(df, V["kanal_n"])
    return _d(sk & (df.close > u), sk & (df.close < d_))


@kayit("2186.4", "hacim tükenmesi: önceki bar asiri_hacim ve hacim bir önceki bara göre hacim_kat(1.5)'ten fazla düşer ('ani' sayısı kartta yok); trend_yonu'na karşı: yükseliş trendi=short, düşüş=long")
def s_2186_4(df):
    v = df.volume; ty = trend_yonu(df).shift(1)
    t = (v.shift(2) < v.shift(1)) & asiri_hacim(df).shift(1) & (v < v.shift(1) / V["hacim_kat"])
    return _d(t & (ty == -1), t & (ty == 1))


@kayit("2190.0", "fib_bolgesinde(.382-.618) + dönüş mumu (yutan/çekiç/pin bar; kayan yıldız short); iki yön")
def s_2190_0(df):
    fb = fib_bolgesinde(df, 0.382, 0.618)
    return _d((fb == 1) & _donus_boga(df), (fb == -1) & _donus_ayi(df))


@kayit("2193.3", "sahte_kirilim (3 bar) yalnız genel trend (trend_yonu) ile aynı yönlü sonuç: başarısız yukarı kırılım ve trend aşağı=short; başarısız aşağı kırılım ve trend yukarı=long")
def s_2193_3(df):
    ty = trend_yonu(df)
    return _d(sahte_kirilim(df, None, -1) & (ty == 1), sahte_kirilim(df, None, 1) & (ty == -1))


@kayit("2195.6", "sahte_kirilim (3 bar) + kırılım mumunun aralığı son n_bar(20) bar aralık medyanından dar (düşük genişlik; kartta sayı yok)")
def s_2195_6(df):
    rg = df.high - df.low; med = rg.rolling(V["n_bar"]).median().shift(1); k = V["sahte_k"]
    du = (rg < med).where(kirilim(df, None, 1)).ffill(limit=k)
    dd = (rg < med).where(kirilim(df, None, -1)).ffill(limit=k)
    return _d(sahte_kirilim(df, None, -1) & (dd == True), sahte_kirilim(df, None, 1) & (du == True))


@kayit("2202.1", "S/R seviyesini aynı barda aşıp içeride kapanış + asiri_hacim: direnç aşımı=short (upthrust), destek aşımı=long; iki yön")
def s_2202_1(df):
    sr = destek_direnc_seviyeleri(df); hv = asiri_hacim(df); d = sr.direnc.shift(1); s_ = sr.destek.shift(1)
    return _d((df.low < s_) & (df.close > s_) & hv, (df.high > d) & (df.close < d) & hv)


@kayit("2202.3", "No Demand/Supply: trend_yonu yukarı, düşük hacimli (<SMA20) ve dar (<SMA20 aralık) aşağı mum, ertesi bar önceki yükseğin üstünde kapanır=long; aşağı trend aynası=short")
def s_2202_3(df):
    rg = df.high - df.low; ty = trend_yonu(df); n = V["n_bar"]
    lo = (df.volume < sma(df.volume, n)) & (rg < sma(rg, n))
    nd = lo & (df.close < df.open); ns = lo & (df.close > df.open)
    return _d((ty == 1) & nd.shift(1) & (df.close > df.high.shift(1)), (ty == -1) & ns.shift(1) & (df.close < df.low.shift(1)))


@kayit("2216.4", "fib seviyeleri %38.2/%50/%61.8 (g382,g500,g618) yakın + dönüş mumu, bacak yönünde")
def s_2216_4(df):
    l, s = _fib_seviye_donus(df, ("g382", "g500", "g618"))
    return _d(l, s)


@kayit("2219.2", "hacimsiz kırılım: kirilim(df, None, 1) ve hacim_teyidi yok (kartta yükseliş tarif edilir -> yalnız long)")
def s_2219_2(df):
    return _d(kirilim(df, None, 1) & ~hacim_teyidi(df))


@kayit("2219.4", "hızlı kırılım = kapanışla kırılım + itki_mumu; ertesi gün geri dönüş ölçümü için ters yön (fade): yukarı hızlı kırılım=short, aşağı=long")
def s_2219_4(df):
    im = itki_mumu(df)
    return _d(kirilim(df, None, -1) & (im == -1), kirilim(df, None, 1) & (im == 1))


@kayit("2223.0", "zayıf swing kırılımı = choch (rejim değişimi adayı), yönünde giriş")
def s_2223_0(df):
    c = choch(df)
    return _d(c == 1, c == -1)


@kayit("2223.1", "choch sonrası (20 bar) ilk geri çekilme (geri_cekilme: EMA20/EMA50) yeni yönde giriş; BOS devam kolu giriş üretmez")
def s_2223_1(df):
    c = choch(df); g = geri_cekilme(df); n = V["retest_bakis"]
    return _d((g == 1) & _son(c == 1, n), (g == -1) & _son(c == -1, n))


@kayit("2223.2", "order_block ilk teması + aktif fvg (aynı yönde boşluk bölgesi var); boğa=long, ayı=short")
def s_2223_2(df):
    l, s = _ob_giris(df, ilk=True); fv = fvg(df)
    return _d(l & fv.boga_alt.notna(), s & fv.ayi_alt.notna())


@kayit("2223.3", "üst periyot yapı yönü (yapi_kirilimi.yon, 1d veride haftalık) ile aynı yönde BOS veya geri_cekilme girişi; ters yön elenir")
def s_2223_3(df):
    hy = _htf_yon(df); yl, ys = _yk(df); g = geri_cekilme(df)
    return _d((hy == 1) & (yl | (g == 1)), (hy == -1) & (ys | (g == -1)))


@kayit("2223.6", "fib %50 (g500) seviyesine yakın + dönüş mumu (ters mum/reddetme), bacak yönünde; 'güçlü impuls' için ek eşik kartta yok")
def s_2223_6(df):
    l, s = _fib_seviye_donus(df, ("g500",))
    return _d(l, s)


@kayit("2229.0", "donus_123 (Sperandeo): yükselişte tepe-dip-daha düşük tepe ve dip kırılımı=short; düşüşte aynası=long")
def s_2229_0(df):
    d = donus_123(df)
    return _d(d == 1, d == -1)


@kayit("2232.2", "confluence: fib_bolgesinde(.382-.618) ile kanal kenarı (yükselen kanal alt / düşen kanal üst) yakınlığı aynı bölgede")
def s_2232_2(df):
    fb = fib_bolgesinde(df, 0.382, 0.618); k = kanal(df)
    return _d((fb == 1) & (k.yon == 1) & seviyeye_yakin(df, k.alt), (fb == -1) & (k.yon == -1) & seviyeye_yakin(df, k.ust))


@kayit("2239.0", "order_block bölgesine temas, boğa OB=long ayı OB=short")
def s_2239_0(df):
    l, s = _ob_giris(df)
    return _d(l, s)


@kayit("2239.1", "kırılan OB (kapanış bölge dışı; bölge kenarı ffill) retest + reddedilme mumu: boğa OB altına kırıldı=short, ayı OB üstüne kırıldı=long; stop %50 motor varsayılanı")
def s_2239_1(df):
    ob = order_block(df)
    return _d(retest(df, ob.ayi_ust.ffill(), 1) & _donus_boga(df), retest(df, ob.boga_alt.ffill(), -1) & _donus_ayi(df))


@kayit("2241.5", "devam kalıbı kırılımı (bayrak, üçgen kırılımı, range kırılımı) önceki trend_yonu ile aynı yönde")
def s_2241_5(df):
    b = bayrak(df).yon; u = ucgen(df).kirilim; _, up, dn = _range_sure(df); ty = trend_yonu(df).shift(1)
    return _d((ty == 1) & ((b == 1) | (u == 1) | up), (ty == -1) & ((b == -1) | (u == -1) | dn))


@kayit("2251.1", "kaskad: son 20 bar içinde destek kapanış kırılımı + art arda iki büyük hacimli (asiri_hacim) kırmızı mum -> short (kartta 'ardışık' = 2); yalnız short")
def s_2251_1(df):
    kr = (df.close < df.open) & asiri_hacim(df)
    return _d(None, _son(kirilim(df, None, -1), V["retest_bakis"]) & kr & kr.shift(1))


@kayit("2252.2", "divergence(df,'rsi') (RSI 14, pivot_n=5) son 20 bar içinde + önceki swing kırılımı teyidi (pivot tepe/dip kapanış kırılımı)")
def s_2252_2(df):
    dv = divergence(df, "rsi"); s = son_pivotlar(df); n = V["retest_bakis"]
    return _d(_son(dv.boga, n) & kirilim(df, s.tepe1, 1), _son(dv.ayi, n) & kirilim(df, s.dip1, -1))


@kayit("2258.0", "kapanışla yapı kırılımı: BOS (devam) ve CHoCH (dönüş) yönünde giriş")
def s_2258_0(df):
    l, s = _yk(df)
    return _d(l, s)


@kayit("2258.1", "order_block gövde/aralık orta noktası (%50) teması: low<=orta ve kapanış >= orta (boğa OB; ayı aynası); orta altı kapanış geçersiz")
def s_2258_1(df):
    ob = order_block(df); mb = (ob.boga_alt + ob.boga_ust) / 2; ma = (ob.ayi_alt + ob.ayi_ust) / 2
    return _d((df.low <= mb) & (df.close >= mb), (df.high >= ma) & (df.close <= ma))


@kayit("2258.4", "üst periyot yapı yönü (1d veride haftalık BOS yönü) + order_block ilk teması aynı yönde (POI)")
def s_2258_4(df):
    hy = _htf_yon(df); l, s = _ob_giris(df, ilk=True)
    return _d(l & (hy == 1), s & (hy == -1))


@kayit("2261.2", "arz_talep_bolgesi (baz_n=3, 1.5 ATR genişlik, itki mumu) bölgesine temas; talep=long arz=short")
def s_2261_2(df):
    l, s = _atz_giris(df)
    return _d(l, s)


@kayit("2280.3", "retest girişi (kırılım sonrası 20 bar, 0.5 ATR) ve kırılımdan sonra en uç, kırılım seviyesinden atr_kat(2.0; kartta 'belli ATR') ATR'den uzaklaşmamış (kovalama yasağı)")
def s_2280_3(df):
    sr = destek_direnc_seviyeleri(df); a = _a(df); k = V["atr_kat"]
    ku = kirilim(df, sr.direnc, 1); kd = kirilim(df, sr.destek, -1)
    lu = sr.direnc.shift(1).where(ku).ffill(); ld = sr.destek.shift(1).where(kd).ffill()
    hu = df.high.groupby(ku.cumsum()).cummax(); hd = df.low.groupby(kd.cumsum()).cummin()
    return _d(retest(df, sr.direnc, 1) & ((hu - lu) <= k * a), retest(df, sr.destek, -1) & ((ld - hd) <= k * a))


@kayit("2292.0", "kapanışla S/R veya kanal kırılımı yönünde giriş (onay/stop/hedef kartta yok -> motor varsayılanı)")
def s_2292_0(df):
    kl, ks = _kanal_kir(df)
    return _d(kirilim(df, None, 1) | kl, kirilim(df, None, -1) | ks)


@kayit("2304.1", "harmonik (gartley/yarasa/kelebek/yengeç; 'Gartley benzeri') son 20 barda tamamlandıktan sonra pivot kırılımı: boğa D + tepe kırılımı=long, ayı D + dip kırılımı=short")
def s_2304_1(df):
    h = harmonik(df); n = V["retest_bakis"]; s = son_pivotlar(df)
    t = h[["gartley", "yarasa", "kelebek", "yengec"]]
    return _d(_son((t == 1).any(axis=1), n) & kirilim(df, s.tepe1, 1), _son((t == -1).any(axis=1), n) & kirilim(df, s.dip1, -1))


@kayit("2309.1", "ters_bas_omuz.sinyal ve fincan_kulp.sinyal (saplı bardak)=long; bas_omuz.sinyal=short (boyun kapanış kırılımı)")
def s_2309_1(df):
    return _d(ters_bas_omuz(df).sinyal | fincan_kulp(df).sinyal, bas_omuz(df).sinyal)


@kayit("2310.7", "üst periyot (1d veride haftalık) choch (yapı yön değişimi) sonrası 20 bar içinde fvg bölgesine temas: boğa FVG=long, ayı FVG=short; 'anahtar seviye' ek koşulu kodlanmadı")
def s_2310_7(df):
    hc = htf_uygula(df, _per(df), choch).fillna(0); fv = fvg(df); n = V["retest_bakis"]
    return _d(_son(hc == 1, n) & bolgede(df, fv.boga_alt, fv.boga_ust), _son(hc == -1, n) & bolgede(df, fv.ayi_alt, fv.ayi_ust))


@kayit("2320.5", "sikisma (BB/Keltner) çözülmesi: sikisma önceki barda + itki_mumu + hacim_teyidi + aynı yönlü taze arz/talep bölgesine temas")
def s_2320_5(df):
    sk = sikisma(df).shift(1).fillna(False); im = itki_mumu(df); hv = hacim_teyidi(df); z = arz_talep_bolgesi(df)
    return _d(sk & (im == 1) & hv & bolgede(df, z.boga_alt, z.boga_ust), sk & (im == -1) & hv & bolgede(df, z.ayi_alt, z.ayi_ust))


@kayit("2320.6", "spike = pin_bar bir S/R bölgesine yakın; ardından gelen ilk iki mum aynı yönde kapanırsa o yönde giriş; kart kısa zaman dilimi (5m)")
def s_2320_6(df):
    p = pin_bar(df).shift(2) != 0; y = seviyeye_yakin(df).shift(2); up = df.close > df.open; dn = df.close < df.open
    return _d(p & y & up & up.shift(1), p & y & dn & dn.shift(1))


@kayit("2327.0", "divergence(df, MACD histogramı) boğa/ayı (pivot_n=5, <=60 bar) + iki uç arası histogram sıfır çizgisini keser (60 bar penceresinde max>0 / min<0)")
def s_2327_0(df):
    h = macd(df.close, *V["macd"])[2]; dv = divergence(df, h); n = V["div_max_bar"]
    return _d(dv.boga & (h.rolling(n).max() > 0), dv.ayi & (h.rolling(n).min() < 0))


@kayit("2327.2", "MACD-H<0 iken bir önceki barın yerel dibi sonrası ilk daha az negatif bar=long; H>0 iken aynası=short")
def s_2327_2(df):
    h = macd(df.close, *V["macd"])[2]
    return _d((h < 0) & (h > h.shift(1)) & (h.shift(1) < h.shift(2)), (h > 0) & (h < h.shift(1)) & (h.shift(1) > h.shift(2)))


@kayit("2327.3", "üst periyot (1d veride haftalık) MACD-H eğimi (yükselen/düşen) yönünü belirler; alt periyotta MACD-H divergence yalnız o yönde")
def s_2327_3(df):
    h = macd(df.close, *V["macd"])[2]; dv = divergence(df, h)
    e = htf_uygula(df, _per(df), lambda x: macd(x.close, *V["macd"])[2].diff())
    return _d(dv.boga & (e > 0), dv.ayi & (e < 0))


@kayit("2327.4", "divergence(df,'macd') (MACD çizgisi) son 20 bar içinde + MACD sinyal çizgisi kesişimi (yukarı_kesti/asagi_kesti)")
def s_2327_4(df):
    m, sg, _ = macd(df.close, *V["macd"]); dv = divergence(df, "macd"); n = V["retest_bakis"]
    return _d(_son(dv.boga, n) & yukari_kesti(m, sg), _son(dv.ayi, n) & asagi_kesti(m, sg))


@kayit("2327.6", "divergence(df, MACD-H) + histogram sıfır kesişimi (60 bar) ile; pivot_n=5 doğrulama; kart kısa zaman dilimi")
def s_2327_6(df):
    h = macd(df.close, *V["macd"])[2]; dv = divergence(df, h); n = V["div_max_bar"]
    return _d(dv.boga & (h.rolling(n).max() > 0), dv.ayi & (h.rolling(n).min() < 0))


@kayit("2345.1", "trend_cizgisi alt/üst çizgilerin kesişim (apex) fiyatına 2 ATR (atr_kat) yaklaşım, kesişim <=20 bar ileride; kesişime ulaşmadan geri dönüş: apex altından=short, üstünden=long")
def s_2345_1(df):
    ust, alt = _apex(df)
    return _d(ust, alt)


@kayit("2345.2", "ucgen/kama kırılımı (iki çizgi yaklaşıyor, kapanışla çizgi kırılımı) yönünde giriş")
def s_2345_2(df):
    u = ucgen(df).kirilim; k = kama(df).kirilim
    return _d((u == 1) | (k == 1), (u == -1) | (k == -1))


@kayit("2345.3", "trend tersinmesi: son yapı kırılımı yönü (yapi_kirilimi.yon) ve kırılan seviyeye retest: yön aşağı + direnç retest=short, yön yukarı + destek retest=long")
def s_2345_3(df):
    y = yapi_kirilimi(df).yon
    return _d(retest(df, None, 1) & (y == 1), retest(df, None, -1) & (y == -1))


@kayit("2345.5", "kanal(df) çizgisine dokunuşta giriş (alt çizgi=long, üst=short; yon!=0); çıkış: alt çizginin aşağı / üst çizginin yukarı kırılması")
def s_2345_5(df):
    k = kanal(df); ok = k.yon != 0
    return _d(ok & seviyeye_yakin(df, k.alt), ok & seviyeye_yakin(df, k.ust),
              long_cikis=_f(kirilim(df, k.alt, -1, k.alt.diff())), short_cikis=_f(kirilim(df, k.ust, 1, k.ust.diff())))


@kayit("2347.1", "önceki gün pivotları S1/R1 (onceki_seviyeler 'D') üst periyot (1d veride haftalık) destek/direnç ile 0.5 ATR (yakin_atr; 'küçük kesir') içinde çakışır + seviyeye değme: S1=long, R1=short")
def s_2347_1(df):
    g = onceki_seviyeler(df, "D"); h = htf_uygula(df, _per(df), destek_direnc_seviyeleri); y = V["yakin_atr"] * _a(df)
    return _d(seviyeye_yakin(df, g.S1) & ((g.S1 - h.destek).abs() <= y), seviyeye_yakin(df, g.R1) & ((g.R1 - h.direnc).abs() <= y))


@kayit("2355.0", "order_block bölgesine temas: boğa=long ayı=short")
def s_2355_0(df):
    l, s = _ob_giris(df)
    return _d(l, s)


@kayit("2355.1", "order_block %50 orta noktası tepki: low<=orta ve kapanış>=orta (orta altı kapanış geçersiz); ayı aynası")
def s_2355_1(df):
    ob = order_block(df); mb = (ob.boga_alt + ob.boga_ust) / 2; ma = (ob.ayi_alt + ob.ayi_ust) / 2
    return _d((df.low <= mb) & (df.close >= mb), (df.high >= ma) & (df.close <= ma))


@kayit("2355.4", "likidite_supurme barının [low,high] aralığı ters bölge (kırıcı): sonraki barlarda (20 bar) bölgeye dönüş=ters yön giriş (boğa süpürme=long)")
def s_2355_4(df):
    ls = likidite_supurme(df); n = V["retest_bakis"]; res = []
    for yon in (1, -1):
        m = ls == yon
        alt = df.low.where(m).ffill(limit=n).shift(1); ust = df.high.where(m).ffill(limit=n).shift(1)
        res.append(bolgede(df, alt, ust))
    return _d(res[0], res[1])


@kayit("2367.1", "destek_direnc_seviyeleri (>=2 dokunuşlu küme, 0.5 ATR) seviyesine temas: destek=long, direnç=short")
def s_2367_1(df):
    sr = destek_direnc_seviyeleri(df)
    return _d(seviyeye_yakin(df, sr.destek), seviyeye_yakin(df, sr.direnc))


@kayit("2370.0", "fib %38.2/%50/%61.8 seviyelerine yakın + dönüş mumu (tepki), bacak yönünde giriş")
def s_2370_0(df):
    l, s = _fib_seviye_donus(df, ("g382", "g500", "g618"))
    return _d(l, s)


@kayit("2370.4", "kanal() genişliğinin 0, 0.618, 1, 1.618 katlarında paralel çizgiler; çizgiye değme: çizginin altında kapanış=short, üstünde=long")
def s_2370_4(df):
    k = kanal(df); w = k.ust - k.alt; ok = k.yon != 0; l = None; s = None
    for kat in (0.0, 0.618, 1.0, 1.618):
        L = k.alt + kat * w; y = ok & seviyeye_yakin(df, L)
        a, b = y & (df.close >= L), y & (df.close < L)
        l = a if l is None else (l | a); s = b if s is None else (s | b)
    return _d(l, s)


@kayit("2372.4", "kırılım + asiri_hacim (1.5x/20) birlikteliği: kirilim(df,None,±1) & hacim patlaması yönünde")
def s_2372_4(df):
    hv = asiri_hacim(df)
    return _d(kirilim(df, None, 1) & hv, kirilim(df, None, -1) & hv)


@kayit("2373.0", "üst periyot (1d veride haftalık) order_block bölgesi ile alt periyot order_block bölgesi aynı barda kesişir (daraltılmış bölge teması)")
def s_2373_0(df):
    ob = order_block(df); hz = htf_uygula(df, _per(df), order_block)
    return _d(bolgede(df, ob.boga_alt, ob.boga_ust) & bolgede(df, hz.boga_alt, hz.boga_ust), bolgede(df, ob.ayi_alt, ob.ayi_ust) & bolgede(df, hz.ayi_alt, hz.ayi_ust))


@kayit("2373.1", "üst periyot order_block bölgesine temas (20 bar içinde) sonra alt periyot yapı kırılımı (BOS/CHoCH) bölge yönünde")
def s_2373_1(df):
    hz = htf_uygula(df, _per(df), order_block); n = V["retest_bakis"]; yl, ys = _yk(df)
    return _d(_son(bolgede(df, hz.boga_alt, hz.boga_ust), n) & yl, _son(bolgede(df, hz.ayi_alt, hz.ayi_ust), n) & ys)


@kayit("2373.2", "likidite_supurme: fitille aşım + kapanışla geri dönüş yönünde giriş")
def s_2373_2(df):
    ls = likidite_supurme(df)
    return _d(ls == 1, ls == -1)


@kayit("2373.5", "üst periyot bölge (order_block) teması sonrası 20 bar içinde ilk pivot (BOS) kırılımı bölge yönünde; hedef ilk likidite ve dar stop kodlanmadı; kart kısa zaman dilimi")
def s_2373_5(df):
    hz = htf_uygula(df, _per(df), order_block)
    l, s = _bolge_ltf(df, bolgede(df, hz.boga_alt, hz.boga_ust), bolgede(df, hz.ayi_alt, hz.ayi_ust))
    return _d(l, s)


@kayit("2378.0", "pin_bar (uzun fitil >= 2/3 aralık) + S/R seviyesine yakın (0.5 ATR): alt fitil destekte=long, üst fitil dirençte=short")
def s_2378_0(df):
    sr = destek_direnc_seviyeleri(df); p = pin_bar(df)
    return _d((p == 1) & seviyeye_yakin(df, sr.destek), (p == -1) & seviyeye_yakin(df, sr.direnc))


@kayit("2378.2", "yapısal trend (swing_yapisi: HH/HL, LH/LL) bozulması: yükseliş yapısında son dip kapanışla kırılırsa=short, düşüşte son tepe kırılırsa=long")
def s_2378_2(df):
    s = son_pivotlar(df); sy = swing_yapisi(df).shift(1)
    return _d((sy == -1) & kirilim(df, s.tepe1, 1), (sy == 1) & kirilim(df, s.dip1, -1))


@kayit("2382.3", "kapitülasyon: ayı rejimi (rejim=-1), asiri_hacim + RSI<rsi_alt(30) barı, ertesi bar kapanışı kapitülasyon barı kapanışının üstünde (toparlanma; kartta ölçüt yok); yalnız long; kartın detay kuralı yok")
def s_2382_3(df):
    cap = asiri_hacim(df) & (rsi(df.close, V["rsi_n"]) < V["rsi_alt"]) & (rejim(df) == -1)
    return _d(cap.shift(1) & (df.close > df.close.shift(1)))


@kayit("2385.0", "donus_123 (kartta 1-2-3 düşüş sonrası: 3. dip 1'in üstünde ve 2. tepe kırılımı=long; aynası short); stop 1. nokta ve ölçülen hareket hedefi kodlanmadı")
def s_2385_0(df):
    d = donus_123(df)
    return _d(d == 1, d == -1)


@kayit("2396.5", "birikim().spring bir önceki barda (range alt kenarı altına sarkıp içeride kapanış) + bu bar düşük hacimli (<SMA20)=long (test); upthrust aynası=short")
def s_2396_5(df):
    b = birikim(df); dh = df.volume < sma(df.volume, V["hacim_n"]).shift(1)
    return _d(b.spring.shift(1) & dh, b.upthrust.shift(1) & dh)


@kayit("2398.4", "range_tespit(n=20; kartta 20+ bar) aktifken kırılım barı; ertesi bar kırılım seviyesi üstünde (altında) tutunursa giriş; iki yön")
def s_2398_4(df):
    r, up, dn = _range_sure(df, 20)
    lu = r.ust.where(up).shift(1); ld = r.alt.where(dn).shift(1)
    return _d(up.shift(1) & (df.close > lu), dn.shift(1) & (df.close < ld))


@kayit("2405.0", "zigzag A(p3)-B(p2)-C(p1): yükselen A-B bacağı, C geri çekilmesi AB'nin .382-.886'sı, C>A tutunuyor, C pivotu onaylandığında long; düşüş aynası short (harmonik c oranı varsayılanı)")
def s_2405_0(df):
    z = zigzag(df); yeni = (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1))
    ab = (z.p2 - z.p3).abs(); o = (z.p2 - z.p1).abs() / ab; ok = (o >= 0.382) & (o <= 0.886) & yeni
    return _d(ok & (z.yon == -1) & (z.p2 > z.p3) & (z.p1 > z.p3), ok & (z.yon == 1) & (z.p2 < z.p3) & (z.p1 < z.p3))


@kayit("2405.1", "bayrak(df) boğa bayrağı üst sınır kırılımı (direk>=4 ATR, 5-15 bar konsolidasyon, düşük hacim); yalnız long")
def s_2405_1(df):
    return _d(bayrak(df).yon == 1)


@kayit("2406.0", "trend_cizgisi kırılımı ve çizgiye >=3 ayrı dokunuş (güçlü, tanimlar.md): çok dokunulan yükselen çizgi aşağı kırılımı=short, düşen çizgi yukarı kırılımı=long")
def s_2406_0(df):
    l, s = _hat_dokunus(df)
    return _d(l, s)


@kayit("2406.1", "trend_cizgisi çizgilerinin kesişim noktası yakınında (2 ATR) kesişime ulaşmadan geri dönüş: apex altı=short, üstü=long")
def s_2406_1(df):
    ust, alt = _apex(df)
    return _d(ust, alt)


@kayit("2406.2", "daralan hatlar (ucgen/kama) kapanışla kırılımı yönünde")
def s_2406_2(df):
    u = ucgen(df).kirilim; k = kama(df).kirilim
    return _d((u == 1) | (k == 1), (u == -1) | (k == -1))


@kayit("2406.3", "trend çizgisi kırıldıktan sonra eski hatta retest: düşen çizgi yukarı kırıldıysa long (yeni destek), yükselen çizgi aşağı kırıldıysa short; retest 20 bar/0.5 ATR")
def s_2406_3(df):
    tc = trend_cizgisi(df)
    return _d(retest(df, tc.ust.where(tc.ust_egim < 0), 1), retest(df, tc.alt.where(tc.alt_egim > 0), -1))


@kayit("2410.1", "formasyon kırılımı (çift/ters baş-omuz, çift dip/tepe) yalnız S/R veya arz/talep bölgesine yakınken; tepe formasyonları=short, dip formasyonları=long")
def s_2410_1(df):
    z = arz_talep_bolgesi(df); sr = seviyeye_yakin(df)
    yl = sr | bolgede(df, z.boga_alt, z.boga_ust); ys = sr | bolgede(df, z.ayi_alt, z.ayi_ust)
    return _d((ters_bas_omuz(df).sinyal | cift_dip(df).sinyal) & yl, (bas_omuz(df).sinyal | cift_tepe(df).sinyal) & ys)


@kayit("2410.2", "dirence her dokunuş arası bar sayısı azalıyor (son iki aralık) + direnç kapanış kırılımı=long; desteğe aynı + destek kırılımı=short")
def s_2410_2(df):
    sr = destek_direnc_seviyeleri(df); t = pd.Series(np.arange(len(df), dtype=float), index=df.index)
    def az(y):
        tp = t.where(_ilk_mask(seviyeye_yakin(df, y))).dropna()
        d1 = tp - tp.shift(1); d2 = tp.shift(1) - tp.shift(2)
        return (d1 < d2).reindex(df.index).ffill().fillna(False).astype(bool)
    return _d(kirilim(df, sr.direnc, 1) & az(sr.direnc), kirilim(df, sr.destek, -1) & az(sr.destek))


@kayit("2413.1", "geri_cekilme (EMA20/EMA50) sinyali + andrews çatalı orta çizgisine yakın (catal; 0.5 ATR): bölge onaylı geri çekilme")
def s_2413_1(df):
    g = geri_cekilme(df); y = seviyeye_yakin(df, catal(df).orta)
    return _d((g == 1) & y, (g == -1) & y)


@kayit("2418.0", "boğa yutan mum + trend_yonu yukarı (önceki bar) + S/R desteği veya talep bölgesi=long; ayı yutan aynası=short")
def s_2418_0(df):
    sr = destek_direnc_seviyeleri(df); z = arz_talep_bolgesi(df); ty = trend_yonu(df).shift(1)
    return _d(boga_yutan(df) & (ty == 1) & (seviyeye_yakin(df, sr.destek) | bolgede(df, z.boga_alt, z.boga_ust)),
              ayi_yutan(df) & (ty == -1) & (seviyeye_yakin(df, sr.direnc) | bolgede(df, z.ayi_alt, z.ayi_ust)))


@kayit("2418.3", "dragonfly = doji (gövde<=%10 aralık) + üst fitil<=%10 aralık; düşüş trendi (trend_yonu) + destek bölgesinde, ertesi bar yukarı kapanış teyit=long; gravestone aynası=short")
def s_2418_3(df):
    r = (df.high - df.low).replace(0, np.nan); tepe = df[["open", "close"]].max(axis=1); dip = df[["open", "close"]].min(axis=1)
    drag = doji(df) & ((df.high - tepe) <= 0.1 * r); grav = doji(df) & ((dip - df.low) <= 0.1 * r)
    sr = destek_direnc_seviyeleri(df); ty = trend_yonu(df)
    l = drag.shift(1) & (ty.shift(1) == -1) & seviyeye_yakin(df, sr.destek).shift(1) & (df.close > df.close.shift(1))
    s = grav.shift(1) & (ty.shift(1) == 1) & seviyeye_yakin(df, sr.direnc).shift(1) & (df.close < df.close.shift(1))
    return _d(l, s)


@kayit("2422.1", "1d EMA200 altı ve eğimi negatif (günlük EMA200, 5 gün eğim: trend_yonu ile aynı) + son düşüş bacağının fib %38.2-%61.8 geri çekilmesi (yukarı) + ayı dönüş mumu=short; yalnız short")
def s_2422_1(df):
    dc = df.close.resample("1D").last().dropna(); e = ema(dc, V["ma_cok_uzun"])
    ed = ust_tf(e, df, "1D"); eg = ust_tf(e - e.shift(5), df, "1D")
    fb = fib_bolgesinde(df, 0.382, 0.618)
    return _d(None, (df.close < ed) & (eg < 0) & (fb == -1) & _donus_ayi(df))


@kayit("2423.3", "OTE: fib_bolgesinde(0.618-0.79; kartta %61.8-%79), bacak yönünde")
def s_2423_3(df):
    fb = fib_bolgesinde(df, 0.618, 0.79)
    return _d(fb == 1, fb == -1)


@kayit("2431.0", "bayrak(df) kırılımından sonra (bayrak_min=5 bar içinde) kapanış yükselen trend çizgisi (trend_cizgisi.alt, eğim>0) üstünde ilk kez; yalnız long")
def s_2431_0(df):
    tc = trend_cizgisi(df); c = _son(bayrak(df).yon == 1, V["bayrak_min"]) & (df.close > tc.alt) & (tc.alt_egim > 0)
    return _d(_ilk_mask(c))


@kayit("2433.2", "range_kenari: alt kenar + boğa yutan mum + hacim son 20 bar ortalamasının üstünde=long; üst kenar + ayı yutan=short (kartta 20)")
def s_2433_2(df):
    rk = range_kenari(df); hv = df.volume > df.volume.shift(1).rolling(20).mean()
    return _d((rk == 1) & boga_yutan(df) & hv, (rk == -1) & ayi_yutan(df) & hv)


@kayit("2433.3", "range kenarında doji (gövde<=%10 aralık); sonraki barda dojinin yükseği kapanışla aşılırsa long, düşüğü aşağı kırılırsa short")
def s_2433_3(df):
    d = (doji(df) & (range_kenari(df) != 0)).shift(1)
    return _d(d & (df.close > df.high.shift(1)), d & (df.close < df.low.shift(1)))


@kayit("2434.1", "yuvarlak_sayi: üst yuvarlak seviyeye yakin_atr(0.5; kartta 'belirli ATR') ATR içinde=short, alt seviyeye=long (ters yön limit); sabit 1:1 ATR stop/hedef (30 pip karşılığı: atr_kat=2.0 ATR)")
def s_2434_1(df):
    yr = yuvarlak_sayi(df); a = _a(df); y = V["yakin_atr"] * a; du = yr.ust - df.close; dd = df.close - yr.alt
    return _d((dd <= y) & (dd <= du), (du <= y) & (du < dd), stop_atr=V["atr_kat"], hedef_atr=V["atr_kat"])


@kayit("2434.2", "yuvarlak sayı kapanış kırılımı + hacim_teyidi (1.5x/20), kırılım yönünde; stop-emir tamponu (15 pip) kodlanmadı")
def s_2434_2(df):
    yr = yuvarlak_sayi(df); hv = hacim_teyidi(df)
    return _d(kirilim(df, yr.ust, 1) & hv, kirilim(df, yr.alt, -1) & hv)


@kayit("2435.2", "ikinci dip birincinin altında (dip1<dip2) ve pivot hacmi birincinin 1/hacim_kat(1.5)'inden düşük; boyun (arasındaki tepe) kapanış kırılımı + hacim_teyidi; yalnız long")
def s_2435_2(df):
    s = son_pivotlar(df); v = df.volume.to_numpy()
    def va(i):
        x = i.to_numpy(); o = np.full(len(x), np.nan); ok = ~np.isnan(x); o[ok] = v[x[ok].astype(int)]
        return pd.Series(o, index=df.index)
    v1, v2 = va(s.dip1_i), va(s.dip2_i)
    q = (s.dip1 < s.dip2) & (v1 < v2 / V["hacim_kat"]) & (s.tepe1_i > s.dip2_i) & (s.tepe1_i < s.dip1_i)
    return _d(q & kirilim(df, s.tepe1, 1) & hacim_teyidi(df))


@kayit("2435.3", "likidite_supurme + asiri_hacim (1.5x/20) ters yön giriş (talep kesilmesi mumu = süpürme barı kapanışı)")
def s_2435_3(df):
    ls = likidite_supurme(df); hv = asiri_hacim(df)
    return _d((ls == 1) & hv, (ls == -1) & hv)


@kayit("2435.4", "S/R seviyesine temas barı sonrası ertesi bar seviyenin üstünde (destek)/altında (direnç) kapanır; giriş bir bar gecikmeli; iki yön")
def s_2435_4(df):
    sr = destek_direnc_seviyeleri(df)
    return _d(seviyeye_yakin(df, sr.destek).shift(1) & (df.close > sr.destek.shift(1)), seviyeye_yakin(df, sr.direnc).shift(1) & (df.close < sr.direnc.shift(1)))


@kayit("2440.0", "Q noktaları: son zigzag bacağının (fib_seviyeleri.oran, 0=uç 1=baş) alt çeyreği (oran 0.75-1.0): yükselen bacak=long, düşen bacak üst çeyreği=short (kartta dörtlük)")
def s_2440_0(df):
    f = fib_seviyeleri(df); q = (f.oran >= 0.75) & (f.oran <= 1.0)
    return _d(q & (f.yon == 1), q & (f.yon == -1))


@kayit("2440.1", "Q noktası bölgesine (oran 0.75-1.0) ilk dokunuş + yutan mum reddi (bacak başına ilk temas); pozisyon boyutu artışı (%0.25) kodlanmadı")
def s_2440_1(df):
    f = fib_seviyeleri(df); q = (f.oran >= 0.75) & (f.oran <= 1.0); gid = f.bas.ne(f.bas.shift(1)).cumsum()
    ilk = q.astype(int).groupby(gid).cumsum() == 1
    return _d(q & ilk & (f.yon == 1) & boga_yutan(df), q & ilk & (f.yon == -1) & ayi_yutan(df))


@kayit("2444.0", "üst periyot trend_yonu (1d veride haftalık) çapası + alt periyot kapanış kırılımı (kirilim(df,None,±1)) aynı yönde")
def s_2444_0(df):
    ht = _htf_trend(df)
    return _d((ht == 1) & kirilim(df, None, 1), (ht == -1) & kirilim(df, None, -1))


@kayit("2444.1", "sikisma (BB/Keltner) önceki barda aktif + donchian(20) kapanış kırılımı yönünde; sıkışma içi geri dönüş etiketi kodlanmadı")
def s_2444_1(df):
    sk = sikisma(df).shift(1).fillna(False); u, d_ = donchian(df, V["kanal_n"])
    return _d(sk & (df.close > u), sk & (df.close < d_))


@kayit("2444.4", "sahte_kirilim (3 bar geri alma; kartta süre yok): yukarı kırılım başarısız=short, aşağı=long")
def s_2444_4(df):
    return _d(sahte_kirilim(df, None, -1), sahte_kirilim(df, None, 1))


@kayit("2445.0", "likidite_supurme (20 bar içinde) sonra ters yönde pivot kırılımına retest (retest 20 bar/0.5 ATR); boğa süpürme + tepe retest=long, ayı=short")
def s_2445_0(df):
    s = son_pivotlar(df); ls = likidite_supurme(df); n = V["retest_bakis"]
    return _d(_son(ls == 1, n) & retest(df, s.tepe1, 1), _son(ls == -1, n) & retest(df, s.dip1, -1))


@kayit("2445.2", "order_block (son karşı mum, yapı kırılımı sonrası) bölgesine ilk temas; tepki yönünde")
def s_2445_2(df):
    l, s = _ob_giris(df, ilk=True)
    return _d(l, s)


@kayit("2448.0", "formasyon (çift dip/tepe, ters/baş-omuz) boyun kırılımı sahte_k(3) bar içinde geri alınırsa ters yön: dip formasyonu başarısız=short, tepe formasyonu başarısız=long")
def s_2448_0(df):
    k = V["sahte_k"]; l = None; s = None
    for o, yon in ((cift_dip(df), 1), (ters_bas_omuz(df), 1), (cift_tepe(df), -1), (bas_omuz(df), -1)):
        lv = o.boyun.where(o.sinyal).ffill(limit=k)
        if yon == 1:
            x = (df.close < lv) & (df.close.shift(1) >= lv); s = x if s is None else (s | x)
        else:
            x = (df.close > lv) & (df.close.shift(1) <= lv); l = x if l is None else (l | x)
    return _d(l, s)


@kayit("2449.0", "trend_cizgisi kırılımı + çizgi eğimi ATR-normalize |eğim|<=1 ATR/bar (45 derece karşılığı; kartta 45°): dik çizgi kırılımı elenir; düşen çizgi yukarı kırılım=long, yükselen aşağı=short")
def s_2449_0(df):
    tc = trend_cizgisi(df); a = _a(df)
    return _d(kirilim(df, tc.ust, 1, tc.ust_egim) & (tc.ust_egim < 0) & (tc.ust_egim.abs() <= a),
              kirilim(df, tc.alt, -1, tc.alt_egim) & (tc.alt_egim > 0) & (tc.alt_egim.abs() <= a))


@kayit("2449.1", "trend çizgisi >=3 dokunuşlu (güçlü; 5+ ayrımı yok) kırılımı yönünde giriş")
def s_2449_1(df):
    l, s = _hat_dokunus(df)
    return _d(l, s)


@kayit("2449.4", "range_tespit(n=8*günlük bar; kartta ~8 işlem günü) kutusu kırılımı + hacim_teyidi (1.5x/20) kırılım yönünde")
def s_2449_4(df):
    _, up, dn = _range_sure(df, 8 * _bg(df)); hv = hacim_teyidi(df)
    return _d(up & hv, dn & hv)


@kayit("2452.0", "pin_bar (uzun alt/üst fitil) + S/R seviyesine yakın: alt fitil destekte=long, üst fitil dirençte=short")
def s_2452_0(df):
    sr = destek_direnc_seviyeleri(df); p = pin_bar(df)
    return _d((p == 1) & seviyeye_yakin(df, sr.destek), (p == -1) & seviyeye_yakin(df, sr.direnc))


@kayit("2452.5", "sabah/akşam yıldızı: büyük gövde (>SMA20 gövde; kartta 'büyük/küçük' sayısı yok), küçük yıldız (<SMA20 gövde), ters büyük gövde; yıldız barı S/R'ye yakın (sabah=destek long, akşam=direnç short)")
def s_2452_5(df):
    g = govde(df); ab = sma(g, V["n_bar"]); sr = destek_direnc_seviyeleri(df)
    o1, c1, g1, a1 = df.open.shift(2), df.close.shift(2), g.shift(2), ab.shift(2)
    g2 = g.shift(1)
    sab = (c1 < o1) & (g1 > a1) & (g2 < a1) & (df.close > df.open) & (g > a1)
    aks = (c1 > o1) & (g1 > a1) & (g2 < a1) & (df.close < df.open) & (g > a1)
    return _d(sab & seviyeye_yakin(df, sr.destek).shift(1), aks & seviyeye_yakin(df, sr.direnc).shift(1))


@kayit("2454.5", "fib_bolgesinde(0.62-0.79; kartta OTE bandı), bacak yönünde giriş")
def s_2454_5(df):
    fb = fib_bolgesinde(df, 0.62, 0.79)
    return _d(fb == 1, fb == -1)


@kayit("2457.2", "son pivot tepe/dip kapanış kırılımı (Renko tuğlası yok, kapanış bazlı); sabit kat hedef ve swing çıkışı kartta sayı yok -> motor varsayılanı")
def s_2457_2(df):
    s = son_pivotlar(df)
    return _d(kirilim(df, s.tepe1, 1), kirilim(df, s.dip1, -1))


@kayit("2457.3", "başarısız kırılım (strike-back): sahte_kirilim (3 bar) ters yön; tuğla yerine kapanış bazlı")
def s_2457_3(df):
    return _d(sahte_kirilim(df, None, -1), sahte_kirilim(df, None, 1))


@kayit("2460.0", "52 hafta (364 gün*günlük bar) en yüksek seviyeye atr_kat(2.0; kartta 'yakın' sayısı yok) ATR yakın + range_tespit kutusu üst kırılımı; yalnız long")
def s_2460_0(df):
    hh = df.high.rolling(364 * _bg(df)).max().shift(1); r, up, _ = _range_sure(df)
    return _d(up & ((hh - df.close) <= V["atr_kat"] * _a(df)))


@kayit("2460.1", "bayrak(df) boğa bayrağı kırılımı (direk>=4 ATR/10 bar, derinlik<=%50 geri alma); 'yüzde' kartta yok; yalnız long")
def s_2460_1(df):
    return _d(bayrak(df).yon == 1)


@kayit("2460.2", "fincan_kulp.sinyal (60 bar fincan, 10 bar kulp, kulp tepesi kapanış kırılımı) + hacim_teyidi; yalnız long")
def s_2460_2(df):
    return _d(fincan_kulp(df).sinyal & hacim_teyidi(df))


@kayit("2463.0", "mum (boğa yutan/çekiç | ayı yutan/kayan yıldız) güçlü S/R (dokunuş>=3) yakınında ve zıt trendin sonunda (guclu_trend ADX>=25 önceki bar): düşüş+destek=long, yükseliş+direnç=short")
def s_2463_0(df):
    sr = destek_direnc_seviyeleri(df); gt = guclu_trend(df).shift(1)
    return _d((boga_yutan(df) | cekic(df)) & (gt == -1) & seviyeye_yakin(df, sr.destek) & (sr.destek_dokunus >= 3),
              (ayi_yutan(df) | kayan_yildiz(df)) & (gt == 1) & seviyeye_yakin(df, sr.direnc) & (sr.direnc_dokunus >= 3))


@kayit("2463.4", "ucgen(df).kirilim kapanışla (simetrik/yükselen/alçalan) yönünde; hacim onayı yok (kartta 'olmadan'); retest bekleme kodlanmadı")
def s_2463_4(df):
    k = ucgen(df).kirilim
    return _d(k == 1, k == -1)


@kayit("2464.4", "range_tespit içinde kenar ters yön (alt kenar=long, üst kenar=short; range_kenari) + bant dışı kapanış kırılım yönünde")
def s_2464_4(df):
    l, s, _, _ = _grid(df)
    return _d(l, s)


@kayit("2470.0", "esit_tepe_dip (0.25 ATR): eşit tepe sonrası tepe kırılımı=long; eşit dip sonrası dip kırılımı=short; eşit dip süpürme geri dönüşü=long, eşit tepe süpürmesi=short")
def s_2470_0(df):
    eq = esit_tepe_dip(df); s = son_pivotlar(df); ls = likidite_supurme(df)
    return _d((eq.tepe.shift(1) & kirilim(df, s.tepe1, 1)) | ((ls == 1) & eq.dip.shift(1)),
              (eq.dip.shift(1) & kirilim(df, s.dip1, -1)) | ((ls == -1) & eq.tepe.shift(1)))


@kayit("2470.3", "üst periyot yapı yönü (yapi_kirilimi.yon; 1d veride haftalık) ile aynı yönde alt periyot yapı kırılımı (BOS/CHoCH)")
def s_2470_3(df):
    hy = _htf_yon(df); yl, ys = _yk(df)
    return _d((hy == 1) & yl, (hy == -1) & ys)


@kayit("2470.4", "yuvarlak_sayi seviyesinin kapanışla kırılıp 3 bar içinde geri alınması: sahte_kirilim; üst seviye başarısız=short, alt seviye başarısız=long")
def s_2470_4(df):
    yr = yuvarlak_sayi(df)
    return _d(sahte_kirilim(df, yr.alt, -1), sahte_kirilim(df, yr.ust, 1))


@kayit("2481.0", "S/R bölgesine geri dönüş ve tepki: destek yakınında dönüş mumu=long, direnç yakınında=short (bölge 0.5 ATR)")
def s_2481_0(df):
    sr = destek_direnc_seviyeleri(df)
    return _d(seviyeye_yakin(df, sr.destek) & _donus_boga(df), seviyeye_yakin(df, sr.direnc) & _donus_ayi(df))


@kayit("2490.2", "tuzak dönüşü: sahte_kirilim (3 bar) ters yönde; boğa tuzağı (yukarı kırılım geri alındı)=short, ayı tuzağı=long")
def s_2490_2(df):
    return _d(sahte_kirilim(df, None, -1), sahte_kirilim(df, None, 1))


@kayit("2499.0", "arz_talep_bolgesi (dar baz 3 bar <=1.5 ATR + itki mumu) bölgesine temas: talep=long arz=short")
def s_2499_0(df):
    l, s = _atz_giris(df)
    return _d(l, s)


@kayit("2499.2", "arz/talep bölgesine ilk temas + pin_bar veya yutan mum; hedef 2R (kartta 2R-3R, alt değer): stop_atr=2.0 varsayılan, hedef_atr=4.0; bölge orta noktasından giriş kodlanmadı")
def s_2499_2(df):
    l, s = _atz_giris(df, ilk=True)
    return _d(l & ((pin_bar(df) == 1) | boga_yutan(df)), s & ((pin_bar(df) == -1) | ayi_yutan(df)), stop_atr=2.0, hedef_atr=4.0)


@kayit("2505.0", "kapanış bazlı S/R kırılımı (fitil kırılım değil): kirilim(df,None,±1)")
def s_2505_0(df):
    return _d(kirilim(df, None, 1), kirilim(df, None, -1))


@kayit("2505.3", "rol değişimi: retest(df,None,±1) kırılan seviyeye dönüş ve doğru tarafta kapanış; iki yön")
def s_2505_3(df):
    return _d(retest(df, None, 1), retest(df, None, -1))


@kayit("2509.0", "pin_bar (fitil >= 2/3 aralık, gövde karşı uçta) + S/R seviyesine yakın, fitil tersine giriş")
def s_2509_0(df):
    sr = destek_direnc_seviyeleri(df); p = pin_bar(df)
    return _d((p == 1) & seviyeye_yakin(df, sr.destek), (p == -1) & seviyeye_yakin(df, sr.direnc))


@kayit("2510.0", "cift_tepe(adet=3) boyun kırılımı short + üç tepe %1 bant içinde (kartta %1, zigzag p1,p3,p5); yalnız short")
def s_2510_0(df):
    z = zigzag(df); T = z[["p1", "p3", "p5"]]; bant = ((T.max(axis=1) - T.min(axis=1)) / T.mean(axis=1) <= 0.01)
    return _d(None, cift_tepe(df, adet=3).sinyal & bant.rolling(V["formasyon_bekleme"]).max().fillna(0).astype(bool))


@kayit("2510.3", "range_tespit aktif süresi >= range_n(20) bar (kartta 'N mum' sayısı yok) + kapanış kırılımı (bant süresi filtre/özellik), iki yön")
def s_2510_3(df):
    r, up, dn = _range_sure(df); u = _run(r.aktif).shift(1) >= V["range_n"]
    return _d(up & u, dn & u)


@kayit("2510.4", "fib_fan çizgilerine yakın pin_bar reddi (alt fitil=long, üst fitil=short); yüzyıllık ölçek kartta sayıyla verilmedi, bacak = zigzag son bacak")
def s_2510_4(df):
    f = fib_fan(df); y = None
    for c in f.columns:
        x = seviyeye_yakin(df, f[c]); y = x if y is None else (y | x)
    p = pin_bar(df)
    return _d(y & (p == 1), y & (p == -1))


@kayit("2514.2", "Pinokyo: S/R veya son pivot seviyesini aşıp aynı barda geri tarafta kapanış + pin_bar (uzun fitil): direnç aşımı=short, destek aşımı=long; fitil/gövde eşiği pin_bar tanımı (>=2/3)")
def s_2514_2(df):
    sr = destek_direnc_seviyeleri(df); d = sr.direnc.shift(1); s_ = sr.destek.shift(1); p = pin_bar(df); ls = likidite_supurme(df)
    return _d((p == 1) & (((df.low < s_) & (df.close > s_)) | (ls == 1)), (p == -1) & (((df.high > d) & (df.close < d)) | (ls == -1)))


@kayit("2515.0", "arz_talep_bolgesi (baz 3 bar <=1.5 ATR + itki mumu >=1.5 ATR, gövde %60) bölgesine temas: talep=long, arz=short")
def s_2515_0(df):
    l, s = _atz_giris(df)
    return _d(l, s)


@kayit("2515.1", "arz/talep bölgesinin yakın kenarına temas (talep: low<=üst kenar, arz: high>=alt kenar); kapanışla delinen bölge geçersiz (tanım gereği NaN)")
def s_2515_1(df):
    z = arz_talep_bolgesi(df)
    return _d((df.low <= z.boga_ust) & (df.close >= z.boga_alt), (df.high >= z.ayi_alt) & (df.close <= z.ayi_ust))


@kayit("2515.6", "kırılan arz bölgesi (üst kenar ffill) yukarı kırılıp retest=long (talebe dönüşüm); kırılan talep aşağı kırılıp retest=short")
def s_2515_6(df):
    z = arz_talep_bolgesi(df)
    return _d(retest(df, z.ayi_ust.ffill(), 1), retest(df, z.boga_alt.ffill(), -1))


@kayit("2515.7", "üst periyot (1d veride haftalık) arz/talep bölgesi içinde alt periyotta pivot kırılımı (20 bar içinde temas): talep bölgesinde yukarı kırılım=long, arz bölgesinde aşağı=short; hedef karşı kenar kodlanmadı; kart kısa zaman dilimi")
def s_2515_7(df):
    hz = htf_uygula(df, _per(df), arz_talep_bolgesi)
    l, s = _bolge_ltf(df, bolgede(df, hz.boga_alt, hz.boga_ust), bolgede(df, hz.ayi_alt, hz.ayi_ust))
    return _d(l, s)


@kayit("2516.2", "range_tespit kırılımı + hacim_teyidi (1.5x/20; kartta 'belirli kat'), iki yön")
def s_2516_2(df):
    _, up, dn = _range_sure(df); hv = hacim_teyidi(df)
    return _d(up & hv, dn & hv)


@kayit("2520.3", "talep bölgesi (arz_talep_bolgesi) kalite: son iki tepenin ikincisi yüksek (tepe1>tepe2); bölgeye temas barı üst kenar üstünde kapanıp ertesi bar yükseliş mumu=long; arz için dip1<dip2 ve ayı mumu=short")
def s_2520_3(df):
    z = arz_talep_bolgesi(df); s = son_pivotlar(df)
    tl = (df.low <= z.boga_ust) & (df.close > z.boga_ust); ts = (df.high >= z.ayi_alt) & (df.close < z.ayi_alt)
    return _d(tl.shift(1) & (s.tepe1 > s.tepe2) & (df.close > df.open), ts.shift(1) & (s.dip1 < s.dip2) & (df.close < df.open))


@kayit("2520.4", "2520.3 ile aynı kural (arz/talep bölge teması + tepe/dip kalitesi); kart kısa zaman dilimi")
def s_2520_4(df):
    z = arz_talep_bolgesi(df); s = son_pivotlar(df)
    tl = (df.low <= z.boga_ust) & (df.close > z.boga_ust); ts = (df.high >= z.ayi_alt) & (df.close < z.ayi_alt)
    return _d(tl.shift(1) & (s.tepe1 > s.tepe2) & (df.close > df.open), ts.shift(1) & (s.dip1 < s.dip2) & (df.close < df.open))


@kayit("2525.0", "order_block ilk teması (kırılım öncesi son karşı mum), boğa=long ayı=short")
def s_2525_0(df):
    l, s = _ob_giris(df, ilk=True)
    return _d(l, s)


@kayit("2527.3", "fvg (dengesizlik, 3 mum boşluk) bölgesine temas: boğa FVG=long, ayı FVG=short")
def s_2527_3(df):
    fv = fvg(df)
    return _d(bolgede(df, fv.boga_alt, fv.boga_ust), bolgede(df, fv.ayi_alt, fv.ayi_ust))


@kayit("2531.2", "bayrak(df) kırılımı (yön) giriş; hedef = giriş kapanışı +/- direk boyu (olculen_hedef), long_cikis/short_cikis fiyat hedefiyle (formasyon_bekleme=20 bar geçerli)")
def s_2531_2(df):
    b = bayrak(df); k = V["formasyon_bekleme"]
    hl = (df.close + b.direk).where(b.yon == 1).ffill(limit=k); hs = (df.close - b.direk).where(b.yon == -1).ffill(limit=k)
    return _d(b.yon == 1, b.yon == -1, long_cikis=_f(df.high >= hl.shift(1)), short_cikis=_f(df.low <= hs.shift(1)))


@kayit("2531.6", "sahte_kirilim (3 bar içinde seviyeye geri dönüş) ters yön: yukarı kırılım başarısız=short, aşağı=long")
def s_2531_6(df):
    return _d(sahte_kirilim(df, None, -1), sahte_kirilim(df, None, 1))


@kayit("2540.0", "zigzag/pivot dip-tepe çevresine +-0.5 ATR (yakin_atr) bant: son pivot dibine geri dönüş=long, son pivot tepesine=short")
def s_2540_0(df):
    s = son_pivotlar(df)
    return _d(seviyeye_yakin(df, s.dip1), seviyeye_yakin(df, s.tepe1))


@kayit("2540.2", "kırılan arz (üst kenar) bölgesi retest=long, kırılan talep (alt kenar) retest=short (rol değişimi)")
def s_2540_2(df):
    z = arz_talep_bolgesi(df)
    return _d(retest(df, z.ayi_ust.ffill(), 1), retest(df, z.boga_alt.ffill(), -1))


@kayit("2541.2", "yuvarlak_dip(df).sinyal: 60 bar U + kapanış sol kenarın üstünde; yalnız long")
def s_2541_2(df):
    return _d(yuvarlak_dip(df).sinyal)


@kayit("2543.4", "arz/talep bölgesine yalnız ilk (taze) temas: talep=long arz=short")
def s_2543_4(df):
    l, s = _atz_giris(df, ilk=True)
    return _d(l, s)


@kayit("2543.5", "bölgeye temas ve itki_mumu (güçlü gövde) bölge dışına kapanır: talep bölgesi üstünde güçlü yükseliş mumu=long, arz bölgesi altında güçlü düşüş mumu=short")
def s_2543_5(df):
    z = arz_talep_bolgesi(df); im = itki_mumu(df)
    return _d((im == 1) & (df.low <= z.boga_ust) & (df.close > z.boga_ust) & z.boga_alt.notna(), (im == -1) & (df.high >= z.ayi_alt) & (df.close < z.ayi_alt) & z.ayi_alt.notna())


@kayit("ml6.0", "RSI serisine trend_cizgisi/kirilim uygulandı (RSI'yi OHLC yerine koyan sahte df): düşen RSI çizgisi yukarı kırılımı=long, yükselen aşağı=short")
def s_m6_0(df):
    r = rsi(df.close, V["rsi_n"]); d = pd.DataFrame({"open": r, "high": r, "low": r, "close": r, "volume": df.volume})
    tc = trend_cizgisi(d)
    return _d(kirilim(d, tc.ust, 1, tc.ust_egim) & (tc.ust_egim < 0), kirilim(d, tc.alt, -1, tc.alt_egim) & (tc.alt_egim > 0))


@kayit("ml6.1", "RSI başarısızlık salınımı (70 üstü tepe, ikinci tepe daha düşük, 70 aşağı kesilir=short; 30 aynası=long); kartın 'trend yönünde' ifadesi belirsiz, ml7.0 ile aynı tanım")
def s_m6_1(df):
    l, s = _rsi_fs(df)
    return _d(l, s)


@kayit("ml7.0", "RSI(14) 70/30 başarısızlık salınımı: 70 üstüne çıkıp inen, sonra önceki tepenin altında yeni tepe ve 70'i aşağı kesen=short; aynası=long")
def s_m7_0(df):
    l, s = _rsi_fs(df)
    return _d(l, s)


@kayit("ml7.3", "divergence(df,'rsi') boğa=long, ayı=short (pivot_n=5, RSI 14); önceki swing kırılımı teyidi kartta 'test için' -> 2252.2'de")
def s_m7_3(df):
    dv = divergence(df, "rsi")
    return _d(dv.boga, dv.ayi)


@kayit("ml21.2", "esit_tepe_dip + likidite_supurme: eşit dip altına fitil + kapanış geri=long; eşit tepe üstü=short")
def s_m21_2(df):
    eq = esit_tepe_dip(df); ls = likidite_supurme(df)
    return _d((ls == 1) & eq.dip.shift(1), (ls == -1) & eq.tepe.shift(1))


@kayit("ml21.3", "birikim().spring (range alt kenarı altına iğne, içeride kapanış)=long; upthrust=short")
def s_m21_3(df):
    b = birikim(df)
    return _d(b.spring, b.upthrust)


@kayit("ml27.0", "geri_cekilme (EMA20/EMA50 pullback) + fib_seviyeleri bacak yönü; hedef = giriş kapanışı +/- |bacak A-B| (kartta eşit bacak; 20 bar geçerli)")
def s_m27_0(df):
    f = fib_seviyeleri(df); g = geri_cekilme(df); boy = (f.uc - f.bas).abs(); k = V["formasyon_bekleme"]
    l = (g == 1) & (f.yon == 1); s = (g == -1) & (f.yon == -1)
    hl = (df.close + boy).where(l).ffill(limit=k); hs = (df.close - boy).where(s).ffill(limit=k)
    return _d(l, s, long_cikis=_f(df.high >= hl.shift(1)), short_cikis=_f(df.low <= hs.shift(1)))


@kayit("ml27.1", "fib %61.8 geri çekilme seviyesi (g618) kapanışla aşılırsa (yukarı bacakta aşağı kesilirse) ters yön + hacim_teyidi (kartta kapanış ve hacim teyidi şart)")
def s_m27_1(df):
    f = fib_seviyeleri(df); hv = hacim_teyidi(df)
    return _d(yukari_kesti(df.close, f.g618) & (f.yon == -1) & hv, asagi_kesti(df.close, f.g618) & (f.yon == 1) & hv)


@kayit("ml29.3", "destek_direnc_seviyeleri (tepe/dip kümeleri) seviyesine temas: destek=long, direnç=short; sıçrama istatistiği ölçümü yok")
def s_m29_3(df):
    sr = destek_direnc_seviyeleri(df)
    return _d(seviyeye_yakin(df, sr.destek), seviyeye_yakin(df, sr.direnc))


@kayit("ml32.0", "grid (tek pozisyonlu karşılığı): range_tespit içinde alt kenar alım, üst kenar satım; bant dışı kapanışta çıkış; çoklu kademe motorda yok")
def s_m32_0(df):
    l, s, rk, r = _grid(df)
    return _d(rk == 1, rk == -1, long_cikis=_f(df.close < r.alt), short_cikis=_f(df.close > r.ust))


@kayit("ml35.0", "dönüş mumu (boğa yutan/çekiç | ayı yutan/kayan yıldız) önceki bar guclu_trend (ADX>=25) zıt yönde ve S/R'ye yakın; yatay piyasa elenir (kartta N yok: ADX 14)")
def s_m35_0(df):
    sr = destek_direnc_seviyeleri(df); gt = guclu_trend(df).shift(1)
    return _d((boga_yutan(df) | cekic(df)) & (gt == -1) & seviyeye_yakin(df, sr.destek), (ayi_yutan(df) | kayan_yildiz(df)) & (gt == 1) & seviyeye_yakin(df, sr.direnc))


@kayit("ml35.3", "doji (gövde<%10 aralık, kartta %10) güçlü S/R (dokunuş>=3) seviyesinin %0.5'i içinde ve zıt trend (trend_yonu); sonraki mumun yönünde giriş")
def s_m35_3(df):
    sr = destek_direnc_seviyeleri(df); ty = trend_yonu(df).shift(2); d = doji(df, 0.1).shift(1)
    nl = ((df.close.shift(1) - sr.destek.shift(1)).abs() <= 0.005 * df.close.shift(1)) & (sr.destek_dokunus.shift(1) >= 3)
    ns = ((df.close.shift(1) - sr.direnc.shift(1)).abs() <= 0.005 * df.close.shift(1)) & (sr.direnc_dokunus.shift(1) >= 3)
    return _d(d & nl & (ty == -1) & (df.close > df.open), d & ns & (ty == 1) & (df.close < df.open))


@kayit("ml40.6", "kırılım sonrası 3 bar (sahte_k) içinde geri alınırsa ters yön (sahte_kirilim); geri alınmazsa 3 bar sonra kırılım yönünde giriş (3 bar boyunca kapanışlar seviyenin ötesinde)")
def s_m40_6(df):
    sr = destek_direnc_seviyeleri(df); k = V["sahte_k"]
    ku = kirilim(df, sr.direnc, 1); kd = kirilim(df, sr.destek, -1)
    lu = sr.direnc.shift(1).where(ku).shift(k); ld = sr.destek.shift(1).where(kd).shift(k)
    tu = ku.shift(k, fill_value=False) & (df.close.rolling(k).min() > lu); td = kd.shift(k, fill_value=False) & (df.close.rolling(k).max() < ld)
    return _d(sahte_kirilim(df, None, -1) | tu, sahte_kirilim(df, None, 1) | td)


@kayit("ml42.0", "grid (tek pozisyonlu karşılığı): range içinde alt kenar alım, üst kenar satım; bant kırılırsa kapat (ml32.0 ile aynı)")
def s_m42_0(df):
    l, s, rk, r = _grid(df)
    return _d(rk == 1, rk == -1, long_cikis=_f(df.close < r.alt), short_cikis=_f(df.close > r.ust))
