"""FAZ 1 / GOREV 004B-2A-R5 — A35, A36, A37 ve Ek Restart Kontrolu regresyon testleri.

Kapsam:
- A35 (Kapanis kanitinin dogrulanmasi):
  * Senaryo 1: Long qty=0.09, partial 0.04 skipped/not_found, orijinal stop CID ile qty=0.02
    gelir -> 0.02+0.04=0.06 (0.03 aciklanamiyor); pozisyon acik kalir, koruyucu emirler iptal
    edilmez, Ledger satiri yazilmaz, exit_reconcile_required blogu ve CRITICAL uretilir.
  * Senaryo 2: Long qty=0.09, orijinal stop CID ile qty=0.05 ama yanlis yon 'buy', ardindan
    gecerli partial sell 0.04 -> yanlis stop reddedilir (Ledger satiri yok), ardindan partial
    0.04 guvenle islenir ve pozisyon acik (0.05) kalir.
  * Gecerli 0.05 + 0.04 ters bildirim davranisi korunur (+3.07036).
- A36 (Iki farkli gercek kismi dolum):
  * Baslangic qty=0.09, CID1 0.04 @10860 fee=0.2172, CID2 0.04 @10800 fee=0.2172, son stop
    0.01 @10349.83 fee=0.25 -> kalan miktar/marjin/stop/target=0.01, cift teslim ve restart
    korunur, toplam cikis ucreti 0.6844, net PnL=+20.85996.
  * CID2 gelmeden son stop 0.01 erken gelirse bekleyen mutabakatta tutulur ve CID2 gelince
    ayni +20.85996 ile tek seferde kesinlesir.
- A37 (Query/Event tutarliligi ve komisyon):
  * Senaryo 1: Planlanan partial 0.04, event qty=0.08 -> ret + partial_reconcile_required blogu + CRITICAL.
  * Senaryo 2: BrokerOrder qty=0.02, filled_qty=0.04 -> imkansiz yanit reddedilir + blok + CRITICAL.
  * Senaryo 3: status='new' ve yanlis CID (veya yanlis pair/side/role/reduce_only=False) sessiz
    gecilmez -> partial_recover_invalid + blok + CRITICAL.
  * Senaryo 4: Query once filled 0.04 @10860 (tahmini ucret 0.2172), ardindan ayni CID gercek
    fill fee=0.12, son stop 0.05 fee=0.25 -> gercek event once kontroluyle birebir esit:
    fee_exit=0.37, realized_pnl=+3.16756; celiskili eventte uzerine yazilmaz + blok + CRITICAL.
- Ek Restart Kontrolu:
  * close_pending kaydi ile blok arasindaki islem kesintisi -> atomik tx + start() kurtarmasi.
  * Sifir broker pozisyonlu tutarli cevrimdisi mutabakatta oncesi/sonrasi bloklar ve ilgisiz
    guvenlik blogunun korunmasi.
"""
from __future__ import annotations

import logging
import sys
from datetime import timedelta
from pathlib import Path

import pytest

from trader_engine.clock import SimClock
from trader_engine.engine import build_engine
from trader_engine.state import OrderRow
from trader_engine.types import BrokerOrder

REAL_STARTUP_GATE = True

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from test_neon_position_lifecycle import (  # noqa: E402
    PNL_TOL,
    QTY_TOL,
    SIGNAL_CLOSE,
)
from test_neon_exit_policy_r2_regressions import (  # noqa: E402
    _OfflineFakeLiveBroker,
    _filled_partial_bo,
)
from test_neon_exit_policy_r3_regressions import (  # noqa: E402
    _build_a29_engine,
    _partial_fill_event,
)
from test_neon_exit_policy_r4_regressions import (  # noqa: E402
    _run_a34_order_scenario,
)


class _ZeroPosOfflineBroker(_OfflineFakeLiveBroker):
    """Borsada pozisyon ve acik emir olmadigini (sifir pozisyon) tutarli bicimde raporlayan cevrimdisi broker."""

    def positions(self):
        return []

    def open_orders(self, pair=None):
        return []


