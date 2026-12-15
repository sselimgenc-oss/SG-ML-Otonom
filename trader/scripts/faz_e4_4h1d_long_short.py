"""FAZ E4 — Yalnızca 4H & 1D (1H Kapalı) + BIST VIOP & Kripto Futures Short Testi (< 2026-05-01).

- İşlem giriş timeframe'leri: yalnızca `4h` (HTF `1d`) ve `1d` (HTF `1w`).
- `1h` girişleri tamamen kapalıdır.
- BIST-30 (VIOP proxy) ve Kripto-29 (Futures proxy) dahil tüm piyasalarda `shortable=True`
  override'ı ile Long ve Short performansları ayrı ayrı ölçülür.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from bisect import bisect_right
from dataclasses import replace
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from faz_e1_crypto_pilot import (
    EXIT_POLICIES,
    FastBacktestStrategyEngine,
    _build_delay_prices,
    _causal_pivot_series,
)
from faz_e2_full_universe import MARKET_COST_PROFILES, _market_bucket
from trader_engine.instruments import load_universe_config
from trader_engine.marketdata.adapter import MarketBar, SQLiteBarMarketDataAdapter, SWING_HOLDOUT_START
from trader_engine.swing import (
    FROZEN_8_SPECS,
    MANUAL_DELAY_MINUTES,
    SUPPORTED_15_PAIRS,
    NotificationStage,
    SwingTradeEvalResult,
    confirmed_pivots,
    ema,
    evaluate_delay_grid,
    evaluate_swing_trade_after_costs,
    summarize_swing_evaluation,
)
from trader_engine.swing.indicators import is_finite_num, wilder_atr
from trader_engine.swing.strategies import _extract_ohlcv

ALLOWED_TFS = ("4h", "1d")


def run_4h1d_long_short(
    *,
    db_path: Path,
    universe_path: Path,
    out_json: Path,
    out_md: Path,
    max_hold_bars: int = 120,
) -> dict[str, Any]:
    t0 = time.time()
    universe = load_universe_config(universe_path, allow_fixture=False)
    db = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    start_ts = dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc)
    end_ts = SWING_HOLDOUT_START - dt.timedelta(seconds=1)

    # (market, direction) -> list[SwingTradeEvalResult] (15m gecikme bazlı)
    by_mkt_dir_15m: dict[tuple[str, str], list[SwingTradeEvalResult]] = {}
    # (market, tf, direction) -> signal count
    sig_counts: dict[str, int] = {}
    instruments_processed = 0

    pairs_4h1d = [(s, tf) for s, tf in SUPPORTED_15_PAIRS if tf in ALLOWED_TFS]

    try:
        for orig_meta in universe.instruments:
            mkt = _market_bucket(orig_meta.instrument_type)
            if mkt not in MARKET_COST_PROFILES:
                continue
            # BIST VIOP & Kripto Futures proxy: shortable=True
            meta = replace(orig_meta, shortable=True)
            cost = MARKET_COST_PROFILES[mkt]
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
                if tf in ("4h", "1d") and bars:
                    _, lh, ll, lc, _ = ohlcv_by_tf[tf]
                    ema20_by_tf[tf] = ema(lc, 20)
                    atr14_by_tf[tf] = wilder_atr(lh, ll, lc, 14)
                    ph, pl = confirmed_pivots(lh, ll, n=3)
                    piv_hl_by_tf[tf] = _causal_pivot_series(pl, len(bars), n=3)
                    piv_lh_by_tf[tf] = _causal_pivot_series(ph, len(bars), n=3)

            if not bars_by_tf["1d"]:
                continue
            instruments_processed += 1
            b1h_by_open: dict[dt.datetime, MarketBar] = {b.open_ts: b for b in bars_by_tf["1h"]}
            engine = FastBacktestStrategyEngine()

            for sid, tf in pairs_4h1d:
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
                    sid, meta=meta, tf=tf, full_ltf=ltf_bars, ltf_ohlcv=ltf_ohlcv,
                    full_htf=htf_bars, htf_ohlcv=htf_ohlcv,
                )

                next_allowed_idx = spec.ltf_min_bars - 1
                for t in range(spec.ltf_min_bars - 1, len(ltf_bars) - 1):
                    dts = ltf_bars[t].close_ts
                    hi = bisect_right(htf_cts, dts)
                    ht = hi - 1
                    if ht < 0 or (spec.htf_min_bars > 0 and hi < spec.htf_min_bars):
                        continue

                    out = engine.eval_at(
                        sid, meta=meta, tf=tf, full_ltf=ltf_bars, ltf_ohlcv=ltf_ohlcv,
                        full_htf=htf_bars, htf_ohlcv=htf_ohlcv, t=t, ht=ht, decision_ts=dts,
                    )
                    if out is None or out.stage != NotificationStage.ENTRY_READY:
                        continue
                    if t < next_allowed_idx:
                        continue
                    atr_val = atr14_seq[t]
                    if out.direction is None or out.signal_close is None or out.initial_stop is None or not is_finite_num(atr_val) or atr_val <= 0:
                        continue

                    fut_slice = ltf_bars[t + 1 : t + 1 + max_hold_bars]
                    if not fut_slice:
                        continue

                    next_1h = b1h_by_open.get(dts)
                    if next_1h is not None:
                        delay_prices = _build_delay_prices(next_1h)
                    elif tf == "1d":
                        nb = fut_slice[0]
                        delay_prices = {15: (nb.open, nb.low, nb.high)}
                    else:
                        continue

                    next_allowed_idx = t + max(1, spec.cooldown_bars)
                    sk = f"{mkt}|{tf}|{out.direction}"
                    sig_counts[sk] = sig_counts.get(sk, 0) + 1

                    delay_grid = evaluate_delay_grid(
                        direction=out.direction,
                        signal_close=out.signal_close,
                        delay_prices=delay_prices,
                        initial_stop=out.initial_stop,
                        atr14=atr_val,
                        max_drift_atr=spec.max_drift_atr,
                    )
                    d15 = delay_grid.get(15)
                    if d15 is None or d15.status != "ACCEPTED":
                        continue

                    close_refs = ema20_seq[t + 1 : t + 1 + len(fut_slice)]
                    hl_refs = hl_seq[t + 1 : t + 1 + len(fut_slice)]
                    lh_refs = lh_seq[t + 1 : t + 1 + len(fut_slice)]
                    sig_id = f"{iid}|{sid}|{tf}|{dts.isoformat()}|{out.direction}"

                    bucket = by_mkt_dir_15m.setdefault((mkt, out.direction), [])
                    for ex_pol in EXIT_POLICIES:
                        res = evaluate_swing_trade_after_costs(
                            signal_id=sig_id,
                            instrument_id=iid,
                            strategy_id=sid,
                            timeframe=tf,
                            exit_policy=ex_pol,
                            direction=out.direction,
                            entry_price=d15.delayed_price,
                            initial_stop=out.initial_stop,
                            entry_atr=atr_val,
                            future_bars=fut_slice,
                            cost=cost,
                            allow_holdout=False,
                            close_exit_refs=close_refs,
                            confirmed_hls=hl_refs,
                            confirmed_lhs=lh_refs,
                        )
                        bucket.append(res)
    finally:
        db.close()

    elapsed_s = round(time.time() - t0, 2)
    summaries: dict[str, dict[str, Any]] = {}
    for (mkt, direction), items in sorted(by_mkt_dir_15m.items()):
        summaries[f"{mkt}|{direction}"] = summarize_swing_evaluation(items)

    report = {
        "phase": "FAZ_E4_4H1D_LONG_SHORT",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "holdout_lock_cutoff_utc": SWING_HOLDOUT_START.isoformat(),
        "elapsed_seconds": elapsed_s,
        "allowed_timeframes": list(ALLOWED_TFS),
        "shortable_override": True,
        "instruments_processed": instruments_processed,
        "signal_counts_by_market_tf_dir": dict(sorted(sig_counts.items())),
        "summaries_by_market_direction_15m": summaries,
    }

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        "# FAZ E4 — Yalnızca 4H & 1D (1H Kapalı) · Long vs Short (BIST VIOP & Kripto Futures Dahil)",
        "",
        f"- **Kapsam:** `{instruments_processed}` enstrüman, süre `{elapsed_s}s`, holdout kilidi `< 2026-05-01`",
        f"- **Timeframe Kuralı:** Yalnızca `4h` (HTF `1d`) ve `1d` (HTF `1w`) girişleri; `1h` kapalı.",
        "- **Short Testi:** BIST-30 (VIOP proxy) ve tüm Kripto-29 (Futures proxy) için `shortable=True` ile test edildi.",
        "",
        "## Piyasa × Yön Bazlı En İyi 3 Strateji-Çıkış (15 dk Gecikme, min 15 işlem)",
        "",
        "| Piyasa | Yön | Strateji | Çıkış | İşlem | Win Rate | Net R | Beklenti (Net R) | PF | Max DD |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for key, summ in sorted(summaries.items()):
        mkt, direction = key.split("|")
        rows = []
        for sk, st in summ.items():
            if int(st["n_closed"]) >= 15:
                sid, ex = sk.split("|")
                rows.append((float(st["expectancy_net_r"]), sid, ex, st))
        rows.sort(reverse=True)
        for _, sid, ex, st in rows[:3]:
            lines.append(
                f"| `{mkt}` | `{direction.upper()}` | `{sid}` | `{ex}` | {st['n_closed']} | "
                f"%{float(st['win_rate'])*100:.1f} | {st['net_r_sum']:+.2f} | {st['expectancy_net_r']:+.4f} | "
                f"{st['profit_factor_net']:.2f} | {st['max_drawdown_r']:.1f} |"
            )

    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def main() -> None:
    p = argparse.ArgumentParser(description="FAZ E4 4H/1D Long+Short Backtest")
    p.add_argument("--db", type=Path, default=Path("trader/var/faz_d_bars.sqlite"))
    p.add_argument("--universe", type=Path, default=Path("trader/config/universe.production.json"))
    p.add_argument("--out-json", type=Path, default=Path("trader/docs/devir/FAZ_E4_4H1D_LONG_SHORT_REPORT.json"))
    p.add_argument("--out-md", type=Path, default=Path("trader/docs/devir/FAZ_E4_4H1D_LONG_SHORT_SUMMARY.md"))
    args = p.parse_args()
    rep = run_4h1d_long_short(db_path=args.db, universe_path=args.universe, out_json=args.out_json, out_md=args.out_md)
    print(f"FAZ E4 COMPLETE in {rep['elapsed_seconds']}s | instruments={rep['instruments_processed']}")
    print("Signals:", rep["signal_counts_by_market_tf_dir"])


if __name__ == "__main__":
    main()
