"""Olcum kayit defteri (tek modul, tek cikti): "200/300 islemde bakilacak sorular" icin YALNIZ OLCEN kod. Karar vermez (tek istisna: `golge_gercek`
sonucunu ogrenici `agirlik_fn` ile okur ve sanal agirligi yalnizca DUSURUR). Kural dondurma: giris/cikis, tekilleştirme anahtari, model girdileri,
etiket bu modulden etkilenmez.

Cikti yeri TEK: `var/learner/olcum/ozet.json` (+ ham satirlar `satirlar-YYYY-MM.jsonl`, 14 ay). Belge: `docs/inceleme-200.md` (soru, olcum, ne zaman,
onceden yazilmis karar kurali); belge ile `KAYIT` birebir ayni olmak zorunda (`tests/test_olcum_kaydi.py`).
Her olcum `try/except` icindedir: hata motoru dusurmez, `ozet.json`'da o olcumun blogu `durum: "hata"` olur. Saat: yalniz enjekte edilen karar zamani `D`.

Olcum turleri:
  * `islem`: kapanan GERCEK islem basina bir satir (`fn(yon, islem, D) -> dict | None`; None = henuz cozulemedi, saatte bir yeniden denenir; kapanistan
    `VAZGEC_GUN` gun sonra `cozulemedi` yazilir), `ozet_fn(yon, satirlar)` ozet degerlerini uretir.
  * `ozet`: yalniz ozet hesaplar (`fn(yon, D) -> dict`).

Bilinen sinirlama (`iz_kadans`): 1 dk mum deposu 14 gun tutulur; daha uzun suren islemlerde 1 dk veri eksik kalir ve olcum `veri_eksik` yazar (yeniden denenmez).
"""
from __future__ import annotations

import json
import logging
import math
import re
from bisect import bisect_right
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Mapping

import numpy as np
import pandas as pd

from trader_core import risk
from trader_core import signals as S

log = logging.getLogger("engine.olcumler")

ISLEM_BUTCE = 8                  # `islem` turu olcum basina adim basina en cok bu kadar islem denenir
VAZGEC_GUN = 35                  # kapanistan bu kadar gun sonra hala cozulemeyen islem `cozulemedi` yazilip birakilir
SATIR_TAVAN = 2000               # bellekte olcum basina tutulan en yeni satir
SAKLA_AY = 14
YENIDEN_DENE = pd.Timedelta(hours=1)
KIYAS_PENCERE = 500              # `golge_gercek` ozeti en yeni bu kadar cozulmus satirdan
_AD_RE = re.compile(r"^[a-z0-9_]+$")
BANT_MIN_N = 15                  # `kalibrasyon` monotonluk: bu kadar islemi olmayan bant sayilmaz
# Deneme defteri (`docs/deneme-defteri.md`) ile AYNI olmak zorunda (tests/test_deneme_defteri.py). Her yeni kurulum/ayar denemesi once defterde satir olur.
DENEME_SAYISI = 130
TEMIZ_SINAV_BASI = "2026-11-26T17:11:00+00:00"   # bagimsiz (temiz) sinav baslangici: 26.11.2026 sifirlamasindan sonraki ilk karar (defter dogrulamasi belgede)
KAYMA_ESIK = 0.25


# ----------------------------------------------------------------------------------------------------------- kayit
@dataclass(frozen=True)
class Olcum:
    ad: str
    soru: str
    bakis: str                    # "200" | "300" | "canli"
    tur: str                      # "islem" | "ozet"
    fn: Callable
    ozet_fn: Callable | None = None


KAYIT: dict[str, Olcum] = {}


def olcum(ad: str, *, soru: str, bakis: str, tur: str, ozet_fn: Callable | None = None):
    """Dekorator: olcumu `KAYIT`'a ekler. Ayni ad ikinci kez kaydedilirse ValueError."""
    if not _AD_RE.match(ad):
        raise ValueError(f"gecersiz olcum adi: {ad!r}")
    if bakis not in ("200", "300", "canli") or tur not in ("islem", "ozet"):
        raise ValueError(f"gecersiz bakis/tur: {bakis!r}/{tur!r}")

    def _kaydet(fn: Callable) -> Callable:
        if ad in KAYIT:
            raise ValueError(f"olcum zaten kayitli: {ad}")
        KAYIT[ad] = Olcum(ad, soru, bakis, tur, fn, ozet_fn)
        return fn
    return _kaydet


