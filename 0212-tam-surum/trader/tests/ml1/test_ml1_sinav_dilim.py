"""P2-a: cok dilimli sinav (genisleyen egitim, olay ambargosu + etiket ufku arindirmasi), havuz olcutu, deneme numarasiyla yukselen cita, deneme sayaci."""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("pyarrow")

import test_ml1_ogren as TO  # noqa: E402

from trader_core import ml1_gorunum as MG  # noqa: E402
from trader_engine import config as C  # noqa: E402
from trader_engine import ml1_ogren as OG  # noqa: E402
from trader_ml.ml1 import model as M  # noqa: E402

NOW = TO.NOW
K = TO.K


def veri(n, *, seed=0, sinyal=False, exit_saat=2.0, aralik_saat=10, ayni_olay=False):
    rng = np.random.default_rng(seed)
    y = (rng.random(n) < 0.5).astype(float)
    X = np.array([TO._x(rng, int(v)) for v in y]) if sinyal else rng.normal(size=(n, K))
    ts = [pd.Timestamp(NOW) - pd.Timedelta(days=1) - pd.Timedelta(hours=aralik_saat * (n - i)) for i in range(n)]
    d = pd.DataFrame({"k": [f"p|a|long|{i:05d}" for i in range(n)], "decision_ts": pd.to_datetime(ts, utc=True), "y": y, "pair": "BTC/USDT", "side": "long", "tf": "1h"})
    d["exit_ts"] = d["decision_ts"] + pd.Timedelta(hours=exit_saat)
    return d, X


# ---------------------------------------------------------------------------------------------------------- 1-2
def test_yetersiz_veri_siniri_ve_n200_dort_dilim():
    d, X = veri(160)                                   # m = 25 (taban): 160 - 100 = 60 < 80
    assert OG.sina(d, X, NOW) == {"gecti": False, "neden": "sinama_yetersiz_veri"}
    d, X = veri(179)
    assert OG.sina(d, X, NOW)["neden"] == "sinama_yetersiz_veri"
    d, X = veri(200)
    s = OG.sina(d, X, NOW)
    assert s["neden"] != "sinama_yetersiz_veri" and s["dilim_sayisi"] == 4
    assert [x["n_sinama"] for x in s["dilimler"]] == [25, 25, 25, 25] and s["n_egitim"] == 100 and s["dilimler"][0]["n_egitim"] == 100


def test_dilimler_zaman_sirali_ortusmez_son_km_satir_ve_damgali_satirlar_bolunmez():
    d, X = veri(240)
    s = OG.sina(d, X, NOW)
    m = 30                                             # ceil(0.5*240)//4
    assert [x["n_sinama"] for x in s["dilimler"]] == [m] * 4 and s["n_sinama"] <= 4 * m
    sn = [pd.Timestamp(x["sinir_ts"]) for x in s["dilimler"]]
    assert sn == sorted(sn) and len(set(sn)) == 4
    assert sn[0] == d["decision_ts"].iloc[240 - 4 * m]
    # ayni damgali satirlar: sinir damgasindaki satirlar tek dilimde kalir
    d2 = d.copy()
    ts = d2["decision_ts"].copy()
    ts.iloc[240 - 3 * m - 1] = ts.iloc[240 - 3 * m]       # sinir satirinin onceki komsusu AYNI damga
    d2["decision_ts"] = ts
    s2 = OG.sina(d2, X, NOW)
    assert [x["n_sinama"] for x in s2["dilimler"]] == [m - 1, m + 1, m, m]       # sinir damgasindaki satir bolunmez: sonraki dilime gecer


# ---------------------------------------------------------------------------------------------------------- 3-4
def _spy(monkeypatch):
    cagrilar = []
    gercek = OG.uydur

    def sp(dd, X, *a, **k):
        cagrilar.append(set(dd["k"]))
        return gercek(dd, X, *a, **k)
    monkeypatch.setattr(OG, "uydur", sp)
    return cagrilar


def test_aritma_exit_siniri_asan_egitim_satiri_o_dilimde_yok_sonrakinde_var(monkeypatch):
    d, X = veri(240)
    m = 30
    j0 = 240 - 4 * m                                    # ilk dilim siniri (satir indeksi)
    sinir = d["decision_ts"].iloc[j0]
    d["exit_ts"] = d["decision_ts"] + pd.Timedelta(hours=1)
    kurban = j0 - 3
    d.loc[d.index[kurban], "exit_ts"] = sinir + pd.Timedelta(hours=5)        # etiketi dilim 0 doneminde bitiyor, dilim 1'in sinirindan once degil
    d.loc[d.index[kurban], "exit_ts"] = sinir + pd.Timedelta(hours=1)        # dilim 0 sinirindan SONRA, dilim 1 sinirindan (30 satir ~ 300 saat) once biter
    cag = _spy(monkeypatch)
    OG.sina(d, X, NOW)
    k = d["k"].iloc[kurban]
    assert k not in cag[0] and all(k in c for c in cag[1:])


