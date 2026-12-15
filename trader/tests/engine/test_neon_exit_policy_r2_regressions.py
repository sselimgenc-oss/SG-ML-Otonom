"""FAZ 1 / GOREV 004B-2A-R2 — A26, A27, A28 ve A25 ek regresyon testleri.

Kapsam:
- A26: Ayni karar aninda (D) yeni giris engeli olustugunda sonraki pariteler ve ayni paritedeki
  sonraki adaylar guncel kapi durumuna uyar; blok oncesinde hukuken acilan emir iptal edilmez.
- A27: Sonlu olmayan (NaN, +inf, -inf) ve diger gecersiz planned_target degerleri (None, 0,
  negatif, girise esit, yanlis yon) LedgerValidationError veya ledger_errors uretmeden,
  gecerli fiyat uydurmadan mevcut nullable planned_target sozlesmesiyle tam 1 skipped karari
  olarak yazilir.
- A28: Cevrimdisi sahte canli broker ile ayni pozisyon, ayni pending CID ve ayni stratejik
  karar adiminda mukerrer _partial_recover sorgusu ve mukerrer partial_nf sayimi olusmaz;
  surum uyusmazliginda/bozuk politikada onceden gonderilmis kismi emir kurtarilirken yeni
  stratejik partial engellenir; kapanis oncesi (closing=True) recovery korunur.
- A25: default_exit_policies generator (lazy_error), property (property_lookup) ve Mapping
  iterasyon istisnalari dar sinirda ExitPolicyError('policy_provider_error') olarak sarmalanir;
  __cause__ korunur; KeyboardInterrupt/SystemExit yutulmaz; kismi resolver veya global legacy
  fallback olusmaz; gercek build_engine paper restart yolunda cokme olmaz.
"""
from __future__ import annotations

import logging
import math
import sys
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from trader_engine import engine as engine_mod
from trader_engine import position_manager as PM
from trader_engine.clock import SimClock
from trader_engine.engine import Engine, build_engine
from trader_engine.exit_policies import ExitPolicyError, ExitPolicyResolver, ExitPolicySpec
from trader_engine.strategies.neon_v1 import SETUPS as NEON_SETUPS, NeonV1Strateji
from trader_engine.strategy_runner import SignalFrame, SignalRow
from trader_engine.state import OrderRow
from trader_engine.types import BrokerOrder, Fill, OrderResult

REAL_STARTUP_GATE = True

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from neon_test_support import (  # noqa: E402
    init_fresh_neon_ledger,
    load_isolated_paper_config,
    make_1h_series,
)
from test_neon_position_lifecycle import (  # noqa: E402
    ACTIVE_END,
    ACTIVE_START,
    PNL_TOL,
    QTY_TOL,
    SIGNAL_CLOSE,
    SIGNAL_OPEN,
    _DirectionalSignalSource,
    _build_continuous_neon_1h_series,
    _write_store,
)
from test_neon_exit_policy_r1_regressions import (  # noqa: E402
    _MultiTfNeonStrategy,
    _build_a24_1h_series,
    _flat_series_offsets,
    _make_engine,
)


def _make_signal_row(
    *,
    pair: str,
    D: datetime,
    setup: str,
    side: str,
    entry: float,
    stop: float,
    target: float | None,
    version_id: int,
    atr_tf: float = 60.0,
    atr_4h: float = 120.0,
    tf: str = "1h",
    arm_id: str | None = None,
) -> SignalRow:
    rr = 2.0
    if target is not None and isinstance(target, (int, float)) and math.isfinite(target):
        denom = abs(entry - stop)
        if denom > 0:
            rr = round(abs(target - entry) / denom, 4)
    return SignalRow(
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
        rr=rr,
        stop_dist_atr=round(abs(entry - stop) / max(atr_tf, 1e-6), 4),
        atr_tf=atr_tf,
        atr_4h=atr_4h,
        atr_ratio=1.0,
        regime="trend_up" if side == "long" else "trend_down",
        rh=None,
        rl=None,
        rh_touches=0,
        rl_touches=0,
        ema_value=entry,
        body_ratio=0.7,
        wick_ratio=0.2,
        edge_dist_atr=0.2,
        pullback_ema=50,
        reasons=f"r2_test|{setup}",
        param_version_id=version_id,
        arm_id=arm_id or setup,
        tf=tf,
    )


class _MultiPairCandidateSource:
    """Belirli D aninda parite basina bir veya birden fazla aday (fr + extras) dondurur."""

    def __init__(self, inner, *, target_D: datetime, specs_by_pair: dict[str, list[dict]]):
        self._inner = inner
        self._target_D = target_D
        self._specs_by_pair = specs_by_pair

    def frame(self, pair: str, D: datetime, params, version_id: int) -> SignalFrame:
        specs = self._specs_by_pair.get(pair)
        if D == self._target_D and specs:
            frames = [
                SignalFrame(
                    pair=pair,
                    status="ok",
                    detail=None,
                    last=_make_signal_row(pair=pair, D=D, version_id=version_id, **sp),
                    table=None,
                )
                for sp in specs
            ]
            head = frames[0]
            return SignalFrame(
                pair=pair,
                status="ok",
                detail=None,
                last=head.last,
                table=None,
                extras=tuple(frames[1:]),
            )
        return SignalFrame(pair=pair, status="ok", detail=None, last=None, table=None)

    def exit_context(self, pair: str, pos, D: datetime):
        return self._inner.exit_context(pair, pos, D)


