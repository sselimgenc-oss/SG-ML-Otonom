"""B_6 kitap kartı stratejileri (B sınıfı: ortak_b / ortak tanımlarıyla)."""
from ortak_b import *
import ortak_b as _ob
STRATEJILER, KODLANMADI, NOT = {}, {}, {}
P = "d-kartlar#"
KT = "kart kısa zaman dilimi (testte 4h/1d); "
GIRISYOK = "filtre: giriş yok"


def kayit(kid, nt):
    def d(f):
        STRATEJILER[P + kid] = f
        NOT[P + kid] = nt
        return f
    return d


def K(kid, neden):
    KODLANMADI[P + kid] = neden


def _f(x):
    return x.fillna(False).astype(bool)


def _d(l=None, s=None, **kw):
    o = {}
    if l is not None: o["long_giris"] = _f(l)
    if s is not None: o["short_giris"] = _f(s)
    for k, v in kw.items():
        o[k] = _f(v) if k.endswith(("giris", "cikis")) else v
    return o


def _yn(b, a):
    return b.astype(int) - a.astype(int)


def _son(x, k):
    return _f(x).astype(int).rolling(k).max().fillna(0) > 0


def _a(df):
    return atr(df, V["atr_n"])


def _ust_per(df):
    return "W" if pd.Series(df.index).diff().median() >= pd.Timedelta("1D") else "D"


def _ust_yon(df):
    """Üst zaman dilimi trendi: bir üst periyotta (1d veri: haftalık, 4h: günlük) trend_yonu, tamamlanmış üst bar."""
    return htf_uygula(df, _ust_per(df), trend_yonu).fillna(0)


def _htf(df, fonk):
    return htf_uygula(df, _ust_per(df), fonk)


def _donus_boga(df):
    return _f(boga_yutan(df) | cekic(df) | (pin_bar(df) == 1))


def _donus_ayi(df):
    return _f(ayi_yutan(df) | kayan_yildiz(df) | (pin_bar(df) == -1))


def _bolge_long(df, alt, ust, onay=None):
    o = bolgede(df, alt, ust) & (df.close > alt)
    return o if onay is None else o & onay


def _bolge_short(df, alt, ust, onay=None):
    o = bolgede(df, alt, ust) & (df.close < ust)
    return o if onay is None else o & onay


def _fib_dokunus(df, oranlar, onay="yon"):
    """Son bacağın verilen geri çekilme oranlarından birine değme. (long, short): bacak yönünde, onay mumuyla."""
    f = fib_seviyeleri(df); boy = f.uc - f.bas; t = pd.Series(False, index=df.index)
    for r in oranlar:
        t = t | seviyeye_yakin(df, f.uc - r * boy)
    if onay == "yon":
        ol, os_ = df.close > df.open, df.close < df.open
    elif onay == "mum":
        ol, os_ = _donus_boga(df), _donus_ayi(df)
    else:
        ol = os_ = pd.Series(True, index=df.index)
    return _f(t & (f.yon == 1) & ol), _f(t & (f.yon == -1) & os_)


def _sup(df, cap=None):
    """Pivot süpürmesi (+1 dip altı iğne+içeride kapanış, -1 tepe); cap: aşma derinliği üst sınırı (ATR katı)."""
    s = son_pivotlar(df).shift(1); a = _a(df)
    bl = (df.low < s.dip1) & (df.close > s.dip1); bs = (df.high > s.tepe1) & (df.close < s.tepe1)
    if cap:
        bl = bl & ((s.dip1 - df.low) <= cap * a); bs = bs & ((df.high - s.tepe1) <= cap * a)
    return _yn(_f(bl), _f(bs))


def _cizgi_kir(df, c, yon):
    if yon == 1: return (df.close > c) & (df.close.shift(1) <= c.shift(1))
    return (df.close < c) & (df.close.shift(1) >= c.shift(1))


def _ucgen_kama_kir(df, tampon=0.0, yalniz_simetrik=False):
    u = ucgen(df); k = kama(df); tc = trend_cizgisi(df)
    if yalniz_simetrik: akt = u.simetrik
    else: akt = u[["simetrik", "yukselen", "alcalan"]].any(axis=1) | k[["yukselen", "dusen"]].any(axis=1)
    akt = _f(akt).shift(1, fill_value=False)
    return (akt & kirilim(df, tc.ust, 1, tc.ust_egim, tampon)), (akt & kirilim(df, tc.alt, -1, tc.alt_egim, tampon))


def _tl_kir_retest(df, tampon=0.0):
    """Trend çizgisi kapanış kırılımı, ardından çizginin yeniden testi ve tutunma. (long, short)"""
    tc = trend_cizgisi(df); w = V["retest_bakis"]; tol = V["yakin_atr"] * _a(df)
    kd = (tc.alt_egim > 0) & kirilim(df, tc.alt, -1, tc.alt_egim, tampon)
    ku = (tc.ust_egim < 0) & kirilim(df, tc.ust, 1, tc.ust_egim, tampon)
    lvd = tc.alt.where(kd).ffill(limit=w); lvu = tc.ust.where(ku).ffill(limit=w)
    sht = (df.high >= lvd - tol) & (df.close < lvd) & ~kd
    lng = (df.low <= lvu + tol) & (df.close > lvu) & ~ku
    return _f(lng), _f(sht)


def _range_kir(df):
    r = range_tespit(df); w = V["formasyon_bekleme"]; yuk = r.ust - r.alt
    up = r.aktif & (df.close > r.ust) & (df.close.shift(1) <= r.ust.shift(1))
    dn = r.aktif & (df.close < r.alt) & (df.close.shift(1) >= r.alt.shift(1))
    return _f(up), _f(dn), (r.ust + yuk).where(up).ffill(limit=w), (r.alt - yuk).where(dn).ffill(limit=w)


def _ilk_dokunus(df, alt, ust):
    t = bolgede(df, alt, ust) & alt.notna()
    zid = (alt != alt.shift(1)).cumsum()
    return _f(t & (t.astype(int).groupby(zid).cumsum() == 1))


def _ada(df):
    """Ada dönüşü: bir yönlü gap, en çok formasyon_bekleme bar sonra ters gap; ara barlar gap'in önceki seviyesinin ötesinde."""
    g = bosluk(df).to_numpy(); h = df.high.to_numpy(); l = df.low.to_numpy(); w = V["formasyon_bekleme"]; n = len(df)
    boga = np.zeros(n, bool); ayi = np.zeros(n, bool)
    for t in range(2, n):
        if g[t] == -1:
            for j in range(t - 1, max(1, t - w) - 1, -1):
                if g[j] == 1:
                    ayi[t] = bool(l[j:t].min() > h[j - 1]); break
        elif g[t] == 1:
            for j in range(t - 1, max(1, t - w) - 1, -1):
                if g[j] == -1:
                    boga[t] = bool(h[j:t].max() < l[j - 1]); break
    return pd.Series(boga, index=df.index), pd.Series(ayi, index=df.index)


def _olu_kedi(df, dusuk_hacim=False):
    """Sert düşüş (zigzag bacağı >= direk_atr ATR) + kısmi toparlanma (<= bayrak_geri, eski tepeyi aşmaz) + dibin kapanışla kırılması."""
    z = zigzag(df); dus = z.p3 - z.p2
    kur = (z.yon == 1) & (dus >= V["direk_atr"] * _a(df)) & ((z.p1 - z.p2) <= V["bayrak_geri"] * dus) & (z.p1 < z.p3)
    if dusuk_hacim:
        h = sma(df.volume, V["hacim_n"]); kur = kur & (h < h.shift(V["hacim_n"]))
    return _f(kirilim(df, z.p2.where(kur).ffill(limit=V["formasyon_bekleme"]), -1))


def _talep2(df, kat):
    def f(d):
        k = V["baz_n"]; hi = d.high.shift(1).rolling(k).max(); lo = d.low.shift(1).rolling(k).min()
        r = d.high - d.low; a = atr(d).shift(1)
        itki = (r >= kat * a) & (govde(d) >= V["itki_govde"] * r) & (d.close > d.open)
        return _ob._bolge_izle(d, itki & ((hi - lo) <= V["baz_atr"] * a), lo, hi)
    return _ob._iki_yon(df, f)


def _son_ters(df, fvg_sart=False, n_mum=1):
    """İtki mumundan önceki son karşıt mum(lar)ın gövde bölgesi."""
    def f(d):
        ayi = d.close < d.open; lim = V["ob_bakis"] - 1
        if n_mum == 1:
            lo = d.close.where(ayi).shift(1).ffill(limit=lim); hi = d.open.where(ayi).shift(1).ffill(limit=lim)
        else:
            lo = d.close.where(ayi).shift(1).rolling(n_mum, min_periods=1).min(); hi = d.open.where(ayi).shift(1).rolling(n_mum, min_periods=1).max()
        m = (itki_mumu(d) == 1) & lo.notna()
        if fvg_sart: m = m & (d.low > d.high.shift(2))
        return _ob._bolge_izle(d, m, lo, hi)
    return _ob._iki_yon(df, f)


def _abcd_ozel(df, c_lo, c_hi, cd_oranlar):
    def f(d):
        z = zigzag(d); tol = V["harmonik_tol"]
        ab = (z.p3 - z.p4).abs(); bc = (z.p2 - z.p3).abs(); cd = (z.p1 - z.p2).abs(); c = bc / ab; r = cd / ab
        yeni = (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1))
        okc = (c >= c_lo * (1 - tol)) & (c <= c_hi * (1 + tol))
        okd = pd.concat([((r - h).abs() <= tol * h) for h in cd_oranlar], axis=1).any(axis=1)
        return _f(okc & okd & yeni & (z.yon == -1))
    return _yn(f(df), f(_ob._ayna(df)))


def _po3(df, ust, alt):
    """Birikim aralığı dışına çıkıp dönen hareket (manipülasyon) + karşı yönde ilk yapı kırılımı (CHoCH/MSS)."""
    w = V["formasyon_bekleme"]; ch = choch(df)
    long = _son(sahte_kirilim(df, alt, -1), w) & (ch == 1)
    short = _son(sahte_kirilim(df, ust, 1), w) & (ch == -1)
    return _f(long), _f(short)


def _gun_seviyeleri(df):
    o = onceki_seviyeler(df, "D")
    return [o[c] for c in ("yuksek", "dusuk", "kapanis", "P", "R1", "S1", "R2", "S2")]


def _pin_seviye(df):
    pb = pin_bar(df); yk = pd.Series(False, index=df.index)
    for lv in _gun_seviyeleri(df): yk = yk | seviyeye_yakin(df, lv)
    return _f((pb == 1) & yk), _f((pb == -1) & yk)


# =====================================================================================================
@kayit("1026.1", "kartta yok → varsayılan: seviye=destek_direnc_seviyeleri, retest_bakis=20, yakin_atr=0.5; 'temiz kırılım/ardışık gövde' süzgeci uygulanmadı (ölçüt yok, tanimlar.md); yalnız long")
def _(df):
    return _d(l=retest(df, None, 1) & (df.close > df.open))


@kayit("1026.3", "kartta yok → varsayılan: önemli seviye=son onaylı pivot tepe (likidite_supurme), sweep sonrası ayi_yutan bekleme sahte_k=3 bar; yalnız short")
def _(df):
    sw = _son(likidite_supurme(df) == -1, V["sahte_k"])
    return _d(s=sw & ayi_yutan(df))


@kayit("1027.0", "kartta yok → varsayılan: bas_omuz (omuz_tol=0.3, cift_derinlik_atr=2), 'anlamlı miktarda kırılma' için tampon yok (tampon_atr=0); yalnız short (tepe formasyonu)")
def _(df):
    return _d(s=bas_omuz(df).sinyal)


@kayit("1027.1", "kartta var: kırılım tamponu 0.5 ATR (örnek değer); üçgen(simetrik/yükselen/alçalan)+kama çizgileri trend_cizgisi ile; iki yön")
def _(df):
    u, d = _ucgen_kama_kir(df, 0.5)
    return _d(l=u, s=d)


@kayit("1027.2", "kartta yok → varsayılan: 'belirli mesafe'=yakin_atr 0.5 ATR tampon; yalnız simetrik üçgen; iki yön")
def _(df):
    u, d = _ucgen_kama_kir(df, V["yakin_atr"], True)
    return _d(l=u, s=d)


