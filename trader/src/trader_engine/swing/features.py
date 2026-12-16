"""FAZ C — ML Hazırlık, F01–F26 Özellik Katmanı ve Öğrenme Veri İlişkilendirmesi (Bölüm 8).

R2.1 features_final.json ile birebir uyumludur:
- Hesaplanabilir F01–F26 özellikleri yalnızca kapanmış barlardan üretilir (open[t+1] yasaktır).
- Harici veri gerektiren özellikler (endeks/sektör/bilanço/korelasyon) veri yoksa açıkça None + missing_reason ile işaretlenir; sahte değer üretilmez.
- ML pasifken skor kesinlikle None kalır.
- 7 kayıt katmanı (raw, tech_filtered, ml_accepted, ml_rejected, telegram_sent, user_manual_trades, virtual_outcomes_all) signal_id ile ilişkilendirilir; reddedilen sinyaller de araştırma amaçlı sanal sonuç takibine açıktır.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Sequence

from .indicators import (
    EPS,
    atr_normalized_trend_separation,
    atr_percentile,
    confirmed_pivots,
    ema,
    is_finite_num,
    kaufman_er,
    volume_sma,
    wilder_atr,
)

FEATURE_IDS_R21: tuple[str, ...] = tuple(f"F{i:02d}" for i in range(1, 27))


@dataclass(frozen=True)
class FeatureVectorR21:
    signal_id: str
    instrument_id: str
    timeframe: str
    decision_ts: datetime
    values: dict[str, float | int | str | None]
    missing_reasons: dict[str, str]


def compute_r21_features(
    *,
    signal_id: str,
    instrument_id: str,
    timeframe: str,
    direction: Literal["long", "short"],
    decision_ts: datetime,
    opens: Sequence[float],
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    volumes: Sequence[float],
    htf_closes: Sequence[float] | None = None,
    htf_highs: Sequence[float] | None = None,
    htf_lows: Sequence[float] | None = None,
    initial_stop: float | None = None,
    breakout_level: float | None = None,
    retest_bars_waited: int | None = None,
    estimated_cost_bps: float | None = None,
    benchmark_closes: Sequence[float] | None = None,
    sector_rs_value: float | None = None,
    universe_rs_percentile: float | None = None,
    index_trend_alignment: float | None = None,
    days_to_known_event: int | None = None,
    signal_freshness_s: float = 0.0,
) -> FeatureVectorR21:
    """R2.1 F01–F26 özelliklerini hesaplar; harici veri yoksa sahte değer yerine missing_reason yazar."""
    vals: dict[str, float | int | str | None] = {fid: None for fid in FEATURE_IDS_R21}
    missing: dict[str, str] = {}
    t = len(closes) - 1
    if t < 20:
        for fid in FEATURE_IDS_R21:
            missing[fid] = "insufficient_history"
        return FeatureVectorR21(signal_id, instrument_id, timeframe, decision_ts, vals, missing)

    e20 = ema(closes, 20)
    e50 = ema(closes, 50)
    atr14 = wilder_atr(highs, lows, closes, 14)
    vsma20 = volume_sma(volumes, 20)
    ker10 = kaufman_er(closes, 10)
    atrp = atr_percentile(atr14, closes, 100)
    atr_t = atr14[t]
    c_t = closes[t]
    dir_sign = 1.0 if direction == "long" else -1.0

    # F01: trend_strength (HTF varsa HTF EMA20-EMA50/ATR, yoksa LTF)
    if htf_closes and htf_highs and htf_lows and len(htf_closes) >= 50:
        he20 = ema(htf_closes, 20)[-1]
        he50 = ema(htf_closes, 50)[-1]
        hatr = wilder_atr(htf_highs, htf_lows, htf_closes, 14)[-1]
        sep = atr_normalized_trend_separation(he20, he50, hatr)
        vals["F01"] = sep if is_finite_num(sep) else None
    elif is_finite_num(e20[t]) and is_finite_num(e50[t]) and is_finite_num(atr_t) and atr_t > 0:
        vals["F01"] = atr_normalized_trend_separation(e20[t], e50[t], atr_t)
    if vals["F01"] is None:
        missing["F01"] = "insufficient_history_or_zero_atr"

    # F02: trend_age (ardışık EMA20 > EMA50 veya < EMA50 bar sayısı)
    if is_finite_num(e20[t]) and is_finite_num(e50[t]):
        age = 0
        for i in range(t, -1, -1):
            if not (is_finite_num(e20[i]) and is_finite_num(e50[i])):
                break
            ok = (e20[i] > e50[i]) if direction == "long" else (e20[i] < e50[i])
            if ok:
                age += 1
            else:
                break
        vals["F02"] = age
    else:
        missing["F02"] = "insufficient_history"

    # F03: ema_distance ((Close - EMA20) / ATR14)
    if is_finite_num(e20[t]) and is_finite_num(atr_t) and atr_t > 0:
        vals["F03"] = dir_sign * (c_t - e20[t]) / max(atr_t, EPS)
    else:
        missing["F03"] = "insufficient_history_or_zero_atr"

    # F04: ema_slope ((EMA20[t] - EMA20[t-5]) / ATR14[t])
    if t >= 25 and is_finite_num(e20[t]) and is_finite_num(e20[t - 5]) and is_finite_num(atr_t) and atr_t > 0:
        vals["F04"] = dir_sign * (e20[t] - e20[t - 5]) / max(atr_t, EPS)
    else:
        missing["F04"] = "insufficient_history_or_zero_atr"

    # F05 & F06: pullback_depth & pullback_duration (son 20 bar içindeki zirveden/dipten düzeltme)
    win_start = max(0, t - 20)
    if direction == "long":
        hi_w = max(highs[win_start : t + 1])
        lo_w = min(lows[win_start : t + 1])
        rng = max(hi_w - lo_w, EPS)
        vals["F05"] = (hi_w - lows[t]) / rng
        peak_idx = max(range(win_start, t + 1), key=lambda i: highs[i])
        vals["F06"] = t - peak_idx
    else:
        lo_w = min(lows[win_start : t + 1])
        hi_w = max(highs[win_start : t + 1])
        rng = max(hi_w - lo_w, EPS)
        vals["F05"] = (highs[t] - lo_w) / rng
        trough_idx = min(range(win_start, t + 1), key=lambda i: lows[i])
        vals["F06"] = t - trough_idx

    # F07: breakout_strength
    if breakout_level is not None and is_finite_num(atr_t) and atr_t > 0:
        vals["F07"] = dir_sign * (c_t - breakout_level) / max(atr_t, EPS)
    else:
        missing["F07"] = "not_applicable_or_no_breakout_level"

    # F08: breakout_volume (Vol[t] / SMA_Vol[t])
    if is_finite_num(vsma20[t]) and vsma20[t] > 0 and is_finite_num(volumes[t]) and volumes[t] > 0:
        vals["F08"] = volumes[t] / max(vsma20[t], EPS)
    else:
        missing["F08"] = "missing_or_zero_volume"

    # F09: retest_quality (yalnızca retest stratejilerinde)
    if retest_bars_waited is not None and is_finite_num(atr_t) and atr_t > 0:
        rng_ratio = (highs[t] - lows[t]) / max(atr_t, EPS)
        vals["F09"] = max(0.0, 1.0 - min(rng_ratio, 1.0))
    else:
        missing["F09"] = "not_applicable_non_retest"

    # F10: relative_strength (harici evren gerektirir — sahte değer üretilmez)
    if universe_rs_percentile is not None and is_finite_num(universe_rs_percentile):
        vals["F10"] = float(universe_rs_percentile)
    else:
        missing["F10"] = "external_data_required_cross_market_universe"

    # F11: atr_percentile
    if is_finite_num(atrp[t]):
        vals["F11"] = atrp[t]
    else:
        missing["F11"] = "insufficient_history_100_bars"

    # F12: market_regime (Kaufman ER tabanlı nedensel rejim)
    if is_finite_num(ker10[t]):
        vals["F12"] = "trending" if ker10[t] >= 0.35 else "ranging"
    else:
        missing["F12"] = "insufficient_history"

    # F13: sector_strength (harici sektör endeksi gerektirir)
    if sector_rs_value is not None and is_finite_num(sector_rs_value):
        vals["F13"] = float(sector_rs_value)
    else:
        missing["F13"] = "external_data_required_sector_index"

    # F14: correlation (benchmark barları gerektirir)
    if benchmark_closes is not None and len(benchmark_closes) >= 21 and len(closes) >= 21:
        r_a = [(closes[i] - closes[i - 1]) / max(abs(closes[i - 1]), EPS) for i in range(t - 19, t + 1)]
        b_t = len(benchmark_closes) - 1
        r_b = [(benchmark_closes[i] - benchmark_closes[i - 1]) / max(abs(benchmark_closes[i - 1]), EPS) for i in range(b_t - 19, b_t + 1)]
        ma, mb = sum(r_a) / len(r_a), sum(r_b) / len(r_b)
        cov = sum((a - ma) * (b - mb) for a, b in zip(r_a, r_b))
        va = math.sqrt(sum((a - ma) ** 2 for a in r_a))
        vb = math.sqrt(sum((b - mb) ** 2 for b in r_b))
        vals["F14"] = (cov / (va * vb)) if (va > EPS and vb > EPS) else 0.0
    else:
        missing["F14"] = "external_data_required_benchmark_series"

    # F15: liquidity (son 20 bar ortalama hacim * kapanış)
    if is_finite_num(vsma20[t]) and vsma20[t] > 0:
        vals["F15"] = vsma20[t] * c_t
    else:
        missing["F15"] = "missing_or_zero_volume"

    # F16: signal_freshness (saniye)
    vals["F16"] = float(signal_freshness_s)

    # F17: stop_distance (Close[t] tabanlı — open[t+1] KESİNLİKLE kullanılmaz)
    if initial_stop is not None and is_finite_num(atr_t) and atr_t > 0:
        vals["F17"] = abs(c_t - initial_stop) / max(atr_t, EPS)
    else:
        missing["F17"] = "no_initial_stop_or_zero_atr"

    # F18: expected_tx_cost (tahmini maliyet / stop mesafesi — Close[t] tabanlı)
    if estimated_cost_bps is not None and initial_stop is not None and abs(c_t - initial_stop) > EPS:
        cost_price = c_t * (estimated_cost_bps / 10_000.0)
        vals["F18"] = cost_price / abs(c_t - initial_stop)
    else:
        missing["F18"] = "no_cost_model_or_stop"

    # F19: pullback_order_in_trend (son 40 barda EMA20 temas sayısı)
    if is_finite_num(e20[t]):
        cnt = 0
        for i in range(max(20, t - 40), t + 1):
            if not is_finite_num(e20[i]):
                continue
            touched = (lows[i] <= e20[i] and closes[i] > e20[i]) if direction == "long" else (highs[i] >= e20[i] and closes[i] < e20[i])
            if touched:
                cnt += 1
        vals["F19"] = cnt
    else:
        missing["F19"] = "insufficient_history"

    # F20 & F21: primary_impulse_magnitude & impulse_to_correction_speed_ratio
    if t >= 15 and is_finite_num(atr_t) and atr_t > 0:
        imp = abs(closes[t - 5] - closes[t - 15]) / max(atr_t, EPS)
        corr = abs(closes[t] - closes[t - 5]) / max(atr_t, EPS)
        vals["F20"] = imp
        vals["F21"] = (imp / 10.0) / max(corr / 5.0, EPS)
    else:
        missing["F20"] = "insufficient_history"
        missing["F21"] = "insufficient_history"

    # F22: failed_breakout_count_recent (son 30 barda 20-bar kanalın üstüne fitil atıp içine kapanan barlar)
    if t >= 30:
        fails = 0
        for i in range(t - 10, t):
            if i < 20:
                continue
            hi20 = max(highs[i - 20 : i])
            lo20 = min(lows[i - 20 : i])
            if direction == "long" and highs[i] > hi20 and closes[i] <= hi20:
                fails += 1
            elif direction == "short" and lows[i] < lo20 and closes[i] >= lo20:
                fails += 1
        vals["F22"] = fails
    else:
        missing["F22"] = "insufficient_history"

    # F23: index_and_sector_trend_alignment (piyasa/endeks trend + genişlik uyumu)
    if index_trend_alignment is not None and is_finite_num(index_trend_alignment):
        vals["F23"] = float(index_trend_alignment)
    else:
        missing["F23"] = "external_data_required_index_and_sector"

    # F24: days_to_known_event_earnings (harici bilanço/olay takvimi gerektirir)
    if days_to_known_event is not None:
        vals["F24"] = int(days_to_known_event)
    else:
        missing["F24"] = "external_data_required_event_calendar"

    # F25: overnight_gap_risk (son 20 barda |Open[i] - Close[i-1]| / ATR14[t] ortalaması)
    if is_finite_num(atr_t) and atr_t > 0 and t >= 20:
        gaps = [abs(opens[i] - closes[i - 1]) / max(atr_t, EPS) for i in range(t - 19, t + 1)]
        vals["F25"] = sum(gaps) / len(gaps)
    else:
        missing["F25"] = "insufficient_history_or_zero_atr"

    # F26: htf_sr_distance (onaylı p+3 HTF pivot direncine/desteğine ATR mesafesi)
    if htf_highs and htf_lows and len(htf_highs) >= 7 and is_finite_num(atr_t) and atr_t > 0:
        sh, sl = confirmed_pivots(htf_highs, htf_lows, n=3)
        if direction == "long":
            above = [p for _, p in sh if p > c_t]
            if above:
                vals["F26"] = (min(above) - c_t) / max(atr_t, EPS)
            else:
                missing["F26"] = "no_confirmed_htf_resistance_above"
        else:
            below = [p for _, p in sl if p < c_t]
            if below:
                vals["F26"] = (c_t - max(below)) / max(atr_t, EPS)
            else:
                missing["F26"] = "no_confirmed_htf_support_below"
    else:
        missing["F26"] = "insufficient_htf_history_for_pivots"

    return FeatureVectorR21(signal_id, instrument_id, timeframe, decision_ts, vals, missing)


@dataclass
class LearningRecordLedger:
    """Bölüm 8: 7 öğrenme/takip kaydını signal_id ile bağlar; ML pasifken None skor korur."""
    raw: dict[str, dict[str, Any]] = field(default_factory=dict)
    tech_filtered: dict[str, dict[str, Any]] = field(default_factory=dict)
    ml_accepted: dict[str, dict[str, Any]] = field(default_factory=dict)
    ml_rejected: dict[str, dict[str, Any]] = field(default_factory=dict)
    telegram_sent: dict[str, dict[str, Any]] = field(default_factory=dict)
    user_manual_trades: dict[str, dict[str, Any]] = field(default_factory=dict)
    virtual_outcomes_all: dict[str, dict[str, Any]] = field(default_factory=dict)

    def record_raw(self, signal_id: str, payload: dict[str, Any]) -> None:
        self.raw[signal_id] = dict(payload)

    def record_tech_filtered(self, signal_id: str, payload: dict[str, Any]) -> None:
        self.tech_filtered[signal_id] = dict(payload)

    def record_ml_decision(
        self,
        signal_id: str,
        *,
        ml_active: bool,
        accepted: bool,
        ml_score: float | None = None,
        reason: str = "",
    ) -> None:
        """ML pasifken ml_score kesinlikle None kalır; kabul ve ret alternatif dallardır."""
        effective_score = ml_score if ml_active else None
        rec = {"signal_id": signal_id, "ml_active": ml_active, "ml_score": effective_score, "reason": reason}
        if accepted:
            self.ml_rejected.pop(signal_id, None)
            self.ml_accepted[signal_id] = rec
        else:
            self.ml_accepted.pop(signal_id, None)
            self.ml_rejected[signal_id] = rec

    def record_telegram_dry_run(self, signal_id: str, payload: dict[str, Any]) -> None:
        self.telegram_sent[signal_id] = dict(payload)

    def record_user_manual_trade(self, signal_id: str, payload: dict[str, Any]) -> None:
        self.user_manual_trades[signal_id] = dict(payload)

    def record_virtual_outcome(self, signal_id: str, payload: dict[str, Any]) -> None:
        """Hem kabul edilen hem reddedilen sinyallerin sanal sonucunu araştırma amaçlı kaydeder."""
        self.virtual_outcomes_all[signal_id] = dict(payload)
