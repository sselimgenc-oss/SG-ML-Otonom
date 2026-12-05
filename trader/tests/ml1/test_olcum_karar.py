"""P2c K: karar yardimcilari (`ort_karari`, `fark_karari`, `oran_karari`, `auc_fark_karari`) ve mevcut 11 olcumun `karar` alani."""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("pyarrow")
from olcum_destek import D0, islem, sahte_ogren  # noqa: E402

from trader_engine import ml1_ogren as OG  # noqa: E402
from trader_engine import olcumler as OL  # noqa: E402

T0 = pd.Timestamp("2026-12-01 00:00", tz="UTC")


# ---------------------------------------------------------------------------------------------- 5: elle hesaplanmis ornekler
def test_ort_karari_elle_hesap_ve_uc_dal():
    x = [0.5, 0.3] * 20                                                      # ort 0,4; her deger ort +- 0,1
    k = OL.ort_karari(x, esik=0.10)
    sd = math.sqrt(40 * 0.01 / 39)
    se = sd / math.sqrt(40)
    assert k["n"] == 40 and k["ort"] == pytest.approx(0.4) and k["se"] == pytest.approx(se, abs=1e-6)
    assert k["alt"] == pytest.approx(0.4 - 1.96 * se, abs=1e-6) and k["ust"] == pytest.approx(0.4 + 1.96 * se, abs=1e-6)
    assert k["karar"] == "oner" and k["n_gerekli"] == math.ceil(40 * (1.96 * se / 0.05) ** 2) == 16
    assert OL.ort_karari([-0.3, -0.1] * 20, esik=0.10)["karar"] == "kapat"                  # ust < esik
    assert OL.ort_karari([1.0, -0.8] * 20, esik=0.05)["karar"] == "bekle"                   # GA sifiri icinde


def test_fark_karari_elle_hesap():
    a, b = [0.5, 0.3] * 20, [0.0, 0.2] * 20
    k = OL.fark_karari(a, b, esik=0.10)
    se = math.sqrt(2 * (0.01 * 40 / 39) / 40)
    assert k["n"] == 40 and k["ort"] == pytest.approx(0.3) and k["se"] == pytest.approx(se, abs=1e-6) and k["alt"] == pytest.approx(0.3 - 1.96 * se, abs=1e-6)
    assert k["karar"] == "oner" and OL.fark_karari(b, a, esik=0.10)["karar"] == "kapat"
    assert OL.fark_karari([1.0, -1.0] * 20, [0.9, -1.1] * 20, esik=0.10)["karar"] == "bekle"
    assert OL.fark_karari(a + [0.4] * 5, b[:35], esik=0.10)["n"] == 35                      # n = kucuk grup


def test_oran_karari_wilson_elle():
    k = OL.oran_karari(60, 100, esik=0.50)
    z, p, n = 1.96, 0.6, 100
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    assert k["alt"] == pytest.approx(c - h, abs=1e-6) and k["ust"] == pytest.approx(c + h, abs=1e-6) and k["alt"] == pytest.approx(0.50197, abs=1e-4)
    assert k["karar"] == "oner" and OL.oran_karari(60, 100, esik=0.80)["karar"] == "kapat" and OL.oran_karari(60, 100, esik=0.65)["karar"] == "bekle"
    assert k["n_gerekli"] == math.ceil(1.96 ** 2 * 0.24 / 0.05 ** 2) == 369
    assert OL.oran_karari(0, 100, esik=0.5)["n_gerekli"] == math.ceil(1.96 ** 2 * 0.09 / 0.05 ** 2)       # p [0,1; 0,9] arasina kirpilir
    g = OL.oran_karari(100, 100, esik=0.80, kapat_esik=0.70)
    assert g["karar"] == "oner" and OL.oran_karari(50, 100, esik=0.80, kapat_esik=0.70)["karar"] == "kapat" and OL.oran_karari(75, 100, esik=0.80, kapat_esik=0.70)["karar"] == "bekle"


def test_auc_fark_karari_elle():
    marj = 1.645 * math.sqrt(2) * 0.05
    k = OL.auc_fark_karari(0.12, 0.05, n=100)
    assert k["karar"] == "oner" and k["marj"] == pytest.approx(marj, abs=1e-6) and k["n_gerekli"] == math.ceil(100 * (marj / 0.03) ** 2)
    assert OL.auc_fark_karari(-0.12, 0.05, n=100)["karar"] == "kapat" and OL.auc_fark_karari(0.05, 0.05, n=100)["karar"] == "bekle"
    assert OL.auc_fark_karari(0.12, 0.05, n=20)["karar"] == "bekle" and OL.auc_fark_karari(None, 0.05, n=100)["karar"] == "bekle"