@kayit("1029.0", "kartta yok → varsayılan: kanal=kanal(df); 'belirli sayıda bar'=sahte_k=3: kırılan kanal çizgisinin kapanışla geri alınması çıkış; iki yön")
def _(df):
    kn = kanal(df)
    return _d(l=_cizgi_kir(df, kn.ust, 1), s=_cizgi_kir(df, kn.alt, -1),
              long_cikis=sahte_kirilim(df, kn.ust, 1), short_cikis=sahte_kirilim(df, kn.alt, -1))


@kayit("1048.3", "kartta yok → varsayılan: geniş aralıklı mum=itki_mumu (1.5 ATR, gövde %60); seviye en çok retest_bakis=20 bar geçerli; sahte_k=3; iki yön (yüksek kırılıp dönerse short, düşük kırılıp dönerse long)")
def _(df):
    it = itki_mumu(df) != 0; w = V["retest_bakis"]
    hi = df.high.where(it).ffill(limit=w); lo = df.low.where(it).ffill(limit=w)
    return _d(l=sahte_kirilim(df, lo, -1), s=sahte_kirilim(df, hi, 1))


@kayit("1051.1", "kartta var: derinlik %10-30 (yüksek-alçak/yüksek), kutu >=4 bar; kartta yok → varsayılan: kutu=range_tespit (n=20, 5 ATR, ADX<25), 'gövde daralan'= son 4 bar ort. gövde < SMA(gövde,n_bar=20); yalnız long (üst bant kırılımı)")
def _(df):
    r = range_tespit(df); der = (r.ust - r.alt) / r.ust
    kutu = r.aktif & (der >= 0.10) & (der <= 0.30)
    dar = govde(df).shift(1).rolling(4).mean() < sma(govde(df), V["n_bar"]).shift(1)
    return _d(l=kutu & dar & _cizgi_kir(df, r.ust, 1))


@kayit("1056.4", "kartta yok → varsayılan: swing=son onaylı pivot, aşma derinliği üst sınırı=yakin_atr 0.5 ATR; iki yön (dip süpürülünce long, tepe süpürülünce short)")
def _(df):
    s = _sup(df, V["yakin_atr"])
    return _d(l=s == 1, s=s == -1)


@kayit("1061.0", "kartta var: seviyeler 23.6/38.2/50/61.8/78.6; kartta yok → varsayılan: son zigzag bacağı, bölge yarı genişliği yakin_atr=0.5 ATR, tepki=bacak yönünde mum (close>open); bacak yönünde giriş")
def _(df):
    l, s = _fib_dokunus(df, V["fib_geri"], "yon")
    return _d(l=l, s=s)


@kayit("1061.4", KT + "kartta yok → varsayılan: fib_geri oranları (23.6-78.6), tepki mumu close>open, bacak yönünde")
def _(df):
    l, s = _fib_dokunus(df, V["fib_geri"], "yon")
    return _d(l=l, s=s)


@kayit("1063.4", "kartta yok → varsayılan: Fib oranları V['fib_geri'], ichimoku standart 9/26/52 (Kijun, bulut kenarları Span A/B), çakışma = fib seviyesi ile bileşen arası <= yakin_atr 0.5 ATR ve bar seviyeye değer; bacak yönünde")
def _(df):
    f = fib_seviyeleri(df); ic = ichimoku(df); boy = f.uc - f.bas; tol = V["yakin_atr"] * _a(df); t = pd.Series(False, index=df.index)
    for r in V["fib_geri"]:
        lv = f.uc - r * boy; cak = pd.Series(False, index=df.index)
        for c in (ic.kijun, ic.span_a, ic.span_b): cak = cak | ((lv - c).abs() <= tol)
        t = t | (seviyeye_yakin(df, lv) & cak)
    return _d(l=t & (f.yon == 1), s=t & (f.yon == -1))


@kayit("1065.0", "kartta var: B=0.618, D=0.786 (harmonik gartley, c=.382-.886); kartta yok → varsayılan: tolerans %8; D onaylanınca işaretli; iki yön")
def _(df):
    g = harmonik(df).gartley
    return _d(l=g > 0, s=g < 0)


@kayit("1065.3", KT + "kart haftalık/aylık; testte 1d/4h; harmonik 5 desen (gartley/yarasa/kelebek/yengeç/abcd) tolerans %8; iki yön")
def _(df):
    y = harmonik(df).sum(axis=1)
    return _d(l=y > 0, s=y < 0)


@kayit("1077.0", "kartta yok → varsayılan: 3 son zigzag bacağından geri çekilme seviyeleri (V['fib_geri']), küme = farklı bacaklardan iki seviye <= esit_tol_atr 0.25 ATR; kümeye dokunuşta fiyat üstteyse long, altındaysa short (ters yön)")
def _(df):
    z = zigzag(df); a = _a(df); tol = V["esit_tol_atr"] * a
    lvl = {k: [z[f"p{k}"] - r * (z[f"p{k}"] - z[f"p{k+1}"]) for r in V["fib_geri"]] for k in (1, 2, 3)}
    lg = pd.Series(False, index=df.index); sh = lg.copy()
    for ka, kb in ((1, 2), (1, 3), (2, 3)):
        for la in lvl[ka]:
            for lb in lvl[kb]:
                kum = (la - lb).abs() <= tol; c = (la + lb) / 2
                lg = lg | (kum & bolgede(df, c - tol, c + tol) & (df.close > c))
                sh = sh | (kum & bolgede(df, c - tol, c + tol) & (df.close < c))
    return _d(l=lg, s=sh)


@kayit("1077.4", "kartta yok → varsayılan: 'kırılımın yarısını geri alma' yerine sahte_kirilim (k=sahte_k=3 bar kapanışla geri alma); seviyeler V['fib_geri'] son bacak; kırılım yukarıysa short, aşağıysa long")
def _(df):
    f = fib_seviyeleri(df); boy = f.uc - f.bas; lg = pd.Series(False, index=df.index); sh = lg.copy()
    for r in V["fib_geri"]:
        lv = f.uc - r * boy; lg = lg | sahte_kirilim(df, lv, -1); sh = sh | sahte_kirilim(df, lv, 1)
    return _d(l=lg, s=sh)


@kayit("1077.5", KT + "kartta yok → varsayılan: Fib oranları V['fib_geri'], hacim artışı=asiri_hacim (1.5×SMA20), bacak yönünde")
def _(df):
    l, s = _fib_dokunus(df, V["fib_geri"], None); h = asiri_hacim(df)
    return _d(l=l & h, s=s & h)


@kayit("1087.2", "kartta yok → varsayılan: bölge=arz_talep_bolgesi; reddetme mumu=gövde >= aralığın %60'ı (itki_govde) yönünde, bölgeye değer ve kapanış bölge dışında; 'ilk girişte açma' koşulu uygulanmadı; iki yön")
def _(df):
    z = arz_talep_bolgesi(df); r = df.high - df.low; gv = govde(df) >= V["itki_govde"] * r
    l = bolgede(df, z.boga_alt, z.boga_ust) & (df.close > z.boga_ust) & (df.close > df.open) & gv
    s = bolgede(df, z.ayi_alt, z.ayi_ust) & (df.close < z.ayi_alt) & (df.close < df.open) & gv
    return _d(l=l, s=s)


@kayit("1087.3", "kartta yok → varsayılan: bölge=arz_talep_bolgesi üst zaman diliminde (1d veri: haftalık, 4h: günlük); tetik=BOS/CHoCH (yapi_kirilimi) bölgeye değişten sonra retest_bakis=20 bar içinde; bölge yönüyle uyumlu")
def _(df):
    hz = _htf(df, arz_talep_bolgesi); yk = bos(df) + choch(df); w = V["retest_bakis"]
    l = _son(bolgede(df, hz.boga_alt, hz.boga_ust), w) & (yk == 1)
    s = _son(bolgede(df, hz.ayi_alt, hz.ayi_ust), w) & (yk == -1)
    return _d(l=l, s=s)


@kayit("1087.5", KT + "kartta yok → varsayılan: bölge=arz_talep_bolgesi; bölgeye değip içinde kalınca (talep: kapanış>alt) giriş")
def _(df):
    z = arz_talep_bolgesi(df)
    return _d(l=_bolge_long(df, z.boga_alt, z.boga_ust), s=_bolge_short(df, z.ayi_alt, z.ayi_ust))


@kayit("1089.0", "kartta yok → varsayılan: trend=trend_yonu; devam: trendle aynı yönde üçgen/kama/range/bayrak kırılımı; dönüş: cift_tepe/dip, bas_omuz/ters_bas_omuz sinyalleri, kama kırılımı (yönü kırılım belirler); dönüş formasyonlarında ek trend koşulu yok")
def _(df):
    tr = trend_yonu(df); u, d = _ucgen_kama_kir(df); ru, rd, _a1, _a2 = _range_kir(df); b = bayrak(df)
    dl = (tr == 1) & (u | ru | (b.yon == 1)); ds = (tr == -1) & (d | rd | (b.yon == -1))
    tl = cift_dip(df).sinyal | ters_bas_omuz(df).sinyal | (kama(df).kirilim == 1)
    ts = cift_tepe(df).sinyal | bas_omuz(df).sinyal | (kama(df).kirilim == -1)
    return _d(l=dl | tl, s=ds | ts)


@kayit("1089.2", "kartta yok → varsayılan: range=range_tespit; hedef = kırılım seviyesi ± range yüksekliği (hedefe ulaşınca tam çıkış; kısmi kapama yok); iki yön")
def _(df):
    u, d, hu, hd = _range_kir(df)
    return _d(l=u, s=d, long_cikis=df.high >= hu, short_cikis=df.low <= hd)


@kayit("1091.5", "kartta yok → varsayılan: hacim_profili (n=50, 24 dilim, %70); değer alanı dışından kapanışla geri dönüş (önceki bar dışında, bu bar VAL/VAH içinde): VAL altından dönüş long, VAH üstünden dönüş short")
def _(df):
    p = hacim_profili(df)
    l = (df.close.shift(1) < p.val.shift(1)) & (df.close >= p.val.shift(1))
    s = (df.close.shift(1) > p.vah.shift(1)) & (df.close <= p.vah.shift(1))
    return _d(l=l, s=s)


@kayit("1092.5", "kartta var: 38.2/50/61.8; kartta yok → varsayılan: tepki mumu close>open, bacak yönünde; 'seviye kümelenmesi güveni artırır' uygulanmadı (isteğe bağlı)")
def _(df):
    l, s = _fib_dokunus(df, (0.382, 0.5, 0.618), "yon")
    return _d(l=l, s=s)


@kayit("1092.6", "kartta yok → varsayılan: üçgen/kama çizgi kırılımı (tampon 0) + bayrak yönü; 'hacim/ATR eşiği'=hacim_teyidi (1.5×SMA20); iki yön")
def _(df):
    u = ucgen(df).kirilim; b = bayrak(df).yon; ht = hacim_teyidi(df)
    return _d(l=((u == 1) | (b == 1)) & ht, s=((u == -1) | (b == -1)) & ht)


@kayit("1102.0", "kartta yok → varsayılan: order_block (ob_bakis=10), 'tutarsa'=kapanış bölge dışına inmez, alt TF onay mumu=aynı TF'de yutan/çekiç/pin; iki yön")
def _(df):
    ob = order_block(df)
    return _d(l=_bolge_long(df, ob.boga_alt, ob.boga_ust, _donus_boga(df)), s=_bolge_short(df, ob.ayi_alt, ob.ayi_ust, _donus_ayi(df)))


@kayit("1102.1", "kartta yok → varsayılan: CHoCH=choch(df); sonra kırılan pivot seviyesine retest (retest_bakis=20 bar, yakin_atr 0.5), CHoCH son 20 bar içinde; kartta yalnız yükselişte düşük kırılımı var, ayna long da kodlandı (simetrik)")
def _(df):
    s = son_pivotlar(df); ch = choch(df); w = V["retest_bakis"]
    sh = retest(df, s.dip1, -1) & _son(ch == -1, w)
    lg = retest(df, s.tepe1, 1) & _son(ch == 1, w)
    return _d(l=lg, s=sh)