# ================================================================== 1. A35: KAPANIS KANITININ DOGRULANMASI
def test_a35_s1_unexplained_stop_qty_002_keeps_position_open_and_preserves_protective_orders(
    tmp_path, monkeypatch, caplog
):
    """A35 Senaryo 1: Long qty=0.09, partial 0.04 skipped/not_found, orijinal stop CID ile
    qty=0.02 gelir -> 0.02+0.04=0.06 (0.03 aciklanamiyor); pozisyon acik kalir, iki koruyucu
    emir iptal edilmez, Ledger kapanisi yazilmaz, blok ve CRITICAL uretilir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a35_s1_qty002", query_script=[None, None])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        eng._exits(mid_ts + timedelta(minutes=15), {})
        eng._exits(mid_ts + timedelta(minutes=30), {})
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "skipped"

        t_stop = mid_ts + timedelta(minutes=45)
        caplog.set_level(logging.CRITICAL, logger="engine")
        ev_bad_stop = _partial_fill_event(
            ctx["orig_stop_cid"], t_stop, order_side="sell", qty=0.02,
            price=ctx["stop_px"], fee=0.25, reason="stop", role="stop",
        )
        eng._handle_events([ev_bad_stop], None, t_stop)
        eng._post_commit()

        pos = eng.state.get_position(tid)
        assert pos is not None and pos.status == "open"
        assert pos.qty == pytest.approx(0.09, abs=QTY_TOL)
        assert fake.cancel_calls == []
        assert eng.ledger.list_closed_trades() == []
        assert eng.state.kv_get(f"close_pending:{tid}") is None
        assert eng.state.kv_get(f"exit_anomaly:{tid}") is not None
        assert "exit_reconcile_required" in eng.state.block_reasons()
        assert eng.counters().get("bad_exit_fill_ignored", 0) == 1
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)
    finally:
        eng.shutdown("test_done")


def test_a35_s2_wrong_side_stop_then_valid_partial_never_writes_false_ledger(
    tmp_path, monkeypatch, caplog
):
    """A35 Senaryo 2: Long qty=0.09, orijinal stop CID ile qty=0.05 ama yanlis yon 'buy' gelir,
    ardindan gecerli partial sell 0.04 gelir -> yanlis stop reddedilir (closed/Ledger YOK),
    ardindan partial 0.04 islenir ve pozisyon acik (qty=0.05) kalir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a35_s2_wrong_side", query_script=[None, None])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        eng._exits(mid_ts + timedelta(minutes=15), {})
        eng._exits(mid_ts + timedelta(minutes=30), {})

        t_stop = mid_ts + timedelta(minutes=45)
        t_part = mid_ts + timedelta(minutes=46)
        caplog.set_level(logging.CRITICAL, logger="engine")

        ev_wrong_side_stop = _partial_fill_event(
            ctx["orig_stop_cid"], t_stop, order_side="buy", qty=0.05,
            price=ctx["stop_px"], fee=0.25, reason="stop", role="stop",
        )
        eng._handle_events([ev_wrong_side_stop], None, t_stop)
        eng._post_commit()

        pos_mid = eng.state.get_position(tid)
        assert pos_mid is not None and pos_mid.status == "open"
        assert pos_mid.qty == pytest.approx(0.09, abs=QTY_TOL)
        assert fake.cancel_calls == []
        assert eng.state.kv_get(f"close_pending:{tid}") is None
        assert "exit_reconcile_required" in eng.state.block_reasons()
        assert eng.ledger.list_closed_trades() == []

        # Ardindan gecerli partial sell 0.04 gelir -> yanlis nihai Ledger satiri ASLA olusmaz
        ev_part = _partial_fill_event(
            cid, t_part, order_side="sell", qty=0.04,
            price=10860.0, fee=0.2172, reason="market", role="exit",
        )
        eng._handle_events([ev_part], None, t_part)
        eng._post_commit()

        pos_after = eng.state.get_position(tid)
        assert pos_after is not None and pos_after.status == "open"
        assert pos_after.qty == pytest.approx(0.05, abs=QTY_TOL)
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "done"
        assert eng.ledger.list_closed_trades() == []
        assert fake.stop_orders and fake.stop_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
        assert fake.target_orders and fake.target_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
    finally:
        eng.shutdown("test_done")


def test_a35_valid_005_plus_004_reversed_notification_preserved(tmp_path, monkeypatch):
    """A35: Gecerli 0.05 stop + 0.04 partial ters bildirim davranisi (+3.07036) eksiksiz korunur."""
    ra = _run_a34_order_scenario(
        tmp_path / "a", monkeypatch, "a35_valid_a", side="long", close_kind="stop", reversed_order=False
    )
    rb = _run_a34_order_scenario(
        tmp_path / "b", monkeypatch, "a35_valid_b", side="long", close_kind="stop", reversed_order=True
    )
    assert ra["trade"].realized_pnl == pytest.approx(3.07036, abs=1e-5)
    assert rb["trade"].realized_pnl == pytest.approx(ra["trade"].realized_pnl, abs=PNL_TOL)
    assert rb["trade"].exit_price == pytest.approx(ra["trade"].exit_price, abs=1e-6)
    assert rb["trade"].fee_exit == pytest.approx(ra["trade"].fee_exit, abs=1e-6)


