"""FAZ D2 — Emtia-9 (OANDA v20 Practice) Tarihsel Veri İndirme (< 2026-05-01 Holdout Kilitli).

Gereksinimler:
- OANDA_API_TOKEN ortam değişkeni (yoksa fail-closed durur).
- Resmi OANDA Practice API v3 üzerinden H1/H4/D/W mumlarını `parse_oanda_candles_payload`
  ile `trader/var/faz_d_bars.sqlite` deposuna kaydeder.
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

from trader_engine.instruments import AssetClass, load_universe_config
from trader_engine.marketdata.adapter import (
    SQLiteBarMarketDataAdapter,
    SWING_HOLDOUT_START,
    parse_oanda_candles_payload,
)

OANDA_BASE_URL = "https://api-fxpractice.oanda.com/v3/instruments"
START_TS = dt.datetime(2024, 1, 1, 0, 0, tzinfo=dt.timezone.utc)
END_TS = SWING_HOLDOUT_START - dt.timedelta(seconds=1)

# Resmi 9 emtianın OANDA v20 Practice enstrüman eşlemesi (Coffee OANDA'da olmayabilir; 404/400 -> skip + rapor)
OANDA_COMMODITY_SYMBOL_MAP: dict[str, str] = {
    "GLOBAL:XAUUSD:SPOT": "XAU_USD",
    "GLOBAL:XAGUSD:SPOT": "XAG_USD",
    "GLOBAL:UKOIL:SPOT": "BCO_USD",
    "GLOBAL:NATURALGAS:SPOT": "NATGAS_USD",
    "GLOBAL:PALLADIUM:SPOT": "XPD_USD",
    "GLOBAL:PLATINUM:SPOT": "XPT_USD",
    "GLOBAL:WHEAT:SPOT": "WHEAT_USD",
    "GLOBAL:COPPER:SPOT": "XCU_USD",
    "GLOBAL:COFFEE:SPOT": "COFFEE_USD",
}

GRANULARITY_STEP: dict[str, tuple[str, dt.timedelta]] = {
    "H1": ("1h", dt.timedelta(hours=1)),
    "H4": ("4h", dt.timedelta(hours=4)),
    "D": ("1d", dt.timedelta(days=1)),
    "W": ("1w", dt.timedelta(days=7)),
}


def fetch_oanda_candles(
    session: requests.Session,
    *,
    oanda_symbol: str,
    granularity: str,
    start_ts: dt.datetime = START_TS,
    end_ts: dt.datetime = END_TS,
) -> list[dict[str, Any]]:
    _, step = GRANULARITY_STEP[granularity]
    url = f"{OANDA_BASE_URL}/{oanda_symbol}/candles"
    cur = start_ts
    all_candles: list[dict[str, Any]] = []
    seen_times: set[str] = set()

    while cur < end_ts:
        params = {
            "price": "M",
            "granularity": granularity,
            "from": cur.isoformat().replace("+00:00", "Z"),
            "count": 5000,
        }
        resp = session.get(url, params=params, timeout=30)
        if resp.status_code in (400, 404):
            return []
        resp.raise_for_status()
        candles = resp.json().get("candles") or []
        if not candles:
            break
        added = 0
        last_ts = cur
        for c in candles:
            t_str = str(c.get("time", ""))
            if not t_str or t_str in seen_times:
                continue
            t_dt = dt.datetime.fromisoformat(t_str.replace("Z", "+00:00"))
            if t_dt > end_ts:
                continue
            seen_times.add(t_str)
            all_candles.append(c)
            last_ts = max(last_ts, t_dt)
            added += 1
        if added == 0 or len(candles) < 5000:
            break
        cur = last_ts + step
        time.sleep(0.1)
    return all_candles


def run_ingest(
    *,
    db_path: Path,
    universe_path: Path,
    out_report: Path,
) -> dict[str, Any]:
    token = os.environ.get("OANDA_API_TOKEN", "").strip()
    if not token:
        raise SystemExit("FAIL-CLOSED: OANDA_API_TOKEN ortam değişkeni gereklidir.")

    universe = load_universe_config(universe_path, allow_fixture=False)
    commodities = [m for m in universe.instruments if m.asset_class == AssetClass.COMMODITY]

    session = requests.Session()
    session.headers.update({"Authorization": f"Bearer {token}"})

    db = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    results: list[dict[str, Any]] = []
    total_bars = 0

    try:
        for meta in commodities:
            oanda_sym = OANDA_COMMODITY_SYMBOL_MAP.get(meta.instrument_id, meta.provider_symbol)
            counts: dict[str, int] = {}
            for gran, (norm_tf, _) in GRANULARITY_STEP.items():
                raw = fetch_oanda_candles(session, oanda_symbol=oanda_sym, granularity=gran)
                parsed = [
                    b for b in parse_oanda_candles_payload(
                        raw, instrument_id=meta.instrument_id, timeframe=norm_tf,
                    )
                    if b.close_ts < SWING_HOLDOUT_START
                ]
                counts[norm_tf] = db.upsert_bars(parsed) if parsed else 0
            inst_total = sum(counts.values())
            total_bars += inst_total
            results.append({
                "instrument_id": meta.instrument_id,
                "oanda_symbol": oanda_sym,
                "counts": counts,
                "total": inst_total,
            })
            print(f"[OANDA]  {meta.instrument_id:<22} ({oanda_sym:<10}) -> {counts}")
    finally:
        db.close()

    report = {
        "phase": "FAZ_D2_OANDA_COMMODITY9",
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
    p = argparse.ArgumentParser(description="FAZ D2 OANDA Practice Commodity-9 Ingestion")
    p.add_argument("--db", type=Path, default=Path("trader/var/faz_d_bars.sqlite"))
    p.add_argument("--universe", type=Path, default=Path("trader/config/universe.production.json"))
    p.add_argument("--out-report", type=Path, default=Path("trader/docs/devir/FAZ_D2_OANDA_REPORT.json"))
    args = p.parse_args()
    rep = run_ingest(db_path=args.db, universe_path=args.universe, out_report=args.out_report)
    print(f"OANDA INGESTION COMPLETE: instruments={rep['instruments_processed']} total_bars={rep['total_bars_upserted']}")


if __name__ == "__main__":
    main()
