#!/usr/bin/env python3
"""SG-ML-Otonom — FAZ 2A Taşınabilir Çevrimdışı DEV_ROOT Veri Hazırlama ve Referans Backtest Çalıştırıcısı.

Kurallar:
- Ağ erişimi, canlı/testnet API çağrısı, veri indirme ve holdout erişimi YASAKTIR.
- Geliştirme dönemi üst sınırı: 2026-05-01T00:00:00Z HARİÇ (`ts < 2026-05-01T00:00:00Z`).
- Alt sınır: 2021-09-01T00:00:00Z DAHİL (varsayılan temiz referans dönemi: 2024-09-01 .. 2026-05-01).
- 1m verisi varsa 15m/1h/4h mumları YALNIZCA tamamlanmış UTC aralıklarından (15/60/240 tam bar) üretilir.
- 4h verisinden ASLA yapay 15m/1h üretilmez; eksik fiyat uydurulmaz.
- Gerçek Engine + PaperBroker + NeonV1Strateji + Ml1Gate/Ml1Ogrenici kullanılır (optimizasyon yok).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_TRADER_SRC = Path(__file__).resolve().parents[1] / "src"
if str(REPO_TRADER_SRC) not in sys.path:
    sys.path.insert(0, str(REPO_TRADER_SRC))

DEV_HARD_START = datetime(2021, 9, 1, 0, 0, tzinfo=timezone.utc)
DEV_HARD_END = datetime(2026, 5, 1, 0, 0, tzinfo=timezone.utc)
DEFAULT_REF_START = datetime(2024, 9, 1, 0, 0, tzinfo=timezone.utc)
DEFAULT_REF_END = DEV_HARD_END

FORBIDDEN_PATH_TOKENS = ("holdout", "locked_eval", "final_eval", "blind_test")
OHLCV_COLS = ("open", "high", "low", "close", "volume")
TF_MINUTES = {"1m": 1, "15m": 15, "1h": 60, "4h": 240}


def parse_utc(ts_str: str) -> datetime:
    dt = pd.Timestamp(ts_str)
    if dt.tzinfo is None:
        dt = dt.tz_localize("UTC")
    else:
        dt = dt.tz_convert("UTC")
    return dt.to_pydatetime()


def assert_dev_path_safe(path: Path) -> None:
    low = str(path).lower()
    for tok in FORBIDDEN_PATH_TOKENS:
        if tok in low:
            raise ValueError(f"Holdout/yasakli yol erisimi engellendi: {path} (token={tok})")


def clamp_dev_window(start: datetime, end: datetime) -> tuple[datetime, datetime]:
    if start < DEV_HARD_START:
        raise ValueError(f"Baslangic tarihi gelistirme siniri oncesinde: {start.isoformat()} < {DEV_HARD_START.isoformat()}")
    if end > DEV_HARD_END:
        raise ValueError(f"Bitis tarihi 2026-05-01 sinirini asiyor: {end.isoformat()} > {DEV_HARD_END.isoformat()}")
    if start >= end:
        raise ValueError(f"Gecersiz pencere: {start.isoformat()} >= {end.isoformat()}")
    return start, end


def _read_tabular(path: Path) -> pd.DataFrame:
    assert_dev_path_safe(path)
    suf = path.suffix.lower()
    if suf == ".parquet":
        return pd.read_parquet(path)
    if suf in (".csv", ".gz"):
        return pd.read_csv(path)
    raise ValueError(f"Desteklenmeyen dosya uzantisi: {path}")


def _normalize_ts_index(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Zaman damgasini UTC DatetimeIndex yapar; ham yinelenen sayisini doner."""
    df = df.copy()
    ts_col = None
    for cand in ("timestamp", "open_time", "ts", "time", "datetime", "date"):
        if cand in df.columns:
            ts_col = cand
            break
    if ts_col is None:
        if isinstance(df.index, pd.DatetimeIndex):
            idx = df.index
        else:
            raise ValueError(f"Zaman sutunu bulunamadi: {list(df.columns)}")
    else:
        raw = df[ts_col]
        if pd.api.types.is_numeric_dtype(raw):
            med = float(raw.dropna().median()) if len(raw.dropna()) else 0.0
            unit = "ms" if med > 1e11 else "s"
            idx = pd.to_datetime(raw, unit=unit, utc=True)
        else:
            idx = pd.to_datetime(raw, utc=True)
        df = df.drop(columns=[ts_col])
    idx = pd.DatetimeIndex(idx)
    if idx.tz is None:
        idx = idx.tz_localize("UTC")
    else:
        idx = idx.tz_convert("UTC")
    df.index = idx
    df = df.sort_index()
    dup_count = int(df.index.duplicated(keep="last").sum())
    if dup_count > 0:
        df = df[~df.index.duplicated(keep="last")]
    return df, dup_count


