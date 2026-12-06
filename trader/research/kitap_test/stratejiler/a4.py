"""A_4 kartları (d-kartlar#...) -> strateji kodu. Kuralları yalnız kart metninden; eksik parametre VARSAYILAN'dan (NOT'ta belirtilir)."""
from ortak import *
STRATEJILER, KODLANMADI, NOT = {}, {}, {}
P = "d-kartlar#"


def kayit(kid, nt=None):
    def d(f):
        STRATEJILER[P + kid] = f
        if nt: NOT[P + kid] = nt
        return f
    return d


# ---------------- yardımcılar (yalnız geçmiş/şimdiki bar) ----------------
def _dus_egilim(c, n):      # önceki barda: n bar öncesine göre aşağı
    return c.shift(1) < c.shift(1 + n)

def _yuk_egilim(c, n):
    return c.shift(1) > c.shift(1 + n)

def _ilk(b):                # koşulun ilk doğru olduğu bar
    b = b.fillna(False).astype(bool)
    return b & ~b.shift(1, fill_value=False)

def _ha(df):
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    hc = (o + h + l + c) / 4; ho = np.empty(len(df)); ho[0] = (o[0] + c[0]) / 2
    for i in range(1, len(df)): ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    hh = np.maximum.reduce([h, ho, hc]); hl = np.minimum.reduce([l, ho, hc])
    return pd.DataFrame({"open": ho, "high": hh, "low": hl, "close": hc}, index=df.index)

def _ana_yuksek_dusuk(df):  # son iç-bar-olmayan ("ana") barın high/low değeri (ffill, geçmiş)
    ic = ic_mum(df)
    return df.high.where(~ic).ffill(), df.low.where(~ic).ffill()

def _cmf(df, n):
    rng = (df.high - df.low).replace(0, np.nan)
    mfv = ((df.close - df.low) - (df.high - df.close)) / rng * df.volume
    return mfv.rolling(n).sum() / df.volume.rolling(n).sum()

def _yavas_sto(df, k=5, d=3, yum=3):
    ham, _ = stoch(df, k, d); kk = ham.rolling(yum).mean(); return kk, kk.rolling(d).mean()

def _n_bar_sonra(giris, n):  # girişten n bar sonra çıkış sinyali (stop yoksa), çıkıştan sonra yeni giriş
    g = giris.fillna(False).to_numpy(bool); out = np.zeros(len(g), bool); i = 0; N = len(g)
    while i < N:
        if g[i]:
            j = i + n
            if j >= N: break
            out[j] = True; i = j
        else: i += 1
    return pd.Series(out, index=giris.index)

def _basarisizlik(v, esik):  # v: 0-100 (tepe tarafı), başarısızlık salınımı kırılımı
    out = np.zeros(len(v), bool); faz = 0; dip = np.nan
    for i in range(len(v)):
        x = v[i]
        if np.isnan(x): continue
        if x > esik: faz = 1; continue
        if faz == 1: faz = 2; dip = x; continue
        if faz == 2:
            if x > v[i - 1]: faz = 3
            else: dip = min(dip, x)
        elif faz == 3 and x < dip: out[i] = True; faz = 0
    return out

def _aylik_pals(df, f):
    """Aylık kapanış serisinde f(aylik_close)->(bool_a,bool_b) ; sinyal ay bittikten SONRAki ilk barda (1 gün gecikmeli) darbe."""
    m = df.close.resample("ME").last().dropna()
    sonuc = f(m); av = (m.index + pd.Timedelta(days=1)); pos = df.index.searchsorted(av)
    cikti = []
    for s in sonuc:
        a = np.zeros(len(df), bool)
        for p, v in zip(pos, s.to_numpy(bool)):
            if v and p < len(df): a[p] = True
        cikti.append(pd.Series(a, index=df.index))
    return cikti

def _hafta_onceki(df, seri, fn):  # önceki (tamamlanmış) haftanın fn(seri) değeri (ISO hafta, W-SUN)
    anahtar = df.index.tz_localize(None).to_period("W-SUN")
    g = seri.groupby(anahtar).agg(fn); onceki = g.shift(1)
    return pd.Series(onceki.reindex(anahtar).to_numpy(), index=df.index)


# ---------------- strateji fonksiyonları ----------------
@kayit("177.0", "kart long; çıkış/stop belirtilmemiş: motor varsayılanı (2xATR stop, ters sinyalde çık)")
def s_177_0(df):
    a, b = sma(df.close, 50), sma(df.close, 200)
    return {"long_giris": yukari_kesti(a, b) & (df.close > a)}


@kayit("184.1", "kartta olmayan: aşırı satım = RSI(rsi_n=14)<rsi_alt=30 (önceki barda), toparlanma mumu = yeşil mum (close>open) ve close>önceki close; 'haber/sert düşüş' ölçülemez, yalnız aşırı satım koşulu")
def s_184_1(df):
    r = rsi(df.close, V["rsi_n"])
    return {"long_giris": (r.shift(1) < V["rsi_alt"]) & (df.close > df.open) & (df.close > df.close.shift(1))}


@kayit("186.0", "kartta olmayan: 200 işlem günü sonra kapat -> long_cikis zaman çıkışıyla (stop varsayılan 2xATR olduğundan erken çıkabilir); kart 1d endeks")
def s_186_0(df):
    g = (df.close / df.close.shift(5) - 1) < -0.10
    return {"long_giris": g, "long_cikis": _n_bar_sonra(g, 200)}


@kayit("193.0", "kartta olmayan: SMA, kısa=ma_kisa 20, uzun=ma_uzun 50 (kart periyot vermiyor)")
def s_193_0(df):
    a, b = sma(df.close, V["ma_kisa"]), sma(df.close, V["ma_uzun"])
    return {"long_giris": yukari_kesti(a, b), "short_giris": asagi_kesti(a, b)}


@kayit("193.1", "kartta olmayan: MA=SMA(ma_kisa 20), bant yüzdesi yuzde_esik 0.01; sabit yüzde bant (oynaklıkla ayarlama uygulanmadı)")
def s_193_1(df):
    m = sma(df.close, V["ma_kisa"]); y = V["yuzde_esik"]
    return {"long_giris": yukari_kesti(df.close, m * (1 + y)), "short_giris": asagi_kesti(df.close, m * (1 - y))}


@kayit("194.1", "kartta olmayan: stop 'karşı uç' yerine motor varsayılanı 2xATR; iç bar hemen önceki bar (mother = son iç-bar-olmayan bar)")
def s_194_1(df):
    mh, ml = _ana_yuksek_dusuk(df); ic = ic_mum(df).shift(1, fill_value=False)
    return {"long_giris": ic & (df.close > mh.shift(1)), "short_giris": ic & (df.close < ml.shift(1))}


@kayit("194.3", "kartta olmayan: trend = EMA(ma_kisa 20) eğimi (ema>ema.shift(1)); stop motor varsayılanı 2xATR")
def s_194_3(df):
    e = ema(df.close, V["ma_kisa"]); mh, ml = _ana_yuksek_dusuk(df); ic = ic_mum(df).shift(1, fill_value=False)
    return {"long_giris": ic & (e.shift(1) > e.shift(2)) & (df.close > mh.shift(1)),
            "short_giris": ic & (e.shift(1) < e.shift(2)) & (df.close < ml.shift(1))}


@kayit("200.5", "kartta olmayan: üç ortalama SMA ma_kisa 20/ma_uzun 50/ma_cok_uzun 200; 'açık ayrışma' = sıralı ve (kısa-çok uzun) farkı artıyor; çıkış: sıralama bozulunca; kart 4sa-1gün")
def s_200_5(df):
    a, b, c = sma(df.close, V["ma_kisa"]), sma(df.close, V["ma_uzun"]), sma(df.close, V["ma_cok_uzun"])
    ac = (a - c)
    up = (a > b) & (b > c) & (ac > ac.shift(1)); dn = (a < b) & (b < c) & (ac < ac.shift(1))
    return {"long_giris": _ilk(up), "short_giris": _ilk(dn),
            "long_cikis": ~((a > b) & (b > c)), "short_cikis": ~((a < b) & (b < c))}


@kayit("201.7", "kart kısa zaman dilimi; kartta olmayan: SMA ma_kisa 20/ma_uzun 50 (kart periyot vermiyor)")
def s_201_7(df):
    a, b = sma(df.close, V["ma_kisa"]), sma(df.close, V["ma_uzun"])
    return {"long_giris": yukari_kesti(a, b), "short_giris": asagi_kesti(a, b)}


@kayit("211.2", "kartta olmayan: RSI periyodu rsi_n 14 (AYLIK kapanışlar, 'ME' yeniden örnekleme, ay bitince 1 gün gecikmeli); yalnız long: RSI 30 altından çıkınca al, 70 üstünden çıkınca (aşağı kesince) long_cikis")
def s_211_2(df):
    al, sat = _aylik_pals(df, lambda m: (yukari_kesti(rsi(m, V["rsi_n"]), 30), asagi_kesti(rsi(m, V["rsi_n"]), 70)))
    return {"long_giris": al, "long_cikis": sat}


