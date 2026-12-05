"""P2c B: GOLGE sekmesi (`panel_pano.golge_view`): olcum ozetinden sade kartlar; gercek kagit gorunumlerine KARISMAZ."""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "ml1"))
pytest.importorskip("pyarrow")

from ml1_gorunum_destek import BUGUN, H, kayit, ml1_defter  # noqa: E402
from olcum_destek import D0, sahte_ogren  # noqa: E402
from panel_support import NOW, Env  # noqa: E402
from trader_core import ledger as L  # noqa: E402
from trader_core import panel_pano as PP  # noqa: E402
from trader_engine import olcumler as OL  # noqa: E402
from trader_panel.data import PanelData, load_config  # noqa: E402

STATIC = ROOT / "src" / "trader_panel" / "static"
DOC = ROOT / "docs" / "arayuz" / "inceleme-200.md"


def _ozet(tmp_path, ogren=None):
    y = OL.OlcumYonetici(tmp_path / "olcum", now_fn=lambda: NOW, ml1_cfg={"ogrenme": {}}, ogren=ogren or sahte_ogren())
    assert y.baslat(NOW)
    y.adim(NOW)
    return json.loads((tmp_path / "olcum" / "ozet.json").read_text())


def _blok(durum="ok", **kw):
    b = {"durum": durum, "baslik": "Deneme", "aciklama": "Bir şey ölçer.", "karar_noktasi": "bir gün", "karar_kurali": "Kural.", "yarar_kurali": "Evet = x; hayır = y; aksi halde henüz bilinmiyor.",
         "karar": "bekle", "yarar": "bilinmiyor", "ilerleme": None}
    b.update(kw)
    return b


def _ozet_sade(**bloklar):
    return {"sema": 1, "guncellendi": NOW.isoformat(), "olcumler": bloklar, "sira": list(bloklar), "cevrimdisi": []}


def test_20_golge_view_19_satir_biten_kart_gizli_ve_ust_bilgi(tmp_path):
    oz = _ozet(tmp_path)
    v = PP.golge_view(oz, None, NOW)
    assert len(v["satirlar"]) == 19 and [r["kimlik"] for r in v["satirlar"]] == list(OL.KAYIT)          # biten (cevrimdisi) kart gosterilmez
    assert v["bayat"] is False and re.fullmatch(r"19 gölge iş: \d+ çalışıyor, \d+ veri bekliyor, \d+ hata · 1 iş bitti", v["ozet_satiri"])
    assert all(not r["tamam"] for r in v["satirlar"]) and all("beklemede" in r for r in v["satirlar"])
    assert all(r["beklemede"] == (r["durum"] == "veri bekliyor" and r["ilerleme"] is None) for r in v["satirlar"])      # 'veri bekliyor' olanlar tek listede toplanir
    assert PP.golge_view(oz, None, NOW + timedelta(hours=3))["bayat"] is True


def test_20_durum_yarar_yuzde_ve_kalan_gun():
    oz = _ozet_sade(a=_blok("ok", yarar="evet", ilerleme={"n": 11, "hedef": 200, "birim": "etiketli"}), b=_blok("veri_yok", yarar="hayir"), c=_blok("hata"),
                    d=_blok("ok", ilerleme={"n": 11, "hedef": 200, "birim": "gercek"}), e=_blok("ok", ilerleme={"n": 250, "hedef": 200, "birim": "etiketli"}),
                    f=_blok("ok", ilerleme={"n": 1, "hedef": 100000, "birim": "etiketli"}), g=_blok("ok", ilerleme={"n": 5, "hedef": 30, "birim": "ml1"}))
    v = {r["kimlik"]: r for r in PP.golge_view(oz, {"gunluk_hiz": 4.5, "gunluk_hiz_gercek": 1.0}, NOW)["satirlar"]}
    assert (v["a"]["durum"], v["a"]["durum_renk"], v["a"]["yarar"]) == ("çalışıyor", "iyi", "evet")
    assert (v["b"]["durum"], v["b"]["durum_renk"], v["b"]["yarar"]) == ("veri bekliyor", "uyar", "hayır")
    assert (v["c"]["durum"], v["c"]["durum_renk"], v["c"]["yarar"]) == ("hata", "kotu", "henüz bilinmiyor")
    assert v["a"]["ilerleme"] == {"n": 11, "hedef": 200, "yuzde": 5} and v["a"]["kalan_gun"] == 42 and v["a"]["karar_tarihi"] == PP.tsi_gun(NOW + timedelta(days=42))
    assert v["d"]["kalan_gun"] == 189                                                       # gercek birimi: gunluk_hiz_gercek
    assert v["e"]["kalan_gun"] == 0 and v["e"]["karar_tarihi"] == "şimdi bakılır" and v["e"]["ilerleme"]["yuzde"] == 100
    assert v["f"]["kalan_gun"] > 365 and v["f"]["karar_tarihi"] == "1 yıldan uzun"
    assert v["g"]["kalan_gun"] is None and v["g"]["karar_tarihi"] is None                   # ml1 birimi: tarih yok
    v2 = {r["kimlik"]: r for r in PP.golge_view(oz, None, NOW)["satirlar"]}
    assert v2["a"]["kalan_gun"] is None and v2["a"]["karar_tarihi"] is None                  # hiz yok


