"""30.11 sahip karari: Fable notu 60 alti 5 kurulum kaldirildi (47 -> 42, 138 -> 123 kol). Birlesen degil, KALDIRILAN: kayitta/ayarda yok,
acik kagit pozisyonu acilista `force_exit` ile kapanir (eski adla da kalmaz)."""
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
KALDIRILAN = ("IN1-HIZLIMA", "IN1-FIYATMA", "MF1-HARAMI", "MF1-DELICI", "MF1-CIMBIZ")
PAIRS = ("BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "TRX/USDT")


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
    assert st.get_position(9).status == "open"
    assert eng._kaldirilan_kollari_kapat(None) == 0