@kayit("211.4", "kartta olmayan: osilatör RSI(rsi_n 14), bölge rsi_alt 30/rsi_ust 70; giriş bölgeden geri çıkınca")
def s_211_4(df):
    r = rsi(df.close, V["rsi_n"])
    return {"long_giris": yukari_kesti(r, V["rsi_alt"]), "short_giris": asagi_kesti(r, V["rsi_ust"])}


@kayit("213.1", "kartta olmayan: RSI periyodu rsi_n 14; yutan mum ortak.boga_yutan/ayi_yutan; RSI yutan mumun barında")
def s_213_1(df):
    r = rsi(df.close, V["rsi_n"])
    return {"long_giris": boga_yutan(df) & (r < 30), "short_giris": ayi_yutan(df) & (r > 70)}


@kayit("213.4", "kartta olmayan: RSI periyodu 14, stokastik sto_k 14/sto_d 3, %K 'yukarı kesiyor' = %K, %D'yi yukarı keser; boğa/ayı dönüş formasyonu = yutan mum veya çekiç/kayan yıldız (ortak tanımlar); aşırı bölge RSI 30/70 ve %K sto_alt 20/sto_ust 80")
def s_213_4(df):
    r = rsi(df.close, V["rsi_n"]); k, d = stoch(df, V["sto_k"], V["sto_d"])
    return {"long_giris": (r < 30) & (k < V["sto_alt"]) & yukari_kesti(k, d) & (boga_yutan(df) | cekic(df)),
            "short_giris": (r > 70) & (k > V["sto_ust"]) & asagi_kesti(k, d) & (ayi_yutan(df) | kayan_yildiz(df))}


@kayit("222.3", "kart kısa zaman dilimi; kartta 'RSI(9 veya 10)': 9 seçildi; kartta olmayan: bölge 30/70, giriş bölgeden dönüşte")
def s_222_3(df):
    r = rsi(df.close, 9)
    return {"long_giris": yukari_kesti(r, V["rsi_alt"]), "short_giris": asagi_kesti(r, V["rsi_ust"])}


@kayit("223.1", "kartta olmayan: CPR standart tanım P=(H+L+C)/3, BC=(H+L)/2, TC=2P-BC, önceki barın OHLC'sinden (1d); bugünkü CPR dünkünün tamamen üstünde->long, altında->short; içeride/kesişen nötr; tutma süresi motor varsayılanı")
def s_223_1(df):
    p = (df.high + df.low + df.close) / 3; bc = (df.high + df.low) / 2; tc = 2 * p - bc
    ust, alt = pd.concat([tc, bc], axis=1).max(axis=1), pd.concat([tc, bc], axis=1).min(axis=1)
    # bugünün CPR'si = önceki bar OHLC'si (shift 1); dünkü = shift 2
    return {"long_giris": _ilk(alt.shift(1) > ust.shift(2)), "short_giris": _ilk(ust.shift(1) < alt.shift(2))}


@kayit("234.1", "kartta olmayan: 'ardışık yükseliş' = en az 2 ardışık yükselen kapanış; hacim >= 2 x SMA(hacim, hacim_n 20) (kart 2 kat, 20 gün); yalnız short")
def s_234_1(df):
    c = df.close
    return {"short_giris": (c > c.shift(1)) & (c.shift(1) > c.shift(2)) & (df.volume >= 2 * sma(df.volume, V["hacim_n"]))}


@kayit("235.1", "kartta olmayan: trend = ortak.trend_yonu (standart); geri çekilme = ters renkli bir önceki mum (yutan mum zaten yutulan ters renkli mum); giriş yutan mum kapanışında")
def s_235_1(df):
    t = trend_yonu(df).shift(1)
    return {"long_giris": boga_yutan(df) & (t > 0), "short_giris": ayi_yutan(df) & (t < 0)}


@kayit("235.3", "kart: gövde > %90 aralık, 20 mum kırılımı (kanal_n 20 donchian, önceki 20 bar hariç)")
def s_235_3(df):
    ust, alt = donchian(df, 20); g = govde(df) > 0.9 * (df.high - df.low)
    return {"long_giris": g & (df.close > df.open) & (df.close > ust), "short_giris": g & (df.close < df.open) & (df.close < alt)}


@kayit("242.0", "kartta olmayan: N=n_bar 20, ATR katı=atr_kat 2.0; tek yönlü = N bar içi tepe-dip farkı >= k*ATR ve tepe dipten sonra (yukarı hareket); %50 geri çekilme seviyesine bar içi temas + seviyenin üstünde kapanış + reddetme mumu (çekiç veya boğa yutan; ayı için kayan yıldız/ayı yutan); limit emir yerine bar kapanışı; hedef/stop motor varsayılanı")
def s_242_0(df):
    n = V["n_bar"]; k = V["atr_kat"]; a = atr(df, V["atr_n"])
    hh, ll = df.high.rolling(n).max().shift(1), df.low.rolling(n).min().shift(1)
    ah = df.high.rolling(n).apply(np.argmax, raw=True).shift(1); al = df.low.rolling(n).apply(np.argmin, raw=True).shift(1)
    rng = hh - ll; buyuk = rng >= k * a.shift(1)
    yuk = buyuk & (ah > al); dus = buyuk & (ah < al)
    lv = hh - 0.5 * rng; sv = ll + 0.5 * rng
    return {"long_giris": yuk & (df.low <= lv) & (df.close > lv) & (cekic(df) | boga_yutan(df)),
            "short_giris": dus & (df.high >= sv) & (df.close < sv) & (kayan_yildiz(df) | ayi_yutan(df))}


@kayit("243.0", "kart kısa zaman dilimi; kartta olmayan: zarar eşiği verilmediği için motor varsayılanı 2xATR stop; ters sinyalde çık+çevir (motor varsayılanı)")
def s_243_0(df):
    c = df.close
    return {"long_giris": c > c.shift(1), "short_giris": c < c.shift(1)}


@kayit("247.0", "kart kısa zaman dilimi; kartta olmayan: HA open=(önceki HA open+HA close)/2; 'ardışık düşük gölgeler' = HA low > önceki HA low (long), HA high < önceki HA high (short)")
def s_247_0(df):
    h = _ha(df); yes = h.close > h.open; kir = h.close < h.open
    return {"long_giris": yes & kir.shift(1, fill_value=False) & (h.low > h.low.shift(1)),
            "short_giris": kir & yes.shift(1, fill_value=False) & (h.high < h.high.shift(1))}


@kayit("265.0", "kart kısa zaman dilimi; kartta olmayan: doji/küçük gövde = HA mumu gövdesi <= 0.1 x aralık (ortak.doji oran 0.1); 'ardışık' trend = doji öncesi en az 2 ardışık HA mumu")
def s_265_0(df):
    h = _ha(df); yes = h.close > h.open; kir = h.close < h.open; dj = doji(h)
    return {"short_giris": kir & dj.shift(1, fill_value=False) & yes.shift(2, fill_value=False) & yes.shift(3, fill_value=False),
            "long_giris": yes & dj.shift(1, fill_value=False) & kir.shift(2, fill_value=False) & kir.shift(3, fill_value=False)}


@kayit("266.4", "kartta olmayan: yusufçuk doji = doji (gövde<=0.1 aralık) ve üst gölge <= 0.1 aralık; Bollinger bb_n 20, bb_k 2.0; stokastik sto_k 14 %K < sto_alt 20; yalnız long")
def s_266_4(df):
    alt, _, _ = bollinger(df.close, V["bb_n"], V["bb_k"]); k, _ = stoch(df, V["sto_k"], V["sto_d"])
    yusufcuk = doji(df) & ((df.high - df[["open", "close"]].max(axis=1)) <= 0.1 * (df.high - df.low))
    return {"long_giris": yusufcuk & ((df.low <= alt) | (k < V["sto_alt"]))}


@kayit("270.0", "kartta olmayan: bekleyen stop emir yerine bar kapanışı: close > önceki high -> long, close < önceki low -> short; çıkış motor varsayılanı")
def s_270_0(df):
    return {"long_giris": df.close > df.high.shift(1), "short_giris": df.close < df.low.shift(1)}


@kayit("279.0", "kartta olmayan: N=n_bar 20, ATR katı atr_kat 2.0 (kart 'örn. k katı'); sert düşüş = close.shift(N)-close > k*ATR, ilk bar; yalnız long (tepki); çıkış motor varsayılanı")
def s_279_0(df):
    n = V["n_bar"]; a = atr(df, V["atr_n"])
    return {"long_giris": _ilk((df.close.shift(n) - df.close) > V["atr_kat"] * a)}


@kayit("345.0", "kartta olmayan: 'düşüş trendi' = ortak.trend_yonu(önceki bar)<0; yalnız yükseliş yutan (long)")
def s_345_0(df):
    return {"long_giris": boga_yutan(df) & (trend_yonu(df).shift(1) < 0)}


@kayit("345.1", "kartta olmayan: delici (long)/kara bulut (short) = ilk mum ters renk, ikinci mum kapanışı ilk mum gövdesine nüfuz eder; nüfuz oranı >= %50 ve < %100 (>=%100 yutan, ayrı kategori, alınmaz)")
def s_345_1(df):
    o1, c1 = df.open.shift(1), df.close.shift(1)
    pen_l = (df.close - c1) / (o1 - c1).replace(0, np.nan)
    pen_s = (c1 - df.close) / (c1 - o1).replace(0, np.nan)
    return {"long_giris": (c1 < o1) & (df.close > df.open) & (pen_l >= 0.5) & (pen_l < 1.0),
            "short_giris": (c1 > o1) & (df.close < df.open) & (pen_s >= 0.5) & (pen_s < 1.0)}