def test_n_30_altinda_her_karar_bekle():
    assert OL.ort_karari([1.0] * 10 + [1.01] * 10, esik=0.1)["karar"] == "bekle"
    assert OL.fark_karari([1.0, 1.1] * 10, [0.0, 0.1] * 10, esik=0.1)["karar"] == "bekle"
    assert OL.oran_karari(20, 20, esik=0.5)["karar"] == "bekle" and OL.N_TABAN == 30
    assert OL.ort_karari([1.0], esik=0.1)["n_gerekli"] is None and OL.ort_karari([], esik=0.1)["karar"] == "bekle"


def test_n_gerekli_genisligi_1_bolu_karekok_n_ve_bekleden_karara():
    k40, k160 = OL.ort_karari([0.5, 0.3] * 20, esik=0.1), OL.ort_karari([0.5, 0.3] * 80, esik=0.1)
    assert (k40["ust"] - k40["alt"]) / (k160["ust"] - k160["alt"]) == pytest.approx(2.0, rel=0.02)           # genislik ~ 1/sqrt(n)
    assert k160["n_gerekli"] == pytest.approx(k40["n_gerekli"], abs=2)                                          # gereken n verinin ozelligi: n ile degismez
    kucuk, buyuk = OL.ort_karari([1.0, -0.8] * 15, esik=0.05), OL.ort_karari([1.0, -0.8] * 1000, esik=0.05)     # ayni ortalama (0,1)
    assert kucuk["karar"] == "bekle" and buyuk["karar"] == "oner" and kucuk["n_gerekli"] > kucuk["n"]
    ilk = OL.ilerleme_of(kucuk, "gercek")
    assert ilk == {"n": 30, "hedef": kucuk["n_gerekli"], "birim": "gercek"} and OL.ilerleme_of(buyuk, "gercek")["hedef"] == buyuk["n"]            # karar varsa %100


# ---------------------------------------------------------------------------------------------- 6: saf gurultu
def test_saf_gurultude_fark_karari_oner_orani_5_yuzde_alti_eski_kural_20_yuzde_ustu():
    rng = np.random.default_rng(7)
    yeni = eski = 0
    for _ in range(500):
        a, b = rng.normal(0.0, 1.2, 40), rng.normal(0.0, 1.2, 40)
        yeni += OL.fark_karari(a, b, esik=0.10)["karar"] == "oner"
        eski += float(a.mean() - b.mean()) > 0.15                                           # eski kural: fark > 0,15 R (grup basina n >= 40)
    assert yeni / 500 <= 0.05
    assert eski / 500 >= 0.20                                                                # kuralin neden degistiginin kaniti


# ---------------------------------------------------------------------------------------------- 7: 11 olcumun karar alani (her satir icin oner/kapat/bekle)
def _yon(og=None, cfg=None):
    y = OL.OlcumYonetici("/tmp/yok-olcum", now_fn=lambda: T0, ml1_cfg=cfg or {"ogrenme": {}}, ogren=og or sahte_ogren())
    return y


def _gercek(n, r_fn, *, skor=None, y_fn=None, arm="T1@1h", t0=T0 + pd.Timedelta(hours=1)):
    out = []
    for i in range(n):
        r = float(r_fn(i))
        out.append(islem(i + 1, arm_id=arm, setup=arm.split("@")[0], tf=arm.split("@")[1], r_net=r, y=int(r > 0) if y_fn is None else y_fn(i), skor=skor,
                         decision_ts=t0 + pd.Timedelta(minutes=i), exit_ts=t0 + pd.Timedelta(hours=1, minutes=i)))
    return out


def test_eksik_dakika_stop_karari():
    for stop, beklenen in ((30, "oner"), (0, "kapat"), (5, "bekle")):
        y = _yon(sahte_ogren(*_gercek(100, lambda i: 1.0)))
        y.say("eksik_dakika_stop", "stop", stop)
        k = OL.KAYIT["eksik_dakika_stop"].fn(y, T0)
        assert k["karar"] == beklenen and k["oran"]["n"] == 100, (stop, k)


def test_golge_gercek_karari():
    def satirlar(uyum):
        return [{"dr": 0.1, "y_sanal": 1, "y_gercek": 1 if i < uyum else 0} for i in range(100)]
    for uyum, beklenen in ((100, "oner"), (50, "kapat"), (75, "bekle")):
        y = _yon()
        o = OL._golge_ozet(y, satirlar(uyum))
        assert o["karar"] == beklenen and o["uyum_ga"]["n"] == 100, uyum
    assert OL._golge_ozet(_yon(), satirlar(75))["agirlik_dusur"] is True                      # kodda otomatik 0,5 agirlik kurali AYNEN


