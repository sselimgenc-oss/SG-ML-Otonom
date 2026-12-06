"""B sınıfı (öznel TA kavramları) için mekanik tanımlar. Tanımların gerekçesi: tanimlar.md (kod onu izler).

Kurallar:
- Her fonksiyon df ile aynı indekste Series/DataFrame döndürür ve YALNIZ geçmiş + şimdiki barı kullanır.
  Bir pivot ancak onaylandığı barda (pivot_n bar sonra) bilinir. shift(-k), center=True, bfill YASAK.
- Yön kodu: +1 = boğa/yukarı, -1 = ayı/aşağı, 0 = yok. Fiyat kolonları NaN = "o an tanımlı değil".
- Ayı tarafı her yerde boğa tanımının aynasıdır (_ayna): tanım tek yerde yazılır.
- Kartta değer varsa o kullanılır; yoksa aşağıdaki VARSAYILAN_B.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from ortak import *          # noqa: F401,F403
from ortak import VARSAYILAN, V

VARSAYILAN_B = {
    "zigzag_k": 6,                       # saklanan son salınım noktası sayısı
    "sr_bakis": 250, "sr_tol_atr": 0.5, "sr_min_dokunus": 2,   # S/R: pivot kümeleme
    "yakin_atr": 0.5,                    # "seviyeye yakın / bölge yarı genişliği"
    "sahte_k": 3,                        # sahte kırılım: en geç k barda geri dönüş
    "retest_bakis": 20,                  # kırılımdan sonra retest bekleme süresi
    "esit_tol_atr": 0.25,                # eşit tepe/dip toleransı
    "itki_atr": 1.5, "itki_govde": 0.6,  # itki mumu: aralık >= 1.5 ATR, gövde >= aralığın %60'ı
    "ob_bakis": 10,                      # order block: kırılımdan önceki son ters mum en çok 10 bar geride
    "baz_n": 3, "baz_atr": 1.5,          # arz/talep bazı: 3 bar, toplam yükseklik <= 1.5 ATR
    "range_n": 20, "range_atr": 5.0, "range_adx": 25,          # range kutusu
    "sikisma_kc_k": 1.5,                 # sıkışma: BB(20,2) Keltner(20,1.5) içinde
    "direk_n": 10, "direk_atr": 4.0, "bayrak_min": 5, "bayrak_max": 15, "bayrak_geri": 0.5,
    "duz_egim": 0.03,                    # |eğim| <= 0.03 ATR/bar ise çizgi "yatay"
    "cift_tol_atr": 0.5, "cift_derinlik_atr": 2.0, "cift_min_bar": 10, "formasyon_bekleme": 20,
    "omuz_tol": 0.3,                     # omuz/boyun farkı <= formasyon yüksekliğinin %30'u
    "fincan_n": 60, "kulp_n": 10, "fincan_derinlik_atr": 5.0, "fincan_max_derinlik": 0.5,
    "div_max_bar": 60,
    "harmonik_tol": 0.08,                # oran toleransı (göreli)
    "fib_geri": (0.236, 0.382, 0.5, 0.618, 0.786), "fib_uzanti": (1.272, 1.618),
    "ote": (0.618, 0.786),
    "rejim_adx_zayif": 20,
    "profil_n": 50, "profil_kova": 24, "deger_alani": 0.70,
    "birikim_onceki_n": 50,
}
VARSAYILAN.update(VARSAYILAN_B)

# ---------------------------------------------------------------- yardımcılar
_ONBELLEK: dict = {}


def _onbellek(f):
    """Aynı df + aynı parametre için sonucu saklar (pahalı döngülü fonksiyonlar birbirini çağırıyor)."""
    def sar(df, *a, **k):
        try:
            anahtar = (f.__name__, len(df), df.index[0], df.index[-1], float(df.close.sum()), float(df.volume.sum()), a, tuple(sorted(k.items())))
            hash(anahtar)
        except TypeError:
            return f(df, *a, **k)
        if anahtar not in _ONBELLEK:
            if len(_ONBELLEK) > 200: _ONBELLEK.clear()
            _ONBELLEK[anahtar] = f(df, *a, **k)
        return _ONBELLEK[anahtar].copy()
    sar.__name__ = f.__name__; sar.__doc__ = f.__doc__; sar.__module__ = f.__module__
    return sar


def _ayna(df):
    """Fiyat eksenini ters çevirir: ayı tanımı = boğa tanımının aynası."""
    return df.assign(open=-df.open, high=-df.low, low=-df.high, close=-df.close)


def _t(df): return pd.Series(np.arange(len(df), dtype=float), index=df.index)
def _yon(boga, ayi): return boga.astype(int) - ayi.astype(int)
def _atr(df): return atr(df, V["atr_n"])


# ---------------------------------------------------------------- 1. pivot / swing
@_onbellek
def son_pivotlar(df, n=None, k=3):
    """Son k onaylı pivot tepe ve dip. Kolonlar: tepe1..k, dip1..k (1 = en yeni), tepe1_i.., dip1_i.. (bar sırası)."""
    n = n or V["pivot_n"]; out = {}
    for ad, p in (("tepe", pivot_tepe(df, n)), ("dip", pivot_dip(df, n))):
        ev = p.dropna(); pos = pd.Series(np.flatnonzero(p.notna().to_numpy()) - float(n), index=ev.index)
        for j in range(k):
            out[f"{ad}{j+1}"] = ev.shift(j).reindex(df.index).ffill()
            out[f"{ad}{j+1}_i"] = pos.shift(j).reindex(df.index).ffill()
    return pd.DataFrame(out)


@_onbellek
def zigzag(df, n=None, k=None):
    """Sırayla değişen (tepe-dip-tepe…) onaylı salınım noktaları. p1..pk fiyat (p1 en yeni), i1..ik bar sırası,
    yon = p1'in türü (+1 tepe, -1 dip). Art arda aynı türde pivot gelirse daha uç olan tutulur."""
    n = n or V["pivot_n"]; k = k or V["zigzag_k"]
    pt = pivot_tepe(df, n).to_numpy(); pd_ = pivot_dip(df, n).to_numpy()
    S = []; satir = {}
    for t in np.flatnonzero(~np.isnan(pt) | ~np.isnan(pd_)):
        for tur, v in ((1, pt[t]), (-1, pd_[t])):
            if np.isnan(v): continue
            if S and S[-1][0] == tur:
                if (v - S[-1][1]) * tur > 0: S[-1] = (tur, v, t - n)
            else: S.append((tur, v, t - n))
        son = S[-k:][::-1]; son += [(np.nan, np.nan, np.nan)] * (k - len(son))
        satir[df.index[t]] = [x[1] for x in son] + [x[2] for x in son] + [S[-1][0]]
    kol = [f"p{j+1}" for j in range(k)] + [f"i{j+1}" for j in range(k)] + ["yon"]
    return pd.DataFrame.from_dict(satir, orient="index", columns=kol).reindex(df.index).ffill()


