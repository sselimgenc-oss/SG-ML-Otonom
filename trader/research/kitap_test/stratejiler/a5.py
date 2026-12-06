from ortak import *
STRATEJILER, KODLANMADI, NOT = {}, {}, {}


def _hacim_pat(df, kat, n=None):
    n = n or V["hacim_n"]
    return df.volume > kat * df.volume.shift(1).rolling(n).mean()


def _kenar(c):
    return c & ~c.shift(1, fill_value=False)


def _uyumsuz(df, osc, n=None):
    """Düzenli uyumsuzluk olayı (pivot onay anında): (boga, ayi). Yalnız onaylı pivotlar (n bar gecikmeli)."""
    n = n or V["pivot_n"]
    out = []
    for piv, boga in ((pivot_dip(df, n), True), (pivot_tepe(df, n), False)):
        p = piv.dropna(); o = osc.shift(n).reindex(p.index)
        if boga: e = (p < p.shift(1)) & (o > o.shift(1))
        else: e = (p > p.shift(1)) & (o < o.shift(1))
        out.append(e.reindex(df.index, fill_value=False).astype(bool))
    return out[0], out[1]


def _reg(kid, fn, note):
    STRATEJILER[kid] = fn; NOT[kid] = note


def _kisa(): return " Kart kısa zaman dilimi."


# ---------------- KODLANAN ----------------
def s_601_2(df):
    u, m, l = bollinger(df.close, V["bb_n"], V["bb_k"]); bw = (u - l) / m
    sq = (bw <= bw.rolling(V["kanal_n"]).min()).shift(1, fill_value=False)
    return {"long_giris": sq & (df.close > u), "short_giris": sq & (df.close < l)}
_reg("d-kartlar#601.2", s_601_2, "'son dönem' pencere kanal_n=20, BB 20/2.0 (VARSAYILAN); sıkışma = önceki barda bant genişliği son 20 barın en dar değeri, sonra kapanış bant dışı.")


def s_625_5(df):
    u, m, l = bollinger(df.close, V["bb_n"], V["bb_k"])
    ke = ema(df.close, V["keltner_n"]); ka = atr(df, V["keltner_n"]); ku, kl = ke + V["keltner_k"] * ka, ke - V["keltner_k"] * ka
    sq = (u < ku) & (l > kl); cik = sq.shift(1, fill_value=False) & ~sq
    _, _, h = macd(df.close, *V["macd"])
    return {"long_giris": cik & (h > 0), "short_giris": cik & (h < 0)}
_reg("d-kartlar#625.5", s_625_5, "Keltner n=20, k=2.0 (VARSAYILAN; karttaki 1.5 başka kartta), ATR n=keltner_n; MACD (12,26,9) histogram yönü; TTM kullanılmadı; stop 'sıkışma altı/üstü' kodlanamadı, varsayılan stop." + _kisa())


def s_626_0(df):
    ic = ic_mum(df).shift(1, fill_value=False)
    return {"long_giris": ic & (df.close > df.high.shift(2)), "short_giris": ic & (df.close < df.low.shift(2))}
_reg("d-kartlar#626.0", s_626_0, "Kırılım seviyesi = inside bar'ın önceki (ana) mumunun high/low'u; kapanışla kırılım; stop/hedef kartta yok, varsayılan." + _kisa())


def s_630_2(df):
    r = (df.high - df.low).replace(0, np.nan)
    yk = doji(df) & ((df.high - df.close) <= 0.1 * r); dk = doji(df) & ((df.close - df.low) <= 0.1 * r)
    return {"long_giris": dk.shift(1, fill_value=False) & (df.close > df.high.shift(1)),
            "short_giris": yk.shift(1, fill_value=False) & (df.close < df.low.shift(1))}
_reg("d-kartlar#630.2", s_630_2, "doji oranı 0.1 (ortak.doji varsayılanı); 'kapanış yakın' = aralığın %10'u; 'tepe yakınında' bağlamı tanımsız, uygulanmadı; kırılım kapanışla.")


def s_630_3(df):
    c = cekic(df); k = kayan_yildiz(df)
    return {"long_giris": c.shift(1, fill_value=False) & (df.close > df.high.shift(1)),
            "short_giris": k.shift(1, fill_value=False) & (df.close < df.low.shift(1))}
