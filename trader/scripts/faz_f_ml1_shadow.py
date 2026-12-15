#!/usr/bin/env python3
# trader/scripts/faz_f_ml1_shadow.py
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np

from trader_engine.instruments import AssetClass, load_universe_config
from trader_engine.marketdata.adapter import (
    SWING_HOLDOUT_START,
    SQLiteBarMarketDataAdapter,
)
from trader_engine.swing import (
    CANDIDATE_IDS,
    FEATURE_IDS_R21,
    FROZEN_8_SPECS,
    Frozen8StrategyEngine,
    NotificationStage,
    compute_r21_features,
    evaluate_swing_trade_after_costs,
    load_paper_strategy_contract,
    scan_candidate_signals,
)
from trader_engine.swing.indicators import is_finite_num, wilder_atr
from trader_engine.swing.strategies import _apply_short_policy

DEFAULT_UNIVERSE_PATH = Path("trader/config/universe.production.json")
DEFAULT_DB_PATH = Path("trader/var/faz_d_bars.sqlite")
DEFAULT_REPORT_JSON = Path("trader/docs/devir/FAZ_F_ML1_SHADOW_REPORT.json")
DEFAULT_REPORT_MD = Path("trader/docs/devir/FAZ_F_ML1_SHADOW_SUMMARY.md")
DEFAULT_PAPER_STRATEGIES_PATH = Path(__file__).resolve().parents[1] / "config" / "paper_strategies.json"

LEGACY_CAUSAL_STRATEGIES: frozenset[str] = frozenset({"S05A", "S03A"})
FROZEN_ENGINE_STRATEGIES: frozenset[str] = frozenset(FROZEN_8_SPECS.keys()) - LEGACY_CAUSAL_STRATEGIES
CANDIDATE_ID_SET: frozenset[str] = frozenset(CANDIDATE_IDS)
CANDIDATE_SHORT_TO_FULL: dict[str, str] = {cid.split("_", 1)[0]: cid for cid in CANDIDATE_IDS}
CANDIDATE_FULL_TO_SHORT: dict[str, str] = {cid: cid.split("_", 1)[0] for cid in CANDIDATE_IDS}
CANDIDATE_TIMEFRAMES: tuple[str, ...] = ("4h", "1d")

STRATEGY_TIMEFRAMES: dict[str, tuple[str, ...]] = {
    **{sid: tuple(spec.trigger_tfs) for sid, spec in FROZEN_8_SPECS.items()},
    **{cid: CANDIDATE_TIMEFRAMES for cid in CANDIDATE_IDS},
}

HTF_MAP: dict[str, str] = {
    "1h": "4h",
    "4h": "1d",
    "1d": "1w",
}


def short_strategy_id(strategy_id: str) -> str:
    token = str(strategy_id).strip().upper()
    return CANDIDATE_FULL_TO_SHORT.get(token, token)


def canonical_strategy_id(strategy_id: str) -> str:
    token = str(strategy_id).strip().upper()
    if token in FROZEN_8_SPECS:
        return token
    if token in CANDIDATE_SHORT_TO_FULL:
        return CANDIDATE_SHORT_TO_FULL[token]
    if token in CANDIDATE_ID_SET:
        return token
    raise ValueError(f"Desteklenmeyen strateji kimligi: {strategy_id!r}")


def get_strategy_timeframes(strategy_id: str) -> tuple[str, ...]:
    canon = canonical_strategy_id(strategy_id)
    return STRATEGY_TIMEFRAMES.get(canon, ("1d",))


def resolve_strategies(
    raw_strategies: str | Sequence[str],
    *,
    paper_strategies_path: Path | str = DEFAULT_PAPER_STRATEGIES_PATH,
) -> tuple[list[str], str]:
    if isinstance(raw_strategies, str):
        tokens = [t.strip().upper() for t in raw_strategies.split(",") if t.strip()]
    else:
        tokens = [str(t).strip().upper() for t in raw_strategies if str(t).strip()]

    if not tokens:
        raise ValueError("--strategies bos olamaz.")

    group_label = "custom"
    if len(tokens) == 1 and tokens[0] in {"MAIN5", "MAIN_SHADOW", "ALL32"}:
        group_label = tokens[0].lower()

    expanded: list[str] = []
    contract: dict[str, Any] | None = None
    for tok in tokens:
        if tok in {"MAIN5", "MAIN_SHADOW", "ALL32"}:
            if contract is None:
                contract = load_paper_strategy_contract(paper_strategies_path)
            tiers = contract["tiers"]
            main_list = list(tiers["main"]["strategies"])
            shadow_list = list(tiers["shadow"]["strategies"])
            hidden_list = list(tiers["hidden_archive"]["strategies"])
            if tok == "MAIN5":
                expanded.extend(main_list)
            elif tok == "MAIN_SHADOW":
                expanded.extend(main_list + shadow_list)
            else:
                expanded.extend(main_list + shadow_list + hidden_list)
        else:
            expanded.append(tok)

    deduped: list[str] = []
    seen: set[str] = set()
    for raw_id in expanded:
        canon = canonical_strategy_id(raw_id)
        if canon not in seen:
            seen.add(canon)
            deduped.append(canon)

    if group_label == "custom" and deduped == ["S05A", "S03A"]:
        group_label = "default_s05a_s03a"

    return deduped, group_label


@dataclass(frozen=True)
class SimpleBar:
    instrument_id: str
    timeframe: str
    open_ts: datetime
    close_ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    is_complete: bool = True


@dataclass(frozen=True)
class LabeledSample:
    signal_id: str
    instrument_id: str
    strategy_id: str
    timeframe: str
    direction: str
    decision_ts: datetime
    exit_ts: datetime | None
    net_r: float
    y: int
    features: dict[str, float | None]


def _parse_ts(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, (int, float)):
        return datetime.fromtimestamp(float(raw), tz=timezone.utc)
    s = str(raw).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _fmt_ts(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sanitize_json(value: Any) -> Any:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (np.floating, float)):
        v = float(value)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, dict):
        return {str(k): _sanitize_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_json(v) for v in value]
    return value


def _iter_instruments(universe: Any) -> list[Any]:
    instruments = universe.instruments
    if isinstance(instruments, dict):
        return list(instruments.values())
    return list(instruments)


def _normalize_bar(obj: Any, instrument_id: str, timeframe: str) -> SimpleBar | None:
    if isinstance(obj, SimpleBar):
        return obj if obj.close_ts < SWING_HOLDOUT_START else None
    if isinstance(obj, dict):
        open_ts = _parse_ts(obj["open_ts"])
        close_ts = _parse_ts(obj["close_ts"])
        if close_ts >= SWING_HOLDOUT_START:
            return None
        return SimpleBar(
            instrument_id=str(obj.get("instrument_id", instrument_id)),
            timeframe=str(obj.get("timeframe", timeframe)),
            open_ts=open_ts,
            close_ts=close_ts,
            open=float(obj["open"]),
            high=float(obj["high"]),
            low=float(obj["low"]),
            close=float(obj["close"]),
            volume=float(obj.get("volume", 0.0) or 0.0),
        )
    open_ts = _parse_ts(getattr(obj, "open_ts"))
    close_ts = _parse_ts(getattr(obj, "close_ts"))
    if close_ts >= SWING_HOLDOUT_START:
        return None
    return SimpleBar(
        instrument_id=str(getattr(obj, "instrument_id", instrument_id)),
        timeframe=str(getattr(obj, "timeframe", timeframe)),
        open_ts=open_ts,
        close_ts=close_ts,
        open=float(getattr(obj, "open")),
        high=float(getattr(obj, "high")),
        low=float(getattr(obj, "low")),
        close=float(getattr(obj, "close")),
        volume=float(getattr(obj, "volume", 0.0) or 0.0),
    )


