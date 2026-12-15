"""E7 Denetim Duzeltmeleri — S03B Darvas BOX_ACTIVE Deadlock ve MTM Kapanis Testleri."""
from __future__ import annotations

import datetime as dt

import pytest

from trader_engine.marketdata.adapter import MarketBar
from trader_engine.swing import (
    DarvasFSMState,
    SwingCostProfile,
    evaluate_swing_trade_after_costs,
    step_darvas_fsm,
)


def _utc(y: int, m: int, d: int, H: int = 0, M: int = 0) -> dt.datetime:
    return dt.datetime(y, m, d, H, M, tzinfo=dt.timezone.utc)


def _build_long_box_active(
    *,
    top: float = 110.0,
    bot: float = 106.0,
    atr_t: float = 2.0,
    start_idx: int = 20,
) -> tuple[DarvasFSMState, int]:
    fsm = DarvasFSMState(symbol="BTC", timeframe="4h", direction="long")
    st, _, _ = step_darvas_fsm(
        fsm,
        bar_idx=start_idx,
        bar_ts_iso=f"t{start_idx}",
        h=top,
        l=bot,
        c=top - 1.0,
        vol=1000.0,
        prev_L_high=top - 2.0,
        prev_L_low=100.0,
        ema200_t=95.0,
        atr_t=atr_t,
        vol_sma_t=1000.0,
    )
    assert st == "BOX_TOP_CANDIDATE"
    for offset in (1, 2, 3):
        idx = start_idx + offset
        st, _, _ = step_darvas_fsm(
            fsm,
            bar_idx=idx,
            bar_ts_iso=f"t{idx}",
            h=top - 1.0,
            l=bot,
            c=bot + 1.0,
            vol=1000.0,
            prev_L_high=top,
            prev_L_low=100.0,
            ema200_t=95.0,
            atr_t=atr_t,
            vol_sma_t=1000.0,
        )
    assert st == "BOX_BOTTOM_CANDIDATE"
    for offset in (4, 5, 6):
        idx = start_idx + offset
        st, _, _ = step_darvas_fsm(
            fsm,
            bar_idx=idx,
            bar_ts_iso=f"t{idx}",
            h=top - 1.0,
            l=bot + 0.5,
            c=bot + 2.0,
            vol=1000.0,
            prev_L_high=top,
            prev_L_low=100.0,
            ema200_t=95.0,
            atr_t=atr_t,
            vol_sma_t=1000.0,
        )
    assert st == "BOX_ACTIVE"
    assert fsm.frozen_top == pytest.approx(top)
    assert fsm.frozen_bottom == pytest.approx(bot)
    return fsm, start_idx + 6


def _build_short_box_active(
    *,
    bot: float = 90.0,
    top: float = 94.0,
    atr_t: float = 2.0,
    start_idx: int = 20,
) -> tuple[DarvasFSMState, int]:
    fsm = DarvasFSMState(symbol="BTC", timeframe="4h", direction="short")
    st, _, _ = step_darvas_fsm(
        fsm,
        bar_idx=start_idx,
        bar_ts_iso=f"t{start_idx}",
        h=top,
        l=bot,
        c=bot + 1.0,
        vol=1000.0,
        prev_L_high=100.0,
        prev_L_low=bot + 2.0,
        ema200_t=110.0,
        atr_t=atr_t,
        vol_sma_t=1000.0,
    )
    assert st == "BOX_BOTTOM_CANDIDATE"
    for offset in (1, 2, 3):
        idx = start_idx + offset
        st, _, _ = step_darvas_fsm(
            fsm,
            bar_idx=idx,
            bar_ts_iso=f"t{idx}",
            h=top,
            l=bot + 1.0,
            c=top - 1.0,
            vol=1000.0,
            prev_L_high=100.0,
            prev_L_low=bot,
            ema200_t=110.0,
            atr_t=atr_t,
            vol_sma_t=1000.0,
        )
    assert st == "BOX_TOP_CANDIDATE"
    for offset in (4, 5, 6):
        idx = start_idx + offset
        st, _, _ = step_darvas_fsm(
            fsm,
            bar_idx=idx,
            bar_ts_iso=f"t{idx}",
            h=top - 0.5,
            l=bot + 1.0,
            c=top - 2.0,
            vol=1000.0,
            prev_L_high=100.0,
            prev_L_low=bot,
            ema200_t=110.0,
            atr_t=atr_t,
            vol_sma_t=1000.0,
        )
    assert st == "BOX_ACTIVE"
    assert fsm.frozen_bottom == pytest.approx(bot)
    assert fsm.frozen_top == pytest.approx(top)
    return fsm, start_idx + 6