@kayit("367.3", "kartta olmayan: Keltner/Bollinger seçeneğinden Bollinger bb_n 20 bb_k 2.0; stokastik sto_k 14 sto_d 3, bölge 20/80; bant dışı = bu veya önceki barda kapanış banda dışında; hedef orta çizgi (close orta çizgiye ulaşınca çıkış)")
def s_367_3(df):
    alt, mid, ust = bollinger(df.close, V["bb_n"], V["bb_k"]); k, _ = stoch(df, V["sto_k"], V["sto_d"])
    dl = (df.close < alt) | (df.close.shift(1) < alt.shift(1)); ds = (df.close > ust) | (df.close.shift(1) > ust.shift(1))
    return {"long_giris": dl & yukari_kesti(k, V["sto_alt"]), "short_giris": ds & asagi_kesti(k, V["sto_ust"]),
            "long_cikis": df.close >= mid, "short_cikis": df.close <= mid}


@kayit("374.0", "kart: MACD(12,26,9) ve MACD(30,60,30); 'yön değişimi' = MACD'nin sinyal çizgisini kesmesi; uzun MACD yönü = MACD>sinyal (long) / < (short); uyuşmazlıkta giriş yok")
def s_374_0(df):
    m1, s1, _ = macd(df.close, 12, 26, 9); m2, s2, _ = macd(df.close, 30, 60, 30)
    return {"long_giris": yukari_kesti(m1, s1) & (m2 > s2), "short_giris": asagi_kesti(m1, s1) & (m2 < s2)}


@kayit("374.1", "kart: EMA(6)/EMA(23) kesişimi; ikinci onay: kapanış iki EMA'nın da aynı tarafında")
def s_374_1(df):
    a, b = ema(df.close, 6), ema(df.close, 23)
    return {"long_giris": yukari_kesti(a, b) & (df.close > a) & (df.close > b),
            "short_giris": asagi_kesti(a, b) & (df.close < a) & (df.close < b)}


@kayit("374.2", "kart kısa zaman dilimi; kartta olmayan: Stokastik(5,3,3)=yavaş (%K = ham5'in 3'lük SMA'sı, %D = %K'nın 3'lük SMA'sı); trend = ortak.trend_yonu; kart yalnız yükseliş trendi örneği: yalnız long; geri çekilme = %K < %D iken önceki bar")
def s_374_2(df):
    k, d = _yavas_sto(df, 5, 3, 3)
    return {"long_giris": yukari_kesti(k, d) & (trend_yonu(df) > 0)}


@kayit("395.2", "kartta olmayan: RSI periyodu rsi_n 14, bölge 70/30; başarısızlık salınımı = bölgeye girip çıktıktan sonra bölgeye dönmeden, çekilme dibini (RSI) kırması; kart 1S/4S; tersi long için")
def s_395_2(df):
    r = rsi(df.close, V["rsi_n"]).to_numpy(float)
    return {"short_giris": pd.Series(_basarisizlik(r, V["rsi_ust"]), index=df.index),
            "long_giris": pd.Series(_basarisizlik(100 - r, 100 - V["rsi_alt"]), index=df.index)}


@kayit("404.4", "kart: ardışık en az iki iç bar; sınır = sıkışmanın ana (mother) barı high/low; kırılım bar kapanışıyla (bekleyen emir yerine); stop karşı sınır yerine motor varsayılanı 2xATR")
def s_404_4(df):
    mh, ml = _ana_yuksek_dusuk(df); ic = ic_mum(df); iki = ic.shift(1, fill_value=False) & ic.shift(2, fill_value=False)
    return {"long_giris": iki & (df.close > mh.shift(1)), "short_giris": iki & (df.close < ml.shift(1))}


@kayit("432.0", "kartta olmayan: boşluk = boğa: low[t] > high[t-2]; ayı: high[t] < low[t-2]; geri dönüş+tepki = bar boşluğa girer (low<=üst / high>=alt), mum yönünde kapanır (yeşil/kırmızı) ve boşluğun öbür ucunu geçmeden; alt/üst ucu kapanışla bozulursa bölge iptal; yön boşluğun yönünde; limit yerine bar kapanışı")
def s_432_0(df):
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close")); N = len(df)
    lg = np.zeros(N, bool); sg = np.zeros(N, bool); bz = None; sz = None
    for i in range(2, N):
        if bz is not None:
            top, bot = bz
            if c[i] < bot: bz = None
            elif l[i] <= top and c[i] > o[i]: lg[i] = True; bz = None
        if sz is not None:
            top, bot = sz
            if c[i] > top: sz = None
            elif h[i] >= bot and c[i] < o[i]: sg[i] = True; sz = None
        if l[i] > h[i - 2]: bz = (l[i], h[i - 2])
        if h[i] < l[i - 2]: sz = (l[i - 2], h[i])
    return {"long_giris": pd.Series(lg, index=df.index), "short_giris": pd.Series(sg, index=df.index)}


@kayit("441.2", "kart: alt gölge >= 2 x gövde, üst gölge küçük = ortak.cekic(oran 2); kartta olmayan: 'düşüş eğilimi' = ortak.trend_yonu(önceki bar)<0; kısmi kâr (2R/3R) ve başabaş stop motorda yok: kodlanmadı, motor varsayılan stop/çıkış; yalnız long")
def s_441_2(df):
    return {"long_giris": cekic(df, 2.0) & (trend_yonu(df).shift(1) < 0)}


@kayit("447.0", "kart: gövde <= 1/10 aralık (doji oran 0.1); 'iki yönde uzun fitil' eşiği kartta yok: uygulanmadı; bekleyen stop emir yerine ertesi bar kapanış kırılımı (doji barı high/low); karşı emir iptali motorun tek pozisyonu; kâr hedefi motor varsayılanı")
def s_447_0(df):
    dj = doji(df, 0.1).shift(1, fill_value=False)
    return {"long_giris": dj & (df.close > df.high.shift(1)), "short_giris": dj & (df.close < df.low.shift(1))}


@kayit("459.1", "kartta olmayan: EMA periyodu ma_kisa 20, ATR katı atr_kat 2.0 (ATR atr_n 14), 'hacim düşer' = hacim < SMA(hacim, hacim_n 20); ortalamaya dönüş yönünde; ilk bar; kart 1h")
def s_459_1(df):
    e = ema(df.close, V["ma_kisa"]); a = atr(df, V["atr_n"]); vd = df.volume < sma(df.volume, V["hacim_n"]); k = V["atr_kat"]
    return {"long_giris": _ilk((df.close < e - k * a) & vd), "short_giris": _ilk((df.close > e + k * a) & vd)}


@kayit("460.0", "kart: CMF(20), +0.05/-0.05 eşik; CMF standart formül (CLV x hacim toplamı / hacim toplamı); long: CMF +0.05'i yukarı geçince, short: -0.05'in altına inince")
def s_460_0(df):
    c = _cmf(df, 20)
    return {"long_giris": yukari_kesti(c, 0.05), "short_giris": asagi_kesti(c, -0.05)}


@kayit("460.6", "kartta olmayan: CMF periyodu hacim_n 20 (kart yalnız 'CMF'); RSI(14) kartta; CMF sıfırı geçince ve RSI>50 (long) / sıfırın altına inince ve RSI<50 (short) aynı barda")
def s_460_6(df):
    c = _cmf(df, V["hacim_n"]); r = rsi(df.close, 14)
    return {"long_giris": yukari_kesti(c, 0) & (r > 50), "short_giris": asagi_kesti(c, 0) & (r < 50)}


@kayit("468.3", "kart kısa zaman dilimi; kart: RSI(14) 70/30, 30 altına inince long, 70 üstüne çıkınca short (bölgeye girişte)")
def s_468_3(df):
    r = rsi(df.close, 14)
    return {"long_giris": asagi_kesti(r, 30), "short_giris": yukari_kesti(r, 70)}


@kayit("478.4", "kart kısa zaman dilimi; kart: EMA(5) aşağı kırılıp tekrar üstüne dönünce long (close, EMA5'i yukarı keser); yalnız long")
def s_478_4(df):
    return {"long_giris": yukari_kesti(df.close, ema(df.close, 5))}


@kayit("480.2", "kart kısa zaman dilimi; kart: MA(10) ve ±1 std bant (SMA, rolling std); trend = MA eğimi (bant eğimi); long: yükselen eğimde bar low alt banda değince; short: düşen eğimde bar high üst banda değince; çıkış: orta banda ulaşınca veya eğim bozulunca; 1h trend filtresi uygulanmadı")
def s_480_2(df):
    alt, mid, ust = bollinger(df.close, 10, 1.0); up = mid > mid.shift(1); dn = mid < mid.shift(1)
    return {"long_giris": up & (df.low <= alt), "short_giris": dn & (df.high >= ust),
            "long_cikis": (df.close >= mid) | ~up, "short_cikis": (df.close <= mid) | ~dn}


