"""Pano + Telegram 2. tur duzeltmeleri (gosterim/mesaj): ortak tanimlar (fiyat, kasa, zirveden dusus, bayatlik), pano <-> Telegram esitligi,
AÇIK/KAPANAN/K-Z/ML1/GÖLGE/TEKNİK ayrintilari, kasa sifirlama bildirimi, "Bot durdu" tek anahtar, saglik metinleri, surum damgasi."""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from panel_support import NOW, ROOT, Env, STD_LEARNER, mkledger, status_doc, z
from test_telegram_sade import Clk, Fake, rig  # noqa: F401  (rig: fixture)
from trader_core import health as H
from trader_core import panel_pano as PP
from trader_core import telegram as T
from trader_core import tg_sade as TS
from trader_panel import snapshot as SN
from trader_panel.data import PanelData, load_config

UTC = timezone.utc
STATIC = ROOT / "src/trader_panel/static"
JS = (STATIC / "panel.js").read_text(encoding="utf-8")


# ----------------------------------------------------------------------------- yardimcilar
def _node(code: str) -> str:
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _js_fn(name: str) -> str:
    m = re.search(rf"  function {name}\(.*?\n  \}}\n|  function {name}\([^\n]*\}}\n", JS, re.S)
    assert m, name
    return m.group(0)


def _pano(env, clock=None):
    return PanelData(load_config(env.cfg_path), clock=clock or (lambda: NOW)).pano("learner")


@pytest.fixture()
def env(tmp_path):
    e = Env(tmp_path)
    yield e
    e.close()


# ----------------------------------------------------------------------------- 1. tek fiyat bicimi (pano px() = Telegram fiyat())
DEGERLER = [0.0035081, 0.003869, 9.051, 9.316, 6.566, 6.712, 2.9033, 3.3194, 8.87, 2001.0, 0.5, 0.1234, 12.3456, 1234567.891, 99.999, 0.001,
            1000.0, 999.99, 100.0, 1.0, 0.00001234, 0.07, 45.678, 0.0, -0.0035081, -9.051, -2050.98, 15.5, 123.456]


@pytest.mark.skipif(shutil.which("node") is None, reason="node yok")
def test_px_ve_telegram_fiyat_ayni_metni_uretir():
    fns = "".join(_js_fn(n) for n in ("trn", "num", "px"))
    out = _node(fns + f"console.log(JSON.stringify({json.dumps(DEGERLER)}.map(px)));")
    js = json.loads(out)
    for v, j in zip(DEGERLER, js):
        assert TS.fiyat(v).replace("-", "−") == j, (v, TS.fiyat(v), j)
    assert _node(fns + "console.log(px(null) + px('x'));") == "——"


def test_fiyat_en_az_dort_anlamli_hane_ve_pepe_ayirt_edilir():
    assert TS.fiyat(0.0035081) == "0,003508" and TS.fiyat(0.003869) == "0,003869"            # giris ve stop artik ayni gorunmez
    assert TS.fiyat(9.051) == "9,051" and TS.fiyat(9.316) == "9,316" and TS.fiyat(6.566) == "6,566" and TS.fiyat(2.9033) == "2,903"
    assert TS.fiyat(2001) == "2.001,00" and TS.fiyat(8.87) == "8,87" and TS.fiyat(None) == "?" and TS.fiyat(float("nan")) == "?"
    for v in (0.0035081, 0.012345, 0.7531, 3.4567, 48.123, 912.34):                                   # her fiyat en az 4 anlamli hane gosterir
        rakam = re.sub(r"[^0-9]", "", TS.fiyat(v)).lstrip("0")
        assert len(rakam) >= 4, (v, TS.fiyat(v))


# ----------------------------------------------------------------------------- 2. kasa tanimi + pano <-> Telegram esitligi
STATUS = {"mode": "paper", "equity": 2050.98, "wallet": 1993.72, "unrealized_pnl_usd": 57.29, "day_start_equity": 2055.71, "equity_hwm": 2076.55,
          "open_positions": [{"trade_id": 6, "pair": "ETH/USDT", "side": "long", "qty": 0.3, "entry_price": 0.0035081, "stop": 0.003869, "mark": 0.0036,
                              "fee_paid_entry": 2.738, "unrealized_pnl_usd": 57.29}]}


