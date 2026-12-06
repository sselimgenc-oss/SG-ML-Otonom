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




# ===================== Yeniden değerlendirme (rehber 11-13) =====================
def _kenar(x):
    x = x.fillna(False).astype(bool)
    return x & ~x.shift(1, fill_value=False)


def _kural(df):
    return "1W" if df.index.to_series().diff().median() >= pd.Timedelta("20h") else "1D"


def _ust_ser(df, f):
    u = df.close.resample(_kural(df), label="right", closed="right").last().dropna()
    return ust_tf(f(u), df, _kural(df))


def _ust_trend(df):
    return _ust_ser(df, lambda s: trend_yonu(pd.DataFrame({"close": s})))


def _ust_egim(df):
    return _ust_ser(df, lambda s: np.sign(ema(s, V["ma_uzun"]) - ema(s, V["ma_uzun"]).shift(1)))


def _ichi(df):
    ten = (df.high.rolling(9).max() + df.low.rolling(9).min()) / 2
    kij = (df.high.rolling(26).max() + df.low.rolling(26).min()) / 2
    a0 = (ten + kij) / 2; b0 = (df.high.rolling(52).max() + df.low.rolling(52).min()) / 2
    sa, sb = a0.shift(26), b0.shift(26)
    return ten, kij, a0, b0, pd.concat([sa, sb], axis=1).max(axis=1), pd.concat([sa, sb], axis=1).min(axis=1)


def _div(df, osc):
    """Klasik ve gizli uyumsuzluk (pivot_n gecikmeli onay). bull, bear, gizli_bull, gizli_bear."""
    n = V["pivot_n"]; o = osc.shift(n)
    dp, tp = pivot_dip(df, n).dropna(), pivot_tepe(df, n).dropna()
    od, ot = o.reindex(dp.index), o.reindex(tp.index)
    f = lambda s: s.reindex(df.index, fill_value=False).fillna(False).astype(bool)
    return (f((dp < dp.shift(1)) & (od > od.shift(1))), f((tp > tp.shift(1)) & (ot < ot.shift(1))),
            f((dp > dp.shift(1)) & (od < od.shift(1))), f((tp < tp.shift(1)) & (ot > ot.shift(1))))


def _ilk(ev, kosul):
    g = ev.astype(int).cumsum()
    return kosul & (kosul.astype(int).groupby(g).cumsum() == 1) & (g > 0)


def _maru(df):
    r = df.high - df.low; o = V["n_bar"]
    ust = df.high - df[["open", "close"]].max(axis=1); alt = df[["open", "close"]].min(axis=1) - df.low
    m = (ust <= 0.1 * r) & (alt <= 0.1 * r) & (govde(df) > govde(df).rolling(o).mean())
    return m & (df.close > df.open), m & (df.close < df.open)


def _sabah_aksam(df):
    g = govde(df); m = g.rolling(V["n_bar"]).mean(); b = df.close > df.open; s = df.close < df.open
    kucuk1 = g.shift(1) < m.shift(1)
    sabah = s.shift(2) & (g.shift(2) > m.shift(2)) & kucuk1 & b & (g > m)
    aksam = b.shift(2) & (g.shift(2) > m.shift(2)) & kucuk1 & s & (g > m)
    return sabah, aksam


def _genislik_dar(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); w = (up - lo) / mid
    return w <= w.rolling(V["n_bar"]).quantile(V["sto_alt"] / 100), lo, mid, up


def _gunluk_pivot(df):
    pH, pL, pC = _onceki(df, "high", "max", "g"), _onceki(df, "low", "min", "g"), _onceki(df, "close", "last", "g")
    pp = (pH + pL + pC) / 3
    return pp, 2 * pp - pL, 2 * pp - pH, pp + (pH - pL), pp - (pH - pL)


def _kalip(df, tower):
    g = govde(df).to_numpy(); m = govde(df).rolling(V["n_bar"]).mean().to_numpy()
    o, c, h, l = (df[x].to_numpy(float) for x in ("open", "close", "high", "low")); n = len(df)
    lg = np.zeros(n, bool); sh = np.zeros(n, bool)
    for t in range(2, n):
        if np.isnan(m[t]) or not g[t] > m[t]: continue
        j = t - 1
        while j >= 0 and not np.isnan(m[j]) and g[j] < m[j]: j -= 1
        if j < 0 or j == t - 1 or np.isnan(m[j]) or not g[j] > m[j]: continue
        d = c[j] > o[j]; bt = c[t] > o[t]
        if tower:
            if bt != d: (lg if bt else sh)[t] = True
        else:
            ic = all(h[k] <= h[j] and l[k] >= l[j] and ((c[k] > o[k]) != d) for k in range(j + 1, t))
            if bt == d and ic and ((c[t] > c[j]) if d else (c[t] < c[j])): (lg if d else sh)[t] = True
    return _seri(lg, df), _seri(sh, df)


def _ha_bull(df):
    hc = ((df.open + df.high + df.low + df.close) / 4).to_numpy(); ho = np.zeros(len(df)); ho[0] = (df.open.iloc[0] + df.close.iloc[0]) / 2
    for i in range(1, len(df)): ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    return _seri(hc > ho, df)


def reg(i, notu):
    def d(f):
        STRATEJILER[P + i] = f; NOT[P + i] = notu; return f
    return d


@reg("1716.0", "'trend' tanımsız: trend_yonu(df); üst TF = ust_tf (1d veri için haftalık, 4h için günlük) trend_yonu; ikisi aynı yönde ve yönler hizalanınca giriş (ilk bar); stop/çıkış motor varsayılanı")
def s_1716_0(df):
    t, u = trend_yonu(df), _ust_trend(df)
    return {"long_giris": _kenar((t == 1) & (u == 1)), "short_giris": _kenar((t == -1) & (u == -1))}


@reg("1724.0", "'tamamen üstünde' = düşük>EMA200; EMA eğimi = EMA200 bir önceki bara göre yukarı/aşağı (yatayda sinyal yok); ilk bar girişi; stop/çıkış motor varsayılanı")
def s_1724_0(df):
    e = ema(df.close, 200)
    return {"long_giris": _kenar((df.low > e) & (e > e.shift(1))), "short_giris": _kenar((df.high < e) & (e < e.shift(1)))}


@reg("1724.1", "üst TF = ust_tf (1d veri için haftalık, 4h için günlük); her iki TF'de kapanış EMA200'ün aynı tarafında ve her iki EMA200 aynı yönde eğimli (bir önceki bara göre); ilk bar girişi")
def s_1724_1(df):
    e = ema(df.close, 200); s = np.sign(e - e.shift(1))
    ud = _ust_ser(df, lambda x: np.sign(x - ema(x, 200)) * (np.sign(ema(x, 200) - ema(x, 200).shift(1)) == np.sign(x - ema(x, 200))))
    return {"long_giris": _kenar((df.close > e) & (s > 0) & (ud == 1)), "short_giris": _kenar((df.close < e) & (s < 0) & (ud == -1))}


@reg("1728.2", "Senkou A/B (9,26,52; standart Ichimoku) aynı kaydırmayla (26) ötelendiği için kesişim bugünkü A0/B0 kesişimidir (ileri bakmaz); A yukarı keserse long, aşağı keserse short (yön kartta yok, simetrik)")
def s_1728_2(df):
    _, _, a0, b0, _, _ = _ichi(df)
    return {"long_giris": yukari_kesti(a0, b0), "short_giris": asagi_kesti(a0, b0)}


