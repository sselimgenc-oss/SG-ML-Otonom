"""B_2 kitap kartı stratejileri (B sınıfı: öznel TA kavramları yalnız ortak_b / ortak fonksiyonlarıyla)."""
import re
from ortak_b import *
from ortak_b import _ayna, _atr, _t, _bolge_izle, _iki_yon
STRATEJILER, KODLANMADI, NOT = {}, {}, {}
P = ""


def kayit(kid, nt):
    def d(f):
        f.__name__ = "s_" + re.sub(r"\W", "_", kid)
        STRATEJILER[kid] = f
        NOT[kid] = nt
        return f
    return d


def red(kid, neden):
    KODLANMADI[kid] = neden


def _f(x):
    return x.fillna(False).astype(bool)


def _o(lg=None, sg=None, lc=None, sc=None, stop_atr=None):
    d = {}
    if lg is not None: d["long_giris"] = _f(lg)
    if sg is not None: d["short_giris"] = _f(sg)
    if lc is not None: d["long_cikis"] = _f(lc)
    if sc is not None: d["short_cikis"] = _f(sc)
    if stop_atr is not None: d["stop_atr"] = stop_atr
    return d


def _sabit(sig, deger):
    """Girişin olduğu barda bilinen seviyeyi sonraki barlara taşır (yalnız geçmişe doğru)."""
    return deger.where(_f(sig)).ffill()


def _stop_l(df, giris, lvl): return df.close < _sabit(giris, lvl)
def _stop_s(df, giris, lvl): return df.close > _sabit(giris, lvl)
def _hed_l(df, giris, lvl): return df.high >= _sabit(giris, lvl)
def _hed_s(df, giris, lvl): return df.low <= _sabit(giris, lvl)


def _yak(df, seviye): return _f(seviyeye_yakin(df, seviye))


def _don_mumu(df):
    """Dönüş mumu (kartta tanım yok): boğa = boğa yutan | çekiç; ayı = ayı yutan | kayan yıldız (ortak.py)."""
    return _f(boga_yutan(df) | cekic(df)), _f(ayi_yutan(df) | kayan_yildiz(df))


def _ust(df):
    """Bir üst periyot: 1d veride haftalık, gün içinde günlük (rehber kural 11)."""
    dt = pd.Series(df.index[:50]).diff().median()
    return "W" if dt >= pd.Timedelta("20h") else "D"


def _sdf(df, s):
    """Bir seriyi (RSI, MACD) fiyat gibi kullanıp ortak_b çizgi fonksiyonlarına verir."""
    return pd.DataFrame({"open": s, "high": s, "low": s, "close": s, "volume": df.volume})


def _osc_tc(df, s):
    p = _sdf(df, s); tc = trend_cizgisi(p)
    L = (tc.ust_egim < 0) & kirilim(p, tc.ust, 1, tc.ust_egim)
    S = (tc.alt_egim > 0) & kirilim(p, tc.alt, -1, tc.alt_egim)
    return _f(L), _f(S)


def _tc3(df):
    """trend_cizgisi + üçüncü dokunuş: bir önceki pivot da çizgiye yakın_atr içinde (yükselen/düşen çizgi için ok_alt/ok_ust)."""
    s = son_pivotlar(df, k=3); tc = trend_cizgisi(df); tol = V["yakin_atr"] * _atr(df)
    ok_a = (s.dip3 - (s.dip1 + tc.alt_egim * (s.dip3_i - s.dip1_i))).abs() <= tol
    ok_u = (s.tepe3 - (s.tepe1 + tc.ust_egim * (s.tepe3_i - s.tepe1_i))).abs() <= tol
    return tc, ok_a, ok_u


def _rt_sr(df, yon):
    """S/R kırılımı sonrası retest; (sinyal, kırılan seviye)."""
    sr = destek_direnc_seviyeleri(df); sev = sr.direnc if yon == 1 else sr.destek
    ks = sev.shift(1).where(kirilim(df, sev, yon)).ffill(limit=V["retest_bakis"])
    return _f(retest(df, sev, yon)), ks


def _rt_ev(df, ev, lvl, yon):
    """Olay (kırılım) sonrası seviyeye geri dönüş: seviye olay barında alınır, olay barı hariç."""
    tol = V["yakin_atr"] * _atr(df)
    L = lvl.where(_f(ev)).ffill(limit=V["retest_bakis"]).shift(1)
    if yon == 1: return _f((df.low <= L + tol) & (df.close > L))
    return _f((df.high >= L - tol) & (df.close < L))


def _cizgi_rt(df, line, egim, yon):
    """Eğimli çizginin kapanışla kırılması, sonra çizgiye geri dönüş ve kırılım tarafında kapanış."""
    kir = _f(kirilim(df, line, yon, egim)); tol = V["yakin_atr"] * _atr(df)
    rec = kir.astype(float).shift(1).rolling(V["retest_bakis"]).max() > 0
    if yon == 1: return _f(rec & (df.low <= line + tol) & (df.close > line) & ~kir)
    return _f(rec & (df.high >= line - tol) & (df.close < line) & ~kir)


def _sahte_ev(df, ev, lvl, yon, k=None):
    """ev (kırılım olayı) sonrası en geç k barda kapanışla seviyenin geri alınması (yon = kırılım yönü)."""
    ks = lvl.where(_f(ev)).ffill(limit=k or V["sahte_k"])
    if yon == 1: return _f((df.close < ks) & (df.close.shift(1) >= ks))
    return _f((df.close > ks) & (df.close.shift(1) <= ks))


def _sahte_sr(df, yon, k=None):
    """S/R sahte kırılımı (yon=+1: yukarı kırılım başarısız -> ayı). Dönüş: sinyal, kırılım ucu (stop seviyesi)."""
    sr = destek_direnc_seviyeleri(df); sev = sr.direnc if yon == 1 else sr.destek
    kk = k or V["sahte_k"]
    sig = _f(sahte_kirilim(df, sev, yon, kk))
    uc = df.high.rolling(kk + 1).max() if yon == 1 else df.low.rolling(kk + 1).min()
    return sig, uc


def _teyit(df, sev, yon, k, egim=None):
    """Kırılım k bar önce oldu ve sonraki k barın kapanışı kırılan seviyenin kırılım tarafında."""
    kir = _f(kirilim(df, sev, yon, egim)); lvl = sev.shift(1).where(kir).shift(k)
    ok = kir.shift(k, fill_value=False)
    for j in range(k):
        ok = ok & ((df.close.shift(j) > lvl) if yon == 1 else (df.close.shift(j) < lvl))
    return _f(ok)


def _sira(a, b, k):
    """b olayı, öncesindeki k barda (b barı hariç) a olayı varken."""
    return _f(b) & (_f(a).astype(float).shift(1).rolling(k).max() > 0)


def _ilk_sonra(df, E, tetik, k):
    """E olayından sonra k bar içindeki İLK tetik."""
    E = _f(E); tetik = _f(tetik)
    grp = E.astype(int).cumsum(); yas = _t(df) - _t(df).where(E).ffill()
    sayi = tetik.astype(int).groupby(grp).cumsum()
    return _f(tetik & (sayi == 1) & (yas >= 1) & (yas <= k))


def _ilk(x):
    x = _f(x); return x & ~x.shift(1, fill_value=False)


def _fib(df, alt, ust, trend=False, mum=False):
    fb = fib_bolgesinde(df, alt, ust); lg = fb == 1; sg = fb == -1
    if trend:
        tr = trend_yonu(df); lg = lg & (tr == 1); sg = sg & (tr == -1)
    if mum:
        bu, ay = _don_mumu(df); lg = lg & bu; sg = sg & ay
    return _f(lg), _f(sg)


def _simetri(df, f):
    """f(d) -> (boğa sinyal, stop seviyesi|None). Ayı tarafı fiyat aynasında hesaplanır."""
    sl, stl = f(df); ss, sts = f(_ayna(df)); lg, sg = _f(sl), _f(ss)
    if stl is None: return _o(lg, sg)
    return _o(lg, sg, df.close < _sabit(lg, stl), df.close > _sabit(sg, -sts), stop_atr=50.0)


def _bilesik(df, uz, ks, hedef_cikis=True):
    """Formasyon listeleri (sinyal, hedef kolonlu): long = uz, short = ks. Hedef: fiyat seviyesi çıkışı."""
    nan = pd.Series(np.nan, index=df.index); F = pd.Series(False, index=df.index)
    lg, sg, hl, hs = F, F, nan, nan
    for o in uz: lg = lg | _f(o.sinyal); hl = hl.combine_first(o.hedef.where(_f(o.sinyal)))
    for o in ks: sg = sg | _f(o.sinyal); hs = hs.combine_first(o.hedef.where(_f(o.sinyal)))
    return lg, sg, df.high >= hl.ffill(), df.low <= hs.ffill()


def _div_kir(df, osc, hacim=False):
    dv = divergence(df, osc); s = son_pivotlar(df); b = V["formasyon_bekleme"]
    sg = kirilim(df, s.dip1.where(dv.ayi).ffill(limit=b), -1)
    lg = kirilim(df, s.tepe1.where(dv.boga).ffill(limit=b), 1)
    if hacim: lg = lg & asiri_hacim(df); sg = sg & asiri_hacim(df)
    return _f(lg), _f(sg)


def _uc_drive(d):
    z = zigzag(d); yeni = (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1))
    return _f((z.yon == -1) & yeni & (z.p1 < z.p3) & (z.p3 < z.p5) & (z.p2 < z.p4)), None


def _kanal_egim(df, k):
    tc = trend_cizgisi(df)
    return pd.Series(np.where(k.yon == 1, tc.alt_egim, np.where(k.yon == -1, tc.ust_egim, np.nan)), index=df.index)


def _avwap(df, ai):
    tp = (df.high + df.low + df.close) / 3; pv = (tp * df.volume).cumsum().to_numpy(); v = df.volume.cumsum().to_numpy()
    a = ai.fillna(-1).astype(int).to_numpy(); j = np.maximum(a - 1, 0)
    pv0 = np.where(a > 0, pv[j], 0.0); v0 = np.where(a > 0, v[j], 0.0)
    with np.errstate(all="ignore"):
        out = np.where(a >= 0, (pv - pv0) / (v - v0), np.nan)
    return pd.Series(out, index=df.index)


# ======================================================================= a-kartlar
@kayit("a-kartlar#277.0", "fib_bolgesinde(0.5,0.618) bacak yönünde VE trend_yonu aynı yönde (kartta 'trend yönünde' tanımsız -> trend_yonu); 'güçlü hareket' tanımı yok -> son zigzag bacağı; limit emir -> sinyal sonrası açılış girişi; stop: kapanış %78,6 seviyesinin ötesinde (stop_atr=50, çıkış fiyatla)")
def _(df):
    fb = fib_bolgesinde(df, 0.5, 0.618); f = fib_seviyeleri(df); tr = trend_yonu(df)
    lg = (fb == 1) & (tr == 1); sg = (fb == -1) & (tr == -1)
    return _o(lg, sg, _stop_l(df, lg, f.g786), _stop_s(df, sg, f.g786), stop_atr=50.0)


red("a-kartlar#277.2", "saat penceresi (Z)")


@kayit("a-kartlar#278.0", "MACD(12,26,9) çizgisinde trend_cizgisi (pivot_n=5 varsayılan); düşen çizgi (alçalan tepe) yukarı kırılım=long, yükselen dip çizgisi aşağı kırılım=short; MACD serisi fiyat yerine _sdf ile verildi")
def _(df):
    L, S = _osc_tc(df, macd(df.close, *V["macd"])[0])
    return _o(L, S)


red("a-kartlar#280.4", "vadeli verisi yok (F)")


@kayit("a-kartlar#281.0", "S/R kırılımı sonrası retest (varsayılan 20 bar, 0.5 ATR) + retest mumu yönde kapanır (close>open / close<open); stop: kırılan seviyenin diğer tarafı (kapanış, stop_atr=50)")
def _(df):
    rl, kl = _rt_sr(df, 1); rs, ks = _rt_sr(df, -1)
    lg = rl & (df.close > df.open); sg = rs & (df.close < df.open)
    return _o(lg, sg, _stop_l(df, lg, kl), _stop_s(df, sg, ks), stop_atr=50.0)


@kayit("a-kartlar#281.2", "sahte_kirilim (k=3 varsayılan): yukarı kırılım geri alınırsa short, aşağı kırılım geri alınırsa long ('iptal veya ters yöne girilir' -> ters yön); kartta stop yok -> motor varsayılanı")
def _(df):
    return _o(_sahte_sr(df, -1)[0], _sahte_sr(df, 1)[0])


@kayit("a-kartlar#283.3", "kırılım (S/R, kapanışla) + sonraki 1 mumun kapanışı seviyenin kırılım tarafında; iki yön simetrik (kartta yön yok)")
def _(df):
    sr = destek_direnc_seviyeleri(df)
    return _o(_teyit(df, sr.direnc, 1, 1), _teyit(df, sr.destek, -1, 1))


@kayit("a-kartlar#283.5", "likidite_supurme (son pivot dip/tepe süpürülüp içeride kapanış): +1 long, -1 short (ters yönde getiri); kart kısa zaman dilimi")
def _(df):
    s = likidite_supurme(df)
    return _o(s == 1, s == -1)


@kayit("a-kartlar#287.0", "rol değişimi: retest(+1) long (kırılan direnç destek), retest(-1) short; kutu genişliği ATR (yakin_atr=0.5 varsayılan); kart kısa zaman dilimi olabilir")
def _(df):
    return _o(retest(df, None, 1), retest(df, None, -1))


@kayit("a-kartlar#287.1", "üst TF (_ust: 1d veride haftalık) S/R seviyesine yakınlık + mum formasyonu (boğa/ayı yutan | çekiç/kayan yıldız) aynı bölgede; çakışma yoksa sinyal yok; skor yerine bu birleşik koşul")
def _(df):
    h = htf_uygula(df, _ust(df), destek_direnc_seviyeleri); bu, ay = _don_mumu(df)
    return _o(bu & _yak(df, h.destek), ay & _yak(df, h.direnc))


@kayit("a-kartlar#287.2", "kanal(df): alt sınıra yakın long, üst sınıra yakın short (yakin_atr=0.5); kama(df).kirilim: yukarı=long, aşağı=short; kanal çizgileri pivot tabanlı (kartta regresyon, ortak_b'de pivot kanalı var)")
def _(df):
    k = kanal(df); km = kama(df)
    lg = ((k.yon != 0) & _yak(df, k.alt)) | (km.kirilim == 1)
    sg = ((k.yon != 0) & _yak(df, k.ust)) | (km.kirilim == -1)
    return _o(lg, sg)