def _setup_two_pair_engine(tmp_path: Path, name: str):
    df_btc, p_btc = _flat_series_offsets(
        ACTIVE_END,
        [(0.0, 25.0, -25.0, 10.0) for _ in range(5)],
        base_price=10000.0,
    )
    df_xau = make_1h_series(ACTIVE_END, 1320, base_price=2800.0, drift_per_bar=0.05, bar_range=5.0)
    p_xau = float(df_xau.loc[SIGNAL_OPEN, "close"])
    db_path = _write_store(tmp_path, name=name, df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override={})
    init_fresh_neon_ledger(cfg)
    eng = build_engine(cfg, clock=SimClock(ACTIVE_START))
    return eng, cfg, p_btc, p_xau


def _spy_market_orders(eng: Engine) -> list:
    calls: list = []
    orig = eng.broker.market_order

    def spy(req):
        calls.append(req)
        return orig(req)

    eng.broker.market_order = spy
    return calls


# ================================================================== 1. A26: AYNI KARAR ANINDA GIRIS BLOGU
def test_a26_invalid_first_pair_blocks_valid_second_pair_at_same_decision_ts(tmp_path):
    """A26: Ayni D aninda XAU/USDT UNKNOWN_XX ilk aday olarak reddedilip entry_setup_undeclared
    blogu olusturdugunda ikinci parite BTC/USDT TREND_BAR_BRK market_order ALAMAZ."""
    eng, _, p_btc, _ = _setup_two_pair_engine(tmp_path, "a26_inv_first")
    try:
        eng.start()
        mkt_calls = _spy_market_orders(eng)
        eng._entry_order = lambda D, frames: ["XAU/USDT", "BTC/USDT"]
        eng.signals = _MultiPairCandidateSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            specs_by_pair={
                "XAU/USDT": [{
                    "setup": "UNKNOWN_XX", "side": "long",
                    "entry": 2866.0, "stop": 2816.0, "target": 2976.0,
                    "atr_tf": 16.0, "atr_4h": 32.0,
                }],
                "BTC/USDT": [{
                    "setup": "TREND_BAR_BRK", "side": "long",
                    "entry": p_btc, "stop": p_btc - 180.0, "target": p_btc + 400.0,
                    "atr_tf": 60.0, "atr_4h": 120.0,
                }],
            },
        )
        eng.run_range(ACTIVE_START, SIGNAL_CLOSE + timedelta(minutes=5), active_only=True)

        assert mkt_calls == [], f"A26 ihlali: blok aktifken market_order gonderildi: {mkt_calls}"
        assert eng.state.open_positions() == []
        assert eng.ledger.list_closed_trades() == []
        assert "entry_setup_undeclared" in eng.state.block_reasons()
        assert eng.counters()["entry_setup_undeclared"] == 1
        assert eng.counters()["entry_exit_policy_rejected"] == 1

        decs = eng.ledger.list_decisions()
        assert not any(d.final_action == "entered" for d in decs)
        xau_decs = [d for d in decs if d.pair == "XAU/USDT" and d.setup == "UNKNOWN_XX"]
        btc_decs = [d for d in decs if d.pair == "BTC/USDT" and d.setup == "TREND_BAR_BRK"]
        assert len(xau_decs) == 1 and xau_decs[0].final_action == "skipped"
        assert xau_decs[0].skip_reason == "entry_gate_closed"
        assert xau_decs[0].veto_reason == "gate:entry_setup_undeclared"
        assert len(btc_decs) == 1 and btc_decs[0].final_action == "skipped"
        assert btc_decs[0].skip_reason == "entry_gate_closed"
        assert "entry_setup_undeclared" in (btc_decs[0].veto_reason or "")
    finally:
        eng.shutdown("test_done")


def test_a26_valid_first_pair_enters_and_is_not_canceled_when_second_pair_is_invalid(tmp_path):
    """A26: Ilk parite (BTC/USDT) blok oncesinde hukuken girer; ikinci parite (XAU/USDT UNKNOWN_XX)
    reddedilip blok acar ancak ilk paritenin emri geriye donuk iptal edilmez."""
    eng, _, p_btc, _ = _setup_two_pair_engine(tmp_path, "a26_val_first")
    try:
        eng.start()
        mkt_calls = _spy_market_orders(eng)
        eng._entry_order = lambda D, frames: ["BTC/USDT", "XAU/USDT"]
        eng.signals = _MultiPairCandidateSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            specs_by_pair={
                "BTC/USDT": [{
                    "setup": "TREND_BAR_BRK", "side": "long",
                    "entry": p_btc, "stop": p_btc - 180.0, "target": p_btc + 400.0,
                    "atr_tf": 60.0, "atr_4h": 120.0,
                }],
                "XAU/USDT": [{
                    "setup": "UNKNOWN_XX", "side": "long",
                    "entry": 2866.0, "stop": 2816.0, "target": 2976.0,
                    "atr_tf": 16.0, "atr_4h": 32.0,
                }],
            },
        )
        eng.run_range(ACTIVE_START, SIGNAL_CLOSE + timedelta(minutes=5), active_only=True)

        assert [r.pair for r in mkt_calls if r.role == "entry"] == ["BTC/USDT"]
        opens = eng.state.open_positions()
        assert len(opens) == 1 and opens[0].pair == "BTC/USDT" and opens[0].setup == "TREND_BAR_BRK"
        assert any(o.role == "stop" and o.pair == "BTC/USDT" for o in eng.broker.open_orders())
        assert "entry_setup_undeclared" in eng.state.block_reasons()
        assert eng.counters()["entry_setup_undeclared"] == 1

        decs = eng.ledger.list_decisions()
        btc_decs = [d for d in decs if d.pair == "BTC/USDT" and d.setup == "TREND_BAR_BRK"]
        xau_decs = [d for d in decs if d.pair == "XAU/USDT" and d.setup == "UNKNOWN_XX"]
        assert len(btc_decs) == 1 and btc_decs[0].final_action == "entered"
        assert len(xau_decs) == 1 and xau_decs[0].final_action == "skipped"
        assert xau_decs[0].veto_reason == "gate:entry_setup_undeclared"
    finally:
        eng.shutdown("test_done")


