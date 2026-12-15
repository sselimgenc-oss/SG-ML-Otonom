"""FAZ D — Anahtarsiz Kripto 29 Tarihsel Veri Indirme Hattı (< 2026-05-01 Holdout Kilitli).

Resmi ve TOS-uyumlu ucretsiz kaynaklardan 29 kripto enstrumanin 1h/4h/1d/1w barlarini
SQLiteBarMarketDataAdapter deposuna (trader/var/faz_d_bars.sqlite) idempotent yazar:
- Binance Public Data Spot (23 coin, GRAMUSDT -> pre-rename TONUSDT fallback)
- Binance Public Data USD-M Perpetual (3 coin: HYPEUSDT, CCUSDT, PIEVERSEUSDT)
- OKX V5 Public History Candles (2 coin: LEO-USDT, CRO-USDT)
- KuCoin Public Candles (1 coin: XMR-USDT)
"""
from __future__ import annotations

import csv
import io
import json
import sqlite3
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from trader_engine.instruments import AssetClass, InstrumentMetadata, load_universe_config
from trader_engine.marketdata.adapter import (
    MarketBar,
    SQLiteBarMarketDataAdapter,
    SWING_HOLDOUT_START,
    parse_binance_kline_rows,
    parse_kucoin_candle_rows,
    parse_okx_candle_rows,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
TRADER_DIR = REPO_ROOT / "trader"
UNIVERSE_PATH = TRADER_DIR / "config" / "universe.production.json"
DEFAULT_DB_PATH = TRADER_DIR / "var" / "faz_d_bars.sqlite"
REPORT_PATH = TRADER_DIR / "docs" / "devir" / "FAZ_D_INGEST_REPORT.json"

_TLS = threading.local()

_TF_SECONDS = {
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
    "1w": 604800,
}

_OKX_BAR_MAP = {
    "1h": "1H",
    "4h": "4H",
    "1d": "1Dutc",
    "1w": "1Wutc",
}

_KUCOIN_TYPE_MAP = {
    "1h": "1hour",
    "4h": "4hour",
    "1d": "1day",
    "1w": "1week",
}


def _session() -> requests.Session:
    s = getattr(_TLS, "session", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": "SG-ML-Otonom/FAZ-D"})
        _TLS.session = s
    return s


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


def _strict_pre_holdout(bars: list[MarketBar], start_utc: datetime) -> list[MarketBar]:
    seen: dict[datetime, MarketBar] = {}
    for b in bars:
        ots = b.open_ts.astimezone(timezone.utc)
        cts = b.close_ts.astimezone(timezone.utc)
        if ots < start_utc:
            continue
        if ots >= SWING_HOLDOUT_START or cts >= SWING_HOLDOUT_START:
            continue
        seen[ots] = b
    return [seen[k] for k in sorted(seen)]


def _aggregate_daily_to_weekly(
    daily_bars: list[MarketBar],
    *,
    instrument_id: str,
    provider: str,
    currency: str,
) -> list[MarketBar]:
    buckets: dict[datetime, list[MarketBar]] = {}
    for b in daily_bars:
        ots = b.open_ts.astimezone(timezone.utc)
        week_start = (ots - timedelta(days=ots.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        buckets.setdefault(week_start, []).append(b)

    out: list[MarketBar] = []
    for ws in sorted(buckets):
        we = ws + timedelta(days=7)
        if we >= SWING_HOLDOUT_START:
            continue
        chunk = sorted(buckets[ws], key=lambda x: x.open_ts)
        if len(chunk) < 7:
            continue
        out.append(
            MarketBar(
                instrument_id=instrument_id,
                provider=provider,
                timeframe="1w",
                open_ts=ws,
                close_ts=we,
                available_ts=we,
                open=chunk[0].open,
                high=max(x.high for x in chunk),
                low=min(x.low for x in chunk),
                close=chunk[-1].close,
                volume=sum(x.volume for x in chunk),
                currency=currency,
                adjustment_type="raw",
                is_complete=True,
                quality_flags=("aggregated_from_1d",),
            )
        )
    return out


def _download_binance_zip(url: str) -> list[list[str]] | None:
    s = _session()
    for attempt in range(3):
        try:
            r = s.get(url, timeout=(5, 15))
            if r.status_code == 404:
                return None
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(0.5 * (attempt + 1))
                continue
            r.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
                names = zf.namelist()
                if not names:
                    return None
                raw_txt = zf.read(names[0]).decode("utf-8", errors="replace")
            rows: list[list[str]] = []
            for row in csv.reader(io.StringIO(raw_txt)):
                if not row or not row[0].strip().isdigit():
                    continue
                rows.append(row)
            return rows
        except requests.RequestException:
            if attempt == 2:
                return None
            time.sleep(0.5 * (attempt + 1))
    return None


def _fetch_binance_tf(inst: InstrumentMetadata, tf: str, months: list[tuple[int, int]], start_utc: datetime) -> tuple[list[MarketBar], str]:
    market_path = "futures/um" if inst.provider == "binance_public_um" else "spot"
    candidates = [inst.provider_symbol]
    if inst.provider_symbol == "GRAMUSDT":
        candidates.append("TONUSDT")

    used_sym = inst.provider_symbol
    all_rows: list[list[str]] = []
    for y, m in months:
        rows = None
        for cand in candidates:
            url = f"https://data.binance.vision/data/{market_path}/monthly/klines/{cand}/{tf}/{cand}-{tf}-{y:04d}-{m:02d}.zip"
            rows = _download_binance_zip(url)
            if rows:
                used_sym = cand
                break
        if rows:
            all_rows.extend(rows)

    bars = parse_binance_kline_rows(
        all_rows,
        instrument_id=inst.instrument_id,
        timeframe=tf,
        currency=inst.quote_currency.value,
        provider=inst.provider,
    )
    return _strict_pre_holdout(bars, start_utc), used_sym


def _fetch_okx_tf(inst: InstrumentMetadata, tf: str, start_utc: datetime) -> list[MarketBar]:
    s = _session()
    bar_code = _OKX_BAR_MAP[tf]
    start_ms = int(start_utc.timestamp() * 1000)
    cursor_ms = int(SWING_HOLDOUT_START.timestamp() * 1000)
    collected: list[list[Any]] = []
    seen_ts: set[int] = set()

    for _ in range(250):
        params = {"instId": inst.provider_symbol, "bar": bar_code, "after": str(cursor_ms), "limit": "100"}
        resp_json = None
        for attempt in range(4):
            try:
                r = s.get("https://www.okx.com/api/v5/market/history-candles", params=params, timeout=(5, 10))
                if r.status_code == 429 or r.status_code >= 500:
                    time.sleep(0.4 * (attempt + 1))
                    continue
                r.raise_for_status()
                resp_json = r.json()
                break
            except requests.RequestException:
                time.sleep(0.4 * (attempt + 1))
        if not resp_json or resp_json.get("code") != "0":
            break
        data = resp_json.get("data") or []
        if not data:
            break
        page_min = None
        added = 0
        for row in data:
            ts = int(row[0])
            if page_min is None or ts < page_min:
                page_min = ts
            if ts not in seen_ts:
                seen_ts.add(ts)
                collected.append(row)
                added += 1
        if page_min is None or page_min <= start_ms or added == 0 or page_min >= cursor_ms:
            break
        cursor_ms = page_min
        time.sleep(0.12)

    bars = parse_okx_candle_rows(
        collected,
        instrument_id=inst.instrument_id,
        timeframe=tf,
        currency=inst.quote_currency.value,
        provider=inst.provider,
    )
    return _strict_pre_holdout(bars, start_utc)


def _fetch_kucoin_tf(inst: InstrumentMetadata, tf: str, start_utc: datetime) -> list[MarketBar]:
    s = _session()
    ktype = _KUCOIN_TYPE_MAP[tf]
    tf_sec = _TF_SECONDS[tf]
    start_sec = int(start_utc.timestamp())
    end_sec = int(SWING_HOLDOUT_START.timestamp()) - 1
    chunk_span = 1400 * tf_sec

    collected: list[list[Any]] = []
    seen_ts: set[int] = set()
    cur_end = end_sec
    empty_streak = 0

    while cur_end >= start_sec:
        cur_start = max(start_sec, cur_end - chunk_span)
        params = {"symbol": inst.provider_symbol, "type": ktype, "startAt": str(cur_start), "endAt": str(cur_end)}
        resp_json = None
        for attempt in range(4):
            try:
                r = s.get("https://api.kucoin.com/api/v1/market/candles", params=params, timeout=(5, 10))
                if r.status_code == 429 or r.status_code >= 500:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                r.raise_for_status()
                resp_json = r.json()
                break
            except requests.RequestException:
                time.sleep(0.5 * (attempt + 1))
        data = (resp_json or {}).get("data") or []
        if not data:
            empty_streak += 1
            if empty_streak >= 3:
                break
            cur_end = cur_start - 1
            time.sleep(0.12)
            continue

        empty_streak = 0
        for row in data:
            ts = int(row[0])
            if ts not in seen_ts:
                seen_ts.add(ts)
                collected.append(row)
        cur_end = cur_start - 1
        time.sleep(0.12)

    bars = parse_kucoin_candle_rows(
        collected,
        instrument_id=inst.instrument_id,
        timeframe=tf,
        currency=inst.quote_currency.value,
        provider=inst.provider,
    )
    return _strict_pre_holdout(bars, start_utc)


def _ingest_one_instrument(inst: InstrumentMetadata) -> dict[str, Any]:
    start_1h = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
    start_htf = datetime(2024, 5, 1, 0, 0, tzinfo=timezone.utc)
    months_1h = _months_range((2025, 1), (2026, 4))
    months_htf = _months_range((2024, 5), (2026, 4))

    bars_by_tf: dict[str, list[MarketBar]] = {}
    used_symbol = inst.provider_symbol

    if inst.provider in ("binance_public_spot", "binance_public_um"):
        for tf, months, st in (
            ("1h", months_1h, start_1h),
            ("4h", months_htf, start_htf),
            ("1d", months_htf, start_htf),
            ("1w", months_htf, start_htf),
        ):
            bars, sym = _fetch_binance_tf(inst, tf, months, st)
            if sym != inst.provider_symbol:
                used_symbol = sym
            bars_by_tf[tf] = bars
        if not bars_by_tf["1w"] and bars_by_tf["1d"]:
            bars_by_tf["1w"] = _aggregate_daily_to_weekly(
                bars_by_tf["1d"],
                instrument_id=inst.instrument_id,
                provider=inst.provider,
                currency=inst.quote_currency.value,
            )
    elif inst.provider == "okx_public":
        for tf, st in (("1h", start_1h), ("4h", start_htf), ("1d", start_htf), ("1w", start_htf)):
            bars_by_tf[tf] = _fetch_okx_tf(inst, tf, st)
    elif inst.provider == "kucoin_public":
        for tf, st in (("1h", start_1h), ("4h", start_htf), ("1d", start_htf), ("1w", start_htf)):
            bars_by_tf[tf] = _fetch_kucoin_tf(inst, tf, st)
    else:
        raise ValueError(f"Desteklenmeyen kripto saglayicisi: {inst.provider}")

    return {
        "instrument": inst,
        "resolved_provider_symbol": used_symbol,
        "bars_by_tf": bars_by_tf,
    }


def main() -> int:
    u = load_universe_config(UNIVERSE_PATH, allow_fixture=False)
    cryptos = [inst for inst in u.instruments if inst.asset_class == AssetClass.CRYPTO]
    assert len(cryptos) == 29, f"Beklenen 29 kripto yerine {len(cryptos)}"

    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        futs = {pool.submit(_ingest_one_instrument, inst): inst.instrument_id for inst in cryptos}
        for fut in as_completed(futs):
            res = fut.result()
            inst = res["instrument"]
            counts = {tf: len(b) for tf, b in res["bars_by_tf"].items()}
            print(f"[OK] {inst.instrument_id:28s} ({res['resolved_provider_symbol']:12s}) -> {counts}", flush=True)
            results.append(res)

    results.sort(key=lambda r: r["instrument"].instrument_id)

    DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    store = SQLiteBarMarketDataAdapter(DEFAULT_DB_PATH, enforce_holdout_lock=True)
    total_bars_written = 0
    summary_rows: list[dict[str, Any]] = []
    try:
        for res in results:
            inst = res["instrument"]
            tf_summary: dict[str, Any] = {}
            for tf in ("1h", "4h", "1d", "1w"):
                bars = res["bars_by_tf"][tf]
                if bars:
                    total_bars_written += store.upsert_bars(bars, reject_holdout=True)
                tf_summary[tf] = {
                    "count": len(bars),
                    "min_open_ts": bars[0].open_ts.isoformat() if bars else None,
                    "max_close_ts": bars[-1].close_ts.isoformat() if bars else None,
                }
            summary_rows.append(
                {
                    "instrument_id": inst.instrument_id,
                    "provider": inst.provider,
                    "resolved_provider_symbol": res["resolved_provider_symbol"],
                    "timeframes": tf_summary,
                }
            )
    finally:
        store.close()

    # Bagimsiz SQL holdout denetimi
    con = sqlite3.connect(str(DEFAULT_DB_PATH))
    try:
        max_ots, max_cts, total_rows = con.execute(
            "SELECT MAX(open_ts), MAX(close_ts), COUNT(*) FROM market_bars"
        ).fetchone()
    finally:
        con.close()

    assert max_ots is not None and max_ots < SWING_HOLDOUT_START.isoformat(), f"Holdout ihlali open_ts: {max_ots}"
    assert max_cts is not None and max_cts < SWING_HOLDOUT_START.isoformat(), f"Holdout ihlali close_ts: {max_cts}"

    report = {
        "schema": "faz-d-ingest-report/1",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "holdout_cutoff_utc": SWING_HOLDOUT_START.isoformat(),
        "crypto_count": len(summary_rows),
        "crypto_nonzero_count": sum(1 for r in summary_rows if any(v["count"] > 0 for v in r["timeframes"].values())),
        "total_bars_written": total_bars_written,
        "db_total_rows": int(total_rows),
        "db_max_open_ts": max_ots,
        "db_max_close_ts": max_cts,
        "instruments": summary_rows,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"\nINGESTION COMPLETE: coins={report['crypto_nonzero_count']}/{report['crypto_count']} "
        f"bars={total_rows} max_open={max_ots} max_close={max_cts}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
