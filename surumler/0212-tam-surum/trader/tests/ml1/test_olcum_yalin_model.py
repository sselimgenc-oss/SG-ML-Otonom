"""P2b-3: `yalin_model` (20 girdili yalin model, YALNIZ kuru kiyas): ogrenici durumu ve paket degismez, kapi yalini hic okumaz."""
from __future__ import annotations

import hashlib
import inspect
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("pyarrow")

import test_ml1_ogren as TO  # noqa: E402

from trader_engine import ml1_gate as MG  # noqa: E402
from trader_engine import ml1_ogren as OG  # noqa: E402
from trader_engine import olcumler as OL  # noqa: E402
from trader_ml.ml1 import groups as G  # noqa: E402
from trader_ml.ml1 import model as M  # noqa: E402

NOW = TO.NOW


def test_ust_aile_her_grup_tam_bir_baslikta_4_baslik():
    assert set(G.UST_AILE) == set(G.GRUP_ADLARI) and set(G.UST_AILE.values()) == set(G.UST_AILE_ADLARI) and len(G.UST_AILE_ADLARI) == 4


def test_yalin_matris_20_sutun_ust_aile_toplami_ve_satir_toplami_1():
    rng = np.random.default_rng(0)
    ad = M.feature_names()
    X = rng.normal(size=(50, len(ad)))
    gi = [ad.index("grp_" + g) for g in G.GRUP_ADLARI]
    X[:, gi] = 0.0
    sec = rng.integers(0, len(gi), 50)
    X[np.arange(50), np.array(gi)[sec]] = 1.0
    Xs, adlar = OL.yalin_matris(X, ad)
    assert Xs.shape == (50, 20) and len(adlar) == 20 and adlar[:4] == ["aile_TREND", "aile_DONUS", "aile_FIYAT_HAREKETI", "aile_MUM"]
    assert np.allclose(Xs[:, :4].sum(axis=1), 1.0)
    trend = [ad.index("grp_" + g) for g, u in G.UST_AILE.items() if u == "TREND"]
    assert np.allclose(Xs[:, 0], X[:, trend].sum(axis=1))
    with pytest.raises(KeyError):
        OL.yalin_matris(X[:, :10], ad[:10])


def _hazir(tmp_path, sinyal_yalinda=True):
    og = TO._sinama_ogrenici(tmp_path, TO.SahteDefter(), 240, ogrenilebilir=True, seed=5)
    og.topla(NOW)
    og.guncelle(NOW)
    y = OL.OlcumYonetici(tmp_path / "olcum", now_fn=lambda: NOW, ml1_cfg={"ogrenme": {}}, ogren=og)
    assert y.baslat(NOW)
    return og, y


def _durum(og, tmp_path):
    p = tmp_path / "models" / "ml1_package.json"
    return (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns, og.sinama_deneme, og.sonraki_sinama_n, og.surum,
            (tmp_path / "og" / "guncellemeler.jsonl").read_bytes(), len(og._sn))


def test_olcum_ogrenici_ve_paketi_degistirmez_sinyal_yalin_sutunlarda_auc_ustu(tmp_path):
    og, y = _hazir(tmp_path)
    once = _durum(og, tmp_path)
    o = OL.KAYIT["yalin_model"].fn(y, NOW)
    assert _durum(og, tmp_path) == once                                                   # paket (sha/mtime), sayac, surum, guncellemeler DEGISMEDI
    assert o["n"] == 240 and o["yalin"]["auc"] is not None and o["yalin"]["auc"] > 0.5      # sinyal stop_dist_atr (yalin sutun)
    assert o["auc_fark"] == pytest.approx(o["yalin"]["auc"] - o["ana"]["auc"], abs=1e-5)
    assert len(o["tarihce"]) == 1 and o["sure_ms"] >= 0
    assert set(o["ana"]) == {"auc", "ll_model", "ll_taban", "gecen_dilim", "gecti", "neden"}


def test_esik_altinda_veri_yok(tmp_path):
    og = TO._ogrenici(tmp_path, TO.SahteDefter(), min_islem=200)
    y = OL.OlcumYonetici(tmp_path / "olcum", now_fn=lambda: NOW, ml1_cfg={}, ogren=og)
    y.baslat(NOW)
    assert OL.KAYIT["yalin_model"].fn(y, NOW) == {"durum": "veri_yok"}


def test_ayni_saat_ve_ayni_veri_yeniden_hesaplanmaz_tarihce_20_ile_sinirli(tmp_path):
    og, y = _hazir(tmp_path)
    o1 = OL.KAYIT["yalin_model"].fn(y, NOW)
    y._ozet = {"sema": 1, "guncellendi": "x", "olcumler": {"yalin_model": {"durum": "ok", "guncellendi": "x", **o1}}}
    assert {k: v for k, v in OL.KAYIT["yalin_model"].fn(y, NOW).items() if k != "durum"} == o1       # ayni saat: onceki
    from datetime import timedelta
    y._yalin_n = None
    for i in range(1, 25):
        y._son_saat.pop("yalin_model", None)
        y._yalin_n = None
        o = OL.KAYIT["yalin_model"].fn(y, NOW + timedelta(hours=i))
        y._ozet["olcumler"]["yalin_model"] = {"durum": "ok", "guncellendi": "x", **o}
    assert len(o["tarihce"]) == 20


def test_kapi_yalin_modeli_hic_okumaz():
    kaynak = inspect.getsource(MG)
    assert "olcumler" not in kaynak and "yalin_matris" not in kaynak and "UST_AILE" not in kaynak
