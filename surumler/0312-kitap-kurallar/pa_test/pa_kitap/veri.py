import pandas as pd, functools, os
VERI = os.environ.get("PA_VERI", "/tmp/claude-0/-home-user/e7a4ca7f-2079-5069-8ada-ea4ed3c50c7b/scratchpad/veri")
KRIPTO = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "TRXUSDT", "ADAUSDT", "DOGEUSDT", "DOTUSDT", "LINKUSDT",
          "LTCUSDT", "BCHUSDT", "AVAXUSDT", "ATOMUSDT", "ETCUSDT", "XLMUSDT", "UNIUSDT", "FILUSDT", "NEARUSDT", "AAVEUSDT"]
HISSE = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA"]
EMTIA = ["ALTIN", "GUMUS", "PETROL", "BAKIR"]
SEMBOLLER = KRIPTO  # capraz siralama (1294) evreni: kripto
TFLER = {"15m": "15min", "1h": "1h", "4h": "4h", "1d": "1D"}
BITIS = pd.Timestamp("2026-12-02", tz="UTC")  # ortak bitis: tamamlanmis son gun 01.12.2026
def tfler(sembol):
    return list(TFLER) if sembol in KRIPTO else ["1h", "4h", "1d"]  # Yahoo: 15m yalniz 60 gun -> test yok
_agg = {"o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}
@functools.lru_cache(maxsize=8)
def yukle(sembol, tf):
    if sembol in KRIPTO:
        df = pd.read_parquet(f"{VERI}/{sembol}_15m.parquet")
        if tf != "15m":
            df = df.resample(TFLER[tf], label="left", closed="left").agg(_agg).dropna()
    else:
        if tf == "1d": df = pd.read_parquet(f"{VERI}/{sembol}_1d.parquet")
        else:
            df = pd.read_parquet(f"{VERI}/{sembol}_1h.parquet")
            if tf == "4h": df = df.resample("4h", label="left", closed="left").agg(_agg).dropna()
    return df[df.index < BITIS]