@reg("1728.4", "Tenkan 9, Kijun 26 orta nokta; yukarı kesişim long, aşağı short; kart 'onay' diyor ama başka sinyal tanımlamıyor, kesişim giriş alındı")
def s_1728_4(df):
    t, k, *_ = _ichi(df)
    return {"long_giris": yukari_kesti(t, k), "short_giris": asagi_kesti(t, k)}


def _tk_bulut(df):
    t, k, _, _, ust, alt = _ichi(df)
    return {"long_giris": yukari_kesti(t, k) & (df.close > ust), "short_giris": asagi_kesti(t, k) & (df.close < alt)}
STRATEJILER[P + "1728.6"] = _tk_bulut
NOT[P + "1728.6"] = "kart kısa zaman dilimi; Tenkan 9/Kijun 26/Senkou B 52 (standart); TK kesişimi bulutun doğru tarafındaysa giriş"
STRATEJILER[P + "1753.6"] = _tk_bulut
NOT[P + "1753.6"] = "kart kısa zaman dilimi; 'aynı bulut ve TK kuralı': TK kesişimi + fiyat bulutun doğru tarafında (ADX yok); Senkou B 52 standart"


@reg("1741.0", "'kısa TF sinyali' tanımsız: trend_yonu(df) kısa sinyal sayıldı; üst TF EMA(ma_uzun=50) eğimi ust_tf ile (1d veri için haftalık, 4h için günlük) ayni yöndeyse kabul; ilk bar girişi")
def s_1741_0(df):
    t, e = trend_yonu(df), _ust_egim(df)
    return {"long_giris": _kenar((t == 1) & (e > 0)), "short_giris": _kenar((t == -1) & (e < 0))}


@reg("1741.3", "kart çekiç mumu için: çekiç (ortak tanım) kapandıktan sonraki bar kapanışı çekicin tepesini aşarsa long; yalnız long")
def s_1741_3(df):
    return {"long_giris": cekic(df).shift(1, fill_value=False) & (df.close > df.high.shift(1))}


@reg("1753.0", "Senkou A/B standart (9,26,52), bulut 26 ileri; kapanış bulut üstünde long, altında short (bulut içinde sinyal yok); ilk bar girişi")
def s_1753_0(df):
    *_, ust, alt = _ichi(df)
    return {"long_giris": _kenar(df.close > ust), "short_giris": _kenar(df.close < alt)}


@reg("1754.1", "histogram macd=(12,26,9); sıfırı kestikten sonra art arda iki bar aynı tarafta kalınca giriş (iki yön)")
def s_1754_1(df):
    _, _, h = macd(df.close, *V["macd"])
    return {"long_giris": (h > 0) & (h.shift(1) > 0) & (h.shift(2) <= 0), "short_giris": (h < 0) & (h.shift(1) < 0) & (h.shift(2) >= 0)}


@reg("1754.2", "SMA15/SMA40 kesişimi; yalnız yavaş MA'nın (SMA40) yönünde: long için SMA40 bir önceki bara göre yukarı, short için aşağı")
def s_1754_2(df):
    a, b = sma(df.close, 15), sma(df.close, 40)
    return {"long_giris": yukari_kesti(a, b) & (b > b.shift(1)), "short_giris": asagi_kesti(a, b) & (b < b.shift(1))}


@reg("1762.0", "'trend' tanımsız: trend_yonu(df); formasyonlar ortak.py tanımları: long=boğa yutan|çekiç, short=ayı yutan|kayan yıldız; yalnız trend yönündeki formasyon")
def s_1762_0(df):
    t = trend_yonu(df)
    return {"long_giris": (boga_yutan(df) | cekic(df)) & (t == 1), "short_giris": (ayi_yutan(df) | kayan_yildiz(df)) & (t == -1)}


@reg("1786.0", "günlük pivot = önceki günün (H+L+C)/3 (tamamlanmış gün); kapanış PP üstünde long, altında short; R1/S1'e 'çok yakın' eşiği kartta yok: yuzde_esik=%1 (R1=2PP-L, S1=2PP-H); ilk bar girişi")
def s_1786_0(df):
    pp, r1, s1, _, _ = _gunluk_pivot(df); c = df.close
    return {"long_giris": _kenar((c > pp) & ~((r1 - c) / c < V["yuzde_esik"])), "short_giris": _kenar((c < pp) & ~((c - s1) / c < V["yuzde_esik"]))}


@reg("1788.2", "Üç çizgi kırılım n=3; yeni blok son 3 bloğun en yüksek/en düşüğü aşılınca oluşur (kapanışla); yön değişimi (aşağı->yukarı long, yukarı->aşağı short) sinyal")
def s_1788_2(df):
    c = df.close.to_numpy(float); n = len(c); lg = np.zeros(n, bool); sh = np.zeros(n, bool)
    bl = [(c[0], c[0])]; d = 0
    for i in range(1, n):
        H = max(b[1] for b in bl[-3:]); L = min(b[0] for b in bl[-3:])
        if c[i] > H: bl.append((H if False else bl[-1][1] if d >= 0 else bl[-1][0], c[i])); nd = 1
        elif c[i] < L: bl.append((c[i], bl[-1][0] if d <= 0 else bl[-1][1])); nd = -1
        else: continue
        if nd != d and d != 0: (lg if nd == 1 else sh)[i] = True
        d = nd
    return {"long_giris": _seri(lg, df), "short_giris": _seri(sh, df)}


@reg("1807.4", "kapanış SMA200 üstünde long, altında short (rejim filtresi sinyal olarak); ilk bar girişi; stop motor varsayılanı")
def s_1807_4(df):
    s = sma(df.close, 200)
    return {"long_giris": _kenar(df.close > s), "short_giris": _kenar(df.close < s)}


@reg("1853.0", "'trend yukarı' = trend_yonu(df)==1 ve üst TF (ust_tf) trend_yonu==1; yalnız long")
def s_1853_0(df):
    return {"long_giris": _kenar((trend_yonu(df) == 1) & (_ust_trend(df) == 1))}


@reg("2050.1", "üst TF = ust_tf (1d veri için haftalık, 4h için günlük) trend_yonu; kısa TF adayı = trend_yonu(df); aynı yönde olunca giriş")
def s_2050_1(df):
    t, u = trend_yonu(df), _ust_trend(df)
    return {"long_giris": _kenar((t == 1) & (u == 1)), "short_giris": _kenar((t == -1) & (u == -1))}


@reg("2062.0", "SMA200 ± 1 std; std = son 252 barlık (12 ay) günlük getiri std'si, bant SMA200*(1±std); kapanış üst bandın üstünde long, alt bandın altında short; bant içinde sinyal yok")
def s_2062_0(df):
    s = sma(df.close, 200); sd = df.close.pct_change().rolling(252).std()
    return {"long_giris": _kenar(df.close > s * (1 + sd)), "short_giris": _kenar(df.close < s * (1 - sd))}


@reg("2062.1", "rejim = üst TF (ust_tf; 1d veri için haftalık, 4h için günlük) trend_yonu; rejim yukarıysa long, aşağıysa short; bant içi (0) sinyal yok")
def s_2062_1(df):
    u = _ust_trend(df)
    return {"long_giris": _kenar(u == 1), "short_giris": _kenar(u == -1)}


@reg("2078.6", "SMA ma_kisa=20 ve SMA ma_uzun=50 varsayılan; kısa>uzun long, kısa<uzun short, eşit (yatay) ise sinyal yok; ilk bar girişi")
def s_2078_6(df):
    a, b = sma(df.close, V["ma_kisa"]), sma(df.close, V["ma_uzun"])
    return {"long_giris": _kenar(a > b), "short_giris": _kenar(a < b)}