@kayit("a-kartlar#287.4", "günlük seviye = htf_uygula(df,'D',S/R); pin_bar seviyede (alt fitil+destek long, üst fitil+direnç short); stop: kapanış seviyenin ötesinde; hedef: son salınım (son_pivotlar tepe1/dip1); kart kısa zaman dilimi (5m)")
def _(df):
    h = htf_uygula(df, "D", destek_direnc_seviyeleri); pb = pin_bar(df); s = son_pivotlar(df)
    lg = (pb == 1) & _yak(df, h.destek); sg = (pb == -1) & _yak(df, h.direnc)
    return _o(lg, sg, _stop_l(df, lg, h.destek) | _hed_l(df, lg, s.tepe1), _stop_s(df, sg, h.direnc) | _hed_s(df, sg, s.dip1), stop_atr=50.0)


@kayit("a-kartlar#288.0", "yalnız long (yükseliş bacağı): fib_bolgesinde(V['ote']=0.618-0.786); gövde bazlı fib kartta var ama ortak_b iğne(pivot) tabanlı -> standart; stop kartta 'geri çekilmenin altı' -> bacak başı (bas) altı kapanış; hedef 1.272 uzantı (kartta 1.0 ve 1.27, ikincisi alındı)")
def _(df):
    fb = fib_bolgesinde(df, *V["ote"]); f = fib_seviyeleri(df); lg = fb == 1
    return _o(lg, None, _stop_l(df, lg, f.bas) | _hed_l(df, lg, f.u1272), None, stop_atr=50.0)


red("a-kartlar#288.1", "saat penceresi (Z)")
red("a-kartlar#288.4", "saat penceresi (Z)")
red("a-kartlar#288.6", "saat penceresi (Z)")


@kayit("a-kartlar#289.3", "'vektör' = zigzag bacağı; 3 ardışık aşağı itki-geri çekilme (p1<p3<p5 dipleri ve p2<p4 tepeleri) tamamlanınca long, yükseliş yönünde aynısı short; min dalga boyu/ATR eşiği kartta yok (kendi tanım istenmiş) -> yalnız zigzag sırası; son dip onaylandığında (pivot_n gecikmeli) giriş")
def _(df):
    return _simetri(df, _uc_drive)


@kayit("a-kartlar#296.0", "trend_yonu yönünde pin_bar; seviye = S/R (destek/direnç) VEYA EMA(ma_kisa=20)/EMA(ma_uzun=50) VEYA fib 0.382-0.618 bölgesi (kartta EMA periyodu/fib oranı yok -> V), yakin_atr=0.5; stop: kuyruk ucu ötesi kapanış")
def _(df):
    tr = trend_yonu(df); pb = pin_bar(df); sr = destek_direnc_seviyeleri(df)
    e1 = ema(df.close, V["ma_kisa"]); e2 = ema(df.close, V["ma_uzun"]); fb = fib_bolgesinde(df, 0.382, 0.618)
    lg = (pb == 1) & (tr == 1) & (_yak(df, sr.destek) | _yak(df, e1) | _yak(df, e2) | (fb == 1))
    sg = (pb == -1) & (tr == -1) & (_yak(df, sr.direnc) | _yak(df, e1) | _yak(df, e2) | (fb == -1))
    return _o(lg, sg, _stop_l(df, lg, df.low), _stop_s(df, sg, df.high), stop_atr=50.0)


@kayit("a-kartlar#296.3", "esit_tepe_dip (esit_tol_atr=0.25 varsayılan): eşit tepelerin üstü kırılırsa long, eşit diplerin altı kırılırsa short (trend devamı, kapanışla kırılım)")
def _(df):
    s = son_pivotlar(df); e = esit_tepe_dip(df)
    return _o(kirilim(df, np.maximum(s.tepe1, s.tepe2).where(e.tepe), 1), kirilim(df, np.minimum(s.dip1, s.dip2).where(e.dip), -1))


@kayit("a-kartlar#298.1", "trend yönünde kırılım = N-bar Donchian (kanal_n=20) kırılımı, son retest_bakis=20 bar içinde; sonra SMA(50) değip (low<=SMA50) üstünde kapanış; stop: son pivot dip/tepe (kapanış); iki yön simetrik")
def _(df):
    up, dn = donchian(df, V["kanal_n"]); sm = sma(df.close, 50); s = son_pivotlar(df); b = V["retest_bakis"]
    ku = ((df.close > up) & (df.close.shift(1) <= up.shift(1))).astype(float).shift(1).rolling(b).max() > 0
    kd = ((df.close < dn) & (df.close.shift(1) >= dn.shift(1))).astype(float).shift(1).rolling(b).max() > 0
    lg = ku & (df.low <= sm) & (df.close > sm); sg = kd & (df.high >= sm) & (df.close < sm)
    return _o(lg, sg, _stop_l(df, lg, s.dip1), _stop_s(df, sg, s.tepe1), stop_atr=50.0)


def _123_fib(d):
    """1-2-3 (ayı): tepe(1)=p3, dip(2)=p2, daha düşük tepe(3)=p1; 3. nokta 1-2 bacağının %23.6-%61.8'ini geri almış; sinyal = kapanışın dip(2) altına inmesi."""
    z = zigzag(d); retr = (z.p1 - z.p2) / (z.p3 - z.p2); b = V["formasyon_bekleme"]
    kur = (z.yon == 1) & (z.p1 < z.p3) & (retr >= 0.236) & (retr <= 0.618)
    sev = z.p2.where(kur).ffill(limit=b)
    hed = (z.p2 - V["fib_uzanti"][1] * (z.p3 - z.p2)).where(kur).ffill(limit=b)
    return _f(kirilim(d, sev, -1)), z.p1.where(kur).ffill(limit=b), hed


def _s123(df):
    ss, sts, hs = _123_fib(df); sl, stl, hl = _123_fib(_ayna(df))
    lg, sg = sl, ss   # aynada ayı = gerçekte boğa
    return _o(lg, sg, (df.close < _sabit(lg, -stl)) | (df.high >= _sabit(lg, -hl)), (df.close > _sabit(sg, sts)) | (df.low <= _sabit(sg, hs)), stop_atr=50.0)


_N123 = "donus_123 + 3. nokta 1-2 bacağının %23.6-%61.8 geri çekilme bandında (kart: 23.6/38.2/50/61.8); giriş: dip(2) kırılımı; stop: 3. noktanın ötesi (kapanış); hedef: ilk hedef 161.8 (V fib_uzanti[1]) 1-2 bacağı kırılım seviyesinden uzatılır (261.8/423.6 ve kısmi kâr yok)"


@kayit("a-kartlar#299.0", _N123)
def _(df):
    return _s123(df)


@kayit("a-kartlar#299.2", "ucgen(df).kirilim ve donus_123 aynı yönde, formasyon_bekleme=20 bar içinde ikisi de gerçekleşince (ikincisinin olduğu barda) giriş")
def _(df):
    b = V["formasyon_bekleme"]; u = ucgen(df).kirilim; d = donus_123(df)
    rec = lambda x: x.astype(float).rolling(b).max() > 0
    cl = ((u == 1) | (d == 1)) & rec(u == 1) & rec(d == 1); cs = ((u == -1) | (d == -1)) & rec(u == -1) & rec(d == -1)
    return _o(_ilk(cl), _ilk(cs))


@kayit("a-kartlar#299.4", "giriş = donus_123 sinyali (100 seviyesi = 2. nokta kırılımı); 'limit dolmazsa iptal' -> sinyal sonrası tek açılış girişi, kovalama yok; fib/stop kartta yok")
def _(df):
    d = donus_123(df)
    return _o(d == 1, d == -1)


@kayit("a-kartlar#299.5", _N123 + "; kart kısa zaman dilimi (1m-5m)")
def _(df):
    return _s123(df)


@kayit("a-kartlar#300.1", "yalnız long: range_tespit kutusu (n=20, 5 ATR, ADX<25 varsayılan) üstünün kapanışla aşılması; stop kutu altı (kapanış)")
def _(df):
    r = range_tespit(df); lg = r.aktif & (df.close > r.ust)
    return _o(lg, None, _stop_l(df, lg, r.alt), None, stop_atr=50.0)


@kayit("a-kartlar#300.3", "yalnız long: zigzag (yon=-1): son dip (p1) çöküş dibinden (p3) yüksek ('başarısız ikinci düşüş'), çöküş bacağı (p4->p3) >= direk_atr=4 ATR ('belirgin çöküş' kartta sayı yok -> V), giriş: ara tepe (p2) kapanışla kırılımı; stop: ikinci dip (p1) altı")
def _(df):
    z = zigzag(df); a = _atr(df); b = V["formasyon_bekleme"]
    kur = (z.yon == -1) & (z.p1 > z.p3) & ((z.p4 - z.p3) >= V["direk_atr"] * a)
    lg = kirilim(df, z.p2.where(kur).ffill(limit=b), 1)
    return _o(lg, None, _stop_l(df, lg, z.p1.where(kur).ffill(limit=b)), None, stop_atr=50.0)


red("a-kartlar#300.7", "saat penceresi (Z)")


@kayit("a-kartlar#301.0", "momentum = close.diff(7) (kart: 4h/1g için periyot 7); divergence: bearish ayrışmada son dip (dip1) aşağı kırılınca short, bullish ayrışmada son tepe yukarı kırılınca long; kırılım ayrışmadan sonra formasyon_bekleme=20 bar içinde")
def _(df):
    lg, sg = _div_kir(df, df.close.diff(7)); return _o(lg, sg)


@kayit("a-kartlar#301.5", "301.0 mantığı + asiri_hacim (1.5x, 20 bar) onayı; momentum periyodu 5 (kartta 15m/30m için 5 deniyor, 5m için ayrı değer yok); kart kısa zaman dilimi")
def _(df):
    lg, sg = _div_kir(df, df.close.diff(5), hacim=True); return _o(lg, sg)


red("a-kartlar#302.5", "filtre: giriş yok (yalnız çıkış kuralı)")


@kayit("a-kartlar#303.3", "ortalama = SMA(ma_kisa=20), aşırı uzaklık = atr_kat(2.0)*ATR (kartta sayı yok -> V); kapanış ortalamanın 2 ATR altında long / üstünde short; ortalamaya dönünce çıkış (kapanış SMA'yı geçince); kart 15m-1h")
def _(df):
    sm = sma(df.close, V["ma_kisa"]); u = V["atr_kat"] * _atr(df)
    lg = df.close < sm - u; sg = df.close > sm + u
    return _o(lg, sg, df.close >= sm, df.close <= sm)


red("a-kartlar#305.2", "filtre: giriş yok")


@kayit("a-kartlar#307.0", "RSI(14) serisinde trend_cizgisi: düşen çizgi yukarı kırılım=long, yükselen çizgi aşağı kırılım=short (RSI fiyat gibi _sdf ile)")
def _(df):
    L, S = _osc_tc(df, rsi(df.close, V["rsi_n"])); return _o(L, S)


@kayit("a-kartlar#307.4", "RSI(14) 50'yi yukarı kesince rejim=+1 (aşağı kesince -1) sonraki ilk kesişime kadar; giriş: rejim yönünde geri_cekilme(df) (EMA20/50 geri çekilmesi, kartta tanım yok)")
def _(df):
    r = rsi(df.close, V["rsi_n"]); up = yukari_kesti(r, 50); dn = asagi_kesti(r, 50)
    st = pd.Series(np.where(up, 1, np.where(dn, -1, np.nan)), index=df.index).ffill(); gc = geri_cekilme(df)
    return _o((st == 1) & (gc == 1), (st == -1) & (gc == -1))


@kayit("a-kartlar#308.4", "kısa sıkışma = range_tespit n=20 (kart: 5-7 hafta yerine yarısı ~17-25 gün; V range_n=20); kutu kırılımı iki yön (kartta yön yok): aktif & close>ust long, close<alt short")
def _(df):
    r = range_tespit(df, V["range_n"]); return _o(r.aktif & (df.close > r.ust), r.aktif & (df.close < r.alt))


red("a-kartlar#308.6", "filtre: giriş yok")


@kayit("a-kartlar#310.0", "cift_dip(df).sinyal long, cift_tepe(df).sinyal short (boyun çizgisi kapanışla kırılınca; ikinci bacak eşitlik toleransı V cift_tol_atr=0.5 ATR, kartta 'daha alçak/yüksek ikinci bacak' ama tolerans tanımı yok)")
def _(df):
    return _o(cift_dip(df).sinyal, cift_tepe(df).sinyal)


@kayit("a-kartlar#310.3", "ikinci bacak = önceki onaylı pivot dip/tepeye yakın_atr içinde pin_bar (alt fitil long, üst fitil short); bir sonraki mum yönde kapanır (close>open / close<open) -> giriş; stop fitil ucu ötesi (kapanış)")
def _(df):
    s = son_pivotlar(df); pb = pin_bar(df)
    pl = (pb == 1) & _yak(df, s.dip1.shift(1)); ps = (pb == -1) & _yak(df, s.tepe1.shift(1))
    lg = pl.shift(1, fill_value=False) & (df.close > df.open); sg = ps.shift(1, fill_value=False) & (df.close < df.open)
    return _o(lg, sg, _stop_l(df, lg, df.low.shift(1)), _stop_s(df, sg, df.high.shift(1)), stop_atr=50.0)


@kayit("a-kartlar#310.5", "sahte_kirilim (k=3): yukarı kırılım geri alınırsa short, aşağı kırılım geri alınırsa long (stop kümesi varsayımı = seviye ötesi iğne); kart kısa zaman dilimi")
def _(df):
    return _o(_sahte_sr(df, -1)[0], _sahte_sr(df, 1)[0])


@kayit("a-kartlar#310.6", "310.0 ile aynı (cift_dip/cift_tepe boyun kırılımı); kart kısa zaman dilimi (1m-5m)")
def _(df):
    return _o(cift_dip(df).sinyal, cift_tepe(df).sinyal)


@kayit("a-kartlar#314.0", "harmonik gartley|kelebek (V tolerans %8) D noktası onaylandıktan sonra formasyon_bekleme=20 bar içinde yerel trend_cizgisi kırılımı: boğa D'de düşen çizgi yukarı kırılırsa long, ayı D'de yükselen çizgi aşağı kırılırsa short; stop: desen D noktası ötesi (kapanış)")
def _(df):
    h = harmonik(df); z = zigzag(df); b = V["formasyon_bekleme"]
    bo = (h.gartley == 1) | (h.kelebek == 1); ay = (h.gartley == -1) | (h.kelebek == -1); tc = trend_cizgisi(df)
    rb = bo.astype(float).rolling(b).max() > 0; ra = ay.astype(float).rolling(b).max() > 0
    lg = rb & (tc.ust_egim < 0) & kirilim(df, tc.ust, 1, tc.ust_egim); sg = ra & (tc.alt_egim > 0) & kirilim(df, tc.alt, -1, tc.alt_egim)
    return _o(lg, sg, _stop_l(df, lg, z.p1.where(bo).ffill()), _stop_s(df, sg, z.p1.where(ay).ffill()), stop_atr=50.0)


