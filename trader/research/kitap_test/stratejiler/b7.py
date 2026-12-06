"""B_7 kitap kartı stratejileri (B sınıfı: öznel TA kavramları yalnız ortak_b / ortak fonksiyonlarıyla ifade edilir)."""
from ortak_b import *
from ortak_b import _ayna, _atr, _bolge_izle

STRATEJILER, KODLANMADI, NOT = {}, {}, {}
P = "d-kartlar#"
KT = " | kart kısa zaman dilimi (1m-15m) için yazılmış, testte 4h/1d"


def kayit(kid, nt):
    def d(f):
        STRATEJILER[P + kid] = f
        NOT[P + kid] = nt
        return f
    return d


def kod_yok(kid, neden):
    KODLANMADI[P + kid] = neden


def _f(x):
    return pd.Series(x, index=x.index).fillna(False).astype(bool)


def kenar(s):
    s = _f(s)
    return s & ~s.shift(1, fill_value=False)


def son(s, n):
    """Son n barda (şimdiki dahil) bir kez bile doğru mu."""
    return _f(s).astype(float).rolling(n).max() > 0


def iki(f, df):
    """f(d) boğa tanımı (bool); ayı = aynası."""
    return {"long_giris": _f(f(df)), "short_giris": _f(f(_ayna(df)))}


def simetrik(kid, nt):
    def d(f):
        return kayit(kid, nt)(lambda df: iki(f, df))
    return d


def dm(d):
    """Dönüş mumu (boğa): pin bar (alt fitil) | boğa yutan | çekiç. Kartta mum tanımı yok -> ortak mum fonksiyonları."""
    return _f((pin_bar(d) == 1) | boga_yutan(d) | cekic(d))


def bolge_giris(d, alt, ust):
    """Bölge, önceki barda biliniyorsa şimdiki barın ona değmesi (oluşum barının kendisi sayılmaz)."""
    return _f(bolgede(d, alt.shift(1), ust.shift(1)))


def taze(d, alt, ust):
    a = alt.shift(1); u = ust.shift(1)
    t = _f(bolgede(d, a, u)) & a.notna()
    g = (a != a.shift(1)).cumsum()
    return t & (t.groupby(g).cumsum() == 1)


def htf_p(df):
    dt = df.index.to_series().diff().median()
    return "D" if dt <= pd.Timedelta("4h") else "W"


def rkir(d, t=0.0):
    r = range_tespit(d); a = _atr(d)
    up = r.aktif & (d.close > r.ust + t * a) & (d.close.shift(1) <= r.ust)
    dn = r.aktif & (d.close < r.alt - t * a) & (d.close.shift(1) >= r.alt)
    return _f(up), _f(dn)


def harm(df, mum, tipler=("gartley", "yarasa", "kelebek", "yengec")):
    h = harmonik(df)[list(tipler)]
    b = _f((h == 1).any(axis=1)); a = _f((h == -1).any(axis=1))
    if mum:
        n = V["pivot_n"]
        b = b & son(dm(df), n + 1); a = a & son(dm(_ayna(df)), n + 1)
    return b, a


def eq_supurme(d, onay=False):
    s = _f(esit_tepe_dip(d).dip.shift(1, fill_value=False) & (likidite_supurme(d) == 1))
    return (s.shift(1, fill_value=False) & (d.close > d.open)) if onay else s


# ===================================================================== 1482 - 1547
@kayit("1482.3", "kartta sayı yok; kanal=ortak_b.kanal; yakınlık V yakin_atr=0.5 ATR; hedef karşı bant (kapanışta çıkış)")
def s_1482_3(df):
    k = kanal(df); v = k.yon != 0
    return {"long_giris": _f(v & seviyeye_yakin(df, k.alt)), "short_giris": _f(v & seviyeye_yakin(df, k.ust)),
            "long_cikis": _f(df.high >= k.ust), "short_cikis": _f(df.low <= k.alt)}


@simetrik("1486.4", "doji oran 0.1 (ortak.doji varsayılan); range kenarı=ortak_b.range_kenari; 'uzaklaşma' = sonraki mumun yönlü kapanışı (close>open ve önceki kapanıştan yukarı)" + KT)
def f_1486_4(d):
    return _f((range_kenari(d).shift(1) == 1) & doji(d).shift(1) & (d.close > d.open) & (d.close > d.close.shift(1)))


@kayit("1491.1", "sahte kırılım = ortak_b.sahte_kirilim (k=3 bar, V sahte_k); stop kartta 'sahte kırılım ucu' ama motor yalnız ATR stop alır -> varsayılan 2xATR" + KT)
def s_1491_1(df):
    return {"long_giris": _f(sahte_kirilim(df, None, -1)), "short_giris": _f(sahte_kirilim(df, None, 1))}


@simetrik("1492.0", "ilk temas=seviyeye_yakin (0.5 ATR); ikinci temas retest_bakis=20 bar içinde; 'tutundu'=aradaki kapanışlar ilk temas seviyesi üstünde; tepki=close>open; seviye=ortak_b destek/direnç")
def f_1492_0(d):
    lv = destek_direnc_seviyeleri(d).destek
    tem = _f(seviyeye_yakin(d, lv)); yeni = tem & ~tem.shift(1, fill_value=False)
    b = V["retest_bakis"]
    ilk = son(yeni.shift(2, fill_value=False), b)
    lv1 = lv.where(yeni).ffill()
    return yeni & ilk & (d.close.rolling(b).min() >= lv1) & (d.close > d.open)


@simetrik("1497.1", "dinamik seviye = SMA(ma_uzun=50) veya son pivot dip (kartta periyot yok -> varsayılan); tepki = dönüş mumu (pin/yutan/çekiç) veya hacim artışı (asiri_hacim) + yön mumu" + KT)
def f_1497_1(d):
    ma = sma(d.close, V["ma_uzun"]); dip = son_pivotlar(d).dip1
    tepki = dm(d) | (_f(asiri_hacim(d)) & (d.close > d.open))
    yakin = ((d.close > ma) & seviyeye_yakin(d, ma)) | ((d.close > dip) & seviyeye_yakin(d, dip))
    return _f(yakin) & tepki


kod_yok("1506.0", "filtre: giriş yok (alt zaman dilimi long/short adayı kartta tanımlı değil; yalnız HTF yapı filtresi)")


@kayit("1506.1", "yapı değişimi = ortak_b.choch (kapanışla son onaylı pivot dip/tepe kırılımı, pivot_n=5)")
def s_1506_1(df):
    c = choch(df)
    return {"long_giris": _f(c == 1), "short_giris": _f(c == -1)}


@kayit("1506.2", "sahte kırılım = ortak_b.sahte_kirilim (k=3), belirgin seviye = en yakın S/R" + KT)
def s_1506_2(df):
    return {"long_giris": _f(sahte_kirilim(df, None, -1)), "short_giris": _f(sahte_kirilim(df, None, 1))}


@kayit("1509.0", "PRZ = ortak_b.harmonik (gartley/yarasa/kelebek/yengeç, tol %8); dönüş mumu = D pivotundan (pivot_n bar önce) onay barına kadar olan pencerede pin/yutan/çekiç (kartta mum tanımı yok)")
def s_1509_0(df):
    b, a = harm(df, True)
    return {"long_giris": b, "short_giris": a}


@kayit("1509.6", "1509.0 ile aynı (harmonik + dönüş mumu); maliyet/brüt-kâr şartı sinyal değil, kapatma kararı" + KT)
def s_1509_6(df):
    b, a = harm(df, True)
    return {"long_giris": b, "short_giris": a}


@kayit("1513.3", "pin bar fitil ucu 0.5 ATR (kart) içinde: ortak_b destek | yükselen trend çizgisi | fib 38.2/50/61.8 | SMA(ma_uzun=50; kartta periyot yok) | yuvarlak sayı; en az biri (skor>=1)")
def s_1513_3(df):
    def f(d, yv):
        tol = 0.5 * _atr(d); sr = destek_direnc_seviyeleri(d); tc = trend_cizgisi(d); fb = fib_seviyeleri(d)
        seviyeler = [sr.destek, tc.alt.where(tc.alt_egim > 0), fb.g382, fb.g500, fb.g618, sma(d.close, V["ma_uzun"]), yv]
        ok = pd.Series(False, index=d.index)
        for lv in seviyeler:
            ok = ok | ((d.low - lv).abs() <= tol)
        return _f((pin_bar(d) == 1) & ok)
    yv = yuvarlak_sayi(df).yakin
    return {"long_giris": f(df, yv), "short_giris": f(_ayna(df), -yv)}


@simetrik("1514.0", "eşit dip = ortak_b.esit_tepe_dip (0.25 ATR); süpürme = likidite_supurme (pivot altına iner, üstünde kapanır)" + KT)
def f_1514_0(d):
    return eq_supurme(d)


@simetrik("1514.1", "bölge = ortak_b.order_block (son karşıt mum, kırılım öncesi); tepki = dönüş mumu (pin/yutan/çekiç); stop varsayılan 2xATR (bölge dışı stop motorda yok)")
def f_1514_1(d):
    ob = order_block(d)
    return bolge_giris(d, ob.boga_alt, ob.boga_ust) & dm(d)


@kayit("1514.2", "denge = range_tespit orta çizgisi (%50); red = kapanışın orta çizginin geldiği taraftan öte yana geçememesi (kartta yön yok -> simetrik)")
def s_1514_2(df):
    r = range_tespit(df)
    sh = r.aktif & (df.high >= r.orta) & (df.close < r.orta) & (df.close.shift(1) < r.orta)
    lg = r.aktif & (df.low <= r.orta) & (df.close > r.orta) & (df.close.shift(1) > r.orta)
    return {"long_giris": _f(lg), "short_giris": _f(sh)}


@kayit("1522.0", "OTE bandı kartta 0.62-0.79 (V ote 0.618-0.786 yerine kart sayısı); tepki = dönüş mumu; çıkış kuralı kartta net değil -> varsayılan")
def s_1522_0(df):
    fb = fib_bolgesinde(df, 0.62, 0.79)
    return {"long_giris": _f((fb == 1) & dm(df)), "short_giris": _f((fb == -1) & dm(_ayna(df)))}


@kayit("1522.1", "stop avı = ortak_b.likidite_supurme (son onaylı pivot ötesine iğne, içeride kapanış)" + KT)
def s_1522_1(df):
    s = likidite_supurme(df)
    return {"long_giris": _f(s == 1), "short_giris": _f(s == -1)}


@kayit("1533.0", "yalnız short; kırılan destek yeniden testi = ortak_b.retest(yon=-1) + hacim düşük = hacim < SMA(hacim, hacim_n=20); 'sert düşüş' ek şartı eklenmedi (kartta ölçüt yok)")
def s_1533_0(df):
    return {"short_giris": _f(retest(df, None, -1) & (df.volume < sma(df.volume, V["hacim_n"])))}


@kayit("1534.3", "kanal = ortak_b.kanal (iki pivot paralel); yön+1: üst çizgiyi aşan kapanış long, yön-1: alt çizgiyi aşağı kapanış short; 'ikinci dokunuş' kanal tanımında zaten 2 pivot")
def s_1534_3(df):
    k = kanal(df); tc = trend_cizgisi(df)
    eg = tc.alt_egim.where(k.yon == 1, tc.ust_egim)
    return {"long_giris": _f((k.yon == 1) & kirilim(df, k.ust, 1, eg)), "short_giris": _f((k.yon == -1) & kirilim(df, k.alt, -1, eg))}


