"""B_3 kitap kartı stratejileri (öznel TA kavramları yalnız ortak_b.py / ortak.py fonksiyonlarıyla ifade edilir)."""
from ortak_b import *
from ortak_b import _ayna, _atr, _yon, _bolge_izle, _iki_yon

STRATEJILER, KODLANMADI, NOT = {}, {}, {}
P = "c-kartlar#"


def R(kid, nt):
    def d(f):
        STRATEJILER[P + kid] = f
        NOT[P + kid] = nt
        return f
    return d


def YOK(kid, neden):
    KODLANMADI[P + kid] = neden


def _f(x):
    return x.fillna(False).astype(bool)


def _o(l=None, s=None, lc=None, sc=None):
    r = {}
    for k, v in (("long_giris", l), ("short_giris", s), ("long_cikis", lc), ("short_cikis", sc)):
        if v is not None:
            r[k] = _f(v)
    return r


def _son(x, n):
    """Son n barın (şimdiki dahil) herhangi birinde x doğru mu (yalnız geçmiş)."""
    return x.astype(float).rolling(n, min_periods=1).max().fillna(0) > 0


def _S(df):
    return destek_direnc_seviyeleri(df)


def _ust_p(df):
    d = df.index.to_series().diff().median()
    return "W" if d >= pd.Timedelta("20h") else "D"


def _htf(df, fonk):
    """Üst zaman dilimi (1d veride haftalık, 4h veride günlük; rehber kural 11)."""
    return htf_uygula(df, _ust_p(df), fonk)


def _yutan(df, y):
    return boga_yutan(df) if y == 1 else ayi_yutan(df)


def _dmum(df, y):
    """Dönüş / reddetme mumu: pin bar (ortak_b) veya yutan mum (ortak)."""
    return _f(pin_bar(df) == y) | _f(_yutan(df, y))


def _tepki(df, y):
    return (df.close > df.open) if y == 1 else (df.close < df.open)


def _ilk(mask, alt):
    """Bölgenin (alt sınırı sabit kalan) ilk dokunuşu."""
    g = (alt != alt.shift(1)).cumsum()
    return mask & (mask.astype(int).groupby(g).cumsum() == 1)


def _don(df, alt, ust, y):
    """Bölgeye karşı taraftan geri dönüş (önceki kapanış bölge dışında)."""
    m = bolgede(df, alt, ust)
    return m & ((df.close.shift(1) > ust) if y == 1 else (df.close.shift(1) < alt))


def _zz_yeni(z):
    return (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1))


def _onayli(df, kir, lvl, yon, n):
    """Kırılım barı + sonraki n-1 kapanış da seviyenin ötesinde (n ardışık kapanış). lvl = kırılım barında bilinen seviye."""
    L = lvl.where(kir).shift(n - 1)
    ok = L.notna()
    for j in range(n - 1):
        ok = ok & ((df.close.shift(j) - L) * yon > 0)
    return ok


def _rt(df, kir, lvl, yon, govde_=False):
    """Kırılım sonrası geri test (retest tanımı: ortak_b.retest ile aynı; isteğe bağlı gövde kapanışı seviyenin doğru tarafında)."""
    ks = lvl.where(kir).ffill(limit=V["retest_bakis"]); tol = V["yakin_atr"] * _atr(df)
    ust = df[["open", "close"]].max(axis=1); alt = df[["open", "close"]].min(axis=1)
    if yon == 1:
        c = (df.low <= ks + tol) & (df.close > ks) & ~kir
        if govde_: c = c & (alt > ks)
    else:
        c = (df.high >= ks - tol) & (df.close < ks) & ~kir
        if govde_: c = c & (ust < ks)
    return c


def _hk(df):
    """Hacim teyitli kırılım (en yakın direnç/destek)."""
    h = hacim_teyidi(df)
    return kirilim(df, None, 1) & h, kirilim(df, None, -1) & h


def _sahte2(df, k=None):
    return sahte_kirilim(df, None, -1, k), sahte_kirilim(df, None, 1, k)   # (long, short)


def _bayrak_ara(df, mn, mx):
    eski = (V["bayrak_min"], V["bayrak_max"]); V["bayrak_min"] = mn; V["bayrak_max"] = mx
    try:
        return bayrak(df)
    finally:
        V["bayrak_min"], V["bayrak_max"] = eski


def _surucu(df, mod):
    """Üç ardışık itki (zigzag 6 nokta). Dönüş (short_sinyal, long_sinyal). mod 'geri': düzeltmeler fib_geri bandında; 'azalan': bacaklar küçülüyor."""
    def f(d):
        z = zigzag(d); kur = _zz_yeni(z) & (z.yon == 1) & (z.p1 > z.p3) & (z.p3 > z.p5)
        A = z.p5 - z.p6; B = z.p3 - z.p4; C = z.p1 - z.p2
        if mod == "geri":
            lo, hi = V["fib_geri"][1], V["fib_geri"][-1]
            r1 = (z.p5 - z.p4) / A; r2 = (z.p3 - z.p2) / B
            return kur & (r1 >= lo) & (r1 <= hi) & (r2 >= lo) & (r2 <= hi)
        return kur & (A > B) & (B > C)
    return f(df), f(_ayna(df))


def _sms(df):
    """Yapı zayıflaması: yükselen dipler + son tepe öncekini geçemedi + son dip kapanışla kırıldı (short); aynası long."""
    def f(d):
        s = son_pivotlar(d); return (s.tepe1 < s.tepe2) & (s.dip1 > s.dip2) & kirilim(d, s.dip1, -1)
    return f(df), f(_ayna(df))


def _qml(df):
    """Quasimodo seviyesi: (ayı) HH+HL yapısı sonrası son dip önceki dibi kırar; QML = sol omuz tepesi (zigzag p4). Aynası boğa."""
    def f(d):
        z = zigzag(d)
        kur = _zz_yeni(z) & (z.yon == -1) & (z.p2 > z.p4) & (z.p3 > z.p5) & (z.p1 < z.p3)
        return z.p4.where(kur).ffill(limit=V["retest_bakis"])
    return pd.DataFrame({"ayi": f(df), "boga": -f(_ayna(df))})


def _qm_giris(df, q=None):
    q = _qml(df) if q is None else q
    s = _ilk(seviyeye_yakin(df, q.ayi), q.ayi) & (df.close < q.ayi)
    l = _ilk(seviyeye_yakin(df, q.boga), q.boga) & (df.close > q.boga)
    return l, s


def _breaker(df, yapi):
    """Breaker: order block kapanışla geçersizleşir (alt/üst sınır kırılır), sonra bölgeye karşı yönden geri test."""
    ob = order_block(df); yk = yapi_kirilimi(df).yon
    za = ob.boga_alt.ffill(); zu = ob.ayi_ust.ffill()
    s = retest(df, za, -1); l = retest(df, zu, 1)
    if yapi: s = s & (yk == -1); l = l & (yk == 1)
    return l, s


def _pf(df, rev=3):
    """Nokta-şekil sütun dönüşleri: kutu = ATR(14), dönüş = rev kutu. +1: sütun yukarı döndü, -1: aşağı."""
    c = df.close.to_numpy(); a = _atr(df).to_numpy(); n = len(c); out = np.zeros(n, int)
    d = 0; hi = lo = np.nan; e = np.nan
    for t in range(n):
        if np.isnan(a[t]): continue
        b = a[t]
        if d == 0:
            if np.isnan(hi): hi = lo = c[t]; continue
            hi = max(hi, c[t]); lo = min(lo, c[t])
            if c[t] - lo >= rev * b: d = 1; e = c[t]; out[t] = 1
            elif hi - c[t] >= rev * b: d = -1; e = c[t]; out[t] = -1
        elif d == 1:
            if c[t] > e: e = c[t]
            elif e - c[t] >= rev * b: d = -1; e = c[t]; out[t] = -1
        else:
            if c[t] < e: e = c[t]
            elif c[t] - e >= rev * b: d = 1; e = c[t]; out[t] = 1
    return pd.Series(out, index=df.index)


def _htf_gc(df):
    """Üst TF trend yönünde geri çekilme (EMA20/50 tanımı)."""
    y = _htf(df, trend_yonu); g = geri_cekilme(df)
    return (y == 1) & (g == 1), (y == -1) & (g == -1)


def _yapi_onay(df):
    y = swing_yapisi(df)
    return (y == 1) & (y.shift(1) != 1), (y == -1) & (y.shift(1) != -1), y


def _ob_ilk(df, tepki=True):
    ob = order_block(df)
    l = _ilk(_don(df, ob.boga_alt, ob.boga_ust, 1), ob.boga_alt)
    s = _ilk(_don(df, ob.ayi_alt, ob.ayi_ust, -1), ob.ayi_alt)
    if tepki: l = l & _tepki(df, 1); s = s & _tepki(df, -1)
    return l, s


# ===================================================================== KODLANMADI
for _k in ("113.0", "119.4", "138.6", "168.1", "195.4", "202.5", "206.0", "208.0"):
    YOK(_k, "saat penceresi (Z)")
for _k in ("122.1", "129.1", "141.1"):
    YOK(_k, "çoklu varlık (M)")
for _k in ("134.2", "235.1"):
    YOK(_k, "vadeli verisi yok (F)")
YOK("150.5", "tanımsız kavram: tam Elliott sayımı (3. dalga sonrası düzeltme/dalga 4 etiketlemesi; tanimlar.md yalnız tek dereceli itki5 ve dalga3 tanımlar)")
YOK("177.7", "tanımsız kavram: Gann zaman döngüleri (Fibonacci zaman aralıkları)")
for _k, _n in (("95.1", "yalnız hedef/kısmi kâr kuralı (Fibonacci uzantı hedefleri)"), ("107.4", "yalnız uyum filtresi (formasyon belirtilmemiş)"),
               ("109.2", "yalnız risk işareti/filtre (tükenme bayrağı)"), ("117.4", "gösterge gecikmesi ölçümü (meta analiz)"),
               ("119.0", "yalnız hedef kuralı (ölçülü hareket)"), ("127.2", "yalnız çıkış kuralı (tükenme boşluğu)"),
               ("127.3", "yalnız hedef kuralı (kaçak boşluk ölçümü)"), ("130.2", "yalnız hedef/ölçüm tanımı (P&F kutu sayımı)"),
               ("137.3", "yalnız öncelik/ağırlık filtresi"), ("139.3", "yalnız swing/trend tanımı (Magee temel nokta)"),
               ("145.1", "yalnız çıkış kuralı"), ("158.3", "yalnız sınıflandırma (boşluk türü)"),
               ("162.1", "yalnız üst TF yön filtresi"), ("172.4", "yalnız özellik/uyarı (kısa aday olarak kullanılmaz)"),
               ("190.0", "yalnız üst TF yön filtresi"), ("192.0", "yalnız üst TF yön filtresi"),
               ("199.1", "yalnız boşluk ayrımı önerisi (sinyal yok)"), ("208.3", "yalnız hedef kuralı (eşit tepe/dip TP)"),
               ("211.0", "yalnız üst TF yön filtresi"), ("214.0", "yalnız üst TF yön filtresi"), ("234.0", "yalnız çok ölçekli trend filtresi")):
    YOK(_k, "filtre: giriş yok — " + _n)


# ===================================================================== STRATEJİLER
@R("79.0", "pokebar = Donchian(kanal_n=20) dışına çıkan bar (kartta yok → varsayılan 20); geri alma süresi sahte_k=3 (kartta yok); stop M/W ayağı yerine motor varsayılanı (2xATR)")
def _s79_0(df):
    ust, alt = donchian(df, V["kanal_n"]); k = V["sahte_k"]
    lo = df.low.where(df.high > ust).ffill(limit=k).shift(1); hi = df.high.where(df.low < alt).ffill(limit=k).shift(1)
    s = (df.close < lo) & (df.close.shift(1) >= lo); l = (df.close > hi) & (df.close.shift(1) <= hi)
    return _o(l, s)


@R("79.1", "trend çizgisi = trend_cizgisi(pivot_n=5) (alt_egim>0 yükselen, ust_egim<0 düşen); dokunuş = seviyeye_yakin(yakin_atr=0.5); geri dönüş = yönde kapanış (kartta yok → varsayılan)")
def _s79_1(df):
    tc = trend_cizgisi(df)
    l = (tc.alt_egim > 0) & seviyeye_yakin(df, tc.alt) & (df.close > tc.alt) & _tepki(df, 1)
    s = (tc.ust_egim < 0) & seviyeye_yakin(df, tc.ust) & (df.close < tc.ust) & _tepki(df, -1)
    return _o(l, s)


