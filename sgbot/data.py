"""binance.vision aylık+günlük 15m kline (+ um için fundingRate) indirme, doğrulama, cache. Çoklu enstrüman: inst_cfg."""
import copy
import hashlib
import io
import json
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
    for c in ("open_time", "close_time"):  # 2025+ dosyaları mikrosaniye olabilir -> ms
        df[c] = df[c].where(df[c] <= 10**14, df[c] // 1000)
    return df.drop(columns=["ignore"])


def validate(df: pd.DataFrame, since_ms: int | None = None) -> dict:
    """Çift/eksik bar ve OHLC tutarlılığı raporu; çift varsa hata. `missing_since`: since_ms sonrasındaki (açılış) eksik bar sayısı."""
    dup = int(df["open_time"].duplicated().sum())
    gaps = df["open_time"].diff().dropna()
    missing = int(((gaps[gaps > STEP_MS]) // STEP_MS - 1).sum())
    bad = int(((df["high"] < df[["open", "close", "low"]].max(axis=1)) |
               (df["low"] > df[["open", "close", "high"]].min(axis=1))).sum())
    if dup:
        raise ValueError(f"{dup} çift bar")
    ms = None
    if since_ms is not None:
        t = df["open_time"]
        g = t.diff()
        sel = (g > STEP_MS) & (t > since_ms)  # boşluğun bitiş barı pencerede; başlangıç barı öncesi olabilir (kenar: yaklaşık)
        ms = int(((g[sel]) // STEP_MS - 1).sum())
    return {"dup": dup, "missing": missing, "missing_since": ms, "bad_ohlc": bad, "rows": len(df)}


def download(cfg: dict, start: str | None = None, end: str | None = None, strict: bool = False, today=None) -> dict:
    """Aylık dosyalar (start..önceki ay; holdout.end'e BAĞLI DEĞİL) + içinde bulunulan ayın günlük dosyaları.
    strict=True (paper/catchup yolu): paper.start sonrasında eksik bar varsa ValueError. today: test için."""
    sym, root = cfg["symbol"], Path(cfg["data_dir"])
    start = start or cfg.get("history_start") or cfg["dev"]["start"]
    today = pd.Timestamp(today) if today is not None else pd.Timestamp.now("UTC").tz_localize(None)
    today = today.normalize()
    prev = (today.to_period("M") - 1).strftime("%Y-%m")
    root.mkdir(parents=True, exist_ok=True)
    frames, fund = [], []
    for m in months(start, min(end, prev) if end else prev):
        raw = _fetch_zip(f"{BASE}/klines/{sym}/15m/{sym}-15m-{m}.zip")
        if raw is not None:
            frames.append(parse_klines(raw))
        elif m == prev:  # önceki ayın aylığı henüz yayınlanmadıysa: o ayın günlükleri (boşluk kalmasın)
            dbase = BASE.replace("/monthly", "/daily")
            for d in pd.date_range(max(pd.Timestamp(f"{m}-01"), pd.Timestamp(start)), pd.Timestamp(f"{m}-01") + pd.offsets.MonthEnd(0)):
                rd = _fetch_zip(f"{dbase}/klines/{sym}/15m/{sym}-15m-{d:%Y-%m-%d}.zip")
                if rd is not None:
                    frames.append(parse_klines(rd))
        fr = _fetch_zip(f"{BASE}/fundingRate/{sym}/{sym}-fundingRate-{m}.zip")
        if fr is not None:
            fund.append(_parse_funding(fr))
    if start <= today.strftime("%Y-%m"):  # bu ayın günlükleri (bugünün dosyası henüz yok)
        dbase = BASE.replace("/monthly", "/daily")
        for d in pd.date_range(max(today.replace(day=1), pd.Timestamp(start)), today - pd.Timedelta(days=1)):
            raw = _fetch_zip(f"{dbase}/klines/{sym}/15m/{sym}-15m-{d:%Y-%m-%d}.zip")
            if raw is not None:
                frames.append(parse_klines(raw))
    k = pd.concat(frames).sort_values("open_time").reset_index(drop=True)
    ps = cfg.get("paper", {}).get("start")
    rep = validate(k, pd.Timestamp(ps).value // 10**6 if ps else None)
    if strict and rep["missing_since"]:
        raise ValueError(f"{sym}: paper penceresinde {rep['missing_since']} eksik bar (paper.start={ps})")
    k.to_parquet(root / f"{sym}_15m.parquet")
    fdf = (pd.concat(fund).drop_duplicates("time").sort_values("time") if fund
           else pd.DataFrame({"time": pd.Series(dtype="int64"), "rate": pd.Series(dtype="float64")}))
    fdf.to_parquet(root / f"{sym}_funding.parquet")
    return rep


def _parse_funding(fr: bytes) -> pd.DataFrame:
    f = pd.read_csv(io.BytesIO(fr))
    return f.rename(columns={"calc_time": "time", "last_funding_rate": "rate"})[["time", "rate"]]


def refresh_funding(cfg: dict, today=None) -> int:
    """Funding parquet'ini binance.vision AYLIK fundingRate dosyalarıyla ilerletir (günlük funding dosyası yok).
    Son kaydın ayından önceki aya kadar; yeni ay yayınlanınca veri ilerler. Eklenen kayıt sayısı."""
    path = Path(cfg["data_dir"]) / f"{cfg['symbol']}_funding.parquet"
    base = pd.read_parquet(path) if path.exists() else pd.DataFrame({"time": pd.Series(dtype="int64"), "rate": pd.Series(dtype="float64")})
    today = pd.Timestamp(today) if today is not None else pd.Timestamp.now("UTC").tz_localize(None)
    prev = (today.normalize().to_period("M") - 1).strftime("%Y-%m")
    first = pd.Timestamp(int(base["time"].max()), unit="ms").strftime("%Y-%m") if len(base) else (cfg.get("history_start") or cfg["dev"]["start"])
    new = []
    for m in (months(first, prev) if first <= prev else []):
        fr = _fetch_zip(f"{BASE}/fundingRate/{cfg['symbol']}/{cfg['symbol']}-fundingRate-{m}.zip")
        if fr is not None:
            new.append(_parse_funding(fr))
    if not new:
        return 0
    k = pd.concat([base] + new).drop_duplicates("time").sort_values("time").reset_index(drop=True)
    n = len(k) - len(base)
    if n:
        k.to_parquet(path)
    return n


def load_klines(cfg: dict) -> pd.DataFrame:
    df = pd.read_parquet(Path(cfg["data_dir"]) / f"{cfg['symbol']}_15m.parquet")
    df["time"] = pd.to_datetime(df["open_time"], unit="ms")  # bar AÇILIŞ zamanı (UTC, naive)
    return df.set_index("time")


def load_funding(cfg: dict) -> pd.DataFrame:
    df = pd.read_parquet(Path(cfg["data_dir"]) / f"{cfg['symbol']}_funding.parquet")
    df["time"] = pd.to_datetime(df["time"], unit="ms").dt.round("s")
    return df.set_index("time")


def load_cfg(path: str) -> dict:
    """YAML yükler; `extends: <dosya>` (yola göre göreli) varsa taban derin birleştirilir, bu dosya yalnız farkları listeler."""
    import yaml
    p = Path(path)
    with open(p) as f:
        cfg = yaml.safe_load(f)
    parent = cfg.pop("extends", None)
    return _merge(load_cfg(str(p.parent / parent)), cfg) if parent else cfg


def dev_slice(cfg: dict, df: pd.DataFrame, part: str = "dev") -> pd.DataFrame:
    p = cfg[part]
    return df[(df.index >= pd.Timestamp(p["start"])) & (df.index < pd.Timestamp(p["end"]) + pd.offsets.MonthBegin(1))]


def _merge(a: dict, b: dict) -> dict:
    for k, v in b.items():
        a[k] = _merge(a[k], v) if isinstance(v, dict) and isinstance(a.get(k), dict) else copy.deepcopy(v)
    return a


def inst_cfg(cfg: dict, name: str) -> dict:
    """Taban cfg + enstrüman override'ı (derin birleştirme); mevcut fonksiyonlar cfg["symbol"] vb. okumaya devam eder."""
    ins = cfg.get("instruments")
    if not ins:
        return copy.deepcopy(cfg)
    if name not in ins:
        raise SystemExit(f"bilinmeyen enstrüman: {name} (seçenekler: {', '.join(ins)})")
    out = copy.deepcopy({k: v for k, v in cfg.items() if k != "instruments"})
    _merge(out, ins[name])
    out["inst"] = name
    if out.get("ml_mode") == "shadow":  # skor kaynağı enstrümanın model klasörü
        out["ml_model_dir"] = inst_cfg(cfg, out["ml_source"]).get("model_dir", "models")
    return out


def cfg_hash(cfg: dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, default=str).encode()).hexdigest()[:12]
