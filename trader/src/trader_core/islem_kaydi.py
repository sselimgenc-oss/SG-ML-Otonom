"""Islem kaydi (YALNIZ GUNLUK/KAYIT; karar, boyut, ML kapisi, kol davranisi ETKILENMEZ).

Saatlik canli-durum yayininda `ml/islemler_v1.jsonl`: kapanan her GERCEK islem ve sonuclanan her SANAL (golge) islem icin bir satir.
Kaynaklar salt okunur: defter (v_closed_trades) ve ogrenicinin `sanallar-*.jsonl` dosyalari. Her yayin tum kaynaktan yeniden uretilir
(son MAKS_SATIR satir, cikis zamanina gore); bu yuzden onceki dosyayi okumak/birlestirmek gerekmez.

- `satir_gercek(trade, karar)`, `satir_sanal(sonuc, aday)`, `birlestir(satirlar, maks)`, `jsonl(satirlar)`: SAF (ag/dosya yok); eksik alan -> None, firlatmaz.
- CLI: `python -m trader_core.islem_kaydi --config-dir config --env paper --out <yol>` (atomik).
Sanal satirda cikis fiyati/ucret/funding su an sanallar dosyasinda saklanmaz -> null (yalniz r_net ve neden var).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

SEMA = "islemler_v1"
MAKS_SATIR = 5000
ALANLAR = ("id", "kaynak", "karar_ts", "cikis_ts", "sembol", "tf", "arm_id", "yon", "giris", "cikis", "ilk_stop", "ucret", "funding", "r", "neden")


def _g(o: Any, ad: str) -> Any:
    """Mapping ya da nesne alani; yoksa None."""
    try:
        if isinstance(o, Mapping):
            return o.get(ad)
        return getattr(o, ad, None)
    except Exception:  # noqa: BLE001
        return None


def _sayi(x: Any) -> float | None:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _ts(x: Any) -> str | None:
    if x is None:
        return None
    try:
        return x.isoformat() if hasattr(x, "isoformat") else str(x)
    except Exception:  # noqa: BLE001
        return None


def _s(x: Any) -> str | None:
    return None if x is None else str(x)


def _topla(a: Any, b: Any) -> float | None:
    a, b = _sayi(a), _sayi(b)
    return None if a is None and b is None else (a or 0.0) + (b or 0.0)


def satir_gercek(trade: Any, karar: Any = None) -> dict:
    """Kapanan gercek islem (TradeRecord benzeri) + (ops.) karar kaydi (DecisionRecord benzeri: bar_close_ts, trigger_tf)."""
    return {
        "id": f"g{_g(trade, 'trade_id')}", "kaynak": "gercek",
        "karar_ts": _ts(_g(karar, "bar_close_ts")), "cikis_ts": _ts(_g(trade, "exit_ts")),
        "sembol": _s(_g(trade, "pair")), "tf": _s(_g(karar, "trigger_tf")), "arm_id": _s(_g(trade, "arm_id") or _g(trade, "setup")),
        "yon": _s(_g(trade, "side")), "giris": _sayi(_g(trade, "entry_price")), "cikis": _sayi(_g(trade, "exit_price")),
        "ilk_stop": _sayi(_g(trade, "planned_stop")), "ucret": _topla(_g(trade, "fee_entry"), _g(trade, "fee_exit")),
        "funding": _sayi(_g(trade, "funding_paid")), "r": _sayi(_g(trade, "r_multiple")), "neden": _s(_g(trade, "exit_reason")),
    }


def satir_sanal(sonuc: Mapping, aday: Mapping | None = None) -> dict:
    """Sonuclanan sanal islem: `sonuc` (sanallar-*.jsonl t=sonuc) + ayni sid'li `aday` (entry_ref/stop buradan)."""
    a = aday or {}
    return {
        "id": _s(_g(sonuc, "sid") or _g(sonuc, "k")), "kaynak": "sanal",
        "karar_ts": _ts(_g(sonuc, "decision_ts")), "cikis_ts": _ts(_g(sonuc, "exit_ts")),
        "sembol": _s(_g(sonuc, "pair")), "tf": _s(_g(sonuc, "tf")), "arm_id": _s(_g(sonuc, "arm_id")),
        "yon": _s(_g(sonuc, "side")), "giris": _sayi(_g(a, "entry_ref")), "cikis": _sayi(_g(sonuc, "cikis_fiyat")),
        "ilk_stop": _sayi(_g(a, "stop")), "ucret": _sayi(_g(sonuc, "ucret")), "funding": _sayi(_g(sonuc, "funding")),
        "r": _sayi(_g(sonuc, "r_net")), "neden": _s(_g(sonuc, "exit_reason")),
    }