@R("79.2", "seviye = destek_direnc_seviyeleri; sahte kırılım k=sahte_k=3 (kartta 'hızla'); 1d trend = üst TF trend_yonu (1d veride haftalık, 4h veride günlük)")
def _s79_2(df):
    y = _htf(df, trend_yonu); l, s = _sahte2(df)
    return _o(l & (y == 1), s & (y == -1))


@R("79.5", "seviye = destek_direnc_seviyeleri; geri dönüş 1-2 mum → k=2; iki yön simetrik (kartta yön yok); stop motor varsayılanı; kart kısa zaman dilimi")
def _s79_5(df):
    l, s = _sahte2(df, 2)
    return _o(l, s)


@R("80.0", "arz/talep = arz_talep_bolgesi; ilk dokunuş = bölgeye ilk geri dönüş (dışarıdan); tepki = yönde kapanış (kartta yok → varsayılan)")
def _s80_0(df):
    az = arz_talep_bolgesi(df)
    l = _ilk(_don(df, az.boga_alt, az.boga_ust, 1), az.boga_alt) & _tepki(df, 1)
    s = _ilk(_don(df, az.ayi_alt, az.ayi_ust, -1), az.ayi_alt) & _tepki(df, -1)
    return _o(l, s)


@R("80.1", "FTR = kırılan seviyenin retest_bakis=20 bar içinde kapanışla geri alınması (sahte_kirilim k=retest_bakis); kartta yok → varsayılan")
def _s80_1(df):
    l, s = _sahte2(df, V["retest_bakis"])
    return _o(l, s)


@R("80.2", "arz/talep = arz_talep_bolgesi; sıkışma = sikisma() önceki bar (BB(20,2) KC(20,1.5) içinde); bölgede long talep / short arz; kartta yok → varsayılan")
def _s80_2(df):
    az = arz_talep_bolgesi(df); sk = sikisma(df).shift(1)
    return _o(bolgede(df, az.boga_alt, az.boga_ust) & sk, bolgede(df, az.ayi_alt, az.ayi_ust) & sk)


@R("80.3", "3 sürücü: zigzag son 6 nokta; düzeltme bandı fib_geri 0.382-0.786 (kartta '0.618 civarı'); girişte karşı yön; kartta yok → varsayılan")
def _s80_3(df):
    s, l = _surucu(df, "geri")
    return _o(l, s)


@R("80.5", "bölge = arz_talep_bolgesi; yutan mum = ortak boga_yutan/ayi_yutan")
def _s80_5(df):
    az = arz_talep_bolgesi(df)
    return _o(boga_yutan(df) & bolgede(df, az.boga_alt, az.boga_ust), ayi_yutan(df) & bolgede(df, az.ayi_alt, az.ayi_ust))


@R("80.6", "Quasimodo: zigzag HH+HL sonrası son dip önceki dibi kırar; QML = sol omuz tepesi; ilk geri test (ilk dokunuş) + kapanış QML dışında; retest_bakis=20 (kartta yok); kısa=ayı, long=aynası")
def _s80_6(df):
    l, s = _qm_giris(df)
    return _o(l, s)


@R("84.3", "OBV ile divergence() (pivot tabanlı, div_max_bar=60); iki yön; kart kısa zaman dilimi")
def _s84_3(df):
    d = divergence(df, obv(df))
    return _o(d.boga, d.ayi)


@R("86.2", "üst TF yapı = swing_yapisi (1d veride haftalık); alt TF dürtü-geri çekilme = geri_cekilme() (EMA20/50)")
def _s86_2(df):
    y = _htf(df, swing_yapisi); g = geri_cekilme(df)
    return _o((y == 1) & (g == 1), (y == -1) & (g == -1))


@R("88.0", "RSI(14) veya Stokastik %K(14,3) divergence; onay = son swing tepe/dibin kapanışla kırılması, formasyon_bekleme=20 bar içinde (kartta yok → varsayılan)")
def _s88_0(df):
    rs = divergence(df, "rsi"); sk = divergence(df, stoch(df, V["sto_k"], V["sto_d"])[0]); sp = son_pivotlar(df); n = V["formasyon_bekleme"]
    l = _son(rs.boga | sk.boga, n) & kirilim(df, sp.tepe1, 1); s = _son(rs.ayi | sk.ayi, n) & kirilim(df, sp.dip1, -1)
    return _o(l, s)


def _hk_kayit(kid, nt):
    def f(df):
        l, s = _hk(df); return _o(l, s)
    R(kid, nt)(f)


for _k, _n in (("88.1", "kırılım = en yakın S/R kapanış kırılımı; hacim eşiği hacim_kat=1.5 x SMA(hacim,20) (kartta 'N ve kat' yok → varsayılan)"),
               ("107.5", "kırılım = en yakın S/R; hacim > 1.5 x son 20 ortalaması (kartta 'belirli kat' → hacim_kat=1.5 varsayılan; 20 kartta)"),
               ("164.0", "kırılım = en yakın S/R; hacim > hacim_kat=1.5 x son 20 bar ortalaması (kat kartta yok → varsayılan); iki yön"),
               ("178.0", "kırılım = en yakın S/R; hacim > 1.5 x SMA(20) olanlar alınır (kat/N kartta yok → varsayılan); düşük hacimli alınmaz"),
               ("200.0", "kırılım = en yakın S/R; hacim > 1.5 x SMA(20) (kat/N kartta yok → varsayılan); iki yön")):
    _hk_kayit(_k, _n)


@R("89.0", "bölge = arz_talep_bolgesi; yüksek hacim = asiri_hacim son n_bar=20 içinde; düşük hacim = hacim < SMA(hacim,20); reddetme = pin bar/yutan; kartta yok → varsayılan")
def _s89_0(df):
    az = arz_talep_bolgesi(df); yh = _son(asiri_hacim(df), V["n_bar"]); dh = df.volume < sma(df.volume, V["hacim_n"])
    return _o(bolgede(df, az.boga_alt, az.boga_ust) & yh & dh & _dmum(df, 1), bolgede(df, az.ayi_alt, az.ayi_ust) & yh & dh & _dmum(df, -1))


@R("89.2", "üst TF yapı = swing_yapisi, üst TF bölge = arz_talep_bolgesi (1d veride haftalık); alt TF dönüş mumu = pin bar/yutan")
def _s89_2(df):
    y = _htf(df, swing_yapisi); z = _htf(df, arz_talep_bolgesi)
    return _o((y == 1) & bolgede(df, z.boga_alt, z.boga_ust) & _dmum(df, 1), (y == -1) & bolgede(df, z.ayi_alt, z.ayi_ust) & _dmum(df, -1))


@R("89.4", "birikim()/dagitim (ortak_b) + range_tespit; giriş = range kutu kırılımı (birikim → yukarı, dağıtım → aşağı); kartta yok → varsayılan")
def _s89_4(df):
    b = birikim(df); r = range_tespit(df)
    return _o(b.birikim & (df.close > r.ust), b.dagitim & (df.close < r.alt))


@R("90.0", "hacim_profili (50 bar, 24 dilim, %70); dönüş 1-2 bar → k=2; dönüş yönü bant içine; stop motor varsayılanı (aşırı uç yerine); kart 15m teyidi yok")
def _s90_0(df):
    vp = hacim_profili(df)
    return _o(sahte_kirilim(df, vp.val, -1, 2), sahte_kirilim(df, vp.vah, 1, 2))


@R("90.1", "değer bandı = hacim_profili (50 bar); önceki bant = 50 bar önceki profil; kayma = yeni VAL > eski VAH (yukarı) / yeni VAH < eski VAL; eski sınırın testi = seviyeye_yakin + kapanış doğru tarafta")
def _s90_1(df):
    vp = hacim_profili(df); eski = vp.shift(V["profil_n"])
    l = (vp.val > eski.vah) & seviyeye_yakin(df, eski.vah) & (df.close > eski.vah)
    s = (vp.vah < eski.val) & seviyeye_yakin(df, eski.val) & (df.close < eski.val)
    return _o(l, s)


@R("90.2", "POC = hacim_profili; uzaklaşma 2 ATR (kartta); hacim azalması = hacim < SMA(20); geri dönüş mumu = pin bar/yutan; çıkış kapanış POC'a ulaşınca; kart zaman dilimi 1h")
def _s90_2(df):
    vp = hacim_profili(df); a = _atr(df); dh = df.volume < sma(df.volume, V["hacim_n"])
    l = ((vp.poc - df.close) >= 2 * a) & dh & _dmum(df, 1); s = ((df.close - vp.poc) >= 2 * a) & dh & _dmum(df, -1)
    return _o(l, s, df.close >= vp.poc, df.close <= vp.poc)


@R("90.3", "1d değer bandı = üst TF hacim_profili (VAH/VAL); 1 ATR yakınlık (kartta); reddetme = pin bar + kapanış bant içinde")
def _s90_3(df):
    vp = _htf(df, hacim_profili)
    l = seviyeye_yakin(df, vp.val, 1.0) & (pin_bar(df) == 1) & (df.close > vp.val)
    s = seviyeye_yakin(df, vp.vah, 1.0) & (pin_bar(df) == -1) & (df.close < vp.vah)
    return _o(l, s)


@R("92.1", "yanlış koparma = sahte_kirilim k=3 (kartta 1-3 mum); seviye = en yakın S/R; iptal = aynı seviyenin yeniden kapanışla kırılması (çıkış)")
def _s92_1(df):
    l, s = _sahte2(df, 3)
    return _o(l, s, kirilim(df, None, -1), kirilim(df, None, 1))


@R("93.0", "divergence('rsi') pivot tabanlı boğa/ayı uyumsuzluğu (kartta osilatör belirtilmemiş → RSI(14))")
def _s93_0(df):
    d = divergence(df, "rsi")
    return _o(d.boga, d.ayi)


@R("93.1", "osilatör = RSI(14); yeni zirve = n_bar=20 en yükseği (fiyat ve RSI birlikte), son 20 barda; orta bölge = 50 ((rsi_alt+rsi_ust)/2); giriş RSI 50'ye inince/çıkınca (kartta yok → varsayılan)")
def _s93_1(df):
    r = rsi(df.close, V["rsi_n"]); n = V["n_bar"]; mid = (V["rsi_alt"] + V["rsi_ust"]) / 2
    zi = (df.close == df.close.rolling(n).max()) & (r == r.rolling(n).max()); di = (df.close == df.close.rolling(n).min()) & (r == r.rolling(n).min())
    l = _son(zi, n) & asagi_kesti(r, mid) & (trend_yonu(df) == 1); s = _son(di, n) & yukari_kesti(r, mid) & (trend_yonu(df) == -1)
    return _o(l, s)


@R("94.0", "kırılım tuzağı = sahte_kirilim k=sahte_k=3 (kartta 'hemen'); seviye = en yakın S/R; iki yön")
def _s94_0(df):
    l, s = _sahte2(df)
    return _o(l, s)


@R("94.1", "kartta yazıldığı gibi: RSI boğa divergence (fiyat yeni dip, RSI daha yüksek dip) formasyon_bekleme=20 içinde + bas_omuz boyun çizgisi aşağı kırılımı → short (kartta tutarsızlık olabilir, literal kodlandı); hedef/çıkış motor varsayılanı")
def _s94_1(df):
    return _o(None, bas_omuz(df).sinyal & _son(divergence(df, "rsi").boga, V["formasyon_bekleme"]))


@R("94.2", "yükseliş trendi = trend_yonu==1; destek = destek_direnc_seviyeleri; boğa yutan = ortak (kapanış önceki mumun üstünde dahil); stop yutma altı yerine motor varsayılanı; yalnız long")
def _s94_2(df):
    return _o(boga_yutan(df) & (trend_yonu(df) == 1) & seviyeye_yakin(df, _S(df).destek))


@R("94.3", "kanal = kanal(df) yükselen (yon=1); alt banda yakın (yakin_atr=0.5) ve kapanış kanal içinde; yalnız long")
def _s94_3(df):
    k = kanal(df)
    return _o((k.yon == 1) & seviyeye_yakin(df, k.alt) & (df.close > k.alt))


@R("95.0", "bölge = fib_bolgesinde(0.382-0.786) (başlık); onay mumu = pin bar/yutan; iki yön")
def _s95_0(df):
    fb = fib_bolgesinde(df, 0.382, 0.786)
    return _o((fb == 1) & _dmum(df, 1), (fb == -1) & _dmum(df, -1))