@kayit("1534.4", "pullback=ortak_b.geri_cekilme (EMA20/50); hacim azalıyor = hacim < SMA(hacim,20); RSI aşırı bölgeye girmemiş = rsi_alt(30)<RSI(14)<rsi_ust(70); kartta iki bacak sayımı yok" + KT)
def s_1534_4(df):
    g = geri_cekilme(df); r = rsi(df.close, V["rsi_n"]); ok = (df.volume < sma(df.volume, V["hacim_n"])) & (r > V["rsi_alt"]) & (r < V["rsi_ust"])
    return {"long_giris": _f((g == 1) & ok), "short_giris": _f((g == -1) & ok)}


kod_yok("1534.6", "tanımsız kavram: tam Elliott sayımı (ABC düzeltme dalga etiketleme)")


@kayit("1535.0", "güçlü trend = ortak_b.guclu_trend (ADX>=25) range_n=20 bar önce; range kırılımı = range_tespit & kapanış kutu dışı; kırılım yönünde giriş (kartta yön yok -> simetrik)")
def s_1535_0(df):
    up, dn = rkir(df); gt = _f(guclu_trend(df).shift(V["range_n"]) != 0)
    return {"long_giris": up & gt, "short_giris": dn & gt}


@simetrik("1535.1", "FVG = ortak_b.fvg (3 mum); bölgeye dönüş + tepki = dönüş mumu; kapanış öte yana geçince bölge geçersiz (fvg içinde)" + KT)
def f_1535_1(d):
    g = fvg(d)
    return bolge_giris(d, g.boga_alt, g.boga_ust) & dm(d)


@simetrik("1539.0", "taze = bölgeye ilk dokunuş; bölge = ortak_b.arz_talep_bolgesi (baz 3 bar <=1.5 ATR + itki mumu); mum şartı kartta yok")
def f_1539_0(d):
    z = arz_talep_bolgesi(d)
    return taze(d, z.boga_alt, z.boga_ust)


kod_yok("1539.1", "filtre: giriş yok (bölge birleştirme / çakışma derecesi özelliği; giriş sinyali yok)")


@kayit("1539.4", "trend = ortak_b.swing_yapisi (Dow, son 2 tepe+2 dip); giriş = yeni onaylı pivot dip daha yüksek (long) / yeni tepe daha alçak (short) oluştuğu bar")
def s_1539_4(df):
    s = son_pivotlar(df); y = swing_yapisi(df)
    yd = s.dip1_i != s.dip1_i.shift(1); yt = s.tepe1_i != s.tepe1_i.shift(1)
    return {"long_giris": _f((y == 1) & yd & (s.dip1 > s.dip2)), "short_giris": _f((y == -1) & yt & (s.tepe1 < s.tepe2))}


@simetrik("1539.5", "bölge = arz_talep_bolgesi (kartta 'önceden belirlenmiş bölge' tanımı yok); ilk mum gövde/kuyruk oranı = ortak_b.pin_bar" + KT)
def f_1539_5(d):
    z = arz_talep_bolgesi(d)
    return bolge_giris(d, z.boga_alt, z.boga_ust) & (pin_bar(d) == 1)


@kayit("1545.4", "bölge kartta %50-%61.8; 'dalga 2' = zigzag son bacağın geri çekilmesi (fib_bolgesinde); mum dönüşü = dönüş mumu")
def s_1545_4(df):
    fb = fib_bolgesinde(df, 0.5, 0.618)
    return {"long_giris": _f((fb == 1) & dm(df)), "short_giris": _f((fb == -1) & dm(_ayna(df)))}


@kayit("1545.5", "giriş = ortak_b.elliott dalga3 (0-1-2 kurulu + 1. dalga tepesi kırılımı); çıkış: 5 dalga itki tamamlanınca (itki5), kısmi kapama yerine tam çıkış (motor kısmi kapama bilmiyor)")
def s_1545_5(df):
    e = elliott(df)
    return {"long_giris": _f(e.dalga3 == 1), "short_giris": _f(e.dalga3 == -1), "long_cikis": _f(e.itki5 == 1), "short_cikis": _f(e.itki5 == -1)}


@kayit("1545.7", "kartta yalnız kısa giriş: elliott dalga3 == -1 (3. dalga aşağı kırılımı)" + KT)
def s_1545_7(df):
    return {"short_giris": _f(elliott(df).dalga3 == -1)}


@kayit("1547.0", "PRZ = ortak_b.harmonik (gartley/yarasa/kelebek/yengeç); stop X ötesi motorda ifade edilemiyor -> varsayılan 2xATR")
def s_1547_0(df):
    b, a = harm(df, False)
    return {"long_giris": b, "short_giris": a}


@simetrik("1547.2", "seviye = ortak_b destek; fitil: low seviyenin altı + kapanış üstü + pin_bar; fitil uzunluğu >= V yakin_atr (0.5) x ATR (kartta 'belirli kat' sayı yok)" + KT)
def f_1547_2(d):
    lv = destek_direnc_seviyeleri(d).destek.shift(1)
    alt_g = d[["open", "close"]].min(axis=1) - d.low
    return _f((d.low < lv) & (d.close > lv) & (pin_bar(d) == 1) & (alt_g >= V["yakin_atr"] * _atr(d).shift(1)))


@simetrik("1547.6", "çekiç/yutan mum + destek/direnç yakınlığı (0.5 ATR); stop/hedef ATR: kartta sayı yok -> varsayılan 2xATR stop" + KT)
def f_1547_6(d):
    return _f((cekic(d) | boga_yutan(d)) & seviyeye_yakin(d, destek_direnc_seviyeleri(d).destek))


# ===================================================================== 1555 - 1657
@simetrik("1555.0", "taze bölge = arz_talep_bolgesi'ne ilk dokunuş (ilk dönüş)")
def f_1555_0(d):
    z = arz_talep_bolgesi(d)
    return taze(d, z.boga_alt, z.boga_ust)


@simetrik("1555.3", "boşluk bölgesi = ortak_b.bosluk: [önceki high, açılış]; geçersizleşme kapanışla; bölgeye dönüş + dönüş mumu (tepki)")
def f_1555_3(d):
    z = _bolge_izle(d, bosluk(d) == 1, d.high.shift(1), d.open)
    return bolge_giris(d, z.alt, z.ust) & dm(d)


kod_yok("1555.4", "filtre: giriş yok (günlük bölgeyi saatlik mumla daraltma = bölge hassaslaştırma, giriş sinyali yok)")


@kayit("1555.5", "doji (oran 0.1) son zigzag bacağının %50 seviyesine yakın (0.5 ATR) = kararsızlık bölgesi [low,high]; bölgeye 2+ bar sonra dönüşte hareketin TERS yönünde giriş (formasyon_bekleme=20 bar geçerli)")
def s_1555_5(df):
    f = fib_seviyeleri(df); d0 = _f(doji(df) & seviyeye_yakin(df, f.g500)); lim = V["formasyon_bekleme"]
    lo = df.low.where(d0).ffill(limit=lim); hi = df.high.where(d0).ffill(limit=lim); y = f.yon.where(d0).ffill(limit=lim)
    t = _f(bolgede(df, lo.shift(2), hi.shift(2)))
    return {"long_giris": t & (y.shift(2) == -1), "short_giris": t & (y.shift(2) == 1)}


@kayit("1556.4", "dağıtım/birikim = ortak_b.birikim (range + önceki hareket + OBV); dağıtım olay başı short, birikim long (kart 'dağıtım/birikim' simetrik)" + KT)
def s_1556_4(df):
    b = birikim(df)
    return {"long_giris": kenar(b.birikim), "short_giris": kenar(b.dagitim)}


@kayit("1565.1", "ABCD = ortak_b.harmonik 'abcd' (C=AB'nin .382-.886'sı, CD=AB); D tamamlandığında giriş; kartta oran net değil -> ortak tanım")
def s_1565_1(df):
    h = harmonik(df).abcd
    return {"long_giris": _f(h == 1), "short_giris": _f(h == -1)}


def _yuvarlak_kir(df):
    y = yuvarlak_sayi(df)
    return {"long_giris": _f(kirilim(df, y.ust, 1)), "short_giris": _f(kirilim(df, y.alt, -1))}


@kayit("1568.2", "yuvarlak sayı = ortak_b.yuvarlak_sayi (adım = büyüklük basamağının onda biri); kapanışla kırılım; yön simetrik" + KT)
def s_1568_2(df):
    return _yuvarlak_kir(df)


kod_yok("1575.1", "filtre: giriş yok (P/b hacim profili şekli yalnız yön filtresi; giriş koşulu yok)")


@kayit("1575.5", "direnç kırılımı (ortak_b.kirilim, en yakın direnç) + hacim teyidi (hacim > 1.5 x önceki 20 bar ort.); yalnız long (kart direnç kırılması); profilde düşük-hacim boşluğu şartı eklenmedi")
def s_1575_5(df):
    return {"long_giris": _f(kirilim(df, None, 1) & hacim_teyidi(df))}


kod_yok("1579.0", "tanımsız kavram: TPO / piyasa profili tek fiyat satırı (OHLCV'de yok)")


@kayit("1579.5", "kırılan seviye = ortak_b direnç, güçlü (dokunuş>=3), değer alanı içinde (hacim_profili val-vah: 'yüksek profil hacmi' yaklaşığı) + sahte_kirilim; simetrik" + KT)
def s_1579_5(df):
    def f(d):  # ayı sinyali
        sr = destek_direnc_seviyeleri(d); lv = sr.direnc; hp = hacim_profili(d)
        ici = (lv.shift(1) <= hp.vah.shift(1)) & (lv.shift(1) >= hp.val.shift(1))
        return _f(sahte_kirilim(d, lv, 1) & (sr.direnc_dokunus.shift(1) >= 3) & ici)
    return {"short_giris": f(df), "long_giris": f(_ayna(df))}


kod_yok("1579.6", "filtre: giriş yok (kartta kesin kural yok, yalnız uyarı filtresi)")


@kayit("1580.4", "kırılım sonrası geri çekilmede yeniden test = ortak_b.retest (20 bar, 0.5 ATR); simetrik" + KT)
def s_1580_4(df):
    return {"long_giris": _f(retest(df, None, 1)), "short_giris": _f(retest(df, None, -1))}


kod_yok("1587.0", "filtre: giriş yok (alt TF aday sinyali kartta tanımlı değil; yalnız HTF yön filtresi)")


@kayit("1587.2", "başarısız kırılım = ortak_b.sahte_kirilim (k=3 bar), en yakın S/R; stop kırılım ucu motorda yok -> varsayılan")
def s_1587_2(df):
    return {"long_giris": _f(sahte_kirilim(df, None, -1)), "short_giris": _f(sahte_kirilim(df, None, 1))}


@simetrik("1608.2", "anahtar seviye = ortak_b destek veya SMA(ma_uzun=50); pin_bar fitili seviye dışına taşar, gövde içeride; ertesi bar teyit = close>open; giriş teyit mumunda")
def f_1608_2(d):
    sr = destek_direnc_seviyeleri(d); gov = d[["open", "close"]].min(axis=1); ok = pd.Series(False, index=d.index)
    for lv in (sr.destek.shift(1), sma(d.close, V["ma_uzun"]).shift(1)):
        ok = ok | ((d.low < lv) & (gov > lv))
    return _f(((pin_bar(d) == 1) & ok).shift(1, fill_value=False) & (d.close > d.open))


@simetrik("1608.4", "2 ardışık pin_bar (kart 2-3: alt sınır 2) aynı seviyede (destek 0.5 ATR); seviyeden ters yön giriş")
def f_1608_4(d):
    p = pin_bar(d) == 1
    return _f(p & p.shift(1, fill_value=False) & seviyeye_yakin(d, destek_direnc_seviyeleri(d).destek))