@kayit("1102.2", "kartta yok → varsayılan: yapısal kırılım=son onaylı pivot kırılımı, retest yakin_atr 0.5 ATR içinde, devam mumu=sonraki barda yön mumu (close>open); iki yön")
def _(df):
    s = son_pivotlar(df)
    l = _f(retest(df, s.tepe1, 1)).shift(1, fill_value=False) & (df.close > df.open)
    sh = _f(retest(df, s.dip1, -1)).shift(1, fill_value=False) & (df.close < df.open)
    return _d(l=l, s=sh)


@kayit("1102.3", KT + "kartta var: hedef 1:1.5 R:R; kartta yok → varsayılan: stop 2 ATR (bloğun dışı yerine) → hedef_atr=3.0; order_block ilk dokunuşta, 15m yönü yerine üst TF trendi (_ust_yon)")
def _(df):
    ob = order_block(df); uy = _ust_yon(df)
    return _d(l=_bolge_long(df, ob.boga_alt, ob.boga_ust) & (uy == 1), s=_bolge_short(df, ob.ayi_alt, ob.ayi_ust) & (uy == -1), hedef_atr=3.0)


@kayit("1103.3", "kartta yok → varsayılan: birim kök testi yapılmadı; 'ortalamaya dönen şok'=sahte_kirilim (sahte_k=3, en yakın destek/direnç), ters yönde giriş; iki yön")
def _(df):
    return _d(l=sahte_kirilim(df, None, -1), s=sahte_kirilim(df, None, 1))


@kayit("1117.0", "kartta yok → varsayılan: dönüş mumu=yutan/çekiç/pin (bacak yönünde), bölge yarı genişliği 0.5 ATR; iki yön")
def _(df):
    l, s = _fib_dokunus(df, (0.382, 0.5, 0.618), "mum")
    return _d(l=l, s=s)


@kayit("1117.2", "kartta yok → varsayılan: cift_tepe/cift_dip adet=3 (cift_tol_atr 0.5, derinlik 2 ATR); boyun kapanış kırılımı; iki yön")
def _(df):
    return _d(l=cift_dip(df, adet=3).sinyal, s=cift_tepe(df, adet=3).sinyal)


@kayit("1119.0", "kartta yok → varsayılan: likidite_supurme (pivot), süpürmeden sonra sahte_k=3 bar içinde ters yutan mum; iki yön")
def _(df):
    ls = likidite_supurme(df); w = V["sahte_k"]
    return _d(l=_son(ls == 1, w) & boga_yutan(df), s=_son(ls == -1, w) & ayi_yutan(df))


@kayit("1119.2", KT + "kartta yok → varsayılan: bölge=arz_talep_bolgesi üst TF (1d: haftalık, 4h: günlük), CHoCH (choch) bölgeye değişten sonra 20 bar içinde; iki yön")
def _(df):
    hz = _htf(df, arz_talep_bolgesi); ch = choch(df); w = V["retest_bakis"]
    return _d(l=_son(bolgede(df, hz.boga_alt, hz.boga_ust), w) & (ch == 1), s=_son(bolgede(df, hz.ayi_alt, hz.ayi_ust), w) & (ch == -1))


@kayit("1121.2", "kartta yok → varsayılan: önemli seviye=destek_direnc_seviyeleri, retest (20 bar, 0.5 ATR) kırılım yönünde tutunursa giriş; iki yön")
def _(df):
    return _d(l=retest(df, None, 1), s=retest(df, None, -1))


@kayit("1124.1", "kartta yok → varsayılan: sahte_kirilim (sahte_k=3, en yakın S/R); iki yön")
def _(df):
    return _d(l=sahte_kirilim(df, None, -1), s=sahte_kirilim(df, None, 1))


@kayit("1124.2", "kartta yok → varsayılan: yuvarlak_sayi (büyüklük basamağı/10), seviyeye yakın = yakin_atr 0.5 ATR; üstten gelip tutunursa long, alttan gelip reddedilirse short")
def _(df):
    lv = yuvarlak_sayi(df).yakin.shift(1); near = seviyeye_yakin(df, lv)
    return _d(l=near & (df.close.shift(1) > lv) & (df.close > lv), s=near & (df.close.shift(1) < lv) & (df.close < lv))


@kayit("1124.5", "kartta yok → varsayılan: bayrak() (direk 10 bar>=4 ATR, bayrak 5-15 bar, geri alma <=%50); iki yön")
def _(df):
    y = bayrak(df).yon
    return _d(l=y == 1, s=y == -1)


@kayit("1125.2", "kartta yok → varsayılan: range_tespit aktif + asiri_hacim + dar bar (aralık < SMA(aralık, n_bar=20); 'çok az hareket' kartta sayısız); yön: range alt yarısında emilim → long, üst yarısında → short (birikim/dağıtım mantığı); iki yön")
def _(df):
    r = range_tespit(df); u = r.aktif & asiri_hacim(df) & ((df.high - df.low) < sma(df.high - df.low, V["n_bar"]))
    return _d(l=u & (df.close < r.orta), s=u & (df.close > r.orta))


@kayit("1125.3", "kartta yok → varsayılan: birikim().spring / upthrust ve hacimli toparlanma=asiri_hacim (1.5×SMA20); iki yön")
def _(df):
    b = birikim(df); h = asiri_hacim(df)
    return _d(l=b.spring & h, s=b.upthrust & h)


@kayit("1128.4", "kartta var: 3 mum içinde ters kapanış=sahte (sahte_k=3); kartta yok → varsayılan: BOS seviyesi=son onaylı pivot; 0.3 ATR geçerlilik eşiği yalnız geçerli-BOS tarafı için, giriş sahte olanda; iki yön")
def _(df):
    s = son_pivotlar(df)
    return _d(l=sahte_kirilim(df, s.dip1, -1, 3), s=sahte_kirilim(df, s.tepe1, 1, 3))


@kayit("1132.0", "kartta yok → varsayılan: önemli seviye=destek_direnc_seviyeleri, kapanışla kırılım (tampon 0); iki yön")
def _(df):
    return _d(l=kirilim(df, None, 1), s=kirilim(df, None, -1))


@kayit("1132.1", "kartta var: fitil/gövde >= 2 (örnek); kartta yok → varsayılan: direnç=destek_direnc_seviyeleri, bölge 0.5 ATR; yalnız short")
def _(df):
    sr = destek_direnc_seviyeleri(df); uf = df.high - df[["open", "close"]].max(axis=1)
    return _d(s=seviyeye_yakin(df, sr.direnc) & (uf >= 2 * govde(df)) & (govde(df) > 0) & (df.close < sr.direnc))


@kayit("1132.2", KT + "kartta yok → varsayılan: yerel zirve=son onaylı pivot tepe (pivot_n=5); stop motor varsayılanı 2 ATR; yalnız long")
def _(df):
    return _d(l=kirilim(df, son_pivotlar(df).tepe1, 1))


@kayit("1140.2", "kartta yok → varsayılan: trend_cizgisi (iki onaylı pivot), kapanış kırılımı tampon 0; yükselen çizgi kırılırsa short, düşen çizgi kırılırsa long")
def _(df):
    tc = trend_cizgisi(df)
    return _d(l=(tc.ust_egim < 0) & kirilim(df, tc.ust, 1, tc.ust_egim), s=(tc.alt_egim > 0) & kirilim(df, tc.alt, -1, tc.alt_egim))


@kayit("1168.1", "kartta yok → varsayılan: harmonik() 5 desen carney oranları, tolerans %8; D onaylanınca ters yönde; iki yön")
def _(df):
    y = harmonik(df).sum(axis=1)
    return _d(l=y > 0, s=y < 0)


@kayit("1168.2", "kartta yok → varsayılan: harami ortak tanımda yok (yalnız yutan), bölge=destek_direnc_seviyeleri veya trend_cizgisi 0.5 ATR içinde; iki yön")
def _(df):
    sr = destek_direnc_seviyeleri(df); tc = trend_cizgisi(df)
    nl = seviyeye_yakin(df, sr.destek) | ((tc.alt_egim > 0) & seviyeye_yakin(df, tc.alt))
    ns = seviyeye_yakin(df, sr.direnc) | ((tc.ust_egim < 0) & seviyeye_yakin(df, tc.ust))
    return _d(l=boga_yutan(df) & nl, s=ayi_yutan(df) & ns)


@kayit("1168.3", KT + "kartta yok → varsayılan: sahte_kirilim (k=3, en yakın S/R), kırılım tersine giriş; iki yön")
def _(df):
    return _d(l=sahte_kirilim(df, None, -1), s=sahte_kirilim(df, None, 1))


@kayit("1170.2", "kartta yok → varsayılan: sert düşüş=zigzag bacağı >= direk_atr 4 ATR, toparlanma <= bayrak_geri %50 ve eski tepeyi aşmaz, kırılım=dibin kapanışla kırılması (<=20 bar); yalnız short")
def _(df):
    return _d(s=_olu_kedi(df))


@kayit("1176.0", "kartta yok → varsayılan: 'trend kırılımı'=trend_cizgisi kapanış kırılımı, 'Punkt 2'=çizginin 20 bar içinde yeniden testi (0.5 ATR) ve tutunma; iki yön")
def _(df):
    l, s = _tl_kir_retest(df)
    return _d(l=l, s=s)


@kayit("1176.1", "kartta yok → varsayılan: düzeltme=geri_cekilme (EMA20/EMA50), 'trende dönen son mum' = yön mumu (close>open / <open); iki yön")
def _(df):
    g = geri_cekilme(df)
    return _d(l=(g == 1) & (df.close > df.open), s=(g == -1) & (df.close < df.open))


@kayit("1190.0", "kartta yok → varsayılan: N=sahte_k 3 bar, sahte_kirilim (en yakın S/R), ATR eşiği uygulanmadı; ters yönde giriş; iki yön")
def _(df):
    return _d(l=sahte_kirilim(df, None, -1), s=sahte_kirilim(df, None, 1))


@kayit("1190.3", "kartta yok → varsayılan: bölge=destek_direnc_seviyeleri ±0.5 ATR, dönüş mumu=yutan/çekiç/pin, sonraki mum yön teyidi (close>open); iki yön")
def _(df):
    sr = destek_direnc_seviyeleri(df)
    zl = (seviyeye_yakin(df, sr.destek) & _donus_boga(df)).shift(1, fill_value=False); zs = (seviyeye_yakin(df, sr.direnc) & _donus_ayi(df)).shift(1, fill_value=False)
    return _d(l=zl & (df.close > df.open), s=zs & (df.close < df.open))


@kayit("1204.0", "kartta yok → varsayılan: daralma=sikisma() (BB(20,2) Keltner içinde), kırılım=kanal_n=20 Donchian kapanış kırılımı; iki yön")
def _(df):
    sq = sikisma(df).shift(1, fill_value=False); u, d = donchian(df, V["kanal_n"])
    return _d(l=sq & (df.close > u), s=sq & (df.close < d))


@kayit("1204.1", "kartta yok → varsayılan: tampon 0 (tampon_atr), retest 20 bar/0.5 ATR; iki yön")
def _(df):
    l, s = _tl_kir_retest(df)
    return _d(l=l, s=s)


@kayit("1206.0", "kartta var: 38.2/50/61.8; kartta yok → varsayılan: tepki mumu close>open, bacak yönünde")
def _(df):
    l, s = _fib_dokunus(df, (0.382, 0.5, 0.618), "yon")
    return _d(l=l, s=s)


@kayit("1212.2", "kartta yok → varsayılan: ucgen().yukselen kırılımı (üst çizgi kapanış kırılımı); stop motor varsayılanı (kartta 'son yükselen dip altı' → 2 ATR yerine); yalnız long")
def _(df):
    u = ucgen(df)
    return _d(l=u.yukselen.shift(1, fill_value=False) & (u.kirilim == 1))


@kayit("1212.3", "kartta yok → varsayılan: dokunuş sayısı >=3 (güçlü seviye), seviyeye değip tutunursa tersine dönüş: destekte long, dirençte short")
def _(df):
    sr = destek_direnc_seviyeleri(df)
    l = seviyeye_yakin(df, sr.destek) & (sr.destek_dokunus >= 3) & (df.close > sr.destek)
    s = seviyeye_yakin(df, sr.direnc) & (sr.direnc_dokunus >= 3) & (df.close < sr.direnc)
    return _d(l=l, s=s)


