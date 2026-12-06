from ortak import *
import numpy as np
import pandas as pd
STRATEJILER, KODLANMADI, NOT = {}, {}, {}
KT = "kart kısa zaman dilimi; "


def kart(i, n):
    def d(f):
        STRATEJILER[i] = f; NOT[i] = n; return f
    return d


def _b(x): return x.fillna(False).astype(bool)
def _kn(x):
    x = _b(x); return x & ~x.shift(1, fill_value=False)
def _bpd(df): return max(1.0, pd.Timedelta("1D") / df.index.to_series().diff().median())
def _gun(df):
    g = df.resample("1D").agg({"high": "max", "low": "min", "close": "last"}).dropna().shift(1)
    return g.reindex(df.index, method="ffill")
def _hafta(df):
    g = df.resample("1W", label="left", closed="left").agg({"high": "max", "low": "min", "close": "last"}).dropna().shift(1)
    return g.reindex(df.index, method="ffill")
def _buyuk(df): return govde(df) >= atr(df, V["atr_n"])
def _kucuk(df): return govde(df) <= atr(df, V["atr_n"]) / V["atr_kat"]
def _alt_fitil(df, oran=2.0):
    g = govde(df); alt = df[["open", "close"]].min(axis=1) - df.low
    return (alt >= oran * g) & (g > 0)
def _ust_fitil(df, oran=2.0):
    g = govde(df); ust = df.high - df[["open", "close"]].max(axis=1)
    return (ust >= oran * g) & (g > 0)
def _sabah(df):
    o, c = df.open, df.close
    return (c.shift(2) < o.shift(2)) & _buyuk(df).shift(2, fill_value=False) & _kucuk(df).shift(1, fill_value=False) & (c > o) & (c > (o.shift(2) + c.shift(2)) / 2)
def _aksam(df):
    o, c = df.open, df.close
    return (c.shift(2) > o.shift(2)) & _buyuk(df).shift(2, fill_value=False) & _kucuk(df).shift(1, fill_value=False) & (c < o) & (c < (o.shift(2) + c.shift(2)) / 2)
def _harami_boga(df):
    o, c = df.open, df.close
    return (c.shift(1) < o.shift(1)) & _buyuk(df).shift(1, fill_value=False) & _kucuk(df) & (df[["open", "close"]].max(axis=1) <= o.shift(1)) & (df[["open", "close"]].min(axis=1) >= c.shift(1))
def _harami_ayi(df):
    o, c = df.open, df.close
    return (c.shift(1) > o.shift(1)) & _buyuk(df).shift(1, fill_value=False) & _kucuk(df) & (df[["open", "close"]].max(axis=1) <= c.shift(1)) & (df[["open", "close"]].min(axis=1) >= o.shift(1))


def _yuzde_cikis(df, lg, sg, stop=None, hedef=None, ters=True):
    """Yüzde stop/hedefi fiyatla simüle eder (yalnız geçmişe bağlı); isabet barında çıkış bayrağı verir (motor ertesi açılışta kapatır)."""
    o, h, l = (df[x].to_numpy(float) for x in ("open", "high", "low"))
    lg = _b(lg).to_numpy(); sg = _b(sg).to_numpy(); n = len(df)
    lc = np.zeros(n, bool); sc = np.zeros(n, bool); pos = 0; giris = 0.0
    for i in range(n):
        if i > 0:
            j = i - 1
            if pos == 1 and (lc[j] or (ters and sg[j])): pos = 0
            elif pos == -1 and (sc[j] or (ters and lg[j])): pos = 0
            if pos == 0 and lg[j] != sg[j]:
                pos = 1 if lg[j] else -1; giris = o[i]
        if pos == 1:
            if (stop and l[i] <= giris * (1 - stop)) or (hedef and h[i] >= giris * (1 + hedef)): lc[i] = True
        elif pos == -1:
            if (stop and h[i] >= giris * (1 + stop)) or (hedef and l[i] <= giris * (1 - hedef)): sc[i] = True
    return pd.Series(lc, index=df.index), pd.Series(sc, index=df.index)


def _psar(df, af0=0.02, afs=0.02, afm=0.2):
    h, l = df.high.to_numpy(float), df.low.to_numpy(float); n = len(df)
    sar = np.full(n, np.nan); yon = np.zeros(n)
    if n < 2: return pd.Series(sar, index=df.index), pd.Series(yon, index=df.index)
    up = True; af = af0; ep = h[0]; s = l[0]; sar[0] = s; yon[0] = 1
    for i in range(1, n):
        s = s + af * (ep - s)
        if up:
            s = min(s, l[i - 1], l[i - 2] if i > 1 else l[i - 1])
            if l[i] < s:
                up = False; s = ep; ep = l[i]; af = af0
            elif h[i] > ep: ep = h[i]; af = min(af + afs, afm)
        else:
            s = max(s, h[i - 1], h[i - 2] if i > 1 else h[i - 1])
            if h[i] > s:
                up = True; s = ep; ep = h[i]; af = af0
            elif l[i] < ep: ep = l[i]; af = min(af + afs, afm)
        sar[i] = s; yon[i] = 1 if up else -1
    return pd.Series(sar, index=df.index), pd.Series(yon, index=df.index)


def _ha(df):
    c = (df.open + df.high + df.low + df.close) / 4; o = np.zeros(len(df)); oo = df.open.to_numpy(float); cc = c.to_numpy(float)
    for i in range(len(df)):
        o[i] = (oo[i] + df.close.iloc[i]) / 2 if i == 0 else (o[i - 1] + cc[i - 1]) / 2
    return pd.Series(o, index=df.index), c


def _sik_kirilim(df):
    """BB genişliği son n_bar'ın en düşüğüne indi (son n_bar içinde), genişleme + ilk bant dışı kapanış."""
    n = V["n_bar"]; lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); w = (up - lo) / mid
    sq = _b(w <= w.rolling(n).min()); son = sq.shift(1, fill_value=False).rolling(n).max().fillna(0) > 0
    gen = w > w.shift(1)
    L = son & gen & (df.close > up) & (df.close.shift(1) <= up.shift(1))
    S = son & gen & (df.close < lo) & (df.close.shift(1) >= lo.shift(1))
    return L, S, up, lo, mid


# ---------------------------------------------------------------- kartlar
@kart("a-kartlar#239.0", "ATR oranı kartta yok: atr_kat=2.0; seviye: Donchian kanal_n=20 (bu bar hariç); simetrik")
def s_a239_0(df):
    ust, alt = donchian(df, V["kanal_n"]); a = atr(df, V["atr_n"]); k = V["atr_kat"]
    return {"long_giris": _kn(df.close > ust + k * a), "short_giris": _kn(df.close < alt - k * a)}


@kart("a-kartlar#239.2", "sivrilik: tepe/dip öncesi ve sonrası pivot_n=5 barda yuzde_esik=0.01 hareket; kırılım=kapanışın son sivri pivotu geçmesi; simetrik")
def s_a239_2(df):
    n = V["pivot_n"]; e = V["yuzde_esik"]; c = df.close
    ph = df.high.shift(n); sh = pivot_tepe(df, n).notna() & (ph / c.shift(2 * n) - 1 >= e) & (ph / c - 1 >= e)
    pl = df.low.shift(n); sd = pivot_dip(df, n).notna() & (c.shift(2 * n) / pl - 1 >= e) & (c / pl - 1 >= e)
    return {"long_giris": yukari_kesti(c, ph.where(sh).ffill()), "short_giris": asagi_kesti(c, pl.where(sd).ffill())}


@kart("a-kartlar#240.1", "52 hafta=364 gün (zaman tabanlı pencere); yükseliş rejimi: trend_yonu==1 (kartta tanım yok); yalnız long")
def s_a240_1(df):
    zirve = df.high.shift(1).rolling("364D").max(); tam = df.index >= df.index[0] + pd.Timedelta("364D")
    return {"long_giris": _kn((df.close > zirve) & (trend_yonu(df) == 1) & pd.Series(tam, index=df.index))}


@kart("a-kartlar#241.0", "EMA 50/200 ve ATR(14) artışı (atr>önceki atr); yalnız long")
def s_a241_0(df):
    e50, e200 = ema(df.close, 50), ema(df.close, 200); a = atr(df, V["atr_n"])
    return {"long_giris": yukari_kesti(e50, e200) & (df.close > e200) & (a > a.shift(1))}


@kart("a-kartlar#242.5", "N=n_bar=20; ATR katı atr_kat=2.0; BB(20,2); range rejimi: ADX<adx_esik=25; mum rengi dönüşü: önceki mum ters renk, şimdiki yön rengi; simetrik")
def s_a242_5(df):
    n = V["n_bar"]; lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); a = atr(df, V["atr_n"]); k = V["atr_kat"]
    rng = adx(df, V["adx_n"])[0] < V["adx_esik"]
    ra = _b(df.close < lo - k * a).rolling(n).max().fillna(0) > 0; ru = _b(df.close > up + k * a).rolling(n).max().fillna(0) > 0
    yesil = df.close > df.open; kirmizi = df.close < df.open
    return {"long_giris": ra & rng & yesil & kirmizi.shift(1, fill_value=False), "short_giris": ru & rng & kirmizi & yesil.shift(1, fill_value=False)}


@kart("a-kartlar#244.5", KT + "kurulum tanımı yok: giriş = kapanışın önceki bar yüksek/düşüğünü kırması (simetrik); stop kart: önceki bar karşı ucu -> varsayılan 2xATR kullanıldı")
def s_a244_5(df):
    return {"long_giris": df.close > df.high.shift(1), "short_giris": df.close < df.low.shift(1)}


@kart("a-kartlar#245.3", "yavaş MA: SMMA(ma_uzun=50) high/low üzerinden; %R(wr_n=14); short eşiği -25'in simetriği -75; durumun yeni oluşması giriş")
def s_a245_3(df):
    sh, sl = smma(df.high, V["ma_uzun"]), smma(df.low, V["ma_uzun"]); w = williams_r(df, V["wr_n"])
    return {"long_giris": _kn((df.close > sh) & (w > -25)), "short_giris": _kn((df.close < sl) & (w < -75))}