def audit_ohlcv_df(df: pd.DataFrame, tf: str, start: datetime, end: datetime, dup_count: int = 0) -> dict[str, Any]:
    """Eksik mum, duplicate timestamp, OHLC tutarsizligi ve sinir disi kayit denetimi."""
    step_min = TF_MINUTES[tf]
    post_cutoff = int((df.index >= pd.Timestamp(DEV_HARD_END)).sum())
    sub = df[(df.index >= pd.Timestamp(start)) & (df.index < pd.Timestamp(end))].copy()
    for c in OHLCV_COLS:
        if c not in sub.columns:
            raise ValueError(f"{tf} verisinde eksik sutun: {c}")
        sub[c] = pd.to_numeric(sub[c], errors="coerce")

    n_rows = len(sub)
    expected_bars = int((end - start).total_seconds() // (step_min * 60))
    missing_bars = max(0, expected_bars - n_rows)

    nan_rows = int(sub[list(OHLCV_COLS)].isna().any(axis=1).sum())
    non_pos = int(((sub["open"] <= 0) | (sub["high"] <= 0) | (sub["low"] <= 0) | (sub["close"] <= 0) | (sub["volume"] < 0)).sum())
    ohlc_bad = int(
        (
            (sub["high"] < sub[["open", "close"]].max(axis=1))
            | (sub["low"] > sub[["open", "close"]].min(axis=1))
            | (sub["high"] < sub["low"])
        ).sum()
    )
    return {
        "tf": tf,
        "rows_in_window": n_rows,
        "expected_bars": expected_bars,
        "missing_bars": missing_bars,
        "missing_pct": round(100.0 * missing_bars / max(expected_bars, 1), 4),
        "duplicate_timestamps_raw": dup_count,
        "post_cutoff_rows_excluded": post_cutoff,
        "nan_or_inf_rows": nan_rows,
        "non_positive_rows": non_pos,
        "ohlc_inconsistent_rows": ohlc_bad,
        "first_ts": sub.index[0].isoformat() if n_rows else None,
        "last_ts": sub.index[-1].isoformat() if n_rows else None,
    }


def aggregate_1m_completed_utc(df_1m: pd.DataFrame, target_tf: str) -> pd.DataFrame:
    """1m mumlarindan YALNIZCA tam kapanmis (eksiksiz) UTC araliklarindan 15m/1h/4h uretir."""
    if target_tf not in ("15m", "1h", "4h"):
        raise ValueError(f"Gecersiz hedef zaman dilimi: {target_tf}")
    need_count = TF_MINUTES[target_tf]
    rule = {"15m": "15min", "1h": "1h", "4h": "4h"}[target_tf]
    # Yalnizca < DEV_HARD_END verisi
    clean = df_1m[df_1m.index < pd.Timestamp(DEV_HARD_END)][list(OHLCV_COLS)].copy()
    grp = clean.resample(rule, label="left", closed="left")
    counts = grp["close"].count()
    agg = grp.agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    # YALNIZCA tam `need_count` adet 1m barina sahip tamamlanmis UTC pencereleri koru
    completed = agg[counts == need_count].dropna()
    return completed


def audit_series_gaps(df: pd.DataFrame | None, expected_step_min: int, start: datetime, end: datetime, name: str) -> dict[str, Any]:
    if df is None or len(df) == 0:
        return {"series": name, "present": False, "rows_in_window": 0, "expected_rows": 0, "missing_rows": 0}
    sub = df[(df.index >= pd.Timestamp(start)) & (df.index < pd.Timestamp(end))]
    n = len(sub)
    exp = int((end - start).total_seconds() // (expected_step_min * 60))
    return {
        "series": name,
        "present": True,
        "rows_in_window": n,
        "expected_rows": exp,
        "missing_rows": max(0, exp - n),
        "first_ts": sub.index[0].isoformat() if n else None,
        "last_ts": sub.index[-1].isoformat() if n else None,
    }


def discover_dev_files(dev_root: Path) -> dict[str, Path]:
    """DEV_ROOT altinda BTCUSDT 1m/15m/1h/4h OHLCV, mark price ve funding dosyalarini bulur."""
    assert_dev_path_safe(dev_root)
    if not dev_root.exists():
        raise FileNotFoundError(f"DEV_ROOT bulunamadi: {dev_root}")
    found: dict[str, Path] = {}
    candidates = sorted(
        p for p in dev_root.rglob("*")
        if p.is_file() and p.suffix.lower() in (".parquet", ".csv", ".gz", ".sqlite", ".db")
    )
    for p in candidates:
        low = p.name.lower()
        if any(tok in str(p).lower() for tok in FORBIDDEN_PATH_TOKENS):
            continue
        if "btc" not in low:
            continue
        if "funding" in low and "funding" not in found:
            found["funding"] = p
        elif "mark" in low and "mark" not in found:
            found["mark"] = p
        else:
            for tf in ("1m", "15m", "1h", "4h"):
                if f"_{tf}" in low or f"-{tf}" in low or f".{tf}." in low:
                    if tf not in found:
                        found[tf] = p
    return found


def compute_backtest_metrics(
    trades: list[Any],
    decisions: list[Any],
    *,
    wallet_start: float,
    wallet_end: float,
) -> dict[str, Any]:
    """FAZ 2A Bolum 4 tum performans metriklerini hesaplar."""
    n = len(trades)
    pnls = [float(t.realized_pnl) for t in trades]
    gross_pnls = [float(t.gross_pnl) for t in trades]
    fees = [float(t.fee_entry) + float(t.fee_exit) for t in trades]
    fundings = [float(t.funding_paid) for t in trades]
    slippages = [
        float(getattr(t, "slippage_entry", 0.0) or 0.0) + float(getattr(t, "slippage_exit", 0.0) or 0.0)
        for t in trades
    ]
    r_vals = []
    for t in trades:
        ra = float(getattr(t, "risk_amount", 0.0) or 0.0)
        if ra > 0:
            r_vals.append(float(t.realized_pnl) / ra)

    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    pf = (gross_profit / gross_loss) if gross_loss > 0 else (float("inf") if gross_profit > 0 else 0.0)
    win_rate = (len(wins) / n) if n else 0.0
    expectancy = (sum(pnls) / n) if n else 0.0
    avg_r = (sum(r_vals) / len(r_vals)) if r_vals else 0.0

    # Equity curve & drawdown
    eq = wallet_start
    peak = wallet_start
    max_dd_abs = 0.0
    max_dd_pct = 0.0
    rets = []
    for p in pnls:
        prev_eq = eq
        eq += p
        if prev_eq > 0:
            rets.append(p / prev_eq)
        if eq > peak:
            peak = eq
        dd = peak - eq
        if dd > max_dd_abs:
            max_dd_abs = dd
            max_dd_pct = (dd / peak) * 100.0 if peak > 0 else 0.0

    arr = np.asarray(rets, dtype=float)
    sharpe = 0.0
    sortino = 0.0
    if len(arr) >= 2:
        sd = float(np.std(arr, ddof=1))
        if sd > 1e-12:
            sharpe = float(np.mean(arr) / sd * math.sqrt(len(arr)))
        down = arr[arr < 0]
        if len(down) >= 2:
            dsd = float(np.std(down, ddof=1))
            if dsd > 1e-12:
                sortino = float(np.mean(arr) / dsd * math.sqrt(len(arr)))

    # Aylik, setup ve yon kirilimlari
    monthly: dict[str, dict[str, Any]] = defaultdict(lambda: {"trades": 0, "net_pnl": 0.0})
    by_setup: dict[str, dict[str, Any]] = defaultdict(lambda: {"trades": 0, "wins": 0, "net_pnl": 0.0})
    by_side: dict[str, dict[str, Any]] = defaultdict(lambda: {"trades": 0, "wins": 0, "net_pnl": 0.0})
    for t in trades:
        ym = pd.Timestamp(t.exit_ts).strftime("%Y-%m") if getattr(t, "exit_ts", None) else "unknown"
        pnl = float(t.realized_pnl)
        monthly[ym]["trades"] += 1
        monthly[ym]["net_pnl"] += pnl
        by_setup[t.setup]["trades"] += 1
        by_setup[t.setup]["wins"] += int(pnl > 0)
        by_setup[t.setup]["net_pnl"] += pnl
        by_side[t.side]["trades"] += 1
        by_side[t.side]["wins"] += int(pnl > 0)
        by_side[t.side]["net_pnl"] += pnl

    # ML1 veto / kabul oranlari
    ml_veto = sum(1 for d in decisions if d.final_action == "skipped" and d.skip_reason in ("ml_filter", "ml_no_model"))
    ml_entered = sum(1 for d in decisions if d.final_action == "entered")
    ml_total = ml_veto + ml_entered

    return {
        "total_trades": n,
        "wallet_start": round(wallet_start, 6),
        "wallet_end": round(wallet_end, 6),
        "net_return_pct": round(100.0 * (wallet_end - wallet_start) / max(wallet_start, 1e-9), 4),
        "gross_pnl": round(sum(gross_pnls), 6),
        "net_pnl": round(sum(pnls), 6),
        "profit_factor": round(pf, 4) if math.isfinite(pf) else "inf",
        "win_rate_pct": round(100.0 * win_rate, 2),
        "expectancy": round(expectancy, 6),
        "avg_r": round(avg_r, 4),
        "max_drawdown_abs": round(max_dd_abs, 6),
        "max_drawdown_pct": round(max_dd_pct, 4),
        "sharpe": round(sharpe, 4),
        "sortino": round(sortino, 4),
        "total_fees": round(sum(fees), 6),
        "total_funding": round(sum(fundings), 6),
        "total_slippage": round(sum(slippages), 6),
        "ml1_veto_count": ml_veto,
        "ml1_accept_count": ml_entered,
        "ml1_veto_rate_pct": round(100.0 * ml_veto / max(ml_total, 1), 2),
        "ml1_accept_rate_pct": round(100.0 * ml_entered / max(ml_total, 1), 2),
        "monthly": dict(sorted(monthly.items())),
        "by_setup": dict(sorted(by_setup.items())),
        "by_side": dict(sorted(by_side.items())),
    }


def prepare_dev_dataset(dev_root: Path, start: datetime, end: datetime) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    """DEV_ROOT verilerini yukler, 1m -> 15m/1h/4h (yalnizca tamamlanmis UTC) uretir ve veri kalite denetimi yapar."""
    start, end = clamp_dev_window(start, end)
    files = discover_dev_files(dev_root)
    report: dict[str, Any] = {
        "dev_root": str(dev_root),
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "discovered_files": {k: str(v) for k, v in files.items()},
        "ohlcv_audits": {},
        "series_audits": {},
    }
    dfs: dict[str, pd.DataFrame] = {}

    # 1. Once mevcut OHLCV dosyalarini oku
    for tf in ("1m", "15m", "1h", "4h"):
        if tf in files and files[tf].suffix.lower() in (".parquet", ".csv", ".gz"):
            raw = _read_tabular(files[tf])
            norm, dups = _normalize_ts_index(raw)
            report["ohlcv_audits"][tf] = audit_ohlcv_df(norm, tf, start, end, dup_count=dups)
            dfs[tf] = norm[(norm.index >= pd.Timestamp(DEV_HARD_START)) & (norm.index < pd.Timestamp(end))][list(OHLCV_COLS)].copy()

    # 2. 1m varsa eksik 15m/1h/4h mumlarini YALNIZCA tamamlanmis UTC araliklarindan uret
    if "1m" in dfs:
        for tf in ("15m", "1h", "4h"):
            if tf not in dfs:
                agg = aggregate_1m_completed_utc(dfs["1m"], tf)
                report["ohlcv_audits"][f"{tf}_from_1m"] = audit_ohlcv_df(agg, tf, start, end, dup_count=0)
                dfs[tf] = agg

    # 3. 4h'den ASLA yapay 15m/1h uretme
    for tf in ("15m", "1h"):
        if tf not in dfs:
            report["ohlcv_audits"][tf] = {
                "tf": tf,
                "status": "MISSING_NO_FABRICATION",
                "note": "1m veya dogrudan 15m/1h verisi yok; 4h verisinden yapay bar uretilmedi.",
            }

    # 4. Mark price ve funding denetimi
    mark_df = None
    if "mark" in files and files["mark"].suffix.lower() in (".parquet", ".csv", ".gz"):
        mark_df, _ = _normalize_ts_index(_read_tabular(files["mark"]))
    report["series_audits"]["mark_price"] = audit_series_gaps(mark_df, 60, start, end, "mark_price")

    fund_df = None
    if "funding" in files and files["funding"].suffix.lower() in (".parquet", ".csv", ".gz"):
        fund_df, _ = _normalize_ts_index(_read_tabular(files["funding"]))
    report["series_audits"]["funding_8h"] = audit_series_gaps(fund_df, 480, start, end, "funding_8h")
    if fund_df is not None:
        dfs["funding"] = fund_df[(fund_df.index >= pd.Timestamp(DEV_HARD_START)) & (fund_df.index < pd.Timestamp(end))]

    return dfs, report




def _populate_dev_sqlite(db_path: Path, pair: str, dfs: dict[str, pd.DataFrame], *, now: datetime) -> None:
    """Dogrulanmis gercek gelistirme verisinden izole MarketStore SQLite yazar (eksik fiyat uydurmaz)."""
    from trader_engine.marketdata.store import MarketStore

    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    store = MarketStore(db_path)
    try:
        for tf in ("1m", "15m", "1h", "4h"):
            if tf in dfs and len(dfs[tf]) > 0:
                store.upsert_bars(pair, tf, dfs[tf][list(OHLCV_COLS)], now=now)
        if "funding" in dfs and len(dfs["funding"]) > 0:
            fdf = dfs["funding"]
            rate_col = next((c for c in ("funding_rate", "rate", "fundingRate") if c in fdf.columns), None)
            if rate_col is not None:
                pts = [
                    (ts.to_pydatetime(), float(r[rate_col]))
                    for ts, r in fdf.iterrows()
                    if math.isfinite(float(r[rate_col]))
                ]
                if pts and hasattr(store, "upsert_funding"):
                    store.upsert_funding(pair, pts)
    finally:
        store.close()


def run_reference_backtest(
    dev_root: Path,
    out_dir: Path,
    *,
    start: datetime = DEFAULT_REF_START,
    end: datetime = DEFAULT_REF_END,
    tfs: tuple[str, ...] = ("15m", "1h"),
    ml_modes: tuple[bool, ...] = (False, True),
    pair: str = "BTC/USDT",
) -> dict[str, Any]:
    """DEV_ROOT gercek gelistirme verisiyle optimizasyonsuz referans backtest (gercek Engine + PaperBroker)."""
    from trader_core import ledger as L
    from trader_engine.clock import SimClock
    from trader_engine.config import load_config
    from trader_engine.engine import build_engine
    from trader_engine.strategies.neon_v1 import NeonV1Strateji

    start, end = clamp_dev_window(start, end)
    out_dir.mkdir(parents=True, exist_ok=True)
    dfs, audit = prepare_dev_dataset(dev_root, start, end)
    (out_dir / "data_quality_report.json").write_text(
        json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    results: dict[str, Any] = {"audit": audit, "runs": {}}
    summary_rows = [
        [
            "tf", "ml1_enabled", "status", "total_trades", "net_return_pct", "gross_pnl", "net_pnl",
            "profit_factor", "win_rate_pct", "expectancy", "avg_r", "max_drawdown_pct",
            "sharpe", "sortino", "total_fees", "total_funding", "total_slippage",
            "ml1_veto_rate_pct", "ml1_accept_rate_pct",
        ]
    ]

    strat = NeonV1Strateji()
    default_params = {sp.name: sp.default for sp in strat.info.param_specs}

    for tf in tfs:
        if tf not in dfs or "4h" not in dfs or len(dfs[tf]) == 0 or len(dfs["4h"]) == 0:
            for ml_on in ml_modes:
                key = f"{tf}_ml{'on' if ml_on else 'off'}"
                results["runs"][key] = {"status": "SKIPPED_MISSING_DATA", "tf": tf, "ml1_enabled": ml_on}
                summary_rows.append([tf, ml_on, "SKIPPED_MISSING_DATA"] + [""] * 16)
            continue

        db_path = out_dir / f"market_{tf}.sqlite"
        _populate_dev_sqlite(db_path, pair, dfs, now=end)

        for ml_on in ml_modes:
            key = f"{tf}_ml{'on' if ml_on else 'off'}"
            run_dir = out_dir / f"run_{key}"
            run_dir.mkdir(parents=True, exist_ok=True)
            cfg_base = Path(__file__).resolve().parents[1] / "config" / "paper.yaml"
            cfg = load_config(cfg_base)
            # Izole calisma dizini + gercek strateji + default parametreler
            import dataclasses
            ml1_cfg = dict(cfg.ml1)
            ml1_cfg["aktif"] = bool(ml_on)
            ml1_cfg["dizin"] = str(run_dir / "ml1")
            cfg = dataclasses.replace(
                cfg,
                pairs=(pair,),
                strategy="neon_v1",
                ledger_path=run_dir / "ledger.sqlite",
                state_path=run_dir / "state.sqlite",
                market_db=db_path,
                status_path=run_dir / "status.json",
                kill_file=run_dir / "KILL",
                pause_file=run_dir / "PAUSE",
                ml1=ml1_cfg,
            )
            led = L.open_ledger(cfg.ledger_path, cfg.bot, create=True, migrate=False)
            try:
                p_map = dict(default_params)
                p_map["trigger_tf"] = tf
                led.init_params(p_map, reason="strategy:neon_v1@1.0 faz2a_ref")
            finally:
                led.close()

            eng = build_engine(cfg, clock=SimClock(start))
            try:
                eng.start()
                w0 = float(eng.broker.account().wallet)
                eng.run_range(start, end, active_only=True)
                w1 = float(eng.broker.account().wallet)
                trades = eng.ledger.list_closed_trades()
                decs = eng.ledger.list_decisions()
                metrics = compute_backtest_metrics(trades, decs, wallet_start=w0, wallet_end=w1)
                metrics["status"] = "OK"
                metrics["tf"] = tf
                metrics["ml1_enabled"] = ml_on
                results["runs"][key] = metrics
                summary_rows.append([
                    tf, ml_on, "OK", metrics["total_trades"], metrics["net_return_pct"],
                    metrics["gross_pnl"], metrics["net_pnl"], metrics["profit_factor"],
                    metrics["win_rate_pct"], metrics["expectancy"], metrics["avg_r"],
                    metrics["max_drawdown_pct"], metrics["sharpe"], metrics["sortino"],
                    metrics["total_fees"], metrics["total_funding"], metrics["total_slippage"],
                    metrics["ml1_veto_rate_pct"], metrics["ml1_accept_rate_pct"],
                ])
            finally:
                eng.shutdown("faz2a_ref_done")

    (out_dir / "reference_backtest_full.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    with (out_dir / "reference_backtest_summary.csv").open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(summary_rows)
    return results


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SG-ML-Otonom FAZ 2A DEV_ROOT Veri Hazirlama ve Referans Backtest")
    ap.add_argument("--dev-root", required=True, type=Path, help="Gercek gelistirme verisi kok dizini (holdout HARIC)")
    ap.add_argument("--out", required=True, type=Path, help="Cikti rapor dizini")
    ap.add_argument("--start", default="2024-09-01T00:00:00Z", help="Referans baslangic UTC (min 2021-09-01)")
    ap.add_argument("--end", default="2026-05-01T00:00:00Z", help="Referans bitis UTC haric (max 2026-05-01)")
    ap.add_argument("--tfs", default="15m,1h", help="Virgul ayirmali zaman dilimleri (15m,1h)")
    ap.add_argument("--audit-only", action="store_true", help="Yalnizca veri hazirlama ve kalite denetimi yap")
    args = ap.parse_args(argv)

    start = parse_utc(args.start)
    end = parse_utc(args.end)
    args.out.mkdir(parents=True, exist_ok=True)
    tfs = tuple(t.strip() for t in args.tfs.split(",") if t.strip())

    if args.audit_only:
        _, audit = prepare_dev_dataset(args.dev_root, start, end)
        (args.out / "data_quality_report.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(audit, indent=2, ensure_ascii=False))
    else:
        res = run_reference_backtest(args.dev_root, args.out, start=start, end=end, tfs=tfs)
        print(json.dumps({k: v.get("status") for k, v in res["runs"].items()}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
