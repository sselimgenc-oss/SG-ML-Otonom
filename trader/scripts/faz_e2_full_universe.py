"""FAZ E2 — 98 Enstrümanlık Tam Evren Backtesti (< 2026-05-01 Holdout Kilitli).

Piyasalar:
- crypto (29): 1h/4h/1d/1w (15 strateji-TF)
- us_equity (28 pre-holdout): 1h/4h/1d/1w (15 strateji-TF)
- commodity_spot (9): 1h/4h/1d/1w (15 strateji-TF, shortable=True)
- bist_equity (30): Yalnızca 1D/1W EOD kapsamı (S03A|1d, S03B|1d, S05A|1d; shortable=False)

Not:
- `faz_e1_crypto_pilot.py` içindeki deterministik FastBacktestStrategyEngine ve
  holdout-kilitli değerlendirici yeniden kullanılır.
- Sonuçlar hem tam evren hem de piyasa bazlı kırılımlarla kaydedilir.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from bisect import bisect_right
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
from trader_engine.instruments import InstrumentType, load_universe_config
from trader_engine.marketdata.adapter import MarketBar, SQLiteBarMarketDataAdapter, SWING_HOLDOUT_START
from trader_engine.swing import (
    FROZEN_8_SPECS,
    MANUAL_DELAY_MINUTES,
    SUPPORTED_15_PAIRS,
    NotificationStage,
    SwingCostProfile,
    SwingTradeEvalResult,
    confirmed_pivots,
    ema,
    evaluate_delay_grid,
    evaluate_swing_trade_after_costs,
    summarize_swing_evaluation,
)
from trader_engine.swing.indicators import is_finite_num, wilder_atr
from trader_engine.swing.strategies import _extract_ohlcv

MARKET_COST_PROFILES: dict[str, SwingCostProfile] = {
    "crypto": SwingCostProfile(fee_bps_per_side=10.0, entry_slip_bps=2.0, exit_slip_bps=2.0, stop_slip_bps=5.0),
    "us_equity": SwingCostProfile(fee_bps_per_side=1.0, entry_slip_bps=1.5, exit_slip_bps=1.5, stop_slip_bps=4.0),
    "commodity_spot": SwingCostProfile(fee_bps_per_side=3.0, entry_slip_bps=2.0, exit_slip_bps=2.0, stop_slip_bps=5.0),
    "bist_equity": SwingCostProfile(fee_bps_per_side=10.0, entry_slip_bps=3.0, exit_slip_bps=3.0, stop_slip_bps=6.0),
}


def _market_bucket(itype: InstrumentType) -> str:
    if itype in (InstrumentType.CRYPTO_SPOT, InstrumentType.CRYPTO_PERPETUAL):
        return "crypto"
    if itype == InstrumentType.US_EQUITY:
        return "us_equity"
    if itype == InstrumentType.COMMODITY_SPOT:
        return "commodity_spot"
    if itype == InstrumentType.BIST_EQUITY:
        return "bist_equity"
    return "other"


def run_full_universe(
    *,
    db_path: Path,
    universe_path: Path,
    out_json: Path,
    out_md: Path,
    max_hold_bars: int = 120,
    markets: set[str] | None = None,
) -> dict[str, Any]:
    t0 = time.time()
    universe = load_universe_config(universe_path, allow_fixture=False)
    db = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    start_ts = dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc)
    end_ts = SWING_HOLDOUT_START - dt.timedelta(seconds=1)

    results_all_delay: dict[int, list[SwingTradeEvalResult]] = {m: [] for m in MANUAL_DELAY_MINUTES}
    results_by_market_15m: dict[str, list[SwingTradeEvalResult]] = {k: [] for k in MARKET_COST_PROFILES}
    delay_stats: dict[int, dict[str, int]] = {m: {} for m in MANUAL_DELAY_MINUTES}
    signal_counts_by_market: dict[str, int] = {k: 0 for k in MARKET_COST_PROFILES}
    signal_counts_by_pair: dict[str, int] = {f"{s}|{tf}": 0 for s, tf in SUPPORTED_15_PAIRS}
    direction_counts: dict[str, int] = {"long": 0, "short": 0}
    instruments_with_data = 0
    total_bars_scanned = 0

    try:
        for meta in universe.instruments:
            mkt = _market_bucket(meta.instrument_type)
            if mkt not in MARKET_COST_PROFILES:
                continue
            if markets is not None and mkt not in markets:
                continue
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
                if tf in ("1h", "4h", "1d") and bars:
                    _, lh, ll, lc, _ = ohlcv_by_tf[tf]
                    ema20_by_tf[tf] = ema(lc, 20)
                    atr14_by_tf[tf] = wilder_atr(lh, ll, lc, 14)
                    ph, pl = confirmed_pivots(lh, ll, n=3)
                    piv_hl_by_tf[tf] = _causal_pivot_series(pl, len(bars), n=3)
                    piv_lh_by_tf[tf] = _causal_pivot_series(ph, len(bars), n=3)

            if not bars_by_tf["1d"]:
                continue
            instruments_with_data += 1
            b1h_by_open: dict[dt.datetime, MarketBar] = {b.open_ts: b for b in bars_by_tf["1h"]}
            engine = FastBacktestStrategyEngine()

            for sid, tf in SUPPORTED_15_PAIRS:
                # BIST 30 yalnızca 1D/1W resmi EOD kapsamında değerlendirilir
                if mkt == "bist_equity" and tf not in ("1d", "1w"):
                    continue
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
                pair_key = f"{sid}|{tf}"

                for t in range(spec.ltf_min_bars - 1, len(ltf_bars) - 1):
                    total_bars_scanned += 1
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
                    atr_val = out.atr14 if (out.atr14 is not None and is_finite_num(out.atr14)) else atr14_seq[t]
                    if out.direction is None or out.signal_close is None or out.initial_stop is None or not is_finite_num(atr_val) or atr_val <= 0:
                        continue

                    fut_slice = ltf_bars[t + 1 : t + 1 + max_hold_bars]
                    if not fut_slice:
                        continue

                    # 1h bar mevcutsa 5/15/30/60 dk gecikme, 1d-only durumda sonraki 1d açılışı proxy
                    next_1h = b1h_by_open.get(dts)
                    if next_1h is not None:
                        delay_prices = _build_delay_prices(next_1h)
                    elif tf == "1d":
                        nb = fut_slice[0]
                        delay_prices = {m: (nb.open, nb.low, nb.high) for m in MANUAL_DELAY_MINUTES}
                    else:
                        continue

                    signal_counts_by_pair[pair_key] += 1
                    signal_counts_by_market[mkt] += 1
                    direction_counts[out.direction] += 1
                    next_allowed_idx = t + max(1, spec.cooldown_bars)

                    delay_grid = evaluate_delay_grid(
                        direction=out.direction,
                        signal_close=out.signal_close,
                        delay_prices=delay_prices,
                        initial_stop=out.initial_stop,
                        atr14=atr_val,
                        max_drift_atr=spec.max_drift_atr,
                    )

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
                            results_all_delay[m].append(res)
                            if m == 15:
                                results_by_market_15m[mkt].append(res)
    finally:
        db.close()

    elapsed_s = round(time.time() - t0, 2)
    summaries_by_delay = {str(m): summarize_swing_evaluation(results_all_delay[m]) for m in MANUAL_DELAY_MINUTES}
    summaries_by_market_15m = {mkt: summarize_swing_evaluation(res) for mkt, res in results_by_market_15m.items()}

    report = {
        "phase": "FAZ_E2_FULL_UNIVERSE",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "holdout_lock_cutoff_utc": SWING_HOLDOUT_START.isoformat(),
        "elapsed_seconds": elapsed_s,
        "coins_processed": instruments_with_data,
        "total_bars_scanned": total_bars_scanned,
        "cost_profile": {"fee_bps_per_side": 10.0, "entry_slip_bps": 2.0, "exit_slip_bps": 2.0, "stop_slip_bps": 5.0},
        "signal_counts_by_market": signal_counts_by_market,
        "signal_counts_by_pair": signal_counts_by_pair,
        "direction_counts": direction_counts,
        "delay_acceptance_stats": {str(k): v for k, v in delay_stats.items()},
        "summaries_by_delay_minutes": summaries_by_delay,
        "summaries_by_market_15m": summaries_by_market_15m,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        "# FAZ E2 — 96 Aktif Enstrüman Tam Evren Backtest Özeti (`< 2026-05-01`)",
        "",
        f"- **Kapsam**: `{instruments_with_data}` enstrüman (Kripto-29 + BIST-30 EOD + ABD-28 + Emtia-9), `{total_bars_scanned}` bar değerlendirmesi, süre `{elapsed_s}s`",
        f"- **Sinyaller**: Long = **{direction_counts['long']}**, Short = **{direction_counts['short']}** | Piyasa dağılımı: `{signal_counts_by_market}`",
        "",
        "## Piyasa Bazlı En İyi Kombinasyonlar (15 dk Gecikme, min 10 işlem)",
        "",
        "| Piyasa | Strateji | Çıkış | İşlem | Win Rate | Net R | Beklenti (Net R) | PF (Net) |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for mkt, summ in summaries_by_market_15m.items():
        ranked = []
        for k, st in summ.items():
            if int(st["n_closed"]) >= 10:
                sid, ex = k.split("|")
                ranked.append((float(st["expectancy_net_r"]), sid, ex, st))
        ranked.sort(reverse=True)
        for _, sid, ex, st in ranked[:5]:
            lines.append(
                f"| `{mkt}` | `{sid}` | `{ex}` | {st['n_closed']} | %{float(st['win_rate'])*100:.1f} | "
                f"{st['net_r_sum']:.2f} | {st['expectancy_net_r']:+.4f} | {st['profit_factor_net']:.2f} |"
            )
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def main() -> None:
    p = argparse.ArgumentParser(description="FAZ E2 Full Universe Backtest")
    p.add_argument("--db", type=Path, default=Path("trader/var/faz_d_bars.sqlite"))
    p.add_argument("--universe", type=Path, default=Path("trader/config/universe.production.json"))
    p.add_argument("--out-json", type=Path, default=Path("trader/docs/devir/FAZ_E2_FULL_UNIVERSE_REPORT.json"))
    p.add_argument("--out-md", type=Path, default=Path("trader/docs/devir/FAZ_E2_FULL_UNIVERSE_SUMMARY.md"))
    p.add_argument("--markets", type=str, default="all", help="Comma-separated markets or 'all'")
    args = p.parse_args()
    mkt_set = None if args.markets.strip().lower() == "all" else {m.strip() for m in args.markets.split(",") if m.strip()}
    rep = run_full_universe(db_path=args.db, universe_path=args.universe, out_json=args.out_json, out_md=args.out_md, markets=mkt_set)
    print(f"FAZ E2 COMPLETE in {rep['elapsed_seconds']}s | instruments={rep['coins_processed']} | signals={rep['signal_counts_by_market']}")


if __name__ == "__main__":
    main()