# ----------------------------------------------------------------------------------------------------------- yardimcilar
def _temiz(v: Any) -> Any:
    """JSON'a yazilabilir hale getirir: NaN/inf -> None, numpy/pandas skalerleri -> python."""
    if isinstance(v, dict):
        return {str(k): _temiz(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [_temiz(x) for x in v]
    if isinstance(v, (pd.Timestamp, datetime)):
        return pd.Timestamp(v).isoformat()
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        f = float(v)
        return f if math.isfinite(f) else None
    return v


def _ay(ts) -> str:
    return pd.Timestamp(ts).strftime("%Y-%m")


def _atomik_yaz(path: Path, data: bytes) -> None:
    from .ml1_ogren import _atomik_yaz_bayt
    _atomik_yaz_bayt(path, data)


def _ort(x: list[float]) -> float | None:
    return None if not x else float(sum(x) / len(x))


def _yuvarla(v: float | None, n: int = 6) -> float | None:
    return None if v is None or not math.isfinite(v) else round(float(v), n)


def _ogrenme_cfg(yon) -> Mapping:
    return ((yon.ml1_cfg or {}).get("ogrenme") or {})


# ----------------------------------------------------------------------------------------------------------- yonetici
class OlcumYonetici:
    def __init__(self, dizin, *, now_fn: Callable[[], datetime], ml1_cfg: Mapping | None = None, view=None, ledger=None, ogren=None,
                 maliyet_fn: Callable | None = None, kume_fn: Callable | None = None, trail_atr_fn: Callable[[], float | None] | None = None) -> None:
        self.dir = Path(dizin)
        self.now_fn = now_fn
        self.ml1_cfg: Mapping = ml1_cfg or {}
        self.view, self.ledger, self.ogren = view, ledger, ogren
        self.maliyet_fn, self.kume_fn, self.trail_atr_fn = maliyet_fn, kume_fn, trail_atr_fn
        self._ozet: dict = {"sema": 1, "guncellendi": None, "olcumler": {}}
        self._bitti: dict[str, set[int]] = {}
        self._satir: dict[str, deque] = {}
        self._son_deneme: dict[tuple[str, int], pd.Timestamp] = {}
        self._son_saat: dict[str, pd.Timestamp] = {}
        self._temizlik_gun: str | None = None
        self.hazir = False

    # ------------------------------------------------------------------ dosya
    def _p(self, ad: str) -> Path:
        return self.dir / ad

    def _aylar(self, simdi, n: int) -> list[str]:
        t = pd.Timestamp(simdi)
        return [(t - pd.DateOffset(months=i)).strftime("%Y-%m") for i in range(n)][::-1]

    def baslat(self, simdi: datetime | None = None) -> bool:
        """`ozet.json` ve son 14 ayin satir dosyalarindan bellegi kurar. Firlatmaz. Doner: hazir mi."""
        try:
            simdi = simdi or self.now_fn()
            self._bitti = {ad: set() for ad in KAYIT}
            self._satir = {ad: deque(maxlen=SATIR_TAVAN) for ad in KAYIT}
            try:
                d = json.loads(self._p("ozet.json").read_text(encoding="utf-8"))
                if isinstance(d, dict) and isinstance(d.get("olcumler"), dict):
                    self._ozet = {"sema": 1, "guncellendi": d.get("guncellendi"), "olcumler": d["olcumler"]}
            except (OSError, ValueError):
                pass
            for ay in self._aylar(simdi, SAKLA_AY):
                try:
                    with open(self._p(f"satirlar-{ay}.jsonl"), encoding="utf-8") as f:
                        for ln in f:
                            ln = ln.strip()
                            if not ln:
                                continue
                            try:
                                r = json.loads(ln)
                            except ValueError:
                                continue
                            ad = r.get("olcum")
                            if ad not in self._satir:
                                continue
                            self._satir[ad].append(r)
                            if r.get("trade_id") is not None:
                                self._bitti[ad].add(int(r["trade_id"]))
                except FileNotFoundError:
                    continue
            self.hazir = True
            return True
        except Exception as e:  # noqa: BLE001
            log.error("olcum baslatilamadi: %r", e, exc_info=True)
            return False

    def kaydet(self, ad: str, satir: dict, ts) -> None:
        """Ham olcum satiri ekler (`satirlar-YYYY-MM.jsonl`). `ad` kayitli degilse KeyError."""
        if ad not in KAYIT:
            raise KeyError(ad)
        kayit = _temiz({"olcum": ad, "ts": pd.Timestamp(ts).isoformat(), **satir})
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self._p(f"satirlar-{_ay(ts)}.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(kayit, separators=(",", ":"), allow_nan=False) + "\n")
        self._satir.setdefault(ad, deque(maxlen=SATIR_TAVAN)).append(kayit)
        if kayit.get("trade_id") is not None:
            self._bitti.setdefault(ad, set()).add(int(kayit["trade_id"]))

    def say(self, ad: str, anahtar: str, n: int = 1) -> None:
        """Olcume ait kalici sayac (TEK sayac yeri). Bir sonraki `ozet.json` yazimiyla diske gider. Firlatmaz."""
        try:
            sc = self._ozet.setdefault("olcumler", {}).setdefault(ad, {}).setdefault("sayac", {})
            sc[anahtar] = int(sc.get(anahtar, 0)) + int(n)
        except Exception:  # noqa: BLE001
            pass

    def sayac(self, ad: str) -> dict:
        return dict((self._ozet.get("olcumler", {}).get(ad) or {}).get("sayac") or {})

    def deger(self, ad: str) -> dict | None:
        """Olcumun son ozeti (`ozet.json`'daki blok). Karar veren kod yalniz bunu okur."""
        b = self._ozet.get("olcumler", {}).get(ad)
        return b if isinstance(b, dict) and b.get("guncellendi") else None

    def onceki(self, ad: str) -> dict:
        """Olcumun bir onceki blogundaki DEGERLER (`saatlik` kapaliyken ayni sonucu tekrar vermek icin). Yoksa bos sozluk."""
        b = (self._ozet.get("olcumler", {}) or {}).get(ad)
        if not isinstance(b, dict):
            return {}
        return {k: v for k, v in b.items() if k not in ("guncellendi", "soru", "bakis", "sayac", "hata")}

    def saatlik(self, ad: str, D) -> bool:
        """Pahalı `ozet` olcumleri icin: en cok saatte bir True doner (donerken zamani kaydeder)."""
        t = pd.Timestamp(D)
        son = self._son_saat.get(ad)
        if son is not None and pd.Timestamp(son) <= t < pd.Timestamp(son) + YENIDEN_DENE:
            return False
        self._son_saat[ad] = t
        return True

    # ------------------------------------------------------------------ adim
    def _gercek(self) -> dict[int, dict]:
        return getattr(self.ogren, "gercek", None) or {}

    def _islem_adim(self, o: Olcum, D: datetime) -> bool:
        """Doner: bu adimda bir islemde hata olustu mu."""
        bitti = self._bitti.setdefault(o.ad, set())
        t = pd.Timestamp(D)
        hata = False
        denendi = 0
        for tid, isl in sorted(self._gercek().items(), key=lambda kv: str(kv[1].get("exit_ts"))):
            if denendi >= ISLEM_BUTCE:
                break
            if tid in bitti:
                continue
            son = self._son_deneme.get((o.ad, tid))
            if son is not None and t - son < YENIDEN_DENE:
                continue
            self._son_deneme[(o.ad, tid)] = t
            denendi += 1
            try:
                sonuc = o.fn(self, isl, D)
            except Exception as e:  # noqa: BLE001
                hata = True
                self.say(o.ad, "hata")
                log.warning("olcum %s islem %s hatasi: %r", o.ad, tid, e)
                continue
            if isinstance(sonuc, dict):
                self.kaydet(o.ad, {"trade_id": int(tid), **sonuc}, D)
                self._son_deneme.pop((o.ad, tid), None)
            else:
                try:
                    yas = t - pd.Timestamp(isl.get("exit_ts"))
                except Exception:  # noqa: BLE001
                    yas = pd.Timedelta(0)
                if yas >= pd.Timedelta(days=VAZGEC_GUN):
                    self.kaydet(o.ad, {"trade_id": int(tid), "durum": "cozulemedi"}, D)
                    self._son_deneme.pop((o.ad, tid), None)
        return hata

    def adim(self, D: datetime) -> None:
        """Karar adimi sonunda bir kez. Firlatmaz."""
        if not self.hazir:
            return
        try:
            t = pd.Timestamp(D)
            eski = self._ozet.get("olcumler", {})
            yeni: dict[str, dict] = {}
            for ad, o in KAYIT.items():
                sayac = dict((eski.get(ad) or {}).get("sayac") or {})
                try:
                    hata_var = False
                    if o.tur == "islem":
                        hata_var = self._islem_adim(o, D)
                        satirlar = list(self._satir.get(ad, ()))
                        degerler = o.ozet_fn(self, satirlar) if o.ozet_fn is not None else {}
                        cozulmus = any("durum" not in r for r in satirlar)
                        varsayilan = "ok" if cozulmus else "veri_yok"
                    else:
                        degerler = o.fn(self, D)
                        varsayilan = "ok"
                    degerler = dict(degerler or {})
                    durum = degerler.pop("durum", None) or varsayilan
                    blok = {"durum": "hata" if hata_var else durum, "guncellendi": t.isoformat(), "soru": o.soru, "bakis": o.bakis, "sayac": self.sayac(ad) or sayac, **degerler}
                    if hata_var:
                        blok["hata"] = "islem_hatasi"
                except Exception as e:  # noqa: BLE001
                    self.say(ad, "hata")
                    log.warning("olcum %s hatasi: %r", ad, e)
                    blok = {"durum": "hata", "guncellendi": t.isoformat(), "soru": o.soru, "bakis": o.bakis, "sayac": self.sayac(ad) or sayac,
                            "hata": type(e).__name__}
                yeni[ad] = blok
            self._ozet = {"sema": 1, "guncellendi": t.isoformat(), "olcumler": yeni}
            try:
                _atomik_yaz(self._p("ozet.json"), json.dumps(_temiz(self._ozet), sort_keys=True, indent=1, allow_nan=False).encode("utf-8"))
            except Exception as e:  # noqa: BLE001
                log.error("olcum ozeti yazilamadi: %r", e)
            self._temizle(D)
        except Exception as e:  # noqa: BLE001
            log.error("olcum adimi hatasi: %r", e, exc_info=True)

    def _temizle(self, D) -> None:
        gun = pd.Timestamp(D).strftime("%Y-%m-%d")
        if self._temizlik_gun == gun:
            return
        self._temizlik_gun = gun
        tut = set(self._aylar(D, SAKLA_AY))
        for p in self.dir.glob("satirlar-????-??.jsonl"):
            if p.stem.split("-", 1)[1] not in tut:
                try:
                    p.unlink()
                except OSError:
                    pass


# ----------------------------------------------------------------------------------------------------------- ortak: eski kayit tamamlama
def _tamamla(islem: Mapping, yon) -> dict:
    """Eski alinan kayitlarda (skor/mod/time_stop/trail_atr alanlari yok) eksikleri turetir: mod/time_stop setup'tan, trail_atr = motorun guncel ayari."""
    rec = dict(islem)
    setup = rec.get("setup")
    if rec.get("mod") is None:
        from . import position_manager as PM
        rec["mod"] = PM.exit_mode_of(setup)
    if rec.get("mod") == "target" and rec.get("time_stop") is None:
        from .strategies import arms as AR
        rec["time_stop"] = AR.time_stop_of(setup, rec.get("tf"))
    if rec.get("trail_atr") is None and yon is not None and yon.trail_atr_fn is not None:
        try:
            v = yon.trail_atr_fn()
            rec["trail_atr"] = None if v is None else float(v)
        except Exception:  # noqa: BLE001
            rec["trail_atr"] = None
    rec.setdefault("skor", None)
    return rec


def _gecerli(rec: Mapping) -> bool:
    """Golge/karsi-olgu simulasyonu icin kayit uygun mu (kip, stop/giris referansi, iz kipinde trail_atr)."""
    try:
        if rec.get("mod") not in ("trail", "target"):
            return False
        stop, ref = float(rec["stop"]), float(rec["entry_ref"])
        if not (stop > 0 and ref > 0 and abs(ref - stop) > 0):
            return False
        if rec["mod"] == "trail":
            ta = rec.get("trail_atr")
            return isinstance(ta, (int, float)) and math.isfinite(ta) and ta > 0
        return True
    except (KeyError, TypeError, ValueError):
        return False


# ----------------------------------------------------------------------------------------------------------- P1-a: eksik dakika
@olcum("eksik_dakika_stop", soru="Eksik dakikalar ölçümü bozuyor mu?", bakis="200", tur="ozet")
def _eksik_dakika_stop(yon, D) -> dict:
    sc = yon.sayac("eksik_dakika_stop")
    out = {k: int(sc.get(k, 0)) for k in ("kontrol", "stop", "tasfiye", "veri_yok", "kapanmis", "stop_yok", "hata")}
    n = len(getattr(yon.ogren, "gercek", None) or {})
    out["stop_orani"] = out["stop"] / max(1, n)
    if not any(out[k] for k in ("kontrol", "stop", "tasfiye", "veri_yok", "kapanmis", "stop_yok", "hata")):
        out["durum"] = "veri_yok"
    return out


# ----------------------------------------------------------------------------------------------------------- P1-b: golge-gercek
def _golge_ozet(yon, satirlar: list[dict]) -> dict:
    og = _ogrenme_cfg(yon)
    min_n = int(og.get("kiyas_min_n", 30))
    isaret_min = float(og.get("kiyas_isaret_min", 0.85))
    dr_maks = float(og.get("kiyas_dr_maks", 0.30))
    dusuk = float(og.get("kiyas_dusuk_agirlik", 0.5))
    sanal_agirlik = float(og.get("sanal_agirlik", 1.0))
    coz = [r for r in satirlar if "durum" not in r and r.get("dr") is not None][-KIYAS_PENCERE:]
    n = len(coz)
    mdr = sorted(abs(float(r["dr"])) for r in coz)
    ort_mutlak = _ort(mdr)
    uyum = _ort([1.0 if r.get("y_sanal") == r.get("y_gercek") else 0.0 for r in coz])
    medyan = None if not mdr else float(np.median(mdr))
    ort_dr = _ort([float(r["dr"]) for r in coz])
    bitti = yon._bitti.get("golge_gercek", set())
    bekleyen = sum(1 for tid in (getattr(yon.ogren, "gercek", None) or {}) if tid not in bitti)
    dusur = bool(n >= min_n and ((round(uyum, 9) < isaret_min) or (round(ort_mutlak, 9) > dr_maks)))
    etkin = min(sanal_agirlik, dusuk) if dusur else sanal_agirlik
    return {"n": n, "ort_mutlak_dr": _yuvarla(ort_mutlak), "ort_dr": _yuvarla(ort_dr), "medyan_mutlak_dr": _yuvarla(medyan), "isaret_uyumu": _yuvarla(uyum),
            "bekleyen": bekleyen, "min_n": min_n, "isaret_min": isaret_min, "dr_maks": dr_maks, "agirlik_dusur": dusur, "sanal_agirlik_etkin": float(etkin)}


@olcum("golge_gercek", soru="Sanal (gölge) satırlar gerçek işlemle aynı sonucu veriyor mu?", bakis="200", tur="islem", ozet_fn=_golge_ozet)
def _golge_gercek(yon, islem: dict, D) -> dict | None:
    from . import ml1_sanal as SN
    rec = _tamamla(islem, yon)
    if not _gecerli(rec):
        return {"durum": "uygun_degil"}
    karar = pd.Timestamp(rec["decision_ts"]).to_pydatetime()
    b15, trig, fon = SN.veri_al(yon.view, rec, D, rec["mod"] == "trail")
    res = SN.simule(rec, b15, trig, yon.maliyet_fn(rec["pair"], karar), fon, D)
    if res is None:
        return None
    r_g = float(islem["r_net"])
    return {"k": rec.get("k"), "decision_ts": rec["decision_ts"], "tf": rec["tf"], "arm_id": rec.get("arm_id"), "r_gercek": r_g, "y_gercek": islem.get("y"),
            "neden_gercek": islem.get("exit_reason"), "r_sanal": float(res.r_net), "y_sanal": int(res.y), "neden_sanal": res.exit_reason,
            "kesildi": bool(res.kesildi), "dr": float(res.r_net) - r_g}


# ----------------------------------------------------------------------------------------------------------- P1-c: iz kadansi
_DK = pd.Timedelta(minutes=1)


def kadans_simule(rec: Mapping, b1: pd.DataFrame, trig: pd.DataFrame | None, mal, fonlama, kadans_dk: int) -> dict | None:
    """Karsi-olgu: ayni islem, iz suren stop / zaman cikisi `kadans_dk` dakikada bir (1/5/15) guncellenirse. Saf; `ml1_sanal.simule` ile ayni maliyet/giris/
    ucret/funding formulu. Doner {"r", "neden", "cikis_ts", "kesildi"}; veri bitmis ve ufuk dolmamissa None; 1 dk dizisinde delik varsa {"veri_eksik": True}.
    `b1`: karar D'den itibaren 1 dk `last` mumlari (open/high/low/close; UTC indeks, mum ACILIS zamani); `trig`: iz kipinde tf mumlari (high/low/close/atr_tf/regime)."""
    from . import ml1_sanal as SN
    from trader_core import arm_time as AT
    side = rec["side"]
    long = side == "long"
    sgn = 1.0 if long else -1.0
    D = pd.Timestamp(rec["decision_ts"])
    tfd = pd.Timedelta(AT.arm_tf_delta(rec["tf"]))
    mod, tl = rec["mod"], rec.get("time_stop")
    stop0 = float(rec["stop"])
    tgt = rec.get("target")
    tgt = None if tgt is None or not math.isfinite(float(tgt)) else float(tgt)
    if len(b1) == 0 or b1.index[0] != D:
        return None
    ufuk = pd.Timedelta(days=SN.MAKS_GUN)
    zs_ufuk = mod == "target" and tl is not None and tl * tfd < ufuk
    son = D + (tl * tfd if zs_ufuk else ufuk)
    idx = b1.index
    o, h, lo, c = (b1[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    n = len(idx)
    ep = SN._slip(o[0], "buy" if long else "sell", mal.slip_entry_bps)
    risk_u = risk.loss_at_stop(1.0, float(rec["entry_ref"]), stop0, risk.LOCKED_CFG)
    if not risk_u > 0:
        return None
    xs = "sell" if long else "buy"
    R = abs(ep - stop0)
    tf_kapanis_ns = tf_atr = tf_reg = None
    if mod == "trail":
        if trig is None or len(trig) == 0:
            return None
        tf_kapanis_ns = (trig.index + tfd).as_unit("ns").asi8.tolist()
        tf_atr = trig["atr_tf"].to_numpy(float)
        tf_reg = trig["regime"].tolist()
        trail_atr = float(rec["trail_atr"])
    cur = stop0
    hh = -math.inf if long else math.inf
    bekleyen: str | None = None
    cikis: tuple[float, pd.Timestamp, str, bool] | None = None
    for i in range(n):
        b = idx[i]
        if i > 0 and b - idx[i - 1] != _DK:
            return {"veri_eksik": True}
        if bekleyen is not None:                                              # piyasa cikisi: bu mumun acilisi
            cikis = (SN._slip(o[i], xs, mal.slip_exit_bps), b, bekleyen, False)
            break
        if b >= son:
            break
        gap = (o[i] <= cur) if long else (o[i] >= cur)
        if (lo[i] <= cur) if long else (h[i] >= cur):                         # stop once
            base = o[i] if gap else cur
            cikis = (SN._slip(base, xs, mal.slip_stop_bps), b, "trail_stop" if cur != stop0 else "stop", False)
            break
        if mod == "target" and tgt is not None and ((h[i] >= tgt) if long else (lo[i] <= tgt)):
            base = o[i] if ((o[i] >= tgt) if long else (o[i] <= tgt)) else tgt
            base = min(base, h[i]) if long else max(base, lo[i])
            cikis = (SN._slip(base, xs, mal.slip_exit_bps), b, "target", False)
            break
        hh = max(hh, h[i]) if long else min(hh, lo[i])
        t = b + _DK                                                            # bu mumun kapanisi
        grid = (t.value // 60_000_000_000) % int(kadans_dk) == 0
        if mod == "trail":
            kk = bisect_right(tf_kapanis_ns, t.value) - 1                      # t'ye kadar KAPANMIS son tf mumu
            if kk >= 0:
                if tf_kapanis_ns[kk] == t.value and (t - D) % tfd == pd.Timedelta(0) and t > D and S.regime_flip_exit(side, tf_reg[kk]):
                    bekleyen = "regime_flip"                                   # rejim donusu: her kadansta yalniz tf kapanisinda
                elif grid and not np.isnan(tf_atr[kk]) and ((hh >= ep + S.TRAIL_START_R * R - S.EPS) if long else (hh <= ep - S.TRAIL_START_R * R + S.EPS)):
                    aday = hh - trail_atr * tf_atr[kk] if long else hh + trail_atr * tf_atr[kk]
                    if (aday > cur) if long else (aday < cur):
                        cur = aday                                             # yeni stop sonraki dakikadan gecerli
                        if (cur >= c[i]) if long else (cur <= c[i]):
                            bekleyen = "trail_stop"                            # aday kapanisi asti: sonraki dakika acilisinda piyasa cikisi
        elif grid and tl is not None and t - D >= tl * tfd:
            bekleyen = "time_stop"
        if bekleyen is not None and i + 1 >= n:
            return None                                                        # piyasa cikisi sonraki mumun acilisinda: henuz yok
    if cikis is None:
        if not (idx[-1] + _DK >= son):
            return None
        j = max(int((idx < son).sum()) - 1, 0)
        cikis = (SN._slip(c[j], xs, mal.slip_exit_bps), idx[j] + _DK, "kesildi", True)
    xp, xt, why, kes = cikis
    gross = sgn * (xp - ep)
    ucret = (ep + xp) * mal.taker_fee
    fund = 0.0
    for ts, rate, mark in fonlama:
        ts = pd.Timestamp(ts)
        if D < ts <= xt and ts.hour % 8 == 0 and ts.minute == 0:
            m = mark if mark is not None and math.isfinite(mark) and mark > 0 else ep
            p = m * rate
            fund += p if long else -p
    r = (gross - ucret - fund) / risk_u
    if not math.isfinite(r):
        return None
    return {"r": float(r), "neden": why, "cikis_ts": xt, "kesildi": bool(kes)}


def _iz_ozet_grup(rows: list[dict]) -> dict:
    n = len(rows)
    out: dict[str, Any] = {"n": n}
    for k in (1, 5, 15):
        out[f"ort_r_{k}"] = _yuvarla(_ort([float(r[f"r_{k}"]) for r in rows]))
        out[f"kazanma_{k}"] = _yuvarla(_ort([1.0 if float(r[f"r_{k}"]) > 0 else 0.0 for r in rows]))
    for ad, k in (("1_15", 1), ("5_15", 5)):
        d = [float(r[f"r_{k}"]) - float(r["r_15"]) for r in rows]
        out[f"fark_{ad}"] = _yuvarla(_ort(d))
        t = None
        if n >= 2:
            sd = float(np.std(d, ddof=1))
            if sd > 0:
                t = float(np.mean(d)) / (sd / math.sqrt(n))
        out[f"t_{ad}"] = _yuvarla(t)
    out["zaman_farki"] = sum(1 for r in rows if "time_stop" in (r.get("neden_1"), r.get("neden_5"), r.get("neden_15"))
                             and len({r.get("cikis_1"), r.get("cikis_5"), r.get("cikis_15")}) > 1)
    return out


def _iz_ozet(yon, satirlar: list[dict]) -> dict:
    coz = [r for r in satirlar if "durum" not in r and r.get("r_1") is not None]
    out = {"tumu": _iz_ozet_grup(coz), "veri_eksik": sum(1 for r in satirlar if r.get("durum") == "veri_eksik")}
    for m in ("trail", "target"):
        out[m] = _iz_ozet_grup([r for r in coz if r.get("mod") == m])
    return out


@olcum("iz_kadans", soru="İz süren stop ve zaman çıkışı 1/5/15 dk'da mı güncellenmeli?", bakis="300", tur="islem", ozet_fn=_iz_ozet)
def _iz_kadans(yon, islem: dict, D) -> dict | None:
    from . import ml1_sanal as SN
    rec = _tamamla(islem, yon)
    if not _gecerli(rec):
        return {"durum": "uygun_degil"}
    dec = pd.Timestamp(rec["decision_ts"])
    now = pd.Timestamp(D)
    cikis_g = pd.Timestamp(islem["exit_ts"])
    n = int((min(now - dec, pd.Timedelta(days=SN.MAKS_GUN + 1))) / _DK) + 2
    b1 = yon.view.bars(rec["pair"], "1m", now.to_pydatetime(), n)
    b1 = b1[b1.index >= dec]
    if len(b1) == 0 or b1.index[0] != dec:
        return {"durum": "veri_eksik"}
    ic = b1[b1.index < cikis_g]
    if len(ic) and (ic.index[-1] - dec) / _DK + 1 != len(ic):                  # gercek kapanisa dek 1 dk dizisinde delik
        return {"durum": "veri_eksik"}
    if b1.index[-1] + _DK < cikis_g:
        return None                                                            # veri henuz gercek kapanisa ulasmadi
    _, trig, fon = SN.veri_al(yon.view, rec, D, rec["mod"] == "trail")
    mal = yon.maliyet_fn(rec["pair"], dec.to_pydatetime())
    sonuc = {k: kadans_simule(rec, b1, trig, mal, fon, k) for k in (1, 5, 15)}
    if any(s is not None and s.get("veri_eksik") for s in sonuc.values()):
        return {"durum": "veri_eksik"}
    if any(s is None for s in sonuc.values()):
        return None
    out = {"k": rec.get("k"), "tf": rec["tf"], "arm_id": rec.get("arm_id"), "mod": rec["mod"], "r_gercek": float(islem["r_net"])}
    for k, s in sonuc.items():
        out[f"r_{k}"], out[f"neden_{k}"], out[f"cikis_{k}"] = s["r"], s["neden"], s["cikis_ts"]
    return out


# ----------------------------------------------------------------------------------------------------------- ortak: P2/P2b yardimcilari
def _gercek_temiz(yon) -> list[dict]:
    """Kapanan GERCEK islemler, yalniz temiz sinav doneminden (`decision_ts >= TEMIZ_SINAV_BASI`)."""
    t0 = pd.Timestamp(TEMIZ_SINAV_BASI)
    out = []
    for r in (getattr(yon.ogren, "gercek", None) or {}).values():
        try:
            if pd.Timestamp(r["decision_ts"]) >= t0:
                out.append(r)
        except Exception:  # noqa: BLE001
            continue
    return out


def _etiketli_temiz(yon) -> pd.DataFrame:
    d = yon.ogren.etiketli()
    if len(d) == 0:
        return d
    return d[d["decision_ts"] >= pd.Timestamp(TEMIZ_SINAV_BASI)].reset_index(drop=True)


def _sayi(v) -> bool:
    return isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_)) and math.isfinite(float(v))


def _kesit(rs: list[float]) -> dict:
    """R dizisinden ozet: n, kazanma, ort_r, medyan_r, en_kotu_10, en_iyi_10, kar_faktoru, ort_kazanc_r, ort_kayip_r. Bos: n=0, digerleri None."""
    n = len(rs)
    out: dict[str, Any] = {"n": n, "kazanma": None, "ort_r": None, "medyan_r": None, "en_kotu_10": None, "en_iyi_10": None, "kar_faktoru": None,
                           "ort_kazanc_r": None, "ort_kayip_r": None}
    if n == 0:
        return out
    a = np.sort(np.asarray(rs, float))
    poz, neg = a[a > 0], a[a <= 0]
    out.update({"kazanma": _yuvarla(float((a > 0).mean())), "ort_r": _yuvarla(float(a.mean())), "medyan_r": _yuvarla(float(np.median(a))),
                "ort_kazanc_r": _yuvarla(float(poz.mean())) if len(poz) else None, "ort_kayip_r": _yuvarla(float(neg.mean())) if len(neg) else None})
    if n >= 10:
        k = max(1, n // 10)
        out["en_kotu_10"], out["en_iyi_10"] = _yuvarla(float(a[:k].mean())), _yuvarla(float(a[-k:].mean()))
    neg_toplam = float(np.abs(a[a < 0].sum()))
    out["kar_faktoru"] = _yuvarla(float(poz.sum()) / neg_toplam) if neg_toplam > 0 else None
    return out


# ----------------------------------------------------------------------------------------------------------- P2-b: kalibrasyon karnesi
KUTU_KENAR = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0)


def kalibrasyon_hesapla(p: np.ndarray, y: np.ndarray, r: np.ndarray, bantlar: list[float], *, min_islem: int = 100, ece_maks: float = 0.10) -> dict:
    """Saf hesap (testler dogrudan cagirir). p: ML1 puani, y: 0/1 etiket, r: net R, bantlar: risk bandi esikleri (artan)."""
    p, y, r = np.asarray(p, float), np.asarray(y, float), np.asarray(r, float)
    n = len(p)
    out: dict[str, Any] = {"n": int(n), "min_islem": int(min_islem), "ece_maks": float(ece_maks), "ece": None, "brier": None, "brier_taban": None,
                           "monoton": True, "kutular": [], "bantlar": [], "gecti": False, "risk_bantlari_izin": False}
    if n == 0:
        return out
    brier = float(np.mean((p - y) ** 2))
    taban = float(np.mean((y.mean() - y) ** 2))
    kb = np.searchsorted(np.asarray(KUTU_KENAR[1:-1]), p, side="right")           # p < 0.5 ilk kutuya, p >= 0.9 son kutuya
    ece = 0.0
    for i in range(len(KUTU_KENAR) - 1):
        m = kb == i
        nb = int(m.sum())
        kb_ = {"aralik": [KUTU_KENAR[i], KUTU_KENAR[i + 1]], "n": nb, "ort_p": _yuvarla(float(p[m].mean())) if nb else None,
               "kazanma": _yuvarla(float(y[m].mean())) if nb else None}
        out["kutular"].append(kb_)
        if nb:
            ece += nb / n * abs(float(p[m].mean()) - float(y[m].mean()))
    esik = np.asarray(bantlar, float)
    bi = np.searchsorted(esik, p, side="right") - 1 if len(esik) else np.full(n, -1)
    kaz_bant = []
    for i, e in enumerate(esik):
        m = bi == i
        nb = int(m.sum())
        out["bantlar"].append({"esik": float(e), "n": nb, "ort_p": _yuvarla(float(p[m].mean())) if nb else None,
                               "kazanma": _yuvarla(float(y[m].mean())) if nb else None, "ort_r": _yuvarla(float(r[m].mean())) if nb else None})
        if nb >= BANT_MIN_N:
            kaz_bant.append(float(y[m].mean()))
    out["monoton"] = all(b >= a for a, b in zip(kaz_bant, kaz_bant[1:]))
    out.update({"ece": _yuvarla(ece), "brier": _yuvarla(brier), "brier_taban": _yuvarla(taban)})
    gecti = bool(n >= min_islem and round(ece, 9) <= round(ece_maks, 9) and round(brier, 12) <= round(taban, 12) and out["monoton"])
    out["gecti"] = out["risk_bantlari_izin"] = gecti
    return out


@olcum("kalibrasyon", soru="ML1 puanı gerçekleşen kazanma oranıyla uyuşuyor mu (risk bantları açılabilir mi)?", bakis="canli", tur="ozet")
def _kalibrasyon(yon, D) -> dict:
    rb = (yon.ml1_cfg or {}).get("risk_bantlari") or {}
    min_islem = int(rb.get("min_islem", 100))
    pencere = int(rb.get("kalibrasyon_pencere", 300))
    rows = [r for r in (getattr(yon.ogren, "gercek", None) or {}).values()
            if _sayi(r.get("skor")) and r.get("y") is not None and _sayi(r.get("r_net"))]
    rows.sort(key=lambda r: (str(r.get("exit_ts")), str(r.get("decision_ts"))))
    rows = rows[-pencere:]
    out = kalibrasyon_hesapla(np.array([float(r["skor"]) for r in rows]), np.array([float(r["y"]) for r in rows]), np.array([float(r["r_net"]) for r in rows]),
                              [float(b[0]) for b in (rb.get("bantlar") or [])], min_islem=min_islem, ece_maks=float(rb.get("ece_maks", 0.10)))
    out["pencere"] = pencere
    if not rows:
        out["durum"] = "veri_yok"
    return out


# ----------------------------------------------------------------------------------------------------------- P2-c: girdi kaymasi (PSI)
def psi_hesapla(guncel: np.ndarray, kenar: list[float], oran_ref: list[float]) -> float:
    """PSI: referans kenarlariyla guncel degerler kutulanir; her iki oran `max(., 0.5 / n_guncel)` ile tabanlanir. Sonlu deger yoksa 0."""
    from .ml1_ogren import kutu_oranlari
    v = np.asarray(guncel, float)
    v = v[np.isfinite(v)]
    if len(v) == 0:
        return 0.0
    a = np.maximum(kutu_oranlari(v, np.asarray(kenar, float)), 0.5 / len(v))
    e = np.maximum(np.asarray(oran_ref, float), 0.5 / len(v))
    return float(np.sum((a - e) * np.log(a / e)))


@olcum("girdi_kaymasi", soru="Modelin girdileri eğitim dönemine göre kaydı mı?", bakis="canli", tur="ozet")
def _girdi_kaymasi(yon, D) -> dict:
    from .ml1_ogren import M
    og = yon.ogren
    if og is None or og.asama() == "ogrenme":
        return {"durum": "veri_yok", "neden": "etkin_paket_yok"}
    if not yon.saatlik("girdi_kaymasi", D):
        return yon.onceki("girdi_kaymasi")
    cfg = _ogrenme_cfg(yon)
    esik, pencere, min_n = float(cfg.get("kayma_esik", KAYMA_ESIK)), int(cfg.get("kayma_pencere", 200)), int(cfg.get("kayma_min_n", 50))
    pkg, _ = M.load_package(og.paket_yolu)
    if pkg is None:
        return {"durum": "veri_yok", "neden": "etkin_paket_yok"}
    sha = str(pkg["sha256"])
    ref = og.arsiv_referans(sha)
    if ref is None:
        return {"durum": "veri_yok", "neden": "referans_yok", "sha": sha[:12]}
    vek = og.son_vektorler((pkg.get("train_range") or {}).get("end") or 0)[-pencere:]
    if len(vek) < min_n:
        return {"durum": "veri_yok", "neden": "yetersiz_satir", "sha": sha[:12], "n": len(vek), "min_n": min_n}
    X = np.vstack([v for _, v in vek]).astype(float)
    adlar = M.feature_names()
    psi, nan_orani = {}, {}
    for f, rf in (ref.get("ozellikler") or {}).items():
        if f not in adlar:
            continue
        col = X[:, adlar.index(f)]
        nan_orani[f] = _yuvarla(float(np.mean(~np.isfinite(col))))
        psi[f] = _yuvarla(psi_hesapla(col, rf["kenar"], rf["oran"]))
    en = sorted(psi.items(), key=lambda kv: -(kv[1] or 0.0))[:5]
    asan = sorted(f for f, v in psi.items() if v is not None and v > esik)
    return {"sha": sha[:12], "n": int(len(vek)), "esik": esik, "psi": psi, "nan_orani": nan_orani, "en_yuksek": [[a, b] for a, b in en], "asan": asan,
            "uyari": bool(asan)}


# ----------------------------------------------------------------------------------------------------------- P2b-1: dilimler arasi tekrar
def capraz_hesapla(d: pd.DataFrame) -> dict:
    """Saf hesap. `d`: decision_ts, pair, side, tf, y, r_net. Mevcut olay (`features.events`, DEGISTIRILMEZ) + capraz-dilim yakinlik kenarlari uzerinde union-find."""
    from trader_core import arm_time as AT
    from .ml1_ogren import F
    n = len(d)
    out: dict[str, Any] = {"n_satir": int(n), "n_olay": 0, "n_capraz_olay": 0, "bagimsiz_oran": None, "capraz_cift": 0,
                           "tf_cift": {}, "etiket_uyumu": None, "r_korelasyon": None}
    if n == 0:
        return out
    d = d.reset_index(drop=True)
    ev = F.events(d[["decision_ts", "pair", "side", "tf"]])["event_id"].to_numpy()
    par = list(range(n))

    def bul(a: int) -> int:
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a

    def bagla(a: int, b: int) -> None:
        ra, rb = bul(a), bul(b)
        if ra != rb:
            par[max(ra, rb)] = min(ra, rb)
    ilk: dict = {}
    for i, e in enumerate(ev):
        if e in ilk:
            bagla(i, ilk[e])
        else:
            ilk[e] = i
    out["n_olay"] = len(ilk)
    ts = pd.DatetimeIndex(d["decision_ts"]).as_unit("ns").asi8
    tfs = d["tf"].astype(str).to_numpy()
    delta = {tf: int(AT.arm_tf_delta(tf).total_seconds() * 1e9) for tf in set(tfs)}
    y = d["y"].to_numpy(float)
    r = d["r_net"].to_numpy(float)
    maks = max(delta.values())
    cift_y, cift_r, dagilim = [], [], {}
    for (pair, side), idx in d.groupby(["pair", "side"]).groups.items():
        ix = np.asarray(idx)
        ix = ix[np.argsort(ts[ix], kind="stable")]
        for a_pos, a in enumerate(ix):
            for b in ix[a_pos + 1:]:
                dt = ts[b] - ts[a]
                if dt > maks:
                    break
                if tfs[b] == tfs[a] or dt > max(delta[tfs[a]], delta[tfs[b]]):
                    continue
                bagla(int(a), int(b))
                out["capraz_cift"] += 1
                k = "|".join(sorted((tfs[a], tfs[b]), key=lambda t: delta[t]))
                dagilim[k] = dagilim.get(k, 0) + 1
                cift_y.append((y[a], y[b]))
                cift_r.append((r[a], r[b]))
    out["n_capraz_olay"] = len({bul(i) for i in range(n)})
    out["bagimsiz_oran"] = _yuvarla(out["n_capraz_olay"] / n)
    out["tf_cift"] = dagilim
    if len(cift_y) >= 10:
        out["etiket_uyumu"] = _yuvarla(float(np.mean([a == b for a, b in cift_y])))
        ra, rb = np.array(cift_r, float).T
        ok = np.isfinite(ra) & np.isfinite(rb)
        if ok.sum() >= 10 and ra[ok].std() > 0 and rb[ok].std() > 0:
            out["r_korelasyon"] = _yuvarla(float(np.corrcoef(ra[ok], rb[ok])[0, 1]))
    return out


@olcum("capraz_tf_tekrar", soru="Aynı hareket 1s/4s/1g'de ayrı satır olarak kaç kez sayılıyor; gerçekte kaç bağımsız örnek var?", bakis="200", tur="ozet")
def _capraz_tf_tekrar(yon, D) -> dict:
    if not yon.saatlik("capraz_tf_tekrar", D):
        return yon.onceki("capraz_tf_tekrar")
    d = yon.ogren.etiketli()
    if len(d) == 0:
        return {"durum": "veri_yok"}
    out = capraz_hesapla(d)
    out["gercek"] = capraz_hesapla(d[~d["sanal"].to_numpy(bool)])
    return out


# ----------------------------------------------------------------------------------------------------------- P2b-2: ust dilim / kume baglami
def _baglam_grup(rows: pd.DataFrame, anahtar) -> dict:
    out: dict[str, dict] = {}
    for k, g in rows.groupby(rows["baglam"].map(anahtar), dropna=True):
        r = g["r_net"].to_numpy(float)
        r = r[np.isfinite(r)]
        out[str(k)] = {"n": int(len(g)), "kazanma": _yuvarla(float(g["y"].mean())), "ort_r": _yuvarla(float(r.mean())) if len(r) else None}
    return out


def baglam_ozeti(d: pd.DataFrame) -> dict:
    """Etiketli satirlar (gercek / sanal ayri): `yon_uyum_1g`, `ust_uyum` ve `kume` bazinda n, kazanma, ort_r + ust_uyum farki."""
    out: dict[str, Any] = {}
    for ad, m in (("gercek", ~d["sanal"].to_numpy(bool)), ("sanal", d["sanal"].to_numpy(bool))):
        x = d[m]
        x = x[x["baglam"].map(lambda b: isinstance(b, dict))]
        blok = {"n": int(len(x))}
        for alan in ("yon_uyum_1g", "ust_uyum", "kume"):
            blok[alan] = _baglam_grup(x, lambda b, a=alan: b.get(a)) if len(x) else {}
        u = blok["ust_uyum"]
        blok["ust_uyum_fark"] = None
        if "True" in u and "False" in u and u["True"]["ort_r"] is not None and u["False"]["ort_r"] is not None:
            blok["ust_uyum_fark"] = {"n_uyumlu": u["True"]["n"], "n_uyumsuz": u["False"]["n"], "fark_ort_r": _yuvarla(u["True"]["ort_r"] - u["False"]["ort_r"])}
        out[ad] = blok
    return out


@olcum("baglam_kaydi", soru="Üst dilim yönü ve enstrüman türü sonucu ayırıyor mu (ileride girdi yapılmalı mı)?", bakis="200", tur="ozet")
def _baglam_kaydi(yon, D) -> dict:
    if not yon.saatlik("baglam_kaydi", D):
        return yon.onceki("baglam_kaydi")
    d = yon.ogren.etiketli()
    if len(d) == 0:
        return {"durum": "veri_yok"}
    son = d[d["decision_ts"] >= pd.Timestamp(D) - pd.Timedelta(days=30)]
    dolu = int(son["baglam"].map(lambda b: isinstance(b, dict)).sum())
    out = {"kapsama": {"n": int(len(son)), "dolu": dolu, "oran": _yuvarla(dolu / len(son)) if len(son) else None}}
    out.update(baglam_ozeti(d))
    return out


# ----------------------------------------------------------------------------------------------------------- P2b-3: yalin model (yalniz kuru kiyas)
YALIN_SUTUNLAR = ("tf_1h", "tf_4h", "tf_1d", "side_sign", "stop_dist_atr", "tgt_stop_ratio", "has_target", "reg_trend_align", "reg_atr_pct",
                  "reg_atr_ratio", "vol_ratio", "vol_range_atr", "conf_same_tf", "conf_all_tf", "conf_groups", "conf_opp")


def yalin_matris(X: np.ndarray, adlar: list[str]) -> tuple[np.ndarray, list[str]]:
    """63 sutunlu X'ten 20 sutunlu yalin matris: 4 ust aile (ilgili `grp_*` toplami) + secili sutunlar. Ad bulunamazsa KeyError."""
    from .ml1_ogren import G
    X = np.asarray(X, float)
    ix = {a: i for i, a in enumerate(adlar)}
    cols, names = [], []
    for ua in G.UST_AILE_ADLARI:
        cols.append(sum(X[:, ix["grp_" + g]] for g, u in G.UST_AILE.items() if u == ua))
        names.append("aile_" + ua)
    for a in YALIN_SUTUNLAR:
        cols.append(X[:, ix[a]])
        names.append(a)
    return np.column_stack(cols), names


def _sina_ozet(s: dict) -> dict:
    return {"auc": s.get("auc"), "ll_model": s.get("ll_model"), "ll_taban": s.get("ll_taban"), "gecen_dilim": s.get("gecen_dilim"), "gecti": bool(s.get("gecti")),
            "neden": s.get("neden")}


@olcum("yalin_model", soru="20 girdili yalın model 63 girdili ana modelden daha iyi sınanıyor mu?", bakis="200", tur="ozet")
def _yalin_model(yon, D) -> dict:
    from . import ml1_ogren as OG
    from .ml1_ogren import M
    og = yon.ogren
    if og is None or not og.esik_asildi():
        return {"durum": "veri_yok"}
    onc = yon.onceki("yalin_model")
    if not yon.saatlik("yalin_model", D) or getattr(yon, "_yalin_n", None) == og.n_kapali:
        return onc
    t0 = yon.now_fn()
    d, X = og._tampon()                                        # salt-okur: tampon budanmaz, sayac/durum degismez
    Xs, _ = yalin_matris(X, M.feature_names())
    ortak = {"yari_omur_gun": og.yari_omur, "sanal_agirlik": og.etkin_sanal_agirlik(), "deneme": 1, "ayar": og.sinama_ayar}
    ana, yal = OG.sina(d, X, D, **ortak), OG.sina(d, Xs, D, **ortak)
    yon._yalin_n = og.n_kapali
    a_ana, a_yal = ana.get("auc"), yal.get("auc")
    tar = list(onc.get("tarihce") or [])[-19:] + [[pd.Timestamp(D).isoformat(), int(og.n_kapali), a_ana, a_yal]]
    fark = lambda k: None if ana.get(k) is None or yal.get(k) is None else _yuvarla(float(yal[k]) - float(ana[k]))  # noqa: E731
    return {"n": int(len(d)), "ana": _sina_ozet(ana), "yalin": _sina_ozet(yal), "auc_fark": fark("auc"), "ll_fark": fark("ll_model"), "tarihce": tar,
            "sure_ms": round((yon.now_fn() - t0).total_seconds() * 1000.0, 1)}


# ----------------------------------------------------------------------------------------------------------- P2b-4: R buyuklugu
@olcum("r_buyukluk", soru="Model 'evet' dediği işlemlerde yalnız kazanma oranı değil, R büyüklüğü de iyi mi?", bakis="200", tur="ozet")
def _r_buyukluk(yon, D) -> dict:
    if not yon.saatlik("r_buyukluk", D):
        return yon.onceki("r_buyukluk")
    rows = [r for r in _gercek_temiz(yon) if _sayi(r.get("r_net"))]
    esik = [float(b[0]) for b in (((yon.ml1_cfg or {}).get("risk_bantlari") or {}).get("bantlar") or [])]
    pu = [r for r in rows if _sayi(r.get("skor"))]
    out: dict[str, Any] = {"tumu": _kesit([float(r["r_net"]) for r in rows]), "ml1_puanli": _kesit([float(r["r_net"]) for r in pu]),
                           "ogrenme": _kesit([float(r["r_net"]) for r in rows if not _sayi(r.get("skor"))]), "bantlar": {}}
    for i, e in enumerate(esik):
        ust = esik[i + 1] if i + 1 < len(esik) else math.inf
        out["bantlar"][f"{e:g}"] = _kesit([float(r["r_net"]) for r in pu if e <= float(r["skor"]) < ust])
    m = out["ml1_puanli"]
    out["kazanma_iyi_r_kotu"] = bool(m["n"] >= 50 and m["kazanma"] is not None and m["kazanma"] >= 0.5 and m["ort_r"] is not None and m["ort_r"] <= 0)
    out["temiz_sinav_basi"] = TEMIZ_SINAV_BASI
    if not rows:
        out["durum"] = "veri_yok"
    return out


# ----------------------------------------------------------------------------------------------------------- P2b-5: kutuphane payi + kol karnesi
def _pay(adlar: list[str]) -> dict:
    n = len(adlar)
    out: dict[str, dict] = {}
    for a in sorted(set(adlar)):
        k = adlar.count(a)
        out[a] = {"n": k, "pay": _yuvarla(k / n)}
    return out


def _arm_alanlari(arm_id) -> tuple[str, str, str] | None:
    from .ml1_ogren import G
    try:
        g = G.group(arm_id)
        return G.family(arm_id), g, G.UST_AILE[g]
    except Exception:  # noqa: BLE001
        return None


def pay_hesapla(arm_idler: list) -> dict:
    ks = [x for x in (_arm_alanlari(a) for a in arm_idler) if x is not None]
    n = len(ks)
    out: dict[str, Any] = {"n": n, "aile": {}, "grup": {}, "ust_aile": {}, "en_buyuk": None}
    if n == 0:
        return out
    out["aile"], out["grup"], out["ust_aile"] = (_pay([k[i] for k in ks]) for i in range(3))
    top = max(out["aile"].items(), key=lambda kv: kv[1]["n"])
    out["en_buyuk"] = {"aile": top[0], "pay": top[1]["pay"]}
    return out


@olcum("kutuphane_payi", soru="İşlemler tek kütüphanede mi yığılıyor?", bakis="200", tur="ozet")
def _kutuphane_payi(yon, D) -> dict:
    if not yon.saatlik("kutuphane_payi", D):
        return yon.onceki("kutuphane_payi")
    g = pay_hesapla([r.get("arm_id") for r in _gercek_temiz(yon)])
    d = _etiketli_temiz(yon)
    sn = pay_hesapla(list(d.loc[d["sanal"].to_numpy(bool), "arm_id"])) if len(d) else pay_hesapla([])
    out = {"gercek": g, "sanal": sn, "asim": bool(g["n"] >= 50 and g["en_buyuk"] is not None and g["en_buyuk"]["pay"] > 0.50),
           "en_buyuk": g["en_buyuk"]}
    if g["n"] == 0 and sn["n"] == 0:
        out["durum"] = "veri_yok"
    return out


def kol_hesapla(satirlar: list[tuple[str, float]], deneme_sayisi: int) -> dict:
    """satirlar: (kurulum, net R). Kurulum basina n, ort_r, std_r, t, ust_sinir_90; Bonferroni (tek yonlu alpha = 0.10 / deneme_sayisi)."""
    from statistics import NormalDist
    z_bonf = NormalDist().inv_cdf(1.0 - 0.10 / max(1, int(deneme_sayisi)))
    by: dict[str, list[float]] = {}
    for k, r in satirlar:
        by.setdefault(k, []).append(float(r))
    out: dict[str, Any] = {"deneme_sayisi": int(deneme_sayisi), "z_bonf": _yuvarla(z_bonf), "kurulumlar": {}, "kapatma_adayi": [], "iyi_gorunen_ama_sans": []}
    for k in sorted(by):
        a = np.asarray(by[k], float)
        n = len(a)
        ort = float(a.mean())
        sd = float(a.std(ddof=1)) if n >= 2 else None
        t = ort / (sd / math.sqrt(n)) if sd is not None and sd > 0 else None
        ust = ort + 1.645 * sd / math.sqrt(n) if sd is not None else None
        out["kurulumlar"][k] = {"n": n, "ort_r": _yuvarla(ort), "std_r": _yuvarla(sd), "t": _yuvarla(t), "ust_sinir_90": _yuvarla(ust)}
        if n >= 20 and ust is not None and ust < 0:
            out["kapatma_adayi"].append(k)
        if t is not None and 1.645 < t < z_bonf:
            out["iyi_gorunen_ama_sans"].append(k)
    return out


@olcum("kol_karnesi", soru="Hangi kurulumlar 300'de kapatma adayı?", bakis="300", tur="ozet")
def _kol_karnesi(yon, D) -> dict:
    if not yon.saatlik("kol_karnesi", D):
        return yon.onceki("kol_karnesi")
    from .ml1_ogren import G
    sat = []
    for r in _gercek_temiz(yon):
        if _sayi(r.get("r_net")) and r.get("arm_id"):
            sat.append((G.split_arm_id(str(r["arm_id"]))[0], float(r["r_net"])))
    out = kol_hesapla(sat, DENEME_SAYISI)
    if not sat:
        out["durum"] = "veri_yok"
    return out
