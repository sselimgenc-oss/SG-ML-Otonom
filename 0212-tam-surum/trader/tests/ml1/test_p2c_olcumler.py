"""P2c A1-A6: `gercek_golge_payi`, `etkin_orneklem`, `geometri_taban`, `havuz_seyri`, `kapi_karnesi`, `tohum_golge` ve `skor`/`skor_tohum` alanlari."""
from __future__ import annotations

import json
import math
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("pyarrow")

import ml1_motor_destek as T  # noqa: E402
import test_ml1_ogren as TO  # noqa: E402

from trader_engine import ml1_ogren as OG  # noqa: E402
from trader_engine import olcumler as OL  # noqa: E402
from trader_ml.ml1 import model as M  # noqa: E402

NOW = TO.NOW
BAZ = pd.Timestamp(NOW) + pd.Timedelta(days=30)               # temiz sinav doneminden sonra (olcumler yalniz decision_ts >= TEMIZ_SINAV_BASI satirlarini sayar)
ADLAR = M.feature_names()
K = len(ADLAR)


def _og(tmp_path, **kw):
    kw.setdefault("min_islem", 10)
    return TO._ogrenici(tmp_path, TO.SahteDefter(), **kw)


def _yon(og, cfg=None):
    y = OL.OlcumYonetici(Path(og.dir).parent / "olcum", now_fn=lambda: BAZ, ml1_cfg=cfg or {"ogrenme": {}}, ogren=og)
    assert y.baslat(BAZ)
    return y


def _ekle(og, i, y, *, sanal=False, gun=1.0, skor=None, tohum=None, kesif=False, x=None, r=None, pair="BTC/USDT", tf="1h"):
    ts = BAZ - pd.Timedelta(days=gun) - pd.Timedelta(minutes=i * 7)
    x = np.zeros(K, np.float32) if x is None else np.asarray(x, np.float32)
    og._sn.append(og._demet(f"k{i}|{pair}", ts.as_unit("ns").value, float(y), pair, "long", tf, x, sanal, (ts + pd.Timedelta(hours=2)).as_unit("ns").value,
                            (1.0 if y else -1.0) if r is None else r, "T1@1h", None, skor, tohum, kesif))


def _blok(yon, ad, D=None):
    """`adim` sonrasi tam blok (durum/karar/yarar/ilerleme dahil)."""
    yon.adim(D or BAZ)
    return yon._ozet["olcumler"][ad]


def _kapat(og):
    og.n_kapali = len(og._sn)
    og.n_sanal = sum(1 for s in og._sn if s[7])


# =================================================================================================================== 8: gercek_kosulu
def _havuz(og, n_gercek, *, y_ac=None):
    """72 satirlik havuz (en yeni yari) + 72 eski sanal satir; havuzdaki gercek satirlar (n_gercek) dengeli, kalani sanal."""
    og._sn = []
    i = 0
    for _ in range(72):                                                         # eski yari: sanal
        _ekle(og, i, i % 2, sanal=True, gun=20.0)
        i += 1
    for j in range(72):
        gercek = j < n_gercek
        y = (j % 2) if y_ac is None else y_ac
        _ekle(og, i, y, sanal=not gercek, gun=1.0)
        i += 1
    _kapat(og)
    og._gercek_kosulu_onb = None                                                 # n_kapali ayni kaldigi icin onbellek elle temizlenir (uretimde satir eklenince n_kapali degisir)


def test_gercek_kosulu_34_tutmaz_36_tutar_tek_sinif_tutmaz(tmp_path):
    og = _og(tmp_path, sinama_gercek_se_maks=0.10)
    _havuz(og, 34)
    k = og.gercek_kosulu()
    assert (k["n1"], k["n0"]) == (17, 17) and k["tuttu"] is False and k["se0"] == pytest.approx(math.sqrt(35 / (12 * 17 * 17)))
    assert og.esik_asildi() is False
    _havuz(og, 36)
    k = og.gercek_kosulu()
    assert (k["n1"], k["n0"]) == (18, 18) and k["tuttu"] is True and k["se0"] == pytest.approx(math.sqrt(37 / (12 * 18 * 18))) and og.esik_asildi() is True
    assert set(k) == {"n1", "n0", "se0", "se_maks", "tuttu", "gercek_gerekli"}
    _havuz(og, 36, y_ac=1)                                                       # tek sinif
    k = og.gercek_kosulu()
    assert k["tuttu"] is False and k["se0"] is None and og.esik_asildi() is False
    og2 = _og(tmp_path / "b", sinama_gercek_se_maks=0.10)
    _havuz(og2, 0)
    assert og2.gercek_kosulu()["gercek_gerekli"] == 72                          # havuzda gercek yok


