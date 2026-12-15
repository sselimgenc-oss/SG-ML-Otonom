#!/usr/bin/env python3
"""Öncelik 4 — ABD 30 (Alpaca), BIST 30 (Resmi EOD) ve Emtia 9 (OANDA/Dukascopy) Paper Bar Güncelleyici.

Güvenlik ve Dürüstlük İlkeleri:
- Canlı/testnet emir gönderimi kilitlidir (LiveExecutionDisabledError).
- Araştırma holdout deposuna (faz_d_bars.sqlite) ASLA yazmaz; yalnızca ayrı paper_live_bars.sqlite kullanır.
- Enstrüman listesi yalnızca universe.production.json'dan okunur (ajan enstrüman seçmez).
- API anahtarı veya izinli EOD kaynağı yoksa sahte veri üretmez; durumu açıkça raporlar.
- Hiçbir API anahtarı veya token loglanmaz/dosyaya yazılmaz.
- TradingView / Vakıfbank kazıma (scraping) kesinlikle yoktur.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

_HERE = Path(__file__).resolve().parent
_REPO_TRADER = _HERE.parent
_SRC_DIR = _REPO_TRADER / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import crypto29_auto_scanner as SCANNER  # noqa: E402
from trader_engine.errors import LiveExecutionDisabledError  # noqa: E402
from trader_engine.execution_guard import (  # noqa: E402
    assert_no_live_env_override,
    assert_supported_mode,
    block_live_entrypoint,
)
from trader_engine.instruments import (  # noqa: E402
    AssetClass,
    InstrumentMetadata,
    InstrumentType,
    load_universe_config,
)
from trader_engine.marketdata.adapter import MarketBar  # noqa: E402
from trader_engine.swing import load_paper_strategy_contract  # noqa: E402

UTC = timezone.utc

DEFAULT_STATUS_OUT = _REPO_TRADER / "var" / "learner" / "multi_market_status.json"


def _default_http_get(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: tuple[int, int] = (5, 12),
) -> tuple[int, Any]:
    hdrs = {"User-Agent": "SG-ML-Otonom/MultiMarket-Paper"}
    if headers:
        hdrs.update(headers)
    try:
        r = requests.get(url, params=params, headers=hdrs, timeout=timeout)
        try:
            body = r.json()
        except ValueError:
            body = None
        return r.status_code, body
    except requests.RequestException as exc:
        return 0, {"error": type(exc).__name__}


def _parse_iso(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def _fetch_alpaca_1d(
    inst: InstrumentMetadata,
    *,
    api_key: str,
    api_secret: str,
    now_utc: datetime,
    limit: int = 120,
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> list[MarketBar]:
    start_iso = (now_utc - timedelta(days=max(limit * 2, 180))).strftime("%Y-%m-%dT00:00:00Z")
    end_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    status, body = http_get(
        f"https://data.alpaca.markets/v2/stocks/{inst.provider_symbol}/bars",
        params={"timeframe": "1Day", "start": start_iso, "end": end_iso, "limit": limit, "adjustment": "split"},
        headers={"APCA-API-KEY-ID": api_key, "APCA-API-SECRET-KEY": api_secret},
    )
    if status != 200 or not isinstance(body, Mapping):
        return []
    bars: list[MarketBar] = []
    for row in body.get("bars") or []:
        if not isinstance(row, Mapping):
            continue
        ots = _parse_iso(str(row["t"]))
        cts = ots + timedelta(days=1)
        if cts > now_utc:
            continue
        bars.append(
            MarketBar(
                instrument_id=inst.instrument_id,
                provider=inst.provider,
                timeframe="1d",
                open_ts=ots,
                close_ts=cts,
                available_ts=cts,
                open=float(row["o"]),
                high=float(row["h"]),
                low=float(row["l"]),
                close=float(row["c"]),
                volume=float(row.get("v", 0.0) or 0.0),
                currency=inst.quote_currency.value,
                adjustment_type="split",
                is_complete=True,
                quality_flags=(),
            )
        )
    return bars


def _fetch_oanda_1d(
    inst: InstrumentMetadata,
    *,
    oanda_token: str,
    now_utc: datetime,
    count: int = 120,
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> list[MarketBar]:
    status, body = http_get(
        f"https://api-fxpractice.oanda.com/v3/instruments/{inst.provider_symbol}/candles",
        params={"granularity": "D", "count": str(count), "price": "M"},
        headers={"Authorization": f"Bearer {oanda_token}"},
    )
    if status != 200 or not isinstance(body, Mapping):
        return []
    bars: list[MarketBar] = []
    for row in body.get("candles") or []:
        if not isinstance(row, Mapping) or row.get("complete") is not True:
            continue
        mid = row.get("mid")
        if not isinstance(mid, Mapping):
            continue
        ots = _parse_iso(str(row["time"]))
        cts = ots + timedelta(days=1)
        if cts > now_utc:
            continue
        bars.append(
            MarketBar(
                instrument_id=inst.instrument_id,
                provider=inst.provider,
                timeframe="1d",
                open_ts=ots,
                close_ts=cts,
                available_ts=cts,
                open=float(mid["o"]),
                high=float(mid["h"]),
                low=float(mid["l"]),
                close=float(mid["c"]),
                volume=float(row.get("volume", 0.0) or 0.0),
                currency=inst.quote_currency.value,
                adjustment_type="raw",
                is_complete=True,
                quality_flags=(),
            )
        )
    return bars


def _load_local_eod_csv(
    inst: InstrumentMetadata,
    eod_dir: Path | None,
    *,
    now_utc: datetime,
    price_scale: float = 1.0,
) -> list[MarketBar]:
    """İzinli yerel EOD CSV (date/open/high/low/close/volume) dosyasından kapanmış 1d barları okur."""
    if eod_dir is None or not eod_dir.is_dir():
        return []
    candidates = [
        eod_dir / f"{inst.provider_symbol}.csv",
        eod_dir / f"{inst.symbol}.csv",
        eod_dir / f"{inst.symbol}.IS.csv",
    ]
    csv_path = next((p for p in candidates if p.is_file()), None)
    if csv_path is None:
        return []

    bars: list[MarketBar] = []
    with open(csv_path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            raw_d = (row.get("date") or row.get("close_ts") or row.get("open_ts") or "").strip()
            if not raw_d:
                continue
            if len(raw_d) == 10:
                ots = datetime.fromisoformat(raw_d).replace(tzinfo=UTC)
            else:
                ots = _parse_iso(raw_d)
            cts = ots + timedelta(days=1)
            if cts > now_utc:
                continue
            bars.append(
                MarketBar(
                    instrument_id=inst.instrument_id,
                    provider=inst.provider,
                    timeframe="1d",
                    open_ts=ots,
                    close_ts=cts,
                    available_ts=cts,
                    open=float(row["open"]) * price_scale,
                    high=float(row["high"]) * price_scale,
                    low=float(row["low"]) * price_scale,
                    close=float(row["close"]) * price_scale,
                    volume=float(row.get("volume", 0.0) or 0.0),
                    currency=inst.quote_currency.value,
                    adjustment_type="raw",
                    is_complete=True,
                    quality_flags=("local_licensed_eod",),
                )
            )
    return bars


def run_multi_market_update(
    *,
    universe_path: Path = SCANNER.DEFAULT_UNIVERSE_PATH,
    paper_strategies_path: Path = SCANNER.DEFAULT_PAPER_STRATEGIES_PATH,
    bars_db_path: Path = SCANNER.DEFAULT_PAPER_BARS_DB,
    status_out_path: Path = DEFAULT_STATUS_OUT,
    bist_eod_dir: Path | None = None,
    dukascopy_eod_dir: Path | None = None,
    env: Mapping[str, str] | None = None,
    now_override: datetime | None = None,
    mode: str = "paper",
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> dict[str, Any]:
    """ABD 30, BIST 30 ve Emtia 9 için mevcut/izinli kaynakları ayrı paper bar deposuna yazar."""
    src_env = os.environ if env is None else env
    assert_no_live_env_override(src_env, context="multi_market_paper_updater")
    if str(mode).strip().lower() in ("live", "testnet"):
        block_live_entrypoint(f"multi_market_paper_updater mode={mode!r}")
    assert_supported_mode(mode, context="multi_market_paper_updater")

    contract = load_paper_strategy_contract(paper_strategies_path)
    if contract.get("live_execution_disabled") is not True:
        raise LiveExecutionDisabledError("paper_strategies.json live_execution_disabled=True zorunludur")

    if bars_db_path.name == "faz_d_bars.sqlite":
        raise ValueError("GÜVENLİK: Canlı paper güncelleyici faz_d_bars.sqlite araştırma deposuna yazamaz.")

    now_utc = (now_override or datetime.now(UTC)).astimezone(UTC)
    universe = load_universe_config(universe_path, allow_fixture=False)

    us_insts = [
        i for i in universe.instruments
        if i.active and i.asset_class == AssetClass.EQUITY and i.instrument_type == InstrumentType.US_EQUITY
    ]
    bist_insts = [
        i for i in universe.instruments
        if i.active and i.instrument_type == InstrumentType.BIST_EQUITY
    ]
    comm_insts = [
        i for i in universe.instruments
        if i.active and i.asset_class == AssetClass.COMMODITY
    ]

    alpaca_key = (src_env.get("APCA_API_KEY_ID") or "").strip()
    alpaca_secret = (src_env.get("APCA_API_SECRET_KEY") or "").strip()
    oanda_token = (src_env.get("OANDA_API_TOKEN") or "").strip()

    con = SCANNER._init_paper_bars_db(bars_db_path)
    markets_report: dict[str, Any] = {}
    try:
        # 1. ABD 30 (Alpaca Basic)
        if not alpaca_key or not alpaca_secret:
            markets_report["us"] = {
                "target": len(us_insts),
                "updated": 0,
                "bars_written": 0,
                "status": "missing_credentials",
                "note": "Alpaca API anahtarı bekleniyor (APCA_API_KEY_ID / APCA_API_SECRET_KEY).",
            }
        else:
            us_upd, us_bars = 0, 0
            for inst in us_insts:
                bars = _fetch_alpaca_1d(
                    inst, api_key=alpaca_key, api_secret=alpaca_secret, now_utc=now_utc, http_get=http_get
                )
                w, _ = SCANNER._upsert_closed_bars(con, bars, now_utc)
                if w > 0:
                    us_upd += 1
                    us_bars += w
            markets_report["us"] = {
                "target": len(us_insts),
                "updated": us_upd,
                "bars_written": us_bars,
                "status": "ok" if us_upd > 0 else "no_bars",
                "note": f"Alpaca 1D: {us_upd}/{len(us_insts)} hisse güncellendi.",
            }

        # 2. BIST 30 (Yalnız resmi ve izinli yerel EOD klasörü)
        if bist_eod_dir is None or not bist_eod_dir.is_dir():
            markets_report["bist"] = {
                "target": len(bist_insts),
                "updated": 0,
                "bars_written": 0,
                "status": "awaiting_eod_source",
                "note": "Resmi BIST DataStore EOD klasörü bekleniyor.",
            }
        else:
            bist_upd, bist_bars = 0, 0
            for inst in bist_insts:
                bars = _load_local_eod_csv(inst, bist_eod_dir, now_utc=now_utc)
                w, _ = SCANNER._upsert_closed_bars(con, bars, now_utc)
                if w > 0:
                    bist_upd += 1
                    bist_bars += w
            markets_report["bist"] = {
                "target": len(bist_insts),
                "updated": bist_upd,
                "bars_written": bist_bars,
                "status": "ok" if bist_upd > 0 else "no_bars",
                "note": f"BIST EOD 1D: {bist_upd}/{len(bist_insts)} hisse güncellendi.",
            }

        # 3. Emtia 9 (OANDA WHEAT_USD + Dukascopy 8 emtia)
        comm_upd, comm_bars = 0, 0
        oanda_missing = False
        duka_missing = dukascopy_eod_dir is None or not dukascopy_eod_dir.is_dir()
        for inst in comm_insts:
            if "oanda" in inst.provider.lower():
                if not oanda_token:
                    oanda_missing = True
                    continue
                bars = _fetch_oanda_1d(inst, oanda_token=oanda_token, now_utc=now_utc, http_get=http_get)
            else:
                if duka_missing:
                    continue
                scale = 0.01 if inst.provider_symbol.upper().endswith("USX") else 1.0
                bars = _load_local_eod_csv(inst, dukascopy_eod_dir, now_utc=now_utc, price_scale=scale)
            w, _ = SCANNER._upsert_closed_bars(con, bars, now_utc)
            if w > 0:
                comm_upd += 1
                comm_bars += w

        if comm_upd > 0:
            c_status = "ok" if (not oanda_missing and not duka_missing) else "partial"
        elif oanda_missing and duka_missing:
            c_status = "missing_credentials_and_eod"
        else:
            c_status = "no_bars"
        markets_report["commodity"] = {
            "target": len(comm_insts),
            "updated": comm_upd,
            "bars_written": comm_bars,
            "status": c_status,
            "note": f"Emtia 1D: {comm_upd}/{len(comm_insts)} enstrüman güncellendi.",
        }
    finally:
        con.close()

    report = {
        "schema": "multi_market_paper_updater/1",
        "updated_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "live_execution_disabled": True,
        "markets": markets_report,
    }
    status_out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = status_out_path.with_name(f".{status_out_path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, status_out_path)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ABD 30, BIST 30 ve Emtia 9 Paper Bar Güncelleyici")
    ap.add_argument("--bars-db", type=Path, default=SCANNER.DEFAULT_PAPER_BARS_DB)
    ap.add_argument("--status-out", type=Path, default=DEFAULT_STATUS_OUT)
    ap.add_argument("--bist-eod-dir", type=Path, default=None)
    ap.add_argument("--dukascopy-eod-dir", type=Path, default=None)
    ap.add_argument("--mode", type=str, default="paper")
    args = ap.parse_args(list(argv) if argv is not None else None)

    res = run_multi_market_update(
        bars_db_path=args.bars_db,
        status_out_path=args.status_out,
        bist_eod_dir=args.bist_eod_dir,
        dukascopy_eod_dir=args.dukascopy_eod_dir,
        mode=args.mode,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