def test_s03b_long_box_active_deadlock_broken_and_forms_new_box():
    """S03B Long BOX_ACTIVE: c > frozen_top iken filtre basarisiz olursa INVALIDATED olur ve yeni kutu kurabilir."""
    # 1. Dusuk hacimli yukari kirilim (vol < 1.5 * vol_sma_t) -> INVALIDATED
    fsm, idx = _build_long_box_active(top=110.0, bot=106.0, atr_t=2.0)
    for k in range(1, 4):
        st, _, reason = step_darvas_fsm(
            fsm, bar_idx=idx + k, bar_ts_iso=f"t{idx+k}",
            h=109.5, l=106.5, c=108.0, vol=1000.0,
            prev_L_high=110.0, prev_L_low=100.0, ema200_t=95.0, atr_t=2.0, vol_sma_t=1000.0,
        )
        assert st == "BOX_ACTIVE" and reason == "inside_frozen_box"

    st_inv, sl_inv, r_inv = step_darvas_fsm(
        fsm, bar_idx=idx + 4, bar_ts_iso=f"t{idx+4}",
        h=112.0, l=109.0, c=111.0, vol=900.0,
        prev_L_high=110.0, prev_L_low=100.0, ema200_t=95.0, atr_t=2.0, vol_sma_t=1000.0,
    )
    assert st_inv == "INVALIDATED" and sl_inv is None
    assert r_inv == "breakout_filter_failed_invalidated"

    # 2. Sonraki bar yeni bir zirveyle yeni kutu kurabilir (deadlock yok)
    st_new, _, _ = step_darvas_fsm(
        fsm, bar_idx=idx + 5, bar_ts_iso=f"t{idx+5}",
        h=120.0, l=115.0, c=119.0, vol=1000.0,
        prev_L_high=115.0, prev_L_low=105.0, ema200_t=98.0, atr_t=2.0, vol_sma_t=1000.0,
    )
    assert st_new == "BOX_TOP_CANDIDATE"
    assert fsm.frozen_top is None and fsm.frozen_bottom is None

    for k in range(6, 9):
        st_new, _, _ = step_darvas_fsm(
            fsm, bar_idx=idx + k, bar_ts_iso=f"t{idx+k}",
            h=119.0, l=116.0, c=117.0, vol=1000.0,
            prev_L_high=120.0, prev_L_low=105.0, ema200_t=98.0, atr_t=2.0, vol_sma_t=1000.0,
        )
    assert st_new == "BOX_BOTTOM_CANDIDATE"
    for k in range(9, 12):
        st_new, _, _ = step_darvas_fsm(
            fsm, bar_idx=idx + k, bar_ts_iso=f"t{idx+k}",
            h=119.0, l=116.5, c=118.0, vol=1000.0,
            prev_L_high=120.0, prev_L_low=105.0, ema200_t=98.0, atr_t=2.0, vol_sma_t=1000.0,
        )
    assert st_new == "BOX_ACTIVE"
    assert fsm.frozen_top == pytest.approx(120.0)
    assert fsm.frozen_bottom == pytest.approx(116.0)

    # 3. Stop mesafesi asimi (dist > 3.0 * atr_t) ve kutu yuksekligi filtresi de INVALIDATED uretir
    fsm_sl, idx2 = _build_long_box_active(top=110.0, bot=106.0, atr_t=2.0)
    st_sl, _, r_sl = step_darvas_fsm(
        fsm_sl, bar_idx=idx2 + 4, bar_ts_iso=f"t{idx2+4}",
        h=114.0, l=109.0, c=113.0, vol=2000.0,  # dist = 113 - 106 = 7.0 > 6.0 (3*ATR)
        prev_L_high=110.0, prev_L_low=100.0, ema200_t=95.0, atr_t=2.0, vol_sma_t=1000.0,
    )
    assert st_sl == "INVALIDATED" and r_sl == "stop_distance_out_of_bounds_invalidated"

    fsm_ht, idx3 = _build_long_box_active(top=110.0, bot=109.0, atr_t=2.0)  # height=1.0 < 0.8*2.0=1.6
    st_ht, _, r_ht = step_darvas_fsm(
        fsm_ht, bar_idx=idx3 + 4, bar_ts_iso=f"t{idx3+4}",
        h=112.0, l=109.5, c=111.0, vol=2000.0,
        prev_L_high=110.0, prev_L_low=100.0, ema200_t=95.0, atr_t=2.0, vol_sma_t=1000.0,
    )
    assert st_ht == "INVALIDATED" and r_ht == "breakout_filter_failed_invalidated"