@kart("a-kartlar#245.5", KT + "3/5/13/21 EMA; 13-21 için ikisi birden; kısa stop/hedef sayısı yok -> varsayılan")
def s_a245_5(df):
    c = df.close; e3, e5, e13, e21 = (ema(c, k) for k in (3, 5, 13, 21))
    return {"long_giris": _kn((e3 > e5) & (e5 > e13) & (e5 > e21)), "short_giris": _kn((e3 < e5) & (e5 < e13) & (e5 < e21))}


@kart("a-kartlar#246.0", KT + "Stokastik(7,3,3) (K=7 yumuşatma 3); 1m/5m/15m yok: 3 zaman dilimi=temel + ust_tf 1W + ust_tf 4W")
def s_a246_0(df):
    k = stoch(df, 7, 3)[0].rolling(3).mean(); ks = [k, ust_tf(k, df, "1W"), ust_tf(k, df, "4W")]
    return {"long_giris": _kn((ks[0] < 20) & (ks[1] < 20) & (ks[2] < 20)), "short_giris": _kn((ks[0] > 80) & (ks[1] > 80) & (ks[2] > 80))}


@kart("a-kartlar#251.0", "pencere=önceki UTC günü; 'biraz' mesafesi 0; bekleyen emir yerine kapanışın önceki gün yüksek/düşüğünü geçmesi; simetrik")
def s_a251_0(df):
    g = _gun(df); return {"long_giris": _kn(df.close > g.high), "short_giris": _kn(df.close < g.low)}


@kart("a-kartlar#253.2", "N=pivot_n=5; küçük gövde: gövde<=ATR/atr_kat (0.5 ATR); trend ucu: trend_yonu sıkışmadan önce; ters yönde sıkışma aralığı kırılımı")
def s_a253_2(df):
    n = V["pivot_n"]; sq = _kucuk(df).rolling(n).sum() == n; sq1 = sq.shift(1, fill_value=False)
    hi = df.high.rolling(n).max().shift(1); lo = df.low.rolling(n).min().shift(1); ty = trend_yonu(df).shift(n + 1)
    return {"long_giris": sq1 & (ty == -1) & (df.close > hi), "short_giris": sq1 & (ty == 1) & (df.close < lo)}


@kart("a-kartlar#253.4", "büyük gövde>=ATR, küçük gövde<=ATR/atr_kat; harami=ikinci mum birincinin gövdesi içinde; sabah/akşam yıldızı: 3. mum 1. mumun orta noktasını geçer; yön: formasyon yönü, önceki trend tersi (trend_yonu)")
def s_a253_4(df):
    ty = trend_yonu(df)
    L = (_harami_boga(df) & (ty.shift(2) == -1)) | (_sabah(df) & (ty.shift(3) == -1))
    S = (_harami_ayi(df) & (ty.shift(2) == 1)) | (_aksam(df) & (ty.shift(3) == 1))
    return {"long_giris": L, "short_giris": S}


@kart("a-kartlar#255.3", KT + "kırılım: Donchian kanal_n=20 (kartta yok); hacim>1.5x SMA(20); simetrik")
def s_a255_3(df):
    ust, alt = donchian(df, V["kanal_n"]); hv = df.volume > 1.5 * df.volume.rolling(20).mean()
    return {"long_giris": _kn((df.close > ust) & hv), "short_giris": _kn((df.close < alt) & hv)}


@kart("a-kartlar#256.3", "BB(20,2); yatay rejim ADX<adx_esik=25; kapanışla banda dönüş (önceki kapanış dışarıda); çıkış orta bant")
def s_a256_3(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); c = df.close; rng = adx(df, V["adx_n"])[0] < V["adx_esik"]
    return {"long_giris": (c.shift(1) < lo.shift(1)) & (c >= lo) & rng, "short_giris": (c.shift(1) > up.shift(1)) & (c <= up) & rng,
            "long_cikis": c >= mid, "short_cikis": c <= mid}


@kart("a-kartlar#257.0", "Parabolic SAR standart (0.02/0.02/0.2); pip=%0.1: stop 80 pip=%8, kar 60 pip=%6 fiyatla simüle edildi (isabet barında çıkış bayrağı, ertesi açılışta kapanır); motor ATR stopu kapatıldı (stop_atr=1e9)")
def s_a257_0(df):
    _, yon = _psar(df); L = (yon == 1) & (yon.shift(1) == -1); S = (yon == -1) & (yon.shift(1) == 1)
    lc, sc = _yuzde_cikis(df, L, S, 0.08, 0.06)
    return {"long_giris": L, "short_giris": S, "long_cikis": lc, "short_cikis": sc, "stop_atr": 1e9}


@kart("a-kartlar#257.1", "Donchian 120 (bu bar hariç) dokunuş: low<=alt / high>=üst; pip=%0.1: stop 50 pip=%5, kar 40 pip=%4 fiyatla simüle; açık işlemde yeni sinyal yok (ters_sinyalde_cik=False); motor ATR stopu kapatıldı")
def s_a257_1(df):
    ust, alt = donchian(df, 120); L = df.low <= alt; S = df.high >= ust
    lc, sc = _yuzde_cikis(df, L, S, 0.05, 0.04, ters=False)
    return {"long_giris": L, "short_giris": S, "long_cikis": lc, "short_cikis": sc, "stop_atr": 1e9, "ters_sinyalde_cik": False}


@kart("a-kartlar#259.6", "eşikler: volatilite atr/close>=yuzde_esik=0.01; derinlik: n_bar=20 yüksekten düşüş>=atr_kat*ATR; kademeli ekleme yok, tek giriş; yalnız long")
def s_a259_6(df):
    a = atr(df, V["atr_n"]); hh = df.high.rolling(V["n_bar"]).max()
    return {"long_giris": _kn((a / df.close >= V["yuzde_esik"]) & (hh - df.close >= V["atr_kat"] * a))}


@kart("a-kartlar#264.0", "%b(5,1); 2-4 ardışık %b<0 kapanış ve close>SMA200; limit emir (-%8-10) motorda yok: piyasa girişi (ertesi açılış); çıkış %b>1; yalnız long")
def s_a264_0(df):
    lo, mid, up = bollinger(df.close, 5, 1.0); pb = (df.close - lo) / (up - lo); neg = _b(pb < 0)
    run = neg.groupby((~neg).cumsum()).cumsum()
    return {"long_giris": neg & (run >= 2) & (run <= 4) & (df.close > sma(df.close, 200)), "long_cikis": pb > 1.0}


@kart("a-kartlar#264.1", "giriş sinyali 264.0 ile aynı (%b(5,1), SMA200); limit derinliği %4-10 motorda yok: piyasa girişi; çıkış %b>1")
def s_a264_1(df): return s_a264_0(df)


@kart("a-kartlar#264.5", "aşırı satım: RSI(14)<rsi_alt=30 (kartta tanım yok); SMA200 üstü; yalnız long; çıkış tanımı yok -> stop/varsayılan")
def s_a264_5(df):
    return {"long_giris": _kn((df.close > sma(df.close, 200)) & (rsi(df.close, V["rsi_n"]) < V["rsi_alt"]))}


@kart("a-kartlar#266.1", "RSI(14) üzerine EMA(21)")
def s_a266_1(df):
    r = rsi(df.close, V["rsi_n"]); e = ema(r, 21)
    return {"long_giris": yukari_kesti(r, e), "short_giris": asagi_kesti(r, e)}


@kart("a-kartlar#267.1", KT + "StochRSI (rsi_n=14, sto_k=14, sto_d=3 yumuşatma); 50 altında K,D yukarı kesişimi son pivot_n=5 bar içinde ve HMA30 yukarı kırılımı; üst TF trendi: close>ust_tf(EMA(ma_uzun), 1W); çıkış close<HMA; yalnız long")
def s_a267_1(df):
    r = rsi(df.close, V["rsi_n"]); lo = r.rolling(V["sto_k"]).min(); hi = r.rolling(V["sto_k"]).max()
    k = (100 * (r - lo) / (hi - lo).replace(0, np.nan)).rolling(V["sto_d"]).mean(); d = k.rolling(V["sto_d"]).mean()
    kes = (yukari_kesti(k, d) & (k < 50)).rolling(V["pivot_n"]).max().fillna(0) > 0; h = hma(df.close, 30)
    ust = df.close > ust_tf(ema(df.close, V["ma_uzun"]), df, "1W")
    return {"long_giris": kes & yukari_kesti(df.close, h) & ust, "long_cikis": df.close < h}


@kart("a-kartlar#267.7", KT + "ROC(roc_n=10); long: ROC>0 ve artıyor, çıkış ROC düşmeye başlayınca; short simetrik")
def s_a267_7(df):
    r = df.close.pct_change(V["roc_n"])
    return {"long_giris": (r > 0) & (r > r.shift(1)), "short_giris": (r < 0) & (r < r.shift(1)), "long_cikis": r < r.shift(1), "short_cikis": r > r.shift(1)}


@kart("a-kartlar#273.2", "Ekim-Nisan ayları long, diğer aylar çıkış (kart 'artır/azalt' -> long/flat); yalnız long")
def s_a273_2(df):
    m = df.index.month; ic = pd.Series((m >= 10) | (m <= 4), index=df.index)
    return {"long_giris": ic, "long_cikis": ~ic}


@kart("a-kartlar#275.2", "yükseliş/düşüş rejimi: trend_yonu; hızlı EMA=EMA(ma_kisa=20); yaklaşma=temas (low<=EMA & close>EMA); simetrik; stop kart: geri çekilme dibi -> varsayılan 2xATR")
def s_a275_2(df):
    e = ema(df.close, V["ma_kisa"]); ty = trend_yonu(df)
    return {"long_giris": (ty == 1) & (df.low <= e) & (df.close > e), "short_giris": (ty == -1) & (df.high >= e) & (df.close < e)}


