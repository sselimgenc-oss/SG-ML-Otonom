"""P2b-5: `kutuphane_payi` (aile payi, asim bayragi) ve `kol_karnesi` (fikir grubu t-istatistigi, Bonferroni, kapatma adayi)."""
from __future__ import annotations

import sys
from pathlib import Path
from statistics import NormalDist
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from olcum_destek import D0, islem, sahte_ogren  # noqa: E402

from trader_engine import olcumler as OL  # noqa: E402

GUN = pd.Timestamp(OL.TEMIZ_SINAV_BASI) + pd.Timedelta(days=1)


def _yon(rows, etiketli=None):
    return SimpleNamespace(ogren=sahte_ogren(*rows, etiketli=etiketli), ml1_cfg={}, saatlik=lambda a, D: True)


def _i(tid, setup, r=1.0, tf="1h"):
    return islem(tid, setup=setup, tf=tf, r_net=r, y=int(r > 0), decision_ts=GUN + pd.Timedelta(minutes=tid))


def _pay(rows):
    return OL.KAYIT["kutuphane_payi"].fn(_yon(rows), D0)


def test_pay_toplami_1_ve_asim_sinirlari():
    rows = [_i(i, "IN1-RSI") for i in range(1, 26)] + [_i(100 + i, "T1") for i in range(1, 26)] + [_i(200 + i, "MF1-YUTAN") for i in range(1, 11)]
    o = _pay(rows)
    g = o["gercek"]
    assert g["n"] == 60 and sum(v["pay"] for v in g["aile"].values()) == pytest.approx(1.0, abs=1e-5) and sum(v["pay"] for v in g["ust_aile"].values()) == pytest.approx(1.0, abs=1e-5)
    assert sum(v["pay"] for v in g["grup"].values()) == pytest.approx(1.0, abs=1e-5) and o["asim"] is False and o["en_buyuk"]["pay"] == pytest.approx(0.416667, abs=1e-5)
    assert _pay([_i(i, "IN1-RSI") for i in range(1, 49)] + [_i(100, "T1")])["asim"] is False                 # n = 49
    assert _pay([_i(i, "IN1-RSI") for i in range(1, 51)])["asim"] is True                                       # n = 50, pay 1.0
    esit = _pay([_i(i, "IN1-RSI") for i in range(1, 26)] + [_i(100 + i, "T1") for i in range(1, 26)])           # n = 50, pay tam 0.50
    assert esit["en_buyuk"]["pay"] == 0.5 and esit["asim"] is False


def test_pay_sanal_satirlar_ayri_ve_temiz_sinav_filtresi():
    d = pd.DataFrame({"decision_ts": [GUN, GUN, GUN - pd.Timedelta(days=5)], "arm_id": ["T1@1h", "IN1-RSI@4h", "T1@1h"], "sanal": [True, True, True],
                      "y": 1.0, "r_net": 1.0, "exit_ts": pd.NaT, "baglam": None})
    o = OL.KAYIT["kutuphane_payi"].fn(_yon([], etiketli=d), D0)
    assert o["sanal"]["n"] == 2 and set(o["sanal"]["aile"]) == {"T1", "IN1"} and o["gercek"]["n"] == 0


def test_kol_karnesi_elle_ornek_ve_kapatma_adayi_siniri():
    kotu = [("IN1-RSI", -1.0 + 0.1 * (i % 3)) for i in range(20)]
    az = [("T1", -1.0 - 0.1 * (i % 3)) for i in range(19)]
    o = OL.kol_hesapla(kotu + az)
    a = np.array([r for _, r in kotu])
    sd = a.std(ddof=1)
    k = o["gruplar"]["OSC_REVERSAL"]
    assert k["n"] == 20 and k["ort_r"] == pytest.approx(a.mean(), abs=1e-5) and k["std_r"] == pytest.approx(sd, abs=1e-5)
    assert k["t"] == pytest.approx(a.mean() / (sd / np.sqrt(20)), abs=1e-4) and k["ust_sinir_90"] == pytest.approx(a.mean() + 1.645 * sd / np.sqrt(20), abs=1e-5)
    assert o["kapatma_adayi"] == ["OSC_REVERSAL"]                                   # PULLBACK_1LEG: n = 19 -> aday degil
    assert OL.kol_hesapla(kotu[:19])["kapatma_adayi"] == []


