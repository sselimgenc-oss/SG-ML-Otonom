"""Bar döngülü geri test motoru.

Kurallar:
- Sinyal i barının KAPANIŞINDA hesaplanır; emir i+1 barının AÇILIŞINDA işlenir.
- Tek pozisyon, long/short. Pozisyon büyüklüğü %100 (kaldıraçsız), işlemler bileşik.
- Stop: giriş fiyatı ∓ 2*ATR(14) (ATR sinyal barındaki değer). Stop, sonraki barların
  düşük/yüksek değeriyle kontrol edilir; açılış stopun ötesindeyse açılıştan dolar.
- Maliyet taraf başına c: kripto 0,0007 (%0,05 komisyon + %0,02 kayma), diğerleri 0,0003.
- Dönem sonunda açık pozisyon son kapanıştan (maliyetle) kapatılır.
- Mark-to-market sermaye eğrisi her barın kapanışında hesaplanır (maks. düşüş bundan).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from strateji import Sinyal


@dataclass
class Sonuc:
    n: int
    win: float
    pf: float
    ret: float        # toplam getiri (realize, bileşik)
    mdd: float        # maks. düşüş (MTM eşdeğer)
    trades: list
    acik_yon: int = 0               # paper için: dönem sonunda açık pozisyon yönü
    acik_giris: float = float("nan")  # açık pozisyonun ham giriş fiyatı
    acik_stop: float = float("nan")


def _mdd(eq: np.ndarray) -> float:
    if len(eq) == 0:
        return 0.0
    peak = np.maximum.accumulate(eq)
    return float(np.min(eq / peak - 1.0))


def simulate(o, h, l, c, sig: Sinyal, cost: float, i0: int, i1: int, kayit=None, egri=None) -> Sonuc:
    """[i0, i1) dilimi üzerinde simülasyon. Arrayler numpy float dizileridir.

    kayit: liste verilirse her işlem (giris_i, cikis_i, tip, yon, getiri) olarak eklenir;
    tip A=açılış, I=bar içi stop, K=dönem sonu kapanış.
    egri: liste verilirse dönemin bar bar (kapanışta) sermaye eğrisi eklenir.
    """
    atr = sig.atr.to_numpy(dtype=float)
    ev_up = sig.ev_up.to_numpy(bool)
    ev_dn = sig.ev_dn.to_numpy(bool)
    al = sig.allow_long.to_numpy(bool)
    as_ = sig.allow_short.to_numpy(bool)
    tux = sig.trail_up_exit.to_numpy(bool)
    tdx = sig.trail_dn_exit.to_numpy(bool)
    mode = sig.mode
    eq_filter = sig.eq_filter

    pos = 0
    entry_eff = 0.0
    entry_raw = float("nan")
    stop = 0.0
    pending = None          # i barında hesaplanan, i+1 açılışta uygulanacak hedef pozisyon
    eq_real = 1.0
    trades: list[float] = []
    mtm = []                # i0..i1-1 için MTM eşdeğer
    eq_hist: list[float] = []

    entry_i = 0

    def close_pos(fill_raw: float, side: int, ci: int = 0, tip: str = "A") -> None:
        nonlocal pos, eq_real
        exit_eff = fill_raw * (1 - cost) if side == 1 else fill_raw * (1 + cost)
        ret = exit_eff / entry_eff - 1 if side == 1 else entry_eff / exit_eff - 1
        if kayit is not None:
            kayit.append((entry_i, ci, tip, side, ret))
        trades.append(ret)
        eq_real *= (1 + ret)
        pos = 0

    for i in range(i0, i1):
        # 1) bekleyen emri açılışta uygula
        if pending is not None and pending != pos:
            if pos != 0:
                close_pos(o[i], pos, i, "A")
            if pending != 0:
                pos = pending
                entry_i = i
                entry_eff = o[i] * (1 + cost) if pos == 1 else o[i] * (1 - cost)
                entry_raw = o[i]
                a = atr[i - 1]
                stop = o[i] - 2 * a if pos == 1 else o[i] + 2 * a
        pending = None

        # 2) stop kontrolü (bar içi)
        if pos == 1 and l[i] <= stop:
            close_pos(min(o[i], stop), 1, i, "I")
        elif pos == -1 and h[i] >= stop:
            close_pos(max(o[i], stop), -1, i, "I")

        # 3) MTM kapanış
        if pos == 1:
            u = c[i] * (1 - cost) / entry_eff - 1
        elif pos == -1:
            u = entry_eff / (c[i] * (1 + cost)) - 1
        else:
            u = 0.0
        eq_now = eq_real * (1 + u)
        mtm.append(eq_now)
        eq_hist.append(eq_now)

        # 4) i+1 için hedef pozisyon (yalnız i+1 dilimde ise anlamlı)
        if i + 1 >= i1:
            continue
        up, dn = ev_up[i], ev_dn[i]
        ok_l, ok_s = al[i], as_[i]
        if eq_filter:
            if len(eq_hist) >= 10:
                m10 = np.mean(eq_hist[-10:])
                # pozisyon yokken sermaye eğrisi düz kalır (=ortalaması): >= ile aktif sayılır
                ok = eq_now >= m10
            else:
                ok = False
            ok_l = bool(ok_l and ok)  # sermaye eğrisi filtresi her iki yönü de kapatabilir
            ok_s = bool(ok_s and ok)
        if mode == "flip":
            if up:
                d = 1 if ok_l else 0
            elif dn:
                d = -1 if ok_s else 0
            else:
                d = pos
        elif mode == "flat":
            if pos == 0:
                d = 1 if (up and ok_l) else (-1 if (dn and ok_s) else 0)
            elif pos == 1:
                d = 0 if dn else 1
            else:
                d = 0 if up else -1
        elif mode == "trail":
            if pos == 0:
                d = 1 if (up and ok_l) else (-1 if (dn and ok_s) else 0)
            elif pos == 1:
                d = 0 if tux[i] else 1
            else:
                d = 0 if tdx[i] else -1
        else:
            raise ValueError(mode)
        if d != pos:
            pending = d

    acik = (pos, entry_raw, stop) if pos != 0 else (0, float("nan"), float("nan"))
    # dönem sonu: açık pozisyonu son kapanıştan kapat
    if pos != 0:
        last = i1 - 1
        close_pos(c[last], pos, last, "K")
        if mtm:
            mtm[-1] = eq_real

    if egri is not None:
        egri.extend(mtm)
    eq_arr = np.array(mtm) if mtm else np.array([1.0])
    tr = np.array(trades) if trades else np.array([])
    n = len(tr)
    win = float(np.mean(tr > 0)) if n else float("nan")
    gains = tr[tr > 0].sum(); losses = -tr[tr < 0].sum()
    pf = float(gains / losses) if losses > 0 else (float("inf") if gains > 0 else float("nan"))
    return Sonuc(n=n, win=win, pf=pf, ret=eq_real - 1.0, mdd=_mdd(eq_arr), trades=trades,
                 acik_yon=acik[0], acik_giris=float(acik[1]), acik_stop=float(acik[2]))


def buy_hold(o, c, cost: float, i0: int, i1: int) -> tuple[float, float]:
    """Al-ve-tut: i0 açılışında al, i1-1 kapanışında sat (aynı maliyet modeli)."""
    entry = o[i0] * (1 + cost)
    exit_ = c[i1 - 1] * (1 - cost)
    ret = exit_ / entry - 1
    curve = c[i0:i1] / c[i0]
    return float(ret), _mdd(curve)
