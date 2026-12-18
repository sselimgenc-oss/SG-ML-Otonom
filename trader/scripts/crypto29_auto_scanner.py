#!/usr/bin/env python3
"""Öncelik 2 — Kripto 29 Otomatik 4H + 1D Kapanmış Mum Güncelleyici ve Çift-Kayıt Korumalı Tarayıcı.

Güvenlik ve Mimari İlkeler:
- Araştırma/backtest holdout veritabanına (faz_d_bars.sqlite) ASLA yazmaz; ayrı paper deposu kullanır.
- Canlı/testnet emir gönderimi kesinlikle kilitlidir (LiveExecutionDisabledError).
- Yalnızca kesin kapanmış mumlar (close_ts <= now_utc) kabul edilir; açık mumlar atılır.
- Tekrarlı çalıştırmada çift bar ve çift bildirim kaydı oluşmaz (idempotent upsert + state/dedup).
- Gerçek veri tazeliği doğrulanmadan yeni sinyal bildirimi üretilmez.
- Tarama sonrası opsiyonel salt-okunur kopya yenileme (--sync-cmd) desteklenir.
- Testlerde http_get enjekte edilebilir; gerçek ağ çağrısı yapılmaz.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

_REPO_TRADER = Path(__file__).resolve().parents[1]
_SRC_DIR = _REPO_TRADER / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from trader_engine.errors import LiveExecutionDisabledError  # noqa: E402
from trader_engine.execution_guard import (  # noqa: E402
    assert_no_live_env_override,
    assert_supported_mode,
    block_live_entrypoint,
)
from trader_engine.instruments import AssetClass, InstrumentMetadata, load_universe_config  # noqa: E402
from trader_engine.marketdata.adapter import (  # noqa: E402
    MarketBar,
    parse_binance_kline_rows,
    parse_kucoin_candle_rows,
    parse_okx_candle_rows,
)
from trader_engine.swing import load_paper_strategy_contract  # noqa: E402

UTC = timezone.utc

DEFAULT_UNIVERSE_PATH = _REPO_TRADER / "config" / "universe.production.json"
DEFAULT_PAPER_STRATEGIES_PATH = _REPO_TRADER / "config" / "paper_strategies.json"
DEFAULT_PAPER_BARS_DB = _REPO_TRADER / "var" / "paper_live_bars.sqlite"
DEFAULT_STATE_PATH = _REPO_TRADER / "var" / "learner" / "crypto29_scan_state.json"

CRYPTO_SCAN_TFS: tuple[str, ...] = ("4h", "1d")
MAX_4H_STALENESS_S = int(4.5 * 3600)
MAX_1D_STALENESS_S = int(26 * 3600)
MIN_FRESH_RATIO = 0.80  # 29 coinden en az %80'i (24+) taze olmalı

_OKX_BAR_MAP = {"1h": "1H", "4h": "4H", "1d": "1Dutc"}
_KUCOIN_TYPE_MAP = {"1h": "1hour", "4h": "4hour", "1d": "1day"}


@dataclass(frozen=True)
class CryptoFetchResult:
    instrument_id: str
    timeframe: str
    bars_written: int
    latest_close_ts: datetime | None
    fresh: bool
    error: str | None = None


@dataclass(frozen=True)
class PrefetchedCryptoBars:
    instrument: InstrumentMetadata
    timeframe: str
    bars: tuple[MarketBar, ...]
    error: str | None = None


def _default_http_get(url: str, params: dict[str, Any] | None = None, timeout: tuple[int, int] = (5, 10)) -> tuple[int, Any]:
    try:
        r = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": "SG-ML-Otonom/Crypto29-Paper"})
        try:
            body = r.json()
        except ValueError:
            body = None
        return r.status_code, body
    except requests.RequestException as exc:
        return 0, {"error": type(exc).__name__}


def _init_paper_bars_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    con.execute("PRAGMA journal_mode=WAL")
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS market_bars (
            instrument_id TEXT NOT NULL,
            provider TEXT NOT NULL,
            timeframe TEXT NOT NULL,
            open_ts TEXT NOT NULL,
            close_ts TEXT NOT NULL,
            available_ts TEXT NOT NULL,
            open REAL NOT NULL,
            high REAL NOT NULL,
            low REAL NOT NULL,
            close REAL NOT NULL,
            volume REAL NOT NULL,
            currency TEXT NOT NULL,
            adjustment_type TEXT NOT NULL,
            is_complete INTEGER NOT NULL,
            quality_flags_json TEXT NOT NULL,
            PRIMARY KEY (instrument_id, timeframe, open_ts)
        )
        """
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_paper_bars_inst_tf_close ON market_bars(instrument_id, timeframe, close_ts)"
    )
    con.commit()
    return con