_reg("d-kartlar#630.3", s_630_3, "Jackhammer = ortak.cekic / kayan_yildiz (oran 2.0); 'seviye yakını' koşulu tanımsız, uygulanmadı; stop mumun diğer ucu kodlanamadı, varsayılan stop.")


def s_641_2(df):
    return {"short_giris": yukari_kesti(rsi(df.close, V["rsi_n"]), 70)}
_reg("d-kartlar#641.2", s_641_2, "RSI periyodu 14 (VARSAYILAN); RSI'ın 70'i yukarı kesmesi anında short; yalnız short.")


def s_647_3(df):
    u, _ = donchian(df, V["kanal_n"])
    return {"long_giris": (df.close > u) & (df.volume > V["hacim_kat"] * df.volume.rolling(V["hacim_n"]).mean())}
_reg("d-kartlar#647.3", s_647_3, "Pencere kanal_n=20 (52 hafta yerine N gün), hacim > 1.5x 20 bar ortalaması (VARSAYILAN); yalnız long.")


def s_662_0(df):
    m = sma(df.close, 200)
    return {"long_giris": df.close > m, "long_cikis": df.close < m}
_reg("d-kartlar#662.0", s_662_0, "Yalnız long; 200 SMA üstünde long, altında çık (nakit).")


def s_662_7(df):
    m = sma(df.close, 200)
    return {"long_giris": (df.close < m * (1 - V["yuzde_esik"])) & (df.volume > V["hacim_kat"] * df.volume.rolling(V["hacim_n"]).mean())}
_reg("d-kartlar#662.7", s_662_7, "200 SMA'nın %X altı: X = yuzde_esik 0.01; 'aşırı hacim' = 1.5x 20 bar ortalaması (VARSAYILAN); yalnız long.")


def s_668_1(df):
    yak = (df.close - df.low) <= 0.1 * atr(df, V["atr_n"])
    return {"long_giris": yak, "long_cikis": pd.Series(True, index=df.index)}
_reg("d-kartlar#668.1", s_668_1, "Eşik 0.1xATR(14); yön kartta belirsiz, long varsayıldı (dip kapanış sonrası); 'sonraki seans getirisi' = 1 bar tutup çık.")


def s_686_3(df):
    ic = ic_mum(df).shift(1, fill_value=False)
    return {"long_giris": ic & (df.close > df.high.shift(2)), "short_giris": ic & (df.close < df.low.shift(2))}
_reg("d-kartlar#686.3", s_686_3, "Kırılım = iç mumun önceki (ana) mumunun high/low'unun kapanışla kırılması; karşı seviye stopu kodlanamadı, varsayılan stop.")


def s_694_1(df):
    r = (df.high - df.low).replace(0, np.nan)
    st = doji(df) & (((df.high - df.close) <= 0.1 * r) | ((df.close - df.low) <= 0.1 * r))
    st = st.shift(1, fill_value=False)
    return {"long_giris": st & (df.close > df.high.shift(1)), "short_giris": st & (df.close < df.low.shift(1))}
_reg("d-kartlar#694.1", s_694_1, "doji oranı 0.1 (ortak varsayılan); kapanış aralığın üst/alt %10'unda (kartta); sonraki mumun doji high/low'unu kapanışla kırması yönünde giriş.")


def s_698_3(df):
    return {"long_giris": cekic(df) & doji(df)}
_reg("d-kartlar#698.3", s_698_3, "Yusufçuk = ortak.cekic (oran 2.0) & doji (0.1); 'düşüş sonrası' bağlamı tanımsız, uygulanmadı; yalnız long." )


def s_698_5(df):
    hp = df.volume > df.volume.shift(1).rolling(V["hacim_n"]).mean()
    return {"long_giris": (boga_yutan(df) | cekic(df)) & hp, "short_giris": (ayi_yutan(df) | kayan_yildiz(df)) & hp}
_reg("d-kartlar#698.5", s_698_5, "'ortalamanın üzerinde hacim' = 1.0x 20 bar ortalaması; hedef 'birkaç ATR' sayısı yok, uygulanmadı." + _kisa())


def s_704_2(df):
    u, m, l = bollinger(df.close, V["bb_n"], V["bb_k"]); bw = (u - l) / m; gen = bw > bw.shift(1)
    return {"long_giris": (df.close > u) & gen, "short_giris": (df.close < l) & gen}
_reg("d-kartlar#704.2", s_704_2, "BB 20/2.0; kapanış bant dışı ve bant genişliği önceki bardan büyük.")