@kayit("a-kartlar#315.2", "gizli RSI(14) sapması: gizli_boga + trend_yonu==1 long, gizli_ayi + trend_yonu==-1 short (trend tanımı kartta yok -> trend_yonu); 'geri çekilme sonrası' = gizli sapmanın onaylandığı bar")
def _(df):
    dv = divergence(df, "rsi"); tr = trend_yonu(df)
    return _o(dv.gizli_boga & (tr == 1), dv.gizli_ayi & (tr == -1))


@kayit("a-kartlar#318.1", "yalnız long: bosluk(df)==1 (yukarı gap) ve trend başında (trend_yonu==1 ve son formasyon_bekleme=20 barda trend_yonu<=0 vardı); yarı pozisyon/ekleme desteklenmiyor, tek giriş")
def _(df):
    tr = trend_yonu(df); yeni = ((tr == 1) & (tr.shift(1) <= 0)).astype(float).rolling(V["formasyon_bekleme"]).max() > 0
    return _o((bosluk(df) == 1) & (tr == 1) & yeni)


red("a-kartlar#319.1", "saat penceresi (Z)")
red("a-kartlar#319.4", "saat penceresi (Z)")


def _ikinci(df, yon):
    sr = destek_direnc_seviyeleri(df); sev = sr.direnc if yon == 1 else sr.destek
    ks = sev.shift(1).where(kirilim(df, sev, yon)).ffill(limit=V["sahte_k"])
    bof = _f(sahte_kirilim(df, sev, yon))
    return _f(kirilim(df, ks.where(bof).ffill(limit=V["formasyon_bekleme"]), yon))


@kayit("a-kartlar#319.5", "yalnız long (kısa BOF stop olunca ters yön): yukarı kırılım sahte_kirilim ile geri alındıktan sonra formasyon_bekleme=20 bar içinde fiyat kopuş seviyesinin tekrar üstüne kapanırsa long; kısa BOF girişi kodlanmadı (kart yalnız flip girişini anlatıyor); kart kısa zaman dilimi")
def _(df):
    return _o(_ikinci(df, 1))


@kayit("a-kartlar#323.1", "RSI(14) trend_cizgisi kırılımı (307.0 ile aynı) + fiyat yapısı doğrulaması: yapi_kirilimi(df).yon aynı yönde (boğa için +1) (kartta 'fiyat yapısı ile doğrula' tanımsız -> BOS/CHoCH yönü)")
def _(df):
    L, S = _osc_tc(df, rsi(df.close, V["rsi_n"])); y = yapi_kirilimi(df).yon
    return _o(L & (y == 1), S & (y == -1))


@kayit("a-kartlar#325.4", "long: (range_kenari==1 veya range alt sahte kırılımı) VE cift_dip oluşumu; short: (range_kenari==-1 veya üst sahte kırılımı) VE cift_tepe oluşumu; kartta 'boşluk' da anılıyor ama kural yok -> kullanılmadı")
def _(df):
    r = range_tespit(df); rk = range_kenari(df)
    lg = ((rk == 1) | _f(sahte_kirilim(df, r.alt, -1))) & _f(cift_dip(df).olusum)
    sg = ((rk == -1) | _f(sahte_kirilim(df, r.ust, 1))) & _f(cift_tepe(df).olusum)
    return _o(lg, sg)


red("a-kartlar#327.0", "filtre: giriş yok")


@kayit("a-kartlar#327.1", "altın giriş bölgesi = trend_yonu yönünde, fiyat destek/dirence (S/R, yakin_atr=0.5) geri çekilmiş ve yönde kapanmış (close>open long / close<open short); kartta formül yok")
def _(df):
    sr = destek_direnc_seviyeleri(df); tr = trend_yonu(df)
    return _o((tr == 1) & _yak(df, sr.destek) & (df.close > df.open), (tr == -1) & _yak(df, sr.direnc) & (df.close < df.open))


@kayit("a-kartlar#327.3", "rejim: son kanal_n=20 barda sikisma varsa KIRILIM kolu (Donchian 20 kırılımı), yoksa GERİ ÇEKİLME kolu (geri_cekilme); iki kol aynı anda çalışmaz; her iki yön")
def _(df):
    mk = sikisma(df).astype(float).rolling(V["kanal_n"]).max() > 0; up, dn = donchian(df, V["kanal_n"]); gc = geri_cekilme(df)
    return _o((mk & (df.close > up)) | (~mk & (gc == 1)), (mk & (df.close < dn)) | (~mk & (gc == -1)))


@kayit("a-kartlar#327.6", "kısa EMA = EMA(ma_kisa=20) eğimi (EMA artıyor/azalıyor) + Donchian(20) kırılımı aynı yönde; stop 'ATR'nin kısa katları' sayı yok -> motor varsayılanı 2 ATR; kart kısa zaman dilimi")
def _(df):
    e = ema(df.close, V["ma_kisa"]); up, dn = donchian(df, V["kanal_n"])
    return _o((e > e.shift(1)) & (df.close > up), (e < e.shift(1)) & (df.close < dn))


@kayit("a-kartlar#329.3", "S/R kırılımı sonrası geri test: retest(+1) long, retest(-1) short; kâr hedefi (kırılım mumunun karşı ucu) ve R:R>1 filtresi kartta tanımsız -> kodlanmadı, stop/hedef motor varsayılanı; kart 15m")
def _(df):
    return _o(retest(df, None, 1), retest(df, None, -1))


@kayit("a-kartlar#333.3", "yalnız short: zigzag son dip (yon=-1), düşüş bacağı >= 3 ATR ve <= 10 bar (kartın örnek değerleri), dipten sonra formasyon_bekleme=20 bar içinde, bar S/R direncine yakın (yakin_atr) ve aşağı kapanış (close<open) ve dip üstünde (toparlanma)")
def _(df):
    z = zigzag(df); a = _atr(df); sr = destek_direnc_seviyeleri(df)
    kur = (z.yon == -1) & ((z.p2 - z.p1) >= 3 * a) & ((z.i1 - z.i2) <= 10) & ((_t(df) - z.i1) <= V["formasyon_bekleme"])
    return _o(None, kur & _yak(df, sr.direnc) & (df.close < df.open) & (df.close > z.p1))


@kayit("a-kartlar#333.5", "çift tepe/dip ve üçlü tepe/dip (adet=3) boyun kırılımı: dip/üçlü dip long, tepe/üçlü tepe short; çıkış: formasyonun ölçülen hedefi (hedef kolonu, fiyat seviyesi çıkışı); stop motor varsayılanı")
def _(df):
    lg, sg, lc, sc = _bilesik(df, [cift_dip(df), cift_dip(df, adet=3)], [cift_tepe(df), cift_tepe(df, adet=3)])
    return _o(lg, sg, lc, sc)


@kayit("a-kartlar#334.1", "sahte_kirilim (N=sahte_k=3): geri dönüş barında ters yönde giriş; stop kırılım ucunun ötesi (son 4 barın en yüksek/düşüğü, kapanışla)")
def _(df):
    sl, ul = _sahte_sr(df, -1); ss, us = _sahte_sr(df, 1)
    return _o(sl, ss, _stop_l(df, sl, ul), _stop_s(df, ss, us), stop_atr=50.0)


@kayit("a-kartlar#334.2", "gerçek kırılım = S/R kırılımı (eşik tampon_atr=0, kartta ATR kesri sayısı yok) + sonraki 2 kapanışın seviyenin kırılım tarafında kalması (kart '1-2 mum' -> 2); aksi 'test', giriş yok; iki yön")
def _(df):
    sr = destek_direnc_seviyeleri(df)
    return _o(_teyit(df, sr.direnc, 1, 2), _teyit(df, sr.destek, -1, 2))


@kayit("a-kartlar#334.4", "yalnız long: range_tespit kutusunu kapanışla yukarı kıran bar + 3 ardışık güçlü yönlü mum (itki_mumu==1 üç bar) -> üçüncü mumda giriş; stop kutu orta çizgisi (kapanış)")
def _(df):
    r = range_tespit(df); kir = r.aktif & (df.close > r.ust); it = (itki_mumu(df) == 1).astype(float)
    lg = kir.shift(2, fill_value=False) & (it.rolling(3).min() == 1)
    return _o(lg, None, _stop_l(df, lg, r.orta.shift(2)), None, stop_atr=50.0)


red("a-kartlar#334.5", "saat penceresi (Z)")


@kayit("a-kartlar#335.1", "fib_bolgesinde(0.382,0.618) + trend_yonu aynı yönde + dönüş mumu (boğa/ayı yutan | çekiç/kayan yıldız); stop dalga başlangıcı (bas) ötesi (kapanış)")
def _(df):
    lg, sg = _fib(df, 0.382, 0.618, trend=True, mum=True); f = fib_seviyeleri(df)
    return _o(lg, sg, _stop_l(df, lg, f.bas), _stop_s(df, sg, f.bas), stop_atr=50.0)


@kayit("a-kartlar#335.4", "elliott(df): dalga3 (+1 long/-1 short) ve itki5 sonrası dönüş (itki5==-1 long, itki5==+1 short): yalnız üç değişmez kurallı tek derece; tam sayım tanımsız, kartın istediği sabit kural etiketleme budur")
def _(df):
    e = elliott(df)
    return _o((e.dalga3 == 1) | (e.itki5 == -1), (e.dalga3 == -1) | (e.itki5 == 1))


@kayit("a-kartlar#336.0", "kartın sayıları: SMA(8), EMA(20), MACD(12,26,9), 3 mum kapanış; trend çizgisi _tc3 (üçüncü dokunuş: önceki pivot çizgiye yakın_atr içinde, 'en az 3 dokunuş'); SMA/EMA ve MACD kesişimi son 3 barda; trend çizgisi kırılımı 2 bar önce, son 3 kapanış çizginin ötesinde; 4s/1s trend çizgisi + 15dk giriş ayrımı yok, tek zaman dilimi")
def _(df):
    tc, oa, ou = _tc3(df); sm = sma(df.close, 8); em = ema(df.close, 20); ml, sl, _h = macd(df.close, *V["macd"])
    rec = lambda x: x.astype(float).rolling(3).max() > 0
    ku = (tc.ust_egim < 0) & ou & kirilim(df, tc.ust, 1, tc.ust_egim); kd = (tc.alt_egim > 0) & oa & kirilim(df, tc.alt, -1, tc.alt_egim)
    lg = ku.shift(2, fill_value=False) & ((df.close > tc.ust).astype(float).rolling(3).min() == 1) & rec(yukari_kesti(sm, em)) & rec(yukari_kesti(ml, sl))
    sg = kd.shift(2, fill_value=False) & ((df.close < tc.alt).astype(float).rolling(3).min() == 1) & rec(asagi_kesti(sm, em)) & rec(asagi_kesti(ml, sl))
    return _o(lg, sg)


@kayit("a-kartlar#337.1", "range_kenari: alt kenar long, üst kenar short (range aktifken, kenar yakınlığı 0.5 ATR varsayılan)")
def _(df):
    rk = range_kenari(df); return _o(rk == 1, rk == -1)


@kayit("a-kartlar#342.4", "swing_yapisi: +1 (yükselen tepe ve dip) long, -1 short; kartın başka endeksle teyidi çoklu varlık gerektirir, kodlanmadı (kartta etiket yok, ana fikir tek varlıkla kodlandı)")
def _(df):
    y = swing_yapisi(df); return _o(y == 1, y == -1)


@kayit("a-kartlar#342.5", "fib_bolgesinde(0.382,0.618) (kart %38.2/%50/%61.8 bandı) + trend_yonu yönünde + mum onayı (dönüş mumu); stop yok -> motor varsayılanı")
def _(df):
    lg, sg = _fib(df, 0.382, 0.618, trend=True, mum=True); return _o(lg, sg)


# ======================================================================= b-kartlar
@kayit("b-kartlar#1.2", "Fox dalgası (yalnız yukarı dalga): zigzag p4..p1 = P1..P4 (P4 tepe); P2>P1,P4>P3,P4<P2,P3<P1,P4>P1 ve (i2-i1)>(i4-i3); giriş: P4 onayından formasyon_bekleme=20 bar içinde fiyat P1-P3 giriş çizgisine yakın_atr içine dönünce long (P5); hedef: P1-P4 çizgisi (çıkış: high çizgiye ulaşınca); 20 bar kartta yok -> V; stop motor varsayılanı")
def _(df):
    z = zigzag(df); t = _t(df)
    P1, P2, P3, P4 = z.p4, z.p3, z.p2, z.p1; i1, i2, i3, i4 = z.i4, z.i3, z.i2, z.i1
    kur = (z.yon == 1) & (P2 > P1) & (P4 > P3) & (P4 < P2) & (P3 < P1) & (P4 > P1) & ((i2 - i1) > (i4 - i3)) & ((t - i4) <= V["formasyon_bekleme"])
    giris = P1 + (P3 - P1) / (i3 - i1) * (t - i1)
    lg = _ilk(kur & _yak(df, giris))
    e14 = (P4 - P1) / (i4 - i1); hed = _sabit(lg, P1) + _sabit(lg, e14) * (t - _sabit(lg, i1))
    return _o(lg, None, df.high >= hed)


red("b-kartlar#1.3", "tanımsız kavram: Fibonacci kanalı (89 ort. etrafında %8-%55 oranlarının neye göre alındığı kartta/tanimlarda yok)")


@kayit("b-kartlar#1.4", "catal(df) (Andrews, son 3 salınım): fiyat üst paralelin üstünde kapanırsa long, alt paralelin altında kapanırsa short (yeni salınım yönü); eğim catal ile aynı formülden")
def _(df):
    z = zigzag(df); e = ((z.p2 + z.p1) / 2 - z.p3) / ((z.i2 + z.i1) / 2 - z.i3); c = catal(df)
    return _o(kirilim(df, c.ust, 1, e), kirilim(df, c.alt, -1, e))