def test_kasa_ayrisimi_tek_tanim():
    k = TS.kasa_ayrisimi(2050.98, 57.29, 2.738)
    assert k["kasa"] == 2050.98 and k["acik"] == pytest.approx(54.552) and k["gerceklesen"] + k["acik"] == pytest.approx(2050.98)
    assert TS.kasa_alt_metni(k) == "gerçekleşen 1.996,43 $ · açık +54,55 $"
    assert TS.kasa_ayrisimi(None, 1, 1) is None and TS.kasa_ayrisimi(100, None)["acik"] is None and TS.kasa_alt_metni(TS.kasa_ayrisimi(100, None)) == ""
    assert TS.acik_komisyon(STATUS["open_positions"]) == pytest.approx(2.738) and TS.acik_komisyon([{"qty": 1}]) is None and TS.acik_komisyon([]) == 0.0


def _cfg(tmp_path, ledger):
    (tmp_path / "tg").mkdir(parents=True, exist_ok=True)
    (tmp_path / "status.json").write_text(json.dumps({**STATUS, "loop_at": NOW.strftime("%Y-%m-%dT%H:%M:%SZ")}))
    return T.TelegramConfig("1:tok", 5, str(tmp_path / "tg"), "", str(tmp_path / "status.json"), ledger_path=str(ledger))


def test_pano_ve_telegram_ayni_kasa_ve_kz_metinleri(tmp_path):
    """Ayni durum dosyasi -> pano serit (kasa, gerceklesen/acik, zirveden dusus) ve gunluk ozet satirlari ayni sayilari yazar."""
    e = Env(tmp_path / "e")
    try:
        e.write_status("learner", 5, **{k: v for k, v in STATUS.items() if k != "mode"})
        s = _pano(e)["serit"]
        # pano'nun ledger'inda acik islem 6 (giris komisyonu defterden); Telegram status.fee_paid_entry'den: ayni deger olmasi icin esitle
        fee = [t for t in PP.Ctx(str(e.root / "var/learner/ledger.sqlite")).open][0].fee_entry
        st = json.loads(json.dumps(STATUS))
        st["open_positions"][0]["fee_paid_entry"] = fee
        e.write_status("learner", 5, **{k: v for k, v in st.items() if k != "mode"})
        s = _pano(e)["serit"]
        cfg = _cfg(tmp_path / "t", e.root / "var/learner/ledger.sqlite")
        (tmp_path / "t" / "status.json").write_text(json.dumps({**st, "loop_at": NOW.strftime("%Y-%m-%dT%H:%M:%SZ")}))
        lines = T._kasa_satirlari(cfg, st)
        assert s["kasa"] == 2050.98 and f"Kasa {TS.sayi(s['kasa'])} $" in lines[0]                                   # kasa = equity (ikisinde de)
        assert s["kasa_alt"] in lines[1].replace("Gerçekleşen", "gerçekleşen")                                       # alt satir: ayni gerceklesen + acik
        dd = f"zirveden düşüş {TS.yuzde_isaretli(s['dusus_yuzde'])}"
        assert s["dusus_kaynak"] == "zirve" and dd in lines[0]                                                       # ayni zirveden dusus
        assert s["acik_kz"] == pytest.approx(s["kasa_acik"])
    finally:
        e.close()


@pytest.mark.skipif(shutil.which("node") is None, reason="node yok")
def test_pano_px_ve_telegram_islem_mesaji_ayni_fiyat_dizgisi():
    fns = "".join(_js_fn(n) for n in ("trn", "num", "px"))
    giris, stop = 0.0035081, 0.003869
    px_g, px_s = json.loads(_node(fns + f"console.log(JSON.stringify([px({giris}), px({stop})]));"))
    t = TS.islem_acildi("Kol", "1000PEPE/USDT", "long", giris, 100, stop)
    assert f"Giriş {px_g} · Stop {px_s}" in t


def test_zirveden_dusus_tek_fonksiyon_gunluk_ozet_pano_telegram(tmp_path):
    from trader_core import gunluk_ozet as G
    z_ = TS.zirveden_dusus(2050.98, 2076.55, 2000.0)
    g = G.uret(G.Girdi(wallet_start=2000.0, equity=2050.98, equity_hwm=2076.55, kapanan=[], acik=[]), NOW)
    assert g["kasa"]["zirveden_dusus_yuzde"] == round(-z_["yuzde"], 2)
    s = PP.serit_view(NS(closed=[], open=[], decisions=[]), {"equity": 2050.98, "equity_hwm": 2076.55, "day_start_equity": 2055.71}, "live", False, 2000.0, NOW, None)
    assert s["dusus_yuzde"] == pytest.approx(z_["yuzde"]) and s["dusus"] == pytest.approx(z_["mutlak"])
    cfg = _cfg(tmp_path, tmp_path / "yok.sqlite")
    assert TS.yuzde_isaretli(z_["yuzde"]) in T._kasa_satirlari(cfg, STATUS)[0]