kod_yok("1613.2", "filtre: giriş yok (kovalama filtresi; kendi giriş sinyali yok)")
kod_yok("1615.3", "saat penceresi (Z)")


@kayit("1618.5", "uç nokta = kapanışın SMA(ma_kisa=20)'dan atr_kat(2.0) x ATR sapması (kartın önerdiği ATR sapma tanımı, katsayı varsayılan); ortalamaya dönüşte çıkış" + KT)
def s_1618_5(df):
    m = sma(df.close, V["ma_kisa"]); a = _atr(df) * V["atr_kat"]
    return {"long_giris": _f(df.close < m - a), "short_giris": _f(df.close > m + a), "long_cikis": _f(df.close >= m), "short_cikis": _f(df.close <= m)}


@kayit("1622.0", "kırılım sonrası seviyeye dönüp tutunma = ortak_b.retest (20 bar, 0.5 ATR); simetrik")
def s_1622_0(df):
    return {"long_giris": _f(retest(df, None, 1)), "short_giris": _f(retest(df, None, -1))}


kod_yok("1626.1", "filtre: giriş yok (rejim ayrımı; giriş sinyali yok)")


@simetrik("1636.0", "FVG = ortak_b.fvg; bölgeye geri dönüş + tepki (dönüş mumu); yön = FVG yönü (kartta 'ters yönde' ifadesi belirsiz)")
def f_1636_0(d):
    g = fvg(d)
    return bolge_giris(d, g.boga_alt, g.boga_ust) & dm(d)


@kayit("1636.1", "likidite süpürmesi = ortak_b.likidite_supurme; stop süpürme ucu motorda yok -> varsayılan" + KT)
def s_1636_1(df):
    s = likidite_supurme(df)
    return {"long_giris": _f(s == 1), "short_giris": _f(s == -1)}


@kayit("1636.3", "HTF yapı yönü = son yapı kırılımı (htf_uygula, 1d veride haftalık; 4h'de günlük); LTF: order_block bölgesine geri dönüş (son 10 bar) + aynı yönde bos")
def s_1636_3(df):
    y = htf_uygula(df, htf_p(df), lambda h: yapi_kirilimi(h).yon); ob = order_block(df); b = bos(df); n = V["ob_bakis"]
    zb = son(bolge_giris(df, ob.boga_alt, ob.boga_ust), n); za = son(bolge_giris(df, ob.ayi_alt, ob.ayi_ust), n)
    return {"long_giris": _f((y == 1) & (b == 1) & zb), "short_giris": _f((y == -1) & (b == -1) & za)}


@simetrik("1636.4", "FVG bölgesinin %50'sine (orta) geri dönüş + orta üstünde kapanış (tepki)" + KT)
def f_1636_4(d):
    g = fvg(d); o = ((g.boga_alt + g.boga_ust) / 2).shift(1)
    return _f((d.low <= o) & (d.close > o))


@simetrik("1636.5", "HTF (haftalık/günlük) FVG bölgesi (htf_uygula+fvg) ile ortak_b destek yakınlığının (0.5 ATR) üst üste gelmesi; fiyat bölgede")
def f_1636_5(d):
    a = htf_uygula(d, htf_p(d), lambda h: fvg(h)[["boga_alt", "boga_ust"]])
    return _f(bolgede(d, a.boga_alt, a.boga_ust) & seviyeye_yakin(d, destek_direnc_seviyeleri(d).destek))


@kayit("1643.2", "trend rejimi (ADX>=25): EMA20/50 kesişimi; aralık rejimi (range_tespit aktif, ADX<25): range_kenari alt/üst kenar dönüşü; MA türü/periyodu kartta yok -> EMA ma_kisa/ma_uzun")
def s_1643_2(df):
    e1 = ema(df.close, V["ma_kisa"]); e2 = ema(df.close, V["ma_uzun"]); g = guclu_trend(df) != 0; r = range_kenari(df)
    return {"long_giris": _f((yukari_kesti(e1, e2) & g) | (r == 1)), "short_giris": _f((asagi_kesti(e1, e2) & g) | (r == -1))}


@kayit("1650.1", "geri çekilme bandı kartta %33-%67 (1/3-2/3); onay = dönüş mumu; stop itki başlangıcı motorda yok -> varsayılan")
def s_1650_1(df):
    fb = fib_bolgesinde(df, 0.33, 0.67)
    return {"long_giris": _f((fb == 1) & dm(df)), "short_giris": _f((fb == -1) & dm(_ayna(df)))}


def _fib382_618(df):
    fb = fib_bolgesinde(df, 0.382, 0.618)
    return {"long_giris": _f((fb == 1) & dm(df)), "short_giris": _f((fb == -1) & dm(_ayna(df)))}


@kayit("1651.0", "fib 0.382-0.618 (kart) bandı + dönüş mumu; 'seviye dışı kapanış geçersiz' = fib_bolgesinde bandı")
def s_1651_0(df):
    return _fib382_618(df)


@kayit("1654.1", "EQH/EQL = esit_tepe_dip (0.25 ATR) + likidite_supurme (fitille geçip kapanışla geri)")
def s_1654_1(df):
    return iki(lambda d: eq_supurme(d), df)


@simetrik("1654.2", "order_block bölgesine geri dönüş + dönüş mumu; 'taze teşvik' ölçütü kartta yok -> eklenmedi")
def f_1654_2(d):
    ob = order_block(d)
    return bolge_giris(d, ob.boga_alt, ob.boga_ust) & dm(d)


@simetrik("1654.4", "3 mum boşluğu = ortak_b.fvg; bölgeye dönüş + dönüş mumu; yön = bölge yönü")
def f_1654_4(d):
    g = fvg(d)
    return bolge_giris(d, g.boga_alt, g.boga_ust) & dm(d)


@simetrik("1654.5", "order_block bölgesine son 10 barda (ob_bakis) değilmiş + aynı yönde CHoCH; üst TF ve 1m-5m aynı seri kullanıldı" + KT)
def f_1654_5(d):
    ob = order_block(d)
    return son(bolge_giris(d, ob.boga_alt, ob.boga_ust), V["ob_bakis"]) & (choch(d) == 1)


@kayit("1655.0", "sahte kırılım (ayı: direnç) taşma oranı = (k=3 bar içi tepe - kırılan seviye) / son range genişliği (range_tespit ust-alt); 'standart' = 0.5-1; yalnız standart sınıf girer; simetrik" + KT)
def s_1655_0(df):
    def f(d):
        sr = destek_direnc_seviyeleri(d); lv = sr.direnc; k = V["sahte_k"]
        ks = lv.shift(1).where(kirilim(d, lv, 1)).ffill(limit=k)
        r = range_tespit(d); oran = (d.high.rolling(k + 1).max() - ks) / (r.ust - r.alt)
        return _f(sahte_kirilim(d, lv, 1) & (oran >= 0.5) & (oran <= 1.0))
    return {"short_giris": f(df), "long_giris": f(_ayna(df))}


@kayit("1655.2", "QML/baş-omuz = ortak_b.bas_omuz (short, boyun kırılımı) ve ters_bas_omuz (long); baş ucu stop'u motorda yok -> varsayılan 2xATR")
def s_1655_2(df):
    return {"short_giris": _f(bas_omuz(df).sinyal), "long_giris": _f(ters_bas_omuz(df).sinyal)}


@kayit("1657.0", "'seviyenin hemen altı' = yuvarlak seviye (üst) - V yakin_atr(0.5) x ATR (kartta segment genişliği yok); bu seviyenin yukarı kapanışla kırılımı; yalnız long" + KT)
def s_1657_0(df):
    lv = yuvarlak_sayi(df).ust - V["yakin_atr"] * _atr(df)
    return {"long_giris": _f(kirilim(df, lv, 1))}


STRATEJILER[P + "1657.1"] = s_1514_2
NOT[P + "1657.1"] = "sıkışma kutusu = range_tespit; orta çizgi tepkisi 1514.2 ile aynı (orta çizgiden red); kenar karşılaştırması ölçüm, giriş değil"


@simetrik("1657.2", "ilk temas (taze seviye): ortak_b destek seviyesine ilk dokunuş (0.5 ATR) + kapanış üstü; n-inci test karşılaştırması ölçüm")
def f_1657_2(d):
    lv = destek_direnc_seviyeleri(d).destek.shift(1)
    t = _f(seviyeye_yakin(d, lv) & (d.close > lv)) & lv.notna(); g = (lv != lv.shift(1)).cumsum()
    return t & (t.groupby(g).cumsum() == 1)


kod_yok("1657.4", "filtre: giriş yok (yön/giriş koşulu yok; 'tik' tanımsız, yalnız olay sonrası dağılım ölçümü)")


@simetrik("1659.1", "test sayısı eşiği kartta yok -> 'güçlü seviye' = dokunuş >= 3 (tanimlar.md); giriş = o seviyenin kapanışla kırılımı (kırılım yönünde)")
def f_1659_1(d):
    sr = destek_direnc_seviyeleri(d)
    return _f(kirilim(d, sr.direnc, 1) & (sr.direnc_dokunus.shift(1) >= 3))


@kayit("1659.2", "aralık kırılımı = range_tespit kutusunun V yakin_atr(0.5) x ATR dışında kapanış (kartta ATR katı yok -> varsayılan); simetrik")
def s_1659_2(df):
    up, dn = rkir(df, V["yakin_atr"])
    return {"long_giris": up, "short_giris": dn}


@kayit("1662.0", "grid adım sayısı kartta yok; tek pozisyon motorunda range_kenari alt kenar alım / üst kenar satım olarak indirgendi (yalnız range rejiminde)")
def s_1662_0(df):
    r = range_kenari(df)
    return {"long_giris": _f(r == 1), "short_giris": _f(r == -1)}


@kayit("1673.3", "basit kırılım = Donchian(kanal_n=20) kapanış kırılımı, simetrik")
def s_1673_3(df):
    u, l = donchian(df, V["kanal_n"])
    return {"long_giris": _f(df.close > u), "short_giris": _f(df.close < l)}


@kayit("1678.6", "formasyon kırılımları: bayrak (yon), kama kırılımı, üçgen kırılımı, kanal kırılımı (kanal yönünde), kulplu fincan sinyali (long); hepsi ortak_b tanımları, OR")
def s_1678_6(df):
    bay = bayrak(df).yon; km = kama(df).kirilim; uc = ucgen(df).kirilim; k = kanal(df); tc = trend_cizgisi(df)
    eg = tc.alt_egim.where(k.yon == 1, tc.ust_egim)
    kl = (k.yon == 1) & kirilim(df, k.ust, 1, eg); ks = (k.yon == -1) & kirilim(df, k.alt, -1, eg)
    return {"long_giris": _f((bay == 1) | (km == 1) | (uc == 1) | kl | fincan_kulp(df).sinyal), "short_giris": _f((bay == -1) | (km == -1) | (uc == -1) | ks)}


@kayit("1682.0", "önceki düşüş = son 40 barda trend_yonu==-1; dönüş formasyonu = çift dip veya ters baş-omuz sinyali (son 40 bar); direnç kırılıp yeniden testte tutunma = retest(+1); yalnız long")
def s_1682_0(df):
    n = V["formasyon_bekleme"] + V["retest_bakis"]
    dus = son(trend_yonu(df) == -1, n); frm = son(cift_dip(df).sinyal | ters_bas_omuz(df).sinyal, n)
    return {"long_giris": _f(retest(df, None, 1) & dus & frm)}


kod_yok("1692.0", "saat penceresi (Z)")
kod_yok("1692.1", "vadeli verisi yok (F)")
kod_yok("1694.0", "filtre: giriş yok (hedef konfluansı sinyal filtresi; kendi giriş sinyali yok)")


