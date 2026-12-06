"""B_1 kitap kartı stratejileri (B sınıfı: öznel TA kavramları, yalnız ortak.py / ortak_b.py tanımlarıyla)."""
from ortak_b import *
from ortak_b import _ayna
STRATEJILER, KODLANMADI, NOT = {}, {}, {}
P = "a-kartlar#"


def kayit(kid, nt=""):
    def d(fn):
        STRATEJILER[P + kid] = fn
        NOT[P + kid] = nt
        return fn
    return d


def kod(kid, neden):
    KODLANMADI[P + kid] = neden


# ------------------------------------------------------------------ yardımcılar (yalnız ortak fonksiyonların birleşimi)
def bl(x):
    return x.fillna(False).astype(bool)


def ilk(x):
    x = bl(x)
    return x & ~x.shift(1, fill_value=False)


def son(x, k=None):
    """Son k barda (bu bar dahil) en az bir kez doğru. k verilmezse V['formasyon_bekleme']."""
    return bl(x).rolling(k or V["formasyon_bekleme"]).max().fillna(0).astype(bool)


def don_boga(df):
    return bl(boga_yutan(df) | cekic(df))


def don_ayi(df):
    return bl(ayi_yutan(df) | kayan_yildiz(df))


def adim(df):
    return df.index[1] - df.index[0]


def ust_per(df):
    return "W" if adim(df) >= pd.Timedelta("1D") else "D"


def ust_kural(df):
    return "1W" if adim(df) >= pd.Timedelta("1D") else "1D"


def ust_trend(df):
    return htf_uygula(df, ust_per(df), trend_yonu).fillna(0)


def osc_df(s, df):
    """Bir osilatör serisine ortak fonksiyonları (pivot, trend çizgisi) uygulamak için sahte OHLC."""
    return pd.DataFrame({"open": s, "high": s, "low": s, "close": s, "volume": df.volume})


def osc_kir(df, s):
    """Osilatör üzerinde trend çizgisi kırılımı: (düşen çizgi yukarı, yükselen çizgi aşağı)."""
    o = osc_df(s, df); tc = trend_cizgisi(o)
    return (bl(kirilim(o, tc.ust, 1, tc.ust_egim) & (tc.ust_egim < 0)),
            bl(kirilim(o, tc.alt, -1, tc.alt_egim) & (tc.alt_egim > 0)))


def cizgiler(df):
    tc = trend_cizgisi(df)
    return tc, tc.alt.where(tc.alt_egim > 0), tc.ust.where(tc.ust_egim < 0)   # tc, yükselen (destek), düşen (direnç)


def dokunus3(df):
    """Trend çizgisinin (son 2 pivottan geçen) 3. bir pivota yakin_atr*ATR içinde değmesi: (alt, ust)."""
    s = son_pivotlar(df, k=3); a = atr(df, V["atr_n"]); tol = V["yakin_atr"] * a
    ae = (s.dip1 - s.dip2) / (s.dip1_i - s.dip2_i); ue = (s.tepe1 - s.tepe2) / (s.tepe1_i - s.tepe2_i)
    alt3 = (s.dip3 - (s.dip1 + ae * (s.dip3_i - s.dip1_i))).abs() <= tol
    ust3 = (s.tepe3 - (s.tepe1 + ue * (s.tepe3_i - s.tepe1_i))).abs() <= tol
    return bl(alt3), bl(ust3)


def stp_cikis(df, sig, seviye, yon):
    lv = seviye.where(sig).ffill()
    return bl(df.close < lv) if yon == 1 else bl(df.close > lv)


def hed_cikis(df, sig, seviye, yon):
    lv = seviye.where(sig).ffill()
    return bl(df.high >= lv) if yon == 1 else bl(df.low <= lv)


def r_cikis(df, sig, stopsev, k, yon):
    g = df.close.where(sig).ffill(); st = stopsev.where(sig).ffill()
    if yon == 1:
        return bl((df.close < st) | (df.high >= g + k * (g - st)))
    return bl((df.close > st) | (df.low <= g - k * (st - g)))


def yuzde_cikis(df, sig, yon, sl, tp):
    g = df.close.where(ilk(sig)).ffill()
    if yon == 1:
        return bl((df.close <= g * (1 - sl)) | (df.high >= g * (1 + tp)))
    return bl((df.close >= g * (1 + sl)) | (df.low <= g * (1 - tp)))


def rtl(df, seviye, yon):
    """ortak_b.retest + kırılım anındaki seviye (ks)."""
    kir = kirilim(df, seviye, yon)
    ks = seviye.shift(1).where(kir).ffill(limit=V["retest_bakis"])
    return bl(retest(df, seviye, yon)), ks


def rtk(df, kir, lvl, yon):
    """retest tanımının (ortak_b.retest) verilen kırılım serisi/seviyesi için uygulanışı."""
    kir = bl(kir)
    ks = lvl.where(kir).ffill(limit=V["retest_bakis"]); tol = V["yakin_atr"] * atr(df, V["atr_n"])
    if yon == 1:
        sig = (df.low <= ks + tol) & (df.close > ks) & ~kir
    else:
        sig = (df.high >= ks - tol) & (df.close < ks) & ~kir
    return bl(sig), ks


def rol(df, lvls, yon, mum=False):
    """Birden çok seviyenin (S/R, trend çizgisi) kırılım+retest sinyali ve kırılım seviyesi."""
    sig = pd.Series(False, index=df.index); ks = pd.Series(np.nan, index=df.index)
    for lv in lvls:
        s_, k_ = rtl(df, lv, yon)
        ks = k_.where(s_, ks); sig = sig | s_
    if mum:
        sig = sig & ((df.close > df.open) if yon == 1 else (df.close < df.open))
    return bl(sig), ks


def sahte_dict(df, k=None, su=None, sa=None, hed_l=None, hed_s=None, stop=True):
    sr = destek_direnc_seviyeleri(df)
    su = sr.direnc if su is None else su; sa = sr.destek if sa is None else sa
    short = bl(sahte_kirilim(df, su, 1, k)); long = bl(sahte_kirilim(df, sa, -1, k))
    n = (k or V["sahte_k"]) + 1
    lc = stp_cikis(df, long, df.low.rolling(n).min(), 1) if stop else pd.Series(False, index=df.index)
    sc = stp_cikis(df, short, df.high.rolling(n).max(), -1) if stop else pd.Series(False, index=df.index)
    if hed_l is not None: lc = lc | hed_cikis(df, long, hed_l, 1)
    if hed_s is not None: sc = sc | hed_cikis(df, short, hed_s, -1)
    return {"long_giris": long, "short_giris": short, "long_cikis": lc, "short_cikis": sc}


def fib_gir(df, alt=0.382, ust=0.618, mum=True, trend=True):
    fb = fib_bolgesinde(df, alt, ust); fs = fib_seviyeleri(df)
    L = fb == 1; S = fb == -1
    if mum:
        L = L & don_boga(df); S = S & don_ayi(df)
    if trend:
        tr = trend_yonu(df); L = L & (tr == 1); S = S & (tr == -1)
    return bl(L), bl(S), fs


def iki_yon(df, fn):
    """fn(d) -> (long sinyal, long stop seviyesi); aynası short."""
    l, ls = fn(df); s, ss = fn(_ayna(df))
    return bl(l), bl(s), ls, -ss


def eq_sup(df):
    ed = esit_tepe_dip(df); ls = likidite_supurme(df)
    return (bl((ls == 1) & ed.dip.shift(1, fill_value=False)), bl((ls == -1) & ed.tepe.shift(1, fill_value=False)))


def tc_yon(d):
    tc = trend_cizgisi(d)
    return (tc.alt_egim > 0).astype(int) - (tc.ust_egim < 0).astype(int)


def bar_uc_kirilim(df):
    """Trend çizgisi kırılımı, KAPANIŞ yerine bar uç noktasıyla (çizgi tamamen karşı tarafta)."""
    tc = trend_cizgisi(df)
    up = kirilim(df.assign(close=df.low), tc.ust, 1, tc.ust_egim) & (tc.ust_egim < 0)
    dn = kirilim(df.assign(close=df.high), tc.alt, -1, tc.alt_egim) & (tc.alt_egim > 0)
    return bl(up), bl(dn)


def _kisa(df): return "kart kısa zaman dilimi (testte 4h/1d'de koşar)"


# ================================================================== 3.1
@kayit("3.1", "RSI eşikleri kartta yok → varsayılan rsi_alt=30/rsi_ust=70, RSI(14); yatay S/R = destek_direnc_seviyeleri; bölge = seviyeye_yakin (yakin_atr=0.5)")
def s(df):
    r = rsi(df.close, V["rsi_n"]); sr = destek_direnc_seviyeleri(df)
    return {"long_giris": bl((r <= V["rsi_alt"]) & seviyeye_yakin(df, sr.destek)),
            "short_giris": bl((r >= V["rsi_ust"]) & seviyeye_yakin(df, sr.direnc))}


@kayit("3.2", "uyumsuzluk=divergence(rsi); 'eşlik eden' mum = çekiç/yutan (ortak); eşlik penceresi kartta yok → varsayılan pivot_n+1 bar; iki yön simetrik")
def s(df):
    dv = divergence(df, "rsi"); w = V["pivot_n"] + 1
    return {"long_giris": son(dv.boga, w) & son(don_boga(df), w) & don_boga(df),
            "short_giris": son(dv.ayi, w) & son(don_ayi(df), w) & don_ayi(df)}


@kayit("3.6", "RSI(14) üzerinde trend_cizgisi (RSI sahte OHLC'ye uygulandı); düşen çizgi yukarı kırılır + trend_yonu==1 → long, yükselen çizgi aşağı + trend_yonu==-1 → short; çok TF teyidi kartta kural yok → uygulanmadı")
def s(df):
    up, dn = osc_kir(df, rsi(df.close, V["rsi_n"])); tr = trend_yonu(df)
    return {"long_giris": up & (tr == 1), "short_giris": dn & (tr == -1)}


@kayit("4.2", "belirgin boşluk kartta yok → ortak bosluk() tanımı; kart iki seçenek (dolum / sıçrama) veriyor → dolum yönü seçildi (gap yukarı=short, aşağı=long), çıkış = önceki kapanışın dolması; yalnız kapanışta henüz dolmamış boşluk")
def s(df):
    g = bosluk(df); sev = df.close.shift(1).where(g != 0).ffill()
    return {"long_giris": bl((g == -1) & (df.close < sev)), "short_giris": bl((g == 1) & (df.close > sev)),
            "long_cikis": bl(df.close >= sev), "short_cikis": bl(df.close <= sev)}


@kayit("4.3", "kanal=kanal(); kanal üst çizgisi yukarı kırılıp retest → long, alt çizgi aşağı kırılıp retest → short (eski sınır yeni destek/direnç = retest tanımı); iki yön simetrik; kart kısa zaman dilimi")
def s(df):
    k = kanal(df)
    return {"long_giris": rol(df, [k.ust], 1)[0], "short_giris": rol(df, [k.alt], -1)[0]}


def _tc_rol(df):
    tc, yuk, dus = cizgiler(df)
    return rol(df, [dus], 1)[0], rol(df, [yuk], -1)[0]


@kayit("7.0", "trend_cizgisi: yükselen çizgi (alt, eğim>0) aşağı kırılıp retest → short; düşen çizgi (ust, eğim<0) yukarı kırılıp retest → long (simetrik); retest=ortak_b.retest")
def s(df):
    l, sh = _tc_rol(df); return {"long_giris": l, "short_giris": sh}


@kayit("7.2", "DeMark çizgisi = trend_cizgisi (son iki onaylı pivot); kırılım + retest = ortak_b.retest; iki yön simetrik")
def s(df):
    l, sh = _tc_rol(df); return {"long_giris": l, "short_giris": sh}


@kayit("7.4", "trend_cizgisi kırılım+retest (7.0 ile aynı); " + _kisa(None))
def s(df):
    l, sh = _tc_rol(df); return {"long_giris": l, "short_giris": sh}


@kayit("8.0", "kartta eşik 10/90; EMA'lar ma_kisa=20 ve ma_uzun=50 (kartta periyot yok → varsayılan); EMA serisine stoch(14,3) uygulandı; 'birden fazla zaman dilimi' = kendi TF + ust_tf (1d→hafta, 4h→gün); hepsi 90 üstü → short, 10 altı → long (aksi yön)")
def s(df):
    e1 = ema(df.close, V["ma_kisa"]); e2 = ema(df.close, V["ma_uzun"]); kr = ust_kural(df)
    ks = [stoch(osc_df(e, df), V["sto_k"], V["sto_d"])[0] for e in (e1, e2)]
    ks += [ust_tf(k, df, kr) for k in ks[:2]]
    ust = pd.concat(ks, axis=1).min(axis=1); alt = pd.concat(ks, axis=1).max(axis=1)
    return {"long_giris": bl(alt <= 10), "short_giris": bl(ust >= 90)}


