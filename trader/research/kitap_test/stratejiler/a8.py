from ortak import *          # A modülü
STRATEJILER, KODLANMADI, NOT = {}, {}, {}


def kayit(kid):
    def d(f):
        STRATEJILER[kid] = f
        return f
    return d


def sh(x, k=1):
    """bool Series'i geçmişe kaydır (başa False)."""
    return x.shift(k, fill_value=False)


def _trend_yukari(df): return trend_yonu(df) == 1
def _trend_asagi(df): return trend_yonu(df) == -1


def _stop_seviye(seviye, giris):
    """Giriş barındaki seviyeyi sonraki barlara taşı (yalnız geçmiş)."""
    return seviye.where(giris).ffill()


def _onceki_donem(df, freq):
    """Bir önceki TAMAMLANMIŞ dönemin (D/W/M) high, low, close değerleri; her bara hizalı."""
    p = df.index.tz_localize(None).to_period(freq)
    g = df.groupby(p).agg({"high": "max", "low": "min", "close": "last"}).shift(1)
    g = g.reindex(p)
    g.index = df.index
    return g


def supertrend_yon(df, n, k):
    a = atr(df, n).to_numpy(); h = df.high.to_numpy(); l = df.low.to_numpy(); c = df.close.to_numpy()
    hl2 = (h + l) / 2; ub = hl2 + k * a; lb = hl2 - k * a
    N = len(c); fub = ub.copy(); flb = lb.copy(); d = np.zeros(N); cur = 1
    for i in range(1, N):
        fub[i] = ub[i] if (ub[i] < fub[i - 1] or c[i - 1] > fub[i - 1]) else fub[i - 1]
        flb[i] = lb[i] if (lb[i] > flb[i - 1] or c[i - 1] < flb[i - 1]) else flb[i - 1]
        if cur == 1 and c[i] < flb[i]: cur = -1
        elif cur == -1 and c[i] > fub[i]: cur = 1
        d[i] = cur if i >= n else 0
    return pd.Series(d, index=df.index)


def line_break(df, n=3):
    """Line Break (n hatlı kırılma) grafiği; +1: yukarı dönüş çizgisi, -1: aşağı dönüş çizgisi (o barın kapanışında bilinir)."""
    c = df.close.to_numpy(); out = np.zeros(len(c)); lines = []
    for i in range(1, len(c)):
        if not lines:
            if c[i] != c[i - 1]: lines.append((c[i - 1], c[i]))
            continue
        o, cl = lines[-1]
        if cl > o:
            if c[i] > cl: lines.append((cl, c[i]))
            elif c[i] < min(min(x) for x in lines[-n:]): lines.append((o, c[i])); out[i] = -1
        else:
            if c[i] < cl: lines.append((cl, c[i]))
            elif c[i] > max(max(x) for x in lines[-n:]): lines.append((o, c[i])); out[i] = 1
    return pd.Series(out, index=df.index)


# ---------------------------------------------------------------- d-kartlar
@kayit("d-kartlar#2205.1")
def s_d_2205_1(df):
    k, _ = stoch(df, V["sto_k"], V["sto_d"])
    yakin = (df.close / sma(df.close, V["ma_cok_uzun"]) - 1).abs() <= V["yuzde_esik"]
    return {"long_giris": cekic(df) & (k < V["sto_alt"]) & yakin}
NOT["d-kartlar#2205.1"] = "stokastik 14/3 ve alt eşik 20, çekiç oranı 2.0, 'yakın' = |close/SMA200-1|<=yuzde_esik(%1) kartta yok; 5 gün tutma motor varsayılanı (kart yalnız ölçüm ufku)"


@kayit("d-kartlar#2217.3")
def s_d_2217_3(df):
    a = atr(df, V["atr_n"]).shift(1)
    return {"long_giris": (df.open - df.close) >= V["atr_kat"] * a}
NOT["d-kartlar#2217.3"] = "'ATR'nin belirli katı' = atr_kat 2.0, ATR(14); düşüş = tek mumda open-close; yalnız long (toparlanma)"


@kayit("d-kartlar#2220.1")
def s_d_2220_1(df):
    m = sma(df.close, 210)
    return {"long_giris": yukari_kesti(df.close, m), "long_cikis": df.close < m}
NOT["d-kartlar#2220.1"] = "10 aylık ~210 günlük SMA kartta; 'uzun süre altında kaldıktan sonra' süresi kartta yok, koşul uygulanmadı; yalnız long, altına kapanışta çıkış (kısa filtre kodlanmadı)"


@kayit("d-kartlar#2222.3")
def s_d_2222_3(df):
    a = atr(df, V["atr_n"]).shift(1)
    hv = df.volume > V["hacim_kat"] * sma(df.volume, V["hacim_n"]).shift(1)
    mv = df.close - df.open; buyuk = mv.abs() > V["atr_kat"] * a
    vw = vwap_roll(df, V["n_bar"])
    return {"long_giris": buyuk & hv & (mv < 0), "short_giris": buyuk & hv & (mv > 0),
            "long_cikis": df.close >= vw, "short_cikis": df.close <= vw}
NOT["d-kartlar#2222.3"] = "'çok büyük hareket' = |close-open|>atr_kat(2.0)*ATR(14); hacim patlaması = hacim_kat 1.5 x SMA(hacim,20); VWAP = n_bar(20) kayan VWAP; ters yönde giriş, VWAP'ta çıkış"


@kayit("d-kartlar#2226.6")
def s_d_2226_6(df):
    vw = vwap_roll(df, V["n_bar"]); sap = df.close / vw - 1
    return {"long_giris": sap < -V["yuzde_esik"], "short_giris": sap > V["yuzde_esik"],
            "long_cikis": df.close >= vw, "short_cikis": df.close <= vw}
NOT["d-kartlar#2226.6"] = "gün içi VWAP yerine n_bar(20) kayan VWAP; 'belirli sapma' = yuzde_esik %1; çıkış VWAP'a dönünce"


@kayit("d-kartlar#2235.0")
def s_d_2235_0(df):
    return {"short_giris": (cekic(df) | kayan_yildiz(df)) & sh(_trend_yukari(df))}
NOT["d-kartlar#2235.0"] = "yükseliş trendi = trend_yonu(ortak) önceki bar; 'belirgin ölçüde uzun' fitil oranı 2.0 (ortak varsayılan); yalnız tepe tarafı (short) kartta tarif edilmiş"


@kayit("d-kartlar#2235.1")
def s_d_2235_1(df):
    return {"long_giris": boga_yutan(df) & sh(_trend_asagi(df)), "short_giris": ayi_yutan(df) & sh(_trend_yukari(df))}
NOT["d-kartlar#2235.1"] = "trend = trend_yonu (ortak, EMA50 + eğim), önceki bar"


@kayit("d-kartlar#2235.2")
def s_d_2235_2(df):
    o1, c1, h1, l1 = df.open.shift(1), df.close.shift(1), df.high.shift(1), df.low.shift(1)
    mid = (o1 + c1) / 2
    delici = (df.close > df.open) & (c1 < o1) & (df.open < l1) & (df.close > mid)
    kara = (df.close < df.open) & (c1 > o1) & (df.open > h1) & (df.close < mid)
    return {"long_giris": delici & sh(_trend_asagi(df)), "short_giris": kara & sh(_trend_yukari(df))}
NOT["d-kartlar#2235.2"] = "'açılış önceki mumun altında/üstünde' = önceki barın low/high'ı ötesi; trend = trend_yonu (ortak)"


@kayit("d-kartlar#2240.3")
def s_d_2240_3(df):
    hv = df.volume > V["hacim_kat"] * sma(df.volume, V["hacim_n"])
    return {"long_giris": hv & cekic(df), "short_giris": hv & kayan_yildiz(df)}
NOT["d-kartlar#2240.3"] = "'belirli seviye' kartta yok, kullanılmadı; yüksek hacim = hacim_kat 1.5 x SMA(20); uzun fitil/dar gövde = ortak çekiç/kayan yıldız (oran 2.0)"


@kayit("d-kartlar#2241.1")
def s_d_2241_1(df):
    dip = pivot_dip(df, V["pivot_n"]).ffill(); tepe = pivot_tepe(df, V["pivot_n"]).ffill(); a = atr(df, V["atr_n"])
    return {"long_giris": yukari_kesti(df.close, dip + V["atr_kat"] * a),
            "short_giris": asagi_kesti(df.close, tepe - V["atr_kat"] * a)}
NOT["d-kartlar#2241.1"] = "yüzde eşiği kartta ATR katı: atr_kat 2.0 x ATR(14); belirgin dip/tepe = pivot_n 5 onaylı pivot"


@kayit("d-kartlar#2244.2")
def s_d_2244_2(df):
    lb = line_break(df, 3)
    return {"long_giris": lb == 1, "short_giris": lb == -1}
NOT["d-kartlar#2244.2"] = "3 çizgilik Line Break grafiği kapanışlardan kuruldu; dönüş çizgisi = giriş (kart onay katmanı diyor ama kendi dönüş adayı tarif ediyor)"


@kayit("d-kartlar#2269.2")
def s_d_2269_2(df):
    h, l, c = df.high.to_numpy(), df.low.to_numpy(), df.close.to_numpy()
    out = np.zeros(len(c), bool); kenar = np.nan
    for i in range(1, len(c)):
        if l[i] > h[i - 1]: kenar = h[i - 1]
        if not np.isnan(kenar) and c[i] < kenar:
            out[i] = True; kenar = np.nan
    return {"short_giris": pd.Series(out, index=df.index)}
NOT["d-kartlar#2269.2"] = "yukarı pencere alt kenarı = boşluğu açan önceki barın high'ı; kapanış bunun altına inince short; aşağı pencere için kart kural vermiyor"


@kayit("d-kartlar#2271.3")
def s_d_2271_3(df):
    e = ema(df.close, V["ma_kisa"]); t = trend_yonu(df)
    return {"long_giris": (t == 1) & (df.low <= e) & (df.close > e),
            "short_giris": (t == -1) & (df.high >= e) & (df.close < e)}
NOT["d-kartlar#2271.3"] = "EMA periyodu ma_kisa 20; trend = trend_yonu (ortak); dokunma = low/high EMA'yı içerir, kapanış trend yönünde"


