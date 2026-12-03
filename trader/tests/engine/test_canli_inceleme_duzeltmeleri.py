"""23.11 canli = kagit: bagimsiz inceleme duzeltmeleri. (1) canli TF-kapanisi telafisi, (2) optional cift position_risk reddi acilisi
durdurmaz."""
from __future__ import annotations

from datetime import timezone
from types import SimpleNamespace
from decimal import Decimal

import pytest
import test_canli_kagit_parite as P
import test_live_broker_impl_smoke as LB
from trader_engine.brokers.binance_futures import LiveBroker
from trader_engine.errors import EngineExit
from trader_engine.exchange.binance_rest import ExchangeReject
from trader_engine.strategy_runner import SignalFrame

UTC = timezone.utc


# ----------------------------------------------------------------------------------------------- 1. canli TF telafisi
class _Sig:
    def __init__(self):
        self.frames = []

    def frame(self, pair, D, params, vid):
        self.frames.append(D)
        return SignalFrame(pair=pair, status="ok", detail=None, last=None, table=None)

    def exit_context(self, pair, pos, D):
        return SimpleNamespace(bar_close_ts=D, last_close=1.0)


def _pos(tf, sig_ts, tid=1):
    return SimpleNamespace(trade_id=tid, status="open", pair="BTC/USDT", trigger_tf=tf, signal_bar_close_ts=sig_ts, setup="T1")


def _catchup_engine(tmp_path, pos_list):
    cfg, eng = P._live_engine(tmp_path)
    assert eng._multi_tf
    sig, exits = _Sig(), []
    eng.signals = sig
    eng._frame_params = lambda: None
    eng.state.open_positions = lambda: pos_list
    eng.strategy.exit_policy = lambda: SimpleNamespace(
        evaluate=lambda pos, ctx: SimpleNamespace(kind="exit", reason="time_stop"))
    eng._submit_exit = lambda pos, reason, D, quote=False: exits.append((pos.trade_id, reason, D))
    return eng, sig, exits






# ----------------------------------------------------------------------------------------------- 2. optional position_risk
def _broker_with(optional, *, held_doge=False, reject_core=False):
    b0, ex, clock = LB.build(startup=False)
    if held_doge:
        ex.pos["DOGEUSDT"] = {"amt": Decimal("5"), "entry": Decimal("1"), "upd": 0}
    real = b0._rest.position_risk

    def pr(symbol=None, **kw):
        if symbol == "DOGEUSDT" or (reject_core and symbol == "XRPUSDT"):
            raise ExchangeReject("invalid symbol", code=-1121, http=400, msg="Invalid symbol.")
        return real(symbol, **kw)
    b0._rest.position_risk = pr
    b = LiveBroker(b0._live, "testnet", 3, [LB.XRP, LB.DOGE], b0._rest, clock, 0.0005, environ=None, optional_pairs=optional)
    return b


def test_optional_cift_position_risk_reddi_acilisi_durdurmaz_ve_cift_hazirlanmaz(caplog):
    b = _broker_with((LB.DOGE,))
    b.startup_check()                                                  # EngineExit YOK
    assert LB.XRP in b._prepared and LB.DOGE not in b._prepared      # TradFi cift hazirlanmadi: giris yok
    assert b._ctr["optional_position_risk_failed"] == 1
    assert any("optional_position_risk_failed:DOGE" in r.getMessage() for r in caplog.records)


def test_optional_cift_acik_pozisyonu_varsa_sessiz_atlanmaz_critical(caplog):
    import logging
    b = _broker_with((LB.DOGE,), held_doge=True)
    with caplog.at_level(logging.WARNING):
        b.startup_check()
    recs = [r for r in caplog.records if "optional_position_risk_failed:DOGE" in r.getMessage()]
    assert recs and recs[0].levelno == logging.CRITICAL and "held=True" in recs[0].getMessage()
    assert LB.DOGE not in b._prepared


def test_cekirdek_cift_position_risk_reddi_eskisi_gibi_fail_closed():
    b = _broker_with((LB.DOGE,), reject_core=True)                    # XRP optional degil
    with pytest.raises(EngineExit) as ei:
        b.startup_check()
    assert ei.value.code == 8
    b2 = _broker_with(())                                              # DOGE optional degilken de fail-closed
    with pytest.raises(EngineExit):
        b2.startup_check()


def test_build_live_broker_optional_pairs_gecirir():
    src = (P.ROOT / "src" / "trader_engine" / "engine.py").read_text(encoding="utf-8")
    assert "optional_pairs=cfg.optional_pairs" in src

