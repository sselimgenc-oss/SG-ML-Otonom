"""Pano ML1 sekmesi, tek TOPLAM K/Z, arms_off.json'a bagimsizlik, yasak soz taramasi (ML1 donemi sadelesmesi)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from ml1_gorunum_destek import ml1_defter
from panel_support import NOW, ROOT, Env
from trader_core import panel_pano as PP
from trader_panel import server as SRV
from trader_panel import snapshot as SNAP
from trader_panel.data import PanelData, load_config

STATIC = ROOT / "src/trader_panel/static"


@pytest.fixture()
def ml1_env(tmp_path):
    """Env (bos) + ML1 defteri + canli durum + ayar dosyalari (ml1.aktif, max_positions)."""
    e = Env(tmp_path, learner=False)
    ml1_defter(str(tmp_path / "var/learner/ledger.sqlite"))
    (tmp_path / "config/engine.paper.json").write_text(json.dumps({"ml1": {"aktif": True}, "max_positions": 36}))
    e.write_status("learner", 5, equity=1010.0, day_start_equity=1000.0, unrealized_pnl_usd=3.0,
                   open_positions=[{"trade_id": 5, "pair": "ADA/USDT", "side": "long", "qty": 0.3, "entry_price": 2001.0, "stop": 1960.0,
                                    "mark": 2011.0, "unrealized_pnl_usd": 3.0, "unrealized_pct": 0.5}])
    yield e
    e.close()


def _pano(e):
    return PanelData(load_config(e.cfg_path), clock=lambda: NOW).pano("learner")


def test_pano_govdesinde_ml1_ve_ogrenme_yok(ml1_env):
    p = _pano(ml1_env)
    assert p["ok"] and "ogrenme" not in p
    m = p["ml1"]
    assert m["durum"] == {"metin": "Açık: adayları ML1 seçiyor", "renk": "yesil"} and m["esik"] == 0.6
    assert [r["kod"] for r in m["zd"]] == ["1h", "4h", "1d"] and "sinav" not in m and "zd_ozet" not in m
    assert m["durum_satiri"].startswith("ML1 ") and m["tf_satiri"].startswith("Zaman dilimine göre kapanan işlem sayısı: 1 saat ")
    assert {"eleme", "ogr", "gruplar", "toplam", "eski"} <= set(m)
    assert m["eleme"]["bugun"]["puanlanan"] == 9 and m["gruplar"]["tumu"][-1]["grup"] == "Kaldırılan kollar (eski)"


def test_ml1_kapaliysa_gri_rozet(tmp_path):
    e = Env(tmp_path, learner=False)
    try:
        ml1_defter(str(tmp_path / "var/learner/ledger.sqlite"))
        e.write_status("learner", 5)
        p = _pano(e)                                          # engine.paper.json yok -> ml1.aktif yok
    finally:
        e.close()
    assert p["ml1"]["durum"]["renk"] == "gri" and p["ml1"]["durum"]["metin"].startswith("Kapalı")


def test_arms_off_dosyasi_olsa_da_olmasa_da_cikti_ayni(ml1_env):
    onceki = json.dumps(_pano(ml1_env), sort_keys=True)
    (ml1_env.root / "var/learner/arms_off.json").write_text(
        json.dumps({"arms": {"T1@4h": {"state": "closed"}, "R1@1h": {"state": "closed"}}}), encoding="utf-8")
    assert json.dumps(_pano(ml1_env), sort_keys=True) == onceki


def test_toplam_kz_tek_kaynak_canli(ml1_env):
    p = _pano(ml1_env)
    t = p["kz"]["toplam"]
    assert t["kaynak"] == "kasa" and p["serit"]["toplam"] == t["toplam"] == pytest.approx(1010.0 - 1000.0)
    assert t["kapanan"] + t["acik"] + t["fark"] == pytest.approx(t["toplam"], abs=1e-9)
    # V-01: tek "acik K/Z" rakami: serit = Acik sekmesi = K/Z karti; komisyon ayri satir, satirlar toplama esit
    assert t["acik_brut"] == pytest.approx(3.0)
    assert t["acik_komisyon"] <= 0 and t["acik"] == pytest.approx(t["acik_brut"] + t["acik_komisyon"])
    assert p["serit"]["acik_kz"] == p["acik"]["kz"] == t["acik"] == pytest.approx(3.0 + t["acik_komisyon"])      # TEK net acik K/Z her yerde (serit = AÇIK = K/Z)
    assert p["serit"]["kasa_acik"] == p["serit"]["acik_kz"] and p["serit"]["kasa_gerceklesen"] + p["serit"]["kasa_acik"] == pytest.approx(p["serit"]["kasa"])
    assert p["serit"]["kasa_alt"].startswith("gerçekleşen ") and " · açık " in p["serit"]["kasa_alt"]
    assert t["kapanan"] + t["acik_brut"] + t["acik_komisyon"] + t["fark"] == pytest.approx(t["toplam"], abs=1e-9)
    assert p["serit"]["toplam_kaynak"] == "kasa" and "tumu" not in p["kz"]["donemler"]


def test_bugun_yuzdesi_serit_ve_kz_ayni(ml1_env):
    """V-02: serit ve K/Z sekmesi bugunun yuzdesini ayni tabandan (gun basi kasa) hesaplar; gun basi yoksa baslangic sermayesi."""
    ml1_env.write_status("learner", 5, equity=1010.0, day_start_equity=950.0, unrealized_pnl_usd=3.0, open_positions=[])
    p = _pano(ml1_env)
    pnl = p["serit"]["bugun"]
    assert pnl != 0 and p["serit"]["bugun_yuzde"] == p["kz"]["donemler"]["bugun"]["yuzde"] == pytest.approx(pnl / 950.0 * 100.0)
    assert p["kz"]["donemler"]["7g"]["yuzde"] == pytest.approx(p["kz"]["donemler"]["7g"]["kz"] / 1000.0 * 100.0)      # 7g/30g: baslangic sermayesi
    ml1_env.write_status("learner", 5, equity=1010.0, day_start_equity=None, unrealized_pnl_usd=3.0, open_positions=[])
    q = _pano(ml1_env)
    assert q["serit"]["bugun_yuzde"] == q["kz"]["donemler"]["bugun"]["yuzde"] == pytest.approx(q["serit"]["bugun"] / 1000.0 * 100.0)
    assert PP.bugun_yuzde(10.0, 900.0, 1000.0) == pytest.approx(10 / 900 * 100) and PP.bugun_yuzde(10.0, 0, 1000.0) == pytest.approx(1.0)
    assert PP.bugun_yuzde(10.0, None, None) is None


def test_ogrenme_asamasinda_bugunku_aday_sayisi_payload_ve_ozet_kartinda(tmp_path):
    """V-03: ML1 ozet karti 'puanlanacak aday yok' yerine bugunku aday/islem sayisini okur (ml1.ogrenme.bugun)."""
    from ml1_gorunum_destek import ogrenme_defteri
    e = Env(tmp_path, learner=False)
    try:
        ogrenme_defteri(str(tmp_path / "var/learner/ledger.sqlite"))
        (tmp_path / "config/engine.paper.json").write_text(json.dumps({"ml1": {"aktif": True}}))
        e.write_status("learner", 5)
        m = _pano(e)["ml1"]
    finally:
        e.close()
    assert m["eleme"]["bugun"]["puanlanan"] == 0 and m["ogrenme"]["bugun"] == {"aday": 4, "islem": 3}
    js = (STATIC / "panel.js").read_text(encoding="utf-8")
    ozet = js.split("function ml1OzetKart")[1].split("function ml1Aciklama")[0]
    assert "m.ogrenme.bugun" in ozet and "puanlama henüz başlamadı" in ozet and "bugün aday çıkmadı" in ozet and "m.tf_satiri" not in ozet and "m.durum_satiri" not in ozet


def test_toplam_kz_durum_bayatsa_kapanan_toplami(ml1_env):
    ml1_env.write_status("learner", 3600, equity=1010.0, unrealized_pnl_usd=3.0)
    p = _pano(ml1_env)
    assert p["seviye"] == "kirmizi" and p["kz"]["toplam"]["kaynak"] == "kasa" and p["serit"]["kasa"] == 1010.0      # eski durumda da son bilinen deger (yas etiketiyle) kalir
    (ml1_env.root / "var/learner/status.json").unlink()                                                             # durum dosyasi hic yoksa kapanan toplamina dus
    p = _pano(ml1_env)
    t = p["kz"]["toplam"]
    assert t["kaynak"] == "kapanan" and t["toplam"] == t["kapanan"] == p["serit"]["toplam"] and t["acik"] is None and t["fark"] is None


def test_risk_limitleri_bes_satir_adet_ayardan(ml1_env):
    p = _pano(ml1_env)
    lim = p["teknik"]["limitler"]
    assert [r["ad"] for r in lim] == ["Toplam açık risk", "Long açık risk", "Short açık risk", "Açık pozisyon sayısı"]       # 'Günlük zarar' ŞERİT'teki Risk durumuyla ayni sayi: tekrar yok
    assert lim[-1]["birim"] == "adet" and lim[-1]["limit"] == 36 and lim[-1]["kullanilan"] == 1 and all(r["birim"] == "$" for r in lim[:3])
    (ml1_env.root / "config/engine.paper.json").write_text(json.dumps({"ml1": {"aktif": True}, "max_positions": 12}))
    assert _pano(ml1_env)["teknik"]["limitler"][-1]["limit"] == 12        # sabit sayi yok: ayardan
    (ml1_env.root / "config/engine.paper.json").write_text(json.dumps({"ml1": {"aktif": True}}))
    assert len(_pano(ml1_env)["teknik"]["limitler"]) == 3                  # okunamazsa satir eklenmez


def test_kirmizi_ml1_isiga_nedeni_ekler(ml1_env):
    from datetime import timedelta
    from ml1_gorunum_destek import BUGUN, kayit
    from trader_core import ledger as L
    led = L.open_ledger(str(ml1_env.root / "var/learner/ledger.sqlite"), "learner", clock=lambda: NOW)
    kayit(led, 0, bar=BUGUN + timedelta(hours=9), tf="4h", setup="T1", pair="TRX/USDT", skor=None, final="skipped",
          skip="ml_no_model", veto="gate:ml1_paket_yok")
    led.close()
    p = _pano(ml1_env)
    assert p["ml1"]["durum"]["renk"] == "kirmizi" and "ML1 modeli yüklenemedi" in p["isik"]["metin"] and p["isik"]["renk"] == "kirmizi"


def test_ogrenme_uc_noktasi_yok(ml1_env):
    api = SRV.build_api(PanelData(load_config(ml1_env.cfg_path), clock=lambda: NOW))
    assert "/api/learning" not in api and "/api/pano" in api
    assert not any("learning" in p for p in SNAP._paths())
    assert not hasattr(PanelData, "learning")


def test_pano_dosyalarinda_yasak_sozcuk_yok():
    yasak = ("Ders", "ders", "arms_off", "Karantina", "karantina", "Kademeli küçültme", "M1", "DL1", "HB1", "ogrenme")
    for p in (STATIC / "panel.js", STATIC / "index.html", STATIC / "panel.css", ROOT / "src/trader_core/panel_pano.py"):
        t = p.read_text(encoding="utf-8")
        if p.name == "panel.js":
            t = t.replace("m.ogrenme", "m.OGR")          # V-03: ML1 ozet karti `ogrenme.bugun` (aday/islem) okur; baska kullanim yasak
        for w in yasak:
            assert w not in t, (p.name, w)


def test_arayuz_sekmeler_ml1_ve_eski_kartlar_yok():
    js = (STATIC / "panel.js").read_text(encoding="utf-8")
    assert "['ml1', 'ML1']" in js and "'ÖĞRENME'" not in js and "Ders kapattı" not in js and "Açık kol" not in js
    ozet = js.split("function tabOzet")[1].split("function isikKart")[0]
    assert "ml1OzetKart" in ozet and "ogrenmeOzetKart" not in js
    for s in ("Aday eleme", "Fikir grubuna göre", "ML1 işlemleri", "Tüm işlemler", "Toplam K/Z nasıl oluşuyor?",
              "Kapanan K/Z", "Bugün (kapanan)"):
        assert s in js, s
    assert "Kaynağa göre K/Z" not in js and "Model ayrıntısı" not in js
    for s in ("sınavı geçti", "Sınav sonucu", "Sınavı geçen", "kanitli", "kanitsiz", "zd_ozet", "15 dakika", "15dk"):
        assert s not in js, s
    assert "m.durum_satiri" in js and "m.tf_satiri" not in js and "m.ogrenme.bugun" in js      # M-02: sayilar yalniz tabloda; V-03: bugun aday sayisi
    assert "sek-ml1" in (STATIC / "index.html").read_text(encoding="utf-8")


def test_kapanan_satirinda_dogru_etiket_ve_ml1_alanlari(ml1_env):
    d = PanelData(load_config(ml1_env.cfg_path), clock=lambda: NOW)
    rows = {r["id"]: r for r in d.kapanan("learner", "tumu")["rows"]}
    assert rows[9]["neden"] == "Kol kaldırıldı" and "kaldırıldı" in rows[9]["neden_aciklama"]      # M1 + force_exit
    assert rows[1]["neden"] == "Kâr al" and rows[1]["ml1_puan"] == pytest.approx(0.70) and rows[1]["zd"] == "4 saat"
    assert rows[2]["neden"] == "Stop" and rows[7]["ml1_puan"] is None
    assert not any(r["neden"] == "Elle" for r in rows.values())


def test_pano_ogrenici_durum_dosyasini_okur(ml1_env, tmp_path):
    """Hata 28.11: pano ogrenicinin durum.json'unu hic okumuyordu (sanal notu, hiz, esik hep bos). Artik defterin yanindaki ml1_ogren/durum.json okunur."""
    assert _pano(ml1_env)["ml1"]["sanal_notu"] is None
    d = tmp_path / "var/learner/ml1_ogren"
    d.mkdir(parents=True)
    (d / "durum.json").write_text(json.dumps({"asama": "ogrenme", "kapali_islem": 40, "gercek": 15, "sanal": 25, "min_islem": 200, "esik": 0.5,
                                              "kapali_islem_tf": {"1h": 30, "4h": 8, "1d": 2}, "gunluk_hiz": 4.0, "tahmini_varis": "2026-12-28"}))
    m = _pano(ml1_env)["ml1"]
    assert m["sanal_notu"] is None and m["ogr"]["kaynak"] == "durum"          # sayilar durum satirinda (tekrar yok)
    assert m["durum_satiri"] == "ML1 öğrenme aşamasında, henüz puan vermiyor: gerçek işlem 15, simülasyon işlemi 25 (sonucu bilinen 40/200); doğruluk testi henüz yapılmadı"
    assert "henüz ölçülemedi" not in m["hiz_satiri"]