def swing_yapisi(df, n=None):
    """Dow yapısı: +1 = yükselen tepe VE yükselen dip, -1 = alçalan tepe VE alçalan dip, 0 = karışık."""
    s = son_pivotlar(df, n)
    return _yon((s.tepe1 > s.tepe2) & (s.dip1 > s.dip2), (s.tepe1 < s.tepe2) & (s.dip1 < s.dip2))


def esit_tepe_dip(df, n=None, tol_atr=None):
    """Eşit tepeler / eşit dipler (likidite havuzu): son iki pivot birbirine tol içinde. Kolonlar: tepe, dip (bool)."""
    s = son_pivotlar(df, n); tol = (tol_atr or V["esit_tol_atr"]) * _atr(df)
    return pd.DataFrame({"tepe": (s.tepe1 - s.tepe2).abs() <= tol, "dip": (s.dip1 - s.dip2).abs() <= tol})


# ---------------------------------------------------------------- 2. destek / direnç
@_onbellek
def destek_direnc_seviyeleri(df, n=None, bakis=None, tol_atr=None, min_dokunus=None):
    """Yatay S/R: son `bakis` barda onaylanan pivotlar (tepe+dip) fiyatça kümelenir (küme genişliği <= tol_atr×ATR);
    en az `min_dokunus` pivotlu kümenin ortalaması seviyedir. destek = kapanışın altındaki en yakın seviye,
    direnc = üstündeki en yakın. Kırılan direnç kendiliğinden destek olur (rol değişimi)."""
    n = n or V["pivot_n"]; bakis = bakis or V["sr_bakis"]; md = min_dokunus or V["sr_min_dokunus"]
    tol = ((tol_atr or V["sr_tol_atr"]) * _atr(df)).to_numpy(); c = df.close.to_numpy()
    pt = pivot_tepe(df, n).to_numpy(); pd_ = pivot_dip(df, n).to_numpy()
    N = len(df); out = np.full((N, 4), np.nan); pen = []
    for t in range(N):
        pen += [(t, v) for v in (pt[t], pd_[t]) if not np.isnan(v)]
        while pen and pen[0][0] <= t - bakis: pen.pop(0)
        if np.isnan(tol[t]) or not pen: continue
        fiy = sorted(v for _, v in pen); sev = []; i = 0
        while i < len(fiy):
            j = i
            while j + 1 < len(fiy) and fiy[j + 1] - fiy[i] <= tol[t]: j += 1
            if j - i + 1 >= md: sev.append((sum(fiy[i:j + 1]) / (j - i + 1), j - i + 1))
            i = j + 1
        alt = [x for x in sev if x[0] < c[t]]; ust = [x for x in sev if x[0] > c[t]]
        if alt: out[t, 0], out[t, 2] = alt[-1]
        if ust: out[t, 1], out[t, 3] = ust[0]
    return pd.DataFrame(out, index=df.index, columns=["destek", "direnc", "destek_dokunus", "direnc_dokunus"])


def seviyeye_yakin(df, seviye=None, tol_atr=None):
    """Bar, seviyenin ±tol_atr×ATR bölgesine değdi mi (bool). seviye=None -> en yakın destek VEYA direnç."""
    tol = (tol_atr or V["yakin_atr"]) * _atr(df)
    if seviye is None:
        sr = destek_direnc_seviyeleri(df)
        return seviyeye_yakin(df, sr.destek, tol_atr) | seviyeye_yakin(df, sr.direnc, tol_atr)
    return (df.low <= seviye + tol) & (df.high >= seviye - tol)


def bolgede(df, alt, ust):
    """Bar [alt, ust] bölgesine değdi mi (bool)."""
    return (df.low <= ust) & (df.high >= alt)


def yuvarlak_sayi(df, adim=None):
    """Yuvarlak (psikolojik) seviyeler. adim=None -> fiyatın büyüklük basamağının onda biri (67 000 -> 1 000).
    Kolonlar: alt, ust, yakin (en yakın), mesafe_atr."""
    c = df.close; a = adim if adim else 10.0 ** (np.floor(np.log10(c)) - 1)
    alt = np.floor(c / a) * a; yakin = np.round(c / a) * a
    return pd.DataFrame({"alt": alt, "ust": alt + a, "yakin": yakin, "mesafe_atr": (c - yakin).abs() / _atr(df)})


def onceki_seviyeler(df, periyot="D"):
    """Önceki TAMAMLANMIŞ periyodun (D/W/M) yüksek/düşük/kapanışı ve klasik (floor) pivotları: P, R1, S1, R2, S2."""
    per = df.index.tz_localize(None).to_period(periyot)
    g = df.groupby(per).agg(yuksek=("high", "max"), dusuk=("low", "min"), kapanis=("close", "last")).shift(1)
    g["P"] = (g.yuksek + g.dusuk + g.kapanis) / 3
    g["R1"] = 2 * g.P - g.dusuk; g["S1"] = 2 * g.P - g.yuksek
    g["R2"] = g.P + (g.yuksek - g.dusuk); g["S2"] = g.P - (g.yuksek - g.dusuk)
    return g.loc[per].set_index(df.index)


