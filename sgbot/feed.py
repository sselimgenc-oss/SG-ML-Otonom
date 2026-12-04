"""Canlı kapalı-bar poll (public klines; market başına tek kaynak). Bölge engelinde (451) catchup binance.vision günlük dosyalarına düşer."""
import time

import pandas as pd
import requests

from .data import COLS, load_klines, parse_klines


def check_gaps(cfg: dict, df: pd.DataFrame) -> None:
    """data.download(strict=True) ile AYNI kural: paper.start sonrasında eksik bar (boşluk) = hata. Çiftler validate'te hata."""
    from .data import validate
    ps = cfg.get("paper", {}).get("start")
    rep = validate(df, pd.Timestamp(ps).value // 10**6 if ps else None)
    if rep["missing_since"]:
        raise ValueError(f"{cfg['symbol']}: paper penceresinde {rep['missing_since']} eksik bar (paper.start={ps})")


KLINE_URL = "https://fapi.binance.com/fapi/v1/klines"


class FeedBlocked(RuntimeError):
    """418/451: kaynak erişimi engelli. Sessiz kaynak değişimi YOK; o enstrüman durur."""


def kline_url(cfg: dict) -> str:
    return KLINE_URL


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
            raise FeedBlocked(f"{cfg['symbol']}@{cfg.get('market', 'um')} {r.status_code}: erişim engelli/yasak; canlı poll yok, günlük dosyaya düşülür")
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
    check_gaps(cfg, base)  # parquet'e yazmadan ÖNCE: boşluklu veri cache'e girmez
    base.to_parquet(path)
    return load_klines(cfg)


# ---- catchup (GitHub Actions): açık, yapılandırılmış yedek kaynak; sessiz değişim değil, feed_src state'e yazılır ----
DUMP = "https://data.binance.vision/data/futures/um"


def _save_merge(cfg: dict, base: pd.DataFrame, new: list[pd.DataFrame]) -> pd.DataFrame:
    from pathlib import Path
    from .data import validate
    k = pd.concat([base] + new, ignore_index=True)
    k = k.drop_duplicates("open_time").sort_values("open_time").reset_index(drop=True)
    validate(k)
    check_gaps(cfg, k)
    k.to_parquet(Path(cfg["data_dir"]) / f"{cfg['symbol']}_15m.parquet")
    return k


def dump_fill(cfg: dict, now_ms: int | None = None) -> int:
    """binance.vision günlük (+ geçmiş aylar için aylık) dosyalarıyla cache'i DÜNE kadar tamamlar. Eklenen bar sayısı.
    İlk eksik dosyada durur (arada boşluk bırakmaz)."""
    from pathlib import Path
    from .data import _fetch_zip
    now_ms = now_ms or int(time.time() * 1000)
    sym, root = cfg["symbol"], DUMP
    path = Path(cfg["data_dir"]) / f"{sym}_15m.parquet"
    base = pd.read_parquet(path)
    last = int(base["open_time"].iloc[-1])
    yday = pd.Timestamp(now_ms, unit="ms").normalize() - pd.Timedelta(days=1)
    d = pd.Timestamp(last + 900_000, unit="ms").normalize()
    new, n0 = [], len(base)
    while d <= yday:
        month_end = d.to_period("M").end_time.normalize()
        raw = None
        if d.day == 1 and month_end <= yday:  # tam geçmiş ay: önce aylık
            raw = _fetch_zip(f"{root}/monthly/klines/{sym}/15m/{sym}-15m-{d:%Y-%m}.zip")
            if raw is not None:
                new.append(parse_klines(raw))
                d = month_end + pd.Timedelta(days=1)
                continue
        raw = _fetch_zip(f"{root}/daily/klines/{sym}/15m/{sym}-15m-{d:%Y-%m-%d}.zip")
        if raw is None:
            break
        new.append(parse_klines(raw))
        d += pd.Timedelta(days=1)
    if not new:
        return 0
    k = _save_merge(cfg, base, [n[n["open_time"] > last] for n in new])
    return len(k) - n0


def catchup_cache(cfg: dict, now_ms: int | None = None) -> tuple[pd.DataFrame, str]:
    """(df, feed_src). fapi, 418/451'de binance.vision günlük dosyaları (feed_src='daily_dump')."""
    from pathlib import Path
    from .data import download
    now_ms = now_ms or int(time.time() * 1000)
    if not (Path(cfg["data_dir"]) / f"{cfg['symbol']}_15m.parquet").exists():
        download(cfg, strict=True)  # ilk kurulum: binance.vision aylık + bu ayın günlükleri
    try:
        return update_cache(cfg, now_ms), "live"
    except FeedBlocked as e:
        print(f"[{cfg.get('inst', '?')}] canlı kaynak engelli ({e}); yapılandırılmış yedek: binance.vision günlük dosyaları")
        dump_fill(cfg, now_ms)
        return load_klines(cfg), "daily_dump"
