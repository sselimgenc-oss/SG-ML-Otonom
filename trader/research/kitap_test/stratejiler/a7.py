from ortak import *
STRATEJILER, KODLANMADI, NOT = {}, {}, {}
P = "d-kartlar#"


def _seri(x, df): return pd.Series(x, index=df.index)


def _onceki(df, kol, f, per):
    """Önceki gün ('g') / önceki hafta ('h') yüksek-düşük: yalnız tamamlanmış dönem."""
    key = df.index.normalize() if per == "g" else df.index.tz_localize(None).to_period("W")
    g = df[kol].groupby(key).agg(f)
    return pd.Series(key, index=df.index).map(g.shift(1))


def s_1662_4(df):
    lo, _, up = bollinger(df.close, 18, V["bb_k"])
    return {"long_giris": (df.close.shift(1) < lo.shift(1)) & (df.close >= lo),
            "short_giris": (df.close.shift(1) > up.shift(1)) & (df.close <= up)}
STRATEJILER[P + "1662.4"] = s_1662_4
NOT[P + "1662.4"] = "kart kısa zaman dilimi; 1,5 saat = 5m'de 18 bar -> bb_n=18; bb_k=2.0 varsayılan; banttan çıkıp içeri dönüşte bant tarafına göre long(alt)/short(üst); stop/çıkış motor varsayılanı"


def s_1667_0(df):
    ix = df.index
    pen = _seri(((ix.month == 12) & (ix.day >= 27)) | ((ix.month == 1) & (ix.day <= 2)), df)
    return {"long_giris": pen, "long_cikis": ~pen}
STRATEJILER[P + "1667.0"] = s_1667_0
NOT[P + "1667.0"] = "son ~5 işlem günü = 27-31 Aralık, ilk ~2 gün = 1-2 Ocak (takvim günü, 7/24 varlık); yalnız long; pencere dışında çıkış; stop motor varsayılanı 2xATR; ETIKET Z ama takvim kuralı 1d'de anlamlı"


def s_1671_6(df):
    kk, _ = stoch(df, V["sto_k"], V["sto_d"])
    return {"long_giris": yukari_kesti(kk, 20), "short_giris": asagi_kesti(kk, 80)}
STRATEJILER[P + "1671.6"] = s_1671_6
NOT[P + "1671.6"] = "kart kısa zaman dilimi; %K 20 altından yukarı kesişim long, 80 üstünden aşağı kesişim short; sto_k=14, sto_d=3 varsayılan; stop/çıkış motor varsayılanı"


def s_1680_6(df):
    a, b = sma(df.close, 50), sma(df.close, 200)
    return {"long_giris": yukari_kesti(a, b), "short_giris": asagi_kesti(a, b)}
STRATEJILER[P + "1680.6"] = s_1680_6
NOT[P + "1680.6"] = "ortalama türü kartta yok: SMA varsayıldı; stop/çıkış motor varsayılanı (ters kesişimde çık)"


def s_1693_0(df):
    ust, alt = donchian(df, 252)
    cu, ca = df.close > ust, df.close < alt
    return {"long_giris": cu & ~cu.shift(1, fill_value=False), "short_giris": ca & ~ca.shift(1, fill_value=False)}
STRATEJILER[P + "1693.0"] = s_1693_0
NOT[P + "1693.0"] = "52 hafta = 252 bar (günlük işlem günü), kısa zaman diliminde 252 bar kullanılır; seviye önceki 252 barın en yüksek/en düşüğü, kapanışla ilk aşış; stop/çıkış motor varsayılanı"


def s_1731_3(df):
    r = rsi(df.close, V["rsi_n"])
    return {"long_giris": asagi_kesti(r, V["rsi_alt"]), "short_giris": yukari_kesti(r, V["rsi_ust"])}
STRATEJILER[P + "1731.3"] = s_1731_3
NOT[P + "1731.3"] = "kartta eşik yok: rsi_n=14, rsi_alt=30, rsi_ust=70 varsayılan; RSI 30'un altına inince long, 70'in üstüne çıkınca short; stop/çıkış motor varsayılanı"


def s_1780_0(df):
    c = df.close
    kosul = ((c / c.shift(252) - 1) > 0) & (c > sma(c, 210))
    return {"long_giris": kosul, "long_cikis": ~kosul}
STRATEJILER[P + "1780.0"] = s_1780_0
NOT[P + "1780.0"] = "12 ay=252 bar, 10 ay=210 bar (ay=21 işlem günü); yalnız long; koşul bozulunca kapat; stop motor varsayılanı 2xATR (kartta stop yok)"