def test_20_ozet_yok_ve_eski_blok_firlatmaz():
    v = PP.golge_view(None, None, NOW)
    assert v["satirlar"] == [] and v["bayat"] is True
    eski = {"sema": 1, "guncellendi": NOW.isoformat(), "olcumler": {"eski_olcum": {"durum": "ok", "soru": "x", "bakis": "200"}}}
    v = PP.golge_view(eski, None, NOW)
    assert v["satirlar"][0]["baslik"] == "eski_olcum" and v["satirlar"][0]["karar_kurali"] == "" and v["satirlar"][0]["yarar"] == "henüz bilinmiyor"
    assert PP.golge_view({"olcumler": "bozuk"}, None, NOW)["satirlar"] == []


def test_gosterim_satirlari_aynen_tasinir():
    g = [["Keşif işlemi", "12 kapalı, 1 açık"], ["Keşfin toplam bedeli", "−2,5 R"]]
    v = PP.golge_view(_ozet_sade(kesif=_blok("ok", gosterim=g)), None, NOW)
    assert v["satirlar"][0]["gosterim"] == g
    assert PP.golge_view(_ozet_sade(a=_blok("ok")), None, NOW)["satirlar"][0]["gosterim"] == []


def _belge_hucreleri():
    out = {}
    for ln in DOC.read_text(encoding="utf-8").splitlines():
        if not ln.startswith("|") or set(ln.replace("|", "").strip()) <= {"-", " "}:
            continue
        h = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", ln.strip().strip("|"))]
        m = re.findall(r"`([a-z0-9_]+)`", h[1])
        if m:
            out[m[0]] = h[4]
    return out


def test_21_uclu_esitlik_sekme_kayit_belge(tmp_path):
    v = {r["kimlik"]: r for r in PP.golge_view(_ozet(tmp_path), None, NOW)["satirlar"]}
    belge = _belge_hucreleri()
    for ad, o in OL.KAYIT.items():
        assert v[ad]["karar_kurali"] == o.karar_kurali == belge[ad], ad
        assert v[ad]["yarar_kurali"] == o.yarar_kurali and v[ad]["baslik"] == o.baslik and v[ad]["aciklama"] == o.aciklama and v[ad]["karar_noktasi"] == o.karar_noktasi
    assert belge["cevrimdisi"] == OL.CEVRIMDISI[0]["karar_kurali"]
    kod = (ROOT / "src/trader_core/panel_pano.py").read_text(encoding="utf-8")
    assert "import trader_engine" not in kod and "from trader_engine" not in kod and "from .. import" not in kod


def _pano(env):
    return PanelData(load_config(env.cfg_path), clock=lambda: NOW).pano("learner")


