"""Evren Asama 2: yapilandirmada emekli (`retired_pairs`) ciftin acik KAGIT pozisyonlari baslangicta piyasadan kapatilir (tek seferlik,
idempotent); canlida otomatik kapatma YOK. Diger ciftlere dokunulmaz; kapanis normal `_submit_exit` yolundan gider."""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_engine_04_spec import mkpos, put_pos  # noqa: E402

from trader_engine import engine as E  # noqa: E402
from trader_engine.state import StateStore  # noqa: E402


def _engine(state, submit):
    eng = object.__new__(E.Engine)
    eng.state = state
    eng._c = Counter()
    eng._submit_exit = submit
    return eng


def _emekli_engine(st, submit, paper):
    eng = _engine(st, submit)
    eng.cfg = type("Cfg", (), {"retired_pairs": ("BZ/USDT", "META/USDT"), "arms": ()})()
    eng.broker = type("Br", (), {"is_simulated": paper})()
    return eng


def _emekli_state():
    st = StateStore(":memory:", bot="learner")
    put_pos(st, mkpos(trade_id=1, pair="BZ/USDT", setup="T1", trigger_tf="1h"))
    put_pos(st, mkpos(trade_id=2, pair="META/USDT", setup="T1", trigger_tf="4h"))
    put_pos(st, mkpos(trade_id=3, pair="BTC/USDT", setup="T1", trigger_tf="1h"))
    return st


def test_evren_asama2_kagitta_emekli_cift_pozisyonu_kapanir_digerleri_kalir():
    st = _emekli_state()
    gonderilen = []

    def submit(pos, reason, at, quote=False):
        gonderilen.append((pos.trade_id, reason))
        with st.tx():
            st.update_position(pos.trade_id, status="closing", exit_reason=reason)
        return type("Out", (), {"status": "submitted"})()

    eng = _emekli_engine(st, submit, paper=True)
    assert eng._emekli_cift_pozisyonlarini_kapat(None) == 2
    assert gonderilen == [(1, "force_exit"), (2, "force_exit")]                # BTC dokunulmaz
    assert eng._c["emekli_cift_kapatma"] == 2
    assert eng._emekli_cift_pozisyonlarini_kapat(None) == 0                            # ikinci calisma no-op (closing)


def test_evren_asama2_canlida_emekli_cift_otomatik_kapanmaz():
    st = _emekli_state()
    gonderilen = []

    def submit(pos, reason, at, quote=False):
        gonderilen.append((pos.trade_id, reason))
        return type("Out", (), {"status": "submitted"})()

    eng = _emekli_engine(st, submit, paper=False)
    assert eng._emekli_cift_pozisyonlarini_kapat(None) == 0 and gonderilen == []