@kayit("d-kartlar#2271.4")
def s_d_2271_4(df):
    f, y = ema(df.close, 10), ema(df.close, 21)
    return {"long_giris": yukari_kesti(f, y), "short_giris": asagi_kesti(f, y)}
NOT["d-kartlar#2271.4"] = "kart sayıları 10/21 (örnek); kart kısa zaman dilimi"


@kayit("d-kartlar#2287.0")
def s_d_2287_0(df):
    ph, pl = df.high.shift(1), df.low.shift(1)
    return {"long_giris": (df.open < pl) & (df.close > pl), "short_giris": (df.open > ph) & (df.close < ph)}
NOT["d-kartlar#2287.0"] = "'önceki gün aralığı' = önceki bar high/low; açılış aralık dışı ve kapanış aralığa dönmüşse ters yönde giriş (kartın tam kuralı yok, kart doğrulanmalı diyor)"


@kayit("d-kartlar#2287.1")
def s_d_2287_1(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); rejim = adx(df, V["adx_n"])[0] < V["adx_esik"]
    return {"long_giris": (df.close < lo) & rejim, "short_giris": (df.close > up) & rejim,
            "long_cikis": df.close >= mid, "short_cikis": df.close <= mid}
NOT["d-kartlar#2287.1"] = "sapma = Bollinger(20, 2.0); rejim filtresi (kartta tanımsız) = ADX(14)<25 (varsayılan); çıkış orta bantta"


@kayit("d-kartlar#2287.2")
def s_d_2287_2(df):
    d = supertrend_yon(df, V["atr_n"], V["atr_kat"])
    return {"long_giris": (d == 1) & (d.shift(1) == -1), "short_giris": (d == -1) & (d.shift(1) == 1)}
NOT["d-kartlar#2287.2"] = "SuperTrend parametreleri kartta yok: ATR(14), çarpan 2.0; ters dönüşte kapat (motor varsayılanı)"


@kayit("d-kartlar#2287.3")
def s_d_2287_3(df):
    k, u = sma(df.close, V["ma_kisa"]), sma(df.close, V["ma_uzun"])
    return {"long_giris": yukari_kesti(k, u), "short_giris": asagi_kesti(k, u)}
NOT["d-kartlar#2287.3"] = "periyotlar kartta yok: SMA 20 / SMA 50"


@kayit("d-kartlar#2288.2")
def s_d_2288_2(df):
    ks = stoch(df, 14, 7)[1]; m = sma(df.close, 200)
    return {"long_giris": (df.close > m) & yukari_kesti(ks, V["sto_alt"]),
            "short_giris": (df.close < m) & asagi_kesti(ks, V["sto_ust"])}
NOT["d-kartlar#2288.2"] = "yavaş stokastik 14/7/3 yorumu: ham %K(14) -> SMA7 = yavaş %K; aşırı bölge 20/80 (varsayılan); 'çıkıp yön lehine dönme' = bölge eşiğini geri kesme"


@kayit("d-kartlar#2310.0")
def s_d_2310_0(df):
    return {"long_giris": df.close > df.high.shift(1)}
NOT["d-kartlar#2310.0"] = "'gün' = bar (1d testi); PDH = önceki bar high; hedef kodlanmadı (motor varsayılanı)"


@kayit("d-kartlar#2310.1")
def s_d_2310_1(df):
    return {"short_giris": (df.high > df.high.shift(1)) & (df.close < df.high.shift(1))}
NOT["d-kartlar#2310.1"] = "'gün' = bar; hedef (aynı günün düşüğü) kodlanmadı, motor varsayılanı"


@kayit("d-kartlar#2310.2")
def s_d_2310_2(df):
    return {"long_giris": (df.low < df.low.shift(1)) & (df.close > df.low.shift(1))}
NOT["d-kartlar#2310.2"] = "'gün' = bar; hedef (aynı günün yükseği) kodlanmadı, motor varsayılanı"


@kayit("d-kartlar#2319.0")
def s_d_2319_0(df):
    r = (df.high - df.low).replace(0, np.nan); g = govde(df) / r
    return {"long_giris": (g > 0.9) & (df.close > df.open) & ((df.close - df.low) / r >= 0.95),
            "short_giris": (g > 0.9) & (df.close < df.open) & ((df.high - df.close) / r >= 0.95)}
NOT["d-kartlar#2319.0"] = "gövde>%90, kapanış üst/alt %5 bant kartta; ATR eşiği kartta sayı vermiyor, uygulanmadı; sonraki bar girişi motor açılışta; kart kısa zaman dilimi"


@kayit("d-kartlar#2319.5")
def s_d_2319_5(df):
    ust = df[["open", "close"]].max(axis=1); alt = df[["open", "close"]].min(axis=1)
    harami = (ust < ust.shift(1)) & (alt > alt.shift(1))     # bar t-1 harami (bar t-2'nin gövdesi içinde)
    h1 = sh(harami); up = sh(_trend_yukari(df), 2); dn = sh(_trend_asagi(df), 2)
    return {"short_giris": h1 & up & (df.close < df.low.shift(1)), "long_giris": h1 & dn & (df.close > df.high.shift(1))}
NOT["d-kartlar#2319.5"] = "trend = trend_yonu (ortak) harami öncesi bar; teyit = sonraki barın harami barının high/low'unu kapanışla kırması"


@kayit("d-kartlar#2338.3")
def s_d_2338_3(df):
    lo, _, _ = bollinger(df.close, V["bb_n"], V["bb_k"])
    return {"long_giris": (df.close < lo) & (ust_tf(trend_yonu(df).astype(float), df) == 1)}
NOT["d-kartlar#2338.3"] = "'volatilite bandı' = Bollinger(20,2.0) alt bandı; 'üst zaman dilimi trendi bozulmamış' = ust_tf(trend_yonu) (haftalık) yukarı"


@kayit("d-kartlar#2340.1")
def s_d_2340_1(df):
    ik = ichimoku(df, 9, 26); ust = ik[["span_a", "span_b"]].max(axis=1, skipna=False); alt = ik[["span_a", "span_b"]].min(axis=1, skipna=False)
    return {"long_giris": yukari_kesti(ik.tenkan, ik.kijun) & (df.close > ust), "short_giris": asagi_kesti(ik.tenkan, ik.kijun) & (df.close < alt)}
NOT["d-kartlar#2340.1"] = "Tenkan 9 / Kijun 26 kartta; Senkou B 52 ortak.ichimoku standardı; 'bulut yönünde' = fiyat bulutun üstü/altı"


@kayit("d-kartlar#2369.1")
def s_d_2369_1(df):
    c, lo, hi = df.close.to_numpy(), df.low.to_numpy(), df.high.to_numpy(); N = len(c)
    L = np.zeros(N, bool); S = np.zeros(N, bool)
    cb = cs = 0; pb = ps = None
    for i in range(4, N):
        cb = cb + 1 if c[i] < c[i - 4] else 0
        cs = cs + 1 if c[i] > c[i - 4] else 0
        if cb == 0: pb = None
        if cs == 0: ps = None
        if cb == 9 and i >= 3:
            ref = min(lo[i - 3], lo[i - 2]); l89 = min(lo[i - 1], lo[i])
            if lo[i] <= ref or lo[i - 1] <= ref: L[i] = True
            else: pb = (ref, l89)
        elif cb > 9 and pb is not None and lo[i] <= pb[0] and lo[i] < pb[1]:
            L[i] = True; pb = None
        if cs == 9 and i >= 3:
            ref = max(hi[i - 3], hi[i - 2]); h89 = max(hi[i - 1], hi[i])
            if hi[i] >= ref or hi[i - 1] >= ref: S[i] = True
            else: ps = (ref, h89)
        elif cs > 9 and ps is not None and hi[i] >= ps[0] and hi[i] > ps[1]:
            S[i] = True; ps = None
    return {"long_giris": pd.Series(L, index=df.index), "short_giris": pd.Series(S, index=df.index)}
NOT["d-kartlar#2369.1"] = "TD Kurulumu = 9 ardışık kapanış (close vs 4 bar önce); giriş = mükemmel kurulum (8/9. bar 6/7'yi aşar, yoksa sonraki daha uç bar bekler, kurulum bozulunca iptal)"


@kayit("d-kartlar#2390.1")
def s_d_2390_1(df):
    ust, alt = donchian(df, 252); hv = df.volume > V["hacim_kat"] * sma(df.volume, V["hacim_n"])
    return {"long_giris": (df.close > ust) & hv, "short_giris": (df.close < alt) & hv}
NOT["d-kartlar#2390.1"] = "252 günlük kanal kartta; hacim onayı = hacim_kat 1.5 x SMA(20) (kartta eşik yok); 'geri dönüşle stop' kodlanmadı, motor stopu"


@kayit("d-kartlar#2396.3")
def s_d_2396_3(df):
    hv = df.volume >= df.volume.rolling(50).quantile(0.95)
    alt_fitil = (df[["open", "close"]].min(axis=1) - df.low) >= 2.0 * govde(df)
    isaret = hv & alt_fitil & _trend_asagi(df)
    out = pd.Series(False, index=df.index)
    for k in (1, 2, 3):
        out = out | (sh(isaret, k) & (df.close > df.high.shift(k)))
    return {"long_giris": out}
NOT["d-kartlar#2396.3"] = "kartta: son 50 barın en yüksek %5 hacmi, sonraki 3 barda mumun üstünde kapanış; 'uzun alt fitil' = alt fitil>=2 x gövde (ortak çekiç oranı); düşüş trendi = trend_yonu(ortak)==-1"


@kayit("d-kartlar#2409.3")
def s_d_2409_3(df):
    k, _ = stoch(df, V["sto_k"], V["sto_d"])
    o1, c1, l1 = df.open.shift(1), df.close.shift(1), df.low.shift(1)
    delici = (df.close > df.open) & (c1 < o1) & (df.open < l1) & (df.close > (o1 + c1) / 2)
    return {"long_giris": delici & (k < V["sto_alt"]) & sh(_trend_asagi(df))}
NOT["d-kartlar#2409.3"] = "piercing tanımı kartta yok: 2235.2'deki %50 gövde kuralı; stokastik 14/3, aşırı satım 20; düşüş trendi = trend_yonu(ortak)==-1"