@kayit("b-kartlar#1.5", "kartta en küçük kareler regresyon kanalı var; ortak_b'de yok -> kanal(df) (pivot tabanlı paralel kanal) kullanıldı: alt kenara değip yukarı kapanış long, üst kenara değip aşağı kapanış short; hedef orta çizgi (çıkış)")
def _(df):
    k = kanal(df); ok = k.yon != 0
    lg = ok & _yak(df, k.alt) & (df.close > df.open); sg = ok & _yak(df, k.ust) & (df.close < df.open)
    return _o(lg, sg, _hed_l(df, lg, k.orta), _hed_s(df, sg, k.orta))


@kayit("b-kartlar#1.6", "zigzag (pivot_n=5, kartın tick/yüzde eşiği yok): yeni onaylı pivot dip -> long, yeni tepe -> short ('son pivot ayağına karşı'); çıkış: sonraki ters pivotta (ters sinyalde çık); kart kısa zaman dilimi")
def _(df):
    z = zigzag(df); yeni = (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1))
    return _o(yeni & (z.yon == -1), yeni & (z.yon == 1))


red("b-kartlar#2.2", "filtre: giriş yok (salınım sayım kuralı)")


@kayit("b-kartlar#2.3", "nokta-şekil grafiği yok; fikir = üçlü tepe/dip kırılımı -> cift_dip/cift_tepe(adet=3).sinyal (boyun kırılımı): üçlü dip long, üçlü tepe short; kutu boyutu/P&F kodlanmadı")
def _(df):
    return _o(cift_dip(df, adet=3).sinyal, cift_tepe(df, adet=3).sinyal)


@kayit("b-kartlar#5.2", "likidite_supurme (swing seviyesi iğneyle aşılıp içeride kapanış): +1 long, -1 short; stop: süpürme mumunun ucu ötesi (kapanış)")
def _(df):
    s = likidite_supurme(df); lg = s == 1; sg = s == -1
    return _o(lg, sg, _stop_l(df, lg, df.low), _stop_s(df, sg, df.high), stop_atr=50.0)


@kayit("b-kartlar#6.0", "yalnız long: range_tespit aktif (dar bant, n=20) + kapanışla üst kırılım + hacim > 3x önceki 20 bar ort. (kart 'örn. 3x+' -> 3; ortalama 'günlük hacim' -> hacim_n=20 bar)")
def _(df):
    r = range_tespit(df); hv = df.volume > 3 * df.volume.shift(1).rolling(V["hacim_n"]).mean()
    return _o(r.aktif & (df.close > r.ust) & hv)


@kayit("b-kartlar#6.2", "yalnız long: direnç kırılımı sonrası retest(+1) (varsayılan 20 bar, 0.5 ATR tolerans), stop kırılan seviye altı (kapanış)")
def _(df):
    rl, kl = _rt_sr(df, 1)
    return _o(rl, None, _stop_l(df, rl, kl), None, stop_atr=50.0)


red("b-kartlar#7.0", "filtre: giriş yok (bacak tanımı sınırlaması)")


@kayit("b-kartlar#7.3", "bosluk(df) bölgeleri (yukarı gap: [önceki high, açılış] destek; aşağı gap: [açılış, önceki low] direnç), kapanış bölgeyi geçersiz kılana kadar aktif; fiyat bölgeye (oluşum barı hariç) dönüp yönde kapanırsa tepki girişi (yukarı gap long, aşağı gap short); kartta giriş detayı yok -> 'tepki bölgesi'")
def _(df):
    z = _iki_yon(df, lambda d: _bolge_izle(d, bosluk(d) == 1, d.high.shift(1), d.open))
    lg = bolgede(df, z.boga_alt.shift(1), z.boga_ust.shift(1)) & (df.close > df.open)
    sg = bolgede(df, z.ayi_alt.shift(1), z.ayi_ust.shift(1)) & (df.close < df.open)
    return _o(lg, sg)


def _sfp(df, hedef=True):
    s = likidite_supurme(df); sp = son_pivotlar(df); lg = s == 1; sg = s == -1
    lc = _stop_l(df, lg, df.low); sc = _stop_s(df, sg, df.high)
    if hedef: lc = lc | _hed_l(df, lg, sp.tepe1); sc = sc | _hed_s(df, sg, sp.dip1)
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@kayit("b-kartlar#8.0", "likidite_supurme (SFP): +1 long, -1 short; stop süpürme mumunun ucu ötesi (kapanış); hedef son swing yüksek/düşük (son_pivotlar tepe1/dip1; 'range karşı kenarı' alternatifi kullanılmadı)")
def _(df):
    return _sfp(df)


@kayit("b-kartlar#8.1", "SFP (likidite_supurme) sonrası retest_bakis=20 bar içinde fiyat süpürülen seviyeye yakın_atr içinde dönüp kapanışı kırılım(SFP) tarafında tutarsa ikinci giriş; stop süpürme fitil ucu (kapanış); iki yön")
def _(df):
    def f(d):
        sp = son_pivotlar(d); sf = likidite_supurme(d) == 1; tol = V["yakin_atr"] * _atr(d)
        lv = sp.dip1.shift(1).where(sf).ffill(limit=V["retest_bakis"]).shift(1)
        return _f((d.low <= lv + tol) & (d.close > lv)), d.low.where(sf).ffill()
    return _simetri(df, f)


@kayit("b-kartlar#8.5", "8.0 ile aynı (likidite_supurme + fitil ucu stop + karşı swing hedefi); kart 1m-5m, gün içi swing -> pivot tabanlı swing")
def _(df):
    return _sfp(df)


@kayit("b-kartlar#12.0", "reaction swing dönüşü = yapı kırılımı CHoCH: choch==+1 long, -1 short (kartın 'belirli kırılım' kuralı görülmemiş -> V tanımı)")
def _(df):
    c = choch(df); return _o(c == 1, c == -1)


red("b-kartlar#12.1", "filtre: giriş yok (hedef projeksiyonu)")
red("b-kartlar#12.4", "filtre: giriş yok (üst TF yön filtresi)")
red("b-kartlar#15.1", "saat penceresi (Z)")


@kayit("b-kartlar#18.0", "kirilim (S/R, kapanışla) VE hacim_teyidi (hacim >= 1.5x önceki 20 bar ortalaması; kart 1.5, N=hacim_n=20 V); iki yön")
def _(df):
    h = hacim_teyidi(df); return _o(kirilim(df, None, 1) & h, kirilim(df, None, -1) & h)


red("b-kartlar#21.1", "tanımsız kavram: QMAC (kuyruk teorisi; kitapta matematiksel tanım yok)")


@kayit("b-kartlar#21.4", "fib_bolgesinde(0.382,0.618) (kart %38.2/%50/%61.8) + trend_yonu yönünde; mum onayı kartta yok")
def _(df):
    lg, sg = _fib(df, 0.382, 0.618, trend=True); return _o(lg, sg)


@kayit("b-kartlar#22.0", "geri_cekilme(df) (EMA20/50 trend içi geri çekilme) + trend 'birden fazla test edilip onaylandı' = swing_yapisi (2 tepe+2 dip) aynı yönde")
def _(df):
    gc = geri_cekilme(df); y = swing_yapisi(df)
    return _o((gc == 1) & (y == 1), (gc == -1) & (y == -1))


@kayit("b-kartlar#23.0", "fib_bolgesinde(0.382,0.618) (kart 23.6/38.2/50/61.8 listesi; giriş bandı %38.2-%61.8) + trend_yonu yönünde")
def _(df):
    lg, sg = _fib(df, 0.382, 0.618, trend=True); return _o(lg, sg)


@kayit("b-kartlar#23.1", "S/R kapanışla kırılımı (kirilim) long/short; stop kırılan seviyenin diğer tarafı (kapanış)")
def _(df):
    sr = destek_direnc_seviyeleri(df); ku = kirilim(df, sr.direnc, 1); kd = kirilim(df, sr.destek, -1)
    return _o(ku, kd, _stop_l(df, ku, sr.direnc.shift(1)), _stop_s(df, kd, sr.destek.shift(1)), stop_atr=50.0)


@kayit("b-kartlar#23.2", "kanal(df) (eğimli) alt bandına yakın+yönde kapanış long, üst bandına yakın short; yatay kanal = range_kenari (±1); kanal kırılırsa (kanal çizgisi kapanışla kırılımı / range dışı kapanış) çıkış")
def _(df):
    k = kanal(df); r = range_tespit(df); rk = range_kenari(df); eg = _kanal_egim(df, k); ok = k.yon != 0
    lg = (ok & _yak(df, k.alt) & (df.close > df.open)) | (rk == 1); sg = (ok & _yak(df, k.ust) & (df.close < df.open)) | (rk == -1)
    lc = _f(kirilim(df, k.alt, -1, eg)) | (r.aktif & (df.close < r.alt)); sc = _f(kirilim(df, k.ust, 1, eg)) | (r.aktif & (df.close > r.ust))
    return _o(lg, sg, lc, sc)


@kayit("b-kartlar#29.2", "yalnız long: bar önceki S/R desteğinin altına iner (low<destek) ama üstünde kapanır ve yönde kapanır (close>open) ('güçlü geri dönüş' -> bu iki koşul); giriş sonraki bar açılışı")
def _(df):
    d = destek_direnc_seviyeleri(df).destek.shift(1)
    return _o((df.low < d) & (df.close > d) & (df.close > df.open))


@kayit("b-kartlar#32.3", "trend çizgisi kırılımı (düşen çizgi yukarı=long, yükselen çizgi aşağı=short, kapanışla) sonra retest_bakis=20 bar içinde çizgiye geri test + kırılım tarafında kapanış; çizgi eğimli (geri test dinamik çizgi)")
def _(df):
    tc = trend_cizgisi(df)
    lg = (tc.ust_egim < 0) & _cizgi_rt(df, tc.ust, tc.ust_egim, 1); sg = (tc.alt_egim > 0) & _cizgi_rt(df, tc.alt, tc.alt_egim, -1)
    return _o(lg, sg)


@kayit("b-kartlar#32.4", "kanal(df) üst/alt çizgisi kapanışla kırılımı + geri test (_cizgi_rt) VEYA ucgen(df) kırılımı sonrası kırılan çizgiye geri test (retest_bakis=20); üst kırılım long, alt kırılım short")
def _(df):
    k = kanal(df); eg = _kanal_egim(df, k); u = ucgen(df)
    lg = _cizgi_rt(df, k.ust, eg, 1) | _rt_ev(df, u.kirilim == 1, u.ust.shift(1), 1)
    sg = _cizgi_rt(df, k.alt, eg, -1) | _rt_ev(df, u.kirilim == -1, u.alt.shift(1), -1)
    return _o(lg, sg)


@kayit("b-kartlar#33.0", "fade: trend_yonu==+1 iken yeni onaylı pivot tepe -> short, trend_yonu==-1 iken yeni pivot dip -> long ('son karşı-trend hareketinin sonu' = yeni onaylı pivot, kartta tetikleyici tanımsız -> yorum); çıkış: trend yeniden başlayınca = kapanış fade'in girdiği pivot tepeyi/dibi aşar")
def _(df):
    s = son_pivotlar(df); tr = trend_yonu(df)
    sg = (tr == 1) & (s.tepe1_i != s.tepe1_i.shift(1)); lg = (tr == -1) & (s.dip1_i != s.dip1_i.shift(1))
    return _o(lg, sg, df.close < _sabit(lg, s.dip1), df.close > _sabit(sg, s.tepe1))


@kayit("b-kartlar#33.2", "trend_yonu yönünde geri_cekilme son retest_bakis=20 barda olmuş ve yapı kırılımı BOS (devam: kapanış son pivot tepeyi/dibi aşar) -> giriş; stop: geri çekilmenin karşı ucu = son onaylı pivot dip/tepe (kapanış)")
def _(df):
    gc = geri_cekilme(df); tr = trend_yonu(df); y = yapi_kirilimi(df); s = son_pivotlar(df); b = V["retest_bakis"]
    lg = (y.bos == 1) & (tr == 1) & ((gc == 1).astype(float).rolling(b).max() > 0)
    sg = (y.bos == -1) & (tr == -1) & ((gc == -1).astype(float).rolling(b).max() > 0)
    return _o(lg, sg, _stop_l(df, lg, s.dip1), _stop_s(df, sg, s.tepe1), stop_atr=50.0)


@kayit("b-kartlar#33.5", "fincan_kulp.sinyal ve ters_bas_omuz.sinyal long; bas_omuz.sinyal short (boyun/pivot kırılımı); çıkış: formasyon yüksekliği hedefi (hedef kolonu); stop motor varsayılanı")
def _(df):
    lg, sg, lc, sc = _bilesik(df, [fincan_kulp(df), ters_bas_omuz(df)], [bas_omuz(df)]); return _o(lg, sg, lc, sc)


@kayit("b-kartlar#35.2", "harmonik(df).gartley: +1 (D dip) long, -1 short; oranlar (B≈.618 XA, D=.786, C .382-.886) tolerans V harmonik_tol=%8; D onaylandığı barda giriş")
def _(df):
    g = harmonik(df).gartley; return _o(g == 1, g == -1)


@kayit("b-kartlar#39.0", "kanal(df) (pivot tabanlı paralel kanal): alt çizgiye dokunup yönde kapanış long, üst çizgiye dokunup short (tepki bölgesi)")
def _(df):
    k = kanal(df); ok = k.yon != 0
    return _o(ok & _yak(df, k.alt) & (df.close > df.open), ok & _yak(df, k.ust) & (df.close < df.open))


red("b-kartlar#39.1", "filtre: giriş yok (yalnız hedef: kanal genişliği)")


@kayit("b-kartlar#39.2", "'Çin şapkası': trend_cizgisi alt/üst çizgileri kesişince (üst-alt farkı pozitiften <=0'a) kesişim anında kapanış çizgilerin üstündeyse long, altındaysa short (kesişim sonrası ilk kapanış); kartta tetikleyici yoruma bağlı")
def _(df):
    tc = trend_cizgisi(df); fark = tc.ust - tc.alt; cap = (fark <= 0) & (fark.shift(1) > 0)
    return _o(cap & (df.close > tc.ust), cap & (df.close < tc.alt))


@kayit("b-kartlar#39.4", "confluence: son bacak yönünde (fib yon) + trend_yonu aynı yönde, bar %61.8 fib seviyesine VE kanal çizgisine (boğa: alt, ayı: ust) yakın_atr içinde")
def _(df):
    f = fib_seviyeleri(df); k = kanal(df); tr = trend_yonu(df)
    lg = (f.yon == 1) & (tr == 1) & _yak(df, f.g618) & _yak(df, k.alt) & (k.yon != 0)
    sg = (f.yon == -1) & (tr == -1) & _yak(df, f.g618) & _yak(df, k.ust) & (k.yon != 0)
    return _o(lg, sg)