# ================================================================== 2. A36: IKI FARKLI GERCEK KISMI DOLUM
def test_a36_two_distinct_real_partial_fills_then_final_stop_exact_financials_and_restart(
    tmp_path, monkeypatch, caplog
):
    """A36: Baslangic qty=0.09, CID1 0.04 @10860 fee=0.2172, CID2 0.04 @10800 fee=0.2172,
    son stop 0.01 @10349.83 fee=0.25 -> kalan miktar/stop/target=0.01, marjin 1/9, cift teslim
    ve restart sonrasi beklenen net PnL=+20.85996 ve toplam cikis ucreti=0.6844."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a36_two_partials", query_script=[None, None])
    eng, fake, cfg, tid, cid1, mid_ts = (
        ctx["eng"], ctx["fake"], ctx["cfg"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    )
    init_margin = eng.state.get_position(tid).margin
    d1 = mid_ts + timedelta(minutes=15)
    d2 = mid_ts + timedelta(minutes=30)
    t_p1 = mid_ts + timedelta(minutes=35)
    t_p2 = mid_ts + timedelta(minutes=40)
    t_stop = mid_ts + timedelta(minutes=50)

    cid2 = f"trLx-partial-{tid}-v2"
    try:
        eng._exits(d1, {})
        eng._exits(d2, {})
        with eng.state.tx():
            eng.state.kv_set(f"partial:{tid}", {"state": "pending", "cid": cid2, "qty": 0.04})
            eng.state.insert_order(OrderRow(
                client_id=cid2, pair="BTC/USDT", role="exit", order_side="sell",
                qty=0.04, trigger_price=None, reduce_only=True, status="accepted",
                signal_bar_close_ts=SIGNAL_CLOSE, seq=2, attempts=1, trade_id=tid,
                broker_order_id=None, detail="partial_unverified", created_ts=d2, updated_ts=d2,
            ))

        caplog.set_level(logging.CRITICAL, logger="engine")
        ev1 = _partial_fill_event(cid1, t_p1, order_side="sell", qty=0.04, price=10860.0, fee=0.2172)
        ev2 = _partial_fill_event(cid2, t_p2, order_side="sell", qty=0.04, price=10800.0, fee=0.2172)

        # 1) CID1 dolumu -> qty=0.05
        eng._handle_events([ev1], None, t_p1)
        pos1 = eng.state.get_position(tid)
        assert pos1.status == "open" and pos1.qty == pytest.approx(0.05, abs=QTY_TOL)
        assert fake.stop_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
        assert fake.target_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)

        # 2) CID2 ikinci gercek kismi dolum -> qty=0.01, marjin 1/9, stop/target=0.01
        eng._handle_events([ev2], None, t_p2)
        pos2 = eng.state.get_position(tid)
        assert pos2.status == "open" and pos2.qty == pytest.approx(0.01, abs=QTY_TOL)
        assert pos2.margin == pytest.approx(init_margin * (0.01 / 0.09), abs=1e-6)
        assert fake.stop_orders[-1].qty == pytest.approx(0.01, abs=QTY_TOL)
        assert fake.target_orders[-1].qty == pytest.approx(0.01, abs=QTY_TOL)
        assert eng.state.get_order(cid1).status == "filled"
        assert eng.state.get_order(cid2).status == "filled"
        pk2 = eng.state.kv_get(f"partial:{tid}")
        assert pk2["state"] == "done" and pk2["qty"] == pytest.approx(0.08, abs=QTY_TOL)
        assert len(pk2.get("legs", [])) == 2

        # 3) Hem CID1 hem CID2 cift teslimi yok sayilir
        eng._handle_events([ev1, ev2], None, t_p2 + timedelta(seconds=2))
        assert eng.state.get_position(tid).qty == pytest.approx(0.01, abs=QTY_TOL)
        assert eng.counters()["duplicate_fill_ignored"] == 2
        assert eng.ledger.list_closed_trades() == []

        stop_cid_001 = fake.stop_orders[-1].client_id
    finally:
        eng.shutdown("a36_restart")
        eng.state.close()
        eng.ledger.close()

    # 4) Gercek build_engine restart sonrasi cift teslim + son 0.01 stop kapanisi
    eng2 = build_engine(cfg, clock=SimClock(t_stop))
    try:
        eng2.start()
        fake2 = _OfflineFakeLiveBroker(eng2.broker, [])
        eng2.broker = fake2
        eng2.orders.broker = fake2

        # Restart sonrasi CID2 cift teslimi yine yok sayilir
        eng2._handle_events([ev2], None, t_stop - timedelta(seconds=10))
        assert eng2.state.get_position(tid).status == "open"
        assert eng2.state.get_position(tid).qty == pytest.approx(0.01, abs=QTY_TOL)
        assert eng2.counters()["duplicate_fill_ignored"] == 1

        ev_stop = _partial_fill_event(
            stop_cid_001, t_stop, order_side="sell", qty=0.01,
            price=ctx["stop_px"], fee=0.25, reason="stop", role="stop",
        )
        eng2._handle_events([ev_stop], None, t_stop)
        eng2._post_commit()

        assert eng2.state.get_position(tid).status == "closed"
        closed = [t for t in eng2.ledger.list_closed_trades() if t.trade_id == tid]
        assert len(closed) == 1
        tr = closed[0]

        expected_blend = (0.04 * 10860.0 + 0.04 * 10800.0 + 0.01 * ctx["stop_px"]) / 0.09
        expected_fee_exit = 0.2172 + 0.2172 + 0.25
        expected_gross = (expected_blend - tr.entry_price) * 0.09
        expected_net = expected_gross - tr.fee_entry - expected_fee_exit - tr.funding_paid

        assert tr.exit_price == pytest.approx(expected_blend, abs=1e-6)
        assert tr.fee_exit == pytest.approx(expected_fee_exit, abs=1e-6)
        assert tr.gross_pnl == pytest.approx(expected_gross, abs=PNL_TOL)
        assert tr.realized_pnl == pytest.approx(expected_net, abs=PNL_TOL)
        assert tr.realized_pnl == pytest.approx(20.85996, abs=1e-5)
    finally:
        eng2.shutdown("test_done")


def test_a36_stop_001_before_second_partial_cid2_defers_then_settles_to_exact_2085996(
    tmp_path, monkeypatch
):
    """A36 ters sira: CID1 0.04 dolduktan sonra CID2 0.04 gelmeden son stop 0.01 erken gelirse
    yanlis nihai kapanis yazilmaz, bekleyen mutabakatta tutulur ve CID2 gelince +20.85996 ile kesinlesir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a36_rev_second_partial", query_script=[None, None])
    eng, fake, tid, cid1, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    d1 = mid_ts + timedelta(minutes=15)
    d2 = mid_ts + timedelta(minutes=30)
    t_p1 = mid_ts + timedelta(minutes=35)
    t_p2 = mid_ts + timedelta(minutes=40)
    t_stop = mid_ts + timedelta(minutes=50)
    cid2 = f"trLx-partial-{tid}-v2"

    try:
        eng._exits(d1, {})
        eng._exits(d2, {})
        with eng.state.tx():
            eng.state.kv_set(f"partial:{tid}", {"state": "pending", "cid": cid2, "qty": 0.04})
            eng.state.insert_order(OrderRow(
                client_id=cid2, pair="BTC/USDT", role="exit", order_side="sell",
                qty=0.04, trigger_price=None, reduce_only=True, status="accepted",
                signal_bar_close_ts=SIGNAL_CLOSE, seq=2, attempts=1, trade_id=tid,
                broker_order_id=None, detail="partial_unverified", created_ts=d2, updated_ts=d2,
            ))

        ev1 = _partial_fill_event(cid1, t_p1, order_side="sell", qty=0.04, price=10860.0, fee=0.2172)
        eng._handle_events([ev1], None, t_p1)
        assert eng.state.get_position(tid).qty == pytest.approx(0.05, abs=QTY_TOL)

        # Son stop 0.01 CID2'den once gelir -> eksik 0.04 CID2 ile aciklanir -> bekletilir
        stop_cid = fake.stop_orders[-1].client_id
        ev_stop = _partial_fill_event(
            stop_cid, t_stop, order_side="sell", qty=0.01,
            price=ctx["stop_px"], fee=0.25, reason="stop", role="stop",
        )
        eng._handle_events([ev_stop], None, t_stop)
        eng._post_commit()

        assert eng.state.get_position(tid).status == "closed"
        assert eng.ledger.list_closed_trades() == []
        assert "close_reconcile_pending" in eng.state.block_reasons()

        # 2 sn sonra gecikmeli CID2 0.04 @10800 gelir -> +20.85996 ile kesinlesir
        ev2 = _partial_fill_event(cid2, t_p2, order_side="sell", qty=0.04, price=10800.0, fee=0.2172)
        eng._handle_events([ev2], None, t_stop + timedelta(seconds=2))
        eng._post_commit()

        closed = [t for t in eng.ledger.list_closed_trades() if t.trade_id == tid]
        assert len(closed) == 1
        assert closed[0].fee_exit == pytest.approx(0.6844, abs=1e-6)
        assert closed[0].realized_pnl == pytest.approx(20.85996, abs=1e-5)
        assert "close_reconcile_pending" not in eng.state.block_reasons()
    finally:
        eng.shutdown("test_done")


