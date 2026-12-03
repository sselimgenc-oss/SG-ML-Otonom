import pandas as pd, functools, os
VERI = os.environ.get("PA_VERI", "/tmp/claude-0/-home-user/e7a4ca7f-2079-5069-8ada-ea4ed3c50c7b/scratchpad/veri")
SEMBOLLER = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "TRXUSDT"]
TFLER = {"15m": "15min", "1h": "1h", "4h": "4h", "1d": "1D"}
@functools.lru_cache(maxsize=8)
def yukle(sembol, tf):
    df = pd.read_parquet(f"{VERI}/{sembol}_15m.parquet")
    if tf != "15m":
        df = df.resample(TFLER[tf], label="left", closed="left").agg({"o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}).dropna()
    return df