@R("96.0", "destek bölgesi = destek_direnc_seviyeleri (seviyeye_yakin 0.5 ATR; kartta tanım yok); yutan boğa mumu; yalnız long (sonraki barın açılışı motorda)")
def _s96_0(df):
    return _o(boga_yutan(df) & seviyeye_yakin(df, _S(df).destek))


@R("96.1", "direnç bölgesi = destek_direnc_seviyeleri (seviyeye_yakin 0.5 ATR); yutan ayı mumu; yalnız short")
def _s96_1(df):
    return _o(None, ayi_yutan(df) & seviyeye_yakin(df, _S(df).direnc))


@R("96.3", "destek = destek_direnc_seviyeleri; yutan boğa + asiri_hacim (hacim_kat 1.5, kartta 'artış'); çıkış = en yakın direnç bölgesine değince; yalnız long; kart kısa zaman dilimi")
def _s96_3(df):
    sr = _S(df)
    return _o(boga_yutan(df) & seviyeye_yakin(df, sr.destek) & asiri_hacim(df), None, df.high >= sr.direnc.shift(1))


@R("97.0", "yatay rejim = range_tespit.aktif; range_kenari; sert dönüş = pin bar/yutan; iki yön")
def _s97_0(df):
    rk = range_kenari(df)
    return _o((rk == 1) & _dmum(df, 1), (rk == -1) & _dmum(df, -1))


@R("98.1", "yapı zayıflaması: son tepe öncekini geçemedi + yükselen dipler + son dip kapanışla kırıldı (son_pivotlar); short; kart yalnız short diyor")
def _s98_1(df):
    s, l = _sms(df)
    return _o(None, s)


@R("98.6", "üst TF trend = trend_yonu (üst periyot); düzeltme dibi = geri_cekilme()==1 (EMA20/50); çıkış = son pivot dibin kırılması; yalnız long")
def _s98_6(df):
    y = _htf(df, trend_yonu); g = geri_cekilme(df)
    return _o((y == 1) & (g == 1), None, kirilim(df, son_pivotlar(df).dip1, -1))


def _kb_sahte(df, hacim=False):
    r = range_tespit(df); k = V["sahte_k"]; ak = _son(r.aktif, k + 1)
    s = sahte_kirilim(df, r.ust, 1, k) & ak; l = sahte_kirilim(df, r.alt, -1, k) & ak
    if hacim:
        h = hacim_teyidi(df)
        s = s & _son(kirilim(df, r.ust, 1) & h, k + 1); l = l & _son(kirilim(df, r.alt, -1) & h, k + 1)
    return l, s


@R("99.1", "sıkışıklık = range_tespit (aktif); kırılım barı kapanışı sahte_k=3 bar içinde kutuya döner → ters yön; giriş/stop tik kuralı yerine motor varsayılanı")
def _s99_1(df):
    l, s = _kb_sahte(df)
    return _o(l, s)


@R("99.3", "filtre kodlandı: kutu kırılımı yalnız sahte_k=3 bar içinde kutuya dönerse aday (kartta 1-2 bar; sahte_k=3 varsayılan değil: k=2 kullanıldı) → dönüş yönünde giriş")
def _s99_3(df):
    r = range_tespit(df); ak = _son(r.aktif, 3)
    return _o(sahte_kirilim(df, r.alt, -1, 2) & ak, sahte_kirilim(df, r.ust, 1, 2) & ak)


@R("99.4", "range sınırı sahte kırılımı (k=3) + kırılım barı hacim teyitli (hacim_kat 1.5, kapanış konumu kartta tanımsız → yalnız hacim)")
def _s99_4(df):
    l, s = _kb_sahte(df, True)
    return _o(l, s)


@R("100.0", "anahtar seviye = destek_direnc_seviyeleri; yakınlık 0.5 ATR; pin_bar; fitil/gövde eşiği ortak_b pin_bar (fitil >= 2/3 aralık)")
def _s100_0(df):
    pb = pin_bar(df); sr = _S(df)
    return _o((pb == 1) & seviyeye_yakin(df, sr.destek), (pb == -1) & seviyeye_yakin(df, sr.direnc))


@R("100.1", "puan = dokunuş sayısı >= 3 (güçlü seviye tanımı); yakınlık/tarih ağırlığı yok; range_kenari girdisi olarak: range kenarı + güçlü seviye")
def _s100_1(df):
    rk = range_kenari(df); sr = _S(df)
    return _o((rk == 1) & (sr.destek_dokunus >= 3), (rk == -1) & (sr.direnc_dokunus >= 3))


@R("102.0", "üst TF yapı kırılımı yönü = yapi_kirilimi.yon (üst periyot); OTE = fib_bolgesinde(0.618-0.786); stop yapı karşı ucu yerine motor varsayılanı")
def _s102_0(df):
    yon = _htf(df, lambda h: yapi_kirilimi(h).yon); fb = fib_bolgesinde(df, *V["ote"])
    return _o((yon == 1) & (fb == 1), (yon == -1) & (fb == -1))


@R("102.1", "order_block (yapı kırılımı öncesi son ters mum); ilk dönüş + yönde tepki (kapanış yönde)")
def _s102_1(df):
    l, s = _ob_ilk(df)
    return _o(l, s)


@R("102.2", "SMS: yükselen dipler + son tepe öncekini geçemedi + önceki dip kapanışla kırıldı; short (trend karşıtı), long aynası; kartta çıkış filtresi: long_cikis = SMS short")
def _s102_2(df):
    s, l = _sms(df)
    return _o(l, s, s, l)


@R("102.3", "likidite_supurme son formasyon_bekleme=20 bar içinde + aynı yönde bos/choch (kısa vadeli yapı kırılımı); kartta yok → varsayılan")
def _s102_3(df):
    ls = likidite_supurme(df); yk = yapi_kirilimi(df); k = yk.bos + yk.choch; n = V["formasyon_bekleme"]
    return _o(_son(ls == 1, n) & (k == 1), _son(ls == -1, n) & (k == -1))


@R("102.4", "RH/RL = range_tespit (aktif) kutu; BMS = yapi_kirilimi.yon aynı yönde; kırılım sonrası aralık sınırına geri test = retest()")
def _s102_4(df):
    r = range_tespit(df); yon = yapi_kirilimi(df).yon
    return _o(retest(df, r.ust.where(r.aktif), 1) & (yon == 1), retest(df, r.alt.where(r.aktif), -1) & (yon == -1))


@R("102.5", "tek zaman dilimi uyarlaması: üst TF yön = swing_yapisi; OB bölgesinde (son 20 barda) + bos/choch yönde; kart kısa zaman dilimi")
def _s102_5(df):
    y = _htf(df, swing_yapisi); ob = order_block(df); yk = yapi_kirilimi(df); k = yk.bos + yk.choch; n = V["formasyon_bekleme"]
    l = (y == 1) & _son(bolgede(df, ob.boga_alt, ob.boga_ust), n) & (k == 1); s = (y == -1) & _son(bolgede(df, ob.ayi_alt, ob.ayi_ust), n) & (k == -1)
    return _o(l, s)


def _harm(kid, nt, tipler, dmum=False):
    def f(df):
        h = harmonik(df)[tipler]; l = (h == 1).any(axis=1); s = (h == -1).any(axis=1)
        if dmum:
            n = V["sahte_k"]; l = _son(l, n) & _dmum(df, 1); s = _son(s, n) & _dmum(df, -1)
        return _o(l, s)
    R(kid, nt)(f)


_harm("105.3", "harmonik(): kartta Gartley, Bat(yarasa), Cypher; Cypher ortak_b'de tanımsız → yalnız gartley+yarasa; D onayında giriş", ["gartley", "yarasa"])
_harm("135.4", "harmonik(): gartley, yarasa, kelebek (kartta Gartley/Bat/Kelebek); tolerans harmonik_tol=%8 (kartta 'önceden sabitle' → varsayılan)", ["gartley", "yarasa", "kelebek"])
_harm("150.6", "harmonik(): Gartley; tolerans %8 varsayılan", ["gartley"])
_harm("179.0", "harmonik(): gartley/yarasa/kelebek/yengec; D onayı sahte_k=3 bar içinde + dönüş mumu (pin bar/yutan); tolerans %8 varsayılan", ["gartley", "yarasa", "kelebek", "yengec"], True)


@R("105.4", "elliott().dalga3: 0-1-2 kurulu ve kapanış 1. dalga tepesini aşar (tek dereceli); iki yön")
def _s105_4(df):
    e = elliott(df).dalga3
    return _o(e == 1, e == -1)


@R("106.0", "yutan mum + bölge (arz_talep_bolgesi veya destek/direnç seviyeye_yakin); ortak yutan mum tanımı")
def _s106_0(df):
    az = arz_talep_bolgesi(df); sr = _S(df)
    l = boga_yutan(df) & (bolgede(df, az.boga_alt, az.boga_ust) | seviyeye_yakin(df, sr.destek))
    s = ayi_yutan(df) & (bolgede(df, az.ayi_alt, az.ayi_ust) | seviyeye_yakin(df, sr.direnc))
    return _o(l, s)


@R("106.1", "çift cımbız: art arda iki pin_bar (aynı yön) ve fitil uçları yakin_atr=0.5 ATR içinde (aynı bölge); alt fitil → long, üst fitil → short")
def _s106_1(df):
    pb = pin_bar(df); tol = V["yakin_atr"] * _atr(df)
    l = (pb == 1) & (pb.shift(1) == 1) & ((df.low - df.low.shift(1)).abs() <= tol)
    s = (pb == -1) & (pb.shift(1) == -1) & ((df.high - df.high.shift(1)).abs() <= tol)
    return _o(l, s)


@R("106.4", "yapısal bölge = üst TF destek_direnc_seviyeleri (üst periyot); reddetme mumu = pin bar/yutan")
def _s106_4(df):
    h = _htf(df, destek_direnc_seviyeleri)
    return _o(seviyeye_yakin(df, h.destek) & _dmum(df, 1), seviyeye_yakin(df, h.direnc) & _dmum(df, -1))


@R("109.4", "birincil trend = üst TF trend_yonu; küçük karşı hareket = geri_cekilme() (EMA20/50); yalnız birincil yönde")
def _s109_4(df):
    l, s = _htf_gc(df)
    return _o(l, s)


@R("110.5", "bayrak() boğa (direk ATR/yüzde kartta yok → ortak_b varsayılanları); yalnız long; kart kısa zaman dilimi")
def _s110_5(df):
    return _o(bayrak(df).yon == 1)


@R("110.6", "hacimsiz direnç kırılımı = kirilim & ~hacim_teyidi (son sahte_k+1 barda); sonra seviye altına dönüş = sahte_kirilim(k=3); yalnız short")
def _s110_6(df):
    zayif = _son(kirilim(df, None, 1) & ~hacim_teyidi(df), V["sahte_k"] + 1)
    return _o(None, sahte_kirilim(df, None, 1) & zayif)


@R("111.2", "dönüş mumu = pin bar veya yutan mum; seviye = destek_direnc_seviyeleri (yakın = 0.5 ATR)")
def _s111_2(df):
    sr = _S(df)
    return _o(_dmum(df, 1) & seviyeye_yakin(df, sr.destek), _dmum(df, -1) & seviyeye_yakin(df, sr.direnc))


@R("114.0", "swing = son_pivotlar; trend dönüşü = choch() (kapanış bazlı); stop son karşı swing yerine motor varsayılanı")
def _s114_0(df):
    c = choch(df)
    return _o(c == 1, c == -1)


@R("114.1", "seviyeler 37.5/50/62.5 → fib_bolgesinde(0.375, 0.625) (son zigzag bacağı); dönüş mumu = pin bar/yutan; Gann açısı değil yüzde geri çekilme")
def _s114_1(df):
    fb = fib_bolgesinde(df, 0.375, 0.625)
    return _o((fb == 1) & _dmum(df, 1), (fb == -1) & _dmum(df, -1))


@R("114.3", "sinyal dibi: önceki yapı düşen (swing_yapisi==-1), son tepe kapanışla kırıldı (ilk bacak tamam) ve bacak >= itki_atr=1.5 ATR (kartta hacim/mesafe eşiği yok → varsayılan); simetrik short")
def _s114_3(df):
    s = son_pivotlar(df); a = _atr(df); y = swing_yapisi(df).shift(1); e = V["itki_atr"] * a
    l = kirilim(df, s.tepe1, 1) & (y == -1) & ((df.close - s.dip1) >= e)
    sh = kirilim(df, s.dip1, -1) & (y == 1) & ((s.tepe1 - df.close) >= e)
    return _o(l, sh)


