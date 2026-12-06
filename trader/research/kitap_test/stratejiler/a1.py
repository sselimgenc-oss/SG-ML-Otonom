"""a1: A_1.txt kartları. Her koşul kartın kural metninden; eksik değerler VARSAYILAN/standart fonksiyonlardan (NOT'a yazıldı)."""
from ortak import *
import numpy as np, pandas as pd
STRATEJILER, KODLANMADI, NOT = {}, {}, {}
P_ = "a-kartlar#"
PIP = 0.001   # kural 6: 1 pip = %0,1


def K(i, not_=""):
    def d(f):
        STRATEJILER[P_ + i] = f; NOT[P_ + i] = not_; return f
    return d


def X(i, neden): KODLANMADI[P_ + i] = neden


def _o(l=None, s=None, lc=None, sc=None, **kw):
    r = {"long_giris": l, "short_giris": s, "long_cikis": lc, "short_cikis": sc}
    r = {k: v for k, v in r.items() if v is not None}; r.update(kw); return r


def _bo(x, idx):
    if x is None: return np.zeros(len(idx), bool)
    return pd.Series(x, index=idx).fillna(False).astype(bool).to_numpy()


def _ar(x, idx):
    if x is None: return np.full(len(idx), np.nan)
    return pd.Series(x, index=idx).astype(float).to_numpy()


def _sim(df, lg, sg, sl=None, ss=None, tl=None, ts=None):
    """Kartın fiyat/yüzde/swing stop ve hedefini motorun giriş mantığıyla (sinyal+1 açılış) izler; çıkış bayrağı üretir."""
    idx = df.index; n = len(idx)
    lg, sg = _bo(lg, idx), _bo(sg, idx); sl, ss, tl, ts = (_ar(x, idx) for x in (sl, ss, tl, ts))
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    lc = np.zeros(n, bool); sc = np.zeros(n, bool); pos = 0; st = tg = np.nan
    for i in range(1, n):
        j = i - 1
        if pos == 1 and sg[j] and not lg[j]: pos = 0
        elif pos == -1 and lg[j] and not sg[j]: pos = 0
        if pos == 0 and lg[j] != sg[j]:
            if lg[j]:
                pos = 1; st = sl[j] if sl[j] < c[j] else np.nan; tg = tl[j] if tl[j] > c[j] else np.nan
            else:
                pos = -1; st = ss[j] if ss[j] > c[j] else np.nan; tg = ts[j] if ts[j] < c[j] else np.nan
        if pos == 1 and ((not np.isnan(st) and l[i] <= st) or (not np.isnan(tg) and h[i] >= tg)): lc[i] = True; pos = 0
        elif pos == -1 and ((not np.isnan(st) and h[i] >= st) or (not np.isnan(tg) and l[i] <= tg)): sc[i] = True; pos = 0
    return pd.Series(lc, idx), pd.Series(sc, idx)


def _dip(df): return pivot_dip(df, V["pivot_n"]).ffill()
def _tepe(df): return pivot_tepe(df, V["pivot_n"]).ffill()


def _ha(df):
    ca = ((df.open + df.high + df.low + df.close) / 4).to_numpy(); oo = df.open.to_numpy(); o = np.empty(len(df)); o[0] = oo[0]
    for i in range(1, len(df)): o[i] = (o[i - 1] + ca[i - 1]) / 2
    return pd.Series(o, df.index), pd.Series(ca, df.index)