@reg("2099.0", "kısa TF adayı = trend_yonu(df); üst TF EMA(50) eğimi (ust_tf; 1d veri için haftalık, 4h için günlük) aynı yönde olanlar")
def s_2099_0(df):
    t, e = trend_yonu(df), _ust_egim(df)
    return {"long_giris": _kenar((t == 1) & (e > 0)), "short_giris": _kenar((t == -1) & (e < 0))}


@reg("2145.0", "MA türü kartta yok: SMA(41); eğim = bir önceki bara göre; yukarı eğim ve kapanış üstünde long, aşağı eğim ve kapanış altında short; ilk bar girişi")
def s_2145_0(df):
    m = sma(df.close, 41)
    return {"long_giris": _kenar((m > m.shift(1)) & (df.close > m)), "short_giris": _kenar((m < m.shift(1)) & (df.close < m))}


@reg("2161.2", "kırılım = donchian kanal_n=20 (önceki 20 bar) kapanışla aşış; üst TF (ust_tf; 1d veri için haftalık, 4h için günlük) trend_yonu aynı yöndeyse izin")
def s_2161_2(df):
    ust, alt = donchian(df, V["kanal_n"]); u = _ust_trend(df)
    return {"long_giris": _kenar(df.close > ust) & (u == 1), "short_giris": _kenar(df.close < alt) & (u == -1)}


@reg("1830.3", "'ardışık fark' = kapanış farkı; pozitif long, negatif short (işaret değişince yön değişir)")
def s_1830_3(df):
    d = df.close.diff()
    return {"long_giris": d > 0, "short_giris": d < 0}


@reg("1888.2", "osilatör kartta 'RSI benzeri': RSI(14); pivot_n=5 gecikmeli pivotlarla klasik ve gizli uyumsuzluk; boğa (fiyat yeni dip, RSI dip yapmıyor / gizli: fiyat yükselen dip, RSI düşen dip) long, ayı short; teyit/özellik rolü kartta var ama giriş olarak kodlandı")
def s_1888_2(df):
    b, a, hb, ha = _div(df, rsi(df.close, V["rsi_n"]))
    return {"long_giris": b | hb, "short_giris": a | ha}


@reg("1954.3", "'büyük/küçük' gövde: gövde > / < son n_bar=20 gövde ortalaması (varsayılan); sabah yıldızı (ayı büyük, küçük, boğa büyük) long, akşam yıldızı short; ters mumun orta nokta koşulu kartta yok")
def s_1954_3(df):
    s, a = _sabah_aksam(df)
    return {"long_giris": s, "short_giris": a}


@reg("1898.5", "formasyon yönünde: long=boğa yutan|çekiç|sabah yıldızı, short=ayı yutan|kayan yıldız|akşam yıldızı (ortak.py tanımları; yıldızlar gövde>/<20 bar ort.)")
def s_1898_5(df):
    s, a = _sabah_aksam(df)
    return {"long_giris": boga_yutan(df) | cekic(df) | s, "short_giris": ayi_yutan(df) | kayan_yildiz(df) | a}


@reg("1965.5", "kart kısa zaman dilimi; formasyon yönünde: long=boğa yutan|çekiç, short=ayı yutan|kayan yıldız (ortak.py tanımları)")
def s_1965_5(df):
    return {"long_giris": boga_yutan(df) | cekic(df), "short_giris": ayi_yutan(df) | kayan_yildiz(df)}


@reg("1746.1", "pencere 8-10 aralığı: 10 alındı; ardışık yeni dip/tepe eşiği kartta yok: pivot_n=5 varsayılan; sayaç eşiğe ulaştıktan sonra ters yönde ilk mum (seri bitince) = dönüş: yeni dip serisi -> yükseliş mumu long, yeni tepe serisi -> düşüş mumu short")
def s_1746_1(df):
    W, E = 10, V["pivot_n"]
    def say(x):
        return x.astype(int).groupby((~x).cumsum()).cumsum()
    nl = df.low < df.low.shift(1).rolling(W).min(); nh = df.high > df.high.shift(1).rolling(W).max()
    cl, ch = say(nl), say(nh)
    return {"long_giris": (cl.shift(1) >= E) & ~nl & (df.close > df.open), "short_giris": (ch.shift(1) >= E) & ~nh & (df.close < df.open)}


@reg("2008.2", "formasyonlar ortak.py (çekiç, boğa/ayı yutan, kayan yıldız); trend yönü trend_yonu(df); 'seviye teyidi' kartta tanımsız, uygulanmadı")
def s_2008_2(df):
    t = trend_yonu(df)
    return {"long_giris": (boga_yutan(df) | cekic(df)) & (t == 1), "short_giris": (ayi_yutan(df) | kayan_yildiz(df)) & (t == -1)}


@reg("2077.4", "kırılım = donchian kanal_n=20 kapanışla aşış; teyit: asiri_hacim (20 bar, 1.5x) ve gövde > son 20 bar gövde ortalaması aynı barda; 'teyit gelmezse kapat' kısmı uygulanmadı")
def s_2077_4(df):
    ust, alt = donchian(df, V["kanal_n"]); ok = asiri_hacim(df) & (govde(df) > govde(df).rolling(V["n_bar"]).mean())
    return {"long_giris": _kenar(df.close > ust) & ok, "short_giris": _kenar(df.close < alt) & ok}


@reg("1814.2", "kırılım = donchian kanal_n=20; onay sayısı N kartta yok: pivot_n=5 varsayılan; kırılımdan sonra N bar kapanış seviyenin ötesinde kalırsa giriş")
def s_1814_2(df):
    N = V["pivot_n"]; ust, alt = donchian(df, V["kanal_n"])
    bu, bd = _kenar(df.close > ust), _kenar(df.close < alt)
    return {"long_giris": bu.shift(N, fill_value=False) & (df.close.rolling(N).min() > ust.shift(N)),
            "short_giris": bd.shift(N, fill_value=False) & (df.close.rolling(N).max() < alt.shift(N))}


@reg("2084.2", "'ani düşüş' eşiği kartta yok: yuzde_esik=%1 varsayılan, 20 günlük getiri < -%1 (n_bar=20); yalnız long; 'kademeli giriş' kısmı uygulanmadı")
def s_2084_2(df):
    return {"long_giris": _kenar((df.close / df.close.shift(V["n_bar"]) - 1) < -V["yuzde_esik"])}


@reg("1668.3", "pencere n_bar=20; kuantil düzeyleri kartta yok: sto_alt/sto_ust=20/80 -> 0.2/0.8 kuantil; alt banda (düşük<=alt) dokunup sonraki barda yukarı dönüş (kapanış>önceki kapanış) long, üst bantta aşağı dönüş short")
def s_1668_3(df):
    q = V["n_bar"]; lo = df.close.rolling(q).quantile(V["sto_alt"] / 100); hi = df.close.rolling(q).quantile(V["sto_ust"] / 100)
    return {"long_giris": (df.low.shift(1) <= lo.shift(1)) & (df.close > df.close.shift(1)),
            "short_giris": (df.high.shift(1) >= hi.shift(1)) & (df.close < df.close.shift(1))}