def s_744_4(df):
    yakin = df.high.shift(1) >= 0.99 * df.high.shift(1).rolling(V["kanal_n"]).max()
    return {"short_giris": ayi_yutan(df) & yakin}
_reg("d-kartlar#744.4", s_744_4, "Yalnız ayı yutan short; 'son yeni zirve' = önceki 20 bar (kanal_n) en yüksek high, %1 içinde (kartta); 'yükselen trend' bağlamı tanımsız, uygulanmadı.")


def s_753_1(df):
    d = df.close - df.close.shift(V["mom_n"]); b = V["atr_kat"] * atr(df, V["atr_n"])
    return {"short_giris": d > b, "long_giris": d < -b}
_reg("d-kartlar#753.1", s_753_1, "'kısa sürede' = mom_n=20 bar, 'belirli ATR katı' = atr_kat 2.0 x ATR(14) (VARSAYILAN); aşırı hareketin tersine giriş.")


def s_756_0(df):
    return {"long_giris": df.close > df.high.shift(1), "short_giris": df.close < df.low.shift(1)}
_reg("d-kartlar#756.0", s_756_0, "Önceki barın high/low'unun kapanışla kırılması (stop-emir yerine kapanış); 5-10 pip hedef (%0.5-1) giriş fiyatı gerektirdiği için kodlanamadı, varsayılan stop/çıkış.")


def s_788_0(df):
    a = V["atr_kat"] * atr(df, V["atr_n"])
    ld = pivot_dip(df, V["pivot_n"]).ffill(); lt = pivot_tepe(df, V["pivot_n"]).ffill()
    return {"long_giris": _kenar(df.close > ld + a), "short_giris": _kenar(df.close < lt - a)}
_reg("d-kartlar#788.0", s_788_0, "Eşik ATR'ye bağlı (kartta): atr_kat 2.0 x ATR(14); son dip/tepe = onaylı pivot (pivot_n=5).")


def s_795_2(df):
    yuk = (df.close.shift(1) - df.close.shift(11)) > 2 * atr(df, V["atr_n"]).shift(1)
    dus = (df.close.shift(11) - df.close.shift(1)) > 2 * atr(df, V["atr_n"]).shift(1)
    ic = ic_mum(df)
    return {"short_giris": yuk & ic, "long_giris": dus & ic}
_reg("d-kartlar#795.2", s_795_2, "10 mum ve 2xATR kartta (örn.); ATR(14); aşırı hareket önceki barda biter, sonraki mum iç mum ise tersine giriş." + _kisa())


def s_853_1(df):
    ic = ic_mum(df).shift(1, fill_value=False)
    return {"short_giris": ic & (df.high > df.high.shift(2)) & (df.close < df.high.shift(2)),
            "long_giris": ic & (df.low < df.low.shift(2)) & (df.close > df.low.shift(2))}
_reg("d-kartlar#853.1", s_853_1, "İç mumdan sonraki mum ana mumun high/low'unu fitille aşıp kapanışı aralık içine döndürürse ters yönde giriş (tek mumda).")


def s_859_0(df):
    _, lo = donchian(df.assign(low=df.low), 5)
    return {"long_giris": df.low < lo, "long_cikis": pd.Series(True, index=df.index)}
_reg("d-kartlar#859.0", s_859_0, "Yalnız long; yeni 5 günlük düşük = low < önceki 5 barın en düşüğü; kapanışta alım yerine sonraki açılış (motor); çıkış 1 gün sonra (1 hafta alternatifi kodlanmadı).")


def s_859_1(df):
    u, _ = donchian(df, 10)
    return {"short_giris": (df.close < sma(df.close, 200)) & (df.high > u)}
_reg("d-kartlar#859.1", s_859_1, "Yalnız short (kart 'short ya da alımdan kaçınma' diyor); yeni 10 günlük zirve = high > önceki 10 bar en yüksek; 200 SMA altı.")


def s_859_2(df):
    _, lo = donchian(df, 10)
    return {"long_giris": df.low < lo}
_reg("d-kartlar#859.2", s_859_2, "Yeni 10 günlük düşük = low < önceki 10 barın en düşüğü; yalnız long; trend filtresi kartta isteğe bağlı test, uygulanmadı.")


def s_859_3(df):
    u, lo = donchian(df, 10)
    return {"long_giris": df.low < lo, "short_giris": df.high > u}
