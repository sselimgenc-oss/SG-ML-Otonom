"""B1: seviye kirilimi + yeniden test (Ek-K K-2; PA-SDR-01/02, PA-KIR-01, PA-KIR-02 (a), PA-STP-01, PA-HDF-01).

Kirilim bari i0 (long): L = max h[i0-N .. i0-1]; c[i0] > L + 0,2 ATR, onceki bar kirilim degil, govde >= 0,5, seviyenin
yasi >= 3 bar (L'yi veren en son azami i0-3'ten eski), [i0-N, i0-1] icinde >= 2 ayrik dokunma kosusu.
Retest (t, i0 < t <= i0+10): (i0, t]'de dokunma, hepsi c >= L, t'de yukari kapanis (c > o, c > L); kirilim basina tek sinyal.
Stop = min(l(i0, t]) - stop_buffer_atr ATR; hedef = c + 2R (rr = 2,0); cikis: hedef + zaman durdurma (EXIT_MODE target).

30.11 sahip karari: B1-BOLGE, B1 icine katildi (alt tur "BOLGE"; mantik `_bolge_t`, tetik/stop/hedef/cikis AYNEN). BOLGE: seviye yerine bolge
[L - 1 ATR[i0], L]; retest (i0 < t <= i0+10): (i0, t]'de kapanis bolge dibinin altinda degil, ters kirilim yok, l <= L + 0,25 ATR dokunma var,
t'de c > o ve c > bolge dibi; kirilim basina ILK gecerli retest tek sinyal. Stop = min(l(i0, t]) (tampon yok); hedef 2R; cikis ayni (hedef + 48 mum).
Ayni mumda B1'in kendi sinyali varsa o kazanir (alt:B1); yoksa BOLGE sinyali B1 kimligiyle cikar (alt:BOLGE)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import ArmInput
from . import _pa as P

SETUP = "B1"
TIMEFRAMES = ("1h", "4h", "1d")
CORE = False
EXIT_MODE = "target"
PRIORITY = 40
# defter anahtari -> tasiyici sutun; level -> ema_value (fiyat), retest_depth_atr -> wick_ratio, bars_since_brk -> pullback_ema
FEATURES = {"level": "ema_value", "brk_dist_atr": "edge_dist_atr", "retest_depth_atr": "wick_ratio",
            "body_ratio": "body_ratio", "bars_since_brk": "pullback_ema", "rr": "rr"}

LOOKBACK = {"15m": 70, "1h": 70, "4h": 70, "1d": 45}
N_LVL = {"15m": 40, "1h": 40, "4h": 40, "1d": 20}
BRK_ATR = 0.2
BODY_MIN = 0.5
TOUCH_ATR = 0.25
MIN_TOUCH = 2
LVL_AGE_MIN = 3
RETEST_W = 10
RETEST_ATR = 0.25
TARGET_R = 2.0
SDA_MIN = 0.5
SDA_MAX = 2.5
ALLOWED = {"long": ("trend_up", "range", "unclear"), "short": ("trend_down", "range", "unclear")}


def _breaks(p: P.Prep, side: str, tf: str):
    """Yon icin kirilim barlari (bool) ve seviye L (i0'da). Aynali koordinat."""
    o, h, l, c = P.mirror(p, side)
    n = len(c)
    atr = p.atr
    N = N_LVL[tf]
    rh = pd.Series(h).rolling(N).max().to_numpy(dtype=float)           # RH(k) = max h[k-N+1 .. k]
    brk = np.zeros(n, dtype=bool)
    lvl = np.full(n, np.nan)
    for i0 in range(N + 1, n):
        if not (p.ok[i0] and p.ok[i0 - 1]):
            continue
        L = rh[i0 - 1]
        if not (np.isfinite(L) and np.isfinite(rh[i0 - 2])):
            continue
        a = atr[i0]
        if not (c[i0] > L + BRK_ATR * a):
            continue
        if not (c[i0 - 1] <= rh[i0 - 2] + BRK_ATR * atr[i0 - 1]):
            continue
        if not (abs(c[i0] - o[i0]) / (h[i0] - l[i0]) >= BODY_MIN and c[i0] > o[i0]):
            continue
        win = h[i0 - N:i0]                                              # [i0-N, i0-1]
        last = i0 - N + (N - 1 - int(np.argmax(win[::-1])))              # L'yi veren en son azami
        if last > i0 - LVL_AGE_MIN:
            continue
        touch = win >= L - TOUCH_ATR * a
        runs = int(touch[0]) + int(np.count_nonzero(touch[1:] & ~touch[:-1]))
        if runs < MIN_TOUCH:
            continue
        brk[i0] = True
        lvl[i0] = L
    return brk, lvl


def _scan(p: P.Prep, side: str, tf: str, brk: np.ndarray, lvl: np.ndarray, brk_opp: np.ndarray,
          buffer_atr: float, rr_min: float):
    """Yon icin retest adaylari: (aday maskesi, t -> ayrinti). Kirilim basina tek sinyal; ters kirilim/seviye kapanisi oldurur."""
    o, h, l, c = P.mirror(p, side)
    n = len(c)
    atr = p.atr
    reg = np.isin(p.regime, ALLOWED[side])
    mask = np.zeros(n, dtype=bool)
    info: dict[int, dict] = {}
    last = -1
    fired = -1
    for t in range(n):
        if t >= 1 and brk[t - 1]:
            last = t - 1
        if last < 0 or t - last > RETEST_W:
            continue
        i0 = last
        if fired == i0 or not (p.ok[t] and reg[t]):
            continue
        L = lvl[i0]
        seg = slice(i0 + 1, t + 1)
        if np.any(c[seg] < L) or np.any(brk_opp[seg]):                  # seviye kapandi / ters kirilim
            continue
        if not np.any(l[seg] <= L + RETEST_ATR * atr[seg]):
            continue
        if not (c[t] > o[t] and c[t] > L):
            continue
        lo_min = float(np.min(l[seg]))
        stop = lo_min - buffer_atr * atr[t]
        sda = (c[t] - stop) / atr[t]
        rr = TARGET_R
        skip = None
        if not (SDA_MIN <= sda <= SDA_MAX):
            skip = "stop_width"
        elif rr < rr_min:
            skip = "rr_below_min"
        target = c[t] + TARGET_R * (c[t] - stop)
        mask[t] = True
        info[t] = dict(stop=stop, target=target, sda=sda, rr=rr, close=c[t], body=abs(c[t] - o[t]) / (h[t] - l[t]),
                       level=L, brk_dist=(c[i0] - L) / atr[i0], retest=(lo_min - L) / atr[t], bars=t - i0,
                       regime=p.regime[t], skip=skip)
        if skip is None:
            fired = i0
    return mask, info


BOLGE_ATR = 1.0


def _bolge_t(p: P.Prep, side: str, brk: np.ndarray, lvl: np.ndarray, brk_o: np.ndarray, t: int, tf: str):
    """Alt tur BOLGE: `t` mumunda (yon aynali koordinat) ilk gecerli bolge retesti varsa dict(stop, L, yas), yoksa None. Yalniz <= t okunur."""
    if t + 1 < LOOKBACK[tf]:
        return None
    lo = max(0, t - RETEST_W)
    idx = np.flatnonzero(brk[lo:t])
    if idx.size == 0:
        return None
    o, h, l, c = P.mirror(p, side)
    atr = p.atr
    i0 = lo + int(idx[-1])
    L = float(lvl[i0])
    zd = L - BOLGE_ATR * float(atr[i0])
    for tt in range(i0 + 1, t + 1):
        seg = slice(i0 + 1, tt + 1)
        if np.any(c[seg] < zd) or np.any(brk_o[seg]):
            return None
        if not (p.ok[tt] and p.regime[tt] in ALLOWED[side]):
            continue
        if not np.any(l[seg] <= L + RETEST_ATR * atr[seg]):
            continue
        if not (c[tt] > o[tt] and c[tt] > zd):
            continue
        if tt != t:
            return None                      # ilk gecerli retest daha once; kirilim basina tek sinyal
        return dict(stop=float(l[seg].min()), L=L, yas=t - i0)
    return None


def compute(inp: ArmInput):
    tf = inp.tf
    p = P.prepare(inp)
    tab = P.Table(p.core)
    if len(p.c) < LOOKBACK[tf]:                       # isinma: aday yok, hata yok
        return tab.frame()
    brk_l, lvl_l = _breaks(p, "long", tf)
    brk_s, lvl_s = _breaks(p, "short", tf)
    buf = float(inp.params.stop_buffer_atr)
    rr_min = float(inp.params.rr_min)
    mask_l, info_l = _scan(p, "long", tf, brk_l, lvl_l, brk_s, buf, rr_min)
    mask_s, info_s = _scan(p, "short", tf, brk_s, lvl_s, brk_l, buf, rr_min)
    for t in np.flatnonzero(mask_l | mask_s):
        t = int(t)
        if mask_l[t] and mask_s[t]:
            tab.both(t, SETUP)
            continue
        side, info = ("long", info_l) if mask_l[t] else ("short", info_s)
        d = info[t]
        s = P.SIGN[side]
        tab.put(t, setup=SETUP, side=side, skip=d["skip"], labels=[d["regime"], "retest", "close_up", "alt:B1"],
                entry=s * d["close"], stop=s * d["stop"], target=s * d["target"], rr=d["rr"], sda=d["sda"],
                ema=s * d["level"], body=d["body"], wick=d["retest"], edge=d["brk_dist"], pb=d["bars"])
    # ---- alt tur BOLGE (B1'in kendi adayi olmayan mumlarda)
    for t in range(len(p.c)):
        if tab.setup[t] is not None or tab.reasons[t] or not p.ok[t]:
            continue
        bul = {}
        for side, brk, lvl, brk_o in (("long", brk_l, lvl_l, brk_s), ("short", brk_s, lvl_s, brk_l)):
            r = _bolge_t(p, side, brk, lvl, brk_o, t, tf)
            if r is not None:
                bul[side] = r
        if not bul:
            continue
        if len(bul) == 2:
            tab.both(t, SETUP)
            continue
        side, r = next(iter(bul.items()))
        o, h, l, c = P.mirror(p, side)
        s = P.SIGN[side]
        entry, stop = float(c[t]), r["stop"]
        risk = entry - stop
        skip = None if risk > 0 else "stop_width"
        rng = float(h[t] - l[t])
        tab.put(t, setup=SETUP, side=side, skip=skip, labels=["bolge", "alt:BOLGE"], entry=s * entry, stop=s * stop,
                target=s * (entry + TARGET_R * risk), rr=TARGET_R if risk > 0 else np.nan, sda=risk / float(p.atr[t]),
                ema=s * r["L"], body=abs(float(c[t] - o[t])) / rng, wick=float(min(o[t], c[t]) - l[t]) / rng,
                edge=risk / float(p.atr[t]), pb=r["yas"])
    return tab.frame()
