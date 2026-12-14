"""FAZ 1 / GOREV 004A + 004B-1 (A14, A17) — Neon V1 gercek pozisyon yasam dongusu, A13 ayristirmasi, 4x2 bilesen,
coklu islem finansal mutabakati ve bagimsiz funding testleri.

Kapsam:
1. A13-A (Normal surekli fiyatli gercek Neon yasam dongusu):
   load_cli_config(paper) -> NeonV1Strateji -> WindowedSignalSource -> Engine -> Risk ->
   Ledger -> State -> PaperBroker -> PositionManager -> Reconciler.
   Yapay bosluk yoktur; 1m/15m/1h/4h tutarlidir; strateji sinyali monkeypatch edilmez.
   Mevcut uretim kodunda gercek A02 hatasinda (ilk sakin kapanis barinda force_exit) basarisiz olur.
   A14: Hedef TREND_BAR_BRK islemi ozgun (setup, side, bar_close_ts, decision_id) ile secilir;
   tum kapanan islemler tek tek ve toplam net PnL uzerinden cuzdanla mutabik dogrulanir.

2. A13-B (Kontrollu bosluk ve acil cikis senaryosu):
   Gercek Neon sinyali sonrasinda acilis barinda kontrollu ~%4 ters bosluk olusturulur.
   fill_risk_violation (stop_wrong_side), 0 koruyucu stop emri, acil cikis niyeti ('other'),
   1 dk acik / 1 dk korumasiz sure, bagimsiz Net PnL ve saglikli ReconcileReport dogrulanir.

3. 4 setup x 2 yon = 8 kontrollu SignalFrame bilesen testi:
   BEAR_TRAP, ATR_ASYM_REV, TREND_BAR_BRK, DARVAS_BRK x (long, short).
   register_exit hilesi yoktur. Gecerli acilis ve gercek baslangic koruyucu stopu dogrulanir;
   mevcut uretim kodunda sakin barda A02 (force_exit) nedeniyle basarisiz olur.

4. Bagimsiz funding ve finansal dogrulama (long ve short):
   Uretim PnL/funding yardimcilari cagrilmaz ve ledger.funding_paid beklenen deger olarak alinmaz.
   Beklenen funding yalnizca (yon, miktar, funding mark fiyati, funding orani) girdilerinden
   odeme/tahsilat isaretiyle bagimsiz hesaplanir.

5. A14 coklu islem finansal mutabakat regresyon testi ve A17 gercek startup gate dogrulamasi.
"""
from __future__ import annotations

import logging
import math
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from trader_engine.clock import SimClock
from trader_engine.engine import EXIT_STARTUP_GATE, EngineExit, build_engine
from trader_engine.position_manager import ExitContext
from trader_engine.reconcile import ReconcileReport
from trader_engine.strategy_runner import SignalFrame, SignalRow
from trader_engine.types import FundingPoint

from neon_test_support import (
    NEON_SETUPS,
    init_fresh_neon_ledger,
    load_isolated_paper_config,
    make_1h_series,
    populate_market_store,
)

# A17: conftest.py bu modulde gercek Engine._startup_gate kapisini etkinlestirir
REAL_STARTUP_GATE = True

ACTIVE_START = datetime(2026, 3, 11, 0, 0, tzinfo=timezone.utc)
ACTIVE_END = datetime(2026, 3, 11, 10, 0, tzinfo=timezone.utc)
SIGNAL_OPEN = datetime(2026, 3, 11, 4, 0, tzinfo=timezone.utc)
SIGNAL_CLOSE = datetime(2026, 3, 11, 5, 0, tzinfo=timezone.utc)

PNL_TOL = 1e-6
QTY_TOL = 1e-9
TICK_SIZE_BTC = 0.1


# ================================================================== BAGIMSIZ DOGRULAMA YARDIMCILARI
def _assert_healthy_reconcile(eng, now: datetime, *, expect_open_count: int) -> ReconcileReport:
    """Gercek Reconciler calistirir ve broker/state/ledger mutabakatini dogrular."""
    rep = eng.reconciler.run(now)
    assert isinstance(rep, ReconcileReport)
    assert rep.ok is True, f"Mutabakat ok=False: {rep}"
    assert rep.fatal is False, f"Mutabakat fatal=True: {rep}"
    assert rep.actions == (), f"Saglikli mutabakatta eylem beklenmiyordu: {rep.actions}"
    assert rep.findings == (), f"Beklenmeyen mutabakat bulgusu: {rep.findings}"
    assert len(eng.broker.positions()) == expect_open_count
    assert len(eng.state.open_positions()) == expect_open_count
    assert len(eng.ledger.list_open_trades()) == expect_open_count
    if expect_open_count == 0:
        assert eng.broker.open_orders() == [], f"Kapanis sonrasi acik emir kaldi: {eng.broker.open_orders()}"
    return rep


def _assert_tick_rounded(price: float, tick: float) -> None:
    """Fiyatin sembol tick boyutunun tam kati oldugunu dogrular."""
    ratio = price / tick
    assert abs(ratio - round(ratio)) <= 1e-6, f"Stop fiyati tick={tick} katina yuvarlanmamis: {price}"


def _assert_valid_initial_stop(stop_req, *, side: str, entry_price: float, qty: float, tick: float = TICK_SIZE_BTC) -> None:
    """Baslangic koruyucu stop emrinin yon, miktar, reduce_only ve tick yuvarlama kurallarini dogrular."""
    assert stop_req.role == "stop"
    assert stop_req.reduce_only is True
    assert stop_req.trigger_price is not None and math.isfinite(stop_req.trigger_price)
    _assert_tick_rounded(float(stop_req.trigger_price), tick)
    assert abs(float(stop_req.qty) - float(qty)) <= QTY_TOL, (
        f"Stop miktari pozisyon miktariyla uyusmuyor: stop_qty={stop_req.qty}, pos_qty={qty}"
    )
    if side == "long":
        assert stop_req.order_side == "sell"
        assert float(stop_req.trigger_price) < float(entry_price), (
            f"Long stop girisin altinda olmali: stop={stop_req.trigger_price}, entry={entry_price}"
        )
    else:
        assert stop_req.order_side == "buy"
        assert float(stop_req.trigger_price) > float(entry_price), (
            f"Short stop girisin ustunde olmali: stop={stop_req.trigger_price}, entry={entry_price}"
        )