def test_22_karismama_pano_diger_anahtarlar_ozet_var_yok_ayni(tmp_path):
    e = Env(tmp_path, learner=False)
    try:
        ml1_defter(str(tmp_path / "var/learner/ledger.sqlite"))
        (tmp_path / "config/engine.paper.json").write_text(json.dumps({"ml1": {"aktif": True}, "max_positions": 36}))
        e.write_status("learner", 5, equity=1010.0, day_start_equity=1000.0)
        yok = _pano(e)
        assert yok["golge"]["satirlar"] == [] and yok["golge"]["bayat"] is True
        (tmp_path / "var/learner/olcum").mkdir(parents=True)
        oz = _ozet(tmp_path / "x")
        (tmp_path / "var/learner/olcum/ozet.json").write_text(json.dumps(oz))
        var = _pano(e)
        assert len(var["golge"]["satirlar"]) == 19
        a = {k: v for k, v in yok.items() if k != "golge"}
        b = {k: v for k, v in var.items() if k != "golge"}
        assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True) and a["isik"] == b["isik"]
        (tmp_path / "var/learner/olcum/ozet.json").write_text("{bozuk")
        assert _pano(e)["golge"]["satirlar"] == []                                           # okunamazsa sekme bos; pano calisir
    finally:
        e.close()


def test_23_statik_sekme_son_html_bolumu_tabloya_yok_yasak_metin_yok():
    js = (STATIC / "panel.js").read_text(encoding="utf-8")
    assert re.search(r"var TABS = \[.*\['teknik', 'TEKNİK'\], \['golge', 'GÖLGE'\]\];", js) and "tabGolge" in js
    assert 'id="sek-golge"' in (STATIC / "index.html").read_text(encoding="utf-8") and (STATIC / "index.html").read_text(encoding="utf-8").index("sek-teknik") < \
        (STATIC / "index.html").read_text(encoding="utf-8").index("sek-golge")
    g = js.split("function tabGolge")[1].split("function ciz")[0] + js.split("function golgeKart")[1].split("function tabGolge")[0]
    assert "<table" not in g and "tablo(" not in g
    assert "Buradaki hiçbir şey işlem kararını etkilemez; yalnız ölçer." in js and "hedef veriye göre güncellenir" in js and "İşe yarıyor mu?" in js
    css = (STATIC / "panel.css").read_text(encoding="utf-8")
    assert "overflow-wrap:anywhere" in css and "font-size:11px" in css
    import test_panel_pano as TP
    TP.test_panel_js_free_of_forbidden_text()
    TP.test_panel_js_new_structure()


def test_snapshot_pano_golgeyi_gomer(tmp_path):
    from trader_panel import snapshot as SNAP
    e = Env(tmp_path, learner=False)
    try:
        ml1_defter(str(tmp_path / "var/learner/ledger.sqlite"))
        e.write_status("learner", 5)
        (tmp_path / "var/learner/olcum").mkdir(parents=True)
        (tmp_path / "var/learner/olcum/ozet.json").write_text(json.dumps(_ozet(tmp_path / "x")))
        html = SNAP.render(PanelData(load_config(e.cfg_path), clock=lambda: NOW))
        assert "\\u00f6" in html or "gölge iş" in html or "g\\u00f6lge" in html or "Gölge" in html
        assert "kesif" in html and "ozet_satiri" in html
    finally:
        e.close()


