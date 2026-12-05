"""Pano denetimi duzeltmeleri (yalniz gosterim): kasa tabani, zirveden dusus, risk, mutabakat filtresi, ML1 metinleri, golge etiketleri."""
import json
from datetime import datetime, timezone
from types import SimpleNamespace as NS

import pytest

from panel_support import NOW, Env
from trader_core import gunluk_ozet as G
from trader_core import ledger as L
from trader_core import ml1_gorunum as MG
from trader_core import mutabakat as M
from trader_core import panel_pano as PP
from trader_core import tg_sade as TS
from trader_panel.data import PanelData, load_config

UTC = timezone.utc


def test_kasa_baslangic_oncelik(tmp_path):
    led = tmp_path / "ledger.sqlite"
    assert L.kasa_baslangic(led, 1000.0) == 1000.0 and L.kasa_baslangic(led, None) is None
    (tmp_path / "pano_baslangic.json").write_text(json.dumps({"ts": "2026-12-01T00:00:00Z", "bakiye": 2000}))
    assert L.kasa_baslangic(led, 1000.0) == 2000.0
    (tmp_path / "pano_baslangic.json").write_text(json.dumps({"ts": "x", "bakiye": "bozuk"}))
    assert L.kasa_baslangic(led, 1000.0) == 1000.0
    (tmp_path / "pano_baslangic.json").write_text("{bozuk")
    assert L.kasa_baslangic(led, True) is None and L.kasa_baslangic(led, -5) is None


def test_panel_wallet_start_pano_baslangic_bakiyesi(tmp_path):
    e = Env(tmp_path)
    try:
        d = PanelData(load_config(e.cfg_path), clock=lambda: NOW)
        assert d._wallet_start() == 1000.0
        (e.root / "var/learner/pano_baslangic.json").write_text(json.dumps({"ts": "2026-01-01T00:00:00Z", "bakiye": 2000.0}))
        assert d._wallet_start() == 2000.0
        assert d.curve("learner")["ok"] is True
    finally:
        e.close()


def test_telegram_baslangic_kasasi(tmp_path):
    from trader_core import telegram as T
    (tmp_path / "config").mkdir()
    (tmp_path / "config/engine.base.json").write_text(json.dumps({"wallet_start": 1000.0}))
    cfg = T.TelegramConfig("t", 1, str(tmp_path), ledger_path=str(tmp_path / "l.sqlite"), config_dir=str(tmp_path / "config"))
    assert T._baslangic_kasasi(cfg) == 1000.0
    (tmp_path / "pano_baslangic.json").write_text(json.dumps({"ts": "2026-12-01T00:00:00Z", "bakiye": 2000}))
    assert T._baslangic_kasasi(cfg) == 2000.0


def test_gunluk_ozet_simdi_equity_ve_acik_kz():
    kap = [NS(realized_pnl=-3.63, exit_ts=datetime(2026, 11, 19, 10, tzinfo=UTC), entry_ts=None, setup="T1")]
    g = G.Girdi(wallet_start=2000.0, kapanan=kap, acik=[], equity=2058.84, acik_kz=65.78)
    d = G.uret(g, datetime(2026, 11, 19, 12, tzinfo=UTC))
    assert d["kasa"]["baslangic"] == 2000.0 and d["kasa"]["simdi"] == 2058.84 and d["kasa"]["toplam_pnl"] == 62.15
    g2 = G.Girdi(wallet_start=2000.0, kapanan=kap, acik=[], acik_kz=10.0)          # equity yok: kapanan + acik K/Z
    assert G.uret(g2, datetime(2026, 11, 19, 12, tzinfo=UTC))["kasa"]["simdi"] == pytest.approx(2006.37)


def test_risk_kullanilan_equity_tabanli():
    live = {"mode": "paper", "day_start_equity": 2000.0, "equity": 1990.0, "entries_open": True}
    assert PP.risk_durumu(live, "live", False, 0.0)["kullanilan"] == pytest.approx(10.0)
    assert PP.risk_durumu({**live, "equity": 2100.0}, "live", False, -7.0)["kullanilan"] == 0.0
    assert PP.risk_durumu({"mode": "paper", "equity": 5.0}, "live", False, -7.0)["kullanilan"] == 7.0        # gun basi yok: eski yedek


def _ctx():
    return NS(closed=[], open=[], decisions=[])