@reg("1698.1", "RSI(14) pivotları (pivot_n=5): trend yukarıyken (trend_yonu) önceki RSI dibi <30 idi ve yeni RSI dibi önceki dibi aşağı kırmadı -> long; trend aşağıyken önceki RSI tepesi >70 ve yeni tepe önceki tepeyi aşmadı -> short; pivot onayı pivot_n bar gecikmeli")
def s_1698_1(df):
    r = rsi(df.close, V["rsi_n"]); d = pd.DataFrame({"high": r, "low": r}); n = V["pivot_n"]
    dp, tp = pivot_dip(d, n).dropna(), pivot_tepe(d, n).dropna()
    f = lambda s: s.reindex(df.index, fill_value=False).fillna(False).astype(bool)
    t = trend_yonu(df)
    return {"long_giris": f((dp > dp.shift(1)) & (dp.shift(1) < V["rsi_alt"])) & (t == 1),
            "short_giris": f((tp < tp.shift(1)) & (tp.shift(1) > V["rsi_ust"])) & (t == -1)}


@reg("1727.1", "ortalama SMA100; sapma = kapanış/SMA100-1; 'aşırı uç' eşiği kartta yok: bb_k=2.0 std (sapmanın 100 bar std'si); aşırı üstte short, aşırı altta long (ortalamaya dönüş); sapma 0'a dönünce çık")
def s_1727_1(df):
    dev = df.close / sma(df.close, 100) - 1; z = dev / dev.rolling(100).std()
    return {"long_giris": _kenar(z <= -V["bb_k"]), "short_giris": _kenar(z >= V["bb_k"]), "long_cikis": dev >= 0, "short_cikis": dev <= 0}


@reg("1731.2", "önceki gün pivotu: PP=(H+L+C)/3, R1=2PP-L, S1=2PP-H, R2=PP+(H-L), S2=PP-(H-L); 'yaklaştığında' mesafesi kartta yok: yuzde_esik=%1; destekte long, dirençte short (ters yön)")
def s_1731_2(df):
    _, r1, s1, r2, s2 = _gunluk_pivot(df); c = df.close; e = V["yuzde_esik"]
    yak = lambda s: ((c - s).abs() / c) <= e
    return {"long_giris": _kenar(yak(s1) | yak(s2)), "short_giris": _kenar(yak(r1) | yak(r2))}


@reg("1745.2", "oynaklık = ATR(14)/kapanış > yuzde_esik=%1 (varsayılan); üstünde trend_yonu yönünde (1 long, -1 short), altında sinyal yok; ilk bar girişi")
def s_1745_2(df):
    t = trend_yonu(df); v = atr(df) / df.close > V["yuzde_esik"]
    return {"long_giris": _kenar(v & (t == 1)), "short_giris": _kenar(v & (t == -1))}


@reg("1746.0", "N=n_bar=20; üst/alt dilim: sto_ust/sto_alt=80/20 yüzdelik (pencere aralığındaki konum); alt dilimde çekiç/doji long, üst dilimde asılı adam (çekiç şekli)/kayan yıldız/doji short; mum tanımları ortak.py")
def s_1746_0(df):
    lo, hi = df.low.rolling(V["n_bar"]).min(), df.high.rolling(V["n_bar"]).max(); p = (df.close - lo) / (hi - lo)
    alt, ust = p <= V["sto_alt"] / 100, p >= V["sto_ust"] / 100
    return {"long_giris": (cekic(df) | doji(df)) & alt, "short_giris": (cekic(df) | kayan_yildiz(df) | doji(df)) & ust}


@reg("1746.2", "uzun gövde > son 20 bar gövde ort., küçük gövde < ort. (n_bar=20); küçük mum sayısı kartta yok: >=1 küçük mum; tersi yönde uzun mum kapanınca ters yön giriş (kule dip long, kule tepe short); stop konsolidasyon ucu motor 2xATR")
def s_1746_2(df):
    l, s = _kalip(df, True)
    return {"long_giris": l, "short_giris": s}


@reg("1746.4", "boşluk eşiği 'ATR kesri' sayısız: 1/atr_kat = 0.5 ATR; t-2 barı açılışı önceki kapanıştan >0.5 ATR yukarı (aşağı) boşluk ve sonraki iki bar düşüğü (yüksek) boşluk altı kapanışının üstünde (altında) kalırsa devam long (short); boşluk kapanırsa stop yerine motor 2xATR")
def s_1746_4(df):
    a = atr(df); e = 1 / V["atr_kat"]; pc = df.close.shift(3)
    gu = (df.open.shift(2) - pc) > e * a.shift(2); gd = (pc - df.open.shift(2)) > e * a.shift(2)
    return {"long_giris": gu & (df.low.shift(1) > pc) & (df.low > pc), "short_giris": gd & (df.high.shift(1) < pc) & (df.high < pc)}


@reg("1753.3", "Kijun 26 orta nokta; 'düz' = Kijun bir önceki bara eşit; düz Kijun varken kapanış Kijun altında long, üstünde short; Kijun'a değince çık")
def s_1753_3(df):
    _, k, *_ = _ichi(df); düz = k == k.shift(1)
    return {"long_giris": _kenar(düz & (df.close < k)), "short_giris": _kenar(düz & (df.close > k)), "long_cikis": df.close >= k, "short_cikis": df.close <= k}


@reg("1792.0", "dönüş mesafesi = atr_kat(2.0)xATR(14); zigzag: bu mesafe kadar ters hareket gelince yeni yön; yön yukarıya dönerse long, aşağıya dönerse short")
def s_1792_0(df):
    c, a = df.close.to_numpy(float), atr(df).to_numpy(float); n = len(c)
    lg = np.zeros(n, bool); sh = np.zeros(n, bool); d = 0; hi = lo = np.nan
    for i in range(n):
        if np.isnan(a[i]): continue
        th = V["atr_kat"] * a[i]
        if np.isnan(hi): hi = lo = c[i]; continue
        if d == 0:
            hi, lo = max(hi, c[i]), min(lo, c[i])
            if c[i] >= lo + th: d = 1; hi = c[i]; lg[i] = True
            elif c[i] <= hi - th: d = -1; lo = c[i]; sh[i] = True
        elif d == 1:
            if c[i] > hi: hi = c[i]
            elif c[i] <= hi - th: d = -1; lo = c[i]; sh[i] = True
        else:
            if c[i] < lo: lo = c[i]
            elif c[i] >= lo + th: d = 1; hi = c[i]; lg[i] = True
    return {"long_giris": _seri(lg, df), "short_giris": _seri(sh, df)}


@reg("1792.3", "geri dönüş eşiği kartta yok: atr_kat(2.0)xATR(14); Kagi: yin->yang (önceki tepe aşıldı) long, yang->yin (önceki dip kırıldı) short; karşıt yönde kapat (motor ters sinyal çıkışı)")
def s_1792_3(df):
    c, a = df.close.to_numpy(float), atr(df).to_numpy(float); n = len(c)
    lg = np.zeros(n, bool); sh = np.zeros(n, bool); d = 1; ext = pk = tr = np.nan; th_ = 1
    for i in range(n):
        if np.isnan(a[i]): continue
        th = V["atr_kat"] * a[i]
        if np.isnan(ext): ext = pk = tr = c[i]; continue
        old = th_
        if d == 1:
            if c[i] > ext: ext = c[i]
            elif c[i] <= ext - th: pk = ext; d = -1; ext = c[i]
            if c[i] > pk: th_ = 1
            if d == -1 and c[i] < tr: th_ = -1
        else:
            if c[i] < ext: ext = c[i]
            elif c[i] >= ext + th: tr = ext; d = 1; ext = c[i]
            if c[i] < tr: th_ = -1
            if d == 1 and c[i] > pk: th_ = 1
        if th_ != old: (lg if th_ == 1 else sh)[i] = True
    return {"long_giris": _seri(lg, df), "short_giris": _seri(sh, df)}


