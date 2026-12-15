"""T03 (A03, R08, R10) — Neon V1 1h strateji ile step_tf / veri surekliligi ve OHLCV tutarliligi sozlesmesi.

Gercek load_cli_config(learner + paper), taze gecici ledger ve gercek startup gate (REAL_STARTUP_GATE=True)
ile:
- Etkin ledger trigger_tf=1h sonrasinda Engine.tf ve Engine.step_tf hizalanmasini (pre_tf/pre_step_tf yalniz tani),
- 24 saatlik eksiksiz veride her uygun paritede 24 benzersiz saatlik strateji degerlendirmesini,
  0 sahte trigger_bar_missing olmasini ve Ledger uzerinde yinelenen karar bulunmamasini,
- Yalnizca 1h bar eksiltildiginde (1m ve 15m korunurken) data_gap tespit edilip o barda giris engellenmesini,
- Aktif penceredeki 1m -> 15m/1h/4h OHLCV toplama esitliklerini (R10) sinar.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone

from trader_engine.clock import SimClock
from trader_engine.engine import build_engine

from neon_test_support import (
    init_fresh_neon_ledger,
    inject_trend_bar_brk_signal,
    load_isolated_paper_config,
    make_1h_series,
    populate_market_store,
    verify_ohlcv_timeframe_consistency,
)

REAL_STARTUP_GATE = True

ACTIVE_START = datetime(2026, 3, 11, 0, 0, tzinfo=timezone.utc)
ACTIVE_END = datetime(2026, 3, 12, 0, 0, tzinfo=timezone.utc)


def _build_24h_paper_engine(tmp_path, *, omit_btc_1h_open: datetime | None = None):
    pairs = ("BTC/USDT", "XAU/USDT")
    df_btc = make_1h_series(ACTIVE_END, 1320)
    df_btc = inject_trend_bar_brk_signal(df_btc, datetime(2026, 3, 11, 4, 0, tzinfo=timezone.utc))
    df_xau = make_1h_series(ACTIVE_END, 1320, base_price=2800.0, drift_per_bar=0.05, bar_range=5.0)

    db_path = tmp_path / "market.sqlite"
    omit_map = {"BTC/USDT": [omit_btc_1h_open]} if omit_btc_1h_open is not None else None
    populate_market_store(
        db_path,
        pairs,
        {"BTC/USDT": df_btc, "XAU/USDT": df_xau},
        active_start=ACTIVE_START,
        active_end=ACTIVE_END,
        now=ACTIVE_START,
        omit_1h_opens=omit_map,
    )
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path)
    init_fresh_neon_ledger(cfg)
    clock = SimClock(ACTIVE_START)
    eng = build_engine(cfg, clock=clock)
    return eng, clock, db_path


def test_synthetic_market_data_1m_to_15m_1h_4h_consistency(tmp_path):
    """R10 kontrol: Aktif penceredeki 1m -> 15m, 1h, 4h OHLCV toplama esitlikleri ve satir ici fiyat iliskileri."""
    pairs = ("BTC/USDT", "XAU/USDT")
    df_btc = make_1h_series(ACTIVE_END, 1320)
    df_btc = inject_trend_bar_brk_signal(df_btc, datetime(2026, 3, 11, 4, 0, tzinfo=timezone.utc))
    df_xau = make_1h_series(ACTIVE_END, 1320, base_price=2800.0, drift_per_bar=0.05, bar_range=5.0)

    db_path = tmp_path / "market_consistency.sqlite"
    populate_market_store(
        db_path,
        pairs,
        {"BTC/USDT": df_btc, "XAU/USDT": df_xau},
        active_start=ACTIVE_START,
        active_end=ACTIVE_END,
        now=ACTIVE_START,
    )
    for pair in pairs:
        counts = verify_ohlcv_timeframe_consistency(db_path, pair, ACTIVE_START, ACTIVE_END)
        assert counts["1m"] == 24 * 60
        assert counts["15m"] == 24 * 4
        assert counts["1h"] == 24
        assert counts["4h"] == 6


def test_runtime_param_activation_aligns_tf_and_step_tf(tmp_path):
    """A03 / R08: Etkin ledger trigger_tf=1h aktive edilince Engine.tf ve Engine.step_tf hizalanmali."""
    eng, _, _ = _build_24h_paper_engine(tmp_path)
    try:
        # Tani amacli baslangic degerleri (zorunlu 15m assertion'i yok)
        pre_tf = eng.tf
        pre_step_tf = eng.step_tf

        eng.start()
        ap = eng.ledger.get_active_params()
        assert ap is not None
        assert ap.params["trigger_tf"] == "1h"
        assert eng.tf == "1h"

        assert eng.step_tf == eng.tf == "1h", (
            f"Parametre aktivasyonu sonrasi tf/step_tf uyusmazligi: "
            f"tani_pre=(tf={pre_tf}, step_tf={pre_step_tf}) -> "
            f"post=(tf={eng.tf}, step_tf={eng.step_tf}, ledger.trigger_tf={ap.params['trigger_tf']})"
        )
    finally:
        eng.shutdown("test_done")


def test_24h_complete_data_hourly_evals_zero_fake_gaps_and_no_duplicate_entries(tmp_path):
    """A03 / R08: 24 saatlik tam veride parite basina 24 saatlik strateji degerlendirmesi, 0 sahte gap ve yinelenen giris yok."""
    eng, _, _ = _build_24h_paper_engine(tmp_path)
    try:
        eng.start()

        eval_calls: list[tuple[str, datetime, str, str | None]] = []
        orig_frame = eng.signals.frame

        def spy_frame(pair: str, D: datetime, params, version_id: int):
            fr = orig_frame(pair, D, params, version_id)
            eval_calls.append((pair, D, fr.status, fr.detail))
            return fr

        eng.signals.frame = spy_frame
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        fake_gaps = [x for x in eval_calls if x[2] == "data_gap" and x[3] == "trigger_bar_missing"]
        per_pair_total = Counter(p for p, _, _, _ in eval_calls)
        per_pair_ok_hours = {
            p: {d for pp, d, st, _ in eval_calls if pp == p and st == "ok"}
            for p in ("BTC/USDT", "XAU/USDT")
        }

        # Ledger uzerinde ayni (pair, bar_close_ts, side) icin yinelenen giris kontrolu
        decisions = eng.ledger.list_decisions()
        entered_keys = [(d.pair, d.bar_close_ts, d.side) for d in decisions if d.final_action == "entered"]
        assert len(entered_keys) == len(set(entered_keys)), f"Ayni karar zamaninda yinelenen giris: {entered_keys}"

        assert len(fake_gaps) == 0, (
            f"24 saatlik tam veride sahte trigger_bar_missing uretildi: {len(fake_gaps)} adet "
            f"(eng.tf={eng.tf}, eng.step_tf={eng.step_tf}, per_pair_total={dict(per_pair_total)}, "
            f"per_pair_ok_hours={{k: len(v) for k, v in per_pair_ok_hours.items()}}, ornek={fake_gaps[:4]})"
        )
        for pair in ("BTC/USDT", "XAU/USDT"):
            assert len(per_pair_ok_hours[pair]) == 24, f"{pair} icin 24 saatlik ok degerlendirme bekleniyordu"
            assert per_pair_total[pair] == 24, (
                f"{pair} icin 24 strateji degerlendirmesi beklenirken {per_pair_total[pair]} yapildi"
            )
    finally:
        eng.shutdown("test_done")


def test_negative_control_missing_only_1h_bar_preserves_1m_15m_and_blocks_entry(tmp_path):
    """R08 / R10 negatif kontrol: Yalniz 1h bar silindiginde (1m ve 15m korunurken) data_gap tespit edilip giris engellenmeli."""
    missing_open = datetime(2026, 3, 11, 4, 0, tzinfo=timezone.utc)
    missing_decision_D = datetime(2026, 3, 11, 5, 0, tzinfo=timezone.utc)

    eng, _, db_path = _build_24h_paper_engine(tmp_path, omit_btc_1h_open=missing_open)
    try:
        # 1m ve 15m verilerinin eksiltilmedigini dogrula (yalniz 1h eksik)
        from trader_engine.bars import to_ms
        from trader_engine.marketdata.store import MarketStore

        st = MarketStore(db_path)
        try:
            e_ms = to_ms(missing_decision_D)
            def _in_win(tf: str):
                return [
                    b for b in st.query_bars("last", "BTC/USDT", tf, e_ms, None)
                    if missing_open <= b.open_ts < missing_decision_D
                ]

            assert len(_in_win("1h")) == 0
            assert len(_in_win("15m")) == 4
            assert len(_in_win("1m")) == 60
        finally:
            st.close()

        eng.start()
        seen_at_missing: list[tuple[str, str | None]] = []
        orig_frame = eng.signals.frame

        def spy_frame(pair: str, D: datetime, params, version_id: int):
            fr = orig_frame(pair, D, params, version_id)
            if pair == "BTC/USDT" and D == missing_decision_D:
                seen_at_missing.append((fr.status, fr.detail))
            return fr

        eng.signals.frame = spy_frame
        eng.run_range(ACTIVE_START, datetime(2026, 3, 11, 6, 0, tzinfo=timezone.utc), active_only=True)

        assert seen_at_missing, "Eksik 1h barin karar zamaninda (05:00 UTC) degerlendirme yapilmadi"
        status, detail = seen_at_missing[0]
        assert status == "data_gap" and detail in ("trigger_bar_missing", "hole"), (
            f"Gercek 1h bar eksikligi data_gap olarak yakalanmadi: status={status!r}, detail={detail!r}"
        )
        assert [p for p in eng.state.open_positions() if p.pair == "BTC/USDT"] == []
        decs_at_missing = [
            d for d in eng.ledger.list_decisions()
            if d.pair == "BTC/USDT" and d.bar_close_ts == missing_decision_D and d.final_action == "entered"
        ]
        assert decs_at_missing == []
    finally:
        eng.shutdown("test_done")
