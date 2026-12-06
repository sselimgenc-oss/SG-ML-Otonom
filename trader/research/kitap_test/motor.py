"""Geri test motoru (tek pozisyon, long/short, kaldıraçsız, bileşik).

Strateji fonksiyonu f(df) -> dict:
  long_giris, short_giris : bool Series (bar KAPANIŞINDA bilinen sinyal) — en az biri zorunlu
  long_cikis, short_cikis : bool Series (ops.) — kartın çıkış kuralı
  stop_atr : float (ops., varsayılan 2.0) — kartın stopu ATR katıyla ifade edilebiliyorsa
  hedef_atr: float (ops.) — kartın hedefi ATR katıyla ifade edilebiliyorsa
  ters_sinyalde_cik: bool (ops., varsayılan True)
Emir: sinyal barından sonraki barın AÇILIŞINDA. Stop/hedef bar içi high/low ile; ikisi aynı barda ise stop önce (kötümser).
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from ortak import atr as _atr

MALIYET = {"BTC": 0.0007, "XAU": 0.0003, "SPX": 0.0003, "PETROL": 0.0003}


def _b(x, idx):
    if x is None: return np.zeros(len(idx), bool)
    return pd.Series(x, index=idx).fillna(False).astype(bool).to_numpy()


def kos(df: pd.DataFrame, s: dict, maliyet: float, bas, son, kayit=None, egri=None):
    """kayit: liste verilirse her işlem (giris_i, cikis_i, tip, yon, getiri) olarak eklenir; tip A=açılış, I=bar içi, K=dönem sonu kapanış.
    egri: liste verilirse dönemin bar bar sermaye eğrisi (kapanışta, son bar dönem sonu kapanışı dahil) eklenir."""
    idx = df.index
    lg, sg = _b(s.get("long_giris"), idx), _b(s.get("short_giris"), idx)
    lc, sc = _b(s.get("long_cikis"), idx), _b(s.get("short_cikis"), idx)
    k_stop = float(s.get("stop_atr", 2.0)); k_hedef = s.get("hedef_atr"); ters = s.get("ters_sinyalde_cik", True)
    a = _atr(df).to_numpy(); o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    i0 = int(np.searchsorted(idx, pd.Timestamp(bas, tz="UTC"))); i1 = int(np.searchsorted(idx, pd.Timestamp(son, tz="UTC")))
    pos = 0; giris = stop = hedef = 0.0; islemler = []; eq = 1.0; eqs = []
    gi = 0
    def kapat(fiyat, ci=0, tip="A"):
        nonlocal pos, eq
        r = (fiyat / giris - 1) * pos - 2 * maliyet   # giriş + çıkış maliyeti
        if kayit is not None: kayit.append((gi, ci, tip, pos, r))
        islemler.append(r); eq *= (1 + r); pos = 0
    for i in range(i0, i1):
        if i > i0:                                   # önceki barın sinyali -> bu barın açılışı
            j = i - 1
            if pos == 1 and (lc[j] or (ters and sg[j])): kapat(o[i], i)
            elif pos == -1 and (sc[j] or (ters and lg[j])): kapat(o[i], i)
            if pos == 0 and not np.isnan(a[j]) and (lg[j] != sg[j]):
                pos = 1 if lg[j] else -1; giris = o[i]; gi = i
                stop = giris - pos * k_stop * a[j]
                hedef = giris + pos * float(k_hedef) * a[j] if k_hedef else None
        if pos == 1:                                 # bar içi stop / hedef (aynı barda ikisi: stop)
            if l[i] <= stop: kapat(min(o[i], stop), i, "I")
            elif hedef is not None and h[i] >= hedef: kapat(max(o[i], hedef), i, "I")
        elif pos == -1:
            if h[i] >= stop: kapat(max(o[i], stop), i, "I")
            elif hedef is not None and l[i] <= hedef: kapat(min(o[i], hedef), i, "I")
        eqs.append(eq * ((1 + (c[i] / giris - 1) * pos) if pos else 1))
    acik = (pos, giris, stop) if pos else (0, np.nan, np.nan)   # paper için: dönem sonunda açık pozisyon
    if pos: kapat(c[i1 - 1], i1 - 1, "K")
    if egri is not None: egri.extend(eqs[:-1] + [eq] if eqs else [])
    t = np.array(islemler); eqa = np.array(eqs) if eqs else np.array([1.0])
    kaz = t[t > 0].sum(); kay = -t[t < 0].sum()
    return {"n": len(t), "kazanma": float((t > 0).mean()) if len(t) else np.nan,
            "pf": float(kaz / kay) if kay > 0 else (np.inf if kaz > 0 else np.nan),
            "getiri": float(eq - 1), "maks_dusus": float((eqa / np.maximum.accumulate(eqa) - 1).min()),
            "acik_yon": acik[0], "acik_giris": float(acik[1]), "acik_stop": float(acik[2])}