def test_gercek_kosulu_gerekli_toplam_gercek_cinsinden(tmp_path):
    og = _og(tmp_path, sinama_gercek_se_maks=0.10)
    _havuz(og, 24)                                                               # 12 + 12 gercek (havuz); toplamda 24 gercek
    k = og.gercek_kosulu()
    assert k["gercek_gerekli"] == math.ceil(24 * (k["se0"] / 0.10) ** 2) and k["gercek_gerekli"] > 24


def test_se_maks_0_kosul_yok_ve_surum_pozitifken_aranmaz(tmp_path):
    og = _og(tmp_path, sinama_gercek_se_maks=0.0)
    _havuz(og, 0)
    assert og.esik_asildi() is True and og.gercek_kosulu()["tuttu"] is True
    og = _og(tmp_path / "s", sinama_gercek_se_maks=0.10)
    _havuz(og, 0)
    assert og.esik_asildi() is False
    og.surum = 1                                                                 # ilk yayindan SONRA kosul aranmaz
    assert og.esik_asildi() is True


def test_gercek_bekle_sayaci_durum_json_ve_gec_olan_varis(tmp_path):
    og = _og(tmp_path, sinama_gercek_se_maks=0.10)
    _havuz(og, 20)
    assert og.guncelle(NOW) is None and og.sayac["gercek_bekle"] == 1 and og.sayac["esik_bekle"] == 0
    og2 = _og(tmp_path / "e", sinama_gercek_se_maks=0.10, min_islem=500)
    _havuz(og2, 20)
    og2.guncelle(NOW)
    assert og2.sayac["esik_bekle"] == 1 and og2.sayac["gercek_bekle"] == 0
    og._durum_yaz(NOW)
    d = json.loads((Path(og.dir) / "durum.json").read_text())
    assert d["gercek_kosulu"]["tuttu"] is False and "gunluk_hiz_gercek" in d and "tahmini_varis_gercek" in d
    assert d["gercek"] == og.n_kapali - og.n_sanal
    if d["tahmini_varis_gercek"] and d["tahmini_varis"]:
        assert d["tahmini_varis"] >= d["tahmini_varis_gercek"]                    # tahmini_varis = iki varistan GEC olan
    assert d["sanal_secim"] == {}


def test_gercek_golge_payi_olcumu_auc_saptanabilir_elle(tmp_path):
    og = _og(tmp_path, sinama_gercek_se_maks=0.10)
    _havuz(og, 30)
    o = OL.KAYIT["gercek_golge_payi"].fn(_yon(og), BAZ)
    n1 = n0 = 36                                                                 # havuz: 15+15 gercek + 42 sanal (y = j%2 -> 36/36)
    se0 = math.sqrt((n1 + n0 + 1) / (12 * n1 * n0))
    z_k = OG.sinama_z(1)
    assert o["n_etiketli"] == 144 and o["n_gercek"] == 30 and o["n_sanal"] == 114 and o["gercek_pay"] == pytest.approx(30 / 144, abs=1e-6)
    assert o["sinav_gucu"]["auc_saptanabilir"] == pytest.approx(0.5 + (z_k + 0.84) * se0, abs=1e-5) and o["kosul"]["tuttu"] is False
    assert o["son_sinav"] == {"gecti": None, "auc": None, "n_sinama": None, "n_sinama_gercek": None, "gercek": None}
    assert o["ilerleme"]["birim"] == "gercek" and o["ilerleme"]["n"] == 30 and o["ilerleme"]["hedef"] == o["kosul"]["gercek_gerekli"] and o["karar"] == "bekle"


