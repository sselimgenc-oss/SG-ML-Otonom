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
