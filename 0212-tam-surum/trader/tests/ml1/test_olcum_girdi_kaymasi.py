"""P2-c: `girdi_kaymasi` (PSI) olcumu: referans arsivden, guncel pencere ogrenicinin salt-okur vektorlerinden."""
from __future__ import annotations

import json
import math
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from statistics import NormalDist

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("pyarrow")

import test_ml1_ogren as TO  # noqa: E402

from trader_engine import ml1_ogren as OG  # noqa: E402
from trader_engine import olcumler as OL  # noqa: E402
from trader_ml.ml1 import model as M  # noqa: E402

NOW = TO.NOW
ADLAR = M.feature_names()
SUREKLI = [f for f in OG.KAYMA_OZELLIKLER if f in ADLAR]


def _kur(tmp_path, *, n_guncel=3000, kayma=None, nan_orani=0.0, pencere=5000, min_n=50, referans=True, seed=1):
    og = TO._sinama_ogrenici(tmp_path, TO.SahteDefter(), 240, ogrenilebilir=True, seed=5)
    og.topla(NOW)
    assert og.guncelle(NOW)["sonuc"] == "yazildi"
    pkg, _ = M.load_package(og.paket_yolu)
    (ref_yol,) = [p for p in (tmp_path / "og" / "arsiv").glob("*.egitim.json")]
    if referans:
        z = NormalDist()
        kenar = [z.inv_cdf(q / 10) for q in range(1, 10)]
        ref = json.loads(ref_yol.read_text())
        ref["ozellikler"] = {f: {"kenar": kenar, "oran": [0.1] * 10} for f in SUREKLI}          # N(0,1) onsel dagilim: tam desiller
        ref_yol.write_text(json.dumps(ref))
    else:
        ref_yol.unlink()
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp(pkg["train_range"]["end"])
    for i in range(n_guncel):
        x = rng.normal(size=len(ADLAR))
        for f, ds in (kayma or {}).items():
            x[ADLAR.index(f)] += ds
        if nan_orani:
            x[rng.random(len(ADLAR)) < nan_orani] = np.nan
        og._sn.append(og._demet(f"k{i}", (t0 + pd.Timedelta(minutes=i + 1)).as_unit("ns").value, 1.0, "BTC/USDT", "long", "1h", x.astype(np.float32), False))
    y = OL.OlcumYonetici(tmp_path / "olcum", now_fn=lambda: NOW, ml1_cfg={"ogrenme": {"kayma_pencere": pencere, "kayma_min_n": min_n, "kayma_esik": 0.25}}, ogren=og)
    assert y.baslat(NOW)
    return y


def _olc(y):
    return OL.KAYIT["girdi_kaymasi"].fn(y, NOW)


def test_ayni_dagilim_psi_kucuk_uyari_yok(tmp_path):
    o = _olc(_kur(tmp_path))
    assert o["n"] == 3000 and o["uyari"] is False and o["asan"] == [] and max(o["psi"].values()) < 0.1 and set(o["psi"]) == set(SUREKLI)


def test_bir_ozellige_2_sigma_kayma_yalniz_onu_asar(tmp_path):
    o = _olc(_kur(tmp_path, kayma={"vol_ratio": 2.0}))
    assert o["asan"] == ["vol_ratio"] and o["psi"]["vol_ratio"] > 0.25 and o["uyari"] is True and o["en_yuksek"][0][0] == "vol_ratio"


def test_yetersiz_satir_ve_referans_yok_veri_yok(tmp_path):
    o = _olc(_kur(tmp_path / "a", n_guncel=30))
    assert o["durum"] == "veri_yok" and o["neden"] == "yetersiz_satir"
    o = _olc(_kur(tmp_path / "b", referans=False))
    assert o["durum"] == "veri_yok" and o["neden"] == "referans_yok"


def test_etkin_paket_yoksa_veri_yok(tmp_path):
    y = _kur(tmp_path, n_guncel=60)
    y.ogren.paket_yolu.unlink()
    assert _olc(y)["durum"] == "veri_yok"


def test_nan_psiyi_bozmaz_nan_orani_raporlanir(tmp_path):
    o = _olc(_kur(tmp_path, nan_orani=0.1))
    assert o["uyari"] is False and max(o["psi"].values()) < 0.1
    assert all(0.05 < v < 0.15 for v in o["nan_orani"].values())


def test_tekrarli_kenar_sabit_ozellik_sifir_psi():
    assert OL.psi_hesapla(np.full(100, 5.0), [5.0], [0.0, 1.0]) == 0.0
    assert OL.psi_hesapla(np.array([]), [1.0], [0.5, 0.5]) == 0.0
    assert OL.psi_hesapla(np.full(100, np.nan), [1.0], [0.5, 0.5]) == 0.0


def test_psi_elle_hesaplanan_3_kutu():
    v = np.array([-1, -1, -1, -1, 0.5, 0.5, 0.5, 2, 2, 2], float)
    beklenen = (0.4 - 0.5) * math.log(0.4 / 0.5) + 0.0 + (0.3 - 0.2) * math.log(0.3 / 0.2)
    assert OL.psi_hesapla(v, [0.0, 1.0], [0.5, 0.3, 0.2]) == pytest.approx(beklenen, abs=1e-12)


def test_saatte_bir_hesaplanir(tmp_path):
    y = _kur(tmp_path, n_guncel=100)
    o1 = _olc(y)
    y.ogren._sn.clear()                                   # ikinci cagri ayni saat icinde: onceki ozet (yeniden hesaplanmaz)
    y._ozet = {"sema": 1, "guncellendi": "x", "olcumler": {"girdi_kaymasi": {"durum": "ok", "guncellendi": "x", **o1}}}
    assert {k: v for k, v in _olc(y).items() if k != "durum"} == o1
