"""katalog: Birikim/sıkışma sonrası trend yönlü kırılım (MBEE, ön-kırılma) s.10b-K20,K22 s.2074–2182; 10c-K5,K6 s.2424–2449,2770–2828,2976–2987; 02a-K15 s.1265–1284. — Trend icinde birikim (dar aralik) sonrasi trend yonlu kirilim: birikim tepesi ustune buy-stop, stop birikim dibi - 1 ATR, MA20 birikim dibine yakin olmali, cikis 3 ATR iz suren stop.
Fable ekleri: birikim tanimi: M = 10 bar, toplam aralik <= 3*ATR14
giris varyanti: birikim tepesi ustune buy-stop (kitap); on-kirilma/ret mumu varyanti kodlanmadi
trend yonu: SMA20'nin 10 barlik egimi
short aynasi: MA20 ile birikim tepesi yakinligi
tik: tik = sembolun Binance tickSize degeri
ATR periyodu: ATR14 (Wilder)"""
from ..ortak import *
import numpy as np, pandas as pd

def _b(x):
    return pd.Series(x).fillna(False).astype(bool).values
def _tik(df):
    m = float(df.c.iloc[:100].abs().median())
    return 0.1 if m > 10000 else 0.01 if m > 1 else 0.0001 if m > 0.1 else 0.00001
def _ayna(df):
    return pd.DataFrame({"o": -df.o, "h": -df.l, "l": -df.h, "c": -df.c, "v": df.v}, index=df.index)
def _swings(df, n):
    """Onayli swing tepe/dip (kati fraktal). (sh, kh, sl, kl): swing indeksleri ve her t icin t'de onayli sayi."""
    h, l = df.h, df.l
    ph = h.shift(1).rolling(n).max(); nh = h.rolling(n).max().shift(-n)
    pl = l.shift(1).rolling(n).min(); nl = l.rolling(n).min().shift(-n)
    sh = np.flatnonzero(((h > ph) & (h > nh)).values); sl = np.flatnonzero(((l < pl) & (l < nl)).values)
    t = np.arange(len(df))
    return sh, np.searchsorted(sh + n, t, "right"), sl, np.searchsorted(sl + n, t, "right")
def _son(sw, k, j):
    i = k - j
    if len(sw) == 0: return np.full(len(k), -1)
    return np.where(i >= 0, sw[np.clip(i, 0, len(sw) - 1)], -1)
def _al(x, idx):
    x = np.asarray(x, float); return np.where(idx >= 0, x[np.clip(idx, 0, None)], np.nan)
def _dogru(xa, xb, ya, yb, xq):
    with np.errstate(all="ignore"):
        return np.where((xa >= 0) & (xb > xa), ya + (yb - ya) / (xb - xa) * (xq - xa), np.nan)
def _cizgi(df, sw, k, hi):
    """Son iki onayli swingten gecen dogru. Dondurur (a, b, ya, yb)."""
    v = df.h.values if hi else df.l.values
    a = _son(sw, k, 2); b = _son(sw, k, 1)
    return a, b, _al(v, a), _al(v, b)
def _yaz(s, a, b):
    """a: long sozlugu, b: short sozlugu (short, ayna uzerinden hesaplandiysa fiyatlar negatiflenir)."""
    if a is not None:
        s["long"] = _b(a["sig"])
        for k_s, k_a in (("seviye_long", "sev"), ("stop_long", "stop"), ("hedef_long", "hed")):
            if a.get(k_a) is not None: s[k_s] = a[k_a]
        if a.get("cik") is not None: s["cik_long"] = _b(a["cik"])
    if b is not None:
        s["short"] = _b(b["sig"])
        for k_s, k_a in (("seviye_short", "sev"), ("stop_short", "stop"), ("hedef_short", "hed")):
            if b.get(k_a) is not None: s[k_s] = -np.asarray(b[k_a], float)
        if b.get("cik") is not None: s["cik_short"] = _b(b["cik"])
    return s
META = {'kod': 'PA_PA-TRD-04', 'kural_no': 'PA-TRD-04', 'yon': 'both', 'giris_tipi': 'stop', 'gecerlilik': 1, 'stil': 'pullback', 'max_birim': 1}
def _uzun(df, tik):
    N = len(df); h = df.h.values; l = df.l.values; a = atr(df, 14).values
    BH = df.h.rolling(10).max().values; BL = df.l.rolling(10).min().values
    sm = sma(df.c, 20).values; sm10 = np.r_[np.full(10, np.nan), sm[:-10]]
    with np.errstate(invalid="ignore"):
        sig = ((BH - BL) <= 3 * a) & (sm > sm10) & (np.abs(sm - BL) <= 0.5 * a)
    sev = BH + tik; stop = BL - a
    # 3*ATR iz suren stop simulasyonu (motor yalniz sabit baslangic stopunu bilir): temas olan barin kapanisinda cik
    cik = np.zeros(N, bool); pos = False
    for t in range(1, N):
        if not pos:
            if sig[t - 1] and h[t] >= sev[t - 1]:
                stp = stop[t - 1]; hm = h[t]
                if l[t] <= stp: continue
                if l[t] <= hm - 3 * a[t]: cik[t] = True; continue
                pos = True
        else:
            hm = max(hm, h[t])
            if l[t] <= stp: pos = False; continue
            if l[t] <= hm - 3 * a[t]: cik[t] = True; pos = False
    return dict(sig=sig, sev=sev, stop=stop, hed=None, cik=cik)
def sinyal(df):
    s = bos_sinyal(df); tik = _tik(df)
    return _yaz(s, _uzun(df, tik), _uzun(_ayna(df), tik))
