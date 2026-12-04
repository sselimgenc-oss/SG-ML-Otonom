"""HTF trend + pullback/breakout -> aday sinyaller. Yalnız kapanmış barlar kullanılır."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .bars import align_htf, resample
from .indicators import atr, donchian, ema


@dataclass
class Signal:
    ctime: pd.Timestamp   # sinyal barı kapanış zamanı = giriş zamanı (sonraki bar open)
    tf: str
    setup: str            # pullback | breakout
    side: int             # +1 long, -1 short
    atr: float
    stop: float           # pullback: mutlak stop; breakout: NaN (girişte entry -/+ stop_mult*atr)
    stop_mult: float


def build_frames(cfg: dict, df15: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """tf -> göstergeli çerçeve. 4h trend ve (15m için) 1h EMA20/50 onayı kapalı-bar hizalı eklenir."""
    h, s = cfg["htf"], cfg["signal"]
    f = {tf: resample(df15, tf) for tf in ("15m", "1h", "4h")}
    f4 = f["4h"]
    f4["ema50"], f4["ema200"] = ema(f4["close"], h["ema_fast"]), ema(f4["close"], h["ema_slow"])
    f4["slope"] = f4["ema50"] - f4["ema50"].shift(h["slope_bars"])
    up = (f4["ema50"] > f4["ema200"]) & (f4["close"] > f4["ema50"]) & (f4["slope"] > 0)
    dn = (f4["ema50"] < f4["ema200"]) & (f4["close"] < f4["ema50"]) & (f4["slope"] < 0)
    f4["trend"] = np.where(up, 1, np.where(dn, -1, 0))
    for tf in ("15m", "1h"):
        d = f[tf]
        d["ema20"], d["ema50"], d["ema200"] = ema(d["close"], 20), ema(d["close"], 50), ema(d["close"], 200)
        d["atr"] = atr(d, s["atr"])
        d["dh"], d["dl"] = donchian(d, s["donchian"])
    for tf in ("15m", "1h"):
        f[tf] = f[tf].join(align_htf(f[tf], f4, ["trend", "ema50", "ema200", "slope", "close"], "h4_"))
    f["15m"] = f["15m"].join(align_htf(f["15m"], f["1h"], ["ema20", "ema50", "atr"], "h1_"))
    return f


def _setups(cfg: dict, d: pd.DataFrame, tf: str, side: int) -> pd.DataFrame:
    s = cfg["signal"]
    o, h, l, c = d["open"], d["high"], d["low"], d["close"]
    a = d["atr"]
    trend_ok = d["h4_trend"] == side
    if tf == "15m":
        trend_ok &= (d["h1_ema20"] > d["h1_ema50"]) if side == 1 else (d["h1_ema20"] < d["h1_ema50"])
    n = s["pullback_lookback"]
    if side == 1:
        touch = ((l <= d["ema20"]) & (c > d["ema50"])).astype(float).rolling(n).max() > 0
        trig = (c > h.shift(1)) & (c > o) & (c > d["ema20"])
        stop = l.rolling(s["stop_swing_bars"]).min() - s["stop_atr_pad"] * a
        dist = c - stop
        brk = c > d["dh"]
    else:
        touch = ((h >= d["ema20"]) & (c < d["ema50"])).astype(float).rolling(n).max() > 0
        trig = (c < l.shift(1)) & (c < o) & (c < d["ema20"])
        stop = h.rolling(s["stop_swing_bars"]).max() + s["stop_atr_pad"] * a
        dist = stop - c
        brk = c < d["dl"]
    v2 = cfg.get("v2")
    pb = trend_ok & touch & trig & (dist >= s["stop_min_atr"] * a)
    if not v2:  # v2'de üst kırpma yok
        pb &= dist <= s["stop_max_atr"] * a
    floor = v2["stop_floor_atr1h"] * (d["atr"] if tf == "1h" else d["h1_atr"]) if v2 else pd.Series(0.0, d.index)
    bo = trend_ok & brk & ((h - l) <= s["max_range_atr"] * a)
    out = []
    for name, m, st, mult in (("pullback", pb, stop, np.nan), ("breakout", bo, pd.Series(np.nan, d.index), s["breakout_stop_atr"])):
        m = m.fillna(False) & a.notna() & floor.notna()
        x = pd.DataFrame({"ctime": d["ctime"][m], "tf": tf, "setup": name, "side": side,
                          "atr": a[m], "stop": st[m], "stop_mult": mult, "floor": floor[m]})
        out.append(x)
    return pd.concat(out)


def _sweeps(cfg: dict, d: pd.DataFrame, tf: str, side: int, lv: pd.Series) -> pd.DataFrame:
    """PLAN §12: başarısız kırılım. lv = önceki UTC gününün PDL (long) / PDH (short), bar başına."""
    v = cfg["v4"]
    o, h, l, c, a = d["open"], d["high"], d["low"], d["close"], d["atr"]
    n = v["sweep_bars"]
    if side == 1:
        ext = l.rolling(n).min()
        m = (ext < lv) & (c > lv) & (c > o)
        stop = ext - v["pad_atr"] * a
    else:
        ext = h.rolling(n).max()
        m = (ext > lv) & (c < lv) & (c < o)
        stop = ext + v["pad_atr"] * a
    m = (m & (d["h4_trend"] == side) & a.notna() & lv.notna()).fillna(False)
    day = d.index.normalize()  # tetik barının AÇILIŞ günü (UTC)
    first = ~pd.Series(day[m.to_numpy()]).duplicated().to_numpy()  # gün/seviye/TF başına ilk tetik
    x = pd.DataFrame({"ctime": d["ctime"][m], "tf": tf, "setup": "sweep", "side": side, "atr": a[m], "stop": stop[m],
                      "stop_mult": np.nan, "floor": 0.0})
    return x[first]


def _prev_day_levels(df15: pd.DataFrame, index: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series]:
    """Önceki takvim (UTC) gününün high/low'u (15m barlardan); eksik gün = NaN."""
    g = df15.groupby(df15.index.normalize())
    dh, dl = g["high"].max(), g["low"].min()
    prev = index.normalize() - pd.Timedelta(days=1)
    return pd.Series(dh.reindex(prev).to_numpy(), index=index), pd.Series(dl.reindex(prev).to_numpy(), index=index)


def candidates(cfg: dict, frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Tüm aday sinyaller (pozisyon durumundan bağımsız). İndeks = sinyal barı açılış zamanı.
    `prio` küçük = öncelikli (1h > 15m, pullback > breakout)."""
    if cfg.get("v4"):
        parts = []
        for tf in ("15m", "1h"):
            d = frames[tf]
            hh, ll = _prev_day_levels(frames["15m"], d.index)
            parts += [_sweeps(cfg, d, tf, 1, ll), _sweeps(cfg, d, tf, -1, hh)]
    else:
        parts = [_setups(cfg, frames[tf], tf, side) for tf in ("15m", "1h") for side in (1, -1)]
    c = pd.concat(parts)
    c["prio"] = (c["tf"] != "1h").astype(int) * 2 + (c["setup"] != "pullback").astype(int)
    c = c.reset_index().rename(columns={"index": "time"}) if c.index.name is None else c.reset_index()
    return c.sort_values(["ctime", "prio", "side"]).reset_index(drop=True)
