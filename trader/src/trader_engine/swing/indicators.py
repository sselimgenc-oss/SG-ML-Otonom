"""FAZ C — Ortak Gösterge Motoru ve Önbellek Katmanı (R2.1 Standardı).

11_ORTAK_MATEMATIKSEL_TANIMLAR.md ile birebir uyumludur:
- Saf Python stdlib + math (harici ağır bağımlılık yok).
- Donchian [t-N:t] ve Volume SMA [t-N:t] katı half-open dilimdir (bar t hariç).
- Bollinger Bands popülasyon standart sapması (ddof=0) kullanır.
- Fraktal pivotlar yalnızca p + n bar kapandığında onaylanır (nedensel).
- Önbellek (instrument_id, timeframe, indicator, params, data_version) ile izoledir.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Sequence

EPS = 1e-12


def is_finite_num(x: Any) -> bool:
    return (not isinstance(x, bool)) and isinstance(x, (int, float)) and math.isfinite(float(x))


def floor_tick(price: float, tick: float) -> float:
    if not is_finite_num(price) or not is_finite_num(tick) or tick <= 0:
        return price
    return math.floor((price / tick) + 1e-12) * tick


def ceil_tick(price: float, tick: float) -> float:
    if not is_finite_num(price) or not is_finite_num(tick) or tick <= 0:
        return price
    return math.ceil((price / tick) - 1e-12) * tick


def sma(values: Sequence[float], n: int) -> list[float]:
    if n <= 0:
        raise ValueError("SMA periyodu pozitif olmalıdır")
    out = [math.nan] * len(values)
    if len(values) < n:
        return out
    for i in range(n - 1, len(values)):
        window = values[i - n + 1 : i + 1]
        if any(not is_finite_num(v) for v in window):
            out[i] = math.nan
        else:
            out[i] = sum(window) / n
    return out


def ema(values: Sequence[float], n: int) -> list[float]:
    if n <= 0:
        raise ValueError("EMA periyodu pozitif olmalıdır")
    out = [math.nan] * len(values)
    if len(values) < n:
        return out
    alpha = 2.0 / (n + 1.0)
    seed_win = values[:n]
    if any(not is_finite_num(v) for v in seed_win):
        return out
    prev = sum(seed_win) / n
    out[n - 1] = prev
    for i in range(n, len(values)):
        v = values[i]
        if not is_finite_num(v) or not is_finite_num(prev):
            out[i] = math.nan
            prev = math.nan
        else:
            prev = alpha * v + (1.0 - alpha) * prev
            out[i] = prev
    return out


def true_range(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float]) -> list[float]:
    m = len(closes)
    out = [math.nan] * m
    if m == 0:
        return out
    if is_finite_num(highs[0]) and is_finite_num(lows[0]):
        out[0] = float(highs[0]) - float(lows[0])
    for i in range(1, m):
        h, l, pc = highs[i], lows[i], closes[i - 1]
        if not (is_finite_num(h) and is_finite_num(l) and is_finite_num(pc)):
            out[i] = math.nan
        else:
            out[i] = max(h - l, abs(h - pc), abs(l - pc))
    return out


def wilder_atr(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], n: int = 14) -> list[float]:
    if n <= 0:
        raise ValueError("ATR periyodu pozitif olmalıdır")
    tr = true_range(highs, lows, closes)
    out = [math.nan] * len(tr)
    if len(tr) < n:
        return out
    seed = tr[:n]
    if any(not is_finite_num(v) for v in seed):
        return out
    prev = sum(seed) / n
    out[n - 1] = prev
    for i in range(n, len(tr)):
        v = tr[i]
        if not is_finite_num(v) or not is_finite_num(prev):
            out[i] = math.nan
            prev = math.nan
        else:
            prev = ((n - 1.0) * prev + v) / n
            out[i] = prev
    return out


def wilder_rsi(closes: Sequence[float], n: int = 14) -> list[float]:
    if n <= 0:
        raise ValueError("RSI periyodu pozitif olmalıdır")
    m = len(closes)
    out = [math.nan] * m
    if m <= n:
        return out
    gains = [0.0] * m
    losses = [0.0] * m
    for i in range(1, m):
        if not (is_finite_num(closes[i]) and is_finite_num(closes[i - 1])):
            gains[i] = math.nan
            losses[i] = math.nan
        else:
            d = closes[i] - closes[i - 1]
            gains[i] = max(d, 0.0)
            losses[i] = max(-d, 0.0)
    if any(not is_finite_num(x) for x in gains[1 : n + 1]):
        return out
    avg_g = sum(gains[1 : n + 1]) / n
    avg_l = sum(losses[1 : n + 1]) / n

    def _rsi_val(g: float, l: float) -> float:
        if g == 0.0 and l == 0.0:
            return 50.0
        if l == 0.0:
            return 100.0
        rs = g / l
        return 100.0 - (100.0 / (1.0 + rs))

    out[n] = _rsi_val(avg_g, avg_l)
    for i in range(n + 1, m):
        if not (is_finite_num(gains[i]) and is_finite_num(losses[i])):
            out[i] = math.nan
            avg_g = math.nan
            avg_l = math.nan
        else:
            avg_g = ((n - 1.0) * avg_g + gains[i]) / n
            avg_l = ((n - 1.0) * avg_l + losses[i]) / n
            out[i] = _rsi_val(avg_g, avg_l)
    return out


def adx_dmi(
    highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], n: int = 14
) -> tuple[list[float], list[float], list[float]]:
    m = len(closes)
    adx = [math.nan] * m
    pdi = [math.nan] * m
    mdi = [math.nan] * m
    if m < 2 * n:
        return adx, pdi, mdi
    tr = true_range(highs, lows, closes)
    pdm = [0.0] * m
    mdm = [0.0] * m
    for i in range(1, m):
        if not (is_finite_num(highs[i]) and is_finite_num(highs[i - 1]) and is_finite_num(lows[i]) and is_finite_num(lows[i - 1])):
            pdm[i] = math.nan
            mdm[i] = math.nan
            continue
        up = highs[i] - highs[i - 1]
        dn = lows[i - 1] - lows[i]
        pdm[i] = up if (up > dn and up > 0.0) else 0.0
        mdm[i] = dn if (dn > up and dn > 0.0) else 0.0

    if any(not is_finite_num(x) for x in tr[1 : n + 1] + pdm[1 : n + 1] + mdm[1 : n + 1]):
        return adx, pdi, mdi

    sm_tr = sum(tr[1 : n + 1])
    sm_p = sum(pdm[1 : n + 1])
    sm_m = sum(mdm[1 : n + 1])
    dx = [math.nan] * m
    for i in range(n, m):
        if i > n:
            if not (is_finite_num(tr[i]) and is_finite_num(pdm[i]) and is_finite_num(mdm[i])):
                break
            sm_tr = sm_tr - (sm_tr / n) + tr[i]
            sm_p = sm_p - (sm_p / n) + pdm[i]
            sm_m = sm_m - (sm_m / n) + mdm[i]
        denom_tr = max(sm_tr, EPS)
        pdi[i] = 100.0 * sm_p / denom_tr
        mdi[i] = 100.0 * sm_m / denom_tr
        dx[i] = 100.0 * abs(pdi[i] - mdi[i]) / max(pdi[i] + mdi[i], EPS)

    # First ADX at 2*n - 1
    first_dx = dx[n : 2 * n]
    if len(first_dx) == n and all(is_finite_num(v) for v in first_dx):
        prev_adx = sum(first_dx) / n
        adx[2 * n - 1] = prev_adx
        for i in range(2 * n, m):
            if not is_finite_num(dx[i]):
                adx[i] = math.nan
                prev_adx = math.nan
            else:
                prev_adx = ((n - 1.0) * prev_adx + dx[i]) / n
                adx[i] = prev_adx
    return adx, pdi, mdi


def donchian_channel(
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    n: int = 20,
    mode: str = "DC_HIGH_LOW",
) -> tuple[list[float], list[float]]:
    """Katı half-open [t-n:t] Donchian kanalı: bar t kesinlikle dahil edilmez."""
    m = len(closes)
    upper = [math.nan] * m
    lower = [math.nan] * m
    if n <= 0 or m <= n:
        return upper, lower
    hi_src = closes if mode == "DC_CLOSE" else highs
    lo_src = closes if mode == "DC_CLOSE" else lows
    for t in range(n, m):
        w_hi = hi_src[t - n : t]
        w_lo = lo_src[t - n : t]
        if any(not is_finite_num(v) for v in w_hi) or any(not is_finite_num(v) for v in w_lo):
            continue
        upper[t] = max(w_hi)
        lower[t] = min(w_lo)
    return upper, lower


def bollinger_bands(
    closes: Sequence[float], n: int = 20, k: float = 2.0
) -> tuple[list[float], list[float], list[float], list[float]]:
    """Bollinger Bands (ddof=0 popülasyon std) ve BBW."""
    m = len(closes)
    mid = [math.nan] * m
    upper = [math.nan] * m
    lower = [math.nan] * m
    bbw = [math.nan] * m
    if n <= 0 or m < n:
        return mid, upper, lower, bbw
    for i in range(n - 1, m):
        w = closes[i - n + 1 : i + 1]
        if any(not is_finite_num(v) for v in w):
            continue
        mu = sum(w) / n
        var = sum((x - mu) ** 2 for x in w) / n  # ddof=0
        sd = math.sqrt(var)
        u = mu + k * sd
        lo = mu - k * sd
        mid[i] = mu
        upper[i] = u
        lower[i] = lo
        bbw[i] = (u - lo) / max(abs(mu), EPS)
    return mid, upper, lower, bbw


def percentile_threshold(series: Sequence[float], t: int, lookback: int = 100, pct: float = 20.0) -> float:
    """Half-open [t-lookback:t] penceresinde pct yüzdelik eşiği (nedensel)."""
    if t < lookback:
        return math.nan
    w = [v for v in series[t - lookback : t] if is_finite_num(v)]
    if len(w) < lookback:
        return math.nan
    w.sort()
    pos = (pct / 100.0) * (len(w) - 1)
    lo_i = int(math.floor(pos))
    hi_i = int(math.ceil(pos))
    if lo_i == hi_i:
        return w[lo_i]
    frac = pos - lo_i
    return w[lo_i] * (1.0 - frac) + w[hi_i] * frac


def volume_sma(volumes: Sequence[float], n: int = 20) -> list[float]:
    """Half-open [t-n:t] hacim ortalaması (bar t hariç)."""
    m = len(volumes)
    out = [math.nan] * m
    if n <= 0 or m <= n:
        return out
    for t in range(n, m):
        w = volumes[t - n : t]
        if any(not is_finite_num(v) for v in w):
            continue
        out[t] = sum(w) / n
    return out


def atr_normalized_trend_separation(ema_a: float, ema_b: float, atr_val: float) -> float:
    if not (is_finite_num(ema_a) and is_finite_num(ema_b) and is_finite_num(atr_val)) or atr_val <= 0:
        return math.nan
    return abs(ema_a - ema_b) / max(atr_val, EPS)


def confirmed_pivots(
    highs: Sequence[float], lows: Sequence[float], n: int = 3, up_to_idx: int | None = None
) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    """Onaylı fraktal swing high/low pivotları: pivot p yalnızca p + n <= t iken bilinir."""
    last_t = (len(highs) - 1) if up_to_idx is None else min(up_to_idx, len(highs) - 1)
    sh: list[tuple[int, float]] = []
    sl: list[tuple[int, float]] = []
    if last_t < 2 * n:
        return sh, sl
    for p in range(n, last_t - n + 1):
        wh = highs[p - n : p + n + 1]
        wl = lows[p - n : p + n + 1]
        if all(is_finite_num(v) for v in wh) and highs[p] == max(wh):
            sh.append((p, float(highs[p])))
        if all(is_finite_num(v) for v in wl) and lows[p] == min(wl):
            sl.append((p, float(lows[p])))
    return sh, sl


def chandelier_stop_update(
    prev_sl: float, extreme_since_entry: float, atr_val: float, direction: str, n_mult: float = 3.0
) -> float:
    """Monoton Chandelier Exit güncellemesi: stop asla geriye gevşetilemez."""
    if not (is_finite_num(extreme_since_entry) and is_finite_num(atr_val)) or atr_val <= 0:
        return prev_sl
    if direction == "long":
        cand = extreme_since_entry - n_mult * atr_val
        return max(prev_sl, cand) if is_finite_num(prev_sl) else cand
    cand = extreme_since_entry + n_mult * atr_val
    return min(prev_sl, cand) if is_finite_num(prev_sl) else cand


def kaufman_er(closes: Sequence[float], n: int = 10) -> list[float]:
    m = len(closes)
    out = [math.nan] * m
    if n <= 0 or m <= n:
        return out
    for t in range(n, m):
        if not (is_finite_num(closes[t]) and is_finite_num(closes[t - n])):
            continue
        diffs = [abs(closes[i] - closes[i - 1]) for i in range(t - n + 1, t + 1)]
        if any(not is_finite_num(d) for d in diffs):
            continue
        out[t] = abs(closes[t] - closes[t - n]) / max(sum(diffs), EPS)
    return out


def atr_percentile(atr: Sequence[float], closes: Sequence[float], lookback: int = 100) -> list[float]:
    m = len(closes)
    norm = [
        (atr[i] / max(abs(closes[i]), EPS)) if (is_finite_num(atr[i]) and is_finite_num(closes[i]) and closes[i] > 0) else math.nan
        for i in range(m)
    ]
    out = [math.nan] * m
    for t in range(lookback, m):
        if not is_finite_num(norm[t]):
            continue
        w = [v for v in norm[t - lookback : t] if is_finite_num(v)]
        if len(w) < lookback:
            continue
        out[t] = sum(1 for v in w if v <= norm[t]) / float(len(w))
    return out


def avwap(
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    volumes: Sequence[float],
    anchor_idx: int,
) -> list[float]:
    m = len(closes)
    out = [math.nan] * m
    if anchor_idx < 0 or anchor_idx >= m:
        return out
    cum_pv = 0.0
    cum_v = 0.0
    for i in range(anchor_idx, m):
        if not (is_finite_num(highs[i]) and is_finite_num(lows[i]) and is_finite_num(closes[i]) and is_finite_num(volumes[i])):
            out[i] = math.nan
            continue
        tp = (highs[i] + lows[i] + closes[i]) / 3.0
        v = max(float(volumes[i]), 0.0)
        cum_pv += tp * v
        cum_v += v
        out[i] = cum_pv / max(cum_v, EPS) if cum_v > 0 else math.nan
    return out


@dataclass(frozen=True)
class CacheKey:
    instrument_id: str
    timeframe: str
    indicator: str
    params: tuple[Any, ...]
    data_version: str


class IndicatorCache:
    """Enstrüman, zaman dilimi, parametre ve veri sürümü izole gösterge önbelleği."""

    def __init__(self) -> None:
        self._store: dict[CacheKey, Any] = {}
        self.hits: int = 0
        self.misses: int = 0

    def get_or_compute(
        self,
        *,
        instrument_id: str,
        timeframe: str,
        indicator: str,
        params: tuple[Any, ...],
        data_version: str,
        compute_fn,
    ) -> Any:
        key = CacheKey(
            instrument_id=instrument_id,
            timeframe=timeframe,
            indicator=indicator,
            params=params,
            data_version=data_version,
        )
        if key in self._store:
            self.hits += 1
            return self._store[key]
        self.misses += 1
        val = compute_fn()
        self._store[key] = val
        return val

    def clear(self) -> None:
        self._store.clear()
        self.hits = 0
        self.misses = 0

    def __len__(self) -> int:
        return len(self._store)