def _supertrend(df, n, k):
    """k: sayı ya da dizi. Döner: yön (+1/-1), son dönüşte aşılan bant seviyesi."""
    a = atr(df, n).to_numpy(); h = df.high.to_numpy(); l = df.low.to_numpy(); c = df.close.to_numpy(); N = len(c)
    k = np.full(N, float(k)) if np.isscalar(k) else np.asarray(k, float)
    hl2 = (h + l) / 2; ub = hl2 + k * a; lb = hl2 - k * a; fu = ub.copy(); fl = lb.copy(); d = np.ones(N); lv = np.full(N, np.nan)
    for i in range(1, N):
        if np.isnan(ub[i]) or np.isnan(fu[i - 1]): d[i] = d[i - 1]; lv[i] = lv[i - 1]; continue
        fu[i] = ub[i] if (ub[i] < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = lb[i] if (lb[i] > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        d[i] = d[i - 1]; lv[i] = lv[i - 1]
        if d[i - 1] == 1 and c[i] < fl[i]: d[i] = -1; lv[i] = fl[i]
        elif d[i - 1] == -1 and c[i] > fu[i]: d[i] = 1; lv[i] = fu[i]
    return pd.Series(d, df.index), pd.Series(lv, df.index)


def _linreg(c, n):
    x = np.arange(n, dtype=float); xm = x.mean(); den = ((x - xm) ** 2).sum()
    def uc(y): b = ((x - xm) * (y - y.mean())).sum() / den; return y.mean() - b * xm + b * (n - 1)
    def sd(y): b = ((x - xm) * (y - y.mean())).sum() / den; return np.std(y - (y.mean() + b * (x - xm)))
    return c.rolling(n).apply(uc, raw=True), c.rolling(n).apply(sd, raw=True)


def _sto_gecis(k, esik, uc, yon):
    kv = k.to_numpy(); out = np.zeros(len(kv), bool); inn = ext = False
    for i, v in enumerate(kv):
        if np.isnan(v): continue
        if (v < esik) if yon > 0 else (v > esik):
            inn = True; ext = ext or ((v <= uc) if yon > 0 else (v >= uc))
        else:
            if inn and ext: out[i] = True
            inn = ext = False
    return pd.Series(out, k.index)


def _kural(df):
    return "1W" if df.index.to_series().diff().median() >= pd.Timedelta("1D") else "1D"


def _htf(df, f):
    """Bir üst periyotta (1d->haftalık, 4h->günlük) f(htf_df) serisi; ileriye bakmadan."""
    g = df.resample(_kural(df), label="right", closed="right").agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
    return f(g).reindex(df.index, method="ffill").shift(1)


def _gecmis(s, ay):
    return pd.Series(s.reindex(s.index - pd.DateOffset(months=ay), method="ffill").to_numpy(), s.index)


def _slow(df, k, d): return stoch(df, k, d)[1]      # (k, yavaşlatma/d) -> yavaş %K
def _bw(df): lo, m, up = bollinger(df.close, V["bb_n"], V["bb_k"]); return (up - lo) / m
def _sqz(w, n): return (w == w.rolling(n).min()).shift(1)   # önceki bar son n barın en dar bant genişliği


def _cpr(df):
    g = df.resample("1D").agg({"high": "max", "low": "min", "close": "last"}).dropna().shift(1).reindex(df.index, method="ffill")
    P = (g.high + g.low + g.close) / 3; bc = (g.high + g.low) / 2; tc = 2 * P - bc
    return pd.concat([bc, tc], axis=1).min(axis=1), pd.concat([bc, tc], axis=1).max(axis=1)


# ===================== KODLANANLAR =====================
@K("1.0", "stokastik/MACD periyotları varsayılan; stop=son destek/direnç(son onaylı pivot)±1 pip; hedef 15 pip(M1 değeri; M5=25) %1,5; motor ATR stopu kapatıldı (stop_atr=50); kart kısa zaman dilimi")
def s_1_0(df):
    c = df.close; m, _, _ = macd(c, *V["macd"]); k, _ = stoch(df, V["sto_k"], V["sto_d"])
    lg = (m > 0) & yukari_kesti(k, 20); sg = (m < 0) & asagi_kesti(k, 80)
    lc, sc = _sim(df, lg, sg, _dip(df) * (1 - PIP), _tepe(df) * (1 + PIP), c * (1 + 15 * PIP), c * (1 - 15 * PIP))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("3.0", "RSI(2) kartta; eşikler rsi_alt/rsi_ust, trend=trend_yonu(df)==1; yalnız long; kart kısa zaman dilimi")
def s_3_0(df):
    r = rsi(df.close, 2)
    return _o((r < V["rsi_alt"]) & (trend_yonu(df) == 1), lc=r > V["rsi_ust"])


@K("3.4", "standart RSI failure swing (alt/üst=rsi_alt/rsi_ust, rsi_n=14): aşırı bölgeden çık, geri çekil ama bölgeye girme, tepeyi/dibi kır; iki yön simetrik")
def s_3_4(df):
    r = rsi(df.close, V["rsi_n"]).to_numpy(); n = len(r); lo = V["rsi_alt"]; hi = V["rsi_ust"]
    L = np.zeros(n, bool); S = np.zeros(n, bool)
    sa = 0; pk = 0.0; pb = False; sb = 0; tr = 0.0; pb2 = False
    for i in range(n):
        v = r[i]
        if np.isnan(v): continue
        if v < lo: sa = 1; pb = False
        elif sa == 1: sa = 2; pk = v; pb = False
        elif sa == 2:
            if v > pk:
                if pb: L[i] = True; sa = 0
                else: pk = v
            elif v < pk: pb = True
        if v > hi: sb = 1; pb2 = False
        elif sb == 1: sb = 2; tr = v; pb2 = False
        elif sb == 2:
            if v < tr:
                if pb2: S[i] = True; sb = 0
                else: tr = v
            elif v > tr: pb2 = True
    return _o(pd.Series(L, df.index), pd.Series(S, df.index))


@K("4.1", "hacim=3x ortalama (kartta), büyük gövde=gövde>atr_kat*ATR, ortalama hacim_n; yalnız long; kart kısa zaman dilimi")
def s_4_1(df):
    c = df.close; cap = ((df.volume > 3 * sma(df.volume, V["hacim_n"])) & ((df.open - c) > V["atr_kat"] * atr(df, V["atr_n"]))).shift(2)
    return _o(cap & (c > c.shift(1)))


@K("4.4", "sıkışma=BB genişliği son n_bar barın en düşüğü (önceki bar), MA'lar yakın=|SMA20-SMA50|/kapanış<yuzde_esik; kırılım=kapanış BB bandı dışında; iki yön (simetrik)")
def s_4_4(df):
    c = df.close; lo, m, up = bollinger(c, V["bb_n"], V["bb_k"]); w = (up - lo) / m
    yak = (abs(sma(c, V["ma_kisa"]) - sma(c, V["ma_uzun"])) / c).shift(1) < V["yuzde_esik"]
    sq = _sqz(w, V["n_bar"]) & yak
    return _o(sq & (c > up), sq & (c < lo))


@K("4.5", "ana mum=önceki mum; iç bar sonrası kapanış ana mum yüksek/düşüğünü kırarsa o yönde; iki yön; kart kısa zaman dilimi")
def s_4_5(df):
    ic = ic_mum(df).shift(1); return _o(ic & (df.close > df.high.shift(2)), ic & (df.close < df.low.shift(2)))


@K("8.1", "'hızlı EMA dizilimi'=EMA20>EMA50 (ma_kisa/ma_uzun); aşırı bölge=sto_alt/sto_ust (10/90 yakını yerine); iki yön; üst TF onayı uygulanmadı")
def s_8_1(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"]); e1 = ema(df.close, V["ma_kisa"]); e2 = ema(df.close, V["ma_uzun"])
    return _o(yukari_kesti(k, d) & (k <= V["sto_alt"]) & (e1 > e2), asagi_kesti(k, d) & (k >= V["sto_ust"]) & (e1 < e2))


@K("8.2", "üst TF=bir üst periyot (1d->hafta, 4h->gün) stokastik; df TF stokastik çaprazı oluştu ama üst TF K,D'yi henüz çaprazlamadı (erken giriş); iki yön; kart kısa zaman dilimi")
def s_8_2(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"])
    uk = _htf(df, lambda g: stoch(g, V["sto_k"], V["sto_d"])[0]); ud = _htf(df, lambda g: stoch(g, V["sto_k"], V["sto_d"])[1])
    return _o(yukari_kesti(k, d) & (uk <= ud), asagi_kesti(k, d) & (uk >= ud))


@K("8.5", "EMA20/50 dizilimi + stokastik K/D çakışması aşırı bölgede (sto_alt/sto_ust); iki yön; kart kısa zaman dilimi")
def s_8_5(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"]); e1 = ema(df.close, V["ma_kisa"]); e2 = ema(df.close, V["ma_uzun"])
    return _o(yukari_kesti(k, d) & (k <= V["sto_alt"]) & (e1 > e2), asagi_kesti(k, d) & (k >= V["sto_ust"]) & (e1 < e2))


@K("9.3", "klasik pivot (önceki gün H/L/C), R1/S1 kırılımı (kapanış), iki yön simetrik; geri dönüş kolu kodlanmadı; kart kısa zaman dilimi")
def s_9_3(df):
    p = pivot_noktalari(df); c = df.close
    return _o(yukari_kesti(c, p.R1), asagi_kesti(c, p.S1))


@K("17.3", "kısa/uzun=SMA ma_kisa/ma_uzun; kesişim + kapanış her ikisinin aynı tarafında; iki yön")
def s_17_3(df):
    c = df.close; a = sma(c, V["ma_kisa"]); b = sma(c, V["ma_uzun"])
    return _o(yukari_kesti(a, b) & (c > a) & (c > b), asagi_kesti(a, b) & (c < a) & (c < b))


@K("18.0", "teyit: hacim>hacim_kat*ort veya gövde>ATR; 'kırılım/geri çekilme seviyesi' koşulu tanımsız olduğundan eklenmedi; yutan mum yönünde iki yön")
def s_18_0(df):
    t = asiri_hacim(df) | (govde(df) > atr(df, V["atr_n"]))
    return _o(boga_yutan(df) & t, ayi_yutan(df) & t)


@K("18.2", "doji=ortak.doji(oran 0,1); 'dar sıkışma' koşulu tanımsız olduğundan eklenmedi; sonraki mum doji yüksek/düşüğünü kapanışla kırarsa; iki yön")
def s_18_2(df):
    dj = doji(df).shift(1); return _o(dj & (df.close > df.high.shift(1)), dj & (df.close < df.low.shift(1)))


@K("19.2", "trend=trend_yonu(df); kısa EMA=EMA ma_kisa; orta EMA=ma_uzun; temas (low<=EMA) ve EMA üstünde kapanış; stop=orta EMA'nın karşı tarafında kapanış; iki yön")
def s_19_2(df):
    c = df.close; e1 = ema(c, V["ma_kisa"]); e2 = ema(c, V["ma_uzun"]); t = trend_yonu(df)
    return _o((t == 1) & (df.low <= e1) & (c > e1), (t == -1) & (df.high >= e1) & (c < e1), c < e2, c > e2)


@K("19.3", "kısa/orta=EMA ma_kisa/ma_uzun, uzun=EMA ma_cok_uzun yönü=eğim; kesişim uzun EMA eğimi yönündeyse; kart kısa zaman dilimi")
def s_19_3(df):
    c = df.close; a = ema(c, V["ma_kisa"]); b = ema(c, V["ma_uzun"]); u = ema(c, V["ma_cok_uzun"]); e = u - u.shift(1)
    return _o(yukari_kesti(a, b) & (e > 0), asagi_kesti(a, b) & (e < 0))


@K("21.3", "kanal n=kanal_n, regresyon çizgisi ±2 sd (kartta); dokunma+kapanış kanal içine dönüş; hedef=orta çizgi; iki yön")
def s_21_3(df):
    m, sd = _linreg(df.close, V["kanal_n"]); lo = m - 2 * sd; up = m + 2 * sd; c = df.close
    return _o((df.low <= lo) & (c > lo), (df.high >= up) & (c < up), c >= m, c <= m)


@K("21.4", "VWAP=vwap_roll(hacim_n) (gün içi sıfırlama yok), sapma=bb_k*std(kapanış-VWAP); çıkış VWAP'a dönüşte; sabit stop sayısı yok->motor stopu; kart kısa zaman dilimi")
def s_21_4(df):
    c = df.close; v = vwap_roll(df, V["hacim_n"]); sd = (c - v).rolling(V["hacim_n"]).std(); k = V["bb_k"]
    return _o(c < v - k * sd, c > v + k * sd, c >= v, c <= v)


@K("21.5", "P=klasik pivot(önceki bar); aşırı sapma=|kapanış-P|/P>yuzde_esik; çıkış P'ye dönüş; S/R stop=S1/R1")
def s_21_5(df):
    p = pivot_noktalari(df); c = df.close; dv = (c - p.P) / p.P
    lg = dv < -V["yuzde_esik"]; sg = dv > V["yuzde_esik"]
    lc, sc = _sim(df, lg, sg, p.S1, p.R1, p.P, p.P)
    return _o(lg, sg, lc | (c >= p.P), sc | (c <= p.P), stop_atr=50.0)


@K("23.0", "fitil>=2/3, gövde<=1/3 (kartta); 'test edilmiş yatay seviye'=son onaylı pivot dip/tepe (ffill) değme; stop fitil ucu+-4 pip (3-5 ortası); boğa pin=long, ayı pin=short")
def s_23_0(df):
    r = df.high - df.low; alt = df[["open", "close"]].min(axis=1) - df.low; ust = df.high - df[["open", "close"]].max(axis=1); g = govde(df)
    lg = (r > 0) & (alt >= 2 / 3 * r) & (g <= r / 3) & (df.low <= _dip(df))
    sg = (r > 0) & (ust >= 2 / 3 * r) & (g <= r / 3) & (df.high >= _tepe(df))
    lc, sc = _sim(df, lg, sg, df.low * (1 - 4 * PIP), df.high * (1 + 4 * PIP))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("23.2", "pin bar=ortak.cekic/kayan_yildiz(oran 2); sonraki mum pin barın yüksek/düşüğünü kapanışla kırarsa; boğa pin long, ayı pin short")
def s_23_2(df):
    return _o(cekic(df).shift(1) & (df.close > df.high.shift(1)), kayan_yildiz(df).shift(1) & (df.close < df.low.shift(1)))


@K("26.4", "hareket=(kapanış-kapanış[n_bar])/ATR; eşik=atr_kat; aşırı yukarı->short, aşağı->long")
def s_26_4(df):
    mv = (df.close - df.close.shift(V["n_bar"])) / atr(df, V["atr_n"])
    return _o(mv < -V["atr_kat"], mv > V["atr_kat"])


@K("35.1", "trend=EMA ma_kisa/ma_uzun dizilimi; CCI(5) -100'ü yukarı / +100'ü aşağı keser; iki yön; kart kısa zaman dilimi")
def s_35_1(df):
    x = cci(df, 5); t = ema(df.close, V["ma_kisa"]) > ema(df.close, V["ma_uzun"])
    return _o(t & yukari_kesti(x, -V["cci_esik"]), ~t & asagi_kesti(x, V["cci_esik"]))


@K("45.2", "supertrend ATR n=atr_n; çarpan=atr_kat*(0,5+ATR'nin n_bar penceresindeki yüzdelik sırası) (yüksek ATR rejiminde artar); dönüşte giriş; iki yön")
def s_45_2(df):
    pr = atr(df, V["atr_n"]).rolling(V["n_bar"]).rank(pct=True)
    d, _ = _supertrend(df, V["atr_n"], (V["atr_kat"] * (0.5 + pr)).fillna(V["atr_kat"]).to_numpy())
    return _o((d == 1) & (d.shift(1) == -1), (d == -1) & (d.shift(1) == 1))


@K("45.5", "ATR 7-10 / çarpan 2-3 aralığından üst uç: ATR(10), çarpan 3; yön dönüşünde iki yön; kart kısa zaman dilimi; maliyet testi motorda")
def s_45_5(df):
    d, _ = _supertrend(df, 10, 3.0); return _o((d == 1) & (d.shift(1) == -1), (d == -1) & (d.shift(1) == 1))


@K("45.6", "supertrend ATR n=atr_n, çarpan=atr_kat; dönüşte aşılan bandı ATR*atr_kat kadar geçince giriş (dönüşten sonra); iki yön")
def s_45_6(df):
    d, lv = _supertrend(df, V["atr_n"], V["atr_kat"]); a = atr(df, V["atr_n"]); c = df.close
    return _o((d == 1) & yukari_kesti(c, lv + V["atr_kat"] * a), (d == -1) & asagi_kesti(c, lv - V["atr_kat"] * a))


@K("46.0", "RSI(8) kartta; MA=SMA ma_kisa; RSI ve fiyat aynı barda dipten dönüş (vadi sonrası yükseliş); trend=fiyat MA üstü/altı; kart kısa zaman dilimi")
def s_46_0(df):
    c = df.close; r = rsi(c, 8); m = sma(c, V["ma_kisa"])
    up = (r > r.shift(1)) & (r.shift(1) < r.shift(2)) & (c > c.shift(1)) & (c.shift(1) < c.shift(2))
    dn = (r < r.shift(1)) & (r.shift(1) > r.shift(2)) & (c < c.shift(1)) & (c.shift(1) > c.shift(2))
    return _o(up & (c > m), dn & (c < m))


@K("47.0", "kart test kuralı: yavaş stokastik aşırı bölgeden dönüş (K,D üstü keser & K<=sto_alt son bar), RSI 50'yi keser, MACD histogramı aynı yöne döner (hepsi aynı barda değil: stokastik dönüşü son pivot_n bar içinde); iki yön")
def s_47_0(df):
    c = df.close; k, d = stoch(df, V["sto_k"], V["sto_d"]); r = rsi(c, V["rsi_n"]); _, _, h = macd(c, *V["macd"]); w = V["pivot_n"]
    su = (yukari_kesti(k, d) & (k.shift(1) <= V["sto_alt"])).rolling(w).max() > 0; sd_ = (asagi_kesti(k, d) & (k.shift(1) >= V["sto_ust"])).rolling(w).max() > 0
    return _o(su & yukari_kesti(r, 50) & (h > h.shift(1)), sd_ & asagi_kesti(r, 50) & (h < h.shift(1)))


@K("48.0", "hacim ort=10, patlama=2x (kartta); trend=trend_yonu; geri çekilmede önceki bar hacmi<ort; yapı kırılımı=kapanış önceki pivot_n barın en yüksek/düşüğünü geçer; iki yön; kart kısa zaman dilimi")
def s_48_0(df):
    v = df.volume; a = sma(v, 10); t = trend_yonu(df); lull = (v < a).shift(1); burst = v > 2 * a
    return _o((t == 1) & lull & burst & (df.close > df.high.shift(1).rolling(V["pivot_n"]).max()),
              (t == -1) & lull & burst & (df.close < df.low.shift(1).rolling(V["pivot_n"]).min()))


@K("49.0", "sıkışma=BB genişliği n_bar barın en düşüğü (önceki bar); kırılım=Donchian(kanal_n) dışı kapanış; stop=sıkışma aralığının karşı ucu (karşı Donchian)")
def s_49_0(df):
    up, lo = donchian(df, V["kanal_n"]); sq = _sqz(_bw(df), V["n_bar"]); c = df.close
    return _o(sq & (c > up), sq & (c < lo), c < lo, c > up)


@K("49.7", "3 mum kalıbı: son mum önceki iki mumun dışına taşıp (low<min(düşük1,2) / high>max(yüksek1,2)) ters yönde kapanır (close>open / close<open); ML filtresi uygulanmadı; kart 1d")
def s_49_7(df):
    return _o((df.low < pd.concat([df.low.shift(1), df.low.shift(2)], axis=1).min(axis=1)) & (df.close > df.open),
              (df.high > pd.concat([df.high.shift(1), df.high.shift(2)], axis=1).max(axis=1)) & (df.close < df.open))


@K("50.0", "ana mum=iç barın öncesi; kapanış ana mum dışında; stop=ana mumun karşı ucu; hedef 1x/1,5x/2x kademeli çıkış desteklenmiyor (hedef konmadı); iki yön")
def s_50_0(df):
    ic = ic_mum(df).shift(1); c = df.close
    lg = ic & (c > df.high.shift(2)); sg = ic & (c < df.low.shift(2))
    lc, sc = _sim(df, lg, sg, df.low.shift(2), df.high.shift(2))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("53.4", "kriz=ATR/SMA(ATR,n_bar)>atr_kat; ilk toparlanma mumu=önceki bar kırmızı, bu bar yeşil; yalnız long; ATR eşiği varsayılan")
def s_53_4(df):
    a = atr(df, V["atr_n"]); cr = (a / sma(a, V["n_bar"]) > V["atr_kat"]).shift(1)
    return _o(cr & (df.close.shift(1) < df.open.shift(1)) & (df.close > df.open))


@K("54.0", "osilatör=stokastik K/D çaprazı; MA=kısa SMA ma_kisa ve uzun SMA ma_cok_uzun; çıkış kısa MA'nın karşı tarafında kapanış; iki yön; kart kısa zaman dilimi")
def s_54_0(df):
    c = df.close; k, d = stoch(df, V["sto_k"], V["sto_d"]); a = sma(c, V["ma_kisa"]); b = sma(c, V["ma_cok_uzun"])
    return _o(yukari_kesti(k, d) & (c > a) & (c > b), asagi_kesti(k, d) & (c < a) & (c < b), c < a, c > a)


@K("54.3", "osilatör=RSI(rsi_n), aşırı satım=30 (kartta), çıkış=rsi_ust; trend=trend_yonu==1; stop=son onaylı pivot dip; yalnız long; kart kısa zaman dilimi")
def s_54_3(df):
    r = rsi(df.close, V["rsi_n"]); lg = yukari_kesti(r, 30) & (trend_yonu(df) == 1)
    lc, _ = _sim(df, lg, None, _dip(df))
    return _o(lg, lc=(r >= V["rsi_ust"]) | lc, stop_atr=50.0)


@K("57.4", "N=n_bar; üst %10 içinde (konum>=0,9)->long, alt %10->short (kitap: üst uç=çağrı)")
def s_57_4(df):
    hi = df.high.rolling(V["n_bar"]).max(); lo = df.low.rolling(V["n_bar"]).min(); p = (df.close - lo) / (hi - lo).replace(0, np.nan)
    return _o(p >= 0.9, p <= 0.1)


@K("62.0", "EMA(High,5)/EMA(Low,5) zarfı; taşma >=5 pip (%0,5); yukarı taşma short, aşağı taşma long; stop emri fiyatlaması yok (sonraki açılış)")
def s_62_0(df):
    eh = ema(df.high, 5); el = ema(df.low, 5)
    return _o(df.low < el * (1 - 5 * PIP), df.high > eh * (1 + 5 * PIP))


@K("67.0", "fraktal=pivot_n (varsayılan 5); eşik=atr_kat*ATR; stop=karşı fraktal; hedef=entry+4*koridor; iki yön; motor ATR stopu kapatıldı")
def s_67_0(df):
    c = df.close; t = _tepe(df); d = _dip(df); a = atr(df, V["atr_n"]); k = V["atr_kat"] * a
    lg = yukari_kesti(c, t + k); sg = asagi_kesti(c, d - k); h = t - d
    lc, sc = _sim(df, lg, sg, d, t, c + 4 * h, c - 4 * h)
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("67.1", "fraktal pivot_n; başarısız=fraktalı geçip (yüksek>fraktal) atr_kat*ATR kadar kıramama (kapanış<=fraktal+atr_kat*ATR); sonra daha düşük yeni fraktal oluşup karşı fraktal kapanışla kırılırsa ters yön; iki yön")
def s_67_1(df):
    n = len(df); h = df.high.to_numpy(); l = df.low.to_numpy(); c = df.close.to_numpy(); a = atr(df, V["atr_n"]).to_numpy() * V["atr_kat"]
    pt = pivot_tepe(df, V["pivot_n"]).to_numpy(); pd_ = pivot_dip(df, V["pivot_n"]).to_numpy()
    L = np.zeros(n, bool); S = np.zeros(n, bool); t = d = np.nan; fu = np.nan; ar_u = False; fd = np.nan; ar_d = False; fl_u = fl_d = False
    for i in range(n):
        nt = pt[i]; nd = pd_[i]
        if not np.isnan(nt):
            if fl_u and nt < fu: ar_u = True
            t = nt
        if not np.isnan(nd):
            if fl_d and nd > fd: ar_d = True
            d = nd
        if not np.isnan(t) and h[i] > t and c[i] <= t + a[i] and not ar_u: fl_u = True; fu = t
        if not np.isnan(d) and l[i] < d and c[i] >= d - a[i] and not ar_d: fl_d = True; fd = d
        if ar_u and not np.isnan(d) and c[i] < d: S[i] = True; ar_u = False; fl_u = False
        if ar_d and not np.isnan(t) and c[i] > t: L[i] = True; ar_d = False; fl_d = False
    return _o(pd.Series(L, df.index), pd.Series(S, df.index))


@K("67.5", "3 mumluk fraktal (pivot_tepe/dip n=1); son fraktalın kapanışla kırılımı; stop=karşı fraktal; hedef=2R (1:2-1:3 aralığının alt ucu); iki yön; kart kısa zaman dilimi")
def s_67_5(df):
    c = df.close; t = pivot_tepe(df, 1).ffill(); d = pivot_dip(df, 1).ffill()
    lg = yukari_kesti(c, t); sg = asagi_kesti(c, d)
    lc, sc = _sim(df, lg, sg, d, t, c + 2 * (c - d), c - 2 * (t - c))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("72.0", "RSI(2) kartta; düşük eşik=rsi_alt, çıkış eşiği=rsi_ust; SMA ma_cok_uzun (200); yalnız long")
def s_72_0(df):
    r = rsi(df.close, 2); return _o((df.close > sma(df.close, V["ma_cok_uzun"])) & (r < V["rsi_alt"]), lc=r > V["rsi_ust"])


@K("72.3", "52 hafta=252 bar (1d); yeni yüksek=yüksek>önceki 252 barın en yükseği; korku=RSI(2)<rsi_alt; çıkış kartta yok->motor; yalnız long")
def s_72_3(df):
    return _o((df.high > df.high.shift(1).rolling(252).max()) & (rsi(df.close, 2) < V["rsi_alt"]))


@K("72.4", "RSI(2), çok yüksek=rsi_ust, çıkış=rsi_alt; SMA ma_cok_uzun altında; yalnız short")
def s_72_4(df):
    r = rsi(df.close, 2); return _o(None, (df.close < sma(df.close, V["ma_cok_uzun"])) & (r > V["rsi_ust"]), sc=r < V["rsi_alt"])


@K("73.1", "kol A (ortalamaya dönüş)=RSI(rsi_n)<rsi_alt long/>rsi_ust short; kol B (trend)=trend_yonu dönüşü; ikisi OR")
def s_73_1(df):
    r = rsi(df.close, V["rsi_n"]); t = trend_yonu(df)
    return _o((r < V["rsi_alt"]) | ((t == 1) & (t.shift(1) != 1)), (r > V["rsi_ust"]) | ((t == -1) & (t.shift(1) != -1)))


@K("73.2", "haftalık RSI(rsi_n) üst periyot (ust TF); eşik rsi_alt/rsi_ust; trend=trend_yonu; çıkış RSI rsi_alt/rsi_ust'un öbür tarafında (50); iki yön")
def s_73_2(df):
    w = _htf(df, lambda g: rsi(g.close, V["rsi_n"])); t = trend_yonu(df)
    return _o((w < V["rsi_alt"]) & (t == 1), (w > V["rsi_ust"]) & (t == -1), w >= 50, w <= 50)


@K("74.3", "boşluk: low[t]>high[t-2] (boğa), high[t]<low[t-2] (ayı); n_bar bar geçerli; tepki=boşluğa dönüp dokunma + boşluk yönünde kapanış; boğa long, ayı short; kart kısa zaman dilimi")
def s_74_3(df):
    c = df.close; bu = df.low > df.high.shift(2); be = df.high < df.low.shift(2); n = V["n_bar"]
    gt = df.low.where(bu).shift(1).ffill(limit=n); gb = df.high.shift(2).where(bu).shift(1).ffill(limit=n)
    st = df.high.where(be).shift(1).ffill(limit=n); sb = df.low.shift(2).where(be).shift(1).ffill(limit=n)
    lc_ = (df.low <= gt) & (c > gt); sc_ = (df.high >= st) & (c < st)
    return _o(lc_ & ~lc_.shift(1, fill_value=False), sc_ & ~sc_.shift(1, fill_value=False))


@K("77.0", "EMA 3>5>15>45 dizilimi; geri çekilme=low<=EMA5 & kapanış>EMA5; stop=son onaylı swing; hedef 1:1; çoklu TF tek TF'ye indirildi; iki yön; kart kısa zaman dilimi")
def s_77_0(df):
    c = df.close; e = [ema(c, n) for n in (3, 5, 15, 45)]
    al = (e[0] > e[1]) & (e[1] > e[2]) & (e[2] > e[3]); ak = (e[0] < e[1]) & (e[1] < e[2]) & (e[2] < e[3])
    lg = al & (df.low <= e[1]) & (c > e[1]); sg = ak & (df.high >= e[1]) & (c < e[1]); d = _dip(df); t = _tepe(df)
    lc, sc = _sim(df, lg, sg, d, t, c + (c - d), c - (t - c))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("77.1", "BB(50, 2 sapma); RSI(3)<20, stokastik aşırı satım=sto_alt; sonraki mum banda geri kapanış & RSI>20; çıkış orta bant; short simetrik (RSI 80/sto_ust); kart kısa zaman dilimi")
def s_77_1(df):
    c = df.close; lo, m, up = bollinger(c, 50, 2.0); r = rsi(c, 3); k, _ = stoch(df, V["sto_k"], V["sto_d"])
    lg = (df.low <= lo).shift(1) & (r < 20).shift(1) & (k < V["sto_alt"]).shift(1) & (c > lo) & (r > 20)
    sg = (df.high >= up).shift(1) & (r > 80).shift(1) & (k > V["sto_ust"]).shift(1) & (c < up) & (r < 80)
    return _o(lg, sg, c >= m, c <= m)


@K("77.3", "EMA50/EMA100; 50 EMA'yı 10 pip (%1) aşma; MACD son 5 barda sıfırı keser; stop=5 bar düşük/yüksek; yarı kapama 2R desteklenmiyor (hedef konmadı); iki yön; kart kısa zaman dilimi")
def s_77_3(df):
    c = df.close; e1 = ema(c, 50); e2 = ema(c, 100); m, _, _ = macd(c, *V["macd"])
    zu = (yukari_kesti(m, 0)).rolling(5).max() > 0; zd = (asagi_kesti(m, 0)).rolling(5).max() > 0
    lg = (c > e1) & (c > e2) & (c > e1 * (1 + 10 * PIP)) & zu; sg = (c < e1) & (c < e2) & (c < e1 * (1 - 10 * PIP)) & zd
    lc, sc = _sim(df, lg, sg, df.low.rolling(5).min(), df.high.rolling(5).max())
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("77.4", "EMA40/80, CCI(21) sıfır geçişi; stop ve hedef 10-15 pip aralığının ortası 12,5 pip (%1,25); iki yön; kart kısa zaman dilimi")
def s_77_4(df):
    c = df.close; x = cci(df, 21); e1 = ema(c, 40); e2 = ema(c, 80)
    lg = (e1 > e2) & yukari_kesti(x, 0); sg = (e1 < e2) & asagi_kesti(x, 0); p = 12.5 * PIP
    lc, sc = _sim(df, lg, sg, c * (1 - p), c * (1 + p), c * (1 + p), c * (1 - p))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("77.5", "4s filtresi df TF'sinde EMA5>EMA10 kesişimi içinde; EMA5 EMA10'u keser, RSI>50, stokastik K yukarı & <sto_ust, MACD hist negatiften pozitife; short simetrik; kart kısa zaman dilimi")
def s_77_5(df):
    c = df.close; k, _ = stoch(df, V["sto_k"], V["sto_d"]); r = rsi(c, V["rsi_n"]); _, _, h = macd(c, *V["macd"]); a = ema(c, 5); b = ema(c, 10)
    return _o(yukari_kesti(a, b) & (r > 50) & (k > k.shift(1)) & (k < V["sto_ust"]) & (h > 0) & (h.shift(1) <= 0),
              asagi_kesti(a, b) & (r < 50) & (k < k.shift(1)) & (k > V["sto_alt"]) & (h < 0) & (h.shift(1) >= 0))


@K("77.7", "BB varsayılan; orta bant eğimi; üstten/alttan orta banda dokunuş; stop=karşı bant; hedef=karşı bant; kart kısa zaman dilimi")
def s_77_7(df):
    c = df.close; lo, m, up = bollinger(c, V["bb_n"], V["bb_k"])
    lg = (m > m.shift(1)) & (df.low <= m) & (c.shift(1) > m.shift(1)); sg = (m < m.shift(1)) & (df.high >= m) & (c.shift(1) < m.shift(1))
    lc, sc = _sim(df, lg, sg, lo, up, up, lo)
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("82.0", "RSI(8); trend=close>SMA24; fiyat+RSI birlikte vadiden yukarı döner; iki yön; kart kısa zaman dilimi")
def s_82_0(df):
    c = df.close; r = rsi(c, 8); m = sma(c, 24)
    up = (r > r.shift(1)) & (r.shift(1) < r.shift(2)) & (c > c.shift(1)) & (c.shift(1) < c.shift(2))
    dn = (r < r.shift(1)) & (r.shift(1) > r.shift(2)) & (c < c.shift(1)) & (c.shift(1) > c.shift(2))
    return _o(up & (c > m), dn & (c < m))


@K("84.1", "MA=SMA ma_kisa; bant=atr_kat*ATR; N=pivot_n bar üst üste bandın dışında kapanış; iki yön")
def s_84_1(df):
    c = df.close; m = sma(c, V["ma_kisa"]); a = atr(df, V["atr_n"]) * V["atr_kat"]; n = V["pivot_n"]
    u = ((c > m + a).rolling(n).sum() == n); d = ((c < m - a).rolling(n).sum() == n)
    return _o(u & ~u.shift(1, fill_value=False), d & ~d.shift(1, fill_value=False))


@K("89.1", "aşırı uzama=|kapanış-SMA ma_kisa|/ATR>atr_kat; momentum zayıflaması=MACD hist yön değiştirir; trend tersi yönde")
def s_89_1(df):
    c = df.close; z = (c - sma(c, V["ma_kisa"])) / atr(df, V["atr_n"]); _, _, h = macd(c, *V["macd"])
    return _o((z < -V["atr_kat"]) & (h > h.shift(1)), (z > V["atr_kat"]) & (h < h.shift(1)))


@K("94.4", "stokastik (sto_k,sto_d) %K; 20 altı->10 gör->20 üstü=long; 80 üstü->90 gör->80 altı=short; çıkış karşı eşik")
def s_94_4(df):
    k, _ = stoch(df, V["sto_k"], V["sto_d"])
    return _o(_sto_gecis(k, 20, 10, 1), _sto_gecis(k, 80, 90, -1), asagi_kesti(k, 80), yukari_kesti(k, 20))


@K("94.5", "5 SMA; eşik 10 pip=%1; RSI(5)>50; kapanış SMA*1,01'i yukarı keser (short tersi); çıkış tanımlı değil")
def s_94_5(df):
    c = df.close; m = sma(c, 5); r = rsi(c, 5)
    return _o(yukari_kesti(c, m * (1 + 10 * PIP)) & (r > 50), asagi_kesti(c, m * (1 - 10 * PIP)) & (r < 50))


@K("101.1", "EMA200 ve EMA633 (biri yeter); eğim (EMA>EMA[1]) trend yönünde; temas+EMA tarafında kapanış; stop=EMA'nın öbür tarafı")
def s_101_1(df):
    c = df.close; e2 = ema(c, 200); e6 = ema(c, 633)
    l2 = (e2 > e2.shift(1)) & (df.low <= e2) & (c > e2); l6 = (e6 > e6.shift(1)) & (df.low <= e6) & (c > e6)
    s2 = (e2 < e2.shift(1)) & (df.high >= e2) & (c < e2); s6 = (e6 < e6.shift(1)) & (df.high >= e6) & (c < e6)
    lg = l2 | l6; sg = s2 | s6
    lc, sc = _sim(df, lg, sg, pd.Series(np.where(l2, e2, e6), df.index), pd.Series(np.where(s2, e2, e6), df.index))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("102.0", "BB(50, bb_k) sd; short: yüksek +3sd bölgesine ulaşıp kapanış +2sd üstünde; long simetrik; hedef orta bant; kart kısa zaman dilimi; 'turuncu bant' ifadesi yok sayıldı")
def s_102_0(df):
    c = df.close; m = sma(c, 50); sd = c.rolling(50).std()
    return _o((df.low <= m - 3 * sd) & (c < m - 2 * sd), (df.high >= m + 3 * sd) & (c > m + 2 * sd), c >= m, c <= m)


@K("102.1", "BB varsayılan; dışarı kapanıştan sonra banda geri kapanış; hedef orta bant; iki yön")
def s_102_1(df):
    c = df.close; lo, m, up = bollinger(c, V["bb_n"], V["bb_k"])
    return _o((c.shift(1) < lo.shift(1)) & (c >= lo), (c.shift(1) > up.shift(1)) & (c <= up), c >= m, c <= m)


@K("104.0", "NR7 n=7 (kartta); sonraki bar NR7 yüksek/düşüğünü kapanışla kırar; stop=NR7 karşı ucu; iki yön")
def s_104_0(df):
    n7 = nr(df, 7).shift(1); c = df.close; lg = n7 & (c > df.high.shift(1)); sg = n7 & (c < df.low.shift(1))
    lc, sc = _sim(df, lg, sg, df.low.shift(1), df.high.shift(1))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("105.0", "kanal=SMA(High,ma_kisa)/SMA(Low,ma_kisa); üstünde kapanış long, altında short (durum)")
def s_105_0(df):
    c = df.close; return _o(c > sma(df.high, V["ma_kisa"]), c < sma(df.low, V["ma_kisa"]))


@K("106.0", "EMA10/13/20/50; yükselişte EMA50 üstü & 10>13>20 & EMA10 veya EMA13'e geri çekilme; stop ve iz süren çıkış=EMA20 altı/üstü kapanış; iki yön")
def s_106_0(df):
    c = df.close; e = {n: ema(c, n) for n in (10, 13, 20, 50)}
    al = (c > e[50]) & (e[10] > e[13]) & (e[13] > e[20]); ak = (c < e[50]) & (e[10] < e[13]) & (e[13] < e[20])
    lg = al & (((df.low <= e[10]) & (c > e[10])) | ((df.low <= e[13]) & (c > e[13])))
    sg = ak & (((df.high >= e[10]) & (c < e[10])) | ((df.high >= e[13]) & (c < e[13])))
    return _o(lg, sg, c < e[20], c > e[20])


@K("106.1", "BB varsayılan; üst bant dışı kapanış sonra banda dönüş & EMA ma_kisa-ma_uzun farkı küçülüyor -> short; alt tarafta tersi -> long")
def s_106_1(df):
    c = df.close; lo, m, up = bollinger(c, V["bb_n"], V["bb_k"]); sp = ema(c, V["ma_kisa"]) - ema(c, V["ma_uzun"])
    return _o((c.shift(1) < lo.shift(1)) & (c >= lo) & (sp > sp.shift(1)), (c.shift(1) > up.shift(1)) & (c <= up) & (sp < sp.shift(1)))


def _hastoch(df, kisa_long):
    ho, hc = _ha(df); s = _slow(df, 14, 3); kr = hc < ho; yes = hc > ho
    r2 = kr & kr.shift(1, fill_value=False); g2 = yes & yes.shift(1, fill_value=False)
    return r2, g2, s


@K("111.0", "Heikin-Ashi 2 kırmızı & stokastik(14,slowing 3) >70 short; 2 yeşil & <30 long; kart günlük")
def s_111_0(df):
    r2, g2, s = _hastoch(df, 0); return _o(g2 & (s < 30), r2 & (s > 70))


@K("111.3", "SMA 20/60/100; 20 60'ı keser & kapanış SMA100 tarafında; ters kesişimde çıkış; iki yön")
def s_111_3(df):
    c = df.close; a = sma(c, 20); b = sma(c, 60); u = sma(c, 100)
    return _o(yukari_kesti(a, b) & (c > u), asagi_kesti(a, b) & (c < u), asagi_kesti(a, b), yukari_kesti(a, b))


@K("111.4", "HA 2 ardışık renk + stokastik aşırı bölge (sto_alt/sto_ust) ters işlem: 2 kırmızı&stok<sto_alt long; 2 yeşil&stok>sto_ust short; kart kısa zaman dilimi")
def s_111_4(df):
    r2, g2, s = _hastoch(df, 0); k, _ = stoch(df, V["sto_k"], V["sto_d"])
    return _o(r2 & (k < V["sto_alt"]), g2 & (k > V["sto_ust"]))


@K("115.0", "seans VWAP=vwap_roll(hacim_n); RSI(14); long: VWAP üstü & RSI 55 yukarı; short: VWAP altı & RSI 35 aşağı; kart kısa zaman dilimi")
def s_115_0(df):
    c = df.close; v = vwap_roll(df, V["hacim_n"]); r = rsi(c, 14)
    return _o((c > v) & yukari_kesti(r, 55), (c < v) & asagi_kesti(r, 35))


@K("117.5", "GMMA standart: kısa grup EMA 3,5,8,10,12,15; uzun grup 30,35,40,45,50,60; kısa grubun tamamı uzun grubun üstüne çıkınca long, altına inince short; üst TF teyidi=ust_tf trend (EMA50) yönü; kart kısa zaman dilimi")
def s_117_5(df):
    c = df.close; ks = pd.concat([ema(c, n) for n in (3, 5, 8, 10, 12, 15)], axis=1); us = pd.concat([ema(c, n) for n in (30, 35, 40, 45, 50, 60)], axis=1)
    up = ks.min(axis=1) > us.max(axis=1); dn = ks.max(axis=1) < us.min(axis=1)
    ut = _htf(df, lambda g: g.close - ema(g.close, V["ma_uzun"]))
    return _o(up & ~up.shift(1, fill_value=False) & (ut > 0), dn & ~dn.shift(1, fill_value=False) & (ut < 0))


@K("120.0", "klasik pivot (önceki gün); önceki barda kapanış o barın R1'ini aştıysa, bu barda kırılan seviyeye geri test (low<=R1[t-1] & kapanış>R1[t-1]) -> long; S1 için short")
def s_120_0(df):
    p = pivot_noktalari(df); c = df.close
    r1 = p.R1.shift(1); s1 = p.S1.shift(1)
    return _o((c.shift(1) > r1) & (df.low <= r1) & (c > r1), (c.shift(1) < s1) & (df.high >= s1) & (c < s1))


@K("127.1", "yüksek hacim=asiri_hacim; mumun aralığı n_bar bar geçerli; sonraki mumlar aralığa girer & hacim<ort/hacim_kat -> yön değişimi: aşağıdan gelirse short, yukarıdan gelirse long; kart kısa zaman dilimi")
def s_127_1(df):
    hv = asiri_hacim(df); n = V["n_bar"]; zh = df.high.where(hv).shift(1).ffill(limit=n); zl = df.low.where(hv).shift(1).ffill(limit=n)
    az = df.volume < sma(df.volume, V["hacim_n"]) / V["hacim_kat"]; ins = (df.high >= zl) & (df.low <= zh) & az
    return _o(ins & (df.close.shift(1) > zh), ins & (df.close.shift(1) < zl))


@K("128.0", "trend=trend_yonu (üst TF yerine aynı TF); iç bar sonrası ana mum dışına kapanış; stop=iç barın karşı ucu; iki yön")
def s_128_0(df):
    ic = ic_mum(df).shift(1); c = df.close; t = trend_yonu(df)
    lg = ic & (c > df.high.shift(2)) & (t == 1); sg = ic & (c < df.low.shift(2)) & (t == -1)
    lc, sc = _sim(df, lg, sg, df.low.shift(1), df.high.shift(1))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("131.0", "düşük oynaklık=BB genişliği son 100 barın alt %20'si (kartta); kırılım=Donchian(kanal_n) dışı kapanış; iki yön")
def s_131_0(df):
    w = _bw(df); sq = (w < w.rolling(100).quantile(0.2)).shift(1); up, lo = donchian(df, V["kanal_n"])
    return _o(sq & (df.close > up), sq & (df.close < lo))


@K("132.0", "seans VWAP=vwap_roll(hacim_n); RSI(14) 60/40 kesişim; ADX(adx_n) yükseliyor; sinyal mumu uç emri yerine sonraki açılış; kart kısa zaman dilimi")
def s_132_0(df):
    c = df.close; v = vwap_roll(df, V["hacim_n"]); r = rsi(c, 14); a = adx(df, V["adx_n"])[0]; ar = a > a.shift(1)
    return _o((c > v) & yukari_kesti(r, 60) & ar, (c < v) & asagi_kesti(r, 40) & ar)


@K("132.5", "VWAP=vwap_roll(hacim_n); kapanış VWAP'i kesince yön; momentum filtresi kartta sayısız -> eklenmedi; iki yön; kart kısa zaman dilimi")
def s_132_5(df):
    v = vwap_roll(df, V["hacim_n"]); return _o(yukari_kesti(df.close, v), asagi_kesti(df.close, v))


@K("132.6", "VWAP=vwap_roll(hacim_n); uzaklık 2xATR (kartta); RSI aşırı bölge rsi_alt/rsi_ust; çıkış VWAP; kart kısa zaman dilimi")
def s_132_6(df):
    c = df.close; v = vwap_roll(df, V["hacim_n"]); a = atr(df, V["atr_n"]); r = rsi(c, V["rsi_n"])
    return _o((c < v - 2 * a) & (r < V["rsi_alt"]), (c > v + 2 * a) & (r > V["rsi_ust"]), c >= v, c <= v)


@K("133.0", "N=10 (kartın başlığı); bölge=önceki 10 barın en yüksek/düşük; ters yön reddetme=kayan_yıldız/ayı yutan (üst), çekiç/boğa yutan (alt)")
def s_133_0(df):
    hh = df.high.shift(1).rolling(10).max(); ll = df.low.shift(1).rolling(10).min()
    return _o((df.low <= ll) & (cekic(df) | boga_yutan(df)), (df.high >= hh) & (kayan_yildiz(df) | ayi_yutan(df)))


@K("134.0", "N=n_bar; dar=N bar toplam aralığı kendi n_bar ortalamasının altı; hacim<ort; kırılım=Donchian(kanal_n); yön=trend_yonu; kart kısa zaman dilimi")
def s_134_0(df):
    rr = df.high.rolling(V["n_bar"]).max() - df.low.rolling(V["n_bar"]).min(); dar = ((rr < rr.rolling(V["n_bar"]).mean()) & (df.volume < sma(df.volume, V["hacim_n"]))).shift(1)
    up, lo = donchian(df, V["kanal_n"]); t = trend_yonu(df)
    return _o(dar & (df.close > up) & (t == 1), dar & (df.close < lo) & (t == -1))


@K("136.1", "RSI(2): <=20 long, >=85 short (kartta)")
def s_136_1(df):
    r = rsi(df.close, 2); return _o(r <= 20, r >= 85)


@K("139.0", "bekleyen emir yerine: kapanış önceki gün yüksek/düşüğünü kırınca; stop=karşı uç; hedef=2x stop mesafesi; tampon yok")
def s_139_0(df):
    c = df.close; lg = c > df.high.shift(1); sg = c < df.low.shift(1); d = df.low.shift(1); t = df.high.shift(1)
    lc, sc = _sim(df, lg, sg, d, t, c + 2 * (c - d), c - 2 * (t - c))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("139.1", "3 kapanış kuralı; haftalık referans tanımsız->eklenmedi; Cuma barı çıkış bayrağı (hafta sonu tutmama); kart 1d")
def s_139_1(df):
    c = df.close; cu = pd.Series(df.index.dayofweek == 4, df.index)
    return _o((c > c.shift(1)) & (c > c.shift(2)), (c < c.shift(1)) & (c < c.shift(2)), cu, cu)


@K("139.4", "iç bar sonrası ana mum kırılımı kapanışla, 21 SMA yönünde; sabit pip stop sayısı yok->motor stopu")
def s_139_4(df):
    ic = ic_mum(df).shift(1); c = df.close; m = sma(c, 21)
    return _o(ic & (c > df.high.shift(2)) & (c > m), ic & (c < df.low.shift(2)) & (c < m))


@K("139.7", "SMA 6/12/24/48 dizilimi (durum); stop=son pivot dip/tepe; hedef 1:1; iki yön")
def s_139_7(df):
    c = df.close; s = [sma(c, n) for n in (6, 12, 24, 48)]
    lg = (s[0] > s[1]) & (s[1] > s[2]) & (s[2] > s[3]); sg = (s[0] < s[1]) & (s[1] < s[2]) & (s[2] < s[3]); d = _dip(df); t = _tepe(df)
    lc, sc = _sim(df, lg, sg, d, t, c + (c - d), c - (t - c))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("141.0", "LWMA=wma(5) High/Low; kapanış yukarı/aşağı keser; EMA50 yönü=EMA50 eğimi")
def s_141_0(df):
    c = df.close; e = ema(c, 50)
    return _o(yukari_kesti(c, wma(df.high, 5)) & (e > e.shift(1)), asagi_kesti(c, wma(df.low, 5)) & (e < e.shift(1)))


@K("141.1", "BB varsayılan; dışarı kapanış sonra banda dönüş mumunda giriş; stop=dönüş mumunun ucu; iki yön")
def s_141_1(df):
    c = df.close; lo, m, up = bollinger(c, V["bb_n"], V["bb_k"])
    lg = (c.shift(1) < lo.shift(1)) & (c >= lo); sg = (c.shift(1) > up.shift(1)) & (c <= up)
    lc, sc = _sim(df, lg, sg, df.low, df.high)
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("141.2", "genişlik n_bar barın en düşüğü (önceki bar); orta banda (SMA bb_n) kapanışla kırılım; iki yön")
def s_141_2(df):
    c = df.close; lo, m, up = bollinger(c, V["bb_n"], V["bb_k"]); sq = _sqz((up - lo) / m, V["n_bar"])
    return _o(sq & yukari_kesti(c, m), sq & asagi_kesti(c, m))


@K("141.4", "MA5/MA10 zarfı=SMA(5) ve SMA(10); kapanış her ikisinin üstüne/altına çıkar + BB orta bant tarafı; çıkış: kapanış MA5'in karşı tarafında; kart kısa zaman dilimi")
def s_141_4(df):
    c = df.close; a = sma(c, 5); b = sma(c, 10); m = sma(c, V["bb_n"]); mx = pd.concat([a, b], axis=1).max(axis=1); mn = pd.concat([a, b], axis=1).min(axis=1)
    return _o(yukari_kesti(c, mx) & (c > m), asagi_kesti(c, mn) & (c < m), c < a, c > a)


@K("145.2", "tetikleyici=MACD sıfır çizgisini son 5 barda yukarı/aşağı kesmiş; trend=trend_yonu; durum sinyali")
def s_145_2(df):
    m, _, _ = macd(df.close, *V["macd"]); t = trend_yonu(df)
    return _o((t == 1) & (yukari_kesti(m, 0).rolling(5).max() > 0), (t == -1) & (asagi_kesti(m, 0).rolling(5).max() > 0))


@K("145.4", "EMA5/EMA10, stokastik yön & <sto_ust (short: >sto_alt), RSI(14) 50; çıkış EMA ters kesişim veya RSI 50 ters geçiş; kart kısa zaman dilimi")
def s_145_4(df):
    c = df.close; a = ema(c, 5); b = ema(c, 10); k, _ = stoch(df, V["sto_k"], V["sto_d"]); r = rsi(c, 14)
    return _o(yukari_kesti(a, b) & (k > k.shift(1)) & (k <= V["sto_ust"]) & (r > 50), asagi_kesti(a, b) & (k < k.shift(1)) & (k >= V["sto_alt"]) & (r < 50),
              asagi_kesti(a, b) | asagi_kesti(r, 50), yukari_kesti(a, b) | yukari_kesti(r, 50))


@K("147.4", "Keltner EMA(keltner_n)±keltner_k*ATR; kapanış dışarı & RSI rsi_alt/rsi_ust; hedef orta çizgi; kart kısa zaman dilimi")
def s_147_4(df):
    c = df.close; m = ema(c, V["keltner_n"]); a = atr(df, V["atr_n"]); r = rsi(c, V["rsi_n"])
    return _o((c < m - V["keltner_k"] * a) & (r < V["rsi_alt"]), (c > m + V["keltner_k"] * a) & (r > V["rsi_ust"]), c >= m, c <= m)


@K("147.5", "CMF n=hacim_n; EMA=ma_kisa; sıfır çizgisi kesişimi + fiyat EMA tarafında; iki yön")
def s_147_5(df):
    r = (df.high - df.low).replace(0, np.nan); mf = ((df.close - df.low) - (df.high - df.close)) / r * df.volume
    cm = mf.rolling(V["hacim_n"]).sum() / df.volume.rolling(V["hacim_n"]).sum(); e = ema(df.close, V["ma_kisa"])
    return _o(yukari_kesti(cm, 0) & (df.close > e), asagi_kesti(cm, 0) & (df.close < e))


@K("147.7", "trend=trend_yonu; düşüşte çekiç ve sonraki mum önceki gövdeyi yutar (boğa yutan) -> long; yükselişte kayan yıldız + ayı yutan -> short")
def s_147_7(df):
    t = trend_yonu(df).shift(1)
    return _o((t == -1) & cekic(df).shift(1) & boga_yutan(df), (t == 1) & kayan_yildiz(df).shift(1) & ayi_yutan(df))


@K("149.0", "EMA2/EMA4; stokastik(5,3,3)=yavaş %K; <50 long, >50 short; stop=sinyal barı düşük/yüksek ama kapanışın %3'ünü aşmaz; kart 1d")
def s_149_0(df):
    c = df.close; a = ema(c, 2); b = ema(c, 4); s = _slow(df, 5, 3)
    lg = yukari_kesti(a, b) & (s < 50); sg = asagi_kesti(a, b) & (s > 50)
    sl = pd.concat([df.low, c * 0.97], axis=1).max(axis=1); ss = pd.concat([df.high, c * 1.03], axis=1).min(axis=1)
    lc, sc = _sim(df, lg, sg, sl, ss)
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("149.6", "WMA10/SMA20 kesişimi, yavaş stokastik K>D, RSI>50, MACD hist>0; yalnız long; 15dk teyidi uygulanmadı; kart kısa zaman dilimi")
def s_149_6(df):
    c = df.close; k, d = stoch(df, V["sto_k"], V["sto_d"]); _, _, h = macd(c, *V["macd"])
    return _o(yukari_kesti(wma(c, 10), sma(c, 20)) & (k > d) & (rsi(c, V["rsi_n"]) > 50) & (h > 0))


@K("152.5", "N=pivot_n; hızlı düşüş=(kapanış-kapanış[N])/ATR<-atr_kat -> ters yön (tepki long); yükseliş tersi short; kart kısa zaman dilimi")
def s_152_5(df):
    mv = (df.close - df.close.shift(V["pivot_n"])) / atr(df, V["atr_n"]); return _o(mv < -V["atr_kat"], mv > V["atr_kat"])


@K("154.2", "BB varsayılan; dışarı çıkıp banda geri kapanış; iki yön ters")
def s_154_2(df):
    c = df.close; lo, m, up = bollinger(c, V["bb_n"], V["bb_k"])
    return _o((c.shift(1) < lo.shift(1)) & (c >= lo), (c.shift(1) > up.shift(1)) & (c <= up))


@K("156.1", "sıkışma=BB genişliği n_bar barın en düşüğü (önceki bar); kırılım=önceki kanal_n aralığı dışı kapanış; iki yön")
def s_156_1(df):
    up, lo = donchian(df, V["kanal_n"]); sq = _sqz(_bw(df), V["n_bar"])
    return _o(sq & (df.close > up), sq & (df.close < lo))


@K("163.0", "EMA50 eğimi, daha yüksek dipler=son iki onaylı pivot dip artıyor (pivot_n); geri çekilme=EMA10-EMA21 bandına temas + bandın üstünde kapanış; çıkış EMA50 düzleşince/eğim ters; iki yön; kart kısa zaman dilimi")
def s_163_0(df):
    c = df.close; e50 = ema(c, 50); e10 = ema(c, 10); e21 = ema(c, 21)
    dd = pivot_dip(df, V["pivot_n"]).dropna(); hl = (dd > dd.shift(1)).reindex(df.index).ffill().fillna(False).astype(bool)
    tt = pivot_tepe(df, V["pivot_n"]).dropna(); lh = (tt < tt.shift(1)).reindex(df.index).ffill().fillna(False).astype(bool)
    bu = pd.concat([e10, e21], axis=1).max(axis=1); bl = pd.concat([e10, e21], axis=1).min(axis=1)
    lg = (e50 > e50.shift(1)) & hl & (df.low <= bu) & (c > bu); sg = (e50 < e50.shift(1)) & lh & (df.high >= bl) & (c < bl)
    return _o(lg, sg, e50 <= e50.shift(1), e50 >= e50.shift(1))


@K("166.2", "oynaklık=ATR/kapanış, n_bar barın en düşüğü son pivot_n bar içinde; oynaklık yükselmeye başlar; yön=Donchian(kanal_n) kırılımı; iki yön")
def s_166_2(df):
    ap = atr(df, V["atr_n"]) / df.close; sq = _sqz(ap, V["n_bar"]).rolling(V["pivot_n"]).max() > 0; up, lo = donchian(df, V["kanal_n"]); r = ap > ap.shift(1)
    return _o(sq & r & (df.close > up), sq & r & (df.close < lo))


@K("172.1", "EMA14 EMA50'yi yukarı keser; bir önceki mumda low<=EMA14 & kapanış>EMA14; stop/hedef ATR=motor varsayılanı; yalnız long; kart kısa zaman dilimi")
def s_172_1(df):
    c = df.close; a = ema(c, 14); b = ema(c, 50)
    return _o(yukari_kesti(a, b) & (df.low.shift(1) <= a.shift(1)) & (c.shift(1) > a.shift(1)))


@K("175.0", "iç bar sonrası ana mumun (önceki mum) yüksek/düşüğünü kapanışla kırma; iki yön; kart kısa zaman dilimi")
def s_175_0(df):
    ic = ic_mum(df).shift(1); return _o(ic & (df.close > df.high.shift(2)), ic & (df.close < df.low.shift(2)))


@K("177.0", "hızlı MA=SMA ma_kisa (EMA ile kural çelişir: EMA yükselirken fiyat hep üstte), eğim=SMA-SMA[1]; eğim>0 & fiyat altında -> long, eğim<0 & fiyat üstünde -> short; hedef sabit küçük pip sayısı yok->motor; kart kısa zaman dilimi")
def s_177_0(df):
    e = sma(df.close, V["ma_kisa"]); return _o((e > e.shift(1)) & (df.close < e), (e < e.shift(1)) & (df.close > e))


def _bbrev(df, adxf):
    c = df.close; lo, m, up = bollinger(c, V["bb_n"], V["bb_k"]); w = up - lo
    ok = (adx(df, V["adx_n"])[0] < V["adx_esik"]) if adxf else pd.Series(True, df.index)
    lg = (df.low <= lo) & (c > lo) & ok; sg = (df.high >= up) & (c < up) & ok
    lc, sc = _sim(df, lg, sg, c - 0.5 * w, c + 0.5 * w, c + 0.05 * w, c - 0.05 * w)
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("177.2", "BB varsayılan; dış banda değip içeri kapanış; stop=bant genişliğinin yarısı; hedef=bant genişliğinin %5'i; trend filtresi ADX>=adx_esik iken işlem yok; kart kısa zaman dilimi")
def s_177_2(df): return _bbrev(df, True)


@K("220.1", "BB varsayılan; banda değip içeri dönüş; stop=bant genişliğinin yarısı; hedef=%5 genişlik; kart kısa zaman dilimi")
def s_220_1(df): return _bbrev(df, False)


@K("179.0", "EMA9/13/50; long: EMA13>EMA50 & EMA9 EMA13'ü yukarı keser; short tersi")
def s_179_0(df):
    c = df.close; a = ema(c, 9); b = ema(c, 13); u = ema(c, 50)
    return _o((b > u) & yukari_kesti(a, b), (b < u) & asagi_kesti(a, b))


@K("179.1", "trend=trend_yonu; EMA=ma_kisa; fiyat EMA altına inip tekrar üstüne (long) / tersi (short)")
def s_179_1(df):
    c = df.close; e = ema(c, V["ma_kisa"]); t = trend_yonu(df)
    return _o((t == 1) & yukari_kesti(c, e), (t == -1) & asagi_kesti(c, e))


@K("181.0", "CPR: BC=(H+L)/2, TC=2P-BC (önceki gün); üst kenara üstten dokunup üstte kapanış=long (destek), alt kenara alttan dokunup altta kapanış=short; kırılım kolu kodlanmadı")
def s_181_0(df):
    lo, up = _cpr(df); c = df.close
    return _o((df.low <= up) & (c > up) & (c.shift(1) > up), (df.high >= lo) & (c < lo) & (c.shift(1) < lo))


@K("184.4", "N=pivot_n bar, eşik=yuzde_esik; hızlı yukarı hareket->short, aşağı->long; kart kısa zaman dilimi")
def s_184_4(df):
    r = df.close.pct_change(V["pivot_n"]); return _o(r < -V["yuzde_esik"], r > V["yuzde_esik"])


@K("185.0", "Donchian(kanal_n) kırılımı iki yönde simetrik")
def s_185_0(df):
    up, lo = donchian(df, V["kanal_n"]); return _o(df.close > up, df.close < lo)


@K("185.4", "son kanal_n barın en yüksek/düşük kırılımı; karşıt kırılımda kapat; kart kısa zaman dilimi")
def s_185_4(df):
    up, lo = donchian(df, V["kanal_n"]); c = df.close; return _o(c > up, c < lo, c < lo, c > up)


@K("188.2", "klasik pivot P (önceki gün); üstten P'ye dokunup üstte kapanış -> long, alttan dokunup altta kapanış -> short (dönüş yönünde)")
def s_188_2(df):
    p = pivot_noktalari(df).P; c = df.close
    return _o((c.shift(1) > p) & (df.low <= p) & (c > p), (c.shift(1) < p) & (df.high >= p) & (c < p))


@K("188.4", "EMA ma_kisa/ma_uzun kesişimi iki yönde; kart kısa zaman dilimi")
def s_188_4(df):
    a = ema(df.close, V["ma_kisa"]); b = ema(df.close, V["ma_uzun"]); return _o(yukari_kesti(a, b), asagi_kesti(a, b))


@K("191.4", "kartın örneği: EMA 8/21 kesişimi; iki yön")
def s_191_4(df):
    a = ema(df.close, 8); b = ema(df.close, 21); return _o(yukari_kesti(a, b), asagi_kesti(a, b))


@K("191.5", "klasik pivot; destek=S1 yakını (low<=S1) & stokastik K>D yukarı kesişim & kapanış>EMA ma_kisa -> long; direnç=R1 simetrik; kart kısa zaman dilimi")
def s_191_5(df):
    p = pivot_noktalari(df); c = df.close; k, d = stoch(df, V["sto_k"], V["sto_d"]); e = ema(c, V["ma_kisa"])
    return _o((df.low <= p.S1) & yukari_kesti(k, d) & (c > e), (df.high >= p.R1) & asagi_kesti(k, d) & (c < e))


@K("192.2", "z=n_bar getirisinin ma_cok_uzun penceredeki z-skoru; |z|>bb_k aşırı; trend_yonu ile uyumluysa devam, değilse tersine dönüş")
def s_192_2(df):
    r = df.close.pct_change(V["n_bar"]); z = (r - r.rolling(V["ma_cok_uzun"]).mean()) / r.rolling(V["ma_cok_uzun"]).std(); t = trend_yonu(df)
    up = z > V["bb_k"]; dn = z < -V["bb_k"]
    return _o((up & (t == 1)) | (dn & (t != -1)), (dn & (t == -1)) | (up & (t != 1)))


@K("194.5", "BB varsayılan sigma; banda sapma: kapanış alt bant altı long / üst bant üstü short; hedef orta bant")
def s_194_5(df):
    c = df.close; lo, m, up = bollinger(c, V["bb_n"], V["bb_k"]); return _o(c < lo, c > up, c >= m, c <= m)


@K("195.1", "BB SMA20 ±2σ; dışarı kapanış sonrası içeri dönüş mumu=onay; hedef orta bant")
def s_195_1(df):
    c = df.close; lo, m, up = bollinger(c, 20, 2.0)
    return _o((c.shift(1) < lo.shift(1)) & (c >= lo), (c.shift(1) > up.shift(1)) & (c <= up), c >= m, c <= m)


@K("195.2", "regresyon çizgisi n=kanal_n, ±2 sd; alt bant teması + dönüş mumu (kapanış banda geri) long, üst short; hedef orta çizgi")
def s_195_2(df):
    m, sd = _linreg(df.close, V["kanal_n"]); lo = m - 2 * sd; up = m + 2 * sd; c = df.close
    return _o((df.low <= lo) & (c > lo) & (c > df.open), (df.high >= up) & (c < up) & (c < df.open), c >= m, c <= m)


@K("195.3", "VWAP=vwap_roll(hacim_n) (oturum sıfırlama yok), ±2σ=2*std(kapanış-VWAP); dışarı çıkıp içeri dönüş; hedef VWAP; zaman stopu sayısı yok; kart kısa zaman dilimi")
def s_195_3(df):
    c = df.close; v = vwap_roll(df, V["hacim_n"]); sd = (c - v).rolling(V["hacim_n"]).std(); lo = v - 2 * sd; up = v + 2 * sd
    return _o((c.shift(1) < lo.shift(1)) & (c >= lo), (c.shift(1) > up.shift(1)) & (c <= up), c >= v, c <= v)


@K("198.3", "VWAP=vwap_roll(hacim_n), bant=bb_k*std(kapanış-VWAP); yatay rejim=ADX<adx_esik; banda dokunup içeri dönüş; trend rejiminde (ADX>=adx_esik) çıkış")
def s_198_3(df):
    c = df.close; v = vwap_roll(df, V["hacim_n"]); sd = (c - v).rolling(V["hacim_n"]).std(); lo = v - V["bb_k"] * sd; up = v + V["bb_k"] * sd
    a = adx(df, V["adx_n"])[0]; ya = a < V["adx_esik"]
    return _o((df.low <= lo) & (c > lo) & ya, (df.high >= up) & (c < up) & ya, a >= V["adx_esik"], a >= V["adx_esik"])


@K("199.0", "MACD çizgisi (fiyat birimi) ile BB üst/alt bandı doğrudan kesişir; birim uyumsuzluğu nedeniyle sinyal az/çıkmayabilir (kart böyle yazıyor)")
def s_199_0(df):
    m, _, _ = macd(df.close, *V["macd"]); lo, _, up = bollinger(df.close, V["bb_n"], V["bb_k"]); return _o(yukari_kesti(m, up), asagi_kesti(m, lo))


@K("199.1", "supertrend ATR n=atr_n, çarpan=atr_kat; yön dönüşünde giriş, ters dönüşte çıkış; iki yön")
def s_199_1(df):
    d, _ = _supertrend(df, V["atr_n"], V["atr_kat"]); return _o((d == 1) & (d.shift(1) == -1), (d == -1) & (d.shift(1) == 1))


@K("199.3", "stokastik K D'yi 20 altında yukarı keser & RSI<rsi_alt; yalnız long; kart kısa zaman dilimi")
def s_199_3(df):
    k, d = stoch(df, V["sto_k"], V["sto_d"]); return _o(yukari_kesti(k, d) & (k < 20) & (rsi(df.close, V["rsi_n"]) < V["rsi_alt"]))


@K("201.0", "MA=SMA ma_kisa; zarf=±atr_kat*ATR; dış banda kapanış kırılımı trend yönünde giriş, orta çizgiye dönünce çıkış")
def s_201_0(df):
    c = df.close; m = sma(c, V["ma_kisa"]); a = atr(df, V["atr_n"]) * V["atr_kat"]
    return _o(yukari_kesti(c, m + a), asagi_kesti(c, m - a), c <= m, c >= m)


@K("204.0", "HA 2 kırmızı & stokastik(14,slowing 3)<30 long; 2 yeşil & >70 short; stop emri girişi yerine sonraki açılış; kart günlük")
def s_204_0(df):
    ho, hc = _ha(df); s = _slow(df, 14, 3); kr = hc < ho; ye = hc > ho
    return _o(kr & kr.shift(1, fill_value=False) & (s < 30), ye & ye.shift(1, fill_value=False) & (s > 70))


@K("204.3", "N=pivot_n ardışık aynı renk HA; gövde bir öncekinden küçük -> ters yön; iki yön")
def s_204_3(df):
    ho, hc = _ha(df); g = (hc - ho).abs(); n = V["pivot_n"]; ye = (hc > ho); kr = (hc < ho)
    yn = (ye.rolling(n).sum() == n) & (g < g.shift(1)); kn = (kr.rolling(n).sum() == n) & (g < g.shift(1))
    return _o(kn, yn)


@K("210.5", "düşüş>=%40 (kartta): kapanış/cummax-1 son 252 bar içinde <=-0,40 (ilk yıl) & trend_yonu==1; yalnız long")
def s_210_5(df):
    dd = df.close / df.close.cummax() - 1; return _o((dd.rolling(252).min() <= -0.40) & (trend_yonu(df) == 1))


@K("211.2", "trend=trend_yonu; kapanış önceki mum yüksek/düşüğünü geçer; stop=önceki mumun düşüğü/yükseği (tick yok sayıldı); iki yön")
def s_211_2(df):
    t = trend_yonu(df); c = df.close; lg = (t == 1) & (c > df.high.shift(1)); sg = (t == -1) & (c < df.low.shift(1))
    lc, sc = _sim(df, lg, sg, df.low.shift(1), df.high.shift(1))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("211.6", "trend=trend_yonu; low<=SMA10 & CCI(5)<=-100 (short: high>=SMA10 & CCI(5)>=100)")
def s_211_6(df):
    t = trend_yonu(df); s = sma(df.close, 10); x = cci(df, 5)
    return _o((t == 1) & (df.low <= s) & (x <= -100), (t == -1) & (df.high >= s) & (x >= 100))


@K("214.2", "kutu=Donchian(kanal_n); üst kenar kırılımında long; stop/iz=alt kenar (kutu yukarı taşınır=Donchian alt); yalnız long")
def s_214_2(df):
    up, lo = donchian(df, V["kanal_n"]); return _o(df.close > up, lc=df.close < lo)


@K("216.0", "trend: kapanış 3 ve 6 ay önceki fiyatın üstünde/altında; kapanış önceki 6 mumun en yüksek/düşüğünü geçer; 1 pip stop emri/iptal uygulanmadı; iki yön")
def s_216_0(df):
    c = df.close; a = _gecmis(c, 3); b = _gecmis(c, 6)
    return _o((c > df.high.shift(1).rolling(6).max()) & (c > a) & (c > b), (c < df.low.shift(1).rolling(6).min()) & (c < a) & (c < b))


@K("219.5", "ichimoku standart 9/26/52; Tenkan/Kijun kesişimi & kapanış bulutun üstünde (long) / altında (short); kart kısa zaman dilimi")
def s_219_5(df):
    i = ichimoku(df); c = df.close; mx = i[["span_a", "span_b"]].max(axis=1); mn = i[["span_a", "span_b"]].min(axis=1)
    return _o(yukari_kesti(i.tenkan, i.kijun) & (c > mx), asagi_kesti(i.tenkan, i.kijun) & (c < mn))


@K("220.0", "EMA50/100; stokastik(5,3,3) yavaş %K 20'yi yukarı / 80'i aşağı keser; hedef sayısı yok->motor; kart kısa zaman dilimi")
def s_220_0(df):
    c = df.close; s = _slow(df, 5, 3); a = ema(c, 50); b = ema(c, 100)
    return _o((a > b) & yukari_kesti(s, 20), (a < b) & asagi_kesti(s, 80))


@K("224.0", "EMA20; trend yönünde temas+aynı tarafta kapanış=sinyal mumu; sonraki mum kapanışı uzaklaşırsa giriş; stop=sinyal mumu ucu; hedef 1R (1R ve 2R'den ilki); kart kısa zaman dilimi")
def s_224_0(df):
    c = df.close; e = ema(c, 20)
    su = ((df.low <= e) & (c > e) & (e > e.shift(1))).shift(1); sd = ((df.high >= e) & (c < e) & (e < e.shift(1))).shift(1)
    lg = su & (c > c.shift(1)); sg = sd & (c < c.shift(1)); d = df.low.shift(1); t = df.high.shift(1)
    lc, sc = _sim(df, lg, sg, d, t, c + (c - d), c - (t - c))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("225.0", "trend=trend_yonu; SMA50'ye geri çekilme (low<=SMA50 & kapanış>SMA50); stop=son onaylı swing; iki yön")
def s_225_0(df):
    c = df.close; m = sma(c, 50); t = trend_yonu(df); lg = (t == 1) & (df.low <= m) & (c > m); sg = (t == -1) & (df.high >= m) & (c < m)
    lc, sc = _sim(df, lg, sg, _dip(df), _tepe(df))
    return _o(lg, sg, lc, sc, stop_atr=50.0)


@K("225.1", "hızlı=EMA ma_kisa, yavaş=SMA ma_uzun, uzun=SMA ma_cok_uzun (eğim yukarı, kapanış üstünde); RSI son n_bar barda rsi_alt altına inmiş ve üstüne çıkmış; yalnız long")
def s_225_1(df):
    c = df.close; u = sma(c, V["ma_cok_uzun"]); r = rsi(c, V["rsi_n"])
    return _o(yukari_kesti(ema(c, V["ma_kisa"]), sma(c, V["ma_uzun"])) & (u > u.shift(1)) & (c > u) & (r > V["rsi_alt"]) & (r.rolling(V["n_bar"]).min() < V["rsi_alt"]))


# ===================== KODLANMAYANLAR =====================
for _n, _ids in {
    "saat penceresi": "18.3 24.1 24.2 28.4 72.2 76.2 77.2 88.3 104.1 104.2 104.6 128.1 128.4 134.1 142.3 151.2 151.5 154.1 156.2 163.1 183.0 183.1 209.3 210.1 226.3 226.6",
    "çoklu varlık": "40.0 55.2 59.1 68.3 76.6 84.5 90.4 112.1 116.2 152.3 170.1 184.0 184.3 184.5 193.2 210.2 212.4 218.5",
    "vadeli verisi yok": "15.0 89.2 157.2",
    "çoklu varlık + vadeli verisi yok": "59.2 156.3 184.2",
    "filtre: giriş yok": "5.0 13.0 30.0 34.1 34.4 43.0 43.3 44.3 54.4 54.6 65.0 84.0 84.3 86.0 96.1 114.1 137.1 143.0 145.0 149.3 173.0 189.0 190.5 200.0 209.0 211.0 218.2 223.0 127.2 62.2",
    "risk/çıkış/emir yönetimi: giriş yok": "47.1 62.4 67.6 84.2 105.2 111.1 117.1 121.0 121.1 139.6 149.5 168.3 177.1 179.2 201.1 202.4 204.2 209.1 215.1 216.3 57.3 130.4 123.3 216.3",
}.items():
    for _i in _ids.split(): X(_i, _n)
