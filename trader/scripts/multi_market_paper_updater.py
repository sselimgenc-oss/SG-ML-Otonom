#!/usr/bin/env python3
"""Öncelik 4 — Anahtarsız ABD 30, BIST 30 ve Emtia 9 Paper Bar Güncelleyici (Yahoo Finance).

Kullanıcı kararı: API anahtarı/üyelik gerektiren Alpaca/OANDA ile uğraşılmaz;
ABD 30, BIST 30 ve Emtia 9'un tamamı (69 enstrüman) sıfır API anahtarıyla
ücretsiz Yahoo Finance public chart ucundan (yalnız kapanmış 1D mumlar) güncellenir.

Güvenlik ve Dürüstlük İlkeleri:
- Canlı/testnet emir gönderimi kilitlidir (LiveExecutionDisabledError).
- Araştırma holdout deposuna (faz_d_bars.sqlite) ASLA yazmaz; yalnızca ayrı paper_live_bars.sqlite kullanır.
- Enstrüman listesi yalnızca universe.production.json'dan okunur (ajan enstrüman seçmez).
- TradingView / Vakıfbank kazıma (scraping) kesinlikle yoktur.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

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
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"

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


def resolve_yahoo_symbol(inst: InstrumentMetadata) -> tuple[str, float]:
    if inst.instrument_type == InstrumentType.US_EQUITY:
        return inst.symbol.replace(".", "-"), 1.0
    if inst.instrument_type == InstrumentType.BIST_EQUITY:
        return f"{inst.symbol}.IS", 1.0
    if inst.instrument_type == InstrumentType.COMMODITY_SPOT:
        if inst.instrument_id not in COMMODITY_YAHOO_MAP:
            raise KeyError(f"Yahoo emtia eşlemesi yok: {inst.instrument_id}")
        return COMMODITY_YAHOO_MAP[inst.instrument_id]
    raise ValueError(f"Desteklenmeyen enstrüman türü: {inst.instrument_type}")


def _default_http_get(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: tuple[int, int] = (5, 12),
) -> tuple[int, Any]:
    try:
        r = requests.get(
            url,
            params=params,
            timeout=timeout,
            headers={"User-Agent": "Mozilla/5.0 (SG-ML-Otonom/Keyless-Paper)"},
        )
        try:
            body = r.json()
        except ValueError:
            body = None
        return r.status_code, body
    except requests.RequestException as exc:
        return 0, {"error": type(exc).__name__}


def _finite(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def fetch_yahoo_closed_1d(
    inst: InstrumentMetadata,
    *,
    now_utc: datetime,
    lookback_days: int = 240,
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> list[MarketBar]:
    """API anahtarsız Yahoo Finance public chart ucundan yalnızca kapanmış 1D barları çeker."""
    ysym, scale = resolve_yahoo_symbol(inst)
    period2 = int(now_utc.timestamp())
    period1 = int((now_utc - timedelta(days=lookback_days)).timestamp())
    url = YAHOO_CHART_URL.format(symbol=quote(ysym, safe=""))
    status, body = http_get(
        url,
        params={"interval": "1d", "period1": period1, "period2": period2, "includePrePost": "false"},
    )
    if status != 200 or not isinstance(body, Mapping):
        return []
    chart = body.get("chart")
    results = (chart.get("result") or []) if isinstance(chart, Mapping) else []
    if not results or not isinstance(results[0], Mapping):
        return []

    r0 = results[0]
    timestamps = r0.get("timestamp") or []
    ind = r0.get("indicators") or {}
    quotes = (ind.get("quote") or []) if isinstance(ind, Mapping) else []
    if not quotes or not isinstance(quotes[0], Mapping):
        return []
    q0 = quotes[0]
    opens = q0.get("open") or []
    highs = q0.get("high") or []
    lows = q0.get("low") or []
    closes = q0.get("close") or []
    vols = q0.get("volume") or []

    bars: list[MarketBar] = []
    for i, ts_raw in enumerate(timestamps):
        if i >= len(opens) or i >= len(highs) or i >= len(lows) or i >= len(closes):
            continue
        o, h, l, c = _finite(opens[i]), _finite(highs[i]), _finite(lows[i]), _finite(closes[i])
        if o is None or h is None or l is None or c is None or o <= 0 or h <= 0 or l <= 0 or c <= 0:
            continue
        v = _finite(vols[i]) if i < len(vols) else 0.0
        ots = datetime.fromtimestamp(int(ts_raw), tz=UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        cts = ots + timedelta(days=1)
        if cts > now_utc:
            continue  # henüz kapanmamış günlük barı alma
        bars.append(
            MarketBar(
                instrument_id=inst.instrument_id,
                provider="yahoo_finance",
                timeframe="1d",
                open_ts=ots,
                close_ts=cts,
                available_ts=cts,
                open=o * scale,
                high=h * scale,
                low=l * scale,
                close=c * scale,
                volume=max(0.0, v or 0.0),
                currency=inst.quote_currency.value,
                adjustment_type="raw",
                is_complete=True,
                quality_flags=("keyless_yahoo_1d",),
            )
        )
    return bars


def run_multi_market_update(
    *,
    universe_path: Path = SCANNER.DEFAULT_UNIVERSE_PATH,
    paper_strategies_path: Path = SCANNER.DEFAULT_PAPER_STRATEGIES_PATH,
    bars_db_path: Path = SCANNER.DEFAULT_PAPER_BARS_DB,
    status_out_path: Path = DEFAULT_STATUS_OUT,
    now_override: datetime | None = None,
    mode: str = "paper",
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> dict[str, Any]:
    """ABD 30, BIST 30 ve Emtia 9'un tamamını sıfır API anahtarıyla paper_live_bars.sqlite'a günceller."""
    assert_no_live_env_override(os.environ, context="multi_market_paper_updater")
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

    groups: dict[str, list[InstrumentMetadata]] = {
        "us": [
            i for i in universe.instruments
            if i.active and i.asset_class == AssetClass.EQUITY and i.instrument_type == InstrumentType.US_EQUITY
        ],
        "bist": [
            i for i in universe.instruments
            if i.active and i.instrument_type == InstrumentType.BIST_EQUITY
        ],
        "commodity": [
            i for i in universe.instruments
            if i.active and i.asset_class == AssetClass.COMMODITY
        ],
    }

    con = SCANNER._init_paper_bars_db(bars_db_path)
    markets_report: dict[str, Any] = {}
    try:
        for mkt, insts in groups.items():
            upd, total_bars = 0, 0
            for inst in insts:
                bars = fetch_yahoo_closed_1d(inst, now_utc=now_utc, http_get=http_get)
                w, _ = SCANNER._upsert_closed_bars(con, bars, now_utc)
                if w > 0:
                    upd += 1
                    total_bars += w
            markets_report[mkt] = {
                "target": len(insts),
                "updated": upd,
                "bars_written": total_bars,
                "provider": "yahoo_finance_keyless",
                "status": "ok" if upd > 0 else "no_bars",
                "note": f"Anahtarsız 1D: {upd}/{len(insts)} enstrüman güncellendi.",
            }
    finally:
        con.close()

    report = {
        "schema": "multi_market_paper_updater/2",
        "updated_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "live_execution_disabled": True,
        "api_key_required": False,
        "markets": markets_report,
    }
    status_out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = status_out_path.with_name(f".{status_out_path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, status_out_path)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Anahtarsız ABD 30, BIST 30 ve Emtia 9 Paper Bar Güncelleyici")
    ap.add_argument("--bars-db", type=Path, default=SCANNER.DEFAULT_PAPER_BARS_DB)
    ap.add_argument("--status-out", type=Path, default=DEFAULT_STATUS_OUT)
    ap.add_argument("--mode", type=str, default="paper")
    args = ap.parse_args(list(argv) if argv is not None else None)

    res = run_multi_market_update(
        bars_db_path=args.bars_db,
        status_out_path=args.status_out,
        mode=args.mode,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