def htf_uygula(df, periyot, fonk):
    """Üst zaman dilimi: df `periyot`a (örn. '4h','D','W') toplanır, fonk(htf_df) hesaplanır ve yalnız TAMAMLANMIŞ
    üst barın değeri alt barlara yayılır (ileriye bakmaz). Örn: htf_uygula(df, 'W', swing_yapisi)."""
    anahtar = df.index.floor(periyot) if periyot[-1] in "hHtTsS" or periyot.endswith("min") else df.index.tz_localize(None).to_period(periyot)
    h = df.groupby(anahtar).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"), volume=("volume", "sum"))
    return fonk(h).shift(1).loc[anahtar].set_axis(df.index)


def seans_araligi(df, bas=0, bit=8):
    """UTC [bas, bit) saat penceresinin (seans / açılış aralığı) yüksek-düşüğü; aynı gün pencere BİTTİKTEN sonra bilinir.
    Asya 0-8, Londra 8-16, New York 13-21 UTC; açılış aralığı = ilk saat (0-1). Günlük veride NaN."""
    ic = pd.Series((df.index.hour >= bas) & (df.index.hour < bit), index=df.index); gun = df.index.floor("D")
    sonra = pd.Series(df.index.hour >= bit, index=df.index)
    f = lambda s, m: getattr(s.where(ic).groupby(gun), m)().groupby(gun).ffill().where(sonra)
    return pd.DataFrame({"ust": f(df.high, "cummax"), "alt": f(df.low, "cummin")})


# ---------------------------------------------------------------- 3. trend çizgisi / kanal / fib
def trend_cizgisi(df, n=None):
    """Son iki onaylı dipten geçen çizgi (alt) ve son iki onaylı tepeden geçen çizgi (ust), şimdiki bara uzatılmış.
    Yükselen trend çizgisi = alt (alt_egim > 0 iken); düşen trend çizgisi = ust (ust_egim < 0 iken)."""
    s = son_pivotlar(df, n); t = _t(df)
    ae = (s.dip1 - s.dip2) / (s.dip1_i - s.dip2_i); ue = (s.tepe1 - s.tepe2) / (s.tepe1_i - s.tepe2_i)
    return pd.DataFrame({"alt": s.dip1 + ae * (t - s.dip1_i), "ust": s.tepe1 + ue * (t - s.tepe1_i), "alt_egim": ae, "ust_egim": ue})


def kanal(df, n=None):
    """Trend kanalı: ana trend çizgisi + karşı taraftaki son pivottan geçen PARALEL. yon=+1 yükselen (ana = alt çizgi,
    eğim > 0), -1 düşen (ana = ust çizgi, eğim < 0), 0 = kanal yok. Kolonlar: alt, ust, orta, yon."""
    s = son_pivotlar(df, n); tc = trend_cizgisi(df, n); t = _t(df); duz = V["duz_egim"] * _atr(df)
    yuk = tc.alt_egim > duz; dus = (tc.ust_egim < -duz) & ~yuk
    alt = tc.alt.where(yuk, (s.dip1 + tc.ust_egim * (t - s.dip1_i)).where(dus))
    ust = (s.tepe1 + tc.alt_egim * (t - s.tepe1_i)).where(yuk, tc.ust.where(dus))
    gecerli = ust > alt
    return pd.DataFrame({"alt": alt.where(gecerli), "ust": ust.where(gecerli), "orta": ((alt + ust) / 2).where(gecerli), "yon": _yon(yuk & gecerli, dus & gecerli)})


def catal(df, n=None):
    """Andrews çatalı: son üç salınım A(p3), B(p2), C(p1). Orta çizgi A'dan BC orta noktasına; paraleller B ve C'den."""
    z = zigzag(df, n); t = _t(df)
    e = ((z.p2 + z.p1) / 2 - z.p3) / ((z.i2 + z.i1) / 2 - z.i3)
    b = z.p2 + e * (t - z.i2); c = z.p1 + e * (t - z.i1)
    return pd.DataFrame({"orta": z.p3 + e * (t - z.i3), "ust": np.maximum(b, c), "alt": np.minimum(b, c)})


def fib_seviyeleri(df, n=None):
    """Son onaylı salınım bacağı (zigzag p2 -> p1) üzerinde Fibonacci. yon=+1 bacak yukarı (geri çekilme aşağı doğru).
    g236..g786 = geri çekilme seviyeleri, u1272/u1618 = bacak başından uzantı, oran = şimdiki kapanışın geri çekilme oranı
    (0 = bacak ucu, 1 = bacak başı), bas/uc = bacak başı ve ucu."""
    z = zigzag(df, n); boy = z.p1 - z.p2; out = {"yon": z.yon.fillna(0).astype(int), "bas": z.p2, "uc": z.p1}
    for r in V["fib_geri"]: out[f"g{int(round(r*1000))}"] = z.p1 - r * boy
    for r in V["fib_uzanti"]: out[f"u{int(round(r*1000))}"] = z.p2 + r * boy
    out["oran"] = (z.p1 - df.close) / boy
    return pd.DataFrame(out)


def fib_bolgesinde(df, alt=0.382, ust=0.618, n=None):
    """Bar, son bacağın [alt, ust] geri çekilme bandına değdi mi. Yön: +1 yukarı bacağın geri çekilmesi (alım adayı), -1 tersi.
    OTE için alt,ust = V['ote']; premium/discount için fib_seviyeleri().oran 0.5 eşiği."""
    f = fib_seviyeleri(df, n); boy = f.uc - f.bas; a = f.uc - alt * boy; b = f.uc - ust * boy
    return bolgede(df, np.minimum(a, b), np.maximum(a, b)).astype(int) * f.yon


def fib_fan(df, n=None):
    """Fibonacci yelpazesi (hız çizgileri): bacak başından, bacak ucunun dikeyindeki %38.2/%50/%61.8 geri çekilme noktalarına."""
    z = zigzag(df, n); t = _t(df); boy = z.p1 - z.p2
    return pd.DataFrame({f"f{int(r*1000)}": z.p2 + (1 - r) * boy / (z.i1 - z.i2) * (t - z.i2) for r in (0.382, 0.5, 0.618)})


