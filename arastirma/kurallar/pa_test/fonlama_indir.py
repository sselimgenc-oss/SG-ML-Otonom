import io, zipfile, urllib.request, pandas as pd, datetime as dt, sys
sys.path.insert(0, "d1"); from pa_kitap.veri import KRIPTO
OUT = sys.argv[1]
for s in KRIPTO:
    parts = []; d = dt.date(2020, 1, 1)
    while d < dt.date(2026, 12, 1):
        try:
            with urllib.request.urlopen(f"https://data.binance.vision/data/futures/um/monthly/fundingRate/{s}/{s}-fundingRate-{d:%Y-%m}.zip", timeout=60) as r:
                z = zipfile.ZipFile(io.BytesIO(r.read())); raw = z.read(z.namelist()[0]).decode().splitlines()
            rows = [l.split(",") for l in raw if l and l[0].isdigit()]
            parts.append(pd.DataFrame({"t": [int(x[0]) for x in rows], "oran": [float(x[2]) for x in rows]}))
        except Exception: pass
        d = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    f = pd.concat(parts); f["t"] = pd.to_datetime(f.t, unit="ms", utc=True).dt.floor("min")
    f.drop_duplicates("t").set_index("t").sort_index().to_parquet(f"{OUT}/{s}_fonlama.parquet"); print(s, len(f), flush=True)