@kayit("1212.4", "kartta yok → varsayılan: bayrak() yön=+1; yalnız long (boğa bayrağı)")
def _(df):
    return _d(l=bayrak(df).yon == 1)


@kayit("1215.1", "kartta yok → varsayılan: penetrasyon istatistiği çıkarılmadı; sahte_kirilim (k=3, en yakın S/R) sinyali; iki yön")
def _(df):
    return _d(l=sahte_kirilim(df, None, -1), s=sahte_kirilim(df, None, 1))


@kayit("1217.0", "kartta yok → varsayılan: divergence RSI(14), pivot_n=5; filtre yerine doğrudan sinyal (boğa → long, ayı → short)")
def _(df):
    d = divergence(df, "rsi")
    return _d(l=d.boga, s=d.ayi)


@kayit("1219.2", "kartta yok → varsayılan: cift_tepe/cift_dip (adet=2), boyun kapanış kırılımı + hacim_teyidi (1.5×SMA20); iki yön")
def _(df):
    h = hacim_teyidi(df)
    return _d(l=cift_dip(df).sinyal & h, s=cift_tepe(df).sinyal & h)


@kayit("1219.4", "kartta yok → varsayılan: ada = bir yönlü gap + <=20 bar sonra ters gap, ara barlar gap öncesi seviyenin ötesinde; yukarı ada → short, aşağı ada → long (BTC'de gap nadir)")
def _(df):
    b, a = _ada(df)
    return _d(l=b, s=a)


@kayit("1228.1", "kartta yok → varsayılan: 'istatistiksel uç'=Bollinger(20,2) dışına iğne (yüzdelik dilim yerine); range_kenari ile: alt kenar+alt bant dışı long, üst kenar+üst bant dışı short")
def _(df):
    lo, _m, up = bollinger(df.close, V["bb_n"], V["bb_k"]); rk = range_kenari(df)
    return _d(l=(rk == 1) & (df.low <= lo), s=(rk == -1) & (df.high >= up))


def _bbma(df, kapanis):
    lo, _m, up = bollinger(df.close, V["bb_n"], V["bb_k"]); ma10 = sma(df.close, 10); w = V["retest_bakis"]
    eu = (df.close > up) if kapanis else (sma(df.high, 5) > up)
    ed = (df.close < lo) if kapanis else (sma(df.low, 5) < lo)
    return eu, ed, ma10, w


@kayit("1238.0", "kartta var: MA5(yüksek/düşük), MA10; kartta yok → varsayılan: bant=Bollinger(20,2), 'sonra'=son 20 bar (retest_bakis) içinde ekstrem, geri çekilme=bar MA10'a değer ve tarafında kapanır; trend yönünde")
def _(df):
    eu, ed, ma10, w = _bbma(df, False)
    return _d(l=_son(eu, w) & (df.low <= ma10) & (df.close > ma10), s=_son(ed, w) & (df.high >= ma10) & (df.close < ma10))


@kayit("1238.5", "kartta yok → varsayılan: bant=Bollinger(20,2); küçük gövde = gövde < SMA(gövde, n_bar=20); üst banttan dönüş short, alt banttan dönüş long")
def _(df):
    lo, _m, up = bollinger(df.close, V["bb_n"], V["bb_k"]); kg = govde(df) < sma(govde(df), V["n_bar"])
    return _d(l=(df.low < lo) & (df.close > lo) & kg, s=(df.high > up) & (df.close < up) & kg)


@kayit("1238.6", KT + "kartta var: bant dışı kapanış + MA5/10 geri çekilmesi + onay mumu; kartta yok → varsayılan: Bollinger(20,2), MA10, 20 bar, onay=yön mumu")
def _(df):
    eu, ed, ma10, w = _bbma(df, True)
    return _d(l=_son(eu, w) & (df.low <= ma10) & (df.close > ma10) & (df.close > df.open), s=_son(ed, w) & (df.high >= ma10) & (df.close < ma10) & (df.close < df.open))


@kayit("1240.1", "kartta yok → varsayılan: seviye=destek_direnc_seviyeleri veya range kenarı (0.5 ATR); yutan mum ortak tanımı (gövdeyle tam yutma); iki yön")
def _(df):
    sr = destek_direnc_seviyeleri(df); rk = range_kenari(df)
    return _d(l=boga_yutan(df) & (seviyeye_yakin(df, sr.destek) | (rk == 1)), s=ayi_yutan(df) & (seviyeye_yakin(df, sr.direnc) | (rk == -1)))


@kayit("1247.0", "kartta var: kalkış >= 2 ATR (itki mumu aralığı); kartta yok → varsayılan: baz 3 bar <=1.5 ATR, gövde >=%60, 'tepki işlemi'=bölgeye değip yön mumu ile kapanış; iki yön")
def _(df):
    z = _talep2(df, 2.0)
    return _d(l=bolgede(df, z.boga_alt, z.boga_ust) & (df.close > df.open), s=bolgede(df, z.ayi_alt, z.ayi_ust) & (df.close < df.open))


@kayit("1247.2", "kartta yok → varsayılan: arz_talep_bolgesi; kırılan bölgenin son seviyesi (ffill) üzerinde retest (20 bar, 0.5 ATR) tutarsa: arz kırılınca long, talep kırılınca short")
def _(df):
    z = arz_talep_bolgesi(df)
    return _d(l=retest(df, z.ayi_ust.ffill(), 1), s=retest(df, z.boga_alt.ffill(), -1))


@kayit("1247.5", KT + "kartta yok → varsayılan: bölge=itki_mumu (1.5 ATR, gövde %60) öncesi son ters mumun gövdesi (ob_bakis=10 bar), geri dönüp yön mumuyla reddedince; iki yön")
def _(df):
    z = _son_ters(df)
    return _d(l=bolgede(df, z.boga_alt, z.boga_ust) & (df.close > df.open) & (df.close > z.boga_alt), s=bolgede(df, z.ayi_alt, z.ayi_ust) & (df.close < df.open) & (df.close < z.ayi_ust))


@kayit("1248.2", "kartta yok → varsayılan: seviye=destek_direnc_seviyeleri, bekleyen stop emri yerine kapanışla kırılım (kirilim, tampon 0); iki yön")
def _(df):
    return _d(l=kirilim(df, None, 1), s=kirilim(df, None, -1))


@kayit("1255.2", "kartta yok → varsayılan: range=range_tespit (n=20, 5 ATR, ADX<25), sahte_kirilim (k=3): üst sınırdan dönüş short, alt sınırdan dönüş long")
def _(df):
    r = range_tespit(df)
    return _d(l=sahte_kirilim(df, r.alt, -1), s=sahte_kirilim(df, r.ust, 1))


@kayit("1260.0", "kartta yok → varsayılan: hız=roc_n=10 barlık getiri, ivme=hızın farkı; 'ardışık hızlanma'=son pivot_n=5 barda hız>0 ve ivme>0, ivme<0'a dönüş (<=20 bar) ve son onaylı pivot dip kapanışla kırılınca; yalnız short")
def _(df):
    v = df.close.pct_change(V["roc_n"]); a = v.diff()
    hizli = ((v > 0) & (a > 0)).astype(int).rolling(V["pivot_n"]).min() > 0
    return _d(s=_son(hizli, V["formasyon_bekleme"]) & (a < 0) & kirilim(df, son_pivotlar(df).dip1, -1))


@kayit("1264.0", "kartta var: 0.382-0.618 bandı; kartta yok → varsayılan: güçlü trend = guclu_trend (ADX>=25) bacak yönünde, dönüş mumu=yutan/çekiç/pin; iki yön")
def _(df):
    fb = fib_bolgesinde(df, 0.382, 0.618); g = guclu_trend(df)
    return _d(l=(fb == 1) & (g == 1) & _donus_boga(df), s=(fb == -1) & (g == -1) & _donus_ayi(df))


@kayit("1264.4", "kartta yok → varsayılan: fib_fan çizgileri (%38.2/50/61.8), çizgiye yakın=0.5 ATR ve yön mumu; bacak yönünde")
def _(df):
    fan = fib_fan(df); f = fib_seviyeleri(df); t = pd.Series(False, index=df.index)
    for c in fan.columns: t = t | seviyeye_yakin(df, fan[c])
    return _d(l=t & (f.yon == 1) & (df.close > df.open), s=t & (f.yon == -1) & (df.close < df.open))


@kayit("1264.6", KT + "kartta var: 0.5-0.618 bölgesi; kartta yok → varsayılan: son zigzag bacağı; bacak yönünde")
def _(df):
    fb = fib_bolgesinde(df, 0.5, 0.618)
    return _d(l=fb == 1, s=fb == -1)


@kayit("1265.0", "kartta yok → varsayılan: order_block (BOS sonrası son ters mum, ob_bakis=10), üst TF trend filtresi (_ust_yon), bölgeye dönüşte tutunma (kapanış bölge altına inmez); iki yön")
def _(df):
    ob = order_block(df); uy = _ust_yon(df)
    return _d(l=_bolge_long(df, ob.boga_alt, ob.boga_ust) & (uy == 1), s=_bolge_short(df, ob.ayi_alt, ob.ayi_ust) & (uy == -1))


@kayit("1265.1", "kartta yok → varsayılan: esit_tepe_dip (0.25 ATR) + likidite_supurme; süpürme + içeri kapanış; iki yön")
def _(df):
    e = esit_tepe_dip(df).shift(1, fill_value=False); ls = likidite_supurme(df)
    return _d(l=e.dip & (ls == 1), s=e.tepe & (ls == -1))


@kayit("1265.3", KT + "kartta yok → varsayılan: bölge=arz_talep_bolgesi üst TF (1d: haftalık, 4h: günlük), bölgeye değişten sonra 20 bar içinde bos(df) yönünde; limit emri yerine kapanıştan giriş")
def _(df):
    hz = _htf(df, arz_talep_bolgesi); b = bos(df); w = V["retest_bakis"]
    return _d(l=_son(bolgede(df, hz.boga_alt, hz.boga_ust), w) & (b == 1), s=_son(bolgede(df, hz.ayi_alt, hz.ayi_ust), w) & (b == -1))


@kayit("1266.0", "kartta var: stop 3-4 ATR → orta değer 3.5 ATR (stop_atr=3.5); kartta yok → varsayılan: kırılım=kirilim (en yakın S/R), 'kısa vadeli momentum'=roc_n=10 barlık getiri yönü; iki yön")
def _(df):
    m = df.close - df.close.shift(V["roc_n"])
    return _d(l=kirilim(df, None, 1) & (m > 0), s=kirilim(df, None, -1) & (m < 0), stop_atr=3.5)


@kayit("1269.0", "kartta var: RSI(14); kartta yok → varsayılan: pivot_n=5, div_max_bar=60; doğrudan sinyal (boğa → long, ayı → short)")
def _(df):
    d = divergence(df, "rsi")
    return _d(l=d.boga, s=d.ayi)


@kayit("1269.1", "kartta yok → varsayılan: RSI(14) gizli uyumsuzluk, trend=trend_yonu (EMA50); iki yön")
def _(df):
    d = divergence(df, "rsi"); tr = trend_yonu(df)
    return _d(l=d.gizli_boga & (tr == 1), s=d.gizli_ayi & (tr == -1))


@kayit("1269.5", KT + "kartta yok → varsayılan: RSI(14) uyumsuzluk + bölge=destek_direnc_seviyeleri 0.5 ATR; stop motor varsayılanı 2 ATR; iki yön")
def _(df):
    d = divergence(df, "rsi"); sr = destek_direnc_seviyeleri(df)
    return _d(l=d.boga & seviyeye_yakin(df, sr.destek), s=d.ayi & seviyeye_yakin(df, sr.direnc))


@kayit("1270.7", KT + "kartta yok → varsayılan: harmonik().abcd (C .382-.886, CD=AB, tolerans %8); iki yön")
def _(df):
    a = harmonik(df).abcd
    return _d(l=a > 0, s=a < 0)


@kayit("1274.0", "kartta var: 1.272-1.618 aralığı; kartta yok → varsayılan: son zigzag bacağının bacak başından uzantısı; yukarı bacak uzantısında short, aşağı bacak uzantısında long")
def _(df):
    f = fib_seviyeleri(df); a = np.minimum(f.u1272, f.u1618); b = np.maximum(f.u1272, f.u1618); bz = bolgede(df, a, b)
    return _d(l=bz & (f.yon == -1), s=bz & (f.yon == 1))