@kayit("13.5", "kırılım+retest ek onayı: kırılım=en yakın S/R, retest=ortak_b.retest; iki yön simetrik")
def s(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": rol(df, [sr.direnc], 1)[0], "short_giris": rol(df, [sr.destek], -1)[0]}


@kayit("14.0", "kartta sayılar: Fibonacci 13/21/34, Lucas 11/18/29; önemli zirve/dip = zigzag son pivotu; pivotun üstünden geçen bar sayısı bu kümede ise dönüş yönünde giriş (tepeden sonra long, dipten sonra short); onay koşulu kartta yok")
def s(df):
    z = zigzag(df); gecen = pd.Series(np.arange(len(df), dtype=float), index=df.index) - z.i1
    hit = gecen.isin([13, 21, 34, 11, 18, 29])
    return {"long_giris": bl(hit & (z.yon == 1)), "short_giris": bl(hit & (z.yon == -1))}


@kayit("14.4", "bölge kartta %50-61.8; trend yönünde mum dönüşü = çekiç/boğa yutan (short: kayan yıldız/ayı yutan) + trend_yonu; 'güçlü ilk impuls' için ek filtre kartta yok; iki yön simetrik")
def s(df):
    l, sh, fs = fib_gir(df, 0.5, 0.618)
    return {"long_giris": l, "short_giris": sh}


kod("15.1", "çoklu varlık (M)")


@kayit("15.4", "sahte_kirilim (en yakın S/R, sahte_k=3 varsayılan): yukarı kırılım başarısız → short, aşağı → long; stop = kırılım penceresinin ucu; " + _kisa(None))
def s(df):
    return sahte_dict(df)


@kayit("17.2", "pivot seviyeleri = onceki_seviyeler(D) S1/S2 (long) ve R1/R2 (short), 'yakın'=yakin_atr 0.5 ATR; range kenarı = range_kenari(); iki bağımsız kriter birlikte; merkez pivot P kullanılmadı")
def s(df):
    ol = onceki_seviyeler(df, "D"); rk = range_kenari(df)
    dst = seviyeye_yakin(df, ol.S1) | seviyeye_yakin(df, ol.S2); dir_ = seviyeye_yakin(df, ol.R1) | seviyeye_yakin(df, ol.R2)
    return {"long_giris": bl((rk == 1) & dst), "short_giris": bl((rk == -1) & dir_)}


@kayit("25.0", "range=range_tespit (20 bar, 5 ATR, ADX<25 varsayılan); alt kenar → long, üst kenar → short (range_kenari); " + _kisa(None))
def s(df):
    rk = range_kenari(df); return {"long_giris": rk == 1, "short_giris": rk == -1}


@kayit("26.0", "trend çizgisi yönü = yükselen(+1)/düşen(-1) çizgi; kendi TF + iki üst TF (4h→gün,hafta; 1d→hafta,ay) htf_uygula; üçü aynı yöndeyse uyumun ilk barında giriş (yönde); " + _kisa(None))
def s(df):
    pers = ["D", "W"] if adim(df) < pd.Timedelta("1D") else ["W", "M"]
    a = tc_yon(df); b = htf_uygula(df, pers[0], tc_yon); c = htf_uygula(df, pers[1], tc_yon)
    return {"long_giris": ilk((a == 1) & (b == 1) & (c == 1)), "short_giris": ilk((a == -1) & (b == -1) & (c == -1))}


@kayit("27.1", "zayıf yükseliş = alçalan tepe (tepe1<tepe2), yeni düşük = kapanışın son onaylı pivot dibi aşağı kırması; yalnız short (ayı geçişi)")
def s(df):
    p = son_pivotlar(df)
    return {"short_giris": bl(kirilim(df, p.dip1, -1) & (p.tepe1 < p.tepe2))}


@kayit("32.0", "ters_bas_omuz sinyal (boyun yukarı kırılımı) → long; yalnız long; stop/hedef kartta yok → varsayılan")
def s(df):
    return {"long_giris": bl(ters_bas_omuz(df).sinyal)}


@kayit("32.1", "baş-omuz short (boyun-(baş-boyun) hedef), çift dip long (boyun+(boyun-dip)); kartın hedef formülü = formasyonun hedef kolonu; hedefte tam çıkış (kart 'kısmi kapama' diyor, motor kısmi desteklemiyor)")
def s(df):
    hs = bas_omuz(df); cd = cift_dip(df)
    return {"short_giris": bl(hs.sinyal), "long_giris": bl(cd.sinyal),
            "short_cikis": hed_cikis(df, bl(hs.sinyal), hs.hedef, -1), "long_cikis": hed_cikis(df, bl(cd.sinyal), cd.hedef, 1)}


@kayit("32.4", "çift dip formasyonu (cift_dip) kuruldu = ikinci dip onaylanmış → boyun kırılımını beklemeden ilk barda long; stop = ikinci dibin altında kapanış")
def s(df):
    cd = cift_dip(df); sig = ilk(cd.olusum); d2 = zigzag(df).p1
    return {"long_giris": sig, "long_cikis": stp_cikis(df, sig, d2, 1)}


@kayit("32.5", "baş-omuz/ters baş-omuz/çift tepe/çift dip boyun kırılımı (formasyon yönünde); '3 mumdan kısa değil' = cift_min_bar≥10 ve zigzag koşulları zaten sağlar; " + _kisa(None))
def s(df):
    return {"long_giris": bl(ters_bas_omuz(df).sinyal | cift_dip(df).sinyal), "short_giris": bl(bas_omuz(df).sinyal | cift_tepe(df).sinyal)}


@kayit("33.1", "trend = swing_yapisi (HH/HL=+1); sert ters hareketin sahte kırılımı (sahte_kirilim, en yakın S/R, 3 bar) → trend yönünde giriş; kart 'ters girilerek yakalamak' diyor, V-sahte dibin geri alınmasında trend yönü alındı (yorum)")
def s(df):
    sr = destek_direnc_seviyeleri(df); sy = swing_yapisi(df)
    return {"long_giris": bl((sy == 1) & sahte_kirilim(df, sr.destek, -1)), "short_giris": bl((sy == -1) & sahte_kirilim(df, sr.direnc, 1))}


@kayit("33.2", "trend=trend_yonu, yeni tepe/dip = donchian(kanal_n=20) ihlali, boşluk=bosluk(); teyit (pivot) kartta tanımsız → uygulanmadı; trend yönünde boşluk → giriş; kart 1d")
def s(df):
    g = bosluk(df); tr = trend_yonu(df); dh, dl = donchian(df, V["kanal_n"])
    return {"long_giris": bl((g == 1) & (tr == 1) & (df.high > dh)), "short_giris": bl((g == -1) & (tr == -1) & (df.low < dl))}


@kayit("33.3", "güçlü trend = bir önceki barda trend_yonu; trend yukarıyken aşağı boşluk → short, trend aşağıyken yukarı boşluk → long")
def s(df):
    g = bosluk(df); tr = trend_yonu(df).shift(1)
    return {"long_giris": bl((tr == -1) & (g == 1)), "short_giris": bl((tr == 1) & (g == -1))}


kod("33.4", "tanımsız kavram: Gatekeeper (kitap tanımı yok; zaman+fiyat Fibonacci ölçüsü kartta verilmemiş)")


@kayit("33.5", "ilk itki = itki_mumu (önceki bar trend_yonu aynı yönde değil); kısa geri çekilme = fib_bolgesinde(0.382-0.618) aynı yönde; itki penceresi=formasyon_bekleme(20) varsayılan; iki yön simetrik")
def s(df):
    it = itki_mumu(df); tr = trend_yonu(df).shift(1); fb = fib_bolgesinde(df)
    return {"long_giris": bl(son((it == 1) & (tr != 1)) & (fb == 1)), "short_giris": bl(son((it == -1) & (tr != -1)) & (fb == -1))}


@kayit("34.3", "uzaklık eşiği kartta yok → atr_kat×ATR (2); VWAP=vwap_roll(20); geri çekilme=geri_cekilme() (ABC benzeri); trend=trend_yonu; " + _kisa(None))
def s(df):
    vw = vwap_roll(df); uz = V["atr_kat"] * atr(df, V["atr_n"]); tr = trend_yonu(df); gc = geri_cekilme(df)
    return {"long_giris": bl((tr == 1) & (gc == 1) & ((df.close - vw) >= uz)), "short_giris": bl((tr == -1) & (gc == -1) & ((vw - df.close) >= uz))}


kod("38.0", "filtre: giriş yok (trend sınıflandırması; kartta giriş koşulu yok)")


@kayit("38.1", "sabit bölge = son onaylı pivot tepe/dip; kırılım + retest (ortak_b.retest) bölge testi anında giriş; iki yön simetrik")
def s(df):
    p = son_pivotlar(df)
    return {"long_giris": rol(df, [p.tepe1], 1)[0], "short_giris": rol(df, [p.dip1], -1)[0]}


@kayit("39.0", "order_block() bölgesine değme → yönde giriş (boğa OB long, ayı OB short); 'reddetme' ek koşulu kartta tanımsız; kart OB tanımını vermiyor → ortak_b tanımı")
def s(df):
    ob = order_block(df)
    return {"long_giris": bolgede(df, ob.boga_alt, ob.boga_ust), "short_giris": bolgede(df, ob.ayi_alt, ob.ayi_ust)}


@kayit("41.0", "yatay direnç=en yakın S/R; kırılım+retest(ortak_b)+yükseliş mumu (close>open); stop=son pivot dip altında kapanış; hedef 1:2-1:3 → alt uç 2R alındı; yalnız long")
def s(df):
    sr = destek_direnc_seviyeleri(df); p = son_pivotlar(df)
    sig = rol(df, [sr.direnc], 1, mum=True)[0]
    return {"long_giris": sig, "long_cikis": r_cikis(df, sig, p.dip1, 2.0, 1)}


@kayit("41.1", "boyun=cift_dip/cift_tepe boyun çizgisi; boyun kırılımı sonrası retest(ortak_b) + onay mumu (long: close>open, short: close<open); kart iki yönü kapsıyor")
def s(df):
    cd = cift_dip(df); ct = cift_tepe(df)
    return {"long_giris": rol(df, [cd.boyun], 1, mum=True)[0], "short_giris": rol(df, [ct.boyun], -1, mum=True)[0]}


@kayit("41.2", "simetrik üçgen=ucgen().simetrik; yukarı kırılım (kapanış) sonrası retest tanımı + yükseliş mumu; kart yalnız yukarı kırılımı anlatıyor → yalnız long")
def s(df):
    u = ucgen(df); kir = (u.kirilim == 1) & u.simetrik.shift(1, fill_value=False)
    sig, _ = rtk(df, kir, u.ust.shift(1), 1)
    return {"long_giris": sig & (df.close > df.open)}


kod("41.3", "saat penceresi (Z)")
kod("41.5", "saat penceresi (Z)")
kod("44.0", "filtre: giriş yok (kâr hedefi/çıkış kuralı)")


@kayit("49.1", "sahte_kirilim (en yakın S/R, 3 bar): yukarı kırılım başarısız → short, aşağı → long; stop = sahte kırılım ucu (son sahte_k+1 bar ekstremi, kapanış bazlı); " + _kisa(None))
def s(df):
    return sahte_dict(df)


@kayit("49.2", "Ross hook = geri çekilme dibinin/tepesinin kapanışla kırılması = yapi_kirilimi().choch (trend değişimi); long=+1, short=-1")
def s(df):
    c = choch(df); return {"long_giris": c == 1, "short_giris": c == -1}


@kayit("63.0", "trend çizgisi (düşen/yükselen) kırılımı: kapanış yerine bar tamamen çizginin ötesinde (low>çizgi / high<çizgi); düşen çizgi yukarı kırılırsa long, yükselen çizgi aşağı kırılırsa short; kapanış karşılaştırması ayrı strateji")
def s(df):
    up, dn = bar_uc_kirilim(df); return {"long_giris": up, "short_giris": dn}


@kayit("63.3", "yükselen kanal (kanal().yon=+1) alt çizgisi aşağı kırılırsa → short (yükseliş bitti); düşen kanalın üst çizgisi yukarı kırılırsa → long (simetrik); eğimsiz kanal yok")
def s(df):
    k = kanal(df); y = k.yon.shift(1)
    return {"short_giris": bl((y == 1) & kirilim(df, k.alt, -1)), "long_giris": bl((y == -1) & kirilim(df, k.ust, 1))}


@kayit("63.4", "63.0'daki bar-ucu trend çizgisi kırılımı; hedef = en yakın direnç(long)/destek(short) (sinyal anında sabitlenir); " + _kisa(None))
def s(df):
    up, dn = bar_uc_kirilim(df); sr = destek_direnc_seviyeleri(df)
    return {"long_giris": up, "short_giris": dn, "long_cikis": hed_cikis(df, up, sr.direnc, 1), "short_cikis": hed_cikis(df, dn, sr.destek, -1)}


kod("64.0", "saat penceresi (Z)")
kod("64.1", "saat penceresi (Z)")


@kayit("66.0", "bölge kartta %38.2-61.8; trend=trend_yonu; mum dönüşü=çekiç/boğa yutan (short: kayan yıldız/ayı yutan); stop = bölgenin dışı (g618 ötesi kapanış), hedef = önceki swing (bacak ucu); iki yön simetrik")
def s(df):
    l, sh, fs = fib_gir(df)
    return {"long_giris": l, "short_giris": sh,
            "long_cikis": stp_cikis(df, l, fs.g618, 1) | hed_cikis(df, l, fs.uc, 1),
            "short_cikis": stp_cikis(df, sh, fs.g618, -1) | hed_cikis(df, sh, fs.uc, -1)}


@kayit("66.3", "66.0 giriş koşulu (fib 0.382-0.618 + trend + mum); 'kısa stop/hızlı kâr' sayısı kartta yok → varsayılan çıkış; " + _kisa(None))
def s(df):
    l, sh, fs = fib_gir(df); return {"long_giris": l, "short_giris": sh}


kod("68.5", "çoklu varlık (M)")


@kayit("71.1", "fiyat-hacim ayrışması = divergence(df, hacim serisi): fiyat yeni dip/tepe + hacim önceki pivotuna göre düşük; boga → long adayı, ayi → short adayı (ters yön)")
def s(df):
    dv = divergence(df, df.volume); return {"long_giris": dv.boga, "short_giris": dv.ayi}


@kayit("74.2", "eşit tepe/dip = esit_tepe_dip (0.25 ATR); fiyat seviyeyi alıp geri dönerse = likidite_supurme; eşit dipler süpürülürse long, eşit tepeler süpürülürse short")
def s(df):
    l, sh = eq_sup(df); return {"long_giris": l, "short_giris": sh}


kod("74.4", "filtre: giriş yok (HTF yapı uyumu filtresi)")


@kayit("74.5", "BOS (yapi_kirilimi.bos) sonrası kırılan pivot seviyesine retest(ortak_b tanımı); iki yön simetrik")
def s(df):
    yk = yapi_kirilimi(df); p = son_pivotlar(df)
    return {"long_giris": rtk(df, yk.bos == 1, p.tepe1.shift(1), 1)[0], "short_giris": rtk(df, yk.bos == -1, p.dip1.shift(1), -1)[0]}


@kayit("74.6", "önceki swing = son onaylı pivot tepe/dip; sahte_kirilim (3 bar) veya aynı mumda süpürme geri kapanışı (likidite_supurme); stop kırılım ucu")
def s(df):
    p = son_pivotlar(df); d = sahte_dict(df, su=p.tepe1, sa=p.dip1); ls = likidite_supurme(df)
    d["long_giris"] = d["long_giris"] | (ls == 1); d["short_giris"] = d["short_giris"] | (ls == -1)
    return d


@kayit("75.0", "bölge=fib_bolgesinde 0.382-0.618 (kart 'örn. Fib'); ıraksama=divergence(MACD histogramı) (pivot_n+1 bar pencere); yalnız ana trend (trend_yonu) yönünde: long=boğa ıraksama, short=ayı ıraksama")
def s(df):
    h = macd(df.close, *V["macd"])[2]; dv = divergence(df, h); fb = fib_bolgesinde(df); tr = trend_yonu(df); w = V["pivot_n"] + 1
    return {"long_giris": bl(son(dv.boga, w) & son(fb == 1, w) & (tr == 1)), "short_giris": bl(son(dv.ayi, w) & son(fb == -1, w) & (tr == -1))}


@kayit("75.2", "ikinci bacakta histogram zayıflaması = divergence(MACD hist) (boğa/ayı); düzeltme = trend_yonu yönünde; dönüş mumu=çekiç/yutan; 'aynı bölge' ayrıca kodlanmadı (ıraksama iki pivotu zaten karşılaştırır)")
def s(df):
    h = macd(df.close, *V["macd"])[2]; dv = divergence(df, h); tr = trend_yonu(df); w = V["pivot_n"] + 1
    return {"long_giris": bl(son(dv.boga, w) & don_boga(df) & (tr == 1)), "short_giris": bl(son(dv.ayi, w) & don_ayi(df) & (tr == -1))}


@kayit("75.3", "MACD(12,26,9) histogram ıraksaması (divergence): boğa → long, ayı → short; " + _kisa(None))
def s(df):
    dv = divergence(df, macd(df.close, *V["macd"])[2]); return {"long_giris": dv.boga, "short_giris": dv.ayi}


@kayit("78.0", "eşit dip/tepe süpürmesi (esit_tepe_dip tol 0.25 ATR + likidite_supurme: fitille geçip içeride kapanış); 'son N mum' = pivot tabanlı; eşit dip → long, eşit tepe → short")
def s(df):
    l, sh = eq_sup(df); return {"long_giris": l, "short_giris": sh}


@kayit("78.1", "dokunuş≥3: son iki pivottan geçen çizgiye 3. pivotun yakin_atr×ATR içinde değmesi; çizgi kırılıp 2 bar içinde geri alınırsa (sahte_kirilim k=2) çizginin yönünde giriş: yükselen çizgi → long, düşen çizgi → short")
def s(df):
    tc = trend_cizgisi(df); a3, u3 = dokunus3(df)
    return {"long_giris": bl(sahte_kirilim(df, tc.alt.where((tc.alt_egim > 0) & a3), -1, 2)),
            "short_giris": bl(sahte_kirilim(df, tc.ust.where((tc.ust_egim < 0) & u3), 1, 2))}


kod("78.3", "filtre: giriş yok (kısmi kapama hedefi)")


@kayit("78.4", "eşit tepe/dip süpürmesi (78.0) yalnız üst TF yönünde (htf_uygula trend_yonu; 4h→gün, 1d→hafta); komisyon filtresi kartta sayısız; " + _kisa(None))
def s(df):
    l, sh = eq_sup(df); ut = ust_trend(df)
    return {"long_giris": l & (ut == 1), "short_giris": sh & (ut == -1)}


@kayit("81.0", "bar-ucu trend çizgisi kırılımı (63.0 ile aynı kural): düşen çizgi yukarı kırılırsa long, yükselen aşağı kırılırsa short")
def s(df):
    up, dn = bar_uc_kirilim(df); return {"long_giris": up, "short_giris": dn}


@kayit("81.1", "kanal=kanal(); orta çizgiye yakın (yakin_atr) fiyat tepkisi; yön kartta yok → kanal yönünde (yükselen kanal long, düşen short)")
def s(df):
    k = kanal(df); y = seviyeye_yakin(df, k.orta)
    return {"long_giris": bl((k.yon == 1) & y), "short_giris": bl((k.yon == -1) & y)}


@kayit("81.2", "tepelerden çizilen (düşen) kanalın paralel alt çizgisine (kanal().alt, yon=-1) ilk dokunuş → long; kart yalnız bu yönü anlatıyor")
def s(df):
    k = kanal(df)
    return {"long_giris": ilk((k.yon == -1) & seviyeye_yakin(df, k.alt))}


@kayit("81.3", "81.0 bar-ucu kırılım kuralı; paralel kanal kısmı kartta kural vermiyor → yalnız trend çizgisi; " + _kisa(None))
def s(df):
    up, dn = bar_uc_kirilim(df); return {"long_giris": up, "short_giris": dn}


kod("91.2", "filtre: giriş yok (Fibonacci bölge filtresi, kendi giriş kuralı yok)")


@kayit("91.3", "yatay (en yakın S/R) ve diyagonal (trend_cizgisi) kırılım + retest (ortak_b tanımı, pencere retest_bakis=20); iki yön")
def s(df):
    sr = destek_direnc_seviyeleri(df); tc, yuk, dus = cizgiler(df)
    return {"long_giris": rol(df, [sr.direnc, dus], 1)[0], "short_giris": rol(df, [sr.destek, yuk], -1)[0]}


@kayit("91.4", "ucgen()/kama() kırılımı (kapanış) + hacim_teyidi veya itki mumu (hacim/volatilite artışı); 'kesişim noktasından uzak' kartta sayısız → uygulanmadı; yön = kırılım yönü")
def s(df):
    u = ucgen(df); k = kama(df); hv = hacim_teyidi(df); it = itki_mumu(df)
    return {"long_giris": bl(((u.kirilim == 1) | (k.kirilim == 1)) & (hv | (it == 1))), "short_giris": bl(((u.kirilim == -1) | (k.kirilim == -1)) & (hv | (it == -1)))}


@kayit("91.5", "harmonik() Gartley/Yarasa/Kelebek/Yengeç (tol %8 varsayılan), D onaylanınca ters yönde giriş (boğa D → long); ABCD hariç")
def s(df):
    h = harmonik(df)[["gartley", "yarasa", "kelebek", "yengec"]]
    return {"long_giris": (h > 0).any(axis=1), "short_giris": (h < 0).any(axis=1)}


@kayit("93.1", "fib_fan() çizgilerinden (38.2/50/61.8) biri kapanışla kırıldıktan sonra bir sonraki barda da kapanış karşı tarafta (2 ardışık kapanış); iki yön; eğimli çizgide kırılım eğimsiz seviye karşılaştırması")
def s(df):
    fan = fib_fan(df); L = pd.Series(False, index=df.index); S = L.copy()
    for c in fan.columns:
        ln = fan[c]
        L = L | (kirilim(df, ln, 1).shift(1, fill_value=False) & (df.close > ln))
        S = S | (kirilim(df, ln, -1).shift(1, fill_value=False) & (df.close < ln))
    return {"long_giris": bl(L), "short_giris": bl(S)}


@kayit("94.0", "tünel=range_tespit (20 bar, 5 ATR, ADX<25); kapanışla çıkış yönünde giriş, hedef = tünel genişliği (kırılım seviyesinden); " + _kisa(None))
def s(df):
    r = range_tespit(df); w = r.ust - r.alt
    l = bl(r.aktif & (df.close > r.ust)); sh = bl(r.aktif & (df.close < r.alt))
    return {"long_giris": l, "short_giris": sh, "long_cikis": hed_cikis(df, l, r.ust + w, 1), "short_cikis": hed_cikis(df, sh, r.alt - w, -1)}


@kayit("94.1", "1-2-3 = donus_123 (kapanış 2. noktayı kırar); MACD(12,26,9): MACD çizgisi sinyal çizgisinin yönünde; hedef = 2-3 mesafesinin kırılımdan yansıması (p2±|p1-p2| zigzag)")
def s(df):
    d = donus_123(df); m, sg, _ = macd(df.close, *V["macd"]); z = zigzag(df); hd = z.p2 + (z.p2 - z.p1)
    l = bl((d == 1) & (m > sg)); sh = bl((d == -1) & (m < sg))
    return {"long_giris": l, "short_giris": sh, "long_cikis": hed_cikis(df, l, hd, 1), "short_cikis": hed_cikis(df, sh, hd, -1)}


kod("95.0", "filtre: giriş yok (trend çizgisi geçerlilik filtresi)")


@kayit("96.2", "uyarı=choch (ters yönde ilk kırılım), onay=bir sonraki kırılımın (bos) aynı yönde gelmesi; giriş ONAY barında (kart uyarı/onay ayrımı yapıyor, onay seçildi); long=yukarı, short=aşağı")
def s(df):
    yk = yapi_kirilimi(df); ev = (yk.bos != 0) | (yk.choch != 0)
    onceki_choch = (yk.choch != 0).where(ev).ffill().shift(1).fillna(False).astype(bool)
    return {"long_giris": bl((yk.bos == 1) & onceki_choch), "short_giris": bl((yk.bos == -1) & onceki_choch)}


kod("96.4", "filtre: giriş yok (dalga yönü filtresi)")


@kayit("96.5", "üst TF yönü = htf_uygula(trend_yonu) (4h→gün, 1d→hafta); alt TF dalga kırılımı = yapi_kirilimi (bos veya choch) yalnız üst yönde; " + _kisa(None))
def s(df):
    yk = yapi_kirilimi(df); ut = ust_trend(df)
    return {"long_giris": bl(((yk.bos == 1) | (yk.choch == 1)) & (ut == 1)), "short_giris": bl(((yk.bos == -1) | (yk.choch == -1)) & (ut == -1))}


@kayit("97.2", "son HL (HH/HL yapısında son pivot dip) kapanışla kırılır (choch=-1) ve sonrasında yeni LH pivotu oluşur → short; aynası long; giriş LH/HL pivotunun onaylandığı ilk bar")
def s(df):
    p = son_pivotlar(df); yk = yapi_kirilimi(df); ix = pd.Series(np.arange(len(df), dtype=float), index=df.index)
    ib_s = ix.where(yk.choch == -1).ffill(); ib_l = ix.where(yk.choch == 1).ffill()
    return {"short_giris": ilk((p.tepe1_i > ib_s) & (p.tepe1 < p.tepe2)), "long_giris": ilk((p.dip1_i > ib_l) & (p.dip1 > p.dip2))}


@kayit("98.2", "yükselen trend çizgisi (trend_cizgisi.alt, eğim>0) yakını + dönüş mumu (çekiç/boğa yutan) → long; stop = çizginin altında kapanış; kart yalnız yükselen çizgi")
def s(df):
    tc = trend_cizgisi(df); sig = bl((tc.alt_egim > 0) & seviyeye_yakin(df, tc.alt) & don_boga(df))
    return {"long_giris": sig, "long_cikis": bl(df.close < tc.alt)}


@kayit("100.0", "gövde kapanışı = ortak_b kırılım tanımı (kapanışla kırılım; fitil sayılmaz) → yapı kırılımı (bos veya choch), yönde giriş; fitil/gövde karşılaştırması ayrı etiket kartta var, burada yalnız gövde")
def s(df):
    yk = yapi_kirilimi(df)
    return {"long_giris": (yk.bos == 1) | (yk.choch == 1), "short_giris": (yk.bos == -1) | (yk.choch == -1)}


@kayit("100.1", "dürtü = itki_mumu (pencere formasyon_bekleme=20); dürtünün kökeni = order_block bölgesi; bölgeye geri çekilme ve bölge kırılmamış (OB geçersizleşmemiş) → giriş")
def s(df):
    ob = order_block(df); it = itki_mumu(df)
    return {"long_giris": bl(bolgede(df, ob.boga_alt, ob.boga_ust) & son(it == 1)), "short_giris": bl(bolgede(df, ob.ayi_alt, ob.ayi_ust) & son(it == -1))}


@kayit("100.2", "likidite avı = likidite_supurme; ardından yapı kırılımı (bos/choch) ve dürtü (itki_mumu) aynı yönde, hepsi formasyon_bekleme=20 pencerede; giriş kırılım barında")
def s(df):
    ls = likidite_supurme(df); yk = yapi_kirilimi(df); it = itki_mumu(df)
    return {"long_giris": bl(son(ls == 1) & ((yk.bos == 1) | (yk.choch == 1)) & son(it == 1)),
            "short_giris": bl(son(ls == -1) & ((yk.bos == -1) | (yk.choch == -1)) & son(it == -1))}


@kayit("100.3", "order_block() (dürtüden önceki son karşıt mum, ortak_b tanımı [low,high]); bölgeye dönüşte yönde giriş")
def s(df):
    ob = order_block(df)
    return {"long_giris": bolgede(df, ob.boga_alt, ob.boga_ust), "short_giris": bolgede(df, ob.ayi_alt, ob.ayi_ust)}


def _htf_sr_sicrama(df):
    h = htf_uygula(df, ust_per(df), destek_direnc_seviyeleri)
    pb = (pin_bar(df) == 1) | don_boga(df); pa = (pin_bar(df) == -1) | don_ayi(df)
    return {"long_giris": bl(seviyeye_yakin(df, h.destek) & pb), "short_giris": bl(seviyeye_yakin(df, h.direnc) & pa)}


@kayit("101.0", "üst TF S/R = htf_uygula(destek_direnc_seviyeleri) (4h→günlük, 1d→haftalık); sıçrama mumu = pin_bar/çekiç/yutan; iki yön")
def s(df):
    return _htf_sr_sicrama(df)


@kayit("101.2", "range=range_tespit; alt kenar long / üst kenar short (range_kenari); hedef = karşı kenar, stop = alınan kenarın dışında kapanış; orta bantta kısmi kapama motorda yok")
def s(df):
    r = range_tespit(df); rk = range_kenari(df); l = rk == 1; sh = rk == -1
    return {"long_giris": l, "short_giris": sh,
            "long_cikis": hed_cikis(df, l, r.ust, 1) | stp_cikis(df, l, r.alt, 1),
            "short_cikis": hed_cikis(df, sh, r.alt, -1) | stp_cikis(df, sh, r.ust, -1)}


@kayit("101.3", "sahte_kirilim (en yakın S/R, 3 bar) → seviyenin ters yönünde giriş; stop = sahte kırılımın ucu")
def s(df):
    return sahte_dict(df)


@kayit("101.4", "kanal=kanal(); trend yönünde alt/üst bant sıçraması: yükselen kanalda alt banda yakın + boğa mumu → long, düşen kanalda üst banda yakın + ayı mumu → short; kanal ortası kısmi kâr motorda yok")
def s(df):
    k = kanal(df)
    return {"long_giris": bl((k.yon == 1) & seviyeye_yakin(df, k.alt) & don_boga(df)), "short_giris": bl((k.yon == -1) & seviyeye_yakin(df, k.ust) & don_ayi(df))}


@kayit("101.5", "kama() aktifken alt kenara yakın + boğa mumu (close>open) → long, üst kenara yakın + ayı mumu → short; kama kırılımı (kama.kirilim) ters yönde çıkış")
def s(df):
    k = kama(df); akt = k.yukselen | k.dusen
    return {"long_giris": bl(akt & seviyeye_yakin(df, k.alt) & (df.close > df.open)), "short_giris": bl(akt & seviyeye_yakin(df, k.ust) & (df.close < df.open)),
            "long_cikis": k.kirilim == -1, "short_cikis": k.kirilim == 1}


@kayit("103.0", "ATR kesri kartta yok → varsayılan yakin_atr=0.5 ATR tampon; düşen çizgi yukarı kapanışla kırılırsa long, yükselen çizgi aşağı kırılırsa short")
def s(df):
    tc = trend_cizgisi(df); t = V["yakin_atr"]
    return {"long_giris": bl(kirilim(df, tc.ust, 1, tc.ust_egim, t) & (tc.ust_egim < 0)), "short_giris": bl(kirilim(df, tc.alt, -1, tc.alt_egim, t) & (tc.alt_egim > 0))}


@kayit("103.5", "trend çizgisine yakın (yakin_atr) + dönüş mumu (çekiç/yutan) → çizgi yönünde giriş (yükselen çizgi long, düşen short); hedef = önceki salınım (son pivot tepe/dip); " + _kisa(None))
def s(df):
    tc = trend_cizgisi(df); p = son_pivotlar(df)
    l = bl((tc.alt_egim > 0) & seviyeye_yakin(df, tc.alt) & don_boga(df)); sh = bl((tc.ust_egim < 0) & seviyeye_yakin(df, tc.ust) & don_ayi(df))
    return {"long_giris": l, "short_giris": sh, "long_cikis": hed_cikis(df, l, p.tepe1, 1), "short_cikis": hed_cikis(df, sh, p.dip1, -1)}


kod("105.1", "tanımsız kavram: MAC (kartta tanım yok, 'tam tanım eksik')")


@kayit("105.5", "günlük S/R = htf_uygula(destek_direnc_seviyeleri) (4h veride gün, 1d veride hafta); seviyeye yaklaşma + tepki mumu (pin_bar/çekiç/yutan); " + _kisa(None))
def s(df):
    return _htf_sr_sicrama(df)


@kayit("107.3", "kırılım sonrası retest penceresi=retest_bakis(20) içinde seviyenin kapanışla geri alınması (sahte_kirilim k=20, en yakın S/R): yukarı kırılım geri alınırsa short, aşağı → long")
def s(df):
    sr = destek_direnc_seviyeleri(df); k = V["retest_bakis"]
    return {"short_giris": bl(sahte_kirilim(df, sr.direnc, 1, k)), "long_giris": bl(sahte_kirilim(df, sr.destek, -1, k))}


@kayit("109.0", "RSI(14) divergence (pivot_n+1 bar pencere) + fiyat trend çizgisine yakın: yükselen çizgi + boğa uyumsuzluk → long, düşen çizgi + ayı uyumsuzluk → short")
def s(df):
    dv = divergence(df, "rsi"); tc = trend_cizgisi(df); w = V["pivot_n"] + 1
    return {"long_giris": bl(son(dv.boga, w) & (tc.alt_egim > 0) & seviyeye_yakin(df, tc.alt)), "short_giris": bl(son(dv.ayi, w) & (tc.ust_egim < 0) & seviyeye_yakin(df, tc.ust))}


@kayit("109.1", "OB=order_block, bölgede dengesizlik = fvg() bölgesi OB bölgesiyle kesişiyor; OB bölgesine değme → giriş; stop = OB alt/üst sınırı ötesinde kapanış")
def s(df):
    ob = order_block(df); fv = fvg(df)
    l = bl(bolgede(df, ob.boga_alt, ob.boga_ust) & (fv.boga_alt <= ob.boga_ust) & (fv.boga_ust >= ob.boga_alt))
    sh = bl(bolgede(df, ob.ayi_alt, ob.ayi_ust) & (fv.ayi_alt <= ob.ayi_ust) & (fv.ayi_ust >= ob.ayi_alt))
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, ob.boga_alt, 1), "short_cikis": stp_cikis(df, sh, ob.ayi_ust, -1)}