# ----------------------------------------------------------------------------- 3. bayat durum: son bilinen deger + yas etiketi (sari 120 sn, kirmizi 600 sn)
def test_bayat_seviyeleri_ve_son_bilinen_degerler(env):
    assert [TS.bayat_seviyesi(x) for x in (0, 120, 121, 600, 601, None, "x")] == ["taze", "taze", "sari", "sari", "kirmizi", "kirmizi", "kirmizi"]
    sari = _pano(env, lambda: NOW + timedelta(seconds=200))
    assert sari["seviye"] == "sari" and sari["serit"]["kasa"] == 1003.5 and sari["isik"]["renk"] == "sari"
    assert "Bot geç yanıt veriyor" in sari["isik"]["metin"] and "TSİ" in sari["isik"]["metin"]
    assert sari["serit"]["risk"]["renk"] != "gri" and "önceki durum" in sari["serit"]["risk"]["alt"]               # yas etiketi, deger gizlenmez
    kirmizi = _pano(env, lambda: NOW + timedelta(seconds=900))
    assert kirmizi["seviye"] == "kirmizi" and kirmizi["serit"]["kasa"] == 1003.5 and kirmizi["serit"]["risk"]["renk"] == "gri"
    assert kirmizi["isik"]["renk"] == "kirmizi" and "son güncelleme" in kirmizi["isik"]["metin"]
    assert kirmizi["acik"]["rows"][0]["kz"] is None or isinstance(kirmizi["acik"]["rows"][0]["kz"], float)
    assert "otomatik yeniden" not in kirmizi["yapmali"] and "son bilinen" in kirmizi["yapmali"]
    (env.root / "var/learner/status.json").unlink()
    yok = _pano(env)
    assert yok["seviye"] == "kirmizi" and yok["serit"]["kasa"] is None and yok["bot_durum"] == "missing"        # dosya hic yoksa deger de yok


def test_pano_js_yas_etiketi_ve_donem_ve_surum_alanlari():
    assert "'son bilinen, ' + ago(s.durum_yasi_s)" in JS and "p.seviye === 'kirmizi'" in JS
    assert "$('donem')" in JS and "$('surum')" in JS
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert 'id="donem"' in html and 'id="surum"' in html and "<title>İşlem Botu</title>" in html and "Trader panosu" not in html


def test_snapshot_surum_damgasi_ve_dönem(env, tmp_path):
    (env.root / "var/learner/pano_baslangic.json").write_text(json.dumps({"ts": "2026-11-16T01:00:00Z", "id": "k1", "bakiye": 2000.0}))
    rel = tmp_path / "release"
    rel.write_text("COMMIT=" + "7191208abcdef" * 3 + "\n", encoding="utf-8")
    import os
    os.environ["TRADER_RELEASE_FILE"] = str(rel)
    try:
        p = _pano(env)
        html = SN.render(PanelData(load_config(env.cfg_path), clock=lambda: NOW))
    finally:
        del os.environ["TRADER_RELEASE_FILE"]
    assert p["surum"] == "Sürüm 7191208 · 16.11 21:00 TSİ" and p["serit"]["donem"] == "Dönem: 16.11 04:00 TSİ'den beri (kasa 2.000,00 $ ile başladı)"
    assert "Sürüm 7191208" in html and 'id="surum"' in html
    assert TS.surum_kisa(tmp_path / "yok") == "?" and TS.surum_damgasi(NOW, tmp_path / "yok") == "Sürüm ? · 16.11 21:00 TSİ"