def test_gercek_golge_payi_karar_dallari(tmp_path):
    def olc(auc, n1=40, n0=40):
        og = _og(tmp_path / f"{auc}", sinama_gercek_se_maks=0.10)
        _havuz(og, 36)
        og.son_sinama = {"gecti": True, "auc": 0.7, "n_sinama": 200, "n_sinama_gercek": n1 + n0, "gercek": {"n": n1 + n0, "auc": auc, "n1": n1, "n0": n0}}
        return _blok(_yon(og), "gercek_golge_payi")
    se = math.sqrt(81 / (12 * 1600))
    assert olc(0.5 + 1.645 * se + 0.01)["karar"] == "oner" and olc(0.50)["karar"] == "kapat" and olc(0.5 + 1.645 * se - 0.01)["karar"] == "bekle"
    assert olc(0.5)["yarar"] == "hayir" and olc(0.9)["yarar"] == "evet"


# =================================================================================================================== 9: agirliklar / etkin ornek
def test_uydur_agirliklar_cikarimdan_once_ile_bit_bit_ayni():
    d, X = TO._tampon(300, seed=3)
    d2, X2 = TO._tampon(80, yas_gun=45.0, seed=9)
    d2["k"] = "e" + d2["k"]
    d, X = pd.concat([d, d2], ignore_index=True), np.vstack([X, X2])
    d["sanal"] = (np.arange(len(d)) % 3 == 0)
    r = OG.uydur(d, X, NOW, sanal_agirlik=0.5)
    # sabitler: `agirliklar` cikarilmadan ONCE (HEAD f471dd0) ayni girdiyle uretildi
    # 30.11: makineler arasi kayan nokta (BLAS/CPU) son 1-2 bitte farkli olabilir (CI'da 2 ulp fark goruldu); sabitler 1e-12 goreli toleransla
    tol = dict(rel=1e-12, abs=1e-15)
    assert r["coef"][:6].tolist() == pytest.approx([-0.03051660273328311, -0.04224130806229123, -0.022026997981315213, 0.0743841684003909, 0.09889595545323746, 0.11330681815574417], **tol)
    assert float(r["b"]) == pytest.approx(-0.18377925780712503, **tol) and float(r["n_etkin"]) == pytest.approx(81.9775465241326, **tol)
    assert float(r["coef"].sum()) == pytest.approx(1.6498861519782775, **tol) and r["n_sonuc"] == 380
    w = OG.agirliklar(d.iloc[r["keep"]].reset_index(drop=True), NOW, sanal_agirlik=0.5)
    assert float(w.sum()) == float(r["n_etkin"])


def test_etkin_n_esit_agirlik_n_tek_baskin_1():
    assert OL._etkin(np.ones(50)) == pytest.approx(50.0)
    assert OL._etkin(np.array([1000.0] + [0.001] * 100)) == pytest.approx(1.0, abs=1e-3)


def test_etkin_orneklem_olcumu_denge_etkin_n_elle(tmp_path):
    og = _og(tmp_path, min_islem=10)
    og._sn = []
    for i in range(63):                                                          # son 7 gunde 63 satir, ayri olaylar (cift/yon/tf ayri)
        _ekle(og, i, i % 2, gun=0.1 + (i / 63.0) * 6.5, pair=f"P{i}/USDT")
    _ekle(og, 63, 1, gun=10.0, pair="P63/USDT")
    _kapat(og)
    o = OL.KAYIT["etkin_orneklem"].fn(_yon(og), BAZ)
    hiz = 63 / 7.0
    assert o["n"] == 64 and o["gunluk_hiz"] == pytest.approx(round(hiz, 2)) and o["denge_etkin_n"] == pytest.approx(2 * round(hiz, 2) * 30 / math.log(2), abs=1e-3)
    assert o["yari_omur_gun"] == 30.0 and o["etkin_n"] <= 64 and o["oran"] == pytest.approx(o["etkin_n"] / 64, abs=1e-6)
    assert o["karar"] == "kapat" and o["gercek"]["n"] == 64                      # oran >= 0,5: sorun yok
    assert set(o) >= {"n", "toplam_agirlik", "etkin_n", "gercek", "yas_medyan_gun", "yari_omur_gun", "oran", "denge_etkin_n"}


