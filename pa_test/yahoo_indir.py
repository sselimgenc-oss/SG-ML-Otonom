import yfinance as yf, pandas as pd, sys, time
OUT = sys.argv[1]
TK = {"AAPL": "AAPL", "MSFT": "MSFT", "GOOGL": "GOOGL", "AMZN": "AMZN", "NVDA": "NVDA", "META": "META", "TSLA": "TSLA",
      "ALTIN": "GC=F", "GUMUS": "SI=F", "PETROL": "CL=F", "BAKIR": "HG=F"}
def norm(d):
    if isinstance(d.columns, pd.MultiIndex): d.columns = d.columns.get_level_values(0)
    d = d.rename(columns={"Open": "o", "High": "h", "Low": "l", "Close": "c", "Volume": "v"})[["o", "h", "l", "c", "v"]].dropna(subset=["o", "h", "l", "c"])
    d.index = pd.DatetimeIndex(d.index).tz_localize("UTC") if d.index.tz is None else d.index.tz_convert("UTC")
    d.index.name = "t"; return d[~d.index.duplicated()].sort_index()
for ad, t in TK.items():
    d1 = norm(yf.download(t, start="2019-01-01", interval="1d", progress=False, auto_adjust=True))
    d1 = d1[d1.index >= "2020-01-01"]
    h1 = norm(yf.download(t, period="730d", interval="1h", progress=False, auto_adjust=True))
    d1.to_parquet(f"{OUT}/{ad}_1d.parquet"); h1.to_parquet(f"{OUT}/{ad}_1h.parquet")
    print(ad, len(d1), d1.index[0].date(), d1.index[-1].date(), "| 1h", len(h1), h1.index[0].date(), flush=True); time.sleep(2)