# ---------------------------------------------------------------- 4. kırılım ailesi
def _sev(df, seviye, yon):
    if seviye is not None: return seviye
    sr = destek_direnc_seviyeleri(df); return sr.direnc if yon == 1 else sr.destek


def hacim_teyidi(df):
    """Hacim, önceki hacim_n barın ortalamasının hacim_kat katından büyük."""
    return df.volume > V["hacim_kat"] * df.volume.shift(1).rolling(V["hacim_n"]).mean()


def kirilim(df, seviye=None, yon=1, egim=None, tampon_atr=0.0):
    """KAPANIŞ ile kırılım (bool): kapanış, ÖNCEKİ barda bilinen seviyeyi aştı ve önceki kapanış aşmamıştı.
    yon=+1 yukarı, -1 aşağı. seviye=None -> en yakın direnç/destek. Eğimli çizgide egim (fiyat/bar) verilir."""
    seviye = _sev(df, seviye, yon)
    if yon == -1: return kirilim(_ayna(df), -seviye, 1, None if egim is None else -egim, tampon_atr)
    s = seviye.shift(1); s1 = s if egim is None else s + egim.shift(1)
    return (df.close > s1 + tampon_atr * _atr(df)) & (df.close.shift(1) <= s)


def sahte_kirilim(df, seviye=None, yon=1, k=None):
    """Başarısız kırılım (bool): yon yönünde kapanışla kırılan seviyenin en geç k bar içinde kapanışla geri alınması.
    yon=+1 -> yukarı kırılım başarısız (AYI sinyali); yon=-1 -> aşağı kırılım başarısız (BOĞA sinyali)."""
    seviye = _sev(df, seviye, yon)
    if yon == -1: return sahte_kirilim(_ayna(df), -seviye, 1, k)
    ks = seviye.shift(1).where(kirilim(df, seviye, 1)).ffill(limit=k or V["sahte_k"])
    return (df.close < ks) & (df.close.shift(1) >= ks)


def retest(df, seviye=None, yon=1, bakis=None, tol_atr=None):
    """Kırılım sonrası geri test / rol değişimi (bool): yon yönünde kırılan seviyeye `bakis` bar içinde geri dönülür
    (bar seviyenin tol içine değer) ve kapanış kırılım tarafında kalır."""
    seviye = _sev(df, seviye, yon)
    if yon == -1: return retest(_ayna(df), -seviye, 1, bakis, tol_atr)
    kir = kirilim(df, seviye, 1); ks = seviye.shift(1).where(kir).ffill(limit=bakis or V["retest_bakis"])
    return (df.low <= ks + (tol_atr or V["yakin_atr"]) * _atr(df)) & (df.close > ks) & ~kir


def yapi_kirilimi(df, n=None):
    """BOS / CHoCH. Kırılım = kapanışın son onaylı pivot tepeyi (yukarı) / dibi (aşağı) aşması.
    bos = önceki kırılımla AYNI yönde (devam), choch = TERS yönde ilk kırılım (karakter değişimi). yon = son kırılım yönü."""
    s = son_pivotlar(df, n); kir = _yon(kirilim(df, s.tepe1, 1), kirilim(df, s.dip1, -1))
    yon = kir.where(kir != 0).ffill().fillna(0).astype(int); onceki = yon.shift(1).fillna(0)
    return pd.DataFrame({"bos": kir.where((kir == onceki) | (onceki == 0), 0), "choch": kir.where((kir != onceki) & (onceki != 0), 0), "yon": yon})


def bos(df, n=None): return yapi_kirilimi(df, n).bos
def choch(df, n=None): return yapi_kirilimi(df, n).choch


def likidite_supurme(df, n=None):
    """Likidite süpürmesi / stop avı / 2B: bar son onaylı pivot dibin altına iner ama ÜSTÜNDE kapanır (+1);
    son pivot tepenin üstüne çıkar ama ALTINDA kapanır (-1)."""
    s = son_pivotlar(df, n).shift(1)
    return _yon((df.low < s.dip1) & (df.close > s.dip1), (df.high > s.tepe1) & (df.close < s.tepe1))


def donus_123(df, n=None):
    """1-2-3 dönüşü (Sperandeo): tepe (1) - dip (2) - DAHA DÜŞÜK tepe (3), sonra kapanış (2)'nin altına: -1. Aynası: +1."""
    def f(d):
        z = zigzag(d, n); kur = (z.yon == 1) & (z.p1 < z.p3)
        return kirilim(d, z.p2.where(kur).ffill(limit=V["formasyon_bekleme"]), -1)
    return _yon(f(_ayna(df)), f(df))


# ---------------------------------------------------------------- 5. mum / bölge kavramları
def itki_mumu(df):
    """İtki (dürtü/momentum) mumu: aralık >= itki_atr × önceki ATR, gövde >= aralığın itki_govde'si. +1 yükseliş, -1 düşüş."""
    r = df.high - df.low; buyuk = (r >= V["itki_atr"] * _atr(df).shift(1)) & (govde(df) >= V["itki_govde"] * r)
    return _yon(buyuk & (df.close > df.open), buyuk & (df.close < df.open))


def pin_bar(df):
    """Pin bar / uzun fitil reddi: bir fitil aralığın >= 2/3'ü, gövde karşı uçtaki 1/3'te. +1 = uzun ALT fitil, -1 = uzun ÜST fitil."""
    r = (df.high - df.low).replace(0, np.nan); ust_g = df[["open", "close"]].max(axis=1); alt_g = df[["open", "close"]].min(axis=1)
    return _yon((alt_g - df.low) >= r * 2 / 3, (df.high - ust_g) >= r * 2 / 3)


def bosluk(df):
    """Fiyat boşluğu (gap): açılış önceki barın yükseğinin üstünde (+1) / düşüğünün altında (-1)."""
    return _yon(df.open > df.high.shift(1), df.open < df.low.shift(1))


def _bolge_izle(df, mask, alt, ust):
    """Oluşan boğa bölgesini, kapanış alt sınırın altına inene kadar (geçersizleşme) aktif tutar; en yeni bölge döner."""
    a = alt.where(mask).ffill(); u = ust.where(mask).ffill()
    bozuk = (df.close < a).groupby(mask.cumsum()).cummax()
    return pd.DataFrame({"alt": a.where(~bozuk), "ust": u.where(~bozuk)})