@kayit("1276.0", KT + "kartta yok → varsayılan: kırılım=kirilim (en yakın S/R), hacim=hacim_teyidi (1.5×SMA20), EMA stop = kapanış EMA(ma_kisa=20) ters tarafa geçince çıkış; iki yön")
def _(df):
    e = ema(df.close, V["ma_kisa"]); h = hacim_teyidi(df)
    return _d(l=kirilim(df, None, 1) & h, s=kirilim(df, None, -1) & h, long_cikis=df.close < e, short_cikis=df.close > e)


@kayit("1276.1", "kartta yok → varsayılan: dar aralık=range_tespit aktif, düşük hacim=20 bar ort. hacim < 50 bar ort., kırılım=range kapanış kırılımı + hacim_teyidi; iki yön")
def _(df):
    r = range_tespit(df); kuru = (df.volume.shift(1).rolling(V["range_n"]).mean() < df.volume.shift(1).rolling(V["ma_uzun"]).mean()); h = hacim_teyidi(df)
    return _d(l=r.aktif & kuru & _cizgi_kir(df, r.ust, 1) & h, s=r.aktif & kuru & _cizgi_kir(df, r.alt, -1) & h)


@kayit("1276.2", KT + "kartta yok → varsayılan: retest (20 bar, 0.5 ATR, en yakın S/R) kırılım yönünde tutunma; iki yön")
def _(df):
    return _d(l=retest(df, None, 1), s=retest(df, None, -1))


@kayit("1286.0", "kartta var: 2 kapanış onayı; SAR(0.02) yerine ortak trend_cizgisi (pivot tabanlı, iki onaylı pivot); yükselen çizgi 2 kapanışla aşağı kırılırsa short, düşen çizgi yukarı kırılırsa long")
def _(df):
    tc = trend_cizgisi(df); c = df.close
    kd = (tc.alt_egim > 0) & (c < tc.alt) & (c.shift(1) < tc.alt.shift(1)) & (c.shift(2) >= tc.alt.shift(2))
    ku = (tc.ust_egim < 0) & (c > tc.ust) & (c.shift(1) > tc.ust.shift(1)) & (c.shift(2) <= tc.ust.shift(2))
    return _d(l=ku, s=kd)


@kayit("1287.3", "kartta yok → varsayılan: bölge=arz_talep_bolgesi; yalnız bölgeye İLK dokunuşta giriş; iki yön")
def _(df):
    z = arz_talep_bolgesi(df)
    return _d(l=_ilk_dokunus(df, z.boga_alt, z.boga_ust), s=_ilk_dokunus(df, z.ayi_alt, z.ayi_ust))


@kayit("1291.0", "kartta yok → varsayılan: dar konsolidasyon=range_tespit aktif, güçlü mum=itki_mumu (1.5 ATR, gövde %60), kırılım kapanışla; yön kırılım yönü")
def _(df):
    r = range_tespit(df); it = itki_mumu(df)
    return _d(l=r.aktif & (it == 1) & _cizgi_kir(df, r.ust, 1), s=r.aktif & (it == -1) & _cizgi_kir(df, r.alt, -1))


def _kons_bolge(df):
    r = range_tespit(df); it = itki_mumu(df)
    def f(d):
        rr = range_tespit(d); i2 = itki_mumu(d)
        return _ob._bolge_izle(d, rr.aktif & (i2 == 1) & _cizgi_kir(d, rr.ust, 1), rr.alt, rr.ust)
    return _ob._iki_yon(df, f)


@kayit("1291.1", "kartta yok → varsayılan: aktif bölge = itki kırılımı öncesi range kutusu; reddetme mumu = pin_bar veya yutan; bölge tam kırılınca geçersiz (kapanış öte yanında); iki yön")
def _(df):
    z = _kons_bolge(df)
    return _d(l=bolgede(df, z.boga_alt, z.boga_ust) & ((pin_bar(df) == 1) | boga_yutan(df)), s=bolgede(df, z.ayi_alt, z.ayi_ust) & ((pin_bar(df) == -1) | ayi_yutan(df)))


@kayit("1291.4", KT + "kartta yok → varsayılan: 1291.0 kuralı (range_tespit + itki_mumu kırılımı) kısa TF için aynen")
def _(df):
    r = range_tespit(df); it = itki_mumu(df)
    return _d(l=r.aktif & (it == 1) & _cizgi_kir(df, r.ust, 1), s=r.aktif & (it == -1) & _cizgi_kir(df, r.alt, -1))


@kayit("1295.1", "kartta var: CCI -100/+100; kartta yok → varsayılan: CCI(20), divergence pivot_n=5, uyumsuzluk son 20 bar içinde, trend filtresi=üst TF trend_yonu; long: CCI -100'ü yukarı keser, short: +100'ü aşağı keser")
def _(df):
    c = cci(df, V["cci_n"]); d = divergence(df, c); uy = _ust_yon(df); w = V["formasyon_bekleme"]
    return _d(l=_son(d.boga, w) & yukari_kesti(c, -100) & (uy == 1), s=_son(d.ayi, w) & asagi_kesti(c, 100) & (uy == -1))


@kayit("1300.0", "kartta var: 38.2/50/61.8; kartta yok → varsayılan: tepki mumu close>open, bacak yönünde")
def _(df):
    l, s = _fib_dokunus(df, (0.382, 0.5, 0.618), "yon")
    return _d(l=l, s=s)


@kayit("1301.0", "kartta yok → varsayılan: retest (20 bar, 0.5 ATR, en yakın S/R) rol değişimi; kırılan destek yeni direnç → short, kırılan direnç → long")
def _(df):
    return _d(l=retest(df, None, 1), s=retest(df, None, -1))


@kayit("1301.1", "kartta yok → varsayılan: kanal(df) (ana trend çizgisi + paralel), sınıra değip içeride kapanınca: alt sınır long, üst sınır short")
def _(df):
    k = kanal(df)
    return _d(l=_bolge_long(df, k.alt - V["yakin_atr"] * _a(df), k.alt + V["yakin_atr"] * _a(df)), s=_bolge_short(df, k.ust - V["yakin_atr"] * _a(df), k.ust + V["yakin_atr"] * _a(df)))


@kayit("1301.2", "kartta yok → varsayılan: kama() (duz_egim=0.03); kama kırılımı yönünde, tampon 0")
def _(df):
    k = kama(df).kirilim
    return _d(l=k == 1, s=k == -1)


@kayit("1301.4", "kartta yok → varsayılan: RSI(14) klasik uyumsuzluk; olumsuz → short, olumlu → long")
def _(df):
    d = divergence(df, "rsi")
    return _d(l=d.boga, s=d.ayi)


@kayit("1301.5", KT + "kartta yok → varsayılan: günlük seviyeler=önceki gün H/L/C ve klasik pivotlar (P,R1,S1,R2,S2), reddetme=pin_bar, seviyeye yakın 0.5 ATR")
def _(df):
    l, s = _pin_seviye(df)
    return _d(l=l, s=s)


@kayit("1304.3", "kartta yok → varsayılan: 1B/2B = likidite_supurme (son onaylı pivot aşılıp içeride kapanış); stop motor varsayılanı 2 ATR; iki yön")
def _(df):
    ls = likidite_supurme(df)
    return _d(l=ls == 1, s=ls == -1)


@kayit("1304.4", "kartta yok → varsayılan: range_tespit; hedef = range yüksekliği kırılım seviyesinden (hedefte tam çıkış, kısmi kapama yok); iki yön")
def _(df):
    u, d, hu, hd = _range_kir(df)
    return _d(l=u, s=d, long_cikis=df.high >= hu, short_cikis=df.low <= hd)


@kayit("1307.4", "kartta yok → varsayılan: retest (20 bar, 0.5 ATR) kırılım yönünde tutunma; stop motor varsayılanı (kırılım seviyesi yerine 2 ATR); iki yön")
def _(df):
    return _d(l=retest(df, None, 1), s=retest(df, None, -1))


@kayit("1312.4", "kartta yok → varsayılan: seviyeler = önceki gün H/L ve yuvarlak sayılar; 'başarılı kırılım' = kapanışla kırılım (kirilim, tampon 0); iki yön")
def _(df):
    o = onceki_seviyeler(df, "D"); yr = yuvarlak_sayi(df)
    l = kirilim(df, o.yuksek, 1) | kirilim(df, yr.ust, 1); s = kirilim(df, o.dusuk, -1) | kirilim(df, yr.alt, -1)
    return _d(l=l, s=s)


def _bayrak_hedef(df):
    b = bayrak(df); w = V["formasyon_bekleme"]; up = b.yon == 1; dn = b.yon == -1
    return up, dn, (df.close + b.direk).where(up).ffill(limit=w), (df.close - b.direk).where(dn).ffill(limit=w)


@kayit("1313.0", "kartta yok → varsayılan: bayrak(); hedef = kırılım barı kapanışı ± direk boyu (kırılım noktası yaklaşımı); hedefte çıkış; iki yön")
def _(df):
    u, d, hu, hd = _bayrak_hedef(df)
    return _d(l=u, s=d, long_cikis=df.high >= hu, short_cikis=df.low <= hd)


@kayit("1313.1", "kartta yok → varsayılan: range_tespit, kapanış kırılımı, trend=trend_yonu (kırılım yönü trendle uyumlu), hedef = kırılım seviyesi ± range yüksekliği")
def _(df):
    u, d, hu, hd = _range_kir(df); tr = trend_yonu(df)
    return _d(l=u & (tr == 1), s=d & (tr == -1), long_cikis=df.high >= hu, short_cikis=df.low <= hd)


@kayit("1313.4", "kartta yok → varsayılan: cift_tepe (cift_tol_atr 0.5, derinlik 2 ATR, min 10 bar), boyun kırılımı, hedef = boyun - (tepe-boyun); yalnız short (tepe formasyonu)")
def _(df):
    c = cift_tepe(df)
    return _d(s=c.sinyal, short_cikis=df.low <= c.hedef.where(c.sinyal).ffill(limit=V["formasyon_bekleme"]))


@kayit("1313.5", KT + "kartta yok → varsayılan: kama() çizgileri, kenara yakın 0.5 ATR: alt kenarda long, üst kenarda short; kırılımda çıkış; stop motor varsayılanı (dar stop yerine 2 ATR)")
def _(df):
    k = kama(df); akt = _f(k[["yukselen", "dusen"]].any(axis=1)); tol = V["yakin_atr"] * _a(df)
    l = akt & _bolge_long(df, k.alt - tol, k.alt + tol); s = akt & _bolge_short(df, k.ust - tol, k.ust + tol)
    return _d(l=l, s=s, long_cikis=k.kirilim == -1, short_cikis=k.kirilim == 1)


@kayit("1317.1", "kartta var: 2. dalganın 1. dalgayı geri alma oranı belirli → elliott tanımı %38.2-78.6; elliott().dalga3; iki yön")
def _(df):
    d = elliott(df).dalga3
    return _d(l=d == 1, s=d == -1)


@kayit("1319.2", "kartta yok → varsayılan: tek ortalama=SMA(ma_uzun=50); ortalama son n_bar=20 barda düşüşten yükselişe dönmüş (eğim önceden <0, şimdi >0) ve kapanış ortalamayı yukarı kesince; yalnız long")
def _(df):
    m = sma(df.close, V["ma_uzun"]); eg = m.diff(); dondu = (eg.rolling(V["n_bar"]).min() < 0) & (eg > 0)
    return _d(l=yukari_kesti(df.close, m) & dondu)


@kayit("1324.3", "kartta yok → varsayılan: range_kenari (range_tespit, 0.5 ATR); alt kenar long, üst kenar short; kademeli giriş atlandı; çıkış = range kırılımı (long: alt kırılım, short: üst kırılım)")
def _(df):
    rk = range_kenari(df); r = range_tespit(df)
    return _d(l=rk == 1, s=rk == -1, long_cikis=r.aktif & _cizgi_kir(df, r.alt, -1), short_cikis=r.aktif & _cizgi_kir(df, r.ust, 1))