@R("116.0", "cift_tepe/cift_dip boyun kırılımı sonrası retest(); stop reddedilen mumun üstü yerine motor varsayılanı; simetrik (çift dip long)")
def _s116_0(df):
    return _o(retest(df, cift_dip(df).boyun, 1), retest(df, cift_tepe(df).boyun, -1))


@R("116.1", "çift tepe boyun kırılımından (sinyal) sonraki mum kırılım mumunun düşüğünün altında kapanırsa short; yalnız short")
def _s116_1(df):
    return _o(None, cift_tepe(df).sinyal.shift(1).fillna(False) & (df.close < df.low.shift(1)))


@R("119.1", "güçlü trend (ADX>=25) range_n bar önce + range_tespit sonrası trend yönünde sahte kırılım (k=3) → ters yön")
def _s119_1(df):
    r = range_tespit(df); gt = guclu_trend(df).shift(V["range_n"])
    return _o(sahte_kirilim(df, r.alt, -1) & (gt == -1), sahte_kirilim(df, r.ust, 1) & (gt == 1))


def _kama3(kid, nt):
    def f(df):
        k = kama(df).kirilim; s, l = _surucu(df, "azalan"); n = V["formasyon_bekleme"]
        return _o((k == 1) & _son(l, n), (k == -1) & _son(s, n))
    R(kid, nt)(f)


_kama3("119.2", "üç itme = zigzag 3 ardışık yeni uç + bacaklar küçülüyor (momentum azalıyor); kama() çizgi kırılımı son formasyon_bekleme=20 içinde; ters yön")
_kama3("138.1", "üç itme = zigzag 3 ardışık yeni uç + bacaklar küçülüyor; kama() kırılımı son 20 bar içinde; ters yön")


@R("120.2", "üst TF trend_yonu; geri çekilme = geri_cekilme() son 20 barda; yapı dönüşü = bos/choch yönde")
def _s120_2(df):
    y = _htf(df, trend_yonu); g = geri_cekilme(df); yk = yapi_kirilimi(df); k = yk.bos + yk.choch; n = V["formasyon_bekleme"]
    return _o((y == 1) & _son(g == 1, n) & (k == 1), (y == -1) & _son(g == -1, n) & (k == -1))


@R("124.0", "yanlış kırılım k=2 (kartta 1-2 mum): kapanışla geri alma = ters yönde kırılım; seviye = en yakın S/R")
def _s124_0(df):
    l, s = _sahte2(df, 2)
    return _o(l, s)


@R("124.5", "retest() girişi; geri dönüş seviyeyi kapanışla geri alırsa çıkış (iptal) = sahte_kirilim; iki yön (kartta 'alay molası' ayrı tanım yok)")
def _s124_5(df):
    return _o(retest(df, None, 1), retest(df, None, -1), sahte_kirilim(df, None, 1), sahte_kirilim(df, None, -1))


@R("125.0", "büyük TF trend yönü = üst TF trend_yonu; mum = pin bar/yutan; S/R yakınlığı 0.5 ATR")
def _s125_0(df):
    y = _htf(df, trend_yonu); sr = _S(df)
    return _o(_dmum(df, 1) & (y == 1) & seviyeye_yakin(df, sr.destek), _dmum(df, -1) & (y == -1) & seviyeye_yakin(df, sr.direnc))


@R("126.2", "yeterince dokunulmuş = *_dokunus >= 3; tepki = pin bar/yutan; iki yön (kırılım yerine yalnız dönüş)")
def _s126_2(df):
    sr = _S(df)
    return _o(_dmum(df, 1) & seviyeye_yakin(df, sr.destek) & (sr.destek_dokunus >= 3), _dmum(df, -1) & seviyeye_yakin(df, sr.direnc) & (sr.direnc_dokunus >= 3))


@R("127.1", "boşluk = bosluk()==1 ve (open - önceki high) >= atr_kat=2.0 x ATR (kartta 'belirli kat' → varsayılan); yüksek hacim = asiri_hacim; önceki bar range_tespit.aktif (konsolidasyon); çıkış = boşluk altına (önceki high) kapanış; yalnız long")
def _s127_1(df):
    gap = (bosluk(df) == 1) & ((df.open - df.high.shift(1)) >= V["atr_kat"] * _atr(df).shift(1))
    l = gap & asiri_hacim(df) & range_tespit(df).aktif.shift(1).fillna(False).astype(bool)
    return _o(l, None, df.close < df.high.shift(1).where(l).ffill())


@R("133.1", "ana trend = üst TF trend_yonu; geri çekilme = geri_cekilme() (EMA20/50)")
def _s133_1(df):
    l, s = _htf_gc(df)
    return _o(l, s)


@R("133.2", "kanal = kanal(); kenara yakın (0.5 ATR) + dönüş mumu; kanal kırılımı (kapanış) çıkış")
def _s133_2(df):
    k = kanal(df)
    return _o(seviyeye_yakin(df, k.alt) & _dmum(df, 1), seviyeye_yakin(df, k.ust) & _dmum(df, -1), kirilim(df, k.alt, -1), kirilim(df, k.ust, 1))


@R("135.1", "geri çekilme = geri_cekilme() (EMA); derinlik = fib_seviyeleri().oran 0.382-0.618 (kartta; 0.786 dışarıda); iki yön")
def _s135_1(df):
    f = fib_seviyeleri(df); g = geri_cekilme(df); ok = (f.oran >= 0.382) & (f.oran <= 0.618)
    return _o((g == 1) & (f.yon == 1) & ok, (g == -1) & (f.yon == -1) & ok)


@R("135.2", "giriş = en yakın S/R kırılımı (kartta 'kırılım'); hedef = fib_seviyeleri.u1272 (kartta 1.272/1.618; 1.272 seçildi) giriş barında sabitlenir; hedef çıkışı")
def _s135_2(df):
    f = fib_seviyeleri(df); kl = kirilim(df, None, 1); ks = kirilim(df, None, -1)
    hl = f.u1272.where(kl).ffill(limit=V["formasyon_bekleme"]); hs = f.u1272.where(ks).ffill(limit=V["formasyon_bekleme"])
    return _o(kl, ks, df.high >= hl, df.low <= hs)


@R("135.3", "basamak: zigzag (dip onayında) iki itki I1,I2; I2/I1 = 1.272 veya 1.618 ±%8 (harmonik_tol); basamaklı yükselen tepe/dipler; 3. kademe başında giriş; stop uzantı seviyesi yerine motor varsayılanı")
def _s135_3(df):
    def f(d):
        z = zigzag(d); r = (z.p2 - z.p3) / (z.p4 - z.p5); t = V["harmonik_tol"]
        ok = ((r - 1.272).abs() <= t * 1.272) | ((r - 1.618).abs() <= t * 1.618)
        return _zz_yeni(z) & (z.yon == -1) & ok & (z.p2 > z.p4) & (z.p3 > z.p5)
    return _o(f(df), f(_ayna(df)))


@R("135.5", "fraktal = son_pivotlar(n=2) (2 mum her yan); kırılan fraktal seviyesine retest(); long (tepe fraktalı destek olur) / short")
def _s135_5(df):
    sp = son_pivotlar(df, n=2)
    return _o(retest(df, sp.tepe1, 1), retest(df, sp.dip1, -1))


@R("138.0", "spike = itki_mumu (>=1.5 ATR, gövde %60) trend yönünde (trend_yonu); ters yönde itki mumu + kapanış spike orta noktasını (high+low)/2 geçer → ters giriş")
def _s138_0(df):
    it = itki_mumu(df); mid = (df.high.shift(1) + df.low.shift(1)) / 2; ty = trend_yonu(df).shift(1)
    s = (it.shift(1) == 1) & (it == -1) & (df.close < mid) & (ty == 1)
    l = (it.shift(1) == -1) & (it == 1) & (df.close > mid) & (ty == -1)
    return _o(l, s)


@R("138.2", "başarısız kırılım = sahte_kirilim k=2 (1-2 mum); seviye = en yakın S/R; giriş geri alan mumun kapanışında")
def _s138_2(df):
    l, s = _sahte2(df, 2)
    return _o(l, s)


@R("138.4", "çift tepe: zigzag son iki tepe cift_tol_atr=0.5 ATR içinde, sonra daha düşük tepe (p1 < min); short; çift dip aynası long")
def _s138_4(df):
    def f(d):
        z = zigzag(d); a = _atr(d)
        return _zz_yeni(z) & (z.yon == 1) & ((z.p3 - z.p5).abs() <= V["cift_tol_atr"] * a) & (z.p1 < np.minimum(z.p3, z.p5))
    return _o(f(_ayna(df)), f(df))


@R("138.7", "kısa vadeli trend çizgisi = trend_cizgisi(pivot_n=2) (kartta 2-10 mum); kapanışla kırılım + 1-2 bar içinde çizgi içine dönüş → ters yön; kart kısa zaman dilimi")
def _s138_7(df):
    tc = trend_cizgisi(df, n=2)
    ku = _son(kirilim(df, tc.ust, 1, tc.ust_egim) & (tc.ust_egim < 0), 2).shift(1).fillna(False)
    kd = _son(kirilim(df, tc.alt, -1, tc.alt_egim) & (tc.alt_egim > 0), 2).shift(1).fillna(False)
    return _o(kd & (df.close > tc.alt), ku & (df.close < tc.ust))


@R("139.0", "formasyon = range_tespit kutusu; kırılım = kutu üst/alt kapanış kırılımı; hedef = kırılım seviyesi ± kutu yüksekliği (formasyon_bekleme=20 bar içinde çıkış)")
def _s139_0(df):
    r = range_tespit(df); kl = kirilim(df, r.ust.where(r.aktif), 1); ks = kirilim(df, r.alt.where(r.aktif), -1); h = r.ust - r.alt; n = V["formasyon_bekleme"]
    hl = (r.ust + h).where(kl).ffill(limit=n); hs = (r.alt - h).where(ks).ffill(limit=n)
    return _o(kl, ks, df.high >= hl, df.low <= hs)


@R("140.0", "swing = son_pivotlar; iki ardışık kapanış (kırılım barı + 1 bar) seviyenin ötesinde; iki yön")
def _s140_0(df):
    s = son_pivotlar(df)
    return _o(_onayli(df, kirilim(df, s.tepe1, 1), s.tepe1.shift(1), 1, 2), _onayli(df, kirilim(df, s.dip1, -1), s.dip1.shift(1), -1, 2))


@R("141.7", "yükselen 1-2-3 = donus_123() boğa (düşük dip, yüksek dip, 2'nin kırılımı = sinyal); yalnız long")
def _s141_7(df):
    return _o(donus_123(df) == 1)


@R("143.0", "bant = seviye ±yakin_atr=0.5 ATR (kartta 'sabit oran'); bant testi sonrası bant dışı kapanış (bar t-1 testi, t kapanışı bant üstü/altı); iki yön")
def _s143_0(df):
    sr = _S(df); tol = (V["yakin_atr"] * _atr(df)).shift(1)
    l = seviyeye_yakin(df, sr.destek).shift(1).fillna(False).astype(bool) & (df.close > sr.destek.shift(1) + tol)
    s = seviyeye_yakin(df, sr.direnc).shift(1).fillna(False).astype(bool) & (df.close < sr.direnc.shift(1) - tol)
    return _o(l, s)


@R("143.1", "fitil ucu seviyeyi aşar + kapanış içeride (S/R); sahte kırılım etiketi → ters yön giriş; kapanışla kırılım değil fitil")
def _s143_1(df):
    sr = _S(df); d = sr.direnc.shift(1); t = sr.destek.shift(1)
    return _o((df.low < t) & (df.close > t), (df.high > d) & (df.close < d))


@R("143.3", "bölge = arz_talep_bolgesi (dar baz + itki); ilk dönüş + tepki (yönde kapanış); trend yönünde (trend_yonu); 2./3. dokunuş alınmaz")
def _s143_3(df):
    az = arz_talep_bolgesi(df); ty = trend_yonu(df)
    l = _ilk(_don(df, az.boga_alt, az.boga_ust, 1), az.boga_alt) & _tepki(df, 1) & (ty == 1)
    s = _ilk(_don(df, az.ayi_alt, az.ayi_ust, -1), az.ayi_alt) & _tepki(df, -1) & (ty == -1)
    return _o(l, s)