def _match_initial_stop_for_trade(state, trade_id: int, captured_stop_orders: list[tuple]) -> tuple:
    """A18: Hedef trade_id'nin baslangic stop emrini state.orders_for_trade(trade_id) uzerinden
    kesin client_id eslesmesiyle bulur. Alt-dizi sezgiseli veya stop_orders[:1] yedegi KULLANMAZ.
    """
    rows = [r for r in state.orders_for_trade(trade_id) if r.role == "stop"]
    assert rows, f"A18: state.orders_for_trade({trade_id}) icinde stop emri kaydi bulunamadi"
    initial_row = min(rows, key=lambda r: (r.seq, r.created_ts))
    matched = [(req, res) for req, res in captured_stop_orders if req.client_id == initial_row.client_id]
    assert len(matched) == 1, (
        f"A18: trade_id={trade_id} baslangic stop client_id={initial_row.client_id!r} "
        f"yakalanan broker stop istekleriyle birebir eslesmedi (eslesme={len(matched)}, "
        f"yakalanan={[req.client_id for req, _ in captured_stop_orders]})"
    )
    return matched[0]


def _compute_independent_funding(
    *,
    side: str,
    qty: float,
    funding_events: list[tuple[float, ...]],
) -> float:
    """Uretim funding fonksiyonunu cagirmadan bagimsiz funding tutari hesaplar.

    Her olay `(mark_price, rate)` veya kismi kapanisli senaryolarda olay anindaki gercek
    acik miktarla `(mark_price, rate, event_qty)` biciminde verilebilir.

    Isaret kurali (ledger isareti: pozitif = odenen, negatif = tahsil edilen):
      - Pozitif rate (> 0): long ODER (+qty * mark * rate), short TAHSIL EDER (-qty * mark * rate).
      - Negatif rate (< 0): long TAHSIL EDER, short ODER.
    """
    total = 0.0
    for ev in funding_events:
        if len(ev) == 3:
            mark_price, rate, ev_qty = ev
        elif len(ev) == 2:
            mark_price, rate = ev
            ev_qty = qty
        else:
            raise ValueError(f"Gecersiz funding olayi: {ev!r}")
        raw = float(ev_qty) * float(mark_price) * float(rate)
        total += raw if side == "long" else -raw
    return total


def _assert_trade_financials(
    tr,
    *,
    taker_fee: float,
    funding_events: list[tuple[float, float]] | None = None,
    exit_legs: list[tuple[float, float]] | None = None,
) -> dict[str, float]:
    """Tek bir kapanmis islemi uretim PnL/funding yardimcilari olmadan bagimsiz dogrular.

    Kismi kapanislar varsa (`exit_legs=[(qty_i, price_i), ...]`), gercek dolum miktarlari
    ve agirlikli cikis fiyati uzerinden hesap yapar. `ledger.funding_paid` ASLA beklenen
    deger olarak alinmaz.
    """
    direction = 1.0 if tr.side == "long" else -1.0
    entry_px = float(tr.entry_price)
    if exit_legs:
        qty = sum(float(q) for q, _ in exit_legs)
        assert abs(qty - float(tr.qty)) <= QTY_TOL, (
            f"Kismi kapanis toplam miktari uyusmuyor: legs={qty}, ledger={tr.qty}"
        )
        exit_px = sum(float(q) * float(px) for q, px in exit_legs) / qty
        assert abs(exit_px - float(tr.exit_price)) <= PNL_TOL, (
            f"Agirlikli cikis fiyati uyusmuyor: legs={exit_px}, ledger={tr.exit_price}"
        )
        exp_fee_exit = sum(float(q) * float(px) * taker_fee for q, px in exit_legs)
    else:
        qty = float(tr.qty)
        exit_px = float(tr.exit_price)
        exp_fee_exit = exit_px * qty * taker_fee

    exp_gross = direction * (exit_px - entry_px) * qty
    exp_fee_entry = entry_px * qty * taker_fee
    exp_funding = _compute_independent_funding(
        side=tr.side,
        qty=qty,
        funding_events=funding_events or [],
    )
    exp_net = exp_gross - exp_fee_entry - exp_fee_exit - exp_funding

    assert abs(float(tr.gross_pnl) - exp_gross) <= PNL_TOL, (
        f"trade {tr.trade_id} gross_pnl uyusmazligi: ledger={tr.gross_pnl}, beklenen={exp_gross}"
    )
    assert abs(float(tr.fee_entry) - exp_fee_entry) <= PNL_TOL, (
        f"trade {tr.trade_id} fee_entry uyusmazligi: ledger={tr.fee_entry}, beklenen={exp_fee_entry}"
    )
    assert abs(float(tr.fee_exit) - exp_fee_exit) <= PNL_TOL, (
        f"trade {tr.trade_id} fee_exit uyusmazligi: ledger={tr.fee_exit}, beklenen={exp_fee_exit}"
    )
    assert abs(float(tr.funding_paid) - exp_funding) <= PNL_TOL, (
        f"trade {tr.trade_id} funding_paid uyusmazligi: ledger={tr.funding_paid}, bagimsiz={exp_funding}"
    )
    assert abs(float(tr.realized_pnl) - exp_net) <= PNL_TOL, (
        f"trade {tr.trade_id} realized_pnl uyusmazligi: ledger={tr.realized_pnl}, beklenen={exp_net}"
    )
    return {
        "trade_id": int(tr.trade_id),
        "entry_price": entry_px,
        "exit_price": exit_px,
        "qty": qty,
        "gross_pnl": exp_gross,
        "fee_entry": exp_fee_entry,
        "fee_exit": exp_fee_exit,
        "funding_paid": exp_funding,
        "net_pnl": exp_net,
    }


