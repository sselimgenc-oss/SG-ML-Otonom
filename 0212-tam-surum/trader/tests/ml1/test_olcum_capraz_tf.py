"""P2b-1: `capraz_tf_tekrar`: ayni hareketin 1s/4s/1g'de ayri satir olarak sayilmasi (yalniz olcum; tekilleştirme anahtari degismez)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from olcum_destek import D0, sahte_ogren  # noqa: E402

from trader_engine import olcumler as OL  # noqa: E402
from trader_ml.ml1 import features as F  # noqa: E402


def _d(*satirlar):
    """(dakika_ofseti, tf, y, r[, pair, side]) -> cerceve."""
    rows = []
    for s in satirlar:
        dk, tf, y, r, *geri = s
        pair, side = (geri + ["BTC/USDT", "long"][len(geri):]) if geri else ("BTC/USDT", "long")
        rows.append({"decision_ts": D0 + pd.Timedelta(minutes=dk), "pair": pair, "side": side, "tf": tf, "y": y, "r_net": r, "sanal": False})
    return pd.DataFrame(rows)


def test_1s_ve_4s_30_dk_arayla_tek_birlesik_olay():
    o = OL.capraz_hesapla(_d((0, "1h", 1, 1.0), (30, "4h", 1, 1.0)))
    assert o["n_satir"] == 2 and o["n_olay"] == 2 and o["n_capraz_olay"] == 1 and o["capraz_cift"] == 1 and o["bagimsiz_oran"] == 0.5
    assert o["tf_cift"] == {"1h|4h": 1}


def test_5_saat_1s_4s_ayri_1s_1g_birlesik():
    assert OL.capraz_hesapla(_d((0, "1h", 1, 1.0), (300, "4h", 1, 1.0)))["n_capraz_olay"] == 2
    o = OL.capraz_hesapla(_d((0, "1h", 1, 1.0), (300, "1d", 1, 1.0)))
    assert o["n_capraz_olay"] == 1 and o["tf_cift"] == {"1h|1d": 1}


def test_farkli_yon_ya_da_cift_asla_birlesmez():
    assert OL.capraz_hesapla(_d((0, "1h", 1, 1.0), (30, "4h", 1, 1.0, "BTC/USDT", "short")))["n_capraz_olay"] == 2
    assert OL.capraz_hesapla(_d((0, "1h", 1, 1.0), (30, "4h", 1, 1.0, "ETH/USDT", "long")))["n_capraz_olay"] == 2


def test_zincir_tek_olay():
    o = OL.capraz_hesapla(_d((0, "1h", 1, 1.0), (180, "4h", 1, 1.0), (1300, "1d", 1, 1.0)))          # 1h~4h (3 s), 4h~1g (~18,7 s)
    assert o["n_capraz_olay"] == 1 and o["capraz_cift"] >= 2


def test_ayni_tf_satirlari_capraz_sayilmaz_ve_events_ciktisi_degismez():
    d = _d((0, "1h", 1, 1.0), (60, "1h", 1, 1.0), (90, "4h", 0, -1.0), (400, "1d", 1, 1.0))
    once = d.copy()
    ev0 = F.events(d[["decision_ts", "pair", "side", "tf"]]).copy()
    OL.capraz_hesapla(d)
    pd.testing.assert_frame_equal(d, once)                                              # girdi cercevesi degismedi
    pd.testing.assert_frame_equal(F.events(d[["decision_ts", "pair", "side", "tf"]]), ev0)
    assert OL.capraz_hesapla(d)["tf_cift"].get("1h|1h") is None


def test_etiket_uyumu_ve_r_korelasyonu_elle():
    rows = []
    for i in range(10):
        y2 = 1 if i < 8 else 0                                                          # 8/10 ayni etiket
        rows += [(0, "1h", 1, float(i), f"P{i}/USDT", "long"), (30, "4h", y2, float(i) * 2 + 1, f"P{i}/USDT", "long")]
    o = OL.capraz_hesapla(_d(*rows))
    assert o["capraz_cift"] == 10 and o["etiket_uyumu"] == 0.8 and o["r_korelasyon"] == 1.0
    assert OL.capraz_hesapla(_d(*rows[:18]))["etiket_uyumu"] is None                   # 9 cift < 10


def test_olcum_gercek_alt_kumesi_ve_bos_veri():
    d = _d((0, "1h", 1, 1.0), (30, "4h", 1, 1.0))
    d["sanal"] = [False, True]
    d["exit_ts"], d["arm_id"], d["baglam"] = pd.NaT, "T1@1h", None
    yon = SimpleNamespace(ogren=sahte_ogren(etiketli=d), saatlik=lambda ad, D: True)
    o = OL.KAYIT["capraz_tf_tekrar"].fn(yon, D0)
    assert o["n_satir"] == 2 and o["gercek"]["n_satir"] == 1 and o["gercek"]["capraz_cift"] == 0
    assert OL.KAYIT["capraz_tf_tekrar"].fn(SimpleNamespace(ogren=sahte_ogren(), saatlik=lambda a, D: True), D0)["durum"] == "veri_yok"