@kayit("1327.0", KT + "kartta yok → varsayılan: bayrak(); hedef = kırılım barı kapanışı ± direk boyu; hedefte çıkış; iki yön")
def _(df):
    u, d, hu, hd = _bayrak_hedef(df)
    return _d(l=u, s=d, long_cikis=df.high >= hu, short_cikis=df.low <= hd)


@kayit("1327.2", "kartta var: pivot sayısı >=4; kartta yok → varsayılan: genişleme = son tepe yükselen + son dip alçalan; kırılım=trend_cizgisi (üst/alt) kapanış kırılımı; kırılım yönünde")
def _(df):
    s = son_pivotlar(df); gen = ((s.tepe1 > s.tepe2) & (s.dip1 < s.dip2)).shift(1, fill_value=False); tc = trend_cizgisi(df)
    return _d(l=gen & kirilim(df, tc.ust, 1, tc.ust_egim), s=gen & kirilim(df, tc.alt, -1, tc.alt_egim))


@kayit("1327.4", "kartta var: kulp üst yarıda, kupa derinliğinin %50'sinden az; kartta yok → varsayılan: fincan_kulp() (60+10 bar), hedef = pivot + derinlik; yalnız long")
def _(df):
    f = fincan_kulp(df)
    return _d(l=f.sinyal, long_cikis=df.high >= f.hedef.where(f.sinyal).ffill(limit=V["formasyon_bekleme"]))


@kayit("1332.1", "kartta yok → varsayılan: doji(0.1)/çekiç/kayan yıldız; belirgin trend (trend_yonu) sonrası S/R yakınında (0.5 ATR): yükseliş sonrası dirençte short, düşüş sonrası destekte long")
def _(df):
    sr = destek_direnc_seviyeleri(df); tr = trend_yonu(df)
    return _d(l=(doji(df) | cekic(df)) & (tr == -1) & seviyeye_yakin(df, sr.destek), s=(doji(df) | kayan_yildiz(df)) & (tr == 1) & seviyeye_yakin(df, sr.direnc))


@kayit("1332.2", "kartta var: %38.2 veya %61.8; kartta yok → varsayılan: dönüş mumu=yutan/çekiç/pin, bacak yönünde")
def _(df):
    l, s = _fib_dokunus(df, (0.382, 0.618), "mum")
    return _d(l=l, s=s)


@kayit("1332.6", KT + "kartta yok → varsayılan: tek mum formasyonu=pin_bar, gün içi seviyeler=önceki gün H/L/C + klasik pivotlar, yakınlık 0.5 ATR")
def _(df):
    l, s = _pin_seviye(df)
    return _d(l=l, s=s)


@kayit("1333.1", "kartta yok → varsayılan: dönüş mumu=yutan/çekiç/pin (kayan yıldız), bağlam=destek_direnc_seviyeleri 0.5 ATR veya geri_cekilme; iki yön")
def _(df):
    sr = destek_direnc_seviyeleri(df); g = geri_cekilme(df)
    return _d(l=_donus_boga(df) & (seviyeye_yakin(df, sr.destek) | (g == 1)), s=_donus_ayi(df) & (seviyeye_yakin(df, sr.direnc) | (g == -1)))


@kayit("1333.5", KT + "kartta yok → varsayılan: dönüş formasyonu (yutan/çekiç/pin) ile son onaylı pivot kırılımı aynı veya önceki barda; iki yön")
def _(df):
    s = son_pivotlar(df)
    fl = _donus_boga(df); fs = _donus_ayi(df)
    return _d(l=(fl | fl.shift(1, fill_value=False)) & kirilim(df, s.tepe1, 1), s=(fs | fs.shift(1, fill_value=False)) & kirilim(df, s.dip1, -1))


@kayit("1339.3", KT.replace("kart kısa zaman dilimi (testte 4h/1d); ", "") + "kartta yok → varsayılan: donus_123 (formasyon_bekleme=20); iki yön")
def _(df):
    d = donus_123(df)
    return _d(l=d == 1, s=d == -1)


@kayit("1339.5", "kartta yok → varsayılan: cift_tepe/cift_dip adet=2 ve 3, boyun kapanış kırılımı; iki yön")
def _(df):
    return _d(l=cift_dip(df).sinyal | cift_dip(df, adet=3).sinyal, s=cift_tepe(df).sinyal | cift_tepe(df, adet=3).sinyal)


@kayit("1347.5", "kartta yok → varsayılan: dik yükseliş = direk_n=10 barda >= direk_atr 4 ATR, hacim tepesi = önceki bar hacmi son 10 barın en yükseği, ilk düşüş mumu = close<open; yalnız short")
def _(df):
    a = _a(df).shift(1); n = V["direk_n"]
    dik = (df.close.shift(1) - df.close.shift(1 + n)) >= V["direk_atr"] * a
    ht = df.volume.shift(1) >= df.volume.shift(1).rolling(n).max()
    return _d(s=dik & ht & (df.close < df.open))


@kayit("1359.0", "kartta var: %61-%79 bölgesi (V['ote']); kartta yok → varsayılan: order_block (ob_bakis=10) ile fib_bolgesinde OTE kesişimi; iki yön")
def _(df):
    ob = order_block(df); fb = fib_bolgesinde(df, *V["ote"])
    return _d(l=_bolge_long(df, ob.boga_alt, ob.boga_ust) & (fb == 1), s=_bolge_short(df, ob.ayi_alt, ob.ayi_ust) & (fb == -1))


@kayit("1359.1", KT + "kartta var: aşırı uzama sınırı ATR'nin 1 katı, 1-3 mum içinde dönüş; kartta yok → varsayılan: swing=son onaylı pivot; iki yön")
def _(df):
    s = son_pivotlar(df); a = _a(df); sw = _sup(df, 1.0)
    dl = sahte_kirilim(df, s.dip1, -1, 3) & ((s.dip1.shift(1) - df.low.rolling(4).min()) <= 1.0 * a)
    ds = sahte_kirilim(df, s.tepe1, 1, 3) & ((df.high.rolling(4).max() - s.tepe1.shift(1)) <= 1.0 * a)
    return _d(l=(sw == 1) | dl, s=(sw == -1) | ds)


@kayit("1359.3", KT + "kartta yok → varsayılan: yuvarlak_sayi, sahte_kirilim (k=3): seviye yukarı aşılıp dönerse short, aşağı aşılıp dönerse long")
def _(df):
    yr = yuvarlak_sayi(df)
    return _d(l=sahte_kirilim(df, yr.alt, -1), s=sahte_kirilim(df, yr.ust, 1))


@kayit("1359.6", "kartta yok → varsayılan: eşit tepe (0.25 ATR) veya alçalan tepe dizisi (tepe1<tepe2<tepe3), likidite_supurme ile üstü aşıp içeride kapanış; yalnız short")
def _(df):
    s = son_pivotlar(df, k=3); e = esit_tepe_dip(df)
    havuz = (e.tepe | ((s.tepe1 < s.tepe2) & (s.tepe2 < s.tepe3))).shift(1, fill_value=False)
    return _d(s=havuz & (likidite_supurme(df) == -1))


@kayit("1360.0", "kartta var: BC=AB'nin %61.8-78.6'sı, CD=AB'nin 1.0 veya 1.27'si; %78.6 aşılırsa geçersiz (aralık üst sınırı); tolerans %8 (V); D onaylanınca; hedef/stop motor varsayılanı; iki yön")
def _(df):
    a = _abcd_ozel(df, 0.618, 0.786, (1.0, 1.27))
    return _d(l=a > 0, s=a < 0)


@kayit("1360.4", KT + "kartta yok → varsayılan: harmonik().abcd (C .382-.886, CD=AB, tolerans %8)")
def _(df):
    a = harmonik(df).abcd
    return _d(l=a > 0, s=a < 0)


@kayit("1362.1", "kartta yok → varsayılan: RSI(14) gizli uyumsuzluk son 20 bar içinde + BOS (bos(df)) + trend_yonu; iki yön")
def _(df):
    d = divergence(df, "rsi"); b = bos(df); tr = trend_yonu(df); w = V["formasyon_bekleme"]
    return _d(l=_son(d.gizli_boga, w) & (b == 1) & (tr == 1), s=_son(d.gizli_ayi, w) & (b == -1) & (tr == -1))


@kayit("1365.2", "kartta yok → varsayılan: 1170.2 ile aynı (sert düşüş 4 ATR, toparlanma <= %50, eski tepenin altında, dip kırılımı); yalnız short")
def _(df):
    return _d(s=_olu_kedi(df))


@kayit("1365.5", "kartta yok → varsayılan: ada = bir yönlü gap + <=20 bar sonra ters gap; yukarı ada → short, aşağı ada → long (BTC'de gap nadir)")
def _(df):
    b, a = _ada(df)
    return _d(l=b, s=a)


@kayit("1370.2", "kartta yok → varsayılan: sahte_kirilim (k=3, en yakın S/R); iki yön")
def _(df):
    return _d(l=sahte_kirilim(df, None, -1), s=sahte_kirilim(df, None, 1))


@kayit("1380.1", "kartta yok → varsayılan: aşırı uzama = son 20 barda Bollinger(20,2) üst bandı aşıldı; çift tepe onayı = cift_tepe().sinyal (ilk zayıflama mumu = onay barı); yalnız short")
def _(df):
    up = bollinger(df.close, V["bb_n"], V["bb_k"])[2]
    return _d(s=cift_tepe(df).sinyal & _son(df.high > up, V["formasyon_bekleme"]))


@kayit("1381.1", "kartta yok → varsayılan: RSI(14) veya MACD uyumsuzluğu son 20 bar içinde; tetik = dönüş mumu veya son pivot kırılımı; iki yön")
def _(df):
    dr = divergence(df, "rsi"); dm = divergence(df, "macd"); s = son_pivotlar(df); w = V["formasyon_bekleme"]
    bg = dr.boga | dm.boga; ay = dr.ayi | dm.ayi
    return _d(l=_son(bg, w) & (_donus_boga(df) | kirilim(df, s.tepe1, 1)), s=_son(ay, w) & (_donus_ayi(df) | kirilim(df, s.dip1, -1)))


@kayit("1383.0", "kartta var: alt fitil >= 2×gövde, sonraki mum fitilli mumun en yükseğinin üstünde kapanır, hedef 2R; stop 'fitil altı' yerine motor varsayılanı 2 ATR → hedef_atr=4.0; kartta yok → varsayılan: destek=destek_direnc_seviyeleri veya range alt kenarı (0.5 ATR); yalnız long")
def _(df):
    sr = destek_direnc_seviyeleri(df); alt_f = df[["open", "close"]].min(axis=1) - df.low
    m = (alt_f >= 2 * govde(df)) & (govde(df) > 0) & (seviyeye_yakin(df, sr.destek) | (range_kenari(df) == 1))
    return _d(l=m.shift(1, fill_value=False) & (df.close > df.high.shift(1)), hedef_atr=4.0)


@kayit("1383.2", "kartta yok → varsayılan: seviye=destek_direnc_seviyeleri veya EMA(ma_uzun=50) 0.5 ATR yakınında; hacim ortalamanın üstü = volume > SMA(hacim_n=20); iki yön")
def _(df):
    sr = destek_direnc_seviyeleri(df); e = ema(df.close, V["ma_uzun"]); h = df.volume > sma(df.volume, V["hacim_n"])
    return _d(l=boga_yutan(df) & h & (seviyeye_yakin(df, sr.destek) | seviyeye_yakin(df, e)), s=ayi_yutan(df) & h & (seviyeye_yakin(df, sr.direnc) | seviyeye_yakin(df, e)))


@kayit("1387.1", "kartta var: üst gölge >= 2×gövde (kayan_yildiz oran=2); kartta yok → varsayılan: önceki yükseliş=trend_yonu==1, direnç=destek_direnc_seviyeleri veya range üst kenarı 0.5 ATR; yalnız short")
def _(df):
    sr = destek_direnc_seviyeleri(df)
    return _d(s=kayan_yildiz(df) & (trend_yonu(df) == 1) & (seviyeye_yakin(df, sr.direnc) | (range_kenari(df) == -1)))


@kayit("1396.0", "kartta yok → varsayılan: birikim().spring/upthrust; düşük hacim = volume < SMA(hacim_n=20); spring → long, upthrust → short")
def _(df):
    b = birikim(df); dh = df.volume < sma(df.volume, V["hacim_n"])
    return _d(l=b.spring & dh, s=b.upthrust & dh)