def test_serit_dusus_tek_tanim_zirve_ve_baslangic():
    """TEK tanim (tg_sade.zirveden_dusus): motorun equity zirvesi varsa ona gore GUNCEL dusus; yoksa baslangic kasasina gore; kapanan-egri yedegi yok."""
    egri = {"base": "equity", "points": [["t", 2000.0, 0.0, 0.0], ["t2", 1990.0, -10.0, -0.005]]}
    st = {"equity": 2058.84, "day_start_equity": 2055.71, "open_positions": []}
    s = PP.serit_view(_ctx(), st, "live", False, 2000.0, NOW, egri)
    assert s["dusus_kaynak"] == "baslangic" and s["dusus"] == 0.0 and s["dusus_yuzde"] == 0.0           # kasa baslangictan yukarida, zirve bilgisi yok: dusus yok
    assert s["bugun_kasa_degisim"] == pytest.approx(3.13) and s["baslangic"] == 2000.0
    assert s["toplam"] == pytest.approx(58.84) and s["toplam_yuzde"] == pytest.approx(2.942)
    s1 = PP.serit_view(_ctx(), {**st, "equity": 1990.0}, "live", False, 2000.0, NOW, egri)
    assert s1["dusus_kaynak"] == "baslangic" and s1["dusus"] == pytest.approx(-10.0) and s1["dusus_yuzde"] == pytest.approx(-0.5)
    s2 = PP.serit_view(_ctx(), {**st, "equity_hwm": 2100.0}, "live", False, 2000.0, NOW, egri)
    assert s2["dusus_kaynak"] == "zirve" and s2["dusus"] == pytest.approx(2058.84 - 2100.0) and s2["dusus_yuzde"] == pytest.approx((2058.84 / 2100.0 - 1) * 100)
    assert TS.zirveden_dusus(2058.84, 2100.0, 2000.0) == {"mutlak": pytest.approx(-41.16), "yuzde": pytest.approx(-1.96), "tepe": 2100.0, "kaynak": "zirve"}
    assert TS.zirveden_dusus(2200.0, 2100.0, 2000.0)["mutlak"] == 0.0 and TS.zirveden_dusus(None, 1, 1) is None and TS.zirveden_dusus(5.0, None, None) is None


def test_mutabakat_pano_oncesi_telegram_kaydi_fazla_sayilmaz():
    bas = datetime(2026, 12, 1, tzinfo=UTC)
    kayit = {(1, "acildi"): {"_ts": datetime(2026, 11, 30, tzinfo=UTC)}, (50, "acildi"): {"_ts": datetime(2026, 12, 2, tzinfo=UTC)}}
    fazla = M.telegram_karsilastir([], now=datetime(2026, 12, 3, tzinfo=UTC), kayit=kayit, isaretli=lambda i, t: False, imlec=None, tg_baslangic=bas)
    assert fazla == ["Telegram'da fazla işlem #50 (defterde yok)"]
    assert len(M.telegram_karsilastir([], now=datetime(2026, 12, 3, tzinfo=UTC), kayit=kayit, isaretli=lambda i, t: False, imlec=None)) == 2


def test_ml1_hiz_ve_durum_satiri_gercek_sinav():
    kosul = {"n1": 10, "n0": 8, "se0": 0.15, "se_maks": 0.10, "tuttu": False, "gercek_gerekli": 72}
    ogr = MG.ogr_durumu({"asama": "ogrenme", "kapali_islem": 299, "min_islem": 200, "gercek": 28, "sanal": 271, "gunluk_hiz": 4.5,
                         "tahmini_varis": "2026-12-10T00:00:00Z", "gercek_kosulu": kosul}, 0, {}, False)
    oz = {"ogr": ogr}
    assert MG.hiz_satiri(oz) == "Hız: son 7 günde günde ortalama 4,5 sonucu bilinen işlem (simülasyon dahil) · doğruluk testine (28/~72 gerçek işlem) tahmini varış: 10.12"
    t = MG.durum_satiri(oz)
    assert "gerçek işlem 28/72, simülasyon işlemi 271, sonucu bilinen toplam 299" in t and t.startswith("ML1 öğrenme aşamasında, henüz puan vermiyor:")
    # tahmini varis GERCEK islem tahmininden geliyorsa hiz da gercek islem hizidir (M1: hiz ile tarih ayni kaynaktan)
    g = MG.ogr_durumu({"asama": "ogrenme", "kapali_islem": 299, "min_islem": 200, "gercek": 28, "sanal": 271, "gunluk_hiz": 4.5, "tahmini_varis": "2026-12-10T00:00:00Z",
                       "gunluk_hiz_gercek": 1.2, "tahmini_varis_gercek": "2026-12-10T00:00:00Z", "gercek_kosulu": kosul}, 0, {}, False)
    assert MG.hiz_satiri({"ogr": g}) == "Hız: son 7 günde günde ortalama 1,2 gerçek işlem · doğruluk testine (28/~72 gerçek işlem) tahmini varış: 10.12"
    g2 = MG.ogr_durumu({"asama": "ogrenme", "kapali_islem": 299, "min_islem": 200, "gercek": 28, "gunluk_hiz": 4.5, "tahmini_varis": "2026-12-12T00:00:00Z",
                        "gunluk_hiz_gercek": 1.2, "tahmini_varis_gercek": "2026-12-10T00:00:00Z", "gercek_kosulu": kosul}, 0, {}, False)
    assert "4,5 sonucu bilinen işlem" in MG.hiz_satiri({"ogr": g2}) and "12.12" in MG.hiz_satiri({"ogr": g2})      # varis etiketliden geliyorsa etiketli hiz