@reg("1801.4", "RSI(14), eşik 30/70 (kartta var); RSI 30'u yukarı geri keserse long, 70'i aşağı geri keserse short; üst TF (ust_tf; 1d veri için haftalık, 4h için günlük) trend_yonu aynı yönde olmalı")
def s_1801_4(df):
    r = rsi(df.close, 14); u = _ust_trend(df)
    return {"long_giris": yukari_kesti(r, 30) & (u == 1), "short_giris": asagi_kesti(r, 70) & (u == -1)}


@reg("1825.1", "'ani ve büyük düşüş' eşiği kartta yok: bir barlık düşüş > atr_kat(2.0)xATR(14); sonrası ortalamaya dönüş long; yalnız long")
def s_1825_1(df):
    return {"long_giris": (df.close.shift(1) - df.close) > V["atr_kat"] * atr(df)}


@reg("1840.2", "'kısa sürede' = roc_n=10 bar, 'birkaç kat' = atr_kat=2.0xATR(14) varsayılan; yukarı aşırı hareket sonrası short, aşağı sonrası long (geri çekilme beklentisi)")
def s_1840_2(df):
    m = df.close - df.close.shift(V["roc_n"]); a = V["atr_kat"] * atr(df)
    return {"long_giris": _kenar(m < -a), "short_giris": _kenar(m > a)}


@reg("1856.2", "bant genişliği=(üst-alt)/orta, Bollinger(20,2); 'en düşük yüzdelik' = son n_bar=20 barın %20 (sto_alt) kuantili; daralma varken (bir önceki barda) kapanış banttan ilk kez çıkıp bir sonraki barda içeri dönerse bant ortasına doğru (üstten dönüş short, alttan long); orta banda ulaşınca çık")
def s_1856_2(df):
    sq, lo, mid, up = _genislik_dar(df); c = df.close
    ou, od = c > up, c < lo
    return {"short_giris": (c <= up) & ou.shift(1, fill_value=False) & ~ou.shift(2, fill_value=False) & sq.shift(2, fill_value=False),
            "long_giris": (c >= lo) & od.shift(1, fill_value=False) & ~od.shift(2, fill_value=False) & sq.shift(2, fill_value=False),
            "long_cikis": c >= mid, "short_cikis": c <= mid}


@reg("1856.4", "rejim = trend_yonu(df); kısa EMA = ma_kisa=20; geri çekilmede düşük EMA'ya değip kapanış EMA üstündeyse long (simetrik short); 'son mumun dibi stop' motor 2xATR ile yaklaşıldı")
def s_1856_4(df):
    e = ema(df.close, V["ma_kisa"]); t = trend_yonu(df)
    return {"long_giris": (t == 1) & (df.low <= e) & (df.close > e), "short_giris": (t == -1) & (df.high >= e) & (df.close < e)}


@reg("1868.3", "güçlü gövde > son 20 bar gövde ort. (n_bar), küçük ters renkli mumlar (sayısı kartta yok: >=1) birinci mumun aralığı içinde, ardından trend yönünde kapanış birinci mumun kapanışını aşar; stop/çıkış motor varsayılanı")
def s_1868_3(df):
    l, s = _kalip(df, False)
    return {"long_giris": l, "short_giris": s}


@reg("1886.2", "daralma = Bollinger genişliği son 20 barın %20 kuantili altında (sto_alt) ve 'belirli süre' = pivot_n=5 bar ardışık; kapanış üst (alt) bandı aşarsa long (short)")
def s_1886_2(df):
    sq, lo, mid, up = _genislik_dar(df); s5 = sq.astype(int).rolling(V["pivot_n"]).min() == 1
    return {"long_giris": s5.shift(1, fill_value=False) & (df.close > up), "short_giris": s5.shift(1, fill_value=False) & (df.close < lo)}


@reg("1888.6", "'belirli kat' = atr_kat=2.0 x son 20 bar gövde ort.; momentum mumu gövdesi bir önceki gövdeden büyük; sonraki mum ayni yönde (kapanış/açılış) ise giriş")
def s_1888_6(df):
    g = govde(df); m = (g > V["atr_kat"] * g.rolling(V["n_bar"]).mean()) & (g > g.shift(1))
    return {"long_giris": m.shift(1, fill_value=False) & (df.close.shift(1) > df.open.shift(1)) & (df.close > df.open),
            "short_giris": m.shift(1, fill_value=False) & (df.close.shift(1) < df.open.shift(1)) & (df.close < df.open)}


@reg("1894.2", "daralma = Bollinger genişliği son 20 barın %20 kuantili altı (bir önceki bar); kırılım = kapanışın Bollinger bandını aşması; hacim = asiri_hacim (20 bar, 1.5x); yön kırılım yönü")
def s_1894_2(df):
    sq, lo, mid, up = _genislik_dar(df); h = asiri_hacim(df)
    return {"long_giris": sq.shift(1, fill_value=False) & (df.close > up) & h, "short_giris": sq.shift(1, fill_value=False) & (df.close < lo) & h}


@reg("1894.4", "kart kısa zaman dilimi; trend = trend_yonu(df); geri çekilme = son 2 barda düşük<=EMA8 (short için yüksek>=EMA8); Heikin-Ashi rengi trend yönüne dönünce giriş, HA rengi dönene kadar tut (çıkış HA rengi)")
def s_1894_4(df):
    e = ema(df.close, 8); t = trend_yonu(df); hb = _ha_bull(df)
    return {"long_giris": (t == 1) & (df.low.rolling(2).min() <= e) & _kenar(hb), "short_giris": (t == -1) & (df.high.rolling(2).max() >= e) & _kenar(~hb),
            "long_cikis": ~hb, "short_cikis": hb}


@reg("1905.1", "yükselen bar (kapanış>açılış), hacim asiri_hacim (20, 1.5x), aralık < son 20 bar ort. aralık, 'üst bölge' = kapanış aralığın üst yarısı; yön kısa (kart: kısa yönlü getiri testi)")
def s_1905_1(df):
    r = df.high - df.low; d = (df.close > df.open) & asiri_hacim(df) & (r < r.rolling(V["n_bar"]).mean()) & ((df.close - df.low) >= 0.5 * r)
    return {"short_giris": d}


@reg("1905.2", "düşen bar, asiri_hacim, aralık < 20 bar ort., kapanış aralığın üst yarısında -> dip emilimi, formasyon yönünde long (kart yön vermiyor)")
def s_1905_2(df):
    r = df.high - df.low
    return {"long_giris": (df.close < df.open) & asiri_hacim(df) & (r < r.rolling(V["n_bar"]).mean()) & ((df.close - df.low) >= 0.5 * r)}


@reg("1929.5", "kart kısa zaman dilimi; 20-30 pip: 20 pip alındı (pip=%0.1) -> %2; gün açılışı = günün ilk barının açılışı; kapanış gün açılışından %2 yukarıda short, %2 aşağıda long (ters yön)")
def s_1929_5(df):
    o = df.open.groupby(df.index.normalize()).transform("first"); e = 20 * 0.001
    return {"short_giris": _kenar(df.close > o * (1 + e)), "long_giris": _kenar(df.close < o * (1 - e))}


@reg("1939.4", "'%30'a yakın düşüş': 252 bar zirvesinden <=-%30 (son n_bar=20 bar içinde görüldü); 'kısa sürede yükseliş' = roc_n=10 barlık getiri>0; yalnız long")
def s_1939_4(df):
    dd = df.close / df.close.rolling(252).max() - 1
    return {"long_giris": _kenar((dd.rolling(V["n_bar"]).min() <= -0.30) & (df.close > df.close.shift(V["roc_n"])))}