@kayit("1396.6", "kartta yok → varsayılan: önceki yükseliş = range öncesi 50 barda artış (birikim_onceki_n), UT = birikim().upthrust; LPSY (dar gövde/düşük hacim) tanımı eklenmedi; yalnız short")
def _(df):
    n = V["range_n"]; m = V["birikim_onceki_n"]
    return _d(s=birikim(df).upthrust & (df.close.shift(n) > df.close.shift(n + m)))


@kayit("1399.0", "kartta var: B=0.618, D=0.786 örneği; kartta yok → varsayılan: harmonik() 5 desen, tolerans %8; iki yön")
def _(df):
    y = harmonik(df).sum(axis=1)
    return _d(l=y > 0, s=y < 0)


@kayit("1399.1", "kartta yok → varsayılan: harmonik() D onayı son 20 bar içinde + dönüş mumu (yutan/çekiç/pin); iki yön")
def _(df):
    y = harmonik(df).sum(axis=1); w = V["formasyon_bekleme"]
    return _d(l=_son(y > 0, w) & _donus_boga(df), s=_son(y < 0, w) & _donus_ayi(df))


@kayit("1399.2", "kartta var: CD/AB oranı 1.27 veya 1.618; kartta yok → varsayılan: C=AB'nin .382-.886'sı, tolerans %8 (V); iki yön")
def _(df):
    a = _abcd_ozel(df, 0.382, 0.886, (1.27, 1.618))
    return _d(l=a > 0, s=a < 0)


@kayit("1399.3", "kartta var: itki/düzeltme oranı 1.27 veya 1.618 (her itki önceki düzeltmenin uzantısı); kartta yok → varsayılan: zigzag p6..p1, tolerans %8, yükselen tepeler; 'son itki zayıflar' koşulu uygulanmadı; üçüncü tepede short, dipte long")
def _(df):
    def f(d):
        z = zigzag(d); tol = V["harmonik_tol"]
        c1 = (z.p5 - z.p4).abs(); d2 = (z.p3 - z.p4).abs(); c2 = (z.p3 - z.p2).abs(); d3 = (z.p1 - z.p2).abs()
        yk = lambda x: ((x - 1.27).abs() <= tol * 1.27) | ((x - 1.618).abs() <= tol * 1.618)
        yeni = (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1))
        return _f((z.yon == 1) & (z.p3 > z.p5) & (z.p1 > z.p3) & yk(d2 / c1) & yk(d3 / c2) & yeni)
    y = _yn(f(_ob._ayna(df)), f(df))
    return _d(l=y > 0, s=y < 0)


@kayit("1399.4", "kartta var: B uzantısı 1.13-1.618, D 0.886-1.13; kartta yok → varsayılan: X-A-B-C-D=zigzag p5..p1, b=AB/XA, d=AD/XA (harmonik tanımı), tolerans %8, C aralığı kısıtı yok; iki yön")
def _(df):
    def f(d):
        z = zigzag(d); tol = V["harmonik_tol"]
        xa = (z.p4 - z.p5).abs(); b = (z.p3 - z.p4).abs() / xa; dd = (z.p4 - z.p1).abs() / xa
        yeni = (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1))
        return _f((b >= 1.13 * (1 - tol)) & (b <= 1.618 * (1 + tol)) & (dd >= 0.886 * (1 - tol)) & (dd <= 1.13 * (1 + tol)) & yeni & (z.yon == -1))
    y = _yn(f(df), f(_ob._ayna(df)))
    return _d(l=y > 0, s=y < 0)


@kayit("1401.0", "kartta var: osilatör >80-90 / <10-20 → 80/20 (sto_ust/sto_alt); kartta yok → varsayılan: osilatör=stoch %K(14,3), üst TF=bir üst periyot trend_yonu (1d: haftalık, 4h: günlük); iki yön")
def _(df):
    k = stoch(df, V["sto_k"], V["sto_d"])[0]; uy = _ust_yon(df)
    return _d(l=(k < V["sto_alt"]) & (uy == 1), s=(k > V["sto_ust"]) & (uy == -1))


@kayit("1403.1", KT + "kartta yok → varsayılan: sahte_kirilim (k=3, en yakın S/R); iki yön")
def _(df):
    return _d(l=sahte_kirilim(df, None, -1), s=sahte_kirilim(df, None, 1))


@kayit("1406.3", "kartta yok → varsayılan: bas_omuz (omuz_tol=0.3), boyun kapanış kırılımı; yalnız short (tepe formasyonu)")
def _(df):
    return _d(s=bas_omuz(df).sinyal)


@kayit("1409.0", "kartta yok → varsayılan: bölge=arz_talep_bolgesi (dar baz 3 bar ≤1.5 ATR), 'taze' = bölgeye ilk dokunuş; iki yön")
def _(df):
    z = arz_talep_bolgesi(df)
    return _d(l=_ilk_dokunus(df, z.boga_alt, z.boga_ust), s=_ilk_dokunus(df, z.ayi_alt, z.ayi_ust))


@kayit("1409.2", "kartta yok → varsayılan: bölge=range_tespit sınırları, sahte_kirilim (k=3) + RSI(14) uyumsuzluğu son 60 bar (div_max_bar) içinde; iki yön")
def _(df):
    r = range_tespit(df); d = divergence(df, "rsi"); w = V["div_max_bar"]
    return _d(l=sahte_kirilim(df, r.alt, -1) & _son(d.boga, w), s=sahte_kirilim(df, r.ust, 1) & _son(d.ayi, w))


@kayit("1410.1", "kartta yok → varsayılan: likidite_supurme (pivot aşılıp içeride kapanış); iki yön")
def _(df):
    ls = likidite_supurme(df)
    return _d(l=ls == 1, s=ls == -1)


@kayit("1414.2", KT + "kartta yok → varsayılan: seviyeler = önceki gün H/L + yuvarlak sayılar, sahte_kirilim k=3; 'hacim onayı yok' = son 4 barda hacim_teyidi yok; iki yön")
def _(df):
    o = onceki_seviyeler(df, "D"); yr = yuvarlak_sayi(df); hy = ~_son(hacim_teyidi(df), V["sahte_k"] + 1)
    s = sahte_kirilim(df, o.yuksek, 1) | sahte_kirilim(df, yr.ust, 1); l = sahte_kirilim(df, o.dusuk, -1) | sahte_kirilim(df, yr.alt, -1)
    return _d(l=l & hy, s=s & hy)


@kayit("1416.1", "kartta yok → varsayılan: birikim aralığı=range_tespit, manipülasyon=sahte_kirilim (k=3), MSS=choch(df) son 20 bar içinde; iki yön")
def _(df):
    r = range_tespit(df); l, s = _po3(df, r.ust, r.alt)
    return _d(l=l, s=s)


@kayit("1416.3", "kartta yok → varsayılan: üst çerçeve seviyesi = üst TF (1d: haftalık, 4h: günlük) son onaylı pivot tepe/dip; seviyede sahte_kirilim (k=3) veya seviye yakınında CHoCH; yalnız üst TF trendiyle uyumlu yönde (trend_yonu)")
def _(df):
    hp = _htf(df, lambda h: son_pivotlar(h)); uy = _ust_yon(df); ch = choch(df)
    l = (sahte_kirilim(df, hp.dip1, -1) | ((ch == 1) & seviyeye_yakin(df, hp.dip1))) & (uy == 1)
    s = (sahte_kirilim(df, hp.tepe1, 1) | ((ch == -1) & seviyeye_yakin(df, hp.tepe1))) & (uy == -1)
    return _d(l=l, s=s)


@kayit("1416.4", "kartta var: hedef 2 veya 2.5 kat (2 kat alındı); kartta yok → varsayılan: son zigzag bacağının 2.0 uzantısına ulaşılmış (son 50 bar, birikim_onceki_n), sonra range_tespit kırılımı yönünde; iki yön")
def _(df):
    f = fib_seviyeleri(df); boy = f.uc - f.bas; u2 = f.bas + 2.0 * boy
    hit = ((f.yon == 1) & (df.high >= u2)) | ((f.yon == -1) & (df.low <= u2)); h = _son(hit, V["birikim_onceki_n"])
    u, d, _x, _y = _range_kir(df)
    return _d(l=u & h, s=d & h)


@kayit("1416.5", KT + "kartta yok → varsayılan: birikim bandı=üst TF (1d: haftalık, 4h: günlük) range_tespit sınırları, sahte_kirilim (k=3) + CHoCH son 20 bar içinde; iki yön")
def _(df):
    hr = _htf(df, range_tespit); l, s = _po3(df, hr.ust, hr.alt)
    return _d(l=l, s=s)


@kayit("1417.3", "kartta yok → varsayılan: kangaroo=pin_bar (fitil >= aralığın 2/3'ü), seviye=destek_direnc_seviyeleri 0.5 ATR; iki yön")
def _(df):
    sr = destek_direnc_seviyeleri(df); pb = pin_bar(df)
    return _d(l=(pb == 1) & seviyeye_yakin(df, sr.destek), s=(pb == -1) & seviyeye_yakin(df, sr.direnc))


@kayit("1419.0", "kartta yok → varsayılan: sapma mesafesi = yakin_atr 0.5 ATR (pip yerine), gün açılışı = UTC günün ilk bar açılışı, sapma = kapanış açılışın en az 0.5 ATR altında; yalnız long")
def _(df):
    acilis = df.open.groupby(df.index.floor("D")).transform("first")
    return _d(l=(acilis - df.close) >= V["yakin_atr"] * _a(df))


@kayit("1419.1", KT + "kartta yok → varsayılan: önceki gün H/L (onceki_seviyeler D), aynı barda aşıp içeride kapanış (süpürme); iki yön")
def _(df):
    o = onceki_seviyeler(df, "D")
    return _d(l=(df.low < o.dusuk) & (df.close > o.dusuk), s=(df.high > o.yuksek) & (df.close < o.yuksek))


@kayit("1419.4", KT + "kartta yok → varsayılan: dip-tepe-ilk dibi silen hareket = likidite_supurme()==+1 (son onaylı pivot dibin altına iğne, üstünde kapanış); tamamlanınca ters yön (yalnız long)")
def _(df):
    return _d(l=likidite_supurme(df) == 1)


@kayit("1421.0", "kartta yok → varsayılan: yapi_kirilimi CHoCH yönünde giriş (CHoCH sonrası giriş testi); iki yön")
def _(df):
    c = choch(df)
    return _d(l=c == 1, s=c == -1)


@kayit("1421.1", "kartta yok → varsayılan: fvg() bölgesi, red mumu=yutan/çekiç/pin, FVG yönünde (boğa FVG → long); bölge kapanışla ihlalde geçersiz; iki yön")
def _(df):
    f = fvg(df)
    return _d(l=bolgede(df, f.boga_alt, f.boga_ust) & _donus_boga(df), s=bolgede(df, f.ayi_alt, f.ayi_ust) & _donus_ayi(df))


@kayit("1421.2", "kartta yok → varsayılan: likidite_supurme (son onaylı pivot aşılıp kapanış içeride); fitil oranı/hacim ek filtresi uygulanmadı; iki yön")
def _(df):
    ls = likidite_supurme(df)
    return _d(l=ls == 1, s=ls == -1)


@kayit("1421.3", "kartta yok → varsayılan: bölge=itki_mumu öncesi son ters mum gövdesi, FVG şartı (itki barında low>high[t-2]), onay=yutan/çekiç/pin; iki yön")
def _(df):
    z = _son_ters(df, True)
    return _d(l=bolgede(df, z.boga_alt, z.boga_ust) & _donus_boga(df), s=bolgede(df, z.ayi_alt, z.ayi_ust) & _donus_ayi(df))


@kayit("1421.4", KT + "kartta yok → varsayılan: fvg() bölgesine dönüşte FVG yönünde giriş; stop/hedef motor varsayılanı")
def _(df):
    f = fvg(df)
    return _d(l=bolgede(df, f.boga_alt, f.boga_ust), s=bolgede(df, f.ayi_alt, f.ayi_ust))