@kayit("109.2", "EMA(100) kartta; üstündeyse yalnız long/altındaysa yalnız short; geri çekilme trend çizgisine (trend_cizgisi, yükselen/düşen) dokunuşta giriş (yakin_atr)")
def s(df):
    e = ema(df.close, 100); tc = trend_cizgisi(df)
    return {"long_giris": bl((df.close > e) & (tc.alt_egim > 0) & seviyeye_yakin(df, tc.alt)), "short_giris": bl((df.close < e) & (tc.ust_egim < 0) & seviyeye_yakin(df, tc.ust))}


@kayit("111.2", "kartta stokastik 70/30; stoch(14,3) %K; haftalık=htf_uygula('W'), günlük=kendi TF (1d) veya htf 'D' (4h); direnç/destek bölgesi=S/R yakını; ayı/boğa mumu = kayan yıldız-ayı yutan / çekiç-boğa yutan; 'daha düşük lot' motorda yok")
def s(df):
    f_ = lambda h: stoch(h, V["sto_k"], V["sto_d"])[0]
    gun = f_(df) if adim(df) >= pd.Timedelta("1D") else htf_uygula(df, "D", f_); hf = htf_uygula(df, "W", f_); sr = destek_direnc_seviyeleri(df)
    return {"long_giris": bl((gun < 30) & (hf < 30) & seviyeye_yakin(df, sr.destek) & don_boga(df)), "short_giris": bl((gun > 70) & (hf > 70) & seviyeye_yakin(df, sr.direnc) & don_ayi(df))}


