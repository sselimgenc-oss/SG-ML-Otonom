from ortak import *
import re
STRATEJILER, KODLANMADI, NOT = {}, {}, {}
KISA = "kart kısa zaman dilimi (1m/5m/15m)"


def kart(id_, not_="", kisa=False):
    def d(f):
        STRATEJILER[id_] = f
        NOT[id_] = (not_ + ("; " if not_ and kisa else "") + (KISA if kisa else "")).strip()
        return f
    return d


def sh(s, k): return s.shift(k, fill_value=False)


def _gun(df):
    """Önceki takvim gününün OHLC'si (gün başında bilinir); 1d veride önceki bar."""
    d = df.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    p = d.shift(1).reindex(df.index.normalize())
    p.index = df.index
    return p


def _renko(df, k):
    a = atr(df).to_numpy(); c = df.close.to_numpy(float); n = len(c)
    up = np.zeros(n, bool); dn = np.zeros(n, bool); base = np.nan; d = 0
    for i in range(n):
        if np.isnan(a[i]): continue
        box = k * a[i]
        if np.isnan(base): base = c[i]; continue
        if d >= 0:
            if c[i] >= base + box:
                base += int((c[i] - base) // box) * box; d = 1
            elif d == 1 and c[i] <= base - 2 * box:
                base -= int((base - c[i]) // box) * box; d = -1; dn[i] = True
            elif d == 0 and c[i] <= base - box:
                base -= int((base - c[i]) // box) * box; d = -1
        else:
            if c[i] <= base - box:
                base -= int((base - c[i]) // box) * box
            elif c[i] >= base + 2 * box:
                base += int((c[i] - base) // box) * box; d = 1; up[i] = True
    return pd.Series(up, index=df.index), pd.Series(dn, index=df.index)


def _fvg(df, mod, tr_up=None, tr_dn=None):
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close")); n = len(c)
    L = np.zeros(n, bool); S = np.zeros(n, bool); bz = None; sz = None
    tu = np.ones(n, bool) if tr_up is None else tr_up.fillna(False).to_numpy(bool)
    td = np.ones(n, bool) if tr_dn is None else tr_dn.fillna(False).to_numpy(bool)
    for i in range(2, n):
        if bz is not None:
            bot, top = bz; mid = (bot + top) / 2
            if (mod == "orta" and l[i] <= bot) or (mod != "orta" and c[i] < bot): bz = None
            else:
                ok = (l[i] <= mid and c[i] > mid) if mod == "mid" else ((l[i] <= top and c[i] > o[i]) if mod == "devam" else (l[i] <= mid))
                if ok and tu[i]: L[i] = True; bz = None
        if sz is not None and mod != "orta":
            lo, hi = sz; mid = (lo + hi) / 2
            if c[i] > hi: sz = None
            else:
                ok = (h[i] >= mid and c[i] < mid) if mod == "mid" else (h[i] >= lo and c[i] < o[i])
                if ok and td[i]: S[i] = True; sz = None
        if l[i] > h[i - 2]: bz = (h[i - 2], l[i])
        if h[i] < l[i - 2]: sz = (h[i], l[i - 2])
    return pd.Series(L, index=df.index), pd.Series(S, index=df.index)


def _ada(df, maxlen):
    o, h, l = (df[x].to_numpy(float) for x in ("open", "high", "low")); n = len(o)
    gu = np.zeros(n, bool); gd = np.zeros(n, bool)
    gu[1:] = o[1:] > h[:-1]; gd[1:] = o[1:] < l[:-1]
    S = np.zeros(n, bool); L = np.zeros(n, bool)
    for t in range(2, n):
        if gd[t]:
            for j in range(1, maxlen + 1):
                s = t - j
                if s < 1: break
                if gu[s] and l[s:t].min() > h[s - 1]: S[t] = True; break
        if gu[t]:
            for j in range(1, maxlen + 1):
                s = t - j
                if s < 1: break
                if gd[s] and h[s:t].max() < l[s - 1]: L[t] = True; break
    return pd.Series(L, index=df.index), pd.Series(S, index=df.index)


def _sap_donus(df, ma, k):
    """Ortalamadan k*ATR uzaklaşıp bandın dışında kapanış: ters yönde giriş."""
    a = atr(df); c = df.close
    return asagi_kesti(c, ma - k * a), yukari_kesti(c, ma + k * a)


# ---------------------------------------------------------------- c-kartlar
@kart("c-kartlar#51.5", "N=n_bar, ATR katı=atr_kat (kartta yok); geri çekilme %38-50 (karttaki örnek); onay: dönüş mumu close>open / close<open; ilk geri çekilme = koşulun ilk bar'ı", True)
def s_c51_5(df):
    n = V["n_bar"]; k = V["atr_kat"]; a = atr(df)
    hh = df.high.rolling(n).max(); ll = df.low.rolling(n).min(); mv = hh - ll
    ih = df.high.rolling(n).apply(np.argmax, raw=True); il = df.low.rolling(n).apply(np.argmin, raw=True)
    up = (mv > k * a) & (ih > il); dn = (mv > k * a) & (il > ih)
    lc = up & (df.low <= hh - 0.38 * mv) & (df.close >= hh - 0.5 * mv) & (df.close > df.open)
    sc = dn & (df.high >= ll + 0.38 * mv) & (df.close <= ll + 0.5 * mv) & (df.close < df.open)
    return {"long_giris": lc & ~sh(lc, 1), "short_giris": sc & ~sh(sc, 1)}


@kart("c-kartlar#57.1", "kutu=atr_kat*ATR (kartta 'belirli kat'); kırılım filtreleri kartta tanımsız, uygulanmadı; Renko dönüşü 2 kutu")
def s_c57_1(df):
    up, dn = _renko(df, V["atr_kat"])
    return {"long_giris": up, "short_giris": dn}


@kart("c-kartlar#58.0", "trend: sma(ma_uzun) eğimi (kartta yok); dokunuş = low<=alt / high>=üst Donchian(kanal_n); çıkış karşıt bant", True)
def s_c58_0(df):
    ust, alt = donchian(df, V["kanal_n"]); ma = sma(df.close, V["ma_uzun"])
    return {"long_giris": (ma > ma.shift(1)) & (df.low <= alt), "short_giris": (ma < ma.shift(1)) & (df.high >= ust),
            "long_cikis": df.high >= ust, "short_cikis": df.low <= alt}


@kart("c-kartlar#58.2", "yeni dip/tepe = bir önceki bardan düşük/yüksek; stop desen ekstremi yerine motor varsayılanı (2 ATR)")
def s_c58_2(df):
    lg = (df.low.shift(1) < df.low.shift(2)) & (df.low >= df.low.shift(1)) & (df.close > df.high.shift(1))
    sg = (df.high.shift(1) > df.high.shift(2)) & (df.high <= df.high.shift(1)) & (df.close < df.low.shift(1))
    return {"long_giris": lg, "short_giris": sg}


@kart("c-kartlar#59.2", "son zirve/dip = onaylı pivot (pivot_n)")
def s_c59_2(df):
    dis = (df.high > df.high.shift(1)) & (df.low < df.low.shift(1))
    ph = pivot_tepe(df, V["pivot_n"]).ffill(); pl = pivot_dip(df, V["pivot_n"]).ffill()
    return {"long_giris": dis & (df.close > ph), "short_giris": dis & (df.close < pl)}


def _ic_ardisik(df):
    ic = ic_mum(df)
    mh = df.high.where(~ic).ffill(); ml = df.low.where(~ic).ffill()
    iki = sh(ic, 1) & sh(ic, 2)
    return iki & (df.close > mh.shift(1)), iki & (df.close < ml.shift(1))


@kart("c-kartlar#59.4", "'üst üste' = en az 2 ardışık iç bar; sınır = ilk iç barın önceki (ana) barı", True)
def s_c59_4(df):
    l, s = _ic_ardisik(df)
    return {"long_giris": l, "short_giris": s}


@kart("c-kartlar#59.5", "geçerli pivot = onaylı pivot (pivot_n); hedef/stop kartta kısa/pivota yakın: motor varsayılanı", True)
def s_c59_5(df):
    ph = pivot_tepe(df, V["pivot_n"]).ffill(); pl = pivot_dip(df, V["pivot_n"]).ffill()
    return {"long_giris": yukari_kesti(df.close, ph), "short_giris": asagi_kesti(df.close, pl)}


@kart("c-kartlar#68.0", "trend filtresi = close>sma(ma_uzun) (kartta 'önceden tanımlı trend'); orta noktadan dönüş = low<=orta & close>orta", True)
def s_c68_0(df):
    ma = sma(df.close, V["ma_uzun"])
    l, s = _fvg(df, "mid", df.close > ma, df.close < ma)
    return {"long_giris": l, "short_giris": s}


@kart("c-kartlar#69.0", "MA=sma(ma_kisa), bant=atr_kat*ATR; sinyal = kapanışın banda ilk çıkışı")
def s_c69_0(df):
    ma = sma(df.close, V["ma_kisa"]); a = atr(df); k = V["atr_kat"]
    return {"long_giris": yukari_kesti(df.close, ma + k * a), "short_giris": asagi_kesti(df.close, ma - k * a)}


@kart("c-kartlar#69.2", "N=kanal_n; kırılım son N bar içinde olmuş olmalı; stokastik sto_k/sto_d")
def s_c69_2(df):
    ust, alt = donchian(df, V["kanal_n"]); n = V["kanal_n"]
    ru = (df.close > ust).astype(float).rolling(n).max() > 0; rd = (df.close < alt).astype(float).rolling(n).max() > 0
    k, d = stoch(df, V["sto_k"], V["sto_d"])
    return {"long_giris": yukari_kesti(k, d) & ru, "short_giris": asagi_kesti(k, d) & rd}


@kart("c-kartlar#69.4", "MA=sma(ma_kisa); band %1 (kart); 'range belirtisi' = bandı aşıp bant içinde kapanış; yatay piyasa = ADX<adx_esik (kartta yok)")
def s_c69_4(df):
    ma = sma(df.close, V["ma_kisa"]); up = ma * 1.01; lo = ma * 0.99; rng = adx(df, V["adx_n"])[0] < V["adx_esik"]
    return {"long_giris": rng & (df.low <= lo) & (df.close > lo), "short_giris": rng & (df.high >= up) & (df.close < up)}


@kart("c-kartlar#78.6", "kesişim aşırı bölgede: long K<sto_alt, short K>sto_ust (20/80 kart)", True)
def s_c78_6(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"])
    return {"long_giris": yukari_kesti(k, d) & (k < V["sto_alt"]), "short_giris": asagi_kesti(k, d) & (k > V["sto_ust"])}


@kart("c-kartlar#82.0", "önceki gün = önceki bar (4h/1d testi); stop/hedef kartta seviye: motor varsayılanı", True)
def s_c82_0(df):
    return {"long_giris": (df.low < df.low.shift(1)) & (df.close > df.low.shift(1)),
            "short_giris": (df.high > df.high.shift(1)) & (df.close < df.high.shift(1))}


@kart("c-kartlar#86.3", "çekiç oran=2.0 (ortak varsayılanı); düşüş = close[t-2] < close[t-2-mom_n]; teyit close>close[t-1]; yalnız long")
def s_c86_3(df):
    ch = sh(cekic(df), 1)
    return {"long_giris": ch & (df.close.shift(2) < df.close.shift(2 + V["mom_n"])) & (df.close > df.close.shift(1))}


@kart("c-kartlar#93.3", "bant: bb_n/bb_k; dışarıdaki kapanıştan sonra içeri kapanış", True)
def s_c93_3(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    return {"long_giris": (df.close.shift(1) < lo.shift(1)) & (df.close >= lo),
            "short_giris": (df.close.shift(1) > up.shift(1)) & (df.close <= up)}


@kart("c-kartlar#96.2", "güçlü trend = ADX>adx_esik ve +DI/-DI yönü (kartta yok); iç bar yönü = renk; giriş = ana barın ucunun kapanışla kırılması")
def s_c96_2(df):
    ad, pdi, mdi = adx(df, V["adx_n"]); ic = ic_mum(df)
    tu = (ad > V["adx_esik"]) & (pdi > mdi); td = (ad > V["adx_esik"]) & (mdi > pdi)
    return {"long_giris": sh(ic, 1) & sh(tu, 1) & (df.close.shift(1) > df.open.shift(1)) & (df.close > df.high.shift(2)),
            "short_giris": sh(ic, 1) & sh(td, 1) & (df.close.shift(1) < df.open.shift(1)) & (df.close < df.low.shift(2))}


@kart("c-kartlar#98.5", "'trend sonunda yeni zirve' = Donchian(kanal_n) aşımı; yalnız key reversal kolu, genişgövde climax kolu eşiksiz olduğundan yok")
def s_c98_5(df):
    ust, alt = donchian(df, V["kanal_n"])
    return {"short_giris": (df.high > ust) & (df.close < df.close.shift(1)), "long_giris": (df.low < alt) & (df.close > df.close.shift(1))}


@kart("c-kartlar#103.0", "fraktal = 5 mum (2 sol 2 sağ, kart); kırılım = kapanışın son fraktal seviyesini kesmesi")
def s_c103_0(df):
    ph = pivot_tepe(df, 2).ffill(); pl = pivot_dip(df, 2).ffill()
    return {"long_giris": yukari_kesti(df.close, ph), "short_giris": asagi_kesti(df.close, pl)}


@kart("c-kartlar#104.0", "SMA30 (kart); hacim artışı = hacim > sma(hacim,hacim_n); evre girişi = SMA30'u hacimle kesme")
def s_c104_0(df):
    m = sma(df.close, 30); v = df.volume > sma(df.volume, V["hacim_n"])
    return {"long_giris": yukari_kesti(df.close, m) & v, "short_giris": asagi_kesti(df.close, m) & v}


@kart("c-kartlar#104.2", "eşik ATR%50 (kart, önceki bar ATR'si); hacim yüksek = hacim_kat*sma(hacim,hacim_n); gap-fill varyantı yok; etiket Z ama 1d/1h'de seanslı varlıkta anlamlı")
def s_c104_2(df):
    gap = df.open - df.close.shift(1); a = atr(df).shift(1)
    v = df.volume > V["hacim_kat"] * sma(df.volume, V["hacim_n"]).shift(1)
    return {"long_giris": (gap > 0.5 * a) & v, "short_giris": (gap < -0.5 * a) & v}


@kart("c-kartlar#104.3", "MA=sma(ma_kisa); hacim eşiği hacim_kat*sma(hacim,hacim_n)")
def s_c104_3(df):
    ma = sma(df.close, V["ma_kisa"]); v = df.volume > V["hacim_kat"] * sma(df.volume, V["hacim_n"])
    return {"long_giris": yukari_kesti(df.close, ma) & v, "short_giris": asagi_kesti(df.close, ma) & v}


def _sikisma(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); bw = (up - lo) / mid; n = V["n_bar"]
    sq = (bw <= bw.rolling(n).min()).astype(float)
    rec = sq.shift(1).rolling(n).max() > 0
    return {"long_giris": rec & yukari_kesti(df.close, up), "short_giris": rec & asagi_kesti(df.close, lo)}


@kart("c-kartlar#105.0", "sıkışma = bant genişliği son n_bar barın en düşüğü; kırılım son n_bar içinde sıkışma varken bant dışı kapanış")
def s_c105_0(df): return _sikisma(df)


@kart("c-kartlar#118.0", "sıkışma = bant genişliği son n_bar barın en düşüğü (N, yüzdelik kartta yok); kırılım son n_bar içinde sıkışma varken bant dışı kapanış")
def s_c118_0(df): return _sikisma(df)


@kart("c-kartlar#130.1", "sıkışma = bant genişliği son n_bar barın en düşüğü; kırılım son n_bar içinde sıkışma varken bant dışı kapanış")
def s_c130_1(df): return _sikisma(df)


@kart("c-kartlar#108.1", "EMA20/EMA50 (kart: ma_kisa/ma_uzun); trend = EMA20>EMA50; tepki = EMA'ya dokunup (low<=EMA) üstünde kapanış")
def s_c108_1(df):
    e1 = ema(df.close, V["ma_kisa"]); e2 = ema(df.close, V["ma_uzun"]); c = df.close
    lg = (e1 > e2) & (((df.low <= e1) & (c > e1)) | ((df.low <= e2) & (c > e2)))
    sg = (e1 < e2) & (((df.high >= e1) & (c < e1)) | ((df.high >= e2) & (c < e2)))
    return {"long_giris": lg, "short_giris": sg}


@kart("c-kartlar#108.3", "yön belirtilmediği için iki yönlü; giriş = iç barın ana barının ucunu kapanışla kırma; stop karşı uç yerine motor varsayılanı", True)
def s_c108_3(df):
    ic = ic_mum(df)
    return {"long_giris": sh(ic, 1) & (df.close > df.high.shift(2)), "short_giris": sh(ic, 1) & (df.close < df.low.shift(2))}


@kart("c-kartlar#108.4", "fitil>=2*gövde, kapanış mum aralığının ilk/son %30'unda (kart); fitil yönünün tersine giriş")
def s_c108_4(df):
    g = govde(df); rng = df.high - df.low
    alt = df[["open", "close"]].min(axis=1) - df.low; ust = df.high - df[["open", "close"]].max(axis=1)
    return {"long_giris": (rng > 0) & (alt >= 2 * g) & (df.close >= df.low + 0.7 * rng),
            "short_giris": (rng > 0) & (ust >= 2 * g) & (df.close <= df.high - 0.7 * rng)}


@kart("c-kartlar#113.6", "uzun MA=sma(ma_uzun); aşırı satım = RSI(rsi_n)<rsi_alt; koşulun ilk bar'ı; yalnız long")
def s_c113_6(df):
    ma = sma(df.close, V["ma_uzun"]); c = (df.close < ma) & (ma > ma.shift(1)) & (rsi(df.close, V["rsi_n"]) < V["rsi_alt"])
    return {"long_giris": c & ~sh(c, 1)}


@kart("c-kartlar#129.0", "TIP=(sma3(high)+sma3(low)+sma3(close))/3; giriş = 3 ardışık kapanışın TIP üstünde/altında olma durumunun ilk bar'ı; 'sinyal güçlenir' kısmı uygulanmadı")
def s_c129_0(df):
    tip = (sma(df.high, 3) + sma(df.low, 3) + sma(df.close, 3)) / 3
    u = (df.close > tip) & (df.close.shift(1) > tip.shift(1)) & (df.close.shift(2) > tip.shift(2))
    d = (df.close < tip) & (df.close.shift(1) < tip.shift(1)) & (df.close.shift(2) < tip.shift(2))
    return {"long_giris": u & ~sh(u, 1), "short_giris": d & ~sh(d, 1)}


@kart("c-kartlar#129.2", "ada uzunluğu üst sınırı n_bar (kartta yok); gap = açılış önceki bar aralığının dışında; giriş = ters gap barında")
def s_c129_2(df):
    l, s = _ada(df, V["n_bar"]); return {"long_giris": l, "short_giris": s}


@kart("c-kartlar#158.4", "ada uzunluğu üst sınırı n_bar ('birkaç mum'); yalnız yukarı gap + aşağı gap (short); giriş = aşağı gap barı")
def s_c158_4(df):
    l, s = _ada(df, V["n_bar"]); return {"short_giris": s}


@kart("c-kartlar#220.0", "ada uzunluğu üst sınırı n_bar (kartta yok); gap = açılış önceki bar aralığının dışında; giriş = ters gap barında")
def s_c220_0(df):
    l, s = _ada(df, V["n_bar"]); return {"long_giris": l, "short_giris": s}


@kart("c-kartlar#137.4", "N=20, hacim 2x (kart); stop kırılım mumunun karşı ucu yerine motor varsayılanı", True)
def s_c137_4(df):
    ust, alt = donchian(df, 20); v = df.volume > 2 * sma(df.volume, 20)
    return {"long_giris": (df.close > ust) & v, "short_giris": (df.close < alt) & v}


@kart("c-kartlar#149.5", "ADX periyot/eşik adx_n/25 (kart 25); 'yükselmeye başladı' = ADX>ADX[t-1]; yön = +DI/-DI", True)
def s_c149_5(df):
    ad, pdi, mdi = adx(df, V["adx_n"]); c = yukari_kesti(ad, 25) & (ad > ad.shift(1))
    return {"long_giris": c & (pdi > mdi), "short_giris": c & (mdi > pdi)}


@kart("c-kartlar#169.5", "hacim = hacim_kat*sma(hacim,hacim_n); R1/R2 önceki günün klasik pivotundan; hedef R2 = kapanış>=R2 ile çıkış; stop R1 altı yerine motor varsayılanı; yalnız long", True)
def s_c169_5(df):
    p = _gun(df); pv = (p.high + p.low + p.close) / 3; r1 = 2 * pv - p.low; r2 = pv + (p.high - p.low)
    v = df.volume > V["hacim_kat"] * sma(df.volume, V["hacim_n"])
    return {"long_giris": yukari_kesti(df.close, r1) & v, "long_cikis": df.close >= r2}


@kart("c-kartlar#171.0", "fitil>=3*gövde (kart), karşı fitil<=gövde (ortak cekic/kayan_yildiz); kapanış önceki barın aralığında; stop fitil ucu yerine motor varsayılanı")
def s_c171_0(df):
    ic = (df.close <= df.high.shift(1)) & (df.close >= df.low.shift(1))
    return {"long_giris": cekic(df, 3.0) & ic, "short_giris": kayan_yildiz(df, 3.0) & ic}


@kart("c-kartlar#171.2", "yönlü kapanış = close>open / close<open; trend filtresi kartta tanımsız; stop karşı uç yerine motor varsayılanı")
def s_c171_2(df):
    dis = (df.high > df.high.shift(1)) & (df.low < df.low.shift(1))
    return {"long_giris": dis & (df.close > df.open), "short_giris": dis & (df.close < df.open)}


@kart("c-kartlar#171.4", "giriş = iç barın ana barının ucunu kapanışla kırma; stop iç barın karşı ucu yerine motor varsayılanı")
def s_c171_4(df):
    ic = ic_mum(df)
    return {"long_giris": sh(ic, 1) & (df.close > df.high.shift(2)), "short_giris": sh(ic, 1) & (df.close < df.low.shift(2))}


@kart("c-kartlar#177.5", "stokastik sto_k/sto_d; 80 altına dönüş = satış, 20 üstüne dönüş = alış (kart 80/20)", True)
def s_c177_5(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"])
    return {"long_giris": yukari_kesti(k, 20), "short_giris": asagi_kesti(k, 80)}


@kart("c-kartlar#178.2", "N=kanal_n (kartta tarama 20-100); en yüksek/en düşük KAPANIŞ")
def s_c178_2(df):
    n = V["kanal_n"]
    return {"long_giris": df.close > df.close.shift(1).rolling(n).max(), "short_giris": df.close < df.close.shift(1).rolling(n).min()}


@kart("c-kartlar#202.1", "bölgeye dönüş = low<=bölge üstü ve close>open (short için tersi); bölge close ile aşılırsa iptal; trend filtresi kartta yok", True)
def s_c202_1(df):
    l, s = _fvg(df, "devam"); return {"long_giris": l, "short_giris": s}


@kart("c-kartlar#222.4", "eşik adx_esik (kartta yok); 'ani yükseliş' = eşiği yukarı kesme; yön = close vs close[t-1]")
def s_c222_4(df):
    ad = adx(df, V["adx_n"])[0]; c = yukari_kesti(ad, V["adx_esik"])
    return {"long_giris": c & (df.close > df.close.shift(1)), "short_giris": c & (df.close < df.close.shift(1))}


@kart("c-kartlar#226.2", "yalnız yukarı yönlü FVG, long; giriş = low<=boşluk orta noktası; low<=boşluk alt ucu = tamamen doldu, iptal")
def s_c226_2(df):
    l, s = _fvg(df, "orta"); return {"long_giris": l}


@kart("c-kartlar#228.2", "ortak boga_yutan/ayi_yutan; stop yutan mumun ekstremi yerine motor varsayılanı")
def s_c228_2(df):
    return {"long_giris": boga_yutan(df), "short_giris": ayi_yutan(df)}


@kart("c-kartlar#233.2", "bant bb_n/bb_k; yatay rejim = ADX<adx_esik (kart 'ADX benzeri'); dışarıda kapanıp sonraki barda içeri dönüş", True)
def s_c233_2(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); r = adx(df, V["adx_n"])[0] < V["adx_esik"]
    return {"long_giris": r & (df.close.shift(1) < lo.shift(1)) & (df.close >= lo),
            "short_giris": r & (df.close.shift(1) > up.shift(1)) & (df.close <= up)}


@kart("c-kartlar#235.6", "MA=sma(ma_uzun)=50 (kart 'ör. 50'); giriş = kapanışın MA'yı kesmesi; çıkış ters sinyal")
def s_c235_6(df):
    ma = sma(df.close, V["ma_uzun"])
    return {"long_giris": yukari_kesti(df.close, ma), "short_giris": asagi_kesti(df.close, ma)}


# ---------------------------------------------------------------- d-kartlar
@kart("d-kartlar#1.5", "MA=sma(ma_kisa), çarpan atr_kat (kartta yok); bant dışı kapanış = onay", True)
def s_d1_5(df):
    l, s = _sap_donus(df, sma(df.close, V["ma_kisa"]), V["atr_kat"]); return {"long_giris": l, "short_giris": s}


@kart("d-kartlar#35.0", "uzun düşüş = close<sma(ma_uzun); hacim patlaması = hacim_kat*sma(hacim,hacim_n); aşırı satım RSI<rsi_alt; yalnız long")
def s_d35_0(df):
    return {"long_giris": (df.close < sma(df.close, V["ma_uzun"])) & (df.volume > V["hacim_kat"] * sma(df.volume, V["hacim_n"])) & (rsi(df.close, V["rsi_n"]) < V["rsi_alt"])}


@kart("d-kartlar#43.0", "MA=sma(ma_kisa), eşik atr_kat*ATR (kartta 'belirli kat'); bant dışı kapanış, ters yön")
def s_d43_0(df):
    l, s = _sap_donus(df, sma(df.close, V["ma_kisa"]), V["atr_kat"]); return {"long_giris": l, "short_giris": s}


@kart("d-kartlar#46.0", "stokastik sto_k/sto_d/20/80; CCI cci_n, eşik cci_esik; bant bb_n/bb_k; üç koşul t-1'de, t'de dönüş mumu (close>open / close<open)")
def s_d46_0(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"]); c = cci(df, V["cci_n"]); lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    os_ = (k < V["sto_alt"]) & (c < -V["cci_esik"]) & (df.close < lo)
    ob = (k > V["sto_ust"]) & (c > V["cci_esik"]) & (df.close > up)
    return {"long_giris": sh(os_, 1) & (df.close > df.open), "short_giris": sh(ob, 1) & (df.close < df.open)}


@kart("d-kartlar#46.2", "gövde > 1.5 * önceki 14 barın ortalama gövdesi (kart)")
def s_d46_2(df):
    b = govde(df) > 1.5 * govde(df).shift(1).rolling(14).mean()
    return {"long_giris": boga_yutan(df) & b, "short_giris": ayi_yutan(df) & b}


@kart("d-kartlar#46.6", "yutan + çekiç: long = boğa yutan | çekiç, short = ayı yutan (çekiç yalnız long); çekiç oran=2.0 (ortak)", True)
def s_d46_6(df):
    return {"long_giris": boga_yutan(df) | cekic(df), "short_giris": ayi_yutan(df)}


@kart("d-kartlar#54.1", "yıldız gövdesi < 0.3*ATR(atr_n) (kart); 1. bar ters renk (trend sonu), 3. bar yıldızın high/low'unu aşan kapanış")
def s_d54_1(df):
    star = govde(df) < 0.3 * atr(df, V["atr_n"]); s1 = sh(star, 1)
    lg = s1 & (df.close.shift(2) < df.open.shift(2)) & (df.close > df.open) & (df.close > df.high.shift(1))
    sg = s1 & (df.close.shift(2) > df.open.shift(2)) & (df.close < df.open) & (df.close < df.low.shift(1))
    return {"long_giris": lg, "short_giris": sg}


@kart("d-kartlar#55.5", "RSI(14) (kart); boğa bölgesi 40-50, ayı bölgesi 55-65; dönüş = RSI[t-1] bölgede ve yön değiştirmiş; stop bölge dışı yerine motor varsayılanı", True)
def s_d55_5(df):
    r = rsi(df.close, 14); p = r.shift(1)
    return {"long_giris": (p >= 40) & (p <= 50) & (p < r.shift(2)) & (r > p), "short_giris": (p >= 55) & (p <= 65) & (p > r.shift(2)) & (r < p)}


@kart("d-kartlar#61.0", "MA=sma(ma_kisa); 2 ATR (kart); 'yavaşlama' koşulu kartta tanımsız, uygulanmadı; çıkış MA'ya dönüş")
def s_d61_0(df):
    ma = sma(df.close, V["ma_kisa"]); l, s = _sap_donus(df, ma, 2.0)
    return {"long_giris": l, "short_giris": s, "long_cikis": df.close >= ma, "short_cikis": df.close <= ma}


@kart("d-kartlar#76.2", "giriş = iç barın ana barının ucunu kapanışla kırma; teyit/stop kartta yok", True)
def s_d76_2(df):
    ic = ic_mum(df)
    return {"long_giris": sh(ic, 1) & (df.close > df.high.shift(2)), "short_giris": sh(ic, 1) & (df.close < df.low.shift(2))}


@kart("d-kartlar#76.5", "EMA periyotları ma_kisa/ma_uzun (kartta yok); çıkış ters kesişim", True)
def s_d76_5(df):
    a = ema(df.close, V["ma_kisa"]); b = ema(df.close, V["ma_uzun"])
    return {"long_giris": yukari_kesti(a, b), "short_giris": asagi_kesti(a, b)}


@kart("d-kartlar#78.0", "kutu = 1 x ATR (kart); yalnız kutu dönüşünde sinyal; dönüş 2 kutu")
def s_d78_0(df):
    up, dn = _renko(df, 1.0); return {"long_giris": up, "short_giris": dn}


@kart("d-kartlar#79.4", "'ardışık' = en az 2 iç bar; sınır = ilk iç barın önceki (ana) barı")
def s_d79_4(df):
    l, s = _ic_ardisik(df); return {"long_giris": l, "short_giris": s}


@kart("d-kartlar#89.3", "MA=sma(ma_kisa) (kartta yok); 2 mum içinde geri alma = kesişimden sonraki 1-2 bar içinde ters kesişim")
def s_d89_3(df):
    ma = sma(df.close, V["ma_kisa"]); u = yukari_kesti(df.close, ma); d = asagi_kesti(df.close, ma)
    return {"short_giris": d & (sh(u, 1) | sh(u, 2)), "long_giris": u & (sh(d, 1) | sh(d, 2))}


@kart("d-kartlar#93.0", "CCI periyodu cci_n (kartta yok); kapanış teyidi yok; ±30 (kart)", True)
def s_d93_0(df):
    c = cci(df, V["cci_n"]); return {"long_giris": yukari_kesti(c, 30), "short_giris": asagi_kesti(c, -30)}


@kart("d-kartlar#104.2", "RSI(rsi_n); 70/30 (kart): RSI 70'i aşağı keserse short, 30'u yukarı keserse long")
def s_d104_2(df):
    r = rsi(df.close, V["rsi_n"]); return {"long_giris": yukari_kesti(r, 30), "short_giris": asagi_kesti(r, 70)}


@kart("d-kartlar#104.5", "RSI(rsi_n); 20 (kart) yukarı kesişi; yalnız long; sıkı stop yerine motor varsayılanı", True)
def s_d104_5(df):
    return {"long_giris": yukari_kesti(rsi(df.close, V["rsi_n"]), 20)}


@kart("d-kartlar#110.2", "iç bar = ortak ic_mum (önceki high/low içi); 'iç aralık' = iç barın high/low'u; sahte kırılım = sonraki barın aşıp içeride kapanışı; hacim şartı kartta 'veya', kapanışla onay uygulandı")
def s_d110_2(df):
    ic = sh(ic_mum(df), 1)
    return {"short_giris": ic & (df.high > df.high.shift(1)) & (df.close < df.high.shift(1)),
            "long_giris": ic & (df.low < df.low.shift(1)) & (df.close > df.low.shift(1))}


@kart("d-kartlar#116.2", "MA=sma(ma_kisa)=20 (kart); eşik atr_kat*ATR (kartta yok); 200 MA kolu uygulanmadı", True)
def s_d116_2(df):
    l, s = _sap_donus(df, sma(df.close, 20), V["atr_kat"]); return {"long_giris": l, "short_giris": s}


@kart("d-kartlar#122.3", "yalnız boğa yutan; hacim > önceki barın hacmi")
def s_d122_3(df):
    return {"long_giris": boga_yutan(df) & (df.volume > df.volume.shift(1))}


@kart("d-kartlar#122.4", "252 bar (kart), hacim 2x sma(hacim,hacim_n); yalnız long; 'ek onay' yerine tek başına giriş olarak kodlandı")
def s_d122_4(df):
    return {"long_giris": (df.close > df.high.shift(1).rolling(252).max()) & (df.volume > 2 * sma(df.volume, V["hacim_n"]))}


@kart("d-kartlar#122.5", "ortalamalar 20/50 (kart) sma; hacim > sma(hacim,hacim_n); yalnız yukarı kesişim")
def s_d122_5(df):
    u = (df.close > sma(df.close, 20)) & (df.close > sma(df.close, 50))
    return {"long_giris": u & ~sh(u, 1) & (df.volume > sma(df.volume, V["hacim_n"]))}


@kart("d-kartlar#122.6", "hacim > 3 x sma(hacim,50) (kart); kırılım = kapanış önceki barın high/low'unu aşması (kartta tanımsız); çıkış/stop motor varsayılanı", True)
def s_d122_6(df):
    v = df.volume > 3 * sma(df.volume, 50)
    return {"long_giris": v & (df.close > df.high.shift(1)), "short_giris": v & (df.close < df.low.shift(1))}


@kart("d-kartlar#139.0", "MA=sma(ma_cok_uzun)=200 (kart); eşik atr_kat*ATR (kartta 'belirli kat'); bant dışı kapanış, ters yön")
def s_d139_0(df):
    l, s = _sap_donus(df, sma(df.close, V["ma_cok_uzun"]), V["atr_kat"]); return {"long_giris": l, "short_giris": s}


@kart("d-kartlar#142.0", "N=kanal_n, X=atr_kat (kartta yok); süpürme son 3 bar (aynı/1-2 sonraki) içinde, kapanış seviyenin içinde; stop süpürme ucu yerine motor varsayılanı", True)
def s_d142_0(df):
    ust, alt = donchian(df, V["kanal_n"]); a = atr(df); x = V["atr_kat"]
    sh_ = df.high > ust + x * a; sl_ = df.low < alt - x * a
    s = pd.Series(False, index=df.index); l = pd.Series(False, index=df.index)
    for j in range(3):
        s = s | (sh(sh_, j) & (df.close < ust.shift(j))); l = l | (sh(sl_, j) & (df.close > alt.shift(j)))
    return {"long_giris": l, "short_giris": s}


@kart("d-kartlar#161.0", "63 gün (kart), en yüksek/en düşük kapanış")
def s_d161_0(df):
    return {"long_giris": df.close > df.close.shift(1).rolling(63).max(), "short_giris": df.close < df.close.shift(1).rolling(63).min()}


@kart("d-kartlar#164.1", "trend bağlamı = EMA(ma_kisa) eğimi (kartın örneği); ayı yutması + EMA yükseliyor = short, boğa yutması + EMA düşüyor = long")
def s_d164_1(df):
    e = ema(df.close, V["ma_kisa"])
    return {"long_giris": boga_yutan(df) & (e < e.shift(1)), "short_giris": ayi_yutan(df) & (e > e.shift(1))}


# ------------------------------------------------ ek kurallar (11-14) sonrası eklenenler
def _stars(df):
    g = govde(df); big = g > sma(g, 14); d = doji(df)
    ml = sh(big, 2) & (df.close.shift(2) < df.open.shift(2)) & sh(d, 1) & big & (df.close > df.open)
    es = sh(big, 2) & (df.close.shift(2) > df.open.shift(2)) & sh(d, 1) & big & (df.close < df.open)
    return ml, es


def _alli(df):
    m = (df.high + df.low) / 2
    return smma(m, 13).shift(8), smma(m, 8).shift(5), smma(m, 5).shift(3)


def _cpr(df):
    p = _gun(df); P = (p.high + p.low + p.close) / 3; BC = (p.high + p.low) / 2; TC = 2 * P - BC
    return np.minimum(BC, TC), np.maximum(BC, TC)


def _cpr_kirilim(df):
    lo, hi = _cpr(df); d = pd.Series(df.index.normalize(), index=df.index); first = d != d.shift(1)
    dar = (hi - lo) / df.close < V["yuzde_esik"]
    return {"long_giris": first & dar & (df.close > hi), "short_giris": first & dar & (df.close < lo)}


def _tepki(df, tur, mumlu):
    pv = pivot_noktalari(df, tur); tol = V["yuzde_esik"]; L = pd.Series(False, index=df.index); S = L.copy()
    for k in pv.columns:
        lv = pv[k]
        if k in ("S1", "S2", "S3", "P"): L = L | ((df.low <= lv * (1 + tol)) & (df.low >= lv * (1 - tol)) & (df.close > lv))
        if k in ("R1", "R2", "R3", "P"): S = S | ((df.high >= lv * (1 - tol)) & (df.high <= lv * (1 + tol)) & (df.close < lv))
    if mumlu: return {"long_giris": L & cekic(df), "short_giris": S & kayan_yildiz(df)}
    return {"long_giris": L & (df.close > df.open), "short_giris": S & (df.close < df.open)}


def _ust_kural(df):
    return "1D" if (df.index[1] - df.index[0]) < pd.Timedelta("1D") else "1W"


@kart("c-kartlar#55.0", "osilatör=RSI(rsi_n); kaydırma 10 puan (kartta/varsayılanda yok); trend_yonu: +1 -> 40/80, -1 -> 20/60, 0 -> 30/70")
def s_c55_0(df):
    t = trend_yonu(df); r = rsi(df.close, V["rsi_n"])
    return {"long_giris": yukari_kesti(r, V["rsi_alt"] + 10 * t), "short_giris": asagi_kesti(r, V["rsi_ust"] + 10 * t)}


@kart("c-kartlar#58.3", "eşik ATR%10 (kart); kırılım = Donchian(kanal_n) aşımı son pivot_n bar içinde; giriş kırılım yönünde")
def s_c58_3(df):
    a = atr(df); opp = (df.close > df.open) != (df.close.shift(1) > df.open.shift(1))
    rails = opp & ((govde(df) - govde(df).shift(1)).abs() < 0.1 * a) & ((df.close - df.close.shift(1)).abs() < 0.1 * a)
    ust, alt = donchian(df, V["kanal_n"]); n = V["pivot_n"]
    bu = (df.close > ust).astype(float).rolling(n).max() > 0; bd = (df.close < alt).astype(float).rolling(n).max() > 0
    return {"long_giris": rails & bu, "short_giris": rails & bd}


@kart("c-kartlar#71.3", "dar aralık = Bollinger genişliği son n_bar'ın en düşüğü (son n_bar içinde); güçlü kırılım = gövde/aralık>=0.5 (kartta yok) ve asiri_hacim; zayıf kırılım + aralığa dönüş = ters giriş", True)
def s_c71_3(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); bw = (up - lo) / mid; n = V["n_bar"]
    rec = (bw <= bw.rolling(n).min()).astype(float).shift(1).rolling(n).max() > 0
    ust, alt = donchian(df, V["kanal_n"]); rng = (df.high - df.low).replace(0, np.nan)
    g = (govde(df) / rng >= 0.5) & asiri_hacim(df)
    fu = sh(rec & (df.high > ust) & ~g, 1) & (df.close < ust.shift(1)); fd = sh(rec & (df.low < alt) & ~g, 1) & (df.close > alt.shift(1))
    return {"long_giris": (rec & (df.close > ust) & g) | fd, "short_giris": (rec & (df.close < alt) & g) | fu}


@kart("c-kartlar#78.4", "Alligator standart 13/8/5, kaydırma 8/5/3, medyan fiyat (kartta yok); yukarı sıralama = dudak>diş>çene; giriş = kapanışın çeneyi kesmesi")
def s_c78_4(df):
    j, t, l = _alli(df)
    return {"long_giris": yukari_kesti(df.close, j) & (l > t) & (t > j), "short_giris": asagi_kesti(df.close, j) & (l < t) & (t < j)}


@kart("c-kartlar#78.5", "Alligator standart 13/8/5; fraktal = 2 sol 2 sağ; yön = çizgi sıralaması; giriş = son fraktalin kapanışla kırılması")
def s_c78_5(df):
    j, t, l = _alli(df); ph = pivot_tepe(df, 2).ffill(); pl = pivot_dip(df, 2).ffill()
    return {"long_giris": (l > t) & (t > j) & yukari_kesti(df.close, ph), "short_giris": (l < t) & (t < j) & asagi_kesti(df.close, pl)}


@kart("c-kartlar#93.2", "RSI(rsi_n) rsi_alt/rsi_ust bölgesinden dönüş; yapı onayı = dönüş yönünde mum (close>open / close<open)")
def s_c93_2(df):
    r = rsi(df.close, V["rsi_n"])
    return {"long_giris": yukari_kesti(r, V["rsi_alt"]) & (df.close > df.open), "short_giris": asagi_kesti(r, V["rsi_ust"]) & (df.close < df.open)}


@kart("c-kartlar#101.2", "Ichimoku standart Kijun(26); trend=trend_yonu; uzaklık eşiği atr_kat*ATR, son kanal_n bar içinde; geri dönüş = low<=Kijun & close>Kijun; Kijun eğimi trend yönünde; stop Kijun'un diğer tarafı yerine motor varsayılanı")
def s_c101_2(df):
    kij = ichimoku(df).kijun; a = atr(df); t = trend_yonu(df); d = (df.close - kij) / a; n = V["kanal_n"]; k = V["atr_kat"]
    lg = (t == 1) & (d.shift(1).rolling(n).max() > k) & (df.low <= kij) & (df.close > kij) & (kij > kij.shift(1))
    sg = (t == -1) & (d.shift(1).rolling(n).min() < -k) & (df.high >= kij) & (df.close < kij) & (kij < kij.shift(1))
    return {"long_giris": lg, "short_giris": sg}


@kart("c-kartlar#106.3", "büyük gövde = gövde > sma(gövde,14) (kartta yok); yıldız = ortak doji(); sabah yıldızı long, akşam yıldızı short")
def s_c106_3(df):
    ml, es = _stars(df); return {"long_giris": ml, "short_giris": es}


@kart("c-kartlar#118.1", "ortak pivot_noktalari klasik; kırılım kolu: kapanış R1'i yukarı kesince long, S1'i aşağı kesince short (range dönüşü kolu uygulanmadı)")
def s_c118_1(df):
    pv = pivot_noktalari(df); return {"long_giris": yukari_kesti(df.close, pv.R1), "short_giris": asagi_kesti(df.close, pv.S1)}


@kart("c-kartlar#136.1", "yatay rejim = ADX<adx_esik (Aroon yerine); %K 20/80 (kart); trend rejimi kolu giriş tanımsız, uygulanmadı", True)
def s_c136_1(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"]); r = adx(df, V["adx_n"])[0] < V["adx_esik"]
    return {"long_giris": r & yukari_kesti(k, 20), "short_giris": r & asagi_kesti(k, 80)}


@kart("c-kartlar#138.3", "hacim = asiri_hacim(); trend = trend_yonu(); dönüş mumu = trende ters renk; teyit = ertesi bar dönüş yönünde kapanış")
def s_c138_3(df):
    v = asiri_hacim(df); t = trend_yonu(df).shift(1)
    return {"short_giris": sh(v & (df.close < df.open) & (t == 1), 1) & (df.close < df.open), "long_giris": sh(v & (df.close > df.open) & (t == -1), 1) & (df.close > df.open)}


@kart("c-kartlar#146.4", "CPR: P, BC=(H+L)/2, TC=2P-BC önceki günden; dar = CPR genişliği/close < yuzde_esik (kartta yok); gün ilk bar kapanışı CPR dışında; stop CPR karşı kenarı yerine motor varsayılanı", True)
def s_c146_4(df): return _cpr_kirilim(df)


@kart("c-kartlar#153.5", "ortak pivot_noktalari klasik; 'yakın' = seviyenin ±yuzde_esik'i; reddetme mumu = ortak cekic/kayan_yildiz; destek (S1,S2,P) long, direnç (R1,R2,P) short", True)
def s_c153_5(df): return _tepki(df, "klasik", True)


@kart("c-kartlar#163.1", "yalnız önceki gün yüksek/düşük kırılımı (kapanışla); reddetme kolu uygulanmadı", True)
def s_c163_1(df):
    p = _gun(df); return {"long_giris": yukari_kesti(df.close, p.high), "short_giris": asagi_kesti(df.close, p.low)}


@kart("c-kartlar#169.4", "uzun düşüş/yükseliş = trend_yonu (önceki bar); dragonfly = ortak cekic, gravestone = ortak kayan_yildiz")
def s_c169_4(df):
    t = trend_yonu(df).shift(1)
    return {"long_giris": cekic(df) & (t == -1), "short_giris": kayan_yildiz(df) & (t == 1)}


@kart("c-kartlar#181.4", "dar bant = Bollinger genişliği son n_bar'ın en düşüğü (son n_bar içinde); kırılım = Donchian(kanal_n) aşımı; üst TF trendi = ust_tf(trend_yonu) (1d veride haftalık, daha kısada günlük)")
def s_c181_4(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); bw = (up - lo) / mid; n = V["n_bar"]
    rec = (bw <= bw.rolling(n).min()).astype(float).shift(1).rolling(n).max() > 0
    ust, alt = donchian(df, V["kanal_n"]); h = ust_tf(trend_yonu(df), df, _ust_kural(df))
    return {"long_giris": rec & (df.close > ust) & (h == 1), "short_giris": rec & (df.close < alt) & (h == -1)}


@kart("c-kartlar#196.2", "Woodie PP=(H+L+2C)/4 önceki günden; kapanışın PP'yi kesmesi (geri dönüş testi)", True)
def s_c196_2(df):
    p = _gun(df); pp = (p.high + p.low + 2 * p.close) / 4
    return {"long_giris": yukari_kesti(df.close, pp), "short_giris": asagi_kesti(df.close, pp)}


@kart("c-kartlar#200.4", "trend = trend_yonu; hacim artışı = asiri_hacim(); koşulun ilk bar'ı; simetrik (düşüşte short, yükselişte long)")
def s_c200_4(df):
    t = trend_yonu(df); v = asiri_hacim(df); u = (t == 1) & v; d = (t == -1) & v
    return {"long_giris": u & ~sh(u, 1), "short_giris": d & ~sh(d, 1)}


@kart("c-kartlar#207.4", "ortak pivot_noktalari klasik; 'yakın' = ±yuzde_esik; tepki = bar yönü (close>open/close<open); destek long, direnç short", True)
def s_c207_4(df): return _tepki(df, "klasik", False)


@kart("c-kartlar#218.2", "büyük gövde = gövde > sma(gövde,14); kararsız mum = ortak doji(); yalnız sabah yıldızı (long)")
def s_c218_2(df):
    ml, es = _stars(df); return {"long_giris": ml}


@kart("c-kartlar#228.5", "pin bar = ortak cekic/kayan_yildiz; seviye = önceki gün yüksek/düşük; karşı işlem; sabit R:R hedefi motor varsayılanı", True)
def s_c228_5(df):
    p = _gun(df)
    return {"long_giris": cekic(df) & (df.low <= p.low), "short_giris": kayan_yildiz(df) & (df.high >= p.high)}


@kart("c-kartlar#232.2", "marubozu = gövde/aralık>=0.9 (kartta yok); hacim = asiri_hacim(); yön = mumun yönü")
def s_c232_2(df):
    m = (govde(df) / (df.high - df.low).replace(0, np.nan) >= 0.9) & asiri_hacim(df)
    return {"long_giris": m & (df.close > df.open), "short_giris": m & (df.close < df.open)}


@kart("d-kartlar#41.4", "doji = ortak doji(); tek yönlü uzun fitil = ortak cekic/kayan_yildiz; fitil yönünün tersine giriş", True)
def s_d41_4(df):
    d = sh(doji(df), 1); return {"long_giris": d & cekic(df), "short_giris": d & kayan_yildiz(df)}


@kart("d-kartlar#41.5", "N=n_bar; ortalama gövde < 0.5*ATR (oran kartta yok); çıkış = Donchian(kanal_n) aşan ilk kapanış")
def s_d41_5(df):
    c = sh(govde(df).rolling(V["n_bar"]).mean() < 0.5 * atr(df), 1); ust, alt = donchian(df, V["kanal_n"])
    return {"long_giris": c & (df.close > ust), "short_giris": c & (df.close < alt)}


@kart("d-kartlar#41.6", "büyük gövde = gövde > sma(gövde,14); yıldız = doji(); giriş = formasyondan sonraki barın yönünde kapanışı")
def s_d41_6(df):
    ml, es = _stars(df); return {"long_giris": sh(ml, 1) & (df.close > df.open), "short_giris": sh(es, 1) & (df.close < df.open)}


@kart("d-kartlar#43.2", "20 bar en düşük (kart 20) kırılımı + asiri_hacim(); yalnız long")
def s_d43_2(df):
    return {"long_giris": (df.close < df.low.shift(1).rolling(20).min()) & asiri_hacim(df)}


@kart("d-kartlar#52.1", "Elder impulse: EMA13 eğimi + MACD histogram eğimi (standart, kartta yok); ikisi yukarı=long, ikisi aşağı=short; rejimin ilk bar'ı", True)
def s_d52_1(df):
    e = ema(df.close, 13); h = macd(df.close, *V["macd"])[2]
    g = (e > e.shift(1)) & (h > h.shift(1)); r = (e < e.shift(1)) & (h < h.shift(1))
    return {"long_giris": g & ~sh(g, 1), "short_giris": r & ~sh(r, 1)}


@kart("d-kartlar#52.4", "değer bölgesi = EMA(keltner_n) ± keltner_k*ATR; bölge altına inişte long, üstüne çıkışta short (ilk bar)")
def s_d52_4(df):
    e = ema(df.close, V["keltner_n"]); a = atr(df); u = e + V["keltner_k"] * a; l = e - V["keltner_k"] * a
    lg = df.close < l; sg = df.close > u
    return {"long_giris": lg & ~sh(lg, 1), "short_giris": sg & ~sh(sg, 1)}


@kart("d-kartlar#54.0", "büyük mum = gövde > sma(gövde,14); yerleşik trend = trend_yonu; giriş = 2. barın kapanışı 1. gövdenin orta noktasının ötesinde")
def s_d54_0(df):
    g = govde(df); big = g > sma(g, 14); t = trend_yonu(df); mid = (df.open.shift(1) + df.close.shift(1)) / 2
    return {"short_giris": sh(big & (df.close > df.open) & (t == 1), 1) & (df.close < df.open) & (df.close < mid),
            "long_giris": sh(big & (df.close < df.open) & (t == -1), 1) & (df.close > df.open) & (df.close > mid)}


@kart("d-kartlar#54.6", "güçlü mum = gövde > sma(gövde,14); ilk mum düşüş mumu varsayıldı (düşüş devamı); ara mum sayısı 2-4; yalnız short")
def s_d54_6(df):
    g = govde(df); first = (g > sma(g, 14)) & (df.close < df.open); sg = pd.Series(False, index=df.index)
    for k in (2, 3, 4):
        f = k + 1; c = sh(first, f) & (df.close < df.low.shift(f))
        for j in range(1, k + 1): c = c & (df.high.shift(j) < df.high.shift(f)) & (df.low.shift(j) > df.low.shift(f))
        sg = sg | c
    return {"short_giris": sg}


@kart("d-kartlar#57.0", "yutma = gövde önceki 3 gövdenin tümünü kapsar; geri çekilme = 1 bar ters yönde kapanış (süre kartta yok); yutma barından sonraki bar'da giriş")
def s_d57_0(df):
    hi = pd.concat([df[["open", "close"]].max(axis=1).shift(i) for i in (1, 2, 3)], axis=1).max(axis=1)
    lo = pd.concat([df[["open", "close"]].min(axis=1).shift(i) for i in (1, 2, 3)], axis=1).min(axis=1)
    eb = (df.close > df.open) & (df.close >= hi) & (df.open <= lo); es = (df.close < df.open) & (df.close <= lo) & (df.open >= hi)
    return {"long_giris": sh(eb, 1) & (df.close < df.close.shift(1)), "short_giris": sh(es, 1) & (df.close > df.close.shift(1))}


@kart("d-kartlar#57.1", "marubozu = gövde/aralık>=0.9 (kartta yok); trend = trend_yonu(önceki bar); yükselişte marubozu = short, düşüşte = long")
def s_d57_1(df):
    m = govde(df) / (df.high - df.low).replace(0, np.nan) >= 0.9; t = trend_yonu(df).shift(1)
    return {"short_giris": m & (df.close > df.open) & (t == 1), "long_giris": m & (df.close < df.open) & (t == -1)}


@kart("d-kartlar#70.3", "Kijun = ichimoku() standart 26; eşik atr_kat*ATR; Kijun'a doğru ters yön")
def s_d70_3(df):
    l, s = _sap_donus(df, ichimoku(df).kijun, V["atr_kat"]); return {"long_giris": l, "short_giris": s}


@kart("d-kartlar#93.1", "osilatör = RSI(rsi_n), rsi_alt/rsi_ust geri dönüşü (kartta osilatör yok)")
def s_d93_1(df):
    r = rsi(df.close, V["rsi_n"]); return {"long_giris": yukari_kesti(r, V["rsi_alt"]), "short_giris": asagi_kesti(r, V["rsi_ust"])}


@kart("d-kartlar#116.0", "CPR: P, BC=(H+L)/2, TC=2P-BC önceki günden; dar = genişlik/close < yuzde_esik; gün ilk bar kapanışı CPR dışında", True)
def s_d116_0(df): return _cpr_kirilim(df)


@kart("d-kartlar#121.1", "büyük = gövde > 3*son n_bar ortalama gövdesi (kart 3); uzun fitil = fitil > gövde (kartta yok); kapanış mum orta noktasının fitil tarafında; yönü fitilin tersi", True)
def s_d121_1(df):
    big = govde(df) > 3 * govde(df).shift(1).rolling(V["n_bar"]).mean(); mid = (df.high + df.low) / 2
    alt = df[["open", "close"]].min(axis=1) - df.low; ust = df.high - df[["open", "close"]].max(axis=1)
    return {"long_giris": big & (alt > govde(df)) & (alt > ust) & (df.close > mid), "short_giris": big & (ust > govde(df)) & (ust > alt) & (df.close < mid)}


@kart("d-kartlar#151.0", "EMA50>EMA100>LWMA(240) (wma); giriş = EMA50'ye geri çekilip üstünde kapanış (geri çekilme tanımı kartta yok)")
def s_d151_0(df):
    e5 = ema(df.close, 50); e1 = ema(df.close, 100); lw = wma(df.close, 240)
    return {"long_giris": (e5 > e1) & (e1 > lw) & (df.low <= e5) & (df.close > e5), "short_giris": (e5 < e1) & (e1 < lw) & (df.high >= e5) & (df.close < e5)}


@kart("d-kartlar#152.1", "N=n_bar; düşüş >=%40 (kart); direnç = sma(ma_kisa) altı (kartta yok); koşulun ilk bar'ı; yalnız long")
def s_d152_1(df):
    c = (df.close / df.close.shift(V["n_bar"]) - 1 <= -0.40) & (df.close < sma(df.close, V["ma_kisa"]))
    return {"long_giris": c & ~sh(c, 1)}


@kart("d-kartlar#164.3", "gövde oranı >= 0.6 (kartta yok); 3 yükselen kapanışlı boğa mumu = long, 3 düşen kapanışlı ayı mumu = short", True)
def s_d164_3(df):
    o = (govde(df) / (df.high - df.low).replace(0, np.nan) >= 0.6)
    u = o & (df.close > df.open) & (df.close > df.close.shift(1)); d = o & (df.close < df.open) & (df.close < df.close.shift(1))
    return {"long_giris": u & sh(u, 1) & sh(u, 2), "short_giris": d & sh(d, 1) & sh(d, 2)}


@kart("c-kartlar#138.5", "dış bar = high>önceki high ve low<önceki low; ioi: iç bar son bar, oio: iç bar ortada ve dış bar kapanışı; giriş = iç barın high/low'unu kapanışla aşma; iki yönlü")
def s_c138_5(df):
    ic = ic_mum(df); dis = (df.high > df.high.shift(1)) & (df.low < df.low.shift(1))
    ioi = sh(ic, 3) & sh(dis, 2) & sh(ic, 1)
    oio = sh(dis, 2) & sh(ic, 1) & dis
    return {"long_giris": (ioi & (df.close > df.high.shift(1))) | (oio & (df.close > df.high.shift(1))),
            "short_giris": (ioi & (df.close < df.low.shift(1))) | (oio & (df.close < df.low.shift(1)))}


@kart("c-kartlar#207.3", "aşırı alım = %K[t-1]>sto_ust; negatife geçiş = %K'nın %D'yi aşağı kesmesi; yalnız short")
def s_c207_3(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"]); return {"short_giris": asagi_kesti(k, d) & (k.shift(1) > V["sto_ust"])}


# ---------------------------------------------------------------- kodlanmayanlar
KODLANMADI.update({
    'c-kartlar#51.4': 'alt zaman dilimi (1m/5m) verisi yok; tek df ile 3 zaman dilimi kurulamaz',
    'c-kartlar#57.5': 'filtre: giriş yok',
    'c-kartlar#57.6': 'saat penceresi',
    'c-kartlar#58.1': 'filtre: giriş yok',
    'c-kartlar#61.1': 'saat penceresi',
    'c-kartlar#61.2': 'saat penceresi',
    'c-kartlar#61.3': 'saat penceresi',
    'c-kartlar#62.2': 'filtre: giriş yok',
    'c-kartlar#63.0': 'filtre: giriş yok',
    'c-kartlar#63.5': 'filtre: giriş yok',
    'c-kartlar#64.3': 'filtre: giriş yok',
    'c-kartlar#65.4': 'filtre: giriş yok',
    'c-kartlar#69.1': 'çoklu varlık',
    'c-kartlar#74.3': 'vadeli verisi yok',
    'c-kartlar#76.2': 'vadeli verisi yok',
    'c-kartlar#77.3': 'filtre: giriş yok',
    'c-kartlar#82.1': 'saat penceresi',
    'c-kartlar#83.1': 'çoklu varlık',
    'c-kartlar#84.0': 'saat penceresi',
    'c-kartlar#84.1': 'çoklu varlık',
    'c-kartlar#86.0': 'filtre: giriş yok',
    'c-kartlar#89.5': 'giriş kuralı değil: kart tepki sınıflaması diyor, giriş koşulu yok',
    'c-kartlar#92.6': 'saat penceresi',
    'c-kartlar#101.3': 'filtre: giriş yok',
    'c-kartlar#101.5': 'saat penceresi',
    'c-kartlar#105.2': 'filtre: giriş yok',
    'c-kartlar#106.6': "formasyon tanımı yok: 'aynı formasyon kuralları' genel tavsiye, giriş koşulu yok",
    'c-kartlar#113.1': 'saat penceresi',
    'c-kartlar#115.0': 'saat penceresi',
    'c-kartlar#117.2': 'çoklu varlık',
    'c-kartlar#117.5': 'çoklu varlık',
    'c-kartlar#120.0': 'filtre: giriş yok',
    'c-kartlar#120.5': 'alt zaman dilimi (15m) verisi yok; 1h+15m ikili kurulamaz',
    'c-kartlar#122.2': 'çoklu varlık',
    'c-kartlar#126.0': 'saat penceresi',
    'c-kartlar#131.2': 'filtre: giriş yok',
    'c-kartlar#132.1': 'filtre: giriş yok',
    'c-kartlar#134.1': 'saat penceresi',
    'c-kartlar#136.3': 'filtre: giriş yok',
    'c-kartlar#137.0': 'çoklu varlık',
    'c-kartlar#142.5': 'saat penceresi; çoklu varlık',
    'c-kartlar#143.5': 'saat penceresi',
    'c-kartlar#146.1': 'ölçüm/istatistik önerisi, giriş koşulu yok',
    'c-kartlar#149.0': 'filtre: giriş yok',
    'c-kartlar#149.4': 'filtre: giriş yok',
    'c-kartlar#152.4': 'filtre: giriş yok',
    'c-kartlar#158.7': 'filtre: giriş yok',
    'c-kartlar#160.0': 'saat penceresi',
    'c-kartlar#161.0': 'çoklu varlık',
    'c-kartlar#161.1': 'saat penceresi',
    'c-kartlar#164.4': 'filtre: giriş yok',
    'c-kartlar#170.1': 'saat penceresi',
    'c-kartlar#172.0': 'filtre: giriş yok',
    'c-kartlar#174.3': 'beş sinyalin tanımı kartta yok; yalnız genel fikir',
    'c-kartlar#182.3': 'filtre: giriş yok',
    'c-kartlar#184.0': 'çoklu varlık',
    'c-kartlar#184.4': 'çoklu varlık',
    'c-kartlar#187.3': 'saat penceresi',
    'c-kartlar#188.0': 'saat penceresi',
    'c-kartlar#188.4': 'filtre: giriş yok',
    'c-kartlar#193.5': 'filtre: giriş yok',
    'c-kartlar#196.0': 'saat penceresi',
    'c-kartlar#196.1': 'saat penceresi',
    'c-kartlar#196.4': 'saat penceresi',
    'c-kartlar#197.1': 'saat penceresi',
    'c-kartlar#197.2': 'vadeli verisi yok',
    'c-kartlar#200.2': 'saat penceresi',
    'c-kartlar#201.0': 'çoklu varlık',
    'c-kartlar#201.1': 'çoklu varlık',
    'c-kartlar#204.2': 'meta rejim aktivasyonu: kendi giriş sinyali yok',
    'c-kartlar#205.4': 'saat penceresi',
    'c-kartlar#205.6': 'saat penceresi',
    'c-kartlar#218.5': "formasyon tanımı yok ('yukarıdaki kalıplar' atıf), giriş koşulu yok",
    'c-kartlar#224.5': 'çoklu varlık',
    'c-kartlar#224.6': 'saat penceresi',
    'c-kartlar#226.3': 'saat penceresi',
    'c-kartlar#233.4': 'saat penceresi',
    'd-kartlar#3.1': 'çıkış kuralı testi: giriş yok',
    'd-kartlar#6.0': 'filtre: giriş yok',
    'd-kartlar#10.2': 'yalnız stop yönetimi: giriş yok',
    'd-kartlar#13.0': 'çoklu varlık',
    'd-kartlar#19.0': 'saat penceresi',
    'd-kartlar#25.1': 'sinyalsiz sabit aralıklı alım (DCA): giriş sinyali yok',
    'd-kartlar#35.3': 'saat penceresi',
    'd-kartlar#38.5': 'filtre: giriş yok',
    'd-kartlar#38.6': 'saat penceresi',
    'd-kartlar#41.3': 'saat penceresi',
    'd-kartlar#42.2': 'giriş ölçeklendirme/DCA: giriş sinyali yok',
    'd-kartlar#50.0': 'filtre: giriş yok',
    'd-kartlar#50.2': 'sepet içi göreli düşüş sıralaması gerekir (çoklu varlık), tek varlıkla kurulamaz',
    'd-kartlar#54.4': 'saat penceresi',
    'd-kartlar#55.3': 'filtre: giriş yok',
    'd-kartlar#62.1': 'saat penceresi',
    'd-kartlar#70.0': 'filtre: giriş yok',
    'd-kartlar#79.0': 'saat penceresi',
    'd-kartlar#79.1': 'saat penceresi',
    'd-kartlar#82.0': 'filtre: giriş yok',
    'd-kartlar#84.1': 'filtre: giriş yok',
    'd-kartlar#89.0': 'saat penceresi',
    'd-kartlar#89.2': 'saat penceresi',
    'd-kartlar#94.1': 'saat penceresi',
    'd-kartlar#103.0': 'yalnız zaman bazlı çıkış kuralı: giriş yok',
    'd-kartlar#110.4': 'saat penceresi',
    'd-kartlar#115.3': 'çoklu varlık',
    'd-kartlar#116.1': 'saat penceresi',
    'd-kartlar#124.1': 'yalnız zaman bazlı çıkış kuralı: giriş yok',
    'd-kartlar#130.0': 'saat penceresi',
    'd-kartlar#135.1': 'yalnız çıkış/giriş-yasağı kuralı: kendi giriş sinyali yok',
    'd-kartlar#138.6': 'çoklu varlık',
    'd-kartlar#142.4': 'saat penceresi',
    'd-kartlar#144.2': 'filtre: giriş yok',
    'd-kartlar#144.4': 'saat penceresi',
    'd-kartlar#144.6': 'saat penceresi',
    'd-kartlar#145.0': 'ATR ile varlık eleme/sıralama: giriş yok (çoklu varlık filtresi)',
    'd-kartlar#145.2': 'çoklu varlık',
    'd-kartlar#148.2': 'çoklu varlık',
    'd-kartlar#150.3': 'genel tetik+filtre şablonu: somut tetik/filtre yok',
    'd-kartlar#151.1': 'filtre: giriş yok',
    'd-kartlar#162.2': 'ML özelliği/ileri getiri ölçümü: giriş yok',
    'd-kartlar#164.2': 'saat penceresi',
    'd-kartlar#165.0': 'saat penceresi',
    'd-kartlar#166.5': 'saat penceresi',
    'd-kartlar#167.0': 'saat penceresi',
    'd-kartlar#171.0': 'yalnız izleyen stop (çıkış) kuralı: giriş yok',
})
