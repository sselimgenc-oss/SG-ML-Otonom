"""FAZ 1 / GOREV 004B-2A-R3 — A29, A30, A31 ve A25-ek regresyon testleri.

Kapsam:
- A29: Iki None sorgusu sonrasi skipped(not_found)/failed isaretlenmis kismi emrin gecikmeli
  gercek BrokerEvent(kind='fill') ile _handle_events uzerinden gelmesi: pozisyon acik kalir,
  kalan miktar ve koruyucu stop/hedef guncellenir, yanlis tam kapanis olusmaz; cift teslim,
  restart sonrasi gec fill, long/short, partial sonrasi target/stop kapanisi ve finansal
  muhasebe, yanlis/eski CID, eski trade -> yeni pozisyon yalitimi ve gercek tam kapanis korunur.
- A30: Restart sonrasi ayni stratejik D adiminda mukerrer partial_nf sayimi engellenir
  (State KV ile kalici tekrar korumasi); farkli D sayilir, yeni CID eski sayaci devralmaz,
  gercek yeni dolum/new/exception ve closing=True kapanis oncesi kurtarma korunur.
- A31: Blok sonrasinda veya onceden kapali giris kapisinda gelen non-finite (NaN/+inf/-inf)
  planned_target degerleri ortak _record_skip yolunda nullable sozlesmeye gore temizlenir;
  karar satiri kaybolmaz, ledger_errors=0 kalir, sonlu gecerli fiyatlar degistirilmez.
- A25-ek: default_exit_policies @property icinde AttributeError firlatildiginda getattr(..., None)
  maskelemesi olusmaz, global legacy fallback'e dusulmez, ExitPolicyError('policy_provider_error')
  orijinal __cause__ ile uretilir, KeyboardInterrupt/SystemExit yutulmaz ve basarili property
  gereksiz yere iki kez okunmaz.
"""
from __future__ import annotations

import logging
import math
import sys
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from trader_engine import engine as engine_mod
from trader_engine import position_manager as PM
from trader_engine.clock import SimClock
from trader_engine.engine import Engine, build_engine
from trader_engine.exit_policies import ExitPolicyError, ExitPolicyResolver, ExitPolicySpec
from trader_engine.strategies.base import StrategyInfo
from trader_engine.strategies.bos import BosStrateji
from trader_engine.strategies.neon_v1 import SETUPS as NEON_SETUPS, NeonV1Strateji
from trader_engine.state import OrderRow
from trader_engine.types import BrokerEvent, BrokerOrder, Fill, Position

REAL_STARTUP_GATE = True

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from neon_test_support import (  # noqa: E402
    init_fresh_neon_ledger,
    load_isolated_paper_config,
)
from test_neon_position_lifecycle import (  # noqa: E402
    ACTIVE_END,
    ACTIVE_START,
    PNL_TOL,
    QTY_TOL,
    SIGNAL_CLOSE,
    _DirectionalSignalSource,
    _write_store,
)
from test_neon_exit_policy_r1_regressions import (  # noqa: E402
    _MultiTfNeonStrategy,
    _build_a24_1h_series,
    _flat_series_offsets,
    _make_engine,
)
from test_neon_exit_policy_r2_regressions import (  # noqa: E402
    _MultiPairCandidateSource,
    _OfflineFakeLiveBroker,
    _build_a28_pending_engine,
    _filled_partial_bo,
    _new_partial_bo,
    _setup_two_pair_engine,
    _spy_market_orders,
)


def _build_a29_engine(
    tmp_path: Path,
    monkeypatch,
    name: str,
    *,
    side: str = "long",
    init_qty: float = 0.09,
    partial_qty: float = 0.04,
    order_status: str = "accepted",
    order_detail: str = "partial_unverified",
    query_script: list | None = None,
):
    """Gercek multi-TF (15m/1h, target_mode=resting) Engine kurar, bilinen qty ile 1 acik
    pozisyon (long/short) + pending kismi emir + aktif stop ve resting target hazirlar,
    cevrimdisi sahte canli broker baglar."""
    df_btc, p0 = _build_a24_1h_series()
    db_path = _write_store(tmp_path, name=name, df_btc=df_btc)
    modes_cfg = {"default": {"breakeven": {"trigger_r": 1.0, "offset_bps": 15.0}, "partial": {"trigger_r": 1.5, "frac": 0.5}}}
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override=modes_cfg)
    cfg = replace(cfg, target_mode="resting")
    init_fresh_neon_ledger(cfg)

    mid_ts = SIGNAL_CLOSE + timedelta(hours=1)  # 06:00 UTC
    entry_px = round(p0, 2)
    stop_px = round(entry_px - 180.0, 2) if side == "long" else round(entry_px + 180.0, 2)
    target_px = round(entry_px + 540.0, 2) if side == "long" else round(entry_px - 540.0, 2)
    exit_order_side = "sell" if side == "long" else "buy"

    monkeypatch.setattr(engine_mod, "get_strategy", lambda *a, **kw: _MultiTfNeonStrategy(version="1.0"))
    eng1 = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng1.start()
        eng1.signals = _DirectionalSignalSource(
            eng1.signals,
            target_D=SIGNAL_CLOSE,
            setup="TREND_BAR_BRK",
            side=side,
            entry=entry_px,
            stop=stop_px,
            target=target_px,
        )
        eng1.run_range(ACTIVE_START, mid_ts, active_only=True)
        pos = eng1.state.open_positions()[0]
        tid = int(pos.trade_id)
        cid = f"trLx-partial-{tid}"
        with eng1.state.tx():
            eng1.state.update_position(tid, qty=init_qty)
            eng1.state.kv_set(f"partial:{tid}", {"state": "pending", "cid": cid, "qty": partial_qty})
            eng1.state.insert_order(OrderRow(
                client_id=cid, pair="BTC/USDT", role="exit", order_side=exit_order_side,
                qty=partial_qty, trigger_price=None, reduce_only=True, status=order_status,
                signal_bar_close_ts=SIGNAL_CLOSE, seq=1, attempts=1, trade_id=tid,
                broker_order_id=None, detail=order_detail, created_ts=mid_ts, updated_ts=mid_ts,
            ))
        orig_stop_cid = pos.stop_client_id
        tk = eng1.state.kv_get(f"target:{tid}")
        orig_target_cid = tk.get("cid") if isinstance(tk, dict) else None
    finally:
        eng1.shutdown("a29_prep")
        eng1.state.close()
        eng1.ledger.close()

    eng2 = build_engine(cfg, clock=SimClock(mid_ts))
    eng2.start()
    fake = _OfflineFakeLiveBroker(eng2.broker, list(query_script or []))
    eng2.broker = fake
    eng2.orders.broker = fake
    assert eng2.is_paper is False
    return {
        "eng": eng2,
        "cfg": cfg,
        "fake": fake,
        "tid": tid,
        "cid": cid,
        "init_qty": init_qty,
        "partial_qty": partial_qty,
        "entry_px": entry_px,
        "stop_px": stop_px,
        "target_px": target_px,
        "exit_order_side": exit_order_side,
        "mid_ts": mid_ts,
        "orig_stop_cid": orig_stop_cid,
        "orig_target_cid": orig_target_cid,
    }


