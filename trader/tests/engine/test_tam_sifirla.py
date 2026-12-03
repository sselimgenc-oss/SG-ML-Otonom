"""Tek seferlik TAM sifirlama (`tam_sifirla` isareti): bir kez calisir, offset.json ve canli/testnet verisini korur, paper disinda reddeder."""
from __future__ import annotations

import dataclasses
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest

from trader_core import ledger as L
from trader_engine import cli, tam_sifirla as TS
from trader_engine.clock import SimClock
from trader_engine.config import _build_tam_sifirla, load_cli_config
from trader_engine.errors import ConfigError

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config"
T0 = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
KIMLIK = "2026-12-03-sifir"


def _w(p: Path, metin: str = "x") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(metin, encoding="utf-8")
    return p


def _cfg(tmp_path: Path, **over):
    cfg = load_cli_config(CONFIG, "learner", "paper")
    return dataclasses.replace(cfg, var_dir=str(tmp_path / "var"), tam_sifirla={"id": KIMLIK, "bakiye": 2000.0},
                               wallet_start=1000.0, **over)


def _doldur(tmp_path: Path) -> dict[str, Path]:
    v = tmp_path / "var"
    d = {
        "defter": _w(v / "learner" / "ledger.sqlite"), "state": _w(v / "learner" / "state.sqlite"),
        "kademe": _w(v / "learner" / "risk_ladder.jsonl"), "ogrenme": _w(v / "learner" / "ml" / "model.bin"),
        "durum": _w(v / "durum" / "rejim.json"), "rapor": _w(v / "rapor" / "gunluk" / "a.md"),
        "tg_audit": _w(v / "telegram" / "audit.jsonl"), "tg_offset": _w(v / "telegram" / "offset.json", '{"offset": 41}'),
        "outbox": _w(v / "telegram" / "outbox" / "m1.json"), "veri": _w(v / "veri" / "haber.json"),
        "vision": _w(v / "vision_raw" / "z.zip"), "gap": _w(v / "gap_report.json"),
        # dokunulmayacaklar
        "market": _w(v / "market.sqlite"), "history": _w(v / "history" / "BTC.feather"),
        "canli_defter": _w(tmp_path / "var-live" / "learner" / "ledger.sqlite"),
        "testnet_defter": _w(tmp_path / "var-testnet" / "learner" / "ledger.sqlite"),
        "paylasimli_canli": _w(tmp_path / "shared" / "live" / "KILL"),
    }
    return d


SILINIR = ("defter", "state", "kademe", "ogrenme", "durum", "rapor", "tg_audit", "outbox", "veri", "vision", "gap")
KALIR = ("tg_offset", "market", "history", "canli_defter", "testnet_defter", "paylasimli_canli")


def test_bir_kez_calisir_ve_ikinci_cagri_dokunmaz(tmp_path):
    f = _doldur(tmp_path)
    cfg = _cfg(tmp_path)
    clock = SimClock(T0)
    out = TS.uygula(cfg, clock)
    assert out.wallet_start == 2000.0
    assert all(not f[k].exists() for k in SILINIR), [k for k in SILINIR if f[k].exists()]
    assert all(f[k].exists() for k in KALIR), [k for k in KALIR if not f[k].exists()]
    assert (tmp_path / "var" / "telegram" / "outbox" / "sent").is_dir()
    assert TS.uygulananlar(cfg) == [KIMLIK]
    kayit = json.loads(TS.durum_yolu(cfg).read_text(encoding="utf-8"))
    assert kayit["son"]["id"] == KIMLIK and kayit["son"]["bakiye"] == 2000.0 and kayit["son"]["ts"] == "2026-12-03T09:00:00Z"
    # pano taban kasasi (yalniz gosterim): kasa_sifirla ile ayni dosya/bicim
    pano = json.loads((tmp_path / "var" / "learner" / "pano_baslangic.json").read_text(encoding="utf-8"))
    assert pano == {"ts": "2026-12-03T09:00:00Z", "id": KIMLIK, "bakiye": 2000.0}
    assert L.kasa_baslangic(cfg.ledger_path) == 2000.0
    # ikinci cagri: yeni dosyalar ve pano dosyasi AYNEN kalir; kasa yine bakiye
    yeni = _w(tmp_path / "var" / "learner" / "ledger.sqlite", "yeni defter")
    out2 = TS.uygula(cfg, clock)
    assert yeni.read_text(encoding="utf-8") == "yeni defter" and out2.wallet_start == 2000.0
    assert TS.uygulananlar(cfg) == [KIMLIK]


def test_yeni_kimlik_yeniden_calisir(tmp_path):
    f = _doldur(tmp_path)
    cfg = _cfg(tmp_path)
    TS.uygula(cfg, SimClock(T0))
    _w(tmp_path / "var" / "learner" / "ledger.sqlite")
    cfg2 = dataclasses.replace(cfg, tam_sifirla={"id": "2026-12-04-yeni", "bakiye": 500.0})
    out = TS.uygula(cfg2, SimClock(T0))
    assert out.wallet_start == 500.0 and not f["defter"].exists()
    assert TS.uygulananlar(cfg) == [KIMLIK, "2026-12-04-yeni"]