# ----------------------------------------------------------------------------- AÇIK: net K/Z, risk, stop uzakligi
def test_acik_satiri_net_kz_risk_ve_stop_uzakligi(env):
    env.write_status("learner", 5, equity=1010.0, unrealized_pnl_usd=3.0,
                     open_positions=[{"trade_id": 6, "pair": "ETH/USDT", "side": "long", "qty": 0.3, "entry_price": 2001.0, "stop": 1960.0, "mark": 2011.0,
                                      "notional_usd": 603.0, "unrealized_pnl_usd": 3.0, "unrealized_pct": 0.5}])
    p = _pano(env)
    r = p["acik"]["rows"][0]
    fee = [t for t in PP.Ctx(str(env.root / "var/learner/ledger.sqlite")).open][0].fee_entry
    assert r["kz"] == pytest.approx(3.0 - fee) and r["kz_yuzde"] == pytest.approx((3.0 - fee) / 603.0 * 100.0)          # satir NET
    assert p["acik"]["kz"] == pytest.approx(r["kz"]) and p["serit"]["acik_kz"] == pytest.approx(3.0 - fee)                # sayi her yerde ayni
    assert r["stop_uzaklik_yuzde"] == pytest.approx(abs(2011.0 - 1960.0) / 2011.0 * 100.0)
    assert r["risk"] == pytest.approx(13.188) and r["r_simdi"] == pytest.approx(r["kz"] / 13.188)
    assert r["kol_ad"] and " · " not in r["kol_ad"] and r["rejim"] == "yatay piyasa"                              # kol adinda zaman dilimi tekrari yok
    assert "['Stopa uzaklık'" in JS and "['Risk'" in JS and "'Piyasa rejimi'" in JS and "['Açılış nedeni'" not in JS


# ----------------------------------------------------------------------------- KAPANAN / K-Z
def test_kapanan_r_toplam_ve_kasa_sifirla_kapanisi(env):
    p = _pano(env)
    kz = p["kz"]
    assert kz["oran"]["toplam_r"] is not None and kz["oran"]["ort_r"] is not None and kz["en_buyuk_dusus"] is not None
    assert kz["oran"]["toplam_r"] == pytest.approx(sum(r["r"] for r in PanelData(load_config(env.cfg_path), clock=lambda: NOW).kapanan("learner", "tumu")["rows"]
                                                       if r["r"] is not None))
    v = PanelData(load_config(env.cfg_path), clock=lambda: NOW).kapanan("learner", "tumu")
    assert v["toplam_r"] is not None and all("r" in r for r in v["rows"])
    # kasa sifirlama kapanisi 'manual' + pano_baslangic'tan once -> 'Kasa sıfırlandı' (Telegram ile ayni kural)
    t = NS(exit_reason="manual", exit_ts=datetime(2026, 12, 1, 17, tzinfo=UTC))
    assert TS.kapanis_kodu(t, datetime(2026, 12, 1, 18, tzinfo=UTC)) == "kasa_sifirla" and TS.kapanis_kodu(t, None) == "manual"
    assert TS.kapanis_neden("kasa_sifirla") == "kasa sıfırlandı"
    assert "dAd + ' kazanan %'" in JS and "tablo(['Sembol', 'Kapanış', 'K/Z', 'R', 'Neden']" in JS and "(r.neden_kisa || r.neden)" in JS


def test_kz_7g_30g_bugunle_ayniysa_gizli_ve_egri_son_nokta_kasa(env):
    p = _pano(env)
    d = p["kz"]["donemler"]
    assert "gizli" in d["7g"] and "gizli" in d["30g"] and "gizli" not in d["bugun"]
    assert d["7g"]["gizli"] == (abs(d["7g"]["kz"] - d["bugun"]["kz"]) < 0.005 and abs((d["7g"]["yuzde"] or 0) - (d["bugun"]["yuzde"] or 0)) < 0.005)
    assert p["kz"]["egri"] and p["kz"]["egri"][-1][1] == 1003.5                                                   # egri son noktasi = guncel kasa
    assert "v.gizli" in JS and "Son nokta güncel kasa" in JS


# ----------------------------------------------------------------------------- ML1
def test_ml1_sifirlama_notu_ve_asamaya_gore_aciklama(tmp_path):
    from ml1_gorunum_destek import ml1_defter
    e = Env(tmp_path, learner=False)
    try:
        ml1_defter(str(tmp_path / "var/learner/ledger.sqlite"))
        (tmp_path / "config/engine.paper.json").write_text(json.dumps({"ml1": {"aktif": True}}))
        e.write_status("learner", 5)
        assert _pano(e)["ml1"]["sifirlama_notu"] is False
        (tmp_path / "var/learner/pano_baslangic.json").write_text(json.dumps({"ts": "2000-01-01T00:00:00Z", "id": "k", "bakiye": 1000.0}))
        m = _pano(e)["ml1"]
        assert m["sifirlama_notu"] is True and "kasa sıfırlamadan önceki işlemleri de içerir" in m["sifirlama_satiri"]
        assert m["aciklama_satiri"].startswith("Kurallar aday bulur; ML1 her adaya puan verir") and "puanlanmadan" in m["eleme_notu"]      # bu defter puanlama asamasinda
    finally:
        e.close()
    assert "m.sifirlama_satiri" in JS and "m.aciklama_satiri" in JS and "m.eleme_notu" in JS and "ö" + "ğrenme" not in JS.lower()   # metinler sunucudan