def _partial_fill_event(
    cid: str,
    ts: datetime,
    *,
    pair: str = "BTC/USDT",
    order_side: str = "sell",
    qty: float = 0.04,
    price: float = 10860.0,
    fee: float = 0.2172,
    reason: str = "market",
    role: str = "exit",
    detail: str | None = None,
) -> BrokerEvent:
    fill = Fill(
        client_id=cid,
        pair=pair,
        role=role,
        order_side=order_side,
        qty=qty,
        price=price,
        fee=fee,
        ts=ts,
        reason=reason,
    )
    return BrokerEvent(kind="fill", pair=pair, ts=ts, client_id=cid, fill=fill, detail=detail)


# ================================================================== 1. A29: GEC GELEN KISMI DOLUM
@pytest.mark.parametrize("side", ["long", "short"])
def test_a29_two_nones_then_late_partial_fill_via_handle_events_keeps_position_open(tmp_path, monkeypatch, side):
    """A29 ana senaryo (long ve short): 06:15 ve 06:30 None -> skipped(not_found)/failed,
    ardindan ayni CID ile gecikmeli BrokerEvent(kind='fill') gercek _handle_events uzerinden
    islenir; pozisyon acik kalir, kalan qty=0.05, kalan stop/target=0.05, yanlis tam kapanis yok."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, f"a29_late_{side}", side=side, query_script=[None, None])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        d1 = mid_ts + timedelta(minutes=15)  # 06:15
        d2 = mid_ts + timedelta(minutes=30)  # 06:30
        t_late = mid_ts + timedelta(minutes=35)

        eng._exits(d1, {})
        eng._exits(d2, {})
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "skipped"
        assert eng.state.kv_get(f"partial:{tid}")["why"] == "not_found"
        assert eng.state.get_order(cid).status == "failed"

        px_partial = ctx["entry_px"] + 240.0 if side == "long" else ctx["entry_px"] - 240.0
        ev = _partial_fill_event(
            cid, t_late, order_side=ctx["exit_order_side"], qty=0.04, price=px_partial, fee=0.2172
        )
        eng._handle_events([ev], None, t_late)

        pos = eng.state.get_position(tid)
        assert pos is not None and pos.status == "open"
        assert pos.qty == pytest.approx(0.05, abs=QTY_TOL)
        assert eng.state.open_positions() and len(eng.state.open_positions()) == 1
        assert eng.ledger.list_closed_trades() == []
        assert eng.counters().get("trades_closed", 0) == 0
        assert eng.counters()["partial_fills"] == 1
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "done"
        assert eng.state.get_order(cid).status == "filled"

        # Kalan stop ve hedef 0.05 olarak yeniden boyutlandi; eski stop/target iptal edildi
        assert fake.stop_orders and fake.stop_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
        assert fake.target_orders and fake.target_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
        assert ("BTC/USDT", ctx["orig_stop_cid"]) in fake.cancel_calls
        assert ("BTC/USDT", ctx["orig_target_cid"]) in fake.cancel_calls
        # Yeni stop ve yeni hedef iptal edilmemis olmali
        new_stop_cid = fake.stop_orders[-1].client_id
        new_target_cid = fake.target_orders[-1].client_id
        assert ("BTC/USDT", new_stop_cid) not in fake.cancel_calls
        assert ("BTC/USDT", new_target_cid) not in fake.cancel_calls

        # Ayni gec fill ikinci kez teslim edilirse idempotent yok sayilir
        eng._handle_events([ev], None, t_late + timedelta(seconds=5))
        assert eng.state.get_position(tid).status == "open"
        assert eng.state.get_position(tid).qty == pytest.approx(0.05, abs=QTY_TOL)
        assert eng.counters()["partial_fills"] == 1
        assert eng.counters()["duplicate_fill_ignored"] == 1
        assert eng.ledger.list_closed_trades() == []
    finally:
        eng.shutdown("test_done")


def test_a29_normal_none_then_filled_preserved(tmp_path, monkeypatch):
    """A29: Normal 06:15 None -> 06:30 filled recovery davranisi eksiksiz korunur."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a29_norm_none_filled", query_script=[None])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        d1 = mid_ts + timedelta(minutes=15)
        d2 = mid_ts + timedelta(minutes=30)
        fake._script.append(_filled_partial_bo(cid, d2, qty=0.04, price=10860.0))

        eng._exits(d1, {})
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "pending"

        eng._exits(d2, {})
        pos = eng.state.get_position(tid)
        assert pos.status == "open" and pos.qty == pytest.approx(0.05, abs=QTY_TOL)
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "done"
        assert fake.stop_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
        assert fake.target_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
    finally:
        eng.shutdown("test_done")


