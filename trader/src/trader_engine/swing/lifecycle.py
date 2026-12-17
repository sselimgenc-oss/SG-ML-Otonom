"""FAZ C — Sinyal Yaşam Döngüsü, 9 Zaman Damgası, Manuel Giriş Gecikmesi ve Dry-Run Bildirim Katmanı (Bölüm 7).

R2.1 07_TELEGRAM_ZAMAN_SOZLESMESI.md ile birebir uyumludur:
- 12 bildirim yaşam döngüsü durumu (yalnızca ENTRY_READY eyleme geçirilebilir giriş sinyalidir).
- 9 ayrı zaman damgası.
- 5, 15, 30 ve 60 dakika manuel giriş gecikmesi çevrimdışı değerlendirmesi.
- 4 kesin ret durumu: LATE_ENTRY_REJECTED, INVALIDATED_STOP_BROKEN, INVALIDATED_LOW_RR, GAP_INVALIDATED.
- Aynı enstrümanda çoklu strateji aynı yön / zıt yön gruplama kimliği (ham sinyaller korunur).
- Gerçek Telegram ağ çağrısı yapılmaz (yalnızca dry-run metin/payload üretimi).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Literal, Sequence

from .indicators import EPS, is_finite_num


class NotificationStage(str, Enum):
    WATCHLIST = "WATCHLIST"
    SETUP_FORMING = "SETUP_FORMING"
    BREAKOUT_ALERT = "BREAKOUT_ALERT"
    PULLBACK_ALERT = "PULLBACK_ALERT"
    RETEST_ALERT = "RETEST_ALERT"
    ENTRY_READY = "ENTRY_READY"
    INVALIDATED = "INVALIDATED"
    EXPIRED = "EXPIRED"
    STOP_UPDATE = "STOP_UPDATE"
    PARTIAL_EXIT = "PARTIAL_EXIT"
    EXIT = "EXIT"
    NEG_TREND_ALERT = "NEG_TREND_ALERT"


PREPARATION_STAGES = frozenset({
    NotificationStage.WATCHLIST,
    NotificationStage.SETUP_FORMING,
    NotificationStage.BREAKOUT_ALERT,
    NotificationStage.PULLBACK_ALERT,
    NotificationStage.RETEST_ALERT,
})


def is_actionable_entry_stage(stage: NotificationStage) -> bool:
    """Yalnızca ENTRY_READY eyleme geçirilebilir giriş sinyalidir."""
    return stage == NotificationStage.ENTRY_READY


@dataclass(frozen=True)
class SignalTimestampsR21:
    """R2.1 dokuz ayrı zaman damgası sözleşmesi (UTC)."""
    bar_close_ts: datetime
    data_available_ts: datetime
    decision_ts: datetime
    signal_created_ts: datetime
    notification_sent_ts: datetime | None
    earliest_actionable_ts: datetime
    virtual_entry_ts: datetime | None
    user_entry_ts: datetime | None
    expiry_ts: datetime


def compute_expiry_ts(bar_close_ts: datetime, timeframe: str) -> datetime:
    tf = timeframe.lower()
    if tf == "1h":
        return bar_close_ts + timedelta(minutes=120)
    if tf == "4h":
        return bar_close_ts + timedelta(minutes=240)
    if tf == "1d":
        return bar_close_ts + timedelta(hours=25)
    return bar_close_ts + timedelta(hours=4)


def build_r21_timestamps(
    *,
    bar_close_ts: datetime,
    timeframe: str,
    feed_lag_s: float = 2.0,
    decision_lag_s: float = 1.0,
    user_react_min: float = 1.0,
    notification_sent_ts: datetime | None = None,
    virtual_entry_ts: datetime | None = None,
    user_entry_ts: datetime | None = None,
) -> SignalTimestampsR21:
    b_ts = bar_close_ts.astimezone(timezone.utc) if bar_close_ts.tzinfo else bar_close_ts.replace(tzinfo=timezone.utc)
    avail = b_ts + timedelta(seconds=feed_lag_s)
    dec = avail + timedelta(seconds=decision_lag_s)
    created = dec
    sent = notification_sent_ts if notification_sent_ts is not None else created
    earliest = sent + timedelta(minutes=user_react_min)
    expiry = compute_expiry_ts(b_ts, timeframe)
    return SignalTimestampsR21(
        bar_close_ts=b_ts,
        data_available_ts=avail,
        decision_ts=dec,
        signal_created_ts=created,
        notification_sent_ts=sent,
        earliest_actionable_ts=earliest,
        virtual_entry_ts=virtual_entry_ts,
        user_entry_ts=user_entry_ts,
        expiry_ts=expiry,
    )


ManualEntryStatus = Literal[
    "ACCEPTED",
    "LATE_ENTRY_REJECTED",
    "INVALIDATED_STOP_BROKEN",
    "INVALIDATED_LOW_RR",
    "GAP_INVALIDATED",
]

MANUAL_DELAY_MINUTES: tuple[int, ...] = (5, 15, 30, 60)


@dataclass(frozen=True)
class ManualDelayEvaluation:
    delay_minutes: int
    status: ManualEntryStatus
    signal_close: float
    delayed_price: float
    drift_atr: float
    max_drift_atr: float
    remaining_rr: float | None
    reason: str


def evaluate_manual_entry_delay(
    *,
    delay_minutes: int,
    direction: Literal["long", "short"],
    signal_close: float,
    delayed_price: float,
    path_low: float,
    path_high: float,
    initial_stop: float,
    atr14: float,
    max_drift_atr: float,
    htf_sr_distance_price: float | None = None,
    session_open_gap_price: float | None = None,
    sl_min_atr: float = 0.4,
    sl_max_atr: float = 3.0,
) -> ManualDelayEvaluation:
    """5/15/30/60 dk manuel giriş gecikmesi çevrimdışı değerlendirmesi (open[t+1] kararda kullanılmaz)."""
    if not (is_finite_num(signal_close) and is_finite_num(delayed_price) and is_finite_num(atr14)) or atr14 <= 0:
        return ManualDelayEvaluation(
            delay_minutes=delay_minutes, status="INVALIDATED_STOP_BROKEN",
            signal_close=signal_close, delayed_price=delayed_price, drift_atr=0.0,
            max_drift_atr=max_drift_atr, remaining_rr=None, reason="invalid_numeric_inputs",
        )

    dir_sign = 1.0 if direction == "long" else -1.0
    drift_atr = dir_sign * (delayed_price - signal_close) / max(atr14, EPS)

    # 1. Seans açılış gap kontrolü
    if session_open_gap_price is not None and is_finite_num(session_open_gap_price):
        gap_atr = abs(session_open_gap_price - signal_close) / max(atr14, EPS)
        gap_stop_dist = abs(session_open_gap_price - initial_stop) / max(atr14, EPS)
        if gap_atr > max_drift_atr or gap_stop_dist < sl_min_atr or gap_stop_dist > sl_max_atr:
            return ManualDelayEvaluation(
                delay_minutes=delay_minutes, status="GAP_INVALIDATED",
                signal_close=signal_close, delayed_price=delayed_price,
                drift_atr=drift_atr, max_drift_atr=max_drift_atr,
                remaining_rr=None, reason=f"gap_atr={gap_atr:.3f}_exceeds_{max_drift_atr:.2f}",
            )

    # 2. Giriş öncesi stop kırılımı
    stop_broken = (path_low <= initial_stop) if direction == "long" else (path_high >= initial_stop)
    if stop_broken:
        return ManualDelayEvaluation(
            delay_minutes=delay_minutes, status="INVALIDATED_STOP_BROKEN",
            signal_close=signal_close, delayed_price=delayed_price,
            drift_atr=drift_atr, max_drift_atr=max_drift_atr,
            remaining_rr=None, reason="stop_breached_before_manual_entry",
        )

    # 3. Geç giriş (fiyat giriş bölgesinden kaçtı)
    if drift_atr > max_drift_atr:
        return ManualDelayEvaluation(
            delay_minutes=delay_minutes, status="LATE_ENTRY_REJECTED",
            signal_close=signal_close, delayed_price=delayed_price,
            drift_atr=drift_atr, max_drift_atr=max_drift_atr,
            remaining_rr=None, reason=f"drift_atr={drift_atr:.3f}_gt_{max_drift_atr:.2f}",
        )

    # 4. Hedefe/HTF direncine kalan R:R < 1.0 kontrolü
    stop_dist = abs(delayed_price - initial_stop)
    rem_rr: float | None = None
    if htf_sr_distance_price is not None and is_finite_num(htf_sr_distance_price) and stop_dist > EPS:
        rem_rr = htf_sr_distance_price / stop_dist
        if rem_rr < 1.0:
            return ManualDelayEvaluation(
                delay_minutes=delay_minutes, status="INVALIDATED_LOW_RR",
                signal_close=signal_close, delayed_price=delayed_price,
                drift_atr=drift_atr, max_drift_atr=max_drift_atr,
                remaining_rr=rem_rr, reason=f"remaining_rr={rem_rr:.3f}_lt_1.0",
            )

    return ManualDelayEvaluation(
        delay_minutes=delay_minutes, status="ACCEPTED",
        signal_close=signal_close, delayed_price=delayed_price,
        drift_atr=drift_atr, max_drift_atr=max_drift_atr,
        remaining_rr=rem_rr, reason="within_entry_zone_and_valid",
    )


def evaluate_delay_grid(
    *,
    direction: Literal["long", "short"],
    signal_close: float,
    delay_prices: dict[int, tuple[float, float, float]],  # delay_min -> (P_delay, path_low, path_high)
    initial_stop: float,
    atr14: float,
    max_drift_atr: float,
    htf_sr_distance_price: float | None = None,
    session_open_gap_price: float | None = None,
) -> dict[int, ManualDelayEvaluation]:
    """5, 15, 30 ve 60 dk gecikme ızgarasını toplu değerlendirir."""
    out: dict[int, ManualDelayEvaluation] = {}
    for m in MANUAL_DELAY_MINUTES:
        if m not in delay_prices:
            continue
        p_d, p_lo, p_hi = delay_prices[m]
        out[m] = evaluate_manual_entry_delay(
            delay_minutes=m, direction=direction, signal_close=signal_close,
            delayed_price=p_d, path_low=p_lo, path_high=p_hi,
            initial_stop=initial_stop, atr14=atr14, max_drift_atr=max_drift_atr,
            htf_sr_distance_price=htf_sr_distance_price,
            session_open_gap_price=session_open_gap_price,
        )
    return out


@dataclass(frozen=True)
class NotificationGroup:
    group_id: str
    instrument_id: str
    decision_ts: datetime
    relation: Literal["SINGLE", "CONFLUENCE_SAME_DIR", "CONFLICT_OPPOSITE_DIR"]
    directions: tuple[str, ...]
    strategy_ids: tuple[str, ...]
    signal_ids: tuple[str, ...]


def group_multi_strategy_signals(signals: Sequence[dict]) -> list[NotificationGroup]:
    """Ham sinyalleri kaybetmeden aynı enstrüman+bar için bildirim gruplaması üretir."""
    buckets: dict[tuple[str, str], list[dict]] = {}
    for s in signals:
        iid = str(s["instrument_id"])
        dts = s["decision_ts"]
        dts_iso = dts.isoformat() if isinstance(dts, datetime) else str(dts)
        buckets.setdefault((iid, dts_iso), []).append(s)

    groups: list[NotificationGroup] = []
    for (iid, dts_iso), items in sorted(buckets.items()):
        dirs = tuple(sorted({str(x["direction"]) for x in items}))
        strats = tuple(sorted({str(x["strategy_id"]) for x in items}))
        sids = tuple(sorted(str(x["signal_id"]) for x in items))
        if len(items) == 1:
            rel: Literal["SINGLE", "CONFLUENCE_SAME_DIR", "CONFLICT_OPPOSITE_DIR"] = "SINGLE"
        elif len(dirs) == 1:
            rel = "CONFLUENCE_SAME_DIR"
        else:
            rel = "CONFLICT_OPPOSITE_DIR"
        raw_key = f"{iid}|{dts_iso}|{','.join(sids)}"
        gid = "grp_" + hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:16]
        dts_obj = items[0]["decision_ts"]
        if not isinstance(dts_obj, datetime):
            dts_obj = datetime.fromisoformat(dts_iso)
        groups.append(
            NotificationGroup(
                group_id=gid,
                instrument_id=iid,
                decision_ts=dts_obj,
                relation=rel,
                directions=dirs,
                strategy_ids=strats,
                signal_ids=sids,
            )
        )
    return groups


def format_dry_run_telegram(
    *,
    stage: NotificationStage,
    instrument_id: str,
    strategy_id: str,
    strategy_version: str,
    timeframe: str,
    direction: str,
    signal_close: float,
    initial_stop: float,
    entry_zone: tuple[float, float],
    exit_policy: str,
    timestamps: SignalTimestampsR21,
    reason: str,
    group_id: str | None = None,
    session_closed_pending_open: bool = False,
) -> dict:
    """Gerçek Telegram çağrısı yapmadan dry-run bildirim payload'ı üretir."""
    priority = "HIGH_ACTIONABLE" if is_actionable_entry_stage(stage) else "LOW_INFO"
    tags = [stage.value]
    if session_closed_pending_open:
        tags.append("SESSION_CLOSED_PENDING_OPEN")
    text = (
        f"[DRY-RUN][{'/'.join(tags)}] {instrument_id} ({timeframe}) | "
        f"{strategy_id} v{strategy_version} | {direction.upper()} | "
        f"RefClose={signal_close:.4f} | Stop={initial_stop:.4f} | "
        f"Zone=[{entry_zone[0]:.4f}, {entry_zone[1]:.4f}] | Exit={exit_policy} | "
        f"Expiry={timestamps.expiry_ts.isoformat()} | Reason={reason}"
    )
    return {
        "dry_run": True,
        "sent_over_network": False,
        "priority": priority,
        "actionable_entry": is_actionable_entry_stage(stage),
        "stage": stage.value,
        "group_id": group_id,
        "direction": direction,
        "timeframe": timeframe,
        "signal_close": round(float(signal_close), 6),
        "initial_stop": round(float(initial_stop), 6),
        "entry_zone": [round(float(entry_zone[0]), 6), round(float(entry_zone[1]), 6)],
        "exit_policy": exit_policy,
        "timestamps": {
            "bar_close_ts": timestamps.bar_close_ts.isoformat(),
            "expiry_ts": timestamps.expiry_ts.isoformat(),
        },
        "text": text,
    }


