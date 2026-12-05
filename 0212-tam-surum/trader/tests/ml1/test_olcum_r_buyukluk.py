"""P2b-4: `r_buyukluk`: kazanma + R buyuklugu kesitleri ve `kazanma_iyi_r_kotu` bayragi (yalniz temiz sinav donemi)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from olcum_destek import D0, islem, sahte_ogren  # noqa: E402

from trader_engine import olcumler as OL  # noqa: E402

GUN = pd.Timestamp(OL.TEMIZ_SINAV_BASI) + pd.Timedelta(days=1)
RB = {"bantlar": [[0.5, 0.005], [0.6, 0.01], [0.7, 0.015]]}


def _yon(rows):
    return SimpleNamespace(ogren=sahte_ogren(*rows), ml1_cfg={"risk_bantlari": RB}, saatlik=lambda a, D: True)


def _i(i, r, skor=None, **kw):
    d = islem(i, r_net=r, y=int(r > 0), decision_ts=GUN + pd.Timedelta(hours=i), **kw)
    if skor is not None:
        d["skor"] = skor
    return d


def test_elle_20_satirlik_ornek_tum_alanlar():
    rs = [3.0, 2.0, 1.0, 1.0, 0.5, 0.5, 0.5, 0.25, 0.25, 0.25, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -2.0, -3.0]
    o = OL.KAYIT["r_buyukluk"].fn(_yon([_i(i + 1, r) for i, r in enumerate(rs)]), D0)["tumu"]
    assert o["n"] == 20 and o["kazanma"] == 0.5 and o["ort_r"] == pytest.approx(sum(rs) / 20, abs=1e-6)
    assert o["medyan_r"] == pytest.approx((0.25 + (-1.0)) / 2, abs=1e-6)
    assert o["en_kotu_10"] == pytest.approx((-3.0 - 2.0) / 2, abs=1e-6) and o["en_iyi_10"] == pytest.approx((3.0 + 2.0) / 2, abs=1e-6)
    poz, neg = sum(r for r in rs if r > 0), sum(r for r in rs if r < 0)
    assert o["kar_faktoru"] == pytest.approx(poz / abs(neg), abs=1e-6) and o["ort_kazanc_r"] == pytest.approx(poz / 10, abs=1e-6) and o["ort_kayip_r"] == pytest.approx(neg / 10, abs=1e-6)


def test_bayrak_kucuk_kazanc_cok_kayip_dogru_kesitler_ve_bant():
    rows = [_i(i, 0.1, skor=0.65) for i in range(1, 41)] + [_i(100 + i, -1.0, skor=0.65) for i in range(1, 11)] + [_i(200 + i, 1.0) for i in range(5)]
    o = OL.KAYIT["r_buyukluk"].fn(_yon(rows), D0)
    assert o["ml1_puanli"]["n"] == 50 and o["ml1_puanli"]["kazanma"] == 0.8 and o["ml1_puanli"]["ort_r"] == pytest.approx(-0.12, abs=1e-6)
    assert o["kazanma_iyi_r_kotu"] is True and o["ogrenme"]["n"] == 5 and o["bantlar"]["0.6"]["n"] == 50 and o["bantlar"]["0.5"]["n"] == 0
    assert OL.KAYIT["r_buyukluk"].fn(_yon(rows[:-5][:40]), D0)["kazanma_iyi_r_kotu"] is False                    # n < 50
    iyi = [_i(i, 1.0, skor=0.65) for i in range(1, 60)]
    assert OL.KAYIT["r_buyukluk"].fn(_yon(iyi), D0)["kazanma_iyi_r_kotu"] is False


def test_bos_kesit_ve_temiz_sinav_oncesi_islemler_sayilmaz():
    o = OL.KAYIT["r_buyukluk"].fn(_yon([]), D0)
    assert o["durum"] == "veri_yok" and o["tumu"]["n"] == 0 and o["tumu"]["ort_r"] is None and o["tumu"]["kar_faktoru"] is None and o["bantlar"]["0.6"]["n"] == 0
    eski = islem(1, r_net=1.0, decision_ts=pd.Timestamp(OL.TEMIZ_SINAV_BASI) - pd.Timedelta(hours=1))
    assert OL.KAYIT["r_buyukluk"].fn(_yon([eski, _i(2, -1.0)]), D0)["tumu"]["n"] == 1
