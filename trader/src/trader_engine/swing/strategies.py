"""FAZ C — Dondurulmuş İlk 8 Swing Stratejisi ve Gerçek Motor Entegrasyonu (Bölüm 4 & 5).

R2.1 04_ILK_8_STRATEJI.md, 05_DURUM_MAKINELERI.md ve strategies_final.json ile birebir uyumludur:
- S01A (EMA20 Trend Pullback, 1H/4H -> HTF 4H/1D, EX-A)
- S01B (Filtreli EMA Trend Pullback, EMA50/EMA200 ATR ayrışması, 1H/4H -> HTF 4H/1D, EX-B)
- S02A (Sade Breakout Retest, 8 durumlu FSM, 1H/4H -> HTF 4H/1D, EX-B)
- S02B (Hacim ve Dar Aralıklı Breakout Retest, 8 durumlu FSM, Range < ATR, 1H/4H -> HTF 4H/1D, EX-B)
- S03A (Donchian Breakout DC_CLOSE / DC_HIGH_LOW, 4H/1D -> HTF 1D/1W, EX-A)
- S03B (Gerçek Darvas Box Breakout, 9 durumlu FSM, 4H/1D -> HTF 1D/1W, EX-B)
- S04A (Bollinger Volatility Squeeze ddof=0, 1H/4H -> HTF 4H/1D, EX-A)
- S05A (Weinstein Günlük Trend Referansı, 1D -> HTF 1W, EX-A)

Kritik kurallar:
- Yalnızca kapanmış ve kullanılabilir barlarla karar alınır.
- Donchian [t-N:t] tam N bardır; kırılım mumu kendi kanalına dahil edilmez.
- Retest kırılım mumunda oluşamaz; L_bo kırılım anında dondurulur; öncelik INVALIDATED > EXPIRED > ENTRY_READY.
- Darvas kutusu BOX_ACTIVE'de sabitlenir; kayan Donchian'a dönüştürülemez.
- Yapısal stop izinli mesafe dışındaysa sinyal reddedilir (yapay daraltma yasak).
- BIST nakit hisselerinde yeni short pozisyon sinyali üretilmez; NEG_TREND_ALERT ayrı olay olarak üretilir.
- FSM durumu JSON ile saklanıp restart sonrasında kaldığı yerden devam eder.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Callable, Literal, Mapping, Sequence

from ..instruments import InstrumentMetadata
from ..marketdata.adapter import MarketBar
from ..signal_only import RawTechnicalSignal, make_signal_id
from .exit_policies import ExitPolicyCode
from .features import FeatureVectorR21, LearningRecordLedger, compute_r21_features
from .indicators import (
    EPS,
    IndicatorCache,
    atr_normalized_trend_separation,
    bollinger_bands,
    ceil_tick,
    donchian_channel,
    ema,
    floor_tick,
    is_finite_num,
    percentile_threshold,
    sma,
    volume_sma,
    wilder_atr,
)
from .lifecycle import NotificationStage, build_r21_timestamps, format_dry_run_telegram

STRATEGY_VERSION = "2.1.0"


@dataclass(frozen=True)
class StrategySpec:
    strategy_id: str
    research_id: str
    name: str
    family: str
    trigger_tfs: tuple[str, ...]
    htf_map: Mapping[str, str]
    default_exit: ExitPolicyCode
    ltf_min_bars: int
    htf_min_bars: int
    max_drift_atr: float
    cooldown_bars: int
    max_reentry: int
    param_bounds: Mapping[str, tuple[float, float]]


FROZEN_8_SPECS: dict[str, StrategySpec] = {
    "S01A": StrategySpec(
        "S01A", "RADAR-01A", "Sade EMA20 Trend Pullback", "Trend Pullback — EMA",
        ("1h", "4h"), {"1h": "4h", "4h": "1d"}, "EX-A", 120, 120, 0.35, 2, 1,
        {"sl_atr_mult": (1.0, 2.5), "sl_min_atr": (0.3, 1.0), "sl_max_atr": (1.5, 3.5)},
    ),
    "S01B": StrategySpec(
        "S01B", "RADAR-01B", "Filtreli EMA Trend Pullback", "Trend Pullback — EMA",
        ("1h", "4h"), {"1h": "4h", "4h": "1d"}, "EX-B", 250, 250, 0.35, 2, 1,
        {"htf_spread_min_atr": (0.2, 1.5), "close_pos_min": (0.5, 0.85), "max_retrace_pct": (0.5, 0.85)},
    ),
    "S02A": StrategySpec(
        "S02A", "RADAR-02A", "Sade Breakout Retest", "Breakout Retest — FSM",
        ("1h", "4h"), {"1h": "4h", "4h": "1d"}, "EX-B", 120, 120, 0.35, 2, 0,
        {"bo_len": (10, 55), "retest_tol_upper_atr": (0.15, 0.6), "max_wait_bars": (5, 20)},
    ),
    "S02B": StrategySpec(
        "S02B", "RADAR-02B", "Hacim ve Dar Aralıklı Breakout Retest", "Breakout Retest — FSM",
        ("1h", "4h"), {"1h": "4h", "4h": "1d"}, "EX-B", 120, 120, 0.35, 2, 0,
        {"bo_vol_mult": (1.2, 2.5), "retest_vol_max": (0.5, 1.0), "retest_range_max_atr": (0.7, 1.2)},
    ),
    "S03A": StrategySpec(
        "S03A", "RADAR-03A", "Donchian Trend Breakout", "Trend Breakout — Donchian",
        ("4h", "1d"), {"4h": "1d", "1d": "1w"}, "EX-A", 120, 60, 0.40, 1, 1,
        {"dc_in": (15, 55), "dc_out": (5, 20), "sl_atr_mult": (1.5, 3.0)},
    ),
    "S03B": StrategySpec(
        "S03B", "RADAR-03B", "Gerçek Darvas Box Breakout", "Trend Breakout — Darvas Box FSM",
        ("4h", "1d"), {"4h": "1d", "1d": "1w"}, "EX-B", 250, 60, 0.40, 2, 1,
        {"confirm_bars": (2, 5), "min_box_bars": (3, 10), "vol_mult": (1.2, 2.5)},
    ),
    "S04A": StrategySpec(
        "S04A", "RADAR-04A", "Bollinger Volatility Squeeze Breakout", "Trend Breakout — Volatility Squeeze",
        ("1h", "4h"), {"1h": "4h", "4h": "1d"}, "EX-A", 140, 120, 0.35, 2, 0,
        {"bb_len": (15, 30), "bb_std": (1.5, 2.5), "bbw_pct": (10, 30)},
    ),
    "S05A": StrategySpec(
        "S05A", "RADAR-05A", "Weinstein Günlük Trend Referansı", "Trend Following + Pullback — Weinstein",
        ("1d",), {"1d": "1w"}, "EX-A", 120, 50, 0.40, 2, 2,
        {"w_fast": (8, 15), "w_slow": (30, 50), "d_ma": (40, 60)},
    ),
}

# 15 desteklenen strateji-zaman dilimi kombinasyonu
SUPPORTED_15_PAIRS: tuple[tuple[str, str], ...] = tuple(
    (sid, tf) for sid, sp in FROZEN_8_SPECS.items() for tf in sp.trigger_tfs
)


@dataclass(frozen=True)
class StrategyOutcome:
    strategy_id: str
    strategy_version: str
    instrument_id: str
    timeframe: str
    htf: str
    stage: NotificationStage
    direction: Literal["long", "short"] | None
    decision_ts: datetime
    signal_close: float | None = None
    initial_stop: float | None = None
    entry_zone: tuple[float, float] | None = None
    exit_policy: ExitPolicyCode | None = None
    reason: str = ""
    invalidation_reason: str = ""
    breakout_level: float | None = None
    retest_bars_waited: int | None = None
    missing_vol_flag: bool = False
    signal_bar_close_ts: datetime | None = None
    atr14: float | None = None


# =============================================================================
# 1. BREAKOUT RETEST 8 DURUMLU FSM (S02A / S02B) — PERSISTENCE DESTEKLI
# =============================================================================


@dataclass
class RetestFSMState:
    symbol: str
    timeframe: str
    strategy_id: str
    direction: Literal["long", "short"]
    state: str = "WAITING"  # WAITING | BREAKOUT_DETECTED | WAITING_RETEST | RETEST_DETECTED | CONFIRMATION | ENTRY_READY | INVALIDATED | EXPIRED
    t_bo_ts: str | None = None
    t_bo_bar_idx: int = -1
    L_bo: float | None = None
    vol_bo: float | None = None
    atr_bo: float | None = None
    bars_waited: int = 0
    retest_touched_flag: bool = False
    consec_wrong_side_closes: int = 0
    last_processed_bar_ts: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol, "timeframe": self.timeframe, "strategy_id": self.strategy_id,
            "direction": self.direction, "state": self.state, "t_bo_ts": self.t_bo_ts,
            "t_bo_bar_idx": self.t_bo_bar_idx, "L_bo": self.L_bo, "vol_bo": self.vol_bo,
            "atr_bo": self.atr_bo, "bars_waited": self.bars_waited,
            "retest_touched_flag": self.retest_touched_flag,
            "consec_wrong_side_closes": self.consec_wrong_side_closes,
            "last_processed_bar_ts": self.last_processed_bar_ts,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "RetestFSMState":
        return cls(**dict(d))


def step_retest_fsm(
    fsm: RetestFSMState,
    *,
    bar_idx: int,
    bar_ts_iso: str,
    o: float, h: float, l: float, c: float, vol: float,
    dc_hi: float, dc_lo: float, atr_t: float, vol_sma_t: float,
    htf_ok: bool,
    require_volume_and_narrow: bool = False,
    bo_vol_mult: float = 1.5,
    retest_vol_max: float = 0.85,
    retest_tol_upper_atr: float = 0.35,
    invalidation_atr: float = 0.50,
    max_wait_bars: int = 12,
    max_escape_atr: float = 3.0,
    close_pos_min: float = 0.65,
    sl_buf_atr: float = 0.50,
    sl_min_atr: float = 0.40,
    sl_max_atr: float = 2.50,
) -> tuple[str, float | None, str]:
    """Tek bar adımı. Öncelik: INVALIDATED > EXPIRED > ENTRY_READY. Aynı mumda retest yasaktır."""
    if not (is_finite_num(o) and is_finite_num(h) and is_finite_num(l) and is_finite_num(c) and is_finite_num(atr_t)) or atr_t <= 0:
        return "WAITING", None, "invalid_bar_or_zero_atr"

    fsm.last_processed_bar_ts = bar_ts_iso

    # Terminal durumlar bir sonraki barda WAITING'e döner
    if fsm.state in ("ENTRY_READY", "INVALIDATED", "EXPIRED"):
        fsm.state = "WAITING"
        fsm.L_bo = None
        fsm.t_bo_bar_idx = -1
        fsm.bars_waited = 0
        fsm.retest_touched_flag = False
        fsm.consec_wrong_side_closes = 0

    if fsm.state == "WAITING":
        if not htf_ok or not is_finite_num(dc_hi) or not is_finite_num(dc_lo):
            return "WAITING", None, "htf_or_channel_not_ready"
        vol_ok = True
        if require_volume_and_narrow:
            if not is_finite_num(vol_sma_t) or vol_sma_t <= 0 or vol <= 0:
                return "WAITING", None, "missing_volume_for_s02b"
            vol_ok = vol >= bo_vol_mult * vol_sma_t
        bo_hit = (c > dc_hi) if fsm.direction == "long" else (c < dc_lo)
        if bo_hit and vol_ok:
            fsm.L_bo = dc_hi if fsm.direction == "long" else dc_lo
            fsm.t_bo_bar_idx = bar_idx
            fsm.t_bo_ts = bar_ts_iso
            fsm.vol_bo = vol
            fsm.atr_bo = atr_t
            fsm.bars_waited = 0
            fsm.retest_touched_flag = False
            fsm.consec_wrong_side_closes = 0
            # Kırılım mumunda retest YASAK -> WAITING_RETEST durumuna geç
            fsm.state = "WAITING_RETEST"
            return "BREAKOUT_DETECTED", None, "breakout_level_frozen"
        return "WAITING", None, "no_breakout"

    # WAITING_RETEST (t >= t_bo + 1 zorunlu; kayan pencere + restart sonrasi zaman damgasiyla guvenli)
    if fsm.L_bo is None or (fsm.t_bo_ts is not None and bar_ts_iso == fsm.t_bo_ts) or (
        fsm.t_bo_ts is None and bar_idx <= fsm.t_bo_bar_idx
    ):
        return "WAITING_RETEST", None, "same_bar_retest_forbidden"

    if bar_idx > fsm.t_bo_bar_idx:
        fsm.bars_waited = max(fsm.bars_waited + 1, bar_idx - fsm.t_bo_bar_idx)
    else:
        fsm.bars_waited += 1
    L_bo = fsm.L_bo

    # Ardışık ters tarafta kapanış sayacı
    wrong_side = (c < L_bo) if fsm.direction == "long" else (c > L_bo)
    fsm.consec_wrong_side_closes = (fsm.consec_wrong_side_closes + 1) if wrong_side else 0

    # ÖNCELİK 1: INVALIDATED
    inv_price = (c < L_bo - invalidation_atr * atr_t) if fsm.direction == "long" else (c > L_bo + invalidation_atr * atr_t)
    if inv_price or fsm.consec_wrong_side_closes >= 2:
        fsm.state = "INVALIDATED"
        return "INVALIDATED", None, "invalidation_price_or_two_wrong_closes"

    # ÖNCELİK 2: EXPIRED
    escaped = (
        (not fsm.retest_touched_flag)
        and ((h > L_bo + max_escape_atr * atr_t) if fsm.direction == "long" else (l < L_bo - max_escape_atr * atr_t))
    )
    if fsm.bars_waited > max_wait_bars or escaped:
        fsm.state = "EXPIRED"
        return "EXPIRED", None, "retest_timeout_or_escape"

    # ÖNCELİK 3: RETEST_DETECTED -> CONFIRMATION -> ENTRY_READY
    touched = (l <= L_bo + retest_tol_upper_atr * atr_t) if fsm.direction == "long" else (h >= L_bo - retest_tol_upper_atr * atr_t)
    if not touched:
        return "WAITING_RETEST", None, "waiting_for_retest_touch"

    fsm.retest_touched_flag = True
    rng = max(h - l, EPS)
    if require_volume_and_narrow:
        if not is_finite_num(vol_sma_t) or vol_sma_t <= 0 or vol <= 0:
            return "RETEST_DETECTED", None, "s02b_missing_volume"
        if vol >= retest_vol_max * vol_sma_t:
            return "RETEST_DETECTED", None, "s02b_retest_volume_too_high"
        if (h - l) >= atr_t:
            return "RETEST_DETECTED", None, "s02b_retest_range_not_narrow"
        close_pos = ((c - l) / rng) if fsm.direction == "long" else ((h - c) / rng)
        confirm = ((c > L_bo) if fsm.direction == "long" else (c < L_bo)) and (close_pos >= close_pos_min)
    else:
        confirm = (c > L_bo and c > o) if fsm.direction == "long" else (c < L_bo and c < o)

    if not confirm:
        return "RETEST_DETECTED", None, "retest_touched_unconfirmed"

    # Yapısal stop kontrolü (yapay daraltma YASAK)
    sl = min(l, L_bo - sl_buf_atr * atr_t) if fsm.direction == "long" else max(h, L_bo + sl_buf_atr * atr_t)
    dist = (c - sl) if fsm.direction == "long" else (sl - c)
    if dist < sl_min_atr * atr_t or dist > sl_max_atr * atr_t:
        return "CONFIRMATION", None, "stop_distance_out_of_bounds"

    fsm.state = "ENTRY_READY"
    return "ENTRY_READY", sl, "retest_confirmed_entry_ready"


# =============================================================================
# 2. GERÇEK DARVAS BOX 9 DURUMLU FSM (S03B) — PERSISTENCE DESTEKLI
# =============================================================================


@dataclass
class DarvasFSMState:
    symbol: str
    timeframe: str
    direction: Literal["long", "short"]
    state: str = "WAITING"  # WAITING | BOX_TOP_CANDIDATE | BOX_TOP_CONFIRMED | BOX_BOTTOM_CANDIDATE | BOX_BOTTOM_CONFIRMED | BOX_ACTIVE | BREAKOUT | INVALIDATED | NEW_BOX
    cand_top: float | None = None
    cand_bot: float | None = None
    top_hold: int = 0
    bot_hold: int = 0
    frozen_top: float | None = None
    frozen_bottom: float | None = None
    box_start_idx: int = -1
    box_bars_held: int = 0
    last_processed_bar_ts: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "DarvasFSMState":
        data = dict(d)
        data.setdefault("box_bars_held", 0)
        return cls(**data)


def step_darvas_fsm(
    fsm: DarvasFSMState,
    *,
    bar_idx: int,
    bar_ts_iso: str,
    h: float, l: float, c: float, vol: float,
    prev_L_high: float, prev_L_low: float,
    ema200_t: float, atr_t: float, vol_sma_t: float,
    confirm_bars: int = 3,
    min_box_bars: int = 4,
    box_min_atr: float = 0.8,
    box_max_atr: float = 4.0,
    vol_mult: float = 1.5,
    sl_min_atr: float = 0.5,
    sl_max_atr: float = 3.0,
) -> tuple[str, float | None, str]:
    """9 durumlu klasik Darvas Box FSM (Long ve ters Short); BOX_ACTIVE sınırları sabitlenir."""
    if not (is_finite_num(h) and is_finite_num(l) and is_finite_num(c) and is_finite_num(atr_t)) or atr_t <= 0:
        return fsm.state, None, "invalid_bar_or_zero_atr"
    fsm.last_processed_bar_ts = bar_ts_iso

    if fsm.state == "BREAKOUT":
        fsm.state = "NEW_BOX"
        fsm.frozen_top = None
        fsm.frozen_bottom = None
        fsm.cand_top = h if fsm.direction == "long" else None
        fsm.cand_bot = l if fsm.direction == "short" else None
        fsm.top_hold = 0
        fsm.bot_hold = 0
        fsm.state = "BOX_TOP_CANDIDATE" if fsm.direction == "long" else "BOX_BOTTOM_CANDIDATE"
        return fsm.state, None, "new_box_started"

    if fsm.state == "INVALIDATED":
        fsm.state = "WAITING"
        fsm.frozen_top = None
        fsm.frozen_bottom = None
        fsm.cand_top = None
        fsm.cand_bot = None
        fsm.top_hold = 0
        fsm.bot_hold = 0

    if fsm.direction == "long":
        if fsm.state == "WAITING":
            if is_finite_num(prev_L_high) and h > prev_L_high:
                fsm.cand_top = h
                fsm.top_hold = 0
                fsm.state = "BOX_TOP_CANDIDATE"
            return fsm.state, None, "darvas_long_waiting"

        if fsm.state == "BOX_TOP_CANDIDATE":
            if fsm.cand_top is None or h > fsm.cand_top:
                fsm.cand_top = h
                fsm.top_hold = 0
                return "BOX_TOP_CANDIDATE", None, "new_top_candidate"
            fsm.top_hold += 1
            if fsm.top_hold >= confirm_bars:
                fsm.frozen_top = fsm.cand_top
                fsm.cand_bot = l
                fsm.bot_hold = 0
                fsm.state = "BOX_BOTTOM_CANDIDATE"  # BOX_TOP_CONFIRMED -> BOX_BOTTOM_CANDIDATE
                return "BOX_BOTTOM_CANDIDATE", None, "box_top_confirmed"
            return "BOX_TOP_CANDIDATE", None, "top_holding"

        if fsm.state == "BOX_BOTTOM_CANDIDATE":
            if fsm.frozen_top is not None and h > fsm.frozen_top:
                fsm.cand_top = h
                fsm.top_hold = 0
                fsm.frozen_top = None
                fsm.state = "BOX_TOP_CANDIDATE"
                return "BOX_TOP_CANDIDATE", None, "top_broken_before_bottom"
            if fsm.cand_bot is None or l < fsm.cand_bot:
                fsm.cand_bot = l
                fsm.bot_hold = 0
                return "BOX_BOTTOM_CANDIDATE", None, "new_bottom_candidate"
            fsm.bot_hold += 1
            if fsm.bot_hold >= confirm_bars:
                fsm.frozen_bottom = fsm.cand_bot
                fsm.box_start_idx = bar_idx
                fsm.box_bars_held = 0
                fsm.state = "BOX_ACTIVE"  # BOX_BOTTOM_CONFIRMED -> BOX_ACTIVE (donduruldu)
                return "BOX_ACTIVE", None, "box_active_frozen"
            return "BOX_BOTTOM_CANDIDATE", None, "bottom_holding"

        if fsm.state == "BOX_ACTIVE":
            assert fsm.frozen_top is not None and fsm.frozen_bottom is not None
            # Öncelik 1: INVALIDATED
            if c < fsm.frozen_bottom:
                fsm.state = "INVALIDATED"
                return "INVALIDATED", None, "close_below_frozen_bottom"
            # Öncelik 2: BREAKOUT (kutu üstü kırılımda filtre geçerse BREAKOUT, geçmezse INVALIDATED -> deadlock önlenir)
            fsm.box_bars_held += 1
            box_bars = max(fsm.box_bars_held, bar_idx - fsm.box_start_idx) if bar_idx > fsm.box_start_idx else fsm.box_bars_held
            height = fsm.frozen_top - fsm.frozen_bottom
            vol_ok = is_finite_num(vol_sma_t) and vol_sma_t > 0 and vol >= vol_mult * vol_sma_t
            if c > fsm.frozen_top:
                if (
                    box_bars >= min_box_bars
                    and box_min_atr * atr_t <= height <= box_max_atr * atr_t
                    and is_finite_num(ema200_t)
                    and c > ema200_t
                    and vol_ok
                ):
                    sl = fsm.frozen_bottom
                    dist = c - sl
                    if sl_min_atr * atr_t <= dist <= sl_max_atr * atr_t:
                        fsm.state = "BREAKOUT"
                        return "BREAKOUT", sl, "darvas_long_breakout"
                    fsm.state = "INVALIDATED"
                    return "INVALIDATED", None, "stop_distance_out_of_bounds_invalidated"
                fsm.state = "INVALIDATED"
                return "INVALIDATED", None, "breakout_filter_failed_invalidated"
            return "BOX_ACTIVE", None, "inside_frozen_box"
    else:
        # Ters Darvas Short FSM
        if fsm.state == "WAITING":
            if is_finite_num(prev_L_low) and l < prev_L_low:
                fsm.cand_bot = l
                fsm.bot_hold = 0
                fsm.state = "BOX_BOTTOM_CANDIDATE"
            return fsm.state, None, "darvas_short_waiting"

        if fsm.state == "BOX_BOTTOM_CANDIDATE":
            if fsm.cand_bot is None or l < fsm.cand_bot:
                fsm.cand_bot = l
                fsm.bot_hold = 0
                return "BOX_BOTTOM_CANDIDATE", None, "new_bottom_candidate"
            fsm.bot_hold += 1
            if fsm.bot_hold >= confirm_bars:
                fsm.frozen_bottom = fsm.cand_bot
                fsm.cand_top = h
                fsm.top_hold = 0
                fsm.state = "BOX_TOP_CANDIDATE"
                return "BOX_TOP_CANDIDATE", None, "box_bottom_confirmed"
            return "BOX_BOTTOM_CANDIDATE", None, "bottom_holding"

        if fsm.state == "BOX_TOP_CANDIDATE":
            if fsm.frozen_bottom is not None and l < fsm.frozen_bottom:
                fsm.cand_bot = l
                fsm.bot_hold = 0
                fsm.frozen_bottom = None
                fsm.state = "BOX_BOTTOM_CANDIDATE"
                return "BOX_BOTTOM_CANDIDATE", None, "bottom_broken_before_top"
            if fsm.cand_top is None or h > fsm.cand_top:
                fsm.cand_top = h
                fsm.top_hold = 0
                return "BOX_TOP_CANDIDATE", None, "new_top_candidate"
            fsm.top_hold += 1
            if fsm.top_hold >= confirm_bars:
                fsm.frozen_top = fsm.cand_top
                fsm.box_start_idx = bar_idx
                fsm.box_bars_held = 0
                fsm.state = "BOX_ACTIVE"
                return "BOX_ACTIVE", None, "box_active_frozen"
            return "BOX_TOP_CANDIDATE", None, "top_holding"

        if fsm.state == "BOX_ACTIVE":
            assert fsm.frozen_top is not None and fsm.frozen_bottom is not None
            if c > fsm.frozen_top:
                fsm.state = "INVALIDATED"
                return "INVALIDATED", None, "close_above_frozen_top"
            fsm.box_bars_held += 1
            box_bars = max(fsm.box_bars_held, bar_idx - fsm.box_start_idx) if bar_idx > fsm.box_start_idx else fsm.box_bars_held
            height = fsm.frozen_top - fsm.frozen_bottom
            vol_ok = is_finite_num(vol_sma_t) and vol_sma_t > 0 and vol >= vol_mult * vol_sma_t
            if c < fsm.frozen_bottom:
                if (
                    box_bars >= min_box_bars
                    and box_min_atr * atr_t <= height <= box_max_atr * atr_t
                    and is_finite_num(ema200_t)
                    and c < ema200_t
                    and vol_ok
                ):
                    sl = fsm.frozen_top
                    dist = sl - c
                    if sl_min_atr * atr_t <= dist <= sl_max_atr * atr_t:
                        fsm.state = "BREAKOUT"
                        return "BREAKOUT", sl, "darvas_short_breakout"
                    fsm.state = "INVALIDATED"
                    return "INVALIDATED", None, "stop_distance_out_of_bounds_invalidated"
                fsm.state = "INVALIDATED"
                return "INVALIDATED", None, "breakout_filter_failed_invalidated"
            return "BOX_ACTIVE", None, "inside_frozen_box"

    return fsm.state, None, "no_transition"


# =============================================================================
# 3. SEKİZ DONDURULMUŞ STRATEJİ DEĞERLENDİRİCİSİ + ORTAK ÖNBELLEK
# =============================================================================


def _extract_ohlcv(bars: Sequence[MarketBar]) -> tuple[list[float], list[float], list[float], list[float], list[float]]:
    return (
        [b.open for b in bars],
        [b.high for b in bars],
        [b.low for b in bars],
        [b.close for b in bars],
        [b.volume for b in bars],
    )


def _data_ver(bars: Sequence[MarketBar]) -> str:
    if not bars:
        return "empty"
    last = bars[-1]
    return f"{len(bars)}:{last.close_ts.isoformat()}:{last.close:.8f}:{last.high:.8f}:{last.low:.8f}"


def _apply_short_policy(
    meta: InstrumentMetadata,
    outcome: StrategyOutcome,
    has_open_long: bool = False,
) -> StrategyOutcome:
    """BIST nakit hisselerinde yeni short pozisyon sinyali üretilmez; NEG_TREND_ALERT veya EXIT üretilir."""
    if outcome.direction == "short" and outcome.stage == NotificationStage.ENTRY_READY and not meta.shortable:
        stage = NotificationStage.EXIT if has_open_long else NotificationStage.NEG_TREND_ALERT
        return StrategyOutcome(
            strategy_id=outcome.strategy_id,
            strategy_version=outcome.strategy_version,
            instrument_id=outcome.instrument_id,
            timeframe=outcome.timeframe,
            htf=outcome.htf,
            stage=stage,
            direction="short",
            decision_ts=outcome.decision_ts,
            signal_close=outcome.signal_close,
            initial_stop=None,
            entry_zone=None,
            exit_policy=outcome.exit_policy,
            reason="short_blocked_non_shortable_market_neg_trend_alert",
            invalidation_reason="market_short_not_supported",
        )
    return outcome


class Frozen8StrategyEngine:
    """Dondurulmuş ilk 8 R2.1 stratejisini ortak önbellek ve kalıcı FSM durumuyla çalıştırır."""

    def __init__(
        self,
        *,
        cache: IndicatorCache | None = None,
        enabled_strategies: Sequence[str] | None = None,
        s03a_channel_mode: Literal["DC_CLOSE", "DC_HIGH_LOW"] = "DC_CLOSE",
    ) -> None:
        self.cache = cache if cache is not None else IndicatorCache()
        self.enabled: tuple[str, ...] = tuple(enabled_strategies) if enabled_strategies else tuple(FROZEN_8_SPECS.keys())
        self.s03a_channel_mode = s03a_channel_mode
        self.retest_fsms: dict[tuple[str, str, str, str], RetestFSMState] = {}
        self.darvas_fsms: dict[tuple[str, str, str], DarvasFSMState] = {}

    def export_fsm_state(self) -> dict[str, Any]:
        return {
            "retest": {"|".join(k): v.to_dict() for k, v in self.retest_fsms.items()},
            "darvas": {"|".join(k): v.to_dict() for k, v in self.darvas_fsms.items()},
        }

    def import_fsm_state(self, data: Mapping[str, Any]) -> None:
        self.retest_fsms.clear()
        for k, v in data.get("retest", {}).items():
            parts = tuple(k.split("|"))
            self.retest_fsms[parts] = RetestFSMState.from_dict(v)  # type: ignore[index]
        self.darvas_fsms.clear()
        for k, v in data.get("darvas", {}).items():
            parts = tuple(k.split("|"))
            self.darvas_fsms[parts] = DarvasFSMState.from_dict(v)  # type: ignore[index]

    def _get_series(self, iid: str, tf: str, bars: Sequence[MarketBar], name: str, params: tuple[Any, ...], fn):
        return self.cache.get_or_compute(
            instrument_id=iid, timeframe=tf, indicator=name,
            params=params, data_version=_data_ver(bars), compute_fn=fn,
        )

    def evaluate_strategy(
        self,
        strategy_id: str,
        *,
        meta: InstrumentMetadata,
        timeframe: str,
        ltf_bars: Sequence[MarketBar],
        htf_bars: Sequence[MarketBar],
        decision_ts: datetime,
        has_open_long: bool = False,
    ) -> StrategyOutcome:
        spec = FROZEN_8_SPECS[strategy_id]
        tf = timeframe.lower()
        if tf not in spec.trigger_tfs:
            return StrategyOutcome(strategy_id, STRATEGY_VERSION, meta.instrument_id, tf, "", NotificationStage.WATCHLIST, None, decision_ts, reason="unsupported_timeframe")
        htf = spec.htf_map[tf]

        # Yalnızca kapanmış barlar
        ltf = [b for b in ltf_bars if b.is_complete and b.close_ts <= decision_ts]
        htf_c = [b for b in htf_bars if b.is_complete and b.close_ts <= decision_ts]

        if len(ltf) < spec.ltf_min_bars or (spec.htf_min_bars > 0 and len(htf_c) < spec.htf_min_bars):
            return StrategyOutcome(strategy_id, STRATEGY_VERSION, meta.instrument_id, tf, htf, NotificationStage.WATCHLIST, None, decision_ts, reason="insufficient_warmup_history")

        iid = meta.instrument_id
        lo, lh, ll, lc, lv = _extract_ohlcv(ltf)
        ho, hh, hl, hc, hv = _extract_ohlcv(htf_c)
        t = len(lc) - 1
        ht = len(hc) - 1

        atr14 = self._get_series(iid, tf, ltf, "atr", (14,), lambda: wilder_atr(lh, ll, lc, 14))
        atr_t = atr14[t]
        if not is_finite_num(atr_t) or atr_t <= 0 or not is_finite_num(lc[t]):
            return StrategyOutcome(strategy_id, STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, decision_ts, reason="zero_or_nan_atr")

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
            raise ValueError(f"Bilinmeyen strateji: {strategy_id}")

        out = replace(out, signal_bar_close_ts=ltf[t].close_ts, atr14=float(atr_t))
        return _apply_short_policy(meta, out, has_open_long=has_open_long)

    def _eval_s01a(self, iid, tf, htf, ltf, htf_c, lo, lh, ll, lc, hc, atr_t, d_ts, tick) -> StrategyOutcome:
        e20 = self._get_series(iid, tf, ltf, "ema", (20,), lambda: ema(lc, 20))
        e50 = self._get_series(iid, tf, ltf, "ema", (50,), lambda: ema(lc, 50))
        he20 = self._get_series(iid, htf, htf_c, "ema", (20,), lambda: ema(hc, 20))
        he50 = self._get_series(iid, htf, htf_c, "ema", (50,), lambda: ema(hc, 50))
        t, ht = len(lc) - 1, len(hc) - 1
        if not all(is_finite_num(x) for x in (e20[t], e50[t], he20[ht], he50[ht])):
            return StrategyOutcome("S01A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="nan_ema")

        htf_long = he20[ht] > he50[ht] and hc[ht] > he50[ht]
        htf_short = he20[ht] < he50[ht] and hc[ht] < he50[ht]
        if htf_long:
            if lc[t] < e50[t]:
                return StrategyOutcome("S01A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, "long", d_ts, invalidation_reason="close_below_ema50")
            if ll[t] <= e20[t] and lc[t] > e20[t] and lc[t] > lo[t] and (lc[t] - e20[t]) / atr_t <= 2.2:
                sl = floor_tick(min(ll[t], lc[t] - 1.5 * atr_t), tick)
                dist = lc[t] - sl
                if 0.5 * atr_t <= dist <= 2.5 * atr_t:
                    return StrategyOutcome("S01A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.ENTRY_READY, "long", d_ts, lc[t], sl, (lc[t] - 0.15 * atr_t, lc[t] + 0.35 * atr_t), "EX-A", "s01a_long_ema20_pullback")
                return StrategyOutcome("S01A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, "long", d_ts, invalidation_reason="stop_distance_out_of_bounds")
            if ll[t] <= e20[t]:
                return StrategyOutcome("S01A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.PULLBACK_ALERT, "long", d_ts, reason="ema20_touched_unconfirmed")
        if htf_short:
            if lc[t] > e50[t]:
                return StrategyOutcome("S01A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, "short", d_ts, invalidation_reason="close_above_ema50")
            if lh[t] >= e20[t] and lc[t] < e20[t] and lc[t] < lo[t] and (e20[t] - lc[t]) / atr_t <= 2.2:
                sl = ceil_tick(max(lh[t], lc[t] + 1.5 * atr_t), tick)
                dist = sl - lc[t]
                if 0.5 * atr_t <= dist <= 2.5 * atr_t:
                    return StrategyOutcome("S01A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.ENTRY_READY, "short", d_ts, lc[t], sl, (lc[t] - 0.35 * atr_t, lc[t] + 0.15 * atr_t), "EX-A", "s01a_short_ema20_pullback")
                return StrategyOutcome("S01A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, "short", d_ts, invalidation_reason="stop_distance_out_of_bounds")
        return StrategyOutcome("S01A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="no_signal")

    def _eval_s01b(self, iid, tf, htf, ltf, htf_c, lo, lh, ll, lc, hh, hl, hc, atr_t, d_ts, tick) -> StrategyOutcome:
        e20 = self._get_series(iid, tf, ltf, "ema", (20,), lambda: ema(lc, 20))
        e50 = self._get_series(iid, tf, ltf, "ema", (50,), lambda: ema(lc, 50))
        he20 = self._get_series(iid, htf, htf_c, "ema", (20,), lambda: ema(hc, 20))
        he50 = self._get_series(iid, htf, htf_c, "ema", (50,), lambda: ema(hc, 50))
        he200 = self._get_series(iid, htf, htf_c, "ema", (200,), lambda: ema(hc, 200))
        hatr = self._get_series(iid, htf, htf_c, "atr", (14,), lambda: wilder_atr(hh, hl, hc, 14))
        t, ht = len(lc) - 1, len(hc) - 1
        if not all(is_finite_num(x) for x in (e20[t], e50[t], he20[ht], he50[ht], he200[ht], hatr[ht])) or hatr[ht] <= 0:
            return StrategyOutcome("S01B", STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="nan_indicator")

        sep = atr_normalized_trend_separation(he50[ht], he200[ht], hatr[ht])
        rng = max(lh[t] - ll[t], EPS)
        # Son 20 bar düzeltme oranı
        hi_w, lo_w = max(lh[max(0, t - 20) : t + 1]), min(ll[max(0, t - 20) : t + 1])
        leg = max(hi_w - lo_w, EPS)

        if he20[ht] > he50[ht] > he200[ht] and sep > 0.5:
            if t >= 1 and lc[t] < e50[t] and lc[t - 1] < e50[t - 1]:
                return StrategyOutcome("S01B", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, "long", d_ts, invalidation_reason="two_closes_below_ema50")
            retrace = (hi_w - ll[t]) / leg
            close_pos = (lc[t] - ll[t]) / rng
            if ll[t] <= e20[t] and lc[t] > e20[t] and close_pos >= 0.65 and retrace <= 0.75:
                sl = floor_tick(min(min(ll[max(0, t - 2) : t + 1]), lc[t] - 1.5 * atr_t), tick)
                dist = lc[t] - sl
                if 0.5 * atr_t <= dist <= 2.5 * atr_t:
                    return StrategyOutcome("S01B", STRATEGY_VERSION, iid, tf, htf, NotificationStage.ENTRY_READY, "long", d_ts, lc[t], sl, (lc[t] - 0.15 * atr_t, lc[t] + 0.35 * atr_t), "EX-B", "s01b_long_filtered_pullback")
                return StrategyOutcome("S01B", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, "long", d_ts, invalidation_reason="stop_distance_out_of_bounds")
        if he20[ht] < he50[ht] < he200[ht] and sep > 0.5:
            if t >= 1 and lc[t] > e50[t] and lc[t - 1] > e50[t - 1]:
                return StrategyOutcome("S01B", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, "short", d_ts, invalidation_reason="two_closes_above_ema50")
            retrace = (lh[t] - lo_w) / leg
            close_pos = (lh[t] - lc[t]) / rng
            if lh[t] >= e20[t] and lc[t] < e20[t] and close_pos >= 0.65 and retrace <= 0.75:
                sl = ceil_tick(max(max(lh[max(0, t - 2) : t + 1]), lc[t] + 1.5 * atr_t), tick)
                dist = sl - lc[t]
                if 0.5 * atr_t <= dist <= 2.5 * atr_t:
                    return StrategyOutcome("S01B", STRATEGY_VERSION, iid, tf, htf, NotificationStage.ENTRY_READY, "short", d_ts, lc[t], sl, (lc[t] - 0.35 * atr_t, lc[t] + 0.15 * atr_t), "EX-B", "s01b_short_filtered_pullback")
                return StrategyOutcome("S01B", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, "short", d_ts, invalidation_reason="stop_distance_out_of_bounds")
        return StrategyOutcome("S01B", STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="no_signal")

    def _eval_s02(self, sid, iid, tf, htf, ltf, htf_c, lo, lh, ll, lc, lv, hc, atr_t, d_ts, tick) -> StrategyOutcome:
        dc_hi, dc_lo = self._get_series(iid, tf, ltf, "dc_hl", (20,), lambda: donchian_channel(lh, ll, lc, 20, "DC_HIGH_LOW"))
        vsma = self._get_series(iid, tf, ltf, "vsma", (20,), lambda: volume_sma(lv, 20))
        he20 = self._get_series(iid, htf, htf_c, "ema", (20,), lambda: ema(hc, 20))
        he50 = self._get_series(iid, htf, htf_c, "ema", (50,), lambda: ema(hc, 50))
        t, ht = len(lc) - 1, len(hc) - 1
        req_vol = (sid == "S02B")
        htf_long = is_finite_num(he20[ht]) and is_finite_num(he50[ht]) and he20[ht] > he50[ht]
        htf_short = is_finite_num(he20[ht]) and is_finite_num(he50[ht]) and he20[ht] < he50[ht]
        bar_ts_iso = ltf[t].close_ts.isoformat()

        for direction, htf_ok in (("long", htf_long), ("short", htf_short)):
            key = (iid, tf, sid, direction)
            fsm = self.retest_fsms.get(key)
            if fsm is None:
                fsm = RetestFSMState(symbol=iid, timeframe=tf, strategy_id=sid, direction=direction)  # type: ignore[arg-type]
                self.retest_fsms[key] = fsm
            if fsm.last_processed_bar_ts == bar_ts_iso:
                continue
            st, sl_raw, reason = step_retest_fsm(
                fsm, bar_idx=t, bar_ts_iso=bar_ts_iso,
                o=lo[t], h=lh[t], l=ll[t], c=lc[t], vol=lv[t],
                dc_hi=dc_hi[t], dc_lo=dc_lo[t], atr_t=atr_t, vol_sma_t=vsma[t],
                htf_ok=htf_ok, require_volume_and_narrow=req_vol,
            )
            if st == "ENTRY_READY" and sl_raw is not None:
                sl = floor_tick(sl_raw, tick) if direction == "long" else ceil_tick(sl_raw, tick)
                ez = (fsm.L_bo or lc[t], lc[t] + 0.35 * atr_t) if direction == "long" else (lc[t] - 0.35 * atr_t, fsm.L_bo or lc[t])
                return StrategyOutcome(
                    sid, STRATEGY_VERSION, iid, tf, htf, NotificationStage.ENTRY_READY, direction,  # type: ignore[arg-type]
                    d_ts, lc[t], sl, ez, "EX-B", f"{sid.lower()}_{direction}_retest_entry",
                    breakout_level=fsm.L_bo, retest_bars_waited=fsm.bars_waited,
                    missing_vol_flag=(lv[t] <= 0),
                )
            if st == "BREAKOUT_DETECTED":
                return StrategyOutcome(sid, STRATEGY_VERSION, iid, tf, htf, NotificationStage.BREAKOUT_ALERT, direction, d_ts, lc[t], reason=reason, breakout_level=fsm.L_bo)  # type: ignore[arg-type]
            if st == "RETEST_DETECTED":
                return StrategyOutcome(sid, STRATEGY_VERSION, iid, tf, htf, NotificationStage.RETEST_ALERT, direction, d_ts, lc[t], reason=reason, breakout_level=fsm.L_bo)  # type: ignore[arg-type]
            if st in ("INVALIDATED", "EXPIRED"):
                stg = NotificationStage.INVALIDATED if st == "INVALIDATED" else NotificationStage.EXPIRED
                return StrategyOutcome(sid, STRATEGY_VERSION, iid, tf, htf, stg, direction, d_ts, invalidation_reason=reason)  # type: ignore[arg-type]
        return StrategyOutcome(sid, STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="fsm_waiting")

    def _eval_s03a(self, iid, tf, htf, ltf, lh, ll, lc, atr_t, d_ts, tick) -> StrategyOutcome:
        mode = self.s03a_channel_mode
        dc_hi, dc_lo = self._get_series(iid, tf, ltf, f"dc_{mode}", (20,), lambda: donchian_channel(lh, ll, lc, 20, mode))
        t = len(lc) - 1
        if not (is_finite_num(dc_hi[t]) and is_finite_num(dc_lo[t])):
            return StrategyOutcome("S03A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="nan_donchian")
        if lc[t] > dc_hi[t]:
            sl = floor_tick(lc[t] - 2.0 * atr_t, tick)
            dist = lc[t] - sl
            if 0.5 * atr_t <= dist <= 3.0 * atr_t:
                return StrategyOutcome("S03A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.ENTRY_READY, "long", d_ts, lc[t], sl, (dc_hi[t], lc[t] + 0.40 * atr_t), "EX-A", f"s03a_long_{mode.lower()}_breakout", breakout_level=dc_hi[t])
        if lc[t] < dc_lo[t]:
            sl = ceil_tick(lc[t] + 2.0 * atr_t, tick)
            dist = sl - lc[t]
            if 0.5 * atr_t <= dist <= 3.0 * atr_t:
                return StrategyOutcome("S03A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.ENTRY_READY, "short", d_ts, lc[t], sl, (lc[t] - 0.40 * atr_t, dc_lo[t]), "EX-A", f"s03a_short_{mode.lower()}_breakout", breakout_level=dc_lo[t])
        return StrategyOutcome("S03A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="inside_channel")

    def _eval_s03b(self, iid, tf, htf, ltf, lh, ll, lc, lv, atr_t, d_ts, tick) -> StrategyOutcome:
        e200 = self._get_series(iid, tf, ltf, "ema", (200,), lambda: ema(lc, 200))
        vsma = self._get_series(iid, tf, ltf, "vsma", (20,), lambda: volume_sma(lv, 20))
        dc_hi, dc_lo = self._get_series(iid, tf, ltf, "dc_hl", (20,), lambda: donchian_channel(lh, ll, lc, 20, "DC_HIGH_LOW"))
        t = len(lc) - 1
        bar_ts_iso = ltf[t].close_ts.isoformat()
        for direction in ("long", "short"):
            key = (iid, tf, direction)
            fsm = self.darvas_fsms.get(key)
            if fsm is None:
                fsm = DarvasFSMState(symbol=iid, timeframe=tf, direction=direction)  # type: ignore[arg-type]
                self.darvas_fsms[key] = fsm
            if fsm.last_processed_bar_ts == bar_ts_iso:
                continue
            st, sl_raw, reason = step_darvas_fsm(
                fsm, bar_idx=t, bar_ts_iso=bar_ts_iso,
                h=lh[t], l=ll[t], c=lc[t], vol=lv[t],
                prev_L_high=dc_hi[t], prev_L_low=dc_lo[t],
                ema200_t=e200[t], atr_t=atr_t, vol_sma_t=vsma[t],
            )
            if st == "BREAKOUT" and sl_raw is not None:
                sl = floor_tick(sl_raw, tick) if direction == "long" else ceil_tick(sl_raw, tick)
                bo_lvl = fsm.frozen_top if direction == "long" else fsm.frozen_bottom
                ez = (bo_lvl or lc[t], lc[t] + 0.40 * atr_t) if direction == "long" else (lc[t] - 0.40 * atr_t, bo_lvl or lc[t])
                return StrategyOutcome("S03B", STRATEGY_VERSION, iid, tf, htf, NotificationStage.ENTRY_READY, direction, d_ts, lc[t], sl, ez, "EX-B", f"s03b_{direction}_darvas_breakout", breakout_level=bo_lvl, missing_vol_flag=(lv[t] <= 0))  # type: ignore[arg-type]
            if st == "INVALIDATED":
                return StrategyOutcome("S03B", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, direction, d_ts, invalidation_reason=reason)  # type: ignore[arg-type]
        return StrategyOutcome("S03B", STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="darvas_no_breakout")

    def _eval_s04a(self, iid, tf, htf, ltf, htf_c, lc, hc, atr_t, d_ts, tick) -> StrategyOutcome:
        mid, upper, lower, bbw = self._get_series(iid, tf, ltf, "bb", (20, 2.0), lambda: bollinger_bands(lc, 20, 2.0))
        he20 = self._get_series(iid, htf, htf_c, "ema", (20,), lambda: ema(hc, 20))
        he50 = self._get_series(iid, htf, htf_c, "ema", (50,), lambda: ema(hc, 50))
        t, ht = len(lc) - 1, len(hc) - 1
        if t < 105 or not all(is_finite_num(x) for x in (mid[t], upper[t - 1], lower[t - 1], bbw[t], bbw[t - 1], he20[ht], he50[ht])):
            return StrategyOutcome("S04A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="nan_bb")

        p20 = percentile_threshold(bbw, t, lookback=100, pct=20.0)
        prev_bbw = [bbw[i] for i in range(t - 3, t) if is_finite_num(bbw[i])]
        if not is_finite_num(p20) or len(prev_bbw) < 3:
            return StrategyOutcome("S04A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="bbw_lookback_incomplete")

        squeezed = min(prev_bbw) <= p20
        expanding = bbw[t] > bbw[t - 1]
        if squeezed and expanding:
            if he20[ht] >= he50[ht] and lc[t] > upper[t - 1]:
                sl = floor_tick(min(mid[t], lc[t] - 1.5 * atr_t), tick)
                dist = lc[t] - sl
                if 0.5 * atr_t <= dist <= 2.5 * atr_t:
                    return StrategyOutcome("S04A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.ENTRY_READY, "long", d_ts, lc[t], sl, (upper[t - 1], lc[t] + 0.35 * atr_t), "EX-A", "s04a_long_bb_squeeze_breakout", breakout_level=upper[t - 1])
                return StrategyOutcome("S04A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, "long", d_ts, invalidation_reason="stop_distance_out_of_bounds")
            if he20[ht] <= he50[ht] and lc[t] < lower[t - 1]:
                sl = ceil_tick(max(mid[t], lc[t] + 1.5 * atr_t), tick)
                dist = sl - lc[t]
                if 0.5 * atr_t <= dist <= 2.5 * atr_t:
                    return StrategyOutcome("S04A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.ENTRY_READY, "short", d_ts, lc[t], sl, (lc[t] - 0.35 * atr_t, lower[t - 1]), "EX-A", "s04a_short_bb_squeeze_breakout", breakout_level=lower[t - 1])
                return StrategyOutcome("S04A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, "short", d_ts, invalidation_reason="stop_distance_out_of_bounds")
        return StrategyOutcome("S04A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="no_squeeze_expansion")

    def _eval_s05a(self, iid, tf, htf, ltf, htf_c, lh, ll, lc, hc, atr_t, d_ts, tick) -> StrategyOutcome:
        d_sma50 = self._get_series(iid, tf, ltf, "sma", (50,), lambda: sma(lc, 50))
        w_sma10 = self._get_series(iid, htf, htf_c, "sma", (10,), lambda: sma(hc, 10))
        w_sma40 = self._get_series(iid, htf, htf_c, "sma", (40,), lambda: sma(hc, 40))
        t, ht = len(lc) - 1, len(hc) - 1
        if t < 1 or ht < 1 or not all(is_finite_num(x) for x in (d_sma50[t], d_sma50[t - 1], w_sma10[ht], w_sma10[ht - 1], w_sma40[ht], w_sma40[ht - 1])):
            return StrategyOutcome("S05A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="nan_weinstein_sma")

        stage2 = (w_sma10[ht] > w_sma40[ht]) and (w_sma10[ht] > w_sma10[ht - 1]) and (w_sma40[ht] > w_sma40[ht - 1])
        stage4 = (w_sma10[ht] < w_sma40[ht]) and (w_sma10[ht] < w_sma10[ht - 1]) and (w_sma40[ht] < w_sma40[ht - 1])

        if stage2:
            if ll[t] <= d_sma50[t] and lc[t] > d_sma50[t] and d_sma50[t] > d_sma50[t - 1]:
                sl = floor_tick(min(ll[t], lc[t] - 2.0 * atr_t), tick)
                dist = lc[t] - sl
                if 0.5 * atr_t <= dist <= 3.0 * atr_t:
                    return StrategyOutcome("S05A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.ENTRY_READY, "long", d_ts, lc[t], sl, (d_sma50[t], lc[t] + 0.40 * atr_t), "EX-A", "s05a_long_weinstein_stage2_pullback")
                return StrategyOutcome("S05A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, "long", d_ts, invalidation_reason="stop_distance_out_of_bounds")
        if stage4:
            if lh[t] >= d_sma50[t] and lc[t] < d_sma50[t] and d_sma50[t] < d_sma50[t - 1]:
                sl = ceil_tick(max(lh[t], lc[t] + 2.0 * atr_t), tick)
                dist = sl - lc[t]
                if 0.5 * atr_t <= dist <= 3.0 * atr_t:
                    return StrategyOutcome("S05A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.ENTRY_READY, "short", d_ts, lc[t], sl, (lc[t] - 0.40 * atr_t, d_sma50[t]), "EX-A", "s05a_short_weinstein_stage4_pullback")
                return StrategyOutcome("S05A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.INVALIDATED, "short", d_ts, invalidation_reason="stop_distance_out_of_bounds")
        return StrategyOutcome("S05A", STRATEGY_VERSION, iid, tf, htf, NotificationStage.WATCHLIST, None, d_ts, reason="weinstein_stage1_or_stage3_no_trade")


def build_signal_only_producer(
    *,
    universe_by_id: Mapping[str, InstrumentMetadata],
    strategy_engine: Frozen8StrategyEngine,
    active_strategies: Sequence[str] | None = None,
    dry_run_sink: list[dict[str, Any]] | None = None,
    non_entry_events_sink: list[StrategyOutcome] | None = None,
    feature_vectors_sink: dict[str, FeatureVectorR21] | None = None,
    learning_ledger: LearningRecordLedger | None = None,
    estimated_cost_bps: float | None = None,
    external_context_fn: Callable[[str, str, datetime], Mapping[str, Any]] | None = None,
):
    """Gerçek Engine.run_signal_only_cycle(..., signal_producer=...) bağlantısı.

    - Yalnızca decision_ts anında kapanmış barların zaman damgalarını kullanır (sızıntı yok).
    - Her ENTRY_READY sinyali için nedensel F01–F26 özellik vektörünü üretip metadata['features_r21'] içine ekler.
    - Eksik dış verilerde sahte değer üretmez (None + missing_reason korunur).
    - strategy_engine referansını .strategy_engine niteliğinde taşır (Engine StateStore FSM kalıcılığı için).
    """
    chosen = tuple(active_strategies) if active_strategies else strategy_engine.enabled
    eval_stats: dict[str, dict[str, int]] = {
        sid: {"evaluated": 0, "entry_ready": 0, "non_entry": 0} for sid in chosen
    }

    def _producer(snap: Mapping[str, dict[str, Any]], decision_ts: datetime) -> list[RawTechnicalSignal]:
        raw_signals: list[RawTechnicalSignal] = []
        for iid, bundle in snap.items():
            meta = universe_by_id.get(iid)
            if meta is None or not meta.active:
                continue
            frames: Mapping[str, Sequence[MarketBar]] = bundle.get("frames", {})
            for sid in chosen:
                spec = FROZEN_8_SPECS[sid]
                for tf in spec.trigger_tfs:
                    htf = spec.htf_map[tf]
                    ltf_bars = frames.get(tf)
                    htf_bars = frames.get(htf)
                    if not ltf_bars or not htf_bars:
                        continue
                    closed_ltf = [b for b in ltf_bars if b.is_complete and b.close_ts <= decision_ts]
                    closed_htf = [b for b in htf_bars if b.is_complete and b.close_ts <= decision_ts]
                    if not closed_ltf or not closed_htf:
                        continue
                    eval_stats[sid]["evaluated"] += 1
                    out = strategy_engine.evaluate_strategy(
                        sid, meta=meta, timeframe=tf,
                        ltf_bars=closed_ltf, htf_bars=closed_htf, decision_ts=decision_ts,
                    )
                    if out.stage != NotificationStage.ENTRY_READY:
                        eval_stats[sid]["non_entry"] += 1
                        if non_entry_events_sink is not None and out.stage != NotificationStage.WATCHLIST:
                            non_entry_events_sink.append(out)
                        continue
                    eval_stats[sid]["entry_ready"] += 1
                    assert out.direction is not None and out.signal_close is not None and out.initial_stop is not None
                    causal_bar_close_ts = out.signal_bar_close_ts or closed_ltf[-1].close_ts
                    sig_id = make_signal_id(
                        instrument_id=iid, strategy_id=sid, strategy_version=STRATEGY_VERSION,
                        setup_id=out.reason, direction=out.direction, trigger_tf=tf, decision_ts=decision_ts,
                    )
                    ts_r21 = build_r21_timestamps(bar_close_ts=causal_bar_close_ts, timeframe=tf)

                    # F01–F26 nedensel özellik katmanı (yalnızca kapanmış barlar; dış veri yoksa None + missing_reason)
                    lo, lh, ll, lc, lv = _extract_ohlcv(closed_ltf)
                    _, hh, hl, hc, _ = _extract_ohlcv(closed_htf)
                    ext = dict(external_context_fn(iid, tf, decision_ts)) if external_context_fn is not None else {}
                    freshness_s = max(0.0, (decision_ts - causal_bar_close_ts).total_seconds())
                    fv = compute_r21_features(
                        signal_id=sig_id,
                        instrument_id=iid,
                        timeframe=tf,
                        direction=out.direction,
                        decision_ts=decision_ts,
                        opens=lo, highs=lh, lows=ll, closes=lc, volumes=lv,
                        htf_closes=hc, htf_highs=hh, htf_lows=hl,
                        initial_stop=out.initial_stop,
                        breakout_level=out.breakout_level,
                        retest_bars_waited=out.retest_bars_waited,
                        estimated_cost_bps=ext.get("estimated_cost_bps", estimated_cost_bps),
                        benchmark_closes=ext.get("benchmark_closes"),
                        sector_rs_value=ext.get("sector_rs_value"),
                        universe_rs_percentile=ext.get("universe_rs_percentile"),
                        days_to_known_event=ext.get("days_to_known_event"),
                        signal_freshness_s=freshness_s,
                    )
                    if feature_vectors_sink is not None:
                        feature_vectors_sink[sig_id] = fv

                    if dry_run_sink is not None and out.entry_zone is not None and out.exit_policy is not None:
                        dry_run_sink.append(
                            format_dry_run_telegram(
                                stage=out.stage, instrument_id=iid, strategy_id=sid,
                                strategy_version=STRATEGY_VERSION, timeframe=tf,
                                direction=out.direction, signal_close=out.signal_close,
                                initial_stop=out.initial_stop, entry_zone=out.entry_zone,
                                exit_policy=out.exit_policy, timestamps=ts_r21, reason=out.reason,
                            )
                        )
                    sig_meta: dict[str, Any] = {
                        "signal_bar_close_ts": causal_bar_close_ts.isoformat(),
                        "atr14": out.atr14,
                        "breakout_level": out.breakout_level,
                        "retest_bars_waited": out.retest_bars_waited,
                        "missing_vol_flag": out.missing_vol_flag,
                        "features_r21": {
                            "values": dict(fv.values),
                            "missing_reasons": dict(fv.missing_reasons),
                        },
                    }
                    raw_sig = RawTechnicalSignal(
                        signal_id=sig_id,
                        instrument_id=iid,
                        asset_class=meta.asset_class.value,
                        quote_currency=meta.quote_currency.value,
                        timeframe=tf,
                        higher_timeframes=(htf,),
                        setup=f"{sid}:{out.reason}",
                        side=out.direction,
                        decision_ts=decision_ts,
                        signal_ts=ts_r21.signal_created_ts,
                        earliest_actionable_ts=ts_r21.earliest_actionable_ts,
                        entry_price=out.signal_close,
                        stop_price=out.initial_stop,
                        entry_zone=out.entry_zone,
                        strategy_id=sid,
                        strategy_version=STRATEGY_VERSION,
                        exit_policy=out.exit_policy or spec.default_exit,
                        expiry_ts=ts_r21.expiry_ts,
                        metadata=sig_meta,
                    )
                    if learning_ledger is not None:
                        learning_ledger.record_raw(sig_id, {
                            "instrument_id": iid, "strategy_id": sid, "timeframe": tf,
                            "direction": out.direction, "entry_price": out.signal_close,
                            "initial_stop": out.initial_stop, "features_r21": sig_meta["features_r21"],
                        })
                    raw_signals.append(raw_sig)
        return raw_signals

    _producer.strategy_engine = strategy_engine  # type: ignore[attr-defined]
    _producer.eval_stats = eval_stats  # type: ignore[attr-defined]
    return _producer
