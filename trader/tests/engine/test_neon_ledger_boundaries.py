"""GOREV 003 — Ledger setup kodu sinir ve geriye donuk uyumluluk testleri.

002B kapsamindaki dogrulanmis 7 test dosyasina dokunmadan, A01 + R07 duzeltmesinin
tum sinir kosullarini, eski/yeni bicim kurallarini, string disi reddi, tam metin
eslesmesini, sessiz donusum yapilmadigini, filtreli sorgulari, idempotency,
LedgerConflictError ve arm_id korunumunu dogrular.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from trader_core import ledger as L


_TS = datetime(2026, 3, 11, 6, 0, tzinfo=timezone.utc)


def _open_ledger(tmp_path: Path, name: str = "bounds.db") -> L.Ledger:
    db = tmp_path / name
    led = L.Ledger(db, bot="learner", clock=lambda: datetime(2026, 3, 11, 12, 0, tzinfo=timezone.utc))
    led.init_params(
        {
            "range_width_atr": 4.0,
            "vol_ratio_max": 1.6,
            "edge_zone_atr": 0.25,
            "pullback_ema": 20,
            "stop_buffer_atr": 0.3,
            "trail_atr": 3.0,
            "range_target_frac": 0.8,
            "rr_min": 1.5,
            "trigger_tf": "1h",
        },
        reason="gorev003_boundary_test",
    )
    return led


def _make_decision(
    setup: str,
    *,
    bar_close_ts: datetime = _TS,
    final_action: str = "entered",
    skip_reason: str | None = None,
    planned_target: float | None = 10200.0,
    arm_id: str | None = None,
) -> L.DecisionEvent:
    is_enter = final_action == "entered"
    if setup == "T1":
        planned_target = None
    return L.DecisionEvent(
        bar_close_ts=bar_close_ts,
        trigger_tf="1h",
        pair="BTC/USDT",
        side="long",
        setup=setup,
        regime="trend_up",
        atr_ratio=1.1,
        rh=None,
        rl=None,
        rh_touches=0,
        rl_touches=0,
        features={"atr_tf": 15.0, "atr_4h": 40.0, "stop_dist_atr": 2.0, "src": "neon_v1"},
        planned_entry=10000.0,
        planned_stop=9900.0,
        planned_target=planned_target,
        param_version_id=1,
        veto_status="allowed" if is_enter else "not_evaluated",
        veto_reason=None,
        risk_allowed=is_enter,
        risk_reason="ok" if is_enter else "risk_denied",
        size_qty=0.1 if is_enter else None,
        size_notional=1000.0 if is_enter else None,
        size_margin=333.33 if is_enter else None,
        size_risk_amount=10.0 if is_enter else None,
        leverage=3 if is_enter else None,
        final_action=final_action,
        skip_reason=skip_reason,
        arm_id=arm_id,
    )


VALID_SETUPS = [
    # Yeni aciklayici bicim (alt cizgili, 2..19 karakter)
    "BEAR_TRAP",
    "ATR_ASYM_REV",
    "TREND_BAR_BRK",
    "DARVAS_BRK",
    "EMA_20",
    "A_B",
    "A_1",
    "A_12345678901234567",   # 19 karakter (ust sinir)
    "A_B_C_D_E_F_G_H_I_J",   # 19 karakter, coklu tek alt cizgi
    # Eski bicim (2..8 alfanumerik + istege bagli -2..10 alfanumerik)
    "T1",
    "R1",
    "TF1",
    "A1",
    "ABCD1234",              # 8 karakter duz kod ust siniri
    "MF1-YUTAN",
    "ABCDEFGH-1234567890",   # 8 + 1 + 10 = 19 karakter eski ust sinir
]

INVALID_STR_SETUPS = [
    "ABCDEFGHI",             # 9 karakter duz kod (eski 8 siniri genisletilemez)
    "BEAR_TRAP\n",           # sonda newline
    "T1\n",                  # eski kod + sonda newline (R07)
    "MF1-YUTAN\n",           # eski tireli kod + sonda newline (R07)
    "T1\r\n",                # CRLF
    "_BEAR_TRAP",            # basta alt cizgi
    "BEAR_TRAP_",            # sonda alt cizgi
    "BEAR__TRAP",            # art arda alt cizgi
    "BEAR-TRAP_V2",          # tire ve alt cizgi birlikte
    "BEAR_TRAP-V2",          # alt cizgi ve tire birlikte
    "bear_trap",             # kucuk harf
    "Bear_Trap",             # karisik harf
    "t1",                    # kucuk harf eski kod
    "ÇIKIŞ_TEST",            # ASCII disi Turkce karakterler
    "A_123456789012345678",  # 20 karakter (19 ust sinirini asiyor)
    "ABCDEFGH-12345678901",  # 20 karakter (tire sonrasi 11)
    "A",                     # 1 karakter
    "A_",                    # sonda alt cizgi (2 karakter)
    "_A",                    # basta alt cizgi (2 karakter)
    "__",                    # yalniz alt cizgi
    "1_AB",                  # rakamla basliyor
    "1A",                    # rakamla basliyor (eski)
    "T1-A",                  # tire sonrasi 1 karakter (<2)
    "A-BC",                  # tire oncesi 1 karakter (<2)
    " BEAR_TRAP",            # basta bosluk (sessiz strip olmamali)
    "BEAR_TRAP ",            # sonda bosluk (sessiz strip olmamali)
    " T1",                   # basta bosluk
    "T1 ",                   # sonda bosluk
    "",                      # bos string
    "   ",                   # yalniz bosluk
]

INVALID_NON_STR_SETUPS = [
    None,
    123,
    45.6,
    True,
    False,
    b"BEAR_TRAP",
    b"T1",
    ["T1"],
    {"setup": "T1"},
]


@pytest.mark.parametrize("code", VALID_SETUPS)
def test_valid_setup_codes_exact_match_and_no_mutation(code):
    assert L._SETUP_RE.fullmatch(code) is not None
    assert L._SETUP_RE.match(code) is not None
    returned = L._setup_code(code)
    assert returned == code
    assert type(returned) is str


@pytest.mark.parametrize("bad", INVALID_STR_SETUPS)
def test_invalid_string_setup_codes_rejected_by_regex_and_helper(bad):
    assert L._SETUP_RE.fullmatch(bad) is None
    assert L._SETUP_RE.match(bad) is None
    with pytest.raises(L.LedgerValidationError):
        L._setup_code(bad)


@pytest.mark.parametrize("bad", INVALID_NON_STR_SETUPS)
def test_non_string_setup_codes_rejected(bad):
    with pytest.raises(L.LedgerValidationError):
        L._setup_code(bad)


@pytest.mark.parametrize("code", VALID_SETUPS)
def test_valid_setup_codes_roundtrip_and_filtered_query_in_ledger(tmp_path, code):
    led = _open_ledger(tmp_path, name=f"ok_{len(code)}_{abs(hash(code)) % 100000}.db")
    try:
        arm_id = f"{code}:1h"
        did = led.record_decision(_make_decision(code, arm_id=arm_id))
        assert isinstance(did, int) and did > 0

        # Idempotency: ayni karar tekrar yazildiginda ayni id doner
        did_again = led.record_decision(_make_decision(code, arm_id=arm_id))
        assert did_again == did

        # LedgerConflictError: ayni anahtarla farkli planned_stop cakisma firlatir
        conflict_ev = _make_decision(code, arm_id=arm_id)
        conflict_ev = L.DecisionEvent(**{**conflict_ev.__dict__, "planned_stop": 9850.0})
        with pytest.raises(L.LedgerConflictError):
            led.record_decision(conflict_ev)

        # Filtreli sorgular
        decs = led.list_decisions(setup=code)
        assert len(decs) == 1
        assert decs[0].id == did
        assert decs[0].setup == code
        assert decs[0].arm_id == arm_id
        assert led.count_closed_trades(version_id=1, setup=code) == 0
    finally:
        led.close()


@pytest.mark.parametrize("bad", INVALID_STR_SETUPS + INVALID_NON_STR_SETUPS)
def test_invalid_setup_codes_rejected_by_filtered_queries_and_record_decision(tmp_path, bad):
    led = _open_ledger(tmp_path, name="invalid.db")
    try:
        with pytest.raises(L.LedgerValidationError):
            led.record_decision(_make_decision(bad))  # type: ignore[arg-type]
        if bad is not None:
            with pytest.raises(L.LedgerValidationError):
                led.list_decisions(setup=bad)  # type: ignore[arg-type]
            with pytest.raises(L.LedgerValidationError):
                led.count_closed_trades(version_id=1, setup=bad)  # type: ignore[arg-type]
    finally:
        led.close()


def test_sqlite_schema_version_unchanged(tmp_path):
    """SQLite sema surumu (8) ve migration degismedi."""
    led = _open_ledger(tmp_path, name="schema.db")
    db_path = tmp_path / "schema.db"
    try:
        assert L.SCHEMA_VERSION == 8
    finally:
        led.close()
    with sqlite3.connect(db_path) as con:
        ver = con.execute("PRAGMA user_version").fetchone()[0]
        assert ver == 8