def _iki_yon(df, f):
    """f(df) -> boğa bölgesi (alt, ust). Aynada ayı bölgesi. Kolonlar: boga_alt, boga_ust, ayi_alt, ayi_ust."""
    b = f(df); a = f(_ayna(df))
    return pd.DataFrame({"boga_alt": b.alt, "boga_ust": b.ust, "ayi_alt": -a.ust, "ayi_ust": -a.alt})


def fvg(df):
    """Fair value gap / dengesizlik (3 mum): boğa = low[t] > high[t-2], bölge [high[t-2], low[t]]. Kapanış bölgenin öte yanına geçince biter."""
    return _iki_yon(df, lambda d: _bolge_izle(d, d.low > d.high.shift(2), d.high.shift(2), d.low))


def order_block(df, n=None):
    """Order block: yukarı yapı kırılımından (BOS/CHoCH) önceki SON düşüş mumu (en çok ob_bakis bar geride); bölge = o mumun
    [low, high]'ı. Kapanış bölgenin altına inince geçersiz. Ayı OB aynası."""
    def f(d):
        ayi = d.close < d.open; lim = V["ob_bakis"] - 1
        lo = d.low.where(ayi).shift(1).ffill(limit=lim); hi = d.high.where(ayi).shift(1).ffill(limit=lim)
        return _bolge_izle(d, kirilim(d, son_pivotlar(d, n).tepe1, 1) & lo.notna(), lo, hi)
    return _iki_yon(df, f)


def arz_talep_bolgesi(df):
    """Talep bölgesi (boga_*): dar baz (son baz_n barın toplam yüksekliği <= baz_atr × ATR) + ardından yükseliş itki mumu;
    bölge = bazın [düşük, yüksek]'i. Arz bölgesi (ayi_*) aynası. Kapanış bölgenin öte yanına geçince geçersiz."""
    def f(d):
        k = V["baz_n"]; hi = d.high.shift(1).rolling(k).max(); lo = d.low.shift(1).rolling(k).min()
        return _bolge_izle(d, (itki_mumu(d) == 1) & (hi - lo <= V["baz_atr"] * _atr(d).shift(1)), lo, hi)
    return _iki_yon(df, f)


# ---------------------------------------------------------------- 6. range / sıkışma / rejim
def range_tespit(df, n=None):
    """Range (yatay bant/kutu/konsolidasyon): ÖNCEKİ n barın kutusu (ust = en yüksek, alt = en düşük) range_atr × ATR'den dar
    VE ADX < range_adx. Kolonlar: aktif, ust, alt, orta. Range kırılımı: aktif & (close > ust) / (close < alt)."""
    n = n or V["range_n"]; ust = df.high.shift(1).rolling(n).max(); alt = df.low.shift(1).rolling(n).min()
    aktif = ((ust - alt) <= V["range_atr"] * _atr(df).shift(1)) & (adx(df, V["adx_n"])[0].shift(1) < V["range_adx"])
    return pd.DataFrame({"aktif": aktif, "ust": ust, "alt": alt, "orta": (ust + alt) / 2})


def range_kenari(df, n=None, tol_atr=None):
    """Range aktifken fiyat hangi kenarda: +1 = ALT kenara değdi (alım tarafı), -1 = ÜST kenara değdi, 0 = değil."""
    r = range_tespit(df, n)
    return _yon(r.aktif & seviyeye_yakin(df, r.alt, tol_atr), r.aktif & seviyeye_yakin(df, r.ust, tol_atr))


def sikisma(df):
    """Sıkışma (volatilite daralması): Bollinger(20,2) bantları Keltner(20, 1.5×ATR) kanalının İÇİNDE (bool)."""
    a, m, u = bollinger(df.close, V["bb_n"], V["bb_k"]); o = ema(df.close, V["keltner_n"]); g = V["sikisma_kc_k"] * atr(df, V["keltner_n"])
    return (u < o + g) & (a > o - g)


def guclu_trend(df):
    """Güçlü trend: ADX >= adx_esik; yön +DI/-DI'den. +1 / -1 / 0."""
    a, p, m = adx(df, V["adx_n"]); g = a >= V["adx_esik"]
    return _yon(g & (p > m), g & (m > p))


def rejim(df):
    """Piyasa rejimi: +1 boğa (kapanış > SMA200 ve SMA50 > SMA200), -1 ayı (tersi), 0 = geçiş/yatay.
    Yön yerine trend/range ayrımı gerekiyorsa: guclu_trend()!=0 trend, ADX < rejim_adx_zayif range."""
    s5 = sma(df.close, V["ma_uzun"]); s2 = sma(df.close, V["ma_cok_uzun"])
    return _yon((df.close > s2) & (s5 > s2), (df.close < s2) & (s5 < s2))


def geri_cekilme(df):
    """Trend içi geri çekilme: +1 = EMA20 > EMA50 iken bar EMA20'ye değer (low <= EMA20) ve EMA50 üstünde kapanır; -1 aynası.
    Fibonacci'li geri çekilme için fib_bolgesinde()."""
    def f(d):
        k = ema(d.close, V["ma_kisa"]); u = ema(d.close, V["ma_uzun"])
        return (k > u) & (d.low <= k) & (d.close > u)
    return _yon(f(df), f(_ayna(df)))


def birikim(df):
    """Wyckoff (sadeleştirilmiş). birikim = düşüşten sonra range + range boyunca OBV yükseliyor; dagitim = aynası.
    spring = range alt kenarının altına iğne atıp içeride kapanış; upthrust = üst kenarda aynısı. Hepsi bool."""
    n = V["range_n"]; r = range_tespit(df); c = df.close; o = obv(df); m = V["birikim_onceki_n"]
    dusus = c.shift(n) < c.shift(n + m); obv_art = o > o.shift(n)
    return pd.DataFrame({"birikim": r.aktif & dusus & obv_art, "dagitim": r.aktif & ~dusus & ~obv_art & c.shift(n + m).notna(),
                         "spring": r.aktif & (df.low < r.alt) & (c > r.alt), "upthrust": r.aktif & (df.high > r.ust) & (c < r.ust)})