def test_a29_late_partial_fill_after_real_restart(tmp_path, monkeypatch):
    """A29: Iki None -> skipped(not_found) sonrasi gercek build_engine restart yapilir;
    restart sonrasi gelen gecikmeli partial fill yine guvenle kismi dolum olarak islenir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a29_restart_late", query_script=[None, None])
    eng, cfg, tid, cid, mid_ts = ctx["eng"], ctx["cfg"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    d1 = mid_ts + timedelta(minutes=15)
    d2 = mid_ts + timedelta(minutes=30)
    try:
        eng._exits(d1, {})
        eng._exits(d2, {})
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "skipped"
    finally:
        eng.shutdown("a29_before_restart")
        eng.state.close()
        eng.ledger.close()

    t_late = mid_ts + timedelta(minutes=40)
    eng2 = build_engine(cfg, clock=SimClock(t_late))
    try:
        eng2.start()
        fake2 = _OfflineFakeLiveBroker(eng2.broker, [])
        eng2.broker = fake2
        eng2.orders.broker = fake2

        ev = _partial_fill_event(cid, t_late, order_side="sell", qty=0.04, price=10860.0, fee=0.2172)
        eng2._handle_events([ev], None, t_late)

        pos = eng2.state.get_position(tid)
        assert pos is not None and pos.status == "open"
        assert pos.qty == pytest.approx(0.05, abs=QTY_TOL)
        assert eng2.state.kv_get(f"partial:{tid}")["state"] == "done"
        assert eng2.ledger.list_closed_trades() == []
        assert fake2.stop_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
        assert fake2.target_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
    finally:
        eng2.shutdown("test_done")


@pytest.mark.parametrize("close_kind", ["target", "stop"])
def test_a29_late_partial_then_final_target_or_stop_close_financial_accounting(tmp_path, monkeypatch, close_kind):
    """A29: Gec gelen kismi dolum sonrasinda kalan 0.05 miktar target veya stop ile kapandiginda
    tek cikis satiri, karma fiyat, ucret toplami ve net PnL bagimsiz matematiksel hesapla birebir eslesir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, f"a29_fin_{close_kind}", query_script=[None, None])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        d1 = mid_ts + timedelta(minutes=15)
        d2 = mid_ts + timedelta(minutes=30)
        t_late = mid_ts + timedelta(minutes=35)
        t_close = mid_ts + timedelta(minutes=50)

        eng._exits(d1, {})
        eng._exits(d2, {})

        p_part = 10860.0
        fee_part = 0.2172
        eng._handle_events(
            [_partial_fill_event(cid, t_late, order_side="sell", qty=0.04, price=p_part, fee=fee_part)],
            None,
            t_late,
        )
        pos_mid = eng.state.get_position(tid)
        assert pos_mid.status == "open" and pos_mid.qty == pytest.approx(0.05, abs=QTY_TOL)

        if close_kind == "target":
            close_cid = fake.target_orders[-1].client_id
            p_final = ctx["target_px"]
            reason = "target"
        else:
            close_cid = fake.stop_orders[-1].client_id
            p_final = ctx["stop_px"]
            reason = "stop"
        fee_final = 0.25

        eng._handle_events(
            [_partial_fill_event(
                close_cid, t_close, order_side="sell", qty=0.05, price=p_final, fee=fee_final,
                reason=reason, role=reason,
            )],
            None,
            t_close,
        )
        eng._post_commit()

        assert eng.state.open_positions() == []
        pos_closed = eng.state.get_position(tid)
        assert pos_closed.status == "closed"
        closed = [t for t in eng.ledger.list_closed_trades() if t.trade_id == tid]
        assert len(closed) == 1
        tr = closed[0]

        expected_blend = (0.04 * p_part + 0.05 * p_final) / 0.09
        expected_gross = (expected_blend - pos_mid.entry_price) * 0.09
        expected_fee_exit = fee_part + fee_final
        expected_net = expected_gross - pos_mid.fee_entry - expected_fee_exit - pos_mid.funding_paid

        assert tr.exit_reason == reason
        assert tr.exit_price == pytest.approx(expected_blend, abs=1e-6)
        assert tr.fee_exit == pytest.approx(expected_fee_exit, abs=1e-6)
        assert tr.gross_pnl == pytest.approx(expected_gross, abs=PNL_TOL)
        assert tr.realized_pnl == pytest.approx(expected_net, abs=PNL_TOL)
    finally:
        eng.shutdown("test_done")