def birlestir(satirlar: Iterable[Mapping], maks: int = MAKS_SATIR) -> list[dict]:
    """Ayni id tekilleştirilir (sonraki kazanir), cikis zamanina (yoksa karar zamanina) gore eskiden yeniye, son `maks` satir."""
    tekil: dict[str, dict] = {}
    for r in satirlar:
        try:
            d = {k: r.get(k) for k in ALANLAR}
            tekil[str(d["id"])] = d
        except Exception:  # noqa: BLE001
            continue
    out = sorted(tekil.values(), key=lambda d: (d.get("cikis_ts") or d.get("karar_ts") or "", d["id"]))
    return out[-maks:] if maks > 0 else []


def jsonl(satirlar: Sequence[Mapping]) -> str:
    return "".join(json.dumps(r, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n" for r in satirlar)


def sanal_satirlari(jsonl_yollari: Iterable[Path]) -> list[dict]:
    """sanallar-*.jsonl dosyalarindan sonuclanan sanal satirlar (bozuk satir atlanir; t=sonuc ve x var)."""
    adaylar: dict[str, dict] = {}
    sonuclar: list[dict] = []
    for yol in jsonl_yollari:
        try:
            with open(yol, encoding="utf-8") as f:
                for ln in f:
                    try:
                        r = json.loads(ln)
                    except ValueError:
                        continue
                    if not isinstance(r, dict):
                        continue
                    if r.get("t") == "aday" and r.get("sid"):
                        adaylar[r["sid"]] = r
                    elif r.get("t") == "sonuc" and r.get("sid"):
                        sonuclar.append(r)
        except OSError:
            continue
    return [satir_sanal(s, adaylar.get(s["sid"])) for s in sonuclar]


def _atomik_yaz(yol: str | os.PathLike, metin: str) -> None:
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(yol.parent), prefix=yol.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(metin)
        os.replace(tmp, yol)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def uret(config_dir: str | os.PathLike, env: str, environ: Mapping[str, str]) -> list[dict]:
    """Gercek kaynaklari okur; her kaynak bagimsiz (okunamayan atlanir)."""
    from trader_core import gunluk_ozet as G
    from trader_core import panel_data as P
    cdir = Path(config_dir)
    kok = G._kok(cdir, environ)
    try:
        panel = G._json(cdir / "panel.json")
    except (OSError, ValueError):
        panel = {}
    ledger_yol = G._yol(kok, panel.get("ledger_path"), "var/learner/ledger.sqlite")
    satirlar: list[dict] = []
    try:
        led = P.open_ledger_ro(str(ledger_yol), G.BOT)
        try:
            kapanan = led.list_closed_trades(limit=led.LIST_CLOSED_MAX)
            kararlar = {d.id: d for d in led.list_decisions()}
        finally:
            led.close()
        for t in kapanan:
            satirlar.append(satir_gercek(t, kararlar.get(_g(t, "decision_id"))))
    except Exception as e:  # noqa: BLE001
        print(f"UYARI: islem kaydi: defter okunamadi: {type(e).__name__}", file=sys.stderr)
    satirlar += sanal_satirlari(sorted((ledger_yol.parent / "ml1_ogren").glob("sanallar-*.jsonl")))
    return birlestir(satirlar)


def main(argv: Sequence[str] | None = None, *, environ: Mapping[str, str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m trader_core.islem_kaydi", description="Islem kaydi (yalniz gunluk) JSONL cikti.")
    ap.add_argument("--config-dir", default="config")
    ap.add_argument("--env", default="paper")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        _atomik_yaz(args.out, jsonl(uret(args.config_dir, args.env, os.environ if environ is None else environ)))
    except Exception as e:  # noqa: BLE001
        print(f"HATA: islem kaydi uretilemedi: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
