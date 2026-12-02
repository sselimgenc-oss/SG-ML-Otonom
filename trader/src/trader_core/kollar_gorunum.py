"""KOLLAR sekmesi (YALNIZ GOSTERIM, salt okunur): kollarin ana aile bazinda sonuclari.

Uc bolum, her biri ana aileye gore gruplanir (aile = arm_id'de '-' / '@' oncesi):
  gecmis : 2021'den bugune sanal 'acsaydik' hesabi (paketle gelen `veri/kol_gecmis.json`; ortalamalar sum_w ile agirlikli)
  sanal  : son 30 gunun alinmayan (sanal) islemleri; `islem_kaydi.sanal_satirlari` ile ayni kaynak (ayristirma cogaltilmaz)
  gercek : kasa sifirlamadan beri kapanan gercek islemler (`Ctx.closed`: pano filtresi KAPANAN ile ayni)
Okunamayan kaynak yalniz kendi bolumunu `None` yapar (sekmede 'veri yok'); hicbir sey firlatmaz, sayi uydurulmaz.
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import islem_kaydi as IK
from . import tg_sade as TS

GECMIS_YOL = Path(__file__).resolve().parent / "veri" / "kol_gecmis.json"
GECMIS_NOT = "04.2021–11.2026 geçmiş veride 'açsaydık' hesabı, masraflar düşülmüş"
AZ_VERI = 30                      # bundan az islemli kol/aile 'az veri' (tesadufi olabilir)
SANAL_GUN = 30
AILE_SIRA = ("Price action", "Grafik formasyon", "Mum formasyonu", "İndikatör", "İlk kollar")
_ONEK_AILE = {"PA2": "Price action", "GF1": "Grafik formasyon", "MF1": "Mum formasyonu", "IN1": "İndikatör"}
ILK = "İlk kollar"


def aile(arm_id: Any) -> str:
    """arm_id -> ana aile: PA2/GF1/MF1/IN1 oneki; geri kalan her sey 'İlk kollar'."""
    onek = re.split(r"[-@]", str(arm_id or "").strip(), maxsplit=1)[0].upper()
    return _ONEK_AILE.get(onek, ILK)


def _f(x: Any) -> float | None:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _kol_ad(arm_id: str) -> str:
    try:
        return TS.kol_adi(arm_id)
    except Exception:  # noqa: BLE001
        return arm_id


def yuz_dolar(ort_r: float | None, r1: float | None) -> str | None:
    return None if ort_r is None or r1 is None else TS.isaretli(ort_r * 100.0 * r1, 0) + " $"


def _kayit(ad: str, n: int, ort_r: float | None, kazanma: float | None, r1: float | None, **ek: Any) -> dict:
    return {"ad": ad, "n": n, "n_txt": TS.sayi(n, 0), "ort_r": ort_r, "ort_r_txt": None if ort_r is None else TS.isaretli(ort_r, 2),
            "kazanma": None if kazanma is None else round(kazanma), "kazanma_txt": None if kazanma is None else f"%{round(kazanma)}",
            "az_veri": n < AZ_VERI, "yuz_dolar": yuz_dolar(ort_r, r1), **ek}


def _bol(gruplar: dict[str, list[dict]], r1: float | None, gecmis: bool) -> list[dict]:
    """gruplar: aile -> [{arm, n, w (agirlik), r, win}] -> aile kayitlari (ortalamalar w ile agirlikli)."""
    out = []
    for ad in AILE_SIRA:
        arms = gruplar.get(ad)
        if not arms:
            continue
        n = sum(a["n"] for a in arms)
        w = math.fsum(a["w"] for a in arms)
        ort = math.fsum(a["r"] * a["w"] for a in arms if a["r"] is not None) / w if w > 0 else None
        kaz = math.fsum(a["win"] * a["w"] for a in arms if a["win"] is not None) / w * 100.0 if w > 0 else None
        ek: dict[str, Any] = {"arm_sayisi": len(arms)}
        if gecmis:
            ek["pozitif"] = sum(1 for a in arms if a["r"] is not None and a["r"] > 0)
        k = _kayit(ad, n, ort, kaz, r1, **ek)
        k["kollar"] = [_kayit(_kol_ad(a["arm"]), a["n"], a["r"], None if a["win"] is None else a["win"] * 100.0, None)
                       for a in sorted(arms, key=lambda a: (-a["n"], a["arm"]))]
        out.append(k)
    return out


def gecmis_bolumu(r1: float | None, yol: Path | None = None) -> dict | None:
    """Paketle gelen arastirma verisi; yok/bozuksa None."""
    try:
        d = json.loads((yol or GECMIS_YOL).read_text(encoding="utf-8"))
        g: dict[str, list[dict]] = {}
        for r in d["kollar"]:
            n, w = int(r["n"]), float(r["sum_w"])
            g.setdefault(aile(r["arm_id"]), []).append({"arm": str(r["arm_id"]), "n": n, "w": w, "r": float(r["net_r"]), "win": float(r["win_net"])})
        if not g:
            return None
        return {"not": GECMIS_NOT, "aileler": _bol(g, r1, True)}
    except Exception:  # noqa: BLE001
        return None


def _grupla(satirlar: Iterable[tuple[str, float | None, bool | None]]) -> dict[str, dict[str, dict]]:
    """(arm, r, kazandi) -> aile -> arm -> {n, toplam r, r sayisi, kazanan, kazanma sayisi}."""
    g: dict[str, dict[str, dict]] = {}
    for arm, r, kaz in satirlar:
        a = g.setdefault(aile(arm), {}).setdefault(arm, {"n": 0, "rs": 0.0, "rn": 0, "kz": 0, "kn": 0})
        a["n"] += 1
        if r is not None:
            a["rs"] += r
            a["rn"] += 1
        if kaz is not None:
            a["kn"] += 1
            a["kz"] += 1 if kaz else 0
    return g


def _canli_bolum(satirlar: Iterable[tuple[str, float | None, bool | None]], r1: float | None) -> dict | None:
    """Canli satirlar: islem basina esit agirlik (w = islem sayisi; kol ortalamasi = kolun basit ortalamasi)."""
    g = _grupla(satirlar)
    if not g:
        return {"aileler": []}
    gr: dict[str, list[dict]] = {}
    for ad, arms in g.items():
        gr[ad] = [{"arm": arm, "n": a["n"], "w": float(a["n"]),
                   "r": a["rs"] / a["rn"] if a["rn"] else None, "win": a["kz"] / a["kn"] if a["kn"] else None}
                  for arm, a in arms.items()]
    return {"aileler": _bol(gr, r1, False)}


def sanal_bolumu(yollar: Iterable[Path], now: datetime, r1: float | None) -> dict | None:
    """Son 30 gun (cikis zamanina gore) sanal islemler; `islem_kaydi.sanal_satirlari` ile ayni kaynak."""
    try:
        yollar = list(yollar)
        if not yollar:
            return None
        esik = (now - timedelta(days=SANAL_GUN)).isoformat()
        ls = []
        for s in IK.birlestir(IK.sanal_satirlari(yollar), maks=10**9):
            ts = s.get("cikis_ts") or s.get("karar_ts")
            if not ts or not s.get("arm_id") or _utc(ts) < _utc(esik):
                continue
            r = _f(s.get("r"))
            ls.append((str(s["arm_id"]), r, None if r is None else r > 0))
        return _canli_bolum(ls, r1)
    except Exception:  # noqa: BLE001
        return None


def _utc(x: str) -> datetime:
    d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def gercek_bolumu(ctx: Any, r1: float | None) -> dict | None:
    """Kasa sifirlamadan beri kapanan gercek islemler (`ctx.closed` zaten pano filtreli)."""
    try:
        ls = []
        for t in ctx.closed:
            if getattr(t, "exit_ts", None) is None:
                continue
            d = ctx.dec.get(getattr(t, "decision_id", None))
            arm = getattr(t, "arm_id", None) or (getattr(d, "arm_id", None) if d is not None else None) or getattr(t, "setup", None)
            if not arm:
                continue
            arm = str(arm)
            tf = getattr(d, "trigger_tf", None) if d is not None else None
            if "@" not in arm and tf:
                arm = f"{arm}@{tf}"
            r = _f(getattr(t, "r_multiple", None))
            pnl = _f(getattr(t, "realized_pnl", None))
            ls.append((arm, r, (pnl > 0) if pnl is not None else (None if r is None else r > 0)))
        return _canli_bolum(ls, r1)
    except Exception:  # noqa: BLE001
        return None


def bir_r_dolar(status: Mapping | None) -> float | None:
    """1R = gun basi kasa x islem basi risk (status risk_ladder.effective_risk); biri yoksa None."""
    try:
        s = status or {}
        dse = _f(s.get("day_start_equity"))
        er = _f((s.get("risk_ladder") or {}).get("effective_risk"))
        return dse * er if dse and er and dse > 0 and er > 0 else None
    except Exception:  # noqa: BLE001
        return None


def aciklama(r1: float | None) -> str:
    bas = "1R = bir işlemde riske edilen para" + (f" (şu an ≈ {TS.sayi(r1, 0)} $)" if r1 else "") + ". "
    return bas + "+0,10 R üstü iyi, 0 civarı başa baş, −0,10 R altı kasayı eritir. 30 işlemden az olan kollarda sonuç tesadüf olabilir."


def kollar_view(ctx: Any, status: Mapping | None, sanal_yollari: Iterable[Path], now: datetime, gecmis_yol: Path | None = None) -> dict:
    """Pano `kollar` blogu; her bolum bagimsiz (okunamayan = None -> 'veri yok')."""
    r1 = bir_r_dolar(status)
    return {"aciklama": aciklama(r1), "r1": r1, "az_veri_esik": AZ_VERI, "yuz_dolar_var": r1 is not None,
            "gecmis": gecmis_bolumu(r1, gecmis_yol), "sanal": sanal_bolumu(sanal_yollari, now, r1),
            "gercek": gercek_bolumu(ctx, r1) if ctx is not None else None}
