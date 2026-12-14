"""FAZ 1 / GOREV 004B-2A-R4 — A32, A33 ve A34 finansal butunluk regresyon testleri.

Kapsam:
- A32 (Kismi emir kimligi ve cift teslim):
  * Senaryo 1: CID1 iki None -> skipped(not_found)/failed, ayni trade_id icin CID2 pending,
    ardindan CID1 gecikmeli fill qty=0.04 gelir -> yanlis 0.09 tam kapanis OLMAZ, gercek
    dolum korunur, pozisyon acik (qty=0.05), stop/target 0.05'e guncellenir, guvenli blok +
    CRITICAL + mutabakat kaydi uretilir.
  * Senaryo 2: partial KV mevcut ancak ilgili OrderRow eksik; ayni kismi fill iki defa
    teslim edilir -> ikinci teslimde tam kapanis OLMAZ, duplicate_fill_ignored=1.
  * Senaryo 3: Pending CID mevcutken bilinmeyen kismi CID gelir ve pending emir query
    sonucu filled doner -> kalan miktar 0.05 olur VE stop/target 0.05'e yeniden boyutlanir,
    bilinmeyen CID tam kapanis yapmaz, guvenli blok + CRITICAL uretilir.
- A33 (Query ve event dogrulama paritesi):
  * _partial_recover yolunda 7 ayri celiskili BrokerOrder yaniti (yanlis client_id, yanlis
    pair, ters order_side, yanlis role, reduce_only=False, planlanan 0.04 iken filled_qty=0.08,
    NaN/inf/sifir/negatif miktar ve fiyat) -> pozisyon/marjin/koruyucu emir/defter bozulmaz,
    guvenli blok, sayac ve CRITICAL kayit uretilir.
- A34 (Ters bildirim sirasinda finansal butunluk):
  * Kontrol A (partial once, stop sonra) vs Kontrol B (stop once, 2 sn sonra gecmis zaman
    damgali partial sonra): her iki sirada realized_pnl, gross_pnl, exit_price ve fee_exit
    birebir esit olur; eksik kanit sirasinda yanlis nihai Ledger satiri yazilmaz, pozisyon
    kapali isaretlenir, yeni girisler bloklanir, gecikmeli dolumla tek seferde kesinlesir;
    long/short, stop/target, gercek restart, cift teslim ve gercek tam/manuel kapanis korunur.
"""
from __future__ import annotations

import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from trader_engine import engine as engine_mod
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


