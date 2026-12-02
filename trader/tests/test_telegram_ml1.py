"""Telegram ML1 metinleri (gunluk ozet, haftalik ozet, /ml1) ve sablon bicim taramasi; sayilar panodaki ML1 sekmesiyle AYNI."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from ml1_gorunum_destek import ml1_defter, ogrenme_defteri
from panel_support import NOW
from trader_core import ml1_gorunum as MG
from trader_core import panel_pano as PP
from trader_core import telegram as T
from trader_core import tg_sade as TS

UTC = timezone.utc
PAZAR = datetime(2026, 11, 22, 18, 0, tzinfo=UTC)
DAY = "2026-11-16"


@pytest.fixture()
def cfg(tmp_path):
    ml1_defter(str(tmp_path / "l.sqlite"))
    cd = tmp_path / "config"
    cd.mkdir()
    (cd / "engine.base.json").write_text(json.dumps({"wallet_start": 1000.0}))
    (cd / "engine.paper.json").write_text(json.dumps({"ml1": {"aktif": True}}))
    (tmp_path / "status.json").write_text(json.dumps({
        "mode": "paper", "equity": 915.5, "day_start_equity": 920.0, "entries_open": True, "unrealized_pnl_usd": 3.38,
        "open_positions": [{"pair": "ADA/USDT", "side": "long"}] * 5, "loop_at": NOW.strftime("%Y-%m-%dT%H:%M:%SZ")}))
    return T.TelegramConfig("1:t", 5, str(tmp_path / "tg"), "", str(tmp_path / "status.json"), ledger_path=str(tmp_path / "l.sqlite"),
                            config_dir=str(cd))


def _pano_ml1(cfg):
    from panel_support import Env
    ctx = PP.Ctx(cfg.ledger_path, "learner")
    return PP.ml1_view(ctx, NOW, aktif=True)


def test_gunluk_ozet_haftalik_ve_ml1_sayilari_panodakiyle_ayni(cfg):
    m = _pano_ml1(cfg)
    e = m["eleme"]
    gun = T.build_report(cfg, NOW, DAY, {})
    assert f"ML1 bugün: {e['bugun']['puanlanan']} aday puanladı, {e['bugun']['islem']}{TS.iyelik_belirtme(e['bugun']['islem'])} işleme çevirdi" in gun
    assert "Kasa 915,50 $ · toplam −84,50 $" in gun and "Gerçekleşen 912,12 $ · açık +3,38 $ (5 işlem)" in gun
    ml = T.ml1_metni(cfg, NOW)
    assert f"Bugün: {e['bugun']['puanlanan']} aday, {e['bugun']['gecen']} geçti, {e['bugun']['islem']} işlem" in ml
    assert f"7 gün: {e['7g']['puanlanan']} aday, {e['7g']['gecen']} geçti, {e['7g']['islem']} işlem" in ml
    assert MG.durum_satiri(m) in ml and MG.tf_satiri(m) in ml and "ML1 · eşik 0,60" in ml and len(ml.splitlines()) == 5      # hiz olculemedi: satir yok (K-02)
    assert "Hız" not in ml and "henüz ölçülemedi" not in ml
    assert "Sınav" not in ml and "15" not in ml.replace("0,60", "")
    hf = T.haftalik_metni(cfg, NOW)                                              # ayni defter, ayni `now`
    assert "ML1" not in hf and "Kasa" not in hf and "Kapanan işlem:" not in hf                # D-3: haftalikta ne Kasa ne ML1 satiri
    assert len([x for x in gun.splitlines() if x.startswith("ML1")]) == 1                    # gunlukte tam bir ML1 satiri


def test_haftalik_ozet_ml1_satirlari_kapanan_yokken_de_yazilir(cfg, tmp_path):
    hf = T.haftalik_metni(cfg, datetime(2026, 12, 20, 18, 0, tzinfo=UTC))        # bu hafta kapanan yok, ML1 yok
    assert "Bu hafta kapanan işlem yok." in hf and "ML1" not in hf and "Kasa" not in hf and "Sınav" not in hf


def test_ml1_kapaliysa_tek_satir_ve_defter_yoksa_okunamadi(cfg, tmp_path):
    (tmp_path / "config" / "engine.paper.json").write_text(json.dumps({}))
    assert "ML1 kapalı." in T.build_report(cfg, NOW, DAY, {}) and "ML1 (kapalı)" in T.ml1_metni(cfg, NOW)
    cfg.ledger_path = str(tmp_path / "yok.sqlite")
    with pytest.raises(T.SectionError):
        T.ml1_metni(cfg, NOW)


def test_telegram_sablonlari_bicim_taramasi(cfg, tmp_path):
    """B.1'deki her sablon: kontrol() bos (onek, satir <= 6 / ozet <= 10, yasak iz yok, en cok bir emoji ilk satirda, izinli kume)."""
    metinler = [
        (TS.islem_acildi("Trend geri çekilmesi", "SOL/USDT", "long", 142.3, 250, 139.8, zd="4h", puan=0.63, risk=9), 6),
        (TS.islemler_acildi([("T1", "SOL/USDT", "long", 1.0, 250, 0.9, "4h", 0.63, 9)] * 7), 6),
        (TS.islem_kapandi("x", "SOL/USDT", "long", 9.6, 300, "target", r=1.07, zd="4h", sure="6s 20dk"), 6),
        (TS.islem_kapandi("x", "ETH/USDT", "short", -4.0, 300, "force_exit", setup="DL1@1h", zd="1h", sure="2g 3s", kritik=True), 6),
        (TS.saatlik_ozet(4, 3, 5.2), 6), (TS.limit_uyari(59, 73), 6), (TS.limit_doldu(73, 73), 6),
        (T.build_report(cfg, NOW, DAY, {}), 10), (T.haftalik_metni(cfg, PAZAR), 10), (T.ml1_metni(cfg, NOW), 6),
        (TS.sembol_disi("SOL/USDT", False), 6), (TS.sembol_disi("SOL/USDT", True), 6), (TS.sembol_geri("SOL/USDT"), 6),
        (TS.bot_duzeldi(), 6), (TS.birim_metni("trader-feed.service"), 6), (TS.birim_metni("trader-backup.service"), 6),
        (TS.islem_kontrolu({"sorunlar": ["SOL: panodaki K/Z ile defter 0,40 $ farklı", "ETH: kapanış mesajı gitmemiş"]}), 4),
        (TS.etiketle(T.yardim_metni(True)), 6), (TS.etiketle(T.KALDIRILDI_METNI), 6), (TS.etiketle(T.BILINMEYEN_METNI), 6),
    ]
    for kod in (k for k, e in TS.SAGLIK.items() if e.tg):
        metinler.append((TS.saglik_mesaji(type("A", (), {"code": kod, "fingerprint": f"x|{kod}", "level": "CRIT", "title": "t"})())[1], 6))
    for m, mx in metinler:
        assert m is not None and TS.kontrol(m, mx) == [], (m, TS.kontrol(m, mx))
        assert "UTC" not in m and "ders" not in m.lower() and "karantina" not in m.lower()
    ozet = T.build_report(cfg, NOW, DAY, {})
    assert len(ozet.splitlines()) <= 10 and ozet.splitlines()[0].startswith("[ML] 🌙 Günlük özet")