def load_bars_safe(
    db: SQLiteBarMarketDataAdapter,
    db_path: Path,
    instrument_id: str,
    timeframe: str,
) -> list[SimpleBar]:
    raw_bars: list[Any] | None = None
    try:
        raw_bars = list(
            db.read_history(
                instrument_id,
                timeframe,
                datetime(2024, 1, 1, tzinfo=timezone.utc),
                SWING_HOLDOUT_START - timedelta(seconds=1),
            )
        )
    except Exception:
        raw_bars = _query_sqlite_bars_fallback(db_path, instrument_id, timeframe)

    deduped: dict[datetime, SimpleBar] = {}
    for b in raw_bars:
        sb = _normalize_bar(b, instrument_id, timeframe)
        if sb is not None and sb.close_ts < SWING_HOLDOUT_START:
            deduped[sb.close_ts] = sb
    return [deduped[k] for k in sorted(deduped.keys())]


def _query_sqlite_bars_fallback(
    db_path: Path,
    instrument_id: str,
    timeframe: str,
) -> list[dict[str, Any]]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        tables = [
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        ]
        target_table = None
        for t in ("market_bars", "bars", "ohlcv_bars"):
            if t in tables:
                target_table = t
                break
        if target_table is None:
            for t in tables:
                cols = {r[1] for r in conn.execute(f"PRAGMA table_info({t})").fetchall()}
                if {"instrument_id", "timeframe", "open_ts", "close_ts", "close"}.issubset(cols):
                    target_table = t
                    break
        if target_table is None:
            return []

        cutoff_iso = _fmt_ts(SWING_HOLDOUT_START)
        rows = conn.execute(
            f"""
            SELECT instrument_id, timeframe, open_ts, close_ts, open, high, low, close, volume
            FROM {target_table}
            WHERE instrument_id = ? AND timeframe = ? AND close_ts < ?
            ORDER BY close_ts ASC
            """,
            (instrument_id, timeframe, cutoff_iso),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _atr(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, period: int = 14) -> float:
    if len(closes) < period + 1:
        return float(np.mean(highs[-period:] - lows[-period:])) if len(highs) else 0.0
    prev_c = closes[-(period + 1) : -1]
    h = highs[-period:]
    l = lows[-period:]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    return float(np.mean(tr))


def detect_causal_signals(
    bars: list[SimpleBar],
    *,
    strategy_id: str,
    timeframe: str,
) -> list[dict[str, Any]]:
    n = len(bars)
    min_warmup = 60 if strategy_id == "S05A" else 50
    if n < min_warmup + 5:
        return []

    highs = np.array([b.high for b in bars], dtype=np.float64)
    lows = np.array([b.low for b in bars], dtype=np.float64)
    closes = np.array([b.close for b in bars], dtype=np.float64)

    signals: list[dict[str, Any]] = []
    cooldown_until = -1

    for i in range(min_warmup, n - 2):
        if i <= cooldown_until:
            continue
        bar = bars[i]
        if bar.close_ts >= SWING_HOLDOUT_START:
            break

        c_now = closes[i]
        atr14 = _atr(highs[: i + 1], lows[: i + 1], closes[: i + 1], 14)
        if atr14 <= 0.0 or not math.isfinite(atr14):
            continue

        sma20 = float(np.mean(closes[i - 19 : i + 1]))
        sma50 = float(np.mean(closes[i - 49 : i + 1]))

        direction: str | None = None
        breakout_level: float | None = None
        initial_stop: float | None = None

        if strategy_id == "S05A":
            donchian_hi = float(np.max(highs[i - 20 : i]))
            donchian_lo = float(np.min(lows[i - 20 : i]))
            if c_now > donchian_hi and sma20 > sma50:
                direction = "long"
                breakout_level = donchian_hi
                initial_stop = min(float(np.min(lows[i - 9 : i + 1])), c_now - 2.0 * atr14)
            elif c_now < donchian_lo and sma20 < sma50:
                direction = "short"
                breakout_level = donchian_lo
                initial_stop = max(float(np.max(highs[i - 9 : i + 1])), c_now + 2.0 * atr14)
        elif strategy_id == "S03A":
            prev_hi = float(np.max(highs[i - 10 : i]))
            prev_lo = float(np.min(lows[i - 10 : i]))
            recent_pullback_long = float(np.min(lows[i - 5 : i])) <= sma20 * 1.01
            recent_pullback_short = float(np.max(highs[i - 5 : i])) >= sma20 * 0.99
            if sma20 > sma50 and recent_pullback_long and c_now > prev_hi:
                direction = "long"
                breakout_level = prev_hi
                initial_stop = min(float(np.min(lows[i - 5 : i + 1])), c_now - 1.75 * atr14)
            elif sma20 < sma50 and recent_pullback_short and c_now < prev_lo:
                direction = "short"
                breakout_level = prev_lo
                initial_stop = max(float(np.max(highs[i - 5 : i + 1])), c_now + 1.75 * atr14)

        if direction is None or breakout_level is None or initial_stop is None:
            continue
        if direction == "long" and initial_stop >= c_now:
            continue
        if direction == "short" and initial_stop <= c_now:
            continue

        signal_id = f"{strategy_id}|{bar.instrument_id}|{timeframe}|{_fmt_ts(bar.close_ts)}|{direction}"
        signals.append(
            {
                "signal_id": signal_id,
                "bar_index": i,
                "instrument_id": bar.instrument_id,
                "strategy_id": strategy_id,
                "timeframe": timeframe,
                "direction": direction,
                "decision_ts": bar.close_ts,
                "entry_price": c_now,
                "initial_stop": float(initial_stop),
                "breakout_level": float(breakout_level),
                "entry_atr": float(atr14),
            }
        )
        cooldown_until = i + 3

    return signals


class _PrefixSeq:
    """O(1) sifir-kopya onek gorunumu; Frozen8 cekirdegini bozmadan O(N) tarama saglar."""

    __slots__ = ("_data", "_n")

    def __init__(self, data: Sequence[Any], n: int) -> None:
        self._data = data
        self._n = n

    def __len__(self) -> int:
        return self._n

    def __getitem__(self, idx: Any) -> Any:
        if isinstance(idx, slice):
            start, stop, step = idx.indices(self._n)
            return self._data[start:stop:step]
        if idx < 0:
            idx += self._n
        if idx < 0 or idx >= self._n:
            raise IndexError(idx)
        return self._data[idx]


class _CachedFrozen8Engine(Frozen8StrategyEngine):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._series_cache: dict[tuple[str, str, str, tuple[Any, ...]], Any] = {}

    def _get_series(self, iid: str, tf: str, bars: Any, name: str, params: tuple[Any, ...], fn: Any) -> Any:
        key = (iid, tf, name, params)
        if key not in self._series_cache:
            self._series_cache[key] = fn()
        return self._series_cache[key]

    def prewarm_series(
        self,
        strategy_id: str,
        *,
        meta: Any,
        tf: str,
        full_ltf: list[SimpleBar],
        ltf_ohlcv: tuple[list[float], list[float], list[float], list[float], list[float]],
        full_htf: list[SimpleBar],
        htf_ohlcv: tuple[list[float], list[float], list[float], list[float], list[float]],
    ) -> None:
        spec = FROZEN_8_SPECS[strategy_id]
        if len(full_ltf) < spec.ltf_min_bars or (spec.htf_min_bars > 0 and len(full_htf) < spec.htf_min_bars):
            return
        self.eval_at(
            strategy_id,
            meta=meta,
            tf=tf,
            full_ltf=full_ltf,
            ltf_ohlcv=ltf_ohlcv,
            full_htf=full_htf,
            htf_ohlcv=htf_ohlcv,
            t=len(full_ltf) - 1,
            ht=len(full_htf) - 1,
            decision_ts=full_ltf[-1].close_ts,
        )
        self.retest_fsms.clear()
        self.darvas_fsms.clear()

    def eval_at(
        self,
        strategy_id: str,
        *,
        meta: Any,
        tf: str,
        full_ltf: list[SimpleBar],
        ltf_ohlcv: tuple[list[float], list[float], list[float], list[float], list[float]],
        full_htf: list[SimpleBar],
        htf_ohlcv: tuple[list[float], list[float], list[float], list[float], list[float]],
        t: int,
        ht: int,
        decision_ts: datetime,
    ) -> Any:
        spec = FROZEN_8_SPECS[strategy_id]
        htf = spec.htf_map[tf]
        if t + 1 < spec.ltf_min_bars or (spec.htf_min_bars > 0 and ht + 1 < spec.htf_min_bars):
            return None
        iid = meta.instrument_id
        tick = float(getattr(meta, "tick_size", 0.01) or 0.01)
        lo, lh, ll, lc, lv = [_PrefixSeq(x, t + 1) for x in ltf_ohlcv]
        ho, hh, hl, hc, hv = [_PrefixSeq(x, ht + 1) for x in htf_ohlcv]
        ltf = _PrefixSeq(full_ltf, t + 1)
        htf_c = _PrefixSeq(full_htf, ht + 1)
        atr14 = self._get_series(iid, tf, ltf, "atr", (14,), lambda: wilder_atr(lh, ll, lc, 14))
        atr_t = atr14[t]
        if not is_finite_num(atr_t) or atr_t <= 0 or not is_finite_num(lc[t]):
            return None
        if strategy_id == "S01A":
            out = self._eval_s01a(iid, tf, htf, ltf, htf_c, lo, lh, ll, lc, hc, atr_t, decision_ts, tick)
        elif strategy_id == "S01B":
            out = self._eval_s01b(iid, tf, htf, ltf, htf_c, lo, lh, ll, lc, hh, hl, hc, atr_t, decision_ts, tick)
        elif strategy_id in ("S02A", "S02B"):
            out = self._eval_s02(strategy_id, iid, tf, htf, ltf, htf_c, lo, lh, ll, lc, lv, hc, atr_t, decision_ts, tick)
        elif strategy_id == "S03A":
            out = self._eval_s03a(iid, tf, htf, ltf, lh, ll, lc, atr_t, decision_ts, tick)
        elif strategy_id == "S03B":
            out = self._eval_s03b(iid, tf, htf, ltf, lh, ll, lc, lv, atr_t, decision_ts, tick)
        elif strategy_id == "S04A":
            out = self._eval_s04a(iid, tf, htf, ltf, htf_c, lc, hc, atr_t, decision_ts, tick)
        elif strategy_id == "S05A":
            out = self._eval_s05a(iid, tf, htf, ltf, htf_c, lh, ll, lc, hc, atr_t, decision_ts, tick)
        else:
            raise ValueError(f"Unknown strategy: {strategy_id}")
        return _apply_short_policy(meta, out, has_open_long=False)


def _ensure_strategy_meta(meta: Any) -> Any:
    if hasattr(meta, "tick_size") and hasattr(meta, "shortable") and hasattr(meta, "asset_class"):
        return meta
    return SimpleNamespace(
        instrument_id=meta.instrument_id,
        tick_size=float(getattr(meta, "tick_size", 0.01) or 0.01),
        shortable=bool(getattr(meta, "shortable", True)),
        asset_class=getattr(meta, "asset_class", AssetClass.CRYPTO),
    )


def _bars_to_ohlcv(bars: Sequence[SimpleBar]) -> tuple[list[float], list[float], list[float], list[float], list[float]]:
    return (
        [b.open for b in bars],
        [b.high for b in bars],
        [b.low for b in bars],
        [b.close for b in bars],
        [b.volume for b in bars],
    )


def _scan_frozen_strategy_signals(
    bars: list[SimpleBar],
    htf_bars: list[SimpleBar],
    *,
    meta: Any,
    strategy_id: str,
    timeframe: str,
) -> list[dict[str, Any]]:
    spec = FROZEN_8_SPECS[strategy_id]
    if timeframe not in spec.trigger_tfs:
        return []
    if len(bars) < spec.ltf_min_bars or (spec.htf_min_bars > 0 and len(htf_bars) < spec.htf_min_bars):
        return []

    safe_meta = _ensure_strategy_meta(meta)
    ltf_ohlcv = _bars_to_ohlcv(bars)
    htf_ohlcv = _bars_to_ohlcv(htf_bars)
    htf_cts = [b.close_ts for b in htf_bars]
    atr14_seq = wilder_atr(ltf_ohlcv[1], ltf_ohlcv[2], ltf_ohlcv[3], 14)

    engine = _CachedFrozen8Engine()
    engine.prewarm_series(
        strategy_id,
        meta=safe_meta,
        tf=timeframe,
        full_ltf=bars,
        ltf_ohlcv=ltf_ohlcv,
        full_htf=htf_bars,
        htf_ohlcv=htf_ohlcv,
    )

    signals: list[dict[str, Any]] = []
    next_allowed_idx = spec.ltf_min_bars - 1
    for t in range(spec.ltf_min_bars - 1, len(bars) - 1):
        bar = bars[t]
        if bar.close_ts >= SWING_HOLDOUT_START:
            break
        hi = bisect_right(htf_cts, bar.close_ts)
        ht = hi - 1
        if ht < 0 or (spec.htf_min_bars > 0 and hi < spec.htf_min_bars):
            continue

        out = engine.eval_at(
            strategy_id,
            meta=safe_meta,
            tf=timeframe,
            full_ltf=bars,
            ltf_ohlcv=ltf_ohlcv,
            full_htf=htf_bars,
            htf_ohlcv=htf_ohlcv,
            t=t,
            ht=ht,
            decision_ts=bar.close_ts,
        )
        if out is None or out.stage != NotificationStage.ENTRY_READY:
            continue
        if t < next_allowed_idx:
            continue
        atr_val = out.atr14 if (out.atr14 is not None and is_finite_num(out.atr14)) else atr14_seq[t]
        if (
            out.direction is None
            or out.signal_close is None
            or out.initial_stop is None
            or not is_finite_num(atr_val)
            or float(atr_val) <= 0.0
        ):
            continue

        next_allowed_idx = t + max(1, spec.cooldown_bars)
        signals.append(
            {
                "signal_id": f"{strategy_id}|{safe_meta.instrument_id}|{timeframe}|{_fmt_ts(bar.close_ts)}|{out.direction}",
                "bar_index": t,
                "instrument_id": safe_meta.instrument_id,
                "strategy_id": strategy_id,
                "timeframe": timeframe,
                "direction": out.direction,
                "decision_ts": bar.close_ts,
                "entry_price": float(out.signal_close),
                "initial_stop": float(out.initial_stop),
                "breakout_level": float(out.breakout_level) if out.breakout_level is not None else None,
                "retest_bars_waited": out.retest_bars_waited,
                "entry_atr": float(atr_val),
            }
        )
    return signals


def evaluate_trade_outcome(
    sig: dict[str, Any],
    future_bars: list[SimpleBar],
    *,
    estimated_cost_bps: float,
    exit_policy: str = "EX-B",
) -> tuple[bool, float, datetime | None]:
    if not future_bars:
        return False, 0.0, None

    direction = sig.get("direction", "long")
    res = evaluate_swing_trade_after_costs(
        signal_id=sig["signal_id"],
        instrument_id=sig["instrument_id"],
        strategy_id=sig["strategy_id"],
        timeframe=sig["timeframe"],
        exit_policy=exit_policy,  # type: ignore[arg-type]
        direction=direction,
        entry_price=sig["entry_price"],
        initial_stop=sig["initial_stop"],
        entry_atr=sig["entry_atr"],
        future_bars=future_bars,
        allow_holdout=False,
    )
    closed = bool(res.closed)
    net_r = float(res.net_r)
    bars_held = int(res.bars_held)
    exit_ts = future_bars[min(bars_held - 1, len(future_bars) - 1)].close_ts if (closed and bars_held > 0) else None
    if exit_ts is not None and exit_ts >= SWING_HOLDOUT_START:
        return False, 0.0, None
    return closed, net_r, exit_ts


def _htf_slice(htf_bars: list[SimpleBar], decision_ts: datetime) -> tuple[list[float], list[float], list[float]]:
    causal = [b for b in htf_bars if b.close_ts <= decision_ts]
    return (
        [b.close for b in causal],
        [b.high for b in causal],
        [b.low for b in causal],
    )


def _append_labeled_samples_for_signals(
    *,
    signals: Sequence[dict[str, Any]],
    bars: list[SimpleBar],
    htf_bars: list[SimpleBar],
    strategy_id: str,
    timeframe: str,
    estimated_cost_bps: float,
    feature_ids: list[str],
    samples: list[LabeledSample],
) -> None:
    for sig in signals:
        decision_ts = sig["decision_ts"]
        if decision_ts >= SWING_HOLDOUT_START:
            continue
        idx = int(sig["bar_index"])
        hist = bars[max(0, idx - 299) : idx + 1]
        future = [b for b in bars[idx + 1 : idx + 121] if b.close_ts < SWING_HOLDOUT_START]
        if not future:
            continue

        try:
            closed, net_r, exit_ts = evaluate_trade_outcome(
                sig, future, estimated_cost_bps=estimated_cost_bps
            )
        except Exception:
            continue
        if not closed or not math.isfinite(net_r):
            continue

        direction = sig.get("direction", "long")
        htf_c, htf_h, htf_l = _htf_slice(htf_bars, decision_ts)
        htf_c, htf_h, htf_l = htf_c[-200:], htf_h[-200:], htf_l[-200:]
        fv = compute_r21_features(
            signal_id=sig["signal_id"],
            instrument_id=sig["instrument_id"],
            timeframe=timeframe,
            direction=direction,
            decision_ts=decision_ts,
            opens=[b.open for b in hist],
            highs=[b.high for b in hist],
            lows=[b.low for b in hist],
            closes=[b.close for b in hist],
            volumes=[b.volume for b in hist],
            htf_closes=htf_c,
            htf_highs=htf_h,
            htf_lows=htf_l,
            initial_stop=sig["initial_stop"],
            breakout_level=sig.get("breakout_level"),
            retest_bars_waited=sig.get("retest_bars_waited"),
            estimated_cost_bps=estimated_cost_bps,
        )

        feat_map: dict[str, float | None] = {}
        raw_feats = getattr(fv, "values", getattr(fv, "features", fv))
        for fid in feature_ids:
            val = raw_feats.get(fid) if isinstance(raw_feats, dict) else None
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                feat_map[fid] = None
            else:
                fval = float(val)
                feat_map[fid] = fval if math.isfinite(fval) else None

        samples.append(
            LabeledSample(
                signal_id=sig["signal_id"],
                instrument_id=sig["instrument_id"],
                strategy_id=strategy_id,
                timeframe=timeframe,
                direction=direction,
                decision_ts=decision_ts,
                exit_ts=exit_ts,
                net_r=net_r,
                y=1 if net_r > 0.0 else 0,
                features=feat_map,
            )
        )


def build_labeled_dataset(
    db: SQLiteBarMarketDataAdapter,
    db_path: Path,
    instruments: list[Any],
    *,
    strategies: Sequence[str] | str,
    estimated_cost_bps: float,
) -> list[LabeledSample]:
    resolved_strategies, _ = resolve_strategies(strategies)
    samples: list[LabeledSample] = []
    feature_ids = list(FEATURE_IDS_R21)

    legacy_list = [st for st in resolved_strategies if st in LEGACY_CAUSAL_STRATEGIES]
    frozen_engine_list = [st for st in resolved_strategies if st in FROZEN_ENGINE_STRATEGIES]
    candidate_set = {st for st in resolved_strategies if st in CANDIDATE_ID_SET}

    for meta in instruments:
        needed_tfs: set[str] = set()
        for st in resolved_strategies:
            for tf in get_strategy_timeframes(st):
                needed_tfs.add(tf)
                if tf in HTF_MAP:
                    needed_tfs.add(HTF_MAP[tf])

        bar_cache: dict[str, list[SimpleBar]] = {
            tf: load_bars_safe(db, db_path, meta.instrument_id, tf) for tf in needed_tfs
        }

        for st in legacy_list:
            for tf in get_strategy_timeframes(st):
                bars = bar_cache.get(tf) or []
                if not bars:
                    continue
                htf_bars = bar_cache.get(HTF_MAP.get(tf, ""), [])
                signals = detect_causal_signals(bars, strategy_id=st, timeframe=tf)
                _append_labeled_samples_for_signals(
                    signals=signals,
                    bars=bars,
                    htf_bars=htf_bars,
                    strategy_id=st,
                    timeframe=tf,
                    estimated_cost_bps=estimated_cost_bps,
                    feature_ids=feature_ids,
                    samples=samples,
                )

        for st in frozen_engine_list:
            for tf in get_strategy_timeframes(st):
                bars = bar_cache.get(tf) or []
                htf_bars = bar_cache.get(HTF_MAP.get(tf, ""), [])
                if not bars or not htf_bars:
                    continue
                signals = _scan_frozen_strategy_signals(
                    bars,
                    htf_bars,
                    meta=meta,
                    strategy_id=st,
                    timeframe=tf,
                )
                _append_labeled_samples_for_signals(
                    signals=signals,
                    bars=bars,
                    htf_bars=htf_bars,
                    strategy_id=st,
                    timeframe=tf,
                    estimated_cost_bps=estimated_cost_bps,
                    feature_ids=feature_ids,
                    samples=samples,
                )

        if candidate_set:
            for tf in CANDIDATE_TIMEFRAMES:
                bars = bar_cache.get(tf) or []
                htf_bars = bar_cache.get(HTF_MAP.get(tf, ""), [])
                if not bars or not htf_bars:
                    continue
                all_cand_signals = scan_candidate_signals(
                    bars,  # type: ignore[arg-type]
                    htf_bars,  # type: ignore[arg-type]
                    instrument_id=meta.instrument_id,
                    timeframe=tf,
                )
                for sig in all_cand_signals:
                    st = str(sig.get("strategy_id", ""))
                    if st not in candidate_set:
                        continue
                    _append_labeled_samples_for_signals(
                        signals=[sig],
                        bars=bars,
                        htf_bars=htf_bars,
                        strategy_id=st,
                        timeframe=tf,
                        estimated_cost_bps=estimated_cost_bps,
                        feature_ids=feature_ids,
                        samples=samples,
                    )

    samples.sort(key=lambda s: (s.decision_ts, s.signal_id))
    return samples


def _build_raw_matrix(samples: list[LabeledSample], feature_ids: list[str]) -> np.ndarray:
    mat = np.full((len(samples), len(feature_ids)), np.nan, dtype=np.float64)
    for r, s in enumerate(samples):
        for c, fid in enumerate(feature_ids):
            val = s.features.get(fid)
            if val is not None and math.isfinite(val):
                mat[r, c] = float(val)
    return mat


def preprocess_fold(
    train_samples: list[LabeledSample],
    test_samples: list[LabeledSample],
    feature_ids: list[str],
    *,
    max_missing_ratio: float = 0.50,
) -> tuple[np.ndarray, np.ndarray, list[str], list[str]]:
    raw_tr = _build_raw_matrix(train_samples, feature_ids)
    raw_te = _build_raw_matrix(test_samples, feature_ids)

    missing_tr = np.isnan(raw_tr)
    missing_te = np.isnan(raw_te)
    missing_rates = np.mean(missing_tr, axis=0)

    kept_idx: list[int] = []
    dropped_names: list[str] = []
    for idx, fid in enumerate(feature_ids):
        if missing_rates[idx] > max_missing_ratio or np.all(missing_tr[:, idx]):
            dropped_names.append(fid)
        else:
            kept_idx.append(idx)

    if not kept_idx:
        return (
            np.zeros((len(train_samples), 0), dtype=np.float64),
            np.zeros((len(test_samples), 0), dtype=np.float64),
            [],
            dropped_names,
        )

    tr_cols: list[np.ndarray] = []
    te_cols: list[np.ndarray] = []
    col_names: list[str] = []

    for idx in kept_idx:
        fid = feature_ids[idx]
        col_tr = raw_tr[:, idx].copy()
        col_te = raw_te[:, idx].copy()
        miss_tr = missing_tr[:, idx]
        miss_te = missing_te[:, idx]

        med = float(np.nanmedian(col_tr))
        col_tr[miss_tr] = med
        col_te[miss_te] = med

        mean = float(np.mean(col_tr))
        std = float(np.std(col_tr))
        scale = std if std > 1e-12 else 1.0

        tr_cols.append((col_tr - mean) / scale)
        te_cols.append((col_te - mean) / scale)
        col_names.append(fid)

        if np.any(miss_tr):
            tr_cols.append(miss_tr.astype(np.float64))
            te_cols.append(miss_te.astype(np.float64))
            col_names.append(f"{fid}__is_missing")

    return np.column_stack(tr_cols), np.column_stack(te_cols), col_names, dropped_names


def _sigmoid(z: np.ndarray) -> np.ndarray:
    z_clip = np.clip(z, -35.0, 35.0)
    return 1.0 / (1.0 + np.exp(-z_clip))


def fit_l2_logistic_regression(
    X: np.ndarray,
    y: np.ndarray,
    *,
    l2_reg: float = 1.0,
    max_iter: int = 50,
    tol: float = 1e-6,
) -> np.ndarray:
    n, d = X.shape
    X_aug = np.hstack([np.ones((n, 1), dtype=np.float64), X])
    w = np.zeros(d + 1, dtype=np.float64)

    y_mean = float(np.clip(np.mean(y), 1e-4, 1.0 - 1e-4))
    w[0] = math.log(y_mean / (1.0 - y_mean))
    if d == 0 or np.all(y == y[0]):
        return w

    reg_diag = np.full(d + 1, l2_reg, dtype=np.float64)
    reg_diag[0] = 0.0

    for _ in range(max_iter):
        p = _sigmoid(X_aug @ w)
        grad = (X_aug.T @ (p - y)) + reg_diag * w
        weights = np.clip(p * (1.0 - p), 1e-8, 0.25)
        H = (X_aug.T * weights) @ X_aug + np.diag(reg_diag + 1e-6)
        try:
            step = np.linalg.solve(H, grad)
        except np.linalg.LinAlgError:
            step = grad / max(float(n), 1.0)
        w_new = w - step
        if float(np.max(np.abs(step))) < tol:
            w = w_new
            break
        w = w_new

    return w


def predict_proba(X: np.ndarray, w: np.ndarray) -> np.ndarray:
    X_aug = np.hstack([np.ones((X.shape[0], 1), dtype=np.float64), X])
    return _sigmoid(X_aug @ w)


def compute_roc_auc(y_true: np.ndarray, y_score: np.ndarray) -> float | None:
    pos = y_true == 1
    neg = y_true == 0
    n_pos = int(np.sum(pos))
    n_neg = int(np.sum(neg))
    if n_pos == 0 or n_neg == 0:
        return None
    order = np.argsort(y_score, kind="mergesort")
    ranks = np.empty_like(order, dtype=np.float64)
    sorted_scores = y_score[order]
    i = 0
    while i < len(sorted_scores):
        j = i
        while j + 1 < len(sorted_scores) and sorted_scores[j + 1] == sorted_scores[i]:
            j += 1
        avg_rank = 0.5 * (i + j) + 1.0
        ranks[order[i : j + 1]] = avg_rank
        i = j + 1
    sum_pos_ranks = float(np.sum(ranks[pos]))
    return (sum_pos_ranks - n_pos * (n_pos + 1) / 2.0) / float(n_pos * n_neg)


def compute_slice_metrics(net_rs: list[float]) -> dict[str, Any]:
    n = len(net_rs)
    if n == 0:
        return {
            "n": 0,
            "avg_net_r": None,
            "net_r_sum": 0.0,
            "win_rate": None,
            "profit_factor": None,
        }
    arr = np.array(net_rs, dtype=np.float64)
    gross_pos = float(np.sum(arr[arr > 0.0]))
    gross_neg = float(np.abs(np.sum(arr[arr < 0.0])))
    pf: float | None
    if gross_neg > 0.0:
        pf = gross_pos / gross_neg
    elif gross_pos > 0.0:
        pf = None
    else:
        pf = 0.0
    return {
        "n": n,
        "avg_net_r": float(np.mean(arr)),
        "net_r_sum": float(np.sum(arr)),
        "win_rate": float(np.mean(arr > 0.0)),
        "profit_factor": pf,
    }


def evaluate_shadow_slices(scored: list[tuple[LabeledSample, float]]) -> dict[str, Any]:
    if not scored:
        empty = compute_slice_metrics([])
        return {
            "baseline_all": empty,
            "top_30_pct": empty,
            "top_50_pct": empty,
            "p_win_ge_050": empty,
            "roc_auc": None,
            "brier_score": None,
        }

    ranked = sorted(
        scored,
        key=lambda item: (-item[1], item[0].decision_ts, item[0].signal_id),
    )
    n = len(ranked)
    k30 = max(1, int(math.ceil(0.30 * n)))
    k50 = max(1, int(math.ceil(0.50 * n)))

    y_true = np.array([s.y for s, _ in scored], dtype=np.int64)
    y_prob = np.array([p for _, p in scored], dtype=np.float64)

    return {
        "baseline_all": compute_slice_metrics([s.net_r for s, _ in scored]),
        "top_30_pct": compute_slice_metrics([s.net_r for s, _ in ranked[:k30]]),
        "top_50_pct": compute_slice_metrics([s.net_r for s, _ in ranked[:k50]]),
        "p_win_ge_050": compute_slice_metrics([s.net_r for s, p in scored if p >= 0.50]),
        "roc_auc": compute_roc_auc(y_true, y_prob),
        "brier_score": float(np.mean((y_prob - y_true) ** 2)),
    }


def run_walk_forward(
    samples: list[LabeledSample],
    *,
    n_folds: int = 4,
    init_train_frac: float = 0.40,
    purge_days: int = 5,
    l2_reg: float = 1.0,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    n = len(samples)
    if n < max(20, n_folds * 4):
        return [], evaluate_shadow_slices([])

    feature_ids = list(FEATURE_IDS_R21)
    init_end = max(10, int(round(n * init_train_frac)))
    rem = n - init_end
    if rem < n_folds:
        return [], evaluate_shadow_slices([])

    fold_reports: list[dict[str, Any]] = []
    pooled_oos: list[tuple[LabeledSample, float]] = []

    for fold_idx in range(n_folds):
        t_start = init_end + (fold_idx * rem) // n_folds
        t_end = init_end + ((fold_idx + 1) * rem) // n_folds
        test_samples = samples[t_start:t_end]
        if not test_samples:
            continue

        test_min_ts = test_samples[0].decision_ts
        purge_cutoff = test_min_ts - timedelta(days=purge_days)
        train_samples = [
            s
            for s in samples[:t_start]
            if s.decision_ts < purge_cutoff and (s.exit_ts is None or s.exit_ts < test_min_ts)
        ]
        purged_count = t_start - len(train_samples)

        if len(train_samples) < 5:
            fold_reports.append(
                {
                    "fold": fold_idx + 1,
                    "skipped": True,
                    "reason": "insufficient_train_samples_after_purge",
                    "n_train": len(train_samples),
                    "n_purged": purged_count,
                    "n_test": len(test_samples),
                }
            )
            continue

        X_tr, X_te, col_names, dropped_cols = preprocess_fold(
            train_samples, test_samples, feature_ids, max_missing_ratio=0.50
        )
        y_tr = np.array([s.y for s in train_samples], dtype=np.float64)
        w = fit_l2_logistic_regression(X_tr, y_tr, l2_reg=l2_reg)
        probs = predict_proba(X_te, w)

        fold_scored = [(s, float(p)) for s, p in zip(test_samples, probs)]
        pooled_oos.extend(fold_scored)
        metrics = evaluate_shadow_slices(fold_scored)

        coef_pairs = [
            {"feature": name, "weight": float(val)}
            for name, val in zip(col_names, w[1:])
        ]
        coef_pairs.sort(key=lambda d: abs(d["weight"]), reverse=True)

        fold_reports.append(
            {
                "fold": fold_idx + 1,
                "skipped": False,
                "train_start_utc": _fmt_ts(train_samples[0].decision_ts),
                "train_end_utc": _fmt_ts(train_samples[-1].decision_ts),
                "purge_cutoff_utc": _fmt_ts(purge_cutoff),
                "test_start_utc": _fmt_ts(test_samples[0].decision_ts),
                "test_end_utc": _fmt_ts(test_samples[-1].decision_ts),
                "n_train": len(train_samples),
                "n_purged": purged_count,
                "n_test": len(test_samples),
                "train_win_rate": float(np.mean(y_tr)),
                "dropped_high_missing_features": dropped_cols,
                "active_feature_count": len(col_names),
                "intercept": float(w[0]),
                "top_weights": coef_pairs[:10],
                "metrics": metrics,
            }
        )

    pooled_metrics = evaluate_shadow_slices(pooled_oos)
    return fold_reports, pooled_metrics


def _to_finite_float(val: Any) -> float | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    fval = float(val)
    return fval if math.isfinite(fval) else None


def fit_and_build_model_artifact(
    samples: list[LabeledSample],
    *,
    feature_ids: Sequence[str] | None = None,
    l2_reg: float = 1.0,
    max_missing_ratio: float = 0.50,
    strategies: Sequence[str] | None = None,
    strategy_group: str | None = None,
    estimated_cost_bps: float | None = None,
) -> dict[str, Any]:
    fids = list(feature_ids) if feature_ids else list(FEATURE_IDS_R21)
    strat_list = list(strategies or [])
    base_meta: dict[str, Any] = {
        "schema": "ml1_l2_logistic/1",
        "created_at_utc": _fmt_ts(datetime.now(timezone.utc)),
        "holdout_lock_cutoff_utc": _fmt_ts(SWING_HOLDOUT_START),
        "strategy_group": strategy_group or "custom",
        "strategies": strat_list,
        "strategies_short": [short_strategy_id(s) for s in strat_list],
        "l2_reg": float(l2_reg),
        "max_missing_ratio": float(max_missing_ratio),
        "estimated_cost_bps": float(estimated_cost_bps) if estimated_cost_bps is not None else None,
        "feature_ids_input": fids,
        "n_samples": len(samples),
    }

    if len(samples) < 2:
        return _sanitize_json(
            {
                **base_meta,
                "trained": False,
                "reason": "insufficient_samples",
                "positive_rate": None,
                "intercept": 0.0,
                "dropped_features": fids,
                "feature_columns": [],
                "weights": [],
                "standardizer": {},
            }
        )

    raw = _build_raw_matrix(samples, fids)
    missing = np.isnan(raw)
    missing_rates = np.mean(missing, axis=0)

    kept_idx: list[int] = []
    dropped_names: list[str] = []
    for idx, fid in enumerate(fids):
        if missing_rates[idx] > max_missing_ratio or np.all(missing[:, idx]):
            dropped_names.append(fid)
        else:
            kept_idx.append(idx)

    cols: list[np.ndarray] = []
    col_names: list[str] = []
    standardizer: dict[str, dict[str, Any]] = {}

    for idx in kept_idx:
        fid = fids[idx]
        col = raw[:, idx].copy()
        miss = missing[:, idx]

        med = float(np.nanmedian(col))
        col[miss] = med

        mean = float(np.mean(col))
        std = float(np.std(col))
        scale = std if std > 1e-12 else 1.0
        has_miss_ind = bool(np.any(miss))

        cols.append((col - mean) / scale)
        col_names.append(fid)
        if has_miss_ind:
            cols.append(miss.astype(np.float64))
            col_names.append(f"{fid}__is_missing")

        standardizer[fid] = {
            "median": med,
            "mean": mean,
            "std": std,
            "scale": scale,
            "has_missing_indicator": has_miss_ind,
        }

    X = np.column_stack(cols) if cols else np.zeros((len(samples), 0), dtype=np.float64)
    y = np.array([s.y for s in samples], dtype=np.float64)
    w = fit_l2_logistic_regression(X, y, l2_reg=l2_reg)

    return _sanitize_json(
        {
            **base_meta,
            "trained": True,
            "positive_rate": float(np.mean(y)),
            "intercept": float(w[0]),
            "dropped_features": dropped_names,
            "feature_columns": col_names,
            "weights": [float(v) for v in w[1:]],
            "standardizer": standardizer,
        }
    )


def save_model_artifact(model_dict: dict[str, Any], path: Path) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(_sanitize_json(model_dict), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return out_path


def score_features_from_model(
    features: Mapping[str, Any] | Any,
    model_dict: Mapping[str, Any] | None,
) -> float | None:
    """Saf Python stdlib (numpy gerektirmez) L2 Lojistik Regresyon skorlayici."""
    if not isinstance(model_dict, Mapping):
        return None
    if model_dict.get("trained") is False:
        return None

    if isinstance(features, Mapping):
        feat_map: Mapping[str, Any] = features
    elif hasattr(features, "values") and isinstance(getattr(features, "values"), Mapping):
        feat_map = getattr(features, "values")
    else:
        return None

    intercept = _to_finite_float(model_dict.get("intercept"))
    feature_columns = model_dict.get("feature_columns")
    weights = model_dict.get("weights")
    standardizer = model_dict.get("standardizer")

    if (
        intercept is None
        or not isinstance(feature_columns, (list, tuple))
        or not isinstance(weights, (list, tuple))
        or len(feature_columns) != len(weights)
        or not isinstance(standardizer, Mapping)
    ):
        return None

    if len(standardizer) > 0:
        present_valid = sum(
            1 for fid in standardizer.keys() if _to_finite_float(feat_map.get(fid)) is not None
        )
        if present_valid == 0:
            return None

    z = intercept
    for col_name, raw_w in zip(feature_columns, weights):
        w_val = _to_finite_float(raw_w)
        if w_val is None or not isinstance(col_name, str):
            return None

        if col_name.endswith("__is_missing"):
            base_fid = col_name[: -len("__is_missing")]
            x_val = 1.0 if _to_finite_float(feat_map.get(base_fid)) is None else 0.0
        else:
            stats = standardizer.get(col_name)
            if not isinstance(stats, Mapping):
                return None
            med = _to_finite_float(stats.get("median"))
            mean = _to_finite_float(stats.get("mean"))
            raw_scale = _to_finite_float(stats.get("scale"))
            if raw_scale is None:
                raw_scale = _to_finite_float(stats.get("std"))
            if med is None or mean is None:
                return None
            scale = raw_scale if (raw_scale is not None and raw_scale > 1e-12) else 1.0
            f_val = _to_finite_float(feat_map.get(col_name))
            used = med if f_val is None else f_val
            x_val = (used - mean) / scale

        z += w_val * x_val

    if not math.isfinite(z):
        return None
    z_clip = max(-35.0, min(35.0, z))
    prob = 1.0 / (1.0 + math.exp(-z_clip))
    return max(0.0, min(1.0, float(prob)))


def _fmt_md_num(v: float | None, digits: int = 3, suffix: str = "") -> str:
    if v is None or not math.isfinite(v):
        return "-"
    return f"{v:.{digits}f}{suffix}"


def _fmt_md_pct(v: float | None) -> str:
    if v is None or not math.isfinite(v):
        return "-"
    return f"{v * 100.0:.1f}%"


def render_summary_markdown(report: dict[str, Any]) -> str:
    scope = report.get("strategy_scope") or {}
    group_name = report.get("strategy_group") or scope.get("group") or "custom"
    short_codes = scope.get("short_codes") or [short_strategy_id(s) for s in report.get("strategies") or []]
    frozen_cnt = len(scope.get("frozen_strategies") or [])
    cand_cnt = len(scope.get("candidate_strategies") or [])
    tfs_covered = ", ".join(scope.get("timeframes_covered") or []) or "-"
    lines: list[str] = [
        "# FAZ F — ML1 Gölge Sıralama Özeti (Walk-Forward, Purged)",
        "",
        f"- **Üretim (UTC):** `{report['generated_at_utc']}`",
        f"- **Holdout Kilidi:** `< {report['holdout_lock_cutoff_utc']}`",
        f"- **Strateji Grubu / Kapsamı:** `{group_name}` (`{len(report['strategies'])}` strateji: çekirdek=`{frozen_cnt}`, aday=`{cand_cnt}`, TF=`{tfs_covered}`)",
        f"- **Stratejiler (Kısa Kodlar):** `{', '.join(short_codes)}`",
        f"- **Stratejiler (Kanonik):** `{', '.join(report['strategies'])}`",
        f"- **Toplam Kapalı Örnek:** `{report['total_samples']}` (Purge Gap: `{report['purge_days']}` gün, L2: `{report['l2_reg']}`)",
    ]
    if report.get("saved_model_path"):
        lines.append(f"- **Kaydedilen Model:** `{report['saved_model_path']}`")
    lines.extend(
        [
            "",
            "## Birleşik Out-of-Sample (Pooled OOS) Karşılaştırma",
            "",
            "| Dilim | N | Avg Net R | Net R Toplam | Win Rate | PF |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )

    pooled = report.get("pooled_oos_metrics") or {}
    for key, label in (
        ("baseline_all", "Baseline (Tümü)"),
        ("top_30_pct", "ML1 Top %30"),
        ("top_50_pct", "ML1 Top %50"),
        ("p_win_ge_050", "ML1 p_win >= 0.50"),
    ):
        m = pooled.get(key) or {}
        lines.append(
            f"| {label} | {m.get('n', 0)} | {_fmt_md_num(m.get('avg_net_r'), 4, 'R')} | "
            f"{_fmt_md_num(m.get('net_r_sum'), 2, 'R')} | {_fmt_md_pct(m.get('win_rate'))} | "
            f"{_fmt_md_num(m.get('profit_factor'), 2)} |"
        )

    lines.extend(
        [
            "",
            f"- **Pooled OOS ROC-AUC:** `{_fmt_md_num(pooled.get('roc_auc'), 4)}`",
            f"- **Pooled OOS Brier Score:** `{_fmt_md_num(pooled.get('brier_score'), 4)}`",
            "",
            "## Fold Bazlı Sonuçlar",
            "",
            "| Fold | Test Aralığı (UTC) | Train / Purged / Test | Base Avg R | Top %30 Avg R (WR / PF) | Top %50 Avg R (WR / PF) | p>=0.50 Avg R (WR / PF) | AUC |",
            "| ---: | --- | --- | ---: | --- | --- | --- | ---: |",
        ]
    )

    for fr in report.get("folds") or []:
        if fr.get("skipped"):
            lines.append(
                f"| {fr['fold']} | SKIPPED ({fr.get('reason')}) | {fr.get('n_train', 0)} / {fr.get('n_purged', 0)} / {fr.get('n_test', 0)} | - | - | - | - | - |"
            )
            continue
        m = fr["metrics"]
        b = m["baseline_all"]
        t30 = m["top_30_pct"]
        t50 = m["top_50_pct"]
        p50 = m["p_win_ge_050"]
        tr_range = f"{str(fr.get('test_start_utc', ''))[:10]} .. {str(fr.get('test_end_utc', ''))[:10]}"
        counts = f"{fr['n_train']} / {fr['n_purged']} / {fr['n_test']}"
        lines.append(
            f"| {fr['fold']} | {tr_range} | {counts} | "
            f"{_fmt_md_num(b.get('avg_net_r'), 4, 'R')} ({_fmt_md_num(b.get('net_r_sum'), 2, 'R')}) | "
            f"{_fmt_md_num(t30.get('avg_net_r'), 4, 'R')} ({_fmt_md_pct(t30.get('win_rate'))} / {_fmt_md_num(t30.get('profit_factor'), 2)}) | "
            f"{_fmt_md_num(t50.get('avg_net_r'), 4, 'R')} ({_fmt_md_pct(t50.get('win_rate'))} / {_fmt_md_num(t50.get('profit_factor'), 2)}) | "
            f"{_fmt_md_num(p50.get('avg_net_r'), 4, 'R')} ({_fmt_md_pct(p50.get('win_rate'))} / {_fmt_md_num(p50.get('profit_factor'), 2)}) | "
            f"{_fmt_md_num(m.get('roc_auc'), 4)} |"
        )

    lines.append("")
    return "\n".join(lines)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Faz F ML1 Shadow Ranking (Purged Walk-Forward Logistic Regression).")
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--paper-strategies", type=Path, default=DEFAULT_PAPER_STRATEGIES_PATH)
    parser.add_argument("--strategies", type=str, default="S05A,S03A")
    parser.add_argument("--n-folds", type=int, default=4)
    parser.add_argument("--purge-days", type=int, default=5)
    parser.add_argument("--l2", type=float, default=1.0)
    parser.add_argument("--cost-bps", type=float, default=24.0)
    parser.add_argument("--save-model", type=Path, default=None)
    parser.add_argument("--report-json", type=Path, default=DEFAULT_REPORT_JSON)
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD)
    return parser.parse_args(list(argv) if argv is not None else None)


def main(argv: Sequence[str] | None = None) -> dict[str, Any]:
    args = parse_args(argv)
    try:
        strategies, strategy_group = resolve_strategies(
            args.strategies,
            paper_strategies_path=args.paper_strategies,
        )
    except ValueError as exc:
        raise SystemExit(f"FAIL-CLOSED: {exc}") from exc

    universe = load_universe_config(args.universe, allow_fixture=False)
    instruments = _iter_instruments(universe)
    db = SQLiteBarMarketDataAdapter(args.db, enforce_holdout_lock=True)

    try:
        samples = build_labeled_dataset(
            db,
            args.db,
            instruments,
            strategies=strategies,
            estimated_cost_bps=args.cost_bps,
        )
    finally:
        db.close()

    fold_reports, pooled_metrics = run_walk_forward(
        samples,
        n_folds=args.n_folds,
        init_train_frac=0.40,
        purge_days=args.purge_days,
        l2_reg=args.l2,
    )

    saved_model_path: str | None = None
    if args.save_model is not None:
        model_dict = fit_and_build_model_artifact(
            samples,
            feature_ids=list(FEATURE_IDS_R21),
            l2_reg=args.l2,
            max_missing_ratio=0.50,
            strategies=strategies,
            strategy_group=strategy_group,
            estimated_cost_bps=args.cost_bps,
        )
        save_model_artifact(model_dict, args.save_model)
        saved_model_path = str(args.save_model)

    counts_by_pair: dict[str, int] = {}
    for s in samples:
        key = f"{s.strategy_id}|{s.timeframe}"
        counts_by_pair[key] = counts_by_pair.get(key, 0) + 1

    strategy_scope = {
        "raw_arg": args.strategies,
        "group": strategy_group,
        "count": len(strategies),
        "short_codes": [short_strategy_id(s) for s in strategies],
        "canonical_ids": list(strategies),
        "frozen_strategies": [s for s in strategies if s in FROZEN_8_SPECS],
        "candidate_strategies": [s for s in strategies if s in CANDIDATE_ID_SET],
        "timeframes_covered": sorted({tf for s in strategies for tf in get_strategy_timeframes(s)}),
    }

    report = _sanitize_json(
        {
            "phase": "FAZ_F_ML1_SHADOW",
            "generated_at_utc": _fmt_ts(datetime.now(timezone.utc)),
            "holdout_lock_cutoff_utc": _fmt_ts(SWING_HOLDOUT_START),
            "db_path": str(args.db),
            "universe_path": str(args.universe),
            "strategy_group": strategy_group,
            "strategy_scope": strategy_scope,
            "strategies": strategies,
            "n_folds": args.n_folds,
            "purge_days": args.purge_days,
            "l2_reg": args.l2,
            "estimated_cost_bps": args.cost_bps,
            "saved_model_path": saved_model_path,
            "feature_ids": list(FEATURE_IDS_R21),
            "total_samples": len(samples),
            "sample_counts_by_pair": counts_by_pair,
            "pooled_oos_metrics": pooled_metrics,
            "folds": fold_reports,
        }
    )

    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    args.report_md.parent.mkdir(parents=True, exist_ok=True)
    args.report_md.write_text(render_summary_markdown(report), encoding="utf-8")
    print(f"FAZ F ML1 SHADOW COMPLETE: group={strategy_group} count={len(strategies)} samples={len(samples)} roc_auc={pooled_metrics.get('roc_auc')}")
    return report


if __name__ == "__main__":
    main()