@kayit("113.4", "'çok üstünde tek mum kaybı' = itki_mumu düşüş (1.5 ATR, kartta sayı yok → varsayılan); güçlü destek = destek_dokunus≥3; yalnız long; kademeli alım motorda yok")
def s(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": bl((itki_mumu(df) == -1) & seviyeye_yakin(df, sr.destek.where(sr.destek_dokunus >= 3)))}


kod("116.4", "filtre: giriş yok (geri çekilme derinliği sınıflandırması; derinlik aralığı kartta yok)")


@kayit("118.0", "baş-omuz tepesi (bas_omuz) boyun kapanışla kırılınca short; hedef = boyun-(tepe-boyun) (formasyon hedef kolonu); yalnız short")
def s(df):
    o = bas_omuz(df); sg = bl(o.sinyal)
    return {"short_giris": sg, "short_cikis": hed_cikis(df, sg, o.hedef, -1)}


@kayit("118.1", "ters_bas_omuz boyun kırılımı → long; stop = baş (ortadaki dip) altında kapanış, baş = 2×boyun - hedef (formasyon kolonlarından türetildi, boyun eğimli olduğundan yaklaşık)")
def s(df):
    o = ters_bas_omuz(df); sg = bl(o.sinyal)
    return {"long_giris": sg, "long_cikis": stp_cikis(df, sg, 2 * o.boyun - o.hedef, 1)}


kod("118.3", "tanımsız kavram: elmas formasyonu (ortak_b/tanimlar.md'de tanım yok)")


@kayit("119.0", "RSI periyodu 20 (kart); RSI'da düşen çizgi yukarı kırılır + fiyat SMA(20)'yi yukarı keser (formasyon_bekleme=20 bar pencerede) → long; yükselen çizgi aşağı + SMA20 aşağı → short")
def s(df):
    up, dn = osc_kir(df, rsi(df.close, 20)); ma = sma(df.close, 20)
    return {"long_giris": bl(son(up) & yukari_kesti(df.close, ma)), "short_giris": bl(son(dn) & asagi_kesti(df.close, ma))}


@kayit("120.1", "kırılan direnç (en yakın S/R veya düşen trend çizgisi) + retest + yeşil mum → long; tersi short; stop = kırılım seviyesinin altında/üstünde kapanış")
def s(df):
    sr = destek_direnc_seviyeleri(df); tc, yuk, dus = cizgiler(df)
    l, kl = rol(df, [sr.direnc, dus], 1, mum=True); sh, ks = rol(df, [sr.destek, yuk], -1, mum=True)
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, kl, 1), "short_cikis": stp_cikis(df, sh, ks, -1)}


@kayit("120.2", "kanal=kanal(); alt çizgiye yakın + yukarı dönüş (close>open) → long; üst çizgiye yakın → çıkış; kanal ortası giriş değil (zaten kullanılmadı); yalnız long")
def s(df):
    k = kanal(df)
    return {"long_giris": bl((k.yon != 0) & seviyeye_yakin(df, k.alt) & (df.close > df.open)), "long_cikis": seviyeye_yakin(df, k.ust)}


@kayit("120.4", "yükselen trend çizgisi kırılıp retest (altında tutunma) → short; düşen çizgi için → long (kart 'tersi için aynı mantık')")
def s(df):
    l, sh = _tc_rol(df); return {"long_giris": l, "short_giris": sh}


kod("126.1", "filtre: giriş yok (dokunuş sayısı güç skoru)")


@kayit("126.5", "pin_bar/yutan mum (iç bar yönsüz, kullanılmadı) + son swing seviyesi (pivot dip/tepe) yakını + trend_yonu yönünde; " + _kisa(None))
def s(df):
    p = son_pivotlar(df); tr = trend_yonu(df)
    return {"long_giris": bl(((pin_bar(df) == 1) | boga_yutan(df)) & seviyeye_yakin(df, p.dip1) & (tr == 1)), "short_giris": bl(((pin_bar(df) == -1) | ayi_yutan(df)) & seviyeye_yakin(df, p.tepe1) & (tr == -1))}


@kayit("127.4", "'belirgin düşük hacim' kartta sayısız → hacim < önceki hacim_n ortalamasının 1/hacim_kat (1/1.5); önceki bar son onaylı pivot dibin altına inmiş, bu bar seviyenin üstünde kapanır → long; yalnız long; " + _kisa(None))
def s(df):
    lv = son_pivotlar(df).dip1.shift(2)
    dh = (df.volume < df.volume.shift(1).rolling(V["hacim_n"]).mean() / V["hacim_kat"]).shift(1, fill_value=False)
    return {"long_giris": bl((df.low.shift(1) < lv) & dh & (df.close > lv))}


@kayit("128.2", "'ortalamadan çok uzak' = ema(ma_kisa=20)'den ≥ atr_kat(2)×ATR; parabolik = itki_mumu; ilk geri dönüş mumu (ters renk) önceki mumun dip/tepesini kapanışla kırınca ters yönde giriş (uç nokta kırılımı yorumu)")
def s(df):
    e = ema(df.close, V["ma_kisa"]); a = atr(df, V["atr_n"]); it = itki_mumu(df); uz = V["atr_kat"] * a
    pu = ((it == 1) & ((df.high - e) >= uz)).shift(1, fill_value=False); pd_ = ((it == -1) & ((e - df.low) >= uz)).shift(1, fill_value=False)
    return {"short_giris": bl(pu & (df.close < df.open) & (df.close < df.low.shift(1))), "long_giris": bl(pd_ & (df.close > df.open) & (df.close > df.high.shift(1)))}


@kayit("129.0", "bölge 0.382-0.618 (38.2/50/61.8 hepsini kapsar); trend_yonu + dönüş mumu; stop = impulsun başlangıcının ötesinde kapanış (bacak başı)")
def s(df):
    l, sh, fs = fib_gir(df)
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, fs.bas, 1), "short_cikis": stp_cikis(df, sh, fs.bas, -1)}


@kayit("129.2", "stokastik aşırı bölge dönüşü = %K'nın sto_alt(20) yukarı / sto_ust(80) aşağı kesmesi (kartta eşik yok → varsayılan); yatay S/R yakını; destek → long, direnç → short (kart 'kısa yön' belirsiz, simetrik); " + _kisa(None))
def s(df):
    k = stoch(df, V["sto_k"], V["sto_d"])[0]; sr = destek_direnc_seviyeleri(df)
    return {"long_giris": bl(seviyeye_yakin(df, sr.destek) & yukari_kesti(k, V["sto_alt"])), "short_giris": bl(seviyeye_yakin(df, sr.direnc) & asagi_kesti(k, V["sto_ust"]))}


