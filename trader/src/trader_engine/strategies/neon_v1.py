"""Neon v1 stratejisi: 2015-2026 BTC & XAU spot + HTF testlerinden gecen 4 dogrulanmis kurulum.

Kurulumlar (setups):
  - BEAR_TRAP      (a-kartlar#190.2): Yuksek hacimli sahte asagi kirilim / likidite supurme donusu (yalniz long)
  - ATR_ASYM_REV   (a-kartlar#26.4):  ATR-normalize asiri hareket sonrasi ters yonlu donus (iki yon)
  - TREND_BAR_BRK  (a-kartlar#211.2): Trend yonunde onceki mum high/low kirilimi (iki yon)
  - DARVAS_BRK     (a-kartlar#300.1): Dar bant/kutu ust kirilimi (yalniz long)

HTF kapisi: ctx.bars["4h"] uzerinden sifir-lookahead (shift(1) + ffill) trend yonu filtresi.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from types import MappingProxyType

import numpy as np
import pandas as pd

from trader_core import ledger as L
from trader_core import signals as S

from .. import arm_guard as AG
from ..bars import STARTUP_BARS, STARTUP_BARS_4H, WINDOW_4H, WINDOW_TRIGGER, tf_delta
from ..exit_policies import ExitPolicySpec
from .base import ExitPolicy, ParamSpec, StrategyContext, StrategyError, StrategyInfo, validate_table

NAME = "neon_v1"
VERSION = "1.0"
SETUPS = ("BEAR_TRAP", "ATR_ASYM_REV", "TREND_BAR_BRK", "DARVAS_BRK")
DEFAULT_EXIT_POLICIES: Mapping[str, ExitPolicySpec] = MappingProxyType({
    "BEAR_TRAP": ExitPolicySpec(mode="target", time_stop_bars=None),
    "ATR_ASYM_REV": ExitPolicySpec(mode="target", time_stop_bars=None),
    "TREND_BAR_BRK": ExitPolicySpec(mode="target", time_stop_bars=None),
    "DARVAS_BRK": ExitPolicySpec(mode="target", time_stop_bars=None),
})


def _param_specs() -> tuple[ParamSpec, ...]:
    out = []
    for name, d in L.PARAM_SPECS.items():
        out.append(ParamSpec(
            name=name,
            kind="float" if d["kind"] == "float" else "choice",
            lo=d.get("lo"),
            hi=d.get("hi"),
            choices=d.get("choices"),
            default=getattr(S.DEFAULT_SIGNAL_PARAMS, name),
        ))
    return tuple(out)


def _resolve_trigger_delta(target_index: pd.DatetimeIndex, trigger_tf: str | None) -> pd.Timedelta:
    """Trigger mumunun karar zamanina eklenen gercek zaman dilimi suresini dondurur."""
    if trigger_tf is not None:
        return pd.Timedelta(tf_delta(trigger_tf))
    if target_index.freq is not None:
        return pd.Timedelta(target_index.freq)
    if len(target_index) >= 2:
        diffs = target_index.to_series().diff().dropna()
        pos_diffs = diffs[diffs > pd.Timedelta(0)]
        if len(pos_diffs) > 0:
            return pd.Timedelta(pos_diffs.min())
    return pd.Timedelta(hours=1)


def _htf_direction(
    bars_4h: pd.DataFrame,
    target_index: pd.DatetimeIndex,
    trigger_tf: str | None = None,
) -> tuple[pd.Series, pd.Series]:
    """A10: Nedensel 4h HTF yon maskesi (4h mum yalniz kapandiktan sonra, karar zamanina gore geriye eslesir)."""
    if len(target_index) == 0 or len(bars_4h) == 0:
        empty = pd.Series(False, index=target_index, dtype=bool)
        return empty.copy(), empty.copy()
    if not bars_4h.index.is_monotonic_increasing:
        bars_4h = bars_4h.sort_index()
    c4 = bars_4h["close"].astype(float)
    ema50 = c4.ewm(span=50, adjust=False).mean()
    avail_ts = bars_4h.index + pd.Timedelta(hours=4)
    up_4h = pd.Series((c4 > ema50).to_numpy(dtype=bool), index=avail_ts)
    dn_4h = pd.Series((c4 < ema50).to_numpy(dtype=bool), index=avail_ts)
    decision_ts = target_index + _resolve_trigger_delta(target_index, trigger_tf)
    up_vals = up_4h.reindex(decision_ts, method="ffill").astype("boolean").fillna(False).to_numpy(dtype=bool)
    dn_vals = dn_4h.reindex(decision_ts, method="ffill").astype("boolean").fillna(False).to_numpy(dtype=bool)
    return (
        pd.Series(up_vals, index=target_index, dtype=bool),
        pd.Series(dn_vals, index=target_index, dtype=bool),
    )


class NeonV1Strateji:
    def __init__(self) -> None:
        self.counters: Counter = Counter()
        self._active_arms: set[str] = set(SETUPS)
        self.info = StrategyInfo(
            name=NAME,
            version=VERSION,
            setups=SETUPS,
            timeframes=("trigger", "4h"),
            allowed_trigger_tfs=("15m", "1h"),
            warmup_bars={"1h": STARTUP_BARS["1h"], "15m": STARTUP_BARS["15m"], "4h": STARTUP_BARS_4H},
            window_bars={"1h": WINDOW_TRIGGER["1h"], "15m": WINDOW_TRIGGER["15m"], "4h": WINDOW_4H},
            min_contiguous={"trigger": 20, "4h": 150},
            param_specs=_param_specs(),
            paper_allowed=True,
        )

    def set_arms(self, arms: Iterable[str]) -> None:
        chosen = {str(a) for a in arms}
        bad = chosen - set(SETUPS)
        if bad:
            raise StrategyError("unknown_arm", f"bilinmeyen kurulumlar: {sorted(bad)}")
        if not chosen:
            raise StrategyError("empty_arms", "en az bir kurulum secilmeli")
        self._active_arms = chosen

    def label(self) -> str:
        return f"strategy:{self.info.name}@{self.info.version}"

    def validate_params(self, m: Mapping) -> Mapping:
        p = S.SignalParams.from_mapping(m)
        if p.trigger_tf not in self.info.allowed_trigger_tfs:
            raise ValueError(f"trigger_tf {p.trigger_tf!r} bu strateji icin izinli degil: {self.info.allowed_trigger_tfs}")
        return m

    def compute(self, ctx: StrategyContext) -> pd.DataFrame:
        params = S.SignalParams.from_mapping(ctx.params)
        df = ctx.bars[ctx.tf]
        bars_4h = ctx.bars["4h"]
        reg = AG.regime_series(bars_4h, params.regime_params())
        sig, _, _ = AG.core_signals(df, reg, params)
        if len(df) == 0:
            validate_table(sig, self.info, df.index)
            return sig

        o = df["open"].astype(float)
        h = df["high"].astype(float)
        l = df["low"].astype(float)
        c = df["close"].astype(float)
        v = df["volume"].astype(float) if "volume" in df.columns else pd.Series(1.0, index=df.index)
        atr = sig["atr_tf"].astype(float)

        htf_up, htf_dn = _htf_direction(bars_4h, df.index, trigger_tf=ctx.tf)

        # Ortak gostergeler (nedensel, ileriye bakmaz)
        lo20 = l.rolling(20, min_periods=20).min().shift(1)
        hi20 = h.rolling(20, min_periods=20).max().shift(1)
        vol_ma20 = v.rolling(20, min_periods=20).mean()
        hv = v > 1.5 * vol_ma20
        ema20 = c.ewm(span=20, adjust=False).mean()
        ema50 = c.ewm(span=50, adjust=False).mean()

        # 1. BEAR_TRAP (a-kartlar#190.2): yuksek hacimli destek kiriliminin 2 bar icinde geri alinmasi (yalniz long)
        brk_dn = (c < lo20) & hv
        recent_brk = brk_dn.rolling(3, min_periods=1).max().astype(bool)
        sweep_reclaim = (l < lo20) & (c > lo20) & hv
        bear_trap_l = (((c > lo20) & recent_brk.shift(1, fill_value=False)) | sweep_reclaim) & htf_up

        # 2. ATR_ASYM_REV (a-kartlar#26.4): 10 barlik ATR-normalize asiri hareket sonrasi donus
        mv_atr = (c - c.shift(10)) / atr.replace(0.0, np.nan)
        atr_rev_l = (mv_atr < -3.0) & (c > o) & htf_up
        atr_rev_s = (mv_atr > 3.0) & (c < o) & htf_dn

        # 3. TREND_BAR_BRK (a-kartlar#211.2): trend yonunde onceki mum high/low kirilimi
        t_up = ema20 > ema50
        t_dn = ema20 < ema50
        tbrk_l = t_up & (c > h.shift(1)) & (c.shift(1) <= h.shift(2)) & htf_up
        tbrk_s = t_dn & (c < l.shift(1)) & (c.shift(1) >= l.shift(2)) & htf_dn

        # 4. DARVAS_BRK (a-kartlar#300.1): dar kutu (genislik <= 5 ATR) ust kirilimi (yalniz long)
        box_hi = h.rolling(20, min_periods=20).max().shift(1)
        box_lo = l.rolling(20, min_periods=20).min().shift(1)
        box_tight = (box_hi - box_lo) <= (5.0 * atr)
        darvas_l = box_tight & (c > box_hi) & (c.shift(1) <= box_hi.shift(1)) & htf_up

        # Oncelik sirasiyla kurulum secimi (cakismada en yuksek oncelikli kol alinir)
        candidates: list[tuple[str, str, pd.Series, pd.Series]] = []
        if "BEAR_TRAP" in self._active_arms:
            candidates.append(("BEAR_TRAP", "long", bear_trap_l, l.rolling(3, min_periods=1).min()))
        if "DARVAS_BRK" in self._active_arms:
            candidates.append(("DARVAS_BRK", "long", darvas_l, box_lo))
        if "TREND_BAR_BRK" in self._active_arms:
            candidates.append(("TREND_BAR_BRK", "long", tbrk_l, l.shift(1)))
            candidates.append(("TREND_BAR_BRK", "short", tbrk_s, h.shift(1)))
        if "ATR_ASYM_REV" in self._active_arms:
            candidates.append(("ATR_ASYM_REV", "long", atr_rev_l, c - 2.0 * atr))
            candidates.append(("ATR_ASYM_REV", "short", atr_rev_s, c + 2.0 * atr))

        rr_target = max(float(params.rr_min), 2.5)
        taken = pd.Series(False, index=df.index)
        for setup_name, side, mask, raw_stop in candidates:
            fire = mask.fillna(False).astype(bool) & (~taken) & atr.notna() & (atr > 0) & (c > 0)
            if not bool(fire.any()):
                continue
            idx_fire = sig.index[fire]
            e = c.loc[idx_fire]
            a = atr.loc[idx_fire]
            st_raw = raw_stop.loc[idx_fire].fillna(e - 1.5 * a if side == "long" else e + 1.5 * a)
            # Stop mesafesini [0.5, 2.0] ATR bandina kelepcele (yanlis taraf / cok dar stop korumasi)
            dist = (e - st_raw).abs().clip(lower=S.STOP_DIST_MIN_ATR * a, upper=S.STOP_DIST_MAX_ATR * a)
            st = (e - dist) if side == "long" else (e + dist)
            tp = (e + rr_target * dist) if side == "long" else (e - rr_target * dist)

            sig.loc[idx_fire, "setup"] = setup_name
            sig.loc[idx_fire, "side"] = side
            sig.loc[idx_fire, "signal"] = True
            sig.loc[idx_fire, "skip_reason"] = None
            sig.loc[idx_fire, "planned_entry"] = e
            sig.loc[idx_fire, "planned_stop"] = st
            sig.loc[idx_fire, "planned_target"] = tp
            sig.loc[idx_fire, "rr"] = rr_target
            sig.loc[idx_fire, "stop_dist_atr"] = dist / a
            sig.loc[idx_fire, "reasons"] = f"{setup_name}|htf_4h"
            taken = taken | fire

        validate_table(sig, self.info, df.index)
        return sig

    def post_filter(self, row: pd.Series, ctx: StrategyContext) -> pd.Series:
        return row

    def default_exit_policies(self) -> Mapping[str, ExitPolicySpec]:
        return DEFAULT_EXIT_POLICIES

    def exit_policy(self) -> ExitPolicy | None:
        return None


def make_neon_v1() -> NeonV1Strateji:
    return NeonV1Strateji()
