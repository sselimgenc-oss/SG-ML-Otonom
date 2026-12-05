"""Sinyal sema/parametre cekirdegi: SIGNAL_COLUMNS, SignalParams, gosterge tablosu ve cikis yardimcilari (iz suren stop, zaman stopu).

Saf pandas/numpy; dis cerceve, risk.py ve ledger.py import edilmez. Kurulum (setup) mantigi YOKTUR: sifirdan baslangic, yeni stratejiler
eklenecek. Ileriye bakmaz: satir t yalnizca 0..t satirlarina baglidir.
"""
from __future__ import annotations

import math
import numbers
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .indicators import atr
from .regime import RegimeParams

# ---------------------------------------------------------------------------
# Sabitler (taranmaz)
# ---------------------------------------------------------------------------

ATR_LEN = 14
STOP_LOOKBACK = 5
BODY_RATIO_MIN = 0.5
WICK_RATIO_MIN = 0.5
STOP_DIST_MIN_ATR = 0.5
STOP_DIST_MAX_ATR = 2.0
TRAIL_START_R = 1.0
TIME_STOP_BARS = 48
EPS = 1e-9

SIDES = ("long", "short")

SIGNAL_COLUMNS = [
    "setup", "side", "signal", "skip_reason",
    "planned_entry", "planned_stop", "planned_target", "rr", "stop_dist_atr",
    "atr_tf", "atr_4h", "atr_ratio",
    "regime", "rh", "rl", "rh_touches", "rl_touches",
    "ema_value", "body_ratio", "wick_ratio", "edge_dist_atr", "pullback_ema",
    "reasons",
]

_REGIME_COLUMNS = ["regime", "rh", "rl", "rh_touches", "rl_touches", "atr", "atr_ratio"]


# ---------------------------------------------------------------------------
# Yardimcilar
# ---------------------------------------------------------------------------

def _num(x, name: str = "deger") -> float:
    """int/float/numbers.Real -> float; bool, None, metin, NaN, inf gecersiz."""
    if isinstance(x, bool) or not isinstance(x, numbers.Real):
        raise ValueError(f"{name} sayi olmali: {x!r}")
    v = float(x)
    if not math.isfinite(v):
        raise ValueError(f"{name} sonlu olmali: {x!r}")
    return v


def _side(side) -> str:
    if not isinstance(side, str) or side not in SIDES:
        raise ValueError(f"yon 'long' veya 'short' olmali: {side!r}")
    return side


# ---------------------------------------------------------------------------
# Parametreler
# ---------------------------------------------------------------------------

_FLOAT_SPECS = {
    "range_width_atr": (3.0, 6.0),
    "vol_ratio_max": (1.25, 2.0),
    "edge_zone_atr": (0.15, 0.50),
    "stop_buffer_atr": (0.1, 1.0),
    "trail_atr": (2.0, 4.0),
    "range_target_frac": (0.5, 1.0),
    "rr_min": (1.0, 2.0),
}
_PARAM_KEYS = ("range_width_atr", "vol_ratio_max", "edge_zone_atr", "pullback_ema", "stop_buffer_atr",
               "trail_atr", "range_target_frac", "rr_min", "trigger_tf")
_TRIGGER_TFS = ("1h", "15m")


