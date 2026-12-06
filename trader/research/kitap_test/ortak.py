"""Ortak göstergeler ve VARSAYILANLAR. Strateji modülleri yalnız bunları kullanır.

Kural: kartta yazan değer kullanılır; kartta yoksa YALNIZ aşağıdaki VARSAYILAN değer kullanılır.
Her fonksiyon yalnız geçmiş/şimdiki barı kullanır (shift ile geçmişe bakılır, ileriye bakmak yasak).
"""
from __future__ import annotations
import numpy as np
import pandas as pd

VARSAYILAN = {
    "ma_kisa": 20, "ma_uzun": 50, "ma_cok_uzun": 200,
    "rsi_n": 14, "rsi_alt": 30, "rsi_ust": 70,
    "sto_k": 14, "sto_d": 3, "sto_alt": 20, "sto_ust": 80,
    "bb_n": 20, "bb_k": 2.0,
    "atr_n": 14, "atr_kat": 2.0,
    "adx_n": 14, "adx_esik": 25,
    "cci_n": 20, "cci_esik": 100,
    "macd": (12, 26, 9),
    "kanal_n": 20,          # Donchian / N bar en yüksek-en düşük / kırılım bakış penceresi
    "hacim_n": 20, "hacim_kat": 1.5,
    "pivot_n": 5,           # yerel tepe/dip: iki yanda 5 bar (onay pivot_n bar gecikmeli)
    "mom_n": 20, "n_bar": 20, "yuzde_esik": 0.01,
    "wr_n": 14, "roc_n": 10, "keltner_n": 20, "keltner_k": 2.0,
}
V = VARSAYILAN


def ema(s, n): return s.ewm(span=n, adjust=False).mean()
def sma(s, n): return s.rolling(n).mean()
def wma(s, n):
    w = np.arange(1, n + 1, dtype=float)
    return s.rolling(n).apply(lambda x: np.dot(x, w) / w.sum(), raw=True)
def hma(s, n): return wma(2 * wma(s, max(1, n // 2)) - wma(s, n), max(1, int(round(n ** 0.5))))
def smma(s, n): return s.ewm(alpha=1 / n, adjust=False).mean()

def rsi(c, n=14):
    d = c.diff(); up = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))

def true_range(df):
    pc = df.close.shift(1)
    return pd.concat([df.high - df.low, (df.high - pc).abs(), (df.low - pc).abs()], axis=1).max(axis=1)
def atr(df, n=14): return true_range(df).ewm(alpha=1/n, adjust=False).mean()

def macd(c, f=12, s=26, g=9):
    m = ema(c, f) - ema(c, s); sig = ema(m, g); return m, sig, m - sig

def bollinger(c, n=20, k=2.0):
    m = sma(c, n); sd = c.rolling(n).std(); return m - k*sd, m, m + k*sd

def stoch(df, k=14, d=3):
    ll = df.low.rolling(k).min(); hh = df.high.rolling(k).max()
    kk = 100 * (df.close - ll) / (hh - ll).replace(0, np.nan); return kk, kk.rolling(d).mean()

def adx(df, n=14):
    up = df.high.diff(); dn = -df.low.diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    tr = true_range(df).ewm(alpha=1/n, adjust=False).mean()
    pdi = 100 * pdm.ewm(alpha=1/n, adjust=False).mean() / tr; mdi = 100 * mdm.ewm(alpha=1/n, adjust=False).mean() / tr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return dx.ewm(alpha=1/n, adjust=False).mean(), pdi, mdi

def cci(df, n=20):
    tp = (df.high + df.low + df.close) / 3; m = tp.rolling(n).mean()
    md = tp.rolling(n).apply(lambda x: np.mean(np.abs(x - x.mean())), raw=True)
    return (tp - m) / (0.015 * md)

def williams_r(df, n=14):
    hh = df.high.rolling(n).max(); ll = df.low.rolling(n).min(); return -100 * (hh - df.close) / (hh - ll).replace(0, np.nan)

def donchian(df, n=20):
    """Önceki n barın (bu bar HARİÇ) en yüksek/en düşüğü: kırılım = close > ust."""
    return df.high.shift(1).rolling(n).max(), df.low.shift(1).rolling(n).min()

def vwap_roll(df, n=20):
    tp = (df.high + df.low + df.close) / 3; return (tp * df.volume).rolling(n).sum() / df.volume.rolling(n).sum()

def obv(df): return (np.sign(df.close.diff()).fillna(0) * df.volume).cumsum()

def pivot_tepe(df, n=5):
    """Onaylı yerel tepe: (t-n) barı iki yanındaki n bardan yüksekse, t anında (n bar SONRA) bilinir. Değer: tepe fiyatı, yoksa NaN."""
    h = df.high; w = h.rolling(2*n+1).max(); is_p = (h.shift(n) == w)
    return h.shift(n).where(is_p)
def pivot_dip(df, n=5):
    l = df.low; w = l.rolling(2*n+1).min(); is_p = (l.shift(n) == w)
    return l.shift(n).where(is_p)

def yukari_kesti(a, b):
    b = b if isinstance(b, pd.Series) else pd.Series(b, index=a.index)
    return (a > b) & (a.shift(1) <= b.shift(1))
def asagi_kesti(a, b):
    b = b if isinstance(b, pd.Series) else pd.Series(b, index=a.index)
    return (a < b) & (a.shift(1) >= b.shift(1))

# --- mum formasyonları (kesin tanımlı) ---
def govde(df): return (df.close - df.open).abs()
def boga_yutan(df): return (df.close > df.open) & (df.close.shift(1) < df.open.shift(1)) & (df.close >= df.open.shift(1)) & (df.open <= df.close.shift(1))
def ayi_yutan(df): return (df.close < df.open) & (df.close.shift(1) > df.open.shift(1)) & (df.close <= df.open.shift(1)) & (df.open >= df.close.shift(1))
def cekic(df, oran=2.0):
    alt = df[["open","close"]].min(axis=1) - df.low; ust = df.high - df[["open","close"]].max(axis=1); g = govde(df)
    return (alt >= oran * g) & (ust <= g) & (g > 0)
def kayan_yildiz(df, oran=2.0):
    alt = df[["open","close"]].min(axis=1) - df.low; ust = df.high - df[["open","close"]].max(axis=1); g = govde(df)
    return (ust >= oran * g) & (alt <= g) & (g > 0)
def ic_mum(df): return (df.high < df.high.shift(1)) & (df.low > df.low.shift(1))
def doji(df, oran=0.1): return govde(df) <= oran * (df.high - df.low)
def nr(df, n=7):
    r = df.high - df.low; return r == r.rolling(n).min()