def pldot(df):
    """Drummond PLdot: son 3 barın (H+L+C)/3 ortalaması."""
    return ((df.high + df.low + df.close) / 3).rolling(3).mean()


@_onbellek
def hacim_profili(df, n=None, kova=None):
    """Kayan hacim profili (son n bar, şimdiki dahil): her barın hacmi tipik fiyatına yazılır, fiyat aralığı `kova` dilime bölünür.
    poc = en yüksek hacimli dilimin ortası; vah/val = POC'tan iki yana genişleyen %70 değer alanının üst/alt sınırı."""
    n = n or V["profil_n"]; kova = kova or V["profil_kova"]
    tp = ((df.high + df.low + df.close) / 3).to_numpy(); v = df.volume.to_numpy(float); h = df.high.to_numpy(); l = df.low.to_numpy()
    out = np.full((len(df), 3), np.nan)
    for t in range(n - 1, len(df)):
        lo, hi = l[t - n + 1:t + 1].min(), h[t - n + 1:t + 1].max()
        if not hi > lo: continue
        hist, ken = np.histogram(tp[t - n + 1:t + 1], bins=kova, range=(lo, hi), weights=v[t - n + 1:t + 1])
        a = b = int(hist.argmax()); top = hist[a]; hedef = V["deger_alani"] * hist.sum()
        while top < hedef and (a > 0 or b < kova - 1):
            if b == kova - 1 or (a > 0 and hist[a - 1] >= hist[b + 1]): a -= 1; top += hist[a]
            else: b += 1; top += hist[b]
        k = int(hist.argmax()); out[t] = ((ken[k] + ken[k + 1]) / 2, ken[b + 1], ken[a])
    return pd.DataFrame(out, index=df.index, columns=["poc", "vah", "val"])


# ---------------------------------------------------------------- 7. devam formasyonları
def bayrak(df):
    """Bayrak/flama. Boğa: direk = direk_n barda >= direk_atr × ATR yükseliş (kapanış direğin üst çeyreğinde); ardından k
    (bayrak_min..bayrak_max) barlık konsolidasyon direğin en çok bayrak_geri'sini geri alır, direk tepesini aşmaz ve ortalama
    hacmi direğinkinden düşüktür; sinyal = kapanışın konsolidasyon tepesini aşması. Kolonlar: yon, direk (direk boyu, hedef için)."""
    def f(d):
        m = V["direk_n"]; yon = pd.Series(False, index=d.index); direk = pd.Series(np.nan, index=d.index); a = _atr(d)
        for k in range(V["bayrak_min"], V["bayrak_max"] + 1):
            tepe = d.high.shift(k + 1).rolling(m).max(); taban = d.low.shift(k + 1).rolling(m).min(); boy = tepe - taban
            kh = d.high.shift(1).rolling(k).max(); kl = d.low.shift(1).rolling(k).min()
            ok = ((boy >= V["direk_atr"] * a.shift(k + 1)) & (d.close.shift(k + 1) >= tepe - 0.25 * boy)
                  & (kl >= tepe - V["bayrak_geri"] * boy) & (kh <= tepe + 0.5 * a.shift(1))
                  & (d.volume.shift(1).rolling(k).mean() < d.volume.shift(k + 1).rolling(m).mean())
                  & (d.close > kh) & (d.close.shift(1) <= kh))
            direk = direk.where(yon | ~ok, boy); yon = yon | ok
        return yon, direk
    b, bd = f(df); a, ad = f(_ayna(df))
    return pd.DataFrame({"yon": _yon(b, a), "direk": bd.where(b, ad.where(a))})


def _daralan(df, n=None):
    """Üçgen/kama ortak geometrisi: son 2 tepe ve son 2 dip zamanca iç içe, çizgiler birbirine yaklaşıyor."""
    s = son_pivotlar(df, n); tc = trend_cizgisi(df, n); a = _atr(df)
    eu = tc.ust_egim / a; ea = tc.alt_egim / a; bas = np.maximum(s.tepe2_i, s.dip2_i)
    gecerli = (bas < np.minimum(s.tepe1_i, s.dip1_i)) & (eu < ea) & (tc.ust > tc.alt)
    yuk = (s.tepe2 + tc.ust_egim * (bas - s.tepe2_i)) - (s.dip2 + tc.alt_egim * (bas - s.dip2_i))
    return tc, eu, ea, gecerli, yuk


def _cizgi_formasyon(df, tc, tipler, yuk):
    akt = pd.concat(tipler, axis=1).any(axis=1)
    kir = _yon(akt.shift(1, fill_value=False) & kirilim(df, tc.ust, 1, tc.ust_egim), akt.shift(1, fill_value=False) & kirilim(df, tc.alt, -1, tc.alt_egim))
    return pd.DataFrame({**tipler, "ust": tc.ust.where(akt), "alt": tc.alt.where(akt), "yukseklik": yuk.where(akt).ffill(limit=1), "kirilim": kir})


def ucgen(df, n=None):
    """Üçgen. simetrik: üst çizgi düşüyor, alt çizgi yükseliyor; yukselen: üst yatay, alt yükseliyor; alcalan: alt yatay, üst düşüyor.
    ("yatay" = |eğim| <= duz_egim ATR/bar). kirilim = kapanışın çizgiyi aşması (+1/-1); yukseklik = taban genişliği (hedef için)."""
    tc, eu, ea, g, yuk = _daralan(df, n); d = V["duz_egim"]
    return _cizgi_formasyon(df, tc, {"simetrik": g & (eu < -d) & (ea > d), "yukselen": g & (eu.abs() <= d) & (ea > d), "alcalan": g & (ea.abs() <= d) & (eu < -d)}, yuk)