def test_etkin_orneklem_karari_az_etkin_oner_ve_bekle(tmp_path):
    og = _og(tmp_path, min_islem=10, yari_omur_gun=0.5)                           # cok kisa yari omur: eski satirlar neredeyse agirliksiz
    og._sn = []
    for i in range(60):
        _ekle(og, i, i % 2, gun=1.0 + i * 0.5, pair=f"P{i}/USDT")
    _kapat(og)
    assert OL.KAYIT["etkin_orneklem"].fn(_yon(og), BAZ)["karar"] == "oner"
    og2 = _og(tmp_path / "b", min_islem=500)
    og2._sn = []
    for i in range(60):
        _ekle(og2, i, i % 2, gun=1.0 + i * 0.5, pair=f"P{i}/USDT")
    _kapat(og2)
    assert OL.KAYIT["etkin_orneklem"].fn(_yon(og2), BAZ)["karar"] in ("bekle", "oner")           # n < min_islem: oran kararina bakilmaz (yalniz tavan kuralı)


# =================================================================================================================== 10: geometri_taban
def test_geometri_p0_rr1_yarim_rr3_ceyrek_ve_z_elle():
    ix = {a: i for i, a in enumerate(ADLAR)}
    n = 8
    X = np.zeros((n, K))
    X[:, ix["has_target"]] = [1, 1, 1, 1, 1, 1, 0, 1]
    X[:, ix["tgt_stop_ratio"]] = [1, 1, 1, 1, 3, 3, 2, 3]
    d = pd.DataFrame({"y": [1.0, 0, 1, 0, 1, 0, 1, 0], "sanal": [False, False, True, True, False, False, False, True]})
    g = OL.geometri_hesapla(d, X, ADLAR)
    assert g["n_haric"] == 1 and g["toplam"]["n"] == 7
    assert g["toplam"]["ort_p0"] == pytest.approx((4 * 0.5 + 3 * 0.25) / 7, abs=1e-6)
    p0 = np.array([.5, .5, .5, .5, .25, .25, .25])
    y = np.array([1, 0, 1, 0, 1, 0, 0.0])
    assert g["toplam"]["z"] == pytest.approx((y.sum() - p0.sum()) / math.sqrt((p0 * (1 - p0)).sum()), abs=1e-5)
    assert g["gercek"]["n"] == 4 and g["sanal"]["n"] == 3 and g["gercek"]["fark"] == pytest.approx(0.5 - (0.5 + 0.5 + 0.25 + 0.25) / 4, abs=1e-6)


def test_geometri_taban_olcumu_sinama_durumunu_degistirmez(tmp_path):
    defter = TO.SahteDefter()
    og = TO._sinama_ogrenici(tmp_path, defter, 240, ogrenilebilir=True, seed=5)
    og.topla(NOW)
    assert og.guncelle(NOW)["sonuc"] == "yazildi"
    paket = Path(og.paket_yolu).read_bytes()
    jl = (Path(og.dir) / "guncellemeler.jsonl").read_bytes()
    once = (og.sinama_deneme, og.sonraki_sinama_n, og.n_kapali, dict(og.sayac))
    o = OL.KAYIT["geometri_taban"].fn(_yon(og), BAZ)
    assert o["model_geometri"] is not None and o["karar"] in ("oner", "kapat", "bekle") and o["p0"]["n_haric"] >= 0
    assert Path(og.paket_yolu).read_bytes() == paket and (Path(og.dir) / "guncellemeler.jsonl").read_bytes() == jl
    assert (og.sinama_deneme, og.sonraki_sinama_n, og.n_kapali, dict(og.sayac)) == once