@kayit("1694.5", "son zigzag bacağının 0.786 geri çekilmesi (trend yönü) veya 1.272 uzantısı (ters yön) seviyesine yakınlık (0.5 ATR) + dönüş mumu (tepki sonrası ilk mum); yön kartta belirsiz -> bu yorum" + KT)
def s_1694_5(df):
    f = fib_seviyeleri(df); y = f.yon
    ug = dm(df); ua = dm(_ayna(df))
    g786 = _f(seviyeye_yakin(df, f.g786)); u1272 = _f(seviyeye_yakin(df, f.u1272))
    return {"long_giris": _f(((g786 & (y == 1)) | (u1272 & (y == -1))) & ug), "short_giris": _f(((g786 & (y == -1)) | (u1272 & (y == 1))) & ua)}


kod_yok("1697.0", "saat penceresi (Z)")


@simetrik("1697.1", "order_block bölgesi (son düşüş mumu) + geri dönüşte yukarı tepki = dönüş mumu")
def f_1697_1(d):
    ob = order_block(d)
    return bolge_giris(d, ob.boga_alt, ob.boga_ust) & dm(d)


@simetrik("1697.2", "FVG (3 mum) bölgesine dönüş + tepki (dönüş mumu)" + KT)
def f_1697_2(d):
    g = fvg(d)
    return bolge_giris(d, g.boga_alt, g.boga_ust) & dm(d)


@kayit("1697.3", "EQH/EQL = esit_tepe_dip (tol 0.25 ATR); seviyenin aşılıp ters kapanış = likidite_supurme")
def s_1697_3(df):
    return iki(lambda d: eq_supurme(d), df)


@kayit("1697.4", "önceki gün H/L = ortak_b.onceki_seviyeler('D'); seviyeye yakınlık (0.5 ATR) + kapanışın seviyenin geri tarafında kalması = red; ters yönde giriş")
def s_1697_4(df):
    o = onceki_seviyeler(df, "D")
    return {"short_giris": _f(seviyeye_yakin(df, o.yuksek) & (df.close < o.yuksek)), "long_giris": _f(seviyeye_yakin(df, o.dusuk) & (df.close > o.dusuk))}


kod_yok("1697.6", "saat penceresi (Z)")


@kayit("1698.0", "RSI(14) serisine ortak_b.trend_cizgisi (pivot_n=5) çizilir; RSI düşen çizgiyi yukarı kırarsa long, yükselen çizgiyi aşağı kırarsa short (kartta yön belirsiz)")
def s_1698_0(df):
    r = rsi(df.close, V["rsi_n"]); d2 = df.assign(open=r, high=r, low=r, close=r); tc = trend_cizgisi(d2)
    return {"long_giris": _f(kirilim(d2, tc.ust, 1, tc.ust_egim) & (tc.ust_egim < 0)), "short_giris": _f(kirilim(d2, tc.alt, -1, tc.alt_egim) & (tc.alt_egim > 0))}


@kayit("1701.3", "trend duvarı = ortak_b S/R seviyesi; giriş = kapanışla kırılım (long/short) VEYA seviyeden sıçrama (destekte boğa dönüş mumu long, dirençte ayı dönüş mumu short)")
def s_1701_3(df):
    sr = destek_direnc_seviyeleri(df)
    lg = kirilim(df, None, 1) | (seviyeye_yakin(df, sr.destek) & dm(df)); sh = kirilim(df, None, -1) | (seviyeye_yakin(df, sr.direnc) & dm(_ayna(df)))
    return {"long_giris": _f(lg), "short_giris": _f(sh)}


@kayit("1701.5", "trend çizgisi = ortak_b.trend_cizgisi (iki pivot); yükselen çizgi (eğim>0) dokunuşu + dönüş mumu long; düşen çizgi short; stop çizgi ötesi motorda yok -> varsayılan")
def s_1701_5(df):
    tc = trend_cizgisi(df)
    return {"long_giris": _f((tc.alt_egim > 0) & seviyeye_yakin(df, tc.alt) & dm(df)), "short_giris": _f((tc.ust_egim < 0) & seviyeye_yakin(df, tc.ust) & dm(_ayna(df)))}


@kayit("1712.0", "hacim profili = ortak_b.hacim_profili (50 bar, 24 dilim, %70); değer alanı dışı hacimli (hacim_teyidi) kapanış kırılımı; değer alanına dönüşte çıkış (iptal)")
def s_1712_0(df):
    hp = hacim_profili(df); ht = hacim_teyidi(df)
    return {"long_giris": _f(kirilim(df, hp.vah, 1) & ht), "short_giris": _f(kirilim(df, hp.val, -1) & ht),
            "long_cikis": _f(df.close < hp.vah.shift(1)), "short_cikis": _f(df.close > hp.val.shift(1))}


@kayit("1712.3", "regresyon kanalı yerine ortak_b.kanal (pivot paralel kanal, kartta 100 bar regresyon ortak'ta yok); bandı aşıp içeri kapanış = ters yön; kanal eğimi güçlü (ADX>=25) ise işlem yok")
def s_1712_3(df):
    k = kanal(df); y = guclu_trend(df) == 0
    return {"long_giris": _f(y & (df.low < k.alt.shift(1)) & (df.close > k.alt.shift(1))), "short_giris": _f(y & (df.high > k.ust.shift(1)) & (df.close < k.ust.shift(1)))}


@kayit("1713.0", "PRZ = ortak_b.harmonik (gartley/yarasa/kelebek/yengeç); tepki = D pivotundan onay barına kadar pencerede dönüş mumu")
def s_1713_0(df):
    b, a = harm(df, True)
    return {"long_giris": b, "short_giris": a}


@kayit("1713.2", "C = zigzag son pivot, BC/AB 0.618 veya 0.786 (±harmonik_tol %8); AB yönünde giriş; hedef = C + 1.272 x AB (V fib_uzanti ilk değer; kartta 1.27 veya 1.618 -> ilki), kısmi kapama yerine tam çıkış")
def s_1713_2(df):
    z = zigzag(df); ab = z.p2 - z.p3; r = (z.p1 - z.p2).abs() / ab.abs(); tol = V["harmonik_tol"]
    yeni = (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1))
    ok = yeni & (((r - 0.618).abs() <= tol * 0.618) | ((r - 0.786).abs() <= tol * 0.786)) & (ab * (z.p2 - z.p1) > 0)
    lg = _f(ok & (ab > 0)); sh = _f(ok & (ab < 0)); k = V["fib_uzanti"][0]
    hd = (z.p1 + k * ab).where(ok).ffill(); hs = hd
    return {"long_giris": lg, "short_giris": sh, "long_cikis": _f(df.high >= hd), "short_cikis": _f(df.low <= hs)}


kod_yok("1713.3", "tanımsız kavram: üç sürücü (Three Drives) ortak_b'de tanımlı değil")


@kayit("1713.4", "harmonik (4 tip) sinyali, yalnız D noktası tüm zamanların yeni yüksek (ayı) / düşüğü (boğa) iken (D pivot barında cummax/cummin)")
def s_1713_4(df):
    z = zigzag(df); n = V["pivot_n"]; b, a = harm(df, False)
    yeni_yuksek = _f(z.p1 >= df.high.cummax().shift(n)); yeni_dusuk = _f(z.p1 <= df.low.cummin().shift(n))
    return {"long_giris": b & yeni_dusuk, "short_giris": a & yeni_yuksek}


@kayit("1713.6", "harmonik PRZ + D pivot penceresinde (pivot_n+1 bar) dönüş mumu; dar stop motorda yok -> varsayılan" + KT)
def s_1713_6(df):
    b, a = harm(df, True)
    return {"long_giris": b, "short_giris": a}


kod_yok("1715.0", "filtre: giriş yok (kartta yalnız rejime göre mod ayrımı; giriş kuralı yok)")


kod_yok("1717.1", "filtre: giriş yok (taban süresi sınırı bölge geçerlilik/sıralama filtresi)")
kod_yok("1717.4", "saat penceresi (Z)")
kod_yok("1720.1", "çoklu varlık (M)")
kod_yok("1720.2", "çoklu varlık (M)")
kod_yok("1724.4", "filtre: giriş yok (seviye geçerlilik filtresi)")


@kayit("1724.5", "kırılım sonrası yeniden test = ortak_b.retest (20 bar, 0.5 ATR bölge = V yakin_atr); bekleyen stop emri yerine retest barı kapanışı")
def s_1724_5(df):
    return {"long_giris": _f(retest(df, None, 1)), "short_giris": _f(retest(df, None, -1))}


@kayit("1735.4", "yatay rejim (range_kenari): kenar dönüşü; trend rejimi (ADX>=25): geri_cekilme (EMA20/50) devamı")
def s_1735_4(df):
    r = range_kenari(df); g = geri_cekilme(df); t = guclu_trend(df) != 0
    return {"long_giris": _f((r == 1) | ((g == 1) & t)), "short_giris": _f((r == -1) | ((g == -1) & t))}