def kama(df, n=None):
    """Kama: iki çizgi AYNI yöne eğimli ve yaklaşıyor. yukselen (ayı eğilimli): ikisi de yukarı, alt daha dik;
    dusen (boğa eğilimli): ikisi de aşağı, üst daha dik. kirilim = kapanışın çizgiyi aşması (+1/-1)."""
    tc, eu, ea, g, yuk = _daralan(df, n); d = V["duz_egim"]
    return _cizgi_formasyon(df, tc, {"yukselen": g & (eu > d) & (ea > d), "dusen": g & (eu < -d) & (ea < -d)}, yuk)


# ---------------------------------------------------------------- 8. dönüş formasyonları
def _boyun(df, kur, boyun, yuk, egim=None):
    """Formasyon kurulduktan sonra formasyon_bekleme bar içinde boyun çizgisinin kapanışla AŞAĞI kırılması."""
    lim = V["formasyon_bekleme"]; b = boyun.where(kur).ffill(limit=lim); y = yuk.where(kur).ffill(limit=lim)
    sin = kirilim(df, b, -1, None if egim is None else egim.where(kur).ffill(limit=lim))
    return pd.DataFrame({"olusum": b.notna(), "boyun": b, "sinyal": sin, "hedef": b - y})


def _ayna_cikti(o): return o.assign(boyun=-o.boyun, hedef=-o.hedef)


def cift_tepe(df, n=None, adet=2):
    """Çift (adet=3: üçlü) tepe: zigzag'ın son `adet` tepesi birbirine cift_tol_atr × ATR içinde, ilk-son tepe arası >= cift_min_bar,
    aradaki dip (boyun) tepelerden >= cift_derinlik_atr × ATR aşağıda. sinyal = kapanışın boyun altına inmesi (ancak o zaman
    formasyon tamamdır). hedef = boyun - (tepe - boyun)."""
    z = zigzag(df, n); a = _atr(df); T = z[["p1", "p3", "p5"][:adet]]; boyun = z[["p2", "p4"][:adet - 1]].min(axis=1)
    kur = ((z.yon == 1) & (T.max(axis=1) - T.min(axis=1) <= V["cift_tol_atr"] * a) & (z.i1 - z[f"i{2*adet-1}"] >= V["cift_min_bar"])
           & (T.mean(axis=1) - boyun >= V["cift_derinlik_atr"] * a))
    return _boyun(df, kur, boyun, T.mean(axis=1) - boyun)


def cift_dip(df, n=None, adet=2):
    """Çift (üçlü) dip: cift_tepe'nin aynası. sinyal = kapanışın boyun ÜSTÜNE çıkması."""
    return _ayna_cikti(cift_tepe(_ayna(df), n, adet))


def bas_omuz(df, n=None):
    """Baş-omuz tepesi: zigzag sol omuz(p5)-dip(p4)-baş(p3)-dip(p2)-sağ omuz(p1). Baş iki omuzdan yüksek; omuzlar arası fark ve
    iki boyun dibi arası fark <= omuz_tol × yükseklik (yükseklik = baş - boyun ortalaması, >= cift_derinlik_atr × ATR).
    Boyun = iki dipten geçen çizgi. sinyal = kapanışın boyun altına inmesi; hedef = boyun - yükseklik."""
    z = zigzag(df, n); yuk = z.p3 - (z.p4 + z.p2) / 2; tol = V["omuz_tol"] * yuk; e = (z.p2 - z.p4) / (z.i2 - z.i4)
    kur = ((z.yon == 1) & (z.p3 > z.p5) & (z.p3 > z.p1) & ((z.p5 - z.p1).abs() <= tol) & ((z.p4 - z.p2).abs() <= tol)
           & (z[["p1", "p5"]].min(axis=1) > z[["p2", "p4"]].max(axis=1)) & (yuk >= V["cift_derinlik_atr"] * _atr(df)))
    lim = V["formasyon_bekleme"]; f = lambda s: s.where(kur).ffill(limit=lim)
    return _boyun(df, f(z.p2).notna(), f(z.p2) + f(e) * (_t(df) - f(z.i2)), f(yuk), f(e))


def ters_bas_omuz(df, n=None):
    """Ters baş-omuz (dip): bas_omuz'un aynası. sinyal = kapanışın boyun üstüne çıkması."""
    return _ayna_cikti(bas_omuz(_ayna(df), n))


def _fincan(df, W, k):
    """Fincan gövdesi, şimdiki bardan k+1 bar önce biten W barlık pencere; üç eşit dilim: sol kenar / taban / sağ kenar."""
    u = W // 3; s = k + 1
    sol = df.high.shift(s + 2 * u).rolling(u).max(); sag = df.high.shift(s).rolling(u).max()
    taban = df.low.shift(s + u).rolling(u).min(); der = sol - taban
    ok = ((taban <= df.low.shift(s).rolling(3 * u).min()) & (der >= V["fincan_derinlik_atr"] * _atr(df).shift(1))
          & (der <= V["fincan_max_derinlik"] * sol) & (sag >= sol - 0.25 * der) & (sag <= sol + 0.25 * der))
    return ok, sol, sag, taban, der


def fincan_kulp(df):
    """Kulplu fincan (O'Neil): fincan_n barlık U (dip orta üçte birde; derinlik >= fincan_derinlik_atr × ATR ve <= sol kenarın %50'si;
    sağ kenar sol kenarın ±%25 derinlik yakınında) + kulp_n barlık kulp (fincanın ÜST yarısında kalır, kenarı aşmaz).
    sinyal = kapanışın kulp tepesini (pivot) aşması; hedef = pivot + derinlik."""
    k = V["kulp_n"]; ok, sol, sag, taban, der = _fincan(df, V["fincan_n"], k)
    kh = df.high.shift(1).rolling(k).max(); kl = df.low.shift(1).rolling(k).min()
    kur = ok & (kl >= taban + 0.5 * der) & (kh <= np.maximum(sol, sag))
    return pd.DataFrame({"olusum": kur, "pivot": kh.where(kur), "sinyal": kur & (df.close > kh) & (df.close.shift(1) <= kh), "hedef": (kh + der).where(kur)})