@kayit("480.4", "kart kısa zaman dilimi; kartta olmayan: trend = ortak.trend_yonu; yutulma mumu sonrası barda, yutulma mumunun high/low değeri kapanışla aşılınca giriş (stop-emir yerine kapanış); stop/hedef motor varsayılanı")
def s_480_4(df):
    t = trend_yonu(df).shift(1); hb = boga_yutan(df).shift(1, fill_value=False); ab = ayi_yutan(df).shift(1, fill_value=False)
    return {"long_giris": hb & (t > 0) & (df.close > df.high.shift(1)),
            "short_giris": ab & (t < 0) & (df.close < df.low.shift(1))}


@kayit("505.0", "kartta olmayan: ortalama SMA/standart sapma = Bollinger bb_n 20 bb_k 2.0; giriş bandı dışına ilk kapanışta; çıkış orta çizgi (ortalama)")
def s_505_0(df):
    alt, mid, ust = bollinger(df.close, V["bb_n"], V["bb_k"])
    return {"long_giris": asagi_kesti(df.close, alt), "short_giris": yukari_kesti(df.close, ust),
            "long_cikis": df.close >= mid, "short_cikis": df.close <= mid}


@kayit("505.1", "kart: 50/200 SMA kesişimi; iki yön")
def s_505_1(df):
    a, b = sma(df.close, 50), sma(df.close, 200)
    return {"long_giris": yukari_kesti(a, b), "short_giris": asagi_kesti(a, b)}


@kayit("506.0", "kart: tek günde ATR'nin 3 katı düşüş (close.shift(1)-close > 3 x ATR(atr_n 14) önceki bar); yalnız long; 'sonraki N bar' ölçümü: N verilmedi, çıkış motor varsayılanı")
def s_506_0(df):
    return {"long_giris": (df.close.shift(1) - df.close) > 3 * atr(df, V["atr_n"]).shift(1)}


@kayit("512.3", "kart kısa zaman dilimi; kartta olmayan: ortalama SMA ma_kisa 20; kart 'zarar durdurucu giriş anında' = motor stop")
def s_512_3(df):
    m = sma(df.close, V["ma_kisa"])
    return {"long_giris": yukari_kesti(df.close, m), "short_giris": asagi_kesti(df.close, m)}


@kayit("544.1", "kartta olmayan: N=n_bar 20, ATR katı atr_kat 2.0; hacim yükselişi = hacim > hacim_kat 1.5 x SMA(hacim, hacim_n 20); hareket = close - close.shift(N); ters yönde giriş, ilk bar")
def s_544_1(df):
    n = V["n_bar"]; a = atr(df, V["atr_n"]); h = df.volume > V["hacim_kat"] * sma(df.volume, V["hacim_n"]); mv = df.close - df.close.shift(n)
    return {"long_giris": _ilk((mv < -V["atr_kat"] * a) & h), "short_giris": _ilk((mv > V["atr_kat"] * a) & h)}


@kayit("558.5", "kart kısa zaman dilimi; kart: RSI(3); kartta olmayan: aşırı bölge rsi_alt 30 / rsi_ust 70; bölgeye girişte ters yönde (30 altına inince long, 70 üstüne çıkınca short)")
def s_558_5(df):
    r = rsi(df.close, 3)
    return {"long_giris": asagi_kesti(r, V["rsi_alt"]), "short_giris": yukari_kesti(r, V["rsi_ust"])}


@kayit("562.3", "kart: yüzde salınım filtresi %5-10 aralığı; kartta olmayan seçim: alt uç 0.05; giriş: kapanış son onaylı salınım tepesini (long) / dibini (short) kırınca; salınım tepe/dibi geri dönüş %5 gerçekleşince onaylanır")
def s_562_3(df):
    c = df.close.to_numpy(float); N = len(c); p = 0.05
    lg = np.zeros(N, bool); sg = np.zeros(N, bool)
    mode = 1; hi = lo = c[0]; sh = sl = np.nan
    for i in range(1, N):
        x = c[i]
        if not np.isnan(sh) and x > sh and c[i - 1] <= sh: lg[i] = True
        if not np.isnan(sl) and x < sl and c[i - 1] >= sl: sg[i] = True
        if mode == 1:
            if x > hi: hi = x
            if x <= hi * (1 - p): sh = hi; mode = -1; lo = x
        else:
            if x < lo: lo = x
            if x >= lo * (1 + p): sl = lo; mode = 1; hi = x
    return {"long_giris": pd.Series(lg, index=df.index), "short_giris": pd.Series(sg, index=df.index)}


@kayit("572.2", "kart: önceki (tamamlanmış, ISO haftası) haftanın en yüksek seviyesini kapanışla aşınca long; yalnız long")
def s_572_2(df):
    ph = _hafta_onceki(df, df.high, "max")
    return {"long_giris": (df.close > ph) & (df.close.shift(1) <= ph)}


@kayit("573.3", "kartta olmayan: küçük gövde = doji (gövde<=0.1 aralık, ortak.doji; topaç eşiği kartta yok); sonraki bar doji barı high/low'unu kapanışla kırınca yönünde giriş; sıkışma kırılımı birleştirmesi uygulanmadı")
def s_573_3(df):
    dj = doji(df).shift(1, fill_value=False)
    return {"long_giris": dj & (df.close > df.high.shift(1)), "short_giris": dj & (df.close < df.low.shift(1))}


@kayit("577.5", "kart kısa zaman dilimi; kartta olmayan: trend = ortak.trend_yonu; iki ardışık iç bar sonrası, ana bar sınırını kapanışla kıran ilk dış bar yönünde, trend yönündeyse giriş")
def s_577_5(df):
    mh, ml = _ana_yuksek_dusuk(df); ic = ic_mum(df); iki = ic.shift(1, fill_value=False) & ic.shift(2, fill_value=False)
    t = trend_yonu(df)
    return {"long_giris": iki & (df.close > mh.shift(1)) & (t.shift(1) > 0), "short_giris": iki & (df.close < ml.shift(1)) & (t.shift(1) < 0)}



# ---------- ek yardımcılar (kural 11-14) ----------
def _buyuk(df): return govde(df) > sma(govde(df), V["kanal_n"])
def _kucuk(df): return govde(df) < 0.5 * sma(govde(df), V["kanal_n"])

def _sikisma(df, q=0.2):   # Bollinger bant genişliği, son ma_cok_uzun barın alt q yüzdeliğinde (önceki bar bilgisi dahil)
    alt, mid, ust = bollinger(df.close, V["bb_n"], V["bb_k"]); bw = (ust - alt) / mid
    return bw <= bw.rolling(V["ma_cok_uzun"]).quantile(q)

def _ust_kural(df):
    dt = pd.Series(df.index).diff().median()
    return "1W" if dt >= pd.Timedelta(hours=20) else "1D"

def _ust_trend(df): return ust_tf(trend_yonu(df), df, _ust_kural(df))

def _onceki_gun(df):   # önceki tamamlanmış günün H/L/C (pivot_noktalari ile aynı mantık)
    g = df.resample("1D").agg({"high": "max", "low": "min", "close": "last"}).dropna().shift(1)
    return g.reindex(df.index, method="ffill")

def _fvg(df, yapi):
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close")); N = len(df)
    ust, alt = donchian(df, V["kanal_n"]); ust = ust.to_numpy(float); alt = alt.to_numpy(float)
    lg = np.zeros(N, bool); sg = np.zeros(N, bool); bz = None; sz = None
    for i in range(2, N):
        if bz is not None:
            top, bot = bz
            if c[i] < bot: bz = None
            elif l[i] <= top and c[i] > o[i]: lg[i] = True; bz = None
        if sz is not None:
            top, bot = sz
            if c[i] > top: sz = None
            elif h[i] >= bot and c[i] < o[i]: sg[i] = True; sz = None
        if l[i] > h[i - 2] and (not yapi or c[i - 1] > ust[i - 1]): bz = (l[i], h[i - 2])
        if h[i] < l[i - 2] and (not yapi or c[i - 1] < alt[i - 1]): sz = (l[i - 2], h[i])
    return {"long_giris": pd.Series(lg, index=df.index), "short_giris": pd.Series(sg, index=df.index)}

def _pivot_tepki(df, seviyeler, tur="klasik"):
    p = pivot_noktalari(df, tur)
    lg = pd.Series(False, index=df.index); sg = lg.copy()
    for s in seviyeler:
        if s.startswith("S") or s == "P":
            lg = lg | ((df.low <= p[s]) & (df.close > p[s]) & (df.close > df.open))
        if s.startswith("R") or s == "P":
            sg = sg | ((df.high >= p[s]) & (df.close < p[s]) & (df.close < df.open))
    return {"long_giris": lg, "short_giris": sg}