# ===================================================================== 1741 - 1964
@kayit("1741.1", "formasyon = çekiç/boğa yutan (long), kayan yıldız/ayı yutan (short); seviye = ortak_b destek/direnç yakınlığı (0.5 ATR)")
def s_1741_1(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": _f((cekic(df) | boga_yutan(df)) & seviyeye_yakin(df, sr.destek)), "short_giris": _f((kayan_yildiz(df) | ayi_yutan(df)) & seviyeye_yakin(df, sr.direnc))}


@kayit("1741.5", "trend = ortak.trend_yonu (önceki barda); N mum kartta yok -> trend_yonu tanımı; çekiç (düşüş sonrası long), kayan yıldız (yükseliş sonrası short)")
def s_1741_5(df):
    t = trend_yonu(df).shift(1)
    return {"long_giris": _f(cekic(df) & (t == -1)), "short_giris": _f(kayan_yildiz(df) & (t == 1))}


@kayit("1743.0", "güçlü trend = guclu_trend (ADX>=25) sonrası dar aralıklı mum (ortak.nr 7); onun yüksek/düşüğünün kırılması trend yönünde; hedef kartta yok")
def s_1743_0(df):
    n = nr(df, 7).shift(1, fill_value=False); g = guclu_trend(df).shift(1)
    return {"long_giris": _f(n & (g == 1) & (df.close > df.high.shift(1))), "short_giris": _f(n & (g == -1) & (df.close < df.low.shift(1)))}


@kayit("1743.1", "çift tepe/dip = ortak_b.cift_tepe / cift_dip (boyun kırılımı sinyali); stop ikinci tepe ötesi motorda yok -> varsayılan")
def s_1743_1(df):
    return {"short_giris": _f(cift_tepe(df).sinyal), "long_giris": _f(cift_dip(df).sinyal)}


kod_yok("1751.0", "filtre: giriş yok (desen oran toleransı parametre kuralı; giriş sinyali yok)")
kod_yok("1752.2", "filtre: giriş yok (gösterge uzunluğu ayarlama; giriş sinyali yok, Hilbert/otokorelasyon döngü ölçümü de tanımsız)")
kod_yok("1758.0", "tanımsız kavram: kartta oran listesi kitaba bırakılmış; 'bağımsız Fibonacci seviyeleri kümesi' için ortak_b'de birden çok bacak tanımı yok")


@kayit("1758.2", "AB=CD = ortak_b.harmonik 'abcd' (CD=AB ±%8); D'de reddedilince ters yön (D onaylandığı bar)")
def s_1758_2(df):
    h = harmonik(df).abcd
    return {"long_giris": _f(h == 1), "short_giris": _f(h == -1)}


@kayit("1778.3", "üç tepe = ortak_b.cift_tepe(adet=3) boyun kırılımı; yalnız short")
def s_1778_3(df):
    return {"short_giris": _f(cift_tepe(df, adet=3).sinyal)}


@kayit("1785.0", "kutu = ortak_b.range_tespit; kutu kenarına en az 2 dokunuş (son range_n barda range_kenari!=0 sayısı>=2; kart 'birden fazla'); kırılım yönünde giriş" + KT)
def s_1785_0(df):
    up, dn = rkir(df); t = (range_kenari(df) != 0).astype(float).rolling(V["range_n"]).sum().shift(1) >= 2
    return {"long_giris": up & t, "short_giris": dn & t}


kod_yok("1786.2", "filtre: giriş yok (yön onayı filtresi; sinyal kartta yok)")


@kayit("1790.3", "trend = ortak.trend_yonu; tetik = kapanışla son onaylı pivot tepe (yükselişte) / dip (düşüşte) kırılımı; swing 5 bar (V pivot_n; kart 3 veya 5 test edilsin diyor)")
def s_1790_3(df):
    s = son_pivotlar(df); t = trend_yonu(df)
    return {"long_giris": _f((t == 1) & kirilim(df, s.tepe1, 1)), "short_giris": _f((t == -1) & kirilim(df, s.dip1, -1))}


kod_yok("1801.1", "filtre: giriş yok (kısmi kapama hedefi; çıkış kuralı)")
kod_yok("1801.2", "filtre: giriş yok (hedef/R:R hesabı)")
kod_yok("1801.5", "filtre: giriş yok (sahte kırılım stratejisine ek doğrulama bağlamı)")


@simetrik("1803.1", "pin_bar (alt fitil) + trend_yonu (ortak) yönünde + seviye = ortak_b destek yakınlığı (0.5 ATR)")
def f_1803_1(d):
    return _f((pin_bar(d) == 1) & (trend_yonu(d) == 1) & seviyeye_yakin(d, destek_direnc_seviyeleri(d).destek))


@kayit("1803.2", "OB = ortak_b.order_block bölgesine geri dönüş; güçlü trend (ADX>=25) sonrası; sıkışma (sikisma) sırasında kullanılmaz; kenar girişi yerine bölgeye değme")
def s_1803_2(df):
    ob = order_block(df); g = guclu_trend(df).shift(1); ns = ~_f(sikisma(df))
    return {"long_giris": _f(bolge_giris(df, ob.boga_alt, ob.boga_ust) & (g == 1) & ns), "short_giris": _f(bolge_giris(df, ob.ayi_alt, ob.ayi_ust) & (g == -1) & ns)}


STRATEJILER[P + "1809.4"] = s_1568_2
NOT[P + "1809.4"] = "yuvarlak seviye (ortak_b.yuvarlak_sayi) kapanış kırılımı; 'stop yoğunluk seviyesi' ölçüt kartta yok, yalnız yuvarlak seviye kategorisi" + KT


@kayit("1810.0", "5. dalga = ortak_b.elliott itki5==1 + RSI ayı uyumsuzluğu (divergence 'ayi', son iki pivot tepe; kart '3. dalgaya göre' yaklaşığı); yalnız short")
def s_1810_0(df):
    return {"short_giris": _f((elliott(df).itki5 == 1) & divergence(df, "rsi").ayi)}


@kayit("1810.3", "3. dalga kırılımı = ortak_b.elliott dalga3 (itki ve ABC etiketi yerine yalnız 3 değişmez kural)" + KT)
def s_1810_3(df):
    e = elliott(df)
    return {"long_giris": _f(e.dalga3 == 1), "short_giris": _f(e.dalga3 == -1)}


@kayit("1820.0", "PRZ = ortak_b.harmonik (Gartley d=.786, Yarasa .886, Kelebek 1.27-1.618, Yengeç 1.618); dönüş mumu D pivot penceresinde (pivot_n+1 bar)")
def s_1820_0(df):
    b, a = harm(df, True)
    return {"long_giris": b, "short_giris": a}


@kayit("1820.4", "1820.0 ile aynı; TP1 çıkışı varsayılan" + KT)
def s_1820_4(df):
    b, a = harm(df, True)
    return {"long_giris": b, "short_giris": a}


kod_yok("1822.0", "filtre: giriş yok (S/R'yi bölge sayma tanımı; giriş sinyali yok)")
kod_yok("1822.1", "filtre: giriş yok (n'inci testte sinyal ağırlığı azaltma)")


@kayit("1822.2", "yükselen üçgen kırılımı (ucgen.yukselen aktif iken yukarı) long, alçalan üçgen aşağı kırılım short; kapanış + hacim teyidi (hacim_teyidi); onaysız = giriş yok" + KT)
def s_1822_2(df):
    u = ucgen(df); ht = hacim_teyidi(df)
    return {"long_giris": _f((u.kirilim == 1) & u.yukselen.shift(1, fill_value=False) & ht), "short_giris": _f((u.kirilim == -1) & u.alcalan.shift(1, fill_value=False) & ht)}


@kayit("1827.1", "başarısız kırılım = ortak_b.sahte_kirilim (en yakın S/R; trend çizgisi kırılımı ayrıca eklenmedi); stop kırılım mumu dışı motorda yok" + KT)
def s_1827_1(df):
    return {"long_giris": _f(sahte_kirilim(df, None, -1)), "short_giris": _f(sahte_kirilim(df, None, 1))}


kod_yok("1847.2", "filtre: giriş yok (kademeli giriş / pozisyon yönetimi)")


@kayit("1847.5", "HTF yapı = htf_uygula(swing_yapisi) (1d'de haftalık, 4h'de günlük); giriş = geri_cekilme (EMA20/50) devamı HTF yönünde")
def s_1847_5(df):
    y = htf_uygula(df, htf_p(df), swing_yapisi); g = geri_cekilme(df)
    return {"long_giris": _f((y == 1) & (g == 1)), "short_giris": _f((y == -1) & (g == -1))}


@simetrik("1856.0", "fib 38.2-61.8 bandı (fib_bolgesinde) + bölgede destek (0.5 ATR) veya SMA(ma_uzun=50) çakışması + dönüş mumu (15m teyit = dönüş mumu)")
def f_1856_0(d):
    fb = fib_bolgesinde(d, 0.382, 0.618) == 1
    return _f(fb & (seviyeye_yakin(d, destek_direnc_seviyeleri(d).destek) | seviyeye_yakin(d, sma(d.close, V["ma_uzun"]))) & dm(d))


@kayit("1857.0", "AB=CD = ortak_b.harmonik 'abcd' (tol %8); D yakınında ters yön")
def s_1857_0(df):
    h = harmonik(df).abcd
    return {"long_giris": _f(h == 1), "short_giris": _f(h == -1)}


@kayit("1857.1", "harmonik oran kümeleri = harmonik (gartley/yarasa/kelebek/yengeç, tol %8); PRZ'de karşı yön")
def s_1857_1(df):
    b, a = harm(df, False)
    return {"long_giris": b, "short_giris": a}


@kayit("1857.4", "fib 0.382-0.618 (kart) + dönüş mumu; hedef = bacak ucu (fib_seviyeleri.uc, sinyal anında kilitli, ffill)")
def s_1857_4(df):
    r = _fib382_618(df); f = fib_seviyeleri(df)
    hl = f.uc.where(r["long_giris"]).ffill(); hs = f.uc.where(r["short_giris"]).ffill()
    return {**r, "long_cikis": _f(df.high >= hl), "short_cikis": _f(df.low <= hs)}


@kayit("1864.0", "boğa FVG ile boğa OB bölgelerinin kesişimi; likidite alımı (likidite_supurme) son 20 bar (retest_bakis) içinde; kesişime geri çekilmede giriş; simetrik")
def s_1864_0(df):
    def f(d):
        g = fvg(d); ob = order_block(d); lo = np.maximum(g.boga_alt, ob.boga_alt); hi = np.minimum(g.boga_ust, ob.boga_ust)
        hi = hi.where(hi >= lo); lo = lo.where(hi.notna())
        return bolge_giris(d, lo, hi) & son(likidite_supurme(d) == 1, V["retest_bakis"])
    return iki(f, df)


@kayit("1868.1", "yutan mum + seviye (destek/direnç 0.5 ATR) yakınlığı; kartta 'ek onay' olarak anlatılan filtre burada bağımsız giriş (boğa yutan destekte long, ayı yutan dirençte short)")
def s_1868_1(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": _f(boga_yutan(df) & seviyeye_yakin(df, sr.destek)), "short_giris": _f(ayi_yutan(df) & seviyeye_yakin(df, sr.direnc))}


@kayit("1868.2", "çekiç (alt gölge >= 2 x gövde, ortak.cekic) + destek yakını + önceki düşüş (trend_yonu) + sahte kırılım dönüşü (likidite_supurme veya sahte_kirilim long) ile birleşik; yalnız long")
def s_1868_2(df):
    s = (likidite_supurme(df) == 1) | sahte_kirilim(df, None, -1)
    return {"long_giris": _f(cekic(df) & seviyeye_yakin(df, destek_direnc_seviyeleri(df).destek) & (trend_yonu(df).shift(1) == -1) & s)}


@kayit("1871.1", "eşit dip/tepe süpürmesi (eq_supurme: esit_tepe_dip + likidite_supurme) son 20 bar içinde ve CHoCH aynı yönde; stop süpürme ucu motorda yok")
def s_1871_1(df):
    return iki(lambda d: son(eq_supurme(d), V["retest_bakis"]) & (choch(d) == 1), df)


@kayit("1871.3", "spring (range alt kenar altına iğne + içeride kapanış, ortak_b.birikim) + hacim < SMA(hacim,20); upthrust short; ek 1-2 mum geri kapanma eklenmedi (aynı bar)")
def s_1871_3(df):
    b = birikim(df); v = df.volume < sma(df.volume, V["hacim_n"])
    return {"long_giris": _f(b.spring & v), "short_giris": _f(b.upthrust & v)}


@kayit("1871.5", "likidite süpürmesi son 10 bar (ob_bakis) içinde + boğa FVG %50 seviyesine geri dönüş ve üstünde kapanış; hedef = FVG üst ucu (sinyal anı); simetrik" + KT)
def s_1871_5(df):
    def f(d):
        g = fvg(d); o = ((g.boga_alt + g.boga_ust) / 2).shift(1)
        return _f((d.low <= o) & (d.close > o) & son(likidite_supurme(d) == 1, V["ob_bakis"]))
    b = f(df); a = f(_ayna(df)); g = fvg(df)
    hb = g.boga_ust.shift(1).where(b).ffill(); ha = g.ayi_alt.shift(1).where(a).ffill()
    return {"long_giris": b, "short_giris": a, "long_cikis": _f(df.high >= hb), "short_cikis": _f(df.low <= ha)}


@kayit("1887.0", "eşit tepe/dip = esit_tepe_dip (0.25 ATR); iğne + kapanışla geri = likidite_supurme")
def s_1887_0(df):
    return iki(lambda d: eq_supurme(d), df)


kod_yok("1887.1", "filtre: giriş yok (hedef/çıkış kuralı)")


@simetrik("1887.4", "son karşıt mum bölgesi = ortak_b.order_block; bölgeye dönüş + tepki (dönüş mumu); limit giriş yerine bölge değme")
def f_1887_4(d):
    ob = order_block(d)
    return bolge_giris(d, ob.boga_alt, ob.boga_ust) & dm(d)


kod_yok("1887.6", "filtre: giriş yok (üst TF sinyali kartta tanımlı değil; yalnız giriş iyileştirme)")


@kayit("1888.3", "fib 0.5-0.618 (kart) bandı + trend_yonu yönü; hedef = 1.272 uzantı (fib_seviyeleri.u1272, sinyal anı kilitli; 1.618 ikinci hedef eklenmedi)")
def s_1888_3(df):
    fb = fib_bolgesinde(df, 0.5, 0.618); t = trend_yonu(df); f = fib_seviyeleri(df)
    lg = _f((fb == 1) & (t == 1)); sh = _f((fb == -1) & (t == -1))
    return {"long_giris": lg, "short_giris": sh, "long_cikis": _f(df.high >= f.u1272.where(lg).ffill()), "short_cikis": _f(df.low <= f.u1272.where(sh).ffill())}


@simetrik("1888.4", "drop-base-rally = ortak_b.arz_talep_bolgesi; bölgeye ilk dönüş (taze) ve tepki")
def f_1888_4(d):
    z = arz_talep_bolgesi(d)
    return taze(d, z.boga_alt, z.boga_ust)


@simetrik("1888.5", "çekiç + destek yakını (0.5 ATR) bar t; t+1 yön mumu (close>open ve önceki kapanış üstü) + hacim filtresi (asiri_hacim: >1.5 x ort.)" + KT)
def f_1888_5(d):
    s = _f(cekic(d) & seviyeye_yakin(d, destek_direnc_seviyeleri(d).destek)).shift(1, fill_value=False)
    return _f(s & (d.close > d.open) & (d.close > d.close.shift(1)) & asiri_hacim(d))


@kayit("1905.4", "faz = ortak_b.birikim (range + önceki hareket + OBV; kartın hacim-evrimi tanımı yerine); range kırılımı yönü faz etiketine göre: birikim -> yukarı kırılım long, dağıtım -> aşağı kırılım short")
def s_1905_4(df):
    b = birikim(df); up, dn = rkir(df)
    return {"long_giris": up & _f(b.birikim.shift(1)), "short_giris": dn & _f(b.dagitim.shift(1))}


kod_yok("1909.6", "filtre: giriş yok (Feynman-Kac olasılık filtresi; ortak'ta tanım yok, giriş sinyali yok)")


@kayit("1911.0", "kapanış SMA200 üstü ve SMA100 yukarı eğimli (kart sayıları) + pin_bar (alt fitil) + destek yakını (0.5 ATR) long; tersi short")
def s_1911_0(df):
    s100 = sma(df.close, 100); s200 = sma(df.close, 200); sr = destek_direnc_seviyeleri(df)
    return {"long_giris": _f((df.close > s200) & (s100 > s100.shift(1)) & (pin_bar(df) == 1) & seviyeye_yakin(df, sr.destek)),
            "short_giris": _f((df.close < s200) & (s100 < s100.shift(1)) & (pin_bar(df) == -1) & seviyeye_yakin(df, sr.direnc))}


@kayit("1911.1", "yutan mum + güçlü seviye (dokunuş>=3, ortak_b S/R) yakınlığı; giriş yutan mumun kapanışı")
def s_1911_1(df):
    sr = destek_direnc_seviyeleri(df)
    return {"long_giris": _f(boga_yutan(df) & seviyeye_yakin(df, sr.destek) & (sr.destek_dokunus >= 3)), "short_giris": _f(ayi_yutan(df) & seviyeye_yakin(df, sr.direnc) & (sr.direnc_dokunus >= 3))}


@kayit("1911.3", "rol değişimi = ortak_b.retest: kırılan direnç yeniden testte tutunursa long, kırılan destek short (kartta 'reddedilirse' = kapanış kırılım tarafında)")
def s_1911_3(df):
    return {"long_giris": _f(retest(df, None, 1)), "short_giris": _f(retest(df, None, -1))}


@kayit("1912.0", "pin_bar + S/R (0.5 ATR) yakını bar t; t+1 kapanışı pin barın high'ının (low'unun) ötesinde = kırılım teyidi; kartın 'uzun gövde kısa fitil' tarifi çelişkili -> ortak pin_bar")
def s_1912_0(df):
    sr = destek_direnc_seviyeleri(df)
    pl = _f((pin_bar(df) == 1) & seviyeye_yakin(df, sr.destek)); ps = _f((pin_bar(df) == -1) & seviyeye_yakin(df, sr.direnc))
    return {"long_giris": _f(pl.shift(1, fill_value=False) & (df.close > df.high.shift(1))), "short_giris": _f(ps.shift(1, fill_value=False) & (df.close < df.low.shift(1)))}


@kayit("1912.1", "yutan mum + S/R (0.5 ATR) yakını + HTF trendi (htf_uygula(trend_yonu)) sinyal yönünde")
def s_1912_1(df):
    h = htf_uygula(df, htf_p(df), trend_yonu); sr = destek_direnc_seviyeleri(df)
    return {"long_giris": _f(boga_yutan(df) & seviyeye_yakin(df, sr.destek) & (h == 1)), "short_giris": _f(ayi_yutan(df) & seviyeye_yakin(df, sr.direnc) & (h == -1))}


kod_yok("1915.4", "filtre: giriş yok (stop sonrası ikinci giriş = işlem yönetimi/test kolu)")


@simetrik("1915.5", "HTF bölge = arz_talep_bolgesi; bölge içinde boğa yutan mum (delici mum ortak'ta tanımlı değil -> yalnız yutan)")
def f_1915_5(d):
    z = arz_talep_bolgesi(d)
    return bolge_giris(d, z.boga_alt, z.boga_ust) & _f(boga_yutan(d))


@kayit("1917.0", "fib 0.382-0.618 (kart: 38.2/50/61.8) + dönüş mumu; rastgele seviye karşılaştırması ölçüm")
def s_1917_0(df):
    return _fib382_618(df)


kod_yok("1917.4", "tanımsız kavram: Gann açıları / fan")


@kayit("1917.7", "fib 0.5-0.618 (kart: %50, %61.8) geri çekilme bandı; mum teyidi kartta yok -> yok" + KT)
def s_1917_7(df):
    fb = fib_bolgesinde(df, 0.5, 0.618)
    return {"long_giris": _f(fb == 1), "short_giris": _f(fb == -1)}


kod_yok("1921.1", "filtre: giriş yok (premium/discount yalnız alım/satım bölgesi filtresi)")


@simetrik("1921.2", "FVG bölgesine dönüş + tepki (dönüş mumu), trend yönünde devam" + KT)
def f_1921_2(d):
    g = fvg(d)
    return bolge_giris(d, g.boga_alt, g.boga_ust) & dm(d)


kod_yok("1927.4", "filtre: giriş yok (stop yerleştirme / risk kuralı)")


@kayit("1929.0", "eşit dip/tepe süpürmesi (eq_supurme) sonrası ilk onay mumu: süpürme barını izleyen bar yön mumu (close>open)")
def s_1929_0(df):
    return iki(lambda d: eq_supurme(d, onay=True), df)


@simetrik("1929.1", "order_block bölgesine dönüş + onay (dönüş mumu); 'kural bizim yorumumuz' notu kartta")
def f_1929_1(d):
    ob = order_block(d)
    return bolge_giris(d, ob.boga_alt, ob.boga_ust) & dm(d)


@kayit("1929.2", "OTE %62-%79 (kart) + trend yönünde onay mumu (dönüş mumu); stop impuls başı ötesi motorda yok")
def s_1929_2(df):
    fb = fib_bolgesinde(df, 0.62, 0.79)
    return {"long_giris": _f((fb == 1) & dm(df)), "short_giris": _f((fb == -1) & dm(_ayna(df)))}


kod_yok("1929.4", "saat penceresi (Z)")


@kayit("1936.0", "C = son zigzag pivotu; BC/AB 0.382-0.447 (kart); D bölgesi = C + AB x [1.0, 1.128]; bölge ortak_b.catal orta çizgisi veya trend_cizgisi ile 0.5 ATR içinde çakışıyorsa bölgeye değmede AB yönünde giriş; bölge formasyon_bekleme(20) bar geçerli")
def s_1936_0(df):
    z = zigzag(df); ab = z.p2 - z.p3; r = (z.p1 - z.p2).abs() / ab.abs(); lim = V["formasyon_bekleme"]
    yeni = (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1))
    ok = yeni & (r >= 0.382) & (r <= 0.447) & (ab * (z.p2 - z.p1) > 0)
    d1 = z.p1 + 1.0 * ab; d2 = z.p1 + 1.128 * ab
    lo = np.minimum(d1, d2).where(ok).ffill(limit=lim); hi = np.maximum(d1, d2).where(ok).ffill(limit=lim)
    yon = np.sign(ab).where(ok).ffill(limit=lim)
    mid = (lo + hi) / 2; tol = V["yakin_atr"] * _atr(df); tc = trend_cizgisi(df); ct = catal(df)
    cak = ((ct.orta - mid).abs() <= tol) | ((tc.alt - mid).abs() <= tol) | ((tc.ust - mid).abs() <= tol)
    t = bolge_giris(df, lo, hi) & cak
    return {"long_giris": _f(t & (yon.shift(1) == 1)), "short_giris": _f(t & (yon.shift(1) == -1))}


@kayit("1936.1", "çift tepe/dip = ortak_b.cift_tepe / cift_dip boyun kırılımı sinyali (kartta sayısal parametre yok -> ortak tanım)")
def s_1936_1(df):
    return {"short_giris": _f(cift_tepe(df).sinyal), "long_giris": _f(cift_dip(df).sinyal)}


@kayit("1937.3", "range kenarı (range_kenari) + MACD histogramı son n_bar(20) barın aşırı ucundan (dip/tepe) dönüyor; hedef range orta çizgisi (çıkış); histogram türü kartta yok -> ortak.macd hist")
def s_1937_3(df):
    h = macd(df.close, *V["macd"])[2]; rk = range_kenari(df); r = range_tespit(df); n = V["n_bar"]
    dip = (h.shift(1) <= h.rolling(n).min().shift(1)) & (h > h.shift(1)); tep = (h.shift(1) >= h.rolling(n).max().shift(1)) & (h < h.shift(1))
    return {"long_giris": _f((rk == 1) & dip), "short_giris": _f((rk == -1) & tep), "long_cikis": _f(df.close >= r.orta), "short_cikis": _f(df.close <= r.orta)}


@kayit("1938.0", "bant içi grid: adım sayısı kartta yok; tek pozisyon motorunda range_kenari alt kenar alım / üst kenar satım olarak indirgendi")
def s_1938_0(df):
    r = range_kenari(df)
    return {"long_giris": _f(r == 1), "short_giris": _f(r == -1)}


kod_yok("1942.0", "filtre: giriş yok (I-box yatay sayım hedef hesabı; giriş sinyali yok)")
kod_yok("1942.1", "filtre: giriş yok (3 kutulu dikey sayım hedefi)")
kod_yok("1943.2", "filtre: giriş yok (sahte kırılım rejim etiketi; giriş sinyali yok)")


@simetrik("1949.0", "BuOB/BeOB = ortak_b.order_block; bölgeye dönüş + yön teyidi (dönüş mumu)")
def f_1949_0(d):
    ob = order_block(d)
    return bolge_giris(d, ob.boga_alt, ob.boga_ust) & dm(d)


@simetrik("1949.1", "FVG (3 mum) bölgesine dönüş ve tepki (dönüş mumu); aynı yönde giriş" + KT)
def f_1949_1(d):
    g = fvg(d)
    return bolge_giris(d, g.boga_alt, g.boga_ust) & dm(d)


@kayit("1949.3", "OTE bandı kartta 0.618-0.79 + dönüş mumu teyidi (V ote yerine kart sayısı)")
def s_1949_3(df):
    fb = fib_bolgesinde(df, 0.618, 0.79)
    return {"long_giris": _f((fb == 1) & dm(df)), "short_giris": _f((fb == -1) & dm(_ayna(df)))}


@kayit("1949.5", "likidite avı = ortak_b.likidite_supurme (önceki swing pivot ötesi iğne + geri kapanış)" + KT)
def s_1949_5(df):
    s = likidite_supurme(df)
    return {"long_giris": _f(s == 1), "short_giris": _f(s == -1)}


@kayit("1949.6", "HTF trend = htf_uygula(trend_yonu); giriş = geri_cekilme (EMA20/50) yalnız HTF yönünde" + KT)
def s_1949_6(df):
    h = htf_uygula(df, htf_p(df), trend_yonu); g = geri_cekilme(df)
    return {"long_giris": _f((h == 1) & (g == 1)), "short_giris": _f((h == -1) & (g == -1))}


kod_yok("1951.4", "filtre: giriş yok (yuvarlak seviye tepki oranı ölçümü; yön/giriş koşulu yok)")


@kayit("1954.0", "range kenarı (range_kenari alt kenar) + boğa yutan (ortak) -> long; üst kenar + ayı yutan -> short")
def s_1954_0(df):
    r = range_kenari(df)
    return {"long_giris": _f((r == 1) & boga_yutan(df)), "short_giris": _f((r == -1) & ayi_yutan(df))}


@kayit("1960.0", "bölge = arz_talep_bolgesi'nin son (ffill) sınırı; kırılan talep (alt sınır altına kapanış) yeniden testte altında tutunursa short, kırılan arz yukarı retest long (ortak_b.retest); 'taze değil' şartı eklenmedi")
def s_1960_0(df):
    z = arz_talep_bolgesi(df)
    return {"short_giris": _f(retest(df, z.boga_alt.ffill(), -1)), "long_giris": _f(retest(df, z.ayi_ust.ffill(), 1))}


@kayit("1960.1", "sahte kırılım (ortak_b.sahte_kirilim) + aynı barda önceki karar bölgesine (arz/talep bölgesi, ters yön tarafındaki) değme; kırılım yönünün tersine")
def s_1960_1(df):
    z = arz_talep_bolgesi(df)
    return {"short_giris": _f(sahte_kirilim(df, None, 1) & bolge_giris(df, z.ayi_alt, z.ayi_ust)), "long_giris": _f(sahte_kirilim(df, None, -1) & bolge_giris(df, z.boga_alt, z.boga_ust))}


@simetrik("1960.3", "karar noktası = arz_talep_bolgesi (talep); bölgeye son 10 barda (ob_bakis) değme + itki_mumu (şiddetli yutma) sonrası yön" + KT)
def f_1960_3(d):
    z = arz_talep_bolgesi(d)
    return son(bolge_giris(d, z.boga_alt, z.boga_ust), V["ob_bakis"]) & (itki_mumu(d) == 1)


kod_yok("1960.4", "filtre: giriş yok (sınıflandırma; yan trend kabul edilmez)")
kod_yok("1961.4", "filtre: giriş yok (piyasa fazı sınıflandırması)")


@kayit("1963.1", "fib 0.618-0.786 (kart: %61.8-%78.6) bandı + dönüş mumu; koruma seviyesi stop'u motorda yok")
def s_1963_1(df):
    fb = fib_bolgesinde(df, 0.618, 0.786)
    return {"long_giris": _f((fb == 1) & dm(df)), "short_giris": _f((fb == -1) & dm(_ayna(df)))}


@kayit("1965.0", "dönüş formasyonu = çift tepe/baş-omuz (short) ve çift dip/ters baş-omuz (long); teyit = boyun kırılımı sinyali (ortak_b tanımı zaten kırılımla tamam sayar)")
def s_1965_0(df):
    return {"short_giris": _f(cift_tepe(df).sinyal | bas_omuz(df).sinyal), "long_giris": _f(cift_dip(df).sinyal | ters_bas_omuz(df).sinyal)}


@kayit("1965.4", "doji (oran 0.1) destek/direnç (0.5 ATR) veya range kenarında bar t; t+1 yön mumunun yönünde giriş")
def s_1965_4(df):
    sr = destek_direnc_seviyeleri(df); rk = range_kenari(df)
    dl = _f(doji(df) & (seviyeye_yakin(df, sr.destek) | (rk == 1))).shift(1, fill_value=False)
    ds = _f(doji(df) & (seviyeye_yakin(df, sr.direnc) | (rk == -1))).shift(1, fill_value=False)
    return {"long_giris": _f(dl & (df.close > df.open)), "short_giris": _f(ds & (df.close < df.open))}


@kayit("1978.0", "kanal = ortak_b.kanal; yükselen kanalda alt çizgiye yakın (0.5 ATR) long, düşende üst çizgiye yakın short; kanal dışına kapanışla çıkış")
def s_1978_0(df):
    k = kanal(df)
    return {"long_giris": _f((k.yon == 1) & seviyeye_yakin(df, k.alt)), "short_giris": _f((k.yon == -1) & seviyeye_yakin(df, k.ust)),
            "long_cikis": _f(df.close < k.alt), "short_cikis": _f(df.close > k.ust)}


@kayit("1978.1", "kanal kapanışla kırılımı (kanal yönü+1: üst çizgi aşağı/yukarı: kapanış üst aşılırsa long, alt altına inerse short); hedef = kırılım seviyesi ± kanal genişliği (sinyal anı kilitli)")
def s_1978_1(df):
    k = kanal(df); tc = trend_cizgisi(df); v = k.yon != 0; eg = tc.alt_egim.where(k.yon == 1, tc.ust_egim)
    lg = _f(v & kirilim(df, k.ust, 1, eg)); sh = _f(v & kirilim(df, k.alt, -1, eg)); w = k.ust - k.alt
    return {"long_giris": lg, "short_giris": sh, "long_cikis": _f(df.high >= (k.ust + w).where(lg).ffill()), "short_cikis": _f(df.low <= (k.alt - w).where(sh).ffill())}


@kayit("1979.0", "uzun yatay = range_tespit aktif (20 bar kutu, ADX<25); ilk kapanışla kırılım + hacim teyidi (hacim > 1.5 x ort.); simetrik")
def s_1979_0(df):
    up, dn = rkir(df); ht = hacim_teyidi(df)
    return {"long_giris": up & ht, "short_giris": dn & ht}


kod_yok("1983.2", "filtre: giriş yok (kovalama filtresi)")
kod_yok("1986.0", "filtre: giriş yok (4s dürtü yön filtresi; alt TF formasyon sinyali kartta tanımlı değil)")


@kayit("1986.1", "son dürtü = zigzag son bacak (fib_seviyeleri.bas = bacak başı); yükselen bacakta kapanış bacak başının altına inerse short, düşende üstüne çıkarsa long")
def s_1986_1(df):
    f = fib_seviyeleri(df)
    return {"short_giris": _f(kirilim(df, f.bas.where(f.yon == 1), -1)), "long_giris": _f(kirilim(df, f.bas.where(f.yon == -1), 1))}


@kayit("1986.2", "eğimli bayrak = ortak_b.bayrak (direk >=4 ATR/10 bar + 5-15 bar konsolidasyon, kırılım sinyali); fitil gürültüsü kapanış kırılımıyla elenir")
def s_1986_2(df):
    b = bayrak(df).yon
    return {"long_giris": _f(b == 1), "short_giris": _f(b == -1)}


@kayit("1986.3", "flama = ortak_b.bayrak (bayrak/flama ayrımı yapılmaz); konsolidasyon süresi bayrak_max=15 bar" + KT)
def s_1986_3(df):
    b = bayrak(df).yon
    return {"long_giris": _f(b == 1), "short_giris": _f(b == -1)}


@kayit("1986.6", "bayrak (ortak_b.bayrak) yukarı kırılımı + HTF yön yukarı (htf_uygula(trend_yonu)); short için tersi; 'kırılım 1-2 mumda geri dönerse çık' çıkışı eklenmedi" + KT)
def s_1986_6(df):
    b = bayrak(df).yon; h = htf_uygula(df, htf_p(df), trend_yonu)
    return {"long_giris": _f((b == 1) & (h == 1)), "short_giris": _f((b == -1) & (h == -1))}


@kayit("1997.0", "short: RSI(14) son pivot_n(5) barda >70 (kart), MACD çizgisi sinyali yukarıdan aşağı keser, bar ortak_b direnç (0.5 ATR) yakınında ve kapanış direnç altında" + KT)
def s_1997_0(df):
    r = rsi(df.close, V["rsi_n"]); m, sg, _h = macd(df.close, *V["macd"]); dr = destek_direnc_seviyeleri(df).direnc
    return {"short_giris": _f((r.rolling(V["pivot_n"]).max() > 70) & asagi_kesti(m, sg) & seviyeye_yakin(df, dr) & (df.close < dr))}


@kayit("1997.3", "range kenarı (range_kenari) + hacim < SMA(hacim,20) + dönüş mumu; hedef range orta çizgisi (çıkış)" + KT)
def s_1997_3(df):
    r = range_kenari(df); rg = range_tespit(df); v = df.volume < sma(df.volume, V["hacim_n"])
    return {"long_giris": _f((r == 1) & v & dm(df)), "short_giris": _f((r == -1) & v & dm(_ayna(df))), "long_cikis": _f(df.close >= rg.orta), "short_cikis": _f(df.close <= rg.orta)}


@kayit("1998.1", "kanal = ortak_b.kanal (regresyon yerine pivot paralel kanal); bandı dokunup dönüş mumuyla ters yön (alt bant long, üst short) VEYA kanal dışına kapanışla kırılım trend yönünde")
def s_1998_1(df):
    k = kanal(df); tc = trend_cizgisi(df); eg = tc.alt_egim.where(k.yon == 1, tc.ust_egim); v = k.yon != 0
    lg = (v & seviyeye_yakin(df, k.alt) & dm(df)) | (v & (k.yon == 1) & kirilim(df, k.ust, 1, eg))
    sh = (v & seviyeye_yakin(df, k.ust) & dm(_ayna(df))) | (v & (k.yon == -1) & kirilim(df, k.alt, -1, eg))
    return {"long_giris": _f(lg), "short_giris": _f(sh)}


@kayit("2001.1", "fib 0.5-0.618 (kart) + dönüş mumu (mum onayı)")
def s_2001_1(df):
    fb = fib_bolgesinde(df, 0.5, 0.618)
    return {"long_giris": _f((fb == 1) & dm(df)), "short_giris": _f((fb == -1) & dm(_ayna(df)))}


kod_yok("2001.3", "filtre: giriş yok (hedef/uzantı hesabı; giriş sinyali kartta tanımlı değil)")


@kayit("2001.6", "2B = ortak_b.likidite_supurme (önceki zirve/dip ötesi iğne + geri kapanış); yeni zirve oluşmazsa çıkış = ters sinyal" + KT)
def s_2001_6(df):
    s = likidite_supurme(df)
    return {"long_giris": _f(s == 1), "short_giris": _f(s == -1)}


@kayit("2005.1", "kırılan direnç/destek yeniden testi = ortak_b.retest (20 bar, 0.5 ATR)")
def s_2005_1(df):
    return {"long_giris": _f(retest(df, None, 1)), "short_giris": _f(retest(df, None, -1))}


kod_yok("2007.2", "filtre: giriş yok (çıkış/stop kuralı)")


@kayit("2007.7", "kanal = ortak_b.kanal; üst çizgiye değip (0.5 ATR) kapanışı çizgi altında bırakan, alt çizgiye ulaşmayan (low>alt) ve hacmi artan (asiri_hacim) bar -> long (yukarı kırılım hipotezi); kart tek örnek" + KT)
def s_2007_7(df):
    k = kanal(df)
    return {"long_giris": _f((k.yon != 0) & seviyeye_yakin(df, k.ust) & (df.close < k.ust) & (df.low > k.alt) & asiri_hacim(df))}


kod_yok("2008.3", "filtre: giriş yok (R:R filtresi; Elliott seviyeleri stop/hedef)")


@kayit("2015.0", "çift tepe/dip = ortak_b.cift_tepe/cift_dip (boyun kapanışla kırılımı); iki tepe arası 5-25 bar (kart) kontrolü kurulum anında; ortak tanımın cift_min_bar=10 alt sınırı da geçerli (kart 5)")
def s_2015_0(df):
    z = zigzag(df); ct = cift_tepe(df); cd = cift_dip(df); lim = V["formasyon_bekleme"]
    sp = z.i1 - z.i3
    st = sp.where(ct.olusum & ~ct.olusum.shift(1, fill_value=False)).ffill(limit=lim)
    sd = sp.where(cd.olusum & ~cd.olusum.shift(1, fill_value=False)).ffill(limit=lim)
    return {"short_giris": _f(ct.sinyal & (st >= 5) & (st <= 25)), "long_giris": _f(cd.sinyal & (sd >= 5) & (sd <= 25))}


@kayit("2015.2", "boyun kırılımı (cift_tepe/cift_dip sinyali) + itki_mumu aynı yönde; hedef 1.4R = hedef_atr 1.4 x stop_atr(2.0 varsayılan)=2.8; stop 'seviye + ATR pay' motorda yok -> 2xATR")
def s_2015_2(df):
    return {"short_giris": _f(cift_tepe(df).sinyal & (itki_mumu(df) == -1)), "long_giris": _f(cift_dip(df).sinyal & (itki_mumu(df) == 1)), "stop_atr": V["atr_kat"], "hedef_atr": 1.4 * V["atr_kat"]}


@kayit("2015.3", "çift tepe (ortak_b.cift_tepe boyun kırılımı) + son formasyon_bekleme(20) barda tepe likidite alımı (likidite_supurme == -1); yalnız short" + KT)
def s_2015_3(df):
    return {"short_giris": _f(cift_tepe(df).sinyal & son(likidite_supurme(df) == -1, V["formasyon_bekleme"]))}


@kayit("2021.0", "HTF yutan mum (htf_uygula: boğa/ayı yutan) yönünde + aynı yönde CHoCH (QM yaklaşığı); bölge hizası eklenmedi (kartta sayısal tanım yok)")
def s_2021_0(df):
    h = htf_uygula(df, htf_p(df), lambda x: boga_yutan(x).astype(int) - ayi_yutan(x).astype(int)); c = choch(df)
    return {"long_giris": _f((h == 1) & (c == 1)), "short_giris": _f((h == -1) & (c == -1))}


@kayit("2021.1", "trend çizgisi = ortak_b.trend_cizgisi; yükselen çizginin aşağı kırılımı başarısız (3 bar içinde geri) -> long; düşen çizgi yukarı kırılımı başarısız -> short (sahte_kirilim)")
def s_2021_1(df):
    tc = trend_cizgisi(df)
    return {"long_giris": _f(sahte_kirilim(df, tc.alt.where(tc.alt_egim > 0), -1)), "short_giris": _f(sahte_kirilim(df, tc.ust.where(tc.ust_egim < 0), 1))}


@kayit("2021.2", "kırılım sonrası S/R yeniden testi (ortak_b.retest) + ilgili yön bölgesi (arz_talep_bolgesi: rally-base-rally = talep) değmesi")
def s_2021_2(df):
    z = arz_talep_bolgesi(df)
    return {"long_giris": _f(retest(df, None, 1) & bolgede(df, z.boga_alt.shift(1), z.boga_ust.shift(1))), "short_giris": _f(retest(df, None, -1) & bolgede(df, z.ayi_alt.shift(1), z.ayi_ust.shift(1)))}


@simetrik("2021.4", "büyük TF bölgesi = arz_talep_bolgesi'ne son 10 barda değme + CHoCH aynı yönde (küçük yapısal dönüşüm)" + KT)
def f_2021_4(d):
    z = arz_talep_bolgesi(d)
    return son(bolge_giris(d, z.boga_alt, z.boga_ust), V["ob_bakis"]) & (choch(d) == 1)


@kayit("2023.0", "eşit zirve/dip (esit_tepe_dip 0.25 ATR) süpürme + aynı barda geri kapanış (likidite_supurme)")
def s_2023_0(df):
    return iki(lambda d: eq_supurme(d), df)


@simetrik("2023.2", "order_block bölgesine İLK dönüş (taze) + dönüş mumu")
def f_2023_2(d):
    ob = order_block(d)
    return taze(d, ob.boga_alt, ob.boga_ust) & dm(d)


@kayit("2024.1", "son 3 salınım bacağı (zigzag p1..p6): yükselen tepelerde bacak boyu art arda kısalıyor (L1<L2<L3) ve son tepe önceki tepeyi geçemedi (p1<=p3) -> short; dipte aynası long; 'hacim/yol oranı' ölçüsü eklenmedi")
def s_2024_1(df):
    def f(d):  # ayı
        z = zigzag(d); L1 = (z.p1 - z.p2).abs(); L2 = (z.p3 - z.p4).abs(); L3 = (z.p5 - z.p6).abs(); yeni = (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1))
        return _f(yeni & (z.yon == 1) & (L1 < L2) & (L2 < L3) & (z.p1 <= z.p3))
    return {"short_giris": f(df), "long_giris": f(_ayna(df))}