# ================================================================== 1. A32: KISMI EMIR KIMLIGI VE CIFT TESLIM
def test_a32_s1_superseded_cid1_late_fill_while_cid2_pending_never_false_closes(tmp_path, monkeypatch, caplog):
    """A32 Senaryo 1: CID1 iki None -> skipped/failed, ayni trade_id icin CID2 pending olusturulur,
    ardindan CID1 gecikmeli fill qty=0.04 gelir -> yanlis 0.09 tam kapanis OLMAZ, gercek dolum
    kaybedilmez (qty=0.05), stop/target 0.05'e guncellenir, guvenli blok ve CRITICAL uretilir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a32_s1_cid1_cid2", query_script=[None, None])
    eng, fake, tid, cid1, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        d1 = mid_ts + timedelta(minutes=15)  # 06:15
        d2 = mid_ts + timedelta(minutes=30)  # 06:30
        t_late = mid_ts + timedelta(minutes=35)

        eng._exits(d1, {})
        eng._exits(d2, {})
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "skipped"
        assert eng.state.get_order(cid1).status == "failed"

        # Ayni trade_id icin CID2 pending olustur
        cid2 = f"trLx-partial-{tid}-v2"
        with eng.state.tx():
            eng.state.kv_set(f"partial:{tid}", {"state": "pending", "cid": cid2, "qty": 0.04})
            eng.state.insert_order(OrderRow(
                client_id=cid2, pair="BTC/USDT", role="exit", order_side="sell",
                qty=0.04, trigger_price=None, reduce_only=True, status="accepted",
                signal_bar_close_ts=SIGNAL_CLOSE, seq=2, attempts=1, trade_id=tid,
                broker_order_id=None, detail="partial_unverified", created_ts=d2, updated_ts=d2,
            ))

        caplog.set_level(logging.CRITICAL, logger="engine")
        ev_cid1 = _partial_fill_event(cid1, t_late, order_side="sell", qty=0.04, price=10860.0, fee=0.2172)
        eng._handle_events([ev_cid1], None, t_late)

        pos = eng.state.get_position(tid)
        assert pos is not None and pos.status == "open"
        assert pos.qty == pytest.approx(0.05, abs=QTY_TOL)
        assert eng.ledger.list_closed_trades() == []
        assert eng.counters().get("trades_closed", 0) == 0
        assert eng.counters()["partial_fills"] == 1
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "done"
        assert eng.state.kv_get(f"partial:{tid}")["cid"] == cid1
        assert eng.state.get_order(cid1).status == "filled"
        assert fake.stop_orders and fake.stop_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
        assert fake.target_orders and fake.target_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
        assert "partial_reconcile_required" in eng.state.block_reasons()
        assert eng.counters().get("partial_cid_conflict", 0) >= 1
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)

        # Ayni CID1 ikinci kez gelirse idempotent yok sayilir
        eng._handle_events([ev_cid1], None, t_late + timedelta(seconds=5))
        assert eng.state.get_position(tid).status == "open"
        assert eng.state.get_position(tid).qty == pytest.approx(0.05, abs=QTY_TOL)
        assert eng.counters()["duplicate_fill_ignored"] == 1
        assert eng.ledger.list_closed_trades() == []
    finally:
        eng.shutdown("test_done")


def test_a32_s2_missing_order_row_double_partial_delivery_never_false_closes(tmp_path, monkeypatch):
    """A32 Senaryo 2: partial KV mevcut ancak OrderRow tablosunda ilgili satir eksik; ayni kismi
    fill iki defa teslim edildiginde ikinci teslimde tam kapanis OLMAZ, duplicate yok sayilir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a32_s2_missing_row", query_script=[])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        # OrderRow olmadan partial KV kur (partial KV pending ve cid mevcut, orders tablosunda satir yok)
        cid = f"trLx-partial-norow-{tid}"
        with eng.state.tx():
            eng.state.kv_set(f"partial:{tid}", {"state": "pending", "cid": cid, "qty": 0.04})
        assert eng.state.get_order(cid) is None
        assert eng.state.kv_get(f"partial:{tid}")["cid"] == cid

        t1 = mid_ts + timedelta(minutes=15)
        ev = _partial_fill_event(cid, t1, order_side="sell", qty=0.04, price=10860.0, fee=0.2172)

        # 1. teslim: kismi dolum uygulanir
        eng._handle_events([ev], None, t1)
        pos1 = eng.state.get_position(tid)
        assert pos1 is not None and pos1.status == "open"
        assert pos1.qty == pytest.approx(0.05, abs=QTY_TOL)
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "done"
        assert fake.stop_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
        assert fake.target_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)

        # 2. teslim (OrderRow hala yok): tam kapanis ASLA olmaz, duplicate yok sayilir
        eng._handle_events([ev], None, t1 + timedelta(seconds=3))
        pos2 = eng.state.get_position(tid)
        assert pos2 is not None and pos2.status == "open"
        assert pos2.qty == pytest.approx(0.05, abs=QTY_TOL)
        assert eng.counters()["partial_fills"] == 1
        assert eng.counters()["duplicate_fill_ignored"] == 1
        assert eng.ledger.list_closed_trades() == []
        new_stop_cid = fake.stop_orders[-1].client_id
        new_target_cid = fake.target_orders[-1].client_id
        assert ("BTC/USDT", new_stop_cid) not in fake.cancel_calls
        assert ("BTC/USDT", new_target_cid) not in fake.cancel_calls
    finally:
        eng.shutdown("test_done")