def test_a26_two_valid_pairs_positive_control_both_enter(tmp_path):
    """A26 pozitif kontrol: Her iki parite de gecerli Neon kurulumuyla ayni D aninda sorunsuz girer."""
    eng, _, p_btc, p_xau = _setup_two_pair_engine(tmp_path, "a26_both_valid")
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
                    "entry": p_xau, "stop": p_xau - 50.0, "target": p_xau + 120.0,
                    "atr_tf": 16.0, "atr_4h": 32.0,
                }],
                "BTC/USDT": [{
                    "setup": "TREND_BAR_BRK", "side": "long",
                    "entry": p_btc, "stop": p_btc - 180.0, "target": p_btc + 400.0,
                    "atr_tf": 60.0, "atr_4h": 120.0,
                }],
            },
        )
        eng.run_range(ACTIVE_START, SIGNAL_CLOSE + timedelta(minutes=5), active_only=True)

        assert sorted(r.pair for r in mkt_calls if r.role == "entry") == ["BTC/USDT", "XAU/USDT"]
        assert sorted(p.pair for p in eng.state.open_positions()) == ["BTC/USDT", "XAU/USDT"]
        assert eng.state.block_reasons() == []
        assert eng.counters().get("entry_exit_policy_rejected", 0) == 0
    finally:
        eng.shutdown("test_done")


def test_a26_multiple_candidates_same_pair_second_candidate_blocked_after_first_rejection(tmp_path):
    """A26: Ayni paritede ilk aday politikasiz/bildirilmemis diye reddedilince ayni adimdaki
    ikinci gecerli aday giris yapamaz."""
    eng, _, p_btc, _ = _setup_two_pair_engine(tmp_path, "a26_same_pair_multi")
    try:
        eng.start()
        mkt_calls = _spy_market_orders(eng)
        eng.signals = _MultiPairCandidateSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            specs_by_pair={
                "BTC/USDT": [
                    {
                        "setup": "UNKNOWN_XX", "side": "long",
                        "entry": p_btc, "stop": p_btc - 180.0, "target": p_btc + 400.0,
                        "atr_tf": 60.0, "atr_4h": 120.0,
                    },
                    {
                        "setup": "TREND_BAR_BRK", "side": "long",
                        "entry": p_btc, "stop": p_btc - 180.0, "target": p_btc + 400.0,
                        "atr_tf": 60.0, "atr_4h": 120.0,
                    },
                ],
            },
        )
        eng.run_range(ACTIVE_START, SIGNAL_CLOSE + timedelta(minutes=5), active_only=True)

        assert mkt_calls == []
        assert eng.state.open_positions() == []
        assert "entry_setup_undeclared" in eng.state.block_reasons()
        assert eng.counters()["entry_setup_undeclared"] == 1
        assert not any(d.final_action == "entered" for d in eng.ledger.list_decisions())
    finally:
        eng.shutdown("test_done")


def test_a26_entry_target_invalid_on_first_pair_blocks_second_pair_at_same_ts(tmp_path):
    """A26: Ilk paritede entry_target_invalid blogu acildiginda ayni D anindaki ikinci parite giris yapamaz."""
    eng, _, p_btc, p_xau = _setup_two_pair_engine(tmp_path, "a26_tgt_inv_first")
    try:
        eng.start()
        mkt_calls = _spy_market_orders(eng)
        eng._entry_order = lambda D, frames: ["XAU/USDT", "BTC/USDT"]
        eng.signals = _MultiPairCandidateSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            specs_by_pair={
                "XAU/USDT": [{
                    "setup": "TREND_BAR_BRK", "side": "long",
                    "entry": p_xau, "stop": p_xau - 50.0, "target": float("nan"),
                    "atr_tf": 16.0, "atr_4h": 32.0,
                }],
                "BTC/USDT": [{
                    "setup": "TREND_BAR_BRK", "side": "long",
                    "entry": p_btc, "stop": p_btc - 180.0, "target": p_btc + 400.0,
                    "atr_tf": 60.0, "atr_4h": 120.0,
                }],
            },
        )
        eng.run_range(ACTIVE_START, SIGNAL_CLOSE + timedelta(minutes=5), active_only=True)

        assert mkt_calls == []
        assert eng.state.open_positions() == []
        assert "entry_target_invalid" in eng.state.block_reasons()
        assert eng.counters()["entry_target_invalid"] == 1
        assert eng.counters().get("ledger_errors", 0) == 0
        decs = eng.ledger.list_decisions()
        assert not any(d.final_action == "entered" for d in decs)
        xau_decs = [d for d in decs if d.pair == "XAU/USDT"]
        btc_decs = [d for d in decs if d.pair == "BTC/USDT"]
        assert len(xau_decs) == 1 and xau_decs[0].veto_reason == "gate:entry_target_invalid"
        assert len(btc_decs) == 1 and "entry_target_invalid" in (btc_decs[0].veto_reason or "")
    finally:
        eng.shutdown("test_done")