# =================================================================================================================== 11: havuz_seyri
def test_havuz_seyri_haftalik_ga_egim_ve_sinama_gecmisi_yeniden_baslatmada(tmp_path):
    og = _og(tmp_path)
    og._sn = []
    rng = np.random.default_rng(2)
    bas = pd.Timestamp("2026-11-30 12:00", tz="UTC")
    for h in range(8):                                                           # 8 hafta; puanli satirlarin gecis orani haftalar icinde AZALIYOR
        for j in range(40):
            ts = bas + pd.Timedelta(days=7 * h, minutes=j)
            p = 0.62 if j < 40 - 4 * h else 0.4
            og._sn.append(og._demet(f"k{h}-{j}", ts.as_unit("ns").value, float(j % 2), f"P{j}/USDT", "long", "1h", np.zeros(K, np.float32), bool(j % 3 == 0),
                                    (ts + pd.Timedelta(hours=2)).as_unit("ns").value, float(rng.normal(-0.2, 1.0)), "T1@1h", None, p))
    og.n_kapali = len(og._sn)
    yon = OL.OlcumYonetici(tmp_path / "olcum", now_fn=lambda: bas + pd.Timedelta(days=60), ml1_cfg={"ogrenme": {}}, ogren=og)
    assert yon.baslat(bas + pd.Timedelta(days=60))
    o = OL.KAYIT["havuz_seyri"].fn(yon, bas + pd.Timedelta(days=60))
    assert len(o["haftalik"]) == 8 and all(len(x) == 5 for x in o["haftalik"]) and o["haftalik"][0][1] == 40
    r = np.array([s[9] for s in og._sn])
    k = OL.ort_karari(list(r), esik=0.05)
    assert o["toplam"]["n"] == 320 and o["toplam"]["ort"] == pytest.approx(k["ort"], abs=1e-5) and o["toplam"]["alt"] == pytest.approx(k["alt"], abs=1e-5)
    assert o["gercek"]["n"] + o["sanal"]["n"] == 320
    gecis = [x[4] for x in o["haftalik"]]
    assert gecis[0] == 1.0 and gecis[-1] < gecis[0] and o["gecis_egimi"]["egim"] < 0 and o["gecis_egimi"]["ust"] < 0 and o["gecis_egimi"]["n_hafta"] == 8
    assert o["karar"] == ("oner" if k["ust"] < 0 else ("kapat" if k["alt"] > 0 else "bekle"))
    # sinav seyri: son 10 deneme; yeniden baslatmada guncellemeler.jsonl'den geri gelir
    satirlar = [{"ts": f"2026-12-{i + 1:02d}T00:00:00+00:00", "sonuc": "yazildi", "sinama": {"n_sinama": 100 + i, "gecti": bool(i % 2), "auc": 0.5 + i / 100, "auc_gerekli": 0.6, "deneme": i + 1, "neden": "gecti"}}
                for i in range(12)]
    (Path(og.dir) / "guncellemeler.jsonl").write_text("".join(json.dumps(s) + "\n" for s in satirlar))
    og2 = TO._ogrenici(tmp_path, TO.SahteDefter(), min_islem=10)
    h = og2.sinama_gecmisi()
    assert len(h) == 10 and h[0][1] == 102 and h[-1] == ["2026-12-12T00:00:00+00:00", 111, True, 0.61, 0.6, 12]


# =================================================================================================================== 12: kapi_karnesi
def _paket_yaz(og):
    T.write_package(Path(og.paket_yolu), threshold=0.5)


def _kapi_og(tmp_path, n_kabul, n_ret, r_kabul, r_ret, seed=1):
    og = _og(tmp_path, min_islem=10, esik=0.5)
    og._sn = []
    rng = np.random.default_rng(seed)
    for i in range(n_kabul):
        _ekle(og, i, 1, sanal=False, skor=0.7, r=float(rng.normal(r_kabul, 1.0)), gun=1 + i / 1000)
    for i in range(n_ret):
        _ekle(og, 3_000 + i, 0, sanal=True, skor=0.3, r=float(rng.normal(r_ret, 1.0)), gun=1 + i / 1000)
    _kapat(og)
    return og


def test_kapi_karnesi_ogrenme_asamasinda_veri_yok(tmp_path):
    og = _kapi_og(tmp_path, 50, 50, 0.0, 0.0)
    o = OL.KAYIT["kapi_karnesi"].fn(_yon(og), BAZ)
    assert og.asama() == "ogrenme" and o["durum"] == "veri_yok"