def test_exit_yoksa_30_gun_varsayimi(monkeypatch):
    d, X = veri(240)
    cag = _spy(monkeypatch)
    OG.sina(d.drop(columns="exit_ts"), X, NOW)         # 10 saat arali satirlar: 30 gun = 72 satir aritilir
    assert len(cag[0]) <= 240 - 4 * 30 - 72 + 1
    cag2 = _spy(monkeypatch)
    OG.sina(d, X, NOW)
    assert len(cag2[0]) > len(cag[0])


def test_olay_ambargosu_sinamayla_ayni_olaydaki_egitim_satiri_atilir(monkeypatch):
    n, m = 240, 30
    d, X = veri(n, aralik_saat=10)
    j0 = n - 4 * m
    t = d["decision_ts"].copy()
    t.iloc[j0 - 1] = t.iloc[j0] - pd.Timedelta(hours=1)          # sinira 1 saat kala: ayni olay (<= 3 mum bosluk)
    d["decision_ts"] = t
    d["exit_ts"] = d["decision_ts"] + pd.Timedelta(minutes=1)
    cag = _spy(monkeypatch)
    OG.sina(d, X, NOW)
    assert d["k"].iloc[j0 - 1] not in cag[0] and d["k"].iloc[j0 - 2] in cag[0]


# ---------------------------------------------------------------------------------------------------------- 5-6
def test_guclu_sinyal_n400_gecer():
    d, X = veri(400, seed=3, sinyal=True)
    s = OG.sina(d, X, NOW)
    assert s["gecti"] is True and s["gecen_dilim"] >= 3 and s["neden"] == "gecti"
    assert s["auc"] >= s["auc_gerekli"] and s["ll_model"] < s["ll_taban"]


def test_saf_gurultu_gecme_orani_en_fazla_yuzde_8():
    gecen = sum(OG.sina(*veri(200, seed=sd), NOW)["gecti"] for sd in range(200))
    assert gecen / 200 <= 0.08


# ---------------------------------------------------------------------------------------------------------- 7-9
def _sabitle(monkeypatch, dilim_auc, havuz_auc):
    sayac = {"i": 0}

    def auc(p, y):
        i = sayac["i"]
        sayac["i"] += 1
        return dilim_auc[i] if i < len(dilim_auc) else havuz_auc
    monkeypatch.setattr(OG, "_auc", auc)
    ll = {"i": 0}

    def log_loss(p, y):                                   # cagri sirasi: (model, taban) cifti her dilimde ve havuzda
        ll["i"] += 1
        return 0.5 if ll["i"] % 2 == 1 else 1.0
    monkeypatch.setattr(OG.M, "log_loss", log_loss)


def test_cogunluk_kurali_iki_dilim_gecer_iki_gecmez(monkeypatch):
    _sabitle(monkeypatch, [0.6, 0.6, 0.4, 0.4], 0.99)
    d, X = veri(240)
    s = OG.sina(d, X, NOW)
    assert s["gecen_dilim"] == 2 and s["neden"] == "sinama_dilim" and s["gecti"] is False
    assert [x["gecti"] for x in s["dilimler"]] == [True, True, False, False]


def test_havuz_citasi_auc_hemen_altinda_sinama_auc_ve_deneme_artinca_yukselir(monkeypatch):
    d, X = veri(240)
    _sabitle(monkeypatch, [0.6] * 4, 0.99)
    s1 = OG.sina(d, X, NOW, deneme=1)
    s4 = OG.sina(d, X, NOW, deneme=4)
    assert s1["gecti"] is True and s1["z"] == 1.645 and round(s4["z"], 6) == round(1.645 + 0.9, 6) and s4["auc_gerekli"] > s1["auc_gerekli"]
    sinir = (s1["auc_gerekli"] + s4["auc_gerekli"]) / 2          # deneme=1'in citasini gecer, deneme=4'unkini gecemez
    _sabitle(monkeypatch, [0.6] * 4, sinir)
    assert OG.sina(d, X, NOW, deneme=1)["gecti"] is True
    _sabitle(monkeypatch, [0.6] * 4, sinir)
    r4 = OG.sina(d, X, NOW, deneme=4)
    assert r4["gecti"] is False and r4["neden"] == "sinama_auc"
    _sabitle(monkeypatch, [0.6] * 4, s1["auc_gerekli"] - 1e-3)
    assert OG.sina(d, X, NOW, deneme=1)["neden"] == "sinama_auc"


def test_z_tavani():
    assert OG.sinama_z(50) == 3.0 and OG.sinama_z(1) == 1.645 and OG.sinama_z(2) == pytest.approx(1.945)
    s = OG.sina(*veri(240), NOW, deneme=50)
    assert s["z"] == 3.0


