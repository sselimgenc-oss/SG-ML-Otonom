"""binance.vision aylık 15m kline + fundingRate indirme, doğrulama, cache."""
import hashlib
import io
import zipfile
from pathlib import Path

import pandas as pd
import requests

BASE = "https://data.binance.vision/data/futures/um/monthly"
COLS = ["open_time", "open", "high", "low", "close", "volume", "close_time", "quote_volume",
        "trades", "taker_buy_base", "taker_buy_quote", "ignore"]
STEP_MS = 15 * 60 * 1000


def months(start: str, end: str) -> list[str]:
    return [p.strftime("%Y-%m") for p in pd.period_range(start, end, freq="M")]


def _get(url: str) -> bytes | None:
    r = requests.get(url, timeout=60)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.content


def _fetch_zip(url: str) -> bytes | None:
    blob = _get(url)
    if blob is None:
        return None
    chk = _get(url + ".CHECKSUM")
    if chk is not None and hashlib.sha256(blob).hexdigest() != chk.decode().split()[0]:
        raise ValueError(f"checksum uyuşmuyor: {url}")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        return z.read(z.namelist()[0])


def parse_klines(raw: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(raw), header=None, names=COLS)
    df = df[pd.to_numeric(df["open_time"], errors="coerce").notna()].copy()  # başlık satırı varsa at
    df = df.astype({c: "float64" for c in COLS}).astype({"open_time": "int64", "close_time": "int64"})
    return df.drop(columns=["ignore"])


def validate(df: pd.DataFrame) -> dict:
    """Çift/eksik bar ve OHLC tutarlılığı raporu; çift varsa hata."""
    dup = int(df["open_time"].duplicated().sum())
    gaps = df["open_time"].diff().dropna()
    missing = int(((gaps[gaps > STEP_MS]) // STEP_MS - 1).sum())
    bad = int(((df["high"] < df[["open", "close", "low"]].max(axis=1)) |
               (df["low"] > df[["open", "close", "high"]].min(axis=1))).sum())
    if dup:
        raise ValueError(f"{dup} çift bar")
    return {"dup": dup, "missing": missing, "bad_ohlc": bad, "rows": len(df)}


def download(cfg: dict, start: str | None = None, end: str | None = None) -> dict:
    sym, root = cfg["symbol"], Path(cfg["data_dir"])
    start = start or cfg["dev"]["start"]
    end = end or cfg["holdout"]["end"]
    root.mkdir(parents=True, exist_ok=True)
    frames, fund = [], []
    for m in months(start, end):
        raw = _fetch_zip(f"{BASE}/klines/{sym}/15m/{sym}-15m-{m}.zip")
        if raw is not None:
            frames.append(parse_klines(raw))
        fr = _fetch_zip(f"{BASE}/fundingRate/{sym}/{sym}-fundingRate-{m}.zip")
        if fr is not None:
            f = pd.read_csv(io.BytesIO(fr))
            fund.append(f.rename(columns={"calc_time": "time", "last_funding_rate": "rate"})[["time", "rate"]])
    k = pd.concat(frames).sort_values("open_time").reset_index(drop=True)
    rep = validate(k)
    k.to_parquet(root / f"{sym}_15m.parquet")
    pd.concat(fund).drop_duplicates("time").sort_values("time").to_parquet(root / f"{sym}_funding.parquet")
    return rep


def load_klines(cfg: dict) -> pd.DataFrame:
    df = pd.read_parquet(Path(cfg["data_dir"]) / f"{cfg['symbol']}_15m.parquet")
    df["time"] = pd.to_datetime(df["open_time"], unit="ms")  # bar AÇILIŞ zamanı (UTC, naive)
    return df.set_index("time")


def load_funding(cfg: dict) -> pd.DataFrame:
    df = pd.read_parquet(Path(cfg["data_dir"]) / f"{cfg['symbol']}_funding.parquet")
    df["time"] = pd.to_datetime(df["time"], unit="ms").dt.round("s")
    return df.set_index("time")


def load_cfg(path: str = "config.yaml") -> dict:
    import yaml
    with open(path) as f:
        return yaml.safe_load(f)


def dev_slice(cfg: dict, df: pd.DataFrame, part: str = "dev") -> pd.DataFrame:
    p = cfg[part]
    return df[(df.index >= pd.Timestamp(p["start"])) & (df.index < pd.Timestamp(p["end"]) + pd.offsets.MonthBegin(1))]
