#!/usr/bin/env python3
"""SG-ML-Otonom — 32 Strateji Canlı Sanal İşlem Takipçisi (5 Ana + 12 Gölge + 15 Gizli Arşiv).

Güvenlik ve Mimari İlkeler:
- Canlı/testnet emir gönderimi kesinlikle kilitlidir (LiveExecutionDisabledError).
- Araştırma holdout deposuna (faz_d_bars.sqlite) ASLA dokunmaz; yalnızca paper_live_bars.sqlite okur.
- 3 Katmanlı İzolasyon:
  * 5 Ana Strateji (C10, C14, C16, C20, C08) -> ledger.sqlite + status.json + notifications_main.jsonl (giriş & kapanış).
  * 12 Gölge Strateji -> shadow_trades.sqlite + olcum/ozet.json (ASLA bildirim üretmez, Ana 5 özetine karışmaz).
  * 15 Gizli Arşiv Strateji -> hidden_archive.sqlite (ASLA bildirim üretmez, varsayılan gizlidir).
- Dondurulmuş risk ve giriş kuralları (paper_strategies.json) korunur.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import sys
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
_REPO_TRADER = _HERE.parent
_SRC_DIR = _REPO_TRADER / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from trader_core import ledger as L  # noqa: E402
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
    to_legacy_symbol_rules,
)
from trader_engine.marketdata.adapter import MarketBar  # noqa: E402
from trader_engine.swing import (  # noqa: E402
    CANDIDATE_IDS,
    FEATURE_IDS_R21,
    FROZEN_8_SPECS,
    Frozen8StrategyEngine,
    NotificationStage,
    SwingCostProfile,
    build_r21_timestamps,
    compute_market_feature_context,
    compute_r21_features,
    compute_shadow_diagnostics,
    evaluate_swing_trade_after_costs,
    format_dry_run_telegram,
    group_multi_strategy_signals,
    load_paper_strategy_contract,
    scan_candidate_signals,
)
from trader_engine.swing.exit_policies import evaluate_exit_bar, init_exit_state  # noqa: E402
from trader_engine.swing.indicators import EPS, confirmed_pivots, ema, is_finite_num, wilder_atr  # noqa: E402

UTC = timezone.utc

CANDIDATE_SHORT_TO_FULL: dict[str, str] = {cid.split("_", 1)[0]: cid for cid in CANDIDATE_IDS}
CANDIDATE_FULL_TO_SHORT: dict[str, str] = {cid: cid.split("_", 1)[0] for cid in CANDIDATE_IDS}

MARKET_PRIMARY_TF: dict[str, tuple[str, str]] = {
    "crypto": ("4h", "1d"),
    "us": ("1d", "1w"),
    "bist": ("1d", "1w"),
    "commodity": ("1d", "1w"),
}

EXIT_REASON_TO_LEDGER: dict[str, str] = {
    "stop": "stop",
    "initial_stop": "stop",
    "stop_loss": "stop",
    "trailing_stop": "trail_stop",
    "chandelier_stop": "trail_stop",
    "breakeven_stop": "stop",
    "target": "target",
    "fixed_target": "target",
    "time_stop": "timeout",
    "close_exit": "other",
    "htf_invalid": "other",
}

DEFAULT_LEDGER_PARAMS: dict[str, Any] = {
    "range_width_atr": 4.0,
    "vol_ratio_max": 1.5,
    "edge_zone_atr": 0.25,
    "pullback_ema": 50,
    "stop_buffer_atr": 0.3,
    "trail_atr": 3.0,
    "range_target_frac": 0.75,
    "rr_min": 1.5,
    "trigger_tf": "1h",
}

_VIRTUAL_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    signal_id TEXT PRIMARY KEY,
    instrument_id TEXT NOT NULL,
    market TEXT NOT NULL,
    quote_currency TEXT NOT NULL,
    strategy_id TEXT NOT NULL,
    short_strategy_id TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    direction TEXT NOT NULL,
    decision_ts TEXT NOT NULL,
    entry_ts TEXT,
    entry_price REAL NOT NULL,
    effective_entry_price REAL NOT NULL,
    initial_stop REAL NOT NULL,
    entry_atr REAL NOT NULL,
    stop_dist_atr REAL NOT NULL,
    drift_atr REAL NOT NULL,
    status TEXT NOT NULL,
    exit_policy TEXT NOT NULL,
    exit_ts TEXT,
    exit_price REAL,
    exit_reason TEXT,
    bars_held INTEGER NOT NULL,
    risk_pct REAL NOT NULL,
    risk_amount REAL NOT NULL,
    gross_r REAL NOT NULL,
    cost_drag_r REAL NOT NULL,
    net_r REAL NOT NULL,
    unrealized_r REAL NOT NULL,
    pnl_quote REAL NOT NULL,
    pnl_try REAL,
    net_r_try REAL,
    pnl_usd REAL,
    net_r_usd REAL,
    usdtry_rate REAL,
    ml1_skor REAL,
    features_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _parse_iso(raw: Any) -> datetime | None:
    if isinstance(raw, datetime):
        return raw.astimezone(UTC) if raw.tzinfo else raw.replace(tzinfo=UTC)
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def _fmt_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fmt_z(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _snap_15m(dt: datetime) -> datetime:
    d = dt.astimezone(UTC).replace(second=0, microsecond=0)
    return d.replace(minute=(d.minute // 15) * 15)


def _short_sid(full_id: str) -> str:
    s = str(full_id or "").strip()
    if s in CANDIDATE_FULL_TO_SHORT:
        return CANDIDATE_FULL_TO_SHORT[s]
    return s.split("_", 1)[0].upper()


def _sanitize_json(obj: Any) -> Any:
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(x) for x in obj]
    return obj


def _market_of_instrument(meta: InstrumentMetadata) -> str:
    if meta.asset_class == AssetClass.CRYPTO:
        return "crypto"
    if meta.asset_class == AssetClass.COMMODITY:
        return "commodity"
    if meta.instrument_type == InstrumentType.BIST_EQUITY:
        return "bist"
    return "us"


def _panel_asset_class(market: str) -> str:
    if market == "crypto":
        return "crypto"
    if market == "commodity":
        return "commodity"
    return "equity"


def _causal_pivot_series(pivots: Sequence[float | None], n_bars: int, n: int = 3) -> list[float | None]:
    out: list[float | None] = [None] * n_bars
    last_val: float | None = None
    for i in range(n_bars):
        src_idx = i - n
        if 0 <= src_idx < len(pivots) and pivots[src_idx] is not None:
            last_val = pivots[src_idx]
        out[i] = last_val
    return out


def _load_bars_from_paper_db(db_path: Path, instrument_id: str, timeframe: str, limit: int = 400) -> list[MarketBar]:
    if not db_path.is_file():
        return []
    con = sqlite3.connect(str(db_path))
    try:
        rows = con.execute(
            """
            SELECT instrument_id, provider, timeframe, open_ts, close_ts, available_ts,
                   open, high, low, close, volume, currency, adjustment_type, is_complete
            FROM market_bars
            WHERE instrument_id = ? AND timeframe = ? AND is_complete = 1
            ORDER BY close_ts DESC
            LIMIT ?
            """,
            (instrument_id, timeframe, int(limit)),
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()

    rows.reverse()
    out: list[MarketBar] = []
    for r in rows:
        ots = _parse_iso(str(r[3]))
        cts = _parse_iso(str(r[4]))
        ats = _parse_iso(str(r[5]))
        if ots is None or cts is None or ats is None:
            continue
        out.append(
            MarketBar(
                instrument_id=str(r[0]),
                provider=str(r[1]),
                timeframe=str(r[2]),
                open_ts=ots,
                close_ts=cts,
                available_ts=ats,
                open=float(r[6]),
                high=float(r[7]),
                low=float(r[8]),
                close=float(r[9]),
                volume=float(r[10]),
                currency=str(r[11]),
                adjustment_type=str(r[12]),
                is_complete=bool(r[13]),
                quality_flags=(),
            )
        )
    return out


def _score_ml1_optional(fv: Any, model_dict: Mapping[str, Any] | None) -> float | None:
    if not isinstance(model_dict, Mapping) or model_dict.get("trained") is False:
        return None
    try:
        import faz_h_paper_runner as FHR  # noqa: E402

        val = FHR.score_features_from_model(fv, model_dict)
        if isinstance(val, (int, float)) and math.isfinite(float(val)):
            return float(val)
    except Exception:  # noqa: BLE001
        return None
    return None


def _read_existing_group_ids(jsonl_path: Path) -> set[str]:
    if not jsonl_path.is_file():
        return set()
    seen: set[str] = set()
    for line in jsonl_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, Mapping):
            gid = str(rec.get("group_id") or "").strip()
            if gid:
                seen.add(gid)
    return seen


def _append_notifications_dedup(notif_path: Path, records: Sequence[Mapping[str, Any]]) -> int:
    if not records:
        return 0
    notif_path.parent.mkdir(parents=True, exist_ok=True)
    existing = _read_existing_group_ids(notif_path)
    to_append = [r for r in records if str(r.get("group_id") or "").strip() not in existing]
    if not to_append:
        return 0
    with open(notif_path, "a", encoding="utf-8") as fh:
        for rec in to_append:
            fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            gid = str(rec.get("group_id") or "").strip()
            if gid:
                existing.add(gid)
        fh.flush()
    return len(to_append)


def _evaluate_open_trade_live(
    *,
    signal_id: str,
    instrument_id: str,
    strategy_id: str,
    timeframe: str,
    exit_policy: str,
    direction: str,
    entry_price: float,
    initial_stop: float,
    entry_atr: float,
    entry_ts: datetime,
    ltf_bars: Sequence[MarketBar],
    cost: SwingCostProfile,
) -> dict[str, Any]:
    """Açık sanal işlemi kapanmış yeni barlara göre değerlendirir (allow_holdout=True, force_close_at_end=False)."""
    sgn = 1.0 if direction == "long" else -1.0
    stop_dist = max(abs(entry_price - initial_stop), EPS)

    if not ltf_bars:
        return {
            "closed": False,
            "gross_r": 0.0,
            "cost_drag_r": 0.0,
            "net_r": 0.0,
            "unrealized_r": 0.0,
            "effective_entry_price": entry_price,
            "active_stop": initial_stop,
            "last_mark": entry_price,
            "exit_ts": None,
            "exit_price": None,
            "exit_reason": None,
            "bars_held": 0,
            "partial_taken": False,
        }

    future_indices = [i for i, b in enumerate(ltf_bars) if b.close_ts > entry_ts]
    last_mark = float(ltf_bars[-1].close)
    if not future_indices:
        unreal_r = sgn * (last_mark - entry_price) / stop_dist
        return {
            "closed": False,
            "gross_r": 0.0,
            "cost_drag_r": 0.0,
            "net_r": 0.0,
            "unrealized_r": round(unreal_r, 6),
            "effective_entry_price": entry_price,
            "active_stop": initial_stop,
            "last_mark": last_mark,
            "exit_ts": None,
            "exit_price": None,
            "exit_reason": None,
            "bars_held": 0,
            "partial_taken": False,
        }

    highs = [b.high for b in ltf_bars]
    lows = [b.low for b in ltf_bars]
    closes = [b.close for b in ltf_bars]
    ema20_seq = ema(closes, 20)
    atr14_seq = wilder_atr(highs, lows, closes, 14)
    ph, pl = confirmed_pivots(highs, lows, n=3)
    hl_seq = _causal_pivot_series(pl, len(ltf_bars), n=3)
    lh_seq = _causal_pivot_series(ph, len(ltf_bars), n=3)

    fut_bars = [ltf_bars[i] for i in future_indices]
    fut_atr = [
        float(atr14_seq[i]) if (i < len(atr14_seq) and is_finite_num(atr14_seq[i]) and float(atr14_seq[i]) > 0) else entry_atr
        for i in future_indices
    ]
    fut_ema20 = [
        float(ema20_seq[i]) if (i < len(ema20_seq) and is_finite_num(ema20_seq[i])) else None
        for i in future_indices
    ]
    fut_hl = [hl_seq[i] for i in future_indices]
    fut_lh = [lh_seq[i] for i in future_indices]

    ev = evaluate_swing_trade_after_costs(
        signal_id=signal_id,
        instrument_id=instrument_id,
        strategy_id=strategy_id,
        timeframe=timeframe,
        exit_policy=exit_policy,
        direction=direction,
        entry_price=entry_price,
        initial_stop=initial_stop,
        entry_atr=entry_atr,
        future_bars=fut_bars,
        cost=cost,
        allow_holdout=True,
        atr14_series=fut_atr,
        close_exit_refs=fut_ema20,
        confirmed_hls=fut_hl,
        confirmed_lhs=fut_lh,
        force_close_at_end=False,
    )

    # Aktif iz süren stopu canlı güncelle
    st = init_exit_state(
        policy=exit_policy,
        direction=direction,
        entry_price=float(ev.effective_entry_price),
        entry_bar_idx=-1,
        entry_atr=entry_atr,
        initial_stop=initial_stop,
    )
    active_stop = initial_stop
    partial_taken = False
    for j, b in enumerate(fut_bars):
        step = evaluate_exit_bar(
            st,
            bar_idx=j,
            bar_open=b.open,
            bar_high=b.high,
            bar_low=b.low,
            bar_close=b.close,
            atr14=fut_atr[j],
            close_exit_ref=fut_ema20[j],
            confirmed_hl=fut_hl[j],
            confirmed_lh=fut_lh[j],
        )
        st = step.state
        active_stop = float(st.active_stop)
        if st.partial_taken:
            partial_taken = True
        if step.action == "exit" or st.remaining_qty_frac <= 0.0:
            break

    eff_entry = float(ev.effective_entry_price)
    if ev.closed:
        exit_bar_idx = max(0, min(int(ev.bars_held) - 1, len(fut_bars) - 1))
        exit_ts_val = fut_bars[exit_bar_idx].close_ts
        return {
            "closed": True,
            "gross_r": round(float(ev.gross_r), 6),
            "cost_drag_r": round(float(ev.cost_r), 6),
            "net_r": round(float(ev.net_r), 6),
            "unrealized_r": 0.0,
            "effective_entry_price": eff_entry,
            "active_stop": active_stop,
            "last_mark": float(ev.exit_price) if ev.exit_price is not None else last_mark,
            "exit_ts": exit_ts_val,
            "exit_price": float(ev.exit_price) if ev.exit_price is not None else last_mark,
            "exit_reason": str(ev.exit_reason or "other"),
            "bars_held": int(ev.bars_held),
            "partial_taken": bool(ev.partial_taken or partial_taken),
        }

    unreal_r = sgn * (last_mark - eff_entry) / max(abs(eff_entry - initial_stop), EPS)
    return {
        "closed": False,
        "gross_r": 0.0,
        "cost_drag_r": 0.0,
        "net_r": 0.0,
        "unrealized_r": round(unreal_r, 6),
        "effective_entry_price": eff_entry,
        "active_stop": active_stop,
        "last_mark": last_mark,
        "exit_ts": None,
        "exit_price": None,
        "exit_reason": None,
        "bars_held": len(fut_bars),
        "partial_taken": bool(partial_taken),
    }


def _scan_all_32_on_latest_bar(
    *,
    meta: InstrumentMetadata,
    market: str,
    timeframe: str,
    ltf_bars: Sequence[MarketBar],
    htf_bars: Sequence[MarketBar],
    strategy_tiers: Mapping[str, str],
    min_risk_atr: float,
) -> list[dict[str, Any]]:
    """Son kapanmış barda tüm 32 stratejiyi (24 aday C01..C24 + 8 dondurulmuş S01A..S05A) tarar."""
    if len(ltf_bars) < 205 or len(htf_bars) < 52:
        return []

    latest_idx = len(ltf_bars) - 1
    latest_bar = ltf_bars[latest_idx]
    collected: list[dict[str, Any]] = []

    # 1) 24 Aday Strateji (C01..C24)
    cand_sigs = scan_candidate_signals(
        ltf_bars,
        htf_bars,
        instrument_id=meta.instrument_id,
        timeframe=timeframe,
        allow_holdout=True,
        include_last_bar=True,
    )
    for s in cand_sigs:
        if int(s.get("bar_index", -1)) != latest_idx:
            continue
        full_sid = str(s.get("strategy_id") or "")
        short_sid = _short_sid(full_sid)
        if short_sid not in strategy_tiers:
            continue
        direction = str(s.get("direction") or "long").lower()
        if market == "bist" and direction == "short":
            continue
        entry_px = float(s["entry_price"])
        stop_px = float(s["initial_stop"])
        atr_val = float(s["entry_atr"])
        if not (is_finite_num(entry_px) and is_finite_num(stop_px) and is_finite_num(atr_val)) or atr_val <= 0:
            continue
        stop_dist = (entry_px - stop_px) if direction == "long" else (stop_px - entry_px)
        stop_dist_atr = stop_dist / max(atr_val, EPS)
        if stop_dist <= 0 or stop_dist_atr < min_risk_atr:
            continue
        collected.append(
            {
                "signal_id": str(s["signal_id"]),
                "bar_index": latest_idx,
                "instrument_id": meta.instrument_id,
                "strategy_id": full_sid,
                "short_strategy_id": short_sid,
                "timeframe": timeframe,
                "direction": direction,
                "decision_ts": s["decision_ts"],
                "entry_price": entry_px,
                "initial_stop": stop_px,
                "entry_atr": atr_val,
                "stop_dist_atr": stop_dist_atr,
                "breakout_level": None,
                "retest_bars_waited": None,
            }
        )

    # 2) 8 Dondurulmuş Strateji (S01A..S05A) — FSM durumunu son 35 bar üzerinden ısıt
    warmup_start = max(200, len(ltf_bars) - 35)
    for sid in FROZEN_8_SPECS:
        if sid not in strategy_tiers:
            continue
        eng = Frozen8StrategyEngine()
        last_out = None
        for t in range(warmup_start, len(ltf_bars)):
            bar_t = ltf_bars[t]
            ltf_slice = ltf_bars[max(0, t - 250) : t + 1]
            htf_slice = [b for b in htf_bars if b.close_ts <= bar_t.close_ts]
            if len(ltf_slice) < 200 or len(htf_slice) < 50:
                continue
            try:
                out = eng.evaluate_strategy(
                    sid,
                    meta=meta,
                    timeframe=timeframe,
                    ltf_bars=ltf_slice,
                    htf_bars=htf_slice,
                    decision_ts=bar_t.close_ts,
                    has_open_long=False,
                )
            except Exception:  # noqa: BLE001
                out = None
            if t == latest_idx:
                last_out = out

        if last_out is None or last_out.stage != NotificationStage.ENTRY_READY:
            continue
        if last_out.direction is None or last_out.signal_close is None or last_out.initial_stop is None:
            continue
        direction = str(last_out.direction).lower()
        if market == "bist" and direction == "short":
            continue
        entry_px = float(last_out.signal_close)
        stop_px = float(last_out.initial_stop)
        atr_val = float(last_out.atr14) if last_out.atr14 is not None else 0.0
        if not (is_finite_num(entry_px) and is_finite_num(stop_px) and is_finite_num(atr_val)) or atr_val <= 0:
            continue
        stop_dist = (entry_px - stop_px) if direction == "long" else (stop_px - entry_px)
        stop_dist_atr = stop_dist / max(atr_val, EPS)
        if stop_dist <= 0 or stop_dist_atr < min_risk_atr:
            continue
        collected.append(
            {
                "signal_id": f"{sid}|{meta.instrument_id}|{timeframe}|{_fmt_iso(latest_bar.close_ts)}|{direction}",
                "bar_index": latest_idx,
                "instrument_id": meta.instrument_id,
                "strategy_id": sid,
                "short_strategy_id": sid,
                "timeframe": timeframe,
                "direction": direction,
                "decision_ts": latest_bar.close_ts,
                "entry_price": entry_px,
                "initial_stop": stop_px,
                "entry_atr": atr_val,
                "stop_dist_atr": stop_dist_atr,
                "breakout_level": float(last_out.breakout_level) if last_out.breakout_level is not None else None,
                "retest_bars_waited": last_out.retest_bars_waited,
            }
        )

    return collected


def _init_virtual_db(db_path: Path, table_name: str, now_iso: str) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(_VIRTUAL_TABLE_SQL.format(table_name=table_name))
    with con:
        con.executemany(
            "INSERT INTO run_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            [
                ("live_execution_disabled", "true"),
                ("source", "live_paper_tracker"),
                ("last_run_at", now_iso),
            ],
        )
    return con


def _upsert_virtual_rows(con: sqlite3.Connection, table_name: str, rows: Sequence[Mapping[str, Any]], now_iso: str) -> None:
    if not rows:
        return
    with con:
        con.executemany(
            f"""
            INSERT INTO {table_name} (
                signal_id, instrument_id, market, quote_currency, strategy_id, short_strategy_id,
                timeframe, direction, decision_ts, entry_ts, entry_price, effective_entry_price,
                initial_stop, entry_atr, stop_dist_atr, drift_atr, status, exit_policy,
                exit_ts, exit_price, exit_reason, bars_held, risk_pct, risk_amount,
                gross_r, cost_drag_r, net_r, unrealized_r, pnl_quote,
                pnl_try, net_r_try, pnl_usd, net_r_usd, usdtry_rate, ml1_skor,
                features_json, updated_at
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            ON CONFLICT(signal_id) DO UPDATE SET
                status=excluded.status,
                exit_ts=excluded.exit_ts,
                exit_price=excluded.exit_price,
                exit_reason=excluded.exit_reason,
                bars_held=excluded.bars_held,
                gross_r=excluded.gross_r,
                cost_drag_r=excluded.cost_drag_r,
                net_r=excluded.net_r,
                unrealized_r=excluded.unrealized_r,
                pnl_quote=excluded.pnl_quote,
                pnl_try=excluded.pnl_try,
                net_r_try=excluded.net_r_try,
                pnl_usd=excluded.pnl_usd,
                net_r_usd=excluded.net_r_usd,
                usdtry_rate=excluded.usdtry_rate,
                ml1_skor=excluded.ml1_skor,
                features_json=excluded.features_json,
                updated_at=excluded.updated_at
            """,
            [
                (
                    r["signal_id"], r["instrument_id"], r["market"], r["quote_currency"],
                    r["strategy_id"], r["short_strategy_id"], r["timeframe"], r["direction"],
                    r["decision_ts"], r["entry_ts"], r["entry_price"], r["effective_entry_price"],
                    r["initial_stop"], r["entry_atr"], r["stop_dist_atr"], r["drift_atr"],
                    r["status"], r["exit_policy"], r["exit_ts"], r["exit_price"], r["exit_reason"],
                    r["bars_held"], r["risk_pct"], r["risk_amount"],
                    r["gross_r"], r["cost_drag_r"], r["net_r"], r["unrealized_r"], r["pnl_quote"],
                    r["pnl_try"], r["net_r_try"], r["pnl_usd"], r["net_r_usd"], r["usdtry_rate"],
                    r["ml1_skor"],
                    r["features_json"] if isinstance(r.get("features_json"), str)
                    else json.dumps(_sanitize_json(r.get("features") or {}), ensure_ascii=False),
                    now_iso,
                )
                for r in rows
            ],
        )


def _rebuild_shadow_ozet_json(
    *,
    shadow_db_path: Path,
    shadow_strategies: Sequence[str],
    out_path: Path,
    has_ml1_model: bool,
    now_utc: datetime,
) -> None:
    rows: list[dict[str, Any]] = []
    if shadow_db_path.is_file():
        con = sqlite3.connect(str(shadow_db_path))
        try:
            db_rows = con.execute(
                """
                SELECT short_strategy_id, market, status, net_r,
                       net_r_usd, net_r_try, pnl_usd, ml1_skor, features_json
                FROM shadow_trades
                """
            ).fetchall()
            for sid, mkt, status, net_r, nr_usd, nr_try, pnl_usd, ml1, fjson in db_rows:
                rows.append(
                    {
                        "short_strategy_id": str(sid or ""),
                        "market": str(mkt or ""),
                        "status": str(status or ""),
                        "net_r": float(net_r or 0.0),
                        "net_r_usd": nr_usd,
                        "net_r_try": nr_try,
                        "pnl_usd": pnl_usd,
                        "ml1_skor": ml1,
                        "features_json": fjson,
                    }
                )
        except sqlite3.Error:
            rows = []
        finally:
            con.close()

    by_strat: dict[str, list[dict[str, Any]]] = {s: [] for s in shadow_strategies}
    for r in rows:
        if r["short_strategy_id"] in by_strat:
            by_strat[r["short_strategy_id"]].append(r)

    olcumler: dict[str, dict[str, Any]] = {}
    sira: list[str] = []
    closed_all = [r for r in rows if r["status"] == "closed"]
    open_all = [r for r in rows if r["status"] == "open"]
    late_all = [r for r in rows if r["status"] == "late_entry_rejected"]
    net_r_all = sum(float(r["net_r"]) for r in closed_all)

    olcumler["golge_havuzu"] = {
        "durum": "ok" if rows else "veri_yok",
        "guncellendi": now_utc.isoformat(),
        "baslik": "12 Gölge Strateji Havuzu",
        "aciklama": "Ana 5 strateji dışındaki 12 gölge stratejinin sessiz sanal takibi (bildirim üretmez).",
        "grup": "Kurulum havuzu",
        "karar_noktasi": "30 kapanan gölge işlem",
        "karar_kurali": "Net R > 0 ve istikrarlı kazanç varsa ana havuza terfi değerlendirilir.",
        "yarar_kurali": "Evet = pozitif net R; hayır = negatif net R; aksi halde henüz bilinmiyor.",
        "karar": "bekle",
        "yarar": ("evet" if net_r_all > 0 else "hayir") if len(closed_all) >= 10 else "bilinmiyor",
        "ilerleme": {"n": len(closed_all), "hedef": 30, "birim": "etiketli"},
        "gosterim": [
            ["Kapanan / Açık", f"{len(closed_all)} / {len(open_all)}"],
            ["Geç giriş reddi", str(len(late_all))],
            ["Toplam Net R", f"{net_r_all:+.2f} R"],
        ],
    }
    sira.append("golge_havuzu")

    for sid in shadow_strategies:
        items = by_strat[sid]
        closed = [r for r in items if r["status"] == "closed"]
        opened = [r for r in items if r["status"] == "open"]
        net_r = sum(float(r["net_r"]) for r in closed)
        wins = sum(1 for r in closed if float(r["net_r"]) > 0.0)
        wr_txt = f"%{wins / len(closed) * 100.0:.1f}" if closed else "—"
        key = f"golge_{sid.lower()}"
        sira.append(key)
        olcumler[key] = {
            "durum": "ok" if items else "veri_yok",
            "guncellendi": now_utc.isoformat(),
            "baslik": f"Gölge Strateji {sid}",
            "aciklama": f"{sid} gölge stratejisinin bildirim üretmeden izlenen sanal işlem performansı.",
            "grup": "Kurulum havuzu",
            "karar_noktasi": "30 kapanan işlem",
            "karar_kurali": "Ortalama net R > 0 ise ana havuza aday gösterilir.",
            "yarar_kurali": "Evet = net R pozitif; hayır = net R negatif; aksi halde henüz bilinmiyor.",
            "karar": "bekle",
            "yarar": ("evet" if net_r > 0 else "hayir") if len(closed) >= 10 else "bilinmiyor",
            "ilerleme": {"n": len(closed), "hedef": 30, "birim": "etiketli"},
            "gosterim": [
                ["Kapanan / Açık", f"{len(closed)} / {len(opened)}"],
                ["Kazanma oranı", wr_txt],
                ["Net R", f"{net_r:+.2f} R"],
            ],
        }

    diag = compute_shadow_diagnostics(rows)
    d_ml1 = diag["ml1"]
    d_bist = diag["bist_usd"]
    d_reg = diag["tail_and_regime"]

    scored_cnt = sum(1 for r in rows if r["ml1_skor"] is not None)
    scored_closed = int(d_ml1["scored_closed"])
    hi_m, lo_m = d_ml1["high_mean_r"], d_ml1["low_mean_r"]
    ml1_yarar = "bilinmiyor"
    if scored_closed >= 50 and hi_m is not None and lo_m is not None:
        ml1_yarar = "evet" if hi_m > lo_m else "hayir"

    ml1_gosterim = [
        ["Puanlanan / Kapanan", f"{scored_cnt} / {scored_closed}"],
        [
            "Yüksek vs Düşük ML1 Ort. R",
            f"{hi_m:+.2f} R vs {lo_m:+.2f} R" if (hi_m is not None and lo_m is not None) else "—",
        ],
        [
            "Büyük Kayıp (<= -1.5R) Oranı",
            f"%{d_ml1['tail_loss_rate'] * 100.0:.1f}" if d_ml1["tail_loss_rate"] is not None else "—",
        ],
    ]
    sira.append("ml1_golge_skor")
    olcumler["ml1_golge_skor"] = {
        "durum": "ok" if (has_ml1_model and scored_cnt > 0) else "veri_yok",
        "guncellendi": now_utc.isoformat(),
        "baslik": "ML1 Gölge Puanlama İzlemi",
        "aciklama": "F01–F26 özellik katmanıyla üretilen ML1 olasılık puanlarının gölge takibi (veto yok).",
        "grup": "ML1 sağlığı",
        "karar_noktasi": "50 puanlı kapalı işlem",
        "karar_kurali": "Yüksek ML1 dilimi (>=0.50) düşük dilimden daha yüksek ort. net R üretirse model yararlıdır.",
        "yarar_kurali": "Evet = yüksek ML1 dilimi üstün; hayır = üstün değil; aksi halde henüz bilinmiyor.",
        "karar": "bekle",
        "yarar": ml1_yarar,
        "ilerleme": {"n": scored_closed if scored_closed > 0 else scored_cnt, "hedef": 50, "birim": "etiketli"},
        "gosterim": ml1_gosterim,
    }

    sira.append("bist_usd_reel")
    olcumler["bist_usd_reel"] = {
        "durum": "ok" if d_bist["usd_n"] > 0 else "veri_yok",
        "guncellendi": now_utc.isoformat(),
        "baslik": "BIST Dolar Bazlı Reel Getiri",
        "aciklama": "BIST gölge işlemlerinin TL enflasyonundan arındırılmış USD bazlı net R takibi.",
        "grup": "Reel ölçüm",
        "karar_noktasi": "20 kapanan BIST işlemi",
        "karar_kurali": "Dolar bazlı toplam ve ortalama net R pozitif olmalıdır.",
        "yarar_kurali": "Evet = USD net R pozitif; hayır = negatif; aksi halde henüz bilinmiyor.",
        "karar": "bekle",
        "yarar": (
            ("evet" if (d_bist["total_net_r_usd"] or 0.0) > 0 else "hayir")
            if d_bist["usd_n"] >= 10
            else "bilinmiyor"
        ),
        "ilerleme": {"n": d_bist["usd_n"], "hedef": 20, "birim": "etiketli"},
        "gosterim": [
            ["Kapanan BIST (USD)", str(d_bist["usd_n"])],
            [
                "Toplam Net R (USD)",
                f"{d_bist['total_net_r_usd']:+.2f} R" if d_bist["total_net_r_usd"] is not None else "—",
            ],
            [
                "Toplam K/Z (USD)",
                f"${d_bist['total_pnl_usd']:+.2f}" if d_bist["total_pnl_usd"] is not None else "—",
            ],
        ],
    }

    sira.append("kuyruk_ve_rejim")
    al_m, ct_m = d_reg["aligned_mean_r"], d_reg["counter_mean_r"]
    olcumler["kuyruk_ve_rejim"] = {
        "durum": "ok" if d_reg["closed_n"] > 0 else "veri_yok",
        "guncellendi": now_utc.isoformat(),
        "baslik": "Kuyruk Sağlamlığı ve Piyasa Rejimi (F23)",
        "aciklama": "En şanslı %1 işlem çıkarıldığında kalan net R ve piyasa rejimi uyumu karşılaştırması.",
        "grup": "Reel ölçüm",
        "karar_noktasi": "30 kapanan gölge işlem",
        "karar_kurali": "%1 trim sonrası net R > 0 ve rejim uyumlu (F23>0) işlemler daha kârlı olmalıdır.",
        "yarar_kurali": "Evet = trim sonrası net R pozitif; hayır = negatif; aksi halde henüz bilinmiyor.",
        "karar": "bekle",
        "yarar": (
            ("evet" if (d_reg["trim_1pct_total_r"] or 0.0) > 0 else "hayir")
            if d_reg["trim_1pct_total_r"] is not None and d_reg["closed_n"] >= 20
            else "bilinmiyor"
        ),
        "ilerleme": {"n": d_reg["closed_n"], "hedef": 30, "birim": "etiketli"},
        "gosterim": [
            [
                "%1 Trim Sonrası Net R",
                f"{d_reg['trim_1pct_total_r']:+.2f} R" if d_reg["trim_1pct_total_r"] is not None else "—",
            ],
            [
                "Rejim Uyumlu vs Karşıtı (F23)",
                f"{al_m:+.2f} R ({d_reg['aligned_n']}) vs {ct_m:+.2f} R ({d_reg['counter_n']})"
                if (al_m is not None and ct_m is not None)
                else "—",
            ],
        ],
    }

    doc = {
        "sema": 1,
        "guncellendi": now_utc.isoformat(),
        "olcumler": olcumler,
        "sira": sira,
        "cevrimdisi": [],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(f".{out_path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, out_path)


def _update_status_file(
    status_path: Path,
    *,
    now_utc: datetime,
    target_markets: set[str],
    target_open_positions: list[dict[str, Any]],
    tracker_summary: Mapping[str, Any],
) -> None:
    try:
        doc = json.loads(status_path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            doc = {}
    except (OSError, ValueError):
        doc = {
            "schema": "engine-status/1",
            "bot": "learner",
            "mode": "paper",
            "live_execution_disabled": True,
            "open_positions": [],
        }

    # Hedef dışındaki piyasaların açık pozisyonlarını koru
    preserved: list[dict[str, Any]] = []
    for p in doc.get("open_positions") or []:
        if not isinstance(p, Mapping):
            continue
        pmkt = str(p.get("market") or "").lower()
        if not pmkt:
            iid = str(p.get("instrument_id") or "").upper()
            if iid.startswith("BIST:") or str(p.get("quote_currency") or "").upper() == "TRY":
                pmkt = "bist"
            elif iid.startswith(("GLOBAL:", "DUKASCOPY:", "OANDA:", "COMMODITY:")):
                pmkt = "commodity"
            elif iid.startswith(("NASDAQ:", "NYSE:", "ARCA:", "ALPACA:")):
                pmkt = "us"
            else:
                pmkt = "crypto"
        if pmkt not in target_markets:
            preserved.append(dict(p))

    doc["schema"] = doc.get("schema") or "engine-status/1"
    doc["bot"] = doc.get("bot") or "learner"
    doc["mode"] = "paper"
    doc["live_execution_disabled"] = True
    doc["loop_at"] = _fmt_z(now_utc)
    doc["mark_ts"] = _fmt_z(now_utc)
    doc["open_positions"] = preserved + target_open_positions
    doc["paper_tracker"] = dict(tracker_summary)

    status_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = status_path.with_name(f".{status_path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, status_path)


def _next_trade_id(led: L.Ledger, ledger_path: Path) -> int:
    """LIST_CLOSED_MAX sınırından bağımsız olarak trade_entries üzerinden sonraki trade_id değerini döner."""
    bot_name = str(getattr(led, "bot", "learner"))
    conn = getattr(getattr(led, "_local", None), "conn", None)
    if isinstance(conn, sqlite3.Connection):
        row = conn.execute(
            "SELECT COALESCE(MAX(trade_id), 0) + 1 FROM trade_entries WHERE bot = ?",
            (bot_name,),
        ).fetchone()
        return int(row[0]) if row and row[0] is not None else 1
    con = sqlite3.connect(str(ledger_path))
    try:
        row = con.execute(
            "SELECT COALESCE(MAX(trade_id), 0) + 1 FROM trade_entries WHERE bot = ?",
            (bot_name,),
        ).fetchone()
        return int(row[0]) if row and row[0] is not None else 1
    finally:
        con.close()


def run_live_paper_step(
    *,
    bars_db_path: Path,
    universe_path: Path,
    paper_strategies_path: Path,
    learner_dir: Path,
    markets: Sequence[str],
    now_utc: datetime | None = None,
    usdtry_rate: float | None = None,
    mode: str = "paper",
    equity_start: float = 2000.0,
    scan_new_signals: bool = True,
    eligible_signal_instruments: Collection[str] | None = None,
) -> dict[str, Any]:
    """Seçili piyasalarda tüm 32 stratejinin açık işlemlerini değerlendirir ve son barda yeni sanal işlemler açar."""
    assert_no_live_env_override(os.environ, context="live_paper_tracker")
    if str(mode).strip().lower() in ("live", "testnet"):
        block_live_entrypoint(f"live_paper_tracker mode={mode!r}")
    assert_supported_mode(mode, context="live_paper_tracker")

    if Path(bars_db_path).name == "faz_d_bars.sqlite":
        raise ValueError("GÜVENLİK: Canlı sanal işlem takipçisi faz_d_bars.sqlite araştırma deposunu kullanamaz.")

    contract = load_paper_strategy_contract(paper_strategies_path)
    if contract.get("live_execution_disabled") is not True:
        raise LiveExecutionDisabledError("paper_strategies.json live_execution_disabled=True zorunludur")

    now = (now_utc or datetime.now(UTC)).astimezone(UTC)
    now_iso = _fmt_iso(now) or ""
    target_markets = {str(m).strip().lower() for m in markets if str(m).strip()}

    rules = contract["rules"]
    risk_pct_by_market: dict[str, float] = {k: float(v) for k, v in rules["risk_pct_by_market"].items()}
    min_risk_atr = float(rules.get("min_risk_atr", 0.25))
    one_pos_per_inst = bool(rules.get("one_position_per_instrument", True))
    merge_same_bar = bool(rules.get("merge_same_bar_notifications", True))

    tiers_cfg = contract["tiers"]
    main_strategies: list[str] = list(tiers_cfg["main"]["strategies"])
    shadow_strategies: list[str] = list(tiers_cfg["shadow"]["strategies"])
    hidden_strategies: list[str] = list(tiers_cfg["hidden_archive"]["strategies"])
    exit_policies_map: dict[str, dict[str, str]] = contract["exit_policies"]

    strategy_tier_map: dict[str, str] = {}
    for s in main_strategies:
        strategy_tier_map[s] = "main"
    for s in shadow_strategies:
        strategy_tier_map[s] = "shadow"
    for s in hidden_strategies:
        strategy_tier_map[s] = "hidden_archive"
    main_rank = {s: i for i, s in enumerate(main_strategies)}

    # Opsiyonel ML1 modeli
    model_dict: dict[str, Any] | None = None
    model_path = learner_dir / "ml1_ogren" / "model_32.json"
    if model_path.is_file():
        try:
            loaded = json.loads(model_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and loaded.get("trained"):
                model_dict = loaded
        except (OSError, ValueError):
            model_dict = None
    has_ml1_model = model_dict is not None

    universe = load_universe_config(universe_path, allow_fixture=False)
    inst_by_id: dict[str, InstrumentMetadata] = {i.instrument_id: i for i in universe.instruments if i.active}
    inst_by_pair: dict[str, InstrumentMetadata] = {
        to_legacy_symbol_rules(i).pair: i for i in universe.instruments if i.active
    }
    target_insts = [i for i in universe.instruments if i.active and _market_of_instrument(i) in target_markets]

    # Bar önbelleği (enstrüman + timeframe)
    bars_cache: dict[tuple[str, str], list[MarketBar]] = {}

    def get_bars(iid: str, tf: str) -> list[MarketBar]:
        key = (iid, tf)
        if key not in bars_cache:
            bars_cache[key] = _load_bars_from_paper_db(bars_db_path, iid, tf, limit=400)
        return bars_cache[key]

    cost_profile = SwingCostProfile(fee_bps_per_side=10.0, entry_slip_bps=2.0, exit_slip_bps=2.0, stop_slip_bps=5.0)
    fee_rate = cost_profile.fee_bps_per_side / 10_000.0
    wallet_equity = float(equity_start)

    learner_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = learner_dir / "ledger.sqlite"
    shadow_db_path = learner_dir / "shadow_trades.sqlite"
    hidden_db_path = learner_dir / "hidden_archive.sqlite"
    notif_path = learner_dir / "notifications_main.jsonl"

    main_entry_notifs: list[dict[str, Any]] = []
    main_close_notifs: list[dict[str, Any]] = []
    target_open_positions: list[dict[str, Any]] = []

    counts = {
        "main_opened": 0,
        "main_closed": 0,
        "main_open_total": 0,
        "shadow_opened": 0,
        "shadow_closed": 0,
        "shadow_open_total": 0,
        "hidden_opened": 0,
        "hidden_closed": 0,
        "hidden_open_total": 0,
    }

    # -----------------------------------------------------------------------
    # ADIM A1: 5 ANA STRATEJİ — ledger.sqlite açık işlemlerini değerlendir
    # -----------------------------------------------------------------------
    led = L.open_ledger(str(ledger_path), "learner", clock=lambda: now)
    open_main_instruments: set[str] = set()
    open_main_keys: set[tuple[str, str]] = set()
    try:
        try:
            pvid = led.get_active_params().version_id
        except L.LedgerStateError:
            pvid = led.init_params(DEFAULT_LEDGER_PARAMS, reason="live_paper_tracker")

        decisions = {d.id: d for d in led.list_decisions()}
        next_tid = _next_trade_id(led, ledger_path)
        open_ledger_trades = led.list_open_trades()

        for t in open_ledger_trades:
            d = decisions.get(t.decision_id)
            feats = d.features if (d is not None and isinstance(d.features, Mapping)) else {}
            iid = str(feats.get("instrument_id") or "")
            meta = inst_by_id.get(iid) or inst_by_pair.get(t.pair)
            if meta is None:
                continue
            mkt = _market_of_instrument(meta)
            if mkt not in target_markets:
                continue

            tf = str((d.trigger_tf if d is not None else None) or MARKET_PRIMARY_TF[mkt][0])
            short_sid = _short_sid(str(t.setup or (d.setup if d is not None else "C10")))
            exit_pol = str(feats.get("exit_policy") or exit_policies_map.get(short_sid, {}).get(mkt, "EX-D"))
            init_stop = float(d.planned_stop) if (d is not None and d.planned_stop is not None) else float(t.entry_price * 0.97)
            entry_atr = float(feats.get("atr_4h") or feats.get("atr_1h") or abs(t.entry_price - init_stop) or 1.0)
            ltf_bars = get_bars(meta.instrument_id, tf)

            ev = _evaluate_open_trade_live(
                signal_id=f"main:{t.trade_id}",
                instrument_id=meta.instrument_id,
                strategy_id=str(feats.get("strategy_id") or short_sid),
                timeframe=tf,
                exit_policy=exit_pol,
                direction=t.side,
                entry_price=float(t.entry_price),
                initial_stop=init_stop,
                entry_atr=entry_atr,
                entry_ts=t.entry_ts,
                ltf_bars=ltf_bars,
                cost=cost_profile,
            )

            if ev["closed"] and ev["exit_ts"] is not None and ev["exit_price"] is not None:
                exit_px = float(ev["exit_price"])
                fee_exit = float(t.qty) * exit_px * float(meta.contract_multiplier) * fee_rate
                if ev["partial_taken"]:
                    sgn = 1.0 if t.side == "long" else -1.0
                    risk_amt = float(getattr(t, "planned_risk", None) or (abs(t.entry_price - init_stop) * t.qty))
                    target_realized = float(ev["net_r"]) * risk_amt
                    cand_px = float(t.entry_price) + sgn * (target_realized + float(t.fee_entry) + fee_exit) / max(float(t.qty), EPS)
                    if cand_px > 0 and math.isfinite(cand_px):
                        exit_px = cand_px
                        fee_exit = float(t.qty) * exit_px * float(meta.contract_multiplier) * fee_rate

                raw_reason = str(ev["exit_reason"] or "other")
                ledger_reason = EXIT_REASON_TO_LEDGER.get(raw_reason, "other")
                if "stop" in raw_reason and exit_pol in ("EX-B", "EX-C", "EX-F"):
                    ledger_reason = "trail_stop"

                led.record_trade_exit(
                    L.TradeExit(
                        trade_id=t.trade_id,
                        exit_ts=ev["exit_ts"],
                        exit_price=exit_px,
                        exit_reason=ledger_reason,
                        planned_exit=None,
                        fee_exit=fee_exit,
                        funding_paid=0.0,
                        leg_exit_price=float(ev["exit_price"]),
                    )
                )
                counts["main_closed"] += 1

                if short_sid in main_strategies:
                    main_close_notifs.append(
                        {
                            "schema": "main_close_notification/1",
                            "group_id": f"close:{t.trade_id}:{_fmt_iso(ev['exit_ts'])}",
                            "trade_id": t.trade_id,
                            "instrument_id": meta.instrument_id,
                            "symbol": meta.symbol,
                            "pair": t.pair,
                            "market": mkt,
                            "timeframe": tf,
                            "direction": t.side,
                            "selected_strategy_id": short_sid,
                            "short_strategy_ids": [short_sid],
                            "entry_price": round(float(t.entry_price), 6),
                            "exit_price": round(exit_px, 6),
                            "exit_reason": ledger_reason,
                            "exit_policy": exit_pol,
                            "net_r": round(float(ev["net_r"]), 3),
                            "bars_held": int(ev["bars_held"]),
                            "exit_ts": _fmt_iso(ev["exit_ts"]),
                            "usdtry_rate": usdtry_rate if mkt == "bist" else None,
                        }
                    )
            else:
                open_main_instruments.add(meta.instrument_id)
                open_main_keys.add((meta.instrument_id, short_sid))
                mark = float(ev["last_mark"])
                sgn = 1.0 if t.side == "long" else -1.0
                unreal_quote = sgn * (mark - float(t.entry_price)) * float(t.qty)
                if mkt == "bist":
                    unreal_usd = (unreal_quote / usdtry_rate) if (usdtry_rate and usdtry_rate > 0) else None
                    notional_usd = (float(t.qty) * mark / usdtry_rate) if (usdtry_rate and usdtry_rate > 0) else None
                else:
                    unreal_usd = unreal_quote
                    notional_usd = float(t.qty) * mark

                target_open_positions.append(
                    {
                        "trade_id": t.trade_id,
                        "pair": t.pair,
                        "instrument_id": meta.instrument_id,
                        "market": mkt,
                        "side": t.side,
                        "qty": round(float(t.qty), 8),
                        "entry_price": round(float(t.entry_price), 6),
                        "stop": round(float(ev["active_stop"]), 6),
                        "mark": round(mark, 6),
                        "notional_usd": round(notional_usd, 4) if notional_usd is not None else None,
                        "unrealized_pnl_usd": round(unreal_usd, 4) if unreal_usd is not None else None,
                        "unrealized_pnl_try": round(unreal_quote, 4) if mkt == "bist" else None,
                        "unrealized_r": round(float(ev["unrealized_r"]), 2),
                        "unrealized_pct": round((sgn * (mark - float(t.entry_price)) / max(float(t.entry_price), EPS)) * 100.0, 4),
                        "fee_paid_entry": round(float(t.fee_entry), 6),
                        "asset_class": _panel_asset_class(mkt),
                        "quote_currency": meta.quote_currency.value,
                        "strategy_id": short_sid,
                        "exit_policy": exit_pol,
                        "partial_taken": bool(ev["partial_taken"]),
                        "usdtry_rate": usdtry_rate if mkt == "bist" else None,
                    }
                )

        # -------------------------------------------------------------------
        # ADIM A2: 12 GÖLGE & 15 GİZLİ ARŞİV — açık sanal işlemleri değerlendir
        # -------------------------------------------------------------------
        shadow_con = _init_virtual_db(shadow_db_path, "shadow_trades", now_iso)
        hidden_con = _init_virtual_db(hidden_db_path, "hidden_archive_trades", now_iso)
        try:
            open_shadow_keys: set[tuple[str, str]] = set()
            open_hidden_keys: set[tuple[str, str]] = set()
            existing_shadow_sids: set[str] = set()
            existing_hidden_sids: set[str] = set()

            for tier_name, con_v, tbl_name, open_keys_set, existing_sids_set in (
                ("shadow", shadow_con, "shadow_trades", open_shadow_keys, existing_shadow_sids),
                ("hidden", hidden_con, "hidden_archive_trades", open_hidden_keys, existing_hidden_sids),
            ):
                for (sid_ex,) in con_v.execute(f"SELECT signal_id FROM {tbl_name}").fetchall():
                    existing_sids_set.add(str(sid_ex))

                open_rows = con_v.execute(
                    f"""
                    SELECT signal_id, instrument_id, market, quote_currency, strategy_id, short_strategy_id,
                           timeframe, direction, decision_ts, entry_ts, entry_price, effective_entry_price,
                           initial_stop, entry_atr, stop_dist_atr, drift_atr, exit_policy,
                           risk_pct, risk_amount, usdtry_rate, ml1_skor, features_json
                    FROM {tbl_name}
                    WHERE status = 'open'
                    """
                ).fetchall()

                updates_v: list[dict[str, Any]] = []
                for row in open_rows:
                    (
                        r_sig_id, r_iid, r_mkt, r_qcur, r_sid, r_short, r_tf, r_dir,
                        r_dec_ts, r_ent_ts, r_ent_px, r_eff_px, r_stop, r_atr, r_sdatr, r_datr,
                        r_ex_pol, r_rpct, r_ramt, r_fx, r_ml1, r_fjson,
                    ) = row
                    if str(r_mkt).lower() not in target_markets:
                        open_keys_set.add((str(r_iid), str(r_short)))
                        continue

                    ets = _parse_iso(r_ent_ts) or _parse_iso(r_dec_ts) or now
                    ltf_bars = get_bars(str(r_iid), str(r_tf))
                    ev = _evaluate_open_trade_live(
                        signal_id=str(r_sig_id),
                        instrument_id=str(r_iid),
                        strategy_id=str(r_sid),
                        timeframe=str(r_tf),
                        exit_policy=str(r_ex_pol),
                        direction=str(r_dir),
                        entry_price=float(r_eff_px),
                        initial_stop=float(r_stop),
                        entry_atr=float(r_atr),
                        entry_ts=ets,
                        ltf_bars=ltf_bars,
                        cost=cost_profile,
                    )

                    fx_use = usdtry_rate if (str(r_mkt) == "bist" and usdtry_rate and usdtry_rate > 0) else r_fx
                    ramt_f = float(r_ramt)
                    if ev["closed"]:
                        pnl_q = ramt_f * float(ev["net_r"])
                        status_new = "closed"
                        counts[f"{tier_name}_closed"] += 1
                    else:
                        pnl_q = ramt_f * float(ev["unrealized_r"])
                        status_new = "open"
                        open_keys_set.add((str(r_iid), str(r_short)))

                    pnl_try = pnl_q if str(r_mkt) == "bist" else None
                    net_r_try = float(ev["net_r"]) if (str(r_mkt) == "bist" and ev["closed"]) else None
                    if str(r_mkt) == "bist" and fx_use and fx_use > 0:
                        pnl_usd: float | None = pnl_q / float(fx_use)
                        net_r_usd: float | None = float(ev["net_r"]) if ev["closed"] else None
                    elif str(r_mkt) != "bist":
                        pnl_usd = pnl_q
                        net_r_usd = float(ev["net_r"]) if ev["closed"] else None
                    else:
                        pnl_usd = None
                        net_r_usd = None

                    updates_v.append(
                        {
                            "signal_id": str(r_sig_id),
                            "instrument_id": str(r_iid),
                            "market": str(r_mkt),
                            "quote_currency": str(r_qcur),
                            "strategy_id": str(r_sid),
                            "short_strategy_id": str(r_short),
                            "timeframe": str(r_tf),
                            "direction": str(r_dir),
                            "decision_ts": str(r_dec_ts),
                            "entry_ts": r_ent_ts,
                            "entry_price": float(r_ent_px),
                            "effective_entry_price": float(ev["effective_entry_price"]),
                            "initial_stop": float(r_stop),
                            "entry_atr": float(r_atr),
                            "stop_dist_atr": float(r_sdatr),
                            "drift_atr": float(r_datr),
                            "status": status_new,
                            "exit_policy": str(r_ex_pol),
                            "exit_ts": _fmt_iso(ev["exit_ts"]),
                            "exit_price": ev["exit_price"],
                            "exit_reason": ev["exit_reason"],
                            "bars_held": int(ev["bars_held"]),
                            "risk_pct": float(r_rpct),
                            "risk_amount": round(ramt_f, 4),
                            "gross_r": float(ev["gross_r"]),
                            "cost_drag_r": float(ev["cost_drag_r"]),
                            "net_r": float(ev["net_r"]),
                            "unrealized_r": float(ev["unrealized_r"]),
                            "pnl_quote": round(pnl_q, 4),
                            "pnl_try": round(pnl_try, 4) if pnl_try is not None else None,
                            "net_r_try": round(net_r_try, 6) if net_r_try is not None else None,
                            "pnl_usd": round(pnl_usd, 4) if pnl_usd is not None else None,
                            "net_r_usd": round(net_r_usd, 6) if net_r_usd is not None else None,
                            "usdtry_rate": fx_use,
                            "ml1_skor": r_ml1,
                            "features_json": str(r_fjson or "{}"),
                        }
                    )
                _upsert_virtual_rows(con_v, tbl_name, updates_v, now_iso)

            # ---------------------------------------------------------------
            # ADIM B: SON KAPANMIŞ BARDA 32 STRATEJİ TARA VE YENİ İŞLEM AÇ
            # ---------------------------------------------------------------
            if scan_new_signals:
                new_shadow_rows: list[dict[str, Any]] = []
                new_hidden_rows: list[dict[str, Any]] = []

                # F10/F13/F14/F23 için aynı piyasadaki kapanmış LTF barlarını önbellekten grupla
                market_ltf_bars: dict[str, dict[str, list[MarketBar]]] = {}
                for _m in target_insts:
                    _mkt = _market_of_instrument(_m)
                    _ltf_tf = MARKET_PRIMARY_TF[_mkt][0]
                    _bs = get_bars(_m.instrument_id, _ltf_tf)
                    if _bs:
                        market_ltf_bars.setdefault(_mkt, {})[_m.instrument_id] = _bs

                eligible_set = set(eligible_signal_instruments) if eligible_signal_instruments is not None else None
                for meta in target_insts:
                    if eligible_set is not None and meta.instrument_id not in eligible_set:
                        continue
                    mkt = _market_of_instrument(meta)
                    ltf_tf, htf_tf = MARKET_PRIMARY_TF[mkt]
                    ltf_bars = get_bars(meta.instrument_id, ltf_tf)
                    htf_bars = get_bars(meta.instrument_id, htf_tf)
                    if len(ltf_bars) < 205 or len(htf_bars) < 52:
                        continue

                    raw_sigs = _scan_all_32_on_latest_bar(
                        meta=meta,
                        market=mkt,
                        timeframe=ltf_tf,
                        ltf_bars=ltf_bars,
                        htf_bars=htf_bars,
                        strategy_tiers=strategy_tier_map,
                        min_risk_atr=min_risk_atr,
                    )
                    if not raw_sigs:
                        continue

                    risk_pct = risk_pct_by_market.get(mkt, 0.01)
                    risk_amt = max(1e-6, wallet_equity * risk_pct)
                    pair_name = to_legacy_symbol_rules(meta).pair
                    main_bucket: list[dict[str, Any]] = []

                    for sig in raw_sigs:
                        dts: datetime = sig["decision_ts"]
                        short_sid = sig["short_strategy_id"]
                        tier = strategy_tier_map.get(short_sid)
                        if tier is None: continue
                        exit_pol = exit_policies_map.get(short_sid, {}).get(mkt, "EX-D")

                        htf_causal = [b for b in htf_bars if b.close_ts <= dts][-200:]
                        mctx = compute_market_feature_context(
                            instrument_id=meta.instrument_id,
                            direction=sig["direction"],
                            decision_ts=dts,
                            market=mkt,
                            market_bars_by_inst=market_ltf_bars.get(mkt, {}),
                        )
                        fv = compute_r21_features(
                            signal_id=sig["signal_id"],
                            instrument_id=meta.instrument_id,
                            timeframe=ltf_tf,
                            direction=sig["direction"],
                            decision_ts=dts,
                            opens=[b.open for b in ltf_bars[-260:]],
                            highs=[b.high for b in ltf_bars[-260:]],
                            lows=[b.low for b in ltf_bars[-260:]],
                            closes=[b.close for b in ltf_bars[-260:]],
                            volumes=[b.volume for b in ltf_bars[-260:]],
                            htf_closes=[b.close for b in htf_causal],
                            htf_highs=[b.high for b in htf_causal],
                            htf_lows=[b.low for b in htf_causal],
                            initial_stop=float(sig["initial_stop"]),
                            breakout_level=sig.get("breakout_level"),
                            retest_bars_waited=sig.get("retest_bars_waited"),
                            estimated_cost_bps=24.0,
                            benchmark_closes=mctx.benchmark_closes,
                            sector_rs_value=mctx.sector_rs_value,
                            universe_rs_percentile=mctx.universe_rs_percentile,
                            index_trend_alignment=mctx.index_trend_alignment,
                        )
                        ml1_skor = _score_ml1_optional(fv, model_dict)
                        f_clean: dict[str, Any] = {}
                        for fid in FEATURE_IDS_R21:
                            val = fv.values.get(fid)
                            if isinstance(val, float) and not math.isfinite(val):
                                val = None
                            f_clean[fid] = val

                        enriched = {
                            **sig,
                            "market": mkt,
                            "quote_currency": meta.quote_currency.value,
                            "tier": tier,
                            "exit_policy": exit_pol,
                            "risk_pct": risk_pct,
                            "risk_amount": risk_amt,
                            "ml1_skor": round(ml1_skor, 6) if ml1_skor is not None else None,
                            "f_r21": f_clean,
                        }

                        if tier == "main":
                            main_bucket.append(enriched)
                        elif tier == "shadow":
                            if sig["signal_id"] in existing_shadow_sids:
                                continue
                            if one_pos_per_inst and (meta.instrument_id, short_sid) in open_shadow_keys:
                                continue
                            open_shadow_keys.add((meta.instrument_id, short_sid))
                            existing_shadow_sids.add(sig["signal_id"])
                            new_shadow_rows.append(
                                _build_new_virtual_row(enriched, now_iso=now_iso, usdtry_rate=usdtry_rate)
                            )
                            counts["shadow_opened"] += 1
                        else:
                            if sig["signal_id"] in existing_hidden_sids:
                                continue
                            if one_pos_per_inst and (meta.instrument_id, short_sid) in open_hidden_keys:
                                continue
                            open_hidden_keys.add((meta.instrument_id, short_sid))
                            existing_hidden_sids.add(sig["signal_id"])
                            new_hidden_rows.append(
                                _build_new_virtual_row(enriched, now_iso=now_iso, usdtry_rate=usdtry_rate)
                            )
                            counts["hidden_opened"] += 1

                    # 5 Ana Strateji: tek pozisyon kuralı + birleştirilmiş bildirim + ledger kaydı
                    if main_bucket:
                        main_bucket.sort(key=lambda x: main_rank.get(x["short_strategy_id"], 99))
                        if one_pos_per_inst and meta.instrument_id in open_main_instruments:
                            for em in main_bucket:
                                _record_main_decision(
                                    led=led,
                                    pvid=pvid,
                                    meta=meta,
                                    pair_name=pair_name,
                                    em=em,
                                    final_action="skipped",
                                    skip_reason="max_positions",
                                    veto_reason="one_position_per_instrument",
                                    entry_info=None,
                                    usdtry_rate=usdtry_rate,
                                )
                            continue

                        if one_pos_per_inst:
                            selected_list = [
                                max(
                                    main_bucket,
                                    key=lambda x: (
                                        x["ml1_skor"] if x["ml1_skor"] is not None else -1.0,
                                        -main_rank.get(x["short_strategy_id"], 99),
                                    ),
                                )
                            ]
                        else:
                            selected_list = []
                            for em in main_bucket:
                                if (meta.instrument_id, em["short_strategy_id"]) in open_main_keys:
                                    _record_main_decision(
                                        led=led,
                                        pvid=pvid,
                                        meta=meta,
                                        pair_name=pair_name,
                                        em=em,
                                        final_action="skipped",
                                        skip_reason="max_positions",
                                        veto_reason="one_position_per_strategy_instrument",
                                        entry_info=None,
                                        usdtry_rate=usdtry_rate,
                                    )
                                else:
                                    selected_list.append(em)

                        for winner in selected_list:
                            eff_entry = float(winner["entry_price"])
                            stop_dist = max(abs(eff_entry - float(winner["initial_stop"])), EPS)
                            qty = risk_amt / (stop_dist * float(meta.contract_multiplier))
                            notional = qty * eff_entry * float(meta.contract_multiplier)
                            leverage = 3 if meta.instrument_type == InstrumentType.CRYPTO_PERPETUAL else 1
                            margin = notional / leverage
                            fee_entry = notional * fee_rate
                            entry_ts = winner["decision_ts"] + timedelta(seconds=3)
                            entry_info = {
                                "entry_ts": entry_ts,
                                "entry_price": eff_entry,
                                "qty": qty,
                                "leverage": leverage,
                                "fee_entry": fee_entry,
                                "risk_amount": risk_amt,
                                "notional": notional,
                                "margin": margin,
                            }

                            did = _record_main_decision(
                                led=led,
                                pvid=pvid,
                                meta=meta,
                                pair_name=pair_name,
                                em=winner,
                                final_action="entered",
                                skip_reason=None,
                                veto_reason=None,
                                entry_info=entry_info,
                                usdtry_rate=usdtry_rate,
                            )
                            if did is not None:
                                tid = next_tid
                                try:
                                    led.record_trade_entry(
                                        L.TradeEntry(
                                            trade_id=tid,
                                            decision_id=did,
                                            entry_ts=entry_ts,
                                            entry_price=eff_entry,
                                            qty=qty,
                                            leverage=leverage,
                                            fee_entry=fee_entry,
                                        )
                                    )
                                except L.LedgerConflictError:
                                    next_tid = _next_trade_id(led, ledger_path)
                                    continue
                                next_tid += 1
                                open_main_instruments.add(meta.instrument_id)
                                open_main_keys.add((meta.instrument_id, winner["short_strategy_id"]))
                                counts["main_opened"] += 1

                                notional_usd = (notional / usdtry_rate) if (mkt == "bist" and usdtry_rate and usdtry_rate > 0) else (None if mkt == "bist" else notional)
                                target_open_positions.append(
                                    {
                                        "trade_id": tid,
                                        "pair": pair_name,
                                        "instrument_id": meta.instrument_id,
                                        "market": mkt,
                                        "side": winner["direction"],
                                        "qty": round(qty, 8),
                                        "entry_price": round(eff_entry, 6),
                                        "stop": round(float(winner["initial_stop"]), 6),
                                        "mark": round(eff_entry, 6),
                                        "notional_usd": round(notional_usd, 4) if notional_usd is not None else None,
                                        "unrealized_pnl_usd": 0.0 if mkt != "bist" or (usdtry_rate and usdtry_rate > 0) else None,
                                        "unrealized_pnl_try": 0.0 if mkt == "bist" else None,
                                        "unrealized_r": 0.0,
                                        "unrealized_pct": 0.0,
                                        "fee_paid_entry": round(fee_entry, 6),
                                        "asset_class": _panel_asset_class(mkt),
                                        "quote_currency": meta.quote_currency.value,
                                        "strategy_id": winner["short_strategy_id"],
                                        "exit_policy": winner["exit_policy"],
                                        "partial_taken": False,
                                        "usdtry_rate": usdtry_rate if mkt == "bist" else None,
                                    }
                                )

                                for em in (main_bucket if one_pos_per_inst else []):
                                    if em is winner:
                                        continue
                                    _record_main_decision(
                                        led=led,
                                        pvid=pvid,
                                        meta=meta,
                                        pair_name=pair_name,
                                        em=em,
                                        final_action="skipped",
                                        skip_reason="arm_conflict",
                                        veto_reason="same_bar_merged",
                                        entry_info=None,
                                        usdtry_rate=usdtry_rate,
                                    )

                                # Ana 5 giriş bildirimi
                                dts = winner["decision_ts"]
                                groups = group_multi_strategy_signals(main_bucket) if merge_same_bar else []
                                grp = groups[0] if groups else None
                                ts_r21 = build_r21_timestamps(
                                    bar_close_ts=dts,
                                    timeframe=ltf_tf,
                                    notification_sent_ts=now,
                                    virtual_entry_ts=entry_ts,
                                )
                                stop_dist_w = abs(float(winner["entry_price"]) - float(winner["initial_stop"]))
                                s_ids_full = list(grp.strategy_ids) if grp else [winner["strategy_id"]]
                                sig_ids_all = list(grp.signal_ids) if grp else [winner["signal_id"]]
                                gid_str = grp.group_id if grp else winner["signal_id"]
                                rel_str = grp.relation if grp else "SINGLE"
                                dry_payload = format_dry_run_telegram(
                                    stage=NotificationStage.ENTRY_READY,
                                    instrument_id=meta.instrument_id,
                                    strategy_id=",".join(s_ids_full),
                                    strategy_version="2.1.0",
                                    timeframe=ltf_tf,
                                    direction=winner["direction"],
                                    signal_close=float(winner["entry_price"]),
                                    initial_stop=float(winner["initial_stop"]),
                                    entry_zone=(
                                        float(winner["entry_price"]) - 0.15 * stop_dist_w,
                                        float(winner["entry_price"]) + 0.25 * stop_dist_w,
                                    ),
                                    exit_policy=winner["exit_policy"],
                                    timestamps=ts_r21,
                                    reason=f"merged_{len(main_bucket)}_signals:{rel_str}",
                                    group_id=gid_str,
                                )
                                main_entry_notifs.append(
                                    {
                                        "schema": "main_notification/1",
                                        "group_id": gid_str,
                                        "instrument_id": meta.instrument_id,
                                        "market": mkt,
                                        "decision_ts": _fmt_iso(dts),
                                        "relation": rel_str,
                                        "strategy_ids": s_ids_full,
                                        "short_strategy_ids": [_short_sid(x) for x in s_ids_full],
                                        "signal_ids": sig_ids_all,
                                        "selected_signal_id": winner["signal_id"],
                                        "selected_strategy_id": winner["short_strategy_id"],
                                        "merged_count": len(main_bucket),
                                        "ml1_skor": winner["ml1_skor"],
                                        "payload": dry_payload,
                                    }
                                )
                _upsert_virtual_rows(shadow_con, "shadow_trades", new_shadow_rows, now_iso)
                _upsert_virtual_rows(hidden_con, "hidden_archive_trades", new_hidden_rows, now_iso)

            counts["shadow_open_total"] = int(
                shadow_con.execute("SELECT COUNT(*) FROM shadow_trades WHERE status = 'open'").fetchone()[0]
            )
            counts["hidden_open_total"] = int(
                hidden_con.execute("SELECT COUNT(*) FROM hidden_archive_trades WHERE status = 'open'").fetchone()[0]
            )
            shadow_con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            hidden_con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            shadow_con.close()
            hidden_con.close()

        counts["main_open_total"] = len(led.list_open_trades())
    finally:
        led.close()

    # -----------------------------------------------------------------------
    # ADIM C: Bildirimler (yalnız Ana 5), olcum/ozet.json ve status.json
    # -----------------------------------------------------------------------
    emitted_entries = _append_notifications_dedup(notif_path, main_entry_notifs)
    emitted_closes = _append_notifications_dedup(notif_path, main_close_notifs)

    _rebuild_shadow_ozet_json(
        shadow_db_path=shadow_db_path,
        shadow_strategies=shadow_strategies,
        out_path=learner_dir / "olcum" / "ozet.json",
        has_ml1_model=has_ml1_model,
        now_utc=now,
    )

    summary = {
        "schema": "live_paper_tracker/1",
        "updated_at_utc": now_iso,
        "live_execution_disabled": True,
        "markets": sorted(target_markets),
        **counts,
        "emitted_entry_notifications": emitted_entries,
        "emitted_close_notifications": emitted_closes,
    }
    _update_status_file(
        learner_dir / "status.json",
        now_utc=now,
        target_markets=target_markets,
        target_open_positions=target_open_positions,
        tracker_summary=summary,
    )
    return summary


def _build_new_virtual_row(em: Mapping[str, Any], *, now_iso: str, usdtry_rate: float | None) -> dict[str, Any]:
    mkt = str(em["market"])
    dts: datetime = em["decision_ts"]
    entry_ts = dts + timedelta(seconds=3)
    return {
        "signal_id": str(em["signal_id"]),
        "instrument_id": str(em["instrument_id"]),
        "market": mkt,
        "quote_currency": str(em["quote_currency"]),
        "strategy_id": str(em["strategy_id"]),
        "short_strategy_id": str(em["short_strategy_id"]),
        "timeframe": str(em["timeframe"]),
        "direction": str(em["direction"]),
        "decision_ts": _fmt_iso(dts),
        "entry_ts": _fmt_iso(entry_ts),
        "entry_price": float(em["entry_price"]),
        "effective_entry_price": float(em["entry_price"]),
        "initial_stop": float(em["initial_stop"]),
        "entry_atr": float(em["entry_atr"]),
        "stop_dist_atr": round(float(em["stop_dist_atr"]), 6),
        "drift_atr": 0.0,
        "status": "open",
        "exit_policy": str(em["exit_policy"]),
        "exit_ts": None,
        "exit_price": None,
        "exit_reason": None,
        "bars_held": 0,
        "risk_pct": float(em["risk_pct"]),
        "risk_amount": round(float(em["risk_amount"]), 4),
        "gross_r": 0.0,
        "cost_drag_r": 0.0,
        "net_r": 0.0,
        "unrealized_r": 0.0,
        "pnl_quote": 0.0,
        "pnl_try": 0.0 if mkt == "bist" else None,
        "net_r_try": None,
        "pnl_usd": 0.0 if (mkt != "bist" or (usdtry_rate and usdtry_rate > 0)) else None,
        "net_r_usd": None,
        "usdtry_rate": usdtry_rate if mkt == "bist" else None,
        "ml1_skor": em["ml1_skor"],
        "features": em["f_r21"],
        "updated_at": now_iso,
    }


def _record_main_decision(
    *,
    led: Any,
    pvid: Any,
    meta: InstrumentMetadata,
    pair_name: str,
    em: Mapping[str, Any],
    final_action: str,
    skip_reason: str | None,
    veto_reason: str | None,
    entry_info: Mapping[str, Any] | None,
    usdtry_rate: float | None,
) -> int | None:
    mkt = str(em["market"])
    feats: dict[str, Any] = {
        "stop_dist_atr": float(em["stop_dist_atr"]) if float(em["stop_dist_atr"]) > 0 else 0.01,
        "atr_4h": float(em["entry_atr"]),
        "atr_1h": float(em["entry_atr"]),
        "strategy_id": str(em["strategy_id"]),
        "exit_policy": str(em["exit_policy"]),
        "instrument_id": meta.instrument_id,
        "quote_currency": meta.quote_currency.value,
        "drift_atr": 0.0,
    }
    if em["ml1_skor"] is not None:
        feats["ml1_skor"] = round(float(em["ml1_skor"]), 6)
        feats["ml1_esik"] = 0.5
        feats["ml1_neden"] = "suzme"
    else:
        feats["ml1_neden"] = "ogrenme"
    if mkt == "bist":
        feats["bist_currency"] = "TRY"
        feats["usdtry_rate"] = usdtry_rate
    for fid, val in (em.get("f_r21") or {}).items():
        if val is not None:
            feats[fid.lower()] = round(val, 6) if isinstance(val, float) else val

    girildi = final_action == "entered" and entry_info is not None
    ev = L.DecisionEvent(
        bar_close_ts=_snap_15m(em["decision_ts"]),
        trigger_tf=str(em["timeframe"]),
        pair=pair_name,
        side=str(em["direction"]),
        setup=str(em["short_strategy_id"]),
        regime="trend_up" if em["direction"] == "long" else "trend_down",
        atr_ratio=round(float(em["entry_atr"]) / max(float(em["entry_price"]), EPS), 6),
        rh=None,
        rl=None,
        rh_touches=0,
        rl_touches=0,
        features=_sanitize_json(feats),
        planned_entry=float(em["entry_price"]),
        planned_stop=float(em["initial_stop"]),
        planned_target=None,
        param_version_id=pvid,
        veto_status="not_evaluated",
        veto_reason=veto_reason,
        risk_allowed=True if girildi else None,
        risk_reason="ok" if girildi else None,
        size_qty=float(entry_info["qty"]) if girildi else None,
        size_notional=float(entry_info["notional"]) if girildi else None,
        size_margin=float(entry_info["margin"]) if girildi else None,
        size_risk_amount=float(entry_info["risk_amount"]) if girildi else None,
        leverage=int(entry_info["leverage"]) if girildi else None,
        final_action=final_action,
        skip_reason=skip_reason,
        ml_score=round(float(em["ml1_skor"]), 6) if em["ml1_skor"] is not None else None,
        arm_id=f"{em['short_strategy_id']}@{em['timeframe']}",
        session_tag="open",
        source="arm",
    )
    try:
        return led.record_decision(ev)
    except L.LedgerConflictError:
        return None