def test_kontrol_emoji_kurallari():
    assert TS.kontrol("[ML] 🟩 a\nb") == []
    assert "emoji" in TS.kontrol("[ML] 🟩 a\n🔴 b") and "emoji" in TS.kontrol("[ML] a\n🟩 b")          # ilk satir disinda / birden cok
    assert "emoji" in TS.kontrol("[ML] 🛑 a") and "emoji" in TS.kontrol("[ML] ❌ a") and "emoji" in TS.kontrol("[ML] ℹ️ a")  # izinli kume disi
    assert TS.kontrol("[ML] ⚠️ a") == [] and TS.kontrol("[ML] ✅ Düzeldi: x.") == []


def test_health_mesaji_ml1_paket_yok_ve_eski_ml_kodlari_silindi():
    assert "ml_expired" not in TS.SAGLIK and "ml_expiring_1d" not in TS.SAGLIK
    ne, yap, senden, duz, _tg = TS.SAGLIK["ml_no_model"]
    assert ne == "ML1 modeli yüklenemedi." and yap.startswith("Kural adayları atlanıyor") and senden is None and duz == "ML1 modeli yüklendi"
    assert TS.duzeldi(duz) == "[ML] ✅ Düzeldi: ML1 modeli yüklendi."


def test_yazim_duzeltmeleri():
    from trader_core import health as H
    assert "/hepsini_kapat" in H._HEALTH_TR["naked_position"][2] and "/kapat " not in H._HEALTH_TR["naked_position"][2]