def test_ml1_cumleleri_sade_ve_hiz_gercek_hiz():
    from trader_core import ml1_gorunum as MG
    kosul = {"gercek_gerekli": 72, "tuttu": False}
    d = {"asama": "ogrenme", "kapali_islem": 306, "min_islem": 200, "gercek": 28, "sanal": 278, "gunluk_hiz": 57.5, "gunluk_hiz_gercek": 1.4,
         "tahmini_varis": "2026-12-10T00:00:00Z", "tahmini_varis_gercek": "2026-12-10T00:00:00Z", "gercek_kosulu": kosul, "son_sinama": None}
    oz = {"ogr": MG.ogr_durumu(d, 0, {}, False)}
    assert "gerçek işlem 28/72" in MG.durum_satiri(oz) and "henüz doğruluk testi" not in MG.durum_satiri(oz) and MG.durum_satiri(oz).endswith("doğruluk testi henüz yapılmadı")
    h = MG.hiz_satiri(oz)
    assert "1,4 gerçek işlem" in h and "57,5" not in h and "10.12" in h                  # gercek tahmin kullaniliyorsa gercek hiz gosterilir
    assert MG.tf_satiri(oz).startswith("Zaman dilimine göre kapanan işlem sayısı:")
    for t in (MG.durum_satiri(oz), h):
        assert not any(w in t for w in ("sanal ", "sınav", "etiketli", "puanlama başlamadı"))


# ----------------------------------------------------------------------------- GÖLGE / TEKNİK
def test_golge_biten_gizli_beklemede_toplanir():
    blok = {"durum": "veri_yok", "baslik": "Bekleyen", "aciklama": "a", "karar_noktasi": "k", "karar_kurali": "Kural.", "yarar_kurali": "Evet = x.", "ilerleme": None}
    ozet = {"sema": 1, "guncellendi": NOW.isoformat(), "olcumler": {"a": blok, "b": {**blok, "durum": "ok", "baslik": "Calisan", "ilerleme": {"n": 5, "hedef": 10, "birim": "gercek"}}},
            "sira": ["a", "b"], "cevrimdisi": [{"kimlik": "x", "baslik": "Bitti", "tamam": True, "sonuc": "sonuc"}]}
    v = PP.golge_view(ozet, None, NOW)
    r = {x["kimlik"]: x for x in v["satirlar"]}
    assert set(r) == {"a", "b"} and r["a"]["beklemede"] is True and r["b"]["beklemede"] is False and v["ozet_satiri"].endswith("· 1 iş bitti")
    assert "Veri bekleyenler (" in JS and "var kural = r.karar_kurali || r.yarar_kurali" in JS and "r.yarar_kurali));" not in JS.split("function golgeKart")[1].split("function tabGolge")[0].replace("var kural = r.karar_kurali || r.yarar_kurali", "")


def test_teknik_son_dongu_mutabakat_eski_ve_dayaniklilik(env, tmp_path):
    t = _pano(env)["teknik"]
    assert t["saglik"]["son_dongu"].endswith("(az önce)") or "TSİ" in t["saglik"]["son_dongu"]
    assert all(r["ad"] != "Günlük zarar" for r in t["limitler"])                                                   # ŞERİT ile ayni sayi: tekrar yok
    p = tmp_path / "m.json"
    p.write_text(json.dumps({"sema": "ml.mutabakat.v1", "uretim": "2026-11-15T10:00:00Z", "islem_sayisi": 3, "uyusmazlik_sayisi": 0}))
    assert PP.mutabakat_view(str(p), NOW)["eski"] is True and PP.mutabakat_view(str(p), datetime(2026, 11, 15, 12, tzinfo=UTC))["eski"] is False
    tv = PP.teknik_view(health=None, risk_rows=None, dayaniklilik={"sembol": [{"cift": "SOL/USDT", "open": True}]})
    assert tv["dayaniklilik"]["sembol"] == ["SOL/USDT: borsada işlem dışı, yeni giriş yok (açık pozisyon var)"]
    assert "dayaniklilik" not in PP.teknik_view(health=None, risk_rows=None, dayaniklilik=None) and "dayaniklilik" not in PP.teknik_view(health=None, risk_rows=None, dayaniklilik={"sembol": []})
    assert "'İşlem dışı coinler'" in JS and "Botun son döngüsü" in JS and "26 saatten eski" in JS