def test_kurulum_ml1_grubuna_eslenir_bilinmeyen_diger_ve_ayrinti_var():
    from trader_ml.ml1 import groups as GR
    sat = [("IN1-RSI", -1.0)] * 12 + [("IN1-STOK", -1.2)] * 12 + [("T1", 0.5)] * 3 + [("YOK-KURULUM", 0.1)] * 2
    o = OL.kol_hesapla(sat)
    assert o["grup_sayisi"] == len(GR.GRUP_ADLARI) == 18
    g = o["gruplar"]["OSC_REVERSAL"]                                                # iki kurulum tek grupta birlesir (her biri < 20)
    assert g["n"] == 24 and g["uyeler"] == ["IN1-RSI", "IN1-STOK"] and o["kapatma_adayi"] == ["OSC_REVERSAL"]
    assert g["kurulumlar"] == {"IN1-RSI": {"n": 12, "ort_r": -1.0}, "IN1-STOK": {"n": 12, "ort_r": -1.2}}      # kurulum dokumu yalniz ayrinti
    assert o["gruplar"]["PULLBACK_1LEG"]["n"] == 3 and o["gruplar"]["DIGER"]["uyeler"] == ["YOK-KURULUM"]
    assert not any(k in o["gruplar"] for k in ("IN1-RSI", "T1"))                    # karar birimi kurulum degil


def test_karar_kurali_negatif_grup_aday_pozitif_degil():
    rng = np.random.default_rng(3)
    neg = [("IN1-RSI", float(v)) for v in rng.normal(-0.5, 0.5, 30)]
    poz = [("T1", float(v)) for v in rng.normal(0.5, 0.5, 30)]
    o = OL.kol_hesapla(neg + poz)
    assert o["kapatma_adayi"] == ["OSC_REVERSAL"] and o["gruplar"]["PULLBACK_1LEG"]["ust_sinir_90"] > 0
    assert OL.kol_hesapla(neg[:19])["kapatma_adayi"] == []                          # n < 20


def test_bonferroni_esigi_grup_sayisina_baglidir_ve_sans_listesi():
    z = lambda n: OL.kol_hesapla([("T1", 1.0), ("T1", 2.0)], n)["z_bonf"]  # noqa: E731
    assert z(5) < z(18) < z(100) and z(18) == pytest.approx(NormalDist().inv_cdf(1 - 0.10 / 18), abs=1e-5)
    assert OL.kol_hesapla([("T1", 1.0), ("T1", 2.0)])["z_bonf"] == z(18)           # varsayilan = 18 grup, DENEME_SAYISI degil
    rng = np.random.default_rng(1)
    sat = [("T1", float(v)) for v in rng.normal(0.35, 1.0, 40)] + [("IN1-RSI", float(v)) for v in rng.normal(1.5, 0.5, 40)]
    o = OL.kol_hesapla(sat)
    assert "OSC_REVERSAL" not in o["iyi_gorunen_ama_sans"] and o["gruplar"]["OSC_REVERSAL"]["t"] > o["z_bonf"]
    t_iyi = o["gruplar"]["PULLBACK_1LEG"]["t"]
    assert (1.645 < t_iyi < o["z_bonf"]) == ("PULLBACK_1LEG" in o["iyi_gorunen_ama_sans"])


def test_kol_karnesi_olcumu_grup_bazinda_ve_temiz_sinav_oncesi_sayilmaz():
    rows = [_i(i, "IN1-RSI", -1.0 - (i % 2) * 0.1) for i in range(1, 15)] + [_i(100 + i, "IN1-STOK", -1.0 - (i % 2) * 0.1) for i in range(1, 11)]
    rows.append(islem(999, setup="IN1-RSI", r_net=5.0, decision_ts=pd.Timestamp(OL.TEMIZ_SINAV_BASI) - pd.Timedelta(days=1)))
    o = OL.KAYIT["kol_karnesi"].fn(_yon(rows), D0)
    assert o["gruplar"]["OSC_REVERSAL"]["n"] == 24 and o["kapatma_adayi"] == ["OSC_REVERSAL"] and o["grup_sayisi"] == 18
    assert o["gruplar"]["OSC_REVERSAL"]["kurulumlar"]["IN1-RSI"]["n"] == 14 and o["ilerleme"]["n"] == 24
    assert o["gosterim"][0][0] == "Fikir grubu" and ["Kapatma adayı", "OSC_REVERSAL"] in o["gosterim"] and o["gosterim"][1][0] == "OSC_REVERSAL"
    assert OL.KAYIT["kol_karnesi"].fn(_yon([]), D0)["durum"] == "veri_yok"
