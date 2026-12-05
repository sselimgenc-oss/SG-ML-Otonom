"""P2-c: model arsivi (paket kopyasi + PSI referansi + dizin), saklama, hata yalitimi, geri donus kaydi."""
from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("pyarrow")

import test_ml1_ogren as TO  # noqa: E402

from trader_engine import ml1_ogren as OG  # noqa: E402
from trader_ml.ml1 import model as M  # noqa: E402

NOW = TO.NOW


def _hazir(tmp_path, *, ogrenilebilir=True, seed=5, **kw):
    og = TO._sinama_ogrenici(tmp_path, TO.SahteDefter(), 240, ogrenilebilir=ogrenilebilir, seed=seed, **kw)
    assert og.topla(NOW) == 240
    return og


def _ark(tmp_path):
    return tmp_path / "og" / "arsiv"


def _paketler(tmp_path):
    return sorted(p for p in _ark(tmp_path).glob("ml1_package-*.json") if not p.name.endswith(".egitim.json"))


def test_yayin_arsivde_paket_kopyasi_referans_ve_dizin_satiri(tmp_path):
    og = _hazir(tmp_path)
    assert og.guncelle(NOW)["sonuc"] == "yazildi"
    (p,) = _paketler(tmp_path)
    assert p.read_bytes() == (tmp_path / "models" / "ml1_package.json").read_bytes()
    got, why = M.load_package(p)
    assert why is None and got["sha256"] in p.name or got["sha256"][:12] in p.name
    ref = json.loads((p.parent / (p.name + ".egitim.json")).read_text())
    assert ref["sha"] == got["sha256"] and ref["surum"] == 1 and ref["n"] > 0 and set(ref["ozellikler"]) <= set(OG.KAYMA_OZELLIKLER) and ref["ozellikler"]
    for f in ref["ozellikler"].values():
        assert len(f["oran"]) == len(f["kenar"]) + 1 and abs(sum(f["oran"]) - 1.0) < 1e-9 and f["kenar"] == sorted(set(f["kenar"]))
    (satir,) = [json.loads(x) for x in (_ark(tmp_path) / "dizin.jsonl").read_text().splitlines()]
    assert satir["surum"] == 1 and satir["sha"] == got["sha256"][:12] and satir["dosya"] == p.name and satir["sinama"]["gecti"] is True
    assert {"n_sonuc", "n_etkin", "sanal_agirlik", "ts"} <= set(satir)
    assert og.arsiv_referans(got["sha256"]) == ref


def test_gecemeyen_kuru_ve_denetim_reddi_arsive_yazmaz(tmp_path, monkeypatch):
    og = _hazir(tmp_path / "a", ogrenilebilir=False, seed=_rastgele())
    assert og.guncelle(NOW)["sonuc"].startswith("reddedildi:sinama_")
    assert not (tmp_path / "a" / "og" / "arsiv").exists()
    og = _hazir(tmp_path / "b", kuru=True)
    assert og.guncelle(NOW)["sonuc"] == "kuru" and not (tmp_path / "b" / "og" / "arsiv").exists()
    og = _hazir(tmp_path / "c")
    monkeypatch.setattr(OG, "denetle", lambda y, e: ("test_reddi", {}))
    assert og.guncelle(NOW)["sonuc"] == "reddedildi:test_reddi" and not (tmp_path / "c" / "og" / "arsiv").exists()


def _rastgele():
    return TO._rastgele_tohum()


def test_saklama_en_yeni_5_cift_dizin_satirlari_silinmez(tmp_path):
    og = _hazir(tmp_path, arsiv_sakla=5)
    for i in range(7):
        og.sonraki_sinama_n = None
        assert og.guncelle(NOW + timedelta(minutes=i))["sonuc"] == "yazildi"
    ps = _paketler(tmp_path)
    assert [p.name.split("-")[1] for p in ps] == ["00003", "00004", "00005", "00006", "00007"]
    assert len(list(_ark(tmp_path).glob("*.egitim.json"))) == 5
    assert len((_ark(tmp_path) / "dizin.jsonl").read_text().splitlines()) == 7


def test_arsiv_hatasi_yayini_geri_almaz(tmp_path):
    og = _hazir(tmp_path)
    (tmp_path / "og").mkdir(exist_ok=True)
    (_ark(tmp_path)).write_text("dosya: dizin degil")               # arsiv dizini acilamaz
    s = og.guncelle(NOW)
    assert s["sonuc"] == "yazildi" and og.sayac["yazildi"] == 1 and og.sayac["arsiv_hata"] == 1
    got, why = M.load_package(tmp_path / "models" / "ml1_package.json")
    assert why is None and og.surum == 1


def test_geri_don_dizine_olay_satiri_yazar(tmp_path):
    og = _hazir(tmp_path)
    og.guncelle(NOW)
    og.geri_don(NOW, "deneme")
    son = [json.loads(x) for x in (_ark(tmp_path) / "dizin.jsonl").read_text().splitlines()][-1]
    assert son["olay"] == "geri_donuldu" and son["neden"] == "deneme" and son["surum"] == 1


def test_dizin_1mb_asinca_en_eski_yaris_atilir(tmp_path, monkeypatch):
    og = _hazir(tmp_path)
    monkeypatch.setattr(OG, "ARSIV_DIZIN_MAKS", 2000)
    for i in range(30):
        og._arsiv_dizin({"ts": str(i), "surum": i, "x": "y" * 100})
    ln = (_ark(tmp_path) / "dizin.jsonl").read_text().splitlines()
    assert 0 < len(ln) < 30 and json.loads(ln[-1])["surum"] == 29