@kayit("b-kartlar#39.5", "kanal(df) üst çizgisi kapanışla yukarı kırılıp geri dönüş (kiss) long, alt çizgi aşağı kırılıp geri dönüş short (_cizgi_rt, retest_bakis=20); kart 15m kısa vade")
def _(df):
    k = kanal(df); eg = _kanal_egim(df, k)
    return _o(_cizgi_rt(df, k.ust, eg, 1), _cizgi_rt(df, k.alt, eg, -1))


red("b-kartlar#40.0", "filtre: giriş yok (üst/alt zaman dilimi hiyerarşisi)")


@kayit("b-kartlar#47.0", "trend_yonu yönünde: yükselende bar son pivot dibe veya S/R desteğe yakın_atr içinde + boğa yutan mum (düşüşte tersi); '2 mumluk dönüş' = yutan mumun kendisi (2 mumluk); değer bölgesi tanımı kartta yok")
def _(df):
    tr = trend_yonu(df); s = son_pivotlar(df); sr = destek_direnc_seviyeleri(df)
    lg = (tr == 1) & (_yak(df, s.dip1) | _yak(df, sr.destek)) & boga_yutan(df)
    sg = (tr == -1) & (_yak(df, s.tepe1) | _yak(df, sr.direnc)) & ayi_yutan(df)
    return _o(lg, sg)


@kayit("b-kartlar#47.1", "range_kenari (alt kenar+1 / üst kenar -1, range aktifken) + dönüş mumu (boğa/ayı yutan | çekiç/kayan yıldız); range net değilse (aktif değil) işlem yok")
def _(df):
    rk = range_kenari(df); bu, ay = _don_mumu(df); return _o((rk == 1) & bu, (rk == -1) & ay)


@kayit("b-kartlar#48.0", "üst TF (_ust: 1d veride haftalık) trend_yonu yönünde, alt TF'de geri_cekilme; trend kırılmadan tut: üst TF trendi bozulunca çıkış")
def _(df):
    ht = htf_uygula(df, _ust(df), trend_yonu); gc = geri_cekilme(df)
    return _o((ht == 1) & (gc == 1), (ht == -1) & (gc == -1), ht != 1, ht != -1)


@kayit("b-kartlar#51.1", "destek_direnc_seviyeleri(tol_atr=0.3 (kart: ATR'nin 0.3 katı), min 2 pivot) kümesi: destek bölgesinde yönde kapanış long, direnç bölgesinde short (tepki)")
def _(df):
    sr = destek_direnc_seviyeleri(df, tol_atr=0.3)
    return _o(_yak(df, sr.destek) & (df.close > df.open), _yak(df, sr.direnc) & (df.close < df.open))


def _yuv_red(df):
    yv = yuvarlak_sayi(df).yakin.shift(1); tol = V["yakin_atr"] * _atr(df)
    return _f((df.low <= yv + tol) & (df.close > yv)), _f((df.high >= yv - tol) & (df.close < yv))


@kayit("b-kartlar#53.0", "yuvarlak_sayi (adım = fiyat basamağının onda biri; kartın 5/10/20/25/50/100 listesi yerine V) önceki bar seviyesine yakın_atr içinde red: seviye üstünde kapanış long, altında kapanış short; 'kırılma' kolu kodlanmadı (red kolu)")
def _(df):
    return _o(*_yuv_red(df))


@kayit("b-kartlar#53.2", "bas_omuz/ters_bas_omuz boyun kırılımı sonrası boyuna geri dönüp reddedilince (_rt_ev) short/long; hedef baş-boyun mesafesi (hedef kolonu, çıkış); stop takip edici kartta -> motor varsayılanı")
def _(df):
    hs = bas_omuz(df); th = ters_bas_omuz(df)
    sg = _rt_ev(df, hs.sinyal, hs.boyun, -1); lg = _rt_ev(df, th.sinyal, th.boyun, 1)
    return _o(lg, sg, _hed_l(df, _f(th.sinyal), th.hedef), _hed_s(df, _f(hs.sinyal), hs.hedef))


@kayit("b-kartlar#56.1", "ilk pullback: guclu_trend yönünde ilk geri_cekilme dönemi (aynı güçlü trend çalışmasında ilk) + dönüş mumu; 'ilk bacağın yarısı' tipik, kural değil -> kullanılmadı; stop: son pivot dip/tepe (kapanış)")
def _(df):
    gt = guclu_trend(df); gc = geri_cekilme(df); bu, ay = _don_mumu(df); s = son_pivotlar(df)
    run = (gt != gt.shift(1)).cumsum()
    def ilk(g): return (g.astype(int).diff().fillna(0) == 1).astype(int).groupby(run).cumsum() == 1
    lg = (gt == 1) & (gc == 1) & ilk(gc == 1) & bu; sg = (gt == -1) & (gc == -1) & ilk(gc == -1) & ay
    return _o(lg, sg, _stop_l(df, lg, s.dip1), _stop_s(df, sg, s.tepe1), stop_atr=50.0)


red("b-kartlar#57.1", "saat penceresi (Z)")
red("b-kartlar#57.2", "filtre: giriş yok (5. dalga bitişinde kâr alma kuralı)")


@kayit("b-kartlar#57.5", "yalnız long: son range_n=20 barda hacimli yükseliş (itki_mumu==+1 ve asiri_hacim) olmuş ve ardından range_tespit kutusu aktif; kutu üstünün kapanışla kırılımı")
def _(df):
    r = range_tespit(df); hv = ((itki_mumu(df) == 1) & asiri_hacim(df)).astype(float).rolling(V["range_n"]).max() > 0
    return _o(hv & r.aktif & (df.close > r.ust))


@kayit("b-kartlar#58.0", "yalnız long: range_tespit aktif + önceki 20 bar ort. hacmi < önceki 50 bar ort. hacmi (düşük hacimli konsolidasyon: 2-20 bar kartta -> range_n=20; 'ortalama' V ma_uzun=50) + kırılım mumunda hacim > önceki 20 bar ortalaması (kart 'ortalamanın üstünde' -> 1.0x); stop kırılım mumunun low'u (kapanış)")
def _(df):
    r = range_tespit(df); v = df.volume
    dusuk = v.shift(1).rolling(V["range_n"]).mean() < v.shift(1).rolling(V["ma_uzun"]).mean()
    lg = r.aktif & dusuk & (df.close > r.ust) & (v > v.shift(1).rolling(V["hacim_n"]).mean())
    return _o(lg, None, _stop_l(df, lg, df.low), None, stop_atr=50.0)


red("b-kartlar#58.3", "filtre: giriş yok (aday sinyal sınıflandırma)")


@kayit("b-kartlar#58.4", "yalnız long: S/R direnç seviyesi >= sr_min_dokunus=2 dokunuşlu ve ortalama hacim artıyor (SMA(hacim,20) > 20 bar öncekinden) iken direncin kapanışla kırılımı ('bant üstü kırılım'); emilim tanımı kartta nicel değil -> bu V tabanlı tanım")
def _(df):
    sr = destek_direnc_seviyeleri(df); vo = sma(df.volume, V["hacim_n"])
    return _o(kirilim(df, sr.direnc, 1) & (sr.direnc_dokunus.shift(1) >= V["sr_min_dokunus"]) & (vo.shift(1) > vo.shift(1 + V["hacim_n"])))


@kayit("b-kartlar#59.0", "rol değişimi: retest(+1)+yükseliş mumu (close>open) long, aşağı kırılım için retest(-1)+düşüş mumu short; stop seviye altı/üstü (kapanış)")
def _(df):
    rl, kl = _rt_sr(df, 1); rs, ks = _rt_sr(df, -1)
    lg = rl & (df.close > df.open); sg = rs & (df.close < df.open)
    return _o(lg, sg, _stop_l(df, lg, kl), _stop_s(df, sg, ks), stop_atr=50.0)


@kayit("b-kartlar#59.4", "kanal(df): alt sınıra yakın + yükseliş dönüşü (close>open) long, üst sınıra yakın + düşüş short; kanal çizgisi kapanışla kırılırsa çıkış")
def _(df):
    k = kanal(df); eg = _kanal_egim(df, k); ok = k.yon != 0
    lg = ok & _yak(df, k.alt) & (df.close > df.open); sg = ok & _yak(df, k.ust) & (df.close < df.open)
    return _o(lg, sg, kirilim(df, k.alt, -1, eg), kirilim(df, k.ust, 1, eg))


@kayit("b-kartlar#59.5", "bas_omuz & cift_tepe boyun kırılımı short (ayı dönüşü), ters_bas_omuz & cift_dip long (kart başlığında 'dip' de var, simetrik); hedef formasyon yüksekliği (hedef kolonu, çıkış)")
def _(df):
    lg, sg, lc, sc = _bilesik(df, [ters_bas_omuz(df), cift_dip(df)], [bas_omuz(df), cift_tepe(df)]); return _o(lg, sg, lc, sc)


@kayit("b-kartlar#60.4", "pinch = |EMA20-EMA50|/close son n_bar=20 barın en düşüğü (kart 'alt yüzdelik' sayı vermiyor -> en dar), pinch son fincan_n=60 barda olmuş ve fincan kırılımı: yuvarlak_dip.sinyal long (ayna short); 'EMA fincanı' fiyat fincanı olarak alındı; kart 5m-15m")
def _(df):
    d = (ema(df.close, V["ma_kisa"]) - ema(df.close, V["ma_uzun"])).abs() / df.close
    pin = (d <= d.rolling(V["n_bar"]).min()).astype(float).rolling(V["fincan_n"]).max() > 0
    return _o(pin & _f(yuvarlak_dip(df).sinyal), pin & _f(yuvarlak_dip(_ayna(df)).sinyal))


@kayit("b-kartlar#61.1", "RSI(14) divergence (boga/ayi) sonrası kırılım mumuyla teyit: bullish -> son pivot tepenin kapanışla aşılması long, bearish -> son pivot dibin kırılması short (formasyon_bekleme=20 bar içinde); 'momentum göstergesi' = RSI (kartta seçilmemiş)")
def _(df):
    lg, sg = _div_kir(df, "rsi"); return _o(lg, sg)


red("b-kartlar#61.5", "saat penceresi (Z)")


@kayit("b-kartlar#65.2", "tükenme = (art arda 2 kez küçülen bar aralığı) VEYA (RSI(14) divergence son 20 barda); trend_yonu==+1 + direnç (S/R) yakınında short, trend_yonu==-1 + destek yakınında long; kartta tetikleyici kesin değil -> bu iki işaret; küçük pozisyon boyutu desteklenmiyor")
def _(df):
    r = df.high - df.low; kucuk = (r < r.shift(1)) & (r.shift(1) < r.shift(2)); dv = divergence(df, "rsi"); b = V["formasyon_bekleme"]
    ay = kucuk | (dv.ayi.astype(float).rolling(b).max() > 0); bo = kucuk | (dv.boga.astype(float).rolling(b).max() > 0)
    sr = destek_direnc_seviyeleri(df); tr = trend_yonu(df)
    return _o((tr == -1) & bo & _yak(df, sr.destek), (tr == 1) & ay & _yak(df, sr.direnc))


# ======================================================================= c-kartlar
@kayit("c-kartlar#1.0", "kama(df): düşen kama (boğa) yukarı kırılımı long, yükselen kama aşağı kırılımı short; hedef: kırılım seviyesi ± kama yüksekliğinin 2/3'ü (kart ~2/3; çıkış fiyatla)")
def _(df):
    k = kama(df); lg = (k.kirilim == 1) & _f(k.dusen.shift(1)); sg = (k.kirilim == -1) & _f(k.yukselen.shift(1))
    hu = k.ust.shift(1) + 2 / 3 * k.yukseklik.shift(1); hd = k.alt.shift(1) - 2 / 3 * k.yukseklik.shift(1)
    return _o(lg, sg, _hed_l(df, lg, hu), _hed_s(df, sg, hd))


@kayit("c-kartlar#1.3", "kama(df) kırılımından sonra sahte_k=3 bar içinde kapanışla geri dönüş: yukarı kırılım geri alınırsa short, aşağı kırılım geri alınırsa long (kart 1-3 mum)")
def _(df):
    k = kama(df)
    return _o(_sahte_ev(df, k.kirilim == -1, k.alt.shift(1), -1), _sahte_ev(df, k.kirilim == 1, k.ust.shift(1), 1))


@kayit("c-kartlar#3.1", "geri_cekilme(df) kurulumu VE geri çekilme derinliği fib_bolgesinde(0.382,0.618) içinde (kart sayıları); aksi giriş yok")
def _(df):
    gc = geri_cekilme(df); fb = fib_bolgesinde(df, 0.382, 0.618)
    return _o((gc == 1) & (fb == 1), (gc == -1) & (fb == -1))


red("c-kartlar#3.2", "filtre: giriş yok (yalnız hedef: fib projeksiyonu)")
red("c-kartlar#7.3", "filtre: giriş yok (zaman stopu/filtre)")


@kayit("c-kartlar#9.0", "destek_direnc_seviyeleri(min_dokunus=3 kart; ATR toleransı V sr_tol_atr=0.5) seviyeye yakın + dönüş mumu onayı (boğa: yutan|çekiç destekte long; ayı: direnç short)")
def _(df):
    sr = destek_direnc_seviyeleri(df, min_dokunus=3); bu, ay = _don_mumu(df)
    return _o(_yak(df, sr.destek) & bu, _yak(df, sr.direnc) & ay)


@kayit("c-kartlar#9.4", "fib_bolgesinde(0.382,0.618) + dönüş mumu (dürtü yönünde); stop bölgenin ötesi = %61.8 seviyesi ötesi kapanış")
def _(df):
    lg, sg = _fib(df, 0.382, 0.618, mum=True); f = fib_seviyeleri(df)
    return _o(lg, sg, _stop_l(df, lg, f.g618), _stop_s(df, sg, f.g618), stop_atr=50.0)


@kayit("c-kartlar#10.1", "üst TF (_ust) S/R seviyesine (htf_uygula) yakın + 'sinyal mumu' = dönüş mumu (yutan|çekiç / ayı); seviye dışı pozisyon yok; kart 15m-1h/1m-5m")
def _(df):
    h = htf_uygula(df, _ust(df), destek_direnc_seviyeleri); bu, ay = _don_mumu(df)
    return _o(bu & _yak(df, h.destek), ay & _yak(df, h.direnc))