# =============================================================================
# FAZ E — HOLDOUT-KILITLI MALIYET SONRASI NET-R SWING DEGERLENDIRME CEKIRDEGI
# =============================================================================


@dataclass(frozen=True)
class SwingCostProfile:
    """Islem maliyeti modeli (bps cinsinden; tek yon komisyon + giris/cikis/stop kaymasi)."""

    fee_bps_per_side: float = 10.0
    entry_slip_bps: float = 2.0
    exit_slip_bps: float = 2.0
    stop_slip_bps: float = 5.0


@dataclass(frozen=True)
class SwingTradeEvalResult:
    """Tek sanal swing isleminin maliyet oncesi ve maliyet sonrasi net R sonucu."""

    signal_id: str
    instrument_id: str
    strategy_id: str
    timeframe: str
    exit_policy: str
    direction: Literal["long", "short"]
    entry_price: float
    effective_entry_price: float
    initial_stop: float
    exit_price: float | None
    bars_held: int
    closed: bool
    exit_reason: str
    partial_taken: bool
    gross_r: float
    cost_r: float
    net_r: float


def evaluate_swing_trade_after_costs(
    *,
    signal_id: str,
    instrument_id: str,
    strategy_id: str,
    timeframe: str,
    exit_policy: str,
    direction: Literal["long", "short"],
    entry_price: float,
    initial_stop: float,
    entry_atr: float,
    future_bars: Sequence[object],
    cost: SwingCostProfile = SwingCostProfile(),
    allow_holdout: bool = False,
    atr14_series: Sequence[float | None] | None = None,
    close_exit_refs: Sequence[float | None] | None = None,
    confirmed_hls: Sequence[float | None] | None = None,
    confirmed_lhs: Sequence[float | None] | None = None,
    htf_stage_invalids: Sequence[bool] | None = None,
    chandelier_n: float = 3.0,
    partial_r: float = 2.0,
    partial_frac: float = 0.40,
    time_stop_bars: int = 8,
    fixed_target_r: float = 2.0,
    force_close_at_end: bool = False,
) -> SwingTradeEvalResult:
    """Tek bir swing sinyalini 7 cikis politikasindan biriyle (EX-A..EX-G) maliyet sonrasi net R olarak degerlendirir.

    - >= 2026-05-01 UTC holdout barlarini acik izin olmadan kesin reddeder (DataError: holdout_locked).
    - Optimizasyon veya ML egitimi yapmaz; yalnizca deterministik muhasebe ve cikis simulasyonu uygular.
    """
    from ..marketdata.adapter import assert_not_in_swing_holdout
    from .exit_policies import evaluate_exit_bar, init_exit_state

    for b in future_bars:
        ots = getattr(b, "open_ts", None)
        cts = getattr(b, "close_ts", None)
        if ots is not None:
            assert_not_in_swing_holdout(ots, allow_holdout=allow_holdout)
        if cts is not None:
            assert_not_in_swing_holdout(cts, allow_holdout=allow_holdout)

    dir_sign = 1.0 if direction == "long" else -1.0
    risk_dist = abs(float(entry_price) - float(initial_stop))
    if risk_dist <= EPS:
        return SwingTradeEvalResult(
            signal_id, instrument_id, strategy_id, timeframe, exit_policy, direction,
            entry_price, entry_price, initial_stop, None, 0, False, "zero_risk_distance",
            False, 0.0, 0.0, 0.0,
        )

    ent_slip = abs(cost.entry_slip_bps) / 10_000.0
    eff_entry = entry_price * (1.0 + ent_slip) if direction == "long" else entry_price * (1.0 - ent_slip)
    fee_rate = abs(cost.fee_bps_per_side) / 10_000.0
    ex_slip = abs(cost.exit_slip_bps) / 10_000.0
    st_slip = abs(cost.stop_slip_bps) / 10_000.0

    st = init_exit_state(
        policy=exit_policy,  # type: ignore[arg-type]
        direction=direction,
        entry_price=entry_price,
        entry_bar_idx=0,
        entry_atr=entry_atr,
        initial_stop=initial_stop,
        chandelier_n=chandelier_n,
        partial_r=partial_r,
        partial_frac=partial_frac,
        time_stop_bars=time_stop_bars,
        fixed_target_r=fixed_target_r,
    )

    gross_r = 0.0
    cost_r = (abs(eff_entry - entry_price) + eff_entry * fee_rate) / risk_dist
    last_exit_px: float | None = None
    last_reason = "still_open"
    closed = False
    bars_held = 0

    for k, b in enumerate(future_bars, start=1):
        bars_held = k
        bar_atr = (
            float(atr14_series[k - 1])
            if (
                atr14_series is not None
                and k - 1 < len(atr14_series)
                and atr14_series[k - 1] is not None
                and is_finite_num(atr14_series[k - 1])
                and float(atr14_series[k - 1]) > 0
            )
            else entry_atr
        )
        ev = evaluate_exit_bar(
            st,
            bar_idx=k,
            bar_open=float(getattr(b, "open")),
            bar_high=float(getattr(b, "high")),
            bar_low=float(getattr(b, "low")),
            bar_close=float(getattr(b, "close")),
            atr14=bar_atr,
            close_exit_ref=close_exit_refs[k - 1] if (close_exit_refs and k - 1 < len(close_exit_refs)) else None,
            confirmed_hl=confirmed_hls[k - 1] if (confirmed_hls and k - 1 < len(confirmed_hls)) else None,
            confirmed_lh=confirmed_lhs[k - 1] if (confirmed_lhs and k - 1 < len(confirmed_lhs)) else None,
            htf_stage_invalid=bool(htf_stage_invalids[k - 1]) if (htf_stage_invalids and k - 1 < len(htf_stage_invalids)) else False,
        )
        st = ev.state
        if ev.exit_price is not None and ev.closed_qty_frac > 0.0:
            raw_px = float(ev.exit_price)
            is_stop = "stop" in ev.reason
            slp = st_slip if is_stop else ex_slip
            eff_exit = raw_px * (1.0 - slp) if direction == "long" else raw_px * (1.0 + slp)
            leg_gross = dir_sign * (raw_px - entry_price) / risk_dist
            leg_cost = (abs(raw_px - eff_exit) + eff_exit * fee_rate) / risk_dist
            gross_r += leg_gross * float(ev.closed_qty_frac)
            cost_r += leg_cost * float(ev.closed_qty_frac)
            last_exit_px = eff_exit
            last_reason = ev.reason
        if ev.action == "EXIT":
            closed = True
            break

    if force_close_at_end and not closed and len(future_bars) > 0 and st.remaining_qty_frac > 0.0:
        raw_px = float(getattr(future_bars[-1], "close"))
        eff_exit = raw_px * (1.0 - ex_slip) if direction == "long" else raw_px * (1.0 + ex_slip)
        leg_gross = dir_sign * (raw_px - entry_price) / risk_dist
        leg_cost = (abs(raw_px - eff_exit) + eff_exit * fee_rate) / risk_dist
        gross_r += leg_gross * float(st.remaining_qty_frac)
        cost_r += leg_cost * float(st.remaining_qty_frac)
        last_exit_px = eff_exit
        last_reason = "forced_mtm_end"
        closed = True

    net_r = gross_r - cost_r
    return SwingTradeEvalResult(
        signal_id=signal_id,
        instrument_id=instrument_id,
        strategy_id=strategy_id,
        timeframe=timeframe,
        exit_policy=exit_policy,
        direction=direction,
        entry_price=entry_price,
        effective_entry_price=eff_entry,
        initial_stop=initial_stop,
        exit_price=last_exit_px,
        bars_held=bars_held,
        closed=closed,
        exit_reason=last_reason,
        partial_taken=st.partial_taken,
        gross_r=round(gross_r, 6),
        cost_r=round(cost_r, 6),
        net_r=round(net_r, 6),
    )