@R("143.4", "kırılan direnç (S/R) retest; test mumu gövdesi seviyenin üstünde; yalnız long")
def _s143_4(df):
    sr = _S(df)
    return _o(_rt(df, kirilim(df, None, 1), sr.direnc.shift(1), 1, True))


@R("144.1", "sıkışma = range_tespit(aktif); hacim kuruması = ort. hacim(20) < önceki 20 bar ort.; kırılım = hacim_teyidi'li kutu kırılımı; iki yön")
def _s144_1(df):
    r = range_tespit(df); n = V["range_n"]; vo = df.volume.rolling(n).mean(); kur = (vo < vo.shift(n)).shift(1).fillna(False).astype(bool); h = hacim_teyidi(df)
    return _o(kirilim(df, r.ust.where(r.aktif), 1) & h & kur, kirilim(df, r.alt.where(r.aktif), -1) & h & kur)


@R("144.2", "giriş = baş-omuz/ters baş-omuz boyun kırılımı veya üçgen kırılımı; hedef = formasyon yüksekliği (ortak_b hedef kolonu / üçgen yüksekliği), formasyon_bekleme=20 bar")
def _s144_2(df):
    bo = bas_omuz(df); tb = ters_bas_omuz(df); ug = ucgen(df); n = V["formasyon_bekleme"]
    ul = ug.kirilim == 1; us = ug.kirilim == -1
    hl = (df.close + ug.yukseklik).where(ul).ffill(limit=n); hs = (df.close - ug.yukseklik).where(us).ffill(limit=n)
    return _o(tb.sinyal | ul, bo.sinyal | us, (df.high >= tb.hedef.ffill(limit=n)) | (df.high >= hl), (df.low <= bo.hedef.ffill(limit=n)) | (df.low <= hs))


@R("144.5", "1h seviyesi = üst TF destek_direnc_seviyeleri; kırılım = kapanışla; iki yön; kart kısa zaman dilimi")
def _s144_5(df):
    h = _htf(df, destek_direnc_seviyeleri)
    return _o(kirilim(df, h.direnc, 1), kirilim(df, h.destek, -1))


@R("145.0", "maliyet seviyesi = önceki 50 bar penceresinin POC'u (hacim_profili, profil_n kadar geri); fiyat alttan seviyeye çıkıp kapanış altında kalır → short; kartta yön yok → short")
def _s145_0(df):
    poc = hacim_profili(df).poc.shift(V["profil_n"])
    return _o(None, (df.high >= poc - V["yakin_atr"] * _atr(df)) & (df.close < poc) & (df.close.shift(1) < poc))


@R("150.4", "aşırı sapma = (close-SMA200)/std200 > bb_k=2.0 (kartta 'aşırı' yok → varsayılan) + asiri_hacim; karşı yönlü işlem")
def _s150_4(df):
    z = (df.close - sma(df.close, V["ma_cok_uzun"])) / df.close.rolling(V["ma_cok_uzun"]).std(); ah = asiri_hacim(df)
    return _o((z < -V["bb_k"]) & ah, (z > V["bb_k"]) & ah)


@R("152.1", "geçici karşı hareket = geri_cekilme() (üst TF trend yönünde); yalnız üst TF trend yönünde giriş; süre/derinlik eşiği kartta yok → EMA20/50 tanımı")
def _s152_1(df):
    l, s = _htf_gc(df)
    return _o(l, s)


@R("153.1", "kırılım = en yakın S/R; 3 ardışık kapanış (kırılım barı + 2) seviyenin ötesinde; iki yön")
def _s153_1(df):
    sr = _S(df)
    return _o(_onayli(df, kirilim(df, None, 1), sr.direnc.shift(1), 1, 3), _onayli(df, kirilim(df, None, -1), sr.destek.shift(1), -1, 3))


@R("154.6", "trend giderilmiş salınım = close - SMA(close, n_bar=20) sıfır geçişi (kartta periyot yok → n_bar); yön = üst TF trend_yonu; kart kısa zaman dilimi")
def _s154_6(df):
    o = df.close - sma(df.close, V["n_bar"]); y = _htf(df, trend_yonu)
    return _o(yukari_kesti(o, 0) & (y == 1), asagi_kesti(o, 0) & (y == -1))


@R("155.0", "üs = range_tespit kutusu; kırılım sonrası ilk geri çekilme = retest(); iki yön")
def _s155_0(df):
    r = range_tespit(df)
    return _o(retest(df, r.ust.where(r.aktif), 1), retest(df, r.alt.where(r.aktif), -1))


@R("155.1", "başarısız kırılım = sahte_kirilim k=3 (kartta 'kısa süreliğine'); en yakın S/R; iki yön")
def _s155_1(df):
    l, s = _sahte2(df)
    return _o(l, s)


@R("155.2", "üst TF trend_yonu; geri çekilme = geri_cekilme() son 20 barda; alt TF yapı kırılımı = bos/choch")
def _s155_2(df):
    y = _htf(df, trend_yonu); g = geri_cekilme(df); yk = yapi_kirilimi(df); k = yk.bos + yk.choch; n = V["formasyon_bekleme"]
    return _o((y == 1) & _son(g == 1, n) & (k == 1), (y == -1) & _son(g == -1, n) & (k == -1))


@R("155.3", "range = range_tespit (ADX<25 → trend rejiminde devre dışı); kenar = range_kenari; dönüş mumu; çıkış = range orta bandı")
def _s155_3(df):
    rk = range_kenari(df); r = range_tespit(df)
    return _o((rk == 1) & _dmum(df, 1), (rk == -1) & _dmum(df, -1), df.close >= r.orta, df.close <= r.orta)


@R("155.4", "dönüş sinyali = choch(); bekleme süresi formasyon_bekleme=20 bar (kartta tanımlanmamış → varsayılan); ters choch ile eski yönde giriş")
def _s155_4(df):
    c = choch(df); n = V["formasyon_bekleme"]
    return _o((c == 1) & _son(c.shift(1) == -1, n), (c == -1) & _son(c.shift(1) == 1, n))


@R("157.0", "giriş = en yakın S/R kapanış kırılımı veya düşen/yükselen trend çizgisi kırılımı (trend_cizgisi)")
def _s157_0(df):
    tc = trend_cizgisi(df)
    l = kirilim(df, None, 1) | (kirilim(df, tc.ust, 1, tc.ust_egim) & (tc.ust_egim < 0))
    s = kirilim(df, None, -1) | (kirilim(df, tc.alt, -1, tc.alt_egim) & (tc.alt_egim > 0))
    return _o(l, s)


@R("158.0", "puanlar: trend_yonu, RSI>50, OBV>SMA(OBV,20), swing_yapisi (her biri ±1); eşik kartta yok → |skor|>=3 (4 üzerinden)")
def _s158_0(df):
    r = rsi(df.close, V["rsi_n"]); o = obv(df)
    sk = trend_yonu(df) + np.sign(r - 50) + np.sign(o - sma(o, V["hacim_n"])) + swing_yapisi(df)
    return _o(sk >= 3, sk <= -3)


@R("158.5", "yüzde geri çekilme bandı %33-%67 = fib_bolgesinde(1/3, 2/3) (kartta ör. %33,%50,%67); tepki = pin bar/yutan; hız çizgisi yok")
def _s158_5(df):
    fb = fib_bolgesinde(df, 0.33, 0.67)
    return _o((fb == 1) & _dmum(df, 1), (fb == -1) & _dmum(df, -1))


@R("158.6", "P&F: kutu = ATR(14) (kartta kutu boyutu yok), dönüş 3 kutu (kartta ör. 3); sütun yukarı/aşağı dönüşünde giriş")
def _s158_6(df):
    p = _pf(df)
    return _o(p == 1, p == -1)


@R("159.0", "son belirgin dip/tepe = son_pivotlar dip1/tepe1; yakınlık yakin_atr=0.5 ATR; ters mum = pin bar/yutan")
def _s159_0(df):
    sp = son_pivotlar(df)
    return _o(seviyeye_yakin(df, sp.dip1) & _dmum(df, 1), seviyeye_yakin(df, sp.tepe1) & _dmum(df, -1))


@R("160.3", "bayrak() (ortak_b varsayılanları: direk >= 4 ATR, 5-15 bar); iki yön")
def _s160_3(df):
    b = bayrak(df).yon
    return _o(b == 1, b == -1)


@R("162.0", "trend onayı = swing_yapisi (yükselen tepe+dip → +1); yapı +1 olunca long, çıkış yapı +1 değilken ('belirsiz'); simetrik")
def _s162_0(df):
    l, s, y = _yapi_onay(df)
    return _o(l, s, y != 1, y != -1)


@R("162.2", "önceki tepe kapanışla aşılır (son_pivotlar.tepe1) + formasyon_bekleme=20 bar içinde seviyenin üstünde yeni onaylı swing tepe; yalnız long")
def _s162_2(df):
    s = son_pivotlar(df); lvl = s.tepe1.shift(1).where(kirilim(df, s.tepe1, 1)).ffill(limit=V["formasyon_bekleme"])
    return _o((s.tepe1_i != s.tepe1_i.shift(1)) & (s.tepe1 > lvl) & (df.close > lvl))


@R("165.0", "büyük gövde = itki_mumu; bölge = mumun [low,high]'ı (kapanış altına inince geçersiz); fiyat bölgeye dışarıdan dönünce ilk dokunuş + dönüş mumu")
def _s165_0(df):
    z = _iki_yon(df, lambda d: _bolge_izle(d, itki_mumu(d) == 1, d.low, d.high)).shift(1)
    l = _ilk(_don(df, z.boga_alt, z.boga_ust, 1), z.boga_alt) & _dmum(df, 1)
    s = _ilk(_don(df, z.ayi_alt, z.ayi_ust, -1), z.ayi_alt) & _dmum(df, -1)
    return _o(l, s)


@R("167.0", "simetrik/yükselen üçgen (ucgen()) kırılımı iki yönde; hedef = kırılım kapanışı ± üçgen yüksekliği (20 bar)")
def _s167_0(df):
    ug = ucgen(df); tip = (ug.simetrik | ug.yukselen).shift(1).fillna(False).astype(bool); n = V["formasyon_bekleme"]
    ul = (ug.kirilim == 1) & tip; us = (ug.kirilim == -1) & tip
    return _o(ul, us, df.high >= (df.close + ug.yukseklik).where(ul).ffill(limit=n), df.low <= (df.close - ug.yukseklik).where(us).ffill(limit=n))


@R("167.1", "range_kenari (range_tespit: 20 bar, <=5 ATR, ADX<25); teyit kuralı yok")
def _s167_1(df):
    rk = range_kenari(df)
    return _o(rk == 1, rk == -1)


@R("167.2", "bas_omuz boyun kırılımı → short; ters_bas_omuz boyun kırılımı → long (kartta teyit eşiği yok → ortak_b tanımı)")
def _s167_2(df):
    return _o(ters_bas_omuz(df).sinyal, bas_omuz(df).sinyal)


@R("167.3", "yuvarlak_dip sinyali → long; aynası yuvarlak tepe → short (ardışık yüksek/düşük teyidi yok, ortak_b tanımı)")
def _s167_3(df):
    return _o(yuvarlak_dip(df).sinyal, yuvarlak_dip(_ayna(df)).sinyal)


@R("168.0", "hacimli kırılım = S/R kırılımı & hacim_teyidi; kırılan seviyeye geri dönüş = retest (retest_bakis=20, 0.5 ATR); iki yön")
def _s168_0(df):
    sr = _S(df); h = hacim_teyidi(df)
    return _o(_rt(df, kirilim(df, None, 1) & h, sr.direnc.shift(1), 1), _rt(df, kirilim(df, None, -1) & h, sr.destek.shift(1), -1))


@R("168.2", "iki başarısız kırılım = aynı seviyede (yakin_atr=0.5 ATR) iki sahte_kirilim; ikincisinde ters yön giriş (kartta 'üçüncü deneme' → ikinci başarısızlık sonrası)")
def _s168_2(df):
    sr = _S(df); a = _atr(df)
    def f(seviye, yon):
        fl = sahte_kirilim(df, seviye, yon); lv = seviye.shift(1).where(fl); prev = lv.ffill().shift(1)
        return fl & ((lv - prev).abs() <= V["yakin_atr"] * a)
    return _o(f(sr.destek, -1), f(sr.direnc, 1))


