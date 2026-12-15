#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import threading
import time
import urllib.parse
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from trader_engine.instruments import InstrumentType, load_universe_config
from trader_engine.marketdata.adapter import (
    SWING_HOLDOUT_START,
    MarketBar,
    SQLiteBarMarketDataAdapter,
    parse_binance_kline_rows,
)

DEFAULT_UNIVERSE_PATH = Path("trader/config/universe.production.json")
DEFAULT_DB_PATH = Path("trader/var/faz_d_long_bars.sqlite")
DEFAULT_REPORT_PATH = Path("trader/docs/devir/FAZ_D3_LONG_INGEST_REPORT.json")

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
PERIOD1_2015 = int(datetime(2014, 1, 1, 0, 0, tzinfo=timezone.utc).timestamp())
PERIOD2_HOLDOUT = int(SWING_HOLDOUT_START.timestamp())

COMMODITY_YAHOO_MAP: dict[str, tuple[str, float]] = {
    "GLOBAL:XAUUSD:SPOT": ("GC=F", 1.0),
    "GLOBAL:XAGUSD:SPOT": ("SI=F", 1.0),
    "GLOBAL:UKOIL:SPOT": ("BZ=F", 1.0),
    "GLOBAL:NATURALGAS:SPOT": ("NG=F", 1.0),
    "GLOBAL:PALLADIUM:SPOT": ("PA=F", 1.0),
    "GLOBAL:PLATINUM:SPOT": ("PL=F", 1.0),
    "GLOBAL:WHEAT:SPOT": ("ZW=F", 0.01),
    "GLOBAL:COFFEE:SPOT": ("KC=F", 0.01),
    "GLOBAL:COPPER:SPOT": ("HG=F", 1.0),
}

_TLS = threading.local()