def _assert_wallet_reconciliation(
    trades: list,
    *,
    wallet_start: float,
    actual_wallet: float,
    taker_fee: float,
    funding_events_by_trade: dict[int, list[tuple[float, ...]]] | None = None,
    exit_legs_by_trade: dict[int, list[tuple[float, float]]] | None = None,
    open_positions: list | None = None,
    open_funding_events_by_trade: dict[int, list[tuple[float, ...]]] | None = None,
    open_partial_legs_by_trade: dict[int, list[tuple[float, float]]] | None = None,
    open_initial_qty_by_trade: dict[int, float] | None = None,
) -> dict[str, object]:
    """A14 + A21: Her kapanan islemi ayri ayri dogrular ve test sonunda acik pozisyon varsa
    acik pozisyonlarin BASLANGIC giris miktari uzerinden giris komisyonunu, her olay anindaki
    gercek acik miktarla funding'i ve kismi cikis bacaklarini bagimsiz hesaplayarak tum cuzdanla
    mutabiklar (kalan miktari asla giris miktari olarak kullanmaz).
    """
    assert len(trades) >= 1 or bool(open_positions), "Cuzdan mutabakati icin en az 1 kapanan veya acik pozisyon gerekli"
    fmap = funding_events_by_trade or {}
    lmap = exit_legs_by_trade or {}
    ofmap = open_funding_events_by_trade or {}
    opmap = open_partial_legs_by_trade or {}
    oiqmap = open_initial_qty_by_trade or {}
    per_trade = [
        _assert_trade_financials(
            tr,
            taker_fee=taker_fee,
            funding_events=fmap.get(int(tr.trade_id), []),
            exit_legs=lmap.get(int(tr.trade_id)),
        )
        for tr in trades
    ]
    open_realized_delta = 0.0
    per_open: list[dict[str, float]] = []
    for pos in (open_positions or ()):
        assert pos.entry_price is not None and pos.qty is not None
        tid = int(pos.trade_id)
        rem_qty = float(pos.qty)
        entry_px = float(pos.entry_price)
        plegs = opmap.get(tid, [])
        partial_qty_sum = sum(float(lq) for lq, _ in plegs)
        if tid in oiqmap:
            init_qty = float(oiqmap[tid])
            assert abs(init_qty - (rem_qty + partial_qty_sum)) <= QTY_TOL, (
                f"Acik trade {tid} miktar tutarsizligi: initial={init_qty}, remaining={rem_qty}, partial={partial_qty_sum}"
            )
        else:
            init_qty = rem_qty + partial_qty_sum
        exp_fee_entry = init_qty * entry_px * float(taker_fee)
        assert abs(float(pos.fee_entry) - exp_fee_entry) <= PNL_TOL, (
            f"Acik trade {tid} fee_entry uyusmazligi: state={pos.fee_entry}, beklenen={exp_fee_entry} "
            f"(initial_qty={init_qty}, remaining_qty={rem_qty})"
        )
        open_fevs = ofmap.get(tid, [])
        exp_open_funding = _compute_independent_funding(side=pos.side, qty=rem_qty, funding_events=open_fevs)
        assert abs(float(pos.funding_paid) - exp_open_funding) <= PNL_TOL, (
            f"Acik trade {tid} funding_paid uyusmazligi: state={pos.funding_paid}, beklenen={exp_open_funding}"
        )
        partial_gross = 0.0
        partial_fee = 0.0
        for leg_qty, leg_px in plegs:
            sgn = 1.0 if pos.side == "long" else -1.0
            partial_gross += sgn * (float(leg_px) - entry_px) * float(leg_qty)
            partial_fee += float(leg_qty) * float(leg_px) * float(taker_fee)
        partial_net = partial_gross - partial_fee
        delta = partial_net - exp_fee_entry - exp_open_funding
        open_realized_delta += delta
        per_open.append({
            "trade_id": tid,
            "initial_qty": init_qty,
            "remaining_qty": rem_qty,
            "fee_entry": exp_fee_entry,
            "funding_paid": exp_open_funding,
            "partial_gross": partial_gross,
            "partial_fee": partial_fee,
            "partial_net": partial_net,
            "realized_delta": delta,
        })

    total_net = sum(item["net_pnl"] for item in per_trade)
    exp_wallet = wallet_start + total_net + open_realized_delta
    assert abs(float(actual_wallet) - exp_wallet) <= PNL_TOL, (
        f"Coklu islem cuzdan mutabakat uyusmazligi: broker={actual_wallet}, "
        f"beklenen={exp_wallet} (wallet_start={wallet_start}, kapanan_net={total_net}, "
        f"acik_gerceklesen={open_realized_delta}, kapanan={len(trades)}, acik={len(per_open)})"
    )
    return {
        "per_trade": per_trade,
        "per_open": per_open,
        "total_net_pnl": total_net,
        "open_realized_delta": open_realized_delta,
        "wallet_end": exp_wallet,
    }


def _assert_independent_financials(
    tr,
    *,
    wallet_start: float,
    actual_wallet: float,
    taker_fee: float,
    funding_events: list[tuple[float, float]] | None = None,
) -> dict[str, float]:
    """Tek islemli senaryolar icin sarmalayici: islemi ve cuzdani bagimsiz dogrular."""
    rec = _assert_wallet_reconciliation(
        [tr],
        wallet_start=wallet_start,
        actual_wallet=actual_wallet,
        taker_fee=taker_fee,
        funding_events_by_trade={int(tr.trade_id): funding_events or []},
    )
    out = dict(rec["per_trade"][0])
    out["wallet_end"] = float(rec["wallet_end"])
    return out