@kart("a-kartlar#284.0", "N=kanal_n=20 en yüksek/düşük KAPANIŞ; çıkış ters kırılım; ATR stop katı kartta yok: 2.0; pozisyon boyutu motorda yok")
def s_a284_0(df):
    n = V["kanal_n"]; c = df.close; L = c > c.shift(1).rolling(n).max(); S = c < c.shift(1).rolling(n).min()
    return {"long_giris": L, "short_giris": S, "long_cikis": S, "short_cikis": L}


@kart("a-kartlar#289.0", "önceki gün yüksek/düşük (UTC günü); reddetme: üst/alt fitil>=2xgövde (ortak kayan_yildiz/çekiç) ve kapanışın seviyenin içine dönmesi; simetrik")
def s_a289_0(df):
    g = _gun(df)
    return {"short_giris": kayan_yildiz(df) & (df.high >= g.high) & (df.close < g.high), "long_giris": cekic(df) & (df.low <= g.low) & (df.close > g.low)}


def _ema_pivot(df, iptal):
    e = ema(df.close, V["ma_kisa"]); n = V["pivot_n"]; c = df.close.to_numpy(float); ev = e.to_numpy(float)
    kes = yukari_kesti(df.close, e).to_numpy(); pv = pivot_tepe(df, n).to_numpy(float); sig = np.zeros(len(df), bool)
    act = False; start = -1; piv = np.nan
    for i in range(len(df)):
        if kes[i]: act = True; start = i; piv = np.nan; continue
        if not act: continue
        if iptal and c[i] < ev[i]: act = False; continue
        if np.isnan(piv):
            if not np.isnan(pv[i]) and (i - n) > start: piv = pv[i]
        elif c[i] > piv: sig[i] = True; act = False
    return pd.Series(sig, index=df.index)


@kart("a-kartlar#291.0", "EMA=EMA(ma_kisa=20); pivot_tepe(pivot_n=5) ilk pivot; 'EMA'ya yakın' sayısal değil: yalnız EMA altına kapanmama koşulu; kırılım=kapanış>pivot; yalnız long")
def s_a291_0(df): return {"long_giris": _ema_pivot(df, True)}


@kart("a-kartlar#291.4", "EMA-20 alttan yukarı kesişim sonrası ilk pivot_tepe(5) kırılımı (kapanış>pivot); yalnız long")
def s_a291_4(df): return {"long_giris": _ema_pivot(df, False)}


@kart("a-kartlar#291.5", KT + "291.0 ile aynı 3 adımlı kurulum")
def s_a291_5(df): return {"long_giris": _ema_pivot(df, True)}


@kart("a-kartlar#292.0", "pin bar=üst veya alt fitil>=2xgövde (ortak kayan_yildiz/çekiç); sonraki mumun rengi yönünde giriş (yeşil long, kırmızı short); wick yönü şartı yok")
def s_a292_0(df):
    pin = (kayan_yildiz(df) | cekic(df)).shift(1, fill_value=False)
    return {"long_giris": pin & (df.close > df.open), "short_giris": pin & (df.close < df.open)}


@kart("a-kartlar#292.4", "boşluklu dönüş: boğa: 1. kırmızı, 2. doji (ortak doji) high<1. low, 3. yeşil low>2. high; ayı simetrik; EMA(5) filtresi: boğa close>EMA5, ayı close<EMA5; büyük gövde şartı yok")
def s_a292_4(df):
    o, c, h, l = df.open, df.close, df.high, df.low; e = ema(c, 5); d = doji(df).shift(1, fill_value=False)
    bo = (c.shift(2) < o.shift(2)) & d & (h.shift(1) < l.shift(2)) & (c > o) & (l > h.shift(1)) & (c > e)
    ay = (c.shift(2) > o.shift(2)) & d & (l.shift(1) > h.shift(2)) & (c < o) & (h < l.shift(1)) & (c < e)
    return {"long_giris": bo, "short_giris": ay}


@kart("a-kartlar#293.0", "RSI(8) 80/20; 50 barlık en yüksek/düşük kapanış (ilk uç); ikinci uçta fiyat daha uç ve RSI daha az uç (ayrışma); ilk uç mumunun karşı ucunu kapanışla geçince giriş; stop ilk uç ötesi 1-3 mum yerine varsayılan 2xATR, hedef 1:3 -> hedef_atr=6; ilk uç 50 bar sonra geçersiz")
def s_a293_0(df):
    r = rsi(df.close, 8).to_numpy(float); c = df.close.to_numpy(float); lo_ = df.low.to_numpy(float); hi_ = df.high.to_numpy(float)
    mx = df.close.rolling(50).max().to_numpy(float); mn = df.close.rolling(50).min().to_numpy(float)
    L = np.zeros(len(df), bool); S = np.zeros(len(df), bool)
    s1 = None; l1 = None  # (idx, rsi, close, ref, armed)
    for i in range(len(df)):
        if np.isnan(mx[i]): continue
        if c[i] == mx[i] and r[i] > 80:
            if s1 is not None and i - s1[0] <= 50 and c[i] > s1[2] and r[i] < s1[1]: s1 = [s1[0], s1[1], s1[2], s1[3], True]
            elif s1 is None or i - s1[0] > 50 or r[i] > s1[1]: s1 = [i, r[i], c[i], lo_[i], False]
        if s1 is not None and s1[4] and c[i] < s1[3]: S[i] = True; s1 = None
        elif s1 is not None and i - s1[0] > 50: s1 = None
        if c[i] == mn[i] and r[i] < 20:
            if l1 is not None and i - l1[0] <= 50 and c[i] < l1[2] and r[i] > l1[1]: l1 = [l1[0], l1[1], l1[2], l1[3], True]
            elif l1 is None or i - l1[0] > 50 or r[i] < l1[1]: l1 = [i, r[i], c[i], hi_[i], False]
        if l1 is not None and l1[4] and c[i] > l1[3]: L[i] = True; l1 = None
        elif l1 is not None and i - l1[0] > 50: l1 = None
    return {"long_giris": pd.Series(L, index=df.index), "short_giris": pd.Series(S, index=df.index), "hedef_atr": 6.0}


@kart("a-kartlar#296.2", "net trend=önceki 2 barda art arda düşen (yükselen) kapanış (kartta '2-3': alt sınır 2); yutan mum ortak boğa/ayı_yutan; stop 'ATR kesri' -> varsayılan 2xATR")
def s_a296_2(df):
    c = df.close; dn = (c.shift(1) < c.shift(2)) & (c.shift(2) < c.shift(3)); up = (c.shift(1) > c.shift(2)) & (c.shift(2) > c.shift(3))
    return {"long_giris": boga_yutan(df) & dn, "short_giris": ayi_yutan(df) & up}


@kart("a-kartlar#296.5", KT + "pin bar (ortak çekiç/kayan yıldız) önceki gün yüksek/düşüğü veya VWAP(roll hacim_n=20) seviyesine temas; ters yönde işlem")
def s_a296_5(df):
    g = _gun(df); vw = vwap_roll(df, V["hacim_n"])
    S = kayan_yildiz(df) & ((df.high >= g.high) | ((df.high >= vw) & (df.close < vw)))
    L = cekic(df) & ((df.low <= g.low) | ((df.low <= vw) & (df.close > vw)))
    return {"long_giris": L, "short_giris": S}


@kart("a-kartlar#304.4", "sıkışma: BB(20,2) genişliği son n_bar=20'nin en düşüğü (son 20 bar içinde), genişleme ve ilk bant dışı kapanış; simetrik")
def s_a304_4(df):
    L, S, *_ = _sik_kirilim(df); return {"long_giris": L, "short_giris": S}


@kart("a-kartlar#305.0", "SMA(5), RSI(5); yeni oluşan durum giriş; sinyal mumu stop emri yerine motorun piyasa girişi/varsayılan stop")
def s_a305_0(df):
    r = rsi(df.close, 5); s = sma(df.close, 5)
    return {"long_giris": _kn((df.close > s) & (r > 50)), "short_giris": _kn((df.close < s) & (r < 50))}


@kart("a-kartlar#307.1", "klasik failure swing: RSI(14)>70 tepe, geri çekilme dibi, tepeyi aşmayan toparlanma, dip altına kopuş=short; 30 için RSI aynalanarak simetrik long (kart metnindeki '70 altına tekrar' adımı bu şekilde yorumlandı)")
def s_a307_1(df):
    r = rsi(df.close, V["rsi_n"]); n = len(df)
    def calis(rr):
        out = np.zeros(n, bool); st = 0; ext = 0.0; dip = 0.0; zp = False; v = rr.to_numpy(float)
        for i in range(1, n):
            x = v[i]; p = v[i - 1]
            if np.isnan(x) or np.isnan(p): continue
            if st == 0:
                if x > 70: st = 1; ext = x
            elif st == 1:
                if x > 70: ext = max(ext, x)
                else: st = 2; dip = x; zp = False
            else:
                if x >= ext: st = 1 if x > 70 else 0; ext = x
                elif x > p and x > dip: zp = True
                elif x < dip:
                    if zp: out[i] = True; st = 0
                    else: dip = x
        return pd.Series(out, index=df.index)
    return {"short_giris": calis(r), "long_giris": calis(100 - r)}


@kart("a-kartlar#307.5", KT + "RSI(14) 70/30 (rsi_ust/rsi_alt): ilk dokunuşta ters yön")
def s_a307_5(df):
    r = rsi(df.close, V["rsi_n"]); return {"long_giris": _kn(r <= V["rsi_alt"]), "short_giris": _kn(r >= V["rsi_ust"])}


@kart("a-kartlar#308.1", "güçlü yükselen trend: trend_yonu==1; 1 günlük geri çekilme: önceki bar kapanışı bir önceki barın altında, ondan önceki geriye çekilme değil; giriş: kapanış>geri çekilme yüksek; stop kart: dip altı -> varsayılan 2xATR; yalnız long")
def s_a308_1(df):
    c = df.close; gc = (c.shift(1) < c.shift(2)) & (c.shift(2) >= c.shift(3))
    return {"long_giris": gc & (trend_yonu(df).shift(1) == 1) & (c > df.high.shift(1))}