def test_isaret_yoksa_hicbir_sey_yapmaz(tmp_path):
    f = _doldur(tmp_path)
    cfg = dataclasses.replace(_cfg(tmp_path), tam_sifirla={})
    out = TS.uygula(cfg, SimClock(T0))
    assert out is cfg and all(p.exists() for p in f.values()) and not TS.durum_yolu(cfg).exists()


def test_silme_basarisiz_olursa_kimlik_kaydedilmez(tmp_path, monkeypatch):
    _doldur(tmp_path)
    cfg = _cfg(tmp_path)

    def boz(c):
        raise OSError("disk")
    monkeypatch.setattr(TS, "sil", boz)
    with pytest.raises(OSError):
        TS.uygula(cfg, SimClock(T0))
    assert TS.uygulananlar(cfg) == []                       # sonraki baslangicta yeniden denenir


@pytest.mark.parametrize("mode,var", [("testnet", "var-testnet"), ("live", "var-live"), ("backtest", "var")])
def test_paper_disinda_reddeder_ve_hicbir_sey_silmez(tmp_path, mode, var):
    f = _doldur(tmp_path)
    cfg = dataclasses.replace(_cfg(tmp_path), mode=mode, var_dir=str(tmp_path / var))
    with pytest.raises(ConfigError):
        TS.uygula(cfg, SimClock(T0))
    assert all(p.exists() for p in f.values())
    assert not TS.durum_yolu(cfg).exists()


@pytest.mark.parametrize("var", ["var-live", "var-testnet"])
def test_paper_modu_olsa_da_canli_testnet_dizinine_dokunmaz(tmp_path, var):
    f = _doldur(tmp_path)
    cfg = dataclasses.replace(_cfg(tmp_path), var_dir=str(tmp_path / var))
    with pytest.raises(ConfigError):
        TS.uygula(cfg, SimClock(T0))
    assert all(p.exists() for p in f.values())


@pytest.mark.parametrize("mode", ["testnet", "live", "backtest"])
def test_config_paper_disinda_tam_sifirla_reddeder(mode):
    with pytest.raises(ConfigError):
        _build_tam_sifirla({"id": KIMLIK, "bakiye": 2000}, mode)


@pytest.mark.parametrize("bozuk", [{"id": KIMLIK}, {"id": "", "bakiye": 1}, {"id": KIMLIK, "bakiye": 0}, {"id": KIMLIK, "bakiye": -5},
                                   {"id": KIMLIK, "bakiye": True}, {"id": KIMLIK, "bakiye": float("nan")}, {"id": KIMLIK, "bakiye": 1, "x": 1},
                                   {"id": "x" * 81, "bakiye": 1}, "2026", [KIMLIK]])
def test_config_bozuk_tam_sifirla_reddedilir(bozuk):
    with pytest.raises(ConfigError):
        _build_tam_sifirla(bozuk, "paper")


def test_gonderilen_ayarlar():
    paper = json.loads((CONFIG / "engine.paper.json").read_text(encoding="utf-8"))
    assert paper["tam_sifirla"] == {"id": KIMLIK, "bakiye": 2000}
    for ad in ("engine.live.json", "engine.testnet.json", "engine.base.json"):
        assert "tam_sifirla" not in json.loads((CONFIG / ad).read_text(encoding="utf-8")), ad
    assert load_cli_config(CONFIG, "learner", "paper").tam_sifirla == {"id": KIMLIK, "bakiye": 2000.0}
    for mod in ("live", "testnet"):
        assert load_cli_config(CONFIG, "learner", mod).tam_sifirla == {}


def test_init_ledger_adimi_uygular_ve_bir_kez(tmp_path, capsys):
    d = tmp_path / "config"
    shutil.copytree(CONFIG, d)
    base = json.loads((d / "engine.base.json").read_text(encoding="utf-8"))
    base["var_dir"] = str(tmp_path / "var")
    (d / "engine.base.json").write_text(json.dumps(base), encoding="utf-8")
    eski = _w(tmp_path / "var" / "learner" / "eski_cikti.json")
    durum = _w(tmp_path / "var" / "durum" / "d.json")
    offset = _w(tmp_path / "var" / "telegram" / "offset.json", '{"offset": 7}')
    canli = _w(tmp_path / "var-live" / "learner" / "ledger.sqlite")
    args = ["init-ledger", "--bot", "learner", "--config-dir", str(d), "--env", "paper"]
    assert cli.main(args) == 0
    assert not eski.exists() and not durum.exists() and offset.exists() and canli.exists()
    assert (tmp_path / "var" / "learner" / "ledger.sqlite").exists()
    tekrar = _w(tmp_path / "var" / "learner" / "tekrar.json")
    assert cli.main(args) == 0
    assert tekrar.exists()                                   # ayni kimlik ikinci kez calismaz