@R("168.4", "spring = birikim().spring (range kenarı dışına iğne + içeride kapanış) ve son range_n=20 barda sikisma(); yalnız long")
def _s168_4(df):
    return _o(birikim(df).spring & _son(sikisma(df), V["range_n"]))


@R("169.0", "bant = fib_bolgesinde(0.382-0.618); dönüş mumu = pin bar/yutan; iki yön")
def _s169_0(df):
    fb = fib_bolgesinde(df, 0.382, 0.618)
    return _o((fb == 1) & _dmum(df, 1), (fb == -1) & _dmum(df, -1))


@R("170.0", "geri çekilme bitişi = geri_cekilme() (EMA20/50); ölçülü hedef (geri çekilme boyu) kodlanmadı, motor varsayılan stop/çıkış")
def _s170_0(df):
    g = geri_cekilme(df)
    return _o(g == 1, g == -1)


@R("172.1", "sıkışma/range kenar adayları = range_kenari; hedef = Bollinger orta bandı (kartta 'orta veya karşı bant' → orta bant seçildi)")
def _s172_1(df):
    rk = range_kenari(df); m = bollinger(df.close, V["bb_n"], V["bb_k"])[1]
    return _o(rk == 1, rk == -1, df.close >= m, df.close <= m)


@R("172.2", "giriş = fib_bolgesinde(0.382-0.618); hedef = fib_seviyeleri.u1618 (kartta 1.0/1.618; 1.618 seçildi) girişte sabitlenir; 20 bar")
def _s172_2(df):
    fb = fib_bolgesinde(df, 0.382, 0.618); f = fib_seviyeleri(df); l = fb == 1; s = fb == -1; n = V["formasyon_bekleme"]
    return _o(l, s, df.high >= f.u1618.where(l).ffill(limit=n), df.low <= f.u1618.where(s).ffill(limit=n))


@R("172.6", "bayrak 2-7 bar (kartta; bayrak_min/max geçici), direk/hacim ortak_b varsayılanları; fiyat EMA(ma_kisa=20) üstünde/altında; iki yön; kart kısa zaman dilimi")
def _s172_6(df):
    b = _bayrak_ara(df, 2, 7).yon; e = ema(df.close, V["ma_kisa"])
    return _o((b == 1) & (df.close > e), (b == -1) & (df.close < e))


@R("174.1", "trend = trend_yonu; S/R yakınlığı 0.5 ATR; pin bar/yutan; bağlam dışı sinyal yok")
def _s174_1(df):
    ty = trend_yonu(df); sr = _S(df)
    return _o(_dmum(df, 1) & (ty == 1) & seviyeye_yakin(df, sr.destek), _dmum(df, -1) & (ty == -1) & seviyeye_yakin(df, sr.direnc))


@R("174.2", "sahte_kirilim k=3 (kartta 'kısa sürede'), en yakın S/R; dönüş yönünde giriş")
def _s174_2(df):
    l, s = _sahte2(df)
    return _o(l, s)


@R("177.0", "RSI veya MACD divergence; 'güçlü' = hacim < SMA(hacim,20) (kartta düşük hacim)")
def _s177_0(df):
    r = divergence(df, "rsi"); m = divergence(df, "macd"); dh = df.volume < sma(df.volume, V["hacim_n"])
    return _o((r.boga | m.boga) & dh, (r.ayi | m.ayi) & dh)


@R("177.3", "%50 = fib_seviyeleri.g500 yakını; teyit = RSI divergence son n_bar=20 içinde VEYA EMA20>EMA50 (trend EMA); iki yön")
def _s177_3(df):
    f = fib_seviyeleri(df); d = divergence(df, "rsi"); e1 = ema(df.close, V["ma_kisa"]); e2 = ema(df.close, V["ma_uzun"]); n = V["n_bar"]
    l = (f.yon == 1) & seviyeye_yakin(df, f.g500) & (_son(d.boga, n) | (e1 > e2)); s = (f.yon == -1) & seviyeye_yakin(df, f.g500) & (_son(d.ayi, n) | (e1 < e2))
    return _o(l, s)


@R("177.6", "yakınsayan çizgiler = ucgen()/kama() çizgi kırılımı (test koşulu ayrıca aranmadı); iki yön")
def _s177_6(df):
    k = ucgen(df).kirilim + kama(df).kirilim
    return _o(k >= 1, k <= -1)


@R("179.1", "retest() (seviye = pivot kümeleri) + reddetme = yönde kapanış; iki yön")
def _s179_1(df):
    return _o(retest(df, None, 1) & _tepki(df, 1), retest(df, None, -1) & _tepki(df, -1))


@R("179.2", "kanal = kanal(); kanal yönünde (yükselen → alt banda long, düşen → üst banda short); dönüş mumu; hedef = karşı bant (kartta 'sabit eşik' filtresi yok)")
def _s179_2(df):
    k = kanal(df)
    return _o((k.yon == 1) & seviyeye_yakin(df, k.alt) & _dmum(df, 1), (k.yon == -1) & seviyeye_yakin(df, k.ust) & _dmum(df, -1), df.high >= k.ust, df.low <= k.alt)


@R("181.0", "M2B/M2S: trend yönünde EMA20'ye değen geri çekilme (geri_cekilme) + ikinci dip önceki dibin üstünde (son_pivotlar); iki yön")
def _s181_0(df):
    g = geri_cekilme(df); s = son_pivotlar(df)
    return _o((g == 1) & (s.dip1 > s.dip2), (g == -1) & (s.tepe1 < s.tepe2))


@R("181.1", "majör trend çizgisi = trend_cizgisi; kırılım sonrası çizgi seviyesi (kırılım anında sabit) geri test; düşen çizgi yukarı kırılım → long, yükselen çizgi aşağı kırılım → short")
def _s181_1(df):
    tc = trend_cizgisi(df); ku = kirilim(df, tc.ust, 1, tc.ust_egim) & (tc.ust_egim < 0); kd = kirilim(df, tc.alt, -1, tc.alt_egim) & (tc.alt_egim > 0)
    return _o(_rt(df, ku, tc.ust, 1), _rt(df, kd, tc.alt, -1))


@R("183.2", "zayıf yapı: son tepe (zigzag p1) önceki tepeyi (p3 = düşüş dalgası başlangıcı) geçemedi → short; aynası long")
def _s183_2(df):
    def f(d):
        z = zigzag(d); return _zz_yeni(z) & (z.yon == 1) & (z.p1 < z.p3)
    return _o(f(_ayna(df)), f(df))


@R("183.3", "order_block (BOS/CHoCH sonrası); hafifletilmemiş = ilk dokunuş; tepki = yönde kapanış")
def _s183_3(df):
    l, s = _ob_ilk(df)
    return _o(l, s)


@R("183.5", "ana yön = üst TF trend_yonu; ana trend yönünde geri_cekilme(); karşı trend girişi yok; kart kısa zaman dilimi")
def _s183_5(df):
    l, s = _htf_gc(df)
    return _o(l, s)


@R("184.3", "hacim eşiği = 1.5 x önceki 20 bar MEDYANI (kartta); kırılım = en yakın S/R; eşik altı reddedilir")
def _s184_3(df):
    h = df.volume > 1.5 * df.volume.shift(1).rolling(V["hacim_n"]).median()
    return _o(kirilim(df, None, 1) & h, kirilim(df, None, -1) & h)


@R("185.1", "fib_bolgesinde(0.382-0.618) (50 dahil); geri çekilme mumu = pin bar/yutan; iki yön")
def _s185_1(df):
    fb = fib_bolgesinde(df, 0.382, 0.618)
    return _o((fb == 1) & _dmum(df, 1), (fb == -1) & _dmum(df, -1))


@R("185.2", "elliott().itki5 (3 değişmez kural); 5. dalga ort. hacmi < 3. dalga ort. hacmi (kartta hacim/ATR; yalnız hacim); trend sonu → ters yönde aday")
def _s185_2(df):
    z = zigzag(df); cv = df.volume.cumsum().to_numpy()
    def ort(ia, ib):
        ok = (ia.notna() & ib.notna()).to_numpy(); a = ia.fillna(0).astype(int).to_numpy(); b = ib.fillna(0).astype(int).to_numpy()
        return pd.Series(np.where(ok, (cv[b] - cv[a]) / np.maximum(b - a, 1), np.nan), index=df.index)
    zayif = ort(z.i2, z.i1) < ort(z.i4, z.i3); it = elliott(df).itki5
    return _o((it == -1) & zayif, (it == 1) & zayif)


@R("187.0", "retest() (kırılım sonrası seviye testi, pivot kümeleri); iki yön")
def _s187_0(df):
    return _o(retest(df, None, 1), retest(df, None, -1))


@R("187.4", "congestion = range_tespit kutusu; kırılım hacim_teyidi'li; hedef = kutu genişliği kadar (20 bar); iki yön")
def _s187_4(df):
    r = range_tespit(df); h = hacim_teyidi(df); kl = kirilim(df, r.ust.where(r.aktif), 1) & h; ks = kirilim(df, r.alt.where(r.aktif), -1) & h; w = r.ust - r.alt; n = V["formasyon_bekleme"]
    return _o(kl, ks, df.high >= (r.ust + w).where(kl).ffill(limit=n), df.low <= (r.alt - w).where(ks).ffill(limit=n))


@R("189.0", "OB = order_block (BOS öncesi); HTF destek/direnç yakınında (üst TF destek_direnc_seviyeleri); sonraki hareket >= 2 x OB boyu (bölge oluşumundan bugüne en uç); tepki = yönde kapanış")
def _s189_0(df):
    ob = order_block(df); h = _htf(df, destek_direnc_seviyeleri)
    gb = (ob.boga_alt != ob.boga_alt.shift(1)).cumsum(); ga = (ob.ayi_alt != ob.ayi_alt.shift(1)).cumsum()
    hb = (df.high.groupby(gb).cummax() - ob.boga_ust) >= 2 * (ob.boga_ust - ob.boga_alt)
    ha = (ob.ayi_alt - df.low.groupby(ga).cummin()) >= 2 * (ob.ayi_ust - ob.ayi_alt)
    l = bolgede(df, ob.boga_alt, ob.boga_ust) & seviyeye_yakin(df, h.destek) & hb & _tepki(df, 1)
    s = bolgede(df, ob.ayi_alt, ob.ayi_ust) & seviyeye_yakin(df, h.direnc) & ha & _tepki(df, -1)
    return _o(l, s)


@R("189.1", "breaker = geçersizleşen order_block + ters yönde yapı kırılımı (yapi_kirilimi.yon) + bölgeye retest(); iki yön")
def _s189_1(df):
    l, s = _breaker(df, True)
    return _o(l, s)


@R("189.2", "yapı kırılımı = yapi_kirilimi (kapanış bazlı, iğne sayılmaz) bos/choch; iki yön")
def _s189_2(df):
    yk = yapi_kirilimi(df); k = yk.bos + yk.choch
    return _o(k == 1, k == -1)


@R("189.6", "likidite avı = likidite_supurme son 20 barda + üst TF OB bölgesine değiş son 20 barda + yönde bos/choch; kart kısa zaman dilimi")
def _s189_6(df):
    ls = likidite_supurme(df); h = _htf(df, order_block); yk = yapi_kirilimi(df); k = yk.bos + yk.choch; n = V["formasyon_bekleme"]
    l = _son(ls == 1, n) & _son(bolgede(df, h.boga_alt, h.boga_ust), n) & (k == 1)
    s = _son(ls == -1, n) & _son(bolgede(df, h.ayi_alt, h.ayi_ust), n) & (k == -1)
    return _o(l, s)


@R("190.1", "kalabalık seviye = yuvarlak_sayi (adım otomatik) veya son swing dip/tepe; yakınlık 0.5 ATR; dönüş = pin bar/yutan")
def _s190_1(df):
    y = yuvarlak_sayi(df); sp = son_pivotlar(df)
    return _o(_dmum(df, 1) & (seviyeye_yakin(df, y.alt) | seviyeye_yakin(df, sp.dip1)), _dmum(df, -1) & (seviyeye_yakin(df, y.ust) | seviyeye_yakin(df, sp.tepe1)))


@R("191.2", "fib_bolgesinde(0.5-0.618) + fiyat eylemi onayı = pin bar/yutan; iki yön")
def _s191_2(df):
    fb = fib_bolgesinde(df, 0.5, 0.618)
    return _o((fb == 1) & _dmum(df, 1), (fb == -1) & _dmum(df, -1))