@kart("a-kartlar#311.1", "pivot_noktalari klasik (önceki gün); giriş: kapanışın P'yi kesmesi (üstüne long, altına short); hedef R1/S1 çıkış (kapanış)")
def s_a311_1(df):
    p = pivot_noktalari(df)
    return {"long_giris": yukari_kesti(df.close, p.P), "short_giris": asagi_kesti(df.close, p.P), "long_cikis": df.close >= p.R1, "short_cikis": df.close <= p.S1}


@kart("a-kartlar#311.2", KT + "pivot klasik; temas: son pivot_n=5 barda low<=P (long) / high>=P (short); CCI(cci_n=20) -100 yukarı / +100 aşağı kesişimi teyit")
def s_a311_2(df):
    p = pivot_noktalari(df); c = cci(df, V["cci_n"]); n = V["pivot_n"]
    tl = _b(df.low <= p.P).rolling(n).max().fillna(0) > 0; ts = _b(df.high >= p.P).rolling(n).max().fillna(0) > 0
    return {"long_giris": tl & yukari_kesti(c, -100), "short_giris": ts & asagi_kesti(c, 100)}


@kart("a-kartlar#311.3", KT + "pivot klasik; short: high>P&close<P veya high>R1&close<R1; simetrik long: low<S1&close>S1; stop tuzak ucu -> varsayılan")
def s_a311_3(df):
    p = pivot_noktalari(df); c = df.close
    return {"short_giris": ((df.high > p.P) & (c < p.P)) | ((df.high > p.R1) & (c < p.R1)), "long_giris": (df.low < p.S1) & (c > p.S1)}


@kart("a-kartlar#311.5", KT + "pivot klasik; P'yi kapanışla kesme yönünde giriş; çıkış S2/R2 (kapanış)")
def s_a311_5(df):
    p = pivot_noktalari(df)
    return {"long_giris": yukari_kesti(df.close, p.P), "short_giris": asagi_kesti(df.close, p.P), "long_cikis": df.close >= p.R2, "short_cikis": df.close <= p.S2}


@kart("a-kartlar#315.0", "RSI(2): <15 long, >85 short; çıkış karşıt eşik (long 85 üstü, short 15 altı); trend filtresi seçeneği kullanılmadı")
def s_a315_0(df):
    r = rsi(df.close, 2); return {"long_giris": r < 15, "short_giris": r > 85, "long_cikis": r > 85, "short_cikis": r < 15}


@kart("a-kartlar#315.1", "rejim: trend_yonu; yükselişte RSI(14)<=40 long, çıkış >=80; düşüşte RSI>=60 short, çıkış <=20")
def s_a315_1(df):
    r = rsi(df.close, V["rsi_n"]); ty = trend_yonu(df)
    return {"long_giris": (ty == 1) & (r <= 40), "short_giris": (ty == -1) & (r >= 60), "long_cikis": r >= 80, "short_cikis": r <= 20}


@kart("a-kartlar#315.4", "RSI(10): <30 al, >70 sat(çıkış); yalnız long")
def s_a315_4(df):
    r = rsi(df.close, 10); return {"long_giris": r < 30, "long_cikis": r > 70}


@kart("a-kartlar#315.5", KT + "RSI periyodu '5-7' aralığının alt sınırı 5; eşikler 15/85; ters yön")
def s_a315_5(df):
    r = rsi(df.close, 5); return {"long_giris": _kn(r <= 15), "short_giris": _kn(r >= 85)}


@kart("a-kartlar#316.0", "orta=EMA(9), bant EMA9±bb_k(2.0)*std(bb_n=20); 'yakın'=banda ulaşma (close>=üst/close<=alt); EMA eğimi yönünde")
def s_a316_0(df):
    e = ema(df.close, 9); sd = df.close.rolling(V["bb_n"]).std(); up = e + V["bb_k"] * sd; lo = e - V["bb_k"] * sd
    return {"long_giris": _kn((df.close >= up) & (e > e.shift(1))), "short_giris": _kn((df.close <= lo) & (e < e.shift(1)))}


@kart("a-kartlar#316.1", "BB(20,2) genişlik son n_bar=20 en düşüğü (son 20 bar içinde) ve ilk bant dışı kapanış; simetrik")
def s_a316_1(df):
    L, S, *_ = _sik_kirilim(df); return {"long_giris": L, "short_giris": S}


@kart("a-kartlar#318.0", "'mum al sinyali' tanımsız: boğa yutan veya çekiç; ertesi açılış>sinyal kapanışı ise (tam pozisyon dalı) long; kısmi pozisyon dalı kodlanmadı; yalnız long")
def s_a318_0(df):
    s = (boga_yutan(df) | cekic(df)).shift(1, fill_value=False)
    return {"long_giris": s & (df.open > df.close.shift(1))}


@kart("a-kartlar#322.0", "yatay eğim: trend_yonu==0; SMA(ma_uzun=50)'den atr_kat=2.0 ATR uzaklık; ortalamaya dönüş; çıkış ortalamaya dönünce")
def s_a322_0(df):
    m = sma(df.close, V["ma_uzun"]); a = atr(df, V["atr_n"]); fl = trend_yonu(df) == 0
    return {"long_giris": fl & (df.close < m - V["atr_kat"] * a), "short_giris": fl & (df.close > m + V["atr_kat"] * a), "long_cikis": df.close >= m, "short_cikis": df.close <= m}


@kart("a-kartlar#322.2", KT + "kapitülasyon: asiri_hacim ve gövde>=ATR; sonraki mum kapanışı kapitülasyon mumunun tepe/dibini kırarsa karşı yön (kırmızı mum->long, yeşil->short)")
def s_a322_2(df):
    cap = (asiri_hacim(df) & _buyuk(df)).shift(1, fill_value=False); r = (df.close < df.open).shift(1, fill_value=False); y = (df.close > df.open).shift(1, fill_value=False)
    return {"long_giris": cap & r & (df.close > df.high.shift(1)), "short_giris": cap & y & (df.close < df.low.shift(1))}


@kart("a-kartlar#322.4", "iç mum (ortak ic_mum) t-1; önceki trend: trend_yonu(t-2); ana mum (t-2) aralığının trend tersine kırılımı (kapanış)")
def s_a322_4(df):
    im = ic_mum(df).shift(1, fill_value=False); ty = trend_yonu(df).shift(2)
    return {"short_giris": im & (ty == 1) & (df.close < df.low.shift(2)), "long_giris": im & (ty == -1) & (df.close > df.high.shift(2))}


@kart("a-kartlar#323.2", "HMA(40): kapanışın HMA'yı kesmesi ve sonraki bar kapanışının da aynı tarafta kalması (onay=1 bar); aşağı->short, yukarı->long (simetrik)")
def s_a323_2(df):
    h = hma(df.close, 40); c = df.close
    return {"short_giris": asagi_kesti(c, h).shift(1, fill_value=False) & (c < h), "long_giris": yukari_kesti(c, h).shift(1, fill_value=False) & (c > h)}


@kart("a-kartlar#324.0", "SMA(ma_cok_uzun=200); üstünde long, altına kapanınca çıkış; yalnız long")
def s_a324_0(df):
    m = sma(df.close, V["ma_cok_uzun"]); return {"long_giris": df.close > m, "long_cikis": df.close < m}


@kart("a-kartlar#325.2", "aşırı düşüş: 20 (n_bar) bar getirisi son ma_cok_uzun=200 barın alt %10 diliminde (kartta yüzdelik yok: 190'daki %10 kullanıldı); ters yönde yorum: long; yalnız long")
def s_a325_2(df):
    r = df.close.pct_change(V["n_bar"]); return {"long_giris": _kn(r <= r.rolling(V["ma_cok_uzun"]).quantile(0.10))}


@kart("a-kartlar#330.0", "yavaş stokastik (52,1,10): ham %K(52); hızlı (10,1,5): ham %K(10); long: yavaş K>50 ve hızlı K<=20'ye ilk temas; short: yavaş<50 ve hızlı>=80")
def s_a330_0(df):
    ks = stoch(df, 52, 10)[0]; kf = stoch(df, 10, 5)[0]
    return {"long_giris": (ks > 50) & asagi_kesti(kf, 20.0001), "short_giris": (ks < 50) & yukari_kesti(kf, 79.9999)}


@kart("a-kartlar#330.1", "BB(20,2); trend: trend_yonu; long: low<=alt bant & close>alt bant & yeşil mum (yükseliş trendinde); short simetrik")
def s_a330_1(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); ty = trend_yonu(df)
    return {"long_giris": (ty == 1) & (df.low <= lo) & (df.close > lo) & (df.close > df.open), "short_giris": (ty == -1) & (df.high >= up) & (df.close < up) & (df.close < df.open)}


@kart("a-kartlar#330.3", "stokastik (52,1,10) ham %K 50'yi kesince trend değişimi; ilk geri çekilme=ilk bar low<=BB orta (long)/high>=orta (short); o bar yön mumu ve orta bant üstü/altı kapanışsa giriş; BB(20,2) varsayılan; simetrik")
def s_a330_3(df):
    k = stoch(df, 52, 10)[0]; up_ = yukari_kesti(k, 50).to_numpy(); dn_ = asagi_kesti(k, 50).to_numpy(); lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"])
    m = mid.to_numpy(float); c = df.close.to_numpy(float); o = df.open.to_numpy(float); l = df.low.to_numpy(float); h = df.high.to_numpy(float)
    L = np.zeros(len(df), bool); S = np.zeros(len(df), bool); yon = 0
    for i in range(len(df)):
        if up_[i]: yon = 1; continue
        if dn_[i]: yon = -1; continue
        if yon == 1 and l[i] <= m[i]:
            if c[i] > o[i] and c[i] > m[i]: L[i] = True
            yon = 0
        elif yon == -1 and h[i] >= m[i]:
            if c[i] < o[i] and c[i] < m[i]: S[i] = True
            yon = 0
    return {"long_giris": pd.Series(L, index=df.index), "short_giris": pd.Series(S, index=df.index)}