def _select_trade_by_decision(
    decisions: list,
    closed_trades: list,
    *,
    setup: str,
    side: str,
    decision_ts: datetime,
):
    """A14: Ilk islemi kosulsuz secmek yerine ozgun (setup, side, bar_close_ts, decision_id) ile secer."""
    matching_decs = [
        d for d in decisions
        if d.final_action == "entered"
        and d.setup == setup
        and d.side == side
        and d.bar_close_ts == decision_ts
    ]
    assert len(matching_decs) == 1, (
        f"Ozgun entered karari bulunamadi (setup={setup}, side={side}, ts={decision_ts}): {matching_decs}"
    )
    dec = matching_decs[0]
    matching_trades = [t for t in closed_trades if t.decision_id == dec.id]
    assert len(matching_trades) == 1, (
        f"decision_id={dec.id} icin tam 1 kapanan islem bekleniyordu: {matching_trades}"
    )
    tr = matching_trades[0]
    assert tr.setup == setup and tr.side == side
    return dec, tr


# ================================================================== SUREKLI VERI URETICILERI
def _build_continuous_neon_1h_series(*, gap_drop: float = 0.0) -> tuple[pd.DataFrame, float]:
    """Gercek NeonV1Strateji TREND_BAR_BRK (long) sinyali ureten, stop tabanini gecen 1h seri.

    gap_drop == 0.0: 04:00 sinyal barindan sonra 05:00..09:00 tamamen surekli ilerler
                     (05:00 ve 06:00 sakin, 07:00 hedefe ulasir, 08:00-09:00 yukarida surekli).
    gap_drop > 0.0 : 05:00 barinda kontrollu ters bosluk (-gap_drop) uygulanir (A13-B).
    """
    df = make_1h_series(ACTIVE_END, 1320, base_price=10000.0, drift_per_bar=0.4, bar_range=90.0)
    pos = df.index.get_loc(pd.Timestamp(SIGNAL_OPEN))
    assert isinstance(pos, int) and pos >= 30

    base = float(df["close"].iloc[pos - 3])
    # pos-5: box_hi yuksek tutularak DARVAS_BRK cakismasi onlenir
    df.iloc[pos - 5, df.columns.get_loc("high")] = base + 350.0
    # pos-2 -> pos-1 -> pos: surekli gecislerle deterministik TREND_BAR_BRK (long)
    df.iloc[pos - 2, [0, 1, 2, 3]] = [base, base + 95.0, base - 30.0, base + 25.0]
    df.iloc[pos - 1, [0, 1, 2, 3]] = [base + 25.0, base + 65.0, base - 15.0, base + 35.0]
    df.iloc[pos, [0, 1, 2, 3]] = [base + 35.0, base + 115.0, base + 15.0, base + 100.0]

    sig_close = float(df.loc[SIGNAL_OPEN, "close"])
    if gap_drop == 0.0:
        bars_after = [
            (sig_close, sig_close + 40.0, sig_close - 30.0, sig_close + 20.0),          # 05:00 sakin
            (sig_close + 20.0, sig_close + 60.0, sig_close - 10.0, sig_close + 45.0),   # 06:00 sakin
            (sig_close + 45.0, sig_close + 750.0, sig_close + 35.0, sig_close + 720.0), # 07:00 hedef
            (sig_close + 720.0, sig_close + 760.0, sig_close + 690.0, sig_close + 730.0), # 08:00 surekli
            (sig_close + 730.0, sig_close + 770.0, sig_close + 700.0, sig_close + 740.0), # 09:00 surekli
        ]
    else:
        g = sig_close - gap_drop
        bars_after = [
            (g, g + 25.0, g - 25.0, g + 5.0),       # 05:00 kontrollu ters bosluk (~%4 asagi)
            (g + 5.0, g + 30.0, g - 20.0, g + 10.0),
            (g + 10.0, g + 35.0, g - 15.0, g + 15.0),
            (g + 15.0, g + 40.0, g - 10.0, g + 20.0),
            (g + 20.0, g + 45.0, g - 5.0, g + 25.0),
        ]

    for h_offset, (o, h, l, c) in enumerate(bars_after, start=1):
        ts = SIGNAL_OPEN + timedelta(hours=h_offset)
        df.loc[ts, ["open", "high", "low", "close"]] = [o, h, l, c]

    return df, sig_close


def _build_directional_component_1h_series(
    *,
    side: str,
    target_hour_offset: int = 3,
) -> tuple[pd.DataFrame, float]:
    """Kontrollu SignalFrame bilesen testleri icin bosluksuz, yon-uyumlu 1h fiyat serisi."""
    df = make_1h_series(ACTIVE_END, 1320, base_price=10000.0, drift_per_bar=0.4, bar_range=60.0)
    sig_close = float(df.loc[SIGNAL_OPEN, "close"])
    sgn = 1.0 if side == "long" else -1.0

    cur = sig_close
    for h_offset in range(1, 6):
        ts = SIGNAL_OPEN + timedelta(hours=h_offset)
        if h_offset < target_hour_offset:
            nxt = cur + sgn * 10.0
            o, c = cur, nxt
            h = max(o, c) + 20.0
            l = min(o, c) - 20.0
        elif h_offset == target_hour_offset:
            nxt = cur + sgn * 480.0
            o, c = cur, nxt
            h = max(o, c) + 30.0
            l = min(o, c) - 10.0 if side == "long" else min(o, c) - 30.0
            if side == "short":
                h = max(o, c) + 10.0
        else:
            nxt = cur + sgn * 5.0
            o, c = cur, nxt
            h = max(o, c) + 15.0
            l = min(o, c) - 15.0
        df.loc[ts, ["open", "high", "low", "close"]] = [o, h, l, c]
        cur = nxt

    return df, sig_close


def _write_store(
    tmp_path,
    *,
    name: str,
    df_btc: pd.DataFrame,
    funding_points: list[FundingPoint] | None = None,
):
    df_xau = make_1h_series(ACTIVE_END, 1320, base_price=2800.0, drift_per_bar=0.05, bar_range=5.0)
    db_path = tmp_path / f"market_{name}.sqlite"
    populate_market_store(
        db_path,
        ("BTC/USDT", "XAU/USDT"),
        {"BTC/USDT": df_btc, "XAU/USDT": df_xau},
        active_start=ACTIVE_START,
        active_end=ACTIVE_END,
        now=ACTIVE_START,
        funding_points=funding_points,
    )
    return db_path