# ------------------------------------------------------------------------------------------------ 39: kesif alani
def test_39_kesif_islemi_ayrintisinda_kesif_alani_digerlerinde_yok(tmp_path):
    from trader_core import ledger as L2
    e = Env(tmp_path, learner=False)
    try:
        led = L2.open_ledger(str(tmp_path / "var/learner/ledger.sqlite"), "learner", clock=lambda: NOW)
        from panel_support import PARAMS
        led.init_params(PARAMS, reason="x")
        kayit(led, 1, bar=BUGUN, tf="4h", setup="T1", pair="BTC/USDT", skor=0.40, esik=0.6, grup="PULLBACK_1LEG", cikis=(False, "stop"), kesif=True)
        kayit(led, 2, bar=BUGUN + H, tf="4h", setup="T1", pair="ETH/USDT", skor=0.70, esik=0.6, grup="PULLBACK_1LEG", cikis=(True, "target"))
        kayit(led, 3, bar=BUGUN + 2 * H, tf="1h", setup="R1", pair="ADA/USDT", skor=0.35, esik=0.6, grup="RANGE_EDGE", kesif=True)           # acik keşif
        kayit(led, 4, bar=BUGUN + 3 * H, tf="1h", setup="R1", pair="SOL/USDT", skor=0.66, esik=0.6, grup="RANGE_EDGE")                       # acik, keşif degil
        led.close()
        e.write_status("learner", 5)
        (tmp_path / "config/engine.paper.json").write_text(json.dumps({"ml1": {"aktif": True}, "max_positions": 36}))
        p = _pano(e)
        kap = PanelData(load_config(e.cfg_path), clock=lambda: NOW).kapanan("learner", "tumu")
        rows = {r["id"]: r for r in kap["rows"]}
        assert rows[1]["kesif"] is True and rows[2]["kesif"] is False
        assert p["ok"]
        # ML1'in aldigi islem sayilarina keşif KATILMAZ (ML1 reddetti)
        assert p["ml1"]["toplam"]["n"] == 1 and sum(z["n"] for z in p["ml1"]["zd"]) == 1
        assert p["ml1"]["eleme"]["bugun"]["islem"] == 2                                  # trade 2 ve 4; keşif (1, 3) sayilmaz
        assert all(g["n"] <= 1 for g in p["ml1"]["gruplar"]["ml1"]) and sum(g["n"] for g in p["ml1"]["gruplar"]["tumu"]) == 2
        # gercek kagit gorunumlerine keşif gercek islem olarak girer (K/Z sekmesi)
        assert kap["n"] == 2
        acik = {r["id"]: r for r in p["acik"]["rows"]}
        assert acik[3]["kesif"] is True and acik[4]["kesif"] is False
    finally:
        e.close()
    js = (STATIC / "panel.js").read_text(encoding="utf-8")
    assert js.count("['Keşif', r.kesif ? 'evet' : '']") == 2                          # AÇIK + KAPANAN ayrintisi


def test_bes_grup_karti_ozet_ve_ozet_jsonda_grup(tmp_path):
    assert PP.GOLGE_GRUP_SIRA == OL.GRUPLAR
    oz = _ozet(tmp_path)
    assert all(b["grup"] in OL.GRUPLAR for b in oz["olcumler"].values()) and oz["cevrimdisi"][0]["grup"] == "Kural soruları"
    v = PP.golge_view(oz, None, NOW)
    assert [g["ad"] for g in v["gruplar"]] == list(OL.GRUPLAR) and sum(g["sayi"] for g in v["gruplar"]) == 19
    assert "cevrimdisi" not in [k for g in v["gruplar"] for k in g["kimlikler"]]                      # biten is: kart ve grup satiri yok (ozet satirinda sayilir)
    for g in v["gruplar"]:
        assert g["calisan"] + g["bekleyen"] + g["hata"] + g["biten"] == g["sayi"]


def test_grup_en_yakin_karar_ve_eski_ozet_digerde():
    il = {"n": 10, "hedef": 100, "birim": "etiketli"}
    oz = _ozet_sade(a=_blok(grup="G1", baslik="A", ilerleme=il), b=_blok(grup="G1", baslik="B", ilerleme={**il, "n": 50}), c=_blok())
    v = PP.golge_view(oz, {"gunluk_hiz": 5.0}, NOW)
    g1 = v["gruplar"][0]
    assert g1["ad"] == "G1" and g1["en_yakin"]["ad"] == "B" and g1["calisan"] == 2
    assert v["gruplar"][1]["ad"] == "Diğer" and v["gruplar"][1]["en_yakin"] is None


def test_panel_js_grup_kartlari_kapali_ve_depo_try_catch():
    js = (STATIC / "panel.js").read_text(encoding="utf-8")
    assert "panel_golge_grup" in js and "g.gruplar" in js and "var ac = !!acik[gr.ad]" in js
    assert re.search(r"try \{ var x = JSON\.parse\(localStorage\.getItem\('panel_golge_grup'", js) and "localStorage.setItem('panel_golge_grup'" in js