def test_a32_s3_unknown_partial_cid_while_pending_recovers_and_resizes_protective_orders(tmp_path, monkeypatch, caplog):
    """A32 Senaryo 3: Pending CID mevcutken bilinmeyen kismi CID gelir ve pending emir query
    sonucu filled doner -> kalan miktar 0.05 olur VE stop/target 0.05'e yeniden boyutlanir;
    bilinmeyen CID tam kapanis yapmaz, guvenli blok ve CRITICAL kayit uretilir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, "a32_s3_unknown_with_pending", query_script=[])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        t_ev = mid_ts + timedelta(minutes=20)
        fake._script.append(_filled_partial_bo(cid, t_ev, qty=0.04, price=10860.0))

        caplog.set_level(logging.CRITICAL, logger="engine")
        ev_unknown = _partial_fill_event("trLx-unknown-partial-777", t_ev, order_side="sell", qty=0.04, price=10860.0)
        eng._handle_events([ev_unknown], None, t_ev)

        pos = eng.state.get_position(tid)
        assert pos is not None and pos.status == "open"
        assert pos.qty == pytest.approx(0.05, abs=QTY_TOL)
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "done"
        assert eng.ledger.list_closed_trades() == []
        assert eng.counters().get("trades_closed", 0) == 0
        # Kritik dogrulama: stop ve target 0.05 olarak yeniden boyutlanmis olmali
        assert fake.stop_orders and fake.stop_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
        assert fake.target_orders and fake.target_orders[-1].qty == pytest.approx(0.05, abs=QTY_TOL)
        assert ("BTC/USDT", ctx["orig_stop_cid"]) in fake.cancel_calls
        assert ("BTC/USDT", ctx["orig_target_cid"]) in fake.cancel_calls
        assert "partial_reconcile_required" in eng.state.block_reasons()
        assert eng.counters().get("unknown_partial_exit_ignored", 0) >= 1
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)
    finally:
        eng.shutdown("test_done")


# ================================================================== 2. A33: QUERY VE EVENT DOGRULAMA PARITESI
@pytest.mark.parametrize(
    ("case_name", "overrides"),
    [
        ("wrong_client_id", {"client_id": "trLx-other-cid-999"}),
        ("wrong_pair", {"pair": "ETH/USDT"}),
        ("reverse_order_side", {"order_side": "buy"}),
        ("wrong_role", {"role": "entry"}),
        ("reduce_only_false", {"reduce_only": False}),
        ("over_planned_qty_008", {"filled_qty": 0.08}),
        ("nan_filled_qty", {"filled_qty": float("nan")}),
        ("inf_filled_qty", {"filled_qty": float("inf")}),
        ("zero_filled_qty", {"filled_qty": 0.0}),
        ("neg_filled_qty", {"filled_qty": -0.04}),
        ("nan_avg_price", {"avg_price": float("nan")}),
        ("inf_avg_price", {"avg_price": float("inf")}),
        ("zero_avg_price", {"avg_price": 0.0}),
        ("neg_avg_price", {"avg_price": -10860.0}),
    ],
)
def test_a33_partial_recover_rejects_contradictory_broker_orders(tmp_path, monkeypatch, caplog, case_name, overrides):
    """A33: _partial_recover yolu R3 event dogrulamasiyla tam parite saglar; celiskili
    BrokerOrder yanitlarinda pozisyon/marjin/koruyucu emir/defter bozulmaz, guvenli blok +
    sayac + CRITICAL kayit uretilir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, f"a33_{case_name}", query_script=[])
    eng, fake, tid, cid, mid_ts = ctx["eng"], ctx["fake"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    try:
        pos_before = eng.state.get_position(tid)
        d1 = mid_ts + timedelta(minutes=15)

        bo_kwargs = dict(
            client_id=cid,
            pair="BTC/USDT",
            role="exit",
            order_side="sell",
            qty=0.04,
            trigger_price=None,
            reduce_only=True,
            status="filled",
            filled_qty=0.04,
            avg_price=10860.0,
            created_ts=d1,
            updated_ts=d1,
        )
        bo_kwargs.update(overrides)
        fake._script.append(BrokerOrder(**bo_kwargs))

        caplog.set_level(logging.CRITICAL, logger="engine")
        eng._exits(d1, {})

        pos_after = eng.state.get_position(tid)
        assert pos_after is not None and pos_after.status == "open"
        assert pos_after.qty == pytest.approx(pos_before.qty, abs=QTY_TOL)
        assert pos_after.margin == pytest.approx(pos_before.margin, abs=1e-9)
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "pending"
        assert eng.state.get_order(cid).status == "accepted"
        assert eng.ledger.list_closed_trades() == []
        assert fake.stop_orders == []
        assert fake.target_orders == []
        assert fake.cancel_calls == []
        assert "partial_reconcile_required" in eng.state.block_reasons()
        assert eng.counters().get("partial_recover_invalid", 0) == 1
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)
    finally:
        eng.shutdown("test_done")