class _DirectionalSignalSource:
    """4x2 bilesen ve funding testleri icin kontrollu SignalFrame dondurur."""

    def __init__(
        self,
        inner,
        *,
        target_D: datetime,
        setup: str,
        side: str,
        entry: float,
        stop: float,
        target: float,
    ):
        self._inner = inner
        self._schedule = {
            target_D: (setup, side, entry, stop, target),
        }
        self.counters = inner.counters

    @classmethod
    def multi(cls, inner, schedule: dict[datetime, tuple[str, str, float, float, float]]) -> _DirectionalSignalSource:
        obj = cls.__new__(cls)
        obj._inner = inner
        obj._schedule = dict(schedule)
        obj.counters = inner.counters
        return obj

    def frame(self, pair: str, D: datetime, params, version_id: int) -> SignalFrame:
        if pair == "BTC/USDT" and D in self._schedule:
            setup, side, entry, stop, target = self._schedule[D]
            row = SignalRow(
                pair=pair,
                bar_open_ts=D - timedelta(hours=1),
                bar_close_ts=D,
                signal=True,
                setup=setup,
                side=side,
                skip_reason=None,
                planned_entry=entry,
                planned_stop=stop,
                planned_target=target,
                rr=2.5,
                stop_dist_atr=2.4,
                atr_tf=60.0,
                atr_4h=120.0,
                atr_ratio=1.0,
                regime="trend_up" if side == "long" else "trend_down",
                rh=None,
                rl=None,
                rh_touches=0,
                rl_touches=0,
                ema_value=entry - 50.0 if side == "long" else entry + 50.0,
                body_ratio=0.7,
                wick_ratio=0.3,
                edge_dist_atr=0.2,
                pullback_ema=50,
                reasons=f"lifecycle_component|{setup}|{side}",
                param_version_id=version_id,
                arm_id=setup,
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
                regime_last="trend_up" if pos.side == "long" else "trend_down",
                last_close=float(pos.entry_price),
                n_closed=0,
            )
        return ctx


# ================================================================== 0. A17: GERCEK STARTUP GATE DOGRULAMASI
def test_real_startup_gate_active_and_enforced_a17(tmp_path):
    """A17: REAL_STARTUP_GATE=True aktiftir ve eksik/bayat veride gercek _startup_gate motoru reddeder."""
    from trader_engine.engine import Engine

    real = Engine._startup_gate.__globals__.get("_REAL")
    assert REAL_STARTUP_GATE is True
    assert isinstance(real, dict) and real.get("on") is True, "conftest.py gercek startup gate'i etkinlestirmemis"

    # Bos (kuralsiz ve verisiz) MarketStore ile gercek _startup_gate'in EngineExit(7) firlattigini kanitla
    from trader_engine.marketdata.store import MarketStore

    empty_db = tmp_path / "empty_market.sqlite"
    MarketStore(empty_db, read_only=False).close()
    cfg = load_isolated_paper_config(tmp_path, market_db=empty_db)
    cfg = replace(cfg, startup_wait_s=0.0)
    init_fresh_neon_ledger(cfg)
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        with pytest.raises(EngineExit) as exc:
            eng.start()
        assert exc.value.code == EXIT_STARTUP_GATE
    finally:
        eng.shutdown("test_done")


