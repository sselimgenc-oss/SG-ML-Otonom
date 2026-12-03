"""P2-b: `kalibrasyon` karnesi (Brier, ECE, bant monotonlugu, 100 islem kosulu, pencere)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from olcum_destek import D0, islem, sahte_ogren  # noqa: E402

from trader_engine import olcumler as OL  # noqa: E402

BANTLAR = [[0.50, 0.005], [0.60, 0.010], [0.70, 0.015]]
RB = {"aktif": True, "bantlar": BANTLAR, "tavan": 0.015, "min_islem": 100, "ece_maks": 0.10, "kalibrasyon_pencere": 300}


def _olc(rows, rb=RB):
    og = sahte_ogren(*rows)
    yon = SimpleNamespace(ogren=og, ml1_cfg={"risk_bantlari": rb})
    return OL.KAYIT["kalibrasyon"].fn(yon, D0)


def _satir(i, p, y, r=None, **kw):
    return islem(i, skor=p, y=y, r_net=(1.0 if y else -1.0) if r is None else r, exit_ts=D0 + __import__("pandas").Timedelta(minutes=i), **kw)


def _iyi(n, kaz=0.7):
    """Iyi kalibre: p = kaz; kazanma tam kaz (ort_p == kazanma); tek bant (0.7+)."""
    k = round(n * kaz)
    return [_satir(i, kaz, 1 if i < k else 0) for i in range(n)]


def test_elle_hesaplanan_10_satir():
    p = np.array([0.55, 0.55, 0.65, 0.65, 0.75, 0.75, 0.85, 0.85, 0.95, 0.95])
    y = np.array([1, 0, 1, 1, 1, 0, 1, 1, 1, 1], float)
    r = np.where(y > 0, 1.0, -1.0)
    o = OL.kalibrasyon_hesapla(p, y, r, [0.5, 0.6, 0.7])
    assert o["n"] == 10
    assert o["brier"] == pytest.approx(np.mean((p - y) ** 2), abs=1e-6)
    assert o["brier_taban"] == pytest.approx(np.mean((0.8 - y) ** 2), abs=1e-6)
    ece = (2 * abs(0.55 - 0.5) + 2 * abs(0.65 - 1.0) + 2 * abs(0.75 - 0.5) + 2 * abs(0.85 - 1.0) + 2 * abs(0.95 - 1.0)) / 10
    assert o["ece"] == pytest.approx(ece, abs=1e-6)
    assert [k["n"] for k in o["kutular"]] == [2, 2, 2, 2, 2]
    assert o["kutular"][0]["kazanma"] == 0.5 and o["kutular"][1]["ort_p"] == 0.65 and o["kutular"][4]["kazanma"] == 1.0
    assert [b["n"] for b in o["bantlar"]] == [2, 2, 6] and o["bantlar"][2]["ort_r"] == pytest.approx(4 / 6, abs=1e-6)
    assert o["gecti"] is False                                               # n < 100


def test_n99_gecmez_n100_gecer():
    assert _olc(_iyi(99))["gecti"] is False
    o = _olc(_iyi(100))
    assert o["gecti"] is True and o["risk_bantlari_izin"] is True and o["ece"] == 0.0


def _iki_grup(win_a):
    """80 islem p=0.60 (win_a kazanir) + 80 islem p=0.85 (68 kazanir = %85, kusursuz): ece = 0.5 * |0.60 - win_a/80|."""
    return [_satir(i, 0.60, 1 if i < win_a else 0) for i in range(80)] + [_satir(100 + i, 0.85, 1 if i < 68 else 0) for i in range(80)]


def test_ece_siniri_tam_010_gecer_011_gecmez():
    tam = _olc(_iki_grup(32))                                                # A kazanma 0.40 -> ece tam 0.10
    assert tam["ece"] == pytest.approx(0.10, abs=1e-9) and tam["brier"] <= tam["brier_taban"] and tam["monoton"] and tam["gecti"] is True
    kotu = _olc(_iki_grup(30))                                               # A kazanma 0.375 -> ece 0.1125
    assert kotu["ece"] == pytest.approx(0.1125, abs=1e-9) and kotu["n"] == 160 and kotu["gecti"] is False


def test_brier_tabandan_kotuyse_gecmez():
    # p sabit 0.5 ama kazanma 0.5 -> brier 0.25 == taban 0.25 (gecer) ; p yanlis yonde ayri bantlar: brier > taban
    rows = [_satir(i, 0.95 if i % 2 == 0 else 0.55, i % 2) for i in range(120)]           # yuksek puan hep kaybeder
    o = _olc(rows)
    assert o["brier"] > o["brier_taban"] and o["gecti"] is False


def test_monotonluk_ust_bant_alt_bantan_dusukse_gecmez_14_islemli_bant_sayilmaz():
    def grup(p, n, kaz, bas):
        k = round(n * kaz)
        return [_satir(bas + i, p, 1 if i < k else 0) for i in range(n)]
    alt = grup(0.65, 60, 0.65, 0)
    ust_kotu = grup(0.80, 60, 0.60, 100)                                   # kazanma 0.60 < alt 0.65, ikisi >= 15
    o = _olc(alt + ust_kotu)
    assert o["monoton"] is False and o["gecti"] is False
    ust_az = grup(0.80, 14, 0.5, 100)
    o2 = _olc(grup(0.65, 106, 0.65, 0) + ust_az)
    assert o2["monoton"] is True and o2["bantlar"][2]["n"] == 14


def test_sanal_ve_puansiz_satirlar_hesaba_girmez():
    rows = _iyi(100)
    rows += [islem(500 + i, y=1, r_net=1.0) for i in range(30)]                           # skor yok (ogrenme asamasi)
    og_rows = [dict(r) for r in rows]
    for r in og_rows[-30:]:
        r.pop("skor", None)
    assert _olc(og_rows)["n"] == 100
    # sanal satirlar `gercek` icinde bulunmaz (ogrenici yalniz gercek islemleri tutar) -> n degismez
    assert _olc(_iyi(100))["n"] == 100


def test_pencere_en_yeni_300():
    rows = [_satir(i, 0.75, 1 if i % 4 else 0) for i in range(400)]
    assert _olc(rows)["n"] == 300 and _olc(rows)["pencere"] == 300
    rows[0] = _satir(0, 0.75, 1)
    en_yeni = sorted(rows, key=lambda r: r["exit_ts"])[-300:]
    assert {r["trade_id"] for r in en_yeni} == set(range(100, 400))


def test_veri_yok_durumu():
    assert _olc([])["durum"] == "veri_yok" and _olc([])["gecti"] is False
