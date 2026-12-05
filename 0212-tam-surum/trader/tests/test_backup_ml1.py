"""P2c E: ML1 ogrenme verisi + model arsivi + etkin/tohum paket + olcum ozeti gunluk yedege girer (`health_backup._copy_ml1`)."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import health_backup as HB  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 11, 28, 3, 10, tzinfo=UTC)


def _ok_db(monkeypatch):
    def fake(kind, bot, src, dest, **kw):
        Path(dest).write_bytes(b"db")
        return {"ok": True, "bytes": 2, "sha256": "x" * 64, "integrity": "ok", "user_version": 1, "max_ids": {}, "positions": 0, "error": None}
    monkeypatch.setattr(HB, "backup_one", fake)


def _veri(var: Path, bot="learner", *, ogren=True) -> dict[str, bytes]:
    root = var / bot
    dosyalar = {
        "ml1_ogren/arsiv/dizin.jsonl": b'{"surum":1}\n',
        "ml1_ogren/arsiv/ml1_package-00001-20261127T000000Z-abcdef123456.json": b'{"paket":1}',
        "ml1_ogren/arsiv/ml1_package-00001-20261127T000000Z-abcdef123456.json.egitim.json": b'{"ref":1}',
        "ml1_ogren/durum.json": b'{"asama":"suzme"}',
        "ml1_ogren/guncellemeler.jsonl": b'{"ts":"x"}\n',
        "ml1_ogren/alinanlar-2026-11.jsonl": b'{"a":1}\n',
        "ml1_ogren/sonuclar-2026-11.jsonl": b'{"s":1}\n',
        "ml1_ogren/sanallar-2026-11.jsonl": b'{"v":1}\n',
        "models/ml1/ml1_package.json": b'{"etkin":1}',
        "ml1_tohum/ml1_tohum_package.json": b'{"tohum":1}',
        "olcum/ozet.json": b'{"olcumler":{}}',
    }
    if not ogren:
        dosyalar = {k: v for k, v in dosyalar.items() if not k.startswith("ml1_ogren/")}
    for rel, b in dosyalar.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)
    return dosyalar


def _calistir(tmp_path, monkeypatch, **kw):
    _ok_db(monkeypatch)
    return HB.run_backup(tmp_path / "bk", tmp_path / "var", 14, now=NOW, free_bytes=lambda: 10 * HB.GIB, **kw)


def test_24_ml1_dosyalari_ayni_goreli_yollarla_bayt_bayt_ve_manifest_ok(tmp_path, monkeypatch):
    dosyalar = _veri(tmp_path / "var")
    rc, m = _calistir(tmp_path, monkeypatch)
    gun = tmp_path / "bk" / "2026-11-28"
    assert rc == HB.EXIT_OK and m["ok"] is True
    for rel, b in dosyalar.items():
        assert (gun / "ml1_learner" / rel).read_bytes() == b, rel
    e = m["files"]["ml1_learner"]
    assert e["ok"] is True and e["dosya"] == "ml1_learner" and e["bytes"] == sum(len(b) for b in dosyalar.values())
    assert e["sha256_dizin"] == hashlib.sha256(dosyalar["ml1_ogren/arsiv/dizin.jsonl"]).hexdigest() and "atlanan" not in e
    assert json.loads((gun / "MANIFEST.json").read_text())["files"]["ml1_learner"]["ok"] is True


def test_25_ml1_ogren_yoksa_girdi_yok_gun_ok(tmp_path, monkeypatch):
    _veri(tmp_path / "var", ogren=False)
    rc, m = _calistir(tmp_path, monkeypatch)
    assert rc == HB.EXIT_OK and m["ok"] is True and "ml1_learner" not in m["files"] and not (tmp_path / "bk" / "2026-11-28" / "ml1_learner").exists()
    assert HB._copy_ml1(tmp_path / "var", "learner", tmp_path / "x") is None


def test_olmayan_kaynak_sessizce_atlanir(tmp_path, monkeypatch):
    d = _veri(tmp_path / "var")
    (tmp_path / "var" / "learner" / "ml1_tohum" / "ml1_tohum_package.json").unlink()
    (tmp_path / "var" / "learner" / "olcum" / "ozet.json").unlink()
    rc, m = _calistir(tmp_path, monkeypatch)
    gun = tmp_path / "bk" / "2026-11-28" / "ml1_learner"
    assert m["ok"] is True and not (gun / "ml1_tohum").exists() and (gun / "models" / "ml1" / "ml1_package.json").exists()


def test_26_kopyalama_hatasi_girdi_ok_false_gun_ok_false_veritabani_yedekleri_alinmis(tmp_path, monkeypatch):
    _veri(tmp_path / "var")
    monkeypatch.setattr(HB, "_copy_ml1", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
    rc, m = _calistir(tmp_path, monkeypatch)
    assert rc == HB.EXIT_FAILED and m["ok"] is False and m["files"]["ml1_learner"]["ok"] is False and m["files"]["ml1_learner"]["error"] == "ml1_copy"
    assert m["files"]["ledger_learner.sqlite"]["ok"] is True and m["files"]["state_learner.sqlite"]["ok"] is True
    assert (tmp_path / "bk" / "2026-11-28" / "ledger_learner.sqlite").exists()


def test_27_boyut_tavani_en_eski_jsonl_aylari_atlanir_arsiv_her_zaman(tmp_path, monkeypatch):
    _veri(tmp_path / "var")
    ogr = tmp_path / "var" / "learner" / "ml1_ogren"
    for ay in ("2026-09", "2026-10", "2026-11"):
        (ogr / f"sonuclar-{ay}.jsonl").write_bytes(b"x" * 400)
        (ogr / f"sanallar-{ay}.jsonl").write_bytes(b"y" * 400)
    monkeypatch.setattr(HB, "ML1_YEDEK_MAKS", 1500)
    rc, m = _calistir(tmp_path, monkeypatch)
    e = m["files"]["ml1_learner"]
    gun = tmp_path / "bk" / "2026-11-28" / "ml1_learner" / "ml1_ogren"
    assert e["ok"] is True and e["atlanan"] and all("2026-09" in a or "2026-10" in a for a in e["atlanan"][:3])
    assert not (gun / "sonuclar-2026-09.jsonl").exists() and (gun / "sonuclar-2026-11.jsonl").exists()
    assert (gun / "arsiv" / "dizin.jsonl").exists() and (gun / "arsiv" / "ml1_package-00001-20261127T000000Z-abcdef123456.json").exists()      # arsiv her zaman
    assert (tmp_path / "bk" / "2026-11-28" / "ml1_learner" / "models" / "ml1" / "ml1_package.json").exists()
    assert e["bytes"] <= 1500 + 3000                                                           # jsonl'ler tavana indi (sabit dosyalar ek)


def test_sembolik_bag_izlenmez(tmp_path, monkeypatch):
    _veri(tmp_path / "var")
    hedef = tmp_path / "sir.txt"
    hedef.write_text("sir")
    (tmp_path / "var" / "learner" / "ml1_ogren" / "alinanlar-2026-10.jsonl").symlink_to(hedef)
    rc, m = _calistir(tmp_path, monkeypatch)
    assert not (tmp_path / "bk" / "2026-11-28" / "ml1_learner" / "ml1_ogren" / "alinanlar-2026-10.jsonl").exists()


def test_28_donus_ml1_alt_dizinli_gunu_siler(tmp_path, monkeypatch):
    _veri(tmp_path / "var")
    root = tmp_path / "bk"
    for g in range(1, 20):
        d = root / f"2026-11-{g:02d}"
        (d / "ml1_learner" / "ml1_ogren").mkdir(parents=True)
        (d / "ml1_learner" / "ml1_ogren" / "durum.json").write_text("{}")
        (d / "MANIFEST.json").write_text(json.dumps({"schema": 1, "created_at": f"2026-11-{g:02d}T03:10:00Z", "host": "x", "ok": True, "files": {}}))
    rc, m = _calistir(tmp_path, monkeypatch)
    kalan = sorted(p.name for p in root.iterdir())
    assert rc == HB.EXIT_OK and len(kalan) == 14 and "2026-11-28" in kalan and "2026-11-01" not in kalan
    assert not (root / "2026-11-01").exists()


def test_birim_dosyasi_aciklamasi_ml1_kapsar():
    t = (ROOT / "deploy" / "trader-backup.service").read_text(encoding="utf-8")
    assert "ML1" in t.splitlines()[1] and "ReadWritePaths" in t