@kart("a-kartlar#331.2", "Kijun (ichimoku 9/26/52); ATR katı atr_kat=2.0; uzaklaşınca Kijun'a dönüş yönünde giriş; çıkış Kijun'a dönünce")
def s_a331_2(df):
    k = ichimoku(df).kijun; a = atr(df, V["atr_n"])
    return {"long_giris": _kn(df.close < k - V["atr_kat"] * a), "short_giris": _kn(df.close > k + V["atr_kat"] * a), "long_cikis": df.close >= k, "short_cikis": df.close <= k}


@kart("a-kartlar#331.6", KT + "ichimoku 9/26/52; bulut üstü: close>max(span_a,span_b) ve Tenkan'ın Kijun'u yukarı kesmesi=long; simetrik short (bulut altı); bulut içinde işlem yok")
def s_a331_6(df):
    i = ichimoku(df); top = i[["span_a", "span_b"]].max(axis=1); bot = i[["span_a", "span_b"]].min(axis=1)
    return {"long_giris": yukari_kesti(i.tenkan, i.kijun) & (df.close > top), "short_giris": asagi_kesti(i.tenkan, i.kijun) & (df.close < bot)}


@kart("a-kartlar#332.0", "N=n_bar=20; hareket>atr_kat(2.0)xATR; zayıflama: kapanış önceki kapanışın gerisinde ve hacim önceki hacimden düşük; ters yön")
def s_a332_0(df):
    d = df.close - df.close.shift(V["n_bar"]); a = atr(df, V["atr_n"]) * V["atr_kat"]; zay_up = (df.close <= df.close.shift(1)) & (df.volume < df.volume.shift(1)); zay_dn = (df.close >= df.close.shift(1)) & (df.volume < df.volume.shift(1))
    return {"short_giris": (d > a) & zay_up, "long_giris": (d < -a) & zay_dn}


@kart("a-kartlar#332.1", "2-3 günde >=%50 (3 gün; bar sayısı = 3 x günlük bar); momentum kaybı = pompadan sonraki ilk düşen kapanış; yalnız short")
def s_a332_1(df):
    n = int(round(3 * _bpd(df))); pump = (df.close.shift(1) / df.close.shift(1 + n) - 1) >= 0.5
    return {"short_giris": pump & (df.close < df.close.shift(1))}


@kart("a-kartlar#333.1", "N=pivot_n=5; son N mumda en büyük gövde = baskın mum; yönünde (yeşil->long, kırmızı->short) kapanışla kırılım")
def s_a333_1(df):
    n = V["pivot_n"]; g = govde(df).to_numpy(float); c = df.close.to_numpy(float); o = df.open.to_numpy(float); h = df.high.to_numpy(float); l = df.low.to_numpy(float)
    L = np.zeros(len(df), bool); S = np.zeros(len(df), bool)
    for i in range(n, len(df)):
        j = i - n + int(np.argmax(g[i - n:i]))
        if c[j] > o[j] and c[i] > h[j]: L[i] = True
        elif c[j] < o[j] and c[i] < l[j]: S[i] = True
    return {"long_giris": pd.Series(L, index=df.index), "short_giris": pd.Series(S, index=df.index)}


@kart("a-kartlar#335.3", KT + "seviye: önceki UTC günü yüksek/düşük; hacim>1.5x SMA(20); simetrik; kapanışla kırılım")
def s_a335_3(df):
    g = _gun(df); hv = df.volume > 1.5 * df.volume.rolling(20).mean()
    return {"long_giris": yukari_kesti(df.close, g.high) & hv, "short_giris": asagi_kesti(df.close, g.low) & hv}


@kart("a-kartlar#340.0", "6-12 ay aralığının alt sınırı 6 ay (182 gün x günlük bar); getiri>0 long, <0 short (durum)")
def s_a340_0(df):
    r = df.close / df.close.shift(int(round(182 * _bpd(df)))) - 1; return {"long_giris": r > 0, "short_giris": r < 0}


@kart("a-kartlar#341.0", "önceki hafta (UTC haftası) yüksek/düşük (aylık seviye kodlanmadı); yüksek aşılıp altında kapanış=short, düşük aşılıp üstünde kapanış=long")
def s_a341_0(df):
    g = _hafta(df)
    return {"short_giris": (df.high > g.high) & (df.close < g.high), "long_giris": (df.low < g.low) & (df.close > g.low)}


@kart("a-kartlar#341.1", "iç gün (ortak ic_mum) t-1; ana günün aralığı bir tarafı kırıp içine kapanırsa (tuzak) kırılan tarafın tersine: yukarı tuzak=short, aşağı tuzak=long (kart ifadesi belirsiz, bu şekilde yorumlandı)")
def s_a341_1(df):
    im = ic_mum(df).shift(1, fill_value=False)
    return {"short_giris": im & (df.high > df.high.shift(2)) & (df.close < df.high.shift(2)), "long_giris": im & (df.low < df.low.shift(2)) & (df.close > df.low.shift(2))}


@kart("a-kartlar#341.3", "yıllık çapalı VWAP ve hacim ağırlıklı std; ±2 bant; ortalamaya dönüş: üst banda dokunup içe dönünce short, alt için long; çıkış VWAP; trend devamı senaryosu kodlanmadı")
def s_a341_3(df):
    tp = (df.high + df.low + df.close) / 3; v = df.volume; y = df.index.year
    cv = v.groupby(y).cumsum(); cpv = (tp * v).groupby(y).cumsum(); cp2 = (tp * tp * v).groupby(y).cumsum()
    vw = cpv / cv; sd = np.sqrt((cp2 / cv - vw ** 2).clip(lower=0)); up = vw + 2 * sd; lo = vw - 2 * sd
    return {"short_giris": (df.high >= up) & (df.close < up), "long_giris": (df.low <= lo) & (df.close > lo), "long_cikis": df.close >= vw, "short_cikis": df.close <= vw}


@kart("a-kartlar#341.6", "çekiç (ortak cekic) t-1; t barı onun düşüğünü kırmazsa long; kayan yıldız için yüksek kırılmazsa short (kart ifadesi belirsiz)")
def s_a341_6(df):
    return {"long_giris": cekic(df).shift(1, fill_value=False) & (df.low > df.low.shift(1)), "short_giris": kayan_yildiz(df).shift(1, fill_value=False) & (df.high < df.high.shift(1))}


@kart("a-kartlar#344.0", KT + "SMA200 %1 zarf; close<0.99xSMA long, >1.01xSMA short; çıkış zarfın karşı tarafı; stop yok (stop_atr=1e9)")
def s_a344_0(df):
    m = sma(df.close, 200); c = df.close
    return {"long_giris": c < 0.99 * m, "short_giris": c > 1.01 * m, "long_cikis": c > 1.01 * m, "short_cikis": c < 0.99 * m, "stop_atr": 1e9}


@kart("a-kartlar#347.1", "doji=ortak doji (gövde<=0.1 aralık); sonraki kapanış doji yüksek üstü->long, düşük altı->short")
def s_a347_1(df):
    d = doji(df).shift(1, fill_value=False); return {"long_giris": d & (df.close > df.high.shift(1)), "short_giris": d & (df.close < df.low.shift(1))}


@kart("b-kartlar#6.5", KT + "hacim>5xSMA(hacim_n=20); son tepe = Donchian kanal_n=20; yalnız long")
def s_b6_5(df):
    ust, _ = donchian(df, V["kanal_n"]); return {"long_giris": (df.volume > 5 * df.volume.rolling(V["hacim_n"]).mean()) & (df.close > ust)}


@kart("b-kartlar#9.0", "SMA100 trend; HA: art arda >=2 ters renkten sonra trend rengine dönüş; stokastik(8,3,3) K/D kesişimi son pivot_n=5 bar içinde ve K>D(long); stop kart: son dip -> varsayılan")
def s_b9_0(df):
    ho, hc = _ha(df); yes = hc > ho; sm = sma(df.close, 100)
    k = stoch(df, 8, 3)[0].rolling(3).mean(); d = k.rolling(3).mean(); n = V["pivot_n"]
    kl = yukari_kesti(k, d).rolling(n).max().fillna(0) > 0; ks = asagi_kesti(k, d).rolling(n).max().fillna(0) > 0
    L = (df.close > sm) & yes & ~yes.shift(1, fill_value=True) & ~yes.shift(2, fill_value=True) & kl & (k > d)
    S = (df.close < sm) & ~yes & yes.shift(1, fill_value=False) & yes.shift(2, fill_value=False) & ks & (k < d)
    return {"long_giris": L, "short_giris": S}


@kart("b-kartlar#9.1", "HA doji: HA gövde<=0.1 aralık ve iki fitil>=gövde; trend: trend_yonu(t-1); sonraki HA gövdesi trend yönünde ve son n_bar=20 HA gövde ortalamasından büyük; simetrik")
def s_b9_1(df):
    ho, hc = _ha(df); hh = pd.concat([df.high, ho, hc], axis=1).max(axis=1); hl = pd.concat([df.low, ho, hc], axis=1).min(axis=1); g = (hc - ho).abs(); rng = hh - hl
    dj = ((g <= 0.1 * rng) & ((hh - pd.concat([ho, hc], axis=1).max(axis=1)) >= g) & ((pd.concat([ho, hc], axis=1).min(axis=1) - hl) >= g)).shift(1, fill_value=False)
    ort = g.rolling(V["n_bar"]).mean().shift(1); ty = trend_yonu(df).shift(1)
    return {"long_giris": dj & (ty == 1) & (hc > ho) & (g > ort), "short_giris": dj & (ty == -1) & (hc < ho) & (g > ort)}


@kart("b-kartlar#12.6", KT + "yeni dip/zirve=Donchian kanal_n=20 ihlali; ters yönde kapanış=yeşil/kırmızı mum; sonraki bar o mumun yüksek/düşüğünü kırınca giriş; simetrik")
def s_b12_6(df):
    ust, alt = donchian(df, V["kanal_n"]); yd = ((df.low < alt) & (df.close > df.open)).shift(1, fill_value=False); yz = ((df.high > ust) & (df.close < df.open)).shift(1, fill_value=False)
    return {"long_giris": yd & (df.close > df.high.shift(1)), "short_giris": yz & (df.close < df.low.shift(1))}