def test_iz_kadans_karari():
    def satirlar(d1, d5, n=60):
        rng = np.random.default_rng(3)
        out = []
        for _ in range(n):
            r15 = float(rng.normal())
            out.append({"mod": "trail", "r_15": r15, "r_5": r15 + d5 + float(rng.normal(0, 0.1)), "r_1": r15 + d1 + float(rng.normal(0, 0.1))})
        return out
    assert OL._iz_ozet(_yon(), satirlar(0.4, 0.0))["karar"] == "oner"                       # herhangi biri
    assert OL._iz_ozet(_yon(), satirlar(0.0, 0.0))["karar"] == "kapat"                      # ikisi de ust < 0,05
    assert OL._iz_ozet(_yon(), satirlar(0.4, 0.0, n=10))["karar"] == "bekle"


def test_kalibrasyon_karari():
    rb = {"aktif": True, "bantlar": [[0.5, 0.005]], "tavan": 0.015, "min_islem": 100, "ece_maks": 0.10, "kalibrasyon_pencere": 300}

    def olc(rows):
        return OL.KAYIT["kalibrasyon"].fn(SimpleNamespace(ogren=sahte_ogren(*rows), ml1_cfg={"risk_bantlari": rb}), D0)
    iyi = [islem(i + 1, skor=0.7, y=1 if i < 70 else 0, r_net=1.0 if i < 70 else -1.0) for i in range(100)]
    kotu = [islem(i + 1, skor=0.9, y=0, r_net=-1.0) for i in range(100)]
    assert olc(iyi)["karar"] == "oner" and olc(kotu)["karar"] == "kapat" and olc(iyi[:50])["karar"] == "bekle"
    assert olc(iyi)["ilerleme"] == {"n": 100, "hedef": 100, "birim": "ml1"}


def test_girdi_kaymasi_karari_uyari_oner_degilse_bekle(tmp_path):
    import test_olcum_girdi_kaymasi as G
    assert OL.KAYIT["girdi_kaymasi"].fn(G._kur(tmp_path / "a", kayma={"vol_ratio": 2.0}), G.NOW)["karar"] == "oner"
    assert OL.KAYIT["girdi_kaymasi"].fn(G._kur(tmp_path / "b"), G.NOW)["karar"] == "bekle"


def test_capraz_tf_tekrar_karari():
    yuksek = {"capraz_cift": 200, "etiket_uyumu": 0.95, "bagimsiz_oran": 0.6, "n_satir": 300}
    assert OL._capraz_karar(yuksek)["karar"] == "oner"
    assert OL._capraz_karar({**yuksek, "etiket_uyumu": 0.5})["karar"] == "kapat"                                # Wilson ust < %80
    assert OL._capraz_karar({**yuksek, "bagimsiz_oran": 0.9})["karar"] == "kapat"                               # n_satir >= 100 ve oran >= 0,80
    assert OL._capraz_karar({**yuksek, "etiket_uyumu": 0.82, "capraz_cift": 100, "bagimsiz_oran": 0.6})["karar"] == "bekle"


def _baglam_df(n_a, n_b, fark, sd=1.0, seed=1):
    rng = np.random.default_rng(seed)
    r = np.concatenate([rng.normal(fark, sd, n_a), rng.normal(0.0, sd, n_b)])
    ust = [True] * n_a + [False] * n_b
    n = len(r)
    return pd.DataFrame({"k": [f"k{i}" for i in range(n)], "decision_ts": [T0 + pd.Timedelta(hours=i) for i in range(n)], "y": (r > 0).astype(float), "pair": "BTC/USDT",
                         "side": "long", "tf": "1h", "sanal": False, "exit_ts": T0, "r_net": r, "arm_id": "T1@1h", "baglam": [{"ust_uyum": u, "yon_uyum_1g": u, "kume": "kripto"} for u in ust]})


def test_baglam_kaydi_karari_ve_eski_kural_yok():
    def olc(df):
        return OL.KAYIT["baglam_kaydi"].fn(_yon(sahte_ogren(etiketli=df)), T0)
    assert olc(_baglam_df(400, 400, 0.6))["karar"] == "oner"
    assert olc(_baglam_df(400, 400, 0.0, sd=0.3))["karar"] == "kapat"
    k = olc(_baglam_df(40, 40, 0.2))                                                       # eski kural: 40+40 isleme 0,15 R fark "yeterli" sayilirdi
    assert k["karar"] == "bekle" and k["ust_uyum_karar"]["n_gerekli"] > 80