# ----------------------------------------------------------------------------- saglik metinleri
def _al(code, lvl="CRIT", name=None):
    name = name or f"x:learner"
    return NS(code=code, fingerprint=f"{name}|{code}|t", level=lvl, title="")


def test_saglik_kod_oncelikli_kendi_metni():
    for kod, parca in (("unledgered_trades", "Deftere işlenmemiş işlem"), ("schema", "şeması beklenenden farklı"), ("spool_pending", "bekleyen kayıt"),
                       ("no_active_params", "aktif parametreler"), ("capital_floor", "alt sınırına inildi"), ("drawdown_review", "inceleme gerekiyor")):
        tur, text, _ = TS.saglik_mesaji(_al(kod, name="ledger_gate:learner"))                                      # kontrol adi ledger_gate olsa da kodun kendi metni
        assert tur == "alarm" and parca in text and "giriş kapısı kapalı" not in text and text.startswith("[ML] 🔴"), (kod, text)
    assert "Senden:" in TS.saglik_mesaji(_al("capital_floor", name="risk_ladder:learner"))[1]
    assert TS.saglik_cumlesi("ledger_gate:learner", "unledgered_trades")[0] == "Deftere işlenmemiş işlem var"        # panel ayni tablo
    assert TS.saglik_cumlesi("ledger_gate:learner", "ledger_gate")[0] == "İşlem kayıt sistemi giriş kapısı kapalı"


def test_saglik_panel_only_crit_genel_cumle_warn_sessiz_bilinmeyen_crit_genel():
    tur, text, _ = TS.saglik_mesaji(_al("exchange_unknown", "CRIT"))
    assert tur == "alarm" and "Borsa bağlantısı doğrulanamıyor" in text and "Bir sistem kontrolü ciddi" not in text            # eslesen metin: adlanir
    assert TS.saglik_mesaji(_al("exchange_unknown", "WARN"))[0] == "sustur"
    assert "Bir sistem kontrolü ciddi şekilde sorunlu" in TS.saglik_mesaji(_al("tamamen_bilinmeyen", "CRIT"))[1]
    assert TS.saglik_mesaji(_al("tamamen_bilinmeyen", "WARN"))[0] == "sustur"
    assert len({id(v) for v in TS.SAGLIK.values()}) >= 40 and not hasattr(TS, "_SADE") and not hasattr(TS, "_SAGLIK_EK")      # tek tablo


def test_birim_metni_her_birim_icin_genel_mesaj():
    for b, ad in (("trader-telegram-report.service", "Günlük özet"), ("trader-mutabakat.service", "İşlem kontrolü"), ("trader-weekly-summary.service", "Haftalık özet"),
                  ("trader-health.service", "Sağlık kontrolü"), ("trader-bakim.service", "Haftalık bakım"), ("trader-yorumcu.service", "Yapay zekâ yorumu")):
        t = TS.birim_metni(b)
        assert t is not None and t.startswith(f"[ML] ⚠️ {ad} çalışmadı") and TS.kontrol(t) == [], (b, t)
    assert TS.birim_metni("trader-engine-live.service").startswith("[ML] 🔴 Bot durdu")
    assert TS.birim_metni("trader-xyz@learner.service").splitlines()[0] == "[ML] ⚠️ Arka plan görevi çalışmadı"