@kart("b-kartlar#14.3", "pivot klasik (önceki gün); R1'de reddetme (high>=R1 & close<R1)=short, S1'de (low<=S1 & close>S1)=long; çıkış P; kart ölçüm odaklı, tepki giriş sayıldı")
def s_b14_3(df):
    p = pivot_noktalari(df)
    return {"short_giris": (df.high >= p.R1) & (df.close < p.R1), "long_giris": (df.low <= p.S1) & (df.close > p.S1), "long_cikis": df.close >= p.P, "short_cikis": df.close <= p.P}


@kart("b-kartlar#23.3", "SMA10/SMA20 kesişimi; simetrik")
def s_b23_3(df):
    a, b = sma(df.close, 10), sma(df.close, 20); return {"long_giris": yukari_kesti(a, b), "short_giris": asagi_kesti(a, b)}


@kart("b-kartlar#28.0", "düşüş trendi: trend_yonu(t-1)==-1; ortak boğa_yutan; yalnız long")
def s_b28_0(df): return {"long_giris": boga_yutan(df) & (trend_yonu(df).shift(1) == -1)}


@kart("b-kartlar#28.1", "gövdeler ayrık yıldız: boğa: 1. kırmızı, 2. doji (ortak doji) gövdesi 1. gövdenin altında, 3. yeşil gövdesi 2. gövdenin üstünde; ayı simetrik")
def s_b28_1(df):
    o, c = df.open, df.close; mx = df[["open", "close"]].max(axis=1); mn = df[["open", "close"]].min(axis=1); d = doji(df).shift(1, fill_value=False)
    bo = (c.shift(2) < o.shift(2)) & d & (mx.shift(1) < mn.shift(2)) & (c > o) & (mn > mx.shift(1))
    ay = (c.shift(2) > o.shift(2)) & d & (mn.shift(1) > mx.shift(2)) & (c < o) & (mx < mn.shift(1))
    return {"long_giris": bo, "short_giris": ay}


@kart("b-kartlar#28.4", "harami/büyük gövde=ATR'den büyük, küçük=ATR/atr_kat; yön: trend tersi, trend_yonu(t-2)")
def s_b28_4(df):
    ty = trend_yonu(df).shift(2); return {"long_giris": _harami_boga(df) & (ty == -1), "short_giris": _harami_ayi(df) & (ty == 1)}


@kart("b-kartlar#33.4", "EMA(ma_kisa=20)/EMA(ma_uzun=50) (kartta parametre yok); simetrik; karşı kesişimde çıkış")
def s_b33_4(df):
    a, b = ema(df.close, V["ma_kisa"]), ema(df.close, V["ma_uzun"]); L = yukari_kesti(a, b); S = asagi_kesti(a, b)
    return {"long_giris": L, "short_giris": S, "long_cikis": S, "short_cikis": L}


@kart("b-kartlar#35.3", "BB(20,2): orta bandı kapanışla yukarı kesince long, aşağı kesince short (bias); bant kenarı dönüşü: high>=üst&close<üst short, low<=alt&close>alt long; ikisi OR")
def s_b35_3(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); c = df.close
    return {"long_giris": yukari_kesti(c, mid) | ((df.low <= lo) & (c > lo)), "short_giris": asagi_kesti(c, mid) | ((df.high >= up) & (c < up))}


@kart("b-kartlar#36.1", "BB(20,2) dışında kapanış ve range rejimi ADX<adx_esik=25; ortalamaya dönüş yönünde; simetrik")
def s_b36_1(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); rng = adx(df, V["adx_n"])[0] < V["adx_esik"]
    return {"long_giris": _kn((df.close < lo) & rng), "short_giris": _kn((df.close > up) & rng), "long_cikis": df.close >= mid, "short_cikis": df.close <= mid}


@kart("b-kartlar#37.5", KT + "trend: trend_yonu; geri çekilme: low<=EMA(15) (long); momentum dönüşü: close>EMA(5) ve close>önceki close; simetrik")
def s_b37_5(df):
    ty = trend_yonu(df); e5, e15 = ema(df.close, 5), ema(df.close, 15); c = df.close
    return {"long_giris": (ty == 1) & (df.low <= e15) & (c > e5) & (c > c.shift(1)), "short_giris": (ty == -1) & (df.high >= e15) & (c < e5) & (c < c.shift(1))}


@kart("b-kartlar#41.0", "N=n_bar=20; kat=atr_kat=2.0 (kartta yok); gövde>2x ortalama gövde -> hareketin tersine; çıkış SMA(n_bar) ortalamaya dönüş")
def s_b41_0(df):
    g = govde(df); big = g > V["atr_kat"] * g.rolling(V["n_bar"]).mean().shift(1); m = sma(df.close, V["n_bar"])
    return {"long_giris": big & (df.close < df.open), "short_giris": big & (df.close > df.open), "long_cikis": df.close >= m, "short_cikis": df.close <= m}


@kart("b-kartlar#43.0", "EMA 9/13/50; long: 9>13 yukarı kesişim & 13>50; short simetrik; çıkış 9/13 ters durum")
def s_b43_0(df):
    e9, e13, e50 = ema(df.close, 9), ema(df.close, 13), ema(df.close, 50)
    return {"long_giris": yukari_kesti(e9, e13) & (e13 > e50), "short_giris": asagi_kesti(e9, e13) & (e13 < e50), "long_cikis": e9 < e13, "short_cikis": e9 > e13}


@kart("b-kartlar#45.4", "kısa/uzun EMA çifti kartta belirsiz: EMA9/EMA50 kesişimi; long çıkışı close<EMA13 (EMA seçimi belirsiz), short çıkışı close>EMA13")
def s_b45_4(df):
    e9, e13, e50 = ema(df.close, 9), ema(df.close, 13), ema(df.close, 50)
    return {"long_giris": yukari_kesti(e9, e50), "short_giris": asagi_kesti(e9, e50), "long_cikis": df.close < e13, "short_cikis": df.close > e13}


@kart("b-kartlar#49.0", "boşluk=open/önceki close-1 >= yuzde_esik=0.01; yukarı boşluk doldurulup (low<=önceki close) asiri_hacim varsa short (dolum yönünde devam), hacim zayıfsa long (orijinal yön); aşağı boşluk simetrik")
def s_b49_0(df):
    pc = df.close.shift(1); gu = (df.open / pc - 1) >= V["yuzde_esik"]; gd = (df.open / pc - 1) <= -V["yuzde_esik"]; hv = asiri_hacim(df)
    fu = gu & (df.low <= pc) & (df.close < df.open); fd = gd & (df.high >= pc) & (df.close > df.open)
    return {"short_giris": fu & hv | (fd & ~hv), "long_giris": (fd & hv) | (fu & ~hv)}


@kart("b-kartlar#52.3", "sıkışma: BB(20,2) genişliği son n_bar=20 en düşüğü (son 20 bar içinde); kırılım ilk bant dışı kapanış + asiri_hacim + ATR>önceki ATR; simetrik")
def s_b52_3(df):
    L, S, *_ = _sik_kirilim(df); a = atr(df, V["atr_n"]); t = asiri_hacim(df) & (a > a.shift(1))
    return {"long_giris": L & t, "short_giris": S & t}


@kart("b-kartlar#53.1", KT + "NR7 (ortak nr, n=7) t-1; sonraki kapanış t-1 yüksek üstü long / düşük altı short")
def s_b53_1(df):
    n7 = nr(df, 7).shift(1, fill_value=False); return {"long_giris": n7 & (df.close > df.high.shift(1)), "short_giris": n7 & (df.close < df.low.shift(1))}


@kart("b-kartlar#53.6", KT + "SMA5/SMA8 yön; BB(13,2): long: önceki kapanış alt bant altında, şimdi bant içi (yön SMA5>SMA8); short simetrik")
def s_b53_6(df):
    s5, s8 = sma(df.close, 5), sma(df.close, 8); lo, mid, up = bollinger(df.close, 13, 2.0); c = df.close
    return {"long_giris": (s5 > s8) & (c.shift(1) < lo.shift(1)) & (c >= lo), "short_giris": (s5 < s8) & (c.shift(1) > up.shift(1)) & (c <= up)}


@kart("b-kartlar#54.1", "SMA(50) yukarı eğimli (sma>5 bar önce) iken kapanışın SMA'yı yukarı kesmesi=long; yalnız long")
def s_b54_1(df):
    m = sma(df.close, 50); return {"long_giris": yukari_kesti(df.close, m) & (m > m.shift(5))}


@kart("b-kartlar#55.4", "ADR(10)=önceki 10 barın ortalama aralığı; aralık>1.25xADR, alt kuyruk>2.5xgövde, kapanış üst %35; sonraki 1-4 barda orta nokta test edilip (low<=orta) üstünde kapanırsa ve aradaki kapanışlar orta üstündeyse long; limit emir yerine sinyal barı kapanışı; yalnız long")
def s_b55_4(df):
    rng = df.high - df.low; adr = rng.rolling(10).mean().shift(1); g = govde(df); kuyruk = df[["open", "close"]].min(axis=1) - df.low
    rej = (rng > 1.25 * adr) & (kuyruk > 2.5 * g) & ((df.close - df.low) >= 0.65 * rng); mid = (df.high + df.low) / 2; out = pd.Series(False, index=df.index)
    for k in range(1, 5):
        m = mid.shift(k); ok = rej.shift(k, fill_value=False) & (df.low <= m) & (df.close > m)
        for j in range(1, k): ok &= df.close.shift(j) > m
        out |= ok
    return {"long_giris": out}