def test_ogrenme_asamasi_gunluk_haftalik_ve_ml1_komutu_cokmez(tmp_path):
    """26.11: paket yokken (puansiz) ML1 satirlari 'ogrenme asamasinda' der; /ml1 esik yerine asama yazar; sayilar panodaki ile ayni."""
    ogrenme_defteri(str(tmp_path / "l.sqlite"))
    cd = tmp_path / "config"
    cd.mkdir()
    (cd / "engine.base.json").write_text(json.dumps({"wallet_start": 1000.0}))
    (cd / "engine.paper.json").write_text(json.dumps({"ml1": {"aktif": True}}))
    (tmp_path / "status.json").write_text(json.dumps({"mode": "paper", "equity": 915.5, "day_start_equity": 920.0, "entries_open": True,
                                                      "unrealized_pnl_usd": 0.0, "open_positions": [], "loop_at": NOW.strftime("%Y-%m-%dT%H:%M:%SZ")}))
    cfg = T.TelegramConfig("1:t", 5, str(tmp_path / "tg"), "", str(tmp_path / "status.json"), ledger_path=str(tmp_path / "l.sqlite"), config_dir=str(cd))
    gun = T.build_report(cfg, NOW, DAY, {})
    assert "ML1 öğrenme aşamasında (bugün): 4 aday puanlanmadan geçti, 3'ünü işleme çevirdi" in gun
    assert len([x for x in gun.splitlines() if x.startswith("ML1")]) == 1
    hf = T.haftalik_metni(cfg, NOW)
    assert "ML1" not in hf
    ml = T.ml1_metni(cfg, NOW)
    assert "eşik öğrenme aşaması" in ml and "okunamadı" not in ml


def test_ml1_metni_durum_dosyasindan_asama_ve_son_deneme(cfg, tmp_path):
    d = tmp_path / "learner" / "ml1_ogren"                                   # cfg.var_dir = <tmp>/tg -> kardes dizin
    d.mkdir(parents=True)
    (d / "durum.json").write_text(json.dumps({"asama": "ogrenme", "kapali_islem": 240, "min_islem": 200,
                                              "kapali_islem_tf": {"1h": 100, "4h": 90, "1d": 50},
                                              "son_sinama": {"gecti": False, "neden": "sinama_auc"}}))
    ml = T.ml1_metni(cfg, NOW)
    assert "ML1 öğrenme aşamasında, henüz puan vermiyor: sonucu bilinen işlem 240/200 (son deneme: geçmedi (sinama_auc))" in ml
    assert "Zaman dilimine göre kapanan işlem sayısı: 1 saat 100 · 4 saat 90 · 1 gün 50" in ml


# ----------------------------------------------------------------------------------------------- P2: kalibrasyon satiri + girdi kaymasi uyarisi
def _ozet(tmp_path, blok):
    d = tmp_path / "var" / "learner" / "olcum"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ozet.json").write_text(json.dumps({"sema": 1, "olcumler": {"girdi_kaymasi": blok}}))