def test_s03b_short_box_active_deadlock_broken_and_forms_new_box():
    """S03B Short BOX_ACTIVE: c < frozen_bottom iken filtre basarisiz olursa INVALIDATED olur ve yeni kutu kurabilir."""
    fsm, idx = _build_short_box_active(bot=90.0, top=94.0, atr_t=2.0)
    for k in range(1, 4):
        st, _, reason = step_darvas_fsm(
            fsm, bar_idx=idx + k, bar_ts_iso=f"t{idx+k}",
            h=93.5, l=90.5, c=92.0, vol=1000.0,
            prev_L_high=100.0, prev_L_low=90.0, ema200_t=110.0, atr_t=2.0, vol_sma_t=1000.0,
        )
        assert st == "BOX_ACTIVE" and reason == "inside_frozen_box"

    # Dusuk hacimli asagi kirilim -> INVALIDATED
    st_inv, sl_inv, r_inv = step_darvas_fsm(
        fsm, bar_idx=idx + 4, bar_ts_iso=f"t{idx+4}",
        h=91.0, l=88.0, c=89.0, vol=800.0,
        prev_L_high=100.0, prev_L_low=90.0, ema200_t=110.0, atr_t=2.0, vol_sma_t=1000.0,
    )
    assert st_inv == "INVALIDATED" and sl_inv is None
    assert r_inv == "breakout_filter_failed_invalidated"

    # Sonraki bar yeni dip ile yeni kutu baslatabilir
    st_new, _, _ = step_darvas_fsm(
        fsm, bar_idx=idx + 5, bar_ts_iso=f"t{idx+5}",
        h=85.0, l=80.0, c=81.0, vol=1000.0,
        prev_L_high=95.0, prev_L_low=85.0, ema200_t=108.0, atr_t=2.0, vol_sma_t=1000.0,
    )
    assert st_new == "BOX_BOTTOM_CANDIDATE"
    assert fsm.frozen_top is None and fsm.frozen_bottom is None

    for k in range(6, 9):
        st_new, _, _ = step_darvas_fsm(
            fsm, bar_idx=idx + k, bar_ts_iso=f"t{idx+k}",
            h=84.0, l=81.0, c=83.0, vol=1000.0,
            prev_L_high=95.0, prev_L_low=80.0, ema200_t=108.0, atr_t=2.0, vol_sma_t=1000.0,
        )
    assert st_new == "BOX_TOP_CANDIDATE"
    for k in range(9, 12):
        st_new, _, _ = step_darvas_fsm(
            fsm, bar_idx=idx + k, bar_ts_iso=f"t{idx+k}",
            h=83.5, l=81.0, c=82.0, vol=1000.0,
            prev_L_high=95.0, prev_L_low=80.0, ema200_t=108.0, atr_t=2.0, vol_sma_t=1000.0,
        )
    assert st_new == "BOX_ACTIVE"
    assert fsm.frozen_bottom == pytest.approx(80.0)
    assert fsm.frozen_top == pytest.approx(84.0)

    # Stop mesafesi asimi + kutu yuksekligi filtresi short icin de INVALIDATED
    fsm_sl, idx2 = _build_short_box_active(bot=90.0, top=94.0, atr_t=2.0)
    st_sl, _, r_sl = step_darvas_fsm(
        fsm_sl, bar_idx=idx2 + 4, bar_ts_iso=f"t{idx2+4}",
        h=91.0, l=86.0, c=87.0, vol=2000.0,  # dist = 94 - 87 = 7.0 > 6.0 (3*ATR)
        prev_L_high=100.0, prev_L_low=90.0, ema200_t=110.0, atr_t=2.0, vol_sma_t=1000.0,
    )
    assert st_sl == "INVALIDATED" and r_sl == "stop_distance_out_of_bounds_invalidated"

    fsm_ht, idx3 = _build_short_box_active(bot=90.0, top=91.0, atr_t=2.0)  # height=1.0 < 1.6
    st_ht, _, r_ht = step_darvas_fsm(
        fsm_ht, bar_idx=idx3 + 4, bar_ts_iso=f"t{idx3+4}",
        h=90.5, l=88.0, c=89.0, vol=2000.0,
        prev_L_high=100.0, prev_L_low=90.0, ema200_t=110.0, atr_t=2.0, vol_sma_t=1000.0,
    )
    assert st_ht == "INVALIDATED" and r_ht == "breakout_filter_failed_invalidated"