@dataclass(frozen=True)
class SignalParams:
    range_width_atr: float = 4.0
    vol_ratio_max: float = 1.5
    edge_zone_atr: float = 0.25
    pullback_ema: int = 50
    stop_buffer_atr: float = 0.3
    trail_atr: float = 3.0
    range_target_frac: float = 0.75
    rr_min: float = 1.5
    trigger_tf: str = "1h"

    def __post_init__(self):
        for name, (lo, hi) in _FLOAT_SPECS.items():
            f = _num(getattr(self, name), name)
            if not (lo <= f <= hi):
                raise ValueError(f"{name} {lo}-{hi} disinda: {f}")
            object.__setattr__(self, name, f)
        pe = _num(self.pullback_ema, "pullback_ema")
        if pe not in (20.0, 50.0):
            raise ValueError(f"pullback_ema 20 veya 50 olmali: {self.pullback_ema!r}")
        object.__setattr__(self, "pullback_ema", int(pe))
        if not isinstance(self.trigger_tf, str) or self.trigger_tf not in _TRIGGER_TFS:
            raise ValueError(f"trigger_tf '1h' veya '15m' olmali: {self.trigger_tf!r}")

    @classmethod
    def from_mapping(cls, m) -> "SignalParams":
        if not isinstance(m, Mapping):
            raise ValueError("params Mapping olmali")
        keys = set(m)
        if keys != set(_PARAM_KEYS):
            missing = sorted(set(_PARAM_KEYS) - keys, key=str)
            extra = sorted((k for k in keys if k not in _PARAM_KEYS), key=str)
            raise ValueError(f"params 9 anahtar olmali; eksik={missing} fazla={extra}")
        vals = {}
        for k in _PARAM_KEYS:
            v = m[k]
            if k == "trigger_tf":
                vals[k] = v
            elif k == "pullback_ema":
                vals[k] = round(_num(v, k), 6)
            else:
                vals[k] = round(_num(v, k), 6)
        return cls(**vals)

    def regime_params(self) -> RegimeParams:
        return RegimeParams(range_width_atr=self.range_width_atr, vol_ratio_max=self.vol_ratio_max,
                            edge_zone_atr=self.edge_zone_atr)


DEFAULT_SIGNAL_PARAMS = SignalParams()


def _finite(*xs) -> bool:
    return all(isinstance(x, (int, float, np.floating, np.integer)) and math.isfinite(float(x)) for x in xs)


def _check_params(params) -> None:
    if not isinstance(params, SignalParams):
        raise ValueError("params SignalParams olmali")


# ---------------------------------------------------------------------------
# Cikis yardimcilari
# ---------------------------------------------------------------------------

def trail_stop_path(side, fill_price, initial_stop, highs, lows, atrs, trail_atr) -> pd.Series:
    """T1 iz suren stop yolu (Bolum 5.2). Monoton: stop asla geri cekilmez."""
    side = _side(side)
    fill = _num(fill_price, "fill_price")
    init = _num(initial_stop, "initial_stop")
    tr = _num(trail_atr, "trail_atr")
    hi = np.asarray(highs, dtype=float)
    lo = np.asarray(lows, dtype=float)
    at = np.asarray(atrs, dtype=float)
    if not (hi.shape == lo.shape == at.shape) or hi.ndim != 1:
        raise ValueError("highs, lows ve atrs ayni uzunlukta 1 boyutlu olmali")
    index = highs.index if isinstance(highs, pd.Series) else pd.RangeIndex(len(hi))
    R = abs(fill - init)
    out = np.empty(len(hi))
    cur = init
    if side == "long":
        hh = -np.inf
        for k in range(len(hi)):
            if not np.isnan(hi[k]):
                hh = max(hh, hi[k])
            if hh >= fill + TRAIL_START_R * R - EPS and not np.isnan(at[k]):
                cand = hh - tr * at[k]
                if cand > cur:
                    cur = cand
            out[k] = cur
    else:
        ll = np.inf
        for k in range(len(lo)):
            if not np.isnan(lo[k]):
                ll = min(ll, lo[k])
            if ll <= fill - TRAIL_START_R * R + EPS and not np.isnan(at[k]):
                cand = ll + tr * at[k]
                if cand < cur:
                    cur = cand
            out[k] = cur
    return pd.Series(out, index=index, dtype="float64")


def time_stop_due(bars_closed_since_entry, limit=TIME_STOP_BARS) -> bool:
    return bool(bars_closed_since_entry >= limit)


def target_reached(side, target, bar_high, bar_low) -> bool:
    side = _side(side)
    if side == "long":
        return bool(bar_high >= target - EPS)
    return bool(bar_low <= target + EPS)


def regime_flip_exit(side, aligned_regime) -> bool:
    side = _side(side)
    return (side == "long" and aligned_regime == "trend_down") or \
           (side == "short" and aligned_regime == "trend_up")


# ---------------------------------------------------------------------------
# compute_signals
# ---------------------------------------------------------------------------