def test_pano_bozuk_durum_dosyasi_defterden_devam(ml1_env, tmp_path):
    d = tmp_path / "var/learner/ml1_ogren"
    d.mkdir(parents=True)
    (d / "durum.json").write_text("{bozuk")
    m = _pano(ml1_env)["ml1"]
    assert m["ogr"]["kaynak"] == "defter" and m["sanal_notu"] is None


def test_gruplar_anahtari_listeler_ayniysa_gizlenir():
    js = (STATIC / "panel.js").read_text(encoding="utf-8")
    g = js[js.index("function ml1Gruplar"):js.index("function ml1Sekme")]
    assert "var ayni = la.length === lb.length" in g and "if (!ayni)" in g
    assert "g.grup === lb[i].grup && g.n === lb[i].n && g.net_r === lb[i].net_r" in g
    assert g.index("if (!ayni)") < g.index("'ML1 işlemleri'") < g.index("add(k, bar)")


def test_pano_kalibrasyon_satiri_durum_dosyasindan_ve_js_satiri(ml1_env, tmp_path):
    assert _pano(ml1_env)["ml1"]["kalibrasyon_satiri"] is None
    d = tmp_path / "var/learner/ml1_ogren"
    d.mkdir(parents=True)
    (d / "durum.json").write_text(json.dumps({"asama": "suzme", "kapali_islem": 250, "min_islem": 200, "kalibrasyon": {"n": 37, "min_islem": 100, "ece": None, "ece_maks": 0.1, "gecti": False}}))
    assert _pano(ml1_env)["ml1"]["kalibrasyon_satiri"] == "Risk ayarı: her işlemde kasanın %1'i (puana göre ayarlama kapalı); açmak için 37/100 ML1 işlemi gerekiyor"
    js = (STATIC / "panel.js").read_text(encoding="utf-8")
    assert js.index("m.kalibrasyon_satiri") < js.index("m.sanal_notu")