@kayit("2024.3", "kutu = range_tespit; kenardan kırılım + hacim teyidi veya itki mumu (volatilite artışı) aynı yönde" + KT)
def s_2024_3(df):
    up, dn = rkir(df); ht = hacim_teyidi(df); it = itki_mumu(df)
    return {"long_giris": up & (ht | (it == 1)), "short_giris": dn & (ht | (it == -1))}


kod_yok("2026.0", "tanımsız kavram: tam Elliott sayımı (5-3-5 zigzag düzeltme etiketleme)")
kod_yok("2026.1", "tanımsız kavram: tam Elliott sayımı (B dalgası / ABC)")


@kayit("2026.3", "üçgen = ortak_b.ucgen (5 bacak sayımı yerine 2 tepe+2 dip); kırılım trend_yonu yönünde")
def s_2026_3(df):
    u = ucgen(df).kirilim; t = trend_yonu(df)
    return {"long_giris": _f((u == 1) & (t == 1)), "short_giris": _f((u == -1) & (t == -1))}


kod_yok("2026.4", "tanımsız kavram: tam Elliott sayımı (zigzag türü 2. dalga)")


@kayit("2030.0", "konsolidasyon sınırı = ortak_b S/R; kapanışla kırılım + gövde >= aralığın %70'i (kart); simetrik")
def s_2030_0(df):
    g = govde(df) >= 0.7 * (df.high - df.low)
    return {"long_giris": _f(kirilim(df, None, 1) & g), "short_giris": _f(kirilim(df, None, -1) & g)}