# ================================================================== 2. A27: SONLU OLMAYAN HEDEF VE LEDGER
@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize(
    "target_kind",
    ["none", "zero", "negative", "equal_entry", "wrong_dir", "nan", "pos_inf", "neg_inf"],
)
def test_a27_invalid_and_non_finite_planned_target_records_clean_skip_with_zero_ledger_errors(
    tmp_path, side, target_kind
):
    """A27: Long ve short yonlerinde None, 0, negatif, girise esit, yanlis yon, NaN, +inf, -inf
    planned_target degerleri ledger_errors=0 ile tam 1 skipped karari yazar."""
    df_btc, p0 = _flat_series_offsets(
        ACTIVE_END,
        [(0.0, 20.0, -20.0, 5.0) for _ in range(5)],
    )
    eng, _ = _make_engine(tmp_path, f"a27_{side}_{target_kind}", df_btc=df_btc, exit_modes_override={})
    try:
        eng.start()
        mkt_calls = _spy_market_orders(eng)
        stop_px = round(p0 - 180.0, 2) if side == "long" else round(p0 + 180.0, 2)
        entry_px = round(p0, 2)
        if target_kind == "none":
            bad_target = None
        elif target_kind == "zero":
            bad_target = 0.0
        elif target_kind == "negative":
            bad_target = -250.0
        elif target_kind == "equal_entry":
            bad_target = entry_px
        elif target_kind == "wrong_dir":
            bad_target = entry_px - 300.0 if side == "long" else entry_px + 300.0
        elif target_kind == "nan":
            bad_target = float("nan")
        elif target_kind == "pos_inf":
            bad_target = float("inf")
        else:
            bad_target = float("-inf")

        eng.signals = _MultiPairCandidateSource(
            eng.signals,
            target_D=SIGNAL_CLOSE,
            specs_by_pair={
                "BTC/USDT": [{
                    "setup": "TREND_BAR_BRK", "side": side,
                    "entry": entry_px, "stop": stop_px, "target": bad_target,
                    "atr_tf": 40.0, "atr_4h": 80.0,
                }],
            },
        )
        eng.run_range(ACTIVE_START, SIGNAL_CLOSE + timedelta(minutes=5), active_only=True)

        assert mkt_calls == []
        assert eng.state.open_positions() == []
        assert eng.ledger.list_closed_trades() == []
        assert eng.counters().get("ledger_errors", 0) == 0
        assert eng.counters()["entry_target_invalid"] == 1
        assert eng.counters()["entry_exit_policy_rejected"] == 1
        assert "entry_target_invalid" in eng.state.block_reasons()

        decs = [d for d in eng.ledger.list_decisions() if d.pair == "BTC/USDT"]
        assert len(decs) == 1, f"Tam 1 skipped karari bekleniyordu, gelen: {decs}"
        dec = decs[0]
        assert dec.final_action == "skipped"
        assert dec.skip_reason == "entry_gate_closed"
        assert dec.veto_reason == "gate:entry_target_invalid"
        assert not any(d.final_action == "entered" for d in eng.ledger.list_decisions())
        if target_kind in ("none", "nan", "pos_inf", "neg_inf"):
            assert dec.planned_target is None
    finally:
        eng.shutdown("test_done")


# ================================================================== 3. A28: KISMI EMIR CIFT SORGULAMA VE KURTARMA
class _OfflineFakeLiveBroker:
    """Cevrimdisi sahte canli broker: ag/API olmadan _partial_recover ve _exits yollarini sinamak icin."""

    is_simulated = False

    def __init__(self, inner_broker, query_script: list):
        self._inner = inner_broker
        self._script = list(query_script)
        self.query_calls: list[tuple[str, str]] = []
        self.cancel_calls: list[tuple[str, str]] = []
        self.stop_orders: list = []
        self.target_orders: list = []
        self.market_orders: list = []

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def query(self, pair: str, client_id: str):
        self.query_calls.append((pair, client_id))
        if not self._script:
            return None
        action = self._script.pop(0)
        if isinstance(action, BaseException):
            raise action
        return action

    def place_stop(self, req):
        self.stop_orders.append(req)
        return OrderResult(
            status="accepted",
            client_id=req.client_id,
            order_id="fake-s-" + req.client_id,
        )

    def place_target(self, req):
        self.target_orders.append(req)
        return OrderResult(
            status="accepted",
            client_id=req.client_id,
            order_id="fake-t-" + req.client_id,
        )

    def market_order(self, req):
        self.market_orders.append(req)
        return OrderResult(
            status="accepted",
            client_id=req.client_id,
            order_id="fake-m-" + req.client_id,
        )

    def cancel(self, pair: str, client_id: str):
        self.cancel_calls.append((pair, client_id))
        return True


