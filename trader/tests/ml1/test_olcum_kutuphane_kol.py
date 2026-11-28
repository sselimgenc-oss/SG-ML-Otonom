"""P2b-5: `kutuphane_payi` (aile payi, asim bayragi) ve `kol_karnesi` (kurulum t-istatistigi, Bonferroni, kapatma adayi)."""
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
    o = OL.kol_hesapla(kotu + az, 130)
    a = np.array([r for _, r in kotu])
    sd = a.std(ddof=1)
    k = o["kurulumlar"]["IN1-RSI"]
    assert k["n"] == 20 and k["ort_r"] == pytest.approx(a.mean(), abs=1e-5) and k["std_r"] == pytest.approx(sd, abs=1e-5)
    assert k["t"] == pytest.approx(a.mean() / (sd / np.sqrt(20)), abs=1e-4) and k["ust_sinir_90"] == pytest.approx(a.mean() + 1.645 * sd / np.sqrt(20), abs=1e-5)
    assert o["kapatma_adayi"] == ["IN1-RSI"]                                        # T1: n = 19 -> aday degil
    assert OL.kol_hesapla(kotu[:19], 130)["kapatma_adayi"] == []


def test_bonferroni_esigi_deneme_sayisi_arttikca_artar_ve_sans_listesi():
    z = lambda n: OL.kol_hesapla([("X", 1.0), ("X", 2.0)], n)["z_bonf"]  # noqa: E731
    assert z(10) < z(130) < z(1000) and z(130) == pytest.approx(NormalDist().inv_cdf(1 - 0.10 / 130), abs=1e-5)
    rng = np.random.default_rng(1)
    sat = [("IYI", float(v)) for v in rng.normal(0.35, 1.0, 40)] + [("ASIRI", float(v)) for v in rng.normal(1.5, 0.5, 40)]
    o = OL.kol_hesapla(sat, 130)
    assert "ASIRI" not in o["iyi_gorunen_ama_sans"] and o["kurulumlar"]["ASIRI"]["t"] > o["z_bonf"]
    t_iyi = o["kurulumlar"]["IYI"]["t"]
    assert (1.645 < t_iyi < o["z_bonf"]) == ("IYI" in o["iyi_gorunen_ama_sans"])


def test_kol_karnesi_olcumu_kurulum_bazinda_ve_temiz_sinav_oncesi_sayilmaz():
    rows = [_i(i, "IN1-RSI", -1.0 - (i % 2) * 0.1) for i in range(1, 25)]
    rows.append(islem(999, setup="IN1-RSI", r_net=5.0, decision_ts=pd.Timestamp(OL.TEMIZ_SINAV_BASI) - pd.Timedelta(days=1)))
    o = OL.KAYIT["kol_karnesi"].fn(_yon(rows), D0)
    assert o["kurulumlar"]["IN1-RSI"]["n"] == 24 and o["kapatma_adayi"] == ["IN1-RSI"] and o["deneme_sayisi"] == OL.DENEME_SAYISI
    assert OL.KAYIT["kol_karnesi"].fn(_yon([]), D0)["durum"] == "veri_yok"