@kayit("c-kartlar#10.2", "sahte_kirilim (k=3): yukarı kırılım geri alınırsa short, aşağı kırılım geri alınırsa long (stop kümesi varsayımı); kırılım ucu stop")
def _(df):
    sl, ul = _sahte_sr(df, -1); ss, us = _sahte_sr(df, 1)
    return _o(sl, ss, _stop_l(df, sl, ul), _stop_s(df, ss, us), stop_atr=50.0)


@kayit("c-kartlar#12.0", "fib_bolgesinde(1/3, 2/3) (kart 1/3-2/3) + trend_yonu yönünde (trend devam); mum onayı kartta yok")
def _(df):
    lg, sg = _fib(df, 1 / 3, 2 / 3, trend=True); return _o(lg, sg)


red("c-kartlar#13.1", "tanımsız kavram: nokta-şekil (P&F) grafiği (kutu boyutu/dönüş eşiği değerleri kartta yok)")


@kayit("c-kartlar#14.4", "cift_dip.sinyal long, cift_tepe.sinyal short (boyun çizgisi kapanışla kırılınca; pivot/tolerans V: pivot_n=5, cift_tol_atr=0.5)")
def _(df):
    return _o(cift_dip(df).sinyal, cift_tepe(df).sinyal)


@kayit("c-kartlar#14.5", "yalnız long: fincan_kulp(df).sinyal (kulp tepesi kapanışla kırılımı; fincan_n=60, kulp_n=10 V)")
def _(df):
    return _o(fincan_kulp(df).sinyal)


@kayit("c-kartlar#15.3", "IFC = itki_mumu (güçlü hareket); bölge = itkiden hemen önceki mumun gövdesi [min(open,close), max]; fiyat bölgeye (oluşum barı hariç) dönünce giriş (boğa itkisi -> long, ayı itkisi -> short); mum yönü önemsiz; stop bölge dışı (kapanış); bölge kapanışla delinene kadar aktif")
def _(df):
    def f(d):
        g = pd.concat([d.open, d.close], axis=1)
        return _bolge_izle(d, itki_mumu(d) == 1, g.min(axis=1).shift(1), g.max(axis=1).shift(1))
    z = _iki_yon(df, f)
    lg = _ilk(bolgede(df, z.boga_alt.shift(1), z.boga_ust.shift(1))); sg = _ilk(bolgede(df, z.ayi_alt.shift(1), z.ayi_ust.shift(1)))
    return _o(lg, sg, _stop_l(df, lg, z.boga_alt.shift(1)), _stop_s(df, sg, z.ayi_ust.shift(1)), stop_atr=50.0)


@kayit("c-kartlar#16.2", "kırılım (S/R, kapanışla) + hacim_teyidi (1.5x, 20 bar) = geçerli; düşük hacimli kırılım (hacimsiz) seviyenin geri alınırsa ters işlem (sahte_k=3 içinde); 'momentum doğrulaması' kartta metinde yok -> kullanılmadı")
def _(df):
    sr = destek_direnc_seviyeleri(df); h = hacim_teyidi(df)
    ku = kirilim(df, sr.direnc, 1); kd = kirilim(df, sr.destek, -1)
    lg = (ku & h) | _sahte_ev(df, kd & ~h, sr.destek.shift(1), -1); sg = (kd & h) | _sahte_ev(df, ku & ~h, sr.direnc.shift(1), 1)
    return _o(lg, sg)


red("c-kartlar#19.0", "filtre: giriş yok (yalnız formasyon hedefi)")


@kayit("c-kartlar#19.4", "fincan_kulp(df).sinyal veya yuvarlak_dip(df).sinyal long (ortak_b sayısal tanımı: derinlik ATR oranı, kulp üst yarıda)")
def _(df):
    return _o(_f(fincan_kulp(df).sinyal) | _f(yuvarlak_dip(df).sinyal))


@kayit("c-kartlar#19.5", "kama(df).kirilim: +1 long, -1 short; hacim teyidi yok (kart 'hacim teyidi olmadan'); iki yön simetrik")
def _(df):
    k = kama(df).kirilim; return _o(k == 1, k == -1)


@kayit("c-kartlar#20.1", "trend durumu = yapi_kirilimi(df).yon (son BOS/CHoCH yönü; önceki salınım dip/tepesi kırılana kadar sürer): +1 long, -1 short")
def _(df):
    y = yapi_kirilimi(df).yon; return _o(y == 1, y == -1)


@kayit("c-kartlar#21.0", "S/R kırılımından sonra sahte_k=3 bar boyunca kapanışlar seviyenin kırılım tarafında kalırsa (geri dönmediyse) kırılım geçerli -> k. barda giriş (kırılımdan 3 bar sonra); 'N' kartta yok -> sahte_k")
def _(df):
    sr = destek_direnc_seviyeleri(df); k = V["sahte_k"]
    return _o(_teyit(df, sr.direnc, 1, k), _teyit(df, sr.destek, -1, k))


@kayit("c-kartlar#21.3", "ucgen(df).simetrik kırılımı + üst TF (_ust) EMA(ma_kisa=20) eğimi aynı yönde (kartta EMA periyodu yok -> V)")
def _(df):
    u = ucgen(df); sim = _f(u.simetrik.shift(1)); sl = htf_uygula(df, _ust(df), lambda h: ema(h.close, V["ma_kisa"]).diff())
    return _o(sim & (u.kirilim == 1) & (sl > 0), sim & (u.kirilim == -1) & (sl < 0))


@kayit("c-kartlar#22.0", "onaylı trend çizgisi = _tc3 (üçüncü dokunuş: bir önceki pivot çizgiye yakın_atr içinde); onaylı düşen çizgi yukarı kırılımı long, onaylı yükselen çizgi aşağı kırılımı short")
def _(df):
    tc, oa, ou = _tc3(df)
    return _o((tc.ust_egim < 0) & ou & kirilim(df, tc.ust, 1, tc.ust_egim), (tc.alt_egim > 0) & oa & kirilim(df, tc.alt, -1, tc.alt_egim))


@kayit("c-kartlar#22.1", "pin_bar (uzun fitil) fitili S/R seviyesine yakın_atr içinde: alt fitil+destek long, üst fitil+direnç short (ters yönde giriş)")
def _(df):
    pb = pin_bar(df); sr = destek_direnc_seviyeleri(df)
    return _o((pb == 1) & _yak(df, sr.destek), (pb == -1) & _yak(df, sr.direnc))


@kayit("c-kartlar#22.3", "yalnız long ('sahte şah mat'): range_tespit aktif ve kutu üstü S/R direncine yakın_atr içinde, uzun gövdeli ters (aşağı) mum itki_mumu==-1 ile kutuyu aşağı kırar -> kırılım yönünün tersine (long) giriş; kart yalnız direnç tarafını anlatıyor")
def _(df):
    r = range_tespit(df); sr = destek_direnc_seviyeleri(df)
    yak = (r.ust - sr.direnc.shift(1)).abs() <= V["yakin_atr"] * _atr(df)
    return _o(r.aktif & yak & (itki_mumu(df) == -1) & (df.close < r.alt))


red("c-kartlar#23.2", "tanımsız kavram: zarf (kitabın tanımladığı sabit bant tanımı yok; giriş teyidi/filtre)")


@kayit("c-kartlar#23.5", "trend_yonu==+1 iken son 3 kapanış PLdot üstünde long (altında/short: trend_yonu==-1); stop: kapanış PLdot'un karşı tarafına geçince (çıkış); zarf/hedef kartta tanımsız -> kullanılmadı; kart 5m")
def _(df):
    p = pldot(df); tr = trend_yonu(df)
    lg = (tr == 1) & ((df.close > p).astype(float).rolling(3).min() == 1); sg = (tr == -1) & ((df.close < p).astype(float).rolling(3).min() == 1)
    return _o(lg, sg, df.close < p, df.close > p)


@kayit("c-kartlar#24.5", "yalnız short: yeni zirve = Donchian(kanal_n=20) üst bandının kapanışla kırılması, sahte_kirilim (k=3) ile geri alınınca short")
def _(df):
    return _o(None, sahte_kirilim(df, donchian(df, V["kanal_n"])[0], 1))


@kayit("c-kartlar#27.0", "retest(+1) long (kırılan direnç destek), retest(-1) short (aşağı kırılım sonrası direnç)")
def _(df):
    return _o(retest(df, None, 1), retest(df, None, -1))


@kayit("c-kartlar#27.1", "S/R bölgesine (yakın_atr) gelince dönüş mumu: destekte boğa yutan|çekiç long, dirençte ayı yutan|kayan yıldız short; sinyal mumu kapanışından sonra giriş")
def _(df):
    sr = destek_direnc_seviyeleri(df); bu, ay = _don_mumu(df)
    return _o(_yak(df, sr.destek) & bu, _yak(df, sr.direnc) & ay)


@kayit("c-kartlar#28.3", "son bacağın %38.2/%50/%61.8 seviyelerinden birine yakın_atr içinde, bacak yönünde kapanış (tepki): yukarı bacak long (close>open), aşağı bacak short")
def _(df):
    f = fib_seviyeleri(df); yk = _yak(df, f.g382) | _yak(df, f.g500) | _yak(df, f.g618)
    return _o(yk & (f.yon == 1) & (df.close > df.open), yk & (f.yon == -1) & (df.close < df.open))


@kayit("c-kartlar#28.5", "ters_bas_omuz.sinyal/cift_dip.sinyal long, bas_omuz.sinyal/cift_tepe.sinyal short (boyun çizgisi kapanışla kırılımı)")
def _(df):
    lg, sg, _a, _b = _bilesik(df, [ters_bas_omuz(df), cift_dip(df)], [bas_omuz(df), cift_tepe(df)]); return _o(lg, sg)


@kayit("c-kartlar#30.1", "tepe/dip çapalı VWAP: son onaylı pivot dip'ten (long) / tepeden (short) başlayan kümülatif hacim ağırlıklı tipik fiyat; fiyat eğriye yakın_atr içine dönüp eğri üstünde/altında yönde kapanırsa giriş (çapa seçimi kartta yok -> son onaylı pivot)")
def _(df):
    s = son_pivotlar(df); al = _avwap(df, s.dip1_i); ah = _avwap(df, s.tepe1_i)
    return _o(_yak(df, al) & (df.close > al) & (df.close > df.open), _yak(df, ah) & (df.close < ah) & (df.close < df.open))


red("c-kartlar#32.1", "filtre: giriş yok (üst TF yön filtresi)")


@kayit("c-kartlar#32.5", "rol değişimi: retest(+1) + yönde kapanış long, retest(-1) + yönde short")
def _(df):
    return _o(_f(retest(df, None, 1)) & (df.close > df.open), _f(retest(df, None, -1)) & (df.close < df.open))


@kayit("c-kartlar#33.2", "kirilim (S/R, kapanışla) + hacim_teyidi (kart: son 20 mum ort. 1.5x); düşük hacimli aday reddedilir (giriş yok)")
def _(df):
    h = hacim_teyidi(df); return _o(kirilim(df, None, 1) & h, kirilim(df, None, -1) & h)


@kayit("c-kartlar#34.0", "fib_bolgesinde(0.33, 0.67) (kart %33-%67; %50 bu bandın içinde) + trend_yonu yönünde")
def _(df):
    lg, sg = _fib(df, 0.33, 0.67, trend=True); return _o(lg, sg)


@kayit("c-kartlar#34.3", "yalnız short: bas_omuz.sinyal (boyun kapanışla kırılımı); hedef: baş-boyun mesafesi kırılım noktasından aşağı (hedef kolonu, çıkış)")
def _(df):
    h = bas_omuz(df); return _o(None, h.sinyal, None, _hed_s(df, _f(h.sinyal), h.hedef))


@kayit("c-kartlar#36.3", "hacim_profili (son 50 bar, 24 dilim; TPO/oturum yok -> tipik fiyat hacim profili): önceki bar VAL'ine yakın + yönde kapanış long, VAH'a yakın short (geri dönüş kolu; kırılım kolu kodlanmadı)")
def _(df):
    hp = hacim_profili(df)
    return _o(_yak(df, hp.val.shift(1)) & (df.close > df.open), _yak(df, hp.vah.shift(1)) & (df.close < df.open))


@kayit("c-kartlar#38.2", "yalnız short: üst TF (_ust) range_tespit kutusu; kutu üstünün sahte_kirilim (k=3) ile geri alınması -> short; yön önyargısı bağımsız (long kolu kodlanmadı)")
def _(df):
    h = htf_uygula(df, _ust(df), range_tespit); ak = _f(h.aktif)
    return _o(None, sahte_kirilim(df, h.ust.astype(float).where(ak), 1))


@kayit("c-kartlar#38.3", "yalnız long: birikim(df).birikim aktif, bar SMA(ma_kisa=20)'ye değer (low<=SMA20) ve range alt yarısında (close<=range orta)")
def _(df):
    b = birikim(df); r = range_tespit(df)
    return _o(b.birikim & (df.low <= sma(df.close, V["ma_kisa"])) & (df.close <= r.orta))


@kayit("c-kartlar#38.4", "stop kümesi olay çalışması: birikim(df).spring (range alt kenarının altına iğne, içeride kapanış) long, upthrust short (aralık kenarında stop tetiklenmesi sonrası ters yön)")
def _(df):
    b = birikim(df); return _o(b.spring, b.upthrust)


red("c-kartlar#38.7", "saat penceresi (Z)")


@kayit("c-kartlar#41.0", "yapı bozulması = CHoCH (önceki dip/tepe kapanışla kırılır): choch==+1 long, -1 short (swing yapısı trend; bozulma dönüş sinyali)")
def _(df):
    c = choch(df); return _o(c == 1, c == -1)


@kayit("c-kartlar#41.4", "oran bölgesi kartta yok -> V standart 0.382-0.618: fib_bolgesinde(0.382,0.618) bacak yönünde long/short; mum/trend onayı kartta yok")
def _(df):
    lg, sg = _fib(df, 0.382, 0.618); return _o(lg, sg)


@kayit("c-kartlar#42.2", "S/R (pivot kümelenmesi) destek bölgesinde yönde kapanış long, direnç bölgesinde short (bounce); kırılım/sekme ayrımı yok, yalnız sekme kolu")
def _(df):
    sr = destek_direnc_seviyeleri(df)
    return _o(_yak(df, sr.destek) & (df.close > df.open), _yak(df, sr.direnc) & (df.close < df.open))


@kayit("c-kartlar#42.3", "formasyon birleşimi: ters_bas_omuz|cift_dip sinyali veya bayrak(df).yon==+1 long; bas_omuz|cift_tepe sinyali veya bayrak yon==-1 short; zigzag eşiği w = pivot_n=5 V")
def _(df):
    by = bayrak(df).yon; lg, sg, _a, _b = _bilesik(df, [ters_bas_omuz(df), cift_dip(df)], [bas_omuz(df), cift_tepe(df)])
    return _o(lg | (by == 1), sg | (by == -1))


