"""Olay-bazlı simülasyon: 15m barlarda, tek pozisyon, R muhasebesi."""
import numpy as np
import pandas as pd

from .costs import FundSeries, net_r_detail
from .risk import size_scale

NS15 = 15 * 60 * 10**9
TFBARS = {"15m": 1, "1h": 4}


def to_ns(x) -> np.ndarray:
    return pd.DatetimeIndex(x).astype("datetime64[ns]").asi8


def fund_dict(fund: pd.DataFrame) -> dict:
    return FundSeries(zip(to_ns(fund.index.round("min")).tolist(), fund["rate"].tolist()))


class Market:
    def __init__(self, df15: pd.DataFrame, fund: pd.DataFrame):
        self.t = to_ns(df15.index)
        self.o, self.h, self.l, self.c = (df15[k].to_numpy(float) for k in ("open", "high", "low", "close"))
        self.fund = fund_dict(fund)


def plan_trade(cfg, tf, side, entry, atr, stop, stop_mult, floor=0.0, hold_bars=None, target_r=None):
    """Giriş fiyatı belli olunca (stop, risk, hedef, tutma-bar-sayısı[15m]) ya da None. Backtest ve paper ORTAK."""
    if stop_mult == stop_mult:  # breakout: stop girişe göre
        stop = entry - side * stop_mult * atr
    risk = side * (entry - stop)
    if risk <= 0:
        return None
    v2, v3 = cfg.get("v2") or cfg.get("v4"), cfg.get("v3")  # v4: yalnız max_cost_r + hold_hours (taban 0)
    hours = None
    if v2:  # stop mesafesi tabanı + gidiş-dönüş maliyet filtresi (taban maliyetlerle; stres çarpanından bağımsız)
        risk = max(risk, floor)
        c = cfg["costs"]
        if v3:  # PLAN §10: stop >= stop-çıkışlı gidiş-dönüş maliyet% / max_cost_r; filtre yok; zaman çıkışı kare ölçekli
            v2_risk = risk
            rt = 2 * c["taker"] + c["slip"] + c["slip_stop"]  # costs.net_r'nin stop çıkışında aldığı: fee giriş+çıkış, slip giriş, slip_stop çıkış
            risk = max(v2_risk, rt * entry / v3["max_cost_r"])
            hours = min(v2["hold_hours"] * (risk / v2_risk) ** 2, v3["hold_cap_hours"])
        stop = entry - side * risk
        if not v3 and (2 * c["taker"] + 2 * c["slip"]) * entry / risk > v2["max_cost_r"]:
            return None
    tgt = entry + side * (target_r or cfg["trade"]["target_r"]) * risk
    n = (round((hours or v2["hold_hours"]) * 4)) if v2 else (hold_bars or cfg["trade"]["time_exit_bars"]) * TFBARS[tf]
    return stop, risk, tgt, n


def check_exit(side, stop, tgt, o, h, l):
    """Tek barda çıkış: stop önce (gap'te open'dan dolum), sonra hedef. (fiyat, tür) ya da None. Backtest ve paper ORTAK."""
    if (l <= stop) if side == 1 else (h >= stop):
        return (min(stop, o) if side == 1 else max(stop, o)), "stop"
    if (h >= tgt) if side == 1 else (l <= tgt):
        return tgt, "target"
    return None


def simulate(cfg: dict, mk: Market, ctime: int, tf: str, side: int, atr: float, stop: float, stop_mult: float, floor: float = 0.0,
             hold_bars: int | None = None, target_r: float | None = None, cost_mult: float = 1.0):
    """Sinyal kapanışı `ctime`'da; giriş = o anki 15m barın open'ı. None = geçersiz/veri sonu."""
    j = int(np.searchsorted(mk.t, ctime))
    if j >= len(mk.t) or mk.t[j] != ctime:
        return None
    entry = mk.o[j]
    pl = plan_trade(cfg, tf, side, entry, atr, stop, stop_mult, floor, hold_bars, target_r)
    if pl is None:
        return None
    stop, risk, tgt, n = pl
    if j + n > len(mk.t):
        return None
    end = j + n - 1
    hi, lo = mk.h[j:end + 1], mk.l[j:end + 1]
    s_hit = (lo <= stop) if side == 1 else (hi >= stop)
    t_hit = (hi >= tgt) if side == 1 else (lo <= tgt)
    hit = s_hit | t_hit
    if hit.any():
        k = int(hit.argmax())
        px, kind = check_exit(side, stop, tgt, mk.o[j + k], mk.h[j + k], mk.l[j + k])
        e = j + k
    else:
        e, px, kind = end, mk.c[end], "time"
    t_out = int(mk.t[e]) + NS15
    r, r0, fin = net_r_detail(cfg, side, entry, px, risk, kind, int(mk.t[j]), t_out, mk.fund, cost_mult)
    sc = size_scale(cfg, entry, stop)
    return {"entry_t": int(mk.t[j]), "exit_t": t_out, "side": side, "entry": entry, "stop": stop, "exit": px,
            "kind": kind, "risk": risk, "scale": sc, "r": r * sc,
            "r_ex_funding": r0 * sc, "funding_final": fin}


def run(cfg: dict, mk: Market, cands: pd.DataFrame, cost_mult: float = 1.0, **kw) -> pd.DataFrame:
    """Aday sinyalleri (ctime, prio sıralı) tek-pozisyon kuralıyla işlemlere çevirir."""
    free, out = 0, []
    ct = to_ns(cands["ctime"])
    for i, (tf, side, a, st, sm, fl) in enumerate(zip(cands["tf"], cands["side"], cands["atr"], cands["stop"],
                                                     cands["stop_mult"], cands["floor"])):
        if ct[i] < free:
            continue
        tr = simulate(cfg, mk, int(ct[i]), tf, int(side), a, st, sm, fl, cost_mult=cost_mult, **kw)
        if tr is None:
            continue
        tr.update(tf=tf, setup=cands["setup"].iat[i], cand=i)
        out.append(tr)
        free = tr["exit_t"]
    df = pd.DataFrame(out)
    if len(df):
        df["time"] = pd.to_datetime(df["entry_t"])
    return df