@reg("1954.4", "marubozu: gölgeler aralığın en çok %10'u (doji oranı varsayılan 0.1), gövde > 20 bar gövde ort.; kırılım = donchian kanal_n=20; marubozu kırılım mumuysa yönünde giriş")
def s_1954_4(df):
    ust, alt = donchian(df, V["kanal_n"]); mb, ms = _maru(df)
    return {"long_giris": mb & (df.close > ust), "short_giris": ms & (df.close < alt)}


@reg("1965.6", "marubozu: gölgeler aralığın en çok %10'u, gövde > 20 bar gövde ort.; marubozu kapanışı kırılım onayı (donchian 20); yönünde giriş; 'gövde ortası stop' motor 2xATR ile yaklaşıldı")
def s_1965_6(df):
    ust, alt = donchian(df, V["kanal_n"]); mb, ms = _maru(df)
    return {"long_giris": mb & (df.close > ust), "short_giris": ms & (df.close < alt)}


@reg("1979.2", "'aşırı uzaklaşma' = son pivot_n=5 barda kapanış Bollinger(20,2) dışında; 'momentum zayıflıyor' = MACD(12,26,9) histogramı aynı işaretle küçülüyor (üstte h>0 ve düşüyor, altta h<0 ve yükseliyor); ortalamaya dönüş yönünde (üstte short, altta long)")
def s_1979_2(df):
    lo, _, up = bollinger(df.close, V["bb_n"], V["bb_k"]); _, _, h = macd(df.close, *V["macd"])
    k = V["pivot_n"]
    return {"short_giris": _kenar(((df.close > up).rolling(k).max() > 0) & (h < h.shift(1)) & (h > 0)), "long_giris": _kenar(((df.close < lo).rolling(k).max() > 0) & (h > h.shift(1)) & (h < 0))}


@reg("1993.4", "volatilite = ATR(14)/kapanış; 252 barlık yüzdelik sırası >%95 (kartta 252 gün, %95); sinyal tanımı yok: trend_yonu'nun tersi yönünde ortalamaya dönüş girişi (trend yukarı->short, aşağı->long)")
def s_1993_4(df):
    v = atr(df) / df.close; rk = v.rolling(252).apply(lambda x: (x[-1] >= x).mean(), raw=True); t = trend_yonu(df); x = rk > 0.95
    return {"short_giris": _kenar(x & (t == 1)), "long_giris": _kenar(x & (t == -1))}


@reg("1997.2", "RSI(14), pivot_n=5 gecikmeli klasik uyumsuzluk; uyumsuzluk onayından sonraki ilk yön mumu (boğa için kapanış>açılış, ayı için kapanış<açılış) giriş")
def s_1997_2(df):
    b, a, _, _ = _div(df, rsi(df.close, V["rsi_n"]))
    return {"long_giris": _ilk(b, df.close > df.open), "short_giris": _ilk(a, df.close < df.open)}


@reg("2020.3", "'uzun dönem ortalama' = SMA200 (ma_cok_uzun), sapma = kapanış/SMA200-1, 'aşırı' = sapma z-skoru (200 bar) >= bb_k=2.0; 'hacim tükenmesi' = hacim < 20 bar hacim ort.; aşırı üstte short, altta long")
def s_2020_3(df):
    dev = df.close / sma(df.close, V["ma_cok_uzun"]) - 1; z = dev / dev.rolling(V["ma_cok_uzun"]).std(); tk = df.volume < df.volume.rolling(V["hacim_n"]).mean()
    return {"short_giris": _kenar((z >= V["bb_k"]) & tk), "long_giris": _kenar((z <= -V["bb_k"]) & tk)}


@reg("2024.0", "uzama = (kapanış-SMA20)/ATR(14), ma_kisa=20, eşik atr_kat=2.0; |uzama| eşiği aşıp sonra eşiğin içine dönünce çıkış barı kapanışında ters yön (yukarı uzamadan çıkış short, aşağıdan long)")
def s_2024_0(df):
    st = (df.close - sma(df.close, V["ma_kisa"])) / atr(df); k = V["atr_kat"]
    return {"short_giris": (st.shift(1) > k) & (st <= k), "long_giris": (st.shift(1) < -k) & (st >= -k)}


@reg("2024.5", "kart kısa zaman dilimi; uzama = (kapanış-SMA20)/ATR(14) > atr_kat=2.0 ve 'güç zayıflıyor' = MACD histogram mutlak değeri küçülüyor; ters yönde; sabit kısa stop/zaman sınırı kartta sayısız: motor varsayılanı")
def s_2024_5(df):
    st = (df.close - sma(df.close, V["ma_kisa"])) / atr(df); _, _, h = macd(df.close, *V["macd"]); k = V["atr_kat"]
    return {"short_giris": (st > k) & (h < h.shift(1)), "long_giris": (st < -k) & (h > h.shift(1))}


@reg("2039.0", "yoğun akış = asiri_hacim (20 bar, 1.5x); sonraki barda trend_yonu yönünde giriş")
def s_2039_0(df):
    h = asiri_hacim(df).shift(1, fill_value=False); t = trend_yonu(df)
    return {"long_giris": h & (t == 1), "short_giris": h & (t == -1)}


def _pin(df):
    t = trend_yonu(df).shift(1)
    b = kayan_yildiz(df).shift(1, fill_value=False) & (df.high.shift(1) > df.high.shift(2)) & (df.high.shift(1) > df.high) & (df.close < df.low.shift(1)) & (t == -1)
    l = cekic(df).shift(1, fill_value=False) & (df.low.shift(1) < df.low.shift(2)) & (df.low.shift(1) < df.low) & (df.close > df.high.shift(1)) & (t == 1)
    return {"long_giris": l, "short_giris": b}
STRATEJILER[P + "2040.0"] = _pin
NOT[P + "2040.0"] = "pin bar = fitil >= 2x gövde (ortak.py çekiç/kayan yıldız tanımı, oran 2.0 varsayılan), fitil iki komşu mumun ötesine uzanır (sağ komşu onay barı); trend = trend_yonu; pin barın düşük (long için yüksek) kırılımı kapanışla; stop '1 pip ötesi' motor 2xATR"
STRATEJILER[P + "2040.4"] = _pin
NOT[P + "2040.4"] = "kart kısa zaman dilimi; pin bar tanımı 2040.0 ile aynı (fitil>=2x gövde, komşulardan uzun, trend_yonu, kırılım kapanışla); hedef/stop motor varsayılanı"


@reg("2040.1", "iç mum = ortak.py ic_mum; yükseliş trendi (trend_yonu==1) sonrası düşüş (kapanış<açılış) iç mumu varsa iç mumun düşüğü kapanışla kırılınca short, düşüş trendi sonrası yükseliş iç mumunun yükseği kırılınca long")
def s_2040_1(df):
    ic = ic_mum(df).shift(1, fill_value=False); t = trend_yonu(df).shift(2)
    return {"short_giris": ic & (df.close.shift(1) < df.open.shift(1)) & (t == 1) & (df.close < df.low.shift(1)),
            "long_giris": ic & (df.close.shift(1) > df.open.shift(1)) & (t == -1) & (df.close > df.high.shift(1))}


