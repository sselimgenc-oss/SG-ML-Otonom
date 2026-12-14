#!/usr/bin/env python3
# trader/scripts/faz_d_ingest_yahoo.py
from __future__ import annotations

import argparse
import json
import math
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from trader_engine.instruments import AssetClass, InstrumentType, load_universe_config
from trader_engine.marketdata.adapter import (
    SWING_HOLDOUT_START,
    MarketBar,
    SQLiteBarMarketDataAdapter,
)

DEFAULT_UNIVERSE_PATH = Path("trader/config/universe.production.json")
DEFAULT_DB_PATH = Path("trader/var/faz_d_bars.sqlite")
DEFAULT_REPORT_PATH = Path("trader/docs/devir/FAZ_D2_YAHOO_REPORT.json")

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
YAHOO_PROVIDER = "yahoo_finance"

PERIOD1_1H = int(datetime(2024, 12, 20, 0, 0, tzinfo=timezone.utc).timestamp())
PERIOD1_DAILY = int(datetime(2024, 1, 1, 0, 0, tzinfo=timezone.utc).timestamp())
PERIOD2_HOLDOUT = int(datetime(2026, 5, 1, 0, 0, tzinfo=timezone.utc).timestamp())

SUPPORTED_TYPES = {
    InstrumentType.BIST_EQUITY,
    InstrumentType.US_EQUITY,
    InstrumentType.COMMODITY_SPOT,
}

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

YAHOO_TIMEFRAMES: tuple[tuple[str, str, int, int, timedelta], ...] = (
    ("1h", "1h", PERIOD1_1H, PERIOD2_HOLDOUT, timedelta(hours=1)),
    ("1d", "1d", PERIOD1_DAILY, PERIOD2_HOLDOUT, timedelta(days=1)),
    ("1w", "1wk", PERIOD1_DAILY, PERIOD2_HOLDOUT, timedelta(days=7)),
)


def _format_iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _iter_instruments(universe: Any) -> list[Any]:
    instruments = universe.instruments
    if isinstance(instruments, dict):
        return list(instruments.values())
    return list(instruments)


def _is_valid_number(value: Any) -> bool:
    if value is None:
        return False
    try:
        num = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(num)


def resolve_yahoo_mapping(meta: Any) -> tuple[str, float, str]:
    currency = getattr(meta, "currency", None)
    if meta.instrument_type == InstrumentType.US_EQUITY:
        yahoo_sym = meta.symbol.replace(".", "-")
        return yahoo_sym, 1.0, currency or "USD"
    if meta.instrument_type == InstrumentType.BIST_EQUITY:
        yahoo_sym = f"{meta.symbol}.IS"
        return yahoo_sym, 1.0, currency or "TRY"
    if meta.instrument_type == InstrumentType.COMMODITY_SPOT:
        if meta.instrument_id not in COMMODITY_YAHOO_MAP:
            raise KeyError(f"Missing Yahoo commodity mapping for {meta.instrument_id}")
        yahoo_sym, price_scale = COMMODITY_YAHOO_MAP[meta.instrument_id]
        return yahoo_sym, price_scale, currency or "USD"
    raise ValueError(f"Unsupported instrument type: {meta.instrument_type}")


def fetch_yahoo_chart(
    session: requests.Session,
    yahoo_sym: str,
    interval: str,
    period1: int,
    period2: int,
    *,
    max_retries: int = 5,
    timeout: float = 30.0,
) -> dict[str, Any] | None:
    url = YAHOO_CHART_URL.format(symbol=urllib.parse.quote(yahoo_sym, safe=""))
    params = {
        "interval": interval,
        "period1": str(period1),
        "period2": str(period2),
    }

    for attempt in range(max_retries):
        try:
            resp = session.get(url, params=params, timeout=timeout)
        except requests.RequestException as exc:
            if attempt < max_retries - 1:
                time.sleep(min(30.0, 1.5 * (2**attempt)))
                continue
            raise RuntimeError(f"Network error for {yahoo_sym} ({interval}): {exc}") from exc

        if resp.status_code == 404:
            return None

        if resp.status_code in (429, 500, 502, 503, 504):
            if attempt < max_retries - 1:
                retry_after = resp.headers.get("Retry-After")
                sleep_s = (
                    float(retry_after)
                    if retry_after and retry_after.isdigit()
                    else min(60.0, 2.0 * (2**attempt))
                )
                time.sleep(sleep_s)
                continue
            raise RuntimeError(f"HTTP {resp.status_code} for {yahoo_sym} ({interval}): {resp.text[:300]}")

        if resp.status_code != 200:
            if resp.status_code == 400 and "Data doesn't exist" in resp.text:
                return None
            raise RuntimeError(f"HTTP {resp.status_code} for {yahoo_sym} ({interval}): {resp.text[:300]}")

        payload = resp.json()
        chart = payload.get("chart") or {}
        if chart.get("error"):
            return None
        results = chart.get("result") or []
        if not results:
            return None
        return results[0]

    return None


