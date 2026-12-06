"""Veri indirme: BTC Binance (data-api.binance.vision, 1d+4h), XAU=GC=F, SPX=^GSPC, PETROL=BZ=F (Brent) Yahoo 1d.
Çıktı: data/<AD>_<TF>.csv (commit edilmez) + data/kaynak.json (kaynak, ilk/son tarih, bar sayısı)."""
import json, time, urllib.request, os
import pandas as pd
os.makedirs("data", exist_ok=True)
BAS = "2019-01-01"
def _get(u):
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())
def binance(sym, tf):
    t = int(pd.Timestamp(BAS, tz="UTC").timestamp() * 1000); rows = []
    while True:
        r = _get(f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval={tf}&startTime={t}&limit=1000")
        if not r: break
        rows += r; t = r[-1][0] + 1
        if len(r) < 1000: break
    df = pd.DataFrame([x[:6] for x in rows], columns=["t","open","high","low","close","volume"]).astype(float)
    df.index = pd.to_datetime(df.t, unit="ms", utc=True); return df.drop(columns="t")
def yahoo(sym):
    p1 = int(pd.Timestamp(BAS, tz="UTC").timestamp()); p2 = int(time.time())
    r = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?period1={p1}&period2={p2}&interval=1d")["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    df = pd.DataFrame({k: q[k] for k in ("open","high","low","close","volume")}, index=pd.to_datetime(r["timestamp"], unit="s", utc=True))
    return df.dropna(subset=["open","high","low","close"]).fillna({"volume": 0})
import urllib.parse
if __name__ == "__main__":
    log = {}
    for ad, tf, fn, kaynak in [("BTC","1d",lambda: binance("BTCUSDT","1d"),"Binance BTCUSDT"),("BTC","4h",lambda: binance("BTCUSDT","4h"),"Binance BTCUSDT"),
                               ("XAU","1d",lambda: yahoo("GC=F"),"Yahoo GC=F"),("SPX","1d",lambda: yahoo("^GSPC"),"Yahoo ^GSPC"),("PETROL","1d",lambda: yahoo("BZ=F"),"Yahoo BZ=F (Brent)")]:
        df = fn(); df.to_csv(f"data/{ad}_{tf}.csv")
        log[f"{ad}_{tf}"] = {"kaynak": kaynak, "ilk": str(df.index[0]), "son": str(df.index[-1]), "bar": len(df)}
        print(ad, tf, len(df), df.index[0], df.index[-1])
    json.dump(log, open("data/kaynak.json", "w"), ensure_ascii=False, indent=1)