def _upsert_closed_bars(con: sqlite3.Connection, bars: Sequence[MarketBar], now_utc: datetime) -> tuple[int, datetime | None]:
    """Yalnızca kesin kapanmış (close_ts <= now_utc) barları idempotent olarak yazar."""
    closed = [
        b
        for b in bars
        if b.is_complete and b.close_ts.astimezone(UTC) <= now_utc
    ]
    if not closed:
        return 0, None

    rows = [
        (
            b.instrument_id,
            b.provider,
            b.timeframe,
            b.open_ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            b.close_ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            b.available_ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            float(b.open),
            float(b.high),
            float(b.low),
            float(b.close),
            float(b.volume),
            b.currency,
            b.adjustment_type,
            1,
            json.dumps(list(b.quality_flags), ensure_ascii=False),
        )
        for b in closed
    ]
    with con:
        con.executemany(
            """
            INSERT INTO market_bars (
                instrument_id, provider, timeframe, open_ts, close_ts, available_ts,
                open, high, low, close, volume, currency, adjustment_type, is_complete, quality_flags_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(instrument_id, timeframe, open_ts) DO UPDATE SET
                close_ts=excluded.close_ts,
                available_ts=excluded.available_ts,
                open=excluded.open,
                high=excluded.high,
                low=excluded.low,
                close=excluded.close,
                volume=excluded.volume,
                is_complete=excluded.is_complete
            """,
            rows,
        )
    latest = max(b.close_ts.astimezone(UTC) for b in closed)
    return len(rows), latest


