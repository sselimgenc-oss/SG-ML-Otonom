"""Tek seferlik TAM sifirlama (YALNIZ kagit; config `tam_sifirla: {"id": str, "bakiye": float > 0}`).

`kasa_sifirla` (engine.py) acik pozisyonlari kapatip kasayi yeniden kurar ama defteri SILMEZ. Bu modul daha sert: motor kalkarken, kimligi
(`id`) daha once uygulanmamissa kagit botun butun gecmisini siler ve kasayi `bakiye`ye ceker. Sunucuda elle komut gerekmez: yeni
ayar dagitilinca motor (ve `init-ledger` adimi) bunu kendisi uygular. Ayni kimlik ikinci kez ASLA calismaz (kimlik `var/tam_sifirla.json`
icinde saklanir; bu dosya sifirlamanin kendisi tarafindan silinmez).

Silinenler (var_dir altinda; eski `sifirla_14.sh` betiginin yerini alir):
  - `<bot>/*` (varsayilan `learner/`: kagit defter, state, pozisyonlar, risk kademesi gunlugu, ogrenme/olcum ciktilari, sayaclar)
  - `durum/*`, `rapor/*` (pano/rapor dosyalari)
  - `telegram/*` (`offset.json` HARIC: eski komutlar yeniden islenmesin; `outbox/` icerigi dahil, dizinin kendisi kalir)
  - `veri/`, `vision_raw/`, `gap_report.json|md`
Dokunulmayanlar: canli/testnet dizinleri (`var-live`, `var-testnet`, `shared/live`, `shared/testnet`), ortak `market.sqlite*`/`history`/
`universe`/feed dosyalari (feed ve canli/testnet motoru bunlari acik tutar; silmek onlari bozar), kill/pause dosyalari (bot KILL'de kalir).

Kasa: etkin ayarda `wallet_start = bakiye` olur (yeni defter/kademe gunlugu/broker bu degerle kurulur)."""
from __future__ import annotations

import dataclasses
import json
import logging
import os
import shutil

from pathlib import Path

from .clock import Clock
from .config import EngineConfig
from .errors import ConfigError

log = logging.getLogger("engine.tam_sifirla")

DURUM_DOSYASI = "tam_sifirla.json"          # var_dir altinda; sifirlama bu dosyaya dokunmaz
_TELEGRAM_KORUNAN = ("offset.json",)
_TELEGRAM_OUTBOX = "outbox"
_COCUK_SIL = ("durum", "rapor")             # icerigi silinir, dizin kalir
_DIZIN_SIL = ("veri", "vision_raw")         # dizinin kendisi silinir
_DOSYA_SIL = ("gap_report.json", "gap_report.md")


def durum_yolu(cfg: EngineConfig) -> Path:
    return Path(cfg.var_dir) / DURUM_DOSYASI


def uygulananlar(cfg: EngineConfig) -> list[str]:
    """Daha once uygulanmis kimlikler; dosya yok/bozuksa bos liste."""
    try:
        d = json.loads(durum_yolu(cfg).read_text(encoding="utf-8"))
        ids = d.get("uygulanan")
        return [str(x) for x in ids] if isinstance(ids, list) else []
    except (OSError, ValueError, AttributeError):
        return []


def _rm(p: Path) -> bool:
    """Dosya/sembolik baglanti/dizin siler (sembolik baglantiyi TAKIP ETMEZ); yoksa False."""
    if p.is_symlink() or p.is_file():
        p.unlink()
        return True
    if p.is_dir():
        shutil.rmtree(p)
        return True
    return False


def _cocuklari_sil(d: Path, haric: tuple[str, ...] = ()) -> int:
    n = 0
    if not d.is_dir() or d.is_symlink():
        return 0
    for c in sorted(d.iterdir()):
        if c.name in haric:
            continue
        n += int(_rm(c))
    return n


def _guvenli_var(cfg: EngineConfig) -> None:
    if cfg.mode != "paper":
        raise ConfigError(f"tam_sifirla yalniz mode='paper' ile calisir (mode={cfg.mode!r})")
    ad = Path(cfg.var_dir).name.lower()
    if "live" in ad or "testnet" in ad:
        raise ConfigError(f"tam_sifirla canli/testnet dizinine dokunamaz: {cfg.var_dir!r}")


def sil(cfg: EngineConfig) -> int:
    """Silme adimi (kimlik denetimi YOK; cagiran `uygula`dir). Doner: silinen oge sayisi."""
    _guvenli_var(cfg)
    var = Path(cfg.var_dir)
    n = _cocuklari_sil(var / cfg.bot)
    for ad in _COCUK_SIL:
        n += _cocuklari_sil(var / ad)
    tg = var / "telegram"
    n += _cocuklari_sil(tg, haric=_TELEGRAM_KORUNAN + (_TELEGRAM_OUTBOX,))
    ob = tg / _TELEGRAM_OUTBOX
    if ob.is_dir() and not ob.is_symlink():
        n += _cocuklari_sil(ob)
        (ob / "sent").mkdir(exist_ok=True)         # telegram gonderici bu alt dizini bekler (sifirla_14.sh ile ayni)
    for ad in _DIZIN_SIL:
        n += int(_rm(var / ad))
    for ad in _DOSYA_SIL:
        n += int(_rm(var / ad))
    return n


def _pano_yaz(cfg: EngineConfig, kimlik: str, bakiye: float, t: str) -> None:
    """Pano/rapor taban kasasi (yalniz gosterim; `kasa_sifirla` ile ayni dosya/bicim): `<defter dizini>/pano_baslangic.json`."""
    p = Path(cfg.path("pano_baslangic.json"))
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps({"ts": t, "id": kimlik, "bakiye": bakiye}, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def _durum_yaz(cfg: EngineConfig, ids: list[str], kayit: dict) -> None:
    p = durum_yolu(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps({"uygulanan": ids, "son": kayit}, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def uygula(cfg: EngineConfig, clock: Clock) -> EngineConfig:
    """Motor/`init-ledger` baslangicinda cagrilir. `cfg.tam_sifirla` bos ise cfg aynen doner. Kimlik daha once uygulanmadiysa silme yapilir ve
    kimlik kaydedilir (silme basarisiz olursa istisna yukselir, kimlik KAYDEDILMEZ: sonraki baslangicta yeniden denenir; silme idempotenttir).
    Her durumda etkin ayarda `wallet_start = bakiye` doner."""
    ts = cfg.tam_sifirla
    if not ts:
        return cfg
    _guvenli_var(cfg)
    ids = uygulananlar(cfg)
    if ts["id"] not in ids:
        log.warning("tam_sifirla %s: BASLIYOR (paket: var_dir=%s, bakiye=%.2f)", ts["id"], cfg.var_dir, ts["bakiye"])
        n = sil(cfg)
        t = clock.now().strftime("%Y-%m-%dT%H:%M:%SZ")
        _pano_yaz(cfg, ts["id"], float(ts["bakiye"]), t)
        _durum_yaz(cfg, [*ids, ts["id"]], {"id": ts["id"], "bakiye": float(ts["bakiye"]), "ts": t, "silinen": n})
        log.warning("tam_sifirla %s: tamam (%d oge silindi)", ts["id"], n)
    return dataclasses.replace(cfg, wallet_start=float(ts["bakiye"]))