_reg("d-kartlar#859.3", s_859_3, "10 bar yeni düşük long, yeni yüksek short." + _kisa())


def s_861_0(df):
    m = sma(df.close, V["ma_cok_uzun"]); z = (df.close - m) / df.close.rolling(V["ma_cok_uzun"]).std()
    return {"long_giris": z < -V["bb_k"], "short_giris": z > V["bb_k"]}
_reg("d-kartlar#861.0", s_861_0, "'Doğal fiyat' = 200 SMA (VARSAYILAN ma_cok_uzun), sapma eşiği = 2.0 standart sapma (bb_k); çıkış kartta yok, varsayılan.")


def s_903_0(df):
    r = rsi(df.close, V["rsi_n"])
    return {"long_giris": yukari_kesti(r, 30), "short_giris": asagi_kesti(r, 70)}
_reg("d-kartlar#903.0", s_903_0, "RSI(14) 30'u yukarı kesince long, 70'i aşağı kesince short.")


def s_903_1(df):
    r = rsi(df.close, V["rsi_n"]); u, lo = donchian(df, 10)
    return {"long_giris": yukari_kesti(r, 60), "short_giris": asagi_kesti(r, 40),
            "long_cikis": (df.close < lo) | (r < 40), "short_cikis": (df.close > u) | (r > 60)}
_reg("d-kartlar#903.1", s_903_1, "RSI(14); 10 barlık takip stopu kapanış bazlı çıkış olarak (önceki 10 bar en düşük/yüksek), ayrıca RSI 40/60 karşı geçişinde çık; motorun varsayılan ATR stopu da aktif.")


def s_903_4(df):
    r = rsi(df.close, 9)
    return {"short_giris": yukari_kesti(r, 70), "long_giris": asagi_kesti(r, 30)}
_reg("d-kartlar#903.4", s_903_4, "RSI(9); aşırı bölgeye giriş (70'i yukarı/30'u aşağı kesme) anında ters yönde işlem; sabit hedef sayısı yok, varsayılan." + _kisa())