@reg("2066.0", "histogram macd=(12,26,9); pivot_n=5 gecikmeli klasik uyumsuzluk (fiyat yeni dip/tepe, histogram dip/tepesi daha zayıf); teyit = uyumsuzluktan sonraki ilk bar histogram yön değişimi (boğa: hist>önceki, ayı: hist<önceki)")
def s_2066_0(df):
    _, _, h = macd(df.close, *V["macd"]); b, a, _, _ = _div(df, h)
    return {"long_giris": _ilk(b, h > h.shift(1)), "short_giris": _ilk(a, h < h.shift(1))}


@reg("2066.1", "MACD (12,26,9) çizgisi; 'sıfıra yakın' = |MACD|/kapanış <= yuzde_esik %1; yükselişte (son n_bar=20 barda MACD>0) çizgi sıfıra yakın dipten tekrar yukarı dönerse long; simetrik short; 'stop reddin altı' motor 2xATR")
def s_2066_1(df):
    m, _, _ = macd(df.close, *V["macd"]); yak = (m.abs() / df.close) <= V["yuzde_esik"]; k = V["n_bar"]
    return {"long_giris": (m.rolling(k).max() > 0) & yak.shift(1, fill_value=False) & (m.shift(1) < m.shift(2)) & (m > m.shift(1)),
            "short_giris": (m.rolling(k).min() < 0) & yak.shift(1, fill_value=False) & (m.shift(1) > m.shift(2)) & (m < m.shift(1))}


@reg("2066.5", "Stokastik K(15, yumuşatma 5) hızlı K 15 bar, SMA5; 'hızla' = son 6 barda K<20 (sto_alt) olup K>80 (sto_ust); MACD (12,26,9) çizgisi sinyal çizgisi üstünde ise long; yalnız boğa yönü (kart); ekleme/pyramid kısmı uygulanmadı")
def s_2066_5(df):
    k, _ = stoch(df, 15, 5); m, s, _ = macd(df.close, *V["macd"])
    return {"long_giris": _kenar((k.rolling(6).min() < V["sto_alt"]) & (k > V["sto_ust"]) & (m > s))}


@reg("2139.0", "52 hafta zirvesi = 252 bar kapanış maks.; düşüş >=%40 (kart); 'tarihsel yüksek volatilite' = ATR/kapanışın 252 bar yüzdelik sırası >= sto_ust/100=0.8 (kartta yok); yalnız long")
def s_2139_0(df):
    v = atr(df) / df.close; rk = v.rolling(252).apply(lambda x: (x[-1] >= x).mean(), raw=True)
    return {"long_giris": _kenar((df.close <= 0.6 * df.close.rolling(252).max()) & (rk >= V["sto_ust"] / 100))}


@reg("2140.1", "'olağandışı büyük hareket' = bir barlık mutlak değişim > atr_kat=2.0xATR(14), hacim = asiri_hacim (20,1.5x); yatay piyasa = ADX(14)<25; ortalamaya dönüş (yukarı hareket short, aşağı long)")
def s_2140_1(df):
    d = df.close - df.close.shift(1); b = (d.abs() > V["atr_kat"] * atr(df)) & asiri_hacim(df) & (adx(df, V["adx_n"])[0] < V["adx_esik"])
    return {"short_giris": b & (d > 0), "long_giris": b & (d < 0)}


@reg("2145.1", "MA türü kartta yok: SMA15; trend = trend_yonu(df); geri çekilme barı düşüğü SMA15'e değer (short için yüksek), sonraki bar kapanışı geri çekilme barının yükseğini (short: düşüğünü) kırarsa giriş")
def s_2145_1(df):
    m = sma(df.close, 15); t = trend_yonu(df)
    return {"long_giris": (t == 1) & (df.low.shift(1) <= m.shift(1)) & (df.close > df.high.shift(1)),
            "short_giris": (t == -1) & (df.high.shift(1) >= m.shift(1)) & (df.close < df.low.shift(1))}


@reg("2180.1", "boşluk = 1. mumun yükseği ile 3. mumun düşüğü arasında (yükseliş FVG: düşük[t]>yüksek[t-2]); giriş yönü kartta yok: oluşum yönünde (yükseliş boşluğu long); fiyat boşluğa geri dönüp (düşük<=boşluk üstü, kapanış>boşluk altı) girince giriş; boşluk altı kapanışla geçilirse iptal; stop boşluğun dışı motor 2xATR")
def s_2180_1(df):
    h, l, c = (df[x].to_numpy(float) for x in ("high", "low", "close")); n = len(c)
    lg = np.zeros(n, bool); sh = np.zeros(n, bool); zb = zs = None
    for t in range(n):
        if zb is not None:
            if l[t] <= zb[1] and c[t] > zb[0]: lg[t] = True; zb = None
            elif c[t] < zb[0]: zb = None
        if zs is not None:
            if h[t] >= zs[0] and c[t] < zs[1]: sh[t] = True; zs = None
            elif c[t] > zs[1]: zs = None
        if t >= 2:
            if l[t] > h[t - 2]: zb = (h[t - 2], l[t])
            if h[t] < l[t - 2]: zs = (h[t], l[t - 2])
    return {"long_giris": _seri(lg, df), "short_giris": _seri(sh, df)}


@reg("2202.0", "yüksek hacim = asiri_hacim (20, 1.5x), geniş gövde = gövde > 20 bar gövde ort.; sonraki barın kapanışı aralığın alt yarısında (kapanış-düşük<0.5xaralık) -> short; aşağı versiyon simetrik (sonraki bar kapanışı üst yarıda -> long)")
def s_2202_0(df):
    g = govde(df); m = g > g.rolling(V["n_bar"]).mean(); hv = asiri_hacim(df); r = df.high - df.low; pos = (df.close - df.low) / r
    return {"short_giris": (m & hv & (df.close > df.open)).shift(1, fill_value=False) & (pos < 0.5),
            "long_giris": (m & hv & (df.close < df.open)).shift(1, fill_value=False) & (pos > 0.5)}


@reg("2204.2", "'son N gün' N=n_bar=20 varsayılan; kapanış SMA20'yi yukarı keserse long, aşağı keserse short (ters kesişimde çık); kartta koşul tanımı yok, ortalama-kapanış karşılaştırması olarak kodlandı")
def s_2204_2(df):
    m = sma(df.close, V["n_bar"])
    return {"long_giris": yukari_kesti(df.close, m), "short_giris": asagi_kesti(df.close, m)}