def summarize_swing_evaluation(results: Sequence[SwingTradeEvalResult]) -> dict[str, dict[str, float | int]]:
    """Strateji x Cikis Politikasi bazinda maliyet sonrasi durust performans ozeti (kayiplari gizlemez)."""
    buckets: dict[str, list[SwingTradeEvalResult]] = {}
    for r in results:
        if not r.closed:
            continue
        key = f"{r.strategy_id}|{r.exit_policy}"
        buckets.setdefault(key, []).append(r)

    summary: dict[str, dict[str, float | int]] = {}
    for key, items in sorted(buckets.items()):
        n = len(items)
        wins = sum(1 for x in items if x.net_r > 0.0)
        gross_sum = sum(x.gross_r for x in items)
        cost_sum = sum(x.cost_r for x in items)
        net_sum = sum(x.net_r for x in items)
        pos_sum = sum(x.net_r for x in items if x.net_r > 0.0)
        neg_sum = abs(sum(x.net_r for x in items if x.net_r < 0.0))
        pf = (pos_sum / neg_sum) if neg_sum > EPS else (float("inf") if pos_sum > 0 else 0.0)

        # Tepe-dip max drawdown (R cinsinden)
        eq = 0.0
        peak = 0.0
        max_dd = 0.0
        for x in items:
            eq += x.net_r
            if eq > peak:
                peak = eq
            dd = peak - eq
            if dd > max_dd:
                max_dd = dd

        summary[key] = {
            "n_closed": n,
            "win_rate": round(wins / n, 4),
            "gross_r_sum": round(gross_sum, 4),
            "cost_drag_r": round(cost_sum, 4),
            "net_r_sum": round(net_sum, 4),
            "expectancy_net_r": round(net_sum / n, 4),
            "profit_factor_net": round(pf, 4) if pf != float("inf") else 999.0,
            "max_drawdown_r": round(max_dd, 4),
        }
    return summary