@kayit("129.4", "kırılım (en yakın S/R, kapanış) + hacim_teyidi (hacim_kat=1.5 × önceki 20 bar ort., kartta 'belirli kat'); iki yön")
def s(df):
    sr = destek_direnc_seviyeleri(df); hv = hacim_teyidi(df)
    return {"long_giris": bl(kirilim(df, sr.direnc, 1) & hv), "short_giris": bl(kirilim(df, sr.destek, -1) & hv)}


kod("130.1", "filtre: giriş yok (ızgara emir yönetimi)")
kod("130.3", "filtre: giriş yok (ızgara sınırlama)")


@kayit("131.3", "range_kenari: alt kenar long, üst kenar short; stop = range dışına kapanışla çıkış (alt kenarın altı / üst kenarın üstü, giriş anında sabitlenir)")
def s(df):
    r = range_tespit(df); rk = range_kenari(df); l = rk == 1; sh = rk == -1
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, r.alt, 1), "short_cikis": stp_cikis(df, sh, r.ust, -1)}


kod("134.2", "tanımsız kavram: tek baskı / single print (TPO/emir akışı verisi, OHLCV'de yok)")


@kayit("134.5", "bölge %38.2-61.8 (fib_bolgesinde) + trend_yonu + dönüş mumu; stop = dalga tabanı (bacak başı) ötesinde kapanış")
def s(df):
    l, sh, fs = fib_gir(df)
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, fs.bas, 1), "short_cikis": stp_cikis(df, sh, fs.bas, -1)}


@kayit("135.0", "harmonik() Gartley/Yarasa/Yengeç (kart Gartley/Bat/Crab; tol %8 göreli varsayılan); D onayında ters yönde giriş")
def s(df):
    h = harmonik(df)[["gartley", "yarasa", "yengec"]]
    return {"long_giris": (h > 0).any(axis=1), "short_giris": (h < 0).any(axis=1)}


kod("135.1", "tanımsız kavram: Wolf wave (ortak_b'de tanım yok, kart de nicelleştirmiyor)")


@kayit("135.2", "sıkışma = range_tespit.aktif; çıkış yönü = kapanışla range kırılımı + hacim_teyidi (kart 'hacim ve kırılım yönü')")
def s(df):
    r = range_tespit(df); hv = hacim_teyidi(df)
    return {"long_giris": bl(r.aktif & (df.close > r.ust) & hv), "short_giris": bl(r.aktif & (df.close < r.alt) & hv)}


@kayit("135.3", "kırılan direnç (en yakın S/R) retest edilip tutunursa long (retest=ortak_b tanımı); kart yalnız direnç→destek yönünü anlatıyor")
def s(df):
    sr = destek_direnc_seviyeleri(df); return {"long_giris": rol(df, [sr.direnc], 1)[0]}


kod("138.3", "saat penceresi (Z)")
kod("138.5", "saat penceresi (Z)")


@kayit("139.3", "BB(20,2), stokastik eşiği kartta 20 (short için varsayılan 80); mum=çekiç/boğa yutan (short: kayan yıldız/ayı yutan); seviye çakışması = trend çizgisi | EMA200 | EMA365 | yuvarlak sayı (yakin_atr); stop 10 pip=%1 (kart 10-15, alt uç), kâr = 2R(%2) veya karşı bant (hangisi önce)")
def s(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); k = stoch(df, V["sto_k"], V["sto_d"])[0]; tc = trend_cizgisi(df)
    yv = yuvarlak_sayi(df).mesafe_atr <= V["yakin_atr"]; e2 = ema(df.close, 200); e3 = ema(df.close, 365)
    cak_l = seviyeye_yakin(df, tc.alt) | seviyeye_yakin(df, e2) | seviyeye_yakin(df, e3) | yv
    cak_s = seviyeye_yakin(df, tc.ust) | seviyeye_yakin(df, e2) | seviyeye_yakin(df, e3) | yv
    l = bl((df.low <= lo) & (k < 20) & don_boga(df) & cak_l); sh = bl((df.high >= up) & (k > V["sto_ust"]) & don_ayi(df) & cak_s)
    return {"long_giris": l, "short_giris": sh,
            "long_cikis": yuzde_cikis(df, l, 1, 0.01, 0.02) | bl(df.high >= up), "short_cikis": yuzde_cikis(df, sh, -1, 0.01, 0.02) | bl(df.low <= lo)}


kod("140.0", "tanımsız kavram: Gann açıları")
kod("140.3", "tanımsız kavram: Gann açıları")


@kayit("142.0", "kırılım (en yakın S/R, kapanış) + hacim_teyidi (kat/N kartta yok → 1.5 × 20 bar); iki yön")
def s(df):
    sr = destek_direnc_seviyeleri(df); hv = hacim_teyidi(df)
    return {"long_giris": bl(kirilim(df, sr.direnc, 1) & hv), "short_giris": bl(kirilim(df, sr.destek, -1) & hv)}


@kayit("143.1", "sahte_kirilim (en yakın S/R, 3 bar) → ters yönde giriş; stop = kırılım ucu; hedef = önceki salınım (son pivot tepe/dip); " + _kisa(None))
def s(df):
    p = son_pivotlar(df); return sahte_dict(df, hed_l=p.tepe1, hed_s=p.dip1)


@kayit("143.2", "kartın cümlesi harfiyen: son pivot tepenin üstüne kapanışla çıkılınca short, son pivot dibin altına kapanışla inilince long (fade); pivot parametresi kartta yok → pivot_n=5; " + _kisa(None))
def s(df):
    p = son_pivotlar(df)
    return {"short_giris": bl(kirilim(df, p.tepe1, 1)), "long_giris": bl(kirilim(df, p.dip1, -1))}


kod("143.5", "filtre: giriş yok (kısmi kâr alma ve yeniden giriş = pozisyon yönetimi)")


@kayit("143.6", "limit emir modellenemez (motor bar-açılışında girer) → giriş sahte_kirilim sinyali; stop kırılım ucu; kısmi kâr 1R motorda yok; " + _kisa(None))
def s(df):
    return sahte_dict(df)


@kayit("144.2", "boyun kırılımı yönünde: baş-omuz & çift tepe → short, ters baş-omuz & çift dip → long (kapanışla); hedef/teyit kartta kural vermiyor → varsayılan çıkış")
def s(df):
    return {"long_giris": bl(ters_bas_omuz(df).sinyal | cift_dip(df).sinyal), "short_giris": bl(bas_omuz(df).sinyal | cift_tepe(df).sinyal)}


@kayit("147.1", "seviyeler g382 ve g618 (yakin_atr bölgesi); tepki mumu = trend yönünde mum (long close>open); trend_yonu; stop = 0.786 seviyesi ötesinde kapanış; kartta 4h trend notu → trend_yonu; iki yön")
def s(df):
    fs = fib_seviyeleri(df); tr = trend_yonu(df); yk = seviyeye_yakin(df, fs.g382) | seviyeye_yakin(df, fs.g618)
    l = bl((fs.yon == 1) & yk & (tr == 1) & (df.close > df.open)); sh = bl((fs.yon == -1) & yk & (tr == -1) & (df.close < df.open))
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, fs.g786, 1), "short_cikis": stp_cikis(df, sh, fs.g786, -1)}


@kayit("147.6", "tam Elliott sayımı DEĞİL: yalnız ortak_b.elliott().dalga3 (0-1-2 kurulmuş, 2. dalga 1'in %38.2-78.6'sı, kapanış 1. dalga tepesinin üstünde) yönünde giriş")
def s(df):
    e = elliott(df); return {"long_giris": e.dalga3 == 1, "short_giris": e.dalga3 == -1}


@kayit("148.1", "kabul = kırılım (en yakın S/R, kapanış) sonrası sahte_k(3) bar boyunca kapanışlar seviyenin kırılım tarafında → kırılım yönünde giriş; geri dönüş (sahte_kirilim) → ters yön")
def s(df):
    sr = destek_direnc_seviyeleri(df); k = V["sahte_k"]
    def kabul(seviye, yon):
        kb = kirilim(df, seviye, yon); lv = seviye.shift(1).where(kb).ffill()
        if yon == 1:
            return kb.shift(k, fill_value=False) & (df.close.rolling(k).min() > lv.shift(k))
        return kb.shift(k, fill_value=False) & (df.close.rolling(k).max() < lv.shift(k))
    return {"long_giris": bl(kabul(sr.direnc, 1) | sahte_kirilim(df, sr.destek, -1)), "short_giris": bl(kabul(sr.destek, -1) | sahte_kirilim(df, sr.direnc, 1))}


kod("151.1", "tanımsız kavram: zayıf yüksek/düşük (fazlalık/excess; piyasa profili/TPO kavramı, tanım yok)")


@kayit("151.6", "denge = range_tespit; dışına kapanışla çıkış sonra geri dönüş (sahte_kirilim, 3 bar): üst kırılım geri alınırsa short, alt → long; 'yeniden test girişi' kartta kural yok; " + _kisa(None))
def s(df):
    r = range_tespit(df)
    return {"short_giris": bl(sahte_kirilim(df, r.ust.where(r.aktif), 1)), "long_giris": bl(sahte_kirilim(df, r.alt.where(r.aktif), -1))}


kod("151.7", "filtre: giriş yok (profil seviyeleri yalnız ek filtre)")


@kayit("152.4", "ayı rejimi=rejim()==-1; 'sönümlenme' = art arda 2 düşüş mumu ve aralığın bir öncekinden küçülmesi (2 bar kartta 'ardışık' için varsayım); short devamı; yalnız short")
def s(df):
    rg = df.high - df.low; dus = df.close < df.open
    return {"short_giris": bl((rejim(df) == -1) & dus & dus.shift(1, fill_value=False) & (rg < rg.shift(1)))}


kod("153.0", "filtre: giriş yok (trend çizgisi çizim tanımı)")
kod("153.4", "filtre: giriş yok (5m çizgi kesişimini yoksayma filtresi)")
kod("154.3", "saat penceresi (Z)")


@kayit("155.0", "geri çekilme bandı 0.382-0.618 (fib_bolgesinde) ile en yakın swing S/R (destek/direnç) yakın bölgede çakışırsa giriş; çakışma yoksa girilmez; mum/trend koşulu kartta yok")
def s(df):
    sr = destek_direnc_seviyeleri(df); fb = fib_bolgesinde(df)
    return {"long_giris": bl((fb == 1) & seviyeye_yakin(df, sr.destek)), "short_giris": bl((fb == -1) & seviyeye_yakin(df, sr.direnc))}


@kayit("155.2", "geri çekilme bölgesi = fib_bolgesinde 0.382-0.618 (kartta bölge tanımı yok); yutan mum sinyal barı → sonraki açılışta giriş; stop = sinyal mumunun dışında kapanış")
def s(df):
    fb = fib_bolgesinde(df); l = bl((fb == 1) & boga_yutan(df)); sh = bl((fb == -1) & ayi_yutan(df))
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, df.low, 1), "short_cikis": stp_cikis(df, sh, df.high, -1)}


@kayit("155.5", "stokastik %K(14,3) divergence (boğa/ayı); 'fiyat 0.618 bölgesinde' = g618 seviyesine yakın (yakin_atr); ıraksama ve bölge teması pivot_n+1 bar pencerede; yön = geri çekilme yönü")
def s(df):
    k = stoch(df, V["sto_k"], V["sto_d"])[0]; dv = divergence(df, k); fs = fib_seviyeleri(df); y = seviyeye_yakin(df, fs.g618); w = V["pivot_n"] + 1
    return {"long_giris": bl(son(dv.boga, w) & son(y, w) & (fs.yon == 1)), "short_giris": bl(son(dv.ayi, w) & son(y, w) & (fs.yon == -1))}


@kayit("156.0", "kırılma geri alınınca (sahte_kirilim, en yakın S/R, 3 bar) ters yönde giriş; stop kırılım ucu; " + _kisa(None))
def s(df):
    return sahte_dict(df)


@kayit("158.2", "kanal kırılımı = donchian(kanal_n=20) alt bandı aşağı kırılımı hem kendi TF'de hem üst TF'de (htf_uygula); yalnız short; kartta sayısal kural yok")
def s(df):
    n = V["kanal_n"]
    kr = lambda d: (d.close < donchian(d, n)[1]).astype(int)
    return {"short_giris": bl(kr(df).astype(bool) & (htf_uygula(df, ust_per(df), kr) == 1))}


@kayit("160.0", "konsolidasyon = range_tespit; kapanışla bant dışına çıkış yönünde giriş; kartın altı kuralı görülemediği için yalnız başlık tanımı")
def s(df):
    r = range_tespit(df)
    return {"long_giris": bl(r.aktif & (df.close > r.ust)), "short_giris": bl(r.aktif & (df.close < r.alt))}


@kayit("160.1", "eski band = range_tespit; kırılım kısa sürede (sahte_k=3 bar) band içine geri dönerse ters yönde giriş")
def s(df):
    r = range_tespit(df)
    return {"short_giris": bl(sahte_kirilim(df, r.ust.where(r.aktif), 1)), "long_giris": bl(sahte_kirilim(df, r.alt.where(r.aktif), -1))}


@kayit("160.2", "bas_omuz boyun kırılımı → short (kart satış); omuz yakınlığı formasyon tanımında (omuz_tol %30 varsayılan)")
def s(df):
    return {"short_giris": bl(bas_omuz(df).sinyal)}


@kayit("160.3", "doğal sayı = yuvarlak_sayi (adım: büyüklük basamağının onda biri, kartta 100/50 örnek); kart 'kırılım veya tepki' → kırılım seçildi: üst seviye yukarı kırılırsa long, alt seviye aşağı kırılırsa short")
def s(df):
    yr = yuvarlak_sayi(df)
    return {"long_giris": bl(kirilim(df, yr.ust, 1)), "short_giris": bl(kirilim(df, yr.alt, -1))}


kod("163.4", "filtre: giriş yok (sinyal sırası/olgunluk filtresi)")