@kayit("2030.1", "sınır kırılımı sonrası eski sınıra geri çekilip tutunma = ortak_b.retest (20 bar, 0.5 ATR)")
def s_2030_1(df):
    return {"long_giris": _f(retest(df, None, 1)), "short_giris": _f(retest(df, None, -1))}


@kayit("2030.2", "yanlış kırılım = ortak_b.sahte_kirilim (kısa süre aşıp kapanışla geri); ters yön")
def s_2030_2(df):
    return {"long_giris": _f(sahte_kirilim(df, None, -1)), "short_giris": _f(sahte_kirilim(df, None, 1))}


@kayit("2030.3", "ana S/R kırılımı son retest_bakis(20) barda olmuş + range_tespit küçük kutu kırılımı aynı yönde (2. kırılım)")
def s_2030_3(df):
    up, dn = rkir(df); n = V["retest_bakis"]
    return {"long_giris": up & son(kirilim(df, None, 1), n).shift(1, fill_value=False), "short_giris": dn & son(kirilim(df, None, -1), n).shift(1, fill_value=False)}


@kayit("2040.3", "başarısızlık salınımı 1-2-3 = ortak_b.donus_123 (tepe-dip-daha düşük tepe sonra dip kırılımı = short; aynası long)")
def s_2040_3(df):
    d = donus_123(df)
    return {"long_giris": _f(d == 1), "short_giris": _f(d == -1)}