# ================================================================== 3. A34: TERS BILDIRIM SIRASINDA FINANSAL BUTUNLUK
def _run_a34_order_scenario(
    tmp_path: Path,
    monkeypatch,
    name: str,
    *,
    side: str,
    close_kind: str,
    reversed_order: bool,
    restart_between: bool = False,
):
    """Kontrol A (partial once, final sonra) ve Kontrol B (final once, 2 sn sonra gecmis
    zaman damgali partial sonra) kosularini birebir ayni emir kimlikleri ve fiyatlarla calistirir."""
    ctx = _build_a29_engine(tmp_path, monkeypatch, name, side=side, query_script=[None, None])
    eng, fake, cfg, tid, cid_partial, mid_ts = (
        ctx["eng"], ctx["fake"], ctx["cfg"], ctx["tid"], ctx["cid"], ctx["mid_ts"]
    )
    d1 = mid_ts + timedelta(minutes=15)  # 06:15
    d2 = mid_ts + timedelta(minutes=30)  # 06:30
    t_partial = mid_ts + timedelta(minutes=35)  # 06:35
    t_close = mid_ts + timedelta(minutes=50)    # 06:50
    t_late_delivery = t_close + timedelta(seconds=2)

    p_part = 10860.0 if side == "long" else round(ctx["entry_px"] - 240.0, 2)
    fee_part = 0.2172
    if close_kind == "stop":
        p_final = ctx["stop_px"]
        reason = "stop"
        role = "stop"
        final_cid = ctx["orig_stop_cid"]
    else:
        p_final = ctx["target_px"]
        reason = "target"
        role = "target"
        final_cid = ctx["orig_target_cid"]
    fee_final = 0.25

    ev_partial = _partial_fill_event(
        cid_partial, t_partial, order_side=ctx["exit_order_side"],
        qty=0.04, price=p_part, fee=fee_part, reason="market", role="exit",
    )
    ev_final = _partial_fill_event(
        final_cid, t_close, order_side=ctx["exit_order_side"],
        qty=0.05, price=p_final, fee=fee_final, reason=reason, role=role,
    )

    try:
        eng._exits(d1, {})
        eng._exits(d2, {})
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "skipped"
        assert eng.state.get_order(cid_partial).status == "failed"

        if not reversed_order:
            # Kontrol A: partial once, stop/target sonra
            eng._handle_events([ev_partial], None, t_partial)
            assert eng.state.get_position(tid).status == "open"
            assert eng.state.get_position(tid).qty == pytest.approx(0.05, abs=QTY_TOL)
            # Gercek resize sonrasi yeni CID ya da ayni CID ile kapanis
            ev_final_a = _partial_fill_event(
                fake.stop_orders[-1].client_id if close_kind == "stop" else fake.target_orders[-1].client_id,
                t_close, order_side=ctx["exit_order_side"],
                qty=0.05, price=p_final, fee=fee_final, reason=reason, role=role,
            )
            eng._handle_events([ev_final_a], None, t_close)
            eng._post_commit()
            closed = [t for t in eng.ledger.list_closed_trades() if t.trade_id == tid]
            assert len(closed) == 1
            return {
                "trade": closed[0],
                "pos": eng.state.get_position(tid),
                "partial_kv": eng.state.kv_get(f"partial:{tid}"),
                "partial_order": eng.state.get_order(cid_partial),
                "blocks": eng.state.block_reasons(),
            }

        # Kontrol B: stop/target once, 2 sn sonra gecmis zaman damgali partial
        eng._handle_events([ev_final], None, t_close)
        eng._post_commit()

        # Ara durum dogrulamalari: pozisyon kapali, yanlis nihai Ledger satiri YOK, yeni giris bloklu
        pos_mid = eng.state.get_position(tid)
        assert pos_mid is not None and pos_mid.status == "closed"
        assert eng.state.open_positions() == []
        assert eng.ledger.list_closed_trades() == []
        assert "close_reconcile_pending" in eng.state.block_reasons()
        cp = eng.state.kv_get(f"close_pending:{tid}")
        assert isinstance(cp, dict) and cp.get("settled") is False

        active_eng = eng
        if restart_between:
            eng.shutdown("a34_restart_mid")
            eng.state.close()
            eng.ledger.close()
            active_eng = build_engine(cfg, clock=SimClock(t_late_delivery))
            active_eng.start()
            fake2 = _OfflineFakeLiveBroker(active_eng.broker, [])
            active_eng.broker = fake2
            active_eng.orders.broker = fake2
            assert "close_reconcile_pending" in active_eng.state.block_reasons()
            assert active_eng.ledger.list_closed_trades() == []

        try:
            active_eng._handle_events([ev_partial], None, t_late_delivery)
            active_eng._post_commit()

            # Cift teslim (hem partial hem final tekrar gelirse) idempotent yok sayilir
            active_eng._handle_events([ev_partial, ev_final], None, t_late_delivery + timedelta(seconds=2))
            active_eng._post_commit()

            closed = [t for t in active_eng.ledger.list_closed_trades() if t.trade_id == tid]
            assert len(closed) == 1
            assert active_eng.counters().get("duplicate_fill_ignored", 0) >= 2
            assert "close_reconcile_pending" not in active_eng.state.block_reasons()
            cp_done = active_eng.state.kv_get(f"close_pending:{tid}")
            assert isinstance(cp_done, dict) and cp_done.get("settled") is True
            return {
                "trade": closed[0],
                "pos": active_eng.state.get_position(tid),
                "partial_kv": active_eng.state.kv_get(f"partial:{tid}"),
                "partial_order": active_eng.state.get_order(cid_partial),
                "blocks": active_eng.state.block_reasons(),
            }
        finally:
            if restart_between:
                active_eng.shutdown("test_done")
    finally:
        if not restart_between:
            eng.shutdown("test_done")