def test_a29_wrong_or_mismatched_cid_does_not_force_false_full_close(tmp_path, monkeypatch, caplog):
    """A29: Taninmayan kismi CID, ters yonlu dolum veya asiri miktarli kismi dolum yanlis tam
    kapanis olusturmaz; pozisyon acik ve koruyucu emirler saglam kalir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a29_wrong_cid", query_script=[None, None])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        d1 = mid_ts + timedelta(minutes=15)
        d2 = mid_ts + timedelta(minutes=30)
        t_ev = mid_ts + timedelta(minutes=35)
        eng._exits(d1, {})
        eng._exits(d2, {})

        caplog.set_level(logging.CRITICAL, logger="engine")
        # 1) Taninmayan/yanlis CID ile kismi miktarli dolum
        ev_unknown = _partial_fill_event("trLx-wrong-cid-999", t_ev, order_side="sell", qty=0.04, price=10860.0)
        # 2) Ayni CID ama yanlis yon (long pozisyon icin 'buy')
        ev_wrong_side = _partial_fill_event(cid, t_ev, order_side="buy", qty=0.04, price=10860.0)
        # 3) Ayni CID ama pozisyon miktarini asan miktar
        ev_over_qty = _partial_fill_event(cid, t_ev, order_side="sell", qty=0.15, price=10860.0)

        eng._handle_events([ev_unknown, ev_wrong_side, ev_over_qty], None, t_ev)

        pos = eng.state.get_position(tid)
        assert pos is not None and pos.status == "open"
        assert pos.qty == pytest.approx(0.09, abs=QTY_TOL)
        assert eng.ledger.list_closed_trades() == []
        assert fake.cancel_calls == []
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)
    finally:
        eng.shutdown("test_done")


def test_a29_old_trade_late_fill_does_not_affect_new_position_on_same_pair(tmp_path, monkeypatch, caplog):
    """A29: Eski trade_id'ye ait gecikmeli kismi emir dolumu ayni paritedeki yeni acik pozisyona
    ASLA uygulanmaz ve yeni pozisyonu kapatmaz."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a29_old_trade_new_pos", query_script=[])
    eng, fake, tid_new, _, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        # Eski kapatilmis trade_id=999 icin orders kaydi yerlestir
        old_cid = "trLx-partial-old-999"
        with eng.state.tx():
            eng.state.insert_order(OrderRow(
                client_id=old_cid, pair="BTC/USDT", role="exit", order_side="sell",
                qty=0.04, trigger_price=None, reduce_only=True, status="failed",
                signal_bar_close_ts=SIGNAL_CLOSE - timedelta(hours=5), seq=1, attempts=1, trade_id=999,
                broker_order_id=None, detail="gone_on_query", created_ts=mid_ts - timedelta(hours=5),
                updated_ts=mid_ts - timedelta(hours=4),
            ))

        caplog.set_level(logging.CRITICAL, logger="engine")
        t_ev = mid_ts + timedelta(minutes=20)
        ev_old = _partial_fill_event(old_cid, t_ev, order_side="sell", qty=0.04, price=10860.0)
        eng._handle_events([ev_old], None, t_ev)

        pos_new = eng.state.get_position(tid_new)
        assert pos_new is not None and pos_new.status == "open"
        assert pos_new.qty == pytest.approx(0.09, abs=QTY_TOL)
        assert eng.ledger.list_closed_trades() == []
        assert fake.cancel_calls == []
        assert eng.counters().get("stale_exit_fill_ignored", 0) >= 1
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)
    finally:
        eng.shutdown("test_done")


def test_a29_real_full_close_and_foreign_close_behavior_preserved(tmp_path, monkeypatch):
    """A29: Gercek tam kapanis (stop ve foreign_close) davranisi aynen korunur."""
    # 1) Stop tam kapanis
    ctx1 = _build_a29_engine(tmp_path / "c1", monkeypatch, "a29_full_stop", query_script=[])
    eng1, fake1, tid1, _, mid_ts = ctx1["eng"], ctx1["fake"], ctx1["tid"], ctx1["cid"], ctx1["mid_ts"]
    try:
        t_close = mid_ts + timedelta(minutes=20)
        ev_stop = _partial_fill_event(
            ctx1["orig_stop_cid"], t_close, order_side="sell", qty=0.09,
            price=ctx1["stop_px"], fee=0.30, reason="stop", role="stop",
        )
        eng1._handle_events([ev_stop], None, t_close)
        eng1._post_commit()
        assert eng1.state.get_position(tid1).status == "closed"
        assert len(eng1.ledger.list_closed_trades()) == 1
        assert eng1.ledger.list_closed_trades()[0].exit_reason == "stop"
    finally:
        eng1.shutdown("test_done")

    # 2) foreign_close tam kapanis
    ctx2 = _build_a29_engine(tmp_path / "c2", monkeypatch, "a29_foreign_close", query_script=[])
    eng2, _, tid2, _, mid_ts2 = ctx2["eng"], ctx2["fake"], ctx2["tid"], ctx2["cid"], ctx2["mid_ts"]
    try:
        t_close2 = mid_ts2 + timedelta(minutes=20)
        ev_fc = _partial_fill_event(
            "web_manual", t_close2, order_side="sell", qty=0.09,
            price=ctx2["entry_px"] + 50.0, fee=0.30, reason="market", role="exit",
            detail="foreign_close",
        )
        eng2._handle_events([ev_fc], None, t_close2)
        eng2._post_commit()
        assert eng2.state.get_position(tid2).status == "closed"
        assert len(eng2.ledger.list_closed_trades()) == 1
        assert eng2.ledger.list_closed_trades()[0].exit_reason == "manual"
    finally:
        eng2.shutdown("test_done")