def test_yalin_model_karari_bir_hafta_arayla_iki_olcum(tmp_path, monkeypatch):
    sonuc = {"auc": 0.62, "ll_model": 0.7, "ll_taban": 0.7, "gecen_dilim": 3, "gecti": True, "n_sinama": 200, "auc_gerekli": 0.58, "z": 1.645}
    yalin = dict(sonuc, auc=0.62 + 0.15)
    monkeypatch.setattr(OG, "sina", lambda d, X, D, **kw: yalin if X.shape[1] < 63 else sonuc)
    og = sahte_ogren(esik_asildi=lambda: True, n_kapali=100, yari_omur=30.0, sinama_ayar={})
    og._tampon = lambda: (pd.DataFrame({"k": ["a"]}), np.zeros((1, 63)))
    og.etkin_sanal_agirlik = lambda: 1.0
    import trader_engine.olcumler as OLM
    monkeypatch.setattr(OLM, "yalin_matris", lambda X, a: (np.zeros((len(X), 20)), []))
    y = _yon(og)
    k1 = OL.KAYIT["yalin_model"].fn(y, T0)
    assert k1["auc_karar"]["karar"] == "oner" and k1["karar"] == "bekle" and k1["tek_olcum_oner"] is True        # tek olcumle karar verilmez
    og.n_kapali = 200
    y._ozet["olcumler"]["yalin_model"] = {"guncellendi": T0.isoformat(), **{k: v for k, v in k1.items()}}
    y._son_saat.clear()
    k2 = OL.KAYIT["yalin_model"].fn(y, T0 + pd.Timedelta(days=8))
    assert k2["karar"] == "oner"
    monkeypatch.setattr(OG, "sina", lambda d, X, D, **kw: dict(sonuc, auc=0.40) if X.shape[1] < 63 else sonuc)
    og.n_kapali = 300
    y._son_saat.clear()
    assert OL.KAYIT["yalin_model"].fn(y, T0 + pd.Timedelta(days=9))["karar"] == "kapat"


def test_r_buyukluk_karari():
    def olc(rows):
        y = _yon(sahte_ogren(*rows))
        return OL.KAYIT["r_buyukluk"].fn(y, T0)
    # kazanma %60, ort R < 0
    oner = _gercek(200, lambda i: 0.5 if i % 5 < 3 else -1.5, skor=0.7)
    kapat = _gercek(200, lambda i: 1.5 if i % 5 < 3 else -0.5, skor=0.7)
    assert olc(oner)["karar"] == "oner" and olc(kapat)["karar"] == "kapat" and olc(oner[:10])["karar"] == "bekle"
    assert olc(oner)["ilerleme"]["birim"] == "ml1"


def test_kutuphane_payi_karari():
    from trader_ml.ml1 import groups as G
    aileler = sorted({G.family(a.split("@")[0]) for a in ("T1@1h", "R1@1h", "H2@1h", "TF1@1h", "B1@1h", "S1@1h", "F1@1h", "MF1-YUTAN@1h")})
    arms = ["T1@1h", "R1@1h", "H2@1h", "TF1@1h", "B1@1h", "S1@1h", "F1@1h", "MF1-YUTAN@1h"]
    assert len(aileler) >= 6

    def olc(arm_listesi):
        rows = []
        for i, a in enumerate(arm_listesi):
            rows += _gercek(1, lambda _: 1.0, arm=a, t0=T0 + pd.Timedelta(minutes=i))
            rows[-1]["trade_id"] = i + 1
        return OL.KAYIT["kutuphane_payi"].fn(_yon(sahte_ogren(*rows)), T0)
    assert olc(["T1@1h"] * 80 + ["R1@1h"] * 20)["karar"] == "oner"
    assert olc([arms[i % 8] for i in range(160)])["karar"] == "kapat"
    assert olc(["T1@1h"] * 50 + ["R1@1h"] * 50)["karar"] == "bekle"


def test_kol_karnesi_karari():
    def olc(n_ab, ort):
        rows = []
        for i in range(n_ab):
            rows += _gercek(1, lambda _: ort + (0.1 if i % 2 else -0.1), arm="T1@1h", t0=T0 + pd.Timedelta(minutes=i))
            rows[-1]["trade_id"] = i + 1
        return OL.KAYIT["kol_karnesi"].fn(_yon(sahte_ogren(*rows)), T0)
    assert olc(25, -1.0)["karar"] == "oner" and olc(25, 1.0)["karar"] == "kapat" and olc(5, -1.0)["karar"] == "bekle"