# ================================================================== 1. A13-A: NORMAL SUREKLI YASAM DONGUSU
def test_neon_v1_normal_continuous_lifecycle_a13a(tmp_path):
    """A13-A + A14: Yapay bosluksuz surekli fiyatla gercek NeonV1Strateji yasam dongusu.

    Gercek strateji sinyali, risk kapilari, stop tabani, paper dolum ve gercek baslangic
    koruyucu stop yerlestirme asamalari gecer; mevcut uretim kodunda ilk sakin kapanis barinda
    A02 (eksik Neon cikis politikasi -> force_exit) nedeniyle gercek hatada basarisiz olur.
    Tum kapanan islemler ayri ayri ve toplam net PnL uzerinden cuzdanla mutabik dogrulanir;
    hedef TREND_BAR_BRK islemi ozgun (setup, side, bar_close_ts, decision_id) ile secilir.
    """
    df_btc, _ = _build_continuous_neon_1h_series(gap_drop=0.0)
    db_path = _write_store(tmp_path, name="a13a_continuous", df_btc=df_btc)

    # Gercek paper profili (exit_modes override YOK)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path)
    init_fresh_neon_ledger(cfg)
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng.start()

        seen_signals: list[SignalRow] = []
        stop_orders: list[tuple] = []
        orig_frame = eng.signals.frame
        orig_place_stop = eng.broker.place_stop

        def spy_frame(pair: str, D: datetime, params, version_id: int):
            fr = orig_frame(pair, D, params, version_id)
            if fr.status == "ok" and fr.last is not None and fr.last.signal and pair == "BTC/USDT":
                seen_signals.append(fr.last)
            return fr

        def spy_place_stop(req):
            res = orig_place_stop(req)
            stop_orders.append((req, res))
            return res

        eng.signals.frame = spy_frame
        eng.broker.place_stop = spy_place_stop

        # A21: Once ilk sakin kapanis barina (06:00 UTC) kadar kos; pozisyon acik kalmali (force_exit OLMAMALI)
        calm_check_ts = SIGNAL_CLOSE + timedelta(hours=1)
        eng.run_range(ACTIVE_START, calm_check_ts, active_only=True)
        calm_open = [p for p in eng.state.open_positions() if p.pair == "BTC/USDT"]
        assert len(calm_open) == 1 and calm_open[0].setup == "TREND_BAR_BRK", (
            f"A21: Ilk sakin kapanis barinda (06:00 UTC) TREND_BAR_BRK pozisyonu acik kalmaliydi: "
            f"open={calm_open}, closed={eng.ledger.list_closed_trades()}"
        )
        assert eng.ledger.list_closed_trades() == [], (
            f"A21: Sakin barda erken kapanis olmamaliydi: {eng.ledger.list_closed_trades()}"
        )
        _assert_healthy_reconcile(eng, calm_check_ts, expect_open_count=1)

        # Ardindan kosuyu ACTIVE_END'e tamamla
        eng.run_range(calm_check_ts, ACTIVE_END, active_only=True)

        counters = dict(eng.counters())
        decisions = [d for d in eng.ledger.list_decisions() if d.pair == "BTC/USDT"]
        closed_trades = sorted(
            [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"],
            key=lambda t: t.trade_id,
        )
        open_positions = sorted(
            [p for p in eng.state.open_positions() if p.pair == "BTC/USDT"],
            key=lambda p: p.trade_id,
        )

        # Asama 1-4: Gercek Neon sinyali uretildi ve ozgun TREND_BAR_BRK karari entered oldu
        neon_sigs = [s for s in seen_signals if s.setup in NEON_SETUPS]
        assert len(neon_sigs) >= 1, f"Gercek Neon sinyali uretilmedi: counters={counters}"

        # A14 / A21: Ilk islemi kosulsuz secmek yerine ozgun (setup, side, bar_close_ts, decision_id) ile sec
        _, tr = _select_trade_by_decision(
            decisions,
            closed_trades,
            setup="TREND_BAR_BRK",
            side="long",
            decision_ts=SIGNAL_CLOSE,
        )

        # Asama 5: Yapay bosluk ve dolum risk ihlali OLMAMALI
        assert counters.get("fill_risk_violation", 0) == 0, (
            f"Surekli fiyat serisinde fill_risk_violation olmamaliydi: counters={counters}"
        )

        # Asama 6 (A18): Hedef trade_id'nin baslangic koruyucu stopunu state.orders_for_trade uzerinden kesin esle
        first_stop_req, first_stop_res = _match_initial_stop_for_trade(eng.state, tr.trade_id, stop_orders)
        assert first_stop_res.status == "accepted"
        _assert_valid_initial_stop(first_stop_req, side=tr.side, entry_price=tr.entry_price, qty=tr.qty)

        # A14 / A21: Ikinci acik pozisyonu gizlemeden kapanan + acik pozisyonlarla tam cuzdan mutabakati
        _assert_wallet_reconciliation(
            closed_trades,
            wallet_start=cfg.wallet_start,
            actual_wallet=eng.broker.account().wallet,
            taker_fee=cfg.cost.taker_fee,
            open_positions=open_positions,
        )

        # Asama 8-10 (A21): Sakin barda A02 (force_exit) OLMAMALI ve normal cikis YALNIZ 'target' olmali
        assert tr.exit_reason == "target", (
            f"Normal surekli senaryoda beklenen cikis yalniz 'target', gelen '{tr.exit_reason}' (trade={tr})"
        )

        # Asama 13 (A21): Saglikli mutabakat (ok=True, fatal=False, actions=(), findings=())
        _assert_healthy_reconcile(eng, ACTIVE_END, expect_open_count=len(open_positions))
    finally:
        eng.shutdown("test_done")


# ================================================================== 2. A13-B: KONTROLLU BOSLUK VE ACIL CIKIS
def test_neon_v1_controlled_gap_emergency_exit_a13b(tmp_path, caplog):
    """A13-B: Kontrollu ~%4 ters boslukta fill_risk_violation (stop_wrong_side) acil cikis yolu."""
    df_btc, _ = _build_continuous_neon_1h_series(gap_drop=450.0)
    db_path = _write_store(tmp_path, name="a13b_gap", df_btc=df_btc)

    cfg = load_isolated_paper_config(tmp_path, market_db=db_path)
    init_fresh_neon_ledger(cfg)
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng.start()

        stop_orders: list[tuple] = []
        exit_intents: list[tuple] = []
        orig_place_stop = eng.broker.place_stop
        orig_submit_exit = eng.orders.submit_exit

        def spy_place_stop(req):
            res = orig_place_stop(req)
            stop_orders.append((req, res))
            return res

        def spy_submit_exit(pos, reason, now):
            exit_intents.append((pos.trade_id, pos.setup, reason, now))
            return orig_submit_exit(pos, reason, now)

        eng.broker.place_stop = spy_place_stop
        eng.orders.submit_exit = spy_submit_exit

        with caplog.at_level(logging.WARNING):
            eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        counters = dict(eng.counters())
        closed_trades = sorted(
            [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"],
            key=lambda t: t.trade_id,
        )
        assert len(closed_trades) == 1, f"Tam 1 acil cikis islemi bekleniyordu: {closed_trades}"
        tr = closed_trades[0]

        # 1. fill_risk_violation ve stop_wrong_side dogrulamasi
        assert counters.get("fill_risk_violation", 0) == 1
        assert tr.side == "long" and float(tr.entry_price) <= float(tr.planned_stop), (
            f"Ters bosluk stop_wrong_side kosulunu saglamali: entry={tr.entry_price}, planned_stop={tr.planned_stop}"
        )
        assert any("stop_wrong_side" in rec.getMessage() for rec in caplog.records), (
            "Loglarda 'stop_wrong_side' acil cikis nedeni gorulmedi"
        )

        # 2. Paper modunda koruyucu stop yerlestirilmez, dogrudan 'other' acil cikis niyeti gonderilir
        assert len(stop_orders) == 0, f"Paper acil cikista stop emri beklenmiyordu: {stop_orders}"
        assert len(exit_intents) == 1 and exit_intents[0][2] == "other", (
            f"Acil cikis niyeti ('other') bekleniyordu: {exit_intents}"
        )

        # 3. Gercek paper dolumu: acilis -> kapanis 1 dk (1 dk korumasiz sure)
        assert tr.exit_reason == "other"
        duration_min = (tr.exit_ts - tr.entry_ts).total_seconds() / 60.0
        assert duration_min == 1.0, f"Acil cikis suresi 1 dk bekleniyordu, gelen: {duration_min} dk"

        # 4. Bagimsiz Net PnL ve cuzdan dogrulamasi
        _assert_independent_financials(
            tr,
            wallet_start=cfg.wallet_start,
            actual_wallet=eng.broker.account().wallet,
            taker_fee=cfg.cost.taker_fee,
            funding_events=[],
        )

        # 5. Sifir acik emir ve saglikli mutabakat
        assert eng.broker.open_orders() == []
        _assert_healthy_reconcile(eng, ACTIVE_END, expect_open_count=0)
    finally:
        eng.shutdown("test_done")


# ================================================================== 3. 4 SETUP x 2 YON = 8 KONTROLLU BILESEN TESTI
@pytest.mark.parametrize("setup", NEON_SETUPS)
@pytest.mark.parametrize("side", ("long", "short"))
def test_neon_setup_side_controlled_lifecycle(tmp_path, setup: str, side: str):
    """4 Neon setup x 2 yon (8 kombinasyon): gecerli acilis, gercek koruyucu stop, sakin barda force_exit yok, hedef cikis.

    register_exit hilesi kullanilmaz. Mevcut uretim kodunda A02 nedeniyle sakin barda force_exit'te basarisiz olur.
    """
    df_btc, sig_close = _build_directional_component_1h_series(side=side, target_hour_offset=3)
    db_path = _write_store(tmp_path, name=f"comp_{setup}_{side}", df_btc=df_btc)

    # Breakeven/partial etkisini izole etmek icin exit_modes={} (Neon exit kaydi YOK)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override={})
    init_fresh_neon_ledger(cfg)
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng.start()
        sgn = 1.0 if side == "long" else -1.0
        eng.signals = _DirectionalSignalSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            setup=setup,
            side=side,
            entry=sig_close,
            stop=sig_close - sgn * 180.0,
            target=sig_close + sgn * 420.0,
        )

        stop_orders: list[tuple] = []
        orig_place_stop = eng.broker.place_stop

        def spy_place_stop(req):
            res = orig_place_stop(req)
            stop_orders.append((req, res))
            return res

        eng.broker.place_stop = spy_place_stop
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        counters = dict(eng.counters())
        decisions = eng.ledger.list_decisions(setup=setup)
        closed_trades = sorted(
            [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"],
            key=lambda t: t.trade_id,
        )

        # 1. Gecerli acilis ve sifir risk ihlali
        assert len(decisions) == 1 and decisions[0].final_action == "entered", (
            f"{setup}/{side} gecerli acilis yapamadi: decisions={decisions}, counters={counters}"
        )
        assert counters.get("fill_risk_violation", 0) == 0
        assert len(closed_trades) == 1
        tr = closed_trades[0]
        assert tr.setup == setup and tr.side == side

        # 2. Gercek baslangic koruyucu stop (dogru yon, miktar, tick yuvarlama)
        stop_req, stop_res = _match_initial_stop_for_trade(eng.state, tr.trade_id, stop_orders)
        assert stop_res.status == "accepted"
        _assert_valid_initial_stop(stop_req, side=side, entry_price=tr.entry_price, qty=tr.qty)

        # 3. Sakin barda force_exit OLMAMALI (mevcut kodda A02 burada yakalanir)
        assert tr.exit_reason != "force_exit", (
            f"A02 tespit edildi: {setup}/{side} gecerli acilis ve gercek koruyucu stop "
            f"(trigger={stop_req.trigger_price}) sonrasinda sakin barda force_exit ile kapatildi."
        )

        # 4. Beklenen hedef cikisina ulasilmasi + bagimsiz PnL + mutabakat
        assert tr.exit_reason == "target", (
            f"{setup}/{side} icin beklenen cikis 'target', gelen '{tr.exit_reason}'"
        )
        _assert_independent_financials(
            tr,
            wallet_start=cfg.wallet_start,
            actual_wallet=eng.broker.account().wallet,
            taker_fee=cfg.cost.taker_fee,
            funding_events=[],
        )
        _assert_healthy_reconcile(eng, ACTIVE_END, expect_open_count=0)
    finally:
        eng.shutdown("test_done")


# ================================================================== 4. BAGIMSIZ FUNDING VE FINANSAL DOGRULAMA
@pytest.mark.parametrize("side", ("long", "short"))
def test_independent_funding_and_financial_verification(tmp_path, side: str):
    """R1 (exit_modes={}) ile long ve short icin bagimsiz funding (+odeme / -tahsilat) ve net PnL dogrulamasi.

    ledger.funding_paid beklenen deger olarak KULLANILMAZ; beklenen funding
    (side, open_qty, funding_mark_price, funding_rate) girdilerinden bagimsiz hesaplanir.
    """
    # Hedef 08:00 barinda (offset=4) vurulur; 08:00 UTC funding noktasi pozisyon acikken tahakkuk eder
    df_btc, sig_close = _build_directional_component_1h_series(side=side, target_hour_offset=4)
    funding_ts = datetime(2026, 3, 11, 8, 0, tzinfo=timezone.utc)
    funding_rate = 0.0005  # Pozitif oran: long oder (+), short tahsil eder (-)
    funding_mark = round(sig_close + (10.0 if side == "long" else -10.0), 2)
    fpoints = [FundingPoint(pair="BTC/USDT", ts=funding_ts, rate=funding_rate, mark=funding_mark)]

    db_path = _write_store(tmp_path, name=f"funding_{side}", df_btc=df_btc, funding_points=fpoints)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override={})
    init_fresh_neon_ledger(cfg)
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng.start()
        sgn = 1.0 if side == "long" else -1.0
        eng.signals = _DirectionalSignalSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            setup="TREND_BAR_BRK",
            side=side,
            entry=sig_close,
            stop=sig_close - sgn * 180.0,
            target=sig_close + sgn * 420.0,
        )
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        closed_trades = sorted(
            [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"],
            key=lambda t: t.trade_id,
        )
        assert len(closed_trades) == 1
        tr = closed_trades[0]
        assert tr.exit_reason == "target"

        fin = _assert_independent_financials(
            tr,
            wallet_start=cfg.wallet_start,
            actual_wallet=eng.broker.account().wallet,
            taker_fee=cfg.cost.taker_fee,
            funding_events=[(funding_mark, funding_rate)],
        )
        # Isaret dogrulamasi: pozitif funding oraninda long oder (>0), short tahsil eder (<0)
        if side == "long":
            assert fin["funding_paid"] > 0.0
        else:
            assert fin["funding_paid"] < 0.0

        _assert_healthy_reconcile(eng, ACTIVE_END, expect_open_count=0)
    finally:
        eng.shutdown("test_done")


# ================================================================== 5. A14: COKLU ISLEM BAGIMSIZ FINANSAL REGRESYON TESTI
def test_multi_trade_independent_wallet_reconciliation_a14(tmp_path):
    """A14: Ayni kosuda birden fazla islem acilip kapandiginda her islem ayri ve toplam net PnL cuzdanla dogrulanir.

    1. Islem (05:00 -> 06:xx): R1 long, hedefte kapanir (kar).
    2. Islem (08:00 -> 09:xx): R1 short, stopta kapanir (zarar).
    Yalnizca ilk islemin net PnL'ini cuzdanla karsilastirmanin yanlis olacagi da acikca dogrulanir.
    """
    df_btc = make_1h_series(ACTIVE_END, 1320, base_price=10000.0, drift_per_bar=0.4, bar_range=60.0)
    p0 = float(df_btc.loc[SIGNAL_OPEN, "close"])

    # 05:00 sakin, 06:00 long hedef (+450), 07:00 yukarida sakin (2. sinyal bar), 08:00 short acilis + stop (+220 yukari), 09:00 surekli
    p1 = p0 + 450.0
    p2 = p1 + 10.0
    bars = [
        (p0, p0 + 25.0, p0 - 25.0, p0 + 15.0),           # 05:00
        (p0 + 15.0, p1 + 40.0, p0 + 5.0, p1),            # 06:00 -> long target vurulur
        (p1, p2 + 20.0, p1 - 15.0, p2),                  # 07:00 -> 2. sinyal bari (D=08:00)
        (p2, p2 + 260.0, p2 - 20.0, p2 + 220.0),         # 08:00 -> short acilir ve stop (+180) vurulur
        (p2 + 220.0, p2 + 240.0, p2 + 200.0, p2 + 215.0),  # 09:00
    ]
    for h_offset, (o, h, l, c) in enumerate(bars, start=1):
        df_btc.loc[SIGNAL_OPEN + timedelta(hours=h_offset), ["open", "high", "low", "close"]] = [o, h, l, c]

    db_path = _write_store(tmp_path, name="multi_trade_a14", df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override={})
    init_fresh_neon_ledger(cfg)
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng.start()
        d1 = SIGNAL_CLOSE                                # 05:00 UTC
        d2 = SIGNAL_CLOSE + timedelta(hours=3)           # 08:00 UTC
        eng.signals = _DirectionalSignalSource.multi(
            eng.signals,
            {
                d1: ("TREND_BAR_BRK", "long", p0, p0 - 180.0, p0 + 400.0),
                d2: ("DARVAS_BRK", "short", p2, p2 + 180.0, p2 - 420.0),
            },
        )
        eng.run_range(ACTIVE_START, ACTIVE_END, active_only=True)

        decisions = [d for d in eng.ledger.list_decisions() if d.pair == "BTC/USDT"]
        closed_trades = sorted(
            [t for t in eng.ledger.list_closed_trades() if t.pair == "BTC/USDT"],
            key=lambda t: t.trade_id,
        )
        assert len(closed_trades) == 2, f"Tam 2 kapanan islem bekleniyordu: {closed_trades}"

        _, tr1 = _select_trade_by_decision(decisions, closed_trades, setup="TREND_BAR_BRK", side="long", decision_ts=d1)
        _, tr2 = _select_trade_by_decision(decisions, closed_trades, setup="DARVAS_BRK", side="short", decision_ts=d2)
        assert tr1.exit_reason == "target"
        assert tr2.exit_reason == "stop"

        actual_wallet = eng.broker.account().wallet
        rec = _assert_wallet_reconciliation(
            closed_trades,
            wallet_start=cfg.wallet_start,
            actual_wallet=actual_wallet,
            taker_fee=cfg.cost.taker_fee,
        )
        # Yalnizca ilk islemle cuzdan karsilastirmasi tutmaz (2. islemin net PnL'i sifir degil)
        assert abs((cfg.wallet_start + float(tr1.realized_pnl)) - actual_wallet) > 1.0
        assert abs(float(rec["total_net_pnl"]) - (float(tr1.realized_pnl) + float(tr2.realized_pnl))) <= PNL_TOL

        _assert_healthy_reconcile(eng, ACTIVE_END, expect_open_count=0)
    finally:
        eng.shutdown("test_done")


# ================================================================== A18 NEGATIF KONTROL
def test_a18_initial_stop_matcher_rejects_other_trade_stop_order():
    """A18 negatif kontrol: Baska bir isleme ait stop emri hedef trade_id icin ASLA kabul edilmemeli."""
    from types import SimpleNamespace

    class _FakeState:
        def orders_for_trade(self, trade_id: int):
            if trade_id == 1:
                return [SimpleNamespace(role="stop", seq=0, created_ts=ACTIVE_START, client_id="trLs-trade1-stop0")]
            return []

    other_trade_stops = [
        (SimpleNamespace(client_id="trLs-trade2-stop0"), SimpleNamespace(status="accepted")),
    ]
    with pytest.raises(AssertionError, match="A18"):
        _match_initial_stop_for_trade(_FakeState(), 1, other_trade_stops)