def _kayma_rig(tmp_path):
    cfg = T.TelegramConfig("1:t", 5, str(tmp_path / "var" / "tg"), "", str(tmp_path / "status.json"))
    saat = [datetime(2026, 11, 28, 12, 0, tzinfo=UTC)]
    gonderilen = []

    class N:
        kayit = TS.Kayit(tmp_path / "alarm_kaydi.json", lambda: saat[0])

        def send_text(self, text, sev, key, **k):
            gonderilen.append((sev, text, key))
            return True
    return cfg, N(), saat, gonderilen


BLOK = {"sha": "a" * 64, "uyari": True, "asan": ["reg_atr_pct", "vol_ratio"], "en_yuksek": [["reg_atr_pct", 0.41], ["vol_ratio", 0.33], ["vol_20", 0.1]]}


def test_kayma_uyarisi_metni_ve_24_saat_hiz_siniri(tmp_path):
    _ozet(tmp_path, BLOK)
    cfg, n, saat, sent = _kayma_rig(tmp_path)
    assert T.ml1_kayma_bildir(cfg, n, saat[0]) == 1
    assert sent[0][0] == "WARN" and sent[0][1] == ("Model verisi değişmiş: modelin kullandığı 2 veri, eğitildiği dönemdekinden belirgin farklı davranıyor. "
                                                  "Model, eğitildiği döneme benzemeyen veriyle puan veriyor olabilir.")
    assert "PSI" not in sent[0][1] and "reg_atr" not in sent[0][1]                                   # jargon ve ozellik adi yok
    saat[0] += __import__("datetime").timedelta(hours=23)
    assert T.ml1_kayma_bildir(cfg, n, saat[0]) == 0                      # 23 saat: yok
    saat[0] += __import__("datetime").timedelta(hours=2)
    assert T.ml1_kayma_bildir(cfg, n, saat[0]) == 1                      # 25 saat: var
    _ozet(tmp_path, {**BLOK, "sha": "b" * 64})
    assert T.ml1_kayma_bildir(cfg, n, saat[0]) == 1                      # farkli paket: hemen
    assert len(sent) == 3


def test_kayma_uyari_yok_ya_da_blok_yoksa_mesaj_yok(tmp_path):
    cfg, n, saat, sent = _kayma_rig(tmp_path)
    assert T.ml1_kayma_bildir(cfg, n, saat[0]) == 0                      # dosya yok
    _ozet(tmp_path, {**BLOK, "uyari": False, "asan": []})
    assert T.ml1_kayma_bildir(cfg, n, saat[0]) == 0 and sent == []
    assert MG.kayma_uyarisi(None) is None and MG.kayma_uyarisi({"uyari": True, "asan": [], "en_yuksek": []}) is None


def test_kayma_uyarisi_ozellik_sayisi_yazar_adlari_degil():
    b = {"uyari": True, "asan": list("abcd"), "en_yuksek": [["a", 0.9], ["b", 0.8], ["c", 0.7], ["d", 0.6]]}
    assert MG.kayma_uyarisi(b).startswith("Model verisi değişmiş: modelin kullandığı 4 veri")


def test_ml1_metni_kalibrasyon_satiri_7_satira_cikar(cfg, tmp_path):
    d = tmp_path / "var" / "learner" / "ml1_ogren"
    d.mkdir(parents=True)
    (d / "durum.json").write_text(json.dumps({"asama": "suzme", "kapali_islem": 250, "min_islem": 200, "gunluk_hiz": 4.5, "tahmini_varis": "2026-12-14T00:00:00+00:00",
                                              "kalibrasyon": {"n": 37, "min_islem": 100, "ece": None, "ece_maks": 0.1, "gecti": False}}))
    ml = T.ml1_metni(T.TelegramConfig("1:t", 5, str(tmp_path / "var" / "tg"), "", str(tmp_path / "status.json"), ledger_path=cfg.ledger_path, config_dir=cfg.config_dir), NOW)
    assert ml.splitlines()[-1] == "Risk ayarı: her işlemde kasanın %1'i (puana göre ayarlama kapalı); açmak için 37/100 ML1 işlemi gerekiyor" and len(ml.splitlines()) == 7
    assert TS.kontrol(ml, TS.MAX_SATIR + 1) == []