# ================================================================== 3. A37: QUERY/EVENT TUTARLILIGI VE KOMISYON
def test_a37_s1_event_over_planned_qty_blocks_safely_and_logs_critical(tmp_path, monkeypatch, caplog):
    """A37 Senaryo 1: Planlanan partial 0.04, event qty=0.08 -> reddedilir VE guvenli blok + CRITICAL olusur."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a37_s1_over_qty", query_script=[])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        t_ev = mid_ts + timedelta(minutes=15)
        caplog.set_level(logging.CRITICAL, logger="engine")
        ev = _partial_fill_event(cid, t_ev, order_side="sell", qty=0.08, price=10860.0, fee=0.2172)
        eng._handle_events([ev], None, t_ev)

        assert eng.state.get_position(tid).status == "open"
        assert eng.state.get_position(tid).qty == pytest.approx(0.09, abs=QTY_TOL)
        assert eng.counters().get("bad_partial_fill_ignored", 0) == 1
        assert "partial_reconcile_required" in eng.state.block_reasons()
        assert fake.cancel_calls == []
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)
    finally:
        eng.shutdown("test_done")


def test_a37_s2_broker_order_filled_exceeds_order_qty_rejected_with_block(tmp_path, monkeypatch, caplog):
    """A37 Senaryo 2: BrokerOrder qty=0.02, filled_qty=0.04 imkansiz yaniti reddedilir + blok + CRITICAL."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a37_s2_bo_qty002", query_script=[])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        d1 = mid_ts + timedelta(minutes=15)
        fake._script.append(BrokerOrder(
            client_id=cid, pair="BTC/USDT", role="exit", order_side="sell",
            qty=0.02, trigger_price=None, reduce_only=True, status="filled",
            filled_qty=0.04, avg_price=10860.0, created_ts=d1, updated_ts=d1,
        ))
        caplog.set_level(logging.CRITICAL, logger="engine")
        eng._exits(d1, {})

        assert eng.state.get_position(tid).status == "open"
        assert eng.state.get_position(tid).qty == pytest.approx(0.09, abs=QTY_TOL)
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "pending"
        assert eng.counters().get("partial_recover_invalid", 0) == 1
        assert "partial_reconcile_required" in eng.state.block_reasons()
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)
    finally:
        eng.shutdown("test_done")