def s_919_0(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"]); b, a = _uyumsuz(df, k)
    n = V["n_bar"]
    return {"long_giris": (b.rolling(n).max() > 0) & yukari_kesti(k, d), "short_giris": (a.rolling(n).max() > 0) & asagi_kesti(k, d)}
_reg("d-kartlar#919.0", s_919_0, "Stokastik (14,3); uyumsuzluk onaylı pivotlarla (pivot_n=5), sinyal çizgisi kesişiminin son n_bar=20 bar içindeki uyumsuzluğu teyit etmesi (pencere VARSAYILAN).")


def s_922_5(df):
    return {"long_giris": cekic(df) & (df.volume > V["hacim_kat"] * df.volume.shift(1).rolling(V["hacim_n"]).mean())}
_reg("d-kartlar#922.5", s_922_5, "Alt gölge = ortak.cekic (oran 2.0), hacim 1.5x 20 bar ortalaması; 'sonraki mumun ilk seviyesi' tanımsız, sinyal bar kapanışında giriş." + _kisa())


def s_954_0(df):
    u, _ = donchian(df, V["kanal_n"])
    return {"long_giris": (df.close > u) & (df.volume > V["hacim_kat"] * df.volume.shift(1).rolling(20).mean())}
_reg("d-kartlar#954.0", s_954_0, "N = kanal_n 20; hacim > 1.5x önceki 20 mum ortalaması (kat VARSAYILAN); yalnız long.")


def s_962_0(df):
    return {"long_giris": cekic(df) & doji(df), "short_giris": kayan_yildiz(df) & doji(df)}
_reg("d-kartlar#962.0", s_962_0, "Dragonfly = cekic&doji, mezar taşı = kayan_yildiz&doji (oran 2.0, doji 0.1); 'trend sonrası' bağlamı tanımsız, uygulanmadı.")


def s_967_0(df):
    m, sg, _ = macd(df.close, *V["macd"])
    return {"long_giris": yukari_kesti(m, 0) & (m > sg), "short_giris": asagi_kesti(m, 0) & (m < sg)}
_reg("d-kartlar#967.0", s_967_0, "MACD (12,26,9); sıfır geçişi anında MACD sinyal çizgisinin doğru tarafında olması şartı.")


def _tavan(n, kdf=3):
    def f(df):
        u, _ = donchian(df, n)
        kir = (df.close > u) & (df.volume > df.volume.shift(1).rolling(V["hacim_n"]).mean())
        L = u.shift(kdf)
        ok = kir.shift(kdf, fill_value=False)
        for j in range(kdf): ok = ok & (df.close.shift(j) >= L)
        return {"long_giris": ok}
    return f
_reg("d-kartlar#973.0", _tavan(252), "52 hafta = 252 bar (973.5 kartındaki sayı); tavan = kırılan seviye; sonraki 3 mum kapanışı tavanın altına inmez; hacim > 1.0x 20 bar ortalaması ('ortalama üstü', hacim_n VARSAYILAN); stop kutu tabanı kodlanamadı.")
_reg("d-kartlar#973.5", _tavan(200), "Son 200 bar zirvesi (kartta örn.), sonraki 3 mum tavan üstünde; hacim > 1.0x 20 bar ort. (973.0'dan)." + _kisa())


def s_974_2(df):
    m = sma(df.close, V["ma_kisa"])
    return {"long_giris": yukari_kesti(df.close, m), "short_giris": asagi_kesti(df.close, m)}
_reg("d-kartlar#974.2", s_974_2, "MA tipi/periyodu kartta yok: SMA(20) (VARSAYILAN ma_kisa); kapanışın MA'yı kesmesi.")


def s_986_5(df):
    hh = df.close.shift(1).rolling(20).max(); ll = df.close.shift(1).rolling(20).min()
    return {"long_giris": df.close > hh, "short_giris": df.close < ll}
_reg("d-kartlar#986.5", s_986_5, "20 bar en yüksek/en düşük kapanış (önceki 20 bar, bu bar hariç); çıkış kartta yok, varsayılan.")


def s_997_0(df):
    u, lo = donchian(df, 250)
    return {"long_giris": df.close > u, "short_giris": df.close < lo}
_reg("d-kartlar#997.0", s_997_0, "250 barlık yeni zirve (close > önceki 250 bar en yüksek high) long, yeni dip short ('veya short adayı' seçeneği).")


def s_1023_1(df):
    k, _ = stoch(df, V["sto_k"], V["sto_d"]); _, sg, _ = macd(df.close, *V["macd"])
    return {"long_giris": _kenar((k >= 20) & (k <= 40) & (sg > 0)), "short_giris": _kenar((k >= 60) & (k <= 80) & (sg < 0))}
_reg("d-kartlar#1023.1", s_1023_1, "Stokastik (14,3) %K 20-40 (long) / 60-80 (short), MACD sinyal çizgisi sıfırın aynı tarafında; 'onay mumu' ve 'trend yönündeki geri çekilme' tanımsız, uygulanmadı." + _kisa())


def s_1029_5(df):
    ic = ic_mum(df).shift(1, fill_value=False)
    return {"long_giris": ic & (df.close > df.high.shift(1)), "short_giris": ic & (df.close < df.low.shift(1))}
_reg("d-kartlar#1029.5", s_1029_5, "İç günün high/low'unun kapanışla kırılması yönünde giriş.")


def s_1029_6(df):
    ic = ic_mum(df).shift(1, fill_value=False)
    return {"long_giris": ic & (df.close > df.high.shift(2)), "short_giris": ic & (df.close < df.low.shift(2))}
_reg("d-kartlar#1029.6", s_1029_6, "Kırılım seviyesi iç barın önceki (ana) barının high/low'u; hedef/stop 'kısa' sayı yok, varsayılan." + _kisa())


def s_1030_0(df):
    h = pivot_tepe(df, 2).ffill(); l = pivot_dip(df, 2).ffill()
    return {"long_giris": yukari_kesti(df.close, h), "short_giris": asagi_kesti(df.close, l)}
_reg("d-kartlar#1030.0", s_1030_0, "Fraktal swing 2 bar (kartta), onaylı pivot; son swing yüksek/düşüğün kapanışla kırılması = yapı kırılımı.")


def s_1033_0(df):
    p = df.volume > 2 * df.volume.shift(1).rolling(20).mean()
    return {"long_giris": p & (df.close > df.open), "short_giris": p & (df.close < df.open)}
_reg("d-kartlar#1033.0", s_1033_0, "Hacim > 2x önceki 20 mum ortalaması (kartta); patlama mumu yönünde giriş.")


def s_1073_5(df):
    r = rsi(df.close, V["rsi_n"]); b, a = _uyumsuz(df, r); rng = adx(df, V["adx_n"])[0] < V["adx_esik"]
    return {"long_giris": b & rng, "short_giris": a & rng}
_reg("d-kartlar#1073.5", s_1073_5, "Osilatör RSI(14); 'range' rejimi = ADX(14) < 25 (VARSAYILAN); uyumsuzluk onaylı pivotlarla (pivot_n=5) onay anında karşı yönde giriş.")


def s_1114_0(df):
    t = (df.high.rolling(9).max() + df.low.rolling(9).min()) / 2; k = (df.high.rolling(26).max() + df.low.rolling(26).min()) / 2
    return {"long_giris": yukari_kesti(t, k), "short_giris": asagi_kesti(t, k)}
_reg("d-kartlar#1114.0", s_1114_0, "Tenkan 9, Kijun 26 (kartta): (en yüksek+en düşük)/2.")


def s_1124_0(df):
    u, m, l = bollinger(df.close, V["bb_n"], V["bb_k"]); bw = (u - l) / m
    sq = (bw <= bw.rolling(V["n_bar"]).quantile(0.2)).shift(1, fill_value=False)
    du, dl = donchian(df, V["kanal_n"])
    return {"long_giris": sq & (df.close > du), "short_giris": sq & (df.close < dl)}
_reg("d-kartlar#1124.0", s_1124_0, "BB genişliği (20/2.0) son n_bar=20 barın en dar %20'sinde (kartta %20); aralık sınırı = önceki kanal_n=20 bar high/low, kapanışla kırılım; stop karşı kenar kodlanamadı, varsayılan.")


def s_1112_2(df):
    r = rsi(df.close, V["rsi_n"])
    return {"short_giris": yukari_kesti(r, 70), "long_giris": asagi_kesti(r, 30)}
_reg("d-kartlar#1112.2", s_1112_2, "RSI(14); 70/30 aşırı bölgeye giriş anında ters yön." + _kisa())


def s_942_5(df):
    b = govde(df) > V["atr_kat"] * atr(df, V["atr_n"]).shift(1)
    return {"short_giris": b & (df.close > df.open), "long_giris": b & (df.close < df.open)}
_reg("d-kartlar#942.5", s_942_5, "'ATR'nin çok üstünde' = gövde > 2.0 x ATR(14) (atr_kat VARSAYILAN); mumun tersine giriş." + _kisa())


def s_1125_6(df):
    u, lo = donchian(df, V["kanal_n"]); hp = df.volume > V["hacim_kat"] * df.volume.shift(1).rolling(V["hacim_n"]).mean()
    return {"long_giris": hp & (df.close > u), "short_giris": hp & (df.close < lo)}
_reg("d-kartlar#1125.6", s_1125_6, "Hacim patlaması 1.5x 20 bar ort.; yeni yüksek/düşük = önceki 20 bar high/low kırılımı (VARSAYILAN)." + _kisa())


def s_892_1(df):
    ic = ic_mum(df).shift(1, fill_value=False)
    return {"long_giris": ic & (df.close > df.high.shift(1)), "short_giris": ic & (df.close < df.low.shift(1))}
_reg("d-kartlar#892.1", s_892_1, "Kırılım = iç mumun high/low'unun kapanışla kırılması; stop iç mumun karşı ucu kodlanamadı, varsayılan stop.")


def s_1092_2(df):
    m = sma(df.close, 200); z = (df.close - m) / df.close.rolling(200).std()
    return {"long_giris": z < -V["bb_k"], "short_giris": z > V["bb_k"], "long_cikis": df.close >= m, "short_cikis": df.close <= m}
_reg("d-kartlar#1092.2", s_1092_2, "200 SMA; sapma eşiği = 2.0 standart sapma (bb_k VARSAYILAN, kartta 'ör.'); çıkış ortalama seviyesi.")


# ---------------- KODLANMADI ----------------
_K = {
"596.2": "rejim ve Tenkan/Kijun periyodu kartta yok",
"596.6": "Ichimoku periyodu kartta yok",
"604.0": "saat penceresi", "620.0": "vadeli verisi yok", "620.1": "çoklu varlık",
"625.0": "filtre: giriş yok",
"625.1": "kırılım yönü kartta tanımsız (sıkışma çıkışı yönsüz)",
"629.1": "tetik 'kapanış altına dönüş' tanımsız",
"629.3": "olay sonrası yön/giriş tanımsız",
"630.0": "mekanikleştirilemiyor: confluence ve dönüş/kırılım seçeneği tanımsız",
"630.1": "filtre: giriş yok",
"630.4": "mekanikleştirilemiyor: günlük pivot ve onay tanımsız",
"631.0": "filtre: giriş yok (üst zaman dilimi)", "631.3": "filtre: giriş yok",
"635.0": "vadeli verisi yok",
"644.7": "çıkış kuralı: giriş yok", "645.1": "filtre: giriş yok", "645.3": "çıkış kuralı: giriş yok",
"645.4": "saat penceresi", "647.0": "filtre: giriş yok", "647.1": "çoklu varlık",
"647.4": "kartta tam tanım yok (kural mekanikleştirilemiyor)",
"658.3": "saat penceresi", "658.5": "saat penceresi", "659.0": "çoklu varlık",
"662.1": "saat penceresi", "662.2": "saat penceresi",
"664.0": "filtre: giriş yok", "664.1": "filtre: giriş yok", "668.0": "saat penceresi",
"668.4": "çoklu varlık", "668.5": "saat penceresi",
"669.5": "Ichimoku periyodu kartta yok ve üst zaman dilimi filtresi",
"674.3": "çoklu varlık", "681.3": "saat penceresi",
"683.2": "çıkış/yönetim kuralı: giriş yok", "686.0": "çıkış kuralı: giriş yok", "686.1": "çıkış kuralı: giriş yok",
"686.4": "üst zaman dilimi trend tanımı yok",
"689.0": "çoklu varlık", "693.0": "saat penceresi",
"693.4": "filtre: giriş yok",
"694.2": "mekanikleştirilemiyor: pivot formülü ve tepki tanımı yok",
"694.3": "saat penceresi", "699.0": "çoklu varlık",
"704.0": "üst zaman dilimi onayı, giriş yok", "717.0": "saat penceresi", "717.2": "saat penceresi",
"735.0": "filtre: giriş yok", "744.6": "eşikler ve ters formasyon tanımsız",
"745.3": "çoklu varlık",
"758.0": "filtre: giriş yok (bulut periyodu kartta yok)",
"760.1": "vadeli verisi yok", "761.6": "üst zaman dilimi trend tanımı yok",
"768.6": "çoklu varlık", "776.1": "filtre: giriş yok", "779.1": "çoklu varlık",
"781.1": "filtre: giriş yok", "782.1": "filtre: giriş yok (risk kuralı)", "787.1": "filtre: giriş yok",
"788.3": "geri dönüş penceresi tanımsız", "788.4": "saat penceresi",
"807.7": "saat penceresi",
"808.3": "kırılım yönü tanımsız",
"813.2": "eşik/bekleme koşulları tanımsız",
"819.0": "etiket/özellik: giriş yok",
"819.3": "Camarilla formülü kartta yok",
"819.4": "mekanikleştirilemiyor: pivot ve tek dokunma tanımı yok",
"820.1": "filtre: giriş yok (risk kuralı)",
"821.1": "mekanikleştirilemiyor: pivot formülü yok, rastgele kıyas",
"821.2": "saat penceresi", "821.3": "saat penceresi",
"828.2": "emir geçerlilik kuralı: giriş yok", "829.3": "çıkış kuralı: giriş yok", "829.5": "saat penceresi",
"829.6": "filtre: giriş yok", "831.2": "filtre: giriş yok", "832.4": "çoklu varlık",
"836.0": "kesin formül yok, mekanikleştirilemiyor",
"844.0": "kırılım tetiği tanımsız", "844.2": "'uzun süre' tanımsız", "844.3": "formasyon kuralı belirsiz, mekanikleştirilemiyor",
"846.4": "saat penceresi", "846.5": "saat penceresi", "854.0": "saat penceresi",
"854.1": "'momentum zayıflaması' tanımsız",
"857.0": "açılış boşluğunda giriş: sinyal barı kapanışında bilinemez (motor sonraki bar açılışında girer)",
"857.1": "çoklu varlık", "857.2": "açılış boşluğunda giriş: sinyal barı kapanışında bilinemez",
"859.4": "N tanımsız",
"863.2": "Hilbert/sinewave formülü kartta yok",
"864.3": "saat penceresi", "867.0": "vadeli verisi yok", "869.0": "saat penceresi",
"873.4": "çıkış kuralı: giriş yok", "875.1": "çoklu varlık",
"892.0": "filtre: giriş yok", "899.0": "filtre: giriş yok", "899.3": "risk kuralı: giriş yok",
"902.0": "haftalık pivot formülü kartta yok",
"917.0": "saat penceresi", "917.2": "saat penceresi", "917.3": "Camarilla formülü kartta yok",
"919.4": "osilatör kartta belirtilmemiş",
"921.2": "saat penceresi", "922.0": "saat penceresi", "922.2": "onay mantığı tanımsız",
"926.0": "saat penceresi", "927.0": "saat penceresi", "927.2": "filtre: giriş yok",
"929.0": "Ichimoku periyodu kartta yok ve üst zaman dilimi filtresi",
"929.1": "Senkou/bulut periyodu kartta yok",
"929.6": "Ichimoku periyodu kartta yok",
"934.0": "çoklu zaman dilimi mum rengi",
"942.3": "vadeli verisi yok",
"945.5": "üst zaman dilimi trend tanımı yok",
"948.0": "'birkaç' ve 'çok altında' eşikleri tanımsız",
"948.1": "kural kitapta kesin tanımlanmamış, mekanikleştirilemiyor",
"948.5": "saat penceresi", "954.6": "saat penceresi", "961.3": "saat penceresi",
"962.1": "eşikler tanımsız", "962.4": "N ve k eşikleri tanımsız", "963.5": "saat penceresi",
"967.1": "trend ve giriş zamanlaması tanımsız", "967.2": "giriş değil, ML özelliği",
"972.3": "filtre: giriş yok (risk kuralı)",
"976.0": "çıkış kuralı: giriş yok", "976.1": "risk/stop kuralı: giriş yok", "976.2": "çıkış kuralı: giriş yok",
"976.6": "çıkış kuralı: giriş yok", "977.1": "saat penceresi", "986.0": "saat penceresi",
"990.0": "çoklu varlık", "994.5": "saat penceresi (takvim)",
"995.3": "filtre: giriş yok", "995.4": "kırılım seviyesi tanımsız", "995.5": "saat penceresi",
"997.1": "filtre: giriş yok",
"1009.5": "vadeli verisi yok", "1011.1": "saat penceresi", "1011.2": "saat penceresi",
"1022.2": "filtre: giriş yok", "1022.4": "saat penceresi",
"1023.0": "filtre: giriş yok", "1025.0": "saat penceresi",
"1029.1": "çıkış kuralı: giriş yok",
"1030.1": "filtre: giriş yok", "1030.3": "saat penceresi",
"1032.0": "filtre: giriş yok", "1032.4": "saat penceresi", "1032.6": "etiket: giriş yok",
"1034.4": "saat penceresi (takvim)",
"1041.1": "filtre: giriş yok", "1041.2": "çıkış kuralı: giriş yok",
"1048.4": "sayım eşiği tanımsız", "1051.0": "çoklu varlık",
"1056.1": "pivot formülü kartta yok", "1056.2": "filtre: giriş yok", "1056.3": "filtre: giriş yok (onay)",
"1057.0": "saat penceresi (takvim)", "1062.0": "çoklu varlık", "1062.2": "çoklu varlık",
"1063.0": "Ichimoku periyodu kartta yok", "1068.0": "filtre: giriş yok", "1073.0": "çoklu varlık",
"1075.0": "saat penceresi (takvim)", "1075.3": "saat penceresi (takvim)",
"1078.0": "pozisyon yönetimi: giriş yok", "1080.0": "saat penceresi (takvim)", "1086.0": "saat penceresi",
"1086.2": "çıkış kuralı karşılaştırması: giriş yok", "1090.1": "filtre: giriş yok",
"1091.1": "yön yok, mekanikleştirilemiyor", "1091.7": "filtre/seviye: giriş yok",
"1092.0": "saat penceresi (takvim)", "1099.5": "filtre/etiket: giriş yok",
"1100.4": "çıkış kuralı: giriş yok", "1112.1": "filtre: giriş yok", "1113.1": "filtre: giriş yok",
"1114.1": "trend ve eşik tanımsız", "1115.1": "vadeli verisi yok",
"1119.5": "onay mumu ve gün seviyesi tanımsız", "1128.0": "tampon tanımsız", "1128.1": "saat penceresi",
"1140.3": "çoklu varlık",
}
for k, v in _K.items(): KODLANMADI["d-kartlar#" + k] = v
