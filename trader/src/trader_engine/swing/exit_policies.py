"""FAZ C — Bağımsız 7 Çıkış Politikası (EX-A .. EX-G — R2.1 Sözleşmesi).

Her politika strateji girişinden bağımsızdır:
- Monoton stop kuralı zorunludur (Long: sl[k] >= sl[k-1], Short: sl[k] <= sl[k-1]).
- Aynı barda hem SL hem hedef görülürse her zaman SL önceliklidir (iyimser dolum yasağı).
- Gap ile stop aşılırsa open[k] fiyatından çıkış yapılır.
- Trailing stop yalnızca bar k kapanışında güncellenir ve bar k+1'de aktif olur.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Literal

from .indicators import chandelier_stop_update, is_finite_num

ExitPolicyCode = Literal["EX-A", "EX-B", "EX-C", "EX-D", "EX-E", "EX-F", "EX-G"]


@dataclass(frozen=True)
class ExitState:
    policy: ExitPolicyCode
    direction: Literal["long", "short"]
    entry_price: float
    entry_bar_idx: int
    entry_atr: float
    initial_stop: float
    active_stop: float
    risk_dist: float
    remaining_qty_frac: float = 1.0
    partial_taken: bool = False
    break_even_activated: bool = False
    highest_since_entry: float = math.nan
    lowest_since_entry: float = math.nan
    chandelier_n: float = 3.0
    partial_r: float = 2.0
    partial_frac: float = 0.40
    time_stop_bars: int = 8
    time_stop_min_atr: float = 0.5
    fixed_target_r: float = 2.0


@dataclass(frozen=True)
class ExitEvaluation:
    state: ExitState
    action: Literal["HOLD", "STOP_UPDATE", "PARTIAL_EXIT", "EXIT"]
    exit_price: float | None = None
    closed_qty_frac: float = 0.0
    reason: str = ""


def init_exit_state(
    *,
    policy: ExitPolicyCode,
    direction: Literal["long", "short"],
    entry_price: float,
    entry_bar_idx: int,
    entry_atr: float,
    initial_stop: float,
    chandelier_n: float = 3.0,
    partial_r: float = 2.0,
    partial_frac: float = 0.40,
    time_stop_bars: int = 8,
    fixed_target_r: float = 2.0,
) -> ExitState:
    risk_dist = abs(entry_price - initial_stop)
    return ExitState(
        policy=policy,
        direction=direction,
        entry_price=float(entry_price),
        entry_bar_idx=int(entry_bar_idx),
        entry_atr=float(entry_atr),
        initial_stop=float(initial_stop),
        active_stop=float(initial_stop),
        risk_dist=risk_dist,
        highest_since_entry=float(entry_price),
        lowest_since_entry=float(entry_price),
        chandelier_n=chandelier_n,
        partial_r=partial_r,
        partial_frac=partial_frac,
        time_stop_bars=time_stop_bars,
        fixed_target_r=fixed_target_r,
    )


def _enforce_monotonic(direction: str, prev_sl: float, new_sl: float) -> float:
    if not is_finite_num(new_sl):
        return prev_sl
    return max(prev_sl, new_sl) if direction == "long" else min(prev_sl, new_sl)


def _check_intrabar_stop(direction: str, sl: float, bar_open: float, bar_high: float, bar_low: float) -> float | None:
    """Gap-aware intrabar koruyucu stop kontrolü."""
    if direction == "long":
        if bar_open <= sl:
            return bar_open
        if bar_low <= sl:
            return sl
    else:
        if bar_open >= sl:
            return bar_open
        if bar_high >= sl:
            return sl
    return None


def evaluate_exit_bar(
    st: ExitState,
    *,
    bar_idx: int,
    bar_open: float,
    bar_high: float,
    bar_low: float,
    bar_close: float,
    atr14: float,
    close_exit_ref: float | None = None,
    confirmed_hl: float | None = None,
    confirmed_lh: float | None = None,
    htf_stage_invalid: bool = False,
) -> ExitEvaluation:
    """Tek kapanmış bar k üzerinde çıkış politikası değerlendirmesi."""
    if st.remaining_qty_frac <= 0.0:
        return ExitEvaluation(state=st, action="HOLD")

    # 1. İntrabar koruyucu stop HER ZAMAN en yüksek önceliklidir (iyimser dolum yasağı)
    stop_fill = _check_intrabar_stop(st.direction, st.active_stop, bar_open, bar_high, bar_low)
    if stop_fill is not None:
        closed_st = replace(st, remaining_qty_frac=0.0)
        return ExitEvaluation(
            state=closed_st,
            action="EXIT",
            exit_price=stop_fill,
            closed_qty_frac=st.remaining_qty_frac,
            reason="intrabar_stop_hit" if stop_fill == st.active_stop else "gap_through_stop_hit",
        )

    # Bar k ekstrem güncellemesi (bar k kapanışında yalnızca bar k+1 için kullanılır)
    new_hh = max(st.highest_since_entry, bar_high) if is_finite_num(st.highest_since_entry) else bar_high
    new_ll = min(st.lowest_since_entry, bar_low) if is_finite_num(st.lowest_since_entry) else bar_low
    cur = replace(st, highest_since_entry=new_hh, lowest_since_entry=new_ll)

    # 2. EX-G: Sabit R Hedefi (SL önce kontrol edildi; hedefe ulaşıldıysa tam çıkış)
    if cur.policy == "EX-G":
        tp = (
            cur.entry_price + cur.fixed_target_r * cur.risk_dist
            if cur.direction == "long"
            else cur.entry_price - cur.fixed_target_r * cur.risk_dist
        )
        hit = (bar_high >= tp) if cur.direction == "long" else (bar_low <= tp)
        if hit:
            fill = bar_open if ((cur.direction == "long" and bar_open >= tp) or (cur.direction == "short" and bar_open <= tp)) else tp
            return ExitEvaluation(
                state=replace(cur, remaining_qty_frac=0.0),
                action="EXIT",
                exit_price=fill,
                closed_qty_frac=cur.remaining_qty_frac,
                reason="ex_g_fixed_r_target",
            )
        return ExitEvaluation(state=cur, action="HOLD")

    # 3. EX-A: EMA / SMA / ters Donchian kapanış çıkışı (veya Weinstein 1W evre bozulması)
    if cur.policy == "EX-A":
        if htf_stage_invalid:
            return ExitEvaluation(
                state=replace(cur, remaining_qty_frac=0.0),
                action="EXIT",
                exit_price=bar_close,
                closed_qty_frac=cur.remaining_qty_frac,
                reason="ex_a_htf_stage_exit",
            )
        if close_exit_ref is not None and is_finite_num(close_exit_ref):
            triggered = (bar_close < close_exit_ref) if cur.direction == "long" else (bar_close > close_exit_ref)
            if triggered:
                return ExitEvaluation(
                    state=replace(cur, remaining_qty_frac=0.0),
                    action="EXIT",
                    exit_price=bar_close,
                    closed_qty_frac=cur.remaining_qty_frac,
                    reason="ex_a_close_below_ref" if cur.direction == "long" else "ex_a_close_above_ref",
                )
        return ExitEvaluation(state=cur, action="HOLD")

    # 4. EX-B: Monoton Chandelier Exit (bar k kapanışında güncellenir -> bar k+1 için)
    if cur.policy == "EX-B":
        ext = new_hh if cur.direction == "long" else new_ll
        new_sl = _enforce_monotonic(
            cur.direction,
            cur.active_stop,
            chandelier_stop_update(cur.active_stop, ext, atr14, cur.direction, cur.chandelier_n),
        )
        if new_sl != cur.active_stop:
            return ExitEvaluation(
                state=replace(cur, active_stop=new_sl),
                action="STOP_UPDATE",
                reason="ex_b_chandelier_update",
            )
        return ExitEvaluation(state=cur, action="HOLD")

    # 5. EX-C: Kısmi Kâr (%40 @ 2R) + BE + Chandelier (%60)
    if cur.policy == "EX-C":
        if not cur.partial_taken:
            tp_part = (
                cur.entry_price + cur.partial_r * cur.risk_dist
                if cur.direction == "long"
                else cur.entry_price - cur.partial_r * cur.risk_dist
            )
            hit_part = (bar_high >= tp_part) if cur.direction == "long" else (bar_low <= tp_part)
            if hit_part:
                closed_frac = min(cur.partial_frac, cur.remaining_qty_frac)
                rem = round(cur.remaining_qty_frac - closed_frac, 10)
                ext = new_hh if cur.direction == "long" else new_ll
                be_sl = _enforce_monotonic(cur.direction, cur.active_stop, cur.entry_price)
                ch_sl = _enforce_monotonic(
                    cur.direction,
                    be_sl,
                    chandelier_stop_update(be_sl, ext, atr14, cur.direction, cur.chandelier_n),
                )
                return ExitEvaluation(
                    state=replace(
                        cur,
                        remaining_qty_frac=rem,
                        partial_taken=True,
                        break_even_activated=True,
                        active_stop=ch_sl,
                    ),
                    action="PARTIAL_EXIT",
                    exit_price=tp_part,
                    closed_qty_frac=closed_frac,
                    reason="ex_c_partial_take_profit_and_be",
                )
            return ExitEvaluation(state=cur, action="HOLD")
        # Kalan %60 Chandelier ile izlenir
        ext = new_hh if cur.direction == "long" else new_ll
        new_sl = _enforce_monotonic(
            cur.direction,
            cur.active_stop,
            chandelier_stop_update(cur.active_stop, ext, atr14, cur.direction, cur.chandelier_n),
        )
        if new_sl != cur.active_stop:
            return ExitEvaluation(state=replace(cur, active_stop=new_sl), action="STOP_UPDATE", reason="ex_c_chandelier_update")
        return ExitEvaluation(state=cur, action="HOLD")

    # 6. EX-D: Yapısal Trend Bozulması (onaylı p+3 HL/LH kırılımı)
    if cur.policy == "EX-D":
        if cur.direction == "long" and confirmed_hl is not None and is_finite_num(confirmed_hl) and bar_close < confirmed_hl:
            return ExitEvaluation(
                state=replace(cur, remaining_qty_frac=0.0),
                action="EXIT",
                exit_price=bar_close,
                closed_qty_frac=cur.remaining_qty_frac,
                reason="ex_d_confirmed_hl_broken",
            )
        if cur.direction == "short" and confirmed_lh is not None and is_finite_num(confirmed_lh) and bar_close > confirmed_lh:
            return ExitEvaluation(
                state=replace(cur, remaining_qty_frac=0.0),
                action="EXIT",
                exit_price=bar_close,
                closed_qty_frac=cur.remaining_qty_frac,
                reason="ex_d_confirmed_lh_broken",
            )
        return ExitEvaluation(state=cur, action="HOLD")

    # 7. EX-E: Zaman Stopu (k - entry_bar == N_time iken kâr < 0.5*ATR14[entry])
    if cur.policy == "EX-E":
        bars_held = bar_idx - cur.entry_bar_idx
        if bars_held >= cur.time_stop_bars:
            profit = (bar_close - cur.entry_price) if cur.direction == "long" else (cur.entry_price - bar_close)
            if profit < cur.time_stop_min_atr * cur.entry_atr:
                return ExitEvaluation(
                    state=replace(cur, remaining_qty_frac=0.0),
                    action="EXIT",
                    exit_price=bar_close,
                    closed_qty_frac=cur.remaining_qty_frac,
                    reason="ex_e_time_stop_insufficient_progress",
                )
        return ExitEvaluation(state=cur, action="HOLD")

    # 8. EX-F: Break-Even (>= 1.0R MFE) + Monoton Chandelier
    if cur.policy == "EX-F":
        mfe = (new_hh - cur.entry_price) if cur.direction == "long" else (cur.entry_price - new_ll)
        be_on = cur.break_even_activated or (cur.risk_dist > 0 and mfe >= cur.risk_dist)
        new_sl = cur.active_stop
        if be_on:
            new_sl = _enforce_monotonic(cur.direction, new_sl, cur.entry_price)
            ext = new_hh if cur.direction == "long" else new_ll
            new_sl = _enforce_monotonic(
                cur.direction,
                new_sl,
                chandelier_stop_update(new_sl, ext, atr14, cur.direction, cur.chandelier_n),
            )
        if new_sl != cur.active_stop or be_on != cur.break_even_activated:
            return ExitEvaluation(
                state=replace(cur, active_stop=new_sl, break_even_activated=be_on),
                action="STOP_UPDATE",
                reason="ex_f_be_and_chandelier_update",
            )
        return ExitEvaluation(state=cur, action="HOLD")

    return ExitEvaluation(state=cur, action="HOLD")