def test_evaluate_swing_trade_force_close_at_end_mtm():
    """force_close_at_end=False varsayilani korur; True iken acik kalmis islemi son bar kapanisindan MTM kapatir."""
    iid = "EX:MTM01:SPOT"
    cost = SwingCostProfile(fee_bps_per_side=10.0, entry_slip_bps=2.0, exit_slip_bps=2.0, stop_slip_bps=5.0)
    # entry=100, stop=95 (risk=5), EX-G fixed_target_r=3.0 (TP=115); barlar ne stopa ne TP'ye degmez
    bars = [
        MarketBar(iid, "fix", "4h", _utc(2026, 4, 1, 0), _utc(2026, 4, 1, 4), _utc(2026, 4, 1, 4), 100.5, 104.0, 99.0, 103.0, 1000.0, "USD"),
        MarketBar(iid, "fix", "4h", _utc(2026, 4, 1, 4), _utc(2026, 4, 1, 8), _utc(2026, 4, 1, 8), 103.0, 106.0, 102.0, 105.0, 1000.0, "USD"),
    ]

    r_default = evaluate_swing_trade_after_costs(
        signal_id="s-open",
        instrument_id=iid,
        strategy_id="S03A",
        timeframe="4h",
        exit_policy="EX-G",
        direction="long",
        entry_price=100.0,
        initial_stop=95.0,
        entry_atr=2.0,
        future_bars=bars,
        cost=cost,
        fixed_target_r=3.0,
    )
    assert r_default.closed is False
    assert r_default.exit_reason == "still_open"
    assert r_default.exit_price is None

    r_mtm = evaluate_swing_trade_after_costs(
        signal_id="s-mtm",
        instrument_id=iid,
        strategy_id="S03A",
        timeframe="4h",
        exit_policy="EX-G",
        direction="long",
        entry_price=100.0,
        initial_stop=95.0,
        entry_atr=2.0,
        future_bars=bars,
        cost=cost,
        fixed_target_r=3.0,
        force_close_at_end=True,
    )
    raw_px = 105.0
    ex_slip = 2.0 / 10_000.0
    ent_slip = 2.0 / 10_000.0
    fee_rate = 10.0 / 10_000.0
    eff_entry = 100.0 * (1.0 + ent_slip)
    eff_exit = raw_px * (1.0 - ex_slip)
    expected_gross = (raw_px - 100.0) / 5.0  # +1.0R
    expected_cost = (
        (abs(eff_entry - 100.0) + eff_entry * fee_rate)
        + (abs(raw_px - eff_exit) + eff_exit * fee_rate)
    ) / 5.0

    assert r_mtm.closed is True
    assert r_mtm.exit_reason == "forced_mtm_end"
    assert r_mtm.exit_price == pytest.approx(eff_exit)
    assert r_mtm.bars_held == 2
    assert r_mtm.gross_r == pytest.approx(expected_gross, abs=1e-6)
    assert r_mtm.cost_r == pytest.approx(expected_cost, abs=1e-6)
    assert r_mtm.net_r == pytest.approx(expected_gross - expected_cost, abs=1e-6)

    # EX-C kismi kar (%40 @ 2R=110) sonrasinda kalan %60 acik kalirsa forced_mtm_end yalnizca kalan %60 uzerinden hesaplar
    bars_partial = [
        MarketBar(iid, "fix", "4h", _utc(2026, 4, 2, 0), _utc(2026, 4, 2, 4), _utc(2026, 4, 2, 4), 101.0, 111.0, 100.0, 110.5, 1000.0, "USD"),
        MarketBar(iid, "fix", "4h", _utc(2026, 4, 2, 4), _utc(2026, 4, 2, 8), _utc(2026, 4, 2, 8), 110.5, 112.0, 109.0, 110.0, 1000.0, "USD"),
    ]
    r_partial_mtm = evaluate_swing_trade_after_costs(
        signal_id="s-part-mtm",
        instrument_id=iid,
        strategy_id="S03B",
        timeframe="4h",
        exit_policy="EX-C",
        direction="long",
        entry_price=100.0,
        initial_stop=95.0,
        entry_atr=2.0,
        future_bars=bars_partial,
        cost=cost,
        partial_r=2.0,
        partial_frac=0.40,
        force_close_at_end=True,
    )
    assert r_partial_mtm.closed is True
    assert r_partial_mtm.partial_taken is True
    assert r_partial_mtm.exit_reason == "forced_mtm_end"
    # %40 @ 110 (+2.0R) + %60 @ 110 (+2.0R) = +2.0R gross
    assert r_partial_mtm.gross_r == pytest.approx(2.0, abs=1e-6)
    assert r_partial_mtm.net_r < 2.0

    # Bos future_bars ile force_close_at_end=True yine acik/kapanmamis kalir
    r_empty = evaluate_swing_trade_after_costs(
        signal_id="s-empty",
        instrument_id=iid,
        strategy_id="S03A",
        timeframe="4h",
        exit_policy="EX-G",
        direction="long",
        entry_price=100.0,
        initial_stop=95.0,
        entry_atr=2.0,
        future_bars=[],
        cost=cost,
        force_close_at_end=True,
    )
    assert r_empty.closed is False
    assert r_empty.exit_reason == "still_open"


