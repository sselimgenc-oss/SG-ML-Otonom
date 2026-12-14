"""T01 (A01, R07) — Neon V1 kurulum adlarinin gercek Ledger.record_decision sozlesmesi.

Parametrik olarak 4 Neon kurulumunun (BEAR_TRAP, ATR_ASYM_REV, TREND_BAR_BRK, DARVAS_BRK)
entered/skipped kayit, sorgu, yeniden acilis kaliciligi ve idempotency davranislarini;
ayrica eski gecerli kodlarin kabulunu, sinir uzunluklarini, setup filtreli list_decisions
sorgusunu, ayni anahtarda farkli icerik reddini ve satir sonu dahil gecersiz kodlarin reddini sinar.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from trader_core.ledger import DecisionEvent, Ledger, LedgerConflictError, LedgerValidationError

from neon_test_support import NEON_SETUPS, default_signal_params_dict

T0 = datetime(2026, 3, 11, 1, 0, tzinfo=timezone.utc)
T1 = datetime(2026, 3, 11, 2, 0, tzinfo=timezone.utc)


def _open_initialized_ledger(db_path, *, clock_ts: datetime = T0) -> tuple[Ledger, int]:
    led = Ledger(db_path, bot="learner", clock=lambda: clock_ts)
    vid = led.init_params(default_signal_params_dict(), reason="strategy:neon_v1@1.0")
    return led, vid


def _make_decision_event(
    setup: str,
    version_id: int,
    *,
    final_action: str = "entered",
    bar_close_ts: datetime = T0,
    pair: str = "BTC/USDT",
    planned_target: float | None = 10125.0,
    planned_stop: float = 9950.0,
    arm_id: str | None = "__SAME__",
) -> DecisionEvent:
    is_entered = final_action == "entered"
    return DecisionEvent(
        bar_close_ts=bar_close_ts,
        trigger_tf="1h",
        pair=pair,
        side="long",
        setup=setup,
        regime="trend_up",
        atr_ratio=1.0,
        rh=None,
        rl=None,
        rh_touches=0,
        rl_touches=0,
        features={
            "atr_tf": 15.0,
            "atr_4h": 40.0,
            "stop_dist_atr": 2.0,
            "src": "neon_v1",
        },
        planned_entry=10000.0,
        planned_stop=planned_stop,
        planned_target=planned_target,
        param_version_id=version_id,
        veto_status="allowed",
        veto_reason=None,
        risk_allowed=is_entered,
        risk_reason=None if is_entered else "test_skip",
        size_qty=0.1 if is_entered else None,
        size_notional=1000.0 if is_entered else None,
        size_margin=200.0 if is_entered else None,
        size_risk_amount=5.0 if is_entered else None,
        leverage=5 if is_entered else None,
        final_action=final_action,
        skip_reason=None if is_entered else "risk_denied",
        arm_id=setup if arm_id == "__SAME__" else arm_id,
    )


def test_neon_setup_lengths_fit_sqlite_schema_check():
    """SQLite DDL v5 CHECK (length(setup) BETWEEN 2 AND 19) sinirini gozlemler."""
    for setup in NEON_SETUPS:
        assert 2 <= len(setup) <= 19, f"{setup} SQLite 2-19 uzunluk siniri disinda"


@pytest.mark.parametrize("setup", NEON_SETUPS)
@pytest.mark.parametrize("final_action", ["entered", "skipped"])
def test_neon_setup_record_decision_roundtrip_and_reopen(tmp_path, setup, final_action):
    """A01: Neon kurulum adi gercek record_decision ile kabul edilmeli, sorguda ve yeniden acilista korunmali."""
    db_path = tmp_path / f"ledger_{setup}_{final_action}.sqlite"
    led, vid = _open_initialized_ledger(db_path)
    try:
        ev = _make_decision_event(setup, vid, final_action=final_action)
        did = led.record_decision(ev)
        rec = led.get_decision(did)
        assert rec is not None
        assert rec.setup == setup
        assert rec.final_action == final_action

        listed = led.list_decisions(setup=setup)
        assert len(listed) == 1
        assert listed[0].setup == setup
    finally:
        led.close()

    led2 = Ledger(db_path, bot="learner", clock=lambda: T1)
    try:
        rec2 = led2.get_decision(did)
        assert rec2 is not None
        assert rec2.setup == setup
        assert rec2.final_action == final_action
    finally:
        led2.close()


@pytest.mark.parametrize("setup", NEON_SETUPS)
def test_neon_setup_record_decision_idempotency(tmp_path, setup):
    """A01: Ayni Neon karari tekrar yazildiginda idempotency sozlesmesi korunmali."""
    db_path = tmp_path / f"ledger_idem_{setup}.sqlite"
    led, vid = _open_initialized_ledger(db_path)
    try:
        ev = _make_decision_event(setup, vid, final_action="entered")
        id1 = led.record_decision(ev)
        id2 = led.record_decision(ev)
        assert id1 == id2
        assert len(led.list_decisions(setup=setup)) == 1
    finally:
        led.close()


@pytest.mark.parametrize(
    "legacy_setup,planned_target",
    [
        ("T1", None),
        ("R1", 10125.0),
        ("TF1", 10125.0),
        ("MF1-YUTAN", 10125.0),
        ("A1", 10125.0),          # 2 karakter alt sinir
        ("ABCD1234", 10125.0),    # 8 karakter eski ust sinir
        ("A1-BCDEFGHI", 10125.0), # gecerli AILE-FORMASYON kodu
    ],
)
def test_legacy_and_boundary_valid_setup_codes_accepted(tmp_path, legacy_setup, planned_target):
    """R07 kontrol: Mevcut gecerli eski ve sinir kurulum kodlari record_decision ile kabul edilmeli."""
    db_path = tmp_path / f"ledger_legacy_{legacy_setup}.sqlite"
    led, vid = _open_initialized_ledger(db_path)
    try:
        ev = _make_decision_event(
            legacy_setup,
            vid,
            final_action="entered",
            planned_target=planned_target,
        )
        did = led.record_decision(ev)
        rec = led.get_decision(did)
        assert rec is not None
        assert rec.setup == legacy_setup
    finally:
        led.close()


def test_list_decisions_filters_by_setup_and_detects_key_conflict(tmp_path):
    """R07 kontrol: setup filtreli list_decisions, ayni karar idempotency ve ayni anahtarda farkli icerik reddi."""
    db_path = tmp_path / "ledger_filter_and_conflict.sqlite"
    led, vid = _open_initialized_ledger(db_path, clock_ts=T1)
    try:
        ev_r1 = _make_decision_event("R1", vid, final_action="entered", bar_close_ts=T0, pair="BTC/USDT")
        ev_tf1 = _make_decision_event("TF1", vid, final_action="entered", bar_close_ts=T1, pair="BTC/USDT")
        id_r1 = led.record_decision(ev_r1)
        id_tf1 = led.record_decision(ev_tf1)
        assert id_r1 != id_tf1

        # Ayni karar tekrari -> idempotent
        assert led.record_decision(ev_r1) == id_r1

        # Ayni karar anahtarinda (bar_close_ts, trigger_tf, pair, side) farkli icerik -> reddedilmeli
        ev_r1_conflict = _make_decision_event(
            "R1", vid, final_action="entered", bar_close_ts=T0, pair="BTC/USDT", planned_stop=9920.0
        )
        with pytest.raises(LedgerConflictError):
            led.record_decision(ev_r1_conflict)

        # setup filtresi yalniz ilgili kurulumu dondurmeli
        only_r1 = led.list_decisions(setup="R1")
        only_tf1 = led.list_decisions(setup="TF1")
        assert [d.id for d in only_r1] == [id_r1]
        assert [d.id for d in only_tf1] == [id_tf1]
        assert led.list_decisions(setup="MF1-YUTAN") == []
    finally:
        led.close()


@pytest.mark.parametrize(
    "bad_setup",
    [
        "",
        "A",
        "   ",
        "bear_trap",
        "BEAR TRAP",
        "BEAR;DROP",
        "BEAR\nTRAP",
        "BEAR\x00TRAP",
        "BEAR\tTRAP",
        "T1\n",
        "R1\r\n",
        "MF1-YUTAN\n",
        "BEAR_TRAP\n",
        "_BEAR_TRAP",
        "BEAR_TRAP_",
        "BEAR__TRAP",
        "123_BAD",
        "A" * 20,
        "VERY_LONG_NEON_SETUP_NAME_OVER_LIMIT",
        "T1--BAD",
        "-T1",
    ],
)
def test_invalid_setup_codes_rejected_by_record_decision(tmp_path, bad_setup):
    """R07: Bos, kontrol/satir-sonu karakterli (T1\\n, MF1-YUTAN\\n dahil), hatali alt cizgili ve >=20 uzunlukta adlar reddedilmeli."""
    db_path = tmp_path / "ledger_invalid.sqlite"
    led, vid = _open_initialized_ledger(db_path)
    try:
        ev = _make_decision_event(
            bad_setup,
            vid,
            final_action="skipped",
            planned_target=None,
            arm_id=None,
        )
        with pytest.raises(LedgerValidationError, match="setup"):
            led.record_decision(ev)
    finally:
        led.close()