@R("192.3", "üst TF yön = swing_yapisi; giriş = yeni onaylı dip, önceki dipten yüksek (yükselen dip dizisi) / tepe alçalan; kart kısa zaman dilimi")
def _s192_3(df):
    y = _htf(df, swing_yapisi); s = son_pivotlar(df)
    return _o((y == 1) & (s.dip1_i != s.dip1_i.shift(1)) & (s.dip1 > s.dip2), (y == -1) & (s.tepe1_i != s.tepe1_i.shift(1)) & (s.tepe1 < s.tepe2))


@R("193.2", "yapısal dönüş = choch() (önceki önemli swing kapanışla kırılır); iki yön")
def _s193_2(df):
    c = choch(df)
    return _o(c == 1, c == -1)


@R("198.0", "reddetme = pin bar veya çekiç/kayan yıldız (ortak); çakışma = S/R, EMA(50), Bollinger(20,2) bandı veya fib 0.382-0.618'den herhangi biri")
def _s198_0(df):
    sr = _S(df); e = ema(df.close, V["ma_uzun"]); lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); fb = fib_bolgesinde(df, 0.382, 0.618)
    l = ((pin_bar(df) == 1) | cekic(df)) & (seviyeye_yakin(df, sr.destek) | seviyeye_yakin(df, e) | seviyeye_yakin(df, lo) | (fb == 1))
    s = ((pin_bar(df) == -1) | kayan_yildiz(df)) & (seviyeye_yakin(df, sr.direnc) | seviyeye_yakin(df, e) | seviyeye_yakin(df, up) | (fb == -1))
    return _o(l, s)


@R("199.2", "ucgen() kırılımı trend_yonu ile aynı yönde; iki yön")
def _s199_2(df):
    k = ucgen(df).kirilim; ty = trend_yonu(df)
    return _o((k == 1) & (ty == 1), (k == -1) & (ty == -1))


@R("199.3", "giriş = baş-omuz/çift tepe-dip boyun kırılımı (sinyal); hedef = ortak_b hedef kolonu (formasyon yüksekliği, 20 bar)")
def _s199_3(df):
    bo = bas_omuz(df); ct = cift_tepe(df); tb = ters_bas_omuz(df); cd = cift_dip(df); n = V["formasyon_bekleme"]
    return _o(tb.sinyal | cd.sinyal, bo.sinyal | ct.sinyal,
              (df.high >= tb.hedef.ffill(limit=n)) | (df.high >= cd.hedef.ffill(limit=n)), (df.low <= bo.hedef.ffill(limit=n)) | (df.low <= ct.hedef.ffill(limit=n)))


@R("199.4", "ters sinyal: yükselen üçgen oluşunca short, alçalan üçgen oluşunca long (formasyon ilk görüldüğünde)")
def _s199_4(df):
    u = ucgen(df)
    return _o(u.alcalan & ~u.alcalan.shift(1).fillna(False).astype(bool), u.yukselen & ~u.yukselen.shift(1).fillna(False).astype(bool))


@R("199.5", "kanal = kanal(); alt sınır alış, üst sınır satış (yakınlık 0.5 ATR, dönüş mumu şartı yok); kanal dışına çıkınca çıkış")
def _s199_5(df):
    k = kanal(df)
    return _o(seviyeye_yakin(df, k.alt), seviyeye_yakin(df, k.ust), kirilim(df, k.alt, -1), kirilim(df, k.ust, 1))


@R("200.1", "kırılım = en yakın S/R kapanışla; 3 ardışık kapanış (kırılım barı + kartta 1-2 mum → 2); iki yön")
def _s200_1(df):
    sr = _S(df)
    return _o(_onayli(df, kirilim(df, None, 1), sr.direnc.shift(1), 1, 3), _onayli(df, kirilim(df, None, -1), sr.destek.shift(1), -1, 3))


@R("202.0", "order_block bölgesine dönüş + yönde onay (kapanış yönde)")
def _s202_0(df):
    ob = order_block(df)
    return _o(bolgede(df, ob.boga_alt, ob.boga_ust) & _tepki(df, 1), bolgede(df, ob.ayi_alt, ob.ayi_ust) & _tepki(df, -1))


@R("202.3", "breaker = kapanışla kırılan order_block bölgesine karşı yönden retest(); stop %50 kuralı kodlanmadı")
def _s202_3(df):
    l, s = _breaker(df, False)
    return _o(l, s)


@R("203.0", "QML = Quasimodo sol omuz seviyesi (zigzag); taze = yalnız ilk dokunuş (seviyeye_yakin 0.5 ATR); kapanış QML dışında")
def _s203_0(df):
    l, s = _qm_giris(df)
    return _o(l, s)


def _qm_htf(kid, nt):
    def f(df):
        hq = _htf(df, _qml); l, s = _qm_giris(df)
        return _o(l & seviyeye_yakin(df, hq.boga), s & seviyeye_yakin(df, hq.ayi))
    R(kid, nt)(f)


_qm_htf("203.2", "üst TF QML = _qml(üst periyot); alt TF QM ilk dokunuş girişi; üst QML seviyesine 0.5 ATR yakın (tolerans kartta yok → yakin_atr)")
_qm_htf("203.3", "üst TF QML = _qml(üst periyot); alt TF QM girişi; 0.5 ATR tolerans; kart kısa zaman dilimi")


@R("206.2", "breaker = geçersizleşen order_block + yapı kırılımı ters yönde + bölgeye retest(); mum seçimi/bölge genişliği ortak_b order_block tanımı")
def _s206_2(df):
    l, s = _breaker(df, True)
    return _o(l, s)


@R("206.3", "likidite_supurme son 20 barda + aynı yönde bos/choch (MSB); QM benzeri giriş bölgesi ayrıca aranmadı")
def _s206_3(df):
    ls = likidite_supurme(df); yk = yapi_kirilimi(df); k = yk.bos + yk.choch; n = V["formasyon_bekleme"]
    return _o(_son(ls == 1, n) & (k == 1), _son(ls == -1, n) & (k == -1))


@R("207.0", "giriş = bayrak() veya ucgen() kırılımı; hedef = direk boyu (bayrak) / üçgen yüksekliği, kırılım kapanışına eklenir (20 bar)")
def _s207_0(df):
    b = bayrak(df); u = ucgen(df); n = V["formasyon_bekleme"]
    bl = b.yon == 1; bs = b.yon == -1; ul = u.kirilim == 1; us = u.kirilim == -1
    hl = (df.close + b.direk).where(bl).ffill(limit=n); hs = (df.close - b.direk).where(bs).ffill(limit=n)
    ul2 = (df.close + u.yukseklik).where(ul).ffill(limit=n); us2 = (df.close - u.yukseklik).where(us).ffill(limit=n)
    return _o(bl | ul, bs | us, (df.high >= hl) | (df.high >= ul2), (df.low <= hs) | (df.low <= us2))


@R("207.1", "asılı adam = çekiç şekli (ortak cekic) son n_bar=20 barda, trend_yonu==1; ardından yükselen trend çizgisinin kapanışla kırılması; yalnız short")
def _s207_1(df):
    tc = trend_cizgisi(df); n = V["n_bar"]
    return _o(None, _son(cekic(df) & (trend_yonu(df) == 1), n) & kirilim(df, tc.alt, -1, tc.alt_egim) & (tc.alt_egim > 0))


@R("208.1", "likidite_supurme son 20 barda + OB ilk testi (limit giriş yerine bölgeye ilk dönüş kapanışı) + yapı yönü yapi_kirilimi.yon")
def _s208_1(df):
    ls = likidite_supurme(df); yk = yapi_kirilimi(df).yon; n = V["formasyon_bekleme"]; l, s = _ob_ilk(df, False)
    return _o(l & _son(ls == 1, n) & (yk == 1), s & _son(ls == -1, n) & (yk == -1))


@R("208.2", "kırılan swing = son_pivotlar tepe/dip; kapanışla geri alma sahte_k=3 bar içinde (kartta eşik yok → varsayılan); ters yön giriş")
def _s208_2(df):
    sp = son_pivotlar(df)
    return _o(sahte_kirilim(df, sp.dip1, -1), sahte_kirilim(df, sp.tepe1, 1))


@R("209.0", "yapı seviyesi = son_pivotlar tepe/dip; kırılım barı itki_mumu (büyük gövde) ve sonraki kapanış seviyenin ötesinde kalır (2 kapanış); iki yön")
def _s209_0(df):
    s = son_pivotlar(df); it = itki_mumu(df)
    return _o(_onayli(df, kirilim(df, s.tepe1, 1) & (it == 1), s.tepe1.shift(1), 1, 2), _onayli(df, kirilim(df, s.dip1, -1) & (it == -1), s.dip1.shift(1), -1, 2))


@R("210.0", "range = range_tespit; kırılımın geri alınması sahte_k=3 bar (kartta 2-3); ters yön; kart kısa zaman dilimi")
def _s210_0(df):
    l, s = _kb_sahte(df)
    return _o(l, s)


@R("212.0", "retest() + tepki (yönde kapanış); iki yön (rol değişimi)")
def _s212_0(df):
    return _o(retest(df, None, 1) & _tepki(df, 1), retest(df, None, -1) & _tepki(df, -1))


@R("212.1", "retest(): kırılım sonrası geri dönüş seviyenin kırılım tarafında kapanırsa onay; iki yön")
def _s212_1(df):
    return _o(retest(df, None, 1), retest(df, None, -1))


@R("212.4", "ivmelenme = ATR(14) yükseliyor ve EMA20 eğimi artıyor; ters yönde itki_mumu → trend sonu; trend_yonu önceki barda; trend karşıtı giriş")
def _s212_4(df):
    a = _atr(df); e = ema(df.close, V["ma_kisa"]); ivme = (a.shift(1) > a.shift(6)); acc = ((e - e.shift(5)) - (e.shift(5) - e.shift(10)))
    it = itki_mumu(df); ty = trend_yonu(df).shift(1)
    s = (it == -1) & (ty == 1) & ivme & (acc.shift(1) > 0); l = (it == 1) & (ty == -1) & ivme & (acc.shift(1) < 0)
    return _o(l, s)


@R("212.5", "aralık süresi 30 bar (kartta 30-50; alt sınır) → range_tespit(n=30); kırılım iki yön")
def _s212_5(df):
    r = range_tespit(df, 30)
    return _o(kirilim(df, r.ust.where(r.aktif), 1), kirilim(df, r.alt.where(r.aktif), -1))


@R("212.6", "yuvarlak seviye = yuvarlak_sayi (adım otomatik: fiyat büyüklüğünün onda biri); yakınlık 0.5 ATR + dönüş mumu; kırılım ayrı özellik olarak kodlanmadı")
def _s212_6(df):
    y = yuvarlak_sayi(df)
    return _o(seviyeye_yakin(df, y.alt) & _dmum(df, 1), seviyeye_yakin(df, y.ust) & _dmum(df, -1))


@R("213.0", "retest() (kırılan destek/direnç rol değişimi); iki yön")
def _s213_0(df):
    return _o(retest(df, None, 1), retest(df, None, -1))


@R("213.1", "baz = baz_n=3 bar, toplam yükseklik <= baz_atr=1.5 ATR, öncesinde itki_mumu; baz kapanışla kırılınca kırılma yönünde giriş")
def _s213_1(df):
    k = V["baz_n"]; hi = df.high.shift(1).rolling(k).max(); lo = df.low.shift(1).rolling(k).min(); dar = (hi - lo) <= V["baz_atr"] * _atr(df).shift(1); it = itki_mumu(df).shift(k + 1)
    return _o((it != 0) & dar & (df.close > hi) & (df.close.shift(1) <= hi), (it != 0) & dar & (df.close < lo) & (df.close.shift(1) >= lo))


@R("214.1", "boyun çizgisi = cift_tepe/bas_omuz (short) ve cift_dip/ters_bas_omuz (long) boyun kırılımı sonrası retest()")
def _s214_1(df):
    l = retest(df, cift_dip(df).boyun, 1) | retest(df, ters_bas_omuz(df).boyun, 1)
    s = retest(df, cift_tepe(df).boyun, -1) | retest(df, bas_omuz(df).boyun, -1)
    return _o(l, s)


@R("214.2", "üçlü tepe/dip = cift_tepe/cift_dip(adet=3); boyun kırılımı sonrası retest(); iki yön")
def _s214_2(df):
    return _o(retest(df, cift_dip(df, adet=3).boyun, 1), retest(df, cift_tepe(df, adet=3).boyun, -1))


