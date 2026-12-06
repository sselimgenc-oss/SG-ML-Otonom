"""A_6 kitap kartı stratejileri (otomatik üretim sonrası elle düzenlendi)."""
from ortak import *
STRATEJILER, KODLANMADI, NOT = {}, {}, {}
P = "d-kartlar#"


def kayit(kid, nt):
    def d(f):
        STRATEJILER[P + kid] = f
        NOT[P + kid] = nt
        return f
    return d


def _f(x):
    return x.fillna(False).astype(bool)


def _seviye(sig, deger):
    """Sinyal barındaki değeri sonraki barlara taşır (yalnız geçmişe doğru)."""
    return deger.where(sig).ffill()


def _dusus(df):
    """Düşüş trendi: ortak.trend_yonu == -1 (kartta trend tanımı yok)."""
    return trend_yonu(df) == -1


def _yukselis(df):
    return trend_yonu(df) == 1


def _hacim_ort(df, n=None):
    return sma(df.volume, n or V["hacim_n"])


def _sikisma(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    bw = (up - lo) / mid
    return bw <= bw.rolling(V["n_bar"]).min(), lo, mid, up


def _yildiz(df, bosluk):
    """Sabah/akşam yıldızı. 'güçlü/küçük' gövde: ortalama gövdeye (n_bar) göre."""
    g = govde(df); ab = sma(g, V["n_bar"])
    o1, c1, g1, a1 = df.open.shift(2), df.close.shift(2), g.shift(2), ab.shift(2)
    o2, c2, g2 = df.open.shift(1), df.close.shift(1), g.shift(1)
    o3, c3, g3 = df.open, df.close, g
    ust2 = pd.concat([o2, c2], axis=1).max(axis=1); alt2 = pd.concat([o2, c2], axis=1).min(axis=1)
    sabah = (c1 < o1) & (g1 > a1) & (g2 < a1) & (c3 > o3)
    aksam = (c1 > o1) & (g1 > a1) & (g2 < a1) & (c3 < o3)
    if bosluk:
        sabah = sabah & (ust2 < c1) & (g3 > a1)
        aksam = aksam & (alt2 > c1) & (g3 > a1)
    return _f(sabah), _f(aksam)


# ---------------------------------------------------------------- 1145.3
@kayit("1145.3", "ortalama=SMA(ma_kisa=20); uzaklik=atr_kat(2.0)*ATR; hacim esigi=hacim_kat(1.5)*SMA(hacim,hacim_n=20); yalniz short (satis sinyali)")
def s_1145_3(df):
    a = atr(df)
    ks = (df.close - sma(df.close, V["ma_kisa"]) > V["atr_kat"] * a) & (df.volume > V["hacim_kat"] * _hacim_ort(df))
    return {"short_giris": _f(ks)}


# ---------------------------------------------------------------- 1162.4
@kayit("1162.4", "RSI(3); 'asiri bolge kesisimi' = bolgeden cikis: yukari_kesti(rsi_alt=30) long, asagi_kesti(rsi_ust=70) short; kart kisa zaman dilimi")
def s_1162_4(df):
    r = rsi(df.close, 3)
    return {"long_giris": _f(yukari_kesti(r, V["rsi_alt"])), "short_giris": _f(asagi_kesti(r, V["rsi_ust"]))}


# ---------------------------------------------------------------- 1179.0
@kayit("1179.0", "MA=SMA(ma_uzun=50) (kartta periyot yok); stop=son onayli swing dibi/tepesi (pivot_n=5) kapanisla kirilinca cikis (long_cikis/short_cikis)")
def s_1179_0(df):
    m = sma(df.close, V["ma_uzun"])
    dip = pivot_dip(df, V["pivot_n"]).ffill(); tepe = pivot_tepe(df, V["pivot_n"]).ffill()
    return {"long_giris": _f(df.close > m), "short_giris": _f(df.close < m),
            "long_cikis": _f(df.close < dip), "short_cikis": _f(df.close > tepe)}


# ---------------------------------------------------------------- 1179.1
@kayit("1179.1", "SMA(ma_kisa=20)/SMA(ma_uzun=50) (kartta periyot ve SMA/SMMA/WMA secimi yok, SMA alindi); ters kesisimde cikis (ters sinyal)")
def s_1179_1(df):
    k, u = sma(df.close, V["ma_kisa"]), sma(df.close, V["ma_uzun"])
    return {"long_giris": _f(yukari_kesti(k, u)), "short_giris": _f(asagi_kesti(k, u))}


# ---------------------------------------------------------------- 1179.2
@kayit("1179.2", "BB(bb_n=20,bb_k=2.0), RSI(14) rsi_alt=30/rsi_ust=70; 'banda inme' = kapanis bant disinda; cikis orta banda donuste; kart kisa zaman dilimi")
def s_1179_2(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); r = rsi(df.close, V["rsi_n"])
    return {"long_giris": _f((df.close < lo) & (r < V["rsi_alt"])), "short_giris": _f((df.close > up) & (r > V["rsi_ust"])),
            "long_cikis": _f(df.close >= mid), "short_cikis": _f(df.close <= mid)}


# ---------------------------------------------------------------- 1179.3
@kayit("1179.3", "VWAP=yuvarlanan VWAP(bb_n=20); bant=VWAP +- bb_k(2.0)*std(kapanis,20); StokRSI=RSI(14)'in sto_k=14 pencereli stokastigi, esik sto_alt=20/sto_ust=80; cikis VWAP'a donuste; kart kisa zaman dilimi")
def s_1179_3(df):
    vw = vwap_roll(df, V["bb_n"]); sd = df.close.rolling(V["bb_n"]).std()
    r = rsi(df.close, V["rsi_n"]); ll = r.rolling(V["sto_k"]).min(); hh = r.rolling(V["sto_k"]).max()
    sr = 100 * (r - ll) / (hh - ll).replace(0, np.nan)
    return {"long_giris": _f((df.close < vw - V["bb_k"] * sd) & (sr < V["sto_alt"])),
            "short_giris": _f((df.close > vw + V["bb_k"] * sd) & (sr > V["sto_ust"])),
            "long_cikis": _f(df.close >= vw), "short_cikis": _f(df.close <= vw)}


# ---------------------------------------------------------------- 1179.5
@kayit("1179.5", "SMA(ma_kisa=20)/SMA(ma_uzun=50) kesisimi; 'birkac dakikada kapat' kodlanmadi (ters sinyal/varsayilan cikis); kart kisa zaman dilimi (1m)")
def s_1179_5(df):
    k, u = sma(df.close, V["ma_kisa"]), sma(df.close, V["ma_uzun"])
    return {"long_giris": _f(yukari_kesti(k, u)), "short_giris": _f(asagi_kesti(k, u))}


# ---------------------------------------------------------------- 1180.5
@kayit("1180.5", "'ATR'nin cok ustunde' = tek bar dususu > atr_kat(2.0)*ATR(onceki bar); sabit zamanli cikis n_bar(20) bar sonra (sinyalin n_bar gecikmesi, yaklasik); yalniz long")
def s_1180_5(df):
    a = atr(df)
    g = _f((df.close - df.close.shift(1)) < -V["atr_kat"] * a.shift(1))
    return {"long_giris": g, "long_cikis": g.shift(V["n_bar"], fill_value=False)}


# ---------------------------------------------------------------- 1190.2
@kayit("1190.2", "M=mom_n(20); k=atr_kat(2.0); hacim zirvesi = onceki barin hacmi, ondan onceki hacim_n(20) barin en yuksegini asiyor; ilk donus mumu = ters renkli bar")
def s_1190_2(df):
    a = atr(df).shift(1); M = V["mom_n"]
    yuk = (df.close.shift(1) - df.close.shift(1 + M)) > V["atr_kat"] * a
    dus = (df.close.shift(1) - df.close.shift(1 + M)) < -V["atr_kat"] * a
    zirve = df.volume.shift(1) >= df.volume.shift(2).rolling(V["hacim_n"]).max()
    return {"short_giris": _f(yuk & zirve & (df.close < df.open)), "long_giris": _f(dus & zirve & (df.close > df.open))}


# ---------------------------------------------------------------- 1206.1
@kayit("1206.1", "long: cekic (oran 2.0, ortak varsayilan) veya boga yutan; short: kayan yildiz veya ayi yutan; doji yonsuz oldugu icin kodlanmadi; kart kisa zaman dilimi (15m)")
def s_1206_1(df):
    return {"long_giris": _f(cekic(df) | boga_yutan(df)), "short_giris": _f(kayan_yildiz(df) | ayi_yutan(df))}


# ---------------------------------------------------------------- 1212.1
@kayit("1212.1", "yutan mumun kendisi onay mumu alindi; kapanis araligin ust 1/3 (boga) / alt 1/3 (ayi) bolgesinde")
def s_1212_1(df):
    r = df.high - df.low
    return {"long_giris": _f(boga_yutan(df) & (df.close >= df.low + 2 / 3 * r)),
            "short_giris": _f(ayi_yutan(df) & (df.close <= df.low + 1 / 3 * r))}


# ---------------------------------------------------------------- 1216.0
@kayit("1216.0", "yalniz long; D gunu: 2 ust uste dusen kapanis, acilis gun araliginin ust %25'inde, kapanis alt %25'inde; D+1: acilis D dusugunun altinda, kapanis ustunde -> sinyal D+1 kapanisinda (kartta 'biraz ustunden alim' yok); stop: kapanis D dusugunun altina inerse cikis; kart gun ici/hisse gap'i, BTC 7/24 oldugundan yaklasik")
def s_1216_0(df):
    r = (df.high - df.low).replace(0, np.nan)
    iki = (df.close < df.close.shift(1)) & (df.close.shift(1) < df.close.shift(2))
    d = iki & (df.open >= df.low + 0.75 * r) & (df.close <= df.low + 0.25 * r)
    sig = d.shift(1, fill_value=False) & (df.open < df.low.shift(1)) & (df.close > df.low.shift(1))
    sig = _f(sig)
    lvl = _seviye(sig, df.low.shift(1))
    return {"long_giris": sig, "long_cikis": _f(df.close < lvl)}


# ---------------------------------------------------------------- 1217.4
@kayit("1217.4", "RSI(14) rsi_alt=30/rsi_ust=70 ve alt/ust Bollinger(20,2.0) bandina dokunus (low<=alt, high>=ust)")
def s_1217_4(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); r = rsi(df.close, V["rsi_n"])
    return {"long_giris": _f((r < V["rsi_alt"]) & (df.low <= lo)), "short_giris": _f((r > V["rsi_ust"]) & (df.high >= up))}


# ---------------------------------------------------------------- 1219.3
@kayit("1219.3", "yeni zirve = high > onceki kanal_n(20) bar en yuksegi (Donchian) ve kapanis < onceki kapanis -> short; tersi long; hacim artisi = hacim > onceki bar hacmi")
def s_1219_3(df):
    ust, alt = donchian(df, V["kanal_n"]); h = df.volume > df.volume.shift(1)
    return {"short_giris": _f((df.high > ust) & (df.close < df.close.shift(1)) & h),
            "long_giris": _f((df.low < alt) & (df.close > df.close.shift(1)) & h)}


# ---------------------------------------------------------------- 1238.1
@kayit("1238.1", "MA5=SMA(5), MA10=SMA(10); 'bant'=Bollinger(20,2.0) (kartta bant tanimi yok); ikisi de ust bandin disinda -> long (momentum), alt bandin disinda -> short; N mum getiri olcumu kodlanmadi")
def s_1238_1(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); m5, m10 = sma(df.close, 5), sma(df.close, 10)
    return {"long_giris": _f((m5 > up) & (m10 > up)), "short_giris": _f((m5 < lo) & (m10 < lo))}


# ---------------------------------------------------------------- 1240.2
@kayit("1240.2", "'uzun' = govde > SMA(govde,n_bar=20); 'kucuk' = govde < ilk mumun ortalama-oncesi uzun esigi; dusus/yukselis trendi = ortak.trend_yonu -1/+1 (1. mumda); uc mum: 1 uzun ters, 2 gövdesi 1. gövde icinde kapanan kucuk, 3 1. mumun acilisini asan kapanis")
def s_1240_2(df):
    g = govde(df); ab = sma(g, V["n_bar"])
    o1, c1, g1, a1 = df.open.shift(2), df.close.shift(2), g.shift(2), ab.shift(2)
    o2, c2, g2 = df.open.shift(1), df.close.shift(1), g.shift(1)
    tr_ = trend_yonu(df).shift(2)
    boga = (c1 < o1) & (g1 > a1) & (c2 > o2) & (g2 < a1) & (c2 < o1) & (o2 >= c1) & (df.close > df.open) & (df.close > o1) & (tr_ == -1)
    ayi = (c1 > o1) & (g1 > a1) & (c2 < o2) & (g2 < a1) & (c2 > o1) & (o2 <= c1) & (df.close < df.open) & (df.close < o1) & (tr_ == 1)
    return {"long_giris": _f(boga), "short_giris": _f(ayi)}


# ---------------------------------------------------------------- 1261.1
@kayit("1261.1", "N=n_bar(20); dusus > atr_kat(2.0)*ATR; hacim artisi = hacim > hacim_kat(1.5)*SMA(hacim,20); yalniz long")
def s_1261_1(df):
    a = atr(df)
    k = ((df.close.shift(V["n_bar"]) - df.close) > V["atr_kat"] * a) & (df.volume > V["hacim_kat"] * _hacim_ort(df))
    return {"long_giris": _f(k)}


# ---------------------------------------------------------------- 1270.4
@kayit("1270.4", "N=hacim_n(20); k=3 (kartta 'or. 3x'); yon = mum rengi (kapanis>acilis long, <acilis short); M mum sonrasi olcum kodlanmadi (varsayilan cikis)")
def s_1270_4(df):
    s = df.volume > 3 * _hacim_ort(df)
    return {"long_giris": _f(s & (df.close > df.open)), "short_giris": _f(s & (df.close < df.open))}


# ---------------------------------------------------------------- 1271.2
@kayit("1271.2", "'ortalamadan belirli std uzakligi' = Bollinger(bb_n=20,bb_k=2.0) disinda kapanis; ters yonde giris; cikis orta banda donuste")
def s_1271_2(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    return {"long_giris": _f(df.close < lo), "short_giris": _f(df.close > up),
            "long_cikis": _f(df.close >= mid), "short_cikis": _f(df.close <= mid)}


# ---------------------------------------------------------------- 1286.1
@kayit("1286.1", "EMA20/SMA20 kesisimi (kartta 20); RSI14 >= 50 (kartta); RSI onayi yoksa bir sonraki mumda onay aranir (kesisim barinda onay yoksa bir sonraki bar)")
def s_1286_1(df):
    e, s = ema(df.close, 20), sma(df.close, 20); r = rsi(df.close, 14)
    yk = yukari_kesti(e, s); ak = asagi_kesti(e, s)
    lc = (df.close > e) & (r >= 50); sc = (df.close < e) & (r <= 50)
    long_ = lc & (yk | (yk.shift(1, fill_value=False) & ~lc.shift(1, fill_value=False)))
    short_ = sc & (ak | (ak.shift(1, fill_value=False) & ~sc.shift(1, fill_value=False)))
    return {"long_giris": _f(long_), "short_giris": _f(short_)}


# ---------------------------------------------------------------- 1289.1
@kayit("1289.1", "trend = ortak.trend_yonu (kartta trend tanimi yok); Stokastik %K(sto_k=14): 20 (kartta) ustune kesis long, 80 (kartta) altina kesis short")
def s_1289_1(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"])
    return {"long_giris": _f(yukari_kesti(k, 20) & _yukselis(df)), "short_giris": _f(asagi_kesti(k, 80) & _dusus(df))}


# ---------------------------------------------------------------- 1290.0
@kayit("1290.0", "cep pivotu: yukselis gunu hacmi onceki 10 barin dusus gunlerinin (kapanis<onceki kapanis) tum hacimlerinden buyuk; kapanis SMA10 veya SMA50 ustunde ('veya'=ikisinden biri); konsolidasyon tercihi kodlanmadi; yalniz long")
def s_1290_0(df):
    dv = df.volume.where(df.close < df.close.shift(1))
    dmax = dv.shift(1).rolling(10, min_periods=1).max()
    s = (df.close > df.close.shift(1)) & (df.volume > dmax) & ((df.close > sma(df.close, 10)) | (df.close > sma(df.close, 50)))
    return {"long_giris": _f(s)}


# ---------------------------------------------------------------- 1290.1
@kayit("1290.1", "gap = acilis - onceki kapanis >= 0.75*SMA(TR,40)(onceki bar); hacim >= 1.5*SMA(hacim,50)(onceki 50 bar); stop = gap gunu dusugu - %2 tolerans (kartta %2-3, alt sinir) kapanisla; yalniz long; kart 1d hisse, BTC'de gap kucuk")
def s_1290_1(df):
    atr40 = true_range(df).rolling(40).mean().shift(1)
    s = _f((df.open > df.close.shift(1)) & ((df.open - df.close.shift(1)) >= 0.75 * atr40) & (df.volume >= 1.5 * df.volume.rolling(50).mean().shift(1)))
    lvl = _seviye(s, df.low)
    return {"long_giris": s, "long_cikis": _f(df.close < lvl * 0.98)}


# ---------------------------------------------------------------- 1324.2
@kayit("1324.2", "kirilim = Donchian kanal_n(20) disinda kapanis (kartta kirilim tanimi yok); hacim > hacim_kat(1.5)*SMA(hacim,20) (kartta 20 mum, kat varsayilan)")
def s_1324_2(df):
    ust, alt = donchian(df, V["kanal_n"]); h = df.volume > V["hacim_kat"] * _hacim_ort(df, 20)
    return {"long_giris": _f((df.close > ust) & h), "short_giris": _f((df.close < alt) & h)}


# ---------------------------------------------------------------- 1332.5
@kayit("1332.5", "onceki bar kapanisi Bollinger(20,2.0) disinda; bu bar gövdesi icerde donen mum (ters renk) ve kapanis bandin icinde; cikis orta banda donuste (kart: orta banda dogru)")
def s_1332_5(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    sh = (df.close.shift(1) > up.shift(1)) & (df.close < df.open) & (df.close < up)
    lg = (df.close.shift(1) < lo.shift(1)) & (df.close > df.open) & (df.close > lo)
    return {"long_giris": _f(lg), "short_giris": _f(sh), "long_cikis": _f(df.close >= mid), "short_cikis": _f(df.close <= mid)}


# ---------------------------------------------------------------- 1370.1
@kayit("1370.1", "hacim z-skoru (hacim_n=20) > bb_k(2.0) ve |kapanis-EMA(ma_kisa=20)| > atr_kat(2.0)*ATR; EMA ustundeyse short, altindaysa long (ters yonlu geri donus adayi); kartta esikler yok")
def s_1370_1(df):
    z = (df.volume - _hacim_ort(df)) / df.volume.rolling(V["hacim_n"]).std()
    e = ema(df.close, V["ma_kisa"]); a = atr(df)
    k = z > V["bb_k"]
    return {"short_giris": _f(k & ((df.close - e) > V["atr_kat"] * a)), "long_giris": _f(k & ((e - df.close) > V["atr_kat"] * a))}


# ---------------------------------------------------------------- 1381.5
@kayit("1381.5", "Bollinger(20,2.0) disina kapanis -> 20 SMA yonunde; hedef=orta bant (kapanisla), stop=sinyal barinin ucu (long: sinyal bari dusugu, short: yuksegi) kapanisla; kart kisa zaman dilimi")
def s_1381_5(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    lg = _f(df.close < lo); sg = _f(df.close > up)
    return {"long_giris": lg, "short_giris": sg,
            "long_cikis": _f((df.close >= mid) | (df.close < _seviye(lg, df.low).shift(1))),
            "short_cikis": _f((df.close <= mid) | (df.close > _seviye(sg, df.high).shift(1)))}


# ---------------------------------------------------------------- 1387.0
@kayit("1387.0", "N=n_bar(20): hammer'dan onceki barin kapanisi N bar onceki kapanisin altinda; hammer: cekic(oran=2.0) ve gercek govde araligin ust 1/3'unde; onay mumu = sonraki mumun kapanisi hammer'in yuksegini asar (kartta onay tanimi yok); yalniz long")
def s_1387_0(df):
    r = df.high - df.low
    h = cekic(df, 2.0) & (df[["open", "close"]].min(axis=1) >= df.low + 2 / 3 * r)
    dus = df.close.shift(1) < df.close.shift(1 + V["n_bar"])
    return {"long_giris": _f(h.shift(1, fill_value=False) & dus.shift(1, fill_value=False) & (df.close > df.high.shift(1)))}


# ---------------------------------------------------------------- 1401.2
@kayit("1401.2", "'volatilite bandi' = Bollinger(bb_n=20,bb_k=2.0) (kartta bant/esik yok); disinda kapanis -> ters yon; kart kisa zaman dilimi")
def s_1401_2(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    return {"long_giris": _f(df.close < lo), "short_giris": _f(df.close > up)}


# ---------------------------------------------------------------- 1406.0
@kayit("1406.0", "pin bar: cekic/kayan_yildiz (fitil >= 2x govde = ortak oran 2.0, kartta oran yok); uzun alt fitil -> long, uzun ust fitil -> short")
def s_1406_0(df):
    return {"long_giris": _f(cekic(df)), "short_giris": _f(kayan_yildiz(df))}


# ---------------------------------------------------------------- 1406.1
@kayit("1406.1", "ic mum (ortak ic_mum) bir onceki barda; sonraki barin kapanisi ana mumun (iki bar once) yuksegini/dusugunu asar; iptal/stop kartta yok (varsayilan)")
def s_1406_1(df):
    im = ic_mum(df).shift(1, fill_value=False)
    return {"long_giris": _f(im & (df.close > df.high.shift(2))), "short_giris": _f(im & (df.close < df.low.shift(2)))}


# ---------------------------------------------------------------- 1409 placeholder removed
# ---------------------------------------------------------------- 1415.3
@kayit("1415.3", "N=20 (kartta), k=3 (kartta 'or. 3 kat'); yon = mum rengi; M mum sonrasi olcum kodlanmadi; kart kisa zaman dilimi")
def s_1415_3(df):
    s = df.volume > 3 * df.volume.rolling(20).mean()
    return {"long_giris": _f(s & (df.close > df.open)), "short_giris": _f(s & (df.close < df.open))}


# ---------------------------------------------------------------- 1439.0
@kayit("1439.0", "gövde kapsama = ortak boga_yutan/ayi_yutan; boga -> long, ayi -> short")
def s_1439_0(df):
    return {"long_giris": _f(boga_yutan(df)), "short_giris": _f(ayi_yutan(df))}


# ---------------------------------------------------------------- 1439.4
@kayit("1439.4", "doji = gövde <= 0.1*aralik (ortak doji); kartta 'dojinin ters yonunde kirilim' belirsiz: sonraki mumun kapanisi dojinin yuksegini asarsa long, dusugunun altina inerse short")
def s_1439_4(df):
    d = doji(df).shift(1, fill_value=False)
    return {"long_giris": _f(d & (df.close > df.high.shift(1))), "short_giris": _f(d & (df.close < df.low.shift(1)))}


# ---------------------------------------------------------------- 1440.0
@kayit("1440.0", "Bollinger(20,2.0) disinda kapanis, ertesi bar(lar)da bant icine donus kapanisi = teyit; donuste ters yonde giris")
def s_1440_0(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    return {"short_giris": _f((df.close.shift(1) > up.shift(1)) & (df.close < up)),
            "long_giris": _f((df.close.shift(1) < lo.shift(1)) & (df.close > lo))}


# ---------------------------------------------------------------- 1440.2
@kayit("1440.2", "trend: EMA34>EMA55 (long) / EMA34<EMA55 (short); geri cekilme: low<=EMA34 (high>=EMA34); donus mumu: bant icinde (kapanis EMA55 ustunde/altinda) ve boga/ayi renkli")
def s_1440_2(df):
    e34, e55 = ema(df.close, 34), ema(df.close, 55)
    lg = (e34 > e55) & (df.low <= e34) & (df.close > e55) & (df.close > df.open)
    sg = (e34 < e55) & (df.high >= e34) & (df.close < e55) & (df.close < df.open)
    return {"long_giris": _f(lg), "short_giris": _f(sg)}


# ---------------------------------------------------------------- 1442.3
@kayit("1442.3", "uc satirli kirilma grafigi (yalniz tek zaman dilimi, 5m tetik kodlanmadi): yukari donus (son 3 satirin en yuksegini kiran satir) long, asagi donus short; satir olusumu kapanislardan")
def s_1442_3(df):
    c = df.close.to_numpy(); m = len(c); lines = []; lg = np.zeros(m, bool); sg = np.zeros(m, bool)
    for i in range(m):
        if np.isnan(c[i]): continue
        if not lines:
            lines.append((c[i], c[i])); continue
        op, cl = lines[-1]; son = lines[-3:]
        hi3 = max(max(a, b) for a, b in son); lo3 = min(min(a, b) for a, b in son)
        if cl >= op:
            if c[i] > max(op, cl): lines.append((cl, c[i]))
            elif c[i] < lo3: lines.append((cl, c[i])); sg[i] = True
        else:
            if c[i] < min(op, cl): lines.append((cl, c[i]))
            elif c[i] > hi3: lines.append((cl, c[i])); lg[i] = True
    return {"long_giris": pd.Series(lg, index=df.index), "short_giris": pd.Series(sg, index=df.index)}


# ---------------------------------------------------------------- 1451.7
@kayit("1451.7", "SMA(ma_kisa=20)/SMA(ma_uzun=50) kesisimi, giris-cikis ters kesisimle")
def s_1451_7(df):
    k, u = sma(df.close, V["ma_kisa"]), sma(df.close, V["ma_uzun"])
    return {"long_giris": _f(yukari_kesti(k, u)), "short_giris": _f(asagi_kesti(k, u))}


# ---------------------------------------------------------------- 1486.1
@kayit("1486.1", "cekic(oran 2.0); trend = ortak.trend_yonu=-1 (cekic -> long) / +1 (asili adam -> short), hammer barinda (trend: ortak.trend_yonu); teyit: sonraki mum kapanisi hammer'in yuksegini (long) / dusugunu (short) asar")
def s_1486_1(df):
    h = cekic(df, 2.0).shift(1, fill_value=False)
    dus = _dusus(df).shift(1, fill_value=False); yuk = _yukselis(df).shift(1, fill_value=False)
    return {"long_giris": _f(h & dus & (df.close > df.high.shift(1))), "short_giris": _f(h & yuk & (df.close < df.low.shift(1)))}


# ---------------------------------------------------------------- 1486.3
@kayit("1486.3", "'guclu' = gövde > SMA(gövde,n_bar=20); 'kucuk' = gövde < ortalama; yildiz gövdesi 1. mumun gövdesine dokunmaz (bosluk); 3. mum ters renkli ve guclu; sabah->long, aksam->short")
def s_1486_3(df):
    s, a = _yildiz(df, True)
    return {"long_giris": s, "short_giris": a}


# ---------------------------------------------------------------- 1493.0
@kayit("1493.0", "kapanis > (yuksek+dusuk)/2 -> long durumu; sonraki mum ayni tarafta kapanmazsa cikis (long_cikis = kapanis <= orta); short simetrik")
def s_1493_0(df):
    mid = (df.high + df.low) / 2
    return {"long_giris": _f(df.close > mid), "short_giris": _f(df.close < mid),
            "long_cikis": _f(df.close <= mid), "short_cikis": _f(df.close >= mid)}


# ---------------------------------------------------------------- 1497.0
@kayit("1497.0", "SuperTrend: ATR(atr_n=14), carpan atr_kat(2.0) (kartta parametre yok); yon degisimi sinyali")
def s_1497_0(df):
    a = atr(df, V["atr_n"]).to_numpy(); hl2 = ((df.high + df.low) / 2).to_numpy(); c = df.close.to_numpy(); m = len(c)
    fu = np.full(m, np.nan); fl = np.full(m, np.nan); d = np.zeros(m)
    for i in range(m):
        if np.isnan(a[i]): continue
        bu = hl2[i] + V["atr_kat"] * a[i]; bl = hl2[i] - V["atr_kat"] * a[i]
        if i == 0 or np.isnan(fu[i - 1]):
            fu[i], fl[i], d[i] = bu, bl, 1; continue
        fu[i] = bu if (bu < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = bl if (bl > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        d[i] = (-1 if c[i] < fl[i] else 1) if d[i - 1] == 1 else (1 if c[i] > fu[i] else -1)
    ds = pd.Series(d, index=df.index); pr = ds.shift(1)
    return {"long_giris": _f((ds == 1) & (pr == -1)), "short_giris": _f((ds == -1) & (pr == 1))}


# ---------------------------------------------------------------- 1497.2
@kayit("1497.2", "SMA(ma_kisa=20)/SMA(ma_uzun=50) kesisimi")
def s_1497_2(df):
    k, u = sma(df.close, V["ma_kisa"]), sma(df.close, V["ma_uzun"])
    return {"long_giris": _f(yukari_kesti(k, u)), "short_giris": _f(asagi_kesti(k, u))}


# ---------------------------------------------------------------- 1497.6
@kayit("1497.6", "N=n_bar(20) getiri > atr_kat(2.0)*ATR ve hacim > hacim_kat(1.5)*SMA(hacim,20); yalniz yukari (long); siki stop kartta sayisal degil (varsayilan); kart kisa zaman dilimi")
def s_1497_6(df):
    a = atr(df)
    k = ((df.close - df.close.shift(V["n_bar"])) > V["atr_kat"] * a) & (df.volume > V["hacim_kat"] * _hacim_ort(df))
    return {"long_giris": _f(k)}


# ---------------------------------------------------------------- 1513.2
@kayit("1513.2", "trend = EMA(ma_uzun=50) egimi (1 bar fark); pin bar = cekic/kayan_yildiz (oran 2.0); yukselis: kapanis>acilis pin bar long; dusus: kapanis<acilis pin bar short")
def s_1513_2(df):
    e = ema(df.close, V["ma_uzun"]); y = e > e.shift(1); d = e < e.shift(1)
    return {"long_giris": _f(y & cekic(df) & (df.close > df.open)), "short_giris": _f(d & kayan_yildiz(df) & (df.close < df.open))}


# ---------------------------------------------------------------- 1513.6
@kayit("1513.6", "pin bar: fitil>=2x govde, govde ust/alt uc (ortak cekic/kayan_yildiz, oran 2.0); sinyal bar kapanisinda (emir seviyesi yok); stop = fitil ucu kapanisla; kart kisa zaman dilimi (5m)")
def s_1513_6(df):
    lg = _f(cekic(df)); sg = _f(kayan_yildiz(df))
    return {"long_giris": lg, "short_giris": sg,
            "long_cikis": _f(df.close < _seviye(lg, df.low).shift(1)), "short_cikis": _f(df.close > _seviye(sg, df.high).shift(1))}


# ---------------------------------------------------------------- 1525.0
@kayit("1525.0", "ADX(14) > adx_esik(25); trend yonu +DI/-DI; ortalama = EMA(ma_kisa=20) (kartta periyot yok); geri cekilme: low<=EMA & kapanis>EMA (long), high>=EMA & kapanis<EMA (short)")
def s_1525_0(df):
    ax, pdi, mdi = adx(df, V["adx_n"]); e = ema(df.close, V["ma_kisa"]); t = ax > V["adx_esik"]
    return {"long_giris": _f(t & (pdi > mdi) & (df.low <= e) & (df.close > e)), "short_giris": _f(t & (mdi > pdi) & (df.high >= e) & (df.close < e))}


# ---------------------------------------------------------------- 1526.0
@kayit("1526.0", "boga yutan (ortak) ve hacim > hacim_kat(1.5)*SMA(hacim,hacim_n=20); yalniz long; 1./2. gun ayri hacim testi kodlanmadi")
def s_1526_0(df):
    return {"long_giris": _f(boga_yutan(df) & (df.volume > V["hacim_kat"] * _hacim_ort(df)))}


# ---------------------------------------------------------------- 1526.6
@kayit("1526.6", "yutan mum (boga->long, ayi->short) ve hacim > hacim_kat(1.5)*SMA(hacim,20); kart kisa zaman dilimi (15m)")
def s_1526_6(df):
    h = df.volume > V["hacim_kat"] * _hacim_ort(df)
    return {"long_giris": _f(boga_yutan(df) & h), "short_giris": _f(ayi_yutan(df) & h)}


# ---------------------------------------------------------------- 1532.1
@kayit("1532.1", "cekic(oran 2.0); onceki bar ortak.trend_yonu=-1 (dusus) -> long adayi; +1 (yukselis) -> short (zayiflama adayi)")
def s_1532_1(df):
    h = cekic(df, 2.0)
    return {"long_giris": _f(h & _dusus(df).shift(1, fill_value=False)), "short_giris": _f(h & _yukselis(df).shift(1, fill_value=False))}


# ---------------------------------------------------------------- 1532.3
@kayit("1532.3", "marubozu: govde > %90 aralik (kartta); trend yonu tanimi yok: mum yonunde devam (boga->long, ayi->short)")
def s_1532_3(df):
    r = (df.high - df.low).replace(0, np.nan); m = govde(df) > 0.9 * r
    return {"long_giris": _f(m & (df.close > df.open)), "short_giris": _f(m & (df.close < df.open))}


# ---------------------------------------------------------------- 1534.5
@kayit("1534.5", "MACD(12,26,9) histogram sifiri yukari/asagi keser; fiyat kisa EMA(ma_kisa=20) ustunde/altinda (kartta periyot yok); kart kisa zaman dilimi")
def s_1534_5(df):
    h = macd(df.close, *V["macd"])[2]; e = ema(df.close, V["ma_kisa"])
    return {"long_giris": _f(yukari_kesti(h, 0) & (df.close > e)), "short_giris": _f(asagi_kesti(h, 0) & (df.close < e))}


# ---------------------------------------------------------------- 1554.0
@kayit("1554.0", "dusen trend = ortak.trend_yonu==-1 (yatay=0 yok sayilir); boga yutan bir onceki barda; onay: sonraki mum yutan mumun kapanisinin ustunde kapanir; yalniz long")
def s_1554_0(df):
    tr = trend_yonu(df) == -1
    return {"long_giris": _f(boga_yutan(df).shift(1, fill_value=False) & tr.shift(1, fill_value=False) & (df.close > df.close.shift(1)))}


# ---------------------------------------------------------------- 1554.3
@kayit("1554.3", "dusen trend = ortak.trend_yonu==-1; 'buyuk kirmizi' = gövde > SMA(gövde,n_bar=20); yesil mum gövdesi kirmizi gövdenin icinde; teyit: sonraki kapanis kirmizi mumun acilisinin ustunde; yalniz long")
def s_1554_3(df):
    tr = trend_yonu(df) == -1; g = govde(df); ab = sma(g, V["n_bar"])
    o1, c1 = df.open.shift(2), df.close.shift(2)
    har = (c1 < o1) & (g.shift(2) > ab.shift(2)) & (df.close.shift(1) > df.open.shift(1)) & (df.open.shift(1) >= c1) & (df.close.shift(1) <= o1) & tr.shift(2, fill_value=False)
    return {"long_giris": _f(har & (df.close > o1))}


# ---------------------------------------------------------------- 1565.0
@kayit("1565.0", "ic bar (ortak ic_mum) bir onceki barda; sonraki bar kapanisi ic barin yuksegini asarsa long, dusugunu kirarsa short; stop = ic barin karsi ucu kapanisla; kart kisa zaman dilimi (5m)")
def s_1565_0(df):
    im = ic_mum(df).shift(1, fill_value=False)
    lg = _f(im & (df.close > df.high.shift(1))); sg = _f(im & (df.close < df.low.shift(1)))
    return {"long_giris": lg, "short_giris": sg,
            "long_cikis": _f(df.close < _seviye(lg, df.low.shift(1)).shift(1)), "short_cikis": _f(df.close > _seviye(sg, df.high.shift(1)).shift(1))}


# ---------------------------------------------------------------- 1573.0
@kayit("1573.0", "RSI(14) 60'i yukari keser -> long; stop = onceki 10 barin en dusuk dusugunun kapanisla kirilmasi (her bar guncel); RSI<40 -> cikis; 'veya kisa ac' secenegi kodlanmadi (yalniz long)")
def s_1573_0(df):
    r = rsi(df.close, 14)
    return {"long_giris": _f(yukari_kesti(r, 60)), "long_cikis": _f((r < 40) | (df.close < df.low.rolling(10).min().shift(1)))}


# ---------------------------------------------------------------- 1573.1
@kayit("1573.1", "RSI(14) 30 ustune cikinca long, 70 altina inince short (kartta); hacim teyidi onerisi kodlanmadi")
def s_1573_1(df):
    r = rsi(df.close, V["rsi_n"])
    return {"long_giris": _f(yukari_kesti(r, 30)), "short_giris": _f(asagi_kesti(r, 70))}


# ---------------------------------------------------------------- 1574.0
@kayit("1574.0", "bant genisligi (ust-alt)/orta Bollinger(20,2.0); 'en dusuk yuzdelik dilim' esigi yok: son n_bar(20) barin en dar degeri; sikisma onceki barda, kapanis bandi asarsa kirilim yonunde giris")
def s_1574_0(df):
    sk, lo, mid, up = _sikisma(df); sk = sk.shift(1, fill_value=False)
    return {"long_giris": _f(sk & (df.close > up)), "short_giris": _f(sk & (df.close < lo))}


# ---------------------------------------------------------------- 1574.3
@kayit("1574.3", "yalniz short: high >= ust Bollinger(20,2.0) (hareket ust bantta basladi); hedef alt bant (kapanis <= alt -> cikis); kart 1d")
def s_1574_3(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    return {"short_giris": _f(df.high >= up), "short_cikis": _f(df.close <= lo)}


# ---------------------------------------------------------------- 1574.5
@kayit("1574.5", "bant dokunusu (low<=alt, high>=ust; Bollinger 20,2.0) ve RSI(14) asiri bolge (30/70) birlikte -> ters islem; kart kisa zaman dilimi")
def s_1574_5(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); r = rsi(df.close, V["rsi_n"])
    return {"long_giris": _f((df.low <= lo) & (r < V["rsi_alt"])), "short_giris": _f((df.high >= up) & (r > V["rsi_ust"]))}


# ---------------------------------------------------------------- 1576.0
@kayit("1576.0", "RSI(2): 30'u yukari gecince long, 70'in ustune cikinca short (kartta aynen; cikis kartta yok -> varsayilan); kart kisa zaman dilimi")
def s_1576_0(df):
    r = rsi(df.close, 2)
    return {"long_giris": _f(yukari_kesti(r, 30)), "short_giris": _f(yukari_kesti(r, 70))}


# ---------------------------------------------------------------- 1576.2
@kayit("1576.2", "bant genisligi Bollinger(20,2.0); 'en dar yuzdelik' esigi yok: son n_bar(20) barin en dar degeri; sikisma onceki barda, kapanis ust bandi asarsa long, alt bandi asarsa short")
def s_1576_2(df):
    sk, lo, mid, up = _sikisma(df); sk = sk.shift(1, fill_value=False)
    return {"long_giris": _f(sk & (df.close > up)), "short_giris": _f(sk & (df.close < lo))}


# ---------------------------------------------------------------- 1581.0
@kayit("1581.0", "yon = onceki bar getirisinin isareti (pozitif long, negatif short); miktar kodlanmadi; her bar yon yeniden belirlenir")
def s_1581_0(df):
    r = df.close.pct_change()
    return {"long_giris": _f(r > 0), "short_giris": _f(r < 0)}


# ---------------------------------------------------------------- 1603.1
@kayit("1603.1", "N=n_bar(20): low <= N bar en dusuk; hacim > hacim_kat(1.5)*SMA(hacim,20); kapanis gun araliginin ust yarisinda; yalniz long")
def s_1603_1(df):
    s = (df.low <= df.low.rolling(V["n_bar"]).min()) & (df.volume > V["hacim_kat"] * _hacim_ort(df)) & (df.close > (df.high + df.low) / 2)
    return {"long_giris": _f(s)}


# ---------------------------------------------------------------- 1608.0
@kayit("1608.0", "yukselis trendi = EMA20>EMA50 ve kapanis EMA50 ustunde ('yuksek zirve/dip' kodlanmadi); geri cekilme: low<=EMA20; boga yutan EMA20 ustunde kapanir; stop = yutan mumun dusugu kapanisla; yalniz long")
def s_1608_0(df):
    e20, e50 = ema(df.close, 20), ema(df.close, 50)
    s = _f((e20 > e50) & (df.close > e50) & (df.low <= e20) & boga_yutan(df) & (df.close > e20))
    return {"long_giris": s, "long_cikis": _f(df.close < _seviye(s, df.low).shift(1))}


# ---------------------------------------------------------------- 1613.0
@kayit("1613.0", "daralma: SMA(aralik,n_bar=20) < SMA(aralik,ma_uzun=50) (onceki bar); genisleme: aralik > atr_kat(2.0)*ATR(onceki bar); kapanis aralik ust yarisinda long, alt yarisinda short")
def s_1613_0(df):
    r = df.high - df.low; dar = (sma(r, V["n_bar"]) < sma(r, V["ma_uzun"])).shift(1, fill_value=False)
    gen = r > V["atr_kat"] * atr(df).shift(1); mid = (df.high + df.low) / 2
    return {"long_giris": _f(dar & gen & (df.close > mid)), "short_giris": _f(dar & gen & (df.close < mid))}


# ---------------------------------------------------------------- 1625.3
@kayit("1625.3", "olagandisi hacim = hacim > hacim_kat(1.5)*SMA(hacim,20); hizli sapma = |kapanis-SMA(ma_kisa=20)| > atr_kat(2.0)*ATR; ust uctaysa short, alt uctaysa long")
def s_1625_3(df):
    a = atr(df); m = sma(df.close, V["ma_kisa"]); h = df.volume > V["hacim_kat"] * _hacim_ort(df)
    return {"short_giris": _f(h & ((df.close - m) > V["atr_kat"] * a)), "long_giris": _f(h & ((m - df.close) > V["atr_kat"] * a))}


# ---------------------------------------------------------------- 1630.0
@kayit("1630.0", "Heikin Ashi renk degisimi: yesile donus long, kirmiziya donus short; ters renkli ilk mumda cikis; stop 5 pip = %0.5 (kartta 5-10 pip, alt sinir) sinyal kapanisindan kapanisla; kart 1m")
def s_1630_0(df):
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close")); m = len(c)
    hc = (o + h + l + c) / 4; ho = np.zeros(m); ho[0] = (o[0] + c[0]) / 2
    for i in range(1, m): ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    g = pd.Series(hc > ho, index=df.index); r = ~g
    lg = _f(g & ~g.shift(1, fill_value=True)); sg = _f(r & ~r.shift(1, fill_value=True))
    return {"long_giris": lg, "short_giris": sg,
            "long_cikis": _f(r | (df.close < _seviye(lg, df.close) * 0.995)),
            "short_cikis": _f(g | (df.close > _seviye(sg, df.close) * 1.005))}


# ---------------------------------------------------------------- 1641.3
@kayit("1641.3", "hacim > hacim_kat(1.5)*SMA(hacim,20) ve bar degisimi > atr_kat(2.0)*ATR(onceki bar); yukari sapma short, asagi sapma long (ortalamaya donus); 'belirli surede' olcum kodlanmadi")
def s_1641_3(df):
    a = atr(df).shift(1); d = df.close - df.close.shift(1); h = df.volume > V["hacim_kat"] * _hacim_ort(df)
    return {"short_giris": _f(h & (d > V["atr_kat"] * a)), "long_giris": _f(h & (d < -V["atr_kat"] * a))}


# ---------------------------------------------------------------- 1642.0
@kayit("1642.0", "yutan mum (ortak) + trend baglami: onceki bar ortak.trend_yonu=-1 -> boga yutan long; +1 -> ayi yutan short; sinyal mumu kapanisinda giris")
def s_1642_0(df):
    return {"long_giris": _f(boga_yutan(df) & _dusus(df).shift(1, fill_value=False)), "short_giris": _f(ayi_yutan(df) & _yukselis(df).shift(1, fill_value=False))}


# ---------------------------------------------------------------- 1642.1
@kayit("1642.1", "'uzun gövde'/'kucuk gövde' = gövde > / < SMA(gövde,n_bar=20); bosluk kosulu opsiyonel oldugundan kodlanmadi; 3. mum ters renkli onay mumu; sabah->long, aksam->short")
def s_1642_1(df):
    s, a = _yildiz(df, False)
    return {"long_giris": s, "short_giris": a}


# ---------------------------------------------------------------- 1643.6
@kayit("1643.6", "'asiri sapma' = Bollinger(bb_n=20,bb_k=2.0) disi kapanis; ters yon; cikis orta banda donuste; kart kisa zaman dilimi")
def s_1643_6(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    return {"long_giris": _f(df.close < lo), "short_giris": _f(df.close > up),
            "long_cikis": _f(df.close >= mid), "short_cikis": _f(df.close <= mid)}


# ---------------------------------------------------------------- 1650.0
@kayit("1650.0", "N=kanal_n(20): high > onceki N bar zirvesi ve kapanis < onceki kapanis -> short (tepe); low < onceki N bar dibi ve kapanis > onceki kapanis -> long; yeniden test filtresi kodlanmadi")
def s_1650_0(df):
    ust, alt = donchian(df, V["kanal_n"])
    return {"short_giris": _f((df.high > ust) & (df.close < df.close.shift(1))), "long_giris": _f((df.low < alt) & (df.close > df.close.shift(1)))}


# ================================================================ Ek stratejiler (rehber 11-14)
def _kural(df):
    return "1D" if (df.index[1] - df.index[0]) < pd.Timedelta("1D") else "1W"


def _ust_trend(df):
    return ust_tf(trend_yonu(df).astype(float), df, _kural(df))


def _gun(df):
    g = df.resample("1D").agg({"high": "max", "low": "min"}).dropna().shift(1)
    return g.reindex(df.index, method="ffill")


def _vp(df):
    W = V["n_bar"]; nb = V["n_bar"]
    tp = ((df.high + df.low + df.close) / 3).to_numpy(); vol = df.volume.to_numpy(); m = len(tp)
    poc = np.full(m, np.nan); val = poc.copy(); vah = poc.copy()
    for i in range(W, m):
        t = tp[i - W:i]; v = vol[i - W:i]; lo, hi = t.min(), t.max()
        if not hi > lo: continue
        h, e = np.histogram(t, bins=nb, range=(lo, hi), weights=v)
        k = int(h.argmax()); poc[i] = (e[k] + e[k + 1]) / 2; tot = h.sum(); acc = h[k]; a = b = k
        while acc < 0.7 * tot and (a > 0 or b < nb - 1):
            up = h[b + 1] if b < nb - 1 else -1; dn = h[a - 1] if a > 0 else -1
            if up >= dn: b += 1; acc += h[b]
            else: a -= 1; acc += h[a]
        val[i] = e[a]; vah[i] = e[b + 1]
    I = df.index
    return pd.Series(poc, index=I), pd.Series(val, index=I), pd.Series(vah, index=I)


def _hurst(x):
    ns = [8, 16, 32, 64]; rs = []
    for m in ns:
        v = []
        for j in range(len(x) // m):
            seg = x[j * m:(j + 1) * m]; y = np.cumsum(seg - seg.mean()); s = seg.std()
            if s > 0: v.append((y.max() - y.min()) / s)
        rs.append(np.mean(v) if v else np.nan)
    if np.isnan(rs).any(): return np.nan
    return np.polyfit(np.log(ns), np.log(rs), 1)[0]


LONG_FORM = lambda df: cekic(df) | boga_yutan(df)
SHORT_FORM = lambda df: kayan_yildiz(df) | ayi_yutan(df)


@kayit("1145.2", "trend rejimi = ortak.trend_yonu (+1/-1): trend yonunde giris; yatay (0): kenar donusu = Bollinger(20,2.0) disi kapanis ters yon; sinyal tanimi kartta yok")
def s_1145_2(df):
    t = trend_yonu(df); lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    return {"long_giris": _f((t == 1) | ((t == 0) & (df.close < lo))), "short_giris": _f((t == -1) | ((t == 0) & (df.close > up)))}


@kayit("1147.5", "kirilim = Donchian kanal_n(20) disi kapanis (simetrik); filtre: ATR > ATR'nin ma_uzun(50) barlik medyani (yuzdelik esigi kartta yok, medyan alindi)")
def s_1147_5(df):
    ust, alt = donchian(df, V["kanal_n"]); a = atr(df); ok = a > a.rolling(V["ma_uzun"]).median()
    return {"long_giris": _f((df.close > ust) & ok), "short_giris": _f((df.close < alt) & ok)}


@kayit("1162.3", "RSI(14) > 80 guclu yukari trend rejimi -> long, < 20 -> short (trend yonu sinyali); rejim disi geri cekilme sinyali kartta tanimsiz, kodlanmadi")
def s_1162_3(df):
    r = rsi(df.close, V["rsi_n"])
    return {"long_giris": _f(r > 80), "short_giris": _f(r < 20)}


@kayit("1205.1", "hacim patlamasi = ortak.asiri_hacim; govde orani > 0.7 (kartta 'yuksek', 0.7 baska kartta ornek); rejim filtresi = trend_yonu: yonu trend ile ayni ise mum yonunde giris; orta nokta testi kodlanmadi")
def s_1205_1(df):
    r = (df.high - df.low).replace(0, np.nan); k = asiri_hacim(df) & (govde(df) > 0.7 * r); t = trend_yonu(df)
    return {"long_giris": _f(k & (df.close > df.open) & (t == 1)), "short_giris": _f(k & (df.close < df.open) & (t == -1))}


@kayit("1215.3", "1. bar dip = low son 3 barin en dusugu -> long; cikis 2 bar sonra (2-3. bar tepe, alt sinir 2); yalniz long")
def s_1215_3(df):
    d = _f(df.low == df.low.rolling(3).min())
    return {"long_giris": d, "long_cikis": d.shift(2, fill_value=False)}


@kayit("1217.3", "ATR > SMA(ATR,ma_uzun=50) ise esikler 80/20 (kartta), degilse rsi_alt/rsi_ust 30/70 varsayilan; esigi geri yukari/asagi kesince ters yon; kart kisa zaman dilimi")
def s_1217_3(df):
    r = rsi(df.close, V["rsi_n"]); a = atr(df); y = a > sma(a, V["ma_uzun"])
    ust = pd.Series(np.where(y, 80, V["rsi_ust"]), index=df.index); alt = pd.Series(np.where(y, 20, V["rsi_alt"]), index=df.index)
    return {"long_giris": _f(yukari_kesti(r, alt)), "short_giris": _f(asagi_kesti(r, ust))}


@kayit("1217.5", "RSI periyodu 5 (kartta 5-10, alt sinir); asiri bolgeden cikis (rsi_alt 30/rsi_ust 70) yalniz ust zaman dilimi trendi yonunde (ust_tf, 1d veri icin haftalik trend_yonu); kart kisa zaman dilimi")
def s_1217_5(df):
    r = rsi(df.close, 5); ut = _ust_trend(df)
    return {"long_giris": _f(yukari_kesti(r, V["rsi_alt"]) & (ut == 1)), "short_giris": _f(asagi_kesti(r, V["rsi_ust"]) & (ut == -1))}


@kayit("1240.4", "marubozu: govde > %90 aralik (baska kartta); kitabin hipotezi (donus): dusus trendi (trend_yonu -1) sonrasi beyaz marubozu long, yukselis sonrasi siyah marubozu short; devam hipotezi ayri kodlanmadi")
def s_1240_4(df):
    r = (df.high - df.low).replace(0, np.nan); m = govde(df) > 0.9 * r; t = trend_yonu(df).shift(1)
    return {"long_giris": _f(m & (df.close > df.open) & (t == -1)), "short_giris": _f(m & (df.close < df.open) & (t == 1))}


@kayit("1241.5", "uc ardisik ayni yonlu mum, kapanislar ilerliyor, her govde > SMA(govde,n_bar=20) (kartta govde kriteri yok, varsayilan); uc beyaz asker long, uc siyah karga short (devam)")
def s_1241_5(df):
    ab = sma(govde(df), V["n_bar"]); b = (df.close > df.open) & (govde(df) > ab); s = (df.close < df.open) & (govde(df) > ab)
    lg = b & b.shift(1, fill_value=False) & b.shift(2, fill_value=False) & (df.close > df.close.shift(1)) & (df.close.shift(1) > df.close.shift(2))
    sg = s & s.shift(1, fill_value=False) & s.shift(2, fill_value=False) & (df.close < df.close.shift(1)) & (df.close.shift(1) < df.close.shift(2))
    return {"long_giris": _f(lg), "short_giris": _f(sg)}


@kayit("1642.7", "uc ardisik buyuk govdeli (govde > SMA(govde,n_bar=20)) ayni yonlu mum, her acilis onceki govdenin icinde ('onceki kapanisa yakin'); uc beyaz asker long, uc siyah karga short")
def s_1642_7(df):
    ab = sma(govde(df), V["n_bar"]); b = (df.close > df.open) & (govde(df) > ab); s = (df.close < df.open) & (govde(df) > ab)
    ok_b = (df.open >= df.open.shift(1)) & (df.open <= df.close.shift(1)); ok_s = (df.open <= df.open.shift(1)) & (df.open >= df.close.shift(1))
    lg = b & b.shift(1, fill_value=False) & b.shift(2, fill_value=False) & ok_b & ok_b.shift(1, fill_value=False)
    sg = s & s.shift(1, fill_value=False) & s.shift(2, fill_value=False) & ok_s & ok_s.shift(1, fill_value=False)
    return {"long_giris": _f(lg), "short_giris": _f(sg)}


@kayit("1253.5", "RSI(14) < rsi_alt(30) ve kapanis SMA(ma_cok_uzun=200) ustunde -> long; RSI > 70 ve kapanis SMA200 altinda -> short (filtre yonu kartta belirsiz: uzun ortalama yonunde ters/ortalamaya donus); kart kisa zaman dilimi")
def s_1253_5(df):
    r = rsi(df.close, V["rsi_n"]); m = sma(df.close, V["ma_cok_uzun"])
    return {"long_giris": _f((r < V["rsi_alt"]) & (df.close > m)), "short_giris": _f((r > V["rsi_ust"]) & (df.close < m))}


@kayit("1295.0", "CCI(cci_n=20); esik +-200 (kartta); ATR olcekleme tanimsiz, sabit 200; asiri uctan donus: CCI -200'u yukari kesince long, +200'u asagi kesince short")
def s_1295_0(df):
    c = cci(df, V["cci_n"])
    return {"long_giris": _f(yukari_kesti(c, -200)), "short_giris": _f(asagi_kesti(c, 200))}


@kayit("1303.0", "profil: onceki n_bar(20) bar tipik fiyat x hacim, n_bar kutu, deger alani %70 (standart); fiyat VA disinda kapatip iceri donunce POC hedefli ters islem; stop: disari cikis barinin ucu (kapanisla); kart kisa zaman dilimi")
def s_1303_0(df):
    poc, val, vah = _vp(df)
    sg = _f((df.close.shift(1) > vah.shift(1)) & (df.close <= vah)); lg = _f((df.close.shift(1) < val.shift(1)) & (df.close >= val))
    return {"long_giris": lg, "short_giris": sg,
            "long_cikis": _f((df.close >= poc) | (df.close < _seviye(lg, df.low.shift(1)).shift(1))),
            "short_cikis": _f((df.close <= poc) | (df.close > _seviye(sg, df.high.shift(1)).shift(1)))}


@kayit("1579.1", "profil: onceki n_bar(20) bar, n_bar kutu, VA %70 (standart); VA disindan geri donus + ortak.asiri_hacim; hedef POC (kapanisla); stop yok (varsayilan)")
def s_1579_1(df):
    poc, val, vah = _vp(df); h = asiri_hacim(df)
    sg = _f((df.close.shift(1) > vah.shift(1)) & (df.close <= vah) & h); lg = _f((df.close.shift(1) < val.shift(1)) & (df.close >= val) & h)
    return {"long_giris": lg, "short_giris": sg, "long_cikis": _f(df.close >= poc), "short_cikis": _f(df.close <= poc)}


@kayit("1304.5", "ic mum onceki barda, kapanis ana mumun (2 bar once) yuksegini asar ve trend_yonu=+1 -> long (dususu kirar ve -1 -> short); stop ic mumun karsi ucu kapanisla; bekleyen emir yerine kapanis kirilimi")
def s_1304_5(df):
    im = ic_mum(df).shift(1, fill_value=False); t = trend_yonu(df)
    lg = _f(im & (df.close > df.high.shift(2)) & (t == 1)); sg = _f(im & (df.close < df.low.shift(2)) & (t == -1))
    return {"long_giris": lg, "short_giris": sg,
            "long_cikis": _f(df.close < _seviye(lg, df.low.shift(1)).shift(1)), "short_cikis": _f(df.close > _seviye(sg, df.high.shift(1)).shift(1))}


@kayit("1339.0", "dar konsolidasyon: SMA(aralik,n_bar=20) < SMA(aralik,ma_uzun=50) (onceki bar); govde > atr_kat(2.0)*SMA(govde,20) ('belirgin buyuk'); kapanis araligin ust/alt 1/3'unde; yon devam; kart kisa zaman dilimi")
def s_1339_0(df):
    r = df.high - df.low; dar = (sma(r, V["n_bar"]) < sma(r, V["ma_uzun"])).shift(1, fill_value=False)
    g = govde(df) > V["atr_kat"] * sma(govde(df), V["n_bar"]).shift(1)
    return {"long_giris": _f(dar & g & (df.close > df.open) & (df.close >= df.low + 2 / 3 * r)), "short_giris": _f(dar & g & (df.close < df.open) & (df.close <= df.low + 1 / 3 * r))}


@kayit("1348.0", "ortak.asiri_hacim ve yukselis > atr_kat(2.0)*ATR (son n_bar=20 bar); ters yonde short (yalniz yukselis sonrasi, kartta 'yukselis')")
def s_1348_0(df):
    return {"short_giris": _f(asiri_hacim(df) & ((df.close - df.close.shift(V["n_bar"])) > V["atr_kat"] * atr(df)))}


@kayit("1383.5", "ardisik iki uzun ust fitil (ortak kayan_yildiz) -> short; ardisik iki uzun alt fitil (ortak cekic) -> long (reddedilen yonun tersi); kart kisa zaman dilimi")
def s_1383_5(df):
    u = kayan_yildiz(df); a = cekic(df)
    return {"short_giris": _f(u & u.shift(1, fill_value=False)), "long_giris": _f(a & a.shift(1, fill_value=False))}


@kayit("1401.1", "dis gun (high>onceki high ve low<onceki low) onceki barda; 'buyuk' = aralik > atr_kat(2.0)*ATR; kapanis alt 1/3'te; bugun acilis > dunku kapanis -> long; yalniz long")
def s_1401_1(df):
    r = df.high - df.low
    d = (df.high > df.high.shift(1)) & (df.low < df.low.shift(1)) & (r > V["atr_kat"] * atr(df)) & (df.close <= df.low + r / 3)
    return {"long_giris": _f(d.shift(1, fill_value=False) & (df.open > df.close.shift(1)))}


@kayit("1405.0", "olay: tek bar getirisi < -2*ATR (kartta); n_bar(20) bar icinde olay kapanisinin ustune toparlanma sonra kapanis olay dusugunun altina -> short")
def s_1405_0(df):
    ev = _f((df.close - df.close.shift(1)) < -2 * atr(df).shift(1)); n = V["n_bar"]
    lv = df.low.where(ev).ffill(limit=n).shift(1); cv = df.close.where(ev).ffill(limit=n).shift(1)
    rec = ((df.close > cv).astype(float).rolling(n).max() > 0)
    return {"short_giris": _f((df.close < lv) & rec)}


@kayit("1405.4", "5 bar (kartta 5 dakika) icinde tek yonlu hareket > atr_kat(2.0)*ATR ve ortak.asiri_hacim; ardindan ters renkli bar -> ters yon scalp; kart kisa zaman dilimi")
def s_1405_4(df):
    mv = (df.close.shift(1) - df.close.shift(6)); a = atr(df).shift(1); h = asiri_hacim(df).rolling(5).max().shift(1) > 0
    return {"short_giris": _f((mv > V["atr_kat"] * a) & h & (df.close < df.open)), "long_giris": _f((mv < -V["atr_kat"] * a) & h & (df.close > df.open))}


@kayit("1415.0", "t-2: hacim > hacim_kat(1.5)*onceki 2 bar ortalamasi ve ters renkli (ayi mumu -> alis aranir); t-1: formasyon (cekic/boga yutan; short: kayan yildiz/ayi yutan; harami/asili adam ortakta yok); t: onay = kapanis t-1 yuksegini/dusugunu asar")
def s_1415_0(df):
    v2 = df.volume.shift(2) > V["hacim_kat"] * (df.volume.shift(3) + df.volume.shift(4)) / 2
    lg = v2 & (df.close.shift(2) < df.open.shift(2)) & LONG_FORM(df).shift(1, fill_value=False) & (df.close > df.high.shift(1))
    sg = v2 & (df.close.shift(2) > df.open.shift(2)) & SHORT_FORM(df).shift(1, fill_value=False) & (df.close < df.low.shift(1))
    return {"long_giris": _f(lg), "short_giris": _f(sg)}


@kayit("1434.1", "ortak.asiri_hacim ve |kapanis - n_bar(20) bar onceki kapanis| < ATR (net yon degisimi dusuk); mevcut trend (trend_yonu) +1 ise short, -1 ise long (tukenme/donus)")
def s_1434_1(df):
    k = asiri_hacim(df) & ((df.close - df.close.shift(V["n_bar"])).abs() < atr(df)); t = trend_yonu(df)
    return {"short_giris": _f(k & (t == 1)), "long_giris": _f(k & (t == -1))}


@kayit("1434.3", "1434.1 ile ayni hacim-aralik okumasi (yuksek hacim, dar net hareket) ve ayni yon kurali; kart kisa zaman dilimi")
def s_1434_3(df):
    return s_1434_1(df)


@kayit("1467.3", "n=mom_n(20) bar hareket > atr_kat(2.0)*ATR ve ortak.asiri_hacim; trend yonunde kovalamak yerine ters yon (yukari hareket sonrasi short, asagi sonrasi long); kart kisa zaman dilimi")
def s_1467_3(df):
    mv = df.close - df.close.shift(V["mom_n"]); k = asiri_hacim(df); a = atr(df)
    return {"short_giris": _f(k & (mv > V["atr_kat"] * a)), "long_giris": _f(k & (mv < -V["atr_kat"] * a))}


@kayit("1480.0", "govde > %70 aralik (kartta ornek); boga -> long, ayi -> short (guclu momentum)")
def s_1480_0(df):
    r = (df.high - df.low).replace(0, np.nan); k = govde(df) > 0.7 * r
    return {"long_giris": _f(k & (df.close > df.open)), "short_giris": _f(k & (df.close < df.open))}


@kayit("1486.2", "yutan mum (ortak boga_yutan/ayi_yutan); onceki bar trend_yonu ters (dusus -> boga yutan long) ve hacim > onceki bar hacmi ('hacim artisi'); kartta 'trend yonunde' celiskili, donus olarak kodlandi")
def s_1486_2(df):
    t = trend_yonu(df).shift(1); h = df.volume > df.volume.shift(1)
    return {"long_giris": _f(boga_yutan(df) & (t == -1) & h), "short_giris": _f(ayi_yutan(df) & (t == 1) & h)}


@kayit("1489.6", "ardisik 3 ayni yonlu kapanis (kartta sayi yok, 3 alindi); sonrasinda ters yon: 3 yukari kapanis sonrasi short, 3 asagi sonrasi long; kart kisa zaman dilimi")
def s_1489_6(df):
    u = (df.close > df.close.shift(1)).astype(float); d = (df.close < df.close.shift(1)).astype(float)
    return {"short_giris": _f(u.rolling(3).min() == 1), "long_giris": _f(d.rolling(3).min() == 1)}


@kayit("1500.0", "doji (govde<=0.1*aralik) ve kapanis ust 1/3 (yuksek yakin) -> sonraki bar kapanisi dojinin yuksegini asarsa long; kapanis alt 1/3 (dusuk) -> sonraki bar dusugunu kirarsa short; 'ust/alt uc' 1/3 alindi")
def s_1500_0(df):
    r = df.high - df.low; d = doji(df)
    hc = (d & (df.close >= df.low + 2 / 3 * r)).shift(1, fill_value=False); lc = (d & (df.close <= df.low + r / 3)).shift(1, fill_value=False)
    return {"long_giris": _f(hc & (df.close > df.high.shift(1))), "short_giris": _f(lc & (df.close < df.low.shift(1)))}


@kayit("1500.1", "klasik pivot (ortak.pivot_noktalari): fiyat P/S1/S2'ye temas + boga formasyonu (cekic/boga yutan) + asiri_hacim -> long; P/R1/R2 + ayi formasyonu -> short")
def s_1500_1(df):
    pv = pivot_noktalari(df); h = asiri_hacim(df)
    tl = sum(((df.low <= pv[k]) & (df.high >= pv[k])).astype(int) for k in ("P", "S1", "S2")) > 0
    ts = sum(((df.low <= pv[k]) & (df.high >= pv[k])).astype(int) for k in ("P", "R1", "R2")) > 0
    return {"long_giris": _f(tl & LONG_FORM(df) & h), "short_giris": _f(ts & SHORT_FORM(df) & h)}


@kayit("1522.2", "onceki gun yuksek/dusuk (1D yeniden ornekleme, tamamlanmis gun): dusuge temas edip ustunde kapanis -> long (dönüs); yukseğe temas edip altinda kapanis -> short; kirilim kolu kodlanmadi")
def s_1522_2(df):
    g = _gun(df)
    return {"long_giris": _f((df.low <= g.low) & (df.close > g.low)), "short_giris": _f((df.high >= g.high) & (df.close < g.high))}


@kayit("1524.3", "n_bar(20) getirisi > atr_kat(2.0)*ATR/kapanis ise short, < -esik ise long (yuksek getiri sonrasi dusuk getiri); esik kartta yok")
def s_1524_3(df):
    ret = df.close / df.close.shift(V["n_bar"]) - 1; th = V["atr_kat"] * atr(df) / df.close
    return {"short_giris": _f(ret > th), "long_giris": _f(ret < -th)}


@kayit("1532.2", "doji (govde<=0.1*aralik) ve iki fitil govdeden uzun; onceki bar trend_yonu +1 ise short (zayiflama), -1 ise long")
def s_1532_2(df):
    ust = df.high - df[["open", "close"]].max(axis=1); alt = df[["open", "close"]].min(axis=1) - df.low
    k = doji(df) & (ust > govde(df)) & (alt > govde(df)); t = trend_yonu(df).shift(1)
    return {"short_giris": _f(k & (t == 1)), "long_giris": _f(k & (t == -1))}


@kayit("1532.4", "cekic -> long, kayan yildiz -> short; doji (0.1) onceki trend_yonu -1 ise long, +1 ise short; kart kisa zaman dilimi (1m-5m)")
def s_1532_4(df):
    t = trend_yonu(df).shift(1); d = doji(df)
    return {"long_giris": _f(cekic(df) | (d & (t == -1))), "short_giris": _f(kayan_yildiz(df) | (d & (t == 1)))}


@kayit("1548.0", "dususten %20 (kartta): kapanis son ma_cok_uzun(200) bar zirvesinin %20 altinda ve trend_yonu=-1 (ana trend asagi) -> short; yalniz short; kart rejim tanimi, giris olarak kodlandi")
def s_1548_0(df):
    dd = df.close / df.close.rolling(V["ma_cok_uzun"]).max() - 1
    return {"short_giris": _f((dd <= -0.20) & (trend_yonu(df) == -1))}


@kayit("1549.2", "gun-1: asiri_hacim ve kapanis aralik ust/alt 1/3'te (uc), renk yonunde; gun-2 kapanisi gun-1 zirvesinin ustunde (long) / dibinin altinda (short); 5m acilis girisi kodlanmadi")
def s_1549_2(df):
    r = df.high - df.low; h = asiri_hacim(df)
    u = (h & (df.close > df.open) & (df.close >= df.low + 2 / 3 * r)).shift(1, fill_value=False)
    d = (h & (df.close < df.open) & (df.close <= df.low + r / 3)).shift(1, fill_value=False)
    return {"long_giris": _f(u & (df.close > df.high.shift(1))), "short_giris": _f(d & (df.close < df.low.shift(1)))}


@kayit("1554.2", "dusen trend (trend_yonu=-1) icinde doji (0.1) ve alt golge >= araligin 2/3'u (uzun alt golge, esik varsayim); sonraki mum kapanisi dojinin kapanisinin ustunde -> long")
def s_1554_2(df):
    r = df.high - df.low; alt = df[["open", "close"]].min(axis=1) - df.low
    k = (doji(df) & (alt >= 2 / 3 * r) & (trend_yonu(df) == -1)).shift(1, fill_value=False)
    return {"long_giris": _f(k & (df.close > df.close.shift(1)))}


@kayit("1554.5", "1554.2 kurali + 'son N bar dusus' (N=n_bar=20: onceki bar kapanisi N bar once kapanisin altinda); kart kisa zaman dilimi (5m)")
def s_1554_5(df):
    r = df.high - df.low; alt = df[["open", "close"]].min(axis=1) - df.low
    k = (doji(df) & (alt >= 2 / 3 * r) & (df.close < df.close.shift(V["n_bar"]))).shift(1, fill_value=False)
    return {"long_giris": _f(k & (df.close > df.close.shift(1)))}


@kayit("1574.1", "kapanis orta bandin (SMA20) ustunde ve low<=alt bant -> long; altinda ve high>=ust bant -> short (Bollinger 20,2.0)")
def s_1574_1(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    return {"long_giris": _f((df.close > mid) & (df.low <= lo)), "short_giris": _f((df.close < mid) & (df.high >= up))}


@kayit("1576.3", "RSI(14) ile RSI'nin EMA(21)'i (kartta 21 EMA; VWMA alternatifi kodlanmadi) kesisimi: yukari kesis long, asagi kesis short")
def s_1576_3(df):
    r = rsi(df.close, V["rsi_n"]); e = ema(r, 21)
    return {"long_giris": _f(yukari_kesti(r, e)), "short_giris": _f(asagi_kesti(r, e))}


@kayit("1582.0", "n_bar(20) bar hareket > atr_kat(2.0)*ATR sonrasi ters renkli bar -> ters yon (haber verisi yok, hareket esigiyle); yari geri alma olcumu kodlanmadi")
def s_1582_0(df):
    mv = df.close - df.close.shift(V["n_bar"]); a = atr(df)
    return {"short_giris": _f((mv > V["atr_kat"] * a) & (df.close < df.open)), "long_giris": _f((mv < -V["atr_kat"] * a) & (df.close > df.open))}


@kayit("1589.0", "kapanis, onceki tum zamanlarin zirvesinin %50 (kartta ornek) altinda -> long; parcali alim/nakit butcesi kodlanmadi; yalniz long")
def s_1589_0(df):
    return {"long_giris": _f(df.close <= 0.5 * df.close.cummax())}


@kayit("1602.1", "govde > atr_kat(2.0)*SMA(govde,n_bar=20) (k kartta yok); mum yonunde devam (boga->long, ayi->short)")
def s_1602_1(df):
    k = govde(df) > V["atr_kat"] * sma(govde(df), V["n_bar"]).shift(1)
    return {"long_giris": _f(k & (df.close > df.open)), "short_giris": _f(k & (df.close < df.open))}


@kayit("1602.3", "dar aralikli mum = ortak nr(7) onceki barda; sonraki kapanis onceki yuksegi asarsa long, dusugu kirarsa short; kart kisa zaman dilimi")
def s_1602_3(df):
    n = nr(df).shift(1, fill_value=False)
    return {"long_giris": _f(n & (df.close > df.high.shift(1))), "short_giris": _f(n & (df.close < df.low.shift(1)))}


@kayit("1608.5", "ust zaman dilimi trendi (ust_tf, 1d veri icin haftalik trend_yonu) yonunde: pin bar (cekic/kayan yildiz) veya ic mum kirilimi (ana mum yuksek/dusugu, kapanisla); stop fitil ucu kodlanmadi (varsayilan); kart kisa zaman dilimi")
def s_1608_5(df):
    ut = _ust_trend(df); im = ic_mum(df).shift(1, fill_value=False)
    lg = cekic(df) | (im & (df.close > df.high.shift(2))); sg = kayan_yildiz(df) | (im & (df.close < df.low.shift(2)))
    return {"long_giris": _f(lg & (ut == 1)), "short_giris": _f(sg & (ut == -1))}


@kayit("1625.1", "tek bar degisimi > atr_kat(2.0)*ATR(onceki bar) sonrasi ters yon (yukari -> short, asagi -> long); 'cok sert kisa surede' esigi kartta yok")
def s_1625_1(df):
    d = df.close - df.close.shift(1); a = atr(df).shift(1)
    return {"short_giris": _f(d > V["atr_kat"] * a), "long_giris": _f(d < -V["atr_kat"] * a)}


@kayit("1634.4", "rejim: ATR'nin ma_cok_uzun(200) barlik yuzdelik sirasi <= 0.5 dusuk vol (esik varsayim) -> sikisma kirilimi (BB genisligi n_bar en dar, kapanis bandi asar); > 0.5 yuksek vol -> range kenari (Bollinger 20,2.0 disi kapanis ters yon)")
def s_1634_4(df):
    sk, lo, mid, up = _sikisma(df); dus = atr(df).rolling(V["ma_cok_uzun"]).rank(pct=True) <= 0.5; sk = sk.shift(1, fill_value=False)
    return {"long_giris": _f((dus & sk & (df.close > up)) | (~dus & (df.close < lo))), "short_giris": _f((dus & sk & (df.close < lo)) | (~dus & (df.close > up)))}


@kayit("1642.5", "cimbiz: iki ardisik dusuk (yuksek) farki <= 0.1*ATR (ATR'nin kucuk kesri = ortak doji orani 0.1); trend_yonu ters (-1 dip / +1 tepe); sonraki mum yon renginde ve onceki mumun yuksegini/dusugunu asar")
def s_1642_5(df):
    a = atr(df).shift(1)
    tb = ((df.low.shift(1) - df.low.shift(2)).abs() <= 0.1 * a) & (trend_yonu(df).shift(2) == -1)
    tt = ((df.high.shift(1) - df.high.shift(2)).abs() <= 0.1 * a) & (trend_yonu(df).shift(2) == 1)
    return {"long_giris": _f(tb & (df.close > df.open) & (df.close > df.high.shift(1))), "short_giris": _f(tt & (df.close < df.open) & (df.close < df.low.shift(1)))}


@kayit("1615.1", "spike = govde > atr_kat(2.0)*SMA(govde,20) (onceki); trend yonunde (spike yonu): n_bar(20) bar icinde spike orta noktasina geri cekilip ayni yonde kapanis -> giris; stop spike'in otesi kapanisla")
def s_1615_1(df):
    ab = sma(govde(df), V["n_bar"]).shift(1); sp = govde(df) > V["atr_kat"] * ab; n = V["n_bar"]
    su = _f(sp & (df.close > df.open)); sd = _f(sp & (df.close < df.open)); mid = (df.high + df.low) / 2
    mu = mid.where(su).ffill(limit=n).shift(1); md = mid.where(sd).ffill(limit=n).shift(1)
    lu = df.low.where(su).ffill(limit=n).shift(1); hd = df.high.where(sd).ffill(limit=n).shift(1)
    lg = _f((df.low <= mu) & (df.close > mu) & (df.close > df.open)); sg = _f((df.high >= md) & (df.close < md) & (df.close < df.open))
    return {"long_giris": lg, "short_giris": sg, "long_cikis": _f(df.close < lu), "short_cikis": _f(df.close > hd)}


@kayit("1392.3", "spike = uzun fitil (kayan_yildiz/cekic, oran 2.0) ve asiri_hacim; ilk 3 bar icinde fiyat spike orta noktasina donerse ters yon (ust fitil -> short, alt fitil -> long)")
def s_1392_3(df):
    mid = (df.high + df.low) / 2; hu = _f(kayan_yildiz(df) & asiri_hacim(df)); hd = _f(cekic(df) & asiri_hacim(df))
    mu = mid.where(hu).ffill(limit=3).shift(1); md = mid.where(hd).ffill(limit=3).shift(1)
    return {"short_giris": _f(df.close <= mu), "long_giris": _f(df.close >= md)}


@kayit("1587.6", "uc ardisik ayni renkli bar, hacim ve govde azaliyor; yon ters: yukari barlar -> short, asagi -> long; sabit kisa zaman cikisi 5 bar (pivot_n, kartta sure yok); kart kisa zaman dilimi")
def s_1587_6(df):
    g = govde(df); dec = (df.volume < df.volume.shift(1)) & (df.volume.shift(1) < df.volume.shift(2)) & (g < g.shift(1)) & (g.shift(1) < g.shift(2))
    up = (df.close > df.open) & (df.close.shift(1) > df.open.shift(1)) & (df.close.shift(2) > df.open.shift(2))
    dn = (df.close < df.open) & (df.close.shift(1) < df.open.shift(1)) & (df.close.shift(2) < df.open.shift(2))
    sg = _f(dec & up); lg = _f(dec & dn); n = V["pivot_n"]
    return {"short_giris": sg, "long_giris": lg, "short_cikis": sg.shift(n, fill_value=False), "long_cikis": lg.shift(n, fill_value=False)}


@kayit("1197.2", "Hurst: R/S (olcek 8,16,32,64) kayan ma_cok_uzun(200) bar log getirilerinde; H>0.55 trend: trend_yonu yonunde; H<0.45 range: Bollinger(20,2.0) disi kapanis ters yon; arada islem yok (+-0.05 bandi varsayim)")
def s_1197_2(df):
    h = np.log(df.close).diff().rolling(V["ma_cok_uzun"]).apply(_hurst, raw=True); t = trend_yonu(df); lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    tr = h > 0.55; rg = h < 0.45
    return {"long_giris": _f((tr & (t == 1)) | (rg & (df.close < lo))), "short_giris": _f((tr & (t == -1)) | (rg & (df.close > up)))}


@kayit("1442.2", "Renko: tuglada boyut = ATR (tugla olusurken); N=3 ardisik tugla (kartta N yok); ters tuglada cikis; ters yone donus 2 tugla")
def s_1442_2(df):
    c = df.close.to_numpy(); a = atr(df).to_numpy(); m = len(c); N = 3
    lg = np.zeros(m, bool); sg = np.zeros(m, bool); lc = np.zeros(m, bool); sc = np.zeros(m, bool)
    ref = None; d = 0; cnt = 0
    for i in range(m):
        if np.isnan(a[i]) or np.isnan(c[i]): continue
        if ref is None: ref = c[i]; continue
        b = a[i]; diff = c[i] - ref
        if diff >= b and d >= 0:
            n = int(diff // b); ref += n * b; cnt = cnt + n if d == 1 else n; d = 1
        elif diff <= -b and d <= 0:
            n = int(-diff // b); ref -= n * b; cnt = cnt + n if d == -1 else n; d = -1
        elif d == 1 and diff <= -2 * b:
            n = int(-diff // b) - 1; ref -= (n + 1) * b; cnt = n; d = -1; lc[i] = True
        elif d == -1 and diff >= 2 * b:
            n = int(diff // b) - 1; ref += (n + 1) * b; cnt = n; d = 1; sc[i] = True
        if d == 1 and cnt >= N: lg[i] = True
        if d == -1 and cnt >= N: sg[i] = True
    I = df.index
    return {"long_giris": pd.Series(lg, index=I), "short_giris": pd.Series(sg, index=I), "long_cikis": pd.Series(lc, index=I), "short_cikis": pd.Series(sc, index=I)}


@kayit("1502.0", "KAMA: verimlilik orani = |net hareket|/toplam hareket, periyot roc_n(10); hizli/yavas 2/30 (standart KAMA); kapanis KAMA'yi yukari kesince long, asagi kesince short")
def s_1502_0(df):
    c = df.close.to_numpy(); m = len(c); n = V["roc_n"]; k = np.full(m, np.nan)
    ch = pd.Series(c).diff().abs().rolling(n).sum().to_numpy(); net = (pd.Series(c) - pd.Series(c).shift(n)).abs().to_numpy()
    f, s = 2 / 3, 2 / 31
    for i in range(m):
        if np.isnan(ch[i]) or ch[i] == 0: continue
        if np.isnan(k[i - 1]) if i > 0 else True: k[i] = c[i]; continue
        sc = (net[i] / ch[i] * (f - s) + s) ** 2; k[i] = k[i - 1] + sc * (c[i] - k[i - 1])
    ks = pd.Series(k, index=df.index)
    return {"long_giris": _f(yukari_kesti(df.close, ks)), "short_giris": _f(asagi_kesti(df.close, ks))}


@kayit("1457.3", "yeni tum zamanlarin zirvesi (high > onceki tum yuksekler) -> short ('ATH duzeltme getirir' iddiasi); yon karttan cikarildi; ileri getiri dagilimi olcumu kodlanmadi")
def s_1457_3(df):
    return {"short_giris": _f(df.high > df.high.shift(1).cummax())}


@kayit("1430.0", "ust zaman dilimi (ust_tf) kapanis hem SMA20 hem SMA50 ustunde ve ayni anda taban: low<=SMA20, boga mumu, kapanis SMA20 ustunde -> long (short tersi); cikis: kapanis uzun ortalamaya (SMA50) ulasinca")
def s_1430_0(df):
    k = _kural(df); s20, s50 = sma(df.close, V["ma_kisa"]), sma(df.close, V["ma_uzun"])
    hc, h20, h50 = ust_tf(df.close, df, k), ust_tf(s20, df, k), ust_tf(s50, df, k)
    up = (hc > h20) & (hc > h50) & (df.close > s20) & (df.close > s50); dn = (hc < h20) & (hc < h50) & (df.close < s20) & (df.close < s50)
    return {"long_giris": _f(up & (df.low <= s20) & (df.close > df.open)), "short_giris": _f(dn & (df.high >= s20) & (df.close < df.open)),
            "long_cikis": _f(df.close <= s50), "short_cikis": _f(df.close >= s50)}


@kayit("1417.1", "ust zaman dilimi trendi (ust_tf trend_yonu) yonunde; osilator geri cekilmesi: Stokastik %K son pivot_n(5) barda sto_alt(20)/sto_ust(80) bolgesinde; kirilim: kapanis onceki pivot_n bar zirvesini/dibini asar; 5x zaman orani kodlanmadi (tek veri)")
def s_1417_1(df):
    ut = _ust_trend(df); k, d = stoch(df, V["sto_k"], V["sto_d"]); n = V["pivot_n"]
    lg = (ut == 1) & (k.rolling(n).min() < V["sto_alt"]) & (df.close > df.high.shift(1).rolling(n).max())
    sg = (ut == -1) & (k.rolling(n).max() > V["sto_ust"]) & (df.close < df.low.shift(1).rolling(n).min())
    return {"long_giris": _f(lg), "short_giris": _f(sg)}


@kayit("1519.1", "4 gosterge: kapanis>SMA(ma_uzun=50); RSI(14)>50; MACD histogram>0; kapanis>kapanis(mom_n=20 once); en az 3'u ayni yonde -> giris (RSI orta cizgisi 50 standart)")
def s_1519_1(df):
    h = macd(df.close, *V["macd"])[2]
    u = (df.close > sma(df.close, V["ma_uzun"])).astype(int) + (rsi(df.close, V["rsi_n"]) > 50).astype(int) + (h > 0).astype(int) + (df.close > df.close.shift(V["mom_n"])).astype(int)
    d = (df.close < sma(df.close, V["ma_uzun"])).astype(int) + (rsi(df.close, V["rsi_n"]) < 50).astype(int) + (h < 0).astype(int) + (df.close < df.close.shift(V["mom_n"])).astype(int)
    return {"long_giris": _f(u >= 3), "short_giris": _f(d >= 3)}


@kayit("1526.1", "formasyon seti: cekic/boga yutan (long), kayan yildiz/ayi yutan (short); EMA(ma_uzun=50) ustunde/altinda iken kabul (kart 50 ya da 200)")
def s_1526_1(df):
    e = ema(df.close, V["ma_uzun"])
    return {"long_giris": _f(LONG_FORM(df) & (df.close > e)), "short_giris": _f(SHORT_FORM(df) & (df.close < e))}


@kayit("1332.0", "formasyon seti: cekic/boga yutan (long), kayan yildiz/ayi yutan (short); onay: Stokastik %K>%D (long) / <(short) VEYA kapanis SMA(ma_uzun=50) ustunde/altinda")
def s_1332_0(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"]); m = sma(df.close, V["ma_uzun"])
    return {"long_giris": _f(LONG_FORM(df) & ((k > d) | (df.close > m))), "short_giris": _f(SHORT_FORM(df) & ((k < d) | (df.close < m)))}


@kayit("1454.5", "boga: cekic/boga yutan -> long; ayi: kayan yildiz/ayi yutan -> short; devam formasyonlari kartta tanimsiz, kodlanmadi; kart kisa zaman dilimi")
def s_1454_5(df):
    return {"long_giris": _f(LONG_FORM(df)), "short_giris": _f(SHORT_FORM(df))}


@kayit("1319.0", "SMA(ma_kisa=20) (kartta periyot yok): fiyat SMA'yi yukari keser ve SMA yukseliyor -> long; asagi keser ve SMA dusuyor -> short; uzaklasinca kar alma yorumu kodlanmadi")
def s_1319_0(df):
    m = sma(df.close, V["ma_kisa"])
    return {"long_giris": _f(yukari_kesti(df.close, m) & (m > m.shift(1))), "short_giris": _f(asagi_kesti(df.close, m) & (m < m.shift(1)))}


@kayit("1280.3", "formasyon yonunde: cekic/boga yutan -> long, kayan yildiz/ayi yutan -> short (kartta 'trend yonunde' belirsiz, rule 12); stop formasyon ucu kapanisla; kart kisa zaman dilimi (15m)")
def s_1280_3(df):
    lg = _f(LONG_FORM(df)); sg = _f(SHORT_FORM(df))
    return {"long_giris": lg, "short_giris": sg,
            "long_cikis": _f(df.close < _seviye(lg, df.low).shift(1)), "short_cikis": _f(df.close > _seviye(sg, df.high).shift(1))}


@kayit("1381.0", "sikisma = BB genisligi son n_bar(20) barin en dari (bir onceki n_bar icinde en az bir kez); kapanis bandin disina cikip sonraki barda bant icine donerse donus yonunde giris")
def s_1381_0(df):
    sk, lo, mid, up = _sikisma(df); r = sk.astype(float).rolling(V["n_bar"]).max().shift(1) > 0
    return {"short_giris": _f(r & (df.close.shift(1) > up.shift(1)) & (df.close < up)), "long_giris": _f(r & (df.close.shift(1) < lo.shift(1)) & (df.close > lo))}


@kayit("1573.5", "RSI(14) 70/30 (kartta); yon kartta belirsiz: ortalamaya donus (30'u yukari kesince long, 70'i asagi kesince short, 1573.1 ile ayni); kart kisa zaman dilimi")
def s_1573_5(df):
    r = rsi(df.close, 14)
    return {"long_giris": _f(yukari_kesti(r, 30)), "short_giris": _f(asagi_kesti(r, 70))}


# KODLANMADI
KODLANMADI["d-kartlar#1170.0"] = "saat penceresi"
KODLANMADI["d-kartlar#1170.1"] = "saat penceresi"
KODLANMADI["d-kartlar#1177.4"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1181.4"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1190.4"] = "saat penceresi"
KODLANMADI["d-kartlar#1191.0"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1198.3"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1208.0"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1208.2"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1208.3"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1208.4"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1213.0"] = "saat penceresi"
KODLANMADI["d-kartlar#1216.2"] = "saat penceresi"
KODLANMADI["d-kartlar#1216.6"] = "saat penceresi"
KODLANMADI["d-kartlar#1229.2"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1230.2"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1241.3"] = "saat penceresi"
KODLANMADI["d-kartlar#1241.4"] = "saat penceresi"
KODLANMADI["d-kartlar#1249.1"] = "vadeli verisi yok"
KODLANMADI["d-kartlar#1253.6"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1258.2"] = "vadeli verisi yok"
KODLANMADI["d-kartlar#1260.2"] = "vadeli verisi yok"
KODLANMADI["d-kartlar#1270.3"] = "saat penceresi"
KODLANMADI["d-kartlar#1270.6"] = "saat penceresi"
KODLANMADI["d-kartlar#1271.0"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1271.1"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1271.3"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1271.4"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1275.5"] = "saat penceresi"
KODLANMADI["d-kartlar#1287.5"] = "saat penceresi"
KODLANMADI["d-kartlar#1287.6"] = "saat penceresi"
KODLANMADI["d-kartlar#1288.1"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1289.0"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1290.6"] = "saat penceresi"
KODLANMADI["d-kartlar#1304.2"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1310.0"] = "çoklu varlık"
KODLANMADI["d-kartlar#1310.5"] = "çoklu varlık"
KODLANMADI["d-kartlar#1314.1"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1327.3"] = "saat penceresi"
KODLANMADI["d-kartlar#1333.3"] = "saat penceresi"
KODLANMADI["d-kartlar#1338.4"] = "saat penceresi"
KODLANMADI["d-kartlar#1344.5"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1347.0"] = "çoklu varlık"
KODLANMADI["d-kartlar#1347.3"] = "saat penceresi"
KODLANMADI["d-kartlar#1365.4"] = "saat penceresi"
KODLANMADI["d-kartlar#1384.0"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1389.1"] = "vadeli verisi yok"
KODLANMADI["d-kartlar#1392.2"] = "saat penceresi"
KODLANMADI["d-kartlar#1396.3"] = "çoklu varlık"
KODLANMADI["d-kartlar#1401.6"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1403.0"] = "vadeli verisi yok"
KODLANMADI["d-kartlar#1422.1"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1424.1"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1431.2"] = "çoklu varlık"
KODLANMADI["d-kartlar#1431.3"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1440.3"] = "saat penceresi"
KODLANMADI["d-kartlar#1444.0"] = "vadeli verisi yok"
KODLANMADI["d-kartlar#1454.1"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1457.4"] = "saat penceresi"
KODLANMADI["d-kartlar#1466.0"] = "saat penceresi"
KODLANMADI["d-kartlar#1471.0"] = "saat penceresi"
KODLANMADI["d-kartlar#1484.4"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1489.4"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1501.0"] = "çoklu varlık"
KODLANMADI["d-kartlar#1501.1"] = "çoklu varlık"
KODLANMADI["d-kartlar#1502.2"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1512.4"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1513.4"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1519.5"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1526.5"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1529.2"] = "vadeli verisi yok"
KODLANMADI["d-kartlar#1538.3"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1540.4"] = "saat penceresi"
KODLANMADI["d-kartlar#1547.5"] = "vadeli verisi yok"
KODLANMADI["d-kartlar#1560.0"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1579.3"] = "saat penceresi"
KODLANMADI["d-kartlar#1580.2"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1585.1"] = "çoklu varlık"
KODLANMADI["d-kartlar#1587.3"] = "saat penceresi"
KODLANMADI["d-kartlar#1596.0"] = "vadeli verisi yok"
KODLANMADI["d-kartlar#1601.0"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1601.3"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1610.2"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1611.0"] = "çoklu varlık"
KODLANMADI["d-kartlar#1611.2"] = "çoklu varlık"
KODLANMADI["d-kartlar#1613.1"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1615.0"] = "saat penceresi"
KODLANMADI["d-kartlar#1621.2"] = "saat penceresi"
KODLANMADI["d-kartlar#1621.3"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1625.0"] = "çoklu varlık"
KODLANMADI["d-kartlar#1626.3"] = "saat penceresi"
KODLANMADI["d-kartlar#1628.2"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1630.1"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1641.4"] = "çoklu varlık"
KODLANMADI["d-kartlar#1642.6"] = "saat penceresi"
KODLANMADI["d-kartlar#1645.0"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1645.5"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1645.6"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1648.4"] = "filtre: giriş yok"
KODLANMADI["d-kartlar#1650.2"] = "saat penceresi"