def _check_inputs(df, regime_df, params) -> None:
    if not isinstance(df, pd.DataFrame):
        raise ValueError("df pandas.DataFrame olmali")
    if not isinstance(regime_df, pd.DataFrame):
        raise ValueError("regime_df pandas.DataFrame olmali")
    _check_params(params)
    miss = [c for c in ("open", "high", "low", "close") if c not in df.columns]
    if miss:
        raise ValueError(f"zorunlu sutun yok: {miss}")
    miss = [c for c in _REGIME_COLUMNS if c not in regime_df.columns]
    if miss:
        raise ValueError(f"regime_df sutunlari eksik: {miss}")
    if len(df) == 0 and len(regime_df) == 0:
        return
    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError("df indeksi DatetimeIndex olmali")
    if not (df.index.is_monotonic_increasing and df.index.is_unique):
        raise ValueError("df indeksi kesin artan ve tekrarsiz olmali")
    if not df.index.equals(regime_df.index):
        raise ValueError("df ve regime_df indeksleri esit olmali")


def _empty_output(index) -> pd.DataFrame:
    dt = {"setup": object, "side": object, "signal": bool, "skip_reason": object, "regime": object,
          "reasons": object, "rh_touches": "int64", "rl_touches": "int64", "pullback_ema": "int64"}
    return pd.DataFrame({c: pd.Series([], index=index, dtype=dt.get(c, "float64"))
                         for c in SIGNAL_COLUMNS})[SIGNAL_COLUMNS]


def compute_signals(df, regime_df, params=DEFAULT_SIGNAL_PARAMS) -> pd.DataFrame:
    """Gosterge tablosu (ATR + rejim sutunlari); HICBIR kurulum/sinyal uretmez (signal her satirda False). Sifirdan baslangic:
    kurulum mantigi yeni stratejilerin isidir; bu islev yalniz cikis yonetiminin ihtiyac duydugu gostergeleri saglar."""
    _check_inputs(df, regime_df, params)
    n = len(df)
    if n == 0:
        return _empty_output(df.index)
    o = pd.to_numeric(df["open"], errors="coerce").astype("float64").to_numpy()
    h = pd.to_numeric(df["high"], errors="coerce").astype("float64").to_numpy()
    lo = pd.to_numeric(df["low"], errors="coerce").astype("float64").to_numpy()
    c = pd.to_numeric(df["close"], errors="coerce").astype("float64").to_numpy()
    with np.errstate(invalid="ignore"):
        valid = (np.isfinite(o) & np.isfinite(h) & np.isfinite(lo) & np.isfinite(c)
                 & (o > 0) & (h > 0) & (lo > 0) & (c > 0) & (h >= lo)
                 & (c <= h) & (c >= lo) & (o <= h) & (o >= lo))
    clean = pd.DataFrame({"open": np.where(valid, o, np.nan), "high": np.where(valid, h, np.nan),
                          "low": np.where(valid, lo, np.nan), "close": np.where(valid, c, np.nan)},
                         index=df.index)
    nan = np.full(n, np.nan)
    out = pd.DataFrame({
        "setup": pd.Series(np.full(n, None, dtype=object), index=df.index, dtype=object),
        "side": pd.Series(np.full(n, None, dtype=object), index=df.index, dtype=object),
        "signal": np.zeros(n, dtype=bool),
        "skip_reason": pd.Series(np.full(n, None, dtype=object), index=df.index, dtype=object),
        "planned_entry": nan, "planned_stop": nan, "planned_target": nan, "rr": nan, "stop_dist_atr": nan,
        "atr_tf": atr(clean, ATR_LEN).to_numpy(), "atr_4h": regime_df["atr"].to_numpy(dtype=float),
        "atr_ratio": regime_df["atr_ratio"].to_numpy(dtype=float),
        "regime": pd.Series(regime_df["regime"].to_numpy(dtype=object), index=df.index, dtype=object),
        "rh": regime_df["rh"].to_numpy(dtype=float), "rl": regime_df["rl"].to_numpy(dtype=float),
        "rh_touches": np.nan_to_num(regime_df["rh_touches"].to_numpy(dtype=float)).astype("int64"),
        "rl_touches": np.nan_to_num(regime_df["rl_touches"].to_numpy(dtype=float)).astype("int64"),
        "ema_value": nan, "body_ratio": nan, "wick_ratio": nan, "edge_dist_atr": nan,
        "pullback_ema": np.zeros(n, dtype="int64"),
        "reasons": pd.Series(np.full(n, "", dtype=object), index=df.index, dtype=object),
    }, index=df.index)
    return out[SIGNAL_COLUMNS]