def fetch_closed_crypto_bars(
    inst: InstrumentMetadata,
    tf: str,
    *,
    now_utc: datetime,
    limit: int = 260,
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> list[MarketBar]:
    """Resmi ücretsiz public REST uçlarından kapanmış mumları çeker."""
    if inst.provider in ("binance_public_spot", "binance_public_um"):
        is_um = inst.provider == "binance_public_um"
        url = "https://fapi.binance.com/fapi/v1/klines" if is_um else "https://api.binance.com/api/v3/klines"
        candidates = [inst.provider_symbol]
        if inst.provider_symbol == "GRAMUSDT":
            candidates.append("TONUSDT")
        raw_rows: list[Any] = []
        for sym in candidates:
            status, body = http_get(url, params={"symbol": sym, "interval": tf, "limit": limit})
            if status == 200 and isinstance(body, list) and body:
                raw_rows = body
                break
        if not raw_rows:
            return []
        bars = parse_binance_kline_rows(
            raw_rows,
            instrument_id=inst.instrument_id,
            timeframe=tf,
            currency=inst.quote_currency.value,
            provider=inst.provider,
        )
        return [b for b in bars if b.is_complete and b.close_ts.astimezone(UTC) <= now_utc]

    if inst.provider in ("okx_public", "okx_public_v5"):
        bar_code = _OKX_BAR_MAP.get(tf)
        if not bar_code:
            return []
        status, body = http_get(
            "https://www.okx.com/api/v5/market/candles",
            params={"instId": inst.provider_symbol, "bar": bar_code, "limit": str(min(limit, 100))},
        )
        if status != 200 or not isinstance(body, Mapping) or body.get("code") != "0":
            return []
        # OKX confirm == "1" yalnız kapanmış mumlar
        confirmed = [r for r in (body.get("data") or []) if isinstance(r, list) and len(r) >= 9 and str(r[8]) == "1"]
        bars = parse_okx_candle_rows(
            confirmed,
            instrument_id=inst.instrument_id,
            timeframe=tf,
            currency=inst.quote_currency.value,
            provider=inst.provider,
        )
        return [b for b in bars if b.is_complete and b.close_ts.astimezone(UTC) <= now_utc]

    if inst.provider == "kucoin_public":
        ktype = _KUCOIN_TYPE_MAP.get(tf)
        if not ktype:
            return []
        status, body = http_get(
            "https://api.kucoin.com/api/v1/market/candles",
            params={"symbol": inst.provider_symbol, "type": ktype},
        )
        if status != 200 or not isinstance(body, Mapping) or body.get("code") != "200000":
            return []
        raw_rows = body.get("data") or []
        bars = parse_kucoin_candle_rows(
            raw_rows,
            instrument_id=inst.instrument_id,
            timeframe=tf,
            currency=inst.quote_currency.value,
            provider=inst.provider,
        )
        return [b for b in bars if b.is_complete and b.close_ts.astimezone(UTC) <= now_utc]

    return []


def fetch_crypto29_market_bars(
    *,
    universe_path: Path = DEFAULT_UNIVERSE_PATH,
    now_utc: datetime,
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
) -> list[PrefetchedCryptoBars]:
    """Kripto evreninin kapanmış 4H + 1D mumlarını kilit dışında yalnızca ağdan çeker."""
    universe = load_universe_config(universe_path, allow_fixture=False)
    crypto_insts = [i for i in universe.instruments if i.active and i.asset_class == AssetClass.CRYPTO]
    fetched: list[PrefetchedCryptoBars] = []
    for inst in crypto_insts:
        for tf in CRYPTO_SCAN_TFS:
            try:
                bars = fetch_closed_crypto_bars(inst, tf, now_utc=now_utc, http_get=http_get)
                fetched.append(PrefetchedCryptoBars(instrument=inst, timeframe=tf, bars=tuple(bars)))
            except Exception as exc:  # noqa: BLE001
                fetched.append(
                    PrefetchedCryptoBars(
                        instrument=inst,
                        timeframe=tf,
                        bars=(),
                        error=type(exc).__name__,
                    )
                )
    return fetched


def _load_scan_state(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_scan_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def save_scan_state(path: Path, state: dict[str, Any]) -> None:
    """Tarama durumunu atomik olarak diske yazar."""
    _save_scan_state(path, state)


def run_crypto29_cycle(
    *,
    universe_path: Path = DEFAULT_UNIVERSE_PATH,
    paper_strategies_path: Path = DEFAULT_PAPER_STRATEGIES_PATH,
    bars_db_path: Path = DEFAULT_PAPER_BARS_DB,
    state_path: Path = DEFAULT_STATE_PATH,
    now_override: datetime | None = None,
    mode: str = "paper",
    http_get: Callable[..., tuple[int, Any]] = _default_http_get,
    sync_cmd: Sequence[str] | None = None,
    min_fresh_ratio: float = MIN_FRESH_RATIO,
    prefetched: Sequence[PrefetchedCryptoBars] | None = None,
    write_state: bool = True,
) -> dict[str, Any]:
    """Kripto 29 için tek seferlik kapanmış 4H + 1D veri güncelleme, tazelik ve çift-kayıt kontrol döngüsü."""
    # 1. Güvenlik kilitleri: canlı/testnet yürütme kesinlikle yasak
    assert_no_live_env_override(os.environ, context="crypto29_auto_scanner")
    if str(mode).strip().lower() in ("live", "testnet"):
        block_live_entrypoint(f"crypto29_auto_scanner mode={mode!r}")
    assert_supported_mode(mode, context="crypto29_auto_scanner")

    contract = load_paper_strategy_contract(paper_strategies_path)
    if contract.get("live_execution_disabled") is not True:
        raise LiveExecutionDisabledError("paper_strategies.json live_execution_disabled=True zorunludur")

    # 2. Yalnızca araştırma holdout veritabanına yanlışlıkla yazmayı engelle
    if bars_db_path.name == "faz_d_bars.sqlite":
        raise ValueError("GÜVENLİK: Canlı paper tarayıcı faz_d_bars.sqlite araştırma deposuna yazamaz.")

    now_utc = (now_override or datetime.now(UTC)).astimezone(UTC)
    universe = load_universe_config(universe_path, allow_fixture=False)
    crypto_insts = [i for i in universe.instruments if i.active and i.asset_class == AssetClass.CRYPTO]

    fetched_items = (
        list(prefetched)
        if prefetched is not None
        else fetch_crypto29_market_bars(universe_path=universe_path, now_utc=now_utc, http_get=http_get)
    )

    con = _init_paper_bars_db(bars_db_path)
    results: list[CryptoFetchResult] = []
    latest_4h_all: list[datetime] = []
    fresh_4h_instruments: list[str] = []
    fresh_4h_count = 0
    fresh_1d_count = 0

    try:
        for item in fetched_items:
            inst = item.instrument
            tf = item.timeframe
            if item.error is not None:
                results.append(
                    CryptoFetchResult(
                        instrument_id=inst.instrument_id,
                        timeframe=tf,
                        bars_written=0,
                        latest_close_ts=None,
                        fresh=False,
                        error=item.error,
                    )
                )
                continue
            try:
                written, latest_ts = _upsert_closed_bars(con, item.bars, now_utc)
                max_age = MAX_4H_STALENESS_S if tf == "4h" else MAX_1D_STALENESS_S
                is_fresh = latest_ts is not None and (now_utc - latest_ts).total_seconds() <= max_age
                if tf == "4h" and latest_ts is not None:
                    latest_4h_all.append(latest_ts)
                    if is_fresh:
                        fresh_4h_count += 1
                        fresh_4h_instruments.append(inst.instrument_id)
                elif tf == "1d" and is_fresh:
                    fresh_1d_count += 1
                results.append(
                    CryptoFetchResult(
                        instrument_id=inst.instrument_id,
                        timeframe=tf,
                        bars_written=written,
                        latest_close_ts=latest_ts,
                        fresh=is_fresh,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                results.append(
                    CryptoFetchResult(
                        instrument_id=inst.instrument_id,
                        timeframe=tf,
                        bars_written=0,
                        latest_close_ts=None,
                        fresh=False,
                        error=type(exc).__name__,
                    )
                )
    finally:
        con.close()

    total_crypto = len(crypto_insts)
    fresh_ratio_4h = (fresh_4h_count / total_crypto) if total_crypto > 0 else 0.0
    freshness_ok = total_crypto > 0 and fresh_ratio_4h >= min_fresh_ratio
    error_count = sum(1 for r in results if r.error is not None)

    latest_4h_iso = max(latest_4h_all).strftime("%Y-%m-%dT%H:%M:%SZ") if latest_4h_all else None
    prev_state = _load_scan_state(state_path)
    already_processed_bar = bool(latest_4h_iso and prev_state.get("last_processed_4h_close_utc") == latest_4h_iso)

    # Çift kayıt engeli + tazelik kapısı: yeni sinyal taraması yalnızca taze VE yeni kapanmış 4H barda tetiklenir
    should_emit_signals = freshness_ok and (latest_4h_iso is not None) and (not already_processed_bar)

    sync_executed = False
    if should_emit_signals and sync_cmd:
        subprocess.run(list(sync_cmd), check=True, timeout=60)
        sync_executed = True

    new_state = {
        "schema": "crypto29_scan_state/1",
        "updated_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "last_processed_4h_close_utc": (
            latest_4h_iso if should_emit_signals else prev_state.get("last_processed_4h_close_utc")
        ),
        "fresh_4h_count": fresh_4h_count,
        "fresh_1d_count": fresh_1d_count,
        "total_crypto": total_crypto,
        "freshness_ok": freshness_ok,
        "already_processed_bar": already_processed_bar,
        "errors": error_count,
    }
    if write_state:
        _save_scan_state(state_path, new_state)

    return {
        "schema": "crypto29_auto_scanner/1",
        "run_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "live_execution_disabled": True,
        "total_crypto": total_crypto,
        "fresh_4h_count": fresh_4h_count,
        "fresh_1d_count": fresh_1d_count,
        "fresh_ratio_4h": round(fresh_ratio_4h, 4),
        "freshness_ok": freshness_ok,
        "latest_4h_close_utc": latest_4h_iso,
        "already_processed_bar": already_processed_bar,
        "should_emit_signals": should_emit_signals,
        "fresh_4h_instruments": list(fresh_4h_instruments),
        "eligible_signal_instruments": list(fresh_4h_instruments),
        "state_payload": new_state,
        "sync_executed": sync_executed,
        "errors": error_count,
    }


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Kripto 29 Otomatik 4H + 1D Kapanmış Mum Tarayıcısı (Paper)")
    ap.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    ap.add_argument("--paper-strategies", type=Path, default=DEFAULT_PAPER_STRATEGIES_PATH)
    ap.add_argument("--bars-db", type=Path, default=DEFAULT_PAPER_BARS_DB)
    ap.add_argument("--state", type=Path, default=DEFAULT_STATE_PATH)
    ap.add_argument("--mode", type=str, default="paper")
    ap.add_argument("--sync-cmd", type=str, default=None, help="Tarama sonrası salt-okunur kopya yenileme komutu")
    args = ap.parse_args(list(argv) if argv is not None else None)

    sync_parts = args.sync_cmd.split() if args.sync_cmd else None
    summary = run_crypto29_cycle(
        universe_path=args.universe,
        paper_strategies_path=args.paper_strategies,
        bars_db_path=args.bars_db,
        state_path=args.state,
        mode=args.mode,
        sync_cmd=sync_parts,
    )
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