@kayit("164.1", "yuvarlak_sayi seviyesine yakın (en yakın seviye ±yakin_atr) + yön mumu (boğa mumu long / ayı mumu short); kartta tepki tanımı yok; " + _kisa(None))
def s(df):
    yr = yuvarlak_sayi(df)
    return {"long_giris": bl(seviyeye_yakin(df, yr.alt) & don_boga(df)), "short_giris": bl(seviyeye_yakin(df, yr.ust) & don_ayi(df))}


@kayit("165.0", "MACD çizgisi üzerinde trend_cizgisi (sahte OHLC): düşen çizgi yukarı kırılır + MACD>sinyal → long; yükselen çizgi aşağı + MACD<sinyal → short; ek fiyat kırılım filtresi kartta kural yok")
def s(df):
    m, sg, _ = macd(df.close, *V["macd"]); up, dn = osc_kir(df, m)
    return {"long_giris": up & (m > sg), "short_giris": dn & (m < sg)}


kod("168.0", "tanımsız kavram: nokta-şekil (point-and-figure) grafiği (tanimlar.md/ortak_b'de tanım yok)")


@kayit("173.1", "trend: EMA50>EMA200 (long) / tersi; geri çekilme EMA50-EMA200 bandına değme (formasyon_bekleme=20 bar pencere); sonra son pivot tepe/dip kapanışla kırılır → giriş; stop = son pivot dip/tepe, hedef = 1.5R (kart)")
def s(df):
    e5 = ema(df.close, V["ma_uzun"]); e2 = ema(df.close, V["ma_cok_uzun"]); p = son_pivotlar(df)
    band = bolgede(df, np.minimum(e5, e2), np.maximum(e5, e2))
    l = bl(kirilim(df, p.tepe1, 1) & (e5 > e2) & son(band)); sh = bl(kirilim(df, p.dip1, -1) & (e5 < e2) & son(band))
    return {"long_giris": l, "short_giris": sh, "long_cikis": r_cikis(df, l, p.dip1, 1.5, 1), "short_cikis": r_cikis(df, sh, p.tepe1, 1.5, -1)}


kod("175.1", "saat penceresi (Z)")


@kayit("176.3", "güçlü trend = swing_yapisi; konsolidasyon = range_tespit.aktif ve kutu üstü önceki swing tepenin altında; aralık kırılımı trend yönünde → giriş (ters dönüş aranmaz)")
def s(df):
    r = range_tespit(df); sy = swing_yapisi(df); p = son_pivotlar(df)
    return {"long_giris": bl((sy == 1) & r.aktif & (r.ust <= p.tepe1) & (df.close > r.ust)), "short_giris": bl((sy == -1) & r.aktif & (r.alt >= p.dip1) & (df.close < r.alt))}


@kayit("176.4", "swing oran onayı = son zigzag bacağı (düzeltme) önceki bacağın (dürtü) en fazla yarısı ('iki kat dürtü/düzeltme'), düzeltme yönü tersine dönüş mumu; yön = dürtü yönü; " + _kisa(None))
def s(df):
    z = zigzag(df)
    l = bl((z.yon == -1) & ((z.p2 - z.p3) >= 2 * (z.p2 - z.p1)) & (df.close > df.open))
    sh = bl((z.yon == 1) & ((z.p3 - z.p2) >= 2 * (z.p1 - z.p2)) & (df.close < df.open))
    return {"long_giris": ilk(l), "short_giris": ilk(sh)}


kod("187.0", "filtre: giriş yok (Fibonacci 0.75 çıkış kuralı)")


@kayit("187.4", "0.618 geri çekilme (g618 yakını, yakin_atr), bacak yönünde giriş; çıkış = mum gövdesi tamamen 0.75 seviyesinin ötesinde (bacak başı-uç arası 0.75, sinyalde sabit); seans filtresi uygulanmadı; " + _kisa(None))
def s(df):
    fs = fib_seviyeleri(df); y = seviyeye_yakin(df, fs.g618); l = bl((fs.yon == 1) & y); sh = bl((fs.yon == -1) & y)
    l75 = (fs.uc - 0.75 * (fs.uc - fs.bas)).where(l).ffill(); s75 = (fs.uc - 0.75 * (fs.uc - fs.bas)).where(sh).ffill()
    gu = df[["open", "close"]].max(axis=1); gd = df[["open", "close"]].min(axis=1)
    return {"long_giris": l, "short_giris": sh, "long_cikis": bl(gu < l75), "short_cikis": bl(gd > s75)}


@kayit("188.0", "5m kartı; giriş = en yakın S/R yakını (destek long, direnç short); 10 pip=%1 kâr, 20 pip=%2 stop (pip=%0.1 kuralı), giriş fiyatı ilk sinyal barının kapanışı; günde 1-2 işlem sınırı uygulanmadı; " + _kisa(None))
def s(df):
    sr = destek_direnc_seviyeleri(df); l = bl(seviyeye_yakin(df, sr.destek)); sh = bl(seviyeye_yakin(df, sr.direnc))
    return {"long_giris": l, "short_giris": sh, "long_cikis": yuzde_cikis(df, l, 1, 0.02, 0.01), "short_cikis": yuzde_cikis(df, sh, -1, 0.02, 0.01)}


@kayit("188.1", "boğa yutan/çekiç + destek yakını → long; ayı yutan/kayan yıldız (ters çekiç) + direnç yakını → short")
def s(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": bl(don_boga(df) & seviyeye_yakin(df, sr.destek)), "short_giris": bl(don_ayi(df) & seviyeye_yakin(df, sr.direnc))}


@kayit("188.3", "bölge %50-%61.8 (fib_bolgesinde(0.5,0.618)) + trend_yonu yönünde; giriş seviyeye inince (mum onayı yok); sahte kırılım işaretleme kartta ayrı etiket → uygulanmadı")
def s(df):
    l, sh, _ = fib_gir(df, 0.5, 0.618, mum=False); return {"long_giris": l, "short_giris": sh}


@kayit("189.1", "önceki tepe/dip kırılıp retest (ortak_b tanımı) + uzun fitil reddi (pin_bar): long = pin alt fitil, short = üst fitil; stop = fitil ucunun ötesinde kapanış")
def s(df):
    p = son_pivotlar(df); pb = pin_bar(df)
    l = bl(rol(df, [p.tepe1], 1)[0] & (pb == 1)); sh = bl(rol(df, [p.dip1], -1)[0] & (pb == -1))
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, df.low, 1), "short_cikis": stp_cikis(df, sh, df.high, -1)}


kod("189.3", "tanımsız kavram: V/Z deseni (kart 'kurallar muğlak, tanım netleştirilmeden test edilemez')")


@kayit("190.0", "hacim_profili (profil_n=50, 24 dilim, %70): VAL'e yakın + boğa mumu → long, VAH'a yakın + ayı mumu → short (destek/direnç kullanımı); POC kullanılmadı, hacimsiz düğüm sınıfı kartta ölçüt yok")
def s(df):
    h = hacim_profili(df)
    return {"long_giris": bl(seviyeye_yakin(df, h.val) & don_boga(df)), "short_giris": bl(seviyeye_yakin(df, h.vah) & don_ayi(df))}


@kayit("190.2", "yüksek hacimli (hacim_teyidi) destek altı kırılım 2 bar içinde (sahte_kirilim k=2) veya aynı barda süpürme (likidite_supurme+hacim) geri alınırsa long; stop = son 3 barın dibi; yalnız long")
def s(df):
    sr = destek_direnc_seviyeleri(df); hv = hacim_teyidi(df); kb = kirilim(df, sr.destek, -1) & hv
    l = bl((sahte_kirilim(df, sr.destek, -1, 2) & son(kb, 3)) | ((likidite_supurme(df) == 1) & hv))
    return {"long_giris": l, "long_cikis": stp_cikis(df, l, df.low.rolling(3).min(), 1)}


@kayit("193.4", "seviyeler 1/3, 1/2, 2/3 → bölge fib_bolgesinde(0.33, 0.67); trend_yonu + dönüş mumu (çekiç/yutan); iki bacaklı sinyal ayrıca kodlanmadı (kartta kural yok)")
def s(df):
    l, sh, _ = fib_gir(df, 0.33, 0.67); return {"long_giris": l, "short_giris": sh}


kod("194.1", "filtre: giriş yok (rejime göre yön oranı/boyut)")


@kayit("197.0", "kapanışla kırılım + retest tutunması (ortak_b retest): en yakın S/R veya trend çizgisi; iki yön")
def s(df):
    sr = destek_direnc_seviyeleri(df); tc, yuk, dus = cizgiler(df)
    return {"long_giris": rol(df, [sr.direnc, dus], 1)[0], "short_giris": rol(df, [sr.destek, yuk], -1)[0]}


@kayit("197.1", "kanal çizgisi kırılımı + retest (ortak_b tanımı); hedef = kırılım seviyesinden kanal genişliği (kırılım anındaki ust-alt) ; iki yön; stop/oran kartta sayısız")
def s(df):
    k = kanal(df); gen = (k.ust - k.alt).shift(1)
    l, kl = rol(df, [k.ust], 1); sh, ks = rol(df, [k.alt], -1)
    gl = gen.where(kirilim(df, k.ust, 1)).ffill(limit=V["retest_bakis"]); gs = gen.where(kirilim(df, k.alt, -1)).ffill(limit=V["retest_bakis"])
    return {"long_giris": l, "short_giris": sh, "long_cikis": hed_cikis(df, l, kl + gl, 1), "short_cikis": hed_cikis(df, sh, ks - gs, -1)}


@kayit("197.2", "fib %50 (g500) ile kanal çizgisi yakin_atr×ATR içinde çakışıyor ve fiyat seviyeye değiyor: bacak yukarıyken kanal alt çizgisiyle çakışma → long, bacak aşağıyken üst çizgiyle → short (güçlü destek/direnç, ters yönde giriş)")
def s(df):
    k = kanal(df); fs = fib_seviyeleri(df); tol = V["yakin_atr"] * atr(df, V["atr_n"]); y = seviyeye_yakin(df, fs.g500)
    return {"long_giris": bl((fs.yon == 1) & ((fs.g500 - k.alt).abs() <= tol) & y), "short_giris": bl((fs.yon == -1) & ((fs.g500 - k.ust).abs() <= tol) & y)}


@kayit("197.3", "bayrak() (direk 10 bar ≥4 ATR, 5-15 bar konsolidasyon) sinyali; hedef = sinyal kapanışından direk boyu kadar; flama/bayrak ayrımı yapılmaz")
def s(df):
    b = bayrak(df); l = b.yon == 1; sh = b.yon == -1
    return {"long_giris": l, "short_giris": sh, "long_cikis": hed_cikis(df, l, df.close + b.direk, 1), "short_cikis": hed_cikis(df, sh, df.close - b.direk, -1)}


@kayit("197.7", "≥3 dokunuş = dokunus3 (3. pivot çizgiye yakin_atr içinde); çizgiye yakın + mum çizginin trend tarafında kapanır (yükselen: close>çizgi → long, düşen: close<çizgi → short); stop/hedef kartta '1-2 ATR' → üst uç 2 ATR; " + _kisa(None))
def s(df):
    tc = trend_cizgisi(df); a3, u3 = dokunus3(df)
    return {"long_giris": bl(a3 & (tc.alt_egim > 0) & seviyeye_yakin(df, tc.alt) & (df.close > tc.alt)),
            "short_giris": bl(u3 & (tc.ust_egim < 0) & seviyeye_yakin(df, tc.ust) & (df.close < tc.ust)), "stop_atr": 2.0, "hedef_atr": 2.0}


@kayit("198.1", "VWAP=vwap_roll(20); trend=trend_yonu; fiyat VWAP'a değer ve VWAP'ın trend tarafında kapanır; stop = VWAP'ın karşı tarafında kapanış; " + _kisa(None))
def s(df):
    vw = vwap_roll(df); tr = trend_yonu(df)
    return {"long_giris": bl((tr == 1) & (df.low <= vw) & (df.close > vw)), "short_giris": bl((tr == -1) & (df.high >= vw) & (df.close < vw)),
            "long_cikis": bl(df.close < vw), "short_cikis": bl(df.close > vw)}


@kayit("200.1", "son iki pivotla çizilen çizgiye (trend_cizgisi) 3. dokunuş: yükselen çizgiye yakın ve kapanış çizginin üstünde → long; düşen çizgi → short")
def s(df):
    tc = trend_cizgisi(df)
    return {"long_giris": bl((tc.alt_egim > 0) & seviyeye_yakin(df, tc.alt) & (df.close > tc.alt)), "short_giris": bl((tc.ust_egim < 0) & seviyeye_yakin(df, tc.ust) & (df.close < tc.ust))}


@kayit("200.5", "kırılan S/R retest (ortak_b tanımı) + aynı seviyede (yakin_atr) yükselen (long) / düşen (short) trend çizgisi çakışması; çakışma yoksa giriş yok")
def s(df):
    sr = destek_direnc_seviyeleri(df); tc, yuk, dus = cizgiler(df)
    return {"long_giris": bl(rol(df, [sr.direnc], 1)[0] & seviyeye_yakin(df, yuk)), "short_giris": bl(rol(df, [sr.destek], -1)[0] & seviyeye_yakin(df, dus))}


kod("201.2", "saat penceresi (Z)")


@kayit("201.3", "RSI(14) divergence (boğa/ayı) + ardından yapı kırılımı (bos/choch) formasyon_bekleme=20 bar içinde → giriş kırılım barında")
def s(df):
    dv = divergence(df, "rsi"); yk = yapi_kirilimi(df)
    return {"long_giris": bl(son(dv.boga) & ((yk.bos == 1) | (yk.choch == 1))), "short_giris": bl(son(dv.ayi) & ((yk.bos == -1) | (yk.choch == -1)))}


@kayit("201.4", "seviyeler kartta 'yaygın' → bölge 0.382-0.618 (fib_bolgesinde) + trend_yonu; mum koşulu yok; stop = swing dibi/tepesi (bacak başı) ötesinde kapanış")
def s(df):
    l, sh, fs = fib_gir(df, mum=False)
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, fs.bas, 1), "short_cikis": stp_cikis(df, sh, fs.bas, -1)}