def test_risk_metni_ayardan():
    cfg = {"risk_bantlari": {"aktif": True, "bantlar": [[0.5, 0.005], [0.6, 0.010], [0.7, 0.015]]}}
    assert "%0,5" in PP.risk_metni(cfg) and "%1,5" in PP.risk_metni(cfg)
    assert "küçük bir yüzdesi" in PP.risk_metni(None) and "küçük bir yüzdesi" in PP.risk_metni({"risk_bantlari": {"bantlar": "x"}})


def test_golge_grup_kodlari_turkce_ve_biten_kart_gizli():
    assert PP._grup_tr("PULLBACK_1LEG") == "Tek bacaklı geri çekilme" and PP._grup_tr("DIGER") == "Diğer"
    assert PP._grup_tr("n=3, ort. +0,1 R") == "n=3, ort. +0,1 R"
    assert PP._grup_tr("CANDLE_ENGULF, MA_TREND_FLIP") == "Mum: yutan ailesi, Gösterge: trend dönüşü"
    ozet = {"olcumler": {}, "sira": [], "guncellendi": "2026-12-02T00:00:00+00:00",
            "cevrimdisi": [{"kimlik": "a15", "baslik": "15m + HTF testi", "tamam": True},
                           {"kimlik": "b", "baslik": "sirada", "tamam": False},
                           {"kimlik": "c", "baslik": "sonuclu", "tamam": True, "sonuc": "tamam"}]}
    v = PP.golge_view(ozet, None, NOW)
    assert [r["kimlik"] for r in v["satirlar"]] == ["b"]                           # biten kartlar (sonuclu olsa da) gosterilmez; ozet satirinda sayilir
    assert v["ozet_satiri"].endswith("· 2 iş bitti")


def test_kapanis_kural_eki():
    assert "Çıkış kuralı" in PP._kural_eki(NS(exit_reason="other", setup="T1", side="long"))
    assert PP._kural_eki(NS(exit_reason="stop", setup="T1", side="long")) == "" and PP._kural_eki(object()) == ""


def test_teknik_gereksiz_payload_yok():
    t = PP.teknik_view(health=None, risk_rows=None, budget={"month_used_usd": 1}, tut={"var": True}, pbo=None, ctx=_ctx())
    assert not {"butce", "kayitlar", "dogrulama"} & set(t)


# ------------------------------------------------------------------ Telegram
def test_telegram_yon_uzun_kisa_ve_limit_saati():
    from trader_core import tg_sade as TS
    assert TS.yon_tr("long") == "uzun" and TS.yon_tr("sell") == "kısa" and TS.yon("sell") == "short"
    assert "00:00'a (TSİ)" in TS.limit_doldu(220, 200) and "03:00" not in TS.limit_doldu(220, 200)       # motor gunu TSİ gece yarisi (B2)


def test_telegram_kasa_sifirla_kapanisi_elle_denmez():
    from trader_core import telegram as T
    from trader_core import tg_sade as TS
    bas = datetime(2026, 12, 1, 18, tzinfo=UTC)
    t = NS(exit_reason="manual", exit_ts=datetime(2026, 12, 1, 17, tzinfo=UTC))
    assert T._kapanis_kodu(t, bas) == "kasa_sifirla" and TS.kapanis_neden("kasa_sifirla") == "kasa sıfırlandı"
    assert T._kapanis_kodu(t, None) == "manual" and T._kapanis_kodu(NS(exit_reason="manual", exit_ts=datetime(2026, 12, 2, tzinfo=UTC)), bas) == "manual"


def test_telegram_ml1_okunamadi_satiri_ve_kapi_nedeni():
    from trader_core import telegram as T
    assert T._ml1_satirlari(None, True) == ["ML1: veri okunamadı"] and T._ml1_satirlari(None, False) == ["ML1 kapalı."]
    st = {"entries_open": False, "gate": {"code": "stale_data"}}
    assert T._durum_satiri(st, "", False) == "Yeni işlemler kapalı: piyasa verisi eski."
    assert T._durum_satiri({"entries_open": False, "entries_blocked_reasons": ["day_start_missing"]}, "", False) == \
        "Yeni işlemler kapalı: gün başı bakiyesi bilinmiyor."
    assert T._durum_satiri({"entries_open": False}, "", False) == "Yeni işlemler kapalı."


def test_telegram_haftalik_gunluk_basarisizliginda_da_denenir(tmp_path, monkeypatch):
    from trader_core import telegram as T
    cagri = []
    monkeypatch.setattr(T, "haftalik_gonder", lambda *a: cagri.append(1) or True)
    monkeypatch.setattr(T, "build_report", lambda *a, **k: "x")
    monkeypatch.setattr(T, "report_decision", lambda now, last: ("gonder", "2026-12-06"))
    notifier = NS(send_text=lambda *a, **k: False)
    cfg = NS(var_dir=str(tmp_path))
    assert T.run_report(cfg, notifier, datetime(2026, 12, 6, 20, tzinfo=UTC), sections={}) == "spooled" and cagri == [1]