KODLANMADI[P + '1650.5'] = 'saat penceresi'
KODLANMADI[P + '1660.2'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1661.3'] = 'filtre: giriş yok (yalnız long adaylarını kapatma/boyut düşürme)'
KODLANMADI[P + '1666.3'] = 'saat penceresi'
KODLANMADI[P + '1666.5'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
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
KODLANMADI[P + '1699.3'] = 'vadeli verisi yok'
KODLANMADI[P + '1701.1'] = 'saat penceresi'
KODLANMADI[P + '1708.7'] = 'filtre: giriş yok (trend sinyalini süzer, kendi girişi yok)'
KODLANMADI[P + '1709.1'] = 'çoklu varlık'
KODLANMADI[P + '1712.1'] = 'saat penceresi'
KODLANMADI[P + '1712.4'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '1714.1'] = 'vadeli verisi yok'
KODLANMADI[P + '1715.3'] = 'saat penceresi'
KODLANMADI[P + '1716.1'] = 'filtre: giriş yok (mevcut aday sinyali teyit eder)'
KODLANMADI[P + '1722.0'] = 'çoklu varlık'
KODLANMADI[P + '1727.2'] = 'vadeli verisi yok'
KODLANMADI[P + '1735.3'] = 'filtre: giriş yok (trend girişlerini atlama)'
KODLANMADI[P + '1747.1'] = 'vadeli verisi yok'
KODLANMADI[P + '1747.3'] = 'filtre: giriş yok (sahte kırılım ayıklama)'
KODLANMADI[P + '1750.3'] = 'mekanikleştirilemiyor: yalnız genel ilke, temel giriş sinyali tanımsız'
KODLANMADI[P + '1754.0'] = 'filtre: giriş yok (yatay MACD konsolidasyonunda sinyal engelleme)'
KODLANMADI[P + '1777.0'] = 'vadeli verisi yok'
KODLANMADI[P + '1778.2'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1780.4'] = 'çoklu varlık'
KODLANMADI[P + '1786.3'] = 'saat penceresi'
KODLANMADI[P + '1788.3'] = 'saat penceresi'
KODLANMADI[P + '1788.4'] = 'filtre: giriş yok (long/short sinyallerini eleme)'
KODLANMADI[P + '1789.4'] = 'filtre: giriş yok (maliyet/hedef oranı kuralı)'
KODLANMADI[P + '1789.5'] = 'saat penceresi'
KODLANMADI[P + '1796.0'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1807.1'] = 'saat penceresi'
KODLANMADI[P + '1807.2'] = 'saat penceresi'
KODLANMADI[P + '1807.5'] = 'saat penceresi'
KODLANMADI[P + '1808.0'] = 'vadeli verisi yok'
KODLANMADI[P + '1815.1'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1816.0'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '1819.0'] = 'çoklu varlık'
KODLANMADI[P + '1819.1'] = 'çoklu varlık'
KODLANMADI[P + '1819.4'] = 'çoklu varlık'
KODLANMADI[P + '1819.5'] = 'çoklu varlık'
KODLANMADI[P + '1827.3'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1832.4'] = 'saat penceresi'
KODLANMADI[P + '1833.0'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1843.3'] = 'saat penceresi'
KODLANMADI[P + '1843.4'] = 'filtre: giriş yok (trend sinyallerini azaltma)'
KODLANMADI[P + '1850.1'] = 'çoklu varlık'
KODLANMADI[P + '1852.1'] = 'vadeli verisi yok'
KODLANMADI[P + '1857.2'] = 'saat penceresi'
KODLANMADI[P + '1857.3'] = 'saat penceresi'
KODLANMADI[P + '1869.0'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1870.0'] = 'çoklu varlık'
KODLANMADI[P + '1884.4'] = 'filtre: giriş yok (sinyal dışlama)'
KODLANMADI[P + '1889.0'] = 'saat penceresi'
KODLANMADI[P + '1889.1'] = 'saat penceresi'
KODLANMADI[P + '1891.2'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '1892.1'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '1894.0'] = 'çoklu varlık'
KODLANMADI[P + '1898.1'] = 'filtre: giriş yok (aday sinyali pivot mesafesine göre kategorileme)'
KODLANMADI[P + '1898.3'] = 'saat penceresi'
KODLANMADI[P + '1898.4'] = 'saat penceresi'
KODLANMADI[P + '1912.6'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1927.0'] = 'çoklu varlık'
KODLANMADI[P + '1927.1'] = 'çoklu varlık'
KODLANMADI[P + '1929.3'] = 'saat penceresi'
KODLANMADI[P + '1930.3'] = 'vadeli verisi yok'
KODLANMADI[P + '1938.3'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1951.0'] = 'saat penceresi'
KODLANMADI[P + '1951.1'] = 'çoklu varlık'
KODLANMADI[P + '1951.3'] = 'saat penceresi'
KODLANMADI[P + '1957.0'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '1982.0'] = 'filtre: giriş yok (kovalama giriş filtresi)'
KODLANMADI[P + '1983.3'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '1993.0'] = 'filtre: giriş yok (strateji ağırlığı/rejim seçimi, kendi giriş koşulu yok)'
KODLANMADI[P + '1998.2'] = 'saat penceresi'
KODLANMADI[P + '1998.3'] = 'saat penceresi'
KODLANMADI[P + '2002.4'] = 'çoklu varlık'
KODLANMADI[P + '2012.0'] = 'saat penceresi'
KODLANMADI[P + '2019.1'] = 'saat penceresi'
KODLANMADI[P + '2023.3'] = 'saat penceresi'
KODLANMADI[P + '2025.1'] = 'vadeli verisi yok'
KODLANMADI[P + '2025.5'] = 'saat penceresi'
KODLANMADI[P + '2035.0'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '2036.6'] = 'filtre: giriş yok (sinyal değil; DCA/al-tut/ölçüm karşılaştırması)'
KODLANMADI[P + '2048.3'] = 'filtre: giriş yok (karşıt-trend sinyalleri onaya bağlama)'
KODLANMADI[P + '2063.1'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '2065.0'] = 'saat penceresi'
KODLANMADI[P + '2065.1'] = 'saat penceresi'
KODLANMADI[P + '2067.5'] = 'saat penceresi'
KODLANMADI[P + '2068.1'] = "mekanikleştirilemiyor: yönsüz 'hareket geliyor' bahsi, kartta hiçbir giriş yönü/koşulu yok"
KODLANMADI[P + '2069.3'] = 'filtre: giriş yok (yeni trend girişlerini azaltma)'
KODLANMADI[P + '2070.1'] = 'saat penceresi'
KODLANMADI[P + '2070.4'] = 'saat penceresi'
KODLANMADI[P + '2071.0'] = 'saat penceresi'
KODLANMADI[P + '2071.5'] = 'saat penceresi'
KODLANMADI[P + '2072.0'] = 'saat penceresi'
KODLANMADI[P + '2073.2'] = 'filtre: giriş yok (beklenen değer filtresi)'
KODLANMADI[P + '2078.1'] = 'çoklu varlık'
KODLANMADI[P + '2078.2'] = 'vadeli verisi yok'
KODLANMADI[P + '2090.2'] = 'saat penceresi'
KODLANMADI[P + '2091.0'] = 'çoklu varlık'
KODLANMADI[P + '2091.1'] = 'çoklu varlık'
KODLANMADI[P + '2096.5'] = 'çoklu varlık'
KODLANMADI[P + '2102.5'] = 'saat penceresi'
KODLANMADI[P + '2107.0'] = 'saat penceresi'
KODLANMADI[P + '2107.1'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '2127.0'] = 'çoklu varlık'
KODLANMADI[P + '2136.0'] = 'çoklu varlık'
KODLANMADI[P + '2136.4'] = 'çoklu varlık'
KODLANMADI[P + '2141.1'] = 'saat penceresi'
KODLANMADI[P + '2151.0'] = 'vadeli verisi yok'
KODLANMADI[P + '2154.1'] = 'çoklu varlık'
KODLANMADI[P + '2154.2'] = 'çoklu varlık'
KODLANMADI[P + '2154.3'] = 'saat penceresi'
KODLANMADI[P + '2155.2'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '2158.1'] = 'filtre: giriş yok (işlem sıklığı sınırı)'
KODLANMADI[P + '2158.3'] = 'vadeli verisi yok'
KODLANMADI[P + '2158.4'] = 'vadeli verisi yok'
KODLANMADI[P + '2167.5'] = 'filtre: giriş yok (yeniden giriş engeli)'
KODLANMADI[P + '2170.2'] = 'filtre: giriş yok (sessiz dönemde sinyal bastırma)'
KODLANMADI[P + '2184.5'] = 'saat penceresi'
KODLANMADI[P + '2195.1'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '2203.1'] = 'filtre: giriş yok (yalnız çıkış/boyut/pozisyon yönetimi kuralı)'
KODLANMADI[P + '2203.3'] = 'saat penceresi'