def _yildiz(df, bosluk):
    # sabah yıldızı: büyük düşüş mumu, küçük gövde, ilk mumun gövde orta noktası üstünde kapanan yükseliş mumu (bosluk=True: ortadaki mum önceki kapanıştan aşağı açılır)
    o, c = df.open, df.close; mid1 = (o.shift(2) + c.shift(2)) / 2
    sab = (c.shift(2) < o.shift(2)) & _buyuk(df).shift(2, fill_value=False) & _kucuk(df).shift(1, fill_value=False) & (c > o) & (c > mid1)
    ak = (c.shift(2) > o.shift(2)) & _buyuk(df).shift(2, fill_value=False) & _kucuk(df).shift(1, fill_value=False) & (c < o) & (c < mid1)
    if bosluk:
        sab = sab & (o.shift(1) < c.shift(2)); ak = ak & (o.shift(1) > c.shift(2))
    return sab, ak


# ---------------- ek stratejiler ----------------
@kayit("213.3", "kartta olmayan: doji = gövde<=0.1 aralık (kart %10); trend = ortak.trend_yonu(doji barı); 'ATR oranı normalin üstünde' = ATR(atr_n 14) > SMA(ATR, kanal_n 20); trendin tersine ilk kırılım = sonraki barda doji high/low'unun kapanışla kırılması")
def s_213_3(df):
    a = atr(df, V["atr_n"]); dj = doji(df) & (a > sma(a, V["kanal_n"])); t = trend_yonu(df)
    dj1 = dj.shift(1, fill_value=False); t1 = t.shift(1)
    return {"short_giris": dj1 & (t1 > 0) & (df.close < df.low.shift(1)), "long_giris": dj1 & (t1 < 0) & (df.close > df.high.shift(1))}


@kayit("213.5", "kart kısa zaman dilimi; formasyon yönünde (boğa kemer tutma -> long, ayı -> short; kart N bar getiri ölçümü, çıkış motor varsayılanı); açılış=low/high eşitliği tam eşitlik (karşı fitil yok)")
def s_213_5(df):
    return {"long_giris": (df.open == df.low) & (df.close > df.open), "short_giris": (df.open == df.high) & (df.close < df.open)}


@kayit("223.0", "kartta olmayan: CPR standart (P=(H+L+C)/3, BC=(H+L)/2, TC=2P-BC, önceki bar OHLC'si); dar = genişlik/kapanış, son ma_cok_uzun 200 barın alt %25 yüzdeliğinde; kırılım = kapanış CPR üstünü (long) / altını (short) ilk kez geçince; kart 1d CPR 15m/1h işlem")
def s_223_0(df):
    p = (df.high + df.low + df.close) / 3; bc = (df.high + df.low) / 2; tc = 2 * p - bc
    ust = pd.concat([tc, bc], axis=1).max(axis=1).shift(1); alt = pd.concat([tc, bc], axis=1).min(axis=1).shift(1)
    w = (ust - alt) / df.close.shift(1); dar = w <= w.rolling(V["ma_cok_uzun"]).quantile(0.25)
    return {"long_giris": dar & yukari_kesti(df.close, ust), "short_giris": dar & asagi_kesti(df.close, alt)}


@kayit("223.2", "kartta olmayan: CPR standart formül (önceki bar OHLC'si); sıkışma günü = o günün CPR'si bir önceki günün CPR'sinin tamamen içinde; ertesi gün sıkışan CPR'nin dışına ilk kapanış yönünde giriş")
def s_223_2(df):
    p = (df.high + df.low + df.close) / 3; bc = (df.high + df.low) / 2; tc = 2 * p - bc
    ust = pd.concat([tc, bc], axis=1).max(axis=1).shift(1); alt = pd.concat([tc, bc], axis=1).min(axis=1).shift(1)
    sq = (ust < ust.shift(1)) & (alt > alt.shift(1))
    return {"long_giris": sq.shift(1, fill_value=False) & (df.close > ust.shift(1)) & (df.close.shift(1) <= ust.shift(1)),
            "short_giris": sq.shift(1, fill_value=False) & (df.close < alt.shift(1)) & (df.close.shift(1) >= alt.shift(1))}


@kayit("223.4", "kart kısa zaman dilimi; formül kartta yok: ortak.pivot_noktalari('camarilla') standart; 'seviyelerin kırılımı' = kapanışla R4 yukarı (long) / S4 aşağı (short) ilk geçiş")
def s_223_4(df):
    p = pivot_noktalari(df, "camarilla")
    return {"long_giris": yukari_kesti(df.close, p["R4"]), "short_giris": asagi_kesti(df.close, p["S4"])}


@kayit("242.4", "kart kısa zaman dilimi; kartta olmayan: üst zaman dilimi trendi = ortak.ust_tf(trend_yonu) (1d veri için haftalık, 4h için günlük); N=4 (karttaki '4 M15 kapanışı'); ardışık yönlü kapanış = her kapanış öncekinden yüksek/düşük")
def s_242_4(df):
    t = _ust_trend(df); c = df.close; yuk = (c > c.shift(1)); dus = (c < c.shift(1))
    n = 4; y4 = yuk.rolling(n).sum() == n; d4 = dus.rolling(n).sum() == n
    return {"long_giris": y4 & (t > 0), "short_giris": d4 & (t < 0)}


@kayit("247.3", "kart kısa zaman dilimi; formül kartta yok: ortak.pivot_noktalari('klasik'); giriş = bar S1/S2'ye değip üstünde yeşil kapanırsa long, R1/R2'ye değip altında kırmızı kapanırsa short (reaksiyon mumu)")
def s_247_3(df):
    return _pivot_tepki(df, ["S1", "S2", "R1", "R2"])


@kayit("247.4", "kart kısa zaman dilimi; kartta olmayan: 'aralık daralınca' = ortak.nr(df, 7) (en dar 7 bar aralığı); sonraki bar kapanışıyla o barın high/low kırılımı yönünde giriş")
def s_247_4(df):
    n = nr(df, 7).shift(1, fill_value=False)
    return {"long_giris": n & (df.close > df.high.shift(1)), "short_giris": n & (df.close < df.low.shift(1))}


@kayit("266.3", "kartta olmayan: büyük gövde = gövde > SMA(gövde, kanal_n 20), küçük = < 0.5 x aynı SMA; üçüncü mum ilk mumun gövde orta noktasını aşar; 'gevşetilmiş boşluk' = ortadaki mum açılışı ilk mumun kapanışının altında (sabah) / üstünde (akşam); sabah->long, akşam->short")
def s_266_3(df):
    sab, ak = _yildiz(df, True); return {"long_giris": sab, "short_giris": ak}


@kayit("276.0", "kartta olmayan: ortak.pivot_noktalari('klasik'); seviyeler S1,S2/R1,R2; tepki = seviyeye değip tersine kapanan yeşil/kırmızı mum; 'stop karşı tarafa düşüyorsa atla' uygulanmadı (motor 2xATR stop); kart 15m-1h")
def s_276_0(df):
    return _pivot_tepki(df, ["S1", "S2", "R1", "R2"])


@kayit("276.1", "kartta olmayan: ortak.pivot_noktalari('klasik') R1 (yukarı kırılım) ve S1; kırılım = kapanışın seviyeyi geçmesi (son pivot_n 5 bar içinde); retest = bar seviyeye dokunur (low<=R1 / high>=S1) ve kırılım yönünde kapanır; stop motor varsayılanı")
def s_276_1(df):
    p = pivot_noktalari(df); n = V["pivot_n"]
    ku = ((df.close > p["R1"]) & (df.close.shift(1) <= p["R1"])).shift(1, fill_value=False).rolling(n).max().fillna(0) > 0
    kd = ((df.close < p["S1"]) & (df.close.shift(1) >= p["S1"])).shift(1, fill_value=False).rolling(n).max().fillna(0) > 0
    return {"long_giris": ku & (df.low <= p["R1"]) & (df.close > p["R1"]), "short_giris": kd & (df.high >= p["S1"]) & (df.close < p["S1"])}


@kayit("281.3", "kartta olmayan: kısa stokastik (5,3) ve uzun stokastik (sto_k 14, sto_d 3) (kısa=karttaki 374.2 ile aynı kitap 5); bölge sto_alt 20/sto_ust 80; ikisi de son 2 barda bölgeden çıkmış ve şimdi bölge dışında; kart 15m/1h")
def s_281_3(df):
    k1, _ = stoch(df, 5, 3); k2, _ = stoch(df, V["sto_k"], V["sto_d"])
    a, u = V["sto_alt"], V["sto_ust"]
    cu = lambda k, lv: yukari_kesti(k, lv).rolling(2).max().fillna(0) > 0
    cd = lambda k, lv: asagi_kesti(k, lv).rolling(2).max().fillna(0) > 0
    return {"long_giris": cu(k1, a) & cu(k2, a) & (k1 > a) & (k2 > a), "short_giris": cd(k1, u) & cd(k2, u) & (k1 < u) & (k2 < u)}


@kayit("283.1", "kartta olmayan: kırılım = Donchian(kanal_n 20) kapanış kırılımı; geniş gövde = gövde > SMA(gövde,20); yüksek hacim = ortak.asiri_hacim; uç kapanış = kapanış aralığın üst/alt %10'unda (doji oranı 0.1)")
def s_283_1(df):
    ust, alt = donchian(df, V["kanal_n"]); r = (df.high - df.low).replace(0, np.nan); av = asiri_hacim(df); b = _buyuk(df)
    return {"long_giris": (df.close > ust) & b & av & ((df.high - df.close) <= 0.1 * r),
            "short_giris": (df.close < alt) & b & av & ((df.close - df.low) <= 0.1 * r)}