def s_1788_6(df):
    kk, _ = stoch(df, V["sto_k"], V["sto_d"])
    return {"long_giris": yukari_kesti(kk, 20), "short_giris": asagi_kesti(kk, 80)}
STRATEJILER[P + "1788.6"] = s_1788_6
NOT[P + "1788.6"] = "kart kısa zaman dilimi; %K 80 üstünden aşağı kesişim short, 20 altından yukarı kesişim long; sto_k=14, sto_d=3 varsayılan; 'hedef kısa, stop sıkı' sayısız: motor varsayılanı"


def s_1792_2(df):
    c, a = df.close.to_numpy(float), atr(df).to_numpy(float)
    n = len(c); up = np.zeros(n, bool); dn = np.zeros(n, bool); ref = np.nan
    for i in range(n):
        if np.isnan(a[i]): continue
        if np.isnan(ref): ref = c[i]; continue
        br = V["atr_kat"] * a[i]
        if c[i] >= ref + br:
            ref += int((c[i] - ref) // br) * br; up[i] = True
        elif c[i] <= ref - br:
            ref -= int((ref - c[i]) // br) * br; dn[i] = True
    return {"long_giris": _seri(up, df), "short_giris": _seri(dn, df)}
STRATEJILER[P + "1792.2"] = s_1792_2
NOT[P + "1792.2"] = "kart kısa zaman dilimi; tuğla = atr_kat(2.0 varsayılan)xATR(14), bar kapanışı referanstan bir tuğla uzaklaşınca yeni tuğla; yukarı tuğla long, aşağı short; 'stop son ters tuğla başlangıcı' motor 2xATR stop ile yaklaşıldı"


def s_1830_6(df):
    d = ema(df.close, 3) - ema(df.close, 6)
    return {"long_giris": yukari_kesti(d, 0), "short_giris": asagi_kesti(d, 0)}
STRATEJILER[P + "1830.6"] = s_1830_6
NOT[P + "1830.6"] = "kart kısa zaman dilimi; EMA3-EMA6 farkı işaret değiştirince giriş, ters kesişimde çık; 'kısa zaman aşımı' sayı yok, uygulanmadı; stop motor varsayılanı"


def s_1937_0(df):
    _, _, h = macd(df.close, *V["macd"])
    k = (h.shift(3) > h.shift(4)) & (h < h.shift(1)) & (h.shift(1) < h.shift(2)) & (h.shift(2) < h.shift(3)) & (h > 0)
    return {"short_giris": k}
STRATEJILER[P + "1937.0"] = s_1937_0
NOT[P + "1937.0"] = "macd=(12,26,9) varsayılan; histogram 3 bar önce yerel zirve, sonra 3 bar üst üste azalmış ve hâlâ >0 (kesişim olmadan) -> short; 'trend yönünde filtre' kartta tanımsız, uygulanmadı; stop/çıkış motor varsayılanı"


def s_1937_4(df):
    m, s, _ = macd(df.close, *V["macd"])
    return {"long_giris": yukari_kesti(m, s), "short_giris": asagi_kesti(m, s)}
STRATEJILER[P + "1937.4"] = s_1937_4
NOT[P + "1937.4"] = "kart kısa zaman dilimi; macd=(12,26,9) varsayılan; 'sıkı stop, hızlı kâr al' sayısız: motor varsayılanı"


def s_1949_4(df):
    c = df.close
    lo, mid, up = bollinger(c, V["bb_n"], V["bb_k"])
    yatay = adx(df, V["adx_n"])[0] < V["adx_esik"]
    return {"long_giris": yatay & (df.low <= lo), "short_giris": yatay & (df.high >= up),
            "long_cikis": c >= mid, "short_cikis": c <= mid}
STRATEJILER[P + "1949.4"] = s_1949_4
NOT[P + "1949.4"] = "kart kısa zaman dilimi; bb_n=20, bb_k=2.0, adx_n=14, adx_esik=25 varsayılan (yatay = ADX<25); hedef orta bant (kapanış orta banda ulaşınca çık); 'birkaç pip' stop sayısız: motor varsayılanı 2xATR"


def s_1951_2(df):
    def olay(kol, f, per, yon):
        L = _onceki(df, kol, f, per)
        if yon == "s": e = (df.high.rolling(3).max() > L) & (df.close < L)
        else: e = (df.low.rolling(3).min() < L) & (df.close > L)
        return e & ~e.shift(1, fill_value=False)
    sh = olay("high", "max", "g", "s") | olay("high", "max", "h", "s")
    lg = olay("low", "min", "g", "l") | olay("low", "min", "h", "l")
    return {"long_giris": lg, "short_giris": sh}
STRATEJILER[P + "1951.2"] = s_1951_2
NOT[P + "1951.2"] = "önceki gün/hafta yüksek-düşük (tamamlanmış dönem); seviye son 3 barda (1-3 mum) kırılıp kapanış seviyenin içine dönerse ters yön; 'kırılım ucunun ötesine stop' motor 2xATR ile yaklaşıldı"


def s_1996_0(df):
    s = sma(df.close, 20)
    return {"long_giris": df.close > s, "long_cikis": df.close <= s}
STRATEJILER[P + "1996.0"] = s_1996_0
NOT[P + "1996.0"] = "yalnız long; kapanış SMA20 üstündeyse long, altında nakit (ertesi bar açılışında); stop motor varsayılanı"


def s_1996_4(df):
    s = sma(df.close, V["ma_kisa"])
    return {"long_giris": df.close > s, "short_giris": df.close < s}
STRATEJILER[P + "1996.4"] = s_1996_4
NOT[P + "1996.4"] = "kartta MA periyodu yok: ma_kisa=20 SMA varsayılan (kardeş kart 1996.0 ile aynı); stop/çıkış motor varsayılanı"


def s_1997_5(df):
    a, b = ema(df.close, V["ma_kisa"]), ema(df.close, V["ma_uzun"])
    return {"long_giris": yukari_kesti(a, b), "short_giris": asagi_kesti(a, b)}
STRATEJILER[P + "1997.5"] = s_1997_5
NOT[P + "1997.5"] = "kartta periyot yok: ma_kisa=20, ma_uzun=50 EMA varsayılan; ters çaprazda çık (motor ters sinyal çıkışı)"


def s_2035_1(df):
    a, b = ema(df.close, 10), ema(df.close, 50)
    return {"long_giris": yukari_kesti(a, b), "short_giris": asagi_kesti(a, b)}
STRATEJILER[P + "2035.1"] = s_2035_1
NOT[P + "2035.1"] = "kart kısa zaman dilimi; kesişim yönünde giriş, ters kesişimde çık; stop motor varsayılanı"


def s_2035_3(df):
    c = df.close
    lo, _, up = bollinger(c, 20, 2.0)
    r = rsi(c, 14)
    sk = stoch(df, 5, 3)[1]
    return {"short_giris": (c > up) & (r > 70) & (sk < sk.shift(1)),
            "long_giris": (c < lo) & (r < 30) & (sk > sk.shift(1))}
STRATEJILER[P + "2035.3"] = s_2035_3
NOT[P + "2035.3"] = "kart kısa zaman dilimi; yavaş stokastik (5,3,3): slow %K = fast %K(5)'in 3 SMA'sı; 'dönmeye başladı' = slow %K bir önceki bara göre aşağı (short) / yukarı (long); stop/çıkış motor varsayılanı"


def s_2040_2(df):
    up = df.close > df.open; dn = df.close < df.open
    sh = up.shift(1, fill_value=False) & up.shift(2, fill_value=False) & (df.low < df.low.shift(1))
    lg = dn.shift(1, fill_value=False) & dn.shift(2, fill_value=False) & (df.high > df.high.shift(1))
    return {"long_giris": lg, "short_giris": sh}
STRATEJILER[P + "2040.2"] = s_2040_2
NOT[P + "2040.2"] = "'yükselen/düşen çubuk' = kapanış>açılış / kapanış<açılış; 3. çubuk kapanışında 2. çubuğun düşüğü/yükseği kırılmışsa (bar içi kırılım kapanışta teyit) ters yön; 'stop 3. çubuğun karşı ucu' motor 2xATR ile yaklaşıldı"


def s_2154_0(df):
    ust, alt = donchian(df, V["kanal_n"])
    return {"long_giris": (df.low < alt) & (df.close > alt), "short_giris": (df.high > ust) & (df.close < ust)}
STRATEJILER[P + "2154.0"] = s_2154_0
NOT[P + "2154.0"] = "N=kanal_n=20 varsayılan; 'kısa sürede geri alınırsa' sayısız: aynı barda kırılıp kapanışta seviyenin içine dönüş alındı; 'stop kırılım ucunun ötesi' motor 2xATR ile yaklaşıldı"


def s_2184_0(df):
    N = V["n_bar"]; a = atr(df)
    def yon(kol, tepe):
        s = df[kol]
        M = s.shift(1).rolling(N).max() if tepe else s.shift(1).rolling(N).min()
        cnt = sum((((s.shift(k) >= M - 0.3 * a) if tepe else (s.shift(k) <= M + 0.3 * a)).astype(int)) for k in range(1, N + 1))
        if tepe: brk = (s > M) & (s <= M + 0.5 * a)
        else: brk = (s < M) & (s >= M - 0.5 * a)
        brk = brk & (cnt >= 2) & (cnt <= 3)
        e = None
        for lag in range(0, 4):
            x = brk.shift(lag, fill_value=False) & ((df.close < M.shift(lag)) if tepe else (df.close > M.shift(lag)))
            e = x if e is None else (e | x)
        return e & ~e.shift(1, fill_value=False)
    return {"short_giris": yon("high", True), "long_giris": yon("low", False)}
STRATEJILER[P + "2184.0"] = s_2184_0
NOT[P + "2184.0"] = "'son N mum' için N=n_bar=20 varsayılan; yakın eşit zirve: penceredeki en yüksek ile farkı <0.3xATR olan bar sayısı (en yükseğin kendisi dahil) 2 veya 3; kırılım zirvenin en fazla 0.5xATR üstü, aynı mumda ya da 1-3 mum içinde kapanışla zirvenin altına dönüş; ATR(14); stop/çıkış motor varsayılanı"


def s_2193_0(df):
    c = df.close
    lo, _, up = bollinger(c, V["bb_n"], V["bb_k"])
    r = rsi(c, V["rsi_n"])
    def bolge(zone, touch):
        g = (~zone).cumsum()
        return (touch & zone).groupby(g).cummax().astype(bool)
    alt = bolge(r < V["rsi_alt"], df.low <= lo)
    ust = bolge(r > V["rsi_ust"], df.high >= up)
    return {"long_giris": yukari_kesti(r, V["rsi_alt"]) & alt.shift(1, fill_value=False),
            "short_giris": asagi_kesti(r, V["rsi_ust"]) & ust.shift(1, fill_value=False)}
STRATEJILER[P + "2193.0"] = s_2193_0
NOT[P + "2193.0"] = "kart kısa zaman dilimi; rsi_n=14, rsi_alt=30, rsi_ust=70, bb_n=20, bb_k=2.0 varsayılan; 'dokunduysa' = aşırı bölgede kalınan dönem içinde bant dokunuşu (düşük<=alt bant / yüksek>=üst bant); RSI eşiği geri geçince giriş; stop/çıkış motor varsayılanı"


def s_2205_0(df):
    s = sma(df.close, V["ma_cok_uzun"])
    return {"long_giris": (boga_yutan(df) | cekic(df)) & (df.close > s),
            "short_giris": ayi_yutan(df) & (df.close < s)}
STRATEJILER[P + "2205.0"] = s_2205_0
NOT[P + "2205.0"] = "'uzun vadeli ortalama' = SMA ma_cok_uzun=200 varsayılan; yükseliş: boğa yutan veya çekiç (ortak tanım) ve kapanış>SMA; düşüş: ayı yutan ve kapanış<SMA; sabah yıldızı ve diğer düşüş formasyonları ortak.py'de kesin tanım olmadığı için kodlanmadı; stop/çıkış motor varsayılanı"


def s_1753_2(df):
    c = df.close
    ten = (df.high.rolling(9).max() + df.low.rolling(9).min()) / 2
    kij = (df.high.rolling(26).max() + df.low.rolling(26).min()) / 2
    sa = ((ten + kij) / 2).shift(26)
    sb = ((df.high.rolling(52).max() + df.low.rolling(52).min()) / 2).shift(26)
    ust, alt = pd.concat([sa, sb], axis=1).max(axis=1), pd.concat([sa, sb], axis=1).min(axis=1)
    ad = adx(df, V["adx_n"])[0] > V["adx_esik"]
    return {"long_giris": yukari_kesti(ten, kij) & ad & (c > ust), "short_giris": asagi_kesti(ten, kij) & ad & (c < alt)}
STRATEJILER[P + "1753.2"] = s_1753_2
NOT[P + "1753.2"] = "Tenkan 9 ve Kijun 26 kartta var (1728.4); Senkou B 52 kartta yok, standart Ichimoku tanımı; bulut 26 bar ileri yansıtılmış (t anında 26 bar önceki değer); ADX eşiği kartta yok: adx_n=14, adx_esik=25 varsayılan; stop/çıkış motor varsayılanı"


KODLANMADI[P + '1650.5'] = 'saat penceresi'
KODLANMADI[P + '1660.2'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1661.3'] = 'filtre: giriş yok'
KODLANMADI[P + '1666.3'] = 'saat penceresi'
KODLANMADI[P + '1666.5'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1668.3'] = "mekanikleştirilemiyor: kuantil seviyeleri ve pencere kartta yok, VARSAYILAN'da da yok"
KODLANMADI[P + '1669.0'] = 'saat penceresi'
KODLANMADI[P + '1669.1'] = 'saat penceresi'
KODLANMADI[P + '1671.1'] = 'çoklu varlık'
KODLANMADI[P + '1681.0'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1681.3'] = 'saat penceresi'
KODLANMADI[P + '1686.0'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '1686.2'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '1689.1'] = 'çoklu varlık'
KODLANMADI[P + '1692.2'] = 'saat penceresi'
KODLANMADI[P + '1693.3'] = 'saat penceresi'
KODLANMADI[P + '1698.1'] = "mekanikleştirilemiyor: trend yönü tanımsız (giriş yönü 'trend yönünde' ama trend ölçüsü yok)"
KODLANMADI[P + '1699.3'] = 'vadeli verisi yok'
KODLANMADI[P + '1701.1'] = 'saat penceresi'
KODLANMADI[P + '1708.7'] = 'filtre: giriş yok'
KODLANMADI[P + '1709.1'] = 'çoklu varlık'
KODLANMADI[P + '1712.1'] = 'saat penceresi'
KODLANMADI[P + '1712.4'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '1714.1'] = 'vadeli verisi yok'
KODLANMADI[P + '1715.3'] = 'saat penceresi'
KODLANMADI[P + '1716.0'] = 'filtre: giriş yok'
KODLANMADI[P + '1716.1'] = 'filtre: giriş yok'
KODLANMADI[P + '1722.0'] = 'çoklu varlık'
KODLANMADI[P + '1724.0'] = 'filtre: giriş yok'
KODLANMADI[P + '1724.1'] = 'filtre: giriş yok'
KODLANMADI[P + '1727.1'] = "mekanikleştirilemiyor: 'aşırı uç seviye' eşiği kartta yok (yuzde_esik=%1 100 barlık ortalamada uç sayılamaz)"
KODLANMADI[P + '1727.2'] = 'vadeli verisi yok'
KODLANMADI[P + '1728.2'] = 'filtre: giriş yok'
KODLANMADI[P + '1728.4'] = 'filtre: giriş yok'
KODLANMADI[P + '1728.6'] = 'filtre: giriş yok'
KODLANMADI[P + '1731.2'] = "mekanikleştirilemiyor: 'seviyelere yaklaştığında' mesafe eşiği kartta yok"
KODLANMADI[P + '1735.3'] = 'filtre: giriş yok'
KODLANMADI[P + '1741.0'] = 'filtre: giriş yok'
KODLANMADI[P + '1741.3'] = 'filtre: giriş yok'
KODLANMADI[P + '1745.2'] = "mekanikleştirilemiyor: volatilite eşiği kartta yok, VARSAYILAN'da karşılığı yok"
KODLANMADI[P + '1746.0'] = 'mekanikleştirilemiyor: N ve yüzdelik dilim kartta yok'
KODLANMADI[P + '1746.1'] = 'filtre: giriş yok'
KODLANMADI[P + '1746.2'] = 'mekanikleştirilemiyor: uzun/küçük gövde ve mum sayısı kartta yok'
KODLANMADI[P + '1746.4'] = "mekanikleştirilemiyor: boşluk eşiği 'ATR'nin kesri' sayısız"
KODLANMADI[P + '1747.1'] = 'vadeli verisi yok'
KODLANMADI[P + '1747.3'] = 'filtre: giriş yok'
KODLANMADI[P + '1750.3'] = 'mekanikleştirilemiyor: kural mekanikleştirilemiyor (ters yönde ilk teyit mumu, hangi sinyal için belirsiz)'
KODLANMADI[P + '1753.0'] = 'filtre: giriş yok'
KODLANMADI[P + '1753.3'] = "mekanikleştirilemiyor: Kijun 'düz (~0 eğim)' eşiği ve giriş mesafesi kartta yok"
KODLANMADI[P + '1753.6'] = 'filtre: giriş yok'
KODLANMADI[P + '1754.0'] = 'filtre: giriş yok'
KODLANMADI[P + '1754.1'] = 'filtre: giriş yok'
KODLANMADI[P + '1754.2'] = 'filtre: giriş yok'
KODLANMADI[P + '1762.0'] = 'filtre: giriş yok'
KODLANMADI[P + '1777.0'] = 'vadeli verisi yok'
KODLANMADI[P + '1778.2'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1780.4'] = 'çoklu varlık'
KODLANMADI[P + '1786.0'] = 'filtre: giriş yok'
KODLANMADI[P + '1786.3'] = 'saat penceresi'
KODLANMADI[P + '1788.2'] = 'filtre: giriş yok'
KODLANMADI[P + '1788.3'] = 'saat penceresi'
KODLANMADI[P + '1788.4'] = 'filtre: giriş yok'
KODLANMADI[P + '1789.4'] = 'filtre: giriş yok'
KODLANMADI[P + '1789.5'] = 'saat penceresi'
KODLANMADI[P + '1792.0'] = 'mekanikleştirilemiyor: dönüş mesafesi ve blok tanımı sayısız, yön tanımsız'
KODLANMADI[P + '1792.3'] = 'mekanikleştirilemiyor: Kagi geri dönüş eşiği kartta yok'
KODLANMADI[P + '1796.0'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1801.4'] = 'mekanikleştirilemiyor: üst zaman dilimi trendinin ölçüsü kartta yok'
KODLANMADI[P + '1807.1'] = 'saat penceresi'
KODLANMADI[P + '1807.2'] = 'saat penceresi'
KODLANMADI[P + '1807.4'] = 'filtre: giriş yok'
KODLANMADI[P + '1807.5'] = 'saat penceresi'
KODLANMADI[P + '1808.0'] = 'vadeli verisi yok'
KODLANMADI[P + '1814.2'] = 'filtre: giriş yok'
KODLANMADI[P + '1815.1'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1816.0'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '1819.0'] = 'çoklu varlık'
KODLANMADI[P + '1819.1'] = 'çoklu varlık'
KODLANMADI[P + '1819.4'] = 'çoklu varlık'
KODLANMADI[P + '1819.5'] = 'çoklu varlık'
KODLANMADI[P + '1825.1'] = "mekanikleştirilemiyor: 'ani ve büyük günlük düşüş' eşiği kartta yok"
KODLANMADI[P + '1827.3'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1830.3'] = 'filtre: giriş yok'
KODLANMADI[P + '1832.4'] = 'saat penceresi'
KODLANMADI[P + '1833.0'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1840.2'] = "mekanikleştirilemiyor: 'ATR'nin birkaç katı' ve 'kısa sürede' sayısız"
KODLANMADI[P + '1843.3'] = 'saat penceresi'
KODLANMADI[P + '1843.4'] = 'filtre: giriş yok'
KODLANMADI[P + '1850.1'] = 'çoklu varlık'
KODLANMADI[P + '1852.1'] = 'vadeli verisi yok'
KODLANMADI[P + '1853.0'] = 'filtre: giriş yok'
KODLANMADI[P + '1856.2'] = 'mekanikleştirilemiyor: yüzdelik eşiği ve N kartta yok'
KODLANMADI[P + '1856.4'] = "mekanikleştirilemiyor: 'yükseliş rejimi' tanımı kartta yok"
KODLANMADI[P + '1857.2'] = 'saat penceresi'
KODLANMADI[P + '1857.3'] = 'saat penceresi'
KODLANMADI[P + '1868.3'] = 'mekanikleştirilemiyor: mum sayısı/küçüklük eşiği kartta yok'
KODLANMADI[P + '1869.0'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1870.0'] = 'çoklu varlık'
KODLANMADI[P + '1884.4'] = 'filtre: giriş yok'
KODLANMADI[P + '1886.2'] = 'mekanikleştirilemiyor: daralma yüzdeliği ve süre kartta yok'
KODLANMADI[P + '1888.2'] = 'filtre: giriş yok'
KODLANMADI[P + '1888.6'] = 'mekanikleştirilemiyor: gövde katı kartta yok'
KODLANMADI[P + '1889.0'] = 'saat penceresi'
KODLANMADI[P + '1889.1'] = 'saat penceresi'
KODLANMADI[P + '1891.2'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '1892.1'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '1894.0'] = 'çoklu varlık'
KODLANMADI[P + '1894.2'] = 'mekanikleştirilemiyor: daralma tanımı ve hacim eşiği kartta yok'
KODLANMADI[P + '1894.4'] = 'mekanikleştirilemiyor: trend yönü tanımı kartta yok'
KODLANMADI[P + '1898.1'] = 'filtre: giriş yok'
KODLANMADI[P + '1898.3'] = 'saat penceresi'
KODLANMADI[P + '1898.4'] = 'saat penceresi'
KODLANMADI[P + '1898.5'] = 'filtre: giriş yok'
KODLANMADI[P + '1905.1'] = "mekanikleştirilemiyor: 'üst bölge' kapanış eşiği ve 'belirgin üstünde' sayısız"
KODLANMADI[P + '1905.2'] = 'mekanikleştirilemiyor: işlem yönü belirtilmemiş (kırılma yönüyle test)'
KODLANMADI[P + '1912.6'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1927.0'] = 'çoklu varlık'
KODLANMADI[P + '1927.1'] = 'çoklu varlık'
KODLANMADI[P + '1929.3'] = 'saat penceresi'
KODLANMADI[P + '1929.5'] = 'mekanikleştirilemiyor: gün açılışına göre sapma, aralık 20-30 pip ve gün açılışı gerekir'
KODLANMADI[P + '1930.3'] = 'vadeli verisi yok'
KODLANMADI[P + '1938.3'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1939.4'] = "mekanikleştirilemiyor: 'kısa sürede yükseliş' ve düşüş penceresi sayısız"
KODLANMADI[P + '1951.0'] = 'saat penceresi'
KODLANMADI[P + '1951.1'] = 'çoklu varlık'
KODLANMADI[P + '1951.3'] = 'saat penceresi'
KODLANMADI[P + '1954.3'] = 'filtre: giriş yok'
KODLANMADI[P + '1954.4'] = 'mekanikleştirilemiyor: gövde ve gölge eşikleri kartta yok'
KODLANMADI[P + '1957.0'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '1965.5'] = 'filtre: giriş yok'
KODLANMADI[P + '1965.6'] = 'mekanikleştirilemiyor: gövde ve gölge eşikleri kartta yok'
KODLANMADI[P + '1979.2'] = "mekanikleştirilemiyor: 'aşırı uzaklaşma' ve 'momentum zayıflaması' eşikleri kartta yok"
KODLANMADI[P + '1982.0'] = 'filtre: giriş yok'
KODLANMADI[P + '1983.3'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1993.0'] = 'mekanikleştirilemiyor: kural ağırlık verme/rejim seçimi, giriş sinyali yok'
KODLANMADI[P + '1993.4'] = 'mekanikleştirilemiyor: temel sinyal yok (sinyalleri ters çevir), yüzdelik sinyal tanımsız'
KODLANMADI[P + '1997.2'] = 'mekanikleştirilemiyor: sapma sonrası onay mumu ve zaman sınırı kartta yok'
KODLANMADI[P + '1998.2'] = 'saat penceresi'
KODLANMADI[P + '1998.3'] = 'saat penceresi'
KODLANMADI[P + '2002.4'] = 'çoklu varlık'
KODLANMADI[P + '2008.2'] = 'filtre: giriş yok'
KODLANMADI[P + '2012.0'] = 'saat penceresi'
KODLANMADI[P + '2019.1'] = 'saat penceresi'
KODLANMADI[P + '2020.3'] = "mekanikleştirilemiyor: 'aşırı sapma' ve 'hacim tükenmesi' eşikleri kartta yok"
KODLANMADI[P + '2023.3'] = 'saat penceresi'
KODLANMADI[P + '2024.0'] = 'mekanikleştirilemiyor: Stretch formülü kartta yok (kart: formül açıklanmıyor)'
KODLANMADI[P + '2024.5'] = "mekanikleştirilemiyor: 'çok uzaklaşma' ve 'güç zayıflaması' eşikleri kartta yok"
KODLANMADI[P + '2025.1'] = 'vadeli verisi yok'
KODLANMADI[P + '2025.5'] = 'saat penceresi'
KODLANMADI[P + '2035.0'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '2036.6'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '2039.0'] = "mekanikleştirilemiyor: 'trend yönü' ölçüsü kartta yok"
KODLANMADI[P + '2040.0'] = 'mekanikleştirilemiyor: fitil oranı ve trend tanımı kartta yok (kart: tanım belirsiz)'
KODLANMADI[P + '2040.1'] = 'mekanikleştirilemiyor: trend tanımı kartta yok'
KODLANMADI[P + '2040.4'] = 'mekanikleştirilemiyor: fitil oranı ve trend tanımı kartta yok'
KODLANMADI[P + '2048.3'] = 'filtre: giriş yok'
KODLANMADI[P + '2050.1'] = 'filtre: giriş yok'
KODLANMADI[P + '2062.0'] = 'filtre: giriş yok'
KODLANMADI[P + '2062.1'] = 'filtre: giriş yok'
KODLANMADI[P + '2063.1'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '2065.0'] = 'saat penceresi'
KODLANMADI[P + '2065.1'] = 'saat penceresi'
KODLANMADI[P + '2066.0'] = 'filtre: giriş yok'
KODLANMADI[P + '2066.1'] = 'mekanikleştirilemiyor: MACD sıfır yakınlığı eşiği kartta yok'
KODLANMADI[P + '2066.5'] = "mekanikleştirilemiyor: işlem yönü/eylem tanımsız, yalnız 'güçlü yükseliş say' yorumu"
KODLANMADI[P + '2067.5'] = 'saat penceresi'
KODLANMADI[P + '2068.1'] = 'mekanikleştirilemiyor: yönsüz sinyal, giriş yönü yok'
KODLANMADI[P + '2069.3'] = 'filtre: giriş yok'
KODLANMADI[P + '2070.1'] = 'saat penceresi'
KODLANMADI[P + '2070.4'] = 'saat penceresi'
KODLANMADI[P + '2071.0'] = 'saat penceresi'
KODLANMADI[P + '2071.5'] = 'saat penceresi'
KODLANMADI[P + '2072.0'] = 'saat penceresi'
KODLANMADI[P + '2073.2'] = 'filtre: giriş yok'
KODLANMADI[P + '2077.4'] = 'filtre: giriş yok'
KODLANMADI[P + '2078.1'] = 'çoklu varlık'
KODLANMADI[P + '2078.2'] = 'vadeli verisi yok'
KODLANMADI[P + '2078.6'] = 'filtre: giriş yok'
KODLANMADI[P + '2084.2'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '2090.2'] = 'saat penceresi'
KODLANMADI[P + '2091.0'] = 'çoklu varlık'
KODLANMADI[P + '2091.1'] = 'çoklu varlık'
KODLANMADI[P + '2096.5'] = 'çoklu varlık'
KODLANMADI[P + '2099.0'] = 'filtre: giriş yok'
KODLANMADI[P + '2102.5'] = 'saat penceresi'
KODLANMADI[P + '2107.0'] = 'saat penceresi'
KODLANMADI[P + '2107.1'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '2127.0'] = 'çoklu varlık'
KODLANMADI[P + '2136.0'] = 'çoklu varlık'
KODLANMADI[P + '2136.4'] = 'çoklu varlık'
KODLANMADI[P + '2139.0'] = "mekanikleştirilemiyor: 'volatilite tarihsel yüksek' eşiği kartta yok"
KODLANMADI[P + '2140.1'] = "mekanikleştirilemiyor: 'olağandışı büyük hareket' ve hacim eşikleri kartta yok"
KODLANMADI[P + '2141.1'] = 'saat penceresi'
KODLANMADI[P + '2145.0'] = 'filtre: giriş yok'
KODLANMADI[P + '2145.1'] = 'mekanikleştirilemiyor: trend tanımı ve giriş seviyesi kartta yok'
KODLANMADI[P + '2151.0'] = 'vadeli verisi yok'
KODLANMADI[P + '2154.1'] = 'çoklu varlık'
KODLANMADI[P + '2154.2'] = 'çoklu varlık'
KODLANMADI[P + '2154.3'] = 'saat penceresi'
KODLANMADI[P + '2155.2'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '2158.1'] = 'filtre: giriş yok'
KODLANMADI[P + '2158.3'] = 'vadeli verisi yok'
KODLANMADI[P + '2158.4'] = 'vadeli verisi yok'
KODLANMADI[P + '2161.2'] = 'filtre: giriş yok'
KODLANMADI[P + '2167.5'] = 'filtre: giriş yok'
KODLANMADI[P + '2170.2'] = 'filtre: giriş yok'
KODLANMADI[P + '2180.1'] = 'mekanikleştirilemiyor: giriş yönü kartta belirtilmemiş'
KODLANMADI[P + '2184.5'] = 'saat penceresi'
KODLANMADI[P + '2195.1'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '2202.0'] = "mekanikleştirilemiyor: 'geniş gövde' eşiği kartta yok"
KODLANMADI[P + '2203.1'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '2203.3'] = 'saat penceresi'
KODLANMADI[P + '2204.2'] = 'mekanikleştirilemiyor: kural belirsiz: koşullu giriş/çıkış tanımı yok'
