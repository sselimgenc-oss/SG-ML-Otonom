"""Faz 2/3 — Nedensel Evren, Benchmark ve Piyasa Rejimi Bağlamı (F10, F13, F14, F23).

Yalnızca paper_live_bars.sqlite'ta zaten bulunan kapanmış barları kullanır:
- Harici ücretli veri veya yeni ağ çağrısı yoktur.
- Geleceğe bakış (lookahead) yasaktır: tüm hesaplamalar close_ts <= decision_ts ile sınırlandırılır.
- Yeterli emsal enstrüman (< 2) yoksa sahte değer üretmez, açıkça None döner.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .indicators import EPS, ema, is_finite_num

_ANCHOR_KEYWORDS: dict[str, tuple[str, ...]] = {
    "crypto": ("BTCUSDT", "BTCUSD"),
    "commodity": ("XAUUSD",),
}


@dataclass(frozen=True)
class MarketFeatureContext:
    universe_rs_percentile: float | None = None
    sector_rs_value: float | None = None
    benchmark_closes: tuple[float, ...] | None = None
    index_trend_alignment: float | None = None
    peer_count: int = 0
    benchmark_source: str = "none"


def _causal_closes(bars: Sequence[Any], decision_ts: datetime, max_bars: int = 120) -> list[float]:
    out: list[float] = []
    for b in bars:
        ts = getattr(b, "close_ts", None)
        if ts is not None and ts > decision_ts:
            continue
        c = getattr(b, "close", None)
        if is_finite_num(c) and float(c) > 0.0:
            out.append(float(c))
    return out[-max_bars:] if len(out) > max_bars else out


def _ret_n(closes: Sequence[float], lookback: int = 20) -> float | None:
    if len(closes) <= lookback:
        return None
    base = closes[-(lookback + 1)]
    last = closes[-1]
    if not (is_finite_num(base) and is_finite_num(last)) or base <= EPS:
        return None
    return (last - base) / base


def _equal_weight_index(peer_closes: Sequence[Sequence[float]], min_len: int = 21) -> list[float] | None:
    valid = [list(c) for c in peer_closes if len(c) >= min_len]
    if len(valid) < 2:
        return None
    common_len = min(len(c) for c in valid)
    if common_len < min_len:
        return None
    tails = [c[-common_len:] for c in valid]
    bases = [t[0] for t in tails]
    if any(b <= EPS for b in bases):
        return None
    idx: list[float] = []
    n_peers = float(len(tails))
    for i in range(common_len):
        idx.append(100.0 * sum(tails[p][i] / bases[p] for p in range(len(tails))) / n_peers)
    return idx


def compute_market_feature_context(
    *,
    instrument_id: str,
    direction: str,
    decision_ts: datetime,
    market: str,
    market_bars_by_inst: Mapping[str, Sequence[Any]],
    rs_lookback: int = 20,
) -> MarketFeatureContext:
    """Aynı piyasadaki kapanmış barlardan F10, F13, F14 ve F23 bağlamını nedensel olarak üretir."""
    if not market_bars_by_inst:
        return MarketFeatureContext()

    causal_map: dict[str, list[float]] = {}
    for iid, bars in market_bars_by_inst.items():
        cs = _causal_closes(bars, decision_ts, max_bars=120)
        if len(cs) >= rs_lookback + 1:
            causal_map[iid] = cs

    peer_count = len(causal_map)
    if peer_count < 2 or instrument_id not in causal_map:
        return MarketFeatureContext(peer_count=peer_count)

    # 1. F10 (universe_rs_percentile: 0..100) & F13 (sector_rs_value: medyan üstü % getiri)
    rets: dict[str, float] = {}
    for iid, cs in causal_map.items():
        r = _ret_n(cs, lookback=rs_lookback)
        if r is not None:
            rets[iid] = r

    rs_pct: float | None = None
    sector_rs: float | None = None
    if len(rets) >= 2 and instrument_id in rets:
        my_r = rets[instrument_id]
        sorted_r = sorted(rets.values())
        below = sum(1 for v in sorted_r if v < my_r)
        equal = sum(1 for v in sorted_r if v == my_r)
        rs_pct = round(100.0 * (below + 0.5 * max(0, equal - 1)) / max(len(sorted_r) - 1, 1), 4)
        mid = len(sorted_r) // 2
        median_r = (
            sorted_r[mid]
            if len(sorted_r) % 2 == 1
            else 0.5 * (sorted_r[mid - 1] + sorted_r[mid])
        )
        sector_rs = round((my_r - median_r) * 100.0, 4)

    # 2. F14 benchmark serisi (kripto=BTC, emtia=XAU, hisse=eşit ağırlıklı piyasa sepeti)
    bench_closes: list[float] | None = None
    bench_source = "none"
    anchors = _ANCHOR_KEYWORDS.get(market.lower(), ())
    for kw in anchors:
        for iid, cs in causal_map.items():
            if kw in iid.upper() and len(cs) >= 21:
                bench_closes = cs
                bench_source = iid
                break
        if bench_closes is not None:
            break

    if bench_closes is None:
        bench_closes = _equal_weight_index(list(causal_map.values()), min_len=21)
        if bench_closes is not None:
            bench_source = f"{market.lower()}_equal_weight_basket"

    # 3. F23 (index_trend_alignment): benchmark EMA20/EMA50 + piyasa genişliği (close > EMA50)
    alignment: float | None = None
    bench_bull: bool | None = None
    if bench_closes is not None and len(bench_closes) >= 50:
        be20 = ema(bench_closes, 20)[-1]
        be50 = ema(bench_closes, 50)[-1]
        if is_finite_num(be20) and is_finite_num(be50):
            bench_bull = bool(be20 > be50)

    breadth_ok = 0
    breadth_total = 0
    for cs in causal_map.values():
        if len(cs) >= 50:
            e50 = ema(cs, 50)[-1]
            if is_finite_num(e50):
                breadth_total += 1
                if cs[-1] > e50:
                    breadth_ok += 1

    breadth_bull: bool | None = (breadth_ok / breadth_total >= 0.5) if breadth_total >= 2 else None
    if bench_bull is not None and breadth_bull is not None:
        if direction == "long":
            score = (1 if bench_bull else -1) + (1 if breadth_bull else -1)
        else:
            score = (1 if not bench_bull else -1) + (1 if not breadth_bull else -1)
        alignment = 1.0 if score == 2 else (-1.0 if score == -2 else 0.0)
    elif bench_bull is not None:
        aligned = bench_bull if direction == "long" else (not bench_bull)
        alignment = 1.0 if aligned else -1.0

    return MarketFeatureContext(
        universe_rs_percentile=rs_pct,
        sector_rs_value=sector_rs,
        benchmark_closes=tuple(bench_closes) if bench_closes is not None else None,
        index_trend_alignment=alignment,
        peer_count=peer_count,
        benchmark_source=bench_source,
    )