@kayit("345.5", "kartta olmayan: küçük gövde = gövde < 0.5 x SMA(gövde, 20); boşluk = yıldız gövdesi önceki mum gövdesiyle örtüşmez; tepede yıldız (yukarı boşluk) -> short, dipte -> long; ağırlık (tepe>dip) nitel: uygulanmadı; yıldız barından sonraki bar kapanışı yön teyidi olmadan: giriş yıldız barı kapanışında")
def s_345_5(df):
    o, c = df.open, df.close; gh, gl = pd.concat([o, c], axis=1).max(axis=1), pd.concat([o, c], axis=1).min(axis=1)
    ph, pl = gh.shift(1), gl.shift(1); k = _kucuk(df)
    return {"short_giris": k & (gl > ph), "long_giris": k & (gh < pl)}


@kayit("345.6", "kart kısa zaman dilimi; kart: yutan ve çekiç; üst zaman dilimi (kart 1h) = ortak.ust_tf(trend_yonu); 'sonraki mumun kapanış onayı' = sonraki bar yönünde (yeşil/kırmızı) kapanır; ayı karşılığı: ayı yutan + kayan yıldız")
def s_345_6(df):
    t = _ust_trend(df)
    ls = (boga_yutan(df) | cekic(df)).shift(1, fill_value=False); ss = (ayi_yutan(df) | kayan_yildiz(df)).shift(1, fill_value=False)
    return {"long_giris": ls & (t > 0) & (df.close > df.open), "short_giris": ss & (t < 0) & (df.close < df.open)}


@kayit("359.5", "kart kısa zaman dilimi; kartta olmayan: sıkışma = Bollinger(bb_n 20, bb_k 2.0) bant genişliği son 200 barın alt %20 yüzdeliğinde (önceki barda); tetik: kapanış banda dışına çıkar (yukarı=long, aşağı=short)")
def s_359_5(df):
    alt, mid, ust = bollinger(df.close, V["bb_n"], V["bb_k"]); sk = _sikisma(df).shift(1, fill_value=False)
    return {"long_giris": sk & yukari_kesti(df.close, ust), "short_giris": sk & asagi_kesti(df.close, alt)}


@kayit("379.1", "kartta olmayan: uzun ortalama EMA(ma_cok_uzun 200), ATR katı atr_kat 2.0, momentum = close - close.shift(roc_n 10), 'zayıflama' = momentumun karşı yönde azalması; ters yönde giriş, ilk bar")
def s_379_1(df):
    e = ema(df.close, V["ma_cok_uzun"]); a = atr(df, V["atr_n"]); k = V["atr_kat"]; m = df.close - df.close.shift(V["roc_n"])
    return {"long_giris": _ilk((df.close < e - k * a) & (m > m.shift(1))), "short_giris": _ilk((df.close > e + k * a) & (m < m.shift(1)))}


def _sik_kirilim(df):
    ust, alt = donchian(df, V["kanal_n"]); sk = _sikisma(df).shift(1, fill_value=False)
    return sk, ust, alt


@kayit("391.0", "kartta olmayan: sıkışma = Bollinger bant genişliği son 200 barın alt %20 yüzdeliğinde (önceki barda); kırılma = Donchian(kanal_n 20) kapanış kırılımı; kart yön vermiyor: iki yön simetrik")
def s_391_0(df):
    sk, ust, alt = _sik_kirilim(df)
    return {"long_giris": sk & yukari_kesti(df.close, ust), "short_giris": sk & asagi_kesti(df.close, alt)}


@kayit("415.1", "kartta olmayan: bant genişliği son 200 barın alt %20 yüzdeliği; kapanış Bollinger(20,2) üst/alt banda kırılımı; hacim artışı = ortak.asiri_hacim")
def s_415_1(df):
    alt, mid, ust = bollinger(df.close, V["bb_n"], V["bb_k"]); sk = _sikisma(df).shift(1, fill_value=False); av = asiri_hacim(df)
    return {"long_giris": sk & av & yukari_kesti(df.close, ust), "short_giris": sk & av & asagi_kesti(df.close, alt)}


@kayit("475.1", "kartta olmayan: sıkışma = Bollinger bant genişliği son 200 barın alt %20 yüzdeliği; sıkışma kırılımı giriş koşulu: Donchian(20) kapanış kırılımı, iki yön")
def s_475_1(df):
    sk, ust, alt = _sik_kirilim(df)
    return {"long_giris": sk & yukari_kesti(df.close, ust), "short_giris": sk & asagi_kesti(df.close, alt)}


@kayit("484.2", "kartta olmayan: volatilite yüzdeliği = Bollinger bant genişliği son 200 barın alt %20'si; sıkışma kırılımı Donchian(20) kapanış kırılımı; iki yön")
def s_484_2(df):
    sk, ust, alt = _sik_kirilim(df)
    return {"long_giris": sk & yukari_kesti(df.close, ust), "short_giris": sk & asagi_kesti(df.close, alt)}


@kayit("541.1", "kartta olmayan: daralma = Bollinger bant genişliği son 200 barın alt %20'si; genişleme başlangıcı = Donchian(20) kapanış kırılımı, yön = kırılma yönü (iki yön)")
def s_541_1(df):
    sk, ust, alt = _sik_kirilim(df)
    return {"long_giris": sk & yukari_kesti(df.close, ust), "short_giris": sk & asagi_kesti(df.close, alt)}


@kayit("436.1", "kartta olmayan: 'ortalama' SMA(n_bar 20), eşik atr_kat 2.0 x ATR(14), ilk bar; yalnız short")
def s_436_1(df):
    return {"short_giris": _ilk(df.close > sma(df.close, V["n_bar"]) + V["atr_kat"] * atr(df, V["atr_n"]))}


@kayit("437.2", "kartta olmayan: son 3 günde düşüş eşiği %X = yuzde_esik 0.01; hacim patlaması = ortak.asiri_hacim; yalnız long (geri çekilme)")
def s_437_2(df):
    return {"long_giris": _ilk(((df.close / df.close.shift(3) - 1) < -V["yuzde_esik"]) & asiri_hacim(df))}


@kayit("447.6", "kart: üç ardışık kırmızı mum, her biri öncekinden düşük kapanış; formasyon yönünde (ayı) short; N bar getiri ölçümü: çıkış motor varsayılanı")
def s_447_6(df):
    c, o = df.close, df.open; k = (c < o)
    return {"short_giris": k & k.shift(1, fill_value=False) & k.shift(2, fill_value=False) & (c < c.shift(1)) & (c.shift(1) < c.shift(2))}


@kayit("458.1", "kartta olmayan: ortak.ichimoku standart 9/26/52; bulut = max/min(span_a, span_b); long: Tenkan Kijun'u yukarı keser ve kapanış bulutun üstünde, short tersi")
def s_458_1(df):
    i = ichimoku(df); ub = pd.concat([i.span_a, i.span_b], axis=1).max(axis=1); lb = pd.concat([i.span_a, i.span_b], axis=1).min(axis=1)
    return {"long_giris": yukari_kesti(i.tenkan, i.kijun) & (df.close > ub), "short_giris": asagi_kesti(i.tenkan, i.kijun) & (df.close < lb)}


@kayit("462.2", "kartta olmayan: büyük hareket = tek mumun gövdesi > atr_kat 2.0 x ATR(14, önceki bar); bekleme N = pivot_n 5 bar; N bar sonra aynı yönde giriş")
def s_462_2(df):
    a = atr(df, V["atr_n"]).shift(1); n = V["pivot_n"]; g = (df.close - df.open); b = g.abs() > V["atr_kat"] * a
    return {"long_giris": (b & (g > 0)).shift(n, fill_value=False), "short_giris": (b & (g < 0)).shift(n, fill_value=False)}


@kayit("472.1", "kart kısa zaman dilimi; boşluk (FVG): 3 mumda low[t]>high[t-2] (boğa) / high[t]<low[t-2] (ayı); yapı kırılımı = ortadaki mumun kapanışı Donchian(kanal_n 20) dışında; geri dönüşte bar boşluğa girip yönünde kapanınca giriş; limit yerine bar kapanışı")
def s_472_1(df):
    return _fvg(df, True)


@kayit("528.2", "kartta olmayan: 'belirli yüzde' = yuzde_esik 0.01; 52 hafta = 364 bar (1d); kapanış 52h zirvesinin altında >%1, ilk bar; long (kart short bacağı da inceleyin diyor: yalnız long kodlandı); çıkış motor")
def s_528_2(df):
    return {"long_giris": _ilk(df.close < df.high.rolling(364).max() * (1 - V["yuzde_esik"]))}


@kayit("530.0", "kartta olmayan: 'ortalamanın belirli katı' = SMA(ma_kisa 20) + atr_kat 2.0 x ATR(14), ilk bar; short; ortalamaya dönünce (close<=SMA) çıkış")
def s_530_0(df):
    m = sma(df.close, V["ma_kisa"])
    return {"short_giris": _ilk(df.close > m + V["atr_kat"] * atr(df, V["atr_n"])), "short_cikis": df.close <= m}


