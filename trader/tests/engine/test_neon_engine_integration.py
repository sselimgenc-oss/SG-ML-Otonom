"""T06 (R02, R03, R04) — Neon V1 uctan uca motor entegrasyonu ve bilesen dogrulama testleri.

Katman A (Gercek paper profili, hicbir exit_modes override'i yok):
  load_cli_config(learner+paper) -> NeonV1Strateji -> WindowedSignalSource -> Engine -> Risk ->
  Ledger -> PaperBroker -> PositionManager -> Kapanis -> Bagimsiz PnL & Gercek ReconcileReport.

Katman B (Kontrollu SignalFrame ile bilesen testleri — Katman A olarak raporlanmaz):
  - R04 Senaryo A (R1, exit_modes={}): Yalnizca hedefe ulasilmasi -> exit_reason == 'target' + R03 bagimsiz PnL + R02 ReconcileReport.
  - R04 Senaryo B (R1, exit_modes={}): Yalnizca baslangic stopuna ulasilmasi -> exit_reason == 'stop' + R03 bagimsiz PnL + R02 ReconcileReport.
  - R04 Senaryo C (R1, exit_modes={}): Hicbir seviyeye ulasilmayan sakin donem -> pozisyon acik kalir + R02 ReconcileReport.
  - R03 Sifir olmayan funding senaryosu (R1, exit_modes={}): 08:00 UTC funding noktasiyla bagimsiz net PnL & cuzdan dogrulamasi.
  - R02 Negatif mutabakat kontrolu (R1): Kontrollu broker/state uyusmazliginin gercek Reconciler tarafindan yakalanmasi.
  - Neon (TREND_BAR_BRK) bilesen izolasyonu: A01 kirilma noktasini strateji/HTF'ten bagimsiz izole eder.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np

from trader_engine.clock import SimClock
from trader_engine.engine import build_engine
from trader_engine.position_manager import ExitContext
from trader_engine.reconcile import ReconcileReport
from trader_engine.strategy_runner import SignalFrame, SignalRow
from trader_engine.types import FundingPoint

from neon_test_support import (
    NEON_SETUPS,
    init_fresh_neon_ledger,
    inject_trend_bar_brk_signal,
    load_isolated_paper_config,
    make_1h_series,
    populate_market_store,
)

REAL_STARTUP_GATE = True

ACTIVE_START = datetime(2026, 3, 11, 0, 0, tzinfo=timezone.utc)
ACTIVE_END = datetime(2026, 3, 11, 10, 0, tzinfo=timezone.utc)

# R03: IEEE-754 float64 dolum/komisyon/funding aritmetik yuvarlama toleransi (1e-6 USDT)
PNL_TOL = 1e-6


def _assert_healthy_reconcile(eng, now: datetime, *, expect_open_count: int) -> ReconcileReport:
    """R02: Gercek Reconciler calistirir ve ReconcileReport + broker/state/ledger tutarliligini dogrular."""
    rep = eng.reconciler.run(now)
    assert isinstance(rep, ReconcileReport)
    assert rep.ok is True, f"Mutabakat ok=False: {rep}"
    assert rep.fatal is False, f"Mutabakat fatal=True: {rep}"
    assert rep.findings == (), f"Beklenmeyen mutabakat bulgusu: {rep.findings}"

    b_pos = eng.broker.positions()
    s_pos = eng.state.open_positions()
    l_open = eng.ledger.list_open_trades()
    assert len(b_pos) == expect_open_count
    assert len(s_pos) == expect_open_count
    assert len(l_open) == expect_open_count
    if expect_open_count == 0:
        assert eng.broker.open_orders() == [], f"Kapanis sonrasi beklenmeyen acik emir: {eng.broker.open_orders()}"
    return rep


def _assert_independent_pnl_and_wallet(tr, *, wallet_start: float, actual_wallet: float, taker_fee: float) -> dict[str, float]:
    """R03: Uretim PnL fonksiyonunu cagirmadan yalniz gerceklesen dolum alanlarindan bagimsiz PnL ve bakiye dogrular.

    Not: Kayma (slippage) gerceklesen entry_price ve exit_price icinde zaten gomuludur; ikinci kez dusulmez.
    """
    direction = 1.0 if tr.side == "long" else -1.0
    qty = float(tr.qty)
    entry_px = float(tr.entry_price)
    exit_px = float(tr.exit_price)
    fee_entry = float(tr.fee_entry)
    fee_exit = float(tr.fee_exit)
    funding_paid = float(tr.funding_paid)

    # Komisyon tutarliligi (tek bacak tam kapanis: notional * taker_fee)
    exp_fee_entry = entry_px * qty * taker_fee
    exp_fee_exit = exit_px * qty * taker_fee
    assert abs(fee_entry - exp_fee_entry) <= PNL_TOL, f"fee_entry={fee_entry} != {exp_fee_entry}"
    assert abs(fee_exit - exp_fee_exit) <= PNL_TOL, f"fee_exit={fee_exit} != {exp_fee_exit}"

    # Bagimsiz brut ve net PnL (kayma tekrar dusulmez)
    exp_gross = direction * (exit_px - entry_px) * qty
    exp_net = exp_gross - fee_entry - fee_exit - funding_paid
    exp_wallet = wallet_start + exp_net

    assert abs(float(tr.gross_pnl) - exp_gross) <= PNL_TOL, (
        f"gross_pnl uyusmazligi: ledger={tr.gross_pnl}, bagimsiz={exp_gross}"
    )
    assert abs(float(tr.realized_pnl) - exp_net) <= PNL_TOL, (
        f"realized_pnl uyusmazligi: ledger={tr.realized_pnl}, bagimsiz={exp_net}"
    )
    assert abs(float(actual_wallet) - exp_wallet) <= PNL_TOL, (
        f"cuzdan bakiyesi uyusmazligi: broker={actual_wallet}, bagimsiz={exp_wallet}"
    )
    return {
        "entry_price": entry_px,
        "exit_price": exit_px,
        "qty": qty,
        "gross_pnl": exp_gross,
        "fee_entry": fee_entry,
        "fee_exit": fee_exit,
        "funding_paid": funding_paid,
        "net_pnl": exp_net,
        "wallet_end": exp_wallet,
    }


def _prepare_scenario(
    tmp_path,
    *,
    name: str,
    mode: str,
    funding_points: list[FundingPoint] | None = None,
):
    """04:00 acilisli (D=05:00) barda sinyal, sonrasinda secilen moda gore (target | stop | calm | funding_target) fiyat yolu."""
    pairs = ("BTC/USDT", "XAU/USDT")
    df_btc = make_1h_series(ACTIVE_END, 1320)
    sig_open = datetime(2026, 3, 11, 4, 0, tzinfo=timezone.utc)
    df_btc = inject_trend_bar_brk_signal(df_btc, sig_open)
    sig_close = float(df_btc.loc[sig_open, "close"])

    # 05:00..09:00 arasi once sakin fiyat yolu kur
    for h_offset in range(1, 6):
        ts = sig_open + timedelta(hours=h_offset)
        df_btc.loc[ts, ["open", "high", "low", "close"]] = [
            sig_close + 2.0,
            sig_close + 15.0,
            sig_close - 15.0,
            sig_close + 5.0,
        ]

    if mode == "target":
        # 07:00 barinda yalnizca hedef (+375) vurulur, stop (-150) asla vurulmaz
        tp_ts = sig_open + timedelta(hours=3)
        df_btc.loc[tp_ts, ["open", "high", "low", "close"]] = [
            sig_close + 5.0,
            sig_close + 480.0,
            sig_close + 2.0,
            sig_close + 440.0,
        ]
    elif mode == "stop":
        # 07:00 barinda yalnizca stop (-150) vurulur, hedef (+375) asla vurulmaz
        sl_ts = sig_open + timedelta(hours=3)
        df_btc.loc[sl_ts, ["open", "high", "low", "close"]] = [
            sig_close - 5.0,
            sig_close + 2.0,
            sig_close - 260.0,
            sig_close - 220.0,
        ]
    elif mode == "funding_target":
        # 05:00..08:00 sakin (08:00 UTC funding tahakkuk eder), 08:00..09:00 hedef vurulur
        tp_ts = sig_open + timedelta(hours=4)
        df_btc.loc[tp_ts, ["open", "high", "low", "close"]] = [
            sig_close + 5.0,
            sig_close + 480.0,
            sig_close + 2.0,
            sig_close + 440.0,
        ]
    elif mode == "calm":
        pass
    else:
        raise ValueError(f"bilinmeyen senaryo modu: {mode}")

    df_xau = make_1h_series(ACTIVE_END, 1320, base_price=2800.0, drift_per_bar=0.05, bar_range=5.0)
    db_path = tmp_path / f"market_{name}.sqlite"
    populate_market_store(
        db_path,
        pairs,
        {"BTC/USDT": df_btc, "XAU/USDT": df_xau},
        active_start=ACTIVE_START,
        active_end=ACTIVE_END,
        now=ACTIVE_START,
        funding_points=funding_points,
    )
    return db_path, sig_close


class _ControlledSignalSource:
    """Katman B icin yalniz tek bir kontrollu SignalFrame donduren test kaynagi."""

    def __init__(self, inner, *, target_D: datetime, setup: str, entry: float, stop: float, target: float):
        self._inner = inner
        self._target_D = target_D
        self._setup = setup
        self._entry = entry
        self._stop = stop
        self._target = target
        self.counters = inner.counters

    def frame(self, pair: str, D: datetime, params, version_id: int) -> SignalFrame:
        if pair == "BTC/USDT" and D == self._target_D:
            row = SignalRow(
                pair=pair,
                bar_open_ts=D - timedelta(hours=1),
                bar_close_ts=D,
                signal=True,
                setup=self._setup,
                side="long",
                skip_reason=None,
                planned_entry=self._entry,
                planned_stop=self._stop,
                planned_target=self._target,
                rr=2.5,
                stop_dist_atr=2.4,
                atr_tf=25.0,
                atr_4h=50.0,
                atr_ratio=1.0,
                regime="trend_up",
                rh=None,
                rl=None,
                rh_touches=0,
                rl_touches=0,
                ema_value=self._entry - 50.0,
                body_ratio=0.7,
                wick_ratio=0.3,
                edge_dist_atr=0.2,
                pullback_ema=50,
                reasons=f"layer_b|{self._setup}",
                param_version_id=version_id,
                arm_id=self._setup,
                tf="1h",
            )
            return SignalFrame(pair=pair, status="ok", detail=None, last=row, table=None)
        return SignalFrame(pair=pair, status="ok", detail=None, last=None, table=None)

    def exit_context(self, pair: str, pos, D: datetime):
        aligned_D = D.replace(minute=0, second=0, microsecond=0)
        ctx = self._inner.exit_context(pair, pos, aligned_D)
        if ctx is None:
            return ExitContext(
                bar_close_ts=aligned_D,
                highs=np.array([], dtype=float),
                lows=np.array([], dtype=float),
                atrs=np.array([], dtype=float),
                regime_last="trend_up",
                last_close=float(pos.entry_price),
                n_closed=0,
            )
        return ctx


# ================================================================== KATMAN A (Gercek paper profili)
def test_layer_a_neon_v1_end_to_end_chain(tmp_path):
    """Katman A (Gercek NeonV1Strateji & gercek paper profili): Sinyal -> Risk -> Ledger -> PaperBroker -> Kapanis -> PnL & ReconcileReport."""
    db_path, _ = _prepare_scenario(tmp_path, name="layer_a", mode="target")
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path)
    init_fresh_neon_ledger(cfg)
    clock = SimClock(ACTIVE_START)
    eng = build_engine(cfg, clock=clock)
    try:
        eng.start()

        seen_signals: list[SignalRow] = []
        orig_frame = eng.signals.frame

        def spy_frame(pair: str, D: datetime, params, version_id: int):
            fr = orig_frame(pair, D, params, version_id)
            if fr.status == "ok" and fr.last is not None and fr.last.signal:
                seen_signals.append(fr.last)
            return fr

        eng.signals.frame = spy_frame
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        decisions = [d for d in eng.ledger.list_decisions() if d.pair == "BTC/USDT"]
        closed_trades = [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"]
        open_trades = eng.ledger.list_open_trades()
        counters = dict(eng.counters())

        neon_sigs = [s for s in seen_signals if s.pair == "BTC/USDT" and s.setup in NEON_SETUPS]
        assert len(neon_sigs) >= 1, f"Katman A: NeonV1Strateji sinyal uretmedi (counters={counters})"

        entered_decs = [d for d in decisions if d.final_action == "entered" and d.setup in NEON_SETUPS]
        assert len(entered_decs) >= 1, (
            f"Katman A: Neon sinyali uretildi ({[s.setup for s in neon_sigs]}) ancak Ledger'a entered karar "
            f"yazilamadi (decisions={len(decisions)}, counters={counters})"
        )

        assert len(closed_trades) >= 1, (
            f"Katman A: Kapanan islem yok (open_trades={len(open_trades)}, counters={counters})"
        )
        t = closed_trades[0]
        assert t.exit_reason != "force_exit", f"Katman A: Islem force_exit ile zorla kapatildi: {t}"
        _assert_independent_pnl_and_wallet(
            t,
            wallet_start=cfg.wallet_start,
            actual_wallet=eng.broker.account().wallet,
            taker_fee=cfg.cost.taker_fee,
        )
        _assert_healthy_reconcile(eng, ACTIVE_END, expect_open_count=0)
    finally:
        eng.shutdown("test_done")


# ================================================================== KATMAN B (R04 Senaryo A, B, C + R03 + R02)
def test_layer_b_scenario_a_target_only_exit_independent_pnl_and_reconcile(tmp_path):
    """Katman B / R04 Senaryo A (R1, exit_modes={}): Yalniz hedefe ulasilmasi -> exit_reason=='target', bagimsiz PnL ve ReconcileReport."""
    db_path, sig_close = _prepare_scenario(tmp_path, name="b_target", mode="target")
    # Breakeven/partial mudahalesi olmadan saf target kapanisini izole etmek icin exit_modes={} override'i
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override={})
    init_fresh_neon_ledger(cfg)
    clock = SimClock(ACTIVE_START)
    eng = build_engine(cfg, clock=clock)
    try:
        eng.start()
        eng.signals = _ControlledSignalSource(
            eng.signals,
            target_D=datetime(2026, 3, 11, 5, 0, tzinfo=timezone.utc),
            setup="TREND_BAR_BRK",
            entry=sig_close,
            stop=sig_close - 150.0,
            target=sig_close + 375.0,
        )
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        decisions = eng.ledger.list_decisions(setup="TREND_BAR_BRK")
        closed_trades = [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"]
        assert len(decisions) == 1 and decisions[0].final_action == "entered"
        assert len(closed_trades) == 1
        tr = closed_trades[0]
        assert tr.exit_reason == "target", f"Hedef senaryosunda 'target' bekleniyordu, gelen: {tr.exit_reason}"
        assert tr.funding_paid == 0.0
        pnl = _assert_independent_pnl_and_wallet(
            tr,
            wallet_start=cfg.wallet_start,
            actual_wallet=eng.broker.account().wallet,
            taker_fee=cfg.cost.taker_fee,
        )
        assert pnl["net_pnl"] > 0.0
        _assert_healthy_reconcile(eng, ACTIVE_END, expect_open_count=0)
    finally:
        eng.shutdown("test_done")


def test_layer_b_scenario_b_initial_stop_only_exit_independent_pnl_and_reconcile(tmp_path):
    """Katman B / R04 Senaryo B (R1, exit_modes={}): Yalniz baslangic stopuna ulasilmasi -> exit_reason=='stop', bagimsiz PnL ve ReconcileReport."""
    db_path, sig_close = _prepare_scenario(tmp_path, name="b_stop", mode="stop")
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override={})
    init_fresh_neon_ledger(cfg)
    clock = SimClock(ACTIVE_START)
    eng = build_engine(cfg, clock=clock)
    try:
        eng.start()
        eng.signals = _ControlledSignalSource(
            eng.signals,
            target_D=datetime(2026, 3, 11, 5, 0, tzinfo=timezone.utc),
            setup="TREND_BAR_BRK",
            entry=sig_close,
            stop=sig_close - 150.0,
            target=sig_close + 375.0,
        )
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        closed_trades = [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"]
        assert len(closed_trades) == 1
        tr = closed_trades[0]
        assert tr.exit_reason == "stop", f"Stop senaryosunda 'stop' bekleniyordu, gelen: {tr.exit_reason}"
        assert tr.funding_paid == 0.0
        pnl = _assert_independent_pnl_and_wallet(
            tr,
            wallet_start=cfg.wallet_start,
            actual_wallet=eng.broker.account().wallet,
            taker_fee=cfg.cost.taker_fee,
        )
        assert pnl["net_pnl"] < 0.0
        _assert_healthy_reconcile(eng, ACTIVE_END, expect_open_count=0)
    finally:
        eng.shutdown("test_done")


def test_layer_b_scenario_c_calm_period_holds_position_open_with_healthy_reconcile(tmp_path):
    """Katman B / R04 Senaryo C (R1, exit_modes={}): Hicbir seviyeye ulasilmayan sakin donemde pozisyon acik kalmali."""
    db_path, sig_close = _prepare_scenario(tmp_path, name="b_calm", mode="calm")
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override={})
    init_fresh_neon_ledger(cfg)
    clock = SimClock(ACTIVE_START)
    eng = build_engine(cfg, clock=clock)
    try:
        eng.start()
        eng.signals = _ControlledSignalSource(
            eng.signals,
            target_D=datetime(2026, 3, 11, 5, 0, tzinfo=timezone.utc),
            setup="TREND_BAR_BRK",
            entry=sig_close,
            stop=sig_close - 150.0,
            target=sig_close + 375.0,
        )
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        assert eng.ledger.list_closed_trades() == []
        _assert_healthy_reconcile(eng, ACTIVE_END, expect_open_count=1)
        stops = [o for o in eng.broker.open_orders() if o.pair == "BTC/USDT" and o.role == "stop"]
        assert len(stops) == 1
    finally:
        eng.shutdown("test_done")


def test_layer_b_nonzero_funding_independent_pnl_and_wallet(tmp_path):
    """Katman B / R03 (R1, exit_modes={}): 08:00 UTC sifir olmayan funding maliyeti bagimsiz PnL ve cuzdanla eslesmeli."""
    funding_ts = datetime(2026, 3, 11, 8, 0, tzinfo=timezone.utc)
    funding_rate = 0.001  # +10 bps long odemesi
    # once baz fiyati ogrenmek icin seriyi olusturmadan funding noktasi mark=None (broker o anki mark barini kullanir)
    fp = [FundingPoint(pair="BTC/USDT", ts=funding_ts, rate=funding_rate, mark=None)]
    db_path, sig_close = _prepare_scenario(tmp_path, name="b_funding", mode="funding_target", funding_points=fp)

    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override={})
    init_fresh_neon_ledger(cfg)
    clock = SimClock(ACTIVE_START)
    eng = build_engine(cfg, clock=clock)
    try:
        eng.start()
        eng.signals = _ControlledSignalSource(
            eng.signals,
            target_D=datetime(2026, 3, 11, 5, 0, tzinfo=timezone.utc),
            setup="TREND_BAR_BRK",
            entry=sig_close,
            stop=sig_close - 150.0,
            target=sig_close + 375.0,
        )
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        closed_trades = [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"]
        assert len(closed_trades) == 1
        tr = closed_trades[0]
        assert tr.exit_reason == "target"
        assert tr.funding_paid > 0.0, f"08:00 UTC pozitif funding ucretinin > 0 olmasi bekleniyordu: {tr.funding_paid}"

        _assert_independent_pnl_and_wallet(
            tr,
            wallet_start=cfg.wallet_start,
            actual_wallet=eng.broker.account().wallet,
            taker_fee=cfg.cost.taker_fee,
        )
        _assert_healthy_reconcile(eng, ACTIVE_END, expect_open_count=0)
    finally:
        eng.shutdown("test_done")


def test_layer_b_reconciler_detects_broker_state_mismatch(tmp_path):
    """Katman B / R02 negatif kontrol: Kontrollu broker/state uyusmazliklari gercek Reconciler tarafindan yakalanmali."""
    db_path, sig_close = _prepare_scenario(tmp_path, name="b_reconcile_neg", mode="calm")
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override={})
    init_fresh_neon_ledger(cfg)
    clock = SimClock(ACTIVE_START)
    eng = build_engine(cfg, clock=clock)
    try:
        eng.start()
        eng.signals = _ControlledSignalSource(
            eng.signals,
            target_D=datetime(2026, 3, 11, 5, 0, tzinfo=timezone.utc),
            setup="TREND_BAR_BRK",
            entry=sig_close,
            stop=sig_close - 150.0,
            target=sig_close + 375.0,
        )
        check_ts = datetime(2026, 3, 11, 6, 0, tzinfo=timezone.utc)
        eng.run_range(ACTIVE_START, check_ts, active_only=True)

        # Baslangicta saglikli
        _assert_healthy_reconcile(eng, check_ts, expect_open_count=1)
        pos = eng.state.open_positions()[0]

        # Negatif kontrol 1: Broker'daki koruyucu stop'u dogrudan iptal et -> no_stop bulgusu + stop_installed aksiyonu
        eng.broker.cancel("BTC/USDT", pos.stop_client_id)
        rep1 = eng.reconciler.run(check_ts)
        assert f"no_stop:{pos.trade_id}" in rep1.findings, f"no_stop tespit edilmedi: {rep1}"
        assert f"stop_installed:{pos.trade_id}" in rep1.actions, f"stop yeniden kurulmadi: {rep1}"
        assert rep1.fatal is False

        # Negatif kontrol 2: Broker pozisyonunu gecici test belleginden kaldir (state_orphan) -> fatal=True, ok=False
        eng.broker._pos.pop("BTC/USDT", None)  # noqa: SLF001 - yalniz gecici test uyusmazlik enjeksiyonu
        rep2 = eng.reconciler.run(check_ts)
        assert rep2.ok is False, f"state_orphan durumunda ok=False bekleniyordu: {rep2}"
        assert rep2.fatal is True, f"state_orphan durumunda fatal=True bekleniyordu: {rep2}"
        assert f"state_orphan:{pos.trade_id}" in rep2.findings, f"state_orphan bulgusu yok: {rep2}"
        assert "reconcile_state_orphan" in eng.state.block_reasons()
    finally:
        eng.shutdown("test_done")


def test_layer_b_component_isolates_neon_setup_failure_point(tmp_path):
    """Katman B (Kontrollu SignalFrame, Neon setup TREND_BAR_BRK): Strateji/HTF'ten bagimsiz giris+kapanis zinciri."""
    db_path, sig_close = _prepare_scenario(tmp_path, name="b_neon", mode="target")
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override={})
    init_fresh_neon_ledger(cfg)
    clock = SimClock(ACTIVE_START)
    eng = build_engine(cfg, clock=clock)
    try:
        eng.start()
        eng.signals = _ControlledSignalSource(
            eng.signals,
            target_D=datetime(2026, 3, 11, 5, 0, tzinfo=timezone.utc),
            setup="TREND_BAR_BRK",
            entry=sig_close,
            stop=sig_close - 150.0,
            target=sig_close + 375.0,
        )
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        decisions = [d for d in eng.ledger.list_decisions() if d.pair == "BTC/USDT"]
        closed_trades = [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"]
        assert len(decisions) == 1 and decisions[0].final_action == "entered", (
            f"Katman B (TREND_BAR_BRK): Kontrollu sinyal Ledger girisine ulasamadi "
            f"(decisions={len(decisions)}, counters={dict(eng.counters())})"
        )
        assert len(closed_trades) == 1 and closed_trades[0].exit_reason == "target"
    finally:
        eng.shutdown("test_done")