@kayit("c-kartlar#42.4", "yuvarlak_dip(df).sinyal long, yuvarlak tepe = yuvarlak_dip(aynası).sinyal short; kartta eğri uydurma kalitesi eşiği var, ortak_b fincan tanımı kullanıldı")
def _(df):
    return _o(yuvarlak_dip(df).sinyal, yuvarlak_dip(_ayna(df)).sinyal)


@kayit("c-kartlar#43.1", "yalnız long: ters_bas_omuz.sinyal (boyun çizgisi kapanışla kırılımı); hedef orta dip-boyun mesafesi (hedef kolonu, çıkış)")
def _(df):
    h = ters_bas_omuz(df); return _o(h.sinyal, None, _hed_l(df, _f(h.sinyal), h.hedef), None)


@kayit("c-kartlar#43.2", "yalnız long: yuvarlak_dip(df).sinyal (kapanış sol kenarın üstüne = onaylanmış yukarı kırılım); kartta eğim için lineer regresyon var, ortak_b'de yok -> kullanılmadı")
def _(df):
    return _o(yuvarlak_dip(df).sinyal)


@kayit("c-kartlar#43.3", "yalnız long: yükselen çizgi (trend_cizgisi alt_egim>0, ardışık yükselen dipler) üzerinde dip teyidi = çizgiye yakın_atr içinde yükseliş mumu; çıkış: çizginin kapanışla aşağı kırılması (trendin bozulması)")
def _(df):
    tc = trend_cizgisi(df); yk = tc.alt_egim > 0
    return _o(yk & _yak(df, tc.alt) & (df.close > df.open), None, kirilim(df, tc.alt, -1, tc.alt_egim), None)


@kayit("c-kartlar#43.4", "yükselen üçgen (ucgen.yukselen) yukarı kırılımı long, alçalan üçgen (alcalan) aşağı kırılımı short; hacim daralması = SMA(hacim,20) önceki 20 barlık ortalamasından düşük; 'son temas sayısı' kartta sayı yok -> kullanılmadı")
def _(df):
    u = ucgen(df); vo = sma(df.volume, V["hacim_n"]); dar = vo.shift(1) < vo.shift(1 + V["hacim_n"])
    return _o(_f(u.yukselen.shift(1)) & (u.kirilim == 1) & dar, _f(u.alcalan.shift(1)) & (u.kirilim == -1) & dar)


red("c-kartlar#44.6", "tanımsız kavram: 'profil' (kartta tanım yok; profilin tersi yöndeki mum belirsiz)")
red("c-kartlar#45.2", "filtre: giriş yok (yalnız hedef: kanal genişliği)")


@kayit("c-kartlar#46.1", "çekiç + önceki bar trend_yonu==-1 + S/R desteğe yakın -> long; kayan yıldız + önceki trend_yonu==+1 + dirence yakın -> short")
def _(df):
    tr = trend_yonu(df).shift(1); sr = destek_direnc_seviyeleri(df)
    return _o(_f(cekic(df)) & (tr == -1) & _yak(df, sr.destek), _f(kayan_yildiz(df)) & (tr == 1) & _yak(df, sr.direnc))


@kayit("c-kartlar#47.0", "sahte_kirilim k=2 (kart '1-2 çubuk'): yukarı kırılım 2 bar içinde geri alınırsa short, aşağı kırılım long; 'bayrağa dönüşme' kodlanmadı")
def _(df):
    return _o(_sahte_sr(df, -1, 2)[0], _sahte_sr(df, 1, 2)[0])


red("c-kartlar#47.1", "filtre: giriş yok (yalnız hedef: ölçülü hareket)")


@kayit("c-kartlar#47.2", "ilk kırılım başarısız (sahte_kirilim) olduktan formasyon_bekleme=20 bar içinde aynı seviyenin aynı yönde tekrar kapanışla kırılması = ikinci giriş (yukarı long, aşağı short)")
def _(df):
    return _o(_ikinci(df, 1), _ikinci(df, -1))


@kayit("c-kartlar#50.0", "üst TF (_ust) arz_talep_bolgesi (htf_uygula): talep bölgesinde boğa yutan mum long, arz bölgesinde ayı yutan short; stop mumun ucu (kapanış)")
def _(df):
    h = htf_uygula(df, _ust(df), arz_talep_bolgesi)
    lg = bolgede(df, h.boga_alt, h.boga_ust) & boga_yutan(df); sg = bolgede(df, h.ayi_alt, h.ayi_ust) & ayi_yutan(df)
    return _o(lg, sg, _stop_l(df, lg, df.low), _stop_s(df, sg, df.high), stop_atr=50.0)


@kayit("c-kartlar#50.1", "arz_talep_bolgesi (baz tabanlı: 3 bar, 1.5 ATR + itki mumu): bölgeye (oluşum barı hariç) dönüp yönde kapanış: talep long, arz short; tek mumlu bölge karşılaştırması kodlanmadı")
def _(df):
    z = arz_talep_bolgesi(df)
    return _o(bolgede(df, z.boga_alt.shift(1), z.boga_ust.shift(1)) & (df.close > df.open), bolgede(df, z.ayi_alt.shift(1), z.ayi_ust.shift(1)) & (df.close < df.open))


red("c-kartlar#52.2", "filtre: giriş yok (geçici/dönüş sınıflandırması)")


@kayit("c-kartlar#53.0", "yalnız long: cift_dip.sinyal sonrası boyuna retest (_rt_ev, 20 bar) + yükseliş mumu (close>open); stop önceki dip altı (son pivot dip, kapanış); hedef 1:2/1:3 kartta R katı -> kodlanmadı, motor varsayılanı çıkışı; kart 15m-1h")
def _(df):
    cd = cift_dip(df); lg = _rt_ev(df, cd.sinyal, cd.boyun, 1) & (df.close > df.open); s = son_pivotlar(df)
    return _o(lg, None, _stop_l(df, lg, s.dip1), None, stop_atr=50.0)


@kayit("c-kartlar#53.1", "ucgen simetrik kırılımı sonrası kırılan çizgiye retest (_rt_ev) + onay mumu (yönde kapanış): yukarı kırılım long, aşağı short")
def _(df):
    u = ucgen(df); sim = _f(u.simetrik.shift(1))
    return _o(_rt_ev(df, sim & (u.kirilim == 1), u.ust.shift(1), 1) & (df.close > df.open), _rt_ev(df, sim & (u.kirilim == -1), u.alt.shift(1), -1) & (df.close < df.open))


@kayit("c-kartlar#53.2", "yalnız short: cift_tepe.sinyal (boyun/bölge altına inen ilk kapanış); 'arz bölgesi' koşulu ayrıca yok; stop en yüksek seviye üstü (tepe = 2*boyun - hedef, kapanış)")
def _(df):
    c = cift_tepe(df); sg = _f(c.sinyal)
    return _o(None, sg, None, _stop_s(df, sg, 2 * c.boyun - c.hedef), stop_atr=50.0)


red("c-kartlar#53.3", "saat penceresi (Z)")
red("c-kartlar#53.4", "tanımsız kavram: 1-2-3 seviye sayımı (kaçıncı seviye olduğu kartta/tanimlarda tanımlı değil)")


@kayit("c-kartlar#54.0", "esit_tepe_dip (esit_tol_atr=0.25) seviyesinin likidite_supurme ile (iğne+aynı mumda içeri kapanış) süpürülmesi: eşit dip -> long, eşit tepe -> short; stop süpürme mumu ucu (kapanış)")
def _(df):
    sf = likidite_supurme(df); e = esit_tepe_dip(df).shift(1); lg = (sf == 1) & _f(e.dip); sg = (sf == -1) & _f(e.tepe)
    return _o(lg, sg, _stop_l(df, lg, df.low), _stop_s(df, sg, df.high), stop_atr=50.0)


@kayit("c-kartlar#54.1", "seviyeler: önceki gün yüksek/düşük (onceki_seviyeler 'D') ve yuvarlak_sayi alt/ust; iğneyle aşılıp kapanış içeride: üst seviyeler short, alt seviyeler long; test edilmeden kesin kural kabul edilmez notu kartta")
def _(df):
    og = onceki_seviyeler(df, "D"); yv = yuvarlak_sayi(df); ust = yv.ust.shift(1); alt = yv.alt.shift(1)
    sg = ((df.high > og.yuksek) & (df.close < og.yuksek)) | ((df.high > ust) & (df.close < ust))
    lg = ((df.low < og.dusuk) & (df.close > og.dusuk)) | ((df.low < alt) & (df.close > alt))
    return _o(lg, sg)


red("c-kartlar#55.2", "filtre: giriş yok (yalnız hedef kümelenmesi)")


@kayit("c-kartlar#55.3", "trend_cizgisi (son iki pivottan, mutlak uca değil): düşen çizgi yukarı kırılımı long, yükselen çizgi aşağı kırılımı short")
def _(df):
    tc = trend_cizgisi(df)
    return _o((tc.ust_egim < 0) & kirilim(df, tc.ust, 1, tc.ust_egim), (tc.alt_egim > 0) & kirilim(df, tc.alt, -1, tc.alt_egim))


@kayit("c-kartlar#56.0", "bayrak(df): direk geri çekilmesi <= bayrak_geri=0.5 (kart %50) olan bayrak kırılımı: yon +1 long, -1 short")
def _(df):
    y = bayrak(df).yon; return _o(y == 1, y == -1)


red("c-kartlar#56.1", "filtre: giriş yok (formasyon geçersizlik kuralı)")
red("c-kartlar#56.2", "filtre: giriş yok (formasyon geçersizlik eşiği)")
red("c-kartlar#56.3", "filtre: giriş yok (sahte kırılım sayısı güven ayarı)")


@kayit("c-kartlar#56.4", "pin_bar + seviye konumu: alt fitil + (S/R desteğe yakın veya talep bölgesi) long, üst fitil + (dirence yakın veya arz bölgesi) short; bölge dışı sinyal yok")
def _(df):
    pb = pin_bar(df); sr = destek_direnc_seviyeleri(df); az = arz_talep_bolgesi(df)
    return _o((pb == 1) & (_yak(df, sr.destek) | bolgede(df, az.boga_alt, az.boga_ust)), (pb == -1) & (_yak(df, sr.direnc) | bolgede(df, az.ayi_alt, az.ayi_ust)))


@kayit("c-kartlar#56.6", "gün içi seviye = önceki gün yüksek/düşük (onceki_seviyeler 'D'): alt fitil pin_bar önceki gün düşüğüne yakın long, üst fitil pin_bar önceki gün yüksek'ine yakın short; kart 1m-5m")
def _(df):
    og = onceki_seviyeler(df, "D"); pb = pin_bar(df)
    return _o((pb == 1) & _yak(df, og.dusuk), (pb == -1) & _yak(df, og.yuksek))


@kayit("c-kartlar#57.4", "son bacağın %38.2/%50/%61.8 seviyelerine yakın_atr içinde bar: yukarı bacak long, aşağı bacak short (yakın girişler); 'iki bacaklı' koşulu kodlanmadı")
def _(df):
    f = fib_seviyeleri(df); yk = _yak(df, f.g382) | _yak(df, f.g500) | _yak(df, f.g618)
    return _o(yk & (f.yon == 1), yk & (f.yon == -1))


@kayit("c-kartlar#58.4", "range_kenari: alt kenar long, üst kenar short; hedef karşı sınır (giriş anındaki range üst/alt, çıkış); '1R' kartta stop mesafesi tanımsız -> kullanılmadı; kart 15m")
def _(df):
    rk = range_kenari(df); r = range_tespit(df); lg = rk == 1; sg = rk == -1
    return _o(lg, sg, _hed_l(df, lg, r.ust), _hed_s(df, sg, r.alt))


@kayit("c-kartlar#59.0", "kapanış onaylı kırılım: kirilim (S/R, kapanışla) long/short; iğneyle aşılanlar sinyal değil")
def _(df):
    return _o(kirilim(df, None, 1), kirilim(df, None, -1))


@kayit("c-kartlar#59.6", "yalnız short: bar S/R direncine yakın_atr içinde ve üstünde kapanamadı (close<=direnç); sonraki bar aşağı kapanış (close<open) -> short; stop test edilen tepe üstü (kapanış); kart 5m-15m")
def _(df):
    d = destek_direnc_seviyeleri(df).direnc.shift(1)
    test = _yak(df, d) & (df.close <= d); sg = test.shift(1, fill_value=False) & (df.close < df.open)
    return _o(None, sg, None, _stop_s(df, sg, df.high.shift(1)), stop_atr=50.0)


red("c-kartlar#60.1", "tanımsız kavram: '50 seviyesi' (50 SMA/%50 fib/yuvarlak 50 belirsiz; kartta tanım yok)")
red("c-kartlar#60.3", "filtre: giriş yok (analiz/hedef tahmini)")


@kayit("c-kartlar#61.0", "esit_tepe_dip likidite havuzu + likidite_supurme (iğneyle aşıp kapanışla geri dönüş): eşit dip long, eşit tepe short (54.0 ile aynı); stop süpürme mumu ucu")
def _(df):
    sf = likidite_supurme(df); e = esit_tepe_dip(df).shift(1); lg = (sf == 1) & _f(e.dip); sg = (sf == -1) & _f(e.tepe)
    return _o(lg, sg, _stop_l(df, lg, df.low), _stop_s(df, sg, df.high), stop_atr=50.0)


def _tesvik_bos(d, order_block_modu):
    sw = _f(likidite_supurme(d) == 1); b = V["formasyon_bekleme"]; y = yapi_kirilimi(d); up = (y.bos == 1) | (y.choch == 1)
    r = range_tespit(d)
    if order_block_modu:
        E = _sira(sw, up, b); ob = order_block(d)
        return _ilk_sonra(d, E, bolgede(d, ob.boga_alt, ob.boga_ust), b), ob.boga_alt
    sw = sw & _f(r.aktif); E = _sira(sw, up, b)
    ku = r.ust.where(sw).ffill(limit=2 * b); ka = r.alt.where(sw).ffill(limit=2 * b)
    return _ilk_sonra(d, E, (d.low <= ku) & (d.close > ka), b), None


@kayit("c-kartlar#61.4", "teşvik = likidite_supurme (range aktifken); ardından formasyon_bekleme=20 bar içinde karşı yönde yapı kırılımı (BOS/CHoCH); sonra birikim kutusunun (range_tespit üst/alt, süpürme anındaki) ilk geri çekilmesi (kutu üstüne dönüş) giriş; iki yön (ayna); stop kartta yok")
def _(df):
    return _simetri(df, lambda d: _tesvik_bos(d, False))