def parse_yahoo_result_to_bars(
    result: dict[str, Any] | None,
    *,
    instrument_id: str,
    timeframe: str,
    bar_duration: timedelta,
    price_scale: float,
    currency: str,
) -> tuple[list[MarketBar], int, int]:
    if not result:
        return [], 0, 0

    timestamps = result.get("timestamp") or []
    quotes = ((result.get("indicators") or {}).get("quote") or [{}])[0]
    opens = quotes.get("open") or []
    highs = quotes.get("high") or []
    lows = quotes.get("low") or []
    closes = quotes.get("close") or []
    volumes = quotes.get("volume") or []

    deduped: dict[datetime, MarketBar] = {}
    dropped_invalid = 0
    dropped_holdout = 0

    for idx, ts_raw in enumerate(timestamps):
        if ts_raw is None:
            dropped_invalid += 1
            continue

        o_raw = opens[idx] if idx < len(opens) else None
        h_raw = highs[idx] if idx < len(highs) else None
        l_raw = lows[idx] if idx < len(lows) else None
        c_raw = closes[idx] if idx < len(closes) else None
        v_raw = volumes[idx] if idx < len(volumes) else None

        if not (
            _is_valid_number(o_raw)
            and _is_valid_number(h_raw)
            and _is_valid_number(l_raw)
            and _is_valid_number(c_raw)
        ):
            dropped_invalid += 1
            continue

        open_ts = datetime.fromtimestamp(int(ts_raw), tz=timezone.utc)
        close_ts = open_ts + bar_duration
        if close_ts >= SWING_HOLDOUT_START:
            dropped_holdout += 1
            continue

        vol_val = float(v_raw) if _is_valid_number(v_raw) else 0.0
        deduped[open_ts] = MarketBar(
            instrument_id=instrument_id,
            provider=YAHOO_PROVIDER,
            timeframe=timeframe,
            open_ts=open_ts,
            close_ts=close_ts,
            available_ts=close_ts,
            open=float(o_raw) * price_scale,
            high=float(h_raw) * price_scale,
            low=float(l_raw) * price_scale,
            close=float(c_raw) * price_scale,
            volume=vol_val,
            currency=currency,
            adjustment_type="total_return",
            is_complete=True,
            quality_flags=(),
        )

    bars = [deduped[k] for k in sorted(deduped.keys())]
    return bars, dropped_invalid, dropped_holdout


