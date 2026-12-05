import io, zipfile, urllib.request, pandas as pd, datetime as dt, sys, os
OUT=sys.argv[1]
import os
SYMS=os.environ.get("SYMS","BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT,BNBUSDT,TRXUSDT").split(",")
B="https://data.binance.vision/data/futures/um"
def get(url):
    try:
        with urllib.request.urlopen(url, timeout=60) as r: data=r.read()
    except Exception as e: return None
    z=zipfile.ZipFile(io.BytesIO(data)); raw=z.read(z.namelist()[0]).decode()
    lines=[l for l in raw.splitlines() if l and l[0].isdigit()]
    return pd.DataFrame([l.split(",")[:6] for l in lines],columns=["t","o","h","l","c","v"])
today=dt.date(2026,12,3)
for s in SYMS:
    fn=f"{OUT}/{s}_15m.parquet"
    if os.path.exists(fn): continue
    parts=[]
    d=dt.date(2020,1,1)
    while d < today.replace(day=1):
        df=get(f"{B}/monthly/klines/{s}/15m/{s}-15m-{d:%Y-%m}.zip")
        if df is not None: parts.append(df)
        d=(d.replace(day=28)+dt.timedelta(days=4)).replace(day=1)
    d=today.replace(day=1)
    while d < today:
        df=get(f"{B}/daily/klines/{s}/15m/{s}-15m-{d:%Y-%m-%d}.zip")
        if df is not None: parts.append(df)
        d+=dt.timedelta(days=1)
    df=pd.concat(parts); df=df.astype({"t":"int64","o":float,"h":float,"l":float,"c":float,"v":float})
    df["t"]=pd.to_datetime(df["t"],unit="ms",utc=True); df=df.drop_duplicates("t").sort_values("t").set_index("t")
    df.to_parquet(fn); print(s,len(df),df.index[0],df.index[-1],flush=True)
