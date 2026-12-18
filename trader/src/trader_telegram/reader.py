"""GÖREV-12C salt-okunur veri okuyucu ve 32 strateji performans/ML1 hesaplayıcı.

Güvenlik ve bütünlük ilkeleri:
- Motor (trader_engine) asla import edilmez.
- Tüm SQLite dosyaları yalnızca salt-okunur (mode=ro) açılır; orijinal dosyalara veya WAL'a yazılmaz.
- Eksik veride sayı uydurulmaz ('Veri yok' + gerekçe).
- Farklı para birimleri (TRY, USD, USDT) doğrudan toplanmaz; ortak ölçü R'dir.
- Eski/süresi dolmuş bildirim kayıtları güncel sinyal gibi gösterilmez.
- Yalnızca 10 Ana Strateji (paper_strategies.json -> main) aktif sinyal listesine alınır.
"""
from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import replace
from collections import Counter
from collections.abc import Callable, Mapping
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path
from typing import Any
from urllib.parse import quote

from trader_core import ml1_gorunum as MG
from trader_core import panel_data as P

from .config import ControlCenterConfig
from .snapshot import pin_data_dir
from .menus import (
    ReadOnlySnapshot,
    fmt_tsi_short,
    parse_iso_utc,
)

UTC = timezone.utc
TR = timezone(timedelta(hours=3))
CRYPTO_FRESH_MAX_AGE_S = 8 * 3600  # 4H mumlar için 8 saat tazelik eşiği
MIN_BUCKET_SAMPLE = 5
MAX_TRADES_PER_STRATEGY = 50


def _read_json_safe(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _connect_sqlite_ro(path: Path) -> sqlite3.Connection | None:
    if not path.is_file():
        return None
    uri = f"file:{quote(str(path.resolve()))}?mode=ro"
    try:
        return sqlite3.connect(uri, uri=True, timeout=2.0)
    except sqlite3.Error:
        try:
            return sqlite3.connect(f"{uri}&immutable=1", uri=True, timeout=2.0)
        except sqlite3.Error:
            return None


def _f(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _compute_max_dd_r(r_series: list[float]) -> float | None:
    """Kronolojik (eskiden yeniye) R serisinden maksimum düşüşü (<= 0.0) hesaplar."""
    vals = [float(v) for v in r_series if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))]
    if not vals:
        return None
    cum = 0.0
    peak = 0.0
    worst_dd = 0.0
    for rv in vals:
        cum += rv
        if cum > peak:
            peak = cum
        dd = cum - peak
        if dd < worst_dd:
            worst_dd = dd
    return round(worst_dd, 3)


def _day_start_tr_utc(now: datetime, days_back: int = 0) -> datetime:
    d0 = now.astimezone(TR).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days_back)
    return d0.astimezone(UTC)


def _infer_market_from_pair(pair: str, features: Mapping[str, Any] | None = None) -> str:
    ft = features if isinstance(features, Mapping) else {}
    inst = str(ft.get("instrument_id") or "").upper()
    qcur = str(ft.get("quote_currency") or "").upper()
    if inst.startswith("BIST:") or qcur == "TRY" or pair.upper().endswith(".IS"):
        return "bist"
    if inst.startswith(("DUKASCOPY:", "OANDA:", "COMMODITY:", "GLOBAL:")):
        return "commodity"
    if inst.startswith(("NASDAQ:", "NYSE:", "ARCA:", "ALPACA:")):
        return "us"
    if inst.startswith(("BINANCE:", "KUCOIN:", "OKX:")) or pair.upper().endswith("USDT"):
        return "crypto"
    return "crypto"


def _symbol_from_inst(inst_id: str) -> str:
    s = str(inst_id or "?")
    return s.split(":")[1] if ":" in s else s


def _compute_period_perf(
    closed: list[dict[str, Any]],
    skipped: list[dict[str, Any]],
    since: datetime | None,
    *,
    history_truncated: bool = False,
    history_limit: int | None = None,
    total_available: int | None = None,
) -> dict[str, Any]:
    sel = [t for t in closed if since is None or (t["exit_ts"] is not None and t["exit_ts"] >= since)]
    sel_sk = [d for d in skipped if since is None or (d["ts"] is not None and d["ts"] >= since)]
    n = len(sel)
    rs = [t["r_multiple"] for t in sel if t["r_multiple"] is not None]
    wins = sum(1 for r in rs if r > 0.0)
    losses = sum(1 for r in rs if r <= 0.0)
    pos_r = math.fsum(r for r in rs if r > 0.0)
    neg_r = math.fsum(abs(r) for r in rs if r < 0.0)
    total_r = math.fsum(rs) if rs else None
    avg_r = (total_r / len(rs)) if rs else None
    pf = (pos_r / neg_r) if (neg_r > 0.0) else None

    max_dd_r: float | None = None
    if rs:
        ordered = sorted(
            (t for t in sel if t["r_multiple"] is not None),
            key=lambda x: x["exit_ts"] or datetime.min.replace(tzinfo=UTC),
        )
        cum = 0.0
        peak = 0.0
        worst_dd = 0.0
        for t in ordered:
            cum += float(t["r_multiple"])
            peak = max(peak, cum)
            worst_dd = min(worst_dd, cum - peak)
        max_dd_r = worst_dd

    by_market: dict[str, dict[str, Any]] = {}
    for t in sel:
        mkt = t["market"]
        bucket = by_market.setdefault(mkt, {"n": 0, "total_r": 0.0})
        bucket["n"] += 1
        if t["r_multiple"] is not None:
            bucket["total_r"] += float(t["r_multiple"])

    skip_counts = Counter(d["reason"] for d in sel_sk if d.get("reason"))
    exit_dts = [t["exit_ts"] for t in sel if isinstance(t.get("exit_ts"), datetime)]
    date_start = min(exit_dts).astimezone(UTC).isoformat() if exit_dts else None
    date_end = max(exit_dts).astimezone(UTC).isoformat() if exit_dts else None
    strat_ids = sorted(
        {str(t.get("strategy_id") or "").strip().upper() for t in sel if str(t.get("strategy_id") or "").strip()}
    )

    return {
        "n": n,
        "wins": wins,
        "losses": losses,
        "win_rate": (wins / len(rs) * 100.0) if rs else None,
        "total_r": round(total_r, 3) if total_r is not None else None,
        "avg_r": round(avg_r, 3) if avg_r is not None else None,
        "profit_factor": round(pf, 2) if pf is not None else None,
        "max_dd_r": round(max_dd_r, 3) if max_dd_r is not None else None,
        "by_market": {k: {"n": v["n"], "total_r": round(v["total_r"], 2)} for k, v in by_market.items()},
        "skipped_count": len(sel_sk),
        "skip_reasons": dict(skip_counts.most_common(4)),
        "date_start": date_start,
        "date_end": date_end,
        "strategy_count": len(strat_ids),
        "strategy_ids": strat_ids,
        "history_truncated": bool(history_truncated),
        "history_limit": int(history_limit) if (history_truncated and history_limit is not None) else None,
        "total_available": int(total_available) if (history_truncated and total_available is not None) else None,
    }