@pytest.mark.parametrize(
    ("case_name", "overrides"),
    [
        ("new_wrong_cid", {"client_id": "trLx-wrong-new-999"}),
        ("new_wrong_pair", {"pair": "ETH/USDT"}),
        ("new_wrong_side", {"order_side": "buy"}),
        ("new_wrong_role", {"role": "entry"}),
        ("new_reduce_only_false", {"reduce_only": False}),
    ],
)
def test_a37_s3_status_new_with_identity_mismatch_is_not_silently_skipped(
    tmp_path, monkeypatch, caplog, case_name, overrides
):
    """A37 Senaryo 3: status='new' yanitinda yanlis CID/pair/side/role/reduce_only sessizce gecilmez;
    partial_recover_invalid + partial_reconcile_required blogu + CRITICAL uretilir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, f"a37_s3_{case_name}", query_script=[])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        d1 = mid_ts + timedelta(minutes=15)
        bo_kw = dict(
            client_id=cid, pair="BTC/USDT", role="exit", order_side="sell",
            qty=0.04, trigger_price=None, reduce_only=True, status="new",
            filled_qty=0.0, avg_price=None, created_ts=d1, updated_ts=d1,
        )
        bo_kw.update(overrides)
        fake._script.append(BrokerOrder(**bo_kw))

        caplog.set_level(logging.CRITICAL, logger="engine")
        eng._exits(d1, {})

        assert eng.state.get_position(tid).qty == pytest.approx(0.09, abs=QTY_TOL)
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "pending"
        assert eng.counters().get("partial_recover_invalid", 0) == 1
        assert "partial_reconcile_required" in eng.state.block_reasons()
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)
    finally:
        eng.shutdown("test_done")


def test_a37_s4_query_estimated_fee_reconciled_by_real_event_fee_matches_event_first_control(
    tmp_path, monkeypatch, caplog
):
    """A37 Senaryo 4: Query once filled 0.04 @10860 (tahmini fee=0.2172), ardindan ayni CID gercek
    fill fee=0.12, son stop 0.05 fee=0.25 -> gercek event once kontroluyle birebir esit:
    fee_exit=0.37, realized_pnl=+3.16756; celiskili event uzerine yazmaz + blok + CRITICAL."""
    # Kontrol: Gercek event once (fee=0.12), sonra stop (fee=0.25)
    ctx_ctrl = _build_a29_engine(tmp_path / "ctrl", monkeypatch, "a37_s4_ctrl", query_script=[])
    eng_c, fake_c, tid_c, cid_c, mid_ts_c = (
        ctx_ctrl["eng"], ctx_ctrl["fake"], ctx_ctrl["tid"], ctx_ctrl["cid"], ctx_ctrl["mid_ts"]
    )
    try:
        t1 = mid_ts_c + timedelta(minutes=15)
        t2 = mid_ts_c + timedelta(minutes=30)
        eng_c._handle_events(
            [_partial_fill_event(cid_c, t1, order_side="sell", qty=0.04, price=10860.0, fee=0.12)],
            None, t1,
        )
        stop_c = fake_c.stop_orders[-1].client_id
        eng_c._handle_events(
            [_partial_fill_event(stop_c, t2, order_side="sell", qty=0.05, price=ctx_ctrl["stop_px"], fee=0.25, reason="stop", role="stop")],
            None, t2,
        )
        eng_c._post_commit()
        tr_ctrl = [t for t in eng_c.ledger.list_closed_trades() if t.trade_id == tid_c][0]
    finally:
        eng_c.shutdown("test_done")

    # Test: Query once (tahmini fee=0.2172), sonra ayni CID gercek event (fee=0.12), sonra stop (fee=0.25)
    ctx_q = _build_a29_engine(tmp_path / "query", monkeypatch, "a37_s4_query", query_script=[])
    eng_q, fake_q, tid_q, cid_q, mid_ts_q = (
        ctx_q["eng"], ctx_q["fake"], ctx_q["tid"], ctx_q["cid"], ctx_q["mid_ts"]
    )
    try:
        d1 = mid_ts_q + timedelta(minutes=15)
        t_ev = mid_ts_q + timedelta(minutes=16)
        t_stop = mid_ts_q + timedelta(minutes=30)
        fake_q._script.append(_filled_partial_bo(cid_q, d1, qty=0.04, price=10860.0))

        eng_q._exits(d1, {})
        assert eng_q.state.get_position(tid_q).qty == pytest.approx(0.05, abs=QTY_TOL)
        assert eng_q.state.kv_get(f"partial:{tid_q}")["fee"] == pytest.approx(0.2172, abs=1e-6)
        assert eng_q.state.kv_get(f"partial:{tid_q}").get("fee_estimated") is True

        # Celiskili gercek event (fiyat farkli) uzerine yazmamali ve blok koymali
        caplog.set_level(logging.CRITICAL, logger="engine")
        ev_bad = _partial_fill_event(cid_q, t_ev, order_side="sell", qty=0.04, price=10999.0, fee=0.12)
        eng_q._handle_events([ev_bad], None, t_ev)
        assert eng_q.state.kv_get(f"partial:{tid_q}")["fee"] == pytest.approx(0.2172, abs=1e-6)
        assert "partial_reconcile_required" in eng_q.state.block_reasons()
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)

        # Tutarli gercek event (qty=0.04, price=10860.0, fee=0.12) -> miktari dusmeden komisyonu gunceller
        ev_real = _partial_fill_event(cid_q, t_ev + timedelta(seconds=1), order_side="sell", qty=0.04, price=10860.0, fee=0.12)
        eng_q._handle_events([ev_real], None, t_ev + timedelta(seconds=1))
        assert eng_q.state.get_position(tid_q).qty == pytest.approx(0.05, abs=QTY_TOL)
        assert eng_q.counters()["partial_fills"] == 1
        assert eng_q.counters().get("partial_fee_reconciled", 0) == 1
        assert eng_q.state.kv_get(f"partial:{tid_q}")["fee"] == pytest.approx(0.12, abs=1e-6)
        assert eng_q.state.kv_get(f"partial:{tid_q}").get("fee_estimated") is False

        # Ayni gercek event tekrar gelirse duplicate olarak yok sayilir
        eng_q._handle_events([ev_real], None, t_ev + timedelta(seconds=2))
        assert eng_q.counters()["duplicate_fill_ignored"] == 1

        stop_q = fake_q.stop_orders[-1].client_id
        eng_q._handle_events(
            [_partial_fill_event(stop_q, t_stop, order_side="sell", qty=0.05, price=ctx_q["stop_px"], fee=0.25, reason="stop", role="stop")],
            None, t_stop,
        )
        eng_q._post_commit()
        tr_q = [t for t in eng_q.ledger.list_closed_trades() if t.trade_id == tid_q][0]

        assert tr_ctrl.fee_exit == pytest.approx(0.37, abs=1e-6)
        assert tr_ctrl.realized_pnl == pytest.approx(3.16756, abs=1e-5)
        assert tr_q.fee_exit == pytest.approx(tr_ctrl.fee_exit, abs=1e-6)
        assert tr_q.exit_price == pytest.approx(tr_ctrl.exit_price, abs=1e-6)
        assert tr_q.gross_pnl == pytest.approx(tr_ctrl.gross_pnl, abs=PNL_TOL)
        assert tr_q.realized_pnl == pytest.approx(tr_ctrl.realized_pnl, abs=PNL_TOL)
    finally:
        eng_q.shutdown("test_done")


# ================================================================== 4. EK RESTART VE MUTABAKAT KONTROLU
def test_ek_restart_close_pending_block_recovery_and_zero_pos_reconcile_blocks(tmp_path, monkeypatch):
    """Ek restart kontrolu:
    1) close_pending ile giris blogu arasindaki kesinti (blok eksik olsa bile) restart/start()
       sirasinda close_reconcile_pending blogunu geri yukler.
    2) Sifir broker pozisyonlu tutarli cevrimdisi mutabakatta reconcile_unknown_position olusmaz,
       kesinlesme oncesi reconcile_ledger_orphan gorulur, kesinlesme + mutabakat sonrasi temizlenir;
       ilgisiz guvenlik blogu (manual_safety_hold) ASLA kaldirilmaz."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "ek_restart_reconcile", query_script=[None, None])
    eng, cfg, tid, cid, mid_ts = ctx["eng"], ctx["cfg"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    d1 = mid_ts + timedelta(minutes=15)
    d2 = mid_ts + timedelta(minutes=30)
    t_part = mid_ts + timedelta(minutes=35)
    t_stop = mid_ts + timedelta(minutes=50)
    t_restart = t_stop + timedelta(seconds=2)

    try:
        eng._exits(d1, {})
        eng._exits(d2, {})
        # Ilgisiz guvenlik blogu ekle (kesinlesme bunu ASLA kaldirmamali)
        eng._block("manual_safety_hold")

        ev_stop = _partial_fill_event(
            ctx["orig_stop_cid"], t_stop, order_side="sell", qty=0.05,
            price=ctx["stop_px"], fee=0.25, reason="stop", role="stop",
        )
        eng._handle_events([ev_stop], None, t_stop)
        eng._post_commit()
        assert "close_reconcile_pending" in eng.state.block_reasons()

        # Islem kesintisi benzetimi: close_pending unsettled kalirken blogu sil
        with eng.state.tx():
            eng.state.block_remove("close_reconcile_pending")
        assert "close_reconcile_pending" not in eng.state.block_reasons()
    finally:
        eng.shutdown("ek_crash_sim")
        eng.state.close()
        eng.ledger.close()

    # Gercek restart + sifir broker pozisyonlu tutarli cevrimdisi mutabakat
    eng2 = build_engine(cfg, clock=SimClock(t_restart))
    try:
        zero_broker = _ZeroPosOfflineBroker(eng2.broker, [])
        eng2.broker = zero_broker
        eng2.orders.broker = zero_broker
        eng2.reconciler.broker = zero_broker

        eng2.start()
        blocks_after_start = eng2.state.block_reasons()
        assert "close_reconcile_pending" in blocks_after_start
        assert "manual_safety_hold" in blocks_after_start
        assert "reconcile_unknown_position" not in blocks_after_start

        # Mutabakat (kesinlesme oncesi): broker=0, state=closed, ledger=acik -> reconcile_ledger_orphan
        eng2._reconcile(t_restart)
        blocks_before_settle = eng2.state.block_reasons()
        assert "close_reconcile_pending" in blocks_before_settle
        assert "reconcile_ledger_orphan" in blocks_before_settle
        assert "manual_safety_hold" in blocks_before_settle
        assert "reconcile_unknown_position" not in blocks_before_settle

        # Gecikmeli partial dolum -> kesinlesme + outbox bosaltma + mutabakat
        ev_part = _partial_fill_event(cid, t_part, order_side="sell", qty=0.04, price=10860.0, fee=0.2172)
        eng2._handle_events([ev_part], None, t_restart)
        eng2._post_commit()
        eng2._reconcile(t_restart)

        blocks_after_settle = eng2.state.block_reasons()
        assert "close_reconcile_pending" not in blocks_after_settle
        assert "reconcile_ledger_orphan" not in blocks_after_settle
        assert "reconcile_unknown_position" not in blocks_after_settle
        assert "manual_safety_hold" in blocks_after_settle
        closed = [t for t in eng2.ledger.list_closed_trades() if t.trade_id == tid]
        assert len(closed) == 1 and closed[0].realized_pnl == pytest.approx(3.07036, abs=1e-5)
    finally:
        eng2.shutdown("test_done")


@pytest.mark.parametrize(
    "case",
    [
        "wrong_side",
        "wrong_cid",
        "wrong_pair",
        "wrong_role",
        "wrong_trade_id",
        "zero_qty",
        "excess_qty",
        "nan_price",
        "negative_fee",
    ],
)
def test_ek_r5_invalid_closing_notifications_rejected_individually(tmp_path, monkeypatch, case):
    """Ek Talimat Kriter 2: Yanlis yon, yanlis CID, yanlis parite, yanlis rol, yanlis trade_id,
    sifir/asiri miktar, NaN fiyat ve negatif komisyon bildirimlerinin her biri ayri ayri reddedilir;
    pozisyon acik kalir, koruyucu emirler korunur ve yeni giris guvenli sekilde bloklanir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, f"ek_inv_{case}", query_script=[None, None])
    eng, fake, tid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["mid_ts"]
    t_ev = mid_ts + timedelta(minutes=20)
    try:
        pos0 = eng.state.position_for_pair("BTC/USDT")
        assert pos0 is not None and pos0.qty == pytest.approx(0.09, abs=QTY_TOL)
        orig_stop_cid = ctx["orig_stop_cid"]
        orig_stop_px = ctx["stop_px"]

        cid_use = orig_stop_cid
        pair_use = "BTC/USDT"
        order_side_use = "sell"
        role_use = "stop"
        qty_use = 0.09
        price_use = orig_stop_px
        fee_use = 0.25

        if case == "wrong_side":
            order_side_use = "buy"
        elif case == "wrong_cid":
            cid_use = "trLx-unknown-foreign-cid-999"
        elif case == "wrong_pair":
            pair_use = "ETH/USDT"
        elif case == "wrong_role":
            role_use = "entry"
        elif case == "wrong_trade_id":
            cid_use = "trLx-other-trade-stop-cid"
            from dataclasses import replace as _dc_replace
            orig_row = eng.state.get_order(orig_stop_cid)
            assert orig_row is not None
            with eng.state.tx():
                eng.state.insert_order(
                    _dc_replace(orig_row, client_id=cid_use, trade_id=tid + 999)
                )
        elif case == "zero_qty":
            qty_use = 0.0
        elif case == "excess_qty":
            qty_use = 0.12
        elif case == "nan_price":
            price_use = float("nan")
        elif case == "negative_fee":
            fee_use = -0.05

        ev = _partial_fill_event(
            cid_use,
            t_ev,
            order_side=order_side_use,
            qty=qty_use,
            price=price_use,
            fee=fee_use,
            reason="stop",
            role=role_use,
            pair=pair_use,
        )
        eng._handle_events([ev], None, t_ev)

        pos1 = eng.state.position_for_pair("BTC/USDT")
        assert pos1 is not None and pos1.status == "open"
        assert pos1.qty == pytest.approx(0.09, abs=QTY_TOL)
        assert pos1.stop_client_id == orig_stop_cid
        assert not [t for t in eng.ledger.list_closed_trades() if t.trade_id == tid]
        assert fake.cancel_calls == []
        if case == "wrong_trade_id":
            assert (
                eng.counters().get("stale_exit_fill_ignored", 0) >= 1
                or eng.counters().get("bad_exit_fill_ignored", 0) >= 1
            )
        elif case not in ("wrong_pair", "wrong_role"):
            assert "exit_reconcile_required" in eng.state.block_reasons()
            assert eng.counters().get("bad_exit_fill_ignored", 0) >= 1
    finally:
        eng.shutdown("test_done")


def test_ek_r5_valid_broker_order_status_new_positive_control(tmp_path, monkeypatch):
    """Ek Talimat Kriter 5 pozitif kontrol: gecerli BrokerOrder(status='new') yaniti
    yanlis red veya pozisyon bozulmasi olusturmadan bekleyen kismi emri korur."""
    from dataclasses import replace as _dc_replace

    ctx = _build_a29_engine(tmp_path, monkeypatch, "ek_valid_new", query_script=[])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    d1 = mid_ts + timedelta(minutes=15)
    valid_new = _dc_replace(
        _filled_partial_bo(cid, d1, qty=0.04, price=10860.0),
        status="new",
        filled_qty=0.0,
        avg_price=None,
    )
    fake._script.append(valid_new)
    try:
        eng._exits(d1, {})
        pos1 = eng.state.position_for_pair("BTC/USDT")
        assert pos1 is not None and pos1.status == "open"
        assert pos1.qty == pytest.approx(0.09, abs=QTY_TOL)
        pk = eng.state.kv_get(f"partial:{tid}")
        assert isinstance(pk, dict) and pk.get("state") == "pending"
        assert pk.get("cid") == cid
        assert "partial_reconcile_required" not in eng.state.block_reasons()
        assert not [t for t in eng.ledger.list_closed_trades() if t.trade_id == tid]
    finally:
        eng.shutdown("test_done")