@kayit("d-kartlar#2423.1")
def s_d_2423_1(df):
    sh_, lo_ = pd.Series(False, index=df.index), pd.Series(False, index=df.index)
    for f in ("D", "W"):
        g = _onceki_donem(df, f)
        sh_ = sh_ | ((df.high > g.high) & (df.close < g.high)); lo_ = lo_ | ((df.low < g.low) & (df.close > g.low))
    return {"long_giris": lo_, "short_giris": sh_}
NOT["d-kartlar#2423.1"] = "önceki gün/hafta high-low (UTC, tamamlanmış dönem); süpürme = fitil aşar, aynı barda kapanış içeride"


@kayit("d-kartlar#2428.5")
def s_d_2428_5(df):
    m, s, _ = macd(df.close, *V["macd"])
    return {"long_giris": yukari_kesti(m, s), "short_giris": asagi_kesti(m, s)}
NOT["d-kartlar#2428.5"] = "MACD(12,26,9) kartta; kart kısa zaman dilimi"


@kayit("d-kartlar#2433.6")
def s_d_2433_6(df):
    alt = df[["open", "close"]].min(axis=1) - df.low; ust = df.high - df[["open", "close"]].max(axis=1); g = govde(df)
    kl = sh((alt >= 2 * g) & (g > 0)); ks = sh((ust >= 2 * g) & (g > 0))
    lg = kl & (df.close > df.high.shift(1)); sg = ks & (df.close < df.low.shift(1))
    return {"long_giris": lg, "short_giris": sg,
            "long_cikis": df.close < _stop_seviye(df.low.shift(1), lg), "short_cikis": df.close > _stop_seviye(df.high.shift(1), sg)}
NOT["d-kartlar#2433.6"] = "kuyruk >= 2 x gövde kartta; kırılım mumu = kuyruk barından sonra kuyruğun ters tarafına (yön) kapanış; stop kuyruk ucu: kapanışla çıkış (bar içi stop değil); kart kısa zaman dilimi"


@kayit("d-kartlar#2435.5")
def s_d_2435_5(df):
    ust, alt = donchian(df, V["kanal_n"]); hv = df.volume > V["hacim_kat"] * sma(df.volume, V["hacim_n"])
    return {"long_giris": hv & (df.close > ust), "short_giris": hv & (df.close < alt)}
NOT["d-kartlar#2435.5"] = "hacim patlaması hacim_kat 1.5 x SMA(20), kısa vadeli tepe/dip = 20 barlık kanal; 'birkaç bar' tutma sayısı kartta yok, motor çıkışı; kart kısa zaman dilimi"


@kayit("d-kartlar#2452.1")
def s_d_2452_1(df):
    return {"long_giris": boga_yutan(df), "short_giris": ayi_yutan(df)}
NOT["d-kartlar#2452.1"] = "Fibonacci birleşimi 'güç artar' (isteğe bağlı), kodlanmadı; trend koşulu kartta yok"


@kayit("d-kartlar#2452.2")
def s_d_2452_2(df):
    ib = sh(ic_mum(df)); mh, ml = df.high.shift(2), df.low.shift(2)
    yukari = ib & (df.high > mh) & (df.close <= mh); asagi = ib & (df.low < ml) & (df.close >= ml)
    return {"long_giris": asagi & ~yukari, "short_giris": yukari & ~asagi}
NOT["d-kartlar#2452.2"] = "iç çubuk = ic_mum; yanlış kopma = ana barın high/low'unu aşıp aynı barda içeride kapanış, ters yöne giriş; kart kısa zaman dilimi"


@kayit("d-kartlar#2454.4")
def s_d_2454_4(df):
    p = pivot_noktalari(df)["P"]
    return {"long_giris": df.close < p, "short_giris": df.close > p, "long_cikis": df.close >= p, "short_cikis": df.close <= p}
NOT["d-kartlar#2454.4"] = "merkez pivot = ortak.pivot_noktalari klasik P (önceki günün H/L/C); pivotun altı long, üstü short, pivota dönünce çıkış"


@kayit("d-kartlar#2463.1")
def s_d_2463_1(df):
    return {"long_giris": boga_yutan(df) & (df.close > df.high.shift(1)), "short_giris": ayi_yutan(df) & (df.close < df.low.shift(1))}
NOT["d-kartlar#2463.1"] = "yutma: ters renkte gövde önceki gövdeyi tamamen kapsar ve önceki high/low ötesinde kapanır"


@kayit("d-kartlar#2467.0")
def s_d_2467_0(df):
    d = sh(doji(df, 0.1)); yon = df.close > df.open
    up3 = sh(yon, 2) & sh(yon, 3) & sh(yon, 4); dn3 = sh(~yon, 2) & sh(~yon, 3) & sh(~yon, 4)
    return {"short_giris": d & up3 & (df.close < df.open), "long_giris": d & dn3 & (df.close > df.open)}
NOT["d-kartlar#2467.0"] = "doji = gövde/aralık<=%10 (kartta); önceki 3 mum aynı renk; 'karşı yönde kapanış' = sonraki mumun ters renkte kapanması"


@kayit("d-kartlar#2507.2")
def s_d_2507_2(df):
    r = rsi(df.close, V["rsi_n"]); dusuk = adx(df, V["adx_n"])[0] < V["adx_esik"]
    return {"long_giris": yukari_kesti(r, V["rsi_alt"]) & dusuk, "short_giris": asagi_kesti(r, V["rsi_ust"]) & dusuk}
NOT["d-kartlar#2507.2"] = "RSI(14) 30/70 ve ADX(14)<25 varsayılan; tersine dönüş = RSI'nin aşırı bölgeden geri çıkışı"


@kayit("d-kartlar#2507.3")
def s_d_2507_3(df):
    th = pivot_tepe(df, 1); tl = pivot_dip(df, 1)
    h, l, c = df.high.to_numpy(), df.low.to_numpy(), df.close.to_numpy(); N = len(c)
    L = np.zeros(N, bool); S = np.zeros(N, bool)
    lu = np.nan; ku = False; ld = np.nan; kd = False
    thv, tlv = th.to_numpy(), tl.to_numpy()
    for i in range(N):
        if not np.isnan(thv[i]): lu = thv[i]; ku = False
        if not np.isnan(tlv[i]): ld = tlv[i]; kd = False
        if not np.isnan(lu):
            if ku and l[i] <= lu < c[i]: L[i] = True; ku = False
            if c[i] > lu and not L[i]: ku = True
            elif c[i] < lu: ku = False
        if not np.isnan(ld):
            if kd and h[i] >= ld > c[i]: S[i] = True; kd = False
            if c[i] < ld and not S[i]: kd = True
            elif c[i] > ld: kd = False
    return {"long_giris": pd.Series(L, index=df.index), "short_giris": pd.Series(S, index=df.index)}
NOT["d-kartlar#2507.3"] = "fraktal = 3 mumluk pivot (n=1); kırılım = kapanış seviye ötesinde; yeniden test = sonraki bar seviyeye dokunup kapanışla savunur"


@kayit("d-kartlar#2509.4")
def s_d_2509_4(df):
    ib = sh(ic_mum(df)); mh, ml = df.high.shift(2), df.low.shift(2)
    return {"long_giris": ib & (df.close > mh), "short_giris": ib & (df.close < ml)}
NOT["d-kartlar#2509.4"] = "sıkışma filtresi isteğe bağlı, kodlanmadı; aralık = iç barın bir önceki (ana) barı"


@kayit("d-kartlar#2513.0")
def s_d_2513_0(df):
    e = ema(df.close, 200)
    return {"long_giris": cekic(df) & (df.low <= e) & (df.close > e), "short_giris": kayan_yildiz(df) & (df.high >= e) & (df.close < e)}
NOT["d-kartlar#2513.0"] = "pin bar = ortak çekiç/kayan yıldız (oran 2.0); 'hacim onayı' örnek olarak geçtiği için uygulanmadı"


@kayit("d-kartlar#2513.1")
def s_d_2513_1(df):
    a, b = ema(df.close, 50), ema(df.close, 200)
    return {"long_giris": yukari_kesti(a, b), "short_giris": asagi_kesti(a, b)}
NOT["d-kartlar#2513.1"] = "EMA 50/200 kartta"


@kayit("d-kartlar#2513.3")
def s_d_2513_3(df):
    a, b = ema(df.close, 13), ema(df.close, 34)
    return {"long_giris": yukari_kesti(a, b), "short_giris": asagi_kesti(a, b)}
NOT["d-kartlar#2513.3"] = "EMA 13/34 kartta; kart kısa zaman dilimi"


@kayit("d-kartlar#2514.0")
def s_d_2514_0(df):
    dis = (df.high > df.high.shift(1)) & (df.low < df.low.shift(1))
    sg = dis & sh(_trend_yukari(df)) & (df.close < df.low.shift(1)); lg = dis & sh(_trend_asagi(df)) & (df.close > df.high.shift(1))
    return {"long_giris": lg, "short_giris": sg,
            "long_cikis": df.close < _stop_seviye(df.low, lg), "short_cikis": df.close > _stop_seviye(df.high, sg)}
NOT["d-kartlar#2514.0"] = "trend = trend_yonu (ortak); stop dış barın karşı ucu: kapanışla çıkış (bar içi stop değil); kart kısa zaman dilimi"


@kayit("d-kartlar#2514.1")
def s_d_2514_1(df):
    ic = ic_mum(df)
    b1 = sh(ic); h1, l1 = df.high.shift(2), df.low.shift(2)
    b2 = sh(ic) & sh(ic, 2); h2, l2 = df.high.shift(3), df.low.shift(3)
    return {"long_giris": (b1 & (df.close > h1)) | (b2 & (df.close > h2)), "short_giris": (b1 & (df.close < l1)) | (b2 & (df.close < l2))}
NOT["d-kartlar#2514.1"] = "bir veya iki ardışık iç bar; aralık = ana bar high/low; ilk kapanış dışarıda ise o yönde giriş"


