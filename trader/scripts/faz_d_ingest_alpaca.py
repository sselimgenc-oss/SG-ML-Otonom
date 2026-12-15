"""FAZ D2 — ABD-30 (Alpaca Basic) Tarihsel Veri İndirme (< 2026-05-01 Holdout Kilitli).

Gereksinimler:
- APCA_API_KEY_ID ve APCA_API_SECRET_KEY ortam değişkenleri (yoksa fail-closed durur).
- Resmi Alpaca Data v2 SIP feed (`adjustment=all`), 15 dk nedensellik gecikmeli
  `parse_alpaca_bars_payload` ile `trader/var/faz_d_bars.sqlite` deposuna kaydeder.
- Holdout sınırı (`>= 2026-05-01T00:00:00Z`) kesinlikle reddedilir.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import time
from pathlib import Path
from typing import Any

import requests

from trader_engine.instruments import load_universe_config
from trader_engine.marketdata.adapter import (
    MarketBar,
    SQLiteBarMarketDataAdapter,
    SWING_HOLDOUT_START,
    parse_alpaca_bars_payload,
)

ALPACA_BASE_URL = "https://data.alpaca.markets/v2/stocks"
START_ISO = "2024-01-01T00:00:00Z"
END_ISO = "2026-04-30T23:59:59Z"


def aggregate_1h_to_4h(bars_1h: list[MarketBar], instrument_id: str) -> list[MarketBar]:
    """1h barlarından deterministik 4h UTC pencere barları üretir (nedensellik korunur)."""
    buckets: dict[dt.datetime, list[MarketBar]] = {}
    for b in sorted(bars_1h, key=lambda x: x.open_ts):
        if b.close_ts >= SWING_HOLDOUT_START:
            continue
        bucket_hour = (b.open_ts.hour // 4) * 4
        b_open = b.open_ts.replace(hour=bucket_hour, minute=0, second=0, microsecond=0)
        buckets.setdefault(b_open, []).append(b)

    out: list[MarketBar] = []
    for b_open, grp in sorted(buckets.items()):
        b_close = b_open + dt.timedelta(hours=4)
        if b_close >= SWING_HOLDOUT_START:
            continue
        avail = max(x.available_ts for x in grp)
        out.append(
            MarketBar(
                instrument_id=instrument_id,
                provider=grp[0].provider,
                timeframe="4h",
                open_ts=b_open,
                close_ts=b_close,
                available_ts=avail,
                open=grp[0].open,
                high=max(x.high for x in grp),
                low=min(x.low for x in grp),
                close=grp[-1].close,
                volume=sum(x.volume for x in grp),
                currency=grp[0].currency,
                adjustment_type=grp[0].adjustment_type,
                is_complete=True,
                quality_flags=grp[0].quality_flags,
            )
        )
    return out


def fetch_alpaca_bars(
    session: requests.Session,
    *,
    symbol: str,
    alpaca_tf: str,
    start_iso: str = START_ISO,
    end_iso: str = END_ISO,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    page_token: str | None = None
    url = f"{ALPACA_BASE_URL}/{symbol}/bars"
    while True:
        params: dict[str, Any] = {
            "timeframe": alpaca_tf,
            "start": start_iso,
            "end": end_iso,
            "limit": 10000,
            "adjustment": "all",
            "feed": "sip",
            "sort": "asc",
        }
        if page_token:
            params["page_token"] = page_token
        resp = session.get(url, params=params, timeout=30)
        if resp.status_code == 404 or resp.status_code == 422:
            return []
        resp.raise_for_status()
        payload = resp.json()
        batch = payload.get("bars") or []
        rows.extend(batch)
        page_token = payload.get("next_page_token")
        if not page_token:
            break
    return rows


def run_ingest(
    *,
    db_path: Path,
    universe_path: Path,
    out_report: Path,
) -> dict[str, Any]:
    key_id = os.environ.get("APCA_API_KEY_ID", "").strip()
    secret = os.environ.get("APCA_API_SECRET_KEY", "").strip()
    if not key_id or not secret:
        raise SystemExit("FAIL-CLOSED: APCA_API_KEY_ID ve APCA_API_SECRET_KEY ortam değişkenleri gereklidir.")

    universe = load_universe_config(universe_path, allow_fixture=False)
    us_metas = [m for m in universe.instruments if m.provider == "alpaca_basic"]

    session = requests.Session()
    session.headers.update({
        "APCA-API-KEY-ID": key_id,
        "APCA-API-SECRET-KEY": secret,
    })

    db = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    results: list[dict[str, Any]] = []
    total_bars = 0

    try:
        for meta in us_metas:
            counts: dict[str, int] = {}
            bars_1h: list[MarketBar] = []
            for alpaca_tf, norm_tf in (("1Hour", "1h"), ("1Day", "1d"), ("1Week", "1w")):
                raw = fetch_alpaca_bars(session, symbol=meta.provider_symbol, alpaca_tf=alpaca_tf)
                parsed = [
                    b for b in parse_alpaca_bars_payload(
                        raw, instrument_id=meta.instrument_id, timeframe=norm_tf, feed="sip", adjustment="all",
                    )
                    if b.close_ts < SWING_HOLDOUT_START
                ]
                if norm_tf == "1h":
                    bars_1h = parsed
                counts[norm_tf] = db.upsert_bars(parsed) if parsed else 0
                time.sleep(0.15)

            bars_4h = aggregate_1h_to_4h(bars_1h, meta.instrument_id)
            counts["4h"] = db.upsert_bars(bars_4h) if bars_4h else 0

            inst_total = sum(counts.values())
            total_bars += inst_total
            results.append({
                "instrument_id": meta.instrument_id,
                "provider_symbol": meta.provider_symbol,
                "counts": counts,
                "total": inst_total,
            })
            print(f"[ALPACA] {meta.instrument_id:<22} -> {counts}")
    finally:
        db.close()

    report = {
        "phase": "FAZ_D2_ALPACA_US30",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "holdout_cutoff_utc": SWING_HOLDOUT_START.isoformat(),
        "instruments_processed": len(results),
        "total_bars_upserted": total_bars,
        "details": results,
    }
    out_report.parent.mkdir(parents=True, exist_ok=True)
    out_report.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> None:
    p = argparse.ArgumentParser(description="FAZ D2 Alpaca US-30 Ingestion")
    p.add_argument("--db", type=Path, default=Path("trader/var/faz_d_bars.sqlite"))
    p.add_argument("--universe", type=Path, default=Path("trader/config/universe.production.json"))
    p.add_argument("--out-report", type=Path, default=Path("trader/docs/devir/FAZ_D2_ALPACA_REPORT.json"))
    args = p.parse_args()
    rep = run_ingest(db_path=args.db, universe_path=args.universe, out_report=args.out_report)
    print(f"ALPACA INGESTION COMPLETE: instruments={rep['instruments_processed']} total_bars={rep['total_bars_upserted']}")


if __name__ == "__main__":
    main()