@kayit("201.5", "kapanışla kırılım + retest tutunma (ortak_b); en yakın S/R; iki yön")
def s(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": rol(df, [sr.direnc], 1)[0], "short_giris": rol(df, [sr.destek], -1)[0]}


@kayit("203.0", "simetrik üçgen (ucgen().simetrik) veya bayrak/flama (bayrak()) kapanışla kırılımı + hacim_teyidi; 'kırılım sonrası içeri dönerse iptal' ayrıca kodlanmadı")
def s(df):
    u = ucgen(df); b = bayrak(df); hv = hacim_teyidi(df); sm = u.simetrik.shift(1, fill_value=False)
    return {"long_giris": bl((((u.kirilim == 1) & sm) | (b.yon == 1)) & hv), "short_giris": bl((((u.kirilim == -1) & sm) | (b.yon == -1)) & hv)}


@kayit("203.1", "çift tepe/dip boyun kırılımı; filtre: ara geri çekilme, formasyondan önceki bacağın %40-60'ı (kart 'tepe fiyatının orta bölgesi ~%40-60'; taban bacağı yorumu: (tepe-boyun)/(tepe-önceki dip)); short/long")
def s(df):
    def oran(d, o):
        z = zigzag(d); r = (z.p3 - z.p2) / (z.p3 - z.p4)
        return r.where(ilk(o.olusum)).ffill(limit=V["formasyon_bekleme"])
    ct = cift_tepe(df); cd = cift_dip(df)
    ro = oran(df, ct); rd = oran(_ayna(df), cift_tepe(_ayna(df)))
    return {"short_giris": bl(ct.sinyal & ro.between(0.4, 0.6)), "long_giris": bl(cd.sinyal & rd.between(0.4, 0.6))}


@kayit("203.3", "yükselen kama alt çizgisi aşağı kırılırsa short, alçalan kama üst çizgisi yukarı kırılırsa long; kırılım barında hacim_teyidi")
def s(df):
    k = kama(df); hv = hacim_teyidi(df)
    return {"short_giris": bl((k.kirilim == -1) & k.yukselen.shift(1, fill_value=False) & hv), "long_giris": bl((k.kirilim == 1) & k.dusen.shift(1, fill_value=False) & hv)}


@kayit("203.4", "bas_omuz boyun kapanışla kırılınca short; stop = sağ omuz (son zigzag tepesi) üstünde kapanış; hedef = formasyon hedefi (başlık 'hedef ölçümü'); yalnız short")
def s(df):
    o = bas_omuz(df); sg = bl(o.sinyal); z = zigzag(df)
    return {"short_giris": sg, "short_cikis": stp_cikis(df, sg, z.p1, -1) | hed_cikis(df, sg, o.hedef, -1)}


@kayit("208.0", "ucgen() (tüm tipler) çizgi kırılımı yalnız KAPANIŞLA (fitil sayılmaz = ortak kırılım tanımı); yön = kırılım yönü")
def s(df):
    u = ucgen(df); return {"long_giris": u.kirilim == 1, "short_giris": u.kirilim == -1}


@kayit("208.1", "ucgen() kapanış kırılımı; hedef = kırılım çizgisinden üçgen yüksekliği (ucgen.yukseklik); stop = karşı kenar (kırılımdan bir önceki bardaki çizgi); R:R 3-4 uygulanmadı (hedef/stop yapısal)")
def s(df):
    u = ucgen(df); l = u.kirilim == 1; sh = u.kirilim == -1; y = u.yukseklik
    return {"long_giris": l, "short_giris": sh,
            "long_cikis": hed_cikis(df, l, u.ust.shift(1) + y, 1) | stp_cikis(df, l, u.alt.shift(1), 1),
            "short_cikis": hed_cikis(df, sh, u.alt.shift(1) - y, -1) | stp_cikis(df, sh, u.ust.shift(1), -1)}


@kayit("215.4", "test = son pivot dip/tepeye yakın (yakin_atr) bir bar; ardından ertesi bar seviyenin üstünde (altında) boğa (ayı) mumuyla kapanır → giriş (test öncesi giriş yok)")
def s(df):
    p = son_pivotlar(df); yd = seviyeye_yakin(df, p.dip1).shift(1, fill_value=False); yt = seviyeye_yakin(df, p.tepe1).shift(1, fill_value=False)
    return {"long_giris": bl(yd & (df.close > p.dip1) & (df.close > df.open)), "short_giris": bl(yt & (df.close < p.tepe1) & (df.close < df.open))}


@kayit("218.1", "yükselen yapı + geri çekilme sonrası önceki zirvenin kapanışla aşılması = yapi_kirilimi().bos; oran kartta yok; yalnız long (boğa bayrağı/ABCD)")
def s(df):
    return {"long_giris": bos(df) == 1}


kod("219.1", "filtre: giriş yok (Fibonacci projeksiyon hedefi / çıkış)")


@kayit("219.4", "boğa/ayı yutan + en yakın destek/direnç yakını (yakin_atr); yutan yönünde")
def s(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": bl(boga_yutan(df) & seviyeye_yakin(df, sr.destek)), "short_giris": bl(ayi_yutan(df) & seviyeye_yakin(df, sr.direnc))}


@kayit("219.6", "kırılan destek retest edilip reddedilirse (ortak_b retest, yon=-1) short; kart yalnız short")
def s(df):
    sr = destek_direnc_seviyeleri(df); return {"short_giris": rol(df, [sr.destek], -1)[0]}


@kayit("224.3", "günlük pivot P=onceki_seviyeler(D).P; g382/g500/g618'den biri P ile yakin_atr×ATR içinde çakışır ve fiyat o seviyeye değer → bacak yönünde giriş; hedef = 1.272 uzantı; stop kartta 'biraz ötesi' sayısız → varsayılan; ATR(5) koşulu: önceki günün aralığı > önceki günün ATR(5)'i")
def s(df):
    fs = fib_seviyeleri(df); ol = onceki_seviyeler(df, "D"); tol = V["yakin_atr"] * atr(df, V["atr_n"])
    a5 = htf_uygula(df, "D", lambda h: atr(h, 5)); ok = (ol.yuksek - ol.dusuk) > a5
    cak = pd.Series(False, index=df.index)
    for c in ("g382", "g500", "g618"):
        cak = cak | (((fs[c] - ol.P).abs() <= tol) & seviyeye_yakin(df, fs[c]))
    l = bl(cak & ok & (fs.yon == 1)); sh = bl(cak & ok & (fs.yon == -1))
    return {"long_giris": l, "short_giris": sh, "long_cikis": hed_cikis(df, l, fs.u1272, 1), "short_cikis": hed_cikis(df, sh, fs.u1272, -1)}


@kayit("225.4", "RSI(14) divergence flag'i oluştuktan sonraki bar onay mumu (yönde kapanış) → giriş; iki yön")
def s(df):
    dv = divergence(df, "rsi")
    return {"long_giris": bl(dv.boga.shift(1, fill_value=False) & (df.close > df.open)), "short_giris": bl(dv.ayi.shift(1, fill_value=False) & (df.close < df.open))}


@kayit("226.4", "range_kenari alt/üst kenarında doji (ortak doji, oran 0.1) ardından sonraki bar ters yönde kapanır (alt kenar → close>open long, üst kenar → short)")
def s(df):
    rk = range_kenari(df).shift(1); dj = doji(df).shift(1, fill_value=False)
    return {"long_giris": bl((rk == 1) & dj & (df.close > df.open)), "short_giris": bl((rk == -1) & dj & (df.close < df.open))}


def _iki_bacak(d):
    z = zigzag(d); tr = trend_yonu(d); n = V["pivot_n"]; yeni = z.i1 != z.i1.shift(1)
    sh = d.high.shift(n).where(yeni).ffill(); sl = d.low.shift(n).where(yeni).ffill()
    kur = (z.yon == -1) & (z.p1 <= z.p3) & (z.p4 > z.p2) & (tr == 1)
    return bl(kur & (d.close > sh) & (d.close.shift(1) <= sh)), sl


@kayit("229.0", "iki bacak = zigzag'da alçalan tepe + ikinci dip ≤ ilk dip (trend_yonu==1 içinde); sinyal çubuğu = ikinci dip pivotunun barı; sinyal çubuğunun üstünde kapanışla giriş, stop = sinyal çubuğunun altında kapanış; short aynası")
def s(df):
    l, sh, sl, ss = iki_yon(df, _iki_bacak)
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, sl, 1), "short_cikis": stp_cikis(df, sh, ss, -1)}


@kayit("229.1", "mikro çift dip = cift_dip().olusum (ortak tanım, ≥10 bar/2 ATR; 'mikro' ayrı eşik kartta yok) formasyon_bekleme pencerede + düşen trend çizgisinin yukarı kırılımı → long; hedef = ilk swing yüksek (son pivot tepe); yalnız long; " + _kisa(None))
def s(df):
    tc = trend_cizgisi(df); p = son_pivotlar(df); cd = cift_dip(df)
    l = bl(son(cd.olusum) & kirilim(df, tc.ust, 1, tc.ust_egim) & (tc.ust_egim < 0))
    return {"long_giris": l, "long_cikis": hed_cikis(df, l, p.tepe1, 1)}


@kayit("229.2", "başarısız kırılım 1-2 bar içinde geri alınır (sahte_kirilim k=2): yatay S/R veya trend çizgisi (düşen çizgi yukarı kırılıp geri alınırsa short, yükselen aşağı → long); stop kırılım ekstremi")
def s(df):
    tc, yuk, dus = cizgiler(df); d = sahte_dict(df, k=2)
    d["long_giris"] = d["long_giris"] | bl(sahte_kirilim(df, yuk, -1, 2)); d["short_giris"] = d["short_giris"] | bl(sahte_kirilim(df, dus, 1, 2))
    return d


def _hl(d):
    sy = swing_yapisi(d); p = son_pivotlar(d)
    return bl((sy == 1) & (seviyeye_yakin(d, p.dip1) | seviyeye_yakin(d, p.tepe2))), p.dip1


@kayit("230.0", "HH/HL = swing_yapisi; önceki swing seviyesi = son pivot dip veya bir önceki pivot tepe (kırılmış direnç) yakını; long; stop son swing dibi altında kapanış; short aynası")
def s(df):
    l, sh, sl, ss = iki_yon(df, _hl)
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, sl, 1), "short_cikis": stp_cikis(df, sh, ss, -1)}


@kayit("230.1", "kırılan S/R retest (ortak_b), seviyenin karşı tarafında stop (kırılım seviyesi ötesinde kapanış); iki yön")
def s(df):
    sr = destek_direnc_seviyeleri(df); l, kl = rol(df, [sr.direnc], 1); sh, ks = rol(df, [sr.destek], -1)
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, kl, 1), "short_cikis": stp_cikis(df, sh, ks, -1)}


@kayit("230.3", "cift_tepe boyun kırılımı → short; stop = tepeler ortalaması (2×boyun-hedef) üstünde kapanış ('ikinci tepe' yerine formasyon ortalaması); yalnız short")
def s(df):
    o = cift_tepe(df); sg = bl(o.sinyal)
    return {"short_giris": sg, "short_cikis": stp_cikis(df, sg, 2 * o.boyun - o.hedef, -1)}


@kayit("230.4", "bayrak() ve üçgen kırılımı önceki trend (trend_yonu) yönünde; hedef direk boyu yalnız bayrak için uygulandı")
def s(df):
    b = bayrak(df); u = ucgen(df); tr = trend_yonu(df)
    l = bl((b.yon == 1) | ((u.kirilim == 1) & (tr == 1))); sh = bl((b.yon == -1) | ((u.kirilim == -1) & (tr == -1)))
    return {"long_giris": l, "short_giris": sh, "long_cikis": hed_cikis(df, bl(b.yon == 1), df.close + b.direk, 1), "short_cikis": hed_cikis(df, bl(b.yon == -1), df.close - b.direk, -1)}


@kayit("230.6", "sahte_kirilim (en yakın S/R, 3 bar) → ters yönde giriş; stop = kırılım fitilinin ötesi (son 4 bar ekstremi, kapanış bazlı)")
def s(df):
    return sahte_dict(df)


@kayit("232.0", "kanal=kanal(); trend yönü (yükselen kanal long, düşen short); kanal çizgisine yakın + fib_bolgesinde(0.5-0.786) (kart 'ör. 0.5-0.786')")
def s(df):
    k = kanal(df); fb = fib_bolgesinde(df, 0.5, 0.786)
    return {"long_giris": bl((k.yon == 1) & (fb == 1) & seviyeye_yakin(df, k.alt)), "short_giris": bl((k.yon == -1) & (fb == -1) & seviyeye_yakin(df, k.ust))}


kod("232.3", "filtre: giriş yok (kanal karşı çizgi hedef/çıkış kuralı)")


@kayit("233.2", "HTF dönüş mumu = htf_uygula (4h→gün, 1d→hafta) çekiç/yutan tamamlanmış üst mum; ardından düşen çizgi yukarı kırılımı (long) / yükselen çizgi aşağı kırılımı (short); stop = HTF mumunun dibi/tepesi ötesinde kapanış; " + _kisa(None))
def s(df):
    per = ust_per(df); tc = trend_cizgisi(df)
    hb = htf_uygula(df, per, lambda h: don_boga(h).astype(int)); ha = htf_uygula(df, per, lambda h: don_ayi(h).astype(int))
    hl = htf_uygula(df, per, lambda h: h.low); hh = htf_uygula(df, per, lambda h: h.high)
    l = bl((hb == 1) & kirilim(df, tc.ust, 1, tc.ust_egim) & (tc.ust_egim < 0)); sh = bl((ha == 1) & kirilim(df, tc.alt, -1, tc.alt_egim) & (tc.alt_egim > 0))
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, hl, 1), "short_cikis": stp_cikis(df, sh, hh, -1)}