@kayit("542.0", "kartta olmayan: güçlü trend = ortak.trend_yonu != 0 (iki mumdan önce); küçük gövde = gövde < 0.5 x SMA(gövde,20); band = iki mumun high/low; bandı kapanışla kıran yönde giriş (bekleyen emir yerine)")
def s_542_0(df):
    k = _kucuk(df); iki = k.shift(1, fill_value=False) & k.shift(2, fill_value=False) & (trend_yonu(df).shift(3) != 0)
    bh = pd.concat([df.high.shift(1), df.high.shift(2)], axis=1).max(axis=1); bl = pd.concat([df.low.shift(1), df.low.shift(2)], axis=1).min(axis=1)
    return {"long_giris": iki & (df.close > bh), "short_giris": iki & (df.close < bl)}


@kayit("544.0", "kartta olmayan: güçlü trend = ortak.trend_yonu; yeniden test beklemeden kırılım = Donchian(kanal_n 20) kapanış kırılımı trend yönünde")
def s_544_0(df):
    ust, alt = donchian(df, V["kanal_n"]); t = trend_yonu(df)
    return {"long_giris": (df.close > ust) & (t > 0), "short_giris": (df.close < alt) & (t < 0)}


@kayit("546.0", "kartta olmayan: faz = fiyatın SMA(ma_cok_uzun 200)'e göre konumu; boğa fazına geçişte long, ayıya geçişte short (boyut değişimi uygulanmadı); yan faz tanımı yok")
def s_546_0(df):
    m = sma(df.close, V["ma_cok_uzun"])
    return {"long_giris": yukari_kesti(df.close, m), "short_giris": asagi_kesti(df.close, m)}


@kayit("551.1", "kart: iki ardışık düşük kapanıştan sonra long (kart 'bir ve iki'), tutma süresi = sonraki kapanış: 1 bar (zaman çıkışı)")
def s_551_1(df):
    g = (df.close < df.close.shift(1)) & (df.close.shift(1) < df.close.shift(2))
    return {"long_giris": g, "long_cikis": _n_bar_sonra(g, 1)}


@kayit("551.2", "kartta olmayan: ortalama SMA(ma_kisa 20), aşırı uzaklık = atr_kat 2.0 x ATR(14), ilk bar, ortalamaya dönüş yönünde; çıkış kapanış ortalamaya dönünce (genişlemenin bitişi kartta yok)")
def s_551_2(df):
    m = sma(df.close, V["ma_kisa"]); k = V["atr_kat"] * atr(df, V["atr_n"])
    return {"long_giris": _ilk(df.close < m - k), "short_giris": _ilk(df.close > m + k), "long_cikis": df.close >= m, "short_cikis": df.close <= m}


@kayit("554.0", "kart: önceki (tamamlanmış gün) aralık R; long seviyesi = düşük + 0.618R üstüne kapanış yukarı geçişi, short seviyesi = yüksek - 0.618R altına geçiş; hedef %100 (long: o günün yükseği, short: düşüğü), stop karşı uç fiyat (kapanışla çıkış)")
def s_554_0(df):
    g = _onceki_gun(df); r = g.high - g.low; lv = g.low + 0.618 * r; sv = g.high - 0.618 * r
    return {"long_giris": yukari_kesti(df.close, lv), "short_giris": asagi_kesti(df.close, sv),
            "long_cikis": (df.close >= g.low + r) | (df.close < g.low), "short_cikis": (df.close <= g.high - r) | (df.close > g.high)}


@kayit("555.0", "kartta olmayan: 34 dönemlik High/Low/Close EMA üçlüsü; trend rejimi giriş koşulu: kapanış EMA34(high) üstüne ilk çıkış long, EMA34(low) altına ilk iniş short; momentum/swing ayrımı kuralları kartta yok")
def s_555_0(df):
    h, l = ema(df.high, 34), ema(df.low, 34)
    return {"long_giris": yukari_kesti(df.close, h), "short_giris": asagi_kesti(df.close, l)}


@kayit("557.0", "kartta olmayan: önceki tamamlanmış gün H/L referansı; kapanış önceki gün yükseğini yukarı geçince long, düşüğünü aşağı geçince short; hafta/yıl seviyeleri uygulanmadı")
def s_557_0(df):
    g = _onceki_gun(df)
    return {"long_giris": yukari_kesti(df.close, g.high), "short_giris": asagi_kesti(df.close, g.low)}


@kayit("557.1", "kart: önceki gün kapanışı denge; kapanış bu seviyenin üstüne geçince long, altına geçince short; 'bekle bölgesi' uygulanmadı")
def s_557_1(df):
    g = _onceki_gun(df)
    return {"long_giris": yukari_kesti(df.close, g.close), "short_giris": asagi_kesti(df.close, g.close)}


@kayit("573.4", "kartta olmayan: büyük mum = gövde > SMA(gövde,20), küçük = < 0.5 x; ilk büyük mum, 2-3 küçük ters renkli mum, trend yönünde büyük mum ilk mumun kapanışını aşar; yükselen üç (long) / düşen üç (short)")
def s_573_4(df):
    b, k = _buyuk(df), _kucuk(df); yes, kir = df.close > df.open, df.close < df.open
    def bul(n, ana, ters, op):
        m = ana.shift(n + 1, fill_value=False) & b.shift(n + 1, fill_value=False)
        for j in range(1, n + 1): m = m & ters.shift(j, fill_value=False) & k.shift(j, fill_value=False)
        return m & ana & b & op
    L = bul(2, yes, kir, df.close > df.close.shift(3)) | bul(3, yes, kir, df.close > df.close.shift(4))
    S = bul(2, kir, yes, df.close < df.close.shift(3)) | bul(3, kir, yes, df.close < df.close.shift(4))
    return {"long_giris": L, "short_giris": S}


@kayit("593.0", "kartta olmayan: haber günü tespit edilemez: günlük düşüş >%1 koşulu; ATR(14) <= SMA(ATR,20) ve hacim <= hacim ortalaması (not asiri_hacim); 3-5 gün tutma: 3 bar zaman çıkışı; yalnız long")
def s_593_0(df):
    a = atr(df, V["atr_n"]); g = ((df.close / df.close.shift(1) - 1) < -0.01) & (a <= sma(a, V["kanal_n"])) & ~asiri_hacim(df)
    return {"long_giris": g, "long_cikis": _n_bar_sonra(g, 3)}


@kayit("596.0", "kartta olmayan: ortak.ichimoku Kijun(26), ATR(atr_n 14) katı k=atr_kat 2.0, ilk bar; ters yönde giriş; hedef Kijun (kapanış Kijun'a ulaşınca çıkış)")
def s_596_0(df):
    kj = ichimoku(df).kijun; k = V["atr_kat"] * atr(df, V["atr_n"])
    return {"long_giris": _ilk(df.close < kj - k), "short_giris": _ilk(df.close > kj + k), "long_cikis": df.close >= kj, "short_cikis": df.close <= kj}


@kayit("430.4", "kartta olmayan: 'önemli seviye' = Donchian(kanal_n 20) önceki 20 bar yüksek/düşük; bekleyen stop yerine kapanış kırılımı; iki yön")
def s_430_4(df):
    ust, alt = donchian(df, V["kanal_n"])
    return {"long_giris": df.close > ust, "short_giris": df.close < alt}


@kayit("256.0", "kartta olmayan: kırılım = Donchian(kanal_n 20) kapanış kırılımı, hacim koşulu = hacim > hacim_kat 1.5 x SMA(hacim, hacim_n 20) (kart 1.5x, N=hacim_n); iki yön")
def s_256_0(df):
    ust, alt = donchian(df, V["kanal_n"]); av = asiri_hacim(df)
    return {"long_giris": (df.close > ust) & av, "short_giris": (df.close < alt) & av}


@kayit("349.0", "kartta olmayan: kırılım = Donchian(kanal_n 20) kapanış kırılımı, hacim = ortak.asiri_hacim (hacim_kat 1.5, hacim_n 20); iki yön")
def s_349_0(df):
    ust, alt = donchian(df, V["kanal_n"]); av = asiri_hacim(df)
    return {"long_giris": (df.close > ust) & av, "short_giris": (df.close < alt) & av}


@kayit("336.0", "kartta olmayan: yeni yüksek/düşük = Donchian(kanal_n 20) kapanış kırılımı; hacim artışı = hacim > önceki ortalama (SMA(hacim,hacim_n 20) önceki bar); iki yön")
def s_336_0(df):
    ust, alt = donchian(df, V["kanal_n"]); av = df.volume > sma(df.volume, V["hacim_n"]).shift(1)
    return {"long_giris": (df.close > ust) & av, "short_giris": (df.close < alt) & av}


@kayit("441.3", "kartta olmayan: büyük gövde = gövde > SMA(gövde,20), küçük = < 0.5 x aynı SMA; boşluksuz; sinyal üçüncü mumun kapanışında; sabah yıldızı -> long, kartta yok ama simetrik akşam yıldızı -> short (formasyon yönü)")
def s_441_3(df):
    sab, ak = _yildiz(df, False); return {"long_giris": sab, "short_giris": ak}