def _build_a28_pending_engine(
    tmp_path: Path,
    monkeypatch,
    name: str,
    *,
    query_script: list,
    restart_version: str = "1.0",
    broken_policy: bool = False,
):
    """Gerçek multi-TF (15m/1h, target_mode=resting) Engine kurar, 1 acik pozisyon + pending kismi
    emir hazirlar ve cevrimdisi sahte canli broker (`is_paper=False`) baglar."""
    df_btc, p0 = _build_a24_1h_series()
    db_path = _write_store(tmp_path, name=name, df_btc=df_btc)
    modes_cfg = {"default": {"breakeven": {"trigger_r": 1.0, "offset_bps": 15.0}, "partial": {"trigger_r": 1.5, "frac": 0.5}}}
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path, exit_modes_override=modes_cfg)
    cfg = replace(cfg, target_mode="resting")
    init_fresh_neon_ledger(cfg)

    mid_ts = SIGNAL_CLOSE + timedelta(hours=1)  # 06:00 UTC

    # Faz 1: V1 pozisyon ac (05:00 -> 06:00)
    monkeypatch.setattr(engine_mod, "get_strategy", lambda *a, **kw: _MultiTfNeonStrategy(version="1.0"))
    eng1 = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng1.start()
        eng1.signals = _DirectionalSignalSource(
            eng1.signals,
            target_D=SIGNAL_CLOSE,
            setup="TREND_BAR_BRK",
            side="long",
            entry=p0,
            stop=p0 - 180.0,
            target=p0 + 540.0,
        )
        eng1.run_range(ACTIVE_START, mid_ts, active_only=True)
        pos = eng1.state.open_positions()[0]
        tid = int(pos.trade_id)
        init_qty = float(pos.qty)
        cid = f"trLx-partial-{tid}"
        if restart_version != "1.0":
            with eng1.state.tx():
                eng1.state.kv_set("strategy", f"strategy:neon_v1@{restart_version}")
    finally:
        eng1.shutdown("a28_prep")
        eng1.state.close()
        eng1.ledger.close()

    # Faz 2: Restart (istege bagli V2 veya bozuk politika) + cevrimdisi sahte canli broker
    class _BrokenMultiTfStrategy(_MultiTfNeonStrategy):
        def default_exit_policies(self):
            raise RuntimeError("a28_broken_policy")

    if broken_policy:
        monkeypatch.setattr(engine_mod, "get_strategy", lambda *a, **kw: _BrokenMultiTfStrategy(version=restart_version))
    else:
        monkeypatch.setattr(engine_mod, "get_strategy", lambda *a, **kw: _MultiTfNeonStrategy(version=restart_version))

    eng2 = build_engine(cfg, clock=SimClock(mid_ts))
    eng2.start()
    assert eng2._multi_tf is True
    with eng2.state.tx():
        eng2.state.kv_set(f"partial:{tid}", {"state": "pending", "cid": cid, "qty": 0.04})
        eng2.state.insert_order(OrderRow(
            client_id=cid, pair="BTC/USDT", role="exit", order_side="sell",
            qty=0.04, trigger_price=None, reduce_only=True, status="pending",
            signal_bar_close_ts=SIGNAL_CLOSE, seq=1, attempts=1, trade_id=tid,
            broker_order_id=None, detail="partial_test", created_ts=mid_ts, updated_ts=mid_ts,
        ))
    fake = _OfflineFakeLiveBroker(eng2.broker, query_script)
    eng2.broker = fake
    eng2.orders.broker = fake
    assert eng2.is_paper is False
    return eng2, fake, tid, cid, init_qty, p0, mid_ts


def _filled_partial_bo(cid: str, ts: datetime, *, qty: float = 0.04, price: float = 10860.0) -> BrokerOrder:
    return BrokerOrder(
        client_id=cid, pair="BTC/USDT", role="exit", order_side="sell",
        qty=qty, trigger_price=None, reduce_only=True, status="filled",
        filled_qty=qty, avg_price=price, created_ts=ts, updated_ts=ts,
    )


def _new_partial_bo(cid: str, ts: datetime, *, qty: float = 0.04) -> BrokerOrder:
    return BrokerOrder(
        client_id=cid, pair="BTC/USDT", role="exit", order_side="sell",
        qty=qty, trigger_price=None, reduce_only=True, status="new",
        filled_qty=0.0, avg_price=None, created_ts=ts, updated_ts=ts,
    )


def test_a28_single_15m_step_none_queries_once_and_keeps_pending_then_second_step_skips(tmp_path, monkeypatch):
    """A28 ana regresyon: 06:15 adiminda query->None ile yalniz 1 sorgu, partial_nf=1 ve pending
    korunur; bagimsiz 06:30 adiminda ikinci None ile partial_nf=2, skipped ve order=failed olur."""
    eng, fake, tid, cid, init_qty, _, mid_ts = _build_a28_pending_engine(
        tmp_path, monkeypatch, "a28_two_nones", query_script=[None, None]
    )
    try:
        d1 = mid_ts + timedelta(minutes=15)  # 06:15
        d2 = mid_ts + timedelta(minutes=30)  # 06:30

        eng._exits(d1, {})
        assert len(fake.query_calls) == 1
        assert eng.state.kv_get(f"partial_nf:{tid}") == 1
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "pending"
        assert eng.state.get_order(cid).status == "pending"

        eng._exits(d2, {})
        assert len(fake.query_calls) == 2
        assert eng.state.kv_get(f"partial_nf:{tid}") == 2
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "skipped"
        assert eng.state.get_order(cid).status == "failed"
        assert eng.state.get_position(tid).qty == pytest.approx(init_qty, abs=QTY_TOL)
    finally:
        eng.shutdown("test_done")


def test_a28_same_D_reevaluation_does_not_double_query_or_double_count_not_found(tmp_path, monkeypatch):
    """A28: Ayni D zaman damgasi tekrar degerlendirildiginde mukerrer sorgu/sayim olusmaz."""
    eng, fake, tid, cid, _, _, mid_ts = _build_a28_pending_engine(
        tmp_path, monkeypatch, "a28_same_d", query_script=[None, None]
    )
    try:
        d1 = mid_ts + timedelta(minutes=15)
        eng._exits(d1, {})
        eng._exits(d1, {})
        assert len(fake.query_calls) == 1
        assert eng.state.kv_get(f"partial_nf:{tid}") == 1
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "pending"
    finally:
        eng.shutdown("test_done")


