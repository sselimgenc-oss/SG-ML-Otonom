"""30.11 sahip karari (ikinci tur): T1-GERI3 (icindeki H2-MINI alt turuyle), IN1-RSI2, MF1-DISBAR, IN1-TK kaldirildi (42 -> 38, 123 -> 111 kol).
Kayitta/ayarda yok; acik kagit pozisyonu (H2-MINI eski adi dahil) acilista `force_exit` ile kapanir; kalanlar ve diger birlesen eski adlar kapanmaz."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_engine_04_spec import mkpos, put_pos  # noqa: E402
from test_kol_kaldirma import _kolsuz_engine  # noqa: E402

from trader_engine.state import StateStore  # noqa: E402
from trader_engine.strategies import arms  # noqa: E402
from trader_ml.ml1 import groups as G  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
KALDIRILAN = ("T1-GERI3", "IN1-RSI2", "MF1-DISBAR", "IN1-TK", "H2-MINI")      # H2-MINI: GERI3'e birlesmisti, eski ad da kapanir
PAIRS = ("BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "TRX/USDT", "XAU/USDT")


def test_kayit_ayar_grup_sayilari():
    ls = set(arms.list_arms())
    assert len(ls) == 38 and not (set(KALDIRILAN) & ls)
    for ad in ("engine.paper.json", "engine.live.json"):
        cfg = json.loads((ROOT / "config" / ad).read_text(encoding="utf-8"))["arms"]
        assert len(cfg) == 73 and not any(a.partition("@")[0] in KALDIRILAN for a in cfg)
        assert {a.partition("@")[0] for a in cfg} == ls - {"IN1-VWAP"}      # 01.12 gece: VWAP yalniz 1s kolu
        assert [sum(1 for a in cfg if a.endswith("@" + tf)) for tf in ("1h", "4h", "1d")] == [0, 37, 36]
    assert not (set(G.GRUPLAR) & set(KALDIRILAN)) and len(G.GRUP_ADLARI) == 18 and all(G.GRUPLAR.values())
    assert set(G.GRUPLAR.values()) == set(G.GRUP_ADLARI)                        # hicbir fikir grubu bosalmadi


def test_kaldirilan_kurulumun_acik_pozisyonu_force_exit_ile_kapanir():
    st = StateStore(":memory:", bot="learner")
    for i, ad in enumerate(KALDIRILAN, start=1):
        put_pos(st, mkpos(trade_id=i, pair=PAIRS[i - 1], setup=ad, trigger_tf="1h"))
    put_pos(st, mkpos(trade_id=9, pair="XAU/USDT", setup="IN1-MACD", trigger_tf="1h"))          # kalan kurulum: kapanmaz
    put_pos(st, mkpos(trade_id=10, pair="BNB/USDT", setup="B1-BOLGE", trigger_tf="4h"))         # diger birlesen eski ad: kapanmaz
    put_pos(st, mkpos(trade_id=11, pair="ADA/USDT", setup="T1-SEVIYE", trigger_tf="1h"))        # t1v'de kalan kurulum: kapanmaz
    gonderilen = []

    def submit(pos, reason, at, quote=False):
        gonderilen.append((pos.trade_id, reason))
        with st.tx():
            st.update_position(pos.trade_id, status="closing", exit_reason=reason)
        return type("Out", (), {"status": "submitted"})()

    kalan = [f"{s}@{tf}" for s in arms.list_arms() for tf in ("1h", "4h", "1d")]
    eng = _kolsuz_engine(st, submit, kalan)
    assert eng._kaldirilan_kollari_kapat(None) == 5
    assert sorted(gonderilen) == [(i, "force_exit") for i in range(1, 6)]
    assert all(st.get_position(i).status == "open" for i in (9, 10, 11))
    assert eng._kaldirilan_kollari_kapat(None) == 0