def _session() -> requests.Session:
    s = getattr(_TLS, "session", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": "SG-ML-Otonom/FAZ-D3"})
        _TLS.session = s
    return s


def _fmt_ts(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _iter_instruments(universe: Any) -> list[Any]:
    insts = universe.instruments
    return list(insts.values()) if isinstance(insts, dict) else list(insts)


def _is_finite(v: Any) -> bool:
    if v is None or isinstance(v, bool):
        return False
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def _months_range(start_ym: tuple[int, int], end_ym: tuple[int, int]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    y, m = start_ym
    ey, em = end_ym
    while (y, m) <= (ey, em):
        out.append((y, m))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def _strict_pre_holdout(bars: list[MarketBar]) -> list[MarketBar]:
    seen: dict[datetime, MarketBar] = {}
    for b in bars:
        ots = b.open_ts.astimezone(timezone.utc)
        cts = b.close_ts.astimezone(timezone.utc)
        if ots >= SWING_HOLDOUT_START or cts >= SWING_HOLDOUT_START:
            continue
        seen[ots] = b
    return [seen[k] for k in sorted(seen)]


def fetch_yahoo_long(meta: Any) -> tuple[list[MarketBar], dict[str, Any]]:
    itype = meta.instrument_type
    currency = getattr(meta, "currency", None) or "USD"
    if itype == InstrumentType.US_EQUITY:
        y_sym = meta.symbol.replace(".", "-")
        scale = 1.0
    elif itype == InstrumentType.BIST_EQUITY:
        y_sym = f"{meta.symbol}.IS"
        scale = 1.0
        currency = getattr(meta, "currency", None) or "TRY"
    elif itype == InstrumentType.COMMODITY_SPOT:
        if meta.instrument_id not in COMMODITY_YAHOO_MAP:
            return [], {"status": "SKIPPED", "reason": "missing_commodity_map"}
        y_sym, scale = COMMODITY_YAHOO_MAP[meta.instrument_id]
    else:
        return [], {"status": "SKIPPED", "reason": "unsupported_type"}

    sess = _session()
    all_bars: list[MarketBar] = []
    tf_counts: dict[str, int] = {}

    for tf, y_int, dur in (("1d", "1d", timedelta(days=1)), ("1w", "1wk", timedelta(days=7))):
        url = YAHOO_CHART_URL.format(symbol=urllib.parse.quote(y_sym, safe=""))
        params = {"interval": y_int, "period1": str(PERIOD1_2015), "period2": str(PERIOD2_HOLDOUT)}
        payload = None
        for attempt in range(4):
            try:
                resp = sess.get(url, params=params, timeout=25.0)
                if resp.status_code == 404 or (resp.status_code == 400 and "Data doesn't exist" in resp.text):
                    payload = None
                    break
                if resp.status_code in (429, 500, 502, 503, 504):
                    time.sleep(1.5 * (2**attempt))
                    continue
                if resp.status_code == 200:
                    payload = resp.json()
                    break
            except requests.RequestException:
                time.sleep(1.5 * (2**attempt))

        if not payload:
            tf_counts[tf] = 0
            continue
        results = (payload.get("chart") or {}).get("result") or []
        if not results:
            tf_counts[tf] = 0
            continue

        res = results[0]
        ts_list = res.get("timestamp") or []
        quote = ((res.get("indicators") or {}).get("quote") or [{}])[0]
        opens = quote.get("open") or []
        highs = quote.get("high") or []
        lows = quote.get("low") or []
        closes = quote.get("close") or []
        vols = quote.get("volume") or []

        tf_bars: list[MarketBar] = []
        for idx, ts_raw in enumerate(ts_list):
            if ts_raw is None:
                continue
            o = opens[idx] if idx < len(opens) else None
            h = highs[idx] if idx < len(highs) else None
            l = lows[idx] if idx < len(lows) else None
            c = closes[idx] if idx < len(closes) else None
            v = vols[idx] if idx < len(vols) else 0.0
            if not (_is_finite(o) and _is_finite(h) and _is_finite(l) and _is_finite(c)):
                continue
            o_f, h_f, l_f, c_f = float(o) * scale, float(h) * scale, float(l) * scale, float(c) * scale
            if o_f <= 0 or h_f <= 0 or l_f <= 0 or c_f <= 0 or h_f < l_f:
                continue
            v_f = float(v) if _is_finite(v) and float(v) >= 0 else 0.0
            open_dt = datetime.fromtimestamp(int(ts_raw), tz=timezone.utc)
            close_dt = open_dt + dur
            if close_dt >= SWING_HOLDOUT_START:
                continue
            tf_bars.append(
                MarketBar(
                    instrument_id=meta.instrument_id,
                    provider="yahoo_finance",
                    timeframe=tf,
                    open_ts=open_dt,
                    close_ts=close_dt,
                    available_ts=close_dt,
                    open=o_f,
                    high=h_f,
                    low=l_f,
                    close=c_f,
                    volume=v_f,
                    currency=currency,
                    adjustment_type="split_adjusted",
                    is_complete=True,
                    quality_flags=(),
                )
            )
        tf_bars = _strict_pre_holdout(tf_bars)
        tf_counts[tf] = len(tf_bars)
        all_bars.extend(tf_bars)

    status = "OK" if sum(tf_counts.values()) > 0 else "EMPTY"
    return all_bars, {"status": status, "yahoo_symbol": y_sym, "tf_counts": tf_counts}


def _fetch_binance_zip(market_path: str, sym: str, tf: str, y: int, m: int) -> list[list[Any]]:
    url = f"https://data.binance.vision/data/{market_path}/monthly/klines/{sym}/{tf}/{sym}-{tf}-{y:04d}-{m:02d}.zip"
    sess = _session()
    for attempt in range(3):
        try:
            resp = sess.get(url, timeout=20.0)
            if resp.status_code == 404:
                return []
            if resp.status_code in (429, 500, 502, 503, 504):
                time.sleep(1.0 * (2**attempt))
                continue
            if resp.status_code != 200:
                return []
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                names = zf.namelist()
                if not names:
                    return []
                raw_text = zf.read(names[0]).decode("utf-8", errors="replace")
                rows: list[list[Any]] = []
                for row in csv.reader(io.StringIO(raw_text)):
                    if not row or not row[0].strip().isdigit():
                        continue
                    rows.append(row)
                return rows
        except Exception:
            time.sleep(1.0 * (2**attempt))
    return []


def fetch_crypto_long(meta: Any) -> tuple[list[MarketBar], dict[str, Any]]:
    provider = getattr(meta, "provider", "")
    psym = getattr(meta, "provider_symbol", "") or f"{meta.symbol}USDT"
    if provider in ("binance_spot", "binance_public_spot"):
        market_path = "spot"
        sym = psym
    elif provider in ("binance_futures", "binance_usdm", "binance_public_um"):
        market_path = "futures/um"
        sym = psym
    else:
        return [], {"status": "SKIPPED", "reason": f"non_binance_provider:{provider}"}

    months = _months_range((2017, 8), (2026, 4))
    all_bars: list[MarketBar] = []
    tf_counts: dict[str, int] = {}

    for tf in ("4h", "1d", "1w"):
        raw_rows: list[list[Any]] = []
        with ThreadPoolExecutor(max_workers=8) as pool:
            futs = [pool.submit(_fetch_binance_zip, market_path, sym, tf, y, m) for y, m in months]
            for fut in as_completed(futs):
                r = fut.result()
                if r:
                    raw_rows.extend(r)
        if not raw_rows:
            tf_counts[tf] = 0
            continue
        raw_rows.sort(key=lambda r: int(r[0]))
        parsed = parse_binance_kline_rows(
            raw_rows,
            instrument_id=meta.instrument_id,
            timeframe=tf,
            provider=provider,
            currency=getattr(meta, "currency", "USDT") or "USDT",
        )
        cleaned = _strict_pre_holdout(parsed)
        tf_counts[tf] = len(cleaned)
        all_bars.extend(cleaned)

    status = "OK" if sum(tf_counts.values()) > 0 else "EMPTY"
    return all_bars, {"status": status, "binance_symbol": sym, "market_path": market_path, "tf_counts": tf_counts}


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="FAZ D3 — 2015-2026 Long History Free Ingest (< 2026-05-01).")
    p.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    p.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    p.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    return p.parse_args()


def main() -> None:
    args = parse_args()
    t0 = time.monotonic()

    universe = load_universe_config(args.universe, allow_fixture=False)
    instruments = _iter_instruments(universe)
    args.db.parent.mkdir(parents=True, exist_ok=True)
    db = SQLiteBarMarketDataAdapter(args.db, enforce_holdout_lock=True)

    yahoo_insts = [
        m for m in instruments
        if m.instrument_type in (InstrumentType.US_EQUITY, InstrumentType.BIST_EQUITY, InstrumentType.COMMODITY_SPOT)
    ]
    crypto_insts = [m for m in instruments if m not in yahoo_insts]

    per_instrument: dict[str, Any] = {}
    total_written = 0

    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = {pool.submit(fetch_yahoo_long, m): m for m in yahoo_insts}
            for fut in as_completed(futs):
                m = futs[fut]
                bars, info = fut.result()
                if bars:
                    total_written += db.upsert_bars(bars, reject_holdout=True)
                per_instrument[m.instrument_id] = info

        for m in crypto_insts:
            bars, info = fetch_crypto_long(m)
            if bars:
                total_written += db.upsert_bars(bars, reject_holdout=True)
            per_instrument[m.instrument_id] = info
    finally:
        db.close()

    report = {
        "phase": "FAZ_D3_LONG_INGEST",
        "generated_at_utc": _fmt_ts(datetime.now(timezone.utc)),
        "elapsed_seconds": round(time.monotonic() - t0, 3),
        "db_path": str(args.db),
        "holdout_lock_cutoff_utc": _fmt_ts(SWING_HOLDOUT_START),
        "notes": [
            "Yahoo Finance 1h/4h verisi ~730 gunle sinirli oldugundan BIST/ABD/Emtia 2015-2026 icin 1d & 1w indirildi.",
            "Binance Public Data Spot/USD-M 2017-08..2026-04 arasi 4h/1d/1w indirildi (listeleme oncesi aylar atlandi).",
        ],
        "instruments_total": len(instruments),
        "total_bars_upserted": total_written,
        "per_instrument": per_instrument,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"FAZ D3 COMPLETE in {report['elapsed_seconds']}s | upserted={total_written}")


if __name__ == "__main__":
    main()