@kayit("d-kartlar#2524.4")
def s_d_2524_4(df):
    r = rsi(df.close, V["rsi_n"]); getiri = df.close / df.close.shift(V["mom_n"]) - 1
    return {"short_giris": sh(getiri > V["yuzde_esik"]) & asagi_kesti(r, V["rsi_ust"]),
            "long_giris": sh(getiri < -V["yuzde_esik"]) & yukari_kesti(r, V["rsi_alt"])}
NOT["d-kartlar#2524.4"] = "'N mum' = mom_n 20, '%X' = yuzde_esik %1; onay = RSI(14) aşırı bölgeden çıkış (70/30); kart kısa zaman dilimi"


@kayit("d-kartlar#2525.1")
def s_d_2525_1(df):
    sh_, lo_ = pd.Series(False, index=df.index), pd.Series(False, index=df.index)
    for f in ("D", "W", "M"):
        g = _onceki_donem(df, f)
        sh_ = sh_ | ((df.high > g.high) & (df.close < g.high)); lo_ = lo_ | ((df.low < g.low) & (df.close > g.low))
    return {"long_giris": lo_, "short_giris": sh_}
NOT["d-kartlar#2525.1"] = "önceki gün/hafta/ay high-low (UTC, tamamlanmış dönem); süpürme = aşıp aynı barda içeride kapanış; kart kısa zaman dilimi"


# ---------------------------------------------------------------- ml-kartlar
@kayit("ml-kartlar#2.4")
def s_ml_2_4(df):
    lo, mid, _ = bollinger(df.close, 20, 2.0)
    dis = df.close < lo
    lg = sh(dis) & ~dis
    seviye = df.low.where(dis).groupby((~dis).cumsum()).cummin().shift(1)
    return {"long_giris": lg, "long_cikis": (df.close >= mid) | (df.close < _stop_seviye(seviye, lg))}
NOT["ml-kartlar#2.4"] = "BB(20,2σ) kartta; stop = bant dışı kalan hareketin son dibi, kapanışla çıkış; kart kısa zaman dilimi"


@kayit("ml-kartlar#4.0")
def s_ml_4_0(df):
    k, u = sma(df.close, V["ma_kisa"]), sma(df.close, V["ma_uzun"])
    return {"long_giris": yukari_kesti(k, u) & (u > u.shift(1)), "short_giris": asagi_kesti(k, u) & (u < u.shift(1))}
NOT["ml-kartlar#4.0"] = "periyotlar SMA 20/50 (kartta yok); 'trend rejimi filtresi' tanımsız, yalnız yavaş ortalama eğimi uygulandı; kart kısa zaman dilimi"


@kayit("ml-kartlar#4.1")
def s_ml_4_1(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); r = rsi(df.close, V["rsi_n"])
    return {"long_giris": (df.close < lo) & (r < V["rsi_alt"]), "short_giris": (df.close > up) & (r > V["rsi_ust"]),
            "long_cikis": df.close >= mid, "short_cikis": df.close <= mid}
NOT["ml-kartlar#4.1"] = "Bollinger(20,2.0), RSI(14) 30/70 varsayılan; hedef orta bant; kart kısa zaman dilimi"


@kayit("ml-kartlar#4.3")
def s_ml_4_3(df):
    k, u = sma(df.close, V["ma_kisa"]), sma(df.close, V["ma_uzun"])
    return {"long_giris": yukari_kesti(k, u), "short_giris": asagi_kesti(k, u)}
NOT["ml-kartlar#4.3"] = "periyotlar SMA 20/50 (kartta yok); 'çok sıkı stop' sayı vermediği için motor stopu; kart kısa zaman dilimi"


@kayit("ml-kartlar#5.0")
def s_ml_5_0(df):
    r2 = rsi(df.close, 2); m = sma(df.close, V["ma_cok_uzun"])
    return {"long_giris": (df.close > m) & (r2 < V["rsi_alt"]), "short_giris": (df.close < m) & (r2 > V["rsi_ust"]),
            "long_cikis": r2 > r2.shift(1), "short_cikis": r2 < r2.shift(1)}
NOT["ml-kartlar#5.0"] = "'belirli eşik' = rsi_alt 30 / rsi_ust 70; çıkış = RSI(2) yön değiştirince; 'kısa süre sonra' sayısı kartta yok"


@kayit("ml-kartlar#6.5")
def s_ml_6_5(df):
    _, _, up = bollinger(df.close, V["bb_n"], V["bb_k"]); r = rsi(df.close, V["rsi_n"])
    dokun = sh((df.high >= up) & (r > V["rsi_ust"]))
    return {"short_giris": dokun & (df.close < up) & (adx(df, V["adx_n"])[0] < V["adx_esik"])}
NOT["ml-kartlar#6.5"] = "Bollinger(20,2.0), RSI(14)>70, ADX(14)<25 varsayılan; yalnız short; kart kısa zaman dilimi"


@kayit("ml-kartlar#24.1")
def s_ml_24_1(df):
    lb = line_break(df, 3)
    return {"long_giris": lb == 1, "short_giris": lb == -1}
NOT["ml-kartlar#24.1"] = "3 çizgilik Line Break kapanışlardan kuruldu; dönüş çizgisi sinyal"


@kayit("ml-kartlar#25.0")
def s_ml_25_0(df):
    a, b, c = sma(df.close, 50), sma(df.close, 250), sma(df.close, 200)
    return {"long_giris": yukari_kesti(a, b), "long_cikis": asagi_kesti(a, c)}
NOT["ml-kartlar#25.0"] = "kart tutarsız (250 giriş / 200 çıkış) aynen uygulandı: giriş SMA50 x SMA250 yukarı, çıkış SMA50 x SMA200 aşağı; 'sat' = long çıkışı (short yok)"