@kart("b-kartlar#55.5", "reddetme mumu (55.4 tanımı) t-2; emilim t-1: aralık<0.75xADR ve kapanış>orta nokta; giriş: kapanış>emilim YÜKSEĞİ (kartta 'düşük kırılması' yazıyor ama bozulma koşuluyla çeliştiği için yön uyumlu olarak yüksek kırılımı kullanıldı); yalnız long")
def s_b55_5(df):
    rng = df.high - df.low; adr = rng.rolling(10).mean().shift(2); g = govde(df); kuyruk = df[["open", "close"]].min(axis=1) - df.low
    rej = (rng > 1.25 * adr) & (kuyruk > 2.5 * g) & ((df.close - df.low) >= 0.65 * rng); mid = (df.high + df.low) / 2
    em = (rng < 0.75 * adr)
    return {"long_giris": rej.shift(2, fill_value=False) & em.shift(1, fill_value=False) & (df.close.shift(1) > mid.shift(2)) & (df.close > df.high.shift(1))}


@kart("b-kartlar#56.0", "30 hafta=210 gün x günlük bar SMA; close>SMA ve SMA 5 bar önceye göre yukarı=long; close<SMA ve aşağı=short; yatay=işlem yok")
def s_b56_0(df):
    m = sma(df.close, int(round(210 * _bpd(df)))); return {"long_giris": _kn((df.close > m) & (m > m.shift(5))), "short_giris": _kn((df.close < m) & (m < m.shift(5)))}


@kart("c-kartlar#4.1", "275.2 ile aynı: trend_yonu + EMA(20) teması")
def s_c4_1(df): return s_a275_2(df)


@kart("c-kartlar#4.3", KT + "hızlı/yavaş EMA = ma_kisa 20/ma_uzun 50; hedef/stop sayısı yok -> varsayılan")
def s_c4_3(df):
    a, b = ema(df.close, V["ma_kisa"]), ema(df.close, V["ma_uzun"]); return {"long_giris": yukari_kesti(a, b), "short_giris": asagi_kesti(a, b)}


@kart("c-kartlar#6.3", "BB(20,2) Keltner (EMA keltner_n=20 ± keltner_k=2.0 x ATR14) içinde=sıkışma; sıkışma bitince yön: close>BB orta long, altı short (kırılım yönü kartta yok)")
def s_c6_3(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); e = ema(df.close, V["keltner_n"]); a = atr(df, V["atr_n"])
    sq = _b((up < e + V["keltner_k"] * a) & (lo > e - V["keltner_k"] * a)); rel = sq.shift(1, fill_value=False) & ~sq
    return {"long_giris": rel & (df.close > mid), "short_giris": rel & (df.close < mid)}


@kart("c-kartlar#9.2", "BB(20,2) genişliği son 120 barın alt %10 diliminde (t-2); t-1 ilk bant dışı kapanış; t kapanışı da bant dışında (ikinci kapanış)")
def s_c9_2(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); w = (up - lo) / mid; sq = _b(w <= w.rolling(120).quantile(0.10)); c = df.close
    L = sq.shift(2, fill_value=False) & (c.shift(1) > up.shift(1)) & (c.shift(2) <= up.shift(2)) & (c > up)
    S = sq.shift(2, fill_value=False) & (c.shift(1) < lo.shift(1)) & (c.shift(2) >= lo.shift(2)) & (c < lo)
    return {"long_giris": L, "short_giris": S}


@kart("c-kartlar#14.0", "N: trend_yonu(t-1); ters yönde ortak yutan mum (yutma tam: kart 'tamamen kapsıyorsa'); trend yönündekiler elenir; trend yatay ise yok")
def s_c14_0(df):
    ty = trend_yonu(df).shift(1); return {"long_giris": boga_yutan(df) & (ty == -1), "short_giris": ayi_yutan(df) & (ty == 1)}


@kart("c-kartlar#14.1", KT + "fitil>=2xgövde (kartta '2-3': alt sınır 2); kapanış aralığın üst/alt üçte birinde; fitil tersine giriş (alt fitil+üst 1/3 kapanış=long)")
def s_c14_1(df):
    rng = (df.high - df.low).replace(0, np.nan); pos = (df.close - df.low) / rng
    return {"long_giris": _alt_fitil(df) & (pos >= 2 / 3), "short_giris": _ust_fitil(df) & (pos <= 1 / 3)}


@kart("c-kartlar#14.3", "büyük gövde>=ATR, küçük<=ATR/atr_kat; 3. mum 1. mumun orta noktasını geçer; sabah=long, akşam=short")
def s_c14_3(df): return {"long_giris": _sabah(df), "short_giris": _aksam(df)}


@kart("c-kartlar#22.2", "sabah/akşam yıldızı: büyük=gövde>=ATR, küçük<=ATR/atr_kat")
def s_c22_2(df): return {"long_giris": _sabah(df), "short_giris": _aksam(df)}


@kart("c-kartlar#24.3", "yön: yeni zirve (Donchian kanal_n=20 üstü kapanış)=long, yeni dip=short; sezgisel karşıt kol kodlanmadı")
def s_c24_3(df):
    u, a = donchian(df, V["kanal_n"]); return {"long_giris": _kn(df.close > u), "short_giris": _kn(df.close < a)}


@kart("c-kartlar#26.0", "belirgin düşüş: trend_yonu(t-1)==-1 (yatay=geçersiz); ortak boğa_yutan; yalnız long")
def s_c26_0(df): return {"long_giris": boga_yutan(df) & (trend_yonu(df).shift(1) == -1)}


@kart("c-kartlar#26.1", "önemli düşüş: trend_yonu(t-1)==-1; çekiç: alt fitil>=2xgövde; sonraki kapanış çekiç kapanışı üstü; yalnız long")
def s_c26_1(df):
    return {"long_giris": _alt_fitil(df).shift(1, fill_value=False) & (trend_yonu(df).shift(1) == -1) & (df.close > df.close.shift(1))}


@kart("c-kartlar#26.2", "'yaklaşık aynı seviye': |fark|<=yuzde_esik=0.01 x kapanış; trend: trend_yonu(t-1); üst cımbız+yükseliş=short, alt cımbız+düşüş=long")
def s_c26_2(df):
    tol = V["yuzde_esik"] * df.close; ty = trend_yonu(df).shift(1)
    return {"short_giris": ((df.high - df.high.shift(1)).abs() <= tol) & (ty == 1), "long_giris": ((df.low - df.low.shift(1)).abs() <= tol) & (ty == -1)}


@kart("c-kartlar#26.4", "doji=ortak doji; trend_yonu(t-1)==1; sonraki kapanış doji kapanışı altı=short (kart yalnız yükseliş trendini anlatıyor); yalnız short")
def s_c26_4(df):
    return {"short_giris": doji(df).shift(1, fill_value=False) & (trend_yonu(df).shift(1) == 1) & (df.close < df.close.shift(1))}


@kart("c-kartlar#32.2", "dip: trend_yonu(t-1)==-1; alt fitil>=2xgövde; sonraki mum yeşil ve kapanışı önceki (çekiç) kapanışı üstü; yalnız long")
def s_c32_2(df):
    return {"long_giris": _alt_fitil(df).shift(1, fill_value=False) & (trend_yonu(df).shift(1) == -1) & (df.close > df.open) & (df.close > df.close.shift(1))}


@kart("c-kartlar#32.3", "tepe/dip: trend_yonu(t-1); ortak yutan mum; ayı yutan+yükseliş=short, boğa yutan+düşüş=long")
def s_c32_3(df):
    ty = trend_yonu(df).shift(1); return {"long_giris": boga_yutan(df) & (ty == -1), "short_giris": ayi_yutan(df) & (ty == 1)}


@kart("c-kartlar#32.4", "büyük gövde>=ATR, doji=ortak doji, 3. mum ters yönde büyük gövde>=ATR; sabah/akşam")
def s_c32_4(df):
    d = doji(df).shift(1, fill_value=False); o, c = df.open, df.close; b = _buyuk(df)
    return {"long_giris": (c.shift(2) < o.shift(2)) & b.shift(2, fill_value=False) & d & (c > o) & b, "short_giris": (c.shift(2) > o.shift(2)) & b.shift(2, fill_value=False) & d & (c < o) & b}


@kart("c-kartlar#33.4", "aralık: 1 yıl=365 gün x günlük bar; üst/alt %5 dilim; ilk büyük geri çekilme teyidi=kapanışın EMA(ma_kisa=20)'yi son n_bar=20 bar içinde uç görülmüşken kesmesi; ters yön")
def s_c33_4(df):
    n = int(round(365 * _bpd(df))); hh = df.high.rolling(n).max(); ll = df.low.rolling(n).min(); pos = (df.close - ll) / (hh - ll); e = ema(df.close, V["ma_kisa"]); k = V["n_bar"]
    ust = _b(pos >= 0.95).rolling(k).max().fillna(0) > 0; alt = _b(pos <= 0.05).rolling(k).max().fillna(0) > 0
    return {"short_giris": ust & asagi_kesti(df.close, e), "long_giris": alt & yukari_kesti(df.close, e)}


@kart("c-kartlar#40.1", "üst TF trendi: ust_tf(trend_yonu, 1W); kart metnine göre: trend yukarıyken önceki mum düşüğünün kırılması=long (dip alımı), trend aşağıyken önceki yüksek kırılması=short; sinyal tetiği low/high kırılımı")
def s_c40_1(df):
    ut = ust_tf(trend_yonu(df).astype(float), df, "1W")
    return {"long_giris": (ut == 1) & (df.low < df.low.shift(1)), "short_giris": (ut == -1) & (df.high > df.high.shift(1))}


@kart("c-kartlar#44.1", KT + "önceki UTC günü yüksek/düşük; yüksek aşılıp altında kapanış=short, düşük aşılıp üstünde kapanış=long")
def s_c44_1(df):
    g = _gun(df); return {"short_giris": (df.high > g.high) & (df.close < g.high), "long_giris": (df.low < g.low) & (df.close > g.low)}


