"""FAZ E1 — Kripto-29 Gerçek Veri Pilot Backtesti (< 2026-05-01 Holdout Kilitli).

8 dondurulmuş R2.1 stratejisi (15 strateji-TF çifti) × 7 çıkış politikası (EX-A..EX-G)
× 4 manuel giriş gecikmesi (5, 15, 30, 60 dk) üzerinde maliyet sonrası net-R
performansını ve gecikme kabul/ret oranlarını hesaplar.

Not:
- `trader/var/faz_d_bars.sqlite` içindeki 1h/4h/1d/1w barları kullanılır.
- `>= 2026-05-01T00:00:00Z` holdout verisine kesinlikle erişilmez.
- 5/15/30 dk gecikme fiyatları için alt-dakikalık veri bulunmadığından bir sonraki
  1h barı içinde doğrusal interpolasyon proxy'si kullanılır (`60 dk` tam sonraki 1h kapanışıdır);
  giriş öncesi stop kırılımı kontrolünde `next_1h.low`/`next_1h.high` kullanılır.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import time
from bisect import bisect_right
from pathlib import Path
from typing import Any, Literal

from trader_engine.instruments import AssetClass, InstrumentMetadata, load_universe_config
from trader_engine.marketdata.adapter import (
    MarketBar,
    SQLiteBarMarketDataAdapter,
    SWING_HOLDOUT_START,
)
from trader_engine.swing import (
    FROZEN_8_SPECS,
    MANUAL_DELAY_MINUTES,
    SUPPORTED_15_PAIRS,
    Frozen8StrategyEngine,
    NotificationStage,
    SwingCostProfile,
    SwingTradeEvalResult,
    confirmed_pivots,
    ema,
    evaluate_delay_grid,
    evaluate_swing_trade_after_costs,
    summarize_swing_evaluation,
)
from trader_engine.swing.exit_policies import ExitPolicyCode
from trader_engine.swing.indicators import is_finite_num, wilder_atr
from trader_engine.swing.strategies import _apply_short_policy, _extract_ohlcv

EXIT_POLICIES: tuple[ExitPolicyCode, ...] = (
    "EX-A",
    "EX-B",
    "EX-C",
    "EX-D",
    "EX-E",
    "EX-F",
    "EX-G",
)


class _PrefixSeq:
    """O(1) sıfır-kopya önek görünümü; Frozen8StrategyEngine çekirdeğini değiştirmeden O(N) tarama sağlar."""

    __slots__ = ("_data", "_n")

    def __init__(self, data: list[Any], n: int) -> None:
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
    """Tam seri indikatörlerini bir kez önbellekleyen deterministik backtest motoru."""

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
        decision_ts: dt.datetime,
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


def _causal_pivot_series(pivots: list[tuple[int, float]], length: int, n: int = 3) -> list[float | None]:
    """Pivot p yalnızca p + n <= t barında bilinir (gelecek veri sızıntısı yok)."""
    out: list[float | None] = [None] * length
    for p_idx, px in pivots:
        confirm_idx = p_idx + n
        if 0 <= confirm_idx < length:
            out[confirm_idx] = px
    last: float | None = None
    for i in range(length):
        if out[i] is not None:
            last = out[i]
        else:
            out[i] = last
    return out


def _build_delay_prices(next_1h: MarketBar) -> dict[int, tuple[float, float, float]]:
    """5/15/30/60 dk gecikme fiyatları: 60 dk tam 1h kapanışı, 5/15/30 dk bar içi lineer proxy."""
    o, c, lo, hi = next_1h.open, next_1h.close, next_1h.low, next_1h.high
    out: dict[int, tuple[float, float, float]] = {}
    for m in MANUAL_DELAY_MINUTES:
        frac = m / 60.0
        px = o + (c - o) * frac
        out[m] = (px, lo, hi)
    return out


def run_pilot(
    *,
    db_path: Path,
    universe_path: Path,
    out_json: Path,
    out_md: Path,
    max_hold_bars: int = 120,
) -> dict[str, Any]:
    t_start = time.time()
    universe = load_universe_config(universe_path, allow_fixture=False)
    crypto_metas = [m for m in universe.instruments if m.asset_class == AssetClass.CRYPTO]
    cost = SwingCostProfile(fee_bps_per_side=10.0, entry_slip_bps=2.0, exit_slip_bps=2.0, stop_slip_bps=5.0)

    db = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    start_ts = dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc)
    end_ts = SWING_HOLDOUT_START - dt.timedelta(seconds=1)

    delay_stats: dict[int, dict[str, int]] = {m: {} for m in MANUAL_DELAY_MINUTES}
    results_by_delay: dict[int, list[SwingTradeEvalResult]] = {m: [] for m in MANUAL_DELAY_MINUTES}
    signal_counts_by_pair: dict[str, int] = {f"{s}|{tf}": 0 for s, tf in SUPPORTED_15_PAIRS}
    direction_counts: dict[str, int] = {"long": 0, "short": 0}
    total_bars_scanned = 0
    coins_processed = 0

    try:
        for meta in crypto_metas:
            iid = meta.instrument_id
            bars_by_tf: dict[str, list[MarketBar]] = {}
            ohlcv_by_tf: dict[str, tuple[list[float], list[float], list[float], list[float], list[float]]] = {}
            cts_by_tf: dict[str, list[dt.datetime]] = {}
            ema20_by_tf: dict[str, list[float]] = {}
            atr14_by_tf: dict[str, list[float]] = {}
            piv_hl_by_tf: dict[str, list[float | None]] = {}
            piv_lh_by_tf: dict[str, list[float | None]] = {}

            for tf in ("1h", "4h", "1d", "1w"):
                bars = db.read_history(iid, tf, start_ts, end_ts)
                bars_by_tf[tf] = bars
                ohlcv_by_tf[tf] = _extract_ohlcv(bars)
                cts_by_tf[tf] = [b.close_ts for b in bars]
                if tf in ("1h", "4h", "1d") and bars:
                    _, lh, ll, lc, _ = ohlcv_by_tf[tf]
                    ema20_by_tf[tf] = ema(lc, 20)
                    atr14_by_tf[tf] = wilder_atr(lh, ll, lc, 14)
                    ph, pl = confirmed_pivots(lh, ll, n=3)
                    piv_hl_by_tf[tf] = _causal_pivot_series(pl, len(bars), n=3)
                    piv_lh_by_tf[tf] = _causal_pivot_series(ph, len(bars), n=3)

            b1h_by_open: dict[dt.datetime, MarketBar] = {b.open_ts: b for b in bars_by_tf["1h"]}
            engine = FastBacktestStrategyEngine()

            for sid, tf in SUPPORTED_15_PAIRS:
                spec = FROZEN_8_SPECS[sid]
                htf = spec.htf_map[tf]
                ltf_bars = bars_by_tf[tf]
                htf_bars = bars_by_tf[htf]
                if len(ltf_bars) < spec.ltf_min_bars or (spec.htf_min_bars > 0 and len(htf_bars) < spec.htf_min_bars):
                    continue

                ltf_ohlcv = ohlcv_by_tf[tf]
                htf_ohlcv = ohlcv_by_tf[htf]
                htf_cts = cts_by_tf[htf]
                ema20_seq = ema20_by_tf[tf]
                atr14_seq = atr14_by_tf[tf]
                hl_seq = piv_hl_by_tf[tf]
                lh_seq = piv_lh_by_tf[tf]

                engine.prewarm_series(
                    sid,
                    meta=meta,
                    tf=tf,
                    full_ltf=ltf_bars,
                    ltf_ohlcv=ltf_ohlcv,
                    full_htf=htf_bars,
                    htf_ohlcv=htf_ohlcv,
                )

                next_allowed_idx = spec.ltf_min_bars - 1
                pair_key = f"{sid}|{tf}"

                for t in range(spec.ltf_min_bars - 1, len(ltf_bars) - 1):
                    total_bars_scanned += 1
                    dts = ltf_bars[t].close_ts
                    hi = bisect_right(htf_cts, dts)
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
                        decision_ts=dts,
                    )
                    if out is None or out.stage != NotificationStage.ENTRY_READY:
                        continue
                    if t < next_allowed_idx:
                        continue
                    atr_val = out.atr14 if (out.atr14 is not None and is_finite_num(out.atr14)) else atr14_seq[t]
                    if out.direction is None or out.signal_close is None or out.initial_stop is None or not is_finite_num(atr_val) or atr_val <= 0:
                        continue

                    next_1h = b1h_by_open.get(dts)
                    if next_1h is None:
                        continue

                    signal_counts_by_pair[pair_key] += 1
                    direction_counts[out.direction] += 1
                    next_allowed_idx = t + max(1, spec.cooldown_bars)

                    delay_prices = _build_delay_prices(next_1h)
                    delay_grid = evaluate_delay_grid(
                        direction=out.direction,
                        signal_close=out.signal_close,
                        delay_prices=delay_prices,
                        initial_stop=out.initial_stop,
                        atr14=atr_val,
                        max_drift_atr=spec.max_drift_atr,
                    )

                    fut_slice = ltf_bars[t + 1 : t + 1 + max_hold_bars]
                    if not fut_slice:
                        continue
                    close_refs = ema20_seq[t + 1 : t + 1 + len(fut_slice)]
                    hl_refs = hl_seq[t + 1 : t + 1 + len(fut_slice)]
                    lh_refs = lh_seq[t + 1 : t + 1 + len(fut_slice)]

                    for m in MANUAL_DELAY_MINUTES:
                        d_eval = delay_grid.get(m)
                        if d_eval is None:
                            continue
                        delay_stats[m][d_eval.status] = delay_stats[m].get(d_eval.status, 0) + 1
                        if d_eval.status != "ACCEPTED":
                            continue

                        sig_id = f"{iid}|{sid}|{tf}|{dts.isoformat()}|d{m}"
                        for ex_pol in EXIT_POLICIES:
                            res = evaluate_swing_trade_after_costs(
                                signal_id=sig_id,
                                instrument_id=iid,
                                strategy_id=sid,
                                timeframe=tf,
                                exit_policy=ex_pol,
                                direction=out.direction,
                                entry_price=d_eval.delayed_price,
                                initial_stop=out.initial_stop,
                                entry_atr=atr_val,
                                future_bars=fut_slice,
                                cost=cost,
                                allow_holdout=False,
                                close_exit_refs=close_refs,
                                confirmed_hls=hl_refs,
                                confirmed_lhs=lh_refs,
                            )
                            results_by_delay[m].append(res)

            coins_processed += 1
    finally:
        db.close()

    elapsed_s = round(time.time() - t_start, 2)
    summaries_by_delay: dict[str, dict[str, dict[str, float | int]]] = {}
    for m in MANUAL_DELAY_MINUTES:
        summaries_by_delay[str(m)] = summarize_swing_evaluation(results_by_delay[m])

    # Özet sıralamalar (60 dk ve 15 dk gecikme bazlı)
    def _rank(delay_key: str, min_trades: int = 20) -> list[dict[str, Any]]:
        rows = []
        for k, stats in summaries_by_delay[delay_key].items():
            if int(stats["n_closed"]) < min_trades:
                continue
            sid, ex = k.split("|")
            rows.append({"strategy": sid, "exit_policy": ex, **stats})
        rows.sort(key=lambda r: float(r["expectancy_net_r"]), reverse=True)
        return rows

    report = {
        "phase": "FAZ_E1_CRYPTO_29_PILOT",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "holdout_lock_cutoff_utc": SWING_HOLDOUT_START.isoformat(),
        "elapsed_seconds": elapsed_s,
        "coins_processed": coins_processed,
        "total_bars_scanned": total_bars_scanned,
        "cost_profile": {
            "fee_bps_per_side": cost.fee_bps_per_side,
            "entry_slip_bps": cost.entry_slip_bps,
            "exit_slip_bps": cost.exit_slip_bps,
            "stop_slip_bps": cost.stop_slip_bps,
        },
        "delay_proxy_note": "60m uses exact next 1h bar close; 5/15/30m use linear interpolation within next 1h bar with next_1h low/high stop-breach check.",
        "signal_counts_by_pair": signal_counts_by_pair,
        "direction_counts": direction_counts,
        "delay_acceptance_stats": {str(k): v for k, v in delay_stats.items()},
        "summaries_by_delay_minutes": summaries_by_delay,
        "top_10_delay_15m": _rank("15")[:10],
        "bottom_10_delay_15m": _rank("15")[-10:],
        "top_10_delay_60m": _rank("60")[:10],
        "bottom_10_delay_60m": _rank("60")[-10:],
    }

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    _write_markdown_summary(report, out_md)
    return report


def _write_markdown_summary(report: dict[str, Any], out_md: Path) -> None:
    lines: list[str] = [
        "# FAZ E1 — Kripto-29 Gerçek Veri Pilot Backtest Özeti (`< 2026-05-01`)",
        "",
        f"- **Tarih (UTC)**: `{report['generated_at_utc']}`",
        f"- **Holdout Kilidi**: `< {report['holdout_lock_cutoff_utc']}` (`allow_holdout=False` zorunlu)",
        f"- **Kapsam**: `{report['coins_processed']}` kripto enstrüman (`26 Spot + 3 Perp`), `{report['total_bars_scanned']}` bar değerlendirmesi, süre `{report['elapsed_seconds']}s`",
        f"- **Maliyet Profili**: Tek yön komisyon `10 bps`, giriş/çıkış kayması `2 bps`, stop kayması `5 bps`",
        f"- **Gecikme Notu**: {report['delay_proxy_note']}",
        "",
        "## 1. Üretilen Sinyal Sayıları (15 Strateji-TF Çifti)",
        f"- Toplam `ENTRY_READY`: Long = **{report['direction_counts']['long']}**, Short (sadece Perp) = **{report['direction_counts']['short']}**",
        "",
        "| Strateji-TF | Sinyal Sayısı |",
        "|---|---:|",
    ]
    for k, v in report["signal_counts_by_pair"].items():
        lines.append(f"| `{k}` | {v} |")

    lines.extend([
        "",
        "## 2. Manuel Giriş Gecikmesi Kabul / Ret Dağılımı (5 / 15 / 30 / 60 dk)",
        "",
        "| Gecikme (dk) | ACCEPTED | LATE_ENTRY_REJECTED | INVALIDATED_STOP_BROKEN | Kabul Oranı |",
        "|---:|---:|---:|---:|---:|",
    ])
    for m_str, st in report["delay_acceptance_stats"].items():
        acc = st.get("ACCEPTED", 0)
        late = st.get("LATE_ENTRY_REJECTED", 0)
        brk = st.get("INVALIDATED_STOP_BROKEN", 0)
        tot = acc + late + brk
        rate = (acc / tot * 100.0) if tot > 0 else 0.0
        lines.append(f"| {m_str} dk | {acc} | {late} | {brk} | %{rate:.1f} |")

    for label, key in [("15 dk Gecikme — En İyi 10 (min 20 işlem)", "top_10_delay_15m"),
                       ("15 dk Gecikme — En Kötü 10 (min 20 işlem)", "bottom_10_delay_15m"),
                       ("60 dk Gecikme — En İyi 10 (min 20 işlem)", "top_10_delay_60m")]:
        lines.extend([
            "",
            f"## 3. {label}",
            "",
            "| Strateji | Çıkış | İşlem | Win Rate | Brüt R | Maliyet R | Net R | Beklenti (Net R) | PF (Net) | Max DD (R) |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for r in report[key]:
            lines.append(
                f"| `{r['strategy']}` | `{r['exit_policy']}` | {r['n_closed']} | "
                f"%{float(r['win_rate'])*100:.1f} | {r['gross_r_sum']:.2f} | {r['cost_drag_r']:.2f} | "
                f"{r['net_r_sum']:.2f} | {r['expectancy_net_r']:+.4f} | {r['profit_factor_net']:.2f} | {r['max_drawdown_r']:.2f} |"
            )

    lines.extend([
        "",
        "## 4. Çıkarımlar (FAZ E1)",
        "- Detaylı 8 × 7 × 4 tam matris [FAZ_E1_CRYPTO_PILOT_REPORT.json](file:///home/antigravity/sselimgenc-oss/SG-ML-Otonom/trader/docs/devir/FAZ_E1_CRYPTO_PILOT_REPORT.json) dosyasında kayıtlıdır.",
        "- Bu pilot sonuçlar yalnız `< 2026-05-01` örneklem içi / keşif amaçlıdır; holdout dönemi (`>= 2026-05-01`) korunmuştur.",
    ])
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description="FAZ E1 Crypto-29 Pilot Backtest")
    p.add_argument("--db", type=Path, default=Path("trader/var/faz_d_bars.sqlite"))
    p.add_argument("--universe", type=Path, default=Path("trader/config/universe.production.json"))
    p.add_argument("--out-json", type=Path, default=Path("trader/docs/devir/FAZ_E1_CRYPTO_PILOT_REPORT.json"))
    p.add_argument("--out-md", type=Path, default=Path("trader/docs/devir/FAZ_E1_CRYPTO_PILOT_SUMMARY.md"))
    args = p.parse_args()

    rep = run_pilot(db_path=args.db, universe_path=args.universe, out_json=args.out_json, out_md=args.out_md)
    print(f"FAZ E1 COMPLETE in {rep['elapsed_seconds']}s | coins={rep['coins_processed']} | bars={rep['total_bars_scanned']}")
    print("Directions:", rep["direction_counts"])
    print("Delay stats:", rep["delay_acceptance_stats"])


if __name__ == "__main__":
    main()