# ---------------------------------------------------------------------------------------------------------- 10
def _ogr(tmp_path, monkeypatch, sonuclar):
    """200+ etiketli satiri olan ogrenici; `OG.sina` sirayla `sonuclar`i doner ve gelen `deneme`yi kaydeder."""
    defter = TO.SahteDefter()
    og = TO._sinama_ogrenici(tmp_path, defter, 240, ogrenilebilir=True, seed=5)
    assert og.topla(NOW) == 240
    gelen = []
    it = iter(sonuclar)

    def sahte(d, X, simdi, **kw):
        gelen.append(kw.get("deneme"))
        return dict(next(it))
    monkeypatch.setattr(OG, "sina", sahte)
    return og, gelen


def test_deneme_sayaci_basarisizda_artar_yetersizde_artmaz_gecince_azalir_ve_kalici(tmp_path, monkeypatch):
    og, gelen = _ogr(tmp_path, monkeypatch, [{"gecti": False, "neden": "sinama_auc"}, {"gecti": False, "neden": "sinama_yetersiz_veri"},
                                             {"gecti": False, "neden": "sinama_dilim"}, {"gecti": True, "neden": "gecti"}, {"gecti": True, "neden": "gecti"}])
    assert og.sinama_deneme == 1
    og.guncelle(NOW)
    assert og.sinama_deneme == 2 and gelen == [1]
    og.sonraki_sinama_n = None
    og.guncelle(NOW)
    assert og.sinama_deneme == 2                                   # yetersiz veri sayilmaz
    og.sonraki_sinama_n = None
    og.guncelle(NOW)
    assert og.sinama_deneme == 3 and gelen == [1, 2, 2]
    og._durum_yaz(NOW)
    assert json.loads((tmp_path / "og" / "durum.json").read_text())["sinama_deneme"] == 3
    og2 = OG.Ml1Ogrenici(tmp_path / "og", tmp_path / "models" / "ml1_package.json", now_fn=lambda: NOW, ledger=TO.SahteDefter(), min_islem=240)
    assert og2.baslat(NOW) and og2.sinama_deneme == 3              # yeniden baslatmada geri yuklenir
    og.sonraki_sinama_n = None
    og.guncelle(NOW)
    assert og.sinama_deneme == 2                                   # gecis: 3 -> 2
    og.sonraki_sinama_n = None
    og.guncelle(NOW)
    assert og.sinama_deneme == 1
    og.sonraki_sinama_n = None


def test_deneme_sayaci_eski_durum_dosyasinda_1den_baslar(tmp_path):
    og = TO._ogrenici(tmp_path, TO.SahteDefter())
    assert og.sinama_deneme == 1 and og.sinama_ayar == {}


# ---------------------------------------------------------------------------------------------------------- 11-12
def test_geriye_uyum_anahtarlari_ve_gorunum_yeni_nedenlerle_calisir():
    s = OG.sina(*veri(240, seed=2), NOW)
    for k in ("ll_model", "ll_taban", "auc", "n_sinama", "n_egitim", "sinir_ts", "neden", "gecti", "taban_oran", "deneme", "z", "auc_gerekli", "gecen_dilim",
              "dilim_sayisi", "dilimler"):
        assert k in s, k
    assert set(s["dilimler"][0]) >= {"n_egitim", "n_sinama", "ll_model", "ll_taban", "auc", "gecti", "sinir_ts"}
    for neden in ("sinama_yetersiz_veri", "sinama_egitim_uydurulamadi", "sinama_tek_sinif", "sinama_dilim", "sinama_logloss", "sinama_auc"):
        assert MG.sinama_metni({"gecti": False, "neden": neden}) is None or isinstance(MG.sinama_metni({"gecti": False, "neden": neden}), str)


def test_ayar_dogrulama_sinir_disi_reddedilir_bilinmeyen_sinama_anahtari_reddedilir():
    def ml1(**kw):
        return C._build_ml1({"aktif": True, "ogrenme": {"aktif": True, **kw}})
    assert ml1(sinama_dilim=4, sinama_z0=1.645, sinama_z_tavan=3.0)
    for kw in ({"sinama_dilim": 2}, {"sinama_dilim": 9}, {"sinama_dilim_min": 19}, {"sinama_oos_oran": 0.29}, {"sinama_oos_oran": 0.61},
               {"sinama_egitim_min": 49}, {"sinama_z0": 0.9}, {"sinama_z0": 3.1}, {"sinama_z_artis": -0.1}, {"sinama_z_artis": 1.1},
               {"sinama_z_tavan": 4.1}, {"sinama_z0": 2.0, "sinama_z_tavan": 1.5}, {"arsiv_sakla": 4}, {"arsiv_sakla": 501}, {"kayma_esik": 0},
               {"kayma_esik": 2.1}, {"kayma_pencere": 49}, {"kayma_min_n": 19}, {"sinama": False}):
        with pytest.raises(C.ConfigError):
            ml1(**kw)