kod_yok("2044.4", "filtre: giriş yok (dalga hedefi/stop R:R filtre girdisi)")


@simetrik("2044.5", "fraktal = ortak_b son onaylı pivot (pivot_n=5; kartta fraktal genişliği yok); kırılan pivot tepenin retesti + dönüş mumu (kartta 'belirli mum yapısı' tanımsız)")
def f_2044_5(d):
    return _f(retest(d, son_pivotlar(d).tepe1, 1) & dm(d))


kod_yok("2050.0", "filtre: giriş yok (HH/HL trend etiketi yalnız yön filtresi)")


@kayit("2054.2", "range kırılımı (range_tespit) + hacim teyidi (hacim > 1.5 x ort. 20 bar); hacimsiz kırılma giriş yapmaz (fade yönlendirmesi eklenmedi)")
def s_2054_2(df):
    up, dn = rkir(df); ht = hacim_teyidi(df)
    return {"long_giris": up & ht, "short_giris": dn & ht}


@kayit("2055.0", "çatal = ortak_b.catal (son 3 zigzag); alt paralele değme + yön mumu (close>open) ve kapanış medyanın altında long, üst paralelde short; hedef medyan çizgisi (çıkış)")
def s_2055_0(df):
    c = catal(df)
    return {"long_giris": _f(seviyeye_yakin(df, c.alt) & (df.close > df.open) & (df.close < c.orta)), "short_giris": _f(seviyeye_yakin(df, c.ust) & (df.close < df.open) & (df.close > c.orta)),
            "long_cikis": _f(df.high >= c.orta), "short_cikis": _f(df.low <= c.orta)}


kod_yok("2055.2", "filtre: giriş yok (Hagopian asimetrisi ölçümü; giriş koşulu yok)")


@kayit("2055.3", "yalnız short: fiyat medyan çizgisini (catal.orta) aşağı kırar (kapanış) sonra retest reddi (ortak_b.retest yon=-1); hedef alt paralel (çıkış)")
def s_2055_3(df):
    c = catal(df)
    return {"short_giris": _f(retest(df, c.orta, -1)), "short_cikis": _f(df.low <= c.alt)}


@kayit("2055.5", "2055.0 ile aynı çatal (son 3 zigzag pivot); gün içi kapanış zorunluluğu uygulanamadı" + KT)
def s_2055_5(df):
    return s_2055_0(df)


@kayit("2065.4", "çift tepe/dip boyun kırılımı sonrası yeniden test (ortak_b.retest, seviye = formasyon boynu) + hacim zayıf (< SMA(hacim,20)); 30-90 dakikalık süre sınırı 4h/1d'de uygulanamaz" + KT)
def s_2065_4(df):
    ct = cift_tepe(df); cd = cift_dip(df); v = df.volume < sma(df.volume, V["hacim_n"])
    return {"short_giris": _f(retest(df, ct.boyun, -1) & v), "long_giris": _f(retest(df, cd.boyun, 1) & v)}


kod_yok("2065.5", "filtre: giriş yok (üç itme / stop avı örüntüsü ölçümü; giriş koşulu yok)")