@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize("close_kind", ["stop", "target"])
def test_a34_reversed_notification_order_matches_normal_order_financials(tmp_path, monkeypatch, side, close_kind):
    """A34 ana senaryo (long/short x stop/target): Kontrol A ve Kontrol B finansal sonuclari
    (exit_price, fee_exit, gross_pnl, realized_pnl, exit_reason) birebir esittir."""
    res_a = _run_a34_order_scenario(
        tmp_path / "ctrl_a", monkeypatch, f"a34_a_{side}_{close_kind}",
        side=side, close_kind=close_kind, reversed_order=False,
    )
    res_b = _run_a34_order_scenario(
        tmp_path / "ctrl_b", monkeypatch, f"a34_b_{side}_{close_kind}",
        side=side, close_kind=close_kind, reversed_order=True,
    )

    ta, tb = res_a["trade"], res_b["trade"]
    assert tb.exit_reason == ta.exit_reason
    assert tb.exit_price == pytest.approx(ta.exit_price, abs=1e-6)
    assert tb.fee_exit == pytest.approx(ta.fee_exit, abs=1e-6)
    assert tb.gross_pnl == pytest.approx(ta.gross_pnl, abs=PNL_TOL)
    assert tb.realized_pnl == pytest.approx(ta.realized_pnl, abs=PNL_TOL)
    assert res_b["pos"].status == "closed"
    assert res_b["partial_kv"]["state"] == "done"
    assert res_b["partial_order"].status == "filled"
    assert "close_reconcile_pending" not in res_b["blocks"]


