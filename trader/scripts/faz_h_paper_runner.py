#!/usr/bin/env python3
"""FAZ H — 32 Stratejili Çoklu Piyasa Kağıt Sinyal Tarayıcısı ve 3 Katmanlı Sanal Takip Koşucusu.

Güvenlik İlkeleri:
- live_execution_disabled=True (asla gerçek/testnet emir gönderilmez; LiveExecutionDisabledError korunur).
- Holdout kilidi: yalnızca close_ts < 2026-05-01T00:00:00Z barları okunur ve işlenir.
- Saf Python stdlib + mevcut trader_core / trader_engine modülleri kullanılır (numpy/pandas gerektirmez).
- BIST işlemlerinde TRY net R/K-Z ile (varsa) USD karşılığı ayrı izlenir; FX yoksa sahte kur yazılmaz (None).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
import sys
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

_REPO_TRADER = Path(__file__).resolve().parents[1]
_SRC_DIR = _REPO_TRADER / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from trader_core import ledger as L  # noqa: E402
from trader_engine.errors import ConfigError, DataError, LiveExecutionDisabledError  # noqa: E402
from trader_engine.execution_guard import (  # noqa: E402
    assert_no_live_env_override,
    assert_supported_mode,
    block_live_entrypoint,
)
from trader_engine.instruments import (  # noqa: E402
    AssetClass,
    InstrumentMetadata,
    InstrumentType,
    QuoteCurrency,
    load_universe_config,
    to_legacy_symbol_rules,
)
from trader_engine.marketdata.adapter import (  # noqa: E402
    SWING_HOLDOUT_START,
    MarketBar,
    SQLiteBarMarketDataAdapter,
    assert_not_in_swing_holdout,
)
from trader_engine.swing import (  # noqa: E402
    CANDIDATE_IDS,
    FEATURE_IDS_R21,
    FROZEN_8_SPECS,
    Frozen8StrategyEngine,
    NotificationStage,
    SwingCostProfile,
    build_r21_timestamps,
    compute_r21_features,
    confirmed_pivots,
    ema,
    evaluate_exit_bar,
    evaluate_manual_entry_delay,
    evaluate_swing_trade_after_costs,
    format_dry_run_telegram,
    group_multi_strategy_signals,
    init_exit_state,
    load_paper_strategy_contract,
    scan_candidate_signals,
)
from trader_engine.swing.indicators import EPS, is_finite_num, wilder_atr  # noqa: E402
from trader_engine.swing.strategies import _apply_short_policy, _extract_ohlcv  # noqa: E402

UTC = timezone.utc

DEFAULT_UNIVERSE_PATH = _REPO_TRADER / "config" / "universe.production.json"
DEFAULT_PAPER_STRATEGIES_PATH = _REPO_TRADER / "config" / "paper_strategies.json"
DEFAULT_BARS_DB_PATH = _REPO_TRADER / "var" / "faz_d_bars.sqlite"
DEFAULT_OUT_DIR = _REPO_TRADER / "var" / "learner"

CANDIDATE_SHORT_TO_FULL: dict[str, str] = {cid.split("_", 1)[0]: cid for cid in CANDIDATE_IDS}
CANDIDATE_FULL_TO_SHORT: dict[str, str] = {cid: cid.split("_", 1)[0] for cid in CANDIDATE_IDS}
CANDIDATE_ID_SET: frozenset[str] = frozenset(CANDIDATE_IDS)

MARKET_TIMEFRAMES: dict[str, tuple[str, ...]] = {
    "crypto": ("4h", "1d"),
    "bist": ("1d",),
    "us": ("1d",),
    "commodity": ("1d",),
}
HTF_MAP: dict[str, str] = {"1h": "4h", "4h": "1d", "1d": "1w"}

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

EXIT_REASON_TO_LEDGER: dict[str, str] = {
    "intrabar_stop_hit": "stop",
    "gap_through_stop_hit": "stop",
    "ex_g_fixed_r_target": "target",
    "ex_a_htf_stage_exit": "regime_flip",
    "ex_a_close_below_ref": "regime_flip",
    "ex_a_close_above_ref": "regime_flip",
    "ex_d_confirmed_hl_broken": "regime_flip",
    "ex_d_confirmed_lh_broken": "regime_flip",
    "ex_e_time_stop_insufficient_progress": "time_stop",
    "forced_mtm_end": "other",
}


# ---------------------------------------------------------------------------
# Zaman ve veri yardımcıları
# ---------------------------------------------------------------------------
def _parse_ts(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw.astimezone(UTC) if raw.tzinfo else raw.replace(tzinfo=UTC)
    s = str(raw).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def _fmt_z(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _fmt_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _snap_15m(dt: datetime) -> datetime:
    d = dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    if d.second == 0 and d.microsecond == 0 and d.minute % 15 == 0:
        return d
    return d.replace(minute=(d.minute // 15) * 15, second=0, microsecond=0)


def _to_finite_float(val: Any) -> float | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    fval = float(val)
    return fval if math.isfinite(fval) else None


def _sanitize_json(value: Any) -> Any:
    if isinstance(value, bool) or value is None or isinstance(value, (int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, datetime):
        return _fmt_iso(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(k): _sanitize_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_json(v) for v in value]
    return str(value)


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    data = json.dumps(_sanitize_json(payload), indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    tmp.write_text(data, encoding="utf-8")
    os.replace(tmp, path)


def short_strategy_id(strategy_id: str) -> str:
    tok = str(strategy_id).strip().upper()
    return CANDIDATE_FULL_TO_SHORT.get(tok, tok)


def canonical_strategy_id(strategy_id: str) -> str:
    tok = str(strategy_id).strip().upper()
    if tok in FROZEN_8_SPECS:
        return tok
    if tok in CANDIDATE_SHORT_TO_FULL:
        return CANDIDATE_SHORT_TO_FULL[tok]
    if tok in CANDIDATE_ID_SET:
        return tok
    raise ConfigError(f"Desteklenmeyen strateji kimliği: {strategy_id!r}")


def market_of_instrument(meta: InstrumentMetadata) -> str:
    if meta.asset_class == AssetClass.CRYPTO:
        return "crypto"
    if meta.asset_class == AssetClass.COMMODITY:
        return "commodity"
    if meta.instrument_type == InstrumentType.BIST_EQUITY:
        return "bist"
    return "us"


def panel_asset_class(market: str) -> str:
    if market == "crypto":
        return "kripto"
    if market == "commodity":
        return "emtia"
    return "hisse"


# ---------------------------------------------------------------------------
# Saf stdlib ML1 L2 Lojistik Regresyon Skorlayıcısı (faz_f_ml1_shadow uyumlu)
# ---------------------------------------------------------------------------
def score_features_from_model(
    features: Mapping[str, Any] | Any,
    model_dict: Mapping[str, Any] | None,
) -> float | None:
    """Saf Python stdlib (numpy gerektirmez) L2 Lojistik Regresyon skorlayıcı."""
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


# ---------------------------------------------------------------------------
# FastBacktestStrategyEngine (O(1) önek görünümü ile Frozen8 taraması)
# ---------------------------------------------------------------------------
class _PrefixSeq:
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


class FastBacktestStrategyEngine(Frozen8StrategyEngine):
    """Tam seri indikatörlerini bir kez önbellekleyen deterministik Frozen8 motoru."""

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
        meta: InstrumentMetadata,
        tf: str,
        full_ltf: list[MarketBar],
        ltf_ohlcv: tuple[list[float], list[float], list[float], list[float], list[float]],
        full_htf: list[MarketBar],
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
        meta: InstrumentMetadata,
        tf: str,
        full_ltf: list[MarketBar],
        ltf_ohlcv: tuple[list[float], list[float], list[float], list[float], list[float]],
        full_htf: list[MarketBar],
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
        lo, lh, ll, lc, lv = [_PrefixSeq(x, t + 1) for x in ltf_ohlcv]
        ho, hh, hl, hc, hv = [_PrefixSeq(x, ht + 1) for x in htf_ohlcv]
        ltf = _PrefixSeq(full_ltf, t + 1)
        htf_c = _PrefixSeq(full_htf, ht + 1)
        atr14 = self._get_series(iid, tf, ltf, "atr", (14,), lambda: wilder_atr(lh, ll, lc, 14))
        atr_t = atr14[t]
        if not is_finite_num(atr_t) or atr_t <= 0 or not is_finite_num(lc[t]):
            return None
        if strategy_id == "S01A":
            out = self._eval_s01a(iid, tf, htf, ltf, htf_c, lo, lh, ll, lc, hc, atr_t, decision_ts, meta.tick_size)
        elif strategy_id == "S01B":
            out = self._eval_s01b(iid, tf, htf, ltf, htf_c, lo, lh, ll, lc, hh, hl, hc, atr_t, decision_ts, meta.tick_size)
        elif strategy_id in ("S02A", "S02B"):
            out = self._eval_s02(strategy_id, iid, tf, htf, ltf, htf_c, lo, lh, ll, lc, lv, hc, atr_t, decision_ts, meta.tick_size)
        elif strategy_id == "S03A":
            out = self._eval_s03a(iid, tf, htf, ltf, lh, ll, lc, atr_t, decision_ts, meta.tick_size)
        elif strategy_id == "S03B":
            out = self._eval_s03b(iid, tf, htf, ltf, lh, ll, lc, lv, atr_t, decision_ts, meta.tick_size)
        elif strategy_id == "S04A":
            out = self._eval_s04a(iid, tf, htf, ltf, htf_c, lc, hc, atr_t, decision_ts, meta.tick_size)
        elif strategy_id == "S05A":
            out = self._eval_s05a(iid, tf, htf, ltf, htf_c, lh, ll, lc, hc, atr_t, decision_ts, meta.tick_size)
        else:
            raise ValueError(f"Unknown strategy: {strategy_id}")
        return _apply_short_policy(meta, out, has_open_long=False)


# ---------------------------------------------------------------------------
# Çıkış, gecikme, FX ve kural yardımcıları
# ---------------------------------------------------------------------------
def _causal_pivot_series(pivots: Sequence[tuple[int, float]], length: int, n: int = 3) -> list[float | None]:
    out: list[float | None] = [None] * length
    for p_idx, px in pivots:
        confirm_idx = p_idx + n
        if 0 <= confirm_idx < length and is_finite_num(px):
            out[confirm_idx] = float(px)
    last: float | None = None
    for i in range(length):
        if out[i] is not None:
            last = out[i]
        else:
            out[i] = last
    return out


def _load_fx_rates_from_db(db_path: Path) -> list[tuple[datetime, float]]:
    """Varsa SQLite içindeki fx_rates veya USDTRY barlarından (< 2026-05-01) nedensel kur serisi okur."""
    if not db_path.exists():
        return []
    con = sqlite3.connect(str(db_path))
    try:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        rates: list[tuple[datetime, float]] = []
        if "fx_rates" in tables:
            cols = {r[1] for r in con.execute("PRAGMA table_info(fx_rates)").fetchall()}
            ts_col = "ts_utc" if "ts_utc" in cols else ("close_ts" if "close_ts" in cols else ("date" if "date" in cols else None))
            rate_col = "rate" if "rate" in cols else ("usdtry" if "usdtry" in cols else ("close" if "close" in cols else None))
            if ts_col and rate_col:
                pair_filter = "WHERE UPPER(pair) IN ('USDTRY','USD/TRY')" if "pair" in cols else ""
                rows = con.execute(f"SELECT {ts_col}, {rate_col} FROM fx_rates {pair_filter} ORDER BY {ts_col} ASC").fetchall()
                for ts_raw, r_raw in rows:
                    dt = _parse_ts(ts_raw)
                    if dt >= SWING_HOLDOUT_START:
                        continue
                    fv = _to_finite_float(r_raw)
                    if fv is not None and fv > 0:
                        rates.append((dt, fv))
        if not rates and "market_bars" in tables:
            rows = con.execute(
                """
                SELECT close_ts, close FROM market_bars
                WHERE instrument_id IN ('FX:USDTRY:SPOT', 'GLOBAL:USDTRY:SPOT', 'USDTRY')
                  AND close_ts < ?
                ORDER BY close_ts ASC
                """,
                (SWING_HOLDOUT_START.isoformat(),),
            ).fetchall()
            for ts_raw, r_raw in rows:
                dt = _parse_ts(ts_raw)
                if dt >= SWING_HOLDOUT_START:
                    continue
                fv = _to_finite_float(r_raw)
                if fv is not None and fv > 0:
                    rates.append((dt, fv))
        rates.sort(key=lambda x: x[0])
        return rates
    finally:
        con.close()


def _resolve_usdtry(
    *,
    ts: datetime,
    usdtry_override: float | None,
    fx_series: list[tuple[datetime, float]],
) -> float | None:
    if usdtry_override is not None:
        return usdtry_override if (math.isfinite(usdtry_override) and usdtry_override > 0.0) else None
    if not fx_series:
        return None
    ts_list = [x[0] for x in fx_series]
    pos = bisect_right(ts_list, ts) - 1
    if pos < 0:
        return None
    return fx_series[pos][1]



MARKET_COST_PROFILES: dict[str, tuple[SwingCostProfile, float]] = {
    "bist": (
        SwingCostProfile(fee_bps_per_side=15.0, entry_slip_bps=8.0, exit_slip_bps=8.0, stop_slip_bps=15.0),
        46.0,
    ),
    "crypto": (
        SwingCostProfile(fee_bps_per_side=10.0, entry_slip_bps=4.0, exit_slip_bps=4.0, stop_slip_bps=12.0),
        28.0,
    ),
    "us_equity": (
        SwingCostProfile(fee_bps_per_side=5.0, entry_slip_bps=3.0, exit_slip_bps=3.0, stop_slip_bps=8.0),
        16.0,
    ),
    "commodity": (
        SwingCostProfile(fee_bps_per_side=8.0, entry_slip_bps=4.0, exit_slip_bps=4.0, stop_slip_bps=10.0),
        24.0,
    ),
}
DEFAULT_COST_PROFILE: tuple[SwingCostProfile, float] = (
    SwingCostProfile(fee_bps_per_side=10.0, entry_slip_bps=3.0, exit_slip_bps=3.0, stop_slip_bps=8.0),
    26.0,
)


def get_market_cost_profile(market: str) -> tuple[SwingCostProfile, float]:
    """Piyasa bazlı gerçekçi komisyon + kayma profilini döndürür."""
    return MARKET_COST_PROFILES.get(str(market or "").strip().lower(), DEFAULT_COST_PROFILE)


def check_entry_rules(
    *,
    direction: str,
    entry_price: float,
    initial_stop: float,
    entry_atr: float,
    delayed_price: float,
    path_low: float,
    path_high: float,
    min_risk_atr: float,
    late_entry_max_drift_atr: float,
    delay_minutes: int = 15,
) -> dict[str, Any]:
    """Minimum stop mesafesi ve geç giriş (drift_atr > 0.25) denetimi."""
    if not (is_finite_num(entry_price) and is_finite_num(initial_stop) and is_finite_num(entry_atr)) or entry_atr <= 0:
        return {"ok": False, "status": "min_risk_rejected", "stop_dist_atr": 0.0, "drift_atr": 0.0, "reason": "invalid_atr_or_price"}

    stop_dist = (entry_price - initial_stop) if direction == "long" else (initial_stop - entry_price)
    stop_dist_atr = stop_dist / max(entry_atr, EPS)
    if stop_dist <= 0.0 or stop_dist_atr < min_risk_atr:
        return {
            "ok": False,
            "status": "min_risk_rejected",
            "stop_dist_atr": round(stop_dist_atr, 6),
            "drift_atr": 0.0,
            "reason": f"stop_dist_atr={stop_dist_atr:.4f}_lt_{min_risk_atr:.2f}",
        }

    dir_sign = 1.0 if direction == "long" else -1.0
    drift_atr = dir_sign * (delayed_price - entry_price) / max(entry_atr, EPS)
    if abs(drift_atr) > late_entry_max_drift_atr:
        reason = (
            f"drift_atr={drift_atr:.4f}_gt_{late_entry_max_drift_atr:.2f}"
            if drift_atr > 0
            else f"adverse_drift_atr={drift_atr:.4f}_lt_-{late_entry_max_drift_atr:.2f}"
        )
        return {
            "ok": False,
            "status": "late_entry_rejected",
            "stop_dist_atr": round(stop_dist_atr, 6),
            "drift_atr": round(drift_atr, 6),
            "reason": reason,
        }

    # Lifecycle gecikme doğrulayıcısı ile tutarlılık (path stop kırılımı varsa da bilgi ver)
    delay_eval = evaluate_manual_entry_delay(
        delay_minutes=delay_minutes,
        direction="long" if direction == "long" else "short",
        signal_close=entry_price,
        delayed_price=delayed_price,
        path_low=path_low,
        path_high=path_high,
        initial_stop=initial_stop,
        atr14=entry_atr,
        max_drift_atr=late_entry_max_drift_atr,
        sl_min_atr=min_risk_atr,
        sl_max_atr=10.0,
    )
    if delay_eval.status == "LATE_ENTRY_REJECTED":
        return {
            "ok": False,
            "status": "late_entry_rejected",
            "stop_dist_atr": round(stop_dist_atr, 6),
            "drift_atr": round(delay_eval.drift_atr, 6),
            "reason": delay_eval.reason,
        }

    return {
        "ok": True,
        "status": "accepted",
        "stop_dist_atr": round(stop_dist_atr, 6),
        "drift_atr": round(drift_atr, 6),
        "reason": "ok",
    }


def _compute_delayed_entry_quote(
    *,
    bar_t: MarketBar,
    next_bar: MarketBar | None,
    next_1h: MarketBar | None,
    entry_delay_min: int,
) -> tuple[float, float, float, datetime]:
    """Sinyal sonrası giriş fiyatı, path low/high ve giriş zamanı (nedensel)."""
    if next_1h is not None and entry_delay_min > 0:
        frac = min(1.0, max(0.0, entry_delay_min / 60.0))
        px = next_1h.open + (next_1h.close - next_1h.open) * frac
        entry_ts = min(next_1h.close_ts, next_1h.open_ts + timedelta(minutes=entry_delay_min))
        return float(px), float(next_1h.low), float(next_1h.high), entry_ts
    if next_bar is not None:
        return float(next_bar.open), float(next_bar.open), float(next_bar.open), next_bar.open_ts
    return float(bar_t.close), float(bar_t.low), float(bar_t.high), bar_t.close_ts + timedelta(seconds=3)


def _evaluate_trade_lifecycle(
    *,
    sig: dict[str, Any],
    exit_policy: str,
    ltf_bars: list[MarketBar],
    ema20_seq: list[float],
    atr14_seq: list[float],
    hl_seq: list[float | None],
    lh_seq: list[float | None],
    cost: SwingCostProfile,
    entry_price_override: float | None = None,
) -> dict[str, Any]:
    idx = int(sig["bar_index"])
    entry_px = float(entry_price_override if entry_price_override is not None else sig["entry_price"])
    initial_stop = float(sig["initial_stop"])
    entry_atr = float(sig["entry_atr"])
    direction = sig["direction"]
    future_bars = [b for b in ltf_bars[idx + 1 :] if b.close_ts < SWING_HOLDOUT_START]

    if not future_bars:
        return {
            "closed": False,
            "gross_r": 0.0,
            "cost_drag_r": 0.0,
            "net_r": 0.0,
            "unrealized_r": 0.0,
            "effective_entry_price": entry_px,
            "active_stop": initial_stop,
            "last_mark": float(ltf_bars[idx].close),
            "exit_ts": None,
            "exit_price": None,
            "exit_reason": "open_latest_bar",
            "bars_held": 0,
            "partial_taken": False,
        }

    fut_atr = atr14_seq[idx + 1 : idx + 1 + len(future_bars)]
    fut_close_ref = ema20_seq[idx + 1 : idx + 1 + len(future_bars)]
    fut_hl = hl_seq[idx + 1 : idx + 1 + len(future_bars)]
    fut_lh = lh_seq[idx + 1 : idx + 1 + len(future_bars)]

    res = evaluate_swing_trade_after_costs(
        signal_id=sig["signal_id"],
        instrument_id=sig["instrument_id"],
        strategy_id=sig["strategy_id"],
        timeframe=sig["timeframe"],
        exit_policy=exit_policy,
        direction=direction,
        entry_price=entry_px,
        initial_stop=initial_stop,
        entry_atr=entry_atr,
        future_bars=future_bars,
        cost=cost,
        allow_holdout=False,
        atr14_series=fut_atr,
        close_exit_refs=fut_close_ref,
        confirmed_hls=fut_hl,
        confirmed_lhs=fut_lh,
        force_close_at_end=False,
    )

    # Açık pozisyon ise güncel aktif stopu (trailing/BE dahil) hesapla
    active_stop = initial_stop
    if not res.closed:
        st = init_exit_state(
            policy=exit_policy,  # type: ignore[arg-type]
            direction=direction,
            entry_price=entry_px,
            entry_bar_idx=0,
            entry_atr=entry_atr,
            initial_stop=initial_stop,
        )
        for k, b in enumerate(future_bars, start=1):
            b_atr = float(fut_atr[k - 1]) if (k - 1 < len(fut_atr) and fut_atr[k - 1] is not None and is_finite_num(fut_atr[k - 1]) and float(fut_atr[k - 1]) > 0) else entry_atr
            ev = evaluate_exit_bar(
                st,
                bar_idx=k,
                bar_open=b.open,
                bar_high=b.high,
                bar_low=b.low,
                bar_close=b.close,
                atr14=b_atr,
                close_exit_ref=fut_close_ref[k - 1] if k - 1 < len(fut_close_ref) else None,
                confirmed_hl=fut_hl[k - 1] if k - 1 < len(fut_hl) else None,
                confirmed_lh=fut_lh[k - 1] if k - 1 < len(fut_lh) else None,
            )
            st = ev.state
            if ev.action == "EXIT":
                break
        active_stop = float(st.active_stop)

    risk_dist = abs(entry_px - initial_stop)
    last_close = float(future_bars[-1].close)
    sgn = 1.0 if direction == "long" else -1.0
    unreal_r = (sgn * (last_close - entry_px) / risk_dist) if (not res.closed and risk_dist > EPS) else 0.0
    exit_ts = future_bars[min(res.bars_held - 1, len(future_bars) - 1)].close_ts if (res.closed and res.bars_held > 0) else None
    if exit_ts is not None and exit_ts >= SWING_HOLDOUT_START:
        raise DataError(f"holdout_locked: {exit_ts.isoformat()}")

    return {
        "closed": bool(res.closed),
        "gross_r": float(res.gross_r),
        "cost_drag_r": float(res.cost_r),
        "net_r": float(res.net_r),
        "unrealized_r": round(unreal_r, 6),
        "effective_entry_price": float(res.effective_entry_price),
        "active_stop": active_stop,
        "last_mark": last_close,
        "exit_ts": exit_ts,
        "exit_price": float(res.exit_price) if res.exit_price is not None else None,
        "exit_reason": str(res.exit_reason),
        "bars_held": int(res.bars_held),
        "partial_taken": bool(res.partial_taken),
    }


# ---------------------------------------------------------------------------
# Sinyal Tarama (Frozen 8 + Candidate 24 = 32 Strateji)
# ---------------------------------------------------------------------------
def _scan_instrument_signals(
    *,
    meta: InstrumentMetadata,
    market: str,
    bars_by_tf: dict[str, list[MarketBar]],
    ohlcv_by_tf: dict[str, tuple[list[float], list[float], list[float], list[float], list[float]]],
    cts_by_tf: dict[str, list[datetime]],
    hl_by_tf: dict[str, list[float | None]],
    lh_by_tf: dict[str, list[float | None]],
    scan_bars: int,
    strategy_tiers: dict[str, str],
) -> list[dict[str, Any]]:
    allowed_tfs = MARKET_TIMEFRAMES[market]
    engine = FastBacktestStrategyEngine()
    collected: list[dict[str, Any]] = []

    # 1. Çekirdek 8 strateji (Frozen8)
    for sid, spec in FROZEN_8_SPECS.items():
        if sid not in strategy_tiers:
            continue
        for tf in allowed_tfs:
            if tf not in spec.trigger_tfs:
                continue
            htf = spec.htf_map.get(tf)
            if not htf:
                continue
            ltf_bars = bars_by_tf.get(tf) or []
            htf_bars = bars_by_tf.get(htf) or []
            if len(ltf_bars) < spec.ltf_min_bars or (spec.htf_min_bars > 0 and len(htf_bars) < spec.htf_min_bars):
                continue

            ltf_ohlcv = ohlcv_by_tf[tf]
            htf_ohlcv = ohlcv_by_tf[htf]
            htf_cts = cts_by_tf[htf]
            engine.prewarm_series(
                sid,
                meta=meta,
                tf=tf,
                full_ltf=ltf_bars,
                ltf_ohlcv=ltf_ohlcv,
                full_htf=htf_bars,
                htf_ohlcv=htf_ohlcv,
            )

            scan_start_idx = max(spec.ltf_min_bars - 1, len(ltf_bars) - scan_bars) if scan_bars > 0 else (spec.ltf_min_bars - 1)
            next_allowed_idx = spec.ltf_min_bars - 1

            for t in range(spec.ltf_min_bars - 1, len(ltf_bars)):
                bar = ltf_bars[t]
                if bar.close_ts >= SWING_HOLDOUT_START:
                    break
                hi = bisect_right(htf_cts, bar.close_ts)
                ht = hi - 1
                if ht < 0 or (spec.htf_min_bars > 0 and hi < spec.htf_min_bars):
                    continue

                out = engine.eval_at(
                    sid,
                    meta=meta,
                    tf=tf,
                    full_ltf=ltf_bars,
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
                next_allowed_idx = t + max(1, spec.cooldown_bars)
                if t < scan_start_idx:
                    continue
                if out.direction is None or out.signal_close is None or out.initial_stop is None:
                    continue
                atr_val = out.atr14
                if atr_val is None or not is_finite_num(atr_val) or float(atr_val) <= 0.0:
                    continue

                collected.append(
                    {
                        "signal_id": f"{sid}|{meta.instrument_id}|{tf}|{_fmt_iso(bar.close_ts)}|{out.direction}",
                        "bar_index": t,
                        "instrument_id": meta.instrument_id,
                        "strategy_id": sid,
                        "short_strategy_id": sid,
                        "timeframe": tf,
                        "direction": out.direction,
                        "decision_ts": bar.close_ts,
                        "entry_price": float(out.signal_close),
                        "initial_stop": float(out.initial_stop),
                        "entry_atr": float(atr_val),
                        "breakout_level": float(out.breakout_level) if out.breakout_level is not None else None,
                        "retest_bars_waited": out.retest_bars_waited,
                    }
                )

    # 2. 24 aday strateji (C01..C24)
    for tf in allowed_tfs:
        htf = HTF_MAP.get(tf, "")
        ltf_bars = bars_by_tf.get(tf) or []
        htf_bars = bars_by_tf.get(htf) or []
        if len(ltf_bars) < 205 or len(htf_bars) < 52:
            continue

        scan_start_idx = max(200, len(ltf_bars) - scan_bars) if scan_bars > 0 else 200
        cand_signals = scan_candidate_signals(
            ltf_bars,
            htf_bars,
            instrument_id=meta.instrument_id,
            timeframe=tf,
            lh_series=lh_by_tf.get(tf),
        )
        for sig in cand_signals:
            if int(sig["bar_index"]) < scan_start_idx:
                continue
            if sig["decision_ts"] >= SWING_HOLDOUT_START:
                continue
            full_sid = str(sig["strategy_id"])
            short_sid = short_strategy_id(full_sid)
            if short_sid not in strategy_tiers:
                continue
            collected.append(
                {
                    "signal_id": str(sig["signal_id"]),
                    "bar_index": int(sig["bar_index"]),
                    "instrument_id": meta.instrument_id,
                    "strategy_id": full_sid,
                    "short_strategy_id": short_sid,
                    "timeframe": tf,
                    "direction": "long",
                    "decision_ts": sig["decision_ts"],
                    "entry_price": float(sig["entry_price"]),
                    "initial_stop": float(sig["initial_stop"]),
                    "entry_atr": float(sig["entry_atr"]),
                    "breakout_level": None,
                    "retest_bars_waited": None,
                }
            )

    return collected


# ---------------------------------------------------------------------------
# SQLite depoları (shadow_trades.sqlite & hidden_archive.sqlite)
# ---------------------------------------------------------------------------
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


def _write_virtual_sqlite(
    db_path: Path,
    *,
    table_name: str,
    rows: list[dict[str, Any]],
    now_iso: str,
) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(_VIRTUAL_TABLE_SQL.format(table_name=table_name))
        with con:
            con.executemany(
                "INSERT INTO run_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                [
                    ("live_execution_disabled", "true"),
                    ("holdout_cutoff_utc", "2026-05-01T00:00:00Z"),
                    ("last_run_at", now_iso),
                ],
            )
            if rows:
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
                            r["ml1_skor"], json.dumps(_sanitize_json(r["features"]), ensure_ascii=False),
                            now_iso,
                        )
                        for r in rows
                    ],
                )
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Pano A (olcum/ozet.json ve ml1_ogren/durum.json) çıktı üreticileri
# ---------------------------------------------------------------------------
def _build_shadow_ozet_json(
    *,
    shadow_strategies: Sequence[str],
    shadow_rows: list[dict[str, Any]],
    has_ml1_model: bool,
    now: datetime,
) -> dict[str, Any]:
    by_strat: dict[str, list[dict[str, Any]]] = {s: [] for s in shadow_strategies}
    for r in shadow_rows:
        sid = r["short_strategy_id"]
        if sid in by_strat:
            by_strat[sid].append(r)

    olcumler: dict[str, dict[str, Any]] = {}
    sira: list[str] = []

    closed_all = [r for r in shadow_rows if r["status"] == "closed"]
    open_all = [r for r in shadow_rows if r["status"] == "open"]
    late_all = [r for r in shadow_rows if r["status"] == "late_entry_rejected"]
    net_r_all = sum(float(r["net_r"]) for r in closed_all)

    olcumler["golge_havuzu"] = {
        "durum": "ok" if shadow_rows else "veri_yok",
        "guncellendi": now.isoformat(),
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
            "guncellendi": now.isoformat(),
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

    scored_cnt = sum(1 for r in shadow_rows if r["ml1_skor"] is not None)
    sira.append("ml1_golge_skor")
    olcumler["ml1_golge_skor"] = {
        "durum": "ok" if (has_ml1_model and scored_cnt > 0) else "veri_yok",
        "guncellendi": now.isoformat(),
        "baslik": "ML1 Gölge Puanlama İzlemi",
        "aciklama": "F01–F26 özellik katmanıyla üretilen ML1 olasılık puanlarının gölge takibi.",
        "grup": "ML1 sağlığı",
        "karar_noktasi": "50 puanlı kapalı işlem",
        "karar_kurali": "Yüksek ML1 dilimi tabandan daha yüksek net R üretirse model yararlıdır.",
        "yarar_kurali": "Evet = model puanlı işlemler aktif; aksi halde henüz bilinmiyor.",
        "karar": "bekle",
        "yarar": "bilinmiyor",
        "ilerleme": {"n": scored_cnt, "hedef": 50, "birim": "etiketli"},
        "gosterim": [["Puanlanan gölge sinyal", str(scored_cnt)]],
    }

    return {
        "sema": 1,
        "guncellendi": now.isoformat(),
        "olcumler": olcumler,
        "sira": sira,
        "cevrimdisi": [],
    }


def _build_ml1_durum_json(
    *,
    main_closed_count: int,
    shadow_closed_count: int,
    closed_by_tf: dict[str, int],
    has_ml1_model: bool,
    ml1_threshold: float,
    now: datetime,
) -> dict[str, Any]:
    total_closed = main_closed_count + shadow_closed_count
    return {
        "aktif": True,
        "kuru": False,
        "asama": "suzme" if has_ml1_model else "ogrenme",
        "kapali_islem": total_closed,
        "gercek": main_closed_count,
        "sanal": shadow_closed_count,
        "min_islem": 200,
        "min_islem_tf": 0,
        "kapali_islem_tf": {
            "1h": int(closed_by_tf.get("1h", 0)),
            "4h": int(closed_by_tf.get("4h", 0)),
            "1d": int(closed_by_tf.get("1d", 0)),
        },
        "esik": ml1_threshold if has_ml1_model else None,
        "guncellendi": now.isoformat(),
        "son_sinama": None,
        "gunluk_hiz": None,
        "tahmini_varis": None,
        "gunluk_hiz_gercek": None,
        "tahmini_varis_gercek": None,
        "sanal_kiyas": None,
        "sanal_agirlik_etkin": 1.0,
        "kalibrasyon": None,
        "gercek_kosulu": None,
    }


# ---------------------------------------------------------------------------
# Ana koşucu akışı
# ---------------------------------------------------------------------------
def run_paper_runner(
    *,
    universe_path: Path = DEFAULT_UNIVERSE_PATH,
    paper_strategies_path: Path = DEFAULT_PAPER_STRATEGIES_PATH,
    bars_db_path: Path = DEFAULT_BARS_DB_PATH,
    out_dir: Path = DEFAULT_OUT_DIR,
    ml1_model_path: Path | None = None,
    usdtry: float | None = None,
    equity_start: float = 2000.0,
    scan_bars: int = 30,
    entry_delay_min: int = 15,
    max_instruments: int | None = None,
    markets_filter: Sequence[str] | None = None,
    dry_run: bool = False,
    now_override: datetime | None = None,
    mode: str = "paper",
) -> dict[str, Any]:
    # 1. Güvenlik kilitleri: canlı/testnet yürütme kesinlikle kilitli
    assert_no_live_env_override(os.environ, context="faz_h_paper_runner")
    if str(mode).strip().lower() in ("live", "testnet"):
        block_live_entrypoint(f"faz_h_paper_runner mode={mode!r}")
    assert_supported_mode(mode, context="faz_h_paper_runner")

    contract = load_paper_strategy_contract(paper_strategies_path)
    if contract.get("live_execution_disabled") is not True:
        raise LiveExecutionDisabledError("paper_strategies.json live_execution_disabled=True zorunludur")

    rules = contract["rules"]
    risk_pct_by_market: dict[str, float] = {k: float(v) for k, v in rules["risk_pct_by_market"].items()}
    min_risk_atr = float(rules.get("min_risk_atr", 0.25))
    late_entry_max_drift_atr = float(rules.get("late_entry_max_drift_atr", 0.25))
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

    # 2. ML1 model (isteğe bağlı)
    model_dict: dict[str, Any] | None = None
    if ml1_model_path is not None and Path(ml1_model_path).exists():
        loaded_m = json.loads(Path(ml1_model_path).read_text(encoding="utf-8"))
        if isinstance(loaded_m, dict) and loaded_m.get("trained", False):
            model_dict = loaded_m
    has_ml1_model = model_dict is not None
    ml1_threshold = 0.5

    # 3. Evren ve bar deposu (holdout kilidi aktif)
    universe = load_universe_config(universe_path, allow_fixture=False)
    instruments = [inst for inst in universe.instruments if inst.active]
    if markets_filter:
        allowed_mkts = {m.strip().lower() for m in markets_filter if m.strip()}
        instruments = [inst for inst in instruments if market_of_instrument(inst) in allowed_mkts]
    if max_instruments is not None and max_instruments > 0:
        instruments = instruments[:max_instruments]

    fx_series = _load_fx_rates_from_db(Path(bars_db_path)) if usdtry is None else []
    db = SQLiteBarMarketDataAdapter(bars_db_path, enforce_holdout_lock=True)

    run_now = now_override.astimezone(UTC) if now_override else datetime.now(UTC)
    started_at = run_now
    cost_profile, estimated_cost_bps = DEFAULT_COST_PROFILE

    start_hist = datetime(2024, 1, 1, tzinfo=UTC)
    end_hist = SWING_HOLDOUT_START  # SQLiteBarMarketDataAdapter strict < SWING_HOLDOUT_START

    # Çalışma sayaçları ve kayıt tamponları
    main_decisions: list[dict[str, Any]] = []
    main_notifications: list[dict[str, Any]] = []
    shadow_rows: list[dict[str, Any]] = []
    hidden_rows: list[dict[str, Any]] = []

    wallet_equity = float(equity_start)
    equity_hwm = wallet_equity
    total_unrealized_usd = 0.0
    bist_pnl_try_total = 0.0
    bist_pnl_usd_total: float | None = 0.0 if (usdtry is not None or fx_series) else None
    main_closed_count = 0
    main_open_count = 0
    main_skipped_count = 0
    late_entry_rejected_count = 0
    min_risk_rejected_count = 0
    closed_by_tf: dict[str, int] = {"1h": 0, "4h": 0, "1d": 0}
    open_positions_status: list[dict[str, Any]] = []

    try:
        for meta in instruments:
            market = market_of_instrument(meta)
            req_tfs = set(MARKET_TIMEFRAMES[market])
            req_tfs.update(HTF_MAP[tf] for tf in MARKET_TIMEFRAMES[market] if tf in HTF_MAP)
            if market == "crypto":
                req_tfs.add("1h")  # 15dk gecikme değerlendirmesi varsa 1h barlarından yararlanır

            bars_by_tf: dict[str, list[MarketBar]] = {}
            ohlcv_by_tf: dict[str, tuple[list[float], list[float], list[float], list[float], list[float]]] = {}
            cts_by_tf: dict[str, list[datetime]] = {}
            ema20_by_tf: dict[str, list[float]] = {}
            atr14_by_tf: dict[str, list[float]] = {}
            hl_by_tf: dict[str, list[float | None]] = {}
            lh_by_tf: dict[str, list[float | None]] = {}

            for tf in sorted(req_tfs):
                raw = db.read_history(meta.instrument_id, tf, start_hist, end_hist)
                # Çifte güvenlik: holdout kilidi
                safe_bars: list[MarketBar] = []
                for b in raw:
                    assert_not_in_swing_holdout(b.close_ts)
                    if b.is_complete:
                        safe_bars.append(b)
                bars_by_tf[tf] = safe_bars
                ohlcv_by_tf[tf] = _extract_ohlcv(safe_bars)
                cts_by_tf[tf] = [b.close_ts for b in safe_bars]
                if tf in MARKET_TIMEFRAMES[market] and safe_bars:
                    _, lh, ll, lc, _ = ohlcv_by_tf[tf]
                    ema20_by_tf[tf] = ema(lc, 20)
                    atr14_by_tf[tf] = wilder_atr(lh, ll, lc, 14)
                    ph, pl = confirmed_pivots(lh, ll, n=3)
                    hl_by_tf[tf] = _causal_pivot_series(pl, len(safe_bars), n=3)
                    lh_by_tf[tf] = _causal_pivot_series(ph, len(safe_bars), n=3)

            b1h_by_open: dict[datetime, MarketBar] = {b.open_ts: b for b in bars_by_tf.get("1h", ())}

            raw_signals = _scan_instrument_signals(
                meta=meta,
                market=market,
                bars_by_tf=bars_by_tf,
                ohlcv_by_tf=ohlcv_by_tf,
                cts_by_tf=cts_by_tf,
                hl_by_tf=hl_by_tf,
                lh_by_tf=lh_by_tf,
                scan_bars=scan_bars,
                strategy_tiers=strategy_tier_map,
            )
            if not raw_signals:
                continue

            # Her ham sinyal için F01-F26, ml1_skor, gecikme/stop denetimi ve ortak verileri hazırla
            enriched_main: list[dict[str, Any]] = []
            for sig in raw_signals:
                tf = sig["timeframe"]
                idx = int(sig["bar_index"])
                ltf_bars = bars_by_tf[tf]
                htf_bars = bars_by_tf.get(HTF_MAP.get(tf, ""), [])
                bar_t = ltf_bars[idx]
                next_bar = ltf_bars[idx + 1] if idx + 1 < len(ltf_bars) else None
                next_1h = b1h_by_open.get(bar_t.close_ts)

                delayed_px, path_lo, path_hi, entry_ts = _compute_delayed_entry_quote(
                    bar_t=bar_t,
                    next_bar=next_bar,
                    next_1h=next_1h,
                    entry_delay_min=entry_delay_min,
                )
                if entry_ts >= SWING_HOLDOUT_START:
                    entry_ts = bar_t.close_ts + timedelta(seconds=3)
                    delayed_px = float(bar_t.close)
                    path_lo = float(bar_t.low)
                    path_hi = float(bar_t.high)

                rule_chk = check_entry_rules(
                    direction=sig["direction"],
                    entry_price=sig["entry_price"],
                    initial_stop=sig["initial_stop"],
                    entry_atr=sig["entry_atr"],
                    delayed_price=delayed_px,
                    path_low=path_lo,
                    path_high=path_hi,
                    min_risk_atr=min_risk_atr,
                    late_entry_max_drift_atr=late_entry_max_drift_atr,
                    delay_minutes=entry_delay_min,
                )

                # F01-F26 (yalnız kapanmış barlar bars[:idx+1])
                hist = ltf_bars[max(0, idx - 299) : idx + 1]
                htf_causal = [b for b in htf_bars if b.close_ts <= sig["decision_ts"]][-200:]
                fv = compute_r21_features(
                    signal_id=sig["signal_id"],
                    instrument_id=meta.instrument_id,
                    timeframe=tf,
                    direction=sig["direction"],
                    decision_ts=sig["decision_ts"],
                    opens=[b.open for b in hist],
                    highs=[b.high for b in hist],
                    lows=[b.low for b in hist],
                    closes=[b.close for b in hist],
                    volumes=[b.volume for b in hist],
                    htf_closes=[b.close for b in htf_causal],
                    htf_highs=[b.high for b in htf_causal],
                    htf_lows=[b.low for b in htf_causal],
                    initial_stop=sig["initial_stop"],
                    breakout_level=sig.get("breakout_level"),
                    retest_bars_waited=sig.get("retest_bars_waited"),
                    estimated_cost_bps=get_market_cost_profile(market)[1],
                )
                ml1_skor = score_features_from_model(fv, model_dict) if model_dict is not None else None
                f_clean: dict[str, Any] = {}
                for fid in FEATURE_IDS_R21:
                    v = fv.values.get(fid)
                    if isinstance(v, float) and not math.isfinite(v):
                        v = None
                    f_clean[fid] = v

                short_sid = sig["short_strategy_id"]
                tier = strategy_tier_map.get(short_sid)
                if tier is None:
                    continue
                exit_policy = exit_policies_map[short_sid][market]
                risk_pct = risk_pct_by_market[market]

                usdtry_rate = (
                    _resolve_usdtry(ts=sig["decision_ts"], usdtry_override=usdtry, fx_series=fx_series)
                    if market == "bist"
                    else None
                )

                enriched = {
                    **sig,
                    "market": market,
                    "quote_currency": meta.quote_currency.value,
                    "tier": tier,
                    "exit_policy": exit_policy,
                    "risk_pct": risk_pct,
                    "delayed_price": delayed_px,
                    "entry_ts": entry_ts,
                    "rule_check": rule_chk,
                    "f_r21": f_clean,
                    "ml1_skor": ml1_skor,
                    "usdtry_rate": usdtry_rate,
                }

                if not rule_chk["ok"]:
                    if rule_chk["status"] == "late_entry_rejected":
                        late_entry_rejected_count += 1
                    elif rule_chk["status"] == "min_risk_rejected":
                        min_risk_rejected_count += 1

                if tier == "main":
                    enriched_main.append(enriched)
                else:
                    # Shadow ve Hidden Archive: bağımsız sanal takip (ana pozisyon sınırına tabi değil, bildirim yok)
                    if rule_chk["ok"]:
                        ev_res = _evaluate_trade_lifecycle(
                            sig=sig,
                            exit_policy=exit_policy,
                            ltf_bars=ltf_bars,
                            ema20_seq=ema20_by_tf[tf],
                            atr14_seq=atr14_by_tf[tf],
                            hl_seq=hl_by_tf[tf],
                            lh_seq=lh_by_tf[tf],
                            cost=get_market_cost_profile(market)[0],
                            entry_price_override=delayed_px,
                        )
                        status_str = "closed" if ev_res["closed"] else "open"
                        risk_amt = wallet_equity * risk_pct
                        pnl_quote = risk_amt * ev_res["net_r"]
                        if ev_res["closed"] and tier == "shadow":
                            closed_by_tf[tf] = closed_by_tf.get(tf, 0) + 1
                    else:
                        ev_res = {
                            "closed": False,
                            "gross_r": 0.0,
                            "cost_drag_r": 0.0,
                            "net_r": 0.0,
                            "unrealized_r": 0.0,
                            "effective_entry_price": delayed_px,
                            "active_stop": sig["initial_stop"],
                            "last_mark": delayed_px,
                            "exit_ts": None,
                            "exit_price": None,
                            "exit_reason": rule_chk["reason"],
                            "bars_held": 0,
                        }
                        status_str = rule_chk["status"]
                        risk_amt = wallet_equity * risk_pct
                        pnl_quote = 0.0

                    pnl_try = pnl_quote if market == "bist" else None
                    net_r_try = ev_res["net_r"] if (market == "bist" and rule_chk["ok"]) else None
                    if market == "bist" and usdtry_rate is not None and rule_chk["ok"]:
                        pnl_usd: float | None = pnl_quote / usdtry_rate
                        net_r_usd: float | None = ev_res["net_r"]
                    elif market in ("us", "commodity", "crypto") and rule_chk["ok"]:
                        pnl_usd = pnl_quote
                        net_r_usd = ev_res["net_r"]
                    else:
                        pnl_usd = None
                        net_r_usd = None

                    v_row = {
                        "signal_id": sig["signal_id"],
                        "instrument_id": meta.instrument_id,
                        "market": market,
                        "quote_currency": meta.quote_currency.value,
                        "strategy_id": sig["strategy_id"],
                        "short_strategy_id": short_sid,
                        "timeframe": tf,
                        "direction": sig["direction"],
                        "decision_ts": _fmt_iso(sig["decision_ts"]),
                        "entry_ts": _fmt_iso(entry_ts) if rule_chk["ok"] else None,
                        "entry_price": sig["entry_price"],
                        "effective_entry_price": ev_res["effective_entry_price"],
                        "initial_stop": sig["initial_stop"],
                        "entry_atr": sig["entry_atr"],
                        "stop_dist_atr": rule_chk["stop_dist_atr"],
                        "drift_atr": rule_chk["drift_atr"],
                        "status": status_str,
                        "exit_policy": exit_policy,
                        "exit_ts": _fmt_iso(ev_res["exit_ts"]),
                        "exit_price": ev_res["exit_price"],
                        "exit_reason": ev_res["exit_reason"],
                        "bars_held": ev_res["bars_held"],
                        "risk_pct": risk_pct,
                        "risk_amount": round(risk_amt, 4),
                        "gross_r": ev_res["gross_r"],
                        "cost_drag_r": ev_res["cost_drag_r"],
                        "net_r": ev_res["net_r"],
                        "unrealized_r": ev_res["unrealized_r"],
                        "pnl_quote": round(pnl_quote, 4),
                        "pnl_try": round(pnl_try, 4) if pnl_try is not None else None,
                        "net_r_try": round(net_r_try, 6) if net_r_try is not None else None,
                        "pnl_usd": round(pnl_usd, 4) if pnl_usd is not None else None,
                        "net_r_usd": round(net_r_usd, 6) if net_r_usd is not None else None,
                        "usdtry_rate": usdtry_rate,
                        "ml1_skor": round(ml1_skor, 6) if ml1_skor is not None else None,
                        "features": f_clean,
                    }
                    if tier == "shadow":
                        shadow_rows.append(v_row)
                    else:
                        hidden_rows.append(v_row)

            # ------------------------------------------------------------------
            # Main Katmanı: kronolojik bar gruplaması, tek pozisyon + bildirim birleştirme
            # ------------------------------------------------------------------
            if not enriched_main:
                continue

            buckets_by_ts: dict[datetime, list[dict[str, Any]]] = {}
            for em in enriched_main:
                buckets_by_ts.setdefault(em["decision_ts"], []).append(em)

            open_until_ts: datetime | None = None  # None: pozisyon açık ve kapanmamış; > ts: o zamana kadar açık
            has_unclosed_open = False
            pair_name = to_legacy_symbol_rules(meta).pair

            for dts in sorted(buckets_by_ts.keys()):
                bucket = buckets_by_ts[dts]
                bucket.sort(key=lambda x: (main_rank.get(x["short_strategy_id"], 99), x["timeframe"]))

                valid_sigs: list[dict[str, Any]] = []
                for em in bucket:
                    rc = em["rule_check"]
                    if not rc["ok"]:
                        skip_r = "stop_width" if rc["status"] == "min_risk_rejected" else "other"
                        veto_r = "late_entry_rejected" if rc["status"] == "late_entry_rejected" else rc["reason"]
                        main_skipped_count += 1
                        main_decisions.append(
                            {
                                "meta": meta,
                                "pair": pair_name,
                                "em": em,
                                "final_action": "skipped",
                                "skip_reason": skip_r,
                                "veto_reason": veto_r,
                                "entry": None,
                                "exit": None,
                            }
                        )
                    else:
                        valid_sigs.append(em)

                if not valid_sigs:
                    continue

                is_open_now = has_unclosed_open or (open_until_ts is not None and open_until_ts > dts)
                if one_pos_per_inst and is_open_now:
                    for em in valid_sigs:
                        main_skipped_count += 1
                        main_decisions.append(
                            {
                                "meta": meta,
                                "pair": pair_name,
                                "em": em,
                                "final_action": "skipped",
                                "skip_reason": "max_positions",
                                "veto_reason": "one_position_per_instrument",
                                "entry": None,
                                "exit": None,
                            }
                        )
                    continue

                # Kazanan ana stratejiyi seç (varsa ML1 puanı en yüksek, yoksa main sırası)
                winner = max(
                    valid_sigs,
                    key=lambda x: (
                        x["ml1_skor"] if x["ml1_skor"] is not None else -1.0,
                        -main_rank.get(x["short_strategy_id"], 99),
                    ),
                )

                tf = winner["timeframe"]
                ltf_bars = bars_by_tf[tf]
                ev_res = _evaluate_trade_lifecycle(
                    sig=winner,
                    exit_policy=winner["exit_policy"],
                    ltf_bars=ltf_bars,
                    ema20_seq=ema20_by_tf[tf],
                    atr14_seq=atr14_by_tf[tf],
                    hl_seq=hl_by_tf[tf],
                    lh_seq=lh_by_tf[tf],
                    cost=get_market_cost_profile(winner["market"])[0],
                    entry_price_override=winner["delayed_price"],
                )

                risk_pct = float(winner["risk_pct"])
                risk_amt = max(1e-6, wallet_equity * risk_pct)
                eff_entry = float(ev_res["effective_entry_price"])
                stop_dist = max(abs(eff_entry - float(winner["initial_stop"])), EPS)
                qty = risk_amt / (stop_dist * float(meta.contract_multiplier))
                notional = qty * eff_entry * float(meta.contract_multiplier)
                leverage = 3 if meta.instrument_type == InstrumentType.CRYPTO_PERPETUAL else 1
                margin = notional / leverage
                fee_rate = get_market_cost_profile(winner["market"])[0].fee_bps_per_side / 10_000.0
                fee_entry = notional * fee_rate

                entry_ts = winner["entry_ts"]
                if ev_res["closed"] and ev_res["exit_ts"] is not None and ev_res["exit_ts"] < entry_ts:
                    entry_ts = winner["decision_ts"] + timedelta(seconds=3)

                entry_payload = {
                    "entry_ts": entry_ts,
                    "entry_price": eff_entry,
                    "qty": qty,
                    "leverage": leverage,
                    "fee_entry": fee_entry,
                    "risk_amount": risk_amt,
                    "notional": notional,
                    "margin": margin,
                }

                exit_payload: dict[str, Any] | None = None
                if ev_res["closed"] and ev_res["exit_ts"] is not None and ev_res["exit_price"] is not None:
                    exit_px = float(ev_res["exit_price"])
                    fee_exit = qty * exit_px * float(meta.contract_multiplier) * fee_rate
                    # Kısmi çıkışlarda Ledger realized_pnl ile net_r'nin uyuşması için çıkış fiyatını dengele
                    if ev_res["partial_taken"]:
                        sgn = 1.0 if winner["direction"] == "long" else -1.0
                        target_realized = ev_res["net_r"] * risk_amt
                        # realized = qty*(px - eff_entry)*sgn - fee_entry - fee_exit
                        cand_px = eff_entry + sgn * (target_realized + fee_entry + fee_exit) / max(qty, EPS)
                        if cand_px > 0 and math.isfinite(cand_px):
                            exit_px = cand_px
                            fee_exit = qty * exit_px * float(meta.contract_multiplier) * fee_rate

                    sgn = 1.0 if winner["direction"] == "long" else -1.0
                    realized_quote = qty * (exit_px - eff_entry) * sgn - fee_entry - fee_exit
                    ledger_reason = EXIT_REASON_TO_LEDGER.get(ev_res["exit_reason"], "other")
                    if "stop" in ev_res["exit_reason"] and winner["exit_policy"] in ("EX-B", "EX-C", "EX-F"):
                        ledger_reason = "trail_stop"

                    exit_payload = {
                        "exit_ts": ev_res["exit_ts"],
                        "exit_price": exit_px,
                        "exit_reason": ledger_reason,
                        "fee_exit": fee_exit,
                        "leg_exit_price": float(ev_res["exit_price"]),
                        "realized_quote": realized_quote,
                        "net_r": ev_res["net_r"],
                    }
                    open_until_ts = ev_res["exit_ts"]
                    has_unclosed_open = False
                    main_closed_count += 1
                    closed_by_tf[tf] = closed_by_tf.get(tf, 0) + 1

                    usdtry_r = winner["usdtry_rate"]
                    if market == "bist":
                        bist_pnl_try_total += realized_quote
                        if usdtry_r is not None and bist_pnl_usd_total is not None:
                            bist_pnl_usd_total += realized_quote / usdtry_r
                            wallet_equity += realized_quote / usdtry_r
                    else:
                        wallet_equity += realized_quote
                    equity_hwm = max(equity_hwm, wallet_equity)
                else:
                    open_until_ts = None
                    has_unclosed_open = True
                    main_open_count += 1

                    mark = float(ev_res["last_mark"])
                    sgn = 1.0 if winner["direction"] == "long" else -1.0
                    unreal_quote = sgn * (mark - eff_entry) * qty
                    usdtry_r = winner["usdtry_rate"]
                    if market == "bist":
                        unreal_usd = (unreal_quote / usdtry_r) if usdtry_r is not None else None
                        notional_usd = (qty * mark / usdtry_r) if usdtry_r is not None else None
                    else:
                        unreal_usd = unreal_quote
                        notional_usd = qty * mark
                    if unreal_usd is not None:
                        total_unrealized_usd += unreal_usd - fee_entry

                    open_positions_status.append(
                        {
                            "pair": pair_name,
                            "instrument_id": meta.instrument_id,
                            "side": winner["direction"],
                            "qty": round(qty, 8),
                            "entry_price": round(eff_entry, 6),
                            "stop": round(float(ev_res["active_stop"]), 6),
                            "mark": round(mark, 6),
                            "notional_usd": round(notional_usd, 4) if notional_usd is not None else None,
                            "unrealized_pnl_usd": round(unreal_usd, 4) if unreal_usd is not None else None,
                            "unrealized_pnl_try": round(unreal_quote, 4) if market == "bist" else None,
                            "unrealized_pct": round((sgn * (mark - eff_entry) / eff_entry) * 100.0, 4) if eff_entry > 0 else None,
                            "fee_paid_entry": round(fee_entry, 6),
                            "asset_class": panel_asset_class(market),
                            "quote_currency": meta.quote_currency.value,
                            "strategy_id": winner["short_strategy_id"],
                            "exit_policy": winner["exit_policy"],
                            "usdtry_rate": usdtry_r,
                            "_entry_ts": _fmt_iso(entry_ts),
                        }
                    )

                main_decisions.append(
                    {
                        "meta": meta,
                        "pair": pair_name,
                        "em": winner,
                        "final_action": "entered",
                        "skip_reason": None,
                        "veto_reason": None,
                        "entry": entry_payload,
                        "exit": exit_payload,
                        "status_pos_ref": open_positions_status[-1] if exit_payload is None else None,
                    }
                )

                # Aynı bardaki diğer ana sinyaller -> tek pozisyon kuralı gereği defterde skipped, bildirimde birleştirilir
                for em in valid_sigs:
                    if em is winner:
                        continue
                    main_skipped_count += 1
                    main_decisions.append(
                        {
                            "meta": meta,
                            "pair": pair_name,
                            "em": em,
                            "final_action": "skipped",
                            "skip_reason": "arm_conflict",
                            "veto_reason": "same_bar_merged",
                            "merged_into": winner["signal_id"],
                            "entry": None,
                            "exit": None,
                        }
                    )

                # Bildirim birleştirme (merge_same_bar_notifications=True -> aynı barda TEK bildirim)
                if merge_same_bar:
                    groups = group_multi_strategy_signals(valid_sigs)
                    grp = groups[0]
                    ts_r21 = build_r21_timestamps(
                        bar_close_ts=dts,
                        timeframe=winner["timeframe"],
                        notification_sent_ts=run_now,
                        virtual_entry_ts=entry_ts,
                    )
                    stop_dist_w = abs(winner["entry_price"] - winner["initial_stop"])
                    dry_payload = format_dry_run_telegram(
                        stage=NotificationStage.ENTRY_READY,
                        instrument_id=meta.instrument_id,
                        strategy_id=",".join(grp.strategy_ids),
                        strategy_version="2.1.0",
                        timeframe=winner["timeframe"],
                        direction=winner["direction"],
                        signal_close=winner["entry_price"],
                        initial_stop=winner["initial_stop"],
                        entry_zone=(winner["entry_price"] - 0.15 * stop_dist_w, winner["entry_price"] + 0.25 * stop_dist_w),
                        exit_policy=winner["exit_policy"],
                        timestamps=ts_r21,
                        reason=f"merged_{len(valid_sigs)}_signals:{grp.relation}",
                        group_id=grp.group_id,
                    )
                    main_notifications.append(
                        {
                            "schema": "main_notification/1",
                            "group_id": grp.group_id,
                            "instrument_id": meta.instrument_id,
                            "market": market,
                            "decision_ts": _fmt_iso(dts),
                            "relation": grp.relation,
                            "strategy_ids": list(grp.strategy_ids),
                            "short_strategy_ids": [short_strategy_id(s) for s in grp.strategy_ids],
                            "signal_ids": list(grp.signal_ids),
                            "selected_signal_id": winner["signal_id"],
                            "selected_strategy_id": winner["short_strategy_id"],
                            "merged_count": len(valid_sigs),
                            "ml1_skor": winner["ml1_skor"],
                            "bist_dual_currency": (
                                {
                                    "currency": "TRY",
                                    "usdtry_rate": winner["usdtry_rate"],
                                }
                                if market == "bist"
                                else None
                            ),
                            "payload": dry_payload,
                        }
                    )
                else:
                    for em in valid_sigs:
                        ts_r21 = build_r21_timestamps(bar_close_ts=dts, timeframe=em["timeframe"], notification_sent_ts=run_now)
                        dry_payload = format_dry_run_telegram(
                            stage=NotificationStage.ENTRY_READY,
                            instrument_id=meta.instrument_id,
                            strategy_id=em["short_strategy_id"],
                            strategy_version="2.1.0",
                            timeframe=em["timeframe"],
                            direction=em["direction"],
                            signal_close=em["entry_price"],
                            initial_stop=em["initial_stop"],
                            entry_zone=(em["entry_price"], em["entry_price"]),
                            exit_policy=em["exit_policy"],
                            timestamps=ts_r21,
                            reason="single",
                        )
                        main_notifications.append(
                            {
                                "schema": "main_notification/1",
                                "group_id": None,
                                "instrument_id": meta.instrument_id,
                                "market": market,
                                "decision_ts": _fmt_iso(dts),
                                "relation": "SINGLE",
                                "strategy_ids": [em["strategy_id"]],
                                "short_strategy_ids": [em["short_strategy_id"]],
                                "signal_ids": [em["signal_id"]],
                                "selected_signal_id": em["signal_id"],
                                "selected_strategy_id": em["short_strategy_id"],
                                "merged_count": 1,
                                "ml1_skor": em["ml1_skor"],
                                "payload": dry_payload,
                            }
                        )
    finally:
        db.close()

    total_equity = wallet_equity + total_unrealized_usd
    equity_hwm = max(equity_hwm, total_equity)
    now_iso = _fmt_iso(run_now) or ""

    ozet_doc = _build_shadow_ozet_json(
        shadow_strategies=shadow_strategies,
        shadow_rows=shadow_rows,
        has_ml1_model=has_ml1_model,
        now=run_now,
    )
    durum_doc = _build_ml1_durum_json(
        main_closed_count=main_closed_count,
        shadow_closed_count=sum(1 for r in shadow_rows if r["status"] == "closed"),
        closed_by_tf=closed_by_tf,
        has_ml1_model=has_ml1_model,
        ml1_threshold=ml1_threshold,
        now=run_now,
    )

    # 4. Kalıcı 3 katmanlı kayıt (--dry-run iken diske yazmaz)
    if not dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)
        ledger_path = out_dir / "ledger.sqlite"
        led = L.open_ledger(str(ledger_path), "learner", clock=lambda: run_now)
        try:
            try:
                pvid = led.get_active_params().version_id
            except L.LedgerStateError:
                pvid = led.init_params(DEFAULT_LEDGER_PARAMS, reason="faz_h_paper_runner")

            existing_trades = led.list_closed_trades(limit=L.Ledger.LIST_CLOSED_MAX) + led.list_open_trades()
            existing_by_did = {t.decision_id: t for t in existing_trades}
            next_tid = max((t.trade_id for t in existing_trades), default=0) + 1

            for rec in main_decisions:
                em = rec["em"]
                meta = rec["meta"]
                market = em["market"]
                entry = rec["entry"]
                exit_p = rec["exit"]
                rc = em["rule_check"]

                feats: dict[str, Any] = {
                    "stop_dist_atr": float(rc["stop_dist_atr"]) if rc["stop_dist_atr"] > 0 else 0.01,
                    "atr_4h": float(em["entry_atr"]),
                    "atr_1h": float(em["entry_atr"]),
                    "strategy_id": em["strategy_id"],
                    "exit_policy": em["exit_policy"],
                    "instrument_id": meta.instrument_id,
                    "quote_currency": meta.quote_currency.value,
                    "drift_atr": float(rc["drift_atr"]),
                }
                if em["ml1_skor"] is not None:
                    feats["ml1_skor"] = round(float(em["ml1_skor"]), 6)
                    feats["ml1_esik"] = ml1_threshold
                    feats["ml1_neden"] = "suzme"
                else:
                    feats["ml1_neden"] = "ogrenme"

                if rc["status"] == "late_entry_rejected":
                    feats["late_entry_rejected"] = True
                if rec.get("merged_into"):
                    feats["same_bar_merged"] = True
                    feats["merged_into"] = str(rec["merged_into"])

                if market == "bist":
                    feats["bist_currency"] = "TRY"
                    feats["usdtry_rate"] = em["usdtry_rate"]
                    feats["bist_usd_policy"] = exit_policies_map[em["short_strategy_id"]]["bist_usd"]
                    if exit_p is not None:
                        feats["pnl_try"] = round(float(exit_p["realized_quote"]), 4)
                        feats["net_r_try"] = round(float(exit_p["net_r"]), 6)
                        if em["usdtry_rate"] is not None:
                            feats["pnl_usd"] = round(float(exit_p["realized_quote"]) / float(em["usdtry_rate"]), 4)
                            feats["net_r_usd"] = round(float(exit_p["net_r"]), 6)
                        else:
                            feats["pnl_usd"] = None
                            feats["net_r_usd"] = None

                # R2.1 F01-F26 özet anahtarları (16 KiB sınırının çok altında)
                for fid, val in em["f_r21"].items():
                    if val is not None:
                        feats[fid.lower()] = round(val, 6) if isinstance(val, float) else val

                girildi = rec["final_action"] == "entered"
                ev = L.DecisionEvent(
                    bar_close_ts=_snap_15m(em["decision_ts"]),
                    trigger_tf=em["timeframe"],
                    pair=rec["pair"],
                    side=em["direction"],
                    setup=em["short_strategy_id"],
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
                    veto_reason=rec["veto_reason"],
                    risk_allowed=True if girildi else None,
                    risk_reason="ok" if girildi else None,
                    size_qty=float(entry["qty"]) if girildi else None,
                    size_notional=float(entry["notional"]) if girildi else None,
                    size_margin=float(entry["margin"]) if girildi else None,
                    size_risk_amount=float(entry["risk_amount"]) if girildi else None,
                    leverage=int(entry["leverage"]) if girildi else None,
                    final_action=rec["final_action"],
                    skip_reason=rec["skip_reason"],
                    ml_score=round(float(em["ml1_skor"]), 6) if em["ml1_skor"] is not None else None,
                    arm_id=f"{em['short_strategy_id']}@{em['timeframe']}",
                    session_tag="open",
                    source="arm",
                )
                try:
                    did = led.record_decision(ev)
                except L.LedgerConflictError:
                    continue

                if girildi and entry is not None:
                    prev_t = existing_by_did.get(did)
                    if prev_t is None:
                        tid = next_tid
                        next_tid += 1
                        led.record_trade_entry(
                            L.TradeEntry(
                                trade_id=tid,
                                decision_id=did,
                                entry_ts=entry["entry_ts"],
                                entry_price=float(entry["entry_price"]),
                                qty=float(entry["qty"]),
                                leverage=int(entry["leverage"]),
                                fee_entry=float(entry["fee_entry"]),
                            )
                        )
                    else:
                        tid = prev_t.trade_id
                    if exit_p is not None and (prev_t is None or prev_t.exit_ts is None):
                        led.record_trade_exit(
                            L.TradeExit(
                                trade_id=tid,
                                exit_ts=exit_p["exit_ts"],
                                exit_price=float(exit_p["exit_price"]),
                                exit_reason=exit_p["exit_reason"],
                                planned_exit=None,
                                fee_exit=float(exit_p["fee_exit"]),
                                funding_paid=0.0,
                                leg_exit_price=float(exit_p["leg_exit_price"]),
                            )
                        )
                    elif exit_p is None and rec.get("status_pos_ref") is not None:
                        rec["status_pos_ref"]["trade_id"] = tid
        finally:
            led.close()

        # status.json (Pano A'nın okuduğu biçim)
        clean_open_pos = []
        for idx_p, pos in enumerate(open_positions_status, start=1):
            p_copy = {k: v for k, v in pos.items() if not k.startswith("_")}
            p_copy.setdefault("trade_id", idx_p)
            clean_open_pos.append(p_copy)

        status_doc = {
            "schema": "engine-status/1",
            "bot": "learner",
            "mode": "paper",
            "pid": os.getpid(),
            "started_at": _fmt_z(started_at),
            "loop_at": _fmt_z(run_now),
            "trigger_tf": "4h",
            "param_version_id": pvid,
            "strategy": {"name": "faz_h_paper_32", "version": "1.0.0"},
            "entries_open": True,
            "gate": {"ok": True, "code": "ok"},
            "kill": False,
            "kill_state": "off",
            "entries_blocked_reason": None,
            "dry_run": True,
            "live_execution_disabled": True,
            "holdout_cutoff_utc": "2026-05-01T00:00:00Z",
            "wallet": round(wallet_equity, 4),
            "equity": round(total_equity, 4),
            "day_start_equity": round(equity_start, 4),
            "equity_hwm": round(equity_hwm, 4),
            "open_positions": clean_open_pos,
            "unrealized_pnl_usd": round(total_unrealized_usd, 4),
            "mark_ts": _fmt_z(run_now),
            "open_trade_ids": [p["trade_id"] for p in clean_open_pos],
            "counters": {
                "main_entered": main_closed_count + main_open_count,
                "main_closed": main_closed_count,
                "main_open": main_open_count,
                "main_skipped": main_skipped_count,
                "late_entry_rejected": late_entry_rejected_count,
                "min_risk_rejected": min_risk_rejected_count,
                "shadow_total": len(shadow_rows),
                "hidden_archive_total": len(hidden_rows),
            },
            "risk_ladder": {"effective_risk": risk_pct_by_market["crypto"]},
            "bist_currency_summary": {
                "pnl_try": round(bist_pnl_try_total, 4),
                "pnl_usd": round(bist_pnl_usd_total, 4) if bist_pnl_usd_total is not None else None,
                "usdtry_override": usdtry,
            },
        }
        _atomic_write_json(out_dir / "status.json", status_doc)

        # notifications_main.jsonl (yalnız main katmanı)
        notif_path = out_dir / "notifications_main.jsonl"
        notif_lines = [json.dumps(_sanitize_json(n), ensure_ascii=False) for n in main_notifications]
        notif_path.write_text(("\n".join(notif_lines) + "\n") if notif_lines else "", encoding="utf-8")

        # shadow katmanı -> olcum/ozet.json + ml1_ogren/durum.json + shadow_trades.sqlite
        _atomic_write_json(out_dir / "olcum" / "ozet.json", ozet_doc)
        _atomic_write_json(out_dir / "ml1_ogren" / "durum.json", durum_doc)
        _write_virtual_sqlite(
            out_dir / "shadow_trades.sqlite",
            table_name="shadow_trades",
            rows=shadow_rows,
            now_iso=now_iso,
        )

        # hidden_archive katmanı -> yalnızca hidden_archive.sqlite (bildirim yok, ana ekranda görünmez)
        _write_virtual_sqlite(
            out_dir / "hidden_archive.sqlite",
            table_name="hidden_archive_trades",
            rows=hidden_rows,
            now_iso=now_iso,
        )

    return _sanitize_json(
        {
            "schema": "faz_h_paper_runner/1",
            "dry_run": bool(dry_run),
            "live_execution_disabled": True,
            "holdout_cutoff_utc": "2026-05-01T00:00:00Z",
            "run_at_utc": now_iso,
            "instruments_scanned": len(instruments),
            "ml1_model_loaded": has_ml1_model,
            "main": {
                "strategies": main_strategies,
                "decisions": len(main_decisions),
                "entered": main_closed_count + main_open_count,
                "closed": main_closed_count,
                "open": main_open_count,
                "skipped": main_skipped_count,
                "notifications": len(main_notifications),
            },
            "shadow": {
                "strategies": shadow_strategies,
                "total": len(shadow_rows),
                "closed": sum(1 for r in shadow_rows if r["status"] == "closed"),
                "open": sum(1 for r in shadow_rows if r["status"] == "open"),
            },
            "hidden_archive": {
                "strategies": hidden_strategies,
                "total": len(hidden_rows),
                "closed": sum(1 for r in hidden_rows if r["status"] == "closed"),
                "open": sum(1 for r in hidden_rows if r["status"] == "open"),
            },
            "rules": {
                "risk_pct_by_market": risk_pct_by_market,
                "min_risk_atr": min_risk_atr,
                "late_entry_max_drift_atr": late_entry_max_drift_atr,
                "one_position_per_instrument": one_pos_per_inst,
                "merge_same_bar_notifications": merge_same_bar,
                "late_entry_rejected_count": late_entry_rejected_count,
                "min_risk_rejected_count": min_risk_rejected_count,
            },
            "out_dir": str(out_dir),
        }
    )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="FAZ H 32-Strateji Kağıt Koşucusu (Main / Shadow / Hidden Archive)")
    p.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    p.add_argument("--paper-strategies", type=Path, default=DEFAULT_PAPER_STRATEGIES_PATH)
    p.add_argument("--bars-db", type=Path, default=DEFAULT_BARS_DB_PATH)
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    p.add_argument("--ml1-model", type=Path, default=None)
    p.add_argument("--usdtry", type=float, default=None)
    p.add_argument("--equity", type=float, default=2000.0)
    p.add_argument("--scan-bars", type=int, default=30)
    p.add_argument("--entry-delay-min", type=int, default=15)
    p.add_argument("--max-instruments", type=int, default=None)
    p.add_argument("--markets", type=str, default=None, help="Virgülle ayrılmış piyasa filtresi: crypto,bist,us,commodity")
    p.add_argument("--now", type=str, default=None, help="İsteğe bağlı ISO-8601 UTC çalışma saati")
    p.add_argument("--mode", type=str, default="paper")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--summary-json", type=Path, default=None)
    return p.parse_args(list(argv) if argv is not None else None)


def main(argv: Sequence[str] | None = None) -> dict[str, Any]:
    args = parse_args(argv)
    markets = [m.strip() for m in args.markets.split(",") if m.strip()] if args.markets else None
    now_dt = _parse_ts(args.now) if args.now else None
    summary = run_paper_runner(
        universe_path=args.universe,
        paper_strategies_path=args.paper_strategies,
        bars_db_path=args.bars_db,
        out_dir=args.out_dir,
        ml1_model_path=args.ml1_model,
        usdtry=args.usdtry,
        equity_start=args.equity,
        scan_bars=args.scan_bars,
        entry_delay_min=args.entry_delay_min,
        max_instruments=args.max_instruments,
        markets_filter=markets,
        dry_run=args.dry_run,
        now_override=now_dt,
        mode=args.mode,
    )
    if args.summary_json is not None:
        _atomic_write_json(args.summary_json, summary)
    print(json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    main()