def test_a28_none_then_filled_recovers_once_and_resizes_stop_and_target_without_double_fill(tmp_path, monkeypatch):
    """A28: Ilk adim None, sonraki adim filled -> recovery basarili, kalan stop/target miktari dogru,
    ikinci dolum veya mukerrer muhasebe olusmaz."""
    d2_ts = SIGNAL_CLOSE + timedelta(hours=1, minutes=30)
    eng, fake, tid, cid, init_qty, _, mid_ts = _build_a28_pending_engine(
        tmp_path, monkeypatch, "a28_none_then_filled", query_script=[None]
    )
    try:
        fake._script.append(_filled_partial_bo(cid, d2_ts, qty=0.04, price=10860.0))
        d1 = mid_ts + timedelta(minutes=15)
        d2 = mid_ts + timedelta(minutes=30)

        eng._exits(d1, {})
        assert len(fake.query_calls) == 1
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "pending"

        eng._exits(d2, {})
        assert len(fake.query_calls) == 2
        pk = eng.state.kv_get(f"partial:{tid}")
        assert pk["state"] == "done" and pk["qty"] == pytest.approx(0.04, abs=QTY_TOL)
        rem_qty = init_qty - 0.04
        assert eng.state.get_position(tid).qty == pytest.approx(rem_qty, abs=QTY_TOL)
        assert eng.counters()["partial_fills"] == 1
        assert eng.counters()["partial_recovered"] == 1
        assert fake.stop_orders and fake.stop_orders[-1].qty == pytest.approx(rem_qty, abs=QTY_TOL)
        assert fake.target_orders and fake.target_orders[-1].qty == pytest.approx(rem_qty, abs=QTY_TOL)

        # Sonraki adimda ve yinelenen Fill olayinda cift dolum muhasebesi olusmamali
        eng._exits(mid_ts + timedelta(minutes=45), {})
        assert len(fake.query_calls) == 2
        dup_fill = Fill(
            client_id=cid, pair="BTC/USDT", role="exit", order_side="sell",
            qty=0.04, price=10860.0, fee=0.2, ts=d2_ts, reason="market",
        )
        assert eng._partial_fill(eng.state.get_position(tid), dup_fill, eng.state.kv_get(f"partial:{tid}")) is False
        assert eng.state.get_position(tid).qty == pytest.approx(rem_qty, abs=QTY_TOL)
        assert eng.counters()["partial_fills"] == 1
    finally:
        eng.shutdown("test_done")


def test_a28_new_then_filled_and_transient_exception_then_filled(tmp_path, monkeypatch):
    """A28: Ilk adim 'new' sonra 'filled' VE gecici query exception sonra 'filled' senaryolari."""
    d1 = SIGNAL_CLOSE + timedelta(hours=1, minutes=15)
    d2 = SIGNAL_CLOSE + timedelta(hours=1, minutes=30)

    # 1) new -> filled
    eng1, fake1, tid1, cid1, init_qty1, _, _ = _build_a28_pending_engine(
        tmp_path / "c1", monkeypatch, "a28_new_filled", query_script=[]
    )
    try:
        fake1._script.extend([_new_partial_bo(cid1, d1), _filled_partial_bo(cid1, d2)])
        eng1._exits(d1, {})
        assert len(fake1.query_calls) == 1
        assert eng1.state.kv_get(f"partial_nf:{tid1}") is None
        assert eng1.state.kv_get(f"partial:{tid1}")["state"] == "pending"

        eng1._exits(d2, {})
        assert len(fake1.query_calls) == 2
        assert eng1.state.kv_get(f"partial:{tid1}")["state"] == "done"
        assert eng1.state.get_position(tid1).qty == pytest.approx(init_qty1 - 0.04, abs=QTY_TOL)
    finally:
        eng1.shutdown("test_done")

    # 2) transient exception -> filled
    eng2, fake2, tid2, cid2, init_qty2, _, _ = _build_a28_pending_engine(
        tmp_path / "c2", monkeypatch, "a28_exc_filled", query_script=[RuntimeError("net_blip")]
    )
    try:
        fake2._script.append(_filled_partial_bo(cid2, d2))
        eng2._exits(d1, {})
        assert len(fake2.query_calls) == 1
        assert eng2.counters()["partial_recover_query_failed"] == 1
        assert eng2.state.kv_get(f"partial_nf:{tid2}") is None
        assert eng2.state.kv_get(f"partial:{tid2}")["state"] == "pending"

        eng2._exits(d2, {})
        assert len(fake2.query_calls) == 2
        assert eng2.state.kv_get(f"partial:{tid2}")["state"] == "done"
        assert eng2.state.get_position(tid2).qty == pytest.approx(init_qty2 - 0.04, abs=QTY_TOL)
    finally:
        eng2.shutdown("test_done")