def _load_e7_module():
    import importlib.util
    from pathlib import Path

    script_path = Path(__file__).resolve().parents[2] / "scripts" / "faz_e7_audited_backtest.py"
    spec = importlib.util.spec_from_file_location("faz_e7_audited_backtest", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_e7_cached_frozen8_equivalence_5_real_instruments():
    """_CachedFrozen8Engine, faz_d_long_bars.sqlite uzerindeki 5 gercek enstrumanda Frozen8StrategyEngine ile bar-bar birebir eslesir."""
    import bisect
    from pathlib import Path

    from trader_engine.instruments import load_universe_config
    from trader_engine.marketdata.adapter import SWING_HOLDOUT_START, SQLiteBarMarketDataAdapter
    from trader_engine.swing import FROZEN_8_SPECS, Frozen8StrategyEngine, NotificationStage

    e7 = _load_e7_module()
    _CachedFrozen8Engine = e7._CachedFrozen8Engine

    repo_trader = Path(__file__).resolve().parents[2]
    universe = load_universe_config(repo_trader / "config" / "universe.production.json", allow_fixture=False)
    inst_map = {m.instrument_id: m for m in universe.instruments}
    db_path = repo_trader / "var" / "faz_d_long_bars.sqlite"
    assert db_path.exists(), f"Missing DB: {db_path}"

    # 5 gercek enstruman: 2 kripto 4h (1'i S01B HTF=250 tam isinma sonrasi) + 3 hisse/emtia 1d (S03A/S03B/S05A)
    cases = [
        ("BINANCE:BTCUSDT:SPOT", "4h", "1d", True),
        ("BINANCE:ETHUSDT:SPOT", "4h", "1d", False),
        ("BIST:AKBNK:EQUITY", "1d", "1w", False),
        ("NASDAQ:AAPL:EQUITY", "1d", "1w", False),
        ("GLOBAL:XAUUSD:SPOT", "1d", "1w", False),
    ]

    db = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    total_evals = 0
    total_non_watchlist = 0
    total_entry_ready = 0
    covered_strategies: set[str] = set()

    try:
        for iid, ltf, htf, wait_htf_250 in cases:
            meta = inst_map[iid]
            ltf_bars = db.read_history(iid, ltf, _utc(2014, 1, 1), SWING_HOLDOUT_START)
            htf_bars = db.read_history(iid, htf, _utc(2014, 1, 1), SWING_HOLDOUT_START)
            assert len(ltf_bars) >= 500 and len(htf_bars) >= 80

            htf_ts = [b.close_ts for b in htf_bars]
            if wait_htf_250:
                min_htf_ts = htf_bars[250].close_ts
                start_t = max(260, bisect.bisect_left([b.close_ts for b in ltf_bars], min_htf_ts))
            else:
                min_htf_ts = htf_bars[65].close_ts
                start_t = max(260, bisect.bisect_left([b.close_ts for b in ltf_bars], min_htf_ts))
            end_t = start_t + 200
            assert end_t <= len(ltf_bars)

            eligible = [s for s in FROZEN_8_SPECS if ltf in FROZEN_8_SPECS[s].trigger_tfs]
            covered_strategies.update(eligible)

            ref_eng = Frozen8StrategyEngine(enabled_strategies=eligible)
            cached_eng = _CachedFrozen8Engine(enabled_strategies=eligible)
            cached_eng.register_bars(iid, ltf, ltf_bars)
            cached_eng.register_bars(iid, htf, htf_bars)

            mismatches: list[str] = []
            for t in range(start_t, end_t):
                bar = ltf_bars[t]
                h_end = bisect.bisect_right(htf_ts, bar.close_ts)
                lp = ltf_bars[: t + 1]
                hp = htf_bars[:h_end]
                for sid in eligible:
                    r = ref_eng.evaluate_strategy(
                        sid, meta=meta, timeframe=ltf, ltf_bars=lp, htf_bars=hp, decision_ts=bar.close_ts,
                    )
                    c = cached_eng.evaluate_strategy(
                        sid, meta=meta, timeframe=ltf, ltf_bars=lp, htf_bars=hp, decision_ts=bar.close_ts,
                    )
                    total_evals += 1
                    if r.stage != NotificationStage.WATCHLIST:
                        total_non_watchlist += 1
                    if r.stage == NotificationStage.ENTRY_READY:
                        total_entry_ready += 1

                    stop_match = (
                        (r.initial_stop is None and c.initial_stop is None)
                        or (
                            r.initial_stop is not None
                            and c.initial_stop is not None
                            and c.initial_stop == pytest.approx(r.initial_stop, rel=1e-12, abs=1e-12)
                        )
                    )
                    if r.stage != c.stage or r.direction != c.direction or not stop_match:
                        mismatches.append(
                            f"{iid} {ltf} t={t} {sid}: ref=({r.stage},{r.direction},{r.initial_stop}) "
                            f"vs cached=({c.stage},{c.direction},{c.initial_stop})"
                        )
            assert mismatches == [], f"Found {len(mismatches)} mismatches: {mismatches[:5]}"
    finally:
        db.close()

    assert covered_strategies == set(FROZEN_8_SPECS.keys())
    assert total_evals > 0
    assert total_non_watchlist > 0
    assert total_entry_ready > 0


def test_e7_scan_core8_never_skips_warmup_or_cooldown_and_chronological_maxdd():
    """scan_core8_long_signals her barda (2014 isinma ve cooldown dahil) evaluate_strategy cagirir; MaxDD kronolojik siralar."""
    from trader_engine.instruments import AssetClass, InstrumentMetadata, InstrumentType, QuoteCurrency
    from trader_engine.swing import FROZEN_8_SPECS, NotificationStage, StrategyOutcome

    e7 = _load_e7_module()
    meta = InstrumentMetadata(
        instrument_id="TEST:SYM:SPOT",
        symbol="SYM",
        provider_symbol="SYM",
        asset_class=AssetClass.CRYPTO,
        instrument_type=InstrumentType.CRYPTO_SPOT,
        exchange="TEST",
        quote_currency=QuoteCurrency.USDT,
        exchange_timezone="UTC",
        calendar_id="CRYPTO_24_7",
        tick_size=0.01,
        lot_size=0.01,
        minimum_quantity=0.01,
        contract_multiplier=1.0,
        shortable=False,
        has_funding=False,
        trading_session="CONTINUOUS_24_7",
        benchmark_id="BTC",
        sector="CRYPTO",
    )

    ltf_bars = []
    base = _utc(2014, 12, 20, 0)
    for i in range(80):
        ots = base + dt.timedelta(days=i)
        cts = ots + dt.timedelta(days=1)
        ltf_bars.append(
            MarketBar("TEST:SYM:SPOT", "fix", "1d", ots, cts, cts, 100.0 + i, 102.0 + i, 99.0 + i, 101.0 + i, 1000.0, "USDT")
        )
    htf_bars = [ltf_bars[0]]

    class _SpyEngine:
        def __init__(self):
            self.calls: list[tuple[str, int, dt.datetime]] = []

        def evaluate_strategy(self, strat_id, *, meta, timeframe, ltf_bars, htf_bars, decision_ts, has_open_long=False):
            self.calls.append((strat_id, len(ltf_bars) - 1, decision_ts))
            return StrategyOutcome(
                strat_id, "2.1.0", meta.instrument_id, timeframe, "1w",
                NotificationStage.ENTRY_READY, "long", decision_ts,
                signal_close=ltf_bars[-1].close, initial_stop=ltf_bars[-1].close - 2.0,
            )

    spy = _SpyEngine()
    atr14 = [2.0] * len(ltf_bars)
    sigs = e7.scan_core8_long_signals(spy, meta, ltf_bars, htf_bars, timeframe="1d", atr14=atr14)

    eligible_1d = [s for s in e7.CORE_8_STRATEGIES if "1d" in FROZEN_8_SPECS[s].trigger_tfs]
    expected_bars = list(range(55, len(ltf_bars) - 1))
    # Her bar (2014 isinma ve cooldown barlari dahil) tum uygun stratejiler icin cagrilmis olmali
    assert len(spy.calls) == len(expected_bars) * len(eligible_1d)
    # Sinyaller yalniz >= ERA1_START ve COOLDOWN_BARS=3 ile kaydedilmeli
    assert all(s["decision_ts"] >= e7.ERA1_START for s in sigs)
    for sid in eligible_1d:
        idxs = [s["bar_index"] for s in sigs if s["strategy_id"] == sid]
        assert all(idxs[k + 1] - idxs[k] >= e7.COOLDOWN_BARS for k in range(len(idxs) - 1))

    # Kronolojik MaxDD testi: exit_ts siralamasi giris sirasindan farkli sonuc vermeli
    # Girdi sirasi: [-1, -1, +3] -> DD=2.0; Kronolojik exit_ts sirasi: [+3, -1, -1] -> DD=2.0 vs
    # Tersi: Girdi sirasi [+2, +2, -1, -1] (DD=2.0) vs Kronolojik exit_ts sirasi [-1, +2, -1, +2] (DD=1.0)
    trades = [
        ("2020-01-02T00:00:00Z", "2020-01-01T00:00:00Z", "B", 2.0, False),
        ("2020-01-04T00:00:00Z", "2020-01-01T00:00:00Z", "B", 2.0, False),
        ("2020-01-01T00:00:00Z", "2020-01-01T00:00:00Z", "A", -1.0, False),
        ("2020-01-03T00:00:00Z", "2020-01-01T00:00:00Z", "A", -1.0, True),
    ]
    summ = e7.summarize_chronological_trades(trades)
    assert summ["n_closed"] == 4
    assert summ["n_forced_mtm"] == 1
    assert summ["max_drawdown_r"] == pytest.approx(1.0, abs=1e-6)


def test_ex_b_chandelier_uses_dynamic_atr14_series():
    """EX-B Chandelier trailing stop dondurulmus entry_atr yerine bar-bazli atr14_series[k-1] kullanir."""
    bars = [
        MarketBar("TEST:SYM", "fix", "1d", _utc(2026, 4, 1), _utc(2026, 4, 2), _utc(2026, 4, 2), 100.0, 115.0, 100.0, 114.0, 1000.0, "USD"),
        MarketBar("TEST:SYM", "fix", "1d", _utc(2026, 4, 2), _utc(2026, 4, 3), _utc(2026, 4, 3), 114.0, 116.0, 111.5, 115.0, 1000.0, "USD"),
        MarketBar("TEST:SYM", "fix", "1d", _utc(2026, 4, 3), _utc(2026, 4, 4), _utc(2026, 4, 4), 115.0, 115.0, 112.5, 113.0, 1000.0, "USD"),
        MarketBar("TEST:SYM", "fix", "1d", _utc(2026, 4, 4), _utc(2026, 4, 5), _utc(2026, 4, 5), 113.0, 120.0, 113.0, 120.0, 1000.0, "USD"),
    ]
    zero_cost = SwingCostProfile(fee_bps_per_side=0.0, entry_slip_bps=0.0, exit_slip_bps=0.0, stop_slip_bps=0.0)

    # 1. atr14_series=None -> frozen entry_atr=10.0 -> chandelier stop stays below 90.0 -> forced MTM at 120.0
    res_frozen = evaluate_swing_trade_after_costs(
        signal_id="sig_frozen",
        instrument_id="TEST:SYM",
        strategy_id="S01A",
        timeframe="1d",
        exit_policy="EX-B",
        direction="long",
        entry_price=100.0,
        initial_stop=90.0,
        entry_atr=10.0,
        future_bars=bars,
        cost=zero_cost,
        chandelier_n=3.0,
        force_close_at_end=True,
    )
    assert res_frozen.closed is True
    assert res_frozen.exit_reason == "forced_mtm_end"
    assert res_frozen.bars_held == 4
    assert res_frozen.exit_price == pytest.approx(120.0)
    assert res_frozen.net_r == pytest.approx(2.0)

    # 2. atr14_series=[10.0, 1.0, 1.0, 1.0] -> bar 1 uses 10.0 (stop=90, survives bar 2 low=111.5),
    #    bar 2 uses 1.0 (stop=116-3=113.0), bar 3 hits 113.0
    res_step = evaluate_swing_trade_after_costs(
        signal_id="sig_step",
        instrument_id="TEST:SYM",
        strategy_id="S01A",
        timeframe="1d",
        exit_policy="EX-B",
        direction="long",
        entry_price=100.0,
        initial_stop=90.0,
        entry_atr=10.0,
        future_bars=bars,
        cost=zero_cost,
        atr14_series=[10.0, 1.0, 1.0, 1.0],
        chandelier_n=3.0,
        force_close_at_end=True,
    )
    assert res_step.closed is True
    assert res_step.exit_reason == "intrabar_stop_hit"
    assert res_step.bars_held == 3
    assert res_step.exit_price == pytest.approx(113.0)
    assert res_step.net_r == pytest.approx(1.3)

    # 3. atr14_series=[1.0, 1.0, 1.0, 1.0] -> bar 1 uses 1.0 (stop=115-3=112.0), bar 2 low=111.5 hits 112.0
    res_bar1 = evaluate_swing_trade_after_costs(
        signal_id="sig_bar1",
        instrument_id="TEST:SYM",
        strategy_id="S01A",
        timeframe="1d",
        exit_policy="EX-B",
        direction="long",
        entry_price=100.0,
        initial_stop=90.0,
        entry_atr=10.0,
        future_bars=bars,
        cost=zero_cost,
        atr14_series=[1.0, 1.0, 1.0, 1.0],
        chandelier_n=3.0,
        force_close_at_end=True,
    )
    assert res_bar1.closed is True
    assert res_bar1.exit_reason == "intrabar_stop_hit"
    assert res_bar1.bars_held == 2
    assert res_bar1.exit_price == pytest.approx(112.0)
    assert res_bar1.net_r == pytest.approx(1.2)


def test_sqlite_read_history_excludes_holdout_crossing_weekly_bar(tmp_path):
    """read_history enforce_holdout_lock=True iken open_ts < 2026-05-01 ama close_ts >= 2026-05-01 olan haftalik mumu dislar."""
    from trader_engine.marketdata.adapter import SWING_HOLDOUT_START, SQLiteBarMarketDataAdapter

    db_path = tmp_path / "holdout_week.sqlite"
    iid = "GLOBAL:TEST:SPOT"
    pre_bar = MarketBar(
        iid, "test", "1w",
        _utc(2026, 4, 20), _utc(2026, 4, 27), _utc(2026, 4, 27),
        100.0, 105.0, 99.0, 104.0, 500.0, "USD",
    )
    crossing_bar = MarketBar(
        iid, "test", "1w",
        _utc(2026, 4, 27), _utc(2026, 5, 4), _utc(2026, 5, 4),
        104.0, 108.0, 103.0, 107.0, 600.0, "USD",
    )
    exact_boundary_bar = MarketBar(
        iid, "test", "1w",
        _utc(2026, 4, 24), _utc(2026, 5, 1), _utc(2026, 5, 1),
        102.0, 106.0, 101.0, 105.0, 550.0, "USD",
    )

    store_open = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=False)
    try:
        assert store_open.upsert_bars([pre_bar, exact_boundary_bar, crossing_bar], reject_holdout=False) == 3
        unfiltered = store_open.read_history(iid, "1w", _utc(2026, 4, 1), _utc(2026, 5, 10))
        assert len(unfiltered) == 3
    finally:
        store_open.close()

    store_locked = SQLiteBarMarketDataAdapter(db_path, enforce_holdout_lock=True)
    try:
        rows = store_locked.read_history(iid, "1w", _utc(2026, 4, 1), SWING_HOLDOUT_START)
        assert [b.open_ts for b in rows] == [_utc(2026, 4, 20)]
        assert all(b.close_ts < SWING_HOLDOUT_START for b in rows)
    finally:
        store_locked.close()

