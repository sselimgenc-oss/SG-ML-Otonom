"""MA stratejileri: göstergeler ve sinyal tanımları.

Her strateji bir `Sinyal` üretir. Sinyal dizileri yalnız o barın KAPANIŞ verisiyle
hesaplanır (kaydırma ile geçmişe bakılır, ileri bakılmaz). Emir, sinyal barından
sonraki barın açılışında işlenir (motor.py).

Periyot seçimi (kart_fikirleri.json'da sayım): EMA 20/50 en sık çift; tekil EMA
sıklığı 200 (18) > 50 (15) > 20 (9). Kartta olmayan kurallar `NOT` ile işaretli.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


# ---------- göstergeler ----------

def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def wma(s: pd.Series, n: int) -> pd.Series:
    w = np.arange(1, n + 1, dtype=float)
    return s.rolling(n).apply(lambda x: np.dot(x, w) / w.sum(), raw=True)


def hma(s: pd.Series, n: int) -> pd.Series:
    h = max(1, n // 2)
    k = max(1, int(round(np.sqrt(n))))
    return wma(2 * wma(s, h) - wma(s, n), k)


def rsi(s: pd.Series, n: int) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def atr(h: pd.Series, l: pd.Series, c: pd.Series, n: int = 14) -> pd.Series:
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def macd_hist(c: pd.Series) -> pd.Series:
    m = ema(c, 12) - ema(c, 26)
    return m - ema(m, 9)


def kama(c: pd.Series, n: int = 10, fast: int = 2, slow: int = 30) -> pd.Series:
    fsc, ssc = 2 / (fast + 1), 2 / (slow + 1)
    change = (c - c.shift(n)).abs()
    vol = c.diff().abs().rolling(n).sum()
    er = (change / vol).fillna(0.0).to_numpy()
    sc = (er * (fsc - ssc) + ssc) ** 2
    cv = c.to_numpy()
    out = np.full(len(c), np.nan)
    start = next((i for i in range(len(cv)) if not np.isnan(cv[i]) and i >= n), None)
    if start is None:
        return pd.Series(out, index=c.index)
    out[start] = cv[start]
    for i in range(start + 1, len(cv)):
        out[i] = out[i - 1] + sc[i] * (cv[i] - out[i - 1])
    return pd.Series(out, index=c.index)


def cross_up(a: pd.Series, b: pd.Series) -> pd.Series:
    return ((a > b) & (a.shift(1) <= b.shift(1))).fillna(False)


def cross_dn(a: pd.Series, b: pd.Series) -> pd.Series:
    return ((a < b) & (a.shift(1) >= b.shift(1))).fillna(False)


def b(x) -> pd.Series:
    return pd.Series(x).fillna(False).astype(bool) if not isinstance(x, pd.Series) else x.fillna(False).astype(bool)


# ---------- sinyal yapısı ----------

@dataclass
class Sinyal:
    ev_up: pd.Series            # long giriş olayı (sinyal barı kapanışı)
    ev_dn: pd.Series            # short giriş olayı
    allow_long: pd.Series = None
    allow_short: pd.Series = None
    trail_up_exit: pd.Series = None   # long pozisyonu kapat (trail modu)
    trail_dn_exit: pd.Series = None   # short pozisyonu kapat (trail modu)
    mode: str = "flip"          # flip: ters sinyalde kapat + ters aç | flat: kapat, girme | trail: yalnız iz süren çıkış
    eq_filter: bool = False     # F6: sermaye eğrisi, kendi SMA(10)'unun üstündeyse aktif
    atr: pd.Series = None       # stop = 2*ATR(14), sinyal barındaki değer


def _ones(idx) -> pd.Series:
    return pd.Series(True, index=idx)


def _zeros(idx) -> pd.Series:
    return pd.Series(False, index=idx)


def _finalize(s: Sinyal, idx) -> Sinyal:
    s.ev_up = b(s.ev_up); s.ev_dn = b(s.ev_dn)
    s.allow_long = _ones(idx) if s.allow_long is None else b(s.allow_long)
    s.allow_short = _ones(idx) if s.allow_short is None else b(s.allow_short)
    s.trail_up_exit = _zeros(idx) if s.trail_up_exit is None else b(s.trail_up_exit)
    s.trail_dn_exit = _zeros(idx) if s.trail_dn_exit is None else b(s.trail_dn_exit)
    return s


# ---------- ortak göstergeler ----------

def common(df: pd.DataFrame) -> dict:
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    g = {}
    g["ema20"], g["ema50"], g["ema100"], g["ema200"] = ema(c, 20), ema(c, 50), ema(c, 100), ema(c, 200)
    g["ema5"], g["ema10"], g["ema21"] = ema(c, 5), ema(c, 10), ema(c, 21)
    g["sma5"], g["sma10"], g["sma20"] = sma(c, 5), sma(c, 10), sma(c, 20)
    g["sma50"], g["sma200"] = sma(c, 50), sma(c, 200)
    g["atr"] = atr(h, l, c, 14)
    g["rsi14"], g["rsi5"] = rsi(c, 14), rsi(c, 5)
    g["macd_h"] = macd_hist(c)
    g["hma40"] = hma(c, 40)
    g["kama"] = kama(c)
    sd20 = c.rolling(20).std(ddof=0)
    g["bb_up"], g["bb_lo"] = g["sma20"] + 2 * sd20, g["sma20"] - 2 * sd20
    g["bb_bw"] = (g["bb_up"] - g["bb_lo"]) / g["sma20"]
    g["ema_hi5"], g["ema_lo5"] = ema(h, 5), ema(l, 5)
    return g


# ---------- temel çapraz (G1) ve filtreler/çıkışlar ----------

def base_cross(df, g) -> Sinyal:
    c = df["close"]
    return Sinyal(ev_up=cross_up(g["ema20"], g["ema50"]), ev_dn=cross_dn(g["ema20"], g["ema50"]),
                  atr=g["atr"])


# ---------- giriş stratejileri G1..G19 (+G11a/G11b ayrı) ----------

def G1(df, g):  # Hızlı/yavaş MA çaprazı: EMA20/EMA50, ters çaprazda çıkış (flip)
    return base_cross(df, g)


def G2(df, g):  # Çapraz + RSI(14)>50 ve MACD histogram teyidi (hacim kullanılmadı: NOT periyot yok)
    c = df["close"]; r = g["rsi14"]; m = g["macd_h"]
    up = cross_up(g["ema20"], g["ema50"]) & (r > 50) & (m > 0)
    dn = cross_dn(g["ema20"], g["ema50"]) & (r < 50) & (m < 0)
    return Sinyal(ev_up=up, ev_dn=dn, atr=g["atr"])


def G3(df, g):  # 50/200 EMA altın/ölüm haçı (kartta SMA/EMA; en sık EMA)
    return Sinyal(ev_up=cross_up(g["ema50"], g["ema200"]), ev_dn=cross_dn(g["ema50"], g["ema200"]), atr=g["atr"])


def G4(df, g):  # Fiyat-SMA20 kesişimi (kart: 20 SMA)
    c = df["close"]
    return Sinyal(ev_up=cross_up(c, g["sma20"]), ev_dn=cross_dn(c, g["sma20"]), atr=g["atr"])


def G5(df, g):  # RSI(14) ile RSI'nın EMA(21)'i çaprazı (kartta: RSI 50 ve MA yönü teyidi NOT uygulanmadı)
    r = g["rsi14"]; rm = ema(r, 21)
    return Sinyal(ev_up=cross_up(r, rm), ev_dn=cross_dn(r, rm), atr=g["atr"])


def _pullback(df, g, ma_key: str, trend_up, trend_dn, candle: str | None):
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    ma = g[ma_key]
    bull = c > o; bear = c < o
    if candle == "engulf_pin":
        po, pc = o.shift(1), c.shift(1)
        bull_eng = (c > o) & (pc < po) & (c >= po) & (o <= pc)
        bear_eng = (c < o) & (pc > po) & (c <= po) & (o >= pc)
        body = (c - o).abs().replace(0, np.nan)
        hammer = ((np.minimum(o, c) - l) >= 2 * body) & bull
        star = ((h - np.maximum(o, c)) >= 2 * body) & bear
        bull_ok = (bull_eng | hammer).fillna(False)
        bear_ok = (bear_eng | star).fillna(False)
    else:
        bull_ok = bull
        bear_ok = bear
    up = trend_up & (l <= ma) & (c > ma) & bull_ok
    dn = trend_dn & (h >= ma) & (c < ma) & bear_ok
    return Sinyal(ev_up=up, ev_dn=dn, atr=g["atr"])


def G6(df, g):  # Kısa EMA(20)'ye geri çekilme; trend = EMA20 eğimi (NOT: trend tanımı kartta yok)
    e = g["ema20"]
    return _pullback(df, g, "ema20", e > e.shift(1), e < e.shift(1), None)


def G7(df, g):  # EMA50'ye geri çekilme; trend = EMA50 > EMA200 (NOT: trend tanımı kartta yok)
    return _pullback(df, g, "ema50", g["ema50"] > g["ema200"], g["ema50"] < g["ema200"], None)


def G8(df, g):  # EMA20'ye geri çekilme + yutan/çekiç mum onayı
    e = g["ema20"]
    return _pullback(df, g, "ema20", e > e.shift(1), e < e.shift(1), "engulf_pin")


def G9(df, g):  # Bollinger bant genişliği son 100 barın %20'sinin altında (sıkışma), ardından bant kırılımı
    c = df["close"]; bw = g["bb_bw"]
    sq = bw <= bw.rolling(100).quantile(0.2)
    recent = sq.rolling(5).max().fillna(0).astype(bool)  # son 5 bar içinde sıkışma
    up = cross_up(c, g["bb_up"]) & recent
    dn = cross_dn(c, g["bb_lo"]) & recent
    return Sinyal(ev_up=up, ev_dn=dn, atr=g["atr"])


def G10(df, g):  # EMA20 üstü pivot kırılımı: pivot tepe (j) j+2'de onaylanır (2 bar sonra)
    h, l, c = df["high"], df["low"], df["close"]
    ph = (h == h.rolling(5, center=True).max()).shift(2).fillna(False).astype(bool)
    pl = (l == l.rolling(5, center=True).min()).shift(2).fillna(False).astype(bool)
    lvl_h = h.shift(2).where(ph).ffill()
    lvl_l = l.shift(2).where(pl).ffill()
    e = g["ema20"]
    up = cross_up(c, lvl_h) & (c > e)
    dn = cross_dn(c, lvl_l) & (c < e)
    return Sinyal(ev_up=up, ev_dn=dn, atr=g["atr"])


def G11a(df, g):  # MA kapanış kırılımı: HMA(40)
    c = df["close"]; hm = g["hma40"]
    return Sinyal(ev_up=cross_up(c, hm), ev_dn=cross_dn(c, hm), atr=g["atr"])


def G11b(df, g):  # SMA5 ± %0,1 eşik (pip -> %0,1 çevrimi) + RSI(5) teyidi
    c = df["close"]; s5 = g["sma5"]; r = g["rsi5"]
    up = cross_up(c, s5 * 1.001) & (r > 50)
    dn = cross_dn(c, s5 * 0.999) & (r < 50)
    return Sinyal(ev_up=up, ev_dn=dn, atr=g["atr"])


def G12(df, g):  # Sahte kırılım tuzağı: EMA20 kırılımı 2 bar içinde geri alınırsa ters yön
    c = df["close"]; e = g["ema20"]
    u = cross_up(c, e); d = cross_dn(c, e)
    back_dn = d & (u.shift(1).fillna(False) | u.shift(2).fillna(False))
    back_up = u & (d.shift(1).fillna(False) | d.shift(2).fillna(False))
    return Sinyal(ev_up=back_up, ev_dn=back_dn, atr=g["atr"])


def G13(df, g):  # Tükenme: son 10 barda EMA10'dan >=2 ATR uzaklaşma, sonra EMA20 kırılımı ters yön
    c = df["close"]; a = g["atr"]; e10 = g["ema10"]; e20 = g["ema20"]
    ext_up = ((c - e10) / a >= 2).rolling(10).max().fillna(0).astype(bool)
    ext_dn = ((e10 - c) / a >= 2).rolling(10).max().fillna(0).astype(bool)
    dn = cross_dn(c, e20) & ext_up
    up = cross_up(c, e20) & ext_dn
    return Sinyal(ev_up=up, ev_dn=dn, atr=g["atr"])


def G14(df, g):  # MA zarfı: EMA5(High) üstü / EMA5(Low) altı kapanış kırılımı
    c = df["close"]
    return Sinyal(ev_up=cross_up(c, g["ema_hi5"]), ev_dn=cross_dn(c, g["ema_lo5"]), atr=g["atr"])


def G15(df, g):  # Yüzde bantlı MA: EMA20 ±%1 (kartta %1 örneği)
    c = df["close"]; e = g["ema20"]
    return Sinyal(ev_up=cross_up(c, e * 1.01), ev_dn=cross_dn(c, e * 0.99), atr=g["atr"])


def G16(df, g):  # BBMA sadeleştirme: SMA20 (BB orta) kırılımı, yön MA5/MA10 sıralaması ile
    c = df["close"]; m = g["sma20"]
    up = cross_up(c, m) & (g["sma5"] > g["sma10"])
    dn = cross_dn(c, m) & (g["sma5"] < g["sma10"])
    return Sinyal(ev_up=up, ev_dn=dn, atr=g["atr"])


def G17(df, g):  # MA'dan 2 ATR sapma + momentum dönüşü: ters yön (ortalamaya dönüş)
    c = df["close"]; m = g["sma20"]; a = g["atr"]
    up = ((m - c) >= 2 * a) & (c > c.shift(1))
    dn = ((c - m) >= 2 * a) & (c < c.shift(1))
    return Sinyal(ev_up=up, ev_dn=dn, atr=g["atr"])


def G18(df, g):  # Bollinger bant dışı kapanış -> bant içine dönüş
    c = df["close"]; up_b, lo_b = g["bb_up"], g["bb_lo"]
    up = (c.shift(1) < lo_b.shift(1)) & (c >= lo_b)
    dn = (c.shift(1) > up_b.shift(1)) & (c <= up_b)
    return Sinyal(ev_up=up, ev_dn=dn, atr=g["atr"])


def G19(df, g):  # KAMA(10,2,30) fiyat kesişimi
    c = df["close"]; k = g["kama"]
    return Sinyal(ev_up=cross_up(c, k), ev_dn=cross_dn(c, k), atr=g["atr"])


ENTRY = {
    "G1 Hızlı/yavaş EMA20/50 çaprazı (referans)": G1,
    "G2 Çapraz + RSI14/MACD onayı": G2,
    "G3 EMA50/200 altın/ölüm haçı": G3,
    "G4 Fiyat-SMA20 kesişimi": G4,
    "G5 RSI14 / EMA21(RSI) çaprazı": G5,
    "G6 EMA20 geri çekilme": G6,
    "G7 EMA50 geri çekilme": G7,
    "G8 EMA20 geri çekilme + mum onayı": G8,
    "G9 Sıkışma sonrası bant kırılımı": G9,
    "G10 EMA20 üstü pivot kırılımı": G10,
    "G11a HMA(40) kapanış kırılımı": G11a,
    "G11b SMA5 %0,1 eşik + RSI5 kırılımı": G11b,
    "G12 Sahte kırılım tuzağı (EMA20)": G12,
    "G13 Tükenme sonrası EMA20 kısa": G13,
    "G14 MA zarfı (EMA5 High/Low)": G14,
    "G15 Yüzde bantlı EMA20 (%1)": G15,
    "G16 BBMA sadeleştirme (MA5/MA10 + SMA20)": G16,
    "G17 SMA20'den 2 ATR sapma, ters yön": G17,
    "G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş)": G18,
    "G19 KAMA kesişimi": G19,
}


# ---------- filtreler (G1 üzerine, tek tek) ----------

def F1(df, g):  # fiyat-MA tarafı: EMA50 üstü yalnız long, altı yalnız short
    s = base_cross(df, g); c = df["close"]; e = g["ema50"]
    s.allow_long = c > e; s.allow_short = c < e
    return s


def F2(df, g):  # 200 MA rejimi (EMA200)
    s = base_cross(df, g); c = df["close"]; e = g["ema200"]
    s.allow_long = c > e; s.allow_short = c < e
    return s


def F3(df, g):  # MA dizilimi: EMA20>EMA50>EMA200 long, tersi short
    s = base_cross(df, g)
    s.allow_long = (g["ema20"] > g["ema50"]) & (g["ema50"] > g["ema200"])
    s.allow_short = (g["ema20"] < g["ema50"]) & (g["ema50"] < g["ema200"])
    return s


def F4(df, g):  # iki MA arasında (EMA50-EMA100 bandı) işlem yok
    s = base_cross(df, g); c = df["close"]
    lo = np.minimum(g["ema50"], g["ema100"]); hi = np.maximum(g["ema50"], g["ema100"])
    inside = (c >= lo) & (c <= hi)
    s.allow_long = ~inside; s.allow_short = ~inside
    return s


def F5(df, g):  # MA eğimi/evre: yavaş MA (EMA50) 5 bar önkine göre yukarı ise long, aşağı ise short
    s = base_cross(df, g); e = g["ema50"]
    s.allow_long = e > e.shift(5); s.allow_short = e < e.shift(5)
    return s


def F6(df, g):  # sermaye eğrisi MA'sı: motor içinde (eq_filter=True), SMA(10) üstünde aktif
    s = base_cross(df, g); s.eq_filter = True
    return s


FILTERS = {
    "F1 Fiyat-EMA50 tarafı": F1,
    "F2 EMA200 rejim": F2,
    "F3 MA dizilimi EMA20>50>200": F3,
    "F4 EMA50-100 bandında işlem yok": F4,
    "F5 Yavaş MA (EMA50) eğimi": F5,
    "F6 Sermaye eğrisi SMA(10) üstü": F6,
}


# ---------- çıkışlar (G1 üzerine) ----------

def E1(df, g):  # ters çaprazda çıkış, ters yöne girmeden (flat)
    s = base_cross(df, g); s.mode = "flat"
    return s


def E2(df, g):  # MA izleyen kayan stop: fiyat SMA(10)'u karşı yönde kapanışla geçince çık (trail)
    s = base_cross(df, g); c = df["close"]; m = g["sma10"]
    s.mode = "trail"
    s.trail_up_exit = c < m; s.trail_dn_exit = c > m
    return s


EXITS = {
    "E1 Ters çaprazda çıkış (flat)": E1,
    "E2 SMA10 iz süren çıkış": E2,
}


def build_all(df: pd.DataFrame) -> dict[str, Sinyal]:
    g = common(df)
    idx = df.index
    out: dict[str, Sinyal] = {}
    for name, fn in {**ENTRY, **FILTERS, **EXITS}.items():
        s = fn(df, g)
        out[name] = _finalize(s, idx)
        if out[name].atr is None:
            out[name].atr = g["atr"]
    return out