def _compute_ml1_summary(
    closed: list[dict[str, Any]],
    scored_decisions: list[float],
    durum: dict[str, Any] | None,
    model_doc: dict[str, Any] | None,
) -> dict[str, Any]:
    asama = (durum or {}).get("asama")
    if asama == "suzme":
        status_txt = "Aktif (Puanlama / Süzme)"
    elif asama == "ogrenme":
        status_txt = "Öğrenme aşaması"
    elif scored_decisions:
        status_txt = "Puanlama kayıtları mevcut (durum.json yok)"
    else:
        status_txt = "Veri yok (durum.json ve puanlı karar bulunamadı)"

    train_samples: Any = "Veri yok (model_32.json 4 kopyada yok)"
    roc_auc_txt = "Veri yok"
    if isinstance(model_doc, Mapping):
        ns = model_doc.get("n_samples") or model_doc.get("train_samples") or model_doc.get("total_samples")
        if isinstance(ns, int) and ns > 0:
            train_samples = f"{ns:,}".replace(",", ".")
        auc = _f(model_doc.get("roc_auc") or (model_doc.get("metrics") or {}).get("roc_auc"))
        if auc is not None:
            roc_auc_txt = f"{auc:.4f}"

    kal = (durum or {}).get("kalibrasyon")
    if isinstance(kal, Mapping) and kal.get("n") is not None:
        ece = _f(kal.get("ece"))
        kal_txt = (
            f"{'Geçti' if kal.get('gecti') else 'Geçmedi'} "
            f"(n={kal.get('n')}, sapma={f'%{ece*100:.1f}' if ece is not None else 'Veri yok'})"
        )
    else:
        kal_txt = "Henüz hesaplanmadı (gölge gözlem)"

    scored_closed = [t for t in closed if t["ml1_skor"] is not None and t["r_multiple"] is not None]
    bucket_defs = (
        ("0,60+", lambda s: s >= 0.60),
        ("0,50–0,60", lambda s: 0.50 <= s < 0.60),
        ("< 0,50", lambda s: s < 0.50),
    )
    buckets: list[str] = []
    for label, pred in bucket_defs:
        sub = [t for t in scored_closed if pred(float(t["ml1_skor"]))]
        if not sub:
            buckets.append(f"{label}: Veri yok (n=0)")
        elif len(sub) < MIN_BUCKET_SAMPLE:
            avg_r = math.fsum(float(t["r_multiple"]) for t in sub) / len(sub)
            buckets.append(f"{label}: Az örneklem (n={len(sub)}, ort. {avg_r:+.2f} R)")
        else:
            wins = sum(1 for t in sub if float(t["r_multiple"]) > 0.0)
            wr = wins / len(sub) * 100.0
            avg_r = math.fsum(float(t["r_multiple"]) for t in sub) / len(sub)
            buckets.append(f"{label}: %{wr:.1f} ({wins}/{len(sub)}) · ort. {avg_r:+.2f} R")

    dist_txt = "Veri yok"
    if scored_decisions:
        s_sorted = sorted(scored_decisions)
        med = s_sorted[len(s_sorted) // 2]
        dist_txt = f"n={len(s_sorted)} · min {s_sorted[0]:.2f} / medyan {med:.2f} / maks {s_sorted[-1]:.2f}"

    return {
        "status": status_txt,
        "train_samples": train_samples,
        "roc_auc": roc_auc_txt,
        "calibration": kal_txt,
        "score_dist": dist_txt,
        "scored_closed_n": len(scored_closed),
        "buckets": buckets,
    }


def _read_notifications_jsonl(
    path: Path,
    *,
    main_strategies: set[str],
    now: datetime,
    risk_map: Mapping[str, float],
) -> tuple[list[dict[str, Any]], int, str, str | None]:
    """notifications_main.jsonl okur: tanımlı stratejiler için süresi dolmamış aktif giriş sinyalleri."""
    if not path.exists():
        return [], 0, "missing", None
    if not path.is_file():
        return [], 0, "unreadable", "notifications_main.jsonl okunamadı (geçersiz dosya)."
    active: list[dict[str, Any]] = []
    expired_count = 0
    try:
        raw_text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [], 0, "unreadable", f"notifications_main.jsonl okunamadı ({type(exc).__name__})."

    non_empty_lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    if not non_empty_lines:
        return [], 0, "empty", None

    parsed_records = 0
    corrupt_lines = 0
    for raw in non_empty_lines:
        try:
            rec = json.loads(raw)
        except ValueError:
            corrupt_lines += 1
            continue
        if not isinstance(rec, Mapping):
            corrupt_lines += 1
            continue
        # Kapanış bildirimleri aktif giriş sinyali listesine eklenmez
        if str(rec.get("schema") or "") == "main_close_notification/1":
            parsed_records += 1
            continue

        raw_s_ids = rec.get("short_strategy_ids", [])
        if raw_s_ids is None:
            raw_s_ids = []
        if not isinstance(raw_s_ids, list) or any(not isinstance(s, str) for s in raw_s_ids):
            corrupt_lines += 1
            continue
        parsed_records += 1
        s_ids = [s.strip().upper() for s in raw_s_ids if s.strip()]
        if not s_ids:
            sel_s = str(rec.get("selected_strategy_id") or "").strip().upper()
            if sel_s:
                s_ids = [sel_s]
        allowed_s = [s for s in s_ids if s in main_strategies]
        if not allowed_s:
            continue

        payload = rec.get("payload") if isinstance(rec.get("payload"), Mapping) else {}
        ts_block = payload.get("timestamps") if isinstance(payload.get("timestamps"), Mapping) else {}
        expiry_dt = parse_iso_utc(rec.get("expiry_ts") or ts_block.get("expiry_ts"))
        decision_dt = parse_iso_utc(rec.get("decision_ts") or ts_block.get("bar_close_ts"))

        is_expired = False
        if expiry_dt is not None:
            is_expired = expiry_dt < now
        elif decision_dt is not None:
            is_expired = (now - decision_dt) > timedelta(hours=24)
        else:
            is_expired = True

        if is_expired:
            expired_count += 1
            continue

        mkt = str(rec.get("market") or "crypto").lower()
        inst_id = str(rec.get("instrument_id") or "?")
        sym = _symbol_from_inst(inst_id)
        active.append(
            {
                "group_id": rec.get("group_id"),
                "selected_signal_id": rec.get("selected_signal_id"),
                "signal_id": rec.get("selected_signal_id") or rec.get("signal_id") or rec.get("group_id"),
                "decision_ts": rec.get("decision_ts") or ts_block.get("bar_close_ts"),
                "instrument_id": inst_id,
                "symbol": sym,
                "market": mkt,
                "direction": str(payload.get("direction") or rec.get("direction") or "-"),
                "timeframe": str(payload.get("timeframe") or rec.get("timeframe") or "-"),
                "strategies": allowed_s,
                "strategy_id": allowed_s[0],
                "entry_price": payload.get("signal_close", "Veri yok"),
                "stop": payload.get("initial_stop", "Veri yok"),
                "exit_policy": payload.get("exit_policy") or "-",
                "target": None,
                "last_price": payload.get("signal_close", "Veri yok"),
                "last_price_ts": fmt_tsi_short(decision_dt),
                "risk_pct": float(risk_map.get(mkt, 0.01)),
                "ml1_skor": _f(rec.get("ml1_skor")),
                "expiry_tsi": fmt_tsi_short(expiry_dt),
            }
        )

    if corrupt_lines > 0 and parsed_records == 0:
        return (
            [],
            0,
            "unreadable",
            f"notifications_main.jsonl geçersiz JSON ({corrupt_lines} satır okunamadı).",
        )
    if corrupt_lines > 0:
        return (
            active,
            expired_count,
            "partial_error",
            f"notifications_main.jsonl içinde {corrupt_lines} bozuk satır atlandı.",
        )
    return active, expired_count, "ok", None


def _read_virtual_table_summary(path: Path, table_name: str) -> dict[str, Any] | None:
    """shadow_trades.sqlite / hidden_archive.sqlite tablosunu şema-duyarlı (3 veya 37 sütun) salt-okunur okur."""
    con = _connect_sqlite_ro(path)
    if con is None:
        return None
    try:
        cols_info = con.execute(f"PRAGMA table_info({table_name})").fetchall()
        avail_cols = {str(c[1]) for c in cols_info}
        if not {"short_strategy_id", "status", "net_r"}.issubset(avail_cols):
            return None

        wanted = [
            "short_strategy_id",
            "status",
            "net_r",
            "instrument_id",
            "market",
            "timeframe",
            "direction",
            "entry_ts",
            "entry_price",
            "effective_entry_price",
            "initial_stop",
            "exit_policy",
            "exit_ts",
            "exit_price",
            "exit_reason",
            "bars_held",
            "unrealized_r",
            "pnl_try",
            "pnl_usd",
            "ml1_skor",
        ]
        sel_cols = [c for c in wanted if c in avail_cols]
        rows = con.execute(f"SELECT {', '.join(sel_cols)} FROM {table_name}").fetchall()
    except sqlite3.Error:
        return None
    finally:
        con.close()

    by_strat: dict[str, dict[str, Any]] = {}
    total_closed = 0
    total_open = 0
    total_net_r = 0.0
    total_wins = 0

    for raw_row in rows:
        rec = dict(zip(sel_cols, raw_row))
        sid_s = str(rec.get("short_strategy_id") or "?").strip().upper()
        status = str(rec.get("status") or "").strip().lower()
        st = by_strat.setdefault(
            sid_s,
            {
                "closed": 0,
                "open": 0,
                "wins": 0,
                "net_r": 0.0,
                "open_trades": [],
                "closed_trades": [],
                "all_closed_r": [],
            },
        )
        iid = str(rec.get("instrument_id") or "")
        trade_item = {
            "instrument_id": iid,
            "symbol": _symbol_from_inst(iid) if iid else "?",
            "market": str(rec.get("market") or ""),
            "timeframe": str(rec.get("timeframe") or "-"),
            "direction": str(rec.get("direction") or "-"),
            "entry_ts": rec.get("entry_ts"),
            "entry_price": _f(rec.get("effective_entry_price")) or _f(rec.get("entry_price")),
            "stop": _f(rec.get("initial_stop")),
            "exit_policy": str(rec.get("exit_policy") or "-"),
            "exit_ts": rec.get("exit_ts"),
            "exit_price": _f(rec.get("exit_price")),
            "exit_reason": rec.get("exit_reason"),
            "bars_held": rec.get("bars_held"),
            "net_r": _f(rec.get("net_r")),
            "unrealized_r": _f(rec.get("unrealized_r")),
            "pnl_try": _f(rec.get("pnl_try")),
            "pnl_usd": _f(rec.get("pnl_usd")),
            "ml1_skor": _f(rec.get("ml1_skor")),
        }

        if status == "closed":
            total_closed += 1
            st["closed"] += 1
            rv_raw = _f(rec.get("net_r"))
            rv = rv_raw if rv_raw is not None else 0.0
            total_net_r += rv
            st["net_r"] += rv
            if rv > 0.0:
                total_wins += 1
                st["wins"] += 1
            if rv_raw is not None:
                st["all_closed_r"].append((str(rec.get("exit_ts") or ""), rv_raw))
            if iid:
                st["closed_trades"].append(trade_item)
        elif status == "open":
            total_open += 1
            st["open"] += 1
            if iid:
                st["open_trades"].append(trade_item)

    by_strategy_detail: dict[str, dict[str, Any]] = {}
    for k, v in by_strat.items():
        v["open_trades"].sort(key=lambda x: str(x.get("entry_ts") or ""), reverse=True)
        v["closed_trades"].sort(key=lambda x: str(x.get("exit_ts") or ""), reverse=True)
        chron_r = [rv for _, rv in sorted(v["all_closed_r"], key=lambda x: x[0])]
        max_dd_r = _compute_max_dd_r(chron_r)
        by_strategy_detail[k] = {
            "strategy_id": k,
            "closed": v["closed"],
            "open": v["open"],
            "win_rate": (v["wins"] / v["closed"] * 100.0) if v["closed"] else None,
            "net_r": round(v["net_r"], 2),
            "avg_r": round(v["net_r"] / v["closed"], 3) if v["closed"] else None,
            "max_dd_r": max_dd_r,
            "r_series": chron_r,
            "open_trades": v["open_trades"][:MAX_TRADES_PER_STRATEGY],
            "closed_trades": v["closed_trades"][:MAX_TRADES_PER_STRATEGY],
        }

    ranked = sorted(
        (
            {
                "strategy_id": k,
                "closed": d["closed"],
                "open": d["open"],
                "win_rate": d["win_rate"],
                "net_r": d["net_r"],
                "avg_r": d["avg_r"],
                "max_dd_r": d["max_dd_r"],
            }
            for k, d in by_strategy_detail.items()
        ),
        key=lambda x: (x["net_r"], x["closed"]),
        reverse=True,
    )
    return {
        "total_rows": len(rows),
        "closed": total_closed,
        "open": total_open,
        "win_rate": (total_wins / total_closed * 100.0) if total_closed else None,
        "total_net_r": round(total_net_r, 2),
        "avg_r": round(total_net_r / total_closed, 3) if total_closed else None,
        "strategies": ranked,
        "by_strategy": by_strategy_detail,
    }


def _read_shadow_summary(
    ozet_doc: dict[str, Any] | None,
    shadow_db_path: Path,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    db_sum = _read_virtual_table_summary(shadow_db_path, "shadow_trades")
    if db_sum is not None:
        wr_txt = f"%{db_sum['win_rate']:.1f}" if db_sum["win_rate"] is not None else "Veri yok"
        return (
            {
                "source": "shadow_trades.sqlite",
                "summary_line": (
                    f"Kapanan: {db_sum['closed']} · Açık: {db_sum['open']} · "
                    f"Başarı: {wr_txt} (n={db_sum['closed']}) · Net: {db_sum['total_net_r']:+.2f} R"
                ),
                "top_strategies": db_sum["strategies"][:6],
            },
            dict(db_sum.get("by_strategy") or {}),
        )

    if isinstance(ozet_doc, Mapping) and isinstance(ozet_doc.get("olcumler"), Mapping):
        havuz = ozet_doc["olcumler"].get("golge_havuzu")
        if isinstance(havuz, Mapping):
            gos = havuz.get("gosterim") or []
            parts = [f"{k}: {v}" for k, v in gos if isinstance(k, str)]
            top_list: list[dict[str, Any]] = []
            for key, blk in ozet_doc["olcumler"].items():
                if not key.startswith("golge_") or key == "golge_havuzu" or not isinstance(blk, Mapping):
                    continue
                sid = key.removeprefix("golge_").upper()
                gmap = {str(k): str(v) for k, v in (blk.get("gosterim") or []) if isinstance(k, str)}
                top_list.append(
                    {
                        "strategy_id": sid,
                        "label": f"{sid}: {gmap.get('Kapanan / Açık', '-')} · WR {gmap.get('Kazanma oranı', '—')} · {gmap.get('Net R', '—')}",
                    }
                )
            return (
                {
                    "source": "olcum/ozet.json",
                    "summary_line": " · ".join(parts) if parts else "Ölçüm özeti mevcut.",
                    "top_strategies": top_list[:6],
                },
                {},
            )

    return {}, {}


def _build_main_strategy_details(
    main_strategies: tuple[str, ...],
    open_positions: list[dict[str, Any]],
    closed_trades: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    details: dict[str, dict[str, Any]] = {}
    for sid in main_strategies:
        op_items: list[dict[str, Any]] = []
        for p in open_positions:
            psid = str(p.get("strategy_id") or "").strip().upper()
            if psid == sid:
                op_items.append(
                    {
                        "instrument_id": p.get("instrument_id"),
                        "symbol": str(p.get("pair") or _symbol_from_inst(str(p.get("instrument_id") or ""))),
                        "market": p.get("market"),
                        "timeframe": p.get("timeframe") or "-",
                        "direction": p.get("side"),
                        "entry_ts": p.get("entry_ts"),
                        "entry_price": _f(p.get("entry_price")),
                        "stop": _f(p.get("stop")),
                        "unrealized_r": _f(p.get("unrealized_r")),
                    }
                )
        cl_items: list[dict[str, Any]] = []
        net_r = 0.0
        wins = 0
        for t in closed_trades:
            tsid = str(t.get("strategy_id") or "").strip().upper()
            if tsid == sid:
                rv = _f(t.get("r_multiple"))
                if rv is not None:
                    net_r += rv
                    if rv > 0.0:
                        wins += 1
                cl_items.append(
                    {
                        "pair": t.get("pair"),
                        "symbol": str(t.get("pair") or "?"),
                        "market": t.get("market"),
                        "timeframe": t.get("timeframe") or "-",
                        "direction": t.get("side"),
                        "exit_ts": t.get("exit_ts").isoformat() if isinstance(t.get("exit_ts"), datetime) else t.get("exit_ts"),
                        "exit_reason": t.get("exit_reason"),
                        "net_r": rv,
                        "r_multiple": rv,
                    }
                )
        cl_n = len(cl_items)
        # closed_trades zaten exit_ts azalan sıralı gelir; kronolojik (eskiden yeniye) tam seri:
        r_series = [
            float(t["net_r"])
            for t in reversed(cl_items)
            if isinstance(t.get("net_r"), (int, float))
            and not isinstance(t.get("net_r"), bool)
            and math.isfinite(float(t["net_r"]))
        ]
        max_dd_r = _compute_max_dd_r(r_series)
        details[sid] = {
            "strategy_id": sid,
            "open": len(op_items),
            "closed": cl_n,
            "win_rate": (wins / cl_n * 100.0) if cl_n else None,
            "net_r": round(net_r, 2),
            "avg_r": round(net_r / cl_n, 3) if cl_n else None,
            "max_dd_r": max_dd_r,
            "r_series": r_series,
            "open_trades": op_items[:MAX_TRADES_PER_STRATEGY],
            "closed_trades": cl_items[:MAX_TRADES_PER_STRATEGY],
        }
    return details


def _read_bars_freshness(bars_db_path: Path, now: datetime) -> dict[str, tuple[bool, str, int]]:
    """Varsa faz_d_bars.sqlite üzerinden piyasa bazlı son bar zamanını ve enstrüman sayısını okur."""
    con = _connect_sqlite_ro(bars_db_path)
    if con is None:
        return {}
    try:
        rows = con.execute(
            """
            SELECT instrument_id, MAX(close_ts)
            FROM market_bars
            GROUP BY instrument_id
            """
        ).fetchall()
    except sqlite3.Error:
        return {}
    finally:
        con.close()

    by_mkt: dict[str, list[datetime]] = {"crypto": [], "us": [], "bist": [], "commodity": []}
    for iid, max_ts in rows:
        dt = parse_iso_utc(max_ts)
        if dt is None:
            continue
        mkt = _infer_market_from_pair(str(iid), {"instrument_id": str(iid)})
        by_mkt[mkt].append(dt)

    out: dict[str, tuple[bool, str, int]] = {}
    for mkt, dts in by_mkt.items():
        if not dts:
            out[mkt] = (False, "Bağlı değil (sonraki aşama)", 0)
            continue
        latest = max(dts)
        age_s = (now - latest).total_seconds()
        is_fresh = mkt == "crypto" and age_s <= CRYPTO_FRESH_MAX_AGE_S
        if is_fresh:
            out[mkt] = (True, f"Güncel · Son bar: {fmt_tsi_short(latest)}", len(dts))
        else:
            out[mkt] = (False, f"Güncel akış yok · Son bar: {fmt_tsi_short(latest)}", len(dts))
    return out


_MARKET_CALENDAR_FILES: dict[str, str] = {
    "bist": "bist_equity.json",
    "us": "us_equity.json",
    "commodity": "cme_commodity.json",
}


def _parse_hhmm(raw: Any) -> time | None:
    if not isinstance(raw, str) or ":" not in raw:
        return None
    parts = raw.strip().split(":")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        return None
    hh, mm = int(parts[0]), int(parts[1])
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    return time(hh, mm)


def _calendar_tz(market: str, calendars_dir: Path) -> ZoneInfo | None:
    fname = _MARKET_CALENDAR_FILES.get(market)
    if not fname:
        return None
    cal_doc = _read_json_safe(calendars_dir / fname)
    if not isinstance(cal_doc, Mapping) or bool(cal_doc.get("is_fixture", False)):
        return None
    tz_name = str(cal_doc.get("timezone_name") or "").strip()
    if not tz_name:
        return None
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return None


def _expected_latest_closed_bar_utc(
    market: str,
    now_utc: datetime,
    calendars_dir: Path,
) -> datetime | None:
    """Üretim takvim JSON'larından (trader_engine bağımlılığı olmadan) beklenen son kapanmış mum zamanını hesaplar."""
    now_u = now_utc.astimezone(UTC)
    if market == "crypto":
        # 24/7 4H mum takvimi: 00/04/08/12/16/20 UTC kapanışları
        c_doc = _read_json_safe(calendars_dir / "crypto_24_7.json")
        if not isinstance(c_doc, Mapping) or bool(c_doc.get("is_fixture", False)):
            return None
        return now_u.replace(hour=(now_u.hour // 4) * 4, minute=0, second=0, microsecond=0)

    fname = _MARKET_CALENDAR_FILES.get(market)
    if not fname:
        return None
    cal_doc = _read_json_safe(calendars_dir / fname)
    if not isinstance(cal_doc, Mapping) or bool(cal_doc.get("is_fixture", False)):
        return None
    tz_name = str(cal_doc.get("timezone_name") or "").strip()
    if not tz_name:
        return None
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return None

    now_local = now_u.astimezone(tz)
    years_cov = cal_doc.get("years_covered")
    if isinstance(years_cov, list) and years_cov:
        try:
            cov_set = {int(y) for y in years_cov}
        except (TypeError, ValueError):
            return None
        if now_local.year not in cov_set:
            return None

    holidays = {str(h).strip() for h in (cal_doc.get("holidays") or []) if str(h).strip()}
    early_closes = cal_doc.get("early_closes") if isinstance(cal_doc.get("early_closes"), Mapping) else {}
    reg_close = _parse_hhmm(cal_doc.get("regular_close"))
    if reg_close is None:
        return None
    auction_end = _parse_hhmm(cal_doc.get("closing_auction_end"))

    for delta in range(0, 14):
        d = now_local.date() - timedelta(days=delta)
        if d.weekday() >= 5:
            continue
        d_iso = d.isoformat()
        if d_iso in holidays:
            continue
        if d_iso in early_closes:
            close_t = _parse_hhmm(early_closes.get(d_iso)) or reg_close
        elif market == "bist" and auction_end is not None:
            close_t = auction_end
        else:
            close_t = reg_close
        close_utc = datetime.combine(d, close_t, tzinfo=tz).astimezone(UTC)
        if close_utc <= now_u:
            return close_utc
    return None


def load_readonly_snapshot(
    cfg: ControlCenterConfig,
    *,
    now_fn: Callable[[], datetime] | None = None,
) -> ReadOnlySnapshot:
    """Tüm salt-okunur kaynakları tek seferde okuyup ReadOnlySnapshot üretir."""
    with pin_data_dir(cfg.data_dir) as data_dir:
        return _load_readonly_snapshot(replace(cfg, data_dir=data_dir), now_fn=now_fn)


def _load_readonly_snapshot(
    cfg: ControlCenterConfig, *, now_fn: Callable[[], datetime] | None = None
) -> ReadOnlySnapshot:
    now = (now_fn or (lambda: datetime.now(UTC)))().astimezone(UTC)

    # 1. Onaylı strateji ve evren sözleşmeleri (eksik yapılandırmada varsayılan uydurulmaz)
    warnings: list[str] = []
    main_s: tuple[str, ...] = ()
    shadow_s: tuple[str, ...] = ()
    hidden_s: tuple[str, ...] = ()
    risk_map = {"crypto": 0.005, "us": 0.01, "bist": 0.01, "commodity": 0.01}
    live_disabled = True
    strat_notify_enabled = False

    strat_doc = _read_json_safe(cfg.strategies_path)
    if strat_doc is not None:
        raw_tiers = strat_doc.get("tiers")
        if not isinstance(raw_tiers, Mapping):
            warnings.append("paper_strategies.json: tiers alanı beklenen sözlük türünde değil.")
        else:
            parsed_tiers: dict[str, tuple[str, ...]] = {}
            for t_name in ("main", "shadow", "hidden_archive"):
                if t_name not in raw_tiers:
                    parsed_tiers[t_name] = ()
                    continue
                t_val = raw_tiers.get(t_name)
                if not isinstance(t_val, Mapping):
                    warnings.append(f"paper_strategies.json: tiers.{t_name} beklenen sözlük türünde değil.")
                    parsed_tiers[t_name] = ()
                    continue
                raw_list = t_val.get("strategies")
                if raw_list is None:
                    parsed_tiers[t_name] = ()
                elif not isinstance(raw_list, list):
                    warnings.append(f"paper_strategies.json: tiers.{t_name}.strategies liste türünde değil.")
                    parsed_tiers[t_name] = ()
                else:
                    clean_ids = [s.strip() for s in raw_list if isinstance(s, str) and s.strip()]
                    if len(clean_ids) != len(raw_list):
                        warnings.append(f"paper_strategies.json: tiers.{t_name}.strategies geçersiz öğeler içeriyor.")
                    parsed_tiers[t_name] = tuple(clean_ids)
                if t_name == "main":
                    raw_notify = t_val.get("notify")
                    if raw_notify is not None and not isinstance(raw_notify, bool):
                        warnings.append("paper_strategies.json: tiers.main.notify boolean olmalıdır (kapalı varsayıldı).")
                    strat_notify_enabled = raw_notify is True
            main_s = parsed_tiers.get("main", ())
            shadow_s = parsed_tiers.get("shadow", ())
            hidden_s = parsed_tiers.get("hidden_archive", ())
        rules = strat_doc.get("rules") or {}
        if isinstance(rules, Mapping) and isinstance(rules.get("risk_pct_by_market"), Mapping):
            risk_map = {str(k): float(v) for k, v in rules["risk_pct_by_market"].items()}
        live_disabled = bool(strat_doc.get("live_execution_disabled", True))
    else:
        warnings.append("paper_strategies.json okunamadı (strateji yapılandırması eksik).")
    raw_dn = strat_doc.get("display_names") if isinstance(strat_doc, Mapping) else None
    display_names = {str(k).strip().upper(): str(v).strip() for k, v in raw_dn.items()} if isinstance(raw_dn, Mapping) else {}

    target_total = 0
    mkt_targets = {"crypto": 0, "us": 0, "bist": 0, "commodity": 0}
    uni_doc = _read_json_safe(cfg.universe_path)
    if uni_doc is not None and isinstance(uni_doc.get("instruments"), list):
        insts = [x for x in uni_doc["instruments"] if isinstance(x, Mapping) and x.get("active", True)]
        counts = {"crypto": 0, "us": 0, "bist": 0, "commodity": 0}
        for inst in insts:
            ac = str(inst.get("asset_class") or "").lower()
            it = str(inst.get("instrument_type") or "").lower()
            if ac == "crypto":
                counts["crypto"] += 1
            elif ac == "commodity":
                counts["commodity"] += 1
            elif it == "bist_equity":
                counts["bist"] += 1
            else:
                counts["us"] += 1
        mkt_targets = counts
        target_total = sum(mkt_targets.values())
        if target_total <= 0:
            warnings.append("universe.production.json içinde aktif enstrüman bulunamadı.")
    else:
        warnings.append("universe.production.json okunamadı (evren yapılandırması eksik).")

    # 2. status.json
    status_doc = _read_json_safe(cfg.data_dir / "status.json")
    last_scan_at = parse_iso_utc((status_doc or {}).get("loop_at"))
    mode = str((status_doc or {}).get("mode") or "paper")
    if status_doc is None:
        warnings.append("status.json okunamadı (veri kopyası bekleniyor).")

    open_positions: list[dict[str, Any]] = []
    if status_doc and isinstance(status_doc.get("open_positions"), list):
        for p in status_doc["open_positions"]:
            if not isinstance(p, Mapping):
                continue
            item = dict(p)
            item.setdefault("market", _infer_market_from_pair(str(item.get("pair") or ""), item))
            item_mark_dt = parse_iso_utc(item.get("mark_ts")) or parse_iso_utc(item.get("price_ts"))
            if item_mark_dt is not None:
                item.setdefault("mark_ts", item_mark_dt.isoformat())
                item.setdefault("mark_tsi", fmt_tsi_short(item_mark_dt))
            else:
                item.setdefault("mark_tsi", None)
            open_positions.append(item)

    # 3. ledger.sqlite (salt-okunur)
    closed_trades: list[dict[str, Any]] = []
    closed_trades_truncated = False
    closed_trades_limit: int | None = None
    closed_trades_total: int | None = None
    skipped_decisions: list[dict[str, Any]] = []
    scored_decisions: list[float] = []
    ledger_path = cfg.data_dir / "ledger.sqlite"
    if ledger_path.is_file():
        try:
            led = P.open_ledger_ro(str(ledger_path), "learner")
            try:
                decisions = led.list_decisions()
                raw_closed = led.list_closed_trades(None, None, P.CLOSED_MAX)
                raw_open = led.list_open_trades()
                if len(raw_closed) >= int(P.CLOSED_MAX):
                    closed_trades_limit = int(P.CLOSED_MAX)
                    try:
                        with led._read() as conn:  # noqa: SLF001
                            if getattr(led, "pano_baslangic", None) is not None:
                                row_cnt = conn.execute(
                                    "SELECT COUNT(*) FROM v_closed_trades WHERE bot=? AND exit_ts>=?",
                                    (led.bot, led.pano_baslangic.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")),
                                ).fetchone()
                            else:
                                row_cnt = conn.execute(
                                    "SELECT COUNT(*) FROM v_closed_trades WHERE bot=?",
                                    (led.bot,),
                                ).fetchone()
                            total_cnt = int(row_cnt[0]) if row_cnt else len(raw_closed)
                        if total_cnt > len(raw_closed):
                            closed_trades_truncated = True
                            closed_trades_total = total_cnt
                    except Exception:  # noqa: BLE001
                        closed_trades_truncated = True
            finally:
                led.close()

            dec_map = {d.id: d for d in decisions}
            for d in decisions:
                sc = MG.skor(d)
                if sc is not None:
                    scored_decisions.append(sc)
                if d.final_action == "skipped":
                    reason = str(d.veto_reason or d.skip_reason or "bilinmiyor")
                    skipped_decisions.append(
                        {
                            "pair": d.pair,
                            "strategy_id": d.setup,
                            "timeframe": d.trigger_tf,
                            "ts": d.bar_close_ts,
                            "reason": reason,
                            "skip_reason": d.skip_reason,
                            "veto_reason": d.veto_reason,
                            "ml1_skor": sc,
                        }
                    )

            for t in raw_closed:
                d = dec_map.get(t.decision_id)
                feats = d.features if (d is not None and isinstance(d.features, Mapping)) else {}
                mkt = _infer_market_from_pair(t.pair, feats)
                closed_trades.append(
                    {
                        "trade_id": t.trade_id,
                        "pair": t.pair,
                        "market": mkt,
                        "side": t.side,
                        "strategy_id": t.setup,
                        "timeframe": d.trigger_tf if d is not None else "-",
                        "entry_ts": getattr(t, "entry_ts", None),
                        "exit_ts": t.exit_ts,
                        "exit_reason": t.exit_reason,
                        "r_multiple": _f(t.r_multiple),
                        "realized_pnl": _f(t.realized_pnl),
                        "ml1_skor": MG.skor(d) if d is not None else None,
                        "pnl_try": _f(feats.get("pnl_try")),
                        "pnl_usd": _f(feats.get("pnl_usd")),
                    }
                )

            open_by_tid = {t.trade_id: t for t in raw_open}
            open_by_key = {(str(t.pair or ""), str(t.setup or "")): t for t in raw_open}
            for pos in open_positions:
                tid = pos.get("trade_id")
                t_rec = open_by_tid.get(tid) if isinstance(tid, int) else None
                if t_rec is None:
                    t_rec = open_by_key.get((str(pos.get("pair") or ""), str(pos.get("strategy_id") or "")))
                if t_rec is not None:
                    d_rec = dec_map.get(t_rec.decision_id)
                    pos.setdefault("ml1_skor", MG.skor(d_rec) if d_rec is not None else None)
                    if d_rec is not None:
                        pos.setdefault("timeframe", d_rec.trigger_tf)
                    if t_rec.entry_ts is not None:
                        pos.setdefault("entry_ts", t_rec.entry_ts.isoformat())
                    init_stop = _f(getattr(t_rec, "planned_stop", None)) or _f(getattr(t_rec, "initial_stop", None))
                    if init_stop is not None:
                        pos.setdefault("initial_stop", init_stop)
                    risk_amt = _f(getattr(t_rec, "planned_risk", None))
                    unreal = _f(pos.get("unrealized_pnl_usd"))
                    if risk_amt and risk_amt > 0 and unreal is not None and pos.get("unrealized_r") is None:
                        pos["unrealized_r"] = round(unreal / risk_amt, 2)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"ledger.sqlite okunamadı ({type(exc).__name__}).")
    else:
        warnings.append("ledger.sqlite bulunamadı.")

    # 4. Performans (Gün / Hafta / Ay / Tümü)
    perf_by_period: dict[str, dict[str, Any]] = {}
    if closed_trades or skipped_decisions:
        perf_by_period = {
            "day": _compute_period_perf(
                closed_trades,
                skipped_decisions,
                _day_start_tr_utc(now, 0),
                history_truncated=closed_trades_truncated,
                history_limit=closed_trades_limit,
                total_available=closed_trades_total,
            ),
            "week": _compute_period_perf(
                closed_trades,
                skipped_decisions,
                _day_start_tr_utc(now, 6),
                history_truncated=closed_trades_truncated,
                history_limit=closed_trades_limit,
                total_available=closed_trades_total,
            ),
            "month": _compute_period_perf(
                closed_trades,
                skipped_decisions,
                _day_start_tr_utc(now, 29),
                history_truncated=closed_trades_truncated,
                history_limit=closed_trades_limit,
                total_available=closed_trades_total,
            ),
            "all": _compute_period_perf(
                closed_trades,
                skipped_decisions,
                None,
                history_truncated=closed_trades_truncated,
                history_limit=closed_trades_limit,
                total_available=closed_trades_total,
            ),
        }

    # 5. ML1 özeti
    durum_doc = _read_json_safe(cfg.data_dir / "ml1_ogren" / "durum.json")
    model_doc = _read_json_safe(cfg.data_dir / "ml1_ogren" / "model_32.json")
    ml1_summary = _compute_ml1_summary(closed_trades, scored_decisions, durum_doc, model_doc)

    # 6. Gölge takip & Gizli Arşiv (salt-okunur) + 32 strateji tekil detay sözlüğü
    ozet_doc = _read_json_safe(cfg.data_dir / "olcum" / "ozet.json")
    shadow_summary, shadow_by_strat = _read_shadow_summary(ozet_doc, cfg.data_dir / "shadow_trades.sqlite")
    hidden_raw = _read_virtual_table_summary(cfg.data_dir / "hidden_archive.sqlite", "hidden_archive_trades")
    hidden_summary = hidden_raw or {}
    hidden_by_strat = dict((hidden_raw or {}).get("by_strategy") or {})

    closed_trades.sort(key=lambda x: x["exit_ts"] or datetime.min.replace(tzinfo=UTC), reverse=True)
    skipped_decisions.sort(key=lambda x: x["ts"] or datetime.min.replace(tzinfo=UTC), reverse=True)

    strategy_details: dict[str, dict[str, Any]] = {}
    strategy_details.update(_build_main_strategy_details(main_s, open_positions, closed_trades))
    for sid in shadow_s:
        strategy_details[sid] = shadow_by_strat.get(
            sid,
            {
                "strategy_id": sid,
                "open": 0,
                "closed": 0,
                "win_rate": None,
                "net_r": 0.0,
                "avg_r": None,
                "max_dd_r": None,
                "r_series": [],
                "open_trades": [],
                "closed_trades": [],
            },
        )
    for sid in hidden_s:
        strategy_details[sid] = hidden_by_strat.get(
            sid,
            {
                "strategy_id": sid,
                "open": 0,
                "closed": 0,
                "win_rate": None,
                "net_r": 0.0,
                "avg_r": None,
                "max_dd_r": None,
                "r_series": [],
                "open_trades": [],
                "closed_trades": [],
            },
        )

    # 7. Aktif sinyaller (notifications_main.jsonl — tanımlı stratejiler + süresi dolmamış)
    active_signals, expired_signals, signal_source_status, signal_source_error = _read_notifications_jsonl(
        cfg.data_dir / "notifications_main.jsonl",
        main_strategies=set(main_s),
        now=now,
        risk_map=risk_map,
    )
    if signal_source_error:
        warnings.append(signal_source_error)

    # 8. Piyasa Tazeliği (son tarama sonucu ile mevcut veri tazeliği takvime göre ayrı değerlendirilir)
    calendars_dir = cfg.universe_path.parent / "calendars"
    mkt_connected = {"crypto": False, "us": False, "bist": False, "commodity": False}
    mkt_notes = {
        "crypto": "İlk 4H tarama bekleniyor",
        "us": "İlk günlük tarama bekleniyor",
        "bist": "İlk günlük tarama bekleniyor",
        "commodity": "İlk günlük tarama bekleniyor",
    }
    mkt_details: dict[str, dict[str, Any]] = {
        m: {
            "fresh_count": 0,
            "last_scan_fresh_count": None,
            "target_count": int(mkt_targets.get(m, 0) or 0),
            "updated_count": 0,
            "stale_or_missing_count": None,
            "latest_closed_bar_utc": None,
            "expected_closed_bar_utc": _expected_latest_closed_bar_utc(m, now, calendars_dir),
            "last_attempt_utc": None,
            "last_successful_data_utc": None,
            "status": "disconnected",
            "freshness_verified": False,
            "is_outdated_copy": False,
            "schema_legacy": False,
        }
        for m in ("crypto", "us", "bist", "commodity")
    }
    active_inst_count = 0

    c29_state = _read_json_safe(cfg.data_dir / "crypto29_scan_state.json")
    if isinstance(c29_state, Mapping):
        c_scan_ok = bool(c29_state.get("freshness_ok"))
        c_scan_cnt = int(c29_state.get("fresh_4h_count", 0) or 0)
        c_tot = int(mkt_targets["crypto"]) if target_total > 0 else int(c29_state.get("total_crypto", 0) or 0)
        c_bar = parse_iso_utc(c29_state.get("last_processed_4h_close_utc"))
        c_attempt = parse_iso_utc(c29_state.get("last_attempt_utc") or c29_state.get("updated_at_utc"))
        c_success = parse_iso_utc(
            c29_state.get("last_successful_data_utc")
            or (c29_state.get("updated_at_utc") if c_scan_ok else None)
        )
        c_exp = mkt_details["crypto"]["expected_closed_bar_utc"]
        c_outdated = (c_bar is not None and c_exp is not None and c_bar < c_exp)
        c_can_verify = ("freshness_ok" in c29_state) and (c_bar is not None) and (c_exp is not None)
        if c_outdated:
            c_cur_ok = False
            c_cur_fresh = 0
            c_status = "stale_or_delayed"
            c_verified = True
        elif c_can_verify:
            c_cur_ok = c_scan_ok and c_scan_cnt > 0
            c_cur_fresh = c_scan_cnt if c_cur_ok else 0
            c_status = "ok" if c_cur_ok else "stale_or_delayed"
            c_verified = True
        elif "freshness_ok" in c29_state and not c_scan_ok:
            c_cur_ok = False
            c_cur_fresh = 0
            c_status = "stale_or_delayed"
            c_verified = True
        else:
            c_cur_ok = False
            c_cur_fresh = None
            c_status = "unverified"
            c_verified = False

        mkt_connected["crypto"] = c_cur_ok
        mkt_details["crypto"] = {
            "fresh_count": c_cur_fresh,
            "last_scan_fresh_count": c_scan_cnt,
            "target_count": c_tot,
            "updated_count": c_scan_cnt,
            "stale_or_missing_count": max(0, c_tot - (c_cur_fresh or 0)),
            "latest_closed_bar_utc": c_bar,
            "expected_closed_bar_utc": c_exp,
            "last_attempt_utc": c_attempt,
            "last_successful_data_utc": c_success,
            "status": c_status,
            "freshness_verified": c_verified,
            "is_outdated_copy": c_outdated,
            "schema_legacy": not ("freshness_ok" in c29_state and c_bar is not None),
        }
        bar_lbl = fmt_tsi_short(c_bar) if c_bar is not None else "Doğrulanamadı"
        if c_outdated:
            mkt_notes["crypto"] = f"0/{c_tot} güncel (son tarama {c_scan_cnt}/{c_tot}) · Mum: {bar_lbl}"
        elif not c_verified:
            mkt_notes["crypto"] = f"Güncellik doğrulanamadı (son tarama {c_scan_cnt}/{c_tot}) · Mum: {bar_lbl}"
        else:
            mkt_notes["crypto"] = f"{c_cur_fresh}/{c_tot} taze · Mum: {bar_lbl} · Deneme: {fmt_tsi_short(c_attempt)}"
        if c_cur_ok and isinstance(c_cur_fresh, int):
            active_inst_count += c_cur_fresh

    mm_state = _read_json_safe(cfg.data_dir / "multi_market_status.json")
    usdtry_live = _f((mm_state or {}).get("usdtry_rate"))
    if isinstance(mm_state, Mapping) and isinstance(mm_state.get("markets"), Mapping):
        mm_upd_dt = parse_iso_utc(mm_state.get("updated_at_utc"))
        mm_attempt_dt = parse_iso_utc(mm_state.get("last_attempt_utc") or mm_state.get("updated_at_utc"))
        mm_success_dt = parse_iso_utc(mm_state.get("last_successful_data_utc"))
        for mkt in ("us", "bist", "commodity"):
            blk = mm_state["markets"].get(mkt)
            if not isinstance(blk, Mapping):
                continue
            upd_n = int(blk.get("updated", 0) or 0)
            tgt_n = int(mkt_targets[mkt]) if target_total > 0 else int(blk.get("target", 0) or 0)
            raw_status = str(blk.get("status") or "").strip().lower()
            exp_bar = mkt_details[mkt]["expected_closed_bar_utc"]
            has_fresh_schema = "fresh_ready_count" in blk
            if has_fresh_schema:
                scan_fresh_n = int(blk.get("fresh_ready_count", 0) or 0)
                bar_dt = parse_iso_utc(blk.get("latest_closed_bar_utc"))
                attempt_dt = parse_iso_utc(blk.get("last_attempt_utc")) or mm_attempt_dt
                success_dt = parse_iso_utc(blk.get("last_successful_data_utc")) or mm_success_dt
                if raw_status in ("stale_or_delayed", "no_bars") or scan_fresh_n <= 0:
                    cur_ok = False
                    cur_fresh: int | None = 0
                    status_val = "no_bars" if raw_status == "no_bars" else "stale_or_delayed"
                    verified = True
                    is_outdated = False
                elif bar_dt is None or exp_bar is None:
                    # Takvim veya son mum zamanı yetersiz: güncellik doğrulanamaz
                    cur_ok = False
                    cur_fresh = None
                    status_val = "unverified"
                    verified = False
                    is_outdated = False
                elif bar_dt < exp_bar:
                    if mkt == "commodity":
                        # Emtialarda sağlayıcı seans kapanışları farklıdır (örn. buğday 19:20 UTC, CME 22:00 UTC).
                        # Tek CME saatiyle aynı gün tamamlanmış bir taramanın taze sayısını sıfırlama!
                        cal_tz = _calendar_tz("commodity", calendars_dir)
                        same_session_day = (
                            cal_tz is not None
                            and bar_dt.astimezone(cal_tz).date() >= exp_bar.astimezone(cal_tz).date()
                        )
                        if same_session_day and attempt_dt is not None and attempt_dt >= exp_bar:
                            cur_ok = raw_status == "ok" and scan_fresh_n > 0
                            cur_fresh = scan_fresh_n if cur_ok else 0
                            status_val = "ok" if cur_ok else "stale_or_delayed"
                            verified = True
                            is_outdated = False
                        elif same_session_day:
                            # Aynı işlem gününe ait erken/eksik zamanlı tarama: kesin güncellik doğrulanamaz
                            cur_ok = False
                            cur_fresh = None
                            status_val = "unverified"
                            verified = False
                            is_outdated = False
                        else:
                            # Eski günün senkron kopyası -> taze görünmemeli!
                            cur_ok = False
                            cur_fresh = 0
                            status_val = "stale_or_delayed"
                            verified = True
                            is_outdated = True
                    else:
                        # Takvime göre daha yeni kapanmış mum bekleniyor -> önceki 30/30 güncel sayılmaz!
                        cur_ok = False
                        cur_fresh = 0
                        status_val = "stale_or_delayed"
                        verified = True
                        is_outdated = True
                else:
                    cur_ok = raw_status == "ok" and scan_fresh_n > 0
                    cur_fresh = scan_fresh_n if cur_ok else 0
                    status_val = "ok" if cur_ok else "stale_or_delayed"
                    verified = True
                    is_outdated = False

                stale_n = (
                    tgt_n
                    if is_outdated
                    else (
                        int(blk.get("stale_or_missing_count", 0) or 0)
                        if "stale_or_missing_count" in blk
                        else max(0, tgt_n - (cur_fresh or 0))
                    )
                )
                mkt_connected[mkt] = cur_ok
                mkt_details[mkt] = {
                    "fresh_count": cur_fresh,
                    "last_scan_fresh_count": scan_fresh_n,
                    "target_count": tgt_n,
                    "updated_count": upd_n,
                    "stale_or_missing_count": stale_n,
                    "latest_closed_bar_utc": bar_dt,
                    "expected_closed_bar_utc": exp_bar,
                    "last_attempt_utc": attempt_dt,
                    "last_successful_data_utc": success_dt,
                    "status": status_val,
                    "freshness_verified": verified,
                    "is_outdated_copy": is_outdated,
                    "schema_legacy": False,
                }
                bar_lbl = fmt_tsi_short(bar_dt) if bar_dt is not None else "Doğrulanamadı"
                if is_outdated:
                    mkt_notes[mkt] = (
                        f"0/{tgt_n} güncel (yeni tarama bekleniyor · son tarama {scan_fresh_n}/{tgt_n}) · "
                        f"Mum: {bar_lbl}"
                    )
                elif not verified:
                    mkt_notes[mkt] = (
                        f"Güncellik doğrulanamadı (son tarama {scan_fresh_n}/{tgt_n}) · "
                        f"Mum: {bar_lbl} · Deneme: {fmt_tsi_short(attempt_dt)}"
                    )
                else:
                    mkt_notes[mkt] = (
                        f"{cur_fresh}/{tgt_n} taze · Mum: {bar_lbl} · Deneme: {fmt_tsi_short(attempt_dt)}"
                    )
                if cur_ok and isinstance(cur_fresh, int):
                    active_inst_count += cur_fresh
            else:
                # Eski durum dosyası: son tarama sonucu bilinse bile mevcut tazelik doğrulanamaz;
                # üstelik updated_at_utc beklenen son kapanmış mumdan eskiyse açıkça güncel değildir.
                is_old_legacy = (mm_upd_dt is not None and exp_bar is not None and mm_upd_dt < exp_bar)
                if raw_status == "no_bars" or upd_n <= 0:
                    cur_ok = False
                    cur_fresh = 0
                    status_val = "no_bars"
                    verified = True
                elif is_old_legacy:
                    cur_ok = False
                    cur_fresh = 0
                    status_val = "stale_or_delayed"
                    verified = True
                else:
                    cur_ok = False
                    cur_fresh = None
                    status_val = "legacy_unverified"
                    verified = False

                mkt_connected[mkt] = cur_ok
                mkt_details[mkt] = {
                    "fresh_count": cur_fresh,
                    "last_scan_fresh_count": upd_n if upd_n > 0 else 0,
                    "target_count": tgt_n,
                    "updated_count": upd_n,
                    "stale_or_missing_count": tgt_n if is_old_legacy else None,
                    "latest_closed_bar_utc": None,
                    "expected_closed_bar_utc": exp_bar,
                    "last_attempt_utc": mm_upd_dt,
                    "last_successful_data_utc": None,
                    "status": status_val,
                    "freshness_verified": verified,
                    "is_outdated_copy": is_old_legacy,
                    "schema_legacy": True,
                }
                if is_old_legacy:
                    mkt_notes[mkt] = (
                        f"0/{tgt_n} güncel (eski kopya · son tarama {upd_n}/{tgt_n}) · "
                        f"Deneme: {fmt_tsi_short(mm_upd_dt)}"
                    )
                else:
                    mkt_notes[mkt] = (
                        f"Güncellik doğrulanamadı (eski durum dosyası · son tarama {upd_n}/{tgt_n}) · "
                        f"Deneme: {fmt_tsi_short(mm_upd_dt)}"
                    )

    if usdtry_live is not None and usdtry_live > 0.0:
        for pos in open_positions:
            if (pos.get("market") == "bist" or pos.get("quote_currency") == "TRY") and pos.get("unrealized_pnl_usd") is None:
                pnl_try = _f(pos.get("unrealized_pnl_try"))
                if pnl_try is not None:
                    pos["unrealized_pnl_usd"] = round(pnl_try / usdtry_live, 4)

    unverified_cals = [
        m.upper()
        for m in ("crypto", "us", "bist", "commodity")
        if mkt_details[m].get("expected_closed_bar_utc") is None
        and mkt_details[m].get("status") != "disconnected"
    ]
    if unverified_cals:
        warnings.append(f"Piyasa takvimi doğrulanamadı: {', '.join(unverified_cals)}.")

    if active_inst_count == 0 and c29_state is None and mm_state is None:
        bars_info = _read_bars_freshness(cfg.data_dir / "faz_d_bars.sqlite", now)
        for mkt, (is_conn, note, cnt) in bars_info.items():
            mkt_connected[mkt] = is_conn
            mkt_notes[mkt] = note
            if is_conn:
                active_inst_count += cnt

    # Gerçek systemd/zamanlayıcı durumu salt-okunur kopyada yoksa tazelikten tahmin edilmez
    next_scan_note = "Planlı tarama doğrulanamadı"

    return ReadOnlySnapshot(
        generated_at=now,
        mode=mode,
        live_execution_disabled=live_disabled,
        last_scan_at=last_scan_at,
        next_scan_note=next_scan_note,
        active_instruments=active_inst_count,
        target_instruments=target_total,
        market_targets=mkt_targets,
        market_connected=mkt_connected,
        market_notes=mkt_notes,
        market_details=mkt_details,
        main_strategies=main_s,
        strategy_display_names=display_names,
        shadow_strategies=shadow_s,
        hidden_strategies=hidden_s,
        risk_pct_by_market=risk_map,
        strategy_notifications_enabled=strat_notify_enabled,
        signals=tuple(active_signals),
        expired_signals_count=expired_signals,
        signal_source_status=signal_source_status,
        signal_source_error=signal_source_error,
        open_positions=tuple(open_positions),
        closed_trades=tuple(closed_trades),
        closed_trades_truncated=closed_trades_truncated,
        closed_trades_limit=closed_trades_limit,
        closed_trades_total=closed_trades_total,
        skipped_decisions=tuple(skipped_decisions),
        performance_by_period=perf_by_period,
        ml1_summary=ml1_summary,
        shadow_summary=shadow_summary,
        hidden_summary=hidden_summary,
        strategy_details=strategy_details,
        system_warnings=tuple(warnings),
        version_label="main",
    )