def test_a34_reversed_order_survives_real_restart_and_double_delivery(tmp_path, monkeypatch):
    """A34: Stop bildirimi geldikten sonra gercek build_engine restart yapilir; restart sonrasi
    gecmis zaman damgali partial dolumu geldiginde tek seferde kesinlesir ve Kontrol A ile birebir eslesir."""
    res_a = _run_a34_order_scenario(
        tmp_path / "ctrl_a", monkeypatch, "a34_rst_a",
        side="long", close_kind="stop", reversed_order=False,
    )
    res_b = _run_a34_order_scenario(
        tmp_path / "ctrl_b", monkeypatch, "a34_rst_b",
        side="long", close_kind="stop", reversed_order=True, restart_between=True,
    )

    ta, tb = res_a["trade"], res_b["trade"]
    assert tb.exit_price == pytest.approx(ta.exit_price, abs=1e-6)
    assert tb.fee_exit == pytest.approx(ta.fee_exit, abs=1e-6)
    assert tb.gross_pnl == pytest.approx(ta.gross_pnl, abs=PNL_TOL)
    assert tb.realized_pnl == pytest.approx(ta.realized_pnl, abs=PNL_TOL)


def test_a34_full_qty_close_and_foreign_close_still_settle_immediately(tmp_path, monkeypatch):
    """A34: Kismi emir gercekten hic dolmayip stop tam 0.09 miktarla kapandiginda veya
    foreign_close geldiginde bekletme yapilmadan aninda kapanir."""
    ctx1 = _build_a29_engine(tmp_path / "full", monkeypatch, "a34_full_009", query_script=[None, None])
    eng1, _, tid1, _, mid_ts = ctx1["eng"], ctx1["fake"], ctx1["tid"], ctx1["cid"], ctx1["mid_ts"]
    try:
        eng1._exits(mid_ts + timedelta(minutes=15), {})
        eng1._exits(mid_ts + timedelta(minutes=30), {})
        t_close = mid_ts + timedelta(minutes=45)
        ev_full = _partial_fill_event(
            ctx1["orig_stop_cid"], t_close, order_side="sell", qty=0.09,
            price=ctx1["stop_px"], fee=0.30, reason="stop", role="stop",
        )
        eng1._handle_events([ev_full], None, t_close)
        eng1._post_commit()
        assert eng1.state.get_position(tid1).status == "closed"
        assert len(eng1.ledger.list_closed_trades()) == 1
        assert "close_reconcile_pending" not in eng1.state.block_reasons()
    finally:
        eng1.shutdown("test_done")

    ctx2 = _build_a29_engine(tmp_path / "fc", monkeypatch, "a34_fc", query_script=[None, None])
    eng2, _, tid2, _, mid_ts2 = ctx2["eng"], ctx2["fake"], ctx2["tid"], ctx2["cid"], ctx2["mid_ts"]
    try:
        eng2._exits(mid_ts2 + timedelta(minutes=15), {})
        eng2._exits(mid_ts2 + timedelta(minutes=30), {})
        t_close2 = mid_ts2 + timedelta(minutes=45)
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
        assert "close_reconcile_pending" not in eng2.state.block_reasons()
    finally:
        eng2.shutdown("test_done")