@R("214.3", "ucgen(): yükselen → yukarı kırılım long, alçalan → aşağı kırılım short, simetrik → trend_yonu yönündeki kırılım")
def _s214_3(df):
    u = ucgen(df); k = u.kirilim; ty = trend_yonu(df); yk = u.yukselen.shift(1).fillna(False).astype(bool); al = u.alcalan.shift(1).fillna(False).astype(bool); sm = u.simetrik.shift(1).fillna(False).astype(bool)
    return _o((k == 1) & (yk | (sm & (ty == 1))), (k == -1) & (al | (sm & (ty == -1))))


@R("214.4", "bayrak() (direk + paralel konsolidasyon, ortak_b varsayılanları: 5-15 bar); kırılım yönünde giriş; kart kısa zaman dilimi")
def _s214_4(df):
    b = bayrak(df).yon
    return _o(b == 1, b == -1)


@R("216.0", "devam formasyonu = bayrak() (trend yönünde); ters formasyon = çift tepe/dip veya baş-omuz boyun kırılımı (trendin tersine); dar/düşük momentum ayrımı ortak_b tanımlarıyla")
def _s216_0(df):
    b = bayrak(df).yon
    l = (b == 1) | cift_dip(df).sinyal | ters_bas_omuz(df).sinyal; s = (b == -1) | cift_tepe(df).sinyal | bas_omuz(df).sinyal
    return _o(l, s)


@R("218.0", "düşüş trendi (trend_yonu önceki bar) + destek yakınında çekiç (ortak cekic); teyit = sonraki mum yukarı kapanış (close > önceki close); yalnız long")
def _s218_0(df):
    sr = _S(df)
    return _o(cekic(df).shift(1).fillna(False).astype(bool) & seviyeye_yakin(df, sr.destek).shift(1).fillna(False).astype(bool) & (trend_yonu(df).shift(1) == -1) & (df.close > df.close.shift(1)))


@R("218.1", "düşüşte (trend_yonu önceki bar -1) boğa yutan + destek veya range kenarı yakını; yalnız long")
def _s218_1(df):
    sr = _S(df)
    return _o(boga_yutan(df) & (trend_yonu(df).shift(1) == -1) & (seviyeye_yakin(df, sr.destek) | (range_kenari(df) == 1)))


@R("220.3", "dar bant = range_tespit(aktif) + sikisma() (ATR/volatilite daralması) son range_n=20 barda; kırılım yukarı; yalnız long")
def _s220_3(df):
    r = range_tespit(df)
    return _o(kirilim(df, r.ust.where(r.aktif & _son(sikisma(df), V["range_n"])), 1))


@R("220.4", "V dip: son sahte_k=3 barda ters yönde itki_mumu, şimdi itki_mumu + asiri_hacim; dip → long, tepe → short; kart kısa zaman dilimi")
def _s220_4(df):
    it = itki_mumu(df); ah = asiri_hacim(df); k = V["sahte_k"]
    l = _son(it.shift(1) == -1, k) & (it == 1) & ah; s = _son(it.shift(1) == 1, k) & (it == -1) & ah
    return _o(l, s)


@R("220.5", "bas_omuz() boyun çizgisi kırılımı (zigzag omuz-baş-omuz); yalnız short")
def _s220_5(df):
    return _o(None, bas_omuz(df).sinyal)


@R("222.5", "kanal = kanal(); kopuş = kapanış bazlı + tampon yakin_atr=0.5 ATR (kartta bariyer tick/puan yok → varsayılan); üst kopuş long, alt kopuş short; kart kısa zaman dilimi")
def _s222_5(df):
    k = kanal(df); t = V["yakin_atr"]
    return _o(kirilim(df, k.ust, 1, None, t), kirilim(df, k.alt, -1, None, t))


@R("223.1", "kararsızlık = doji (ortak, gövde <= %10 aralık) güçlü trend (ADX>=25) sonrası; teyit = sonraki mum doji'nin düşüğünün/yükseğinin ötesinde kapanır; trend karşıtı")
def _s223_1(df):
    d = doji(df).shift(1).fillna(False).astype(bool); gt = guclu_trend(df).shift(1)
    return _o(d & (gt == -1) & (df.close > df.high.shift(1)), d & (gt == 1) & (df.close < df.low.shift(1)))


@R("224.0", "retest(): kırılan seviyeye geri dönüş reddedilir (kırılım tarafında kapanış); iki yön")
def _s224_0(df):
    return _o(retest(df, None, 1), retest(df, None, -1))


@R("226.0", "order_block (BOS öncesi son ters mum; bölge gövde yerine ortak_b tanımıyla [low,high]); bölgeye dönüş + yönde kapanış")
def _s226_0(df):
    ob = order_block(df)
    return _o(bolgede(df, ob.boga_alt, ob.boga_ust) & _tepki(df, 1), bolgede(df, ob.ayi_alt, ob.ayi_ust) & _tepki(df, -1))


@R("226.1", "breaker = kapanışla kırılan order_block + bölgeye karşı yönden retest(); iki yön")
def _s226_1(df):
    l, s = _breaker(df, False)
    return _o(l, s)


@R("226.5", "likidite_supurme son 20 barda + yapı yönü yapi_kirilimi.yon + order_block ilk dönüş (MSB sonrası ilk geri çekilme); kart kısa zaman dilimi")
def _s226_5(df):
    ls = likidite_supurme(df); yk = yapi_kirilimi(df).yon; n = V["formasyon_bekleme"]; l, s = _ob_ilk(df, False)
    return _o(l & _son(ls == 1, n) & (yk == 1), s & _son(ls == -1, n) & (yk == -1))


@R("228.0", "pin_bar + en yakın S/R yakınlığı (0.5 ATR); ek onay yok")
def _s228_0(df):
    pb = pin_bar(df); sr = _S(df)
    return _o((pb == 1) & seviyeye_yakin(df, sr.destek), (pb == -1) & seviyeye_yakin(df, sr.direnc))


@R("228.1", "sahte_kirilim k=3 (kartta 'kısa süreliğine'), en yakın S/R; iki yön")
def _s228_1(df):
    l, s = _sahte2(df)
    return _o(l, s)


@R("228.3", "inside bar = ortak ic_mum; ana mum = iç barın önceki barı; kırılım = kapanışın ana mum high/low'unu aşması; giriş kırılımda + retest ikinci giriş")
def _s228_3(df):
    ib = ic_mum(df).shift(1).fillna(False).astype(bool); mh = df.high.shift(2); ml = df.low.shift(2)
    ku = ib & (df.close > mh); kd = ib & (df.close < ml)
    return _o(ku | _rt(df, ku, mh, 1), kd | _rt(df, kd, ml, -1))


@R("228.4", "günlük seviye = üst TF destek_direnc_seviyeleri; tetik = pin bar veya sahte kırılım; yön = üst TF trend_yonu")
def _s228_4(df):
    h = _htf(df, destek_direnc_seviyeleri); y = _htf(df, trend_yonu)
    l = ((pin_bar(df) == 1) | sahte_kirilim(df, h.destek, -1)) & seviyeye_yakin(df, h.destek) & (y == 1)
    s = ((pin_bar(df) == -1) | sahte_kirilim(df, h.direnc, 1)) & seviyeye_yakin(df, h.direnc) & (y == -1)
    return _o(l, s)


@R("230.3", "range = range_tespit (aktif); bant kenarından ters dönüş = range_kenari; iki yön")
def _s230_3(df):
    rk = range_kenari(df)
    return _o(rk == 1, rk == -1)


@R("232.3", "range_kenari girişi; doji (gövde <= %10 aralık, kartta) olan bar sinyalden hariç")
def _s232_3(df):
    rk = range_kenari(df); d = doji(df, 0.1)
    return _o((rk == 1) & ~d, (rk == -1) & ~d)


@R("232.4", "çekiç (ortak cekic, alt fitil >= 2x gövde, üst fitil <= gövde) + destek / EMA(50) / önceki dip yakınında; yalnız long")
def _s232_4(df):
    sr = _S(df); sp = son_pivotlar(df)
    return _o(cekic(df, 2.0) & (seviyeye_yakin(df, sr.destek) | seviyeye_yakin(df, ema(df.close, V["ma_uzun"])) | seviyeye_yakin(df, sp.dip1)))


@R("232.5", "trend yönünde geri çekilme (geri_cekilme son sahte_k=3 bar) + trend yönünde yutan mum; iki yön")
def _s232_5(df):
    g = geri_cekilme(df); k = V["sahte_k"]
    return _o(boga_yutan(df) & _son(g == 1, k), ayi_yutan(df) & _son(g == -1, k))


@R("234.1", "trend = swing_yapisi (HH+HL / LH+LL); yapı +1/-1 olunca giriş, bozulana (yapı != yön) kadar tutulur")
def _s234_1(df):
    l, s, y = _yapi_onay(df)
    return _o(l, s, y != 1, y != -1)


@R("234.3", "ölçek: alt dalgalanma yönü = swing_yapisi; üst ölçek = üst TF trend_yonu; aynı yönde yapı +1/-1 olunca giriş; kart kısa zaman dilimi")
def _s234_3(df):
    l, s, y = _yapi_onay(df); h = _htf(df, trend_yonu)
    return _o(l & (h == 1), s & (h == -1))


@R("235.0", "sert düşüş = zigzag bacağı >= direk_atr=4 ATR (kartta 'sert' yok → varsayılan); tepki 0.5 geri çekilme (fib_seviyeleri.g500) yakını + reddetme (pin bar/yutan); yalnız short; kart kısa zaman dilimi")
def _s235_0(df):
    f = fib_seviyeleri(df); a = _atr(df)
    return _o(None, (f.yon == -1) & ((f.bas - f.uc) >= V["direk_atr"] * a) & seviyeye_yakin(df, f.g500) & _dmum(df, -1))


# Kart 1m/5m/15m zaman dilimi içeriyor (testte 4h/1d'de koşar)
_KISA = ['c-kartlar#79.0', 'c-kartlar#79.5', 'c-kartlar#80.2', 'c-kartlar#80.5', 'c-kartlar#84.3', 'c-kartlar#86.2', 'c-kartlar#88.0', 'c-kartlar#89.2', 'c-kartlar#90.0', 'c-kartlar#92.1', 'c-kartlar#94.0', 'c-kartlar#94.2', 'c-kartlar#94.3', 'c-kartlar#95.0', 'c-kartlar#96.3', 'c-kartlar#98.6', 'c-kartlar#99.1', 'c-kartlar#99.3', 'c-kartlar#99.4', 'c-kartlar#100.0', 'c-kartlar#102.1', 'c-kartlar#102.3', 'c-kartlar#102.5', 'c-kartlar#106.0', 'c-kartlar#106.4', 'c-kartlar#110.5', 'c-kartlar#116.1', 'c-kartlar#119.2', 'c-kartlar#120.2', 'c-kartlar#124.0', 'c-kartlar#124.5', 'c-kartlar#125.0', 'c-kartlar#133.1', 'c-kartlar#138.2', 'c-kartlar#138.7', 'c-kartlar#140.0', 'c-kartlar#143.1', 'c-kartlar#144.5', 'c-kartlar#154.6', 'c-kartlar#155.0', 'c-kartlar#155.2', 'c-kartlar#155.3', 'c-kartlar#160.3', 'c-kartlar#164.0', 'c-kartlar#168.0', 'c-kartlar#169.0', 'c-kartlar#172.6', 'c-kartlar#177.0', 'c-kartlar#178.0', 'c-kartlar#183.5', 'c-kartlar#184.3', 'c-kartlar#189.6', 'c-kartlar#192.3', 'c-kartlar#198.0', 'c-kartlar#200.0', 'c-kartlar#202.0', 'c-kartlar#202.3', 'c-kartlar#203.3', 'c-kartlar#206.3', 'c-kartlar#208.1', 'c-kartlar#208.2', 'c-kartlar#209.0', 'c-kartlar#210.0', 'c-kartlar#212.1', 'c-kartlar#213.0', 'c-kartlar#213.1', 'c-kartlar#214.4', 'c-kartlar#218.0', 'c-kartlar#220.4', 'c-kartlar#222.5', 'c-kartlar#226.5', 'c-kartlar#234.3', 'c-kartlar#235.0']
for _k in _KISA:
    if "kart kısa zaman dilimi" not in NOT[_k]:
        NOT[_k] += "; kart kısa zaman dilimi"