def test_a28_15m_intermediate_and_1h_close_each_query_once_per_step(tmp_path, monkeypatch):
    """A28: Hem 15m ara adiminda (06:15) hem 1h kapanisinda (07:00) her adimda en fazla 1 sorgu yapilir."""
    d_15m = SIGNAL_CLOSE + timedelta(hours=1, minutes=15)  # 06:15
    d_1h = SIGNAL_CLOSE + timedelta(hours=2)               # 07:00
    eng, fake, tid, cid, _, _, _ = _build_a28_pending_engine(
        tmp_path, monkeypatch, "a28_15m_and_1h", query_script=[]
    )
    try:
        fake._script.extend([_new_partial_bo(cid, d_15m), _new_partial_bo(cid, d_1h)])
        eng._exits(d_15m, {})
        assert len(fake.query_calls) == 1

        # 1h kapanisi icin ok frame vererek _exits icinden _modes_step(pos, Dx) yolunu da gecir
        ok_frame = SignalFrame(pair="BTC/USDT", status="ok", detail=None, last=None, table=None)
        eng._exits(d_1h, {"BTC/USDT": ok_frame})
        assert len(fake.query_calls) == 2
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "pending"
    finally:
        eng.shutdown("test_done")


@pytest.mark.parametrize(
    ("label", "restart_version", "broken_policy"),
    [
        ("version_mismatch", "2.0", False),
        ("broken_policy", "1.0", True),
    ],
)
def test_a28_version_mismatch_and_broken_policy_recover_pending_partial_but_block_new_strategic_partial(
    tmp_path, monkeypatch, label, restart_version, broken_policy
):
    """A28: Surum uyusmazliginda ve bozuk politikada onceden gonderilmis pending kismi emir
    kurtarilir ve kalan stop/target yeniden boyutlanir; yeni stratejik partial/BE ise engellenir."""
    d1 = SIGNAL_CLOSE + timedelta(hours=1, minutes=15)
    eng, fake, tid, cid, init_qty, _, _ = _build_a28_pending_engine(
        tmp_path, monkeypatch, f"a28_{label}",
        query_script=[],
        restart_version=restart_version,
        broken_policy=broken_policy,
    )
    try:
        fake._script.append(_filled_partial_bo(cid, d1, qty=0.04, price=10860.0))
        eng._exits(d1, {})

        assert len(fake.query_calls) == 1
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "done"
        rem_qty = init_qty - 0.04
        assert eng.state.get_position(tid).qty == pytest.approx(rem_qty, abs=QTY_TOL)
        assert fake.stop_orders and fake.stop_orders[-1].qty == pytest.approx(rem_qty, abs=QTY_TOL)
        assert fake.target_orders and fake.target_orders[-1].qty == pytest.approx(rem_qty, abs=QTY_TOL)
        assert eng.counters().get("partial_submitted", 0) == 0
        assert eng.counters().get("be_moves_15m", 0) == 0
        assert fake.market_orders == []
        expected_block = "exit_policy_invalid" if broken_policy else "exit_policy_version_mismatch"
        assert expected_block in eng.state.block_reasons()
    finally:
        eng.shutdown("test_done")


def test_a28_pre_close_recovery_still_queries_at_same_D_when_closing_true(tmp_path, monkeypatch):
    """A28: Kapanis oncesi (_partial_recover(..., closing=True)) ayni D aninda daha once sorgulanmis
    olsa bile atlanmaz; belirsiz kismi bacak kapanistan once cozumlenir."""
    d1 = SIGNAL_CLOSE + timedelta(hours=1, minutes=15)
    eng, fake, tid, cid, init_qty, _, _ = _build_a28_pending_engine(
        tmp_path, monkeypatch, "a28_pre_close", query_script=[]
    )
    try:
        fake._script.extend([_new_partial_bo(cid, d1), _filled_partial_bo(cid, d1, qty=0.04, price=10860.0)])
        eng._exits(d1, {})
        assert len(fake.query_calls) == 1
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "pending"

        # Kapanis oncesi recovery closing=True ile ayni adimda bile yeniden sorgular
        eng._partial_recover(eng.state.get_position(tid), closing=True)
        assert len(fake.query_calls) == 2
        assert eng.state.kv_get(f"partial:{tid}")["state"] == "done"
        assert eng.state.get_position(tid).qty == pytest.approx(init_qty - 0.04, abs=QTY_TOL)
    finally:
        eng.shutdown("test_done")


# ================================================================== 4. A25: GENERATOR, PROPERTY VE MAPPING ISTISNALARI
def test_a25_generator_lazy_error_and_mapping_iteration_error_wrapped_with_cause():
    """A25: Ilk gecerli kaydi yield ettikten sonra RuntimeError firlatan generator ve iterasyonunda
    hata veren Mapping, kismi resolver uretmeden ExitPolicyError('policy_provider_error') olarak sarmalanir."""
    info = NeonV1Strateji().info

    def _lazy_gen():
        yield ("TREND_BAR_BRK", ExitPolicySpec("target", None))
        raise RuntimeError("lazy_error")

    strat_gen = SimpleNamespace(info=info, default_exit_policies=_lazy_gen)
    with pytest.raises(ExitPolicyError) as ei1:
        ExitPolicyResolver.from_strategy(strat_gen, require_complete=True)
    assert ei1.value.code == "policy_provider_error"
    assert isinstance(ei1.value.__cause__, RuntimeError)
    assert "lazy_error" in str(ei1.value.__cause__)

    class _ExplodingMapping(Mapping):
        def __getitem__(self, k):
            raise RuntimeError("mapping_get_error")

        def __iter__(self):
            yield "TREND_BAR_BRK"
            raise RuntimeError("mapping_iter_error")

        def __len__(self):
            return 1

    strat_map = SimpleNamespace(info=info, default_exit_policies=lambda: _ExplodingMapping())
    with pytest.raises(ExitPolicyError) as ei2:
        ExitPolicyResolver.from_strategy(strat_map, require_complete=True)
    assert ei2.value.code == "policy_provider_error"
    assert isinstance(ei2.value.__cause__, RuntimeError)