@kayit("1424.0", "kartta var: son 200 mum; kartta yok → varsayılan: 'en yüksek hacimli mum' = son 200 barın hacim maksimumu, seviyeler H/L/C (200 bar geçerli), seviyeye yakın 0.5 ATR, reaksiyon = yön mumuyla seviye üstünde/altında kapanış; iki yön")
def _(df):
    hv = df.volume >= df.volume.rolling(200).max(); lg = pd.Series(False, index=df.index); sh = lg.copy()
    for c in ("high", "low", "close"):
        lv = df[c].where(hv).ffill(limit=199).shift(1); nr_ = seviyeye_yakin(df, lv)
        lg = lg | (nr_ & (df.close > lv) & (df.close > df.open)); sh = sh | (nr_ & (df.close < lv) & (df.close < df.open))
    return _d(l=lg, s=sh)


@kayit("1424.2", KT + "kartta yok → varsayılan: yüksek hacim=asiri_hacim, düşük hacim = volume < SMA(hacim_n=20), seviye = iklimaks barının dip/tepesi (20 bar geçerli), tutunma = seviye tarafında kapanış; trend devamı yönünde")
def _(df):
    ah = asiri_hacim(df); dh = df.volume < sma(df.volume, V["hacim_n"]); w = V["retest_bakis"]
    lb = df.low.where(ah & (df.close > df.open)).ffill(limit=w).shift(1); ls = df.high.where(ah & (df.close < df.open)).ffill(limit=w).shift(1)
    return _d(l=seviyeye_yakin(df, lb) & dh & (df.close > lb), s=seviyeye_yakin(df, ls) & dh & (df.close < ls))


@kayit("1433.3", "kartta yok → varsayılan: 1170.2 yapısı (sert düşüş 4 ATR, toparlanma <= %50, dip kırılımı) + toparlanma hacmi düşük = 20 bar ort. hacim önceki 20 bar ort.'dan küçük; yalnız short")
def _(df):
    return _d(s=_olu_kedi(df, True))


@kayit("1440.4", "kartta yok → varsayılan: cift_tepe/cift_dip sinyali + momentum zayıf = son 60 barda (div_max_bar) RSI uyumsuzluğu (ayı/boğa); iki yön")
def _(df):
    d = divergence(df, "rsi"); w = V["div_max_bar"]
    return _d(l=cift_dip(df).sinyal & _son(d.boga, w), s=cift_tepe(df).sinyal & _son(d.ayi, w))


@kayit("1449.2", "kartta yok → varsayılan: aşırı sapma = Bollinger(20,2) dışına iğne + asiri_hacim son 20 barda; onay = yapı kırılımı (bos/choch) ters yönde; iki yön")
def _(df):
    lo, _m, up = bollinger(df.close, V["bb_n"], V["bb_k"]); ah = asiri_hacim(df); yk = bos(df) + choch(df); w = V["formasyon_bekleme"]
    return _d(l=_son((df.low < lo) & ah, w) & (yk == 1), s=_son((df.high > up) & ah, w) & (yk == -1))


@kayit("1454.2", KT + "kartta var: 1-3 mum içinde geri kapanış (k=3); kartta yok → varsayılan: swing=son onaylı pivot; iki yön")
def _(df):
    s = son_pivotlar(df)
    return _d(l=sahte_kirilim(df, s.dip1, -1, 3), s=sahte_kirilim(df, s.tepe1, 1, 3))


@kayit("1465.4", "kartta yok → varsayılan: güçlü trend=guclu_trend (ADX>=25), aşırı bölge = RSI(14) 30/70; trendde aşırı bölgeye geri çekilmede trend yönünde giriş; iki yön")
def _(df):
    g = guclu_trend(df); r = rsi(df.close, V["rsi_n"])
    return _d(l=(g == 1) & (r < V["rsi_alt"]), s=(g == -1) & (r > V["rsi_ust"]))


@kayit("1466.1", KT + "kartta var: genişleme öncesi son 1-3 karşıt mum gövdesi; kartta yok → varsayılan: genişleme=itki_mumu, tepki=yön mumu; iki yön")
def _(df):
    z = _son_ters(df, False, 3)
    return _d(l=bolgede(df, z.boga_alt, z.boga_ust) & (df.close > df.open), s=bolgede(df, z.ayi_alt, z.ayi_ust) & (df.close < df.open))


@kayit("1466.2", "kartta yok → varsayılan: fvg() bölgesine dönüş (kenar veya orta nokta fark etmeksizin bölgeye değme), FVG yönünde")
def _(df):
    f = fvg(df)
    return _d(l=bolgede(df, f.boga_alt, f.boga_ust), s=bolgede(df, f.ayi_alt, f.ayi_ust))


@kayit("1473.0", "kartta yok → varsayılan: order_block (ob_bakis=10), tutunma = kapanış bölge dışına inmez; iki yön")
def _(df):
    ob = order_block(df)
    return _d(l=_bolge_long(df, ob.boga_alt, ob.boga_ust), s=_bolge_short(df, ob.ayi_alt, ob.ayi_ust))


@kayit("1473.1", "kartta yok → varsayılan: PDH/PDL ve PWH/PWL (onceki_seviyeler D,W), aynı barda aşıp içeride kapanış; iki yön")
def _(df):
    d = onceki_seviyeler(df, "D"); w = onceki_seviyeler(df, "W")
    l = ((df.low < d.dusuk) & (df.close > d.dusuk)) | ((df.low < w.dusuk) & (df.close > w.dusuk))
    s = ((df.high > d.yuksek) & (df.close < d.yuksek)) | ((df.high > w.yuksek) & (df.close < w.yuksek))
    return _d(l=l, s=s)


@kayit("1473.2", KT.replace("kart kısa zaman dilimi (testte 4h/1d); ", "") + "kartta yok → varsayılan: fvg() bölgesinde tepki = yön mumu (close>open / <open), FVG yönünde")
def _(df):
    f = fvg(df)
    return _d(l=bolgede(df, f.boga_alt, f.boga_ust) & (df.close > df.open), s=bolgede(df, f.ayi_alt, f.ayi_ust) & (df.close < df.open))


@kayit("1473.3", "kartta var: OTE 0.62-0.79 → V['ote']=(0.618,0.786); son zigzag bacağı, bacak yönünde")
def _(df):
    fb = fib_bolgesinde(df, *V["ote"])
    return _d(l=fb == 1, s=fb == -1)


@kayit("1480.3", "kartta yok → varsayılan: önceki trendin momentumu=guclu_trend (ADX>=25) bir önceki barda, doji(0.1) seviyede (destek_direnc_seviyeleri 0.5 ATR); yükselişten sonra dirençte short, düşüşten sonra destekte long")
def _(df):
    g = guclu_trend(df).shift(1); sr = destek_direnc_seviyeleri(df)
    return _d(l=doji(df) & (g == -1) & seviyeye_yakin(df, sr.destek), s=doji(df) & (g == 1) & seviyeye_yakin(df, sr.direnc))


@kayit("1280.2", "kartta yok → varsayılan: harmonik().abcd (C .382-.886, CD=AB, tolerans %8); D bölgesinde ters yön; iki yön")
def _(df):
    a = harmonik(df).abcd
    return _d(l=a > 0, s=a < 0)


# ----------------------------------------------------------------------------------------------- KODLANMADI
Z_ = "saat penceresi (Z)"
for _k, _n in {
    "1056.5": Z_, "1331.5": Z_, "1359.5": Z_, "1362.4": Z_, "1420.0": Z_, "1420.1": Z_, "1420.2": Z_,
    "1168.5": "vadeli verisi yok (F)", "1359.2": "çoklu varlık (M)",
    "1108.0": "tanımsız kavram: tam Elliott sayımı (5 dalga + 3 dalga düzeltme türleri)",
    "1206.4": "tanımsız kavram: tam Elliott sayımı",
    "1298.4": "tanımsız kavram: tam Elliott sayımı (kesilmiş 5. dalga; elliott() yalnız p1>p3 itkisini tanımlar)",
    "1317.2": "tanımsız kavram: tam Elliott sayımı (ABC düzeltme dalgası)",
    "1264.5": "tanımsız kavram: Gann (zaman-fiyat simetrisi)",
    "1180.4": "tanımsız kavram: haber/temel (kazanç sürprizi)",
    "1307.6": "tanımsız kavram: haber/temel (haber sonrası tepki)",
    "1327.5": "tanımsız kavram: bump-and-run (ortak tanım yok)",
    "1331.2": "tanımsız kavram: P&F (nokta-şekil) grafiği (ortak tanım yok)",
    "1350.1": "tanımsız kavram: P&F (nokta-şekil) sayımı; ayrıca giriş yok",
    "1350.5": "tanımsız kavram: P&F (nokta-şekil) grafiği (ortak tanım yok)",
    "1396.2": "tanımsız kavram: P&F (nokta-şekil) sayımı; ayrıca giriş yok (yalnız hedef)",
    "1303.2": "tanımsız kavram: LVN (hacim_profili yalnız poc/vah/val verir; düşük hacim bölgesi tanımı yok)",
    "1468.1": "tanımsız kavram: log-periyodik imza; ayrıca yalnız risk azaltma/kapanış tetikleyicisi (giriş yok)",
    "1026.0": GIRISYOK + " (seviye onayı filtresi)",
    "1048.5": GIRISYOK + " (yalnız hedef/çıkış)",
    "1053.0": GIRISYOK + " (örnekleme yöntemi)",
    "1061.1": GIRISYOK + " (yalnız Fibonacci uzantı hedefi)",
    "1077.1": GIRISYOK + " (yalnız hedef projeksiyonu)",
    "1079.0": GIRISYOK + " (dürtüsel/düzeltici etiketleme, giriş kuralı yok)",
    "1091.4": GIRISYOK + " (seviye kümelenmesi karşılaştırması)",
    "1109.1": GIRISYOK + " (sinyal filtresi karşılaştırması)",
    "1117.1": GIRISYOK + " (yalnız hedef/kısmi kapama)",
    "1125.1": GIRISYOK + " (evre sınıflandırması, eşik yok)",
    "1140.1": GIRISYOK + " (kırılım sonrası kalma süresi ölçümü)",
    "1144.3": GIRISYOK + " (tanım karşılaştırması)",
    "1158.5": GIRISYOK + " (yalnız çıkış zamanlaması)",
    "1163.0": GIRISYOK + " (giriş zamanlaması karşılaştırması)",
    "1164.1": GIRISYOK + " (yalnız trend yönü filtresi)",
    "1166.1": GIRISYOK + " (seviye yakınlığı başarı karşılaştırması)",
    "1172.5": GIRISYOK + " (tepki ölçümü)",
    "1197.4": GIRISYOK + " (ölçek tutarlılığı karşılaştırması)",
    "1216.3": GIRISYOK + " (yalnız hedef ölçümü)",
    "1219.0": GIRISYOK + " (yalnız ölçülü hareket hedefi)",
    "1255.1": GIRISYOK + " (range ilan koşulu, işlem kuralı yok)",
    "1264.3": GIRISYOK + " (Fibonacci zaman; yön ve giriş koşulu yok)",
    "1275.4": GIRISYOK + " (adım sayısı ek özellik)",
    "1280.0": GIRISYOK + " (yalnız üst TF yön filtresi)",
    "1280.1": GIRISYOK + " (faz etiketi, giriş koşulu yok)",
    "1287.0": GIRISYOK + " (bölge puanlaması)",
    "1287.1": GIRISYOK + " (seviyede kalma süresi ilişkisi ölçümü)",
    "1288.2": GIRISYOK + " (yalnız üst TF trend filtresi)",
    "1290.4": GIRISYOK + " (nicelleştirilmemiş kavram, eşik/giriş yok)",
    "1317.0": GIRISYOK + " (Elliott kural doğrulama filtresi)",
    "1348.4": GIRISYOK + " (yalnız üst TF uyum filtresi)",
    "1360.3": GIRISYOK + " (1-2-3 / ABCD karşılaştırması)",
    "1362.2": GIRISYOK + " (öncü gösterge iddiası ölçümü)",
    "1383.4": GIRISYOK + " (kartta açıkça yalnız filtre)",
    "1410.0": GIRISYOK + " (yalnız üst TF yön filtresi)",
    "1434.0": GIRISYOK + " (VSA okuma; yön ve giriş koşulu yok)",
    "1460.2": GIRISYOK + " (süre özelliği ölçümü)",
    "1480.2": GIRISYOK + " (gölge kümesi; işlem yönü belirsiz)",
}.items():
    K(_k, _n)