def yuvarlak_dip(df):
    """Yuvarlak dip (çanak): kulpsuz fincan; ek olarak taban dilimi sığ (yüksekliği <= derinliğin %60'ı: V dip değil).
    sinyal = kapanışın sol kenarı aşması; hedef = kenar + derinlik."""
    W = V["fincan_n"]; u = W // 3; ok, sol, sag, taban, der = _fincan(df, W, 0)
    kur = ok & (df.high.shift(1 + u).rolling(u).max() - taban <= 0.6 * der)
    return pd.DataFrame({"olusum": kur, "pivot": sol.where(kur), "sinyal": kur & (df.close > sol) & (df.close.shift(1) <= sol), "hedef": (sol + der).where(kur)})


# ---------------------------------------------------------------- 9. uyumsuzluk
def divergence(df, osc="rsi", n=None):
    """Uyumsuzluk; yeni pivotun ONAYLANDIĞI barda işaretlenir (son iki pivot arası <= div_max_bar).
    boga: fiyat daha düşük dip, osilatör daha yüksek dip. ayi: fiyat daha yüksek tepe, osilatör daha düşük tepe.
    gizli_boga: fiyat daha yüksek dip, osilatör daha düşük dip. gizli_ayi: aynası. osc: 'rsi' | 'macd' | hazır Series."""
    n = n or V["pivot_n"]
    o = rsi(df.close, V["rsi_n"]) if isinstance(osc, str) and osc == "rsi" else macd(df.close, *V["macd"])[0] if isinstance(osc, str) else osc
    def f(d, o):
        p = pivot_dip(d, n); ev = p.dropna(); ov = o.shift(n).reindex(ev.index)
        pos = pd.Series(np.flatnonzero(p.notna().to_numpy()), index=ev.index); yakin = pos.diff() <= V["div_max_bar"]
        g = lambda x: x.reindex(d.index, fill_value=False).astype(bool)
        return g(yakin & (ev < ev.shift(1)) & (ov > ov.shift(1))), g(yakin & (ev > ev.shift(1)) & (ov < ov.shift(1)))
    b, gb = f(df, o); a, ga = f(_ayna(df), -o)
    return pd.DataFrame({"boga": b, "ayi": a, "gizli_boga": gb, "gizli_ayi": ga})


# ---------------------------------------------------------------- 10. harmonik / Elliott
def harmonik(df, n=None, tol=None):
    """Harmonik XABCD (Carney oranları, göreli tolerans tol). X..D = zigzag p5..p1; D'nin ONAYLANDIĞI barda işaretlenir.
    Değer +1 = boğa (D dip), -1 = ayı (D tepe). b=AB/XA, c=BC/AB, d=AD/XA:
      gartley b=.618 d=.786 | yarasa b=.382-.50 d=.886 | kelebek b=.786 d=1.27-1.618 | yengec b=.382-.618 d=1.618; hepsinde c=.382-.886
      abcd: C, AB'nin .382-.886'sı ve CD=AB."""
    z = zigzag(df, n); tol = tol or V["harmonik_tol"]
    xa = (z.p4 - z.p5).abs(); ab = (z.p3 - z.p4).abs(); bc = (z.p2 - z.p3).abs(); cd = (z.p1 - z.p2).abs()
    b = ab / xa; c = bc / ab; d = (z.p4 - z.p1).abs() / xa
    yk = lambda x, h: (x - h).abs() <= tol * h
    ar = lambda x, lo, hi: (x >= lo * (1 - tol)) & (x <= hi * (1 + tol))
    yeni = (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1)); yon = -z.yon.fillna(0); cok = ar(c, .382, .886)
    tip = {"gartley": yk(b, .618) & cok & yk(d, .786), "yarasa": ar(b, .382, .5) & cok & yk(d, .886),
           "kelebek": yk(b, .786) & cok & ar(d, 1.27, 1.618), "yengec": ar(b, .382, .618) & cok & yk(d, 1.618),
           "abcd": cok & yk(cd / ab, 1.0)}
    return pd.DataFrame({k: (v & yeni).astype(int) * yon for k, v in tip.items()}).astype(int)


def elliott(df, n=None):
    """Elliott (tek derece, yalnız üç değişmez kural). itki5 = +1: zigzag'ın son 6 noktası yukarı 5 dalga (0-1-2-3-4-5) ve
    (i) 2. dalga 1'in başlangıcını geçmez, (ii) 3. dalga en kısa değil ve 1'in ucunu aşar, (iii) 4. dalga 1'in alanına girmez,
    5 > 3 ucu; 5. dalga tepesi onaylandığı barda işaretlenir (düzeltme beklenir). -1 aynası.
    dalga3 = +1: 0-1-2 kurulmuş (2, 1'in %38.2-%78.6'sını geri almış) ve kapanış 1. dalga tepesini aşıyor. -1 aynası."""
    def f(d):
        z = zigzag(d, n); w1 = z.p5 - z.p6; w3 = z.p3 - z.p4; w5 = z.p1 - z.p2
        yeni = (z.i1 != z.i1.shift(1)) | (z.p1 != z.p1.shift(1))
        itki = ((z.yon == 1) & yeni & (z.p4 > z.p6) & (z.p3 > z.p5) & (z.p2 > z.p5) & (z.p1 > z.p3) & ~((w3 < w1) & (w3 < w5)))
        geri = (z.p2 - z.p1) / (z.p2 - z.p3); kur = (z.yon == -1) & (z.p1 > z.p3) & (geri >= 0.382) & (geri <= 0.786)
        return itki, kirilim(d, z.p2.where(kur).ffill(limit=V["formasyon_bekleme"]), 1)
    bi, b3 = f(df); ai, a3 = f(_ayna(df))
    return pd.DataFrame({"itki5": _yon(bi, ai), "dalga3": _yon(b3, a3)})


# ---------------------------------------------------------------- 11. hedef
def olculen_hedef(seviye, yukseklik, yon=1):
    """Ölçülen hareket hedefi: kırılım seviyesi + yon × formasyon yüksekliği (range/üçgen: yükseklik; bayrak: direk boyu;
    çift tepe/baş-omuz: tepe-boyun). AB=CD için seviye = C, yukseklik = |AB|."""
    return seviye + yon * yukseklik