def test_a25_property_lookup_exception_wrapped_and_base_exceptions_never_swallowed():
    """A25: default_exit_policies @property okunurken RuntimeError firlatirsa policy_provider_error
    olarak sarmalanir; KeyboardInterrupt ve SystemExit hicbir noktada yutulmaz."""
    info = NeonV1Strateji().info

    class _PropFailStrategy:
        def __init__(self, exc):
            self.info = info
            self._exc = exc

        @property
        def default_exit_policies(self):
            raise self._exc

    with pytest.raises(ExitPolicyError) as ei:
        ExitPolicyResolver.from_strategy(_PropFailStrategy(RuntimeError("property_lookup")), require_complete=True)
    assert ei.value.code == "policy_provider_error"
    assert isinstance(ei.value.__cause__, RuntimeError)
    assert "property_lookup" in str(ei.value.__cause__)

    for base_exc in (KeyboardInterrupt("kb_prop"), SystemExit(2)):
        with pytest.raises(type(base_exc)):
            ExitPolicyResolver.from_strategy(_PropFailStrategy(base_exc), require_complete=True)

        def _gen_base(exc=base_exc):
            yield ("TREND_BAR_BRK", ExitPolicySpec("target", None))
            raise exc

        with pytest.raises(type(base_exc)):
            ExitPolicyResolver.from_strategy(SimpleNamespace(info=info, default_exit_policies=_gen_base), require_complete=True)


@pytest.mark.parametrize("failure_kind", ["generator_lazy", "property_lookup"])
def test_a25_real_build_engine_paper_restart_handles_generator_and_property_errors(
    tmp_path, monkeypatch, caplog, failure_kind
):
    """A25 gercek build_engine paper restart testi (canli protect_first kaniti degil):
    generator lazy_error ve property_lookup hatalarinda build_engine cokmez, kismi resolver veya
    global legacy fallback olusmaz, exit_policy_invalid acilir, CRITICAL log yazilir, acik
    pozisyon stopu korunur ve manuel kapanis calisir."""
    df_btc, _ = _build_continuous_neon_1h_series(gap_drop=0.0)
    db_path = _write_store(tmp_path, name=f"a25_r2_{failure_kind}", df_btc=df_btc)
    cfg = load_isolated_paper_config(tmp_path, market_db=db_path)
    init_fresh_neon_ledger(cfg)

    mid_ts = SIGNAL_CLOSE + timedelta(hours=1)
    eng1 = build_engine(cfg, clock=SimClock(ACTIVE_START))
    try:
        eng1.start()
        eng1.run_range(ACTIVE_START, mid_ts, active_only=True)
        assert len(eng1.state.open_positions()) == 1
        open_tid = eng1.state.open_positions()[0].trade_id
    finally:
        eng1.shutdown("a25_r2_prep")
        eng1.state.close()
        eng1.ledger.close()

    if failure_kind == "generator_lazy":
        def _lazy_provider(self):
            yield ("TREND_BAR_BRK", ExitPolicySpec("target", None))
            raise RuntimeError("lazy_error")

        monkeypatch.setattr(NeonV1Strateji, "default_exit_policies", _lazy_provider)
        expected_msg = "lazy_error"
    else:
        @property
        def _prop_provider(self):
            raise RuntimeError("property_lookup")

        monkeypatch.setattr(NeonV1Strateji, "default_exit_policies", _prop_provider)
        expected_msg = "property_lookup"

    caplog.set_level(logging.CRITICAL, logger="engine")
    eng2 = build_engine(cfg, clock=SimClock(mid_ts))
    try:
        assert eng2._exit_policy_error is not None
        assert eng2._exit_policy_error.code == "policy_provider_error"
        assert isinstance(eng2._exit_policy_error.__cause__, RuntimeError)
        assert expected_msg in str(eng2._exit_policy_error.__cause__)
        # Kismi resolver veya global legacy fallback olusmamis olmali
        assert len(eng2.exit_policies) == 0
        assert eng2.exit_policies.get("TREND_BAR_BRK") is None
        assert eng2.exit_policies.get("R1") is None
        for ns in NEON_SETUPS:
            assert PM.exit_mode_of(ns) is None

        eng2.start()
        assert "exit_policy_invalid" in eng2.state.block_reasons()
        assert any(r.levelno >= logging.CRITICAL for r in caplog.records)

        # Acik pozisyon koruyucu stopu brokerda korunur
        eng2.run_range(mid_ts, mid_ts + timedelta(hours=1), active_only=True)
        still_open = [p for p in eng2.state.open_positions() if p.trade_id == open_tid]
        assert len(still_open) == 1
        assert any(o.role == "stop" and o.pair == "BTC/USDT" for o in eng2.broker.open_orders())

        # Manuel kapanis calisir
        eng2._submit_exit(still_open[0], "manual", mid_ts + timedelta(hours=1), quote=False)
        eng2.run_range(mid_ts + timedelta(hours=1), mid_ts + timedelta(hours=1, minutes=5), active_only=True)
        assert eng2.state.open_positions() == []
        closed = [t for t in eng2.ledger.list_closed_trades() if t.trade_id == open_tid]
        assert len(closed) == 1 and closed[0].exit_reason == "manual"
    finally:
        eng2.shutdown("test_done")