def test_kapi_karnesi_kucuk_kume_bekle_ga_sifiri_iceriyor_ters_degil_acikca_ters_true(tmp_path):
    def olc(alt, nk, nr, rk, rr):
        og = _kapi_og(tmp_path / alt, nk, nr, rk, rr)
        _paket_yaz(og)
        assert og.asama() == "suzme"
        return OL.KAYIT["kapi_karnesi"].fn(_yon(og), BAZ)
    k = olc("a", 29, 200, -0.5, 1.0)
    assert k["fark"]["karar"] == "bekle" and k["ters"] is False                        # kucuk kume 29
    k = olc("b", 200, 200, 0.0, 0.05)
    assert k["ters"] is False and k["fark"]["alt"] < 0                                 # GA sifiri iceriyor
    k = olc("c", 200, 200, -0.2, 0.5)
    assert k["ters"] is True and k["uyari"] is True and k["fark"]["alt"] > 0 and k["yarar"] == "hayir" and k["kaynak"] == "sanal"
    k = olc("d", 200, 200, 0.5, -0.4)
    assert k["ters"] is False and k["yarar"] == "evet" and k["kabul"]["n"] == 200 and k["ret"]["n"] == 200


# =================================================================================================================== 13: tohum_golge
def _tohum_paket(yol, *, kaynak="tarihsel_tohum", adlar=None, sinyal=3.0):
    names = adlar or ADLAR
    st = {"fill": np.zeros(len(names)), "mean": np.zeros(len(names)), "std": np.ones(len(names))}
    coef = np.zeros(len(names))
    coef[ADLAR.index("stop_dist_atr")] = sinyal
    pkg = M.build_package(names, st, coef, 0.0, 0.5, 1.0, train_start="2024-01-01", train_end="2026-11-01", n_train=1000)
    pkg = json.loads(json.dumps(pkg))
    pkg.pop("sha256")
    pkg["online"] = {"surum": 1, "kaynak": kaynak}
    pkg["tohum"] = {"egitim_bas": "2024-01-01T00:00:00+00:00", "egitim_son": "2026-11-01T00:00:00+00:00", "n": 1000, "uyari": OL.TOHUM_UYARI}
    pkg = M._clean(pkg)
    pkg["sha256"] = M.package_hash(pkg)
    Path(yol).parent.mkdir(parents=True, exist_ok=True)
    Path(yol).write_text(json.dumps(pkg))
    return pkg


def _tohum_og(tmp_path, n=400, bilgili=True, ortak=100, seed=4):
    og = _og(tmp_path, min_islem=10)
    og._sn = []
    rng = np.random.default_rng(seed)
    ix = ADLAR.index("stop_dist_atr")
    for i in range(n):
        y = int(rng.random() < 0.5)
        v = (1.5 * y - 0.75 + 0.3 * rng.normal()) if bilgili else float(rng.normal())
        x = np.zeros(K, np.float32)
        x[ix] = v
        p = float(1 / (1 + np.exp(-3.0 * v)))
        _ekle(og, i, y, sanal=False, gun=1 + i / 100, tohum=p, skor=(0.5 if i < ortak else None), x=x)
    _kapat(og)
    og.tohum_yolu = Path(tmp_path) / "ml1_tohum" / "ml1_tohum_package.json"
    return og


def test_tohum_paket_yok_veri_yok_yanlis_kaynak_ve_ozellik_adi_yuklenmez(tmp_path):
    og = _tohum_og(tmp_path)
    o = OL.KAYIT["tohum_golge"].fn(_yon(og), BAZ)
    assert o["durum"] == "veri_yok" and o["neden"] == "paket_yok"
    _tohum_paket(og.tohum_yolu, kaynak="gercek_kagit_islemleri")
    assert OL.KAYIT["tohum_golge"].fn(_yon(og), BAZ)["durum"] == "veri_yok"
    from trader_engine.ml1_gate import Ml1Gate
    g = Ml1Gate({"paket_yolu": str(tmp_path / "x.json")})
    g.tohum_yolu = og.tohum_yolu
    assert g._tohum(NOW) is None                                                       # yanlis kaynak
    _tohum_paket(og.tohum_yolu, adlar=ADLAR[::-1])
    assert g._tohum(NOW) is None                                                       # ozellik adlari farkli
    _tohum_paket(og.tohum_yolu)
    assert g._tohum(NOW) is not None