@kayit("445.2", "kart kısa zaman dilimi; formül kartta yok: ortak.pivot_noktalari('klasik'); seviyeler P,R1,S1; reaksiyon = seviyeye değip tersine kapanan mum; hedef sonraki pivot/stop kısa mesafe: motor varsayılanı")
def s_445_2(df):
    return _pivot_tepki(df, ["P", "S1", "R1"])


@kayit("480.3", "kart kısa zaman dilimi; kart: MA(10) eğimi trend filtresi (SMA 10), yavaş stokastik periyodu kartta '7': (7,3,3); stokastiğin 'MA'sı' = %D çizgisi; %K %D'yi yukarı keserken MA eğimi yukarı -> long, aşağı keserken eğim aşağı -> short; 3 dk zaman çıkışı ve kısa hedef uygulanmadı")
def s_480_3(df):
    m = sma(df.close, 10); k, d = _yavas_sto(df, 7, 3, 3)
    return {"long_giris": yukari_kesti(k, d) & (m > m.shift(1)), "short_giris": asagi_kesti(k, d) & (m < m.shift(1))}



# ---------------- kodlanmayanlar ----------------
KODLANMADI.update({
    "d-kartlar#171.1": "filtre: giriş yok",
    "d-kartlar#173.0": "çoklu varlık",
    "d-kartlar#174.2": "çoklu varlık",
    "d-kartlar#177.1": "filtre: giriş yok",
    "d-kartlar#184.4": "çoklu varlık",
    "d-kartlar#186.2": "saat penceresi",
    "d-kartlar#194.5": "saat penceresi",
    "d-kartlar#208.4": "saat penceresi",
    "d-kartlar#211.0": "filtre: giriş yok",
    "d-kartlar#211.1": "filtre: giriş yok",
    "d-kartlar#211.5": "saat penceresi",
    "d-kartlar#212.3": "saat penceresi",
    "d-kartlar#213.6": "saat penceresi",
    "d-kartlar#214.3": "filtre: giriş yok",
    "d-kartlar#214.4": "filtre: giriş yok",
    "d-kartlar#222.2": "filtre: giriş yok",
    "d-kartlar#223.5": "filtre: giriş yok",
    "d-kartlar#225.1": "vadeli verisi yok",
    "d-kartlar#227.2": "saat penceresi",
    "d-kartlar#229.3": "filtre: giriş yok",
    "d-kartlar#233.3": "saat penceresi",
    "d-kartlar#235.4": "saat penceresi",
    "d-kartlar#242.2": "saat penceresi",
    "d-kartlar#244.0": "saat penceresi",
    "d-kartlar#247.1": "filtre: giriş yok",
    "d-kartlar#247.2": "mekanikleştirilemiyor: giriş koşulu yok (stop sonrası yeniden giriş, orijinal giriş koşulu kartta tanımsız)",
    "d-kartlar#261.2": "saat penceresi",
    "d-kartlar#263.6": "saat penceresi",
    "d-kartlar#267.2": "filtre: giriş yok",
    "d-kartlar#270.1": "saat penceresi",
    "d-kartlar#278.2": "filtre: giriş yok",
    "d-kartlar#295.2": "saat penceresi",
    "d-kartlar#296.0": "çoklu varlık",
    "d-kartlar#296.3": "çoklu varlık",
    "d-kartlar#303.5": "saat penceresi",
    "d-kartlar#303.6": "saat penceresi",
    "d-kartlar#313.1": "filtre: giriş yok",
    "d-kartlar#316.7": "filtre: giriş yok",
    "d-kartlar#325.0": "saat penceresi",
    "d-kartlar#325.1": "saat penceresi",
    "d-kartlar#326.5": "saat penceresi",
    "d-kartlar#333.2": "filtre: giriş yok",
    "d-kartlar#334.3": "filtre: giriş yok",
    "d-kartlar#337.2": "vadeli verisi yok",
    "d-kartlar#337.3": "saat penceresi",
    "d-kartlar#337.5": "çoklu varlık",
    "d-kartlar#338.0": "filtre: giriş yok (yalnız etiketleme)",
    "d-kartlar#340.5": "filtre: giriş yok",
    "d-kartlar#352.3": "filtre: giriş yok",
    "d-kartlar#358.1": "filtre: giriş yok",
    "d-kartlar#364.1": "vadeli verisi yok",
    "d-kartlar#364.4": "filtre: giriş yok",
    "d-kartlar#365.2": "saat penceresi",
    "d-kartlar#370.3": "filtre: giriş yok",
    "d-kartlar#370.4": "filtre: giriş yok",
    "d-kartlar#371.6": "filtre: giriş yok",
    "d-kartlar#381.4": "filtre: giriş yok",
    "d-kartlar#382.2": "filtre: giriş yok",
    "d-kartlar#382.3": "filtre: giriş yok",
    "d-kartlar#382.5": "filtre: giriş yok",
    "d-kartlar#384.4": "filtre: giriş yok",
    "d-kartlar#384.5": "filtre: giriş yok",
    "d-kartlar#389.0": "saat penceresi",
    "d-kartlar#389.1": "saat penceresi",
    "d-kartlar#400.1": "filtre: giriş yok",
    "d-kartlar#403.0": "saat penceresi",
    "d-kartlar#403.1": "filtre: giriş yok",
    "d-kartlar#404.1": "filtre: giriş yok",
    "d-kartlar#404.2": "saat penceresi",
    "d-kartlar#406.5": "filtre: giriş yok",
    "d-kartlar#407.6": "filtre: giriş yok",
    "d-kartlar#409.4": "filtre: giriş yok",
    "d-kartlar#414.5": "çoklu varlık",
    "d-kartlar#424.1": "filtre: giriş yok",
    "d-kartlar#424.2": "saat penceresi",
    "d-kartlar#425.0": "çoklu varlık",
    "d-kartlar#426.1": "filtre: giriş yok",
    "d-kartlar#427.0": "filtre: giriş yok",
    "d-kartlar#437.1": "filtre: giriş yok (boyut/özellik)",
    "d-kartlar#439.3": "filtre: giriş yok",
    "d-kartlar#447.1": "mekanikleştirilemiyor: giriş koşulu yok (yalnız hedef/stop mesafesi)",
    "d-kartlar#447.5": "saat penceresi",
    "d-kartlar#449.2": "saat penceresi",
    "d-kartlar#449.3": "saat penceresi",
    "d-kartlar#450.3": "saat penceresi",
    "d-kartlar#451.0": "saat penceresi",
    "d-kartlar#451.1": "saat penceresi",
    "d-kartlar#454.2": "çoklu varlık",
    "d-kartlar#455.1": "saat penceresi",
    "d-kartlar#459.4": "çoklu varlık",
    "d-kartlar#460.7": "saat penceresi",
    "d-kartlar#462.3": "saat penceresi",
    "d-kartlar#465.0": "çoklu varlık",
    "d-kartlar#468.0": "filtre: giriş yok",
    "d-kartlar#471.6": "filtre: giriş yok",
    "d-kartlar#473.1": "saat penceresi",
    "d-kartlar#476.1": "saat penceresi",
    "d-kartlar#476.2": "saat penceresi",
    "d-kartlar#476.3": "saat penceresi",
    "d-kartlar#477.4": "filtre: giriş yok",
    "d-kartlar#478.0": "filtre: giriş yok",
    "d-kartlar#478.3": "filtre: giriş yok",
    "d-kartlar#479.0": "filtre: giriş yok",
    "d-kartlar#479.3": "saat penceresi",
    "d-kartlar#480.0": "saat penceresi",
    "d-kartlar#480.1": "saat penceresi",
    "d-kartlar#482.0": "çoklu varlık",
    "d-kartlar#483.4": "çoklu varlık",
    "d-kartlar#485.2": "filtre: giriş yok",
    "d-kartlar#486.1": "filtre: giriş yok",
    "d-kartlar#489.3": "saat penceresi",
    "d-kartlar#489.6": "çoklu varlık",
    "d-kartlar#506.2": "saat penceresi",
    "d-kartlar#510.6": "filtre: giriş yok",
    "d-kartlar#512.1": "çoklu varlık",
    "d-kartlar#521.0": "filtre: giriş yok",
    "d-kartlar#541.2": "saat penceresi",
    "d-kartlar#542.4": "saat penceresi",
    "d-kartlar#554.1": "saat penceresi",
    "d-kartlar#557.3": "filtre: giriş yok",
    "d-kartlar#562.6": "saat penceresi",
    "d-kartlar#567.0": "filtre: giriş yok",
    "d-kartlar#568.0": "saat penceresi",
    "d-kartlar#568.5": "saat penceresi",
    "d-kartlar#569.3": "saat penceresi",
    "d-kartlar#569.5": "filtre: giriş yok",
    "d-kartlar#570.0": "filtre: giriş yok",
    "d-kartlar#570.3": "çoklu varlık",
    "d-kartlar#571.2": "filtre: giriş yok",
    "d-kartlar#572.3": "saat penceresi",
    "d-kartlar#576.0": "vadeli verisi yok",
    "d-kartlar#579.0": "saat penceresi",
    "d-kartlar#582.2": "filtre: giriş yok",
    "d-kartlar#582.3": "filtre: giriş yok",
    "d-kartlar#585.2": "vadeli verisi yok",
    "d-kartlar#591.0": "saat penceresi",
})
