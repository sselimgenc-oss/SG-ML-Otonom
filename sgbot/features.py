"""Sinyal anı özellik vektörü; yalnız sinyal barı kapanışına kadar olan veri."""
import numpy as np
import pandas as pd

from .bars import align_htf
from .indicators import adx, rsi

SIGNED = ["d20", "d50", "d200", "h4_d50", "h4_d200", "h4_slope", "ret4", "ret16", "ret96"]


def _tf_feats(d: pd.DataFrame, f4: pd.DataFrame) -> pd.DataFrame:
    c, a = d["close"], d["atr"]
    r = np.log(c).diff()
    rng = (d["high"] - d["low"]).replace(0, np.nan)
    f = pd.DataFrame(index=d.index)
    f["atr_pct"] = a / c
    for n in (20, 50, 200):
        f[f"d{n}"] = (c - d[f"ema{n}"]) / a
    f["h4_d50"] = (c - d["h4_ema50"]) / a
    f["h4_d200"] = (c - d["h4_ema200"]) / a
    f["h4_slope"] = d["h4_slope"] / a
    f["adx"], f["rsi"] = adx(d), rsi(c)
    for n in (4, 16, 96):
        f[f"ret{n}"] = c / c.shift(n) - 1
    f["volratio"] = r.rolling(16).std() / r.rolling(96).std()
    f["body"] = (c - d["open"]).abs() / rng
    f["wick_up"] = (d["high"] - d[["open", "close"]].max(axis=1)) / rng
    f["wick_dn"] = (d[["open", "close"]].min(axis=1) - d["low"]) / rng
    f["volz"] = (d["volume"] - d["volume"].rolling(50).mean()) / d["volume"].rolling(50).std()
    f["taker"] = d["taker_buy_base"] / d["volume"]
    f["donch"] = (d["dh"] - d["dl"]) / a
    run = (f4["trend"] != f4["trend"].shift()).cumsum()
    f4 = f4.assign(run=f4.groupby(run).cumcount() + 1)
    f["h4_run"] = align_htf(d, f4, ["run"], "")["run"]
    return f


def build(cfg: dict, frames: dict, cands: pd.DataFrame, fund: pd.DataFrame) -> pd.DataFrame:
    """Aday başına özellikler (satır sırası = cands indeksi)."""
    parts = []
    for tf in ("15m", "1h"):
        m = cands["tf"] == tf
        f = _tf_feats(frames[tf], frames["4h"]).loc[cands.loc[m, "time"]]
        f.index = cands.index[m]
        parts.append(f)
    X = pd.concat(parts).loc[cands.index]
    side = cands["side"].astype(float)
    for k in SIGNED:
        X[k] = X[k] * side
    X["wick_adv"] = np.where(side > 0, X["wick_up"], X["wick_dn"])
    X = X.drop(columns=["wick_up", "wick_dn"])
    X["stop_atr"] = np.where(cands["setup"].isin(["pullback", "sweep"]), (cands["stop"] - frames_close(frames, cands)).abs() / cands["atr"],
                             cands["stop_mult"])
    X["f_setup"] = (cands["setup"] == "breakout").astype(int)
    X["f_tf"] = (cands["tf"] == "1h").astype(int)
    X["f_side"] = side
    ct = pd.DatetimeIndex(cands["ctime"])
    X["hsin"] = np.sin(2 * np.pi * (ct.hour + ct.minute / 60) / 24)
    X["hcos"] = np.cos(2 * np.pi * (ct.hour + ct.minute / 60) / 24)
    X["dow"] = ct.dayofweek
    fr = fund["rate"].reset_index().rename(columns={"time": "ft"}).sort_values("ft")
    left = pd.DataFrame({"ctime": ct.astype("datetime64[ns]")}, index=cands.index).reset_index()
    fr["ft"] = fr["ft"].astype("datetime64[ns]")
    m = pd.merge_asof(left.sort_values("ctime"), fr, left_on="ctime", right_on="ft", direction="backward").set_index(cands.index.name or "index")
    X["fund"] = m["rate"].reindex(cands.index)
    cs = ct.asi8
    X["n24h"] = np.searchsorted(cs, cs, side="right") - np.searchsorted(cs, cs - 24 * 3600 * 10**9, side="right")
    return X


def frames_close(frames: dict, cands: pd.DataFrame) -> pd.Series:
    out = pd.Series(np.nan, index=cands.index)
    for tf in ("15m", "1h"):
        m = cands["tf"] == tf
        out[m] = frames[tf]["close"].reindex(cands.loc[m, "time"]).to_numpy()
    return out