def test_kalibrasyon_satiri_dort_durum_tam_metin():
    def oz(**k):
        return {"ogr": MG.ogr_durumu({"asama": "suzme", "kalibrasyon": k} if k else {"asama": "suzme"}, 0, {}, True)}
    assert MG.kalibrasyon_satiri(oz()) is None
    assert MG.kalibrasyon_satiri({"ogr": MG.ogr_durumu({"asama": "ogrenme", "kalibrasyon": {"n": 5, "min_islem": 100}}, 0, {}, False)}) is None
    assert MG.kalibrasyon_satiri(oz(n=37, min_islem=100, ece=None, ece_maks=0.1, gecti=False)) == "Risk ayarı: her işlemde kasanın %1'i (puana göre ayarlama kapalı); açmak için 37/100 ML1 işlemi gerekiyor"
    assert MG.kalibrasyon_satiri(oz(n=120, min_islem=100, ece=0.14, ece_maks=0.1, gecti=False)) == "Risk ayarı: her işlemde kasanın %1'i (puana göre ayarlama kapalı); puanlar tutmadı (sapma %14, sınır %10)"
    assert MG.kalibrasyon_satiri(oz(n=120, min_islem=100, ece=0.06, ece_maks=0.1, gecti=True)) == "Risk ayarı: puana göre ayarlama açık (puanlar tuttu: 100+ işlem, sapma %6)"


# ----------------------------------------------------------------------------------------------- P2c: kapi uyarisi (haftada bir)
def _kapi_blok(**kw):
    b = {"uyari": True, "ters": True, "kaynak": "sanal", "ret": {"n": 120, "ort_r": 0.12, "kazanma": 0.5}, "kabul": {"n": 90, "ort_r": -0.05, "kazanma": 0.4}}
    b.update(kw)
    return b


def _ozet_kapi(tmp_path, blok):
    d = tmp_path / "var" / "learner" / "olcum"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ozet.json").write_text(json.dumps({"sema": 1, "olcumler": {"kapi_karnesi": blok}}))


def test_18_kapi_uyarisi_bir_mesaj_6_gun_yok_8_gun_var_false_ve_blok_yok_yok(tmp_path):
    from datetime import timedelta
    _ozet_kapi(tmp_path, _kapi_blok())
    cfg, n, saat, sent = _kayma_rig(tmp_path)
    assert T.ml1_kapi_bildir(cfg, n, saat[0]) == 1
    assert sent[0][0] == "WARN" and sent[0][1] == ("Model bazı işlemleri yanlış eliyor olabilir: reddettiği 120 işlem (bot açsaydı) ortalama +0,12 R, "
                                                  "aldığı 90 işlem ortalama −0,05 R getirdi. Otomatik işlem yapılmadı.")
    saat[0] += timedelta(days=6)
    assert T.ml1_kapi_bildir(cfg, n, saat[0]) == 0                       # 6 gun: yok
    saat[0] += timedelta(days=2)
    assert T.ml1_kapi_bildir(cfg, n, saat[0]) == 1                       # 8 gun: var
    assert len(sent) == 2
    _ozet_kapi(tmp_path, _kapi_blok(uyari=False, ters=False))
    saat[0] += timedelta(days=30)
    assert T.ml1_kapi_bildir(cfg, n, saat[0]) == 0                       # uyari False
    (tmp_path / "var" / "learner" / "olcum" / "ozet.json").unlink()
    assert T.ml1_kapi_bildir(cfg, n, saat[0]) == 0 and len(sent) == 2    # blok / dosya yok


def test_kapi_uyarisi_kaynak_kesifse_metinde_kesif():
    m = MG.kapi_uyarisi(_kapi_blok(kaynak="kesif"))
    assert "reddettiği 120 işlem (deneme olarak açılanlar)" in m and "gölge" not in m
    assert MG.kapi_uyarisi(None) is None and MG.kapi_uyarisi({"uyari": True}) is None