# ================================================================== 2. A30: RESTART SONRASI AYNI D SAYIMI
def test_a30_same_D_after_real_restart_does_not_double_count_not_found(tmp_path, monkeypatch):
    """A30 ana senaryo: 06:15 None -> partial_nf=1, pending; State+Ledger kapatilip gercek
    build_engine restart yapilir; ayni 06:15 D tekrar cagrilinca partial_nf=1 ve pending korunur,
    ardindan farkli 06:30 D gelince partial_nf=2 ve skipped olur."""
    ctx = _build_a29_engine(
        tmp_path, monkeypatch, "a30_same_d_restart",
        order_status="accepted", order_detail="partial_unverified", query_script=[None],
    )
    eng1, cfg, tid, cid, mid_ts = ctx["eng"], ctx["cfg"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    d1 = mid_ts + timedelta(minutes=15)  # 06:15
    d2 = mid_ts + timedelta(minutes=30)  # 06:30

    try:
        eng1._exits(d1, {})
        eng1._exits(d1, {})  # ayni oturumda tekrar cagri
        assert eng1.state.kv_get(f"partial_nf:{tid}") == 1
        assert eng1.state.kv_get(f"partial:{tid}")["state"] == "pending"
    finally:
        eng1.shutdown("a30_restart_prep")
        eng1.state.close()
        eng1.ledger.close()

    # Gercek build_engine restart
    eng2 = build_engine(cfg, clock=SimClock(d1))
    try:
        eng2.start()
        fake2 = _OfflineFakeLiveBroker(eng2.broker, [None, None])
        eng2.broker = fake2
        eng2.orders.broker = fake2
        assert eng2.state.get_position(tid).status == "open"
        assert eng2.state.kv_get(f"partial:{tid}")["state"] == "pending"

        # Ayni 06:15 D tekrar tekrar cagrilir -> partial_nf 1'de kalmali, skipped olmamali
        eng2._exits(d1, {})
        eng2._exits(d1, {})
        assert eng2.state.kv_get(f"partial_nf:{tid}") == 1
        assert eng2.state.kv_get(f"partial:{tid}")["state"] == "pending"
        assert eng2.state.get_order(cid).status == "accepted"

        # Farkli 06:30 D -> bagimsiz 2. not_found -> partial_nf=2, skipped, order=failed
        eng2._exits(d2, {})
        assert eng2.state.kv_get(f"partial_nf:{tid}") == 2
        assert eng2.state.kv_get(f"partial:{tid}")["state"] == "skipped"
        assert eng2.state.get_order(cid).status == "failed"
    finally:
        eng2.shutdown("test_done")


def test_a30_restart_same_D_still_processes_real_new_fill_or_new_status_and_handles_exception(tmp_path, monkeypatch):
    """A30: 06:15 None sonrasi restart yapilip ayni 06:15 D'de broker (a) 'new' donerse pending kalir,
    (b) gecici exception atarsa partial_nf artmaz, (c) gercek 'filled' donerse dolum engellenmeden islenir."""
    # (a) None -> restart -> same D -> filled
    ctx1 = _build_a29_engine(tmp_path / "c1", monkeypatch, "a30_restart_filled", query_script=[None])
    eng1, cfg1, tid1, cid1, mid_ts1 = ctx1["eng"], ctx1["cfg"], ctx1["tid"], ctx1["cid"], ctx1["mid_ts"]
    d1 = mid_ts1 + timedelta(minutes=15)
    try:
        eng1._exits(d1, {})
        assert eng1.state.kv_get(f"partial_nf:{tid1}") == 1
    finally:
        eng1.shutdown("prep")
        eng1.state.close()
        eng1.ledger.close()

    eng1b = build_engine(cfg1, clock=SimClock(d1))
    try:
        eng1b.start()
        fake1b = _OfflineFakeLiveBroker(eng1b.broker, [_filled_partial_bo(cid1, d1, qty=0.04, price=10860.0)])
        eng1b.broker = fake1b
        eng1b.orders.broker = fake1b
        eng1b._exits(d1, {})
        assert eng1b.state.kv_get(f"partial:{tid1}")["state"] == "done"
        assert eng1b.state.get_position(tid1).qty == pytest.approx(0.05, abs=QTY_TOL)
    finally:
        eng1b.shutdown("test_done")

    # (b) None -> restart -> same D -> new, then next D -> query exception -> still pending
    ctx2 = _build_a29_engine(tmp_path / "c2", monkeypatch, "a30_restart_new_exc", query_script=[None])
    eng2, cfg2, tid2, cid2, mid_ts2 = ctx2["eng"], ctx2["cfg"], ctx2["tid"], ctx2["cid"], ctx2["mid_ts"]
    d2_1 = mid_ts2 + timedelta(minutes=15)
    d2_2 = mid_ts2 + timedelta(minutes=30)
    try:
        eng2._exits(d2_1, {})
        assert eng2.state.kv_get(f"partial_nf:{tid2}") == 1
    finally:
        eng2.shutdown("prep")
        eng2.state.close()
        eng2.ledger.close()

    eng2b = build_engine(cfg2, clock=SimClock(d2_1))
    try:
        eng2b.start()
        fake2b = _OfflineFakeLiveBroker(eng2b.broker, [_new_partial_bo(cid2, d2_1), RuntimeError("temp_err")])
        eng2b.broker = fake2b
        eng2b.orders.broker = fake2b
        eng2b._exits(d2_1, {})
        assert eng2b.state.kv_get(f"partial_nf:{tid2}") == 1
        assert eng2b.state.kv_get(f"partial:{tid2}")["state"] == "pending"

        eng2b._exits(d2_2, {})
        assert eng2b.counters()["partial_recover_query_failed"] == 1
        assert eng2b.state.kv_get(f"partial_nf:{tid2}") == 1
        assert eng2b.state.kv_get(f"partial:{tid2}")["state"] == "pending"
    finally:
        eng2b.shutdown("test_done")


def test_a30_new_cid_does_not_inherit_old_cid_counter_and_closing_true_preserved(tmp_path, monkeypatch):
    """A30: Yeni CID eski CID'nin partial_nf sayacini devralmaz; kapanis oncesi closing=True
    kurtarmasi ayni D aninda bile calisir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a30_new_cid", query_script=[None, None])
    eng, fake, tid, cid1, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        d1 = mid_ts + timedelta(minutes=15)
        d2 = mid_ts + timedelta(minutes=30)

        eng._exits(d1, {})
        assert eng.state.kv_get(f"partial_nf:{tid}") == 1

        # Yeni CID tanimla (eski CID'nin sayacini devralmamali)
        cid2 = f"trLx-partial-{tid}-v2"
        with eng.state.tx():
            eng.state.kv_set(f"partial:{tid}", {"state": "pending", "cid": cid2, "qty": 0.04})
            eng.state.insert_order(OrderRow(
                client_id=cid2, pair="BTC/USDT", role="exit", order_side="sell",
                qty=0.04, trigger_price=None, reduce_only=True, status="accepted",
                signal_bar_close_ts=SIGNAL_CLOSE, seq=2, attempts=1, trade_id=tid,
                broker_order_id=None, detail="partial_unverified", created_ts=d1, updated_ts=d1,
            ))

        eng._exits(d2, {})
        assert eng.state.kv_get(f"partial_nf:{tid}") == 1
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "pending"

        # Kapanis oncesi closing=True ayni d2 aninda bile sorgular ve dolumu kurtarir
        fake._script.append(_filled_partial_bo(cid2, d2, qty=0.04, price=10860.0))
        eng._partial_recover(eng.state.get_position(tid), closing=True)
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "done"
        assert eng.state.get_position(tid).qty == pytest.approx(0.05, abs=QTY_TOL)
    finally:
        eng.shutdown("test_done")


# ================================================================== 3. A31: BLOK SONRASI LEDGER KAYBI
def test_a31_two_nan_targets_same_D_both_recorded_zero_ledger_errors(tmp_path):
    """A31 ana senaryo: XAU DARVAS_BRK target=NaN ve BTC TREND_BAR_BRK target=NaN ayni D aninda;
    XAU ilk islenir, her iki karar da skipped yazilir, ledger_errors=0, broker emri 0."""
    eng, _, p_btc, _ = _setup_two_pair_engine(tmp_path, "a31_two_nan")
    try:
        eng.start()
        mkt_calls = _spy_market_orders(eng)
        eng._entry_order = lambda D, frames: ["XAU/USDT", "BTC/USDT"]
        eng.signals = _MultiPairCandidateSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            specs_by_pair={
                "XAU/USDT": [{
                    "setup": "DARVAS_BRK", "side": "long",
                    "entry": 2866.0, "stop": 2816.0, "target": float("nan"),
                    "atr_tf": 16.0, "atr_4h": 32.0,
                }],
                "BTC/USDT": [{
                    "setup": "TREND_BAR_BRK", "side": "long",
                    "entry": p_btc, "stop": p_btc - 180.0, "target": float("nan"),
                    "atr_tf": 60.0, "atr_4h": 120.0,
                }],
            },
        )
        eng.run_range(ACTIVE_START, SIGNAL_CLOSE + timedelta(minutes=5), active_only=True)

        assert mkt_calls == []
        assert eng.state.open_positions() == []
        assert eng.counters().get("ledger_errors", 0) == 0
        decs = eng.ledger.list_decisions()
        xau_decs = [d for d in decs if d.pair == "XAU/USDT" and d.setup == "DARVAS_BRK"]
        btc_decs = [d for d in decs if d.pair == "BTC/USDT" and d.setup == "TREND_BAR_BRK"]
        assert len(xau_decs) == 1 and xau_decs[0].final_action == "skipped"
        assert len(btc_decs) == 1 and btc_decs[0].final_action == "skipped"
        assert xau_decs[0].planned_target is None and btc_decs[0].planned_target is None
        assert xau_decs[0].skip_reason == "entry_gate_closed"
        assert btc_decs[0].skip_reason == "entry_gate_closed"
        assert xau_decs[0].veto_reason == "gate:entry_target_invalid"
        assert "entry_target_invalid" in (btc_decs[0].veto_reason or "")
    finally:
        eng.shutdown("test_done")


@pytest.mark.parametrize(
    ("first_setup", "first_target", "second_target", "expected_block"),
    [
        ("DARVAS_BRK", float("nan"), float("inf"), "entry_target_invalid"),
        ("DARVAS_BRK", float("nan"), float("-inf"), "entry_target_invalid"),
        ("UNKNOWN_XX", 2976.0, float("nan"), "entry_setup_undeclared"),
    ],
)
def test_a31_mixed_non_finite_and_unknown_first_then_nan_second(
    tmp_path, first_setup, first_target, second_target, expected_block
):
    """A31: NaN/+inf, NaN/-inf ve ilk setup bilinmeyen + ikinci hedef NaN senaryolarinda
    iki karar da kayipsiz yazilir, ledger_errors=0 ve broker emri 0."""
    eng, _, p_btc, _ = _setup_two_pair_engine(tmp_path, f"a31_mix_{expected_block}_{second_target}")
    try:
        eng.start()
        mkt_calls = _spy_market_orders(eng)
        eng._entry_order = lambda D, frames: ["XAU/USDT", "BTC/USDT"]
        eng.signals = _MultiPairCandidateSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            specs_by_pair={
                "XAU/USDT": [{
                    "setup": first_setup, "side": "long",
                    "entry": 2866.0, "stop": 2816.0, "target": first_target,
                    "atr_tf": 16.0, "atr_4h": 32.0,
                }],
                "BTC/USDT": [{
                    "setup": "TREND_BAR_BRK", "side": "long",
                    "entry": p_btc, "stop": p_btc - 180.0, "target": second_target,
                    "atr_tf": 60.0, "atr_4h": 120.0,
                }],
            },
        )
        eng.run_range(ACTIVE_START, SIGNAL_CLOSE + timedelta(minutes=5), active_only=True)

        assert mkt_calls == []
        assert eng.counters().get("ledger_errors", 0) == 0
        decs = eng.ledger.list_decisions()
        xau_decs = [d for d in decs if d.pair == "XAU/USDT"]
        btc_decs = [d for d in decs if d.pair == "BTC/USDT"]
        assert len(xau_decs) == 1 and xau_decs[0].final_action == "skipped"
        assert len(btc_decs) == 1 and btc_decs[0].final_action == "skipped"
        assert btc_decs[0].planned_target is None
        assert expected_block in (btc_decs[0].veto_reason or "")
        assert expected_block in eng.state.block_reasons()
    finally:
        eng.shutdown("test_done")


@pytest.mark.parametrize("setup", ["BEAR_TRAP", "ATR_ASYM_REV", "TREND_BAR_BRK", "DARVAS_BRK"])
def test_a31_preclosed_gate_records_nan_as_none_and_preserves_valid_finite_target(tmp_path, setup):
    """A31: Onceden kapali giris kapisinda non-finite hedef None olarak yazilirken, sonlu gecerli
    hedef fiyati degistirilmeden korunur; her gecerli setup icin karar satiri yazilir, ledger_errors=0."""
    eng, _, p_btc, p_xau = _setup_two_pair_engine(tmp_path, f"a31_preclosed_{setup}")
    try:
        eng.start()
        eng._block("manual_block_r3")
        mkt_calls = _spy_market_orders(eng)
        valid_target = round(p_xau + 120.0, 2)
        eng.signals = _MultiPairCandidateSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            specs_by_pair={
                "XAU/USDT": [{
                    "setup": setup, "side": "long",
                    "entry": p_xau, "stop": p_xau - 50.0, "target": valid_target,
                    "atr_tf": 16.0, "atr_4h": 32.0,
                }],
                "BTC/USDT": [{
                    "setup": setup, "side": "long",
                    "entry": p_btc, "stop": p_btc - 180.0, "target": float("nan"),
                    "atr_tf": 60.0, "atr_4h": 120.0,
                }],
            },
        )
        eng.run_range(ACTIVE_START, SIGNAL_CLOSE + timedelta(minutes=5), active_only=True)

        assert mkt_calls == []
        assert eng.counters().get("ledger_errors", 0) == 0
        decs = eng.ledger.list_decisions()
        xau_d = [d for d in decs if d.pair == "XAU/USDT"][0]
        btc_d = [d for d in decs if d.pair == "BTC/USDT"][0]
        assert xau_d.final_action == "skipped" and xau_d.skip_reason == "entry_gate_closed"
        assert "manual_block_r3" in (xau_d.veto_reason or "")
        assert xau_d.planned_target == pytest.approx(valid_target, abs=1e-6)
        assert btc_d.final_action == "skipped" and btc_d.skip_reason == "entry_gate_closed"
        assert "manual_block_r3" in (btc_d.veto_reason or "")
        assert btc_d.planned_target is None
    finally:
        eng.shutdown("test_done")


# ================================================================== 4. A25 EK: ATTRIBUTEERROR PROPERTY
def test_a25_attribute_error_inside_property_not_masked_and_never_falls_back_to_legacy(tmp_path, monkeypatch):
    """A25-ek: default_exit_policies @property icinde AttributeError('inner_failure') atildiginda
    ExitPolicyError('policy_provider_error') orijinal __cause__ ile uretilir; globalde kayitli R1
    bildiren bozuk deklaratif strateji kesinlikle legacy fallback'e dusmez."""
    r1_info = replace(NeonV1Strateji().info, name="broken_r1_decl", version="1.0", setups=("R1",))

    class _AttrErrPropStrategy:
        info = r1_info

        def exit_policy(self):
            return None

        @property
        def default_exit_policies(self):
            raise AttributeError("inner_failure")

    # 1) ExitPolicyResolver.from_strategy dogrudan kontrol
    with pytest.raises(ExitPolicyError) as ei:
        ExitPolicyResolver.from_strategy(_AttrErrPropStrategy(), require_complete=True)
    assert ei.value.code == "policy_provider_error"
    assert isinstance(ei.value.__cause__, AttributeError)
    assert "inner_failure" in str(ei.value.__cause__)

    # 2) Gercek build_engine: R1 global registry'de olmasina ragmen legacy fallback ASLA devreye girmez
    df_btc, _ = _flat_series_offsets(ACTIVE_END, [(0.0, 20.0, -20.0, 5.0) for _ in range(5)])
    db_path = _write_store(tmp_path, name="a25_attr_err_r1", df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path)
    init_fresh_neon_ledger(cfg)
    monkeypatch.setattr(engine_mod, "get_strategy", lambda *a, **kw: _AttrErrPropStrategy())

    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        assert eng._exit_policy_error is not None
        assert eng._exit_policy_error.code == "policy_provider_error"
        assert isinstance(eng._exit_policy_error.__cause__, AttributeError)
        assert "inner_failure" in str(eng._exit_policy_error.__cause__)
        assert len(eng.exit_policies) == 0
        assert eng.exit_policies.get("R1") is None
        eng.start()
        assert "exit_policy_invalid" in eng.state.block_reasons()
    finally:
        eng.shutdown("test_done")


def test_a25_successful_property_read_only_once_and_legacy_bos_and_base_exceptions_preserved(tmp_path, monkeypatch):
    """A25-ek: Basarili @property default_exit_policies build_engine sirasinda yalniz 1 kez okunur;
    gercek legacy strateji ve BosStrateji calismaya devam eder; KeyboardInterrupt/SystemExit yutulmaz."""
    df_btc, _ = _flat_series_offsets(ACTIVE_END, [(0.0, 20.0, -20.0, 5.0) for _ in range(5)])

    # 1) Basarili property yalnizca 1 kez okunur
    access_count = {"n": 0}

    class _CountingPropNeon(NeonV1Strateji):
        @property
        def default_exit_policies(self):
            access_count["n"] += 1
            return super().default_exit_policies

    db1 = _write_store(tmp_path / "c1", name="a25_count", df_btc=df_btc)
    cfg1 = load_isolated_paper_config(tmp_path / "c1", market_db=db1)
    init_fresh_neon_ledger(cfg1)
    monkeypatch.setattr(engine_mod, "get_strategy", lambda *a, **kw: _CountingPropNeon())
    eng1 = build_engine(cfg1, clock=SimClock(ACTIVE_START))
    try:
        assert eng1._exit_policy_error is None
        assert access_count["n"] == 1, f"default_exit_policies yalniz 1 kez okunmaliydi, okuma={access_count['n']}"
        assert len(eng1.exit_policies) == len(NEON_SETUPS)
    finally:
        eng1.shutdown("test_done")

    # 2) Gercek legacy strateji (default_exit_policies tanimli degil, setups=('R1',))
    class _RealLegacyStrategy:
        info = replace(NeonV1Strateji().info, name="real_legacy_r1", version="1.0", setups=("R1",))

        def exit_policy(self):
            return None

    db2 = _write_store(tmp_path / "c2", name="a25_legacy", df_btc=df_btc)
    cfg2 = load_isolated_paper_config(tmp_path / "c2", market_db=db2)
    init_fresh_neon_ledger(cfg2)
    monkeypatch.setattr(engine_mod, "get_strategy", lambda *a, **kw: _RealLegacyStrategy())
    eng2 = build_engine(cfg2, clock=SimClock(ACTIVE_START))
    try:
        assert eng2._exit_policy_error is None
        assert eng2.exit_policies.mode_of("R1") == "target"
    finally:
        eng2.shutdown("test_done")

    # 3) BosStrateji (setups=(), default_exit_policies tanimli degil)
    db3 = _write_store(tmp_path / "c3", name="a25_bos", df_btc=df_btc)
    cfg3 = load_isolated_paper_config(tmp_path / "c3", market_db=db3)
    init_fresh_neon_ledger(cfg3)
    monkeypatch.setattr(engine_mod, "get_strategy", lambda *a, **kw: BosStrateji())
    eng3 = build_engine(cfg3, clock=SimClock(ACTIVE_START))
    try:
        assert eng3._exit_policy_error is None
        assert len(eng3.exit_policies) == 0
    finally:
        eng3.shutdown("test_done")

    # 4) KeyboardInterrupt ve SystemExit asla yutulmaz
    for base_exc in (KeyboardInterrupt("kb_r3"), SystemExit(3)):
        class _BaseExcStrategy:
            info = NeonV1Strateji().info

            @property
            def default_exit_policies(self):
                raise base_exc

        with pytest.raises(type(base_exc)):
            ExitPolicyResolver.from_strategy(_BaseExcStrategy(), require_complete=True)

        db4 = _write_store(tmp_path / f"b_{type(base_exc).__name__}", name="a25_base", df_btc=df_btc)
        cfg4 = load_isolated_paper_config(tmp_path / f"b_{type(base_exc).__name__}", market_db=db4)
        init_fresh_neon_ledger(cfg4)
        monkeypatch.setattr(engine_mod, "get_strategy", lambda *a, **kw: _BaseExcStrategy())
        with pytest.raises(type(base_exc)):
            build_engine(cfg4, clock=SimClock(ACTIVE_START))
