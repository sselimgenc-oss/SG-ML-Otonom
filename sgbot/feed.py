"""Canlı kapalı-bar poll (public klines; market başına tek kaynak). Bölge engelinde (451) `paper --replay` kullanın."""
import time

import pandas as pd
import requests

from .data import COLS, load_klines, parse_klines  # noqa: F401


KLINE_URL = {"spot": "https://data-api.binance.vision/api/v3/klines", "um": "https://fapi.binance.com/fapi/v1/klines"}


class FeedBlocked(RuntimeError):
    """418/451: kaynak erişimi engelli. Sessiz kaynak değişimi YOK; o enstrüman durur."""


def kline_url(cfg: dict) -> str:
    return KLINE_URL[cfg.get("market", "um")]


def fetch_klines(cfg: dict, start_ms: int | None = None, limit: int = 1500, retries: int = 3) -> pd.DataFrame:
    p = {"symbol": cfg["symbol"], "interval": "15m", "limit": limit}
    if start_ms is not None:
        p["startTime"] = int(start_ms)
    for i in range(retries):
        r = requests.get(kline_url(cfg), params=p, timeout=15)
        if r.status_code == 429:
            time.sleep(int(r.headers.get("Retry-After", 5)))
            continue
        if r.status_code in (418, 451):
            raise FeedBlocked(f"{cfg['symbol']}@{cfg.get('market', 'um')} {r.status_code}: erişim engelli/yasak; otomatik tekrar yok (paper --replay kullanın)")
        r.raise_for_status()
        rows = r.json()
        df = pd.DataFrame(rows, columns=COLS[:11] + ["ignore"]).drop(columns=["ignore"])
        return df.astype({c: "float64" for c in df.columns}).astype({"open_time": "int64", "close_time": "int64"})
    raise RuntimeError("klines: tekrar denemeleri tükendi")


def closed_only(df: pd.DataFrame, now_ms: int) -> pd.DataFrame:
    """Kapanmamış (close_time >= şimdi) son barı at."""
    return df[df["close_time"] < now_ms].reset_index(drop=True)


def update_cache(cfg: dict, now_ms: int | None = None) -> pd.DataFrame:
    """Parquet cache'i son kapalı bara kadar tamamlar ve kaydeder; çift/sıra bozukluğu hata."""
    from pathlib import Path
    now_ms = now_ms or int(time.time() * 1000)
    path = Path(cfg["data_dir"]) / f"{cfg['symbol']}_15m.parquet"
    base = pd.read_parquet(path)
    while True:
        new = closed_only(fetch_klines(cfg, int(base["open_time"].iloc[-1]) + 900_000), now_ms)
        new = new[new["open_time"] > base["open_time"].iloc[-1]]
        if new.empty:
            break
        base = pd.concat([base, new.drop(columns=[c for c in new.columns if c not in base.columns])], ignore_index=True)
    if base["open_time"].duplicated().any() or not base["open_time"].is_monotonic_increasing:
        raise ValueError("cache bozuk: çift/sırasız bar")
    base.to_parquet(path)
    return load_klines(cfg)