def test_telegram_run_birim_basarisiz_gunluk_ozet_mesaji_gider(tmp_path, monkeypatch):
    import importlib.util
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("telegram_run_t", ROOT / "scripts" / "telegram_run.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    gonderilen = []

    def post(url, json=None, timeout=None):
        if url.endswith("sendMessage"):
            gonderilen.append(json["text"])
        return 200, {"ok": True, "result": {"message_id": 1}}
    env = {"TELEGRAM_BOT_TOKEN": "1:tok", "TELEGRAM_CHAT_ID": "5", "TELEGRAM_VAR_DIR": str(tmp_path / "tg"), "ENGINE_STATUS_PATH": str(tmp_path / "s.json")}
    rc = m.main(["send", "--severity", "CRIT", "--dedup-key", "health-fail:x", "Birim basarisiz: trader-telegram-report.service"], env=env, http_post=post,
                now_fn=lambda: NOW, sleep=lambda s: None)
    assert rc == 0 and gonderilen and gonderilen[0].startswith("[ML] ⚠️ Günlük özet çalışmadı")


# ----------------------------------------------------------------------------- "Bot durdu" tek anahtar
def test_bot_durdu_iki_yoldan_tek_mesaj(rig):  # noqa: F811
    a = H.Alert(H.Status.CRIT, "engine_retry_exhausted", "x", "y", "engine-retry-exhausted:learner", NOW)
    rig.n.send(a)                                                                                   # saglik bekcisi yolu
    assert len(rig.fake.texts) == 1 and rig.fake.texts[0].startswith("[ML] 🔴 Bot durdu")
    assert rig.n.bot_durdu_gonder(TS.birim_metni("trader-engine-live.service")) is True             # systemd OnFailure yolu: ayni kesinti, yeni mesaj yok
    assert len(rig.fake.texts) == 1
    rig.clk.adv(minutes=11)
    rig.n.bot_durdu_gonder(TS.birim_metni("trader-engine-live.service"))                           # kesinti suruyor: 10 dk sonra tekrar
    assert len(rig.fake.texts) == 2


# ----------------------------------------------------------------------------- dayaniklilik null, ayri try, kasa sifirlama bildirimi
def test_dayaniklilik_null_onceki_durum_doluysa_duzeldi_ve_temizlik(rig):  # noqa: F811
    st = rig.tmp / "status.json"
    st.write_text(json.dumps({"dayaniklilik": {"sembol": [{"cift": "SOL/USDT", "alert": "WARN"}]}}))
    assert T.dayaniklilik_tick(rig.cfg, rig.n, NOW) == 1
    st.write_text(json.dumps({"dayaniklilik": None}))                                              # eski motor / blok yok: bos sayilir
    assert T.dayaniklilik_tick(rig.cfg, rig.n, NOW + timedelta(minutes=1)) == 1 and "Düzeldi" in rig.fake.texts[-1]
    assert rig.n.kayit.durum("dayaniklilik") == {"sembol": {}}
    st.write_text(json.dumps({"dayaniklilik": "bozuk"}))
    assert T.dayaniklilik_tick(rig.cfg, rig.n, NOW) == 0


def test_bildirim_tick_her_cagri_ayri_try(rig, monkeypatch):  # noqa: F811
    d = T.TelegramDaemon(rig.cfg, T.TelegramClient("1:tok", rig.fake, lambda s: None), now_fn=Clk(), sleep=lambda s: None)
    cagrilan = []

    def bozuk(cfg, n, now):
        cagrilan.append("islem")
        raise RuntimeError("sqlite busy")
    monkeypatch.setattr(T, "islem_tick", bozuk)
    for ad in ("dayaniklilik_tick", "ml1_kayma_bildir", "ml1_kapi_bildir"):
        monkeypatch.setattr(T, ad, lambda cfg, n, now, ad=ad: cagrilan.append(ad))
    d.bildirim_tick()
    assert cagrilan == ["islem", "dayaniklilik_tick", "ml1_kayma_bildir", "ml1_kapi_bildir"]        # biri bozulunca digerleri yine calisir


def test_kasa_sifirlama_bildirimi_her_kimlik_icin_bir_kez(rig):  # noqa: F811
    (rig.tmp / "pano_baslangic.json").write_text(json.dumps({"ts": z(NOW - timedelta(minutes=30)), "id": "kasa-2", "bakiye": 2000.0}))
    assert T.kasa_sifirla_tick(rig.cfg, rig.n, NOW) == 1
    t = rig.fake.texts[-1]
    assert t.splitlines()[0] == "[ML] ✅ Kasa 2.000 $ ile sıfırlandı, yeni dönem başladı" and "TSİ'den beri" in t and TS.kontrol(t) == []
    assert T.kasa_sifirla_tick(rig.cfg, rig.n, NOW + timedelta(minutes=5)) == 0 and len(rig.fake.texts) == 1        # ayni kimlik: bir daha yok
    (rig.tmp / "pano_baslangic.json").write_text(json.dumps({"ts": z(NOW + timedelta(hours=3)), "id": "kasa-3", "bakiye": 1500.5}))
    assert T.kasa_sifirla_tick(rig.cfg, rig.n, NOW + timedelta(hours=3, minutes=1)) == 1 and "Kasa 1.500,50 $ ile sıfırlandı" in rig.fake.texts[-1]


def test_eski_kasa_sifirlama_ilk_calismada_yeniden_duyurulmaz(rig):  # noqa: F811
    (rig.tmp / "pano_baslangic.json").write_text(json.dumps({"ts": z(NOW - timedelta(days=3)), "id": "eski", "bakiye": 2000.0}))
    assert T.kasa_sifirla_tick(rig.cfg, rig.n, NOW) == 0 and rig.fake.texts == []
    assert rig.n.kayit.durum("kasa_sifirla") == {"id": "eski"}                                       # kimlik yine kaydedilir
    assert T.kasa_sifirla_tick(rig.cfg, rig.n, NOW) == 0
    (rig.tmp / "pano_baslangic.json").unlink()
    assert T.kasa_sifirla_tick(rig.cfg, rig.n, NOW) == 0                                              # dosya yok: sessiz


# ----------------------------------------------------------------------------- gunluk ozet: kasa sifirlama filtresi, kazanma %, toplam R
def test_gunluk_ozet_sifirlama_oncesi_kapananlar_sayilmaz(tmp_path):
    ledger = tmp_path / "l.sqlite"
    mkledger(ledger, "learner", [(True, True, datetime(2026, 11, 16, 6, tzinfo=UTC)), (False, True, datetime(2026, 11, 16, 7, tzinfo=UTC)),
                                  (True, True, datetime(2026, 11, 16, 8, tzinfo=UTC))])
    (tmp_path / "status.json").write_text(json.dumps({"equity": 1000.0, "day_start_equity": 1000.0, "open_positions": [], "loop_at": NOW.strftime("%Y-%m-%dT%H:%M:%SZ")}))
    cfg = T.TelegramConfig("1:tok", 5, str(tmp_path / "tg"), "", str(tmp_path / "status.json"), ledger_path=str(ledger))
    (tmp_path / "tg").mkdir()
    tum = T.build_report(cfg, NOW, "2026-11-16")
    assert "Bugün 3 işlem kapandı (2 kâr, 1 zarar)" in tum and "kazanma %67" in tum and "toplam R " in tum
    # sifirlama 07:30 UTC'de: yalniz 08:00 sonrasi (1 islem) sayilir (kapanis = giris + 1 saat)
    (tmp_path / "pano_baslangic.json").write_text(json.dumps({"ts": "2026-11-16T08:30:00Z", "id": "k", "bakiye": 1000.0}))
    suz = T.build_report(cfg, NOW, "2026-11-16")
    assert "Bugün 1 işlem kapandı (1 kâr, 0 zarar)" in suz and "kazanma %100" in suz


def test_gunluk_ozet_surum_damgasi_son_satir_ve_gecikmis(tmp_path):
    rel = tmp_path / "rel"
    rel.write_text("COMMIT=abcdef1234567890\n", encoding="utf-8")
    import os
    os.environ["TRADER_RELEASE_FILE"] = str(rel)
    try:
        cfg = T.TelegramConfig("1:tok", 5, str(tmp_path / "tg"), "", str(tmp_path / "s.json"))
        r = T.build_report(cfg, NOW, "2026-11-16", gecikmis=True)
    finally:
        del os.environ["TRADER_RELEASE_FILE"]
    assert r.splitlines()[-1] == "Sürüm abcdef1 · 16.11 21:00 TSİ" and "(gecikmiş gönderim)" in r.splitlines()[0] and len(r.splitlines()) <= 10


# ----------------------------------------------------------------------------- mutabakat Telegram sayisi = pano sayisi; mesaj tavani
def test_mutabakat_telegram_sayisi_panoyla_ayni():
    doc = {"uyusmazlik_sayisi": 39, "sorunlar": ["Cüzdan kayıtla tutmuyor", "Panelde ya da Telegram'da fazladan kayıt var"]}
    t = TS.islem_kontrolu_sorun(doc)
    assert t.splitlines()[0] == "[ML] ⚠️ İşlem kontrolünde 39 uyuşmazlık bulundu"
    assert "… ve 37 uyuşmazlık daha" in t and TS.kontrol(t, 4) == []
    assert TS.islem_kontrolu_sorun({"sorunlar": ["a", "b"]}).splitlines()[0].endswith("2 uyuşmazlık bulundu")


def test_gorev_adi_ve_sade_cumleler_jargon_yok():
    from trader_core import ml1_gorunum as MG
    kayma = MG.kayma_uyarisi({"uyari": True, "asan": ["a", "b"], "en_yuksek": [["a", 0.9], ["b", 0.5]]})
    kapi = MG.kapi_uyarisi({"uyari": True, "kaynak": "sanal", "ret": {"n": 1, "ort_r": 0.1}, "kabul": {"n": 2, "ort_r": -0.1}})
    for t in (kayma, kapi, TS.saatlik_ozet(1, 1, 0.0), TS.limit_doldu(1, 1)):
        assert not any(w in t for w in ("PSI", "gölge", "ters çalışıyor", "Bu saat ayrıca", "03:00"))
    assert "Önceki saatte ayrıca" in TS.saatlik_ozet(1, 1, 0.0)