@kayit("ml-kartlar#25.1")
def s_ml_25_1(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    return {"long_giris": df.close < lo, "short_giris": df.close > up, "long_cikis": df.close >= mid, "short_cikis": df.close <= mid}
NOT["ml-kartlar#25.1"] = "ortalama/sapma = Bollinger(20, 2.0 std) varsayılan; ortalamaya dönünce çıkış; kart kısa zaman dilimi"


@kayit("ml-kartlar#26.1")
def s_ml_26_1(df):
    m = ema(df.close, V["keltner_n"]); a = atr(df, V["atr_n"]); u = m + V["keltner_k"] * a; l = m - V["keltner_k"] * a
    return {"long_giris": yukari_kesti(df.close, u), "short_giris": asagi_kesti(df.close, l)}
NOT["ml-kartlar#26.1"] = "MA = EMA(keltner_n 20), ATR(14), çarpan keltner_k 2.0 (kartta yok); bant dışına net kapanış = ilk kesişim"


@kayit("ml-kartlar#26.2")
def s_ml_26_2(df):
    m = sma(df.close, V["ma_kisa"])
    return {"long_giris": yukari_kesti(df.close, m * 1.003), "short_giris": asagi_kesti(df.close, m * 0.997)}
NOT["ml-kartlar#26.2"] = "%0.3 kartta (örnek); MA = SMA(20) (kartta periyot yok); eşiği aşan ilk kapanışta trend yönünde giriş; kart kısa zaman dilimi"


@kayit("ml-kartlar#26.3")
def s_ml_26_3(df):
    ust, alt = donchian(df, V["kanal_n"])
    return {"long_giris": df.close > ust, "short_giris": df.close < alt}
NOT["ml-kartlar#26.3"] = "N = kanal_n 20; çıkış kanalı sayısı kartta yok, motor çıkışı (ters sinyal/stop)"


@kayit("ml-kartlar#30.2")
def s_ml_30_2(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"]); r = rsi(df.close, V["rsi_n"])
    return {"long_giris": yukari_kesti(k, d) & (k < 20) & (r < V["rsi_alt"])}
NOT["ml-kartlar#30.2"] = "stokastik 14/3, RSI(14)<30 varsayılan; '20 altı' kartta; kesişim anında %K<20"


@kayit("ml-kartlar#30.3")
def s_ml_30_3(df):
    m, _, _ = macd(df.close, *V["macd"]); lo, _, up = bollinger(m, V["bb_n"], V["bb_k"])
    return {"long_giris": yukari_kesti(m, up), "short_giris": asagi_kesti(m, lo)}
NOT["ml-kartlar#30.3"] = "Bollinger bantları MACD çizgisinin kendi serisi üzerinde (20, 2.0), MACD(12,26,9)"


@kayit("ml-kartlar#32.2")
def s_ml_32_2(df):
    lo, _, up = bollinger(df.close, 18, V["bb_k"])
    return {"long_giris": sh(df.close < lo) & (df.close >= lo), "short_giris": sh(df.close > up) & (df.close <= up)}
NOT["ml-kartlar#32.2"] = "1.5 saat = 18 adet 5dk bar -> BB(18, 2.0); bant dışından içeri dönüşte giriş; kart kısa zaman dilimi"


@kayit("ml-kartlar#35.5")
def s_ml_35_5(df):
    r = (df.high - df.low).replace(0, np.nan)
    lg = ((df.close - df.low) / r >= 0.9) & (df.volume > sma(df.volume, V["hacim_n"]))
    return {"long_giris": lg, "long_cikis": sh(lg, 3)}
NOT["ml-kartlar#35.5"] = "'üst %10' ve 3 mum kartta; hacim ortalaması = SMA(20); yalnız üst bant (long) tarif edilmiş; çıkış 3 bar sonra; kart kısa zaman dilimi"


@kayit("ml-kartlar#42.3")
def s_ml_42_3(df):
    lo, _, up = bollinger(df.close, 18, V["bb_k"])
    return {"long_giris": sh(df.close < lo) & (df.close >= lo), "short_giris": sh(df.close > up) & (df.close <= up)}
NOT["ml-kartlar#42.3"] = "1.5 saat = 18 adet 5dk bar -> BB(18, 2.0); bant dışından içeri dönüşte giriş; kart kısa zaman dilimi"


@kayit("ml-kartlar#43.0")
def s_ml_43_0(df):
    r2 = rsi(df.close, 2)
    return {"long_giris": r2 < 30, "short_giris": r2 > 70}
NOT["ml-kartlar#43.0"] = "RSI(2), 30/70 kartta; çıkış kuralı kartta yok, motor varsayılanı; kart kısa zaman dilimi"


@kayit("ml-kartlar#43.2")
def s_ml_43_2(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); bw = (up - lo) / mid
    sik = bw.shift(1) <= bw.shift(1).rolling(V["n_bar"]).min()
    return {"long_giris": sik & (df.close > up), "short_giris": sik & (df.close < lo)}
NOT["ml-kartlar#43.2"] = "sıkışma = önceki barda bant genişliği son n_bar(20) barın en dar değeri; kırılım = bir bant dışında kapanış; Bollinger(20,2.0)"


@kayit("ml-kartlar#43.3")
def s_ml_43_3(df):
    r = rsi(df.close, 30)
    return {"long_giris": yukari_kesti(r, 50), "short_giris": asagi_kesti(r, 50)}
NOT["ml-kartlar#43.3"] = "RSI(30) ve 50 kartta"


# ================= ek (koordinatör kuralları 11-14 sonrası) =================
def _emilim(df, vol, dar, onay):
    tr = trend_yonu(df); f = vol & dar
    ps, pl = f & (tr == 1), f & (tr == -1)
    if onay:
        return {"short_giris": sh(ps) & (df.close < df.low.shift(1)), "long_giris": sh(pl) & (df.close > df.high.shift(1))}
    return {"short_giris": ps, "long_giris": pl}


@kayit("d-kartlar#2205.4")
def s_d_2205_4(df):
    o1, c1, h1, l1 = df.open.shift(2), df.close.shift(2), df.high.shift(2), df.low.shift(2)
    ust = df[["open", "close"]].max(axis=1); alt = df[["open", "close"]].min(axis=1)
    harami = (ust < ust.shift(1)) & (alt > alt.shift(1))
    h = sh(harami)  # t-1 harami barı, ana bar t-2
    return {"long_giris": h & (c1 < o1) & (df.close > h1), "short_giris": h & (c1 > o1) & (df.close < l1)}
NOT["d-kartlar#2205.4"] = "kart yön tarifi çelişkili; harami (iç bar) sonrası ana barın tersi yönde kırılım: ana bar ayıysa üst kırılımda long, boğaysa alt kırılımda short; kart kısa zaman dilimi"


@kayit("d-kartlar#2205.5")
def s_d_2205_5(df):
    r = (df.high - df.low).replace(0, np.nan); guclu = govde(df) / r >= 0.9
    po, pc = df.open.shift(1), df.close.shift(1)
    return {"long_giris": (pc < po) & (df.open > po) & (df.close > df.open) & guclu,
            "short_giris": (pc > po) & (df.open < po) & (df.close < df.open) & guclu}
NOT["d-kartlar#2205.5"] = "kicker: önceki bar ters renk, açılış önceki açılışın ötesinde gap, güçlü gövde (marubozu benzeri) = gövde/aralık>=0.9 (2319.0 kartındaki oran); gap yönünde giriş; kart kısa zaman dilimi"


@kayit("d-kartlar#2240.1")
def s_d_2240_1(df):
    n = V["n_bar"]; nb = V["n_bar"]
    tp = ((df.high + df.low + df.close) / 3).to_numpy(); v = df.volume.to_numpy(); hi = df.high.to_numpy(); lo = df.low.to_numpy()
    N = len(tp); vah = np.full(N, np.nan); val = vah.copy(); poc = vah.copy()
    for i in range(n, N):
        a, b = i - n, i                      # pencere: i'den önceki n bar
        l0, h0 = lo[a:b].min(), hi[a:b].max()
        if h0 <= l0: continue
        hist, e = np.histogram(tp[a:b], bins=nb, range=(l0, h0), weights=v[a:b])
        k = int(hist.argmax()); lo_i = hi_i = k; tot = hist.sum(); acc = hist[k]
        while acc < 0.7 * tot and (lo_i > 0 or hi_i < nb - 1):
            up = hist[hi_i + 1] if hi_i < nb - 1 else -1; dn = hist[lo_i - 1] if lo_i > 0 else -1
            if up >= dn: hi_i += 1; acc += up
            else: lo_i -= 1; acc += dn
        vah[i] = e[hi_i + 1]; val[i] = e[lo_i]; poc[i] = (e[k] + e[k + 1]) / 2
    VAH, VAL, POC = (pd.Series(x, index=df.index) for x in (vah, val, poc)); hv = asiri_hacim(df)
    return {"long_giris": (df.close.shift(1) < VAL) & (df.close >= VAL) & hv, "short_giris": (df.close.shift(1) > VAH) & (df.close <= VAH) & hv,
            "long_cikis": df.close >= POC, "short_cikis": df.close <= POC}
NOT["d-kartlar#2240.1"] = "pencere n_bar 20 (önceki barlar), 20 fiyat kutusu (kartta yok), VA %70 kartta; tipik fiyat hacim profili; VA dışından geri dönüş + asiri_hacim; hedef POC (kapanışla çıkış)"


@kayit("d-kartlar#2280.2")
def s_d_2280_2(df):
    n = V["n_bar"]; mn, mx = df.low.rolling(n).min(), df.high.rolling(n).max(); konum = (df.close - mn) / (mx - mn).replace(0, np.nan)
    tr = true_range(df); z = (tr - tr.rolling(n).mean()) / tr.rolling(n).std()
    return {"long_giris": (konum <= V["yuzde_esik"]) & (z > V["bb_k"])}
NOT["d-kartlar#2280.2"] = "N = n_bar 20; en düşük %X dilim: X = yuzde_esik %1; volatilite z-skoru = true range z-skoru (20), eşik bb_k 2.0 (kartta yok)"


@kayit("d-kartlar#2291.1")
def s_d_2291_1(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    return {"long_giris": df.close < lo, "short_giris": df.close > up, "long_cikis": df.close >= mid, "short_cikis": df.close <= mid}
NOT["d-kartlar#2291.1"] = "aşırı hareket = Bollinger(20,2.0) dışı kapanış (kartta ölçü yok); ortalamaya (orta bant) dönünce çıkış"


@kayit("d-kartlar#2319.1")
def s_d_2319_1(df):
    t = trend_yonu(df)
    return {"long_giris": boga_yutan(df) & (sh(t) == -1), "short_giris": ayi_yutan(df) & (sh(t) == 1)}
NOT["d-kartlar#2319.1"] = "kapsama %100 (yutan) uygulandı, %50 alternatifi ML özelliği olarak kodlanmadı; trend ucu = önceki bar trend_yonu"


@kayit("d-kartlar#2320.3")
def s_d_2320_3(df):
    w = df.resample("1W", label="right", closed="right").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    fl = cekic(w).astype(float).reindex(df.index, method="ffill").shift(1).fillna(0) > 0
    fs = kayan_yildiz(w).astype(float).reindex(df.index, method="ffill").shift(1).fillna(0) > 0
    return {"long_giris": fl & (df.close > df.open), "short_giris": fs & (df.close < df.open)}
NOT["d-kartlar#2320.3"] = "üst zaman dilimi = haftalık pinbar (çekiç/kayan yıldız, oran 2.0; ust_tf mantığıyla tamamlanmış bar); alt TF tetik = aynı yönde mum (close>open / close<open); 'seviye' koşulu kartta sayısal değil"


@kayit("d-kartlar#2369.0")
def s_d_2369_0(df):
    c, hi, lo = df.close.to_numpy(), df.high.to_numpy(), df.low.to_numpy(); N = len(c)
    L = np.zeros(N, bool); S = np.zeros(N, bool); cb = cs = 0; res = sup = np.nan
    for i in range(4, N):
        cb = cb + 1 if c[i] < c[i - 4] else 0
        cs = cs + 1 if c[i] > c[i - 4] else 0
        if cb == 9: res = hi[i - 8:i + 1].max()
        if cs == 9: sup = lo[i - 8:i + 1].min()
        dev = (0 < cb < 9) or (0 < cs < 9)
        if dev and i >= 6 and not np.isnan(res) and c[i] > res and c[i - 1] > res and c[i - 2] <= res: L[i] = True
        if dev and i >= 6 and not np.isnan(sup) and c[i] < sup and c[i - 1] < sup and c[i - 2] >= sup: S[i] = True
    return {"long_giris": pd.Series(L, index=df.index), "short_giris": pd.Series(S, index=df.index)}
NOT["d-kartlar#2369.0"] = "TDST direnci = son tamamlanan alım kurulumunun 9 barındaki en yüksek high, desteği = satım kurulumunun en düşük low'u; kurulum sürerken (tamamlanmamış) kapanışla kırılım + bir sonraki barda da korunma = giriş; yorum bize ait"


@kayit("d-kartlar#2369.4")
def s_d_2369_4(df):
    c = df.close.to_numpy(); N = len(c); L = np.zeros(N, bool); cb = 0
    for i in range(4, N):
        cb = cb + 1 if c[i] < c[i - 4] else 0
        if cb == 9: L[i] = True
    return {"long_giris": pd.Series(L, index=df.index)}
NOT["d-kartlar#2369.4"] = "alım kurulumu: kapanış 4 bar önceki kapanışa eşit/üstüne çıkınca sayaç sıfırlanır; 9. barı tamamlayan kurulum = long adayı (kartta giriş açık değil)"


@kayit("d-kartlar#2369.5")
def s_d_2369_5(df):
    return s_d_2369_0(df)
NOT["d-kartlar#2369.5"] = "2369.0'daki TD Kurulumu + TDST kapanış kırılımı kodu; kart kısa zaman dilimi"


@kayit("d-kartlar#2390.0")
def s_d_2390_0(df):
    m = sma(df.close, V["ma_cok_uzun"])
    return {"long_giris": (df.low <= m) & (df.close > m) & (df.close.shift(1) > m.shift(1)), "short_giris": (df.high >= m) & (df.close < m) & (df.close.shift(1) < m.shift(1))}
NOT["d-kartlar#2390.0"] = "SMA(200) kartta; yalnız 'dokunup geri dönüş' kolu (üstten dokunup üstte kapanış long, alttan short); kırılım kolu kodlanmadı"


@kayit("d-kartlar#2396.0")
def s_d_2396_0(df):
    r = df.high - df.low; mid = (df.high + df.low) / 2
    dar = (r < 0.5 * atr(df, V["atr_n"]).shift(1)) & ((df.close - mid).abs() <= 0.1 * r)
    return _emilim(df, asiri_hacim(df, V["hacim_n"], 2.0), dar, False)
NOT["d-kartlar#2396.0"] = "hacim>2x SMA(20), aralık<0.5 ATR, kapanış orta noktaya yakın = |close-mid|<=0.1 aralık (doji oranı); ters yön = trend_yonu'na karşı"


@kayit("d-kartlar#2410.3")
def s_d_2410_3(df):
    ort = (df.high - df.low).rolling(V["n_bar"]).mean().shift(1); g = govde(df) >= V["atr_kat"] * ort
    return {"short_giris": g & (df.close > df.open), "long_giris": g & (df.close < df.open)}
NOT["d-kartlar#2410.3"] = "'belirli kat' = atr_kat 2.0 x son n_bar(20) ortalama mum aralığı; hızlı yükseliş -> ters yönde (short), simetrik; 'hız düşmedi/yeni baz yok' koşulu sayısal değil, uygulanmadı"


@kayit("d-kartlar#2423.0")
def s_d_2423_0(df):
    h, l, c, o = (df[x].to_numpy() for x in ("high", "low", "close", "open")); N = len(c)
    L = np.zeros(N, bool); S = np.zeros(N, bool); bz = None; sz = None
    for i in range(2, N):
        if bz is not None:
            if c[i] < bz[0]: bz = None
            elif l[i] <= bz[1] and c[i] > o[i]: L[i] = True; bz = None
        if sz is not None:
            if c[i] > sz[1]: sz = None
            elif h[i] >= sz[0] and c[i] < o[i]: S[i] = True; sz = None
        if l[i] > h[i - 2]: bz = (h[i - 2], l[i])          # (alt, üst)
        if h[i] < l[i - 2]: sz = (h[i], l[i - 2])          # (alt, üst)
    return {"long_giris": pd.Series(L, index=df.index), "short_giris": pd.Series(S, index=df.index)}
NOT["d-kartlar#2423.0"] = "FVG = 1. mum ile 3. mum arası boşluk; geri dönüş tepkisi = bölgeye giren bar kendi yönünde kapanır (boğa FVG'de yeşil mum), trend yönünde (FVG yönünde) giriş; bölge tam kırılınca iptal"


@kayit("d-kartlar#2426.0")
def s_d_2426_0(df):
    g = _onceki_donem(df, "M"); y = V["yuzde_esik"]
    yak_alt = df.low <= g.low * (1 + y); yak_ust = df.high >= g.high * (1 - y)
    return {"long_giris": yak_alt & (cekic(df) | boga_yutan(df)), "short_giris": yak_ust & (kayan_yildiz(df) | ayi_yutan(df))}
NOT["d-kartlar#2426.0"] = "önceki ayın high/low (UTC); 'yaklaşma' = yuzde_esik %1; dönüş mumu = çekiç/boğa yutan (long), kayan yıldız/ayı yutan (short)"


@kayit("d-kartlar#2428.3")
def s_d_2428_3(df):
    m, _, _ = macd(df.close, *V["macd"]); t = trend_yonu(df); n = V["n_bar"]
    pu = (m.shift(1) <= 0) & (m.rolling(n).max().shift(2) > 0) & (t.shift(1) == 1) & (m > m.shift(1))
    pd_ = (m.shift(1) >= 0) & (m.rolling(n).min().shift(2) < 0) & (t.shift(1) == -1) & (m < m.shift(1))
    return {"long_giris": pu, "short_giris": pd_}
NOT["d-kartlar#2428.3"] = "trend = trend_yonu; sıfıra geri çekilme = MACD(12,26,9) son n_bar(20) içinde trend tarafında iken sıfıra değer/geçer, sonra yön değiştirir"


@kayit("d-kartlar#2433.5")
def s_d_2433_5(df):
    g = govde(df); ort = sma(g, V["n_bar"]); buyuk = g > ort; kucuk = g < ort; boga = df.close > df.open
    t = trend_yonu(df); hv = asiri_hacim(df)
    ak = sh(buyuk & boga, 2) & sh(kucuk) & buyuk & ~boga & (sh(t, 2) == 1) & hv
    sa = sh(buyuk & ~boga, 2) & sh(kucuk) & buyuk & boga & (sh(t, 2) == -1) & hv
    return {"short_giris": ak, "long_giris": sa}
NOT["d-kartlar#2433.5"] = "büyük/küçük gövde = gövde > / < SMA(gövde, n_bar 20); uzun trend = trend_yonu (ilk mumda); 3. mumda hacim = asiri_hacim"


@kayit("d-kartlar#2440.2")
def s_d_2440_2(df):
    p = df.index.tz_localize(None).to_period("D")
    dh = df.groupby(p).high.cummax(); dl = df.groupby(p).low.cummin(); do = df.groupby(p).open.transform("first")
    g = df.groupby(p).agg({"high": "max", "low": "min"}); adr = (g.high - g.low).rolling(V["n_bar"]).mean().shift(1).reindex(p); adr.index = df.index
    dusuk_trend = adx(df, V["adx_n"])[0] < V["adx_esik"]
    return {"short_giris": ((dh - dl) >= adr) & (df.close > do) & ayi_yutan(df) & dusuk_trend}
NOT["d-kartlar#2440.2"] = "ADR = önceki n_bar(20) günün ortalama günlük aralığı; 'belirli yüzde' = %100; gün içi hareket yukarı (close>gün açılışı); 30dk düşüş yutan = ayi_yutan; güçlü trend yok = ADX<25; yalnız short (kart tarif ediyor)"


@kayit("d-kartlar#2443.4")
def s_d_2443_4(df):
    dus = df.close < df.open; hv = df.volume > df.volume.shift(1)
    konum = (df.close - df.low) / (df.high - df.low).replace(0, np.nan) <= 0.5
    seri = dus & hv & konum
    ardisik = seri & sh(seri) & sh(seri, 2)
    _, alt = donchian(df, V["kanal_n"])
    return {"short_giris": ardisik & (df.close < alt)}
NOT["d-kartlar#2443.4"] = "ardışık bar sayısı kartta yok (3), kapanış 'alt bant' = bar aralığının alt yarısı (<=0.5); kısa vadeli kırılım = 20 barlık kanal alt kırılımı; yalnız short (satış baskısı)"


@kayit("d-kartlar#2467.2")
def s_d_2467_2(df):
    t = ust_tf(trend_yonu(df).astype(float), df)
    return {"long_giris": boga_yutan(df) & (t == -1), "short_giris": ayi_yutan(df) & (t == 1)}
NOT["d-kartlar#2467.2"] = "'4h trend' = ust_tf(trend_yonu) (varsayılan haftalık); trende karşı yutan mum, dönüş yönünde giriş"


@kayit("d-kartlar#2467.4")
def s_d_2467_4(df):
    g = govde(df); ort = sma(g, V["n_bar"]); buyuk = g > ort; kucuk = g < ort; boga = df.close > df.open
    return {"long_giris": sh(buyuk & ~boga, 2) & sh(kucuk) & buyuk & boga, "short_giris": sh(buyuk & boga, 2) & sh(kucuk) & buyuk & ~boga}
NOT["d-kartlar#2467.4"] = "büyük/küçük gövde = gövde > / < SMA(gövde, 20); sabah yıldızı long, akşam yıldızı short"


@kayit("d-kartlar#2507.6")
def s_d_2507_6(df):
    th = pivot_tepe(df, 1).ffill(); tl = pivot_dip(df, 1).ffill()
    e = ema(df.close, V["ma_kisa"]); egim = ust_tf(e - e.shift(1), df)
    return {"long_giris": yukari_kesti(df.close, th) & (egim > 0), "short_giris": asagi_kesti(df.close, tl) & (egim < 0),
            "stop_atr": V["atr_kat"]}
NOT["d-kartlar#2507.6"] = "fraktal = 3 mumluk pivot; 'EMA eğimi' = EMA(20) bir bar farkı, üst periyot ust_tf (haftalık); kart yalnız fraktal yüksek diyor, simetrik short eklendi; stop ATR(14) x 2.0; kart kısa zaman dilimi"


@kayit("d-kartlar#2509.5")
def s_d_2509_5(df):
    dis = (df.high > df.high.shift(1)) & (df.low < df.low.shift(1)); r = (df.high - df.low).replace(0, np.nan)
    return {"long_giris": dis & ((df.close - df.low) / r >= 0.9), "short_giris": dis & ((df.high - df.close) / r >= 0.9)}
NOT["d-kartlar#2509.5"] = "kart devam/dönüş ayrımı vermiyor: devam yönü kodlandı; 'uca yakın' = aralığın %10'u (ml 35.5 kartındaki oran)"


@kayit("d-kartlar#2512.0")
def s_d_2512_0(df):
    vol = df.volume > 2.0 * df.volume.rolling(V["n_bar"]).median()
    dar = (df.high - df.low) < 0.5 * atr(df, V["atr_n"]).shift(1)
    return _emilim(df, vol, dar, True)
NOT["d-kartlar#2512.0"] = "hacim > 2 x medyan(n_bar 20) kartta; 'ATR'nin küçük kesri' = 0.5 ATR (2396.0 kartı); ters yön = trend_yonu'na karşı, teyit = sonraki barın emilim barını kırması"


@kayit("d-kartlar#2514.3")
def s_d_2514_3(df):
    ort = (df.high - df.low).rolling(V["n_bar"]).mean().shift(1); genis = ((df.high - df.low) > V["atr_kat"] * ort) & asiri_hacim(df); t = trend_yonu(df)
    return {"short_giris": sh(genis & (t == 1) & (df.close > df.open)) & (df.close < df.open),
            "long_giris": sh(genis & (t == -1) & (df.close < df.open)) & (df.close > df.open)}
NOT["d-kartlar#2514.3"] = "geniş mum = aralık > atr_kat 2.0 x ort. aralık(n_bar 20); hacim = asiri_hacim; uç = trend_yonu aynı yönde; takip eden ilk ters renkli mumun kapanışında giriş; kısmi kapanış hedefi kodlanmadı"


@kayit("d-kartlar#2514.5")
def s_d_2514_5(df):
    h, l, c = (df[x].to_numpy() for x in ("high", "low", "close")); t = trend_yonu(df).to_numpy(); N = len(c)
    S = np.zeros(N, bool); L = np.zeros(N, bool); ue = None; de = None
    for i in range(1, N):
        if ue is not None:
            if l[i] <= ue[0]: ue = None
            elif h[i] < min(ue[1], l[i - 1]) and i - ue[2] >= 1: S[i] = True; ue = None
            else: ue = (ue[0], min(ue[1], l[i]), ue[2])
        if de is not None:
            if h[i] >= de[0]: de = None
            elif l[i] > max(de[1], h[i - 1]) and i - de[2] >= 1: L[i] = True; de = None
            else: de = (de[0], max(de[1], h[i]), de[2])
        if l[i] > h[i - 1] and t[i - 1] == 1: ue = (h[i - 1], l[i], i)
        if h[i] < l[i - 1] and t[i - 1] == -1: de = (l[i - 1], h[i], i)
    return {"short_giris": pd.Series(S, index=df.index), "long_giris": pd.Series(L, index=df.index)}
NOT["d-kartlar#2514.5"] = "ada: yukarı boşluk (trend_yonu==1) + adadaki barların low'u boşluk altına inmez + sonra adanın altına aşağı boşluk -> short; aşağı ada simetrik long; 'trend EMA' = trend_yonu"


@kayit("d-kartlar#2531.5")
def s_d_2531_5(df):
    hv = asiri_hacim(df); boga = df.close > df.open
    return {"long_giris": sh(hv & boga) & (df.close < df.close.shift(1)), "short_giris": sh(hv & ~boga) & (df.close > df.close.shift(1))}
NOT["d-kartlar#2531.5"] = "hacim patlaması = asiri_hacim (kart eşiği verinden belirle diyor); ilk geri çekilme = patlama barından sonraki barın kapanışının geri gitmesi; zaman stopu sayısı kartta yok, motor çıkışı; kart kısa zaman dilimi"


@kayit("d-kartlar#2541.3")
def s_d_2541_3(df):
    r = (df.high - df.low).replace(0, np.nan); uzun = govde(df) > sma(govde(df), V["n_bar"]); t = trend_yonu(df)
    return {"long_giris": uzun & ((df.open - df.low) / r <= 0.1) & ((df.high - df.close) / r <= 0.1) & (df.close > df.open) & (t == 1),
            "short_giris": uzun & ((df.high - df.open) / r <= 0.1) & ((df.close - df.low) / r <= 0.1) & (df.close < df.open) & (t == -1)}
NOT["d-kartlar#2541.3"] = "kemer tutma: açılış/kapanış uca %10 (doji oranı), uzun gövde = gövde > SMA(gövde,20), yön trend_yonu; kart 'ekleme' diyor, giriş sinyali olarak kodlandı; kart kısa zaman dilimi"


@kayit("ml-kartlar#5.2")
def s_ml_5_2(df):
    dus = df.close < df.close.shift(1); seri = dus & sh(dus) & sh(dus, 2)
    lg = (df.close > sma(df.close, V["ma_cok_uzun"])) & sh(seri) & (df.close > df.open)
    return {"long_giris": lg, "long_cikis": sh(lg, V["pivot_n"])}
NOT["ml-kartlar#5.2"] = "ardışık düşüş N=3 ve sabit tutma gün sayısı 5 (pivot_n) kartta yok; SMA(200); yukarı dönüş mumu = close>open"


@kayit("ml-kartlar#5.3")
def s_ml_5_3(df):
    ust, _ = donchian(df, 252); yeni = (df.close > ust).astype(int).rolling(V["n_bar"]).max() > 0
    return {"long_giris": yeni & (rsi(df.close, V["rsi_n"]) < V["rsi_alt"])}
NOT["ml-kartlar#5.3"] = "52 hafta = 252 bar; 'yeni zirveden sonra' = son n_bar(20) içinde zirve kırılımı; korku = RSI(14)<30"


@kayit("ml-kartlar#21.0")
def s_ml_21_0(df):
    return _emilim(df, asiri_hacim(df), doji(df, 0.1), True)
NOT["ml-kartlar#21.0"] = "hacim = asiri_hacim (20, 1.5x); gövde/aralık düşük = doji oranı 0.1; ters yön = trend_yonu'na karşı, teyit = sonraki barın kırılımı"


@kayit("ml-kartlar#24.0")
def s_ml_24_0(df):
    c = df.close.to_numpy(); s = (atr(df, V["atr_n"]) * V["atr_kat"]).to_numpy(); N = len(c); out = np.zeros(N); top = bot = np.nan
    for i in range(N):
        if np.isnan(s[i]): continue
        if np.isnan(top): top = bot = c[i]; continue
        while c[i] >= top + s[i]: bot = top; top = top + s[i]; out[i] = 1
        while c[i] <= bot - s[i]: top = bot; bot = bot - s[i]; out[i] = -1
    o = pd.Series(out, index=df.index)
    return {"long_giris": o == 1, "short_giris": o == -1}
NOT["ml-kartlar#24.0"] = "tuğla = atr_kat 2.0 x ATR(14) (her barda güncel); 'belirli sayıda tuğla' = 1; tuğla dönüşü 2 tuğla gerektirir (standart Renko)"


@kayit("ml-kartlar#30.0")
def s_ml_30_0(df):
    rm = ema(rsi(df.close, 14), 5); a = (rm.shift(1) - rm).abs(); dar = ema(ema(a, 27), 27) * 4.236
    nl, ns = (rm - dar).to_numpy(), (rm + dar).to_numpy(); r = rm.to_numpy(); N = len(r)
    lb = np.full(N, np.nan); sb = lb.copy(); tl = lb.copy(); tr = 1
    for i in range(1, N):
        if np.isnan(nl[i]) or np.isnan(lb[i - 1]) and np.isnan(nl[i]): continue
        if np.isnan(lb[i - 1]): lb[i], sb[i], tl[i] = nl[i], ns[i], nl[i]; continue
        lb[i] = max(lb[i - 1], nl[i]) if (r[i - 1] > lb[i - 1] and r[i] > lb[i - 1]) else nl[i]
        sb[i] = min(sb[i - 1], ns[i]) if (r[i - 1] < sb[i - 1] and r[i] < sb[i - 1]) else ns[i]
        if r[i] > sb[i - 1] and r[i - 1] <= sb[i - 1]: tr = 1
        elif r[i] < lb[i - 1] and r[i - 1] >= lb[i - 1]: tr = -1
        tl[i] = lb[i] if tr == 1 else sb[i]
    T = pd.Series(tl, index=df.index)
    return {"long_giris": yukari_kesti(rm, T), "short_giris": asagi_kesti(rm, T)}
NOT["ml-kartlar#30.0"] = "standart QQE: RSI(14) EMA(5) hızlı çizgi; yavaş çizgi 27/27 wilders ATR x 4.236 trailing (kartta parametre yok, standart); RSI 30/70 'ek filtre' isteğe bağlı olduğundan uygulanmadı"


# ---- kodlanmayanlar ----
KODLANMADI['d-kartlar#2209.1'] = 'filtre: giriş yok (haftalık/günlük yön filtresi, 15m tetik kartta tanımsız)'
KODLANMADI['d-kartlar#2209.2'] = 'filtre: giriş yok (rejim tanımı; giriş sinyalleri başka stratejilerden)'
KODLANMADI['d-kartlar#2209.4'] = 'saat penceresi'
KODLANMADI['d-kartlar#2219.0'] = 'vadeli verisi yok'
KODLANMADI['d-kartlar#2220.0'] = 'filtre: giriş yok (rejim filtresi)'
KODLANMADI['d-kartlar#2221.1'] = 'filtre: giriş yok (formasyon filtresi)'
KODLANMADI['d-kartlar#2223.5'] = 'saat penceresi'
KODLANMADI['d-kartlar#2226.1'] = 'filtre: giriş yok (ölçüm/filtre adayı)'
KODLANMADI['d-kartlar#2241.2'] = 'saat penceresi'
KODLANMADI['d-kartlar#2242.2'] = 'filtre: giriş yok (yalnız ölçüm)'
KODLANMADI['d-kartlar#2242.3'] = 'filtre: giriş yok (long kapatan rejim filtresi)'
KODLANMADI['d-kartlar#2244.1'] = 'filtre: giriş yok (Kagi yön filtresi, mum formasyonu başka)'
KODLANMADI['d-kartlar#2246.2'] = 'filtre: giriş yok (yalnız kâr alma/çıkış kuralı)'
KODLANMADI['d-kartlar#2246.4'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2246.5'] = 'vadeli verisi yok'
KODLANMADI['d-kartlar#2248.2'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2252.3'] = 'vadeli verisi yok'
KODLANMADI['d-kartlar#2257.2'] = 'saat penceresi'
KODLANMADI['d-kartlar#2267.1'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2268.2'] = 'saat penceresi'
KODLANMADI['d-kartlar#2271.0'] = 'filtre: giriş yok (yalnız MA periyot eşlemesi)'
KODLANMADI['d-kartlar#2272.0'] = 'filtre: giriş yok (yalnız çıkış kuralı)'
KODLANMADI['d-kartlar#2278.2'] = 'vadeli verisi yok'
KODLANMADI['d-kartlar#2281.7'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2288.4'] = 'filtre: giriş yok (yalnız açık pozisyon koruma tetikleyicisi)'
KODLANMADI['d-kartlar#2289.2'] = 'saat penceresi'
KODLANMADI['d-kartlar#2299.4'] = 'filtre: giriş yok (piramitleme/boyut)'
KODLANMADI['d-kartlar#2299.6'] = 'filtre: giriş yok (işlem hızı ön filtresi)'
KODLANMADI['d-kartlar#2303.2'] = 'filtre: giriş yok (pozisyon boyutlandırma)'
KODLANMADI['d-kartlar#2303.3'] = 'filtre: giriş yok (çıkış karşılaştırması)'
KODLANMADI['d-kartlar#2310.3'] = 'filtre: giriş yok (inside day filtresi)'
KODLANMADI['d-kartlar#2310.6'] = 'saat penceresi'
KODLANMADI['d-kartlar#2319.3'] = 'saat penceresi'
KODLANMADI['d-kartlar#2322.0'] = 'saat penceresi'
KODLANMADI['d-kartlar#2333.0'] = 'filtre: giriş yok (aktivite filtresi)'
KODLANMADI['d-kartlar#2340.0'] = 'filtre: giriş yok (Ichimoku yön filtresi)'
KODLANMADI['d-kartlar#2341.3'] = 'filtre: giriş yok (çoklu zaman dilimi yön filtresi)'
KODLANMADI['d-kartlar#2347.2'] = 'saat penceresi'
KODLANMADI['d-kartlar#2350.0'] = 'saat penceresi'
KODLANMADI['d-kartlar#2350.3'] = 'saat penceresi'
KODLANMADI['d-kartlar#2351.0'] = 'vadeli verisi yok'
KODLANMADI['d-kartlar#2360.2'] = 'saat penceresi'
KODLANMADI['d-kartlar#2360.3'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2375.3'] = 'filtre: giriş yok (onay koşulu karşılaştırması)'
KODLANMADI['d-kartlar#2381.1'] = 'filtre: giriş yok (kademeli boyut)'
KODLANMADI['d-kartlar#2382.6'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2388.2'] = 'filtre: giriş yok (risk boyutlandırma)'
KODLANMADI['d-kartlar#2390.4'] = 'saat penceresi'
KODLANMADI['d-kartlar#2392.1'] = 'saat penceresi'
KODLANMADI['d-kartlar#2396.2'] = 'filtre: giriş yok (hacim filtresi)'
KODLANMADI['d-kartlar#2396.4'] = 'saat penceresi'
KODLANMADI['d-kartlar#2397.4'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2398.0'] = 'filtre: giriş yok (yeni giriş engeli)'
KODLANMADI['d-kartlar#2401.4'] = 'vadeli verisi yok'
KODLANMADI['d-kartlar#2403.1'] = 'filtre: giriş yok (aday sinyal onayı, aday tanımsız)'
KODLANMADI['d-kartlar#2409.2'] = 'filtre: giriş yok (yalnız çıkış kuralları)'
KODLANMADI['d-kartlar#2409.5'] = "mekanikleştirilemiyor: 'yukarıda tanımlanan formasyonlar' kartta yok, giriş koşulu yok"
KODLANMADI['d-kartlar#2421.2'] = 'filtre: giriş yok (aday sıralama/seçim)'
KODLANMADI['d-kartlar#2421.5'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2426.5'] = 'filtre: giriş yok (üst TF yön filtresi, seviye dönüşü tanımsız)'
KODLANMADI['d-kartlar#2428.0'] = 'filtre: giriş yok (MACD rejim filtresi)'
KODLANMADI['d-kartlar#2433.4'] = 'saat penceresi'
KODLANMADI['d-kartlar#2438.2'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2444.2'] = 'saat penceresi'
KODLANMADI['d-kartlar#2454.0'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2454.1'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2454.2'] = 'saat penceresi'
KODLANMADI['d-kartlar#2457.5'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2457.6'] = 'saat penceresi'
KODLANMADI['d-kartlar#2459.2'] = 'vadeli verisi yok'
KODLANMADI['d-kartlar#2462.3'] = 'filtre: giriş yok (MA trend filtresi)'
KODLANMADI['d-kartlar#2463.3'] = 'filtre: giriş yok (üst TF yön filtresi, formasyon tanımsız)'
KODLANMADI['d-kartlar#2467.3'] = 'saat penceresi'
KODLANMADI['d-kartlar#2470.2'] = 'vadeli verisi yok'
KODLANMADI['d-kartlar#2472.6'] = 'saat penceresi'
KODLANMADI['d-kartlar#2475.0'] = 'saat penceresi'
KODLANMADI['d-kartlar#2477.0'] = 'saat penceresi'
KODLANMADI['d-kartlar#2479.0'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2479.3'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2479.5'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2485.2'] = 'filtre: giriş yok (işlem sıklığı sınırı)'
KODLANMADI['d-kartlar#2486.3'] = 'saat penceresi'
KODLANMADI['d-kartlar#2490.0'] = 'saat penceresi'
KODLANMADI['d-kartlar#2498.1'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2501.0'] = 'filtre: giriş yok (çelişki kapısı)'
KODLANMADI['d-kartlar#2501.3'] = 'filtre: giriş yok (yalnız stop/hedef yerleşimi)'
KODLANMADI['d-kartlar#2501.4'] = 'saat penceresi'
KODLANMADI['d-kartlar#2502.5'] = 'saat penceresi'
KODLANMADI['d-kartlar#2504.0'] = 'filtre: giriş yok (piramitleme)'
KODLANMADI['d-kartlar#2504.1'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2504.3'] = 'filtre: giriş yok (nakit modu filtresi)'
KODLANMADI['d-kartlar#2507.1'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2508.0'] = 'saat penceresi'
KODLANMADI['d-kartlar#2508.1'] = 'saat penceresi'
KODLANMADI['d-kartlar#2509.6'] = 'saat penceresi'
KODLANMADI['d-kartlar#2511.3'] = 'saat penceresi'
KODLANMADI['d-kartlar#2512.1'] = 'filtre: giriş yok (hacim filtresi)'
KODLANMADI['d-kartlar#2514.4'] = 'saat penceresi'
KODLANMADI['d-kartlar#2516.1'] = 'filtre: giriş yok (trend sürekliliği ağırlık filtresi)'
KODLANMADI['d-kartlar#2524.3'] = 'çoklu varlık'
KODLANMADI['d-kartlar#2528.4'] = 'filtre: giriş yok (stop yerleşimi/boyut)'
KODLANMADI['d-kartlar#2534.2'] = 'filtre: giriş yok (izleyen stop)'
KODLANMADI['d-kartlar#2541.0'] = 'saat penceresi'
KODLANMADI['d-kartlar#2541.1'] = 'saat penceresi'
KODLANMADI['d-kartlar#2542.3'] = 'vadeli verisi yok'
KODLANMADI['d-kartlar#2542.7'] = 'saat penceresi'
KODLANMADI['d-kartlar#2546.0'] = 'filtre: giriş yok (rejim etiketi; eşikler/ giriş yok)'
KODLANMADI['ml-kartlar#1.0'] = 'vadeli verisi yok'
KODLANMADI['ml-kartlar#2.0'] = 'saat penceresi'
KODLANMADI['ml-kartlar#2.2'] = 'saat penceresi'
KODLANMADI['ml-kartlar#3.1'] = 'mekanikleştirilemiyor: rejime göre açılacak kırılım/geri çekilme stratejilerinin giriş koşulu kartta yok'
KODLANMADI['ml-kartlar#4.2'] = 'saat penceresi'
KODLANMADI['ml-kartlar#5.4'] = 'saat penceresi'
KODLANMADI['ml-kartlar#8.0'] = 'filtre: giriş yok (çıkış karşılaştırması)'
KODLANMADI['ml-kartlar#8.1'] = 'çoklu varlık'
KODLANMADI['ml-kartlar#8.3'] = 'filtre: giriş yok (yalnız çıkış kuralı)'
KODLANMADI['ml-kartlar#8.5'] = 'filtre: giriş yok (trend filtresi)'
KODLANMADI['ml-kartlar#11.1'] = 'çoklu varlık'
KODLANMADI['ml-kartlar#12.7'] = 'çoklu varlık'
KODLANMADI['ml-kartlar#24.4'] = 'saat penceresi'
KODLANMADI['ml-kartlar#27.3'] = 'saat penceresi'
KODLANMADI['ml-kartlar#30.4'] = 'mekanikleştirilemiyor: 1 dakikalık MACD (alt zaman dilimi verisi) gerekir, yalnız tek zaman dilimi var'
KODLANMADI['ml-kartlar#31.0'] = 'filtre: giriş yok (çıkış karşılaştırması, formasyon tanımsız)'
KODLANMADI['ml-kartlar#31.2'] = 'filtre: giriş yok (trend filtresi)'
KODLANMADI['ml-kartlar#35.1'] = 'mekanikleştirilemiyor: formasyon kartta tanımsız, giriş koşulu yok'
KODLANMADI['ml-kartlar#36.1'] = 'çoklu varlık'
KODLANMADI['ml-kartlar#40.2'] = 'filtre: giriş yok (yalnız ATR çıkış/stop)'
KODLANMADI['ml-kartlar#40.3'] = 'saat penceresi'
KODLANMADI['ml-kartlar#42.2'] = 'filtre: giriş yok (DCA/boyut)'

# kısa zaman dilimi notu
for _k in ['d-kartlar#2205.4', 'd-kartlar#2205.5', 'd-kartlar#2217.3', 'd-kartlar#2222.3', 'd-kartlar#2226.6', 'd-kartlar#2235.0', 'd-kartlar#2240.1', 'd-kartlar#2240.3', 'd-kartlar#2271.4', 'd-kartlar#2310.0', 'd-kartlar#2310.1', 'd-kartlar#2310.2', 'd-kartlar#2319.0', 'd-kartlar#2369.5', 'd-kartlar#2396.0', 'd-kartlar#2410.3', 'd-kartlar#2423.0', 'd-kartlar#2428.5', 'd-kartlar#2433.6', 'd-kartlar#2435.5', 'd-kartlar#2443.4', 'd-kartlar#2452.2', 'd-kartlar#2507.3', 'd-kartlar#2507.6', 'd-kartlar#2512.0', 'd-kartlar#2513.3', 'd-kartlar#2514.0', 'd-kartlar#2514.3', 'd-kartlar#2524.4', 'd-kartlar#2525.1', 'd-kartlar#2531.5', 'd-kartlar#2541.3', 'ml-kartlar#2.4', 'ml-kartlar#4.0', 'ml-kartlar#4.1', 'ml-kartlar#4.3', 'ml-kartlar#6.5', 'ml-kartlar#21.0', 'ml-kartlar#24.0', 'ml-kartlar#24.1', 'ml-kartlar#25.1', 'ml-kartlar#26.2', 'ml-kartlar#32.2', 'ml-kartlar#35.5', 'ml-kartlar#42.3', 'ml-kartlar#43.0']:
    if 'kısa zaman dilimi' not in NOT.get(_k, ''):
        NOT[_k] = (NOT.get(_k, '') + '; kart kısa zaman dilimi').strip('; ')