kod("235.0", "filtre: giriş yok (HTF yapı filtresi)")
kod("235.1", "filtre: giriş yok (HTF yapı filtresi)")


@kayit("239.3", "kırılan seviye (en yakın S/R) retest + kapanışla tutunma (ortak_b); iki yön")
def s(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": rol(df, [sr.direnc], 1)[0], "short_giris": rol(df, [sr.destek], -1)[0]}


@kayit("240.4", "destek (en yakın S/R) yakını + hacim_teyidi (1.5×20) + dönüş mumu (boğa mumu close>open) → long; stop/hedef kartta sayısız; yalnız long; " + _kisa(None))
def s(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": bl(seviyeye_yakin(df, sr.destek) & hacim_teyidi(df) & (df.close > df.open))}


@kayit("241.1", "güçlü trend = guclu_trend() (ADX≥25, +DI/-DI); fiyat g500 yakınına (yakin_atr) geri çekilince bacak yönünde giriş (bacak yönü=fib yon); mum koşulu kartta yok; " + _kisa(None))
def s(df):
    fs = fib_seviyeleri(df); gt = guclu_trend(df); y = seviyeye_yakin(df, fs.g500)
    return {"long_giris": bl((fs.yon == 1) & (gt == 1) & y), "short_giris": bl((fs.yon == -1) & (gt == -1) & y)}


@kayit("246.1", "stokastik %K(14,3) divergence (boğa/ayı) ardından swing kırılımı (kapanışla son pivot tepe/dip) formasyon_bekleme=20 bar içinde → giriş")
def s(df):
    k = stoch(df, V["sto_k"], V["sto_d"])[0]; dv = divergence(df, k); p = son_pivotlar(df)
    return {"long_giris": bl(son(dv.boga) & kirilim(df, p.tepe1, 1)), "short_giris": bl(son(dv.ayi) & kirilim(df, p.dip1, -1))}


@kayit("248.2", "trend geri çekilmesi = geri_cekilme() (EMA20-50) ve aynı anda fib_bolgesinde 0.382-0.618; bölge stop referansı = g618 ötesinde kapanış")
def s(df):
    gc = geri_cekilme(df); fb = fib_bolgesinde(df); fs = fib_seviyeleri(df)
    l = bl((gc == 1) & (fb == 1)); sh = bl((gc == -1) & (fb == -1))
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, fs.g618, 1), "short_cikis": stp_cikis(df, sh, fs.g618, -1)}


@kayit("248.5", "yutan mum + (en yakın S/R yakını veya SMA(ma_uzun=50) yakını; kartta 'MA' periyotsuz → varsayılan 50); yutan yönünde")
def s(df):
    sr = destek_direnc_seviyeleri(df); m = sma(df.close, V["ma_uzun"])
    return {"long_giris": bl(boga_yutan(df) & (seviyeye_yakin(df, sr.destek) | seviyeye_yakin(df, m))), "short_giris": bl(ayi_yutan(df) & (seviyeye_yakin(df, sr.direnc) | seviyeye_yakin(df, m)))}


@kayit("250.0", "üst TF yönü = htf_uygula(trend_yonu) (4h→gün, 1d→hafta); giriş = geri_cekilme() yönünde; stop = son pivot dip/tepe ötesinde kapanış (geri çekilmenin altı/üstü)")
def s(df):
    ut = ust_trend(df); gc = geri_cekilme(df); p = son_pivotlar(df)
    l = bl((ut == 1) & (gc == 1)); sh = bl((ut == -1) & (gc == -1))
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, p.dip1, 1), "short_cikis": stp_cikis(df, sh, p.tepe1, -1)}


kod("252.7", "filtre: giriş yok (S/R işaretleme ve dokunma sayısı filtresi)")


@kayit("253.0", "trend sonu = önceki bar trend_yonu aksi yönde; yutan mum yönünde + S/R yakını (boğa yutan: düşüş trendi + destek)")
def s(df):
    sr = destek_direnc_seviyeleri(df); tr = trend_yonu(df).shift(1)
    return {"long_giris": bl(boga_yutan(df) & (tr == -1) & seviyeye_yakin(df, sr.destek)), "short_giris": bl(ayi_yutan(df) & (tr == 1) & seviyeye_yakin(df, sr.direnc))}


@kayit("253.1", "fitil ≥ 2×gövde = ortak cekic/kayan_yildiz (oran 2.0); en yakın destek/direnç yakını; fitil yönünün tersine giriş (çekiç long, kayan yıldız short); " + _kisa(None))
def s(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": bl(cekic(df) & seviyeye_yakin(df, sr.destek)), "short_giris": bl(kayan_yildiz(df) & seviyeye_yakin(df, sr.direnc))}


@kayit("253.5", "kırılan direnç retest edilip tutunursa destek (ortak_b retest) → long; kart yalnız direnç→destek yönünü anlatıyor")
def s(df):
    sr = destek_direnc_seviyeleri(df); return {"long_giris": rol(df, [sr.direnc], 1)[0]}


@kayit("253.7", "bas_omuz boyun kırılımı → short; hedef = boyun - (tepe-boyun) (formasyon hedef kolonu); omuz yakınlığı omuz_tol=%30 varsayılan")
def s(df):
    o = bas_omuz(df); sg = bl(o.sinyal)
    return {"short_giris": sg, "short_cikis": hed_cikis(df, sg, o.hedef, -1)}


@kayit("254.0", "catal() (A,B,C = son 3 zigzag noktası): C pivotu onaylandığı barda medyan çizgi yönünde giriş (çizgi fiyatın üstündeyse long, altındaysa short); çıkış = fiyatın medyan çizgiye değmesi; '%80' iddiası ölçüm, kodlanmadı")
def s(df):
    c = catal(df); z = zigzag(df); yeni = ilk(z.i1 != z.i1.shift(1))
    return {"long_giris": bl(yeni & (c.orta > df.close)), "short_giris": bl(yeni & (c.orta < df.close)),
            "long_cikis": bl(df.high >= c.orta), "short_cikis": bl(df.low <= c.orta)}


kod("254.1", "filtre: giriş yok (medyan çizgiye ulaşılamama hedef kuralı; giriş koşulu kartta yok)")


@kayit("254.2", "catal() alt/üst paralel çizgi: yukarı eğimli çatalda (medyan çizgi eğimi>0) alt paralel aşağı kırılınca short (erken), aşağı eğimlide üst paralel yukarı kırılınca long; 'alt tetikleme çizgisi' tanımsız → uygulanmadı")
def s(df):
    c = catal(df); e = c.orta.diff()
    return {"short_giris": bl((e > 0) & kirilim(df, c.alt, -1)), "long_giris": bl((e < 0) & kirilim(df, c.ust, 1))}


kod("254.5", "tanımsız kavram: Andrews 'hedefe ilk/ikinci dokunuş' (C pivotu hedefi, 254.1'in tanımsız ön koşuluna bağlı)")


@kayit("256.4", "yutan/çekiç mumu en yakın S/R yakınında; bir sonraki bar desen mumunun tepesi/dibi üstünde (altında) kapanarak onaylarsa giriş; stop = desen mumunun ucunun ötesinde kapanış")
def s(df):
    sr = destek_direnc_seviyeleri(df)
    pl = (don_boga(df) & seviyeye_yakin(df, sr.destek)).shift(1, fill_value=False); ps = (don_ayi(df) & seviyeye_yakin(df, sr.direnc)).shift(1, fill_value=False)
    l = bl(pl & (df.close > df.high.shift(1))); sh = bl(ps & (df.close < df.low.shift(1)))
    return {"long_giris": l, "short_giris": sh, "long_cikis": stp_cikis(df, l, df.low.shift(1), 1), "short_cikis": stp_cikis(df, sh, df.high.shift(1), -1)}


@kayit("258.0", "momentum = close - close[7] (kart 7, 1d/4h; 15m/30m için 5 kullanılmadı); divergence (boğa/ayı); ayrışma aralığındaki uç = son pivot tepe/dip, kapanışla kırılırsa giriş (formasyon_bekleme pencere)")
def s(df):
    mom = df.close - df.close.shift(7); dv = divergence(df, mom); p = son_pivotlar(df)
    return {"long_giris": bl(son(dv.boga) & kirilim(df, p.tepe1, 1)), "short_giris": bl(son(dv.ayi) & kirilim(df, p.dip1, -1))}


kod("258.2", "filtre: giriş yok (Fibonacci uzantı kâr hedefleri)")
kod("259.1", "filtre: giriş yok (bacak sayısına göre boyut/kâr alma)")


@kayit("259.0", "ayı rejimi (rejim()==-1); son yükseliş bacağı önceki düşüşün en fazla %50'sini geri aldı (kart 'ör. %50') = zigzag tepe pivotu onaylandığında oran ≤0.5 → short; yalnız short")
def s(df):
    z = zigzag(df); r = (z.p1 - z.p2) / (z.p3 - z.p2)
    return {"short_giris": ilk((z.yon == 1) & (r <= 0.5) & (rejim(df) == -1))}


@kayit("262.1", "yatay S/R'ye değip kapanışı seviyenin dışına çıkmadan dönüş: destek yakını + close>destek + close>open → long, direnç yakını + close<direnç + close<open → short; limit emir/1-4 pip hedef motorda yok; " + _kisa(None))
def s(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": bl(seviyeye_yakin(df, sr.destek) & (df.close > sr.destek) & (df.close > df.open)), "short_giris": bl(seviyeye_yakin(df, sr.direnc) & (df.close < sr.direnc) & (df.close < df.open))}


kod("265.4", "tanımsız kavram: günlük seans Değer Alanı 'kabul' (TPO/seans profili; kart '1d seans tanımıyla test edilebilir')")
kod("265.5", "filtre: giriş yok (kartta yalnız başlık, kural yok)")


@kayit("266.0", "RSI(14) üzerinde ≥3 temaslı çizgi (dokunus3, RSI sahte OHLC): RSI düşen çizgiyi yukarı kırarsa, formasyon_bekleme=20 bar içinde fiyat düşen trend çizgisini yukarı kırınca long; aynası short")
def s(df):
    r = rsi(df.close, V["rsi_n"]); o = osc_df(r, df); a3, u3 = dokunus3(o); up, dn = osc_kir(df, r); tc = trend_cizgisi(df)
    return {"long_giris": bl(son(up & u3) & kirilim(df, tc.ust, 1, tc.ust_egim) & (tc.ust_egim < 0)), "short_giris": bl(son(dn & a3) & kirilim(df, tc.alt, -1, tc.alt_egim) & (tc.alt_egim > 0))}


@kayit("267.2", "g618'e yakın (yakin_atr) + dönüş mumu (çekiç/yutan) + trend_yonu yönünde; iki yön; " + _kisa(None))
def s(df):
    fs = fib_seviyeleri(df); tr = trend_yonu(df); y = seviyeye_yakin(df, fs.g618)
    return {"long_giris": bl((fs.yon == 1) & y & don_boga(df) & (tr == 1)), "short_giris": bl((fs.yon == -1) & y & don_ayi(df) & (tr == -1))}


@kayit("268.0", "ABCD: zigzag A=p3,B=p2,C=p1 (C dibi onaylandı = 'tuttu'); C>A koşulu; giriş C pivotunun onaylandığı ilk bar; stop = C altında kapanış; hedef D = C + (B-A); yalnız long")
def s(df):
    z = zigzag(df); l = ilk((z.yon == -1) & (z.p1 > z.p3) & (z.p2 > z.p3))
    return {"long_giris": l, "long_cikis": stp_cikis(df, l, z.p1, 1) | hed_cikis(df, l, z.p1 + (z.p2 - z.p3), 1)}


@kayit("268.2", "bayrak() (direk 10 bar ≥4 ATR, 5-15 bar konsolidasyon, direkten düşük hacim) yukarı kırılım → long; stop kartta 'bayrağın altı' ancak bayrak alt seviyesi çıktı kolonunda yok → varsayılan stop; yalnız long; " + _kisa(None))
def s(df):
    return {"long_giris": bayrak(df).yon == 1}


kod("271.0", "filtre: giriş yok (SAR ile trend çizgisi çizim tanımı)")


@kayit("272.0", "EMA10/EMA20 bandına geri çekilme (bolgede), trend_yonu==1, dönüş mumu (çekiç/boğa yutan); 5dk giriş yerine df'in kendi TF'i; stop = dönüş mumunun dibi altında kapanış; yalnız long (kart yukarı trend); " + _kisa(None))
def s(df):
    e1 = ema(df.close, 10); e2 = ema(df.close, 20)
    l = bl((trend_yonu(df) == 1) & bolgede(df, np.minimum(e1, e2), np.maximum(e1, e2)) & don_boga(df))
    return {"long_giris": l, "long_cikis": stp_cikis(df, l, df.low, 1)}


kod("272.1", "filtre: giriş yok (EMA uzatmasına göre kâr alma/azaltma)")


@kayit("272.3", "blowoff = high EMA(10)'dan ≥ atr_kat(2)×ATR uzakta ve asiri_hacim (kartta eşik yok → varsayılan); formasyon_bekleme=20 bar içinde kapanış EMA(20)'yi aşağı keserse short; yalnız short")
def s(df):
    e10 = ema(df.close, 10); e20 = ema(df.close, 20); bo = ((df.high - e10) >= V["atr_kat"] * atr(df, V["atr_n"])) & asiri_hacim(df)
    return {"short_giris": bl(son(bo) & asagi_kesti(df.close, e20))}


@kayit("274.0", "yükselen trend çizgisi kapanışla kırılıp retest edilip reddedilirse short; düşen çizgi için long (simetrik); retest=ortak_b tanımı")
def s(df):
    l, sh = _tc_rol(df); return {"long_giris": l, "short_giris": sh}


@kayit("275.1", "direnç (en yakın S/R) kapanışla kırılımı + hacim_teyidi (kartta 'belirli kat' → 1.5×20 bar); yalnız long")
def s(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": bl(kirilim(df, sr.direnc, 1) & hacim_teyidi(df))}