@kart("c-kartlar#44.4", KT + "pivot klasik; R1/R2 üstü sahte kırılım (high>R & close<R) + ortak kayan yıldız=short, S1/S2 için çekiç=long; hedef 25-30 pip alt sınır 25 pip=%2.5 fiyatla; stop 'sabit' sayısız -> varsayılan 2xATR")
def s_c44_4(df):
    p = pivot_noktalari(df); c = df.close
    S = kayan_yildiz(df) & (((df.high > p.R1) & (c < p.R1)) | ((df.high > p.R2) & (c < p.R2))); L = cekic(df) & (((df.low < p.S1) & (c > p.S1)) | ((df.low < p.S2) & (c > p.S2)))
    lc, sc = _yuzde_cikis(df, L, S, None, 0.025)
    return {"long_giris": L, "short_giris": S, "long_cikis": lc, "short_cikis": sc}


@kart("c-kartlar#45.6", KT + "aşırı uzun fitil: fitil>=2xgövde ve asiri_hacim; fitil orta noktasını geri alırsa (kapanış) fitil tersine: üst fitil=short, alt fitil=long")
def s_c45_6(df):
    hv = asiri_hacim(df).shift(1, fill_value=False); body_t = df[["open", "close"]].max(axis=1); body_b = df[["open", "close"]].min(axis=1)
    mu = (df.high + body_t) / 2; ml = (df.low + body_b) / 2
    return {"short_giris": hv & _ust_fitil(df).shift(1, fill_value=False) & (df.close < mu.shift(1)), "long_giris": hv & _alt_fitil(df).shift(1, fill_value=False) & (df.close > ml.shift(1))}


@kart("c-kartlar#46.2", KT + "sıkışma: BB(20,2) genişliği son n_bar=20 en düşüğü; kırılım: ilk bant dışı kapanış + asiri_hacim; simetrik")
def s_c46_2(df):
    L, S, *_ = _sik_kirilim(df); h = asiri_hacim(df); return {"long_giris": L & h, "short_giris": S & h}


@kart("c-kartlar#47.3", KT + "ii: ardışık 2 iç mum (ortak ic_mum); ana mum t-3 aralığının kapanışla kırılımı yönünde")
def s_c47_3(df):
    ii = ic_mum(df).shift(1, fill_value=False) & ic_mum(df).shift(2, fill_value=False)
    return {"long_giris": ii & (df.close > df.high.shift(3)), "short_giris": ii & (df.close < df.low.shift(3))}


@kart("c-kartlar#48.0", "BB(20,2) genişliği son n_bar=20 en düşüğüne inmiş (son 20 bar içinde), genişliyor ve ilk bant dışı kapanış; simetrik")
def s_c48_0(df):
    L, S, *_ = _sik_kirilim(df); return {"long_giris": L, "short_giris": S}


@kart("c-kartlar#48.1", "CCI(20) +-100: +100 altına dönüş=short, -100 üstüne dönüş=long")
def s_c48_1(df):
    c = cci(df, V["cci_n"]); return {"short_giris": asagi_kesti(c, 100), "long_giris": yukari_kesti(c, -100)}


@kart("c-kartlar#51.1", "ortalamalar EMA(ma_kisa=20)/EMA(ma_uzun=50); yakınsama: aralık küçülüyor ve <atr_kat x ATR; dokunma: low<=EMA kısa<=high; ardından aralık genişliyor (ayrışma); yön: EMA kısa>uzun long")
def s_c51_1(df):
    a, b = ema(df.close, V["ma_kisa"]), ema(df.close, V["ma_uzun"]); gap = (a - b).abs(); at = atr(df, V["atr_n"])
    yak = (gap < gap.shift(1)) & (gap < V["atr_kat"] * at); dok = (df.low <= a) & (df.high >= a); on = (yak & dok).shift(1, fill_value=False); ay = gap > gap.shift(1)
    return {"long_giris": on & ay & (a > b), "short_giris": on & ay & (a < b)}


@kart("a-kartlar#242.6", KT + "yön: trend_yonu; orta banda (BB 20,2) geri çekilme: low<=orta (long) / high>=orta (short); dönüş mumu: ortak boğa_yutan|çekiç (long), ayı_yutan|kayan_yıldız (short); stop/hedef kartta seviye tabanlı -> varsayılan")
def s_a242_6(df):
    lo, mid, up = bollinger(df.close, V["bb_n"], V["bb_k"]); ty = trend_yonu(df)
    return {"long_giris": (ty == 1) & (df.low <= mid) & (boga_yutan(df) | cekic(df)), "short_giris": (ty == -1) & (df.high >= mid) & (ayi_yutan(df) | kayan_yildiz(df))}


@kart("a-kartlar#291.2", "kırılım onayı kolu: 291.0 ile aynı kurulum (EMA(20) üstü ilk pivot_tepe(5) kırılımı); ilk geri çekilme kolu ve karşılaştırma ölçümü kodlanmadı; yalnız long")
def s_a291_2(df): return {"long_giris": _ema_pivot(df, True)}


@kart("b-kartlar#59.2", "kısa/uzun MA = EMA(ma_kisa=20)/EMA(ma_uzun=50); yön=kısa>uzun; giriş: geri çekilme teması (low<=EMA kısa & close>EMA kısa); çıkış ters kesişim; simetrik")
def s_b59_2(df):
    a, b = ema(df.close, V["ma_kisa"]), ema(df.close, V["ma_uzun"])
    return {"long_giris": (a > b) & (df.low <= a) & (df.close > a), "short_giris": (a < b) & (df.high >= a) & (df.close < a), "long_cikis": asagi_kesti(a, b), "short_cikis": yukari_kesti(a, b)}


# ---------------------------------------------------------------- KODLANMADI
_F = "filtre: giriş yok"
for _i in ["a-kartlar#233.0", "a-kartlar#239.5", "a-kartlar#243.0", "a-kartlar#244.1", "a-kartlar#248.0", "a-kartlar#248.4", "a-kartlar#265.0", "a-kartlar#267.0",
           "a-kartlar#298.0", "a-kartlar#304.1", "a-kartlar#309.1", "a-kartlar#323.0", "a-kartlar#327.2", "a-kartlar#329.0", "a-kartlar#343.0", "a-kartlar#346.0", "a-kartlar#346.1",
           "b-kartlar#21.0", "b-kartlar#26.0", "b-kartlar#26.4", "b-kartlar#37.0", "b-kartlar#38.0", "b-kartlar#42.0", "b-kartlar#44.2", "b-kartlar#35.1",
           "c-kartlar#11.2", "c-kartlar#15.1", "c-kartlar#28.1", "c-kartlar#28.4", "c-kartlar#29.0", "c-kartlar#39.0", "c-kartlar#41.1", "c-kartlar#44.0", "c-kartlar#51.0"]:
    KODLANMADI[_i] = _F
for _i, _n in {"a-kartlar#236.1": "çıkış modu seçimi", "a-kartlar#236.4": "zaman bazlı çıkış", "a-kartlar#245.1": "yalnız çıkış kuralı", "a-kartlar#251.1": "emir iptal kuralı",
               "a-kartlar#249.3": "pozisyon boyutu/kademeli giriş", "a-kartlar#297.1": "risk-ödül filtresi", "a-kartlar#300.4": "kısmi kâr/çıkış", "a-kartlar#325.3": "eşik ayarı/filtre",
"b-kartlar#3.0": "yalnız çıkış kuralı", "b-kartlar#25.4": "emir yürütme (limit)", "b-kartlar#32.2": "pozisyon yönetimi (breakeven)", "b-kartlar#52.4": "yalnız kısmi kâr/çıkış",
               "c-kartlar#24.0": "ölçüm/filtre", "a-kartlar#275.4": "yalnız kısmi kapama/çıkış", "a-kartlar#330.5": "günlük sinyal tanımı yok, yalnız giriş inceltme", "c-kartlar#45.4": "pozisyon boyutu/ekleme", "c-kartlar#30.2": "kural metninde giriş koşulu yok (çapalı eğri tanımsız)", "a-kartlar#304.1": "onay koşulu, tek başına giriş değil"}.items():
    if _n: KODLANMADI[_i] = _F + " (" + _n + ")"
_Z = "saat penceresi"
for _i in ["a-kartlar#234.0", "a-kartlar#234.1", "a-kartlar#240.0", "a-kartlar#251.4", "a-kartlar#253.6", "a-kartlar#256.0", "a-kartlar#256.1", "a-kartlar#256.6", "a-kartlar#262.2",
           "a-kartlar#288.5", "a-kartlar#319.0", "a-kartlar#322.5", "a-kartlar#329.1", "a-kartlar#333.0", "a-kartlar#347.0", "b-kartlar#14.2", "b-kartlar#19.1", "b-kartlar#52.1", "b-kartlar#57.3",
           "b-kartlar#60.1", "b-kartlar#60.2", "b-kartlar#60.3", "b-kartlar#60.5", "b-kartlar#61.4", "b-kartlar#67.1", "c-kartlar#5.0", "c-kartlar#17.6", "c-kartlar#24.6", "c-kartlar#34.7",
           "c-kartlar#41.2", "c-kartlar#44.5", "c-kartlar#44.7", "c-kartlar#45.3", "c-kartlar#49.0"]:
    KODLANMADI[_i] = _Z
_M = "çoklu varlık"
for _i in ["a-kartlar#231.1", "a-kartlar#231.2", "a-kartlar#238.4", "a-kartlar#285.7", "a-kartlar#292.1", "a-kartlar#302.0", "a-kartlar#303.2", "a-kartlar#303.5", "a-kartlar#340.1", "a-kartlar#340.5",
           "a-kartlar#343.1", "b-kartlar#27.2", "b-kartlar#46.3", "b-kartlar#49.4", "b-kartlar#54.0", "b-kartlar#58.1", "b-kartlar#61.0", "c-kartlar#17.0", "c-kartlar#17.1", "c-kartlar#33.0",
           "c-kartlar#33.6", "c-kartlar#35.3", "c-kartlar#36.0"]:
    KODLANMADI[_i] = _M
for _i in ["a-kartlar#280.0", "a-kartlar#303.1", "b-kartlar#46.2", "c-kartlar#8.1"]:
    KODLANMADI[_i] = "vadeli verisi yok"
