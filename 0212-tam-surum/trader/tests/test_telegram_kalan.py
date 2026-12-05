"""Telegram denetim #2 kalan maddeler: bot durdu metni, saglik kodlari, giden kuyruk kaybi, /rapor hatasi, varsayilan defter yolu."""
import json
import os
from datetime import timedelta
from pathlib import Path

import pytest

from trader_core import telegram as T
from trader_core import tg_sade as TS
from trader_core import gunluk_ozet as G

from test_telegram_impl_smoke import CHAT, Clk, FakeTG, env_for, msg, rig  # noqa: F401


def test_bot_durdu_dogrulanmamis_yeniden_baslatma_iddiasi_yok():
    for t in (TS.bot_durdu(None), TS.bot_durdu(None, "Bot durdu")):
        assert "yeniden başlatma" not in t and t.startswith("[ML] 🔴 Bot durdu")


@pytest.mark.parametrize("kod", ["capital_mismatch", "capital_unverified", "stale_candle", "ledger_write_stale", "backup_stale"])
def test_eksik_saglik_kodlari_kritikte_ozel_cumle(kod):
    class A:
        code, fingerprint, level, title = kod, f"risk_ladder:learner|{kod}", "CRIT", ""
    tur, metin, _ = TS.saglik_mesaji(A())
    assert tur == "alarm" and metin and "genel" not in metin and "ciddi şekilde sorunlu" not in metin
    assert kod not in metin


def test_bilinmeyen_warn_gunluge_yazilir(caplog):
    class A:
        code, fingerprint, level, title = "yok_kod", "yok_kontrol:x|yok_kod", "WARN", ""
    with caplog.at_level("INFO", logger=TS.log.name):
        tur, metin, _ = TS.saglik_mesaji(A())
    assert tur == "sustur" and metin is None and "yok_kontrol" in caplog.text


def test_kayip_metni_sade_ve_yalniz_gerekli_satirlar():
    t = TS.outbox_kayip(eski=2, red=1)
    assert "2 eski bildirim" in t and "1 mesajı kabul etmedi" in t and "kuyruğu dolduğu" not in t
    assert TS.outbox_kayip(dolu=3).count("\n") == 2


def test_eski_info_silinir_sayilir_ve_gunde_bir_bildirilir(rig):
    d, fake, clk = rig, rig.rig.fake, rig.rig.clk
    n = T.TelegramNotifier(d.client, CHAT, d.outbox, clk, lambda s: None)
    fake.fail = [(500, {})] * 20
    n.send_text("eski özet", "INFO", "eski1")
    fake.fail = []
    clk.t += timedelta(hours=25)
    fake.calls.clear()
    d.outbox.drain(d.client, CHAT, lambda s: None)
    assert d.outbox.kayip["eski"] == 1 and fake.sent() == []
    assert d.kayip_bildir() is True
    assert "1 eski bildirim" in fake.sent()[-1]["text"] and d.outbox.kayip == {"eski": 0, "dolu": 0, "red": 0}
    # ayni gun ikinci kayip: yalniz sayac sifirlanir, yeni mesaj yok
    d.outbox.kayip["eski"] = 4
    adet = len(fake.sent())
    assert d.kayip_bildir() is False and len(fake.sent()) == adet and d.outbox.kayip["eski"] == 0
    # ertesi gun yeniden bildirilir
    clk.t += timedelta(days=1)
    d.outbox.kayip["red"] = 1
    assert d.kayip_bildir() is True and "kabul etmedi" in fake.sent()[-1]["text"]


def test_kalici_hata_red_sayilir(rig):
    d, fake = rig, rig.rig.fake
    n = T.TelegramNotifier(d.client, CHAT, d.outbox, rig.rig.clk, lambda s: None)
    fake.fail = [(500, {})] * 20
    n.send_text("x", "CRIT", "k1")
    fake.fail = [(400, {"ok": False, "description": "Bad Request"})]
    d.outbox.drain(d.client, CHAT, lambda s: None)
    assert d.outbox.kayip["red"] == 1 and d.outbox.list() == []


def test_dolu_kuyruk_dususu_sayilir(rig, monkeypatch):
    d, fake = rig, rig.rig.fake
    monkeypatch.setattr(T, "SPOOL_MAX_FILES", 2)
    n = T.TelegramNotifier(d.client, CHAT, d.outbox, rig.rig.clk, lambda s: None)
    fake.fail = [(500, {})] * 50
    for i in range(4):
        n.send_text(f"m{i}", "INFO", f"k{i}")
    assert d.outbox.kayip["dolu"] >= 2 and len(d.outbox.list()) <= 2


def test_rapor_istisnada_okunamadi_yanitlanir(rig):
    d = rig
    def boom():
        raise RuntimeError("sqlite kilitli")
    d.report_fn = boom
    d.process_updates([msg(d, "/rapor", 1)])
    assert d.rig.fake.sent()[-1]["text"].endswith("Okunamadı.")


def test_ml1_istisnada_okunamadi_yanitlanir(rig, monkeypatch):
    d = rig
    monkeypatch.setattr(T, "ml1_metni", lambda *a, **k: (_ for _ in ()).throw(ValueError("x")))
    d.process_updates([msg(d, "/ml1", 1)])
    assert d.rig.fake.sent()[-1]["text"].endswith("Okunamadı.")


def test_kaldirilan_komut_kisa_sade_yanit(rig):
    d = rig
    d.process_updates([msg(d, "/ders", 1)])
    t = d.rig.fake.sent()[-1]["text"]
    assert t == "[ML] Bu komut artık yok. Durum için /ml1 yaz." and len(t.splitlines()) == 1


def test_varsayilan_defter_yolu_uretim_yolu(tmp_path):
    env = {"TELEGRAM_BOT_TOKEN": "1:t", "TELEGRAM_CHAT_ID": "5", "TELEGRAM_VAR_DIR": str(tmp_path / "tg"),
           "TRADER_DATA_ROOT": str(tmp_path)}
    cfg = T.TelegramConfig.from_env(env)
    assert cfg.ledger_path == str(tmp_path / "var" / "learner" / "ledger.sqlite")


def test_report_run_telegram_yardimi_belgeli():
    src = (Path(__file__).resolve().parent.parent / "scripts" / "report_run.py").read_text(encoding="utf-8")
    assert "elle kullanim" in src and "hicbir zamanlayicida yok" in src


def test_gunluk_ozet_kasa_sifirlama_bakiyesini_baslangic_alir(tmp_path):
    from test_gunluk_ozet import NOW, _cfg
    c = _cfg(tmp_path)
    ldir = tmp_path / "root" / "var" / "learner"
    ldir.mkdir(parents=True)
    (ldir / "pano_baslangic.json").write_text(json.dumps({"bakiye": 2000.0}))
    out = tmp_path / "o.json"
    assert G.main(["--config-dir", str(c), "--env", "paper", "--out", str(out)], environ={}, now=NOW) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["kasa"]["baslangic"] == 2000.0
