"""30.11 sahip karari: 8 ikiz kurulum birlesti (55 -> 47). Eski ad -> kalan kimlik (`arms.BIRLESEN_KURULUM`); mantik silinmedi, sinyal kalan
kimlikle uretilir, alt tur `reasons`ta `alt:<KOD>`. Eski adla ACIK kagit pozisyon kapanmaz ve cikisi eski adin kuralindan yonetilir."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_engine_04_spec import mkpos, put_pos  # noqa: E402
from test_formasyon_mf1 import _ctx, _pos  # noqa: E402
from test_kol_kaldirma import _kolsuz_engine  # noqa: E402

from trader_engine import position_manager as PM  # noqa: E402
from trader_engine.state import StateStore  # noqa: E402
from trader_engine.strategies import arms  # noqa: E402
from trader_engine.strategies.arms import _kutuphane as K  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ESLEME = {"H2-MINI": "T1-GERI3", "B1-BOLGE": "B1", "S1-OLCULU": "S1", "GF1-KUPA": "GF1-YATAY", "GF1-UCLU": "GF1-IKILI",
          "GF1-FLAMA": "GF1-BAYRAK", "GF1-TREND": "GF1-KAMA", "IN1-RSIDONUS": "IN1-RSI"}
PAIRS = ("BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "TRX/USDT", "XAU/USDT", "BNB/USDT", "ADA/USDT")


def test_esleme_tablosu_sekiz_ve_kayit_42():
    assert arms.BIRLESEN_KURULUM == ESLEME
    ls = set(arms.list_arms())
    assert len(ls) == 42 and not (set(ESLEME) & ls) and set(ESLEME.values()) <= ls
    for ad in ("engine.paper.json", "engine.live.json"):
        cfg = json.loads((ROOT / "config" / ad).read_text(encoding="utf-8"))["arms"]
        assert len(cfg) == 123 and not any(a.partition("@")[0] in ESLEME for a in cfg)
        assert all(f"{y}@{tf}" in cfg for y in ESLEME.values() for tf in ("1h", "4h", "1d"))
    assert arms.arm_id_cozum("IN1-RSIDONUS@4h") == "IN1-RSI@4h" and arms.arm_id_cozum("T1@1h") == "T1@1h"


@pytest.mark.parametrize("eski,yeni", sorted(ESLEME.items()))
def test_eski_ad_cikis_cozumlemesi(eski, yeni):
    if eski == "S1-OLCULU":                                    # tek fark: hedefli cikis (eski davranis) korunur
        assert arms.exit_mode(eski) == "target" and arms.time_stop_of(eski) == 48 and arms.exit_rule_of(eski) is None
        assert arms.exit_mode(yeni) == "trail"
    else:
        assert arms.exit_mode(eski) == arms.exit_mode(yeni) and arms.time_stop_of(eski) == arms.time_stop_of(yeni)
        assert arms.exit_rule_of(eski) is arms.exit_rule_of(yeni)
    assert arms.exit_mode(eski) is not None and arms.priority_of(eski) == arms.priority_of(yeni)
    assert arms.features_of(eski) == arms.features_of(yeni)
    assert arms.exit_mode("ZZ-YOK") is None                   # bilinmeyen kurulum yine force_exit yolunda


def test_eski_adli_pozisyonun_cikis_kurali_calisir():
    assert PM.evaluate_exit(_pos("S1-OLCULU", 109.0), _ctx(48)).reason == "time_stop"            # hedef + 48 mum zaman stopu
    assert PM.evaluate_exit(_pos("S1-OLCULU", 109.0), _ctx(3, high=110.0)).reason == "target"
    assert PM.evaluate_exit(_pos("B1-BOLGE", 109.0), _ctx(48)).reason == "time_stop"
    assert PM.evaluate_exit(_pos("GF1-UCLU", 109.0), _ctx(3, high=110.0)).reason == "target"
    k = PM.evaluate_exit(_pos("IN1-RSIDONUS", 109.0), _ctx(3, rule=True))
    assert (k.kind, k.reason) == ("exit", "other")                                               # IN1-RSI kural cikisi


def test_eski_adli_acik_pozisyon_kapanmaz_bilinmeyen_kapanir():
    st = StateStore(":memory:", bot="learner")
    for i, eski in enumerate(sorted(ESLEME), start=1):
        put_pos(st, mkpos(trade_id=i, pair=PAIRS[i - 1], setup=eski, trigger_tf="1h"))
    put_pos(st, mkpos(trade_id=99, pair="LTC/USDT", setup="ZZ9", trigger_tf="1h"))               # kolu hic olmayan: kapanir
    gonderilen = []

    def submit(pos, reason, at, quote=False):
        gonderilen.append((pos.trade_id, reason))
        with st.tx():
            st.update_position(pos.trade_id, status="closing", exit_reason=reason)
        return type("Out", (), {"status": "submitted"})()

    kalan = [f"{y}@1h" for y in ESLEME.values()]
    eng = _kolsuz_engine(st, submit, kalan)
    assert eng._kaldirilan_kollari_kapat(None) == 1
    assert gonderilen == [(99, "force_exit")]
    assert all(st.get_position(i).status == "open" for i in range(1, 9))
    assert eng._kaldirilan_kollari_kapat(None) == 0


def test_birlestir_oncelik_ve_alt_etiket():
    a = {"stop": 1.0}
    bul = K.birlestir("ANA", lambda g: a if g == 1 else None, ("ALT", lambda g: {"stop": 2.0} if g in (1, 2) else None))
    assert bul(1) == {"stop": 1.0, "alt": "ANA"}              # ayni mumda ikisi de: kalanin kendi alt turu once
    assert bul(2) == {"stop": 2.0, "alt": "ALT"} and bul(3) is None
