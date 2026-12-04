"""15m -> 1h/4h resample ve kapalı-bar hizalama. İndeks = bar AÇILIŞ zamanı; `ctime` = kapanış zamanı."""
import pandas as pd

TF = {"15m": pd.Timedelta("15min"), "1h": pd.Timedelta("1h"), "4h": pd.Timedelta("4h")}
AGG = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum",
       "taker_buy_base": "sum", "trades": "sum"}


def resample(df15: pd.DataFrame, tf: str) -> pd.DataFrame:
    """Yalnız tam (eksiksiz) bar grupları döner; kapanmamış/eksik grup atılır."""
    cols = list(AGG)
    if tf == "15m":
        out = df15[cols].copy()
    else:
        g = df15[cols].groupby(df15.index.floor(TF[tf]))
        out = g.agg(AGG)
        full = g["close"].count() == TF[tf] // TF["15m"]
        out = out[full]
        out.index.name = "time"
    out["ctime"] = out.index + TF[tf]
    return out.astype({"ctime": "datetime64[ns]"}) if out["ctime"].dtype != "datetime64[ns]" else out


def align_htf(sig: pd.DataFrame, htf: pd.DataFrame, cols: list[str], prefix: str) -> pd.DataFrame:
    """Her sinyal barına, kapanış zamanı <= sinyal barı kapanışı olan SON HTF değerini (merge_asof) ekler."""
    left = pd.DataFrame({"ctime": sig["ctime"].astype("datetime64[ns]").values}, index=sig.index)
    left["_i"] = range(len(left))
    right = htf[cols].copy()
    right["ctime"] = htf["ctime"].astype("datetime64[ns]").values
    m = pd.merge_asof(left.sort_values("ctime"), right.sort_values("ctime"), on="ctime", direction="backward")
    m = m.sort_values("_i")
    m.index = sig.index
    return m[cols].add_prefix(prefix)