@kayit("c-kartlar#61.5", "teşvik süpürmesi (likidite_supurme) -> formasyon_bekleme=20 bar içinde karşı yapı kırılımı -> order_block bölgesine (mitigasyon) ilk geri çekilme girişi; stop bölge ötesi (kapanış); iki yön; kart 5m-1h")
def _(df):
    return _simetri(df, lambda d: _tesvik_bos(d, True))


@kayit("c-kartlar#62.7", "sahte_kirilim (k=3, kart 'ilk 1-3 mum'): yukarı kırılım geri alınırsa short, aşağı long (kırılım sahte kabul edilip çıkış/ters yön); kart 5m-15m")
def _(df):
    return _o(_sahte_sr(df, -1)[0], _sahte_sr(df, 1)[0])


@kayit("c-kartlar#63.1", "swing_yapisi: ikisi de yükselen tepe+dip = +1 long, ikisi de alçalan = -1 short (yalnız birinin bozulması dönüş sayılmaz: 0 durumu mevcut pozisyonu ters sinyale kadar tutar)")
def _(df):
    y = swing_yapisi(df); return _o(y == 1, y == -1)


@kayit("c-kartlar#64.1", "S/R seviyesinin pivot dokunuş sayısı >= 3 (kart: 3. test) iken kırılımı: direnç>=3 dokunuş kapanışla yukarı kırılırsa long, destek>=3 aşağı kırılırsa short")
def _(df):
    sr = destek_direnc_seviyeleri(df)
    return _o(kirilim(df, sr.direnc, 1) & (sr.direnc_dokunus.shift(1) >= 3), kirilim(df, sr.destek, -1) & (sr.destek_dokunus.shift(1) >= 3))


@kayit("c-kartlar#64.2", "yalnız long: düşen trend_cizgisi (ust_egim<0) kapanışla yukarı kırılımı ve kırılımdan sonra sahte_k=3 kapanış çizginin üstünde kalırsa ('kalıcı') giriş; 'uzun vadeli' = bu zaman diliminin çizgisi")
def _(df):
    tc = trend_cizgisi(df)
    return _o(_teyit(df, tc.ust.where(tc.ust_egim < 0), 1, V["sahte_k"], tc.ust_egim))


@kayit("c-kartlar#64.4", "yuvarlak_sayi önceki bar seviyesine yakın_atr içinde red: seviye üstünde kapanış long, altında short (53.0 ile aynı); kart 1m-5m")
def _(df):
    return _o(*_yuv_red(df))


red("c-kartlar#65.0", "filtre: giriş yok (yapı gücü etiketi/ML özelliği)")


@kayit("c-kartlar#65.1", "fvg (3 mum boşluk) bölgesi; yapı kırılımı (BOS/CHoCH) formasyon_bekleme=20 bar içinde olmuş ve fiyat boşluğun orta noktasına dönünce (low<=orta, close>alt) giriş; stop son swing (son pivot dip, kapanış); iki yön")
def _(df):
    def f(d):
        fv = fvg(d); y = yapi_kirilimi(d); up = ((y.bos == 1) | (y.choch == 1)).astype(float).rolling(V["formasyon_bekleme"]).max() > 0
        sig = up & (d.low <= (fv.boga_alt + fv.boga_ust) / 2) & (d.close > fv.boga_alt)
        return _ilk(sig), son_pivotlar(d).dip1
    return _simetri(df, f)


@kayit("c-kartlar#65.2", "CHoCH sonrası order_block bölgesine ilk dokunuş (aynı CHoCH'tan sonra formasyon_bekleme=20 bar içinde, daha önce dokunulmamış): choch==+1 -> boğa OB'ye giriş long, ayna short; stop bölge altı (kapanış)")
def _(df):
    def f(d):
        ob = order_block(d)
        return _ilk_sonra(d, yapi_kirilimi(d).choch == 1, bolgede(d, ob.boga_alt, ob.boga_ust), V["formasyon_bekleme"]), ob.boga_alt
    return _simetri(df, f)


@kayit("c-kartlar#66.3", "yalnız long: retest(+1) (kırılan direnç destek) + hacim_teyidi (1.5x, 20 bar) ile sıçrama; kart long teyidini tarif ediyor")
def _(df):
    return _o(_f(retest(df, None, 1)) & hacim_teyidi(df))


@kayit("c-kartlar#67.0", "yalnız long: order_block(df) boğa bölgesine dönüş + yükseliş mumu (close>open); stop bölge altı (kapanış); giriş bölgenin üst sınırında tepkide")
def _(df):
    ob = order_block(df); lg = bolgede(df, ob.boga_alt, ob.boga_ust) & (df.close > df.open)
    return _o(lg, None, _stop_l(df, lg, ob.boga_alt), None, stop_atr=50.0)


@kayit("c-kartlar#67.1", "likidite_supurme (sweep); sweep'ten sonra sahte_k=3 bar içinde ters yönde yapı kırılımı (S/R değil son pivot tepe/dip kapanışla kırılımı), kırılımdan sonra retest (_rt_ev); stop sweep ekstremumu (kapanış); iki yön; kart 15m+1h")
def _(df):
    def f(d):
        sf = _f(likidite_supurme(d) == 1); s = son_pivotlar(d); kir = _f(kirilim(d, s.tepe1, 1))
        ev = kir & (sf.astype(float).rolling(V["sahte_k"] + 1).max() > 0)
        return _rt_ev(d, ev, s.tepe1.shift(1), 1), d.low.where(sf).ffill()
    return _simetri(df, f)


@kayit("c-kartlar#67.2", "fib_bolgesinde(0.62, 0.79) (kart band) VE order_block bölgesiyle çakışma: boğa bacak + boğa OB long, ayı bacak + ayı OB short; '0.705' özel seviyesi kullanılmadı (band içinde); giriş bandı dışı atlanır")
def _(df):
    fb = fib_bolgesinde(df, 0.62, 0.79); ob = order_block(df)
    return _o((fb == 1) & bolgede(df, ob.boga_alt, ob.boga_ust), (fb == -1) & bolgede(df, ob.ayi_alt, ob.ayi_ust))


@kayit("c-kartlar#67.3", "breaker = order_block'un kapanışla delinmesi sonrası karşı yönde retest: boğa OB alt sınırının aşağı kırılıp (retest(-1)) geri dönüp reddedilmesi short; ayı OB üst sınırı yukarı kırılıp retest long (tanimlar: order_block + karşı yön retest)")
def _(df):
    ob = order_block(df)
    return _o(retest(df, ob.ayi_ust, 1), retest(df, ob.boga_alt, -1))


@kayit("c-kartlar#67.5", "order_block bölgesine ilk dönüş (kenar): boğa OB long, ayı OB short; hedef/stop kartta likidite/karşı taraf (kodlanmadı, motor varsayılanı); kart 1m-5m")
def _(df):
    ob = order_block(df)
    return _o(_ilk(bolgede(df, ob.boga_alt, ob.boga_ust)), _ilk(bolgede(df, ob.ayi_alt, ob.ayi_ust)))


@kayit("c-kartlar#68.1", "likidite_supurme (swing dip/tepe iğnesi + içeri kapanış): +1 long, -1 short; stop koşu mumu ucu (kapanış)")
def _(df):
    return _sfp(df, hedef=False)


@kayit("c-kartlar#68.7", "bar eski pivot tepeye (long) / dibe (short) yakın_atr içinde ve itki_mumu (hızlanma) aynı yönde + trend_yonu yönünde: long/short")
def _(df):
    s = son_pivotlar(df); it = itki_mumu(df); tr = trend_yonu(df)
    return _o((it == 1) & (tr == 1) & _yak(df, s.tepe1.shift(1)), (it == -1) & (tr == -1) & _yak(df, s.dip1.shift(1)))


@kayit("c-kartlar#70.0", "yuvarlak_sayi önceki bar seviyesine yakın_atr içinde tepki: seviye üstünde kapanış long, altında short (53.0 ile aynı; bölge genişliği yakin_atr); kart 1h-4h seviye / 15m giriş")
def _(df):
    return _o(*_yuv_red(df))


red("c-kartlar#70.3", "filtre: giriş yok (üst TF seviye yakınlığı filtresi)")


@kayit("c-kartlar#70.5", "hacimsiz kırılım (kirilim & ~hacim_teyidi) seviyeyi sahte_k=3 bar içinde geri bırakırsa ters yön: yukarı kırılım geri alınınca short, aşağı kırılım geri alınınca long")
def _(df):
    sr = destek_direnc_seviyeleri(df); h = hacim_teyidi(df)
    return _o(_sahte_ev(df, kirilim(df, sr.destek, -1) & ~h, sr.destek.shift(1), -1), _sahte_ev(df, kirilim(df, sr.direnc, 1) & ~h, sr.direnc.shift(1), 1))


red("c-kartlar#71.1", "filtre: giriş yok (premium/discount filtresi)")


@kayit("c-kartlar#71.4", "üst TF (_ust) yapı kırılımı (yapi_kirilimi.yon değişimi) son formasyon_bekleme=20 barda; B = range_tespit kutusu aktif; kutu üstü kapanışla ve itki_mumu ile kırılınca giriş; stop kutu alt (kapanış); iki yön (ayna)")
def _(df):
    def f(d):
        hy = htf_uygula(d, _ust(d), lambda h: yapi_kirilimi(h).yon)
        ev = (hy == 1) & (hy.shift(1) != 1); rec = ev.astype(float).rolling(V["formasyon_bekleme"]).max() > 0
        r = range_tespit(d)
        return rec & r.aktif & (itki_mumu(d) == 1) & (d.close > r.ust), r.alt
    return _simetri(df, f)


@kayit("c-kartlar#72.0", "yalnız short (kart 'yukarı trendde ... short'): CHoCH ile kırılan dip seviyesine retest (_rt_ev); long sürümü = aynası, kodlanmadı; QML tanımı görsel -> choch + retest")
def _(df):
    def f(d):
        s = son_pivotlar(d); return _rt_ev(d, yapi_kirilimi(d).choch == 1, s.tepe1.shift(1), 1)
    return _o(None, f(_ayna(df)))


@kayit("c-kartlar#72.1", "likidite_supurme barını (önceki bar) izleyen yutan mum (boga_yutan/ayi_yutan) kapanışı giriş; stop süpürme mumunun ucu (kapanış); iki yön")
def _(df):
    sf = likidite_supurme(df); lg = (sf.shift(1) == 1) & boga_yutan(df); sg = (sf.shift(1) == -1) & ayi_yutan(df)
    return _o(lg, sg, _stop_l(df, lg, df.low.shift(1)), _stop_s(df, sg, df.high.shift(1)), stop_atr=50.0)


@kayit("c-kartlar#72.2", "sıkışma = range_tespit; birikim.spring (alt kenar iğnesi) sonrası formasyon_bekleme=20 bar içinde kutu üstünün kapanışla kırılımı long; upthrust sonrası kutu altı kırılımı short (CPLQ: likidite alımının ters yönüne kırılım)")
def _(df):
    def f(d):
        b = birikim(d); r = range_tespit(d)
        return _f(kirilim(d, r.ust.where(b.spring).ffill(limit=V["formasyon_bekleme"]), 1)), None
    return _simetri(df, f)


@kayit("c-kartlar#72.3", "3-drive: zigzag 3 ardışık aynı yönlü itki-düzeltme (tepeler p1>p3>p5, dipler p2>p4) -> son tepe onayında short; aşağı 3-drive -> long; 'eşit bacak' sayısal tanım yok -> kullanılmadı")
def _(df):
    return _simetri(df, _uc_drive)


@kayit("c-kartlar#72.4", "bayrak(df): Flag A kırılımından sonra formasyon_bekleme=20 bar içinde ikinci bayrak (Flag B) kırılımı aynı yönde -> giriş (bayrak limit seviyesi/ters dönüş detayı kodlanmadı)")
def _(df):
    y = bayrak(df).yon; b = V["formasyon_bekleme"]
    return _o(_sira(y == 1, y == 1, b), _sira(y == -1, y == -1, b))


red("c-kartlar#72.5", "tanımsız kavram: IQM (görmezden gelinen QM bölgesi; kitapta bölge tanımı yok)")


@kayit("c-kartlar#72.6", "DM Shadow = pin_bar fitil aralığı bölgesi (alt fitil: [low, gövde altı] talep; üst fitil: arz); bölge kapanışla delinene kadar aktif; bölgeye ilk dönüş giriş (alt fitil long, üst fitil short; ters yön: bölge destek/direnç)")
def _(df):
    z = _iki_yon(df, lambda d: _bolge_izle(d, pin_bar(d) == 1, d.low, d[["open", "close"]].min(axis=1)))
    return _o(_ilk(bolgede(df, z.boga_alt.shift(1), z.boga_ust.shift(1))), _ilk(bolgede(df, z.ayi_alt.shift(1), z.ayi_ust.shift(1))))


red("c-kartlar#73.0", "filtre: giriş yok (kademeli zaman dilimi hizalaması, giriş tetikleyicisi yok)")


@kayit("c-kartlar#73.2", "kirilim (S/R, kapanışla) + hacim_teyidi (1.5x, 20 bar) + itki_mumu (fiyat hızı) aynı yönde: devam olasılığı artar -> kırılım yönünde giriş; eşikler V; kart 1m-5m")
def _(df):
    h = hacim_teyidi(df); it = itki_mumu(df)
    return _o(kirilim(df, None, 1) & h & (it == 1), kirilim(df, None, -1) & h & (it == -1))


@kayit("c-kartlar#77.4", "ucgen simetrik kırılımı (kapanışla) VEYA cift_dip/cift_tepe boyun kırılımı: yukarı long, aşağı short; kırılım mumu kapanışında giriş")
def _(df):
    u = ucgen(df); sim = _f(u.simetrik.shift(1))
    return _o((sim & (u.kirilim == 1)) | _f(cift_dip(df).sinyal), (sim & (u.kirilim == -1)) | _f(cift_tepe(df).sinyal))


red("c-kartlar#78.3", "tanımsız kavram: Alligator eğim ayrışması (hangi çizginin eğiminin osilatör alınacağı kartta yok; Alligator ortak.py'de tanımlı değil)")


@kayit("a-kartlar#347.3", "likidite_supurme (önceki belirgin pivot tepe/dip hafifçe aşılıp aynı mumda geri dönüş): +1 long, -1 short (ters yönde giriş); stop süpürme ucu")
def _(df):
    return _sfp(df, hedef=False)