def test_tohum_golge_bilgili_oner_bilgisiz_kapat_ortak_yalniz_iki_puanli(tmp_path):
    og = _tohum_og(tmp_path / "a", bilgili=True, ortak=100)
    _tohum_paket(og.tohum_yolu)
    o = _blok(_yon(og), "tohum_golge")
    g = o["tohum"]["gercek"]
    assert o["durum"] == "ok" and g["n"] == 400 and g["auc"] > 0.9 and g["se0"] < 0.07 and o["karar"] == "oner" and o["yarar"] == "evet"
    assert o["ortak"]["n"] == 100 and o["ortak"]["auc_tohum"] is not None and o["ortak"]["auc_canli"] is not None             # yalniz iki puani da olan satirlar
    assert o["egitim"]["bas"].startswith("2024-01-01") and o["egitim"]["n"] == 1000 and o["uyari"] == OL.TOHUM_UYARI and o["ilerleme"]["birim"] == "gercek"
    og2 = _tohum_og(tmp_path / "b", n=700, bilgili=False)
    _tohum_paket(og2.tohum_yolu)
    o2 = _blok(_yon(og2), "tohum_golge")
    assert o2["tohum"]["gercek"]["se0"] <= 0.07 and o2["karar"] == "kapat" and o2["yarar"] == "hayir"
    o3 = OL.KAYIT["tohum_golge"].fn(_yon(_tohum_og(tmp_path / "c", n=60, bilgili=False)), BAZ)
    assert o3["durum"] == "veri_yok"


# =================================================================================================================== 14: skor / skor_tohum
def test_eski_satirlar_skorsuz_yuklenir_ve_tampon_uydur_bu_alanlardan_bagimsiz(tmp_path):
    og = _og(tmp_path / "a")
    og._sn = []
    rng = np.random.default_rng(0)
    for i in range(120):
        _ekle(og, i, int(rng.random() < 0.5), gun=1 + i / 10, x=rng.normal(size=K), pair=f"P{i}/USDT")
    d0, X0 = og._tampon()
    r0 = OG.uydur(d0, X0, NOW)
    og2 = _og(tmp_path / "b")
    og2._sn = []
    rng = np.random.default_rng(0)
    for i in range(120):
        _ekle(og2, i, int(rng.random() < 0.5), gun=1 + i / 10, x=rng.normal(size=K), pair=f"P{i}/USDT", skor=0.1 + i / 1000, tohum=0.9, kesif=bool(i % 7 == 0))
    d1, X1 = og2._tampon()
    r1 = OG.uydur(d1, X1, NOW)
    assert list(d0.columns) == list(d1.columns) and d0.equals(d1) and np.array_equal(X0, X1)
    assert r0["coef"].tobytes() == r1["coef"].tobytes() and r0["b"] == r1["b"] and r0["n_etkin"] == r1["n_etkin"]
    e0, e1 = og.etiketli(), og2.etiketli()
    assert e0["skor"].isna().all() and e0["skor_tohum"].isna().all() and not e0["kesif"].any()
    assert e1["skor"].notna().all() and (e1["skor_tohum"] == 0.9).all() and e1["kesif"].sum() == 18


def test_eski_sonuc_satiri_yuklenir_skor_none(tmp_path):
    og = _og(tmp_path)
    ts = (pd.Timestamp(NOW) - pd.Timedelta(days=2))
    satir = {"trade_id": 1, "decision_id": 1, "k": "BTC/USDT|T1@1h|long|x", "decision_ts": ts.isoformat(), "exit_ts": (ts + pd.Timedelta(hours=1)).isoformat(), "y": 1, "r_net": 0.5,
             "exit_reason": "stop", "tf": "1h", "pair": "BTC/USDT", "side": "long", "arm_id": "T1@1h", "x": [0.0] * K, "oz": 2, "baglam": None}
    ay = ts.strftime("%Y-%m")
    (Path(og.dir)).mkdir(parents=True, exist_ok=True)
    (Path(og.dir) / f"sonuclar-{ay}.jsonl").write_text(json.dumps(satir) + "\n")
    og2 = TO._ogrenici(tmp_path, TO.SahteDefter(), min_islem=10)
    assert len(og2._sn) == 1 and og2._sn[0][12] is None and og2._sn[0][13] is None and og2._sn[0][14] is False