def derive_4h_bars(bars_1h: list[MarketBar]) -> tuple[list[MarketBar], int]:
    buckets: dict[datetime, list[MarketBar]] = {}
    for bar in sorted(bars_1h, key=lambda b: b.open_ts):
        bucket_open = bar.open_ts.replace(
            hour=(bar.open_ts.hour // 4) * 4,
            minute=0,
            second=0,
            microsecond=0,
        )
        buckets.setdefault(bucket_open, []).append(bar)

    derived: list[MarketBar] = []
    dropped_holdout = 0
    for bucket_open in sorted(buckets.keys()):
        bucket_close = bucket_open + timedelta(hours=4)
        if bucket_close >= SWING_HOLDOUT_START:
            dropped_holdout += 1
            continue
        group = buckets[bucket_open]
        first_bar = group[0]
        last_bar = group[-1]
        derived.append(
            MarketBar(
                instrument_id=first_bar.instrument_id,
                provider=first_bar.provider,
                timeframe="4h",
                open_ts=bucket_open,
                close_ts=bucket_close,
                available_ts=bucket_close,
                open=first_bar.open,
                high=max(b.high for b in group),
                low=min(b.low for b in group),
                close=last_bar.close,
                volume=sum(b.volume for b in group),
                currency=first_bar.currency,
                adjustment_type="total_return",
                is_complete=True,
                quality_flags=(),
            )
        )
    return derived, dropped_holdout


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingest Yahoo Finance bars for Faz D.")
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--sleep", type=float, default=0.15)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    universe = load_universe_config(args.universe, allow_fixture=False)
    targets = [
        m
        for m in _iter_instruments(universe)
        if m.asset_class != AssetClass.CRYPTO and m.instrument_type in SUPPORTED_TYPES
    ]

    args.db.parent.mkdir(parents=True, exist_ok=True)
    db = SQLiteBarMarketDataAdapter(args.db, enforce_holdout_lock=True)

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})

    started_at = datetime.now(timezone.utc)
    instrument_reports: list[dict[str, Any]] = []
    totals = {"upserted": 0, "dropped_invalid": 0, "dropped_holdout": 0, "errors": 0}
    total_targets = len(targets)

    try:
        for idx, meta in enumerate(targets, start=1):
            yahoo_sym, price_scale, currency = resolve_yahoo_mapping(meta)
            inst_report: dict[str, Any] = {
                "instrument_id": meta.instrument_id,
                "symbol": meta.symbol,
                "instrument_type": meta.instrument_type.value,
                "yahoo_symbol": yahoo_sym,
                "price_scale": price_scale,
                "currency": currency,
                "timeframes": {},
                "errors": [],
            }
            bars_1h: list[MarketBar] = []

            for canonical_tf, yahoo_interval, p1, p2, bar_dur in YAHOO_TIMEFRAMES:
                try:
                    result = fetch_yahoo_chart(session, yahoo_sym, yahoo_interval, p1, p2)
                    bars, dropped_invalid, dropped_holdout = parse_yahoo_result_to_bars(
                        result,
                        instrument_id=meta.instrument_id,
                        timeframe=canonical_tf,
                        bar_duration=bar_dur,
                        price_scale=price_scale,
                        currency=currency,
                    )
                    if canonical_tf == "1h":
                        bars_1h = bars
                    if bars:
                        db.upsert_bars(bars)

                    inst_report["timeframes"][canonical_tf] = {
                        "upserted": len(bars),
                        "dropped_invalid": dropped_invalid,
                        "dropped_holdout": dropped_holdout,
                        "first_close_ts": _format_iso_utc(bars[0].close_ts) if bars else None,
                        "last_close_ts": _format_iso_utc(bars[-1].close_ts) if bars else None,
                    }
                    totals["upserted"] += len(bars)
                    totals["dropped_invalid"] += dropped_invalid
                    totals["dropped_holdout"] += dropped_holdout
                except Exception as exc:
                    inst_report["errors"].append({"timeframe": canonical_tf, "error": str(exc)})
                    totals["errors"] += 1

                if args.sleep > 0:
                    time.sleep(args.sleep)

            try:
                bars_4h, dropped_holdout_4h = derive_4h_bars(bars_1h)
                if bars_4h:
                    db.upsert_bars(bars_4h)

                inst_report["timeframes"]["4h"] = {
                    "derived_from": "1h",
                    "upserted": len(bars_4h),
                    "dropped_invalid": 0,
                    "dropped_holdout": dropped_holdout_4h,
                    "first_close_ts": _format_iso_utc(bars_4h[0].close_ts) if bars_4h else None,
                    "last_close_ts": _format_iso_utc(bars_4h[-1].close_ts) if bars_4h else None,
                }
                totals["upserted"] += len(bars_4h)
                totals["dropped_holdout"] += dropped_holdout_4h
            except Exception as exc:
                inst_report["errors"].append({"timeframe": "4h", "error": str(exc)})
                totals["errors"] += 1

            tf_counts = {
                tf: inst_report["timeframes"].get(tf, {}).get("upserted", 0)
                for tf in ("1h", "4h", "1d", "1w")
            }
            err_suffix = f" errors={len(inst_report['errors'])}" if inst_report["errors"] else ""
            print(
                f"[{idx:02d}/{total_targets:02d}] {meta.instrument_id} ({yahoo_sym}, scale={price_scale}) -> "
                f"1h={tf_counts['1h']} 4h={tf_counts['4h']} 1d={tf_counts['1d']} 1w={tf_counts['1w']}{err_suffix}",
                flush=True,
            )
            instrument_reports.append(inst_report)
    finally:
        db.close()

    finished_at = datetime.now(timezone.utc)
    report = {
        "script": "faz_d_ingest_yahoo.py",
        "started_at": _format_iso_utc(started_at),
        "finished_at": _format_iso_utc(finished_at),
        "duration_seconds": round((finished_at - started_at).total_seconds(), 3),
        "universe_path": str(args.universe),
        "db_path": str(args.db),
        "holdout_start": _format_iso_utc(SWING_HOLDOUT_START),
        "instrument_count": len(targets),
        "totals": totals,
        "instruments": instrument_reports,
    }

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
