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
DENEME_SAYISI = 131
TEMIZ_SINAV_BASI = "2026-11-26T20:00:00+00:00"   # bagimsiz (temiz) sinav baslangici: 26.11.2026 sifirlamasindan sonraki ilk karar (defter dogrulamasi belgede)
KAYMA_ESIK = 0.25


# ----------------------------------------------------------------------------------------------------------- kayit
@dataclass(frozen=True)
class Olcum:
    ad: str
    soru: str
    bakis: str                    # "veri" | "canli"
    tur: str                      # "islem" | "ozet"
    fn: Callable
    ozet_fn: Callable | None = None
    baslik: str = ""              # kisa Turkce ad (<= 40 karakter)
    aciklama: str = ""            # ne yaptigi, TEK sade cumle
    karar_noktasi: str = ""       # tetik, kisa metin
    karar_kurali: str = ""        # `docs/inceleme-200.md` hucresiyle BIREBIR ayni metin
    yarar_kurali: str = ""        # "ise yariyor mu"nun onceden yazilmis kurali, tek cumle
    grup: str = ""                # panel ana basligi (GRUPLAR'dan biri)


KAYIT: dict[str, Olcum] = {}
UST_VERI = ("baslik", "aciklama", "karar_noktasi", "karar_kurali", "yarar_kurali", "grup")
GRUPLAR = ("Veri doğruluğu", "ML1 sağlığı", "Alternatif modeller", "Kurulum havuzu", "Kural soruları")
BAKIS_DEGERLERI = ("veri", "canli")
ZAMAN_METNI = {"veri": "veri yetince", "canli": "canlı"}

# Kayit defterinde OLMAYAN arastirma satirlari (belgede "ne zaman" = cevrimdisi); alanlar kayitla ayni + `soru`.
CEVRIMDISI: tuple[dict, ...] = (
    {"kimlik": "cevrimdisi", "soru": "15m + HTF filtresi ve 1h/4h/1d HTF filtreli/filtresiz kıyas (çevrimdışı)",
     "baslik": "15m + HTF testi (çevrimdışı)", "aciklama": "Geçmiş veride 15 dakikalık kurulumun üst zaman dilimi filtresiyle ve filtresiz kıyaslanması.",
     "karar_noktasi": "çevrimdışı araştırma sırası geldiğinde",
     "karar_kurali": "≥ 100 işlem tabanı ve net beklentinin %95 GA alt sınırı > 0 ve aynı kurulumun 1s sonucuyla farkın %95 GA alt sınırı > 0. Tutmazsa 15m kalıcı kapanır.",
     "yarar_kurali": "Evet = kural tutar; hayır = tutmaz (15m kalıcı kapanır); aksi halde henüz bilinmiyor.",
     "grup": "Kural soruları", "tamam": True, "sonuc": "15m kalıcı kapalı; HTF filtresi önerilmez (28.11 çevrimdışı test)"},
)
BIRLESIK_KURAL = ("Tekilleştirme anahtarı, model girdileri ve etiket (`capraz_tf_tekrar`, `baglam_kaydi`, `r_buyukluk`, `yalin_model`): hiçbiri ilgili ölçüm 'öner' "
                  "demeden değişmez; her değişiklik deneme defterine yazılır, sınav sayacı sıfırlanmaz.")
BIRLESIK_NOT = ("Olay başına gölge adayı artık rastgele seçilir (`cekilis`): en yüksek puanlı reddedileni seçmek ret kümesini iyimser yanlı yapıyordu; rastgele seçim "
                "`kapi_karnesi`, `havuz_seyri` ve `kesif.golge_sapma` kıyaslarını yansız kılar.")


def olcum(ad: str, *, soru: str, bakis: str, tur: str, ozet_fn: Callable | None = None, baslik: str = "", aciklama: str = "", karar_noktasi: str = "",
          karar_kurali: str = "", yarar_kurali: str = "", grup: str = ""):
    """Dekorator: olcumu `KAYIT`'a ekler. Ayni ad ikinci kez kaydedilirse, ust veri (baslik/aciklama/karar_noktasi/karar_kurali/yarar_kurali) eksikse ValueError."""
    if not _AD_RE.match(ad):
        raise ValueError(f"gecersiz olcum adi: {ad!r}")
    if bakis not in BAKIS_DEGERLERI or tur not in ("islem", "ozet"):
        raise ValueError(f"gecersiz bakis/tur: {bakis!r}/{tur!r}")
    ust = {"baslik": baslik, "aciklama": aciklama, "karar_noktasi": karar_noktasi, "karar_kurali": karar_kurali, "yarar_kurali": yarar_kurali, "grup": grup}
    bos = [k for k, v in ust.items() if not isinstance(v, str) or not v.strip()]
    if bos:
        raise ValueError(f"olcum ust verisi eksik: {ad}: {bos}")
    if grup not in GRUPLAR:
        raise ValueError(f"olcum grubu gecersiz: {ad}: {grup!r}")
    if len(baslik) > 40:
        raise ValueError(f"olcum basligi 40 karakteri asiyor: {ad}")

    def _kaydet(fn: Callable) -> Callable:
        if ad in KAYIT:
            raise ValueError(f"olcum zaten kayitli: {ad}")
        KAYIT[ad] = Olcum(ad, soru, bakis, tur, fn, ozet_fn, **ust)
        return fn
    return _kaydet


def _hucre(t: str) -> str:
    return str(t).replace("|", "\\|")


def belge_tablosu() -> str:
    """`docs/inceleme-200.md` tablosu (elle yazilmaz): `KAYIT` sirasiyla olcum basina TEK satir + `CEVRIMDISI` + bos satir + `BIRLESIK_KURAL`."""
    satir = ["| soru | ölçüm | grup | ne zaman | karar kuralı (önceden yazıldı) |", "|---|---|---|---|---|"]
    for ad, o in KAYIT.items():
        satir.append(f"| {_hucre(o.soru)} | `{ad}` | {o.grup} | {ZAMAN_METNI[o.bakis]} | {_hucre(o.karar_kurali)} |")
    for c in CEVRIMDISI:
        satir.append(f"| {_hucre(c['soru'])} | `{c['kimlik']}` | {c['grup']} | çevrimdışı | {_hucre(c['karar_kurali'])} |")
    return "\n".join(satir) + "\n\n" + BIRLESIK_KURAL + "\n\n" + BIRLESIK_NOT + "\n"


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


def _ilerleme_temiz(v) -> dict | None:
    if not isinstance(v, Mapping) or v.get("n") is None or not v.get("hedef"):
        return None
    return {"n": int(v["n"]), "hedef": int(v["hedef"]), "birim": str(v.get("birim") or "etiketli")}


def _ogrenme_cfg(yon) -> Mapping:
    return ((yon.ml1_cfg or {}).get("ogrenme") or {})


# ----------------------------------------------------------------------------------------------------------- K: karar yardimcilari (saf)
Z_GA = 1.96                      # %95 (tekrarlı bakisa karsi temkinli)
N_TABAN = 30                     # bunun altinda her karar `bekle`


def _ga_dict(n: int, ort, se, alt, ust, karar: str, n_gerekli) -> dict:
    return {"n": int(n), "ort": _yuvarla(ort), "se": _yuvarla(se), "alt": _yuvarla(alt), "ust": _yuvarla(ust), "karar": karar, "n_gerekli": n_gerekli}


def _n_gerekli(n: int, se: float | None, esik: float, z: float) -> int | None:
    """GA yari genisligi `esik/2`'ye inince karar kesin cikar: n * (z*se / (esik/2))^2."""
    if n < 2 or se is None or not math.isfinite(se) or esik <= 0:
        return None
    return int(math.ceil(n * (z * se / (esik / 2.0)) ** 2))


def ort_karari(x, *, esik: float, z: float = Z_GA) -> dict:
    """Tek orneklem ortalamasi. `oner`: alt > 0 ve ort >= esik; `kapat`: ust < esik; aksi `bekle` (n < N_TABAN: her zaman `bekle`)."""
    a = np.asarray([v for v in x if v is not None and math.isfinite(float(v))], float)
    n = int(len(a))
    if n == 0:
        return _ga_dict(0, None, None, None, None, "bekle", None)
    ort = float(a.mean())
    if n < 2:
        return _ga_dict(n, ort, None, None, None, "bekle", None)
    se = float(a.std(ddof=1)) / math.sqrt(n)
    alt, ust = ort - z * se, ort + z * se
    karar = "bekle"
    if n >= N_TABAN:
        karar = "oner" if (alt > 0 and ort >= esik) else ("kapat" if ust < esik else "bekle")
    return _ga_dict(n, ort, se, alt, ust, karar, _n_gerekli(n, se, esik, z))


def fark_karari(a, b, *, esik: float, z: float = Z_GA) -> dict:
    """Iki bagimsiz grup, Welch (`fark = ort(a) - ort(b)`); alanlar `ort_karari` ile ayni; `n` = kucuk grubun n'si; `n_gerekli` kucuk grup icin."""
    xa = np.asarray([v for v in a if v is not None and math.isfinite(float(v))], float)
    xb = np.asarray([v for v in b if v is not None and math.isfinite(float(v))], float)
    na, nb = int(len(xa)), int(len(xb))
    n = min(na, nb)
    if n == 0:
        return _ga_dict(0, None, None, None, None, "bekle", None)
    fark = float(xa.mean() - xb.mean())
    if n < 2:
        return _ga_dict(n, fark, None, None, None, "bekle", None)
    se = math.sqrt(float(xa.var(ddof=1)) / na + float(xb.var(ddof=1)) / nb)
    alt, ust = fark - z * se, fark + z * se
    karar = "bekle"
    if n >= N_TABAN:
        karar = "oner" if (alt > 0 and fark >= esik) else ("kapat" if ust < esik else "bekle")
    return _ga_dict(n, fark, se, alt, ust, karar, _n_gerekli(n, se, esik, z))


def wilson(k: int, n: int, z: float = Z_GA) -> tuple[float, float, float]:
    """(p, alt, ust) Wilson araligi."""
    p = k / n
    d = 1.0 + z * z / n
    c = (p + z * z / (2.0 * n)) / d
    h = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def oran_karari(k: int, n: int, *, esik: float, z: float = Z_GA, kapat_esik: float | None = None) -> dict:
    """Wilson. `oner`: alt > esik; `kapat`: ust < (kapat_esik ya da esik). `n_gerekli`: Wilson yari genisligi <= 0,05 olan n (kapali formul)."""
    n, k = int(n), int(k)
    if n <= 0:
        return _ga_dict(0, None, None, None, None, "bekle", None)
    k = min(max(k, 0), n)
    p, alt, ust = wilson(k, n, z)
    pk = min(max(p, 0.1), 0.9)
    karar = "bekle"
    if n >= N_TABAN:
        ke = esik if kapat_esik is None else kapat_esik
        karar = "oner" if alt > esik else ("kapat" if ust < ke else "bekle")
    return _ga_dict(n, p, math.sqrt(p * (1 - p) / n), alt, ust, karar, int(math.ceil(z * z * pk * (1 - pk) / 0.05 ** 2)))


def auc_fark_karari(fark, se0, *, n: int, z: float = 1.645) -> dict:
    """Ayni satirlarda iki modelin AUC farki; temkinli SE = sqrt(2)*se0 (`se0` = sinavin bilgisiz-model SE'si). `oner`: fark >= z*sqrt(2)*se0; `kapat`: fark <= -z*sqrt(2)*se0."""
    if fark is None or se0 is None or not math.isfinite(float(fark)) or not math.isfinite(float(se0)) or se0 <= 0:
        return _ga_dict(int(n), fark, se0, None, None, "bekle", None)
    marj = z * math.sqrt(2.0) * float(se0)
    karar = "bekle"
    if n >= N_TABAN:
        karar = "oner" if fark >= marj else ("kapat" if fark <= -marj else "bekle")
    d = _ga_dict(n, fark, math.sqrt(2.0) * float(se0), float(fark) - marj, float(fark) + marj, karar, int(math.ceil(n * (marj / 0.03) ** 2)))
    d["marj"] = _yuvarla(marj)
    return d


YARAR = {"oner": "evet", "kapat": "hayir"}


def ilerleme_of(k: Mapping | None, birim: str, n: int | None = None) -> dict | None:
    """Varsayilan ilerleme: {n, hedef (= n_gerekli, en az N_TABAN), birim}; karar != bekle -> hedef = n (%100)."""
    if not isinstance(k, Mapping):
        return None
    nn = int(k.get("n") if n is None else n)
    if k.get("karar") != "bekle":
        return {"n": nn, "hedef": max(nn, 1), "birim": birim}
    g = k.get("n_gerekli")
    return {"n": nn, "hedef": max(int(g) if g is not None else N_TABAN, N_TABAN), "birim": birim}


# ----------------------------------------------------------------------------------------------------------- yonetici
class OlcumYonetici:
    def __init__(self, dizin, *, now_fn: Callable[[], datetime], ml1_cfg: Mapping | None = None, view=None, ledger=None, ogren=None,
                 maliyet_fn: Callable | None = None, kume_fn: Callable | None = None, trail_atr_fn: Callable[[], float | None] | None = None) -> None:
        self.dir = Path(dizin)
        self.now_fn = now_fn
        self.ml1_cfg: Mapping = ml1_cfg or {}
        self.view, self.ledger, self.ogren = view, ledger, ogren
        self.maliyet_fn, self.kume_fn, self.trail_atr_fn = maliyet_fn, kume_fn, trail_atr_fn
        self._ozet: dict = {"sema": 1, "guncellendi": None, "olcumler": {}, "sira": list(KAYIT), "cevrimdisi": []}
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
                    self._ozet = {"sema": 1, "guncellendi": d.get("guncellendi"), "olcumler": d["olcumler"], "sira": list(KAYIT), "cevrimdisi": [dict(c) for c in CEVRIMDISI]}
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
        return {k: v for k, v in b.items() if k not in ("guncellendi", "soru", "bakis", "sayac", "hata", *UST_VERI)}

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
                    karar, yarar, ilerleme = degerler.pop("karar", None), degerler.pop("yarar", None), degerler.pop("ilerleme", None)
                    blok = {"durum": "hata" if hata_var else durum, "guncellendi": t.isoformat(), "soru": o.soru, "bakis": o.bakis, "sayac": self.sayac(ad) or sayac,
                            **{k: getattr(o, k) for k in UST_VERI}, **degerler}
                    ok = blok["durum"] == "ok"
                    blok["karar"] = karar if ok and karar in ("oner", "kapat", "bekle") else "bekle"
                    blok["yarar"] = yarar if ok and yarar in ("evet", "hayir", "bilinmiyor") else (YARAR.get(blok["karar"], "bilinmiyor") if ok else "bilinmiyor")
                    blok["ilerleme"] = _ilerleme_temiz(ilerleme) if ok else None
                    if hata_var:
                        blok["hata"] = "islem_hatasi"
                except Exception as e:  # noqa: BLE001
                    self.say(ad, "hata")
                    log.warning("olcum %s hatasi: %r", ad, e)
                    blok = {"durum": "hata", "guncellendi": t.isoformat(), "soru": o.soru, "bakis": o.bakis, "sayac": self.sayac(ad) or sayac,
                            **{k: getattr(o, k) for k in UST_VERI}, "karar": "bekle", "yarar": "bilinmiyor", "ilerleme": None, "hata": type(e).__name__}
                yeni[ad] = blok
            self._ozet = {"sema": 1, "guncellendi": t.isoformat(), "olcumler": yeni, "sira": list(KAYIT), "cevrimdisi": [dict(c) for c in CEVRIMDISI]}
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
@olcum("eksik_dakika_stop", grup="Veri doğruluğu", soru="Eksik dakikalar ölçümü bozuyor mu?", bakis="veri", tur="ozet",
       baslik="Eksik dakika ve stop", aciklama="Eksik 1 dakikalık mumda temkinli stopla kapanan gerçek işlemlerin payını sayar.",
       karar_noktasi="temkinli stop payının %95 aralığı %5'in bir tarafında kalınca",
       karar_kurali="Temkinli stopla kapanan işlemlerin payının %95 (Wilson) alt sınırı > %5 ise veri akışı (feed) hata düzeltmesi önerilir; üst sınırı < %5 ise yalnız izlenir ve soru kapanır; aksi halde daha çok veri gerekir.",
       yarar_kurali="Evet = pay %5'in kanıtlı üstünde (düzeltme gerekli); hayır = kanıtlı altında; aksi halde henüz bilinmiyor.")
def _eksik_dakika_stop(yon, D) -> dict:
    sc = yon.sayac("eksik_dakika_stop")
    out = {k: int(sc.get(k, 0)) for k in ("kontrol", "stop", "tasfiye", "veri_yok", "kapanmis", "stop_yok", "hata")}
    n = len(getattr(yon.ogren, "gercek", None) or {})
    out["stop_orani"] = out["stop"] / max(1, n)
    k = oran_karari(min(out["stop"], n), n, esik=0.05)
    out.update({"karar": k["karar"], "oran": k, "ilerleme": ilerleme_of(k, "gercek")})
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
    k_uyum = sum(1 for r in coz if r.get("y_sanal") == r.get("y_gercek"))
    kk = oran_karari(k_uyum, n, esik=0.80, kapat_esik=0.70)
    return {"karar": kk["karar"], "uyum_ga": kk, "ilerleme": ilerleme_of(kk, "gercek"), "n": n, "ort_mutlak_dr": _yuvarla(ort_mutlak), "ort_dr": _yuvarla(ort_dr), "medyan_mutlak_dr": _yuvarla(medyan), "isaret_uyumu": _yuvarla(uyum),
            "bekleyen": bekleyen, "min_n": min_n, "isaret_min": isaret_min, "dr_maks": dr_maks, "agirlik_dusur": dusur, "sanal_agirlik_etkin": float(etkin)}


@olcum("golge_gercek", grup="Veri doğruluğu", soru="Sanal (gölge) satırlar gerçek işlemle aynı sonucu veriyor mu?", bakis="veri", tur="islem", ozet_fn=_golge_ozet,
       baslik="Gölge ile gerçek uyumu", aciklama="Sanal (gölge) etiketin aynı işlemin gerçek sonucuyla yön ve R bakımından uyuşup uyuşmadığını ölçer.",
       karar_noktasi="yön uyumunun %95 aralığı %70 / %80'in bir tarafına geçince",
       karar_kurali="Yön uyumunun %95 (Wilson) alt sınırı > %80 ise gölge etiketine güvenilir; üst sınırı < %70 ise sahibe 'sanal öğrenmeyi kapat' sorulur; aksi halde daha çok veri gerekir. Kodda otomatik kural aynen kalır: n ≥ 30 iken yön uyumu < %85 ya da ort. |ΔR| > 0,30 ise sanal ağırlık 0,5.",
       yarar_kurali="Evet = gölge etiketine güvenilir; hayır = güvenilmez (sanal öğrenmeyi kapat sorusu); aksi halde henüz bilinmiyor.")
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


IZ_ESIK, IZ_Z = 0.05, 2.24       # iki kiyas (1 dk, 5 dk): z = 2,24


def _iz_ozet(yon, satirlar: list[dict]) -> dict:
    coz = [r for r in satirlar if "durum" not in r and r.get("r_1") is not None]
    out = {"tumu": _iz_ozet_grup(coz), "veri_eksik": sum(1 for r in satirlar if r.get("durum") == "veri_eksik")}
    kk = {a: ort_karari([float(r[f"r_{k}"]) - float(r["r_15"]) for r in coz], esik=IZ_ESIK, z=IZ_Z) for a, k in (("1_15", 1), ("5_15", 5))}
    out["karar_1_15"], out["karar_5_15"] = kk["1_15"], kk["5_15"]
    out["karar"] = "oner" if any(v["karar"] == "oner" for v in kk.values()) else ("kapat" if all(v["karar"] == "kapat" for v in kk.values()) else "bekle")
    az = min(kk.values(), key=lambda v: v["n"])
    out["ilerleme"] = ilerleme_of({"n": az["n"], "karar": out["karar"], "n_gerekli": max([v["n_gerekli"] or 0 for v in kk.values()]) or None}, "gercek")
    for m in ("trail", "target"):
        out[m] = _iz_ozet_grup([r for r in coz if r.get("mod") == m])
    return out


@olcum("iz_kadans", grup="Kural soruları", soru="İz süren stop ve zaman çıkışı 1/5/15 dk'da mı güncellenmeli?", bakis="veri", tur="islem", ozet_fn=_iz_ozet,
       baslik="İz kadansı", aciklama="İz süren stop ve zaman çıkışı 1 ve 5 dakikada güncellenseydi 15 dakikaya göre ne kadar R fark edeceğini eşli hesaplar.",
       karar_noktasi="eşli fark aralığı 0,05 R'nin bir tarafına geçince",
       karar_kurali="Eşli farklardan (R_1dk − R_15dk, R_5dk − R_15dk) herhangi birinin güven aralığı (z = 2,24; iki kıyas) alt sınırı > 0 ve ort. ≥ +0,05 R ise kadans değişikliği sahibe önerilir (dondurma sonrası); ikisinin de üst sınırı < 0,05 R ise 15 dk kalır, soru kapanır; aksi halde daha çok veri gerekir.",
       yarar_kurali="Evet = daha sık kadans kanıtlı daha iyi; hayır = kanıtlı fark yok (15 dk kalır); aksi halde henüz bilinmiyor.")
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


def _tam(d: pd.DataFrame) -> pd.DataFrame:
    """Eski/sahte etiketli cerceveye `skor`, `skor_tohum` (NaN) ve `kesif` (False) sutunlarini ekler."""
    for c, v in (("skor", np.nan), ("skor_tohum", np.nan), ("kesif", False)):
        if c not in d.columns:
            d = d.assign(**{c: v})
    return d


def _etiketli_temiz(yon) -> pd.DataFrame:
    d = _tam(yon.ogren.etiketli())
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


@olcum("kalibrasyon", grup="ML1 sağlığı", soru="ML1 puanı gerçekleşen kazanma oranıyla uyuşuyor mu (risk bantları açılabilir mi)?", bakis="canli", tur="ozet",
       baslik="Puan kalibrasyonu", aciklama="ML1 puanının gerçekleşen kazanma oranıyla uyuşup uyuşmadığını karneler; keşif işlemleri ayrı kutuda raporlanır.",
       karar_noktasi="sürekli; karne tutunca ya da yeterli işlemde tutmayınca",
       karar_kurali="Otomatik (kodda): ≥ 100 ML1 işlemi, sapma (ECE) ≤ %10, Brier ≤ taban ve bantlar monoton ise risk bantları açık; değilse düz %1. Keşif işlemleri bu karneye girmez. Canlıya geçiş değerlendirmesinde karne ayrıca okunur; tutmuyorsa canlıda bant yok.",
       yarar_kurali="Evet = karne tuttu (bantlar açık); hayır = yeterli işlemle tutmadı; aksi halde henüz bilinmiyor.")
def _kalibrasyon(yon, D) -> dict:
    rb = (yon.ml1_cfg or {}).get("risk_bantlari") or {}
    min_islem = int(rb.get("min_islem", 100))
    pencere = int(rb.get("kalibrasyon_pencere", 300))
    tum = [r for r in (getattr(yon.ogren, "gercek", None) or {}).values()
           if _sayi(r.get("skor")) and r.get("y") is not None and _sayi(r.get("r_net"))]
    rows = [r for r in tum if not r.get("kesif")]                                      # kesif islemleri (p < esik) karneye girmez (D1)
    rows.sort(key=lambda r: (str(r.get("exit_ts")), str(r.get("decision_ts"))))
    rows = rows[-pencere:]
    ks = [r for r in tum if r.get("kesif")]
    out = kalibrasyon_hesapla(np.array([float(r["skor"]) for r in rows]), np.array([float(r["y"]) for r in rows]), np.array([float(r["r_net"]) for r in rows]),
                              [float(b[0]) for b in (rb.get("bantlar") or [])], min_islem=min_islem, ece_maks=float(rb.get("ece_maks", 0.10)))
    out["pencere"] = pencere
    out["kesif_kutu"] = {"n": len(ks), "ort_p": _yuvarla(_ort([float(r["skor"]) for r in ks])), "kazanma": _yuvarla(_ort([float(r["y"]) for r in ks]))}
    out["karar"] = "oner" if out["gecti"] else ("kapat" if out["n"] >= min_islem else "bekle")
    out["ilerleme"] = {"n": out["n"], "hedef": min_islem, "birim": "ml1"}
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


@olcum("girdi_kaymasi", grup="ML1 sağlığı", soru="Modelin girdileri eğitim dönemine göre kaydı mı?", bakis="canli", tur="ozet",
       baslik="Girdi kayması", aciklama="Modelin güncel girdilerinin eğitim dönemindeki dağılımdan ne kadar saptığını (PSI) ölçer.",
       karar_noktasi="sürekli; uyarı gelirse",
       karar_kurali="PSI > 0,25 uyarısı 7 gün üst üste sürerse sahibe 'modeli yeniden eğit / geri al' kararı sorulur; tek seferlik uyarı yalnız izlenir.",
       yarar_kurali="Evet = uyarı var (girdiler eğitim dönemine benzemiyor); aksi halde henüz bilinmiyor (kayma yokluğu kanıt değil, sürekli izlenir).")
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
            "uyari": bool(asan), "karar": "oner" if asan else "bekle", "ilerleme": {"n": int(len(vek)), "hedef": max(min_n, 1), "birim": "ml1"}}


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


@olcum("capraz_tf_tekrar", grup="Kurulum havuzu", soru="Aynı hareket 1s/4s/1g'de ayrı satır olarak kaç kez sayılıyor; gerçekte kaç bağımsız örnek var?", bakis="veri", tur="ozet",
       baslik="Dilimler arası tekrar", aciklama="Aynı hareketin 1s/4s/1g'de ayrı satır sayılması yüzünden gerçekte kaç bağımsız örnek olduğunu ölçer.",
       karar_noktasi="yakın çiftlerde etiket uyumunun %95 aralığı %80'in bir tarafına geçince",
       karar_kurali="Bağımsız oran < 0,80 ve yakın çiftlerde etiket uyumunun %95 (Wilson) alt sınırı > %80 ise tekilleştirme anahtarından dilimi çıkarmak sahibe önerilir; uyumun üst sınırı < %80 ya da (≥ 100 satırda) bağımsız oran ≥ 0,80 ise anahtar kalır ve soru kapanır; aksi halde daha çok veri gerekir.",
       yarar_kurali="Evet = tekrar veriyi şişiriyor; hayır = şişirmiyor; aksi halde henüz bilinmiyor.")
def _capraz_tf_tekrar(yon, D) -> dict:
    if not yon.saatlik("capraz_tf_tekrar", D):
        return yon.onceki("capraz_tf_tekrar")
    d = yon.ogren.etiketli()
    if len(d) == 0:
        return {"durum": "veri_yok"}
    out = capraz_hesapla(d)
    out["gercek"] = capraz_hesapla(d[~d["sanal"].to_numpy(bool)])
    out.update(_capraz_karar(out))
    return out


def _capraz_karar(o: Mapping) -> dict:
    n = int(o.get("capraz_cift") or 0)
    uyum, bo = o.get("etiket_uyumu"), o.get("bagimsiz_oran")
    w = oran_karari(int(round(float(uyum) * n)), n, esik=0.80) if uyum is not None and n > 0 else _ga_dict(n, None, None, None, None, "bekle", None)
    karar = "bekle"
    if bo is not None:
        if float(bo) < 0.80 and w["karar"] == "oner":
            karar = "oner"
        elif w["karar"] == "kapat" or (int(o.get("n_satir") or 0) >= 100 and float(bo) >= 0.80):
            karar = "kapat"
    return {"karar": karar, "uyum_ga": w, "ilerleme": ilerleme_of({"n": w["n"], "karar": karar, "n_gerekli": w["n_gerekli"]}, "etiketli")}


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


@olcum("baglam_kaydi", grup="Kural soruları", soru="Üst dilim yönü ve enstrüman türü sonucu ayırıyor mu (ileride girdi yapılmalı mı)?", bakis="veri", tur="ozet",
       baslik="Üst dilim ve küme bağlamı", aciklama="Üst zaman dilimi yönüne uyumlu ve uyumsuz gerçek işlemlerin ortalama R farkını ölçer.",
       karar_noktasi="fark aralığı ±0,10 R'ye daralınca",
       karar_kurali="Gerçek işlemlerde üst yöne uyumlu − uyumsuz ort. R farkının %95 alt sınırı > 0 ve fark ≥ 0,10 R ise üst dilim filtresi sahibe önerilir; üst sınırı < 0,10 R ise filtre eklenmez ve soru kapanır; aksi halde daha çok veri gerekir (kesin karar grup başına yaklaşık 350-1.000 işlem ister; `n_gerekli` bunu gösterir).",
       yarar_kurali="Evet = üst yöne uyum kanıtlı fark yaratıyor; hayır = kanıtlı fark yok; aksi halde henüz bilinmiyor.")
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
    g = d[~d["sanal"].to_numpy(bool)]
    g = g[g["baglam"].map(lambda b: isinstance(b, dict)).to_numpy(bool)]
    ua = g["baglam"].map(lambda b: b.get("ust_uyum"))
    r = g["r_net"].to_numpy(float)
    fk = fark_karari(r[(ua == True).to_numpy()], r[(ua == False).to_numpy()], esik=0.10)  # noqa: E712
    out["ust_uyum_karar"] = fk
    out["karar"] = fk["karar"]
    out["ilerleme"] = ilerleme_of(fk, "gercek")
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


@olcum("yalin_model", grup="Alternatif modeller", soru="20 girdili yalın model 63 girdili ana modelden daha iyi sınanıyor mu?", bakis="veri", tur="ozet",
       baslik="Yalın model kıyası", aciklama="20 girdili yalın modelin havuz AUC'sini 63 girdili ana modelle aynı satırlarda kıyaslar.",
       karar_noktasi="AUC farkı belirsizlik payını (1,645·√2·se) aşınca",
       karar_kurali="Aynı satırlarda AUC farkı (yalın − ana) belirsizlik payını (1,645·√2·se) aşıyor ve bir hafta arayla iki ölçümde 'öner' çıkıyorsa sahibe 'etkin modeli yalına çevir' önerilir; fark −pay'ı geçiyorsa soru kapanır; aksi halde daha çok veri gerekir. Tek ölçümle karar verilmez.",
       yarar_kurali="Evet = yalın model kanıtlı daha iyi; hayır = kanıtlı daha kötü; aksi halde henüz bilinmiyor.")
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
    out = {"n": int(len(d)), "ana": _sina_ozet(ana), "yalin": _sina_ozet(yal), "auc_fark": fark("auc"), "ll_fark": fark("ll_model"), "tarihce": tar,
           "sure_ms": round((yon.now_fn() - t0).total_seconds() * 1000.0, 1)}
    se0 = _se0_sinav(ana)
    ak = auc_fark_karari(out["auc_fark"], se0, n=int(ana.get("n_sinama") or 0)) if se0 is not None else _ga_dict(0, None, None, None, None, "bekle", None)
    gecmis = [list(x) for x in (onc.get("oner_gecmisi") or [])][-19:]
    ham = ak["karar"]
    if ham == "oner":                                                       # tek olcumle karar verilmez: bir hafta arayla ikinci "oner" gerekir
        t = pd.Timestamp(D)
        onay = any(k == "oner" and t - pd.Timestamp(z) >= pd.Timedelta(days=7) for z, k in gecmis)
        karar = "oner" if onay else "bekle"
        out["tek_olcum_oner"] = not onay
    else:
        karar = ham
    gecmis.append([pd.Timestamp(D).isoformat(), ham])
    out.update({"auc_karar": ak, "oner_gecmisi": gecmis, "karar": karar, "ilerleme": ilerleme_of({"n": ak["n"], "karar": karar, "n_gerekli": ak["n_gerekli"]}, "etiketli")})
    return out


def _se0_sinav(s: Mapping) -> float | None:
    """Sinavin bilgisiz-model SE'si: (auc_gerekli - 0,5) / z_k."""
    g, z = s.get("auc_gerekli"), s.get("z")
    if g is None or not z:
        return None
    se = (float(g) - 0.5) / float(z)
    return se if math.isfinite(se) and se > 0 else None


# ----------------------------------------------------------------------------------------------------------- P2b-4: R buyuklugu
@olcum("r_buyukluk", grup="Kurulum havuzu", soru="Model 'evet' dediği işlemlerde yalnız kazanma oranı değil, R büyüklüğü de iyi mi?", bakis="veri", tur="ozet",
       baslik="R büyüklüğü", aciklama="Modelin 'evet' dediği işlemlerde kazanma oranının yanında ortalama R'nin de iyi olup olmadığını ölçer.",
       karar_noktasi="ort. R'nin %95 aralığı sıfırın bir tarafına geçince",
       karar_kurali="ML1 puanlı gerçek işlemlerde kazanma oranının %95 (Wilson) alt sınırı ≥ %50 iken ort. R'nin %95 üst sınırı < 0 ise büyüklük ağırlıklı etiket denemesi sahibe önerilir; ort. R'nin alt sınırı > 0 ise soru kapanır; aksi halde daha çok veri gerekir. Keşif işlemleri sayılmaz.",
       yarar_kurali="Evet = kazanma iyi ama R kanıtlı kötü (etiket sorunu var); hayır = ort. R kanıtlı pozitif; aksi halde henüz bilinmiyor.")
def _r_buyukluk(yon, D) -> dict:
    if not yon.saatlik("r_buyukluk", D):
        return yon.onceki("r_buyukluk")
    rows = [r for r in _gercek_temiz(yon) if _sayi(r.get("r_net"))]
    esik = [float(b[0]) for b in (((yon.ml1_cfg or {}).get("risk_bantlari") or {}).get("bantlar") or [])]
    pu = [r for r in rows if _sayi(r.get("skor")) and not r.get("kesif")]
    out: dict[str, Any] = {"tumu": _kesit([float(r["r_net"]) for r in rows]), "ml1_puanli": _kesit([float(r["r_net"]) for r in pu]),
                           "ogrenme": _kesit([float(r["r_net"]) for r in rows if not _sayi(r.get("skor"))]), "bantlar": {}}
    for i, e in enumerate(esik):
        ust = esik[i + 1] if i + 1 < len(esik) else math.inf
        out["bantlar"][f"{e:g}"] = _kesit([float(r["r_net"]) for r in pu if e <= float(r["skor"]) < ust])
    m = out["ml1_puanli"]
    out["kazanma_iyi_r_kotu"] = bool(m["n"] >= 50 and m["kazanma"] is not None and m["kazanma"] >= 0.5 and m["ort_r"] is not None and m["ort_r"] <= 0)
    rp = [float(r["r_net"]) for r in pu]
    ga = ort_karari(rp, esik=0.10)
    nk = int(sum(1 for r in pu if float(r["r_net"]) > 0))
    w = oran_karari(nk, len(pu), esik=0.50) if pu else _ga_dict(0, None, None, None, None, "bekle", None)
    karar = "bekle"
    if len(pu) >= N_TABAN and ga["ust"] is not None:
        if w["alt"] is not None and w["alt"] >= 0.50 and ga["ust"] < 0:
            karar = "oner"
        elif ga["alt"] is not None and ga["alt"] > 0:
            karar = "kapat"
    out["ort_r_ga"], out["kazanma_ga"], out["karar"] = ga, w, karar
    out["ilerleme"] = ilerleme_of({"n": len(pu), "karar": karar, "n_gerekli": ga["n_gerekli"]}, "ml1")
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


@olcum("kutuphane_payi", grup="Kurulum havuzu", soru="İşlemler tek kütüphanede mi yığılıyor?", bakis="veri", tur="ozet",
       baslik="Kütüphane payı", aciklama="Gerçek işlemlerin en büyük kütüphanede yığılıp yığılmadığını ölçer.",
       karar_noktasi="en büyük payın %95 aralığı %50'nin bir tarafına geçince",
       karar_kurali="En büyük kütüphane payının %95 (Wilson) alt sınırı > %50 ise sahibe 'pay tavanı koy' kararı sorulur; üst sınırı < %50 ise yalnız izlenir ve soru kapanır; aksi halde daha çok veri gerekir.",
       yarar_kurali="Evet = yığılma kanıtlı; hayır = kanıtlı değil; aksi halde henüz bilinmiyor.")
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
    top = g["aile"].get(g["en_buyuk"]["aile"], {}).get("n", 0) if g["en_buyuk"] else 0
    w = oran_karari(top, g["n"], esik=0.50)
    out["pay_ga"], out["karar"] = w, w["karar"]
    out["ilerleme"] = ilerleme_of(w, "gercek")
    return out


def kol_hesapla(satirlar: list[tuple[str, float]], grup_sayisi: int | None = None) -> dict:
    """satirlar: (kurulum, net R). Birim = ML1 fikir grubu (`groups.GRUPLAR`; bilinmeyen kurulum 'DIGER').
    Grup basina n, ort_r, std_r, t, ust_sinir_90, uyeler ve ayrinti olarak kurulum bazinda (n, ort_r).
    Bonferroni: tek yonlu alpha = 0.10 / grup_sayisi (varsayilan: ML1'in 18 grubu); kurulum ya da DENEME_SAYISI degil."""
    from statistics import NormalDist

    from .ml1_ogren import G as GR        # motor trader_ml'e yalniz ml1_ogren koprusuyle erisir
    gs = int(grup_sayisi) if grup_sayisi else len(GR.GRUP_ADLARI)
    z_bonf = NormalDist().inv_cdf(1.0 - 0.10 / max(1, gs))
    by: dict[str, dict[str, list[float]]] = {}
    for k, r in satirlar:
        by.setdefault(GR.GRUPLAR.get(str(k), "DIGER"), {}).setdefault(str(k), []).append(float(r))
    out: dict[str, Any] = {"grup_sayisi": gs, "z_bonf": _yuvarla(z_bonf), "gruplar": {}, "kapatma_adayi": [], "iyi_gorunen_ama_sans": []}
    for g in sorted(by):
        tum = [x for v in by[g].values() for x in v]
        a = np.asarray(tum, float)
        n = len(a)
        ort = float(a.mean())
        sd = float(a.std(ddof=1)) if n >= 2 else None
        t = ort / (sd / math.sqrt(n)) if sd is not None and sd > 0 else None
        ust = ort + 1.645 * sd / math.sqrt(n) if sd is not None else None
        ayr = {k: {"n": len(v), "ort_r": _yuvarla(float(np.mean(v)))} for k, v in sorted(by[g].items())}
        out["gruplar"][g] = {"n": n, "ort_r": _yuvarla(ort), "std_r": _yuvarla(sd), "t": _yuvarla(t), "ust_sinir_90": _yuvarla(ust),
                             "uyeler": sorted(by[g]), "kurulumlar": ayr}
        if n >= 20 and ust is not None and ust < 0:
            out["kapatma_adayi"].append(g)
        if t is not None and 1.645 < t < z_bonf:
            out["iyi_gorunen_ama_sans"].append(g)
    return out


@olcum("kol_karnesi", grup="Kurulum havuzu", soru="Hangi fikir grupları kapatma adayı?", bakis="veri", tur="ozet",
       baslik="Fikir grubu karnesi",
       aciklama="ML1'in kullandığı 18 fikir grubuna göre toplayıp (veri 55 kuruluma bölünmez) her grubun ortalama R'sinin %90 üst sınırını hesaplar; kurulum dökümü yalnız ayrıntıdır.",
       karar_noktasi="bir fikir grubunda ≥ 20 işlem birikince",
       karar_kurali="n ≥ 20 ve ort. R'nin %90 üst sınırı < 0 olan fikir grubu kapatma adayıdır; liste sahibe sunulur. İyi görünen grup, 18 grup üzerinden düzeltilmiş Bonferroni eşiğini geçmiyorsa 'şans olabilir' diye işaretlenir; yeniden ayarlama yapılmaz. Karar birimi kurulum değil gruptur.",
       yarar_kurali="Evet = kapatma adayı grup var; hayır = ≥ 20 işlemli gruplar var ve hiçbiri aday değil; aksi halde henüz bilinmiyor.")
def _kol_karnesi(yon, D) -> dict:
    if not yon.saatlik("kol_karnesi", D):
        return yon.onceki("kol_karnesi")
    from .ml1_ogren import G
    sat = []
    for r in _gercek_temiz(yon):
        if _sayi(r.get("r_net")) and r.get("arm_id"):
            sat.append((G.split_arm_id(str(r["arm_id"]))[0], float(r["r_net"])))
    out = kol_hesapla(sat)
    if not sat:
        out["durum"] = "veri_yok"
    gr = out["gruplar"]
    yeterli = [v for v in gr.values() if v["n"] >= 20]
    out["karar"] = "oner" if out["kapatma_adayi"] else ("kapat" if yeterli else "bekle")
    en = max((v["n"] for v in gr.values()), default=0)
    out["ilerleme"] = {"n": int(en), "hedef": 20, "birim": "gercek"} if not yeterli else {"n": int(en), "hedef": int(en), "birim": "gercek"}
    gos: list[list[str]] = [["Fikir grubu", f"{len(gr)} / {out['grup_sayisi']} grupta işlem var, {len(yeterli)} grupta n ≥ 20"]]
    for g, v in sorted(gr.items(), key=lambda kv: (-kv[1]["n"], kv[0]))[:5]:
        ust = "—" if v["ust_sinir_90"] is None else _tr(v["ust_sinir_90"])
        gos.append([g, f"n={v['n']}, ort. {_tr(v['ort_r'])} R, üst sınır {ust} ({len(v['uyeler'])} kurulum)"])
    gos.append(["Kapatma adayı", ", ".join(out["kapatma_adayi"]) or "yok"])
    if out["iyi_gorunen_ama_sans"]:
        gos.append(["Şans olabilir", ", ".join(out["iyi_gorunen_ama_sans"])])
    out["gosterim"] = gos
    return out


# ----------------------------------------------------------------------------------------------------------- P2c ortak yardimcilar
def _tr(v: float | None, nd: int = 2) -> str:
    """Isaretli Turkce sayi ('+0,12', '−2,5'); gosterilen basamaga yuvarlaninca sifir ise isaretsiz."""
    if v is None:
        return "—"
    if round(float(v), nd) == 0:
        return f"{0:.{nd}f}".replace(".", ",")
    return ("+" if v >= 0 else "−") + f"{abs(float(v)):,.{nd}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _kesit_kisa(rs: list[float]) -> dict:
    n = len(rs)
    return {"n": n, "ort_r": _yuvarla(_ort(rs)), "kazanma": _yuvarla(_ort([1.0 if x > 0 else 0.0 for x in rs])) if n else None}


def _se0_auc(n1: int, n0: int) -> float | None:
    return math.sqrt((n1 + n0 + 1.0) / (12.0 * n1 * n0)) if n1 > 0 and n0 > 0 else None


def _auc_blok(p, y) -> dict | None:
    """Skor dizisi icin {n, auc, se0, ll_model, ll_taban, brier} (log-kayip ikincil)."""
    from .ml1_ogren import _auc
    p, y = np.asarray(p, float), np.asarray(y, float)
    if len(p) == 0:
        return None
    n1 = int((y > 0.5).sum())
    n0 = int(len(y) - n1)
    a = _auc(p, y)
    pc = np.clip(p, 1e-9, 1 - 1e-9)
    ll = float(np.mean(-(y * np.log(pc) + (1 - y) * np.log(1 - pc))))
    m = float(np.clip(y.mean(), 1e-9, 1 - 1e-9))
    llt = float(np.mean(-(y * math.log(m) + (1 - y) * math.log(1 - m))))
    return {"n": int(len(p)), "n1": n1, "n0": n0, "auc": _yuvarla(a), "se0": _yuvarla(_se0_auc(n1, n0)), "ll_model": _yuvarla(ll), "ll_taban": _yuvarla(llt),
            "brier": _yuvarla(float(np.mean((p - y) ** 2)))}


def _min_islem(yon) -> int:
    og = yon.ogren
    return int(getattr(og, "min_islem", None) or _ogrenme_cfg(yon).get("min_islem", 200))


def _esik_ml1(yon) -> float:
    return float(getattr(yon.ogren, "esik", None) or _ogrenme_cfg(yon).get("esik", 0.5))


# ----------------------------------------------------------------------------------------------------------- A1: gercek / golge ayrimi + sinav icin gercek islem kosulu
@olcum("gercek_golge_payi", grup="Veri doğruluğu", soru="İlk sınav için havuzda yeterince gerçek işlem var mı; sınav hangi AUC'yi ayırt edebilir?", bakis="veri", tur="ozet",
       baslik="Gerçek işlem payı ve sınav gücü", aciklama="İlk sınavın, havuzdaki gerçek işlemlerle AUC belirsizliği ±0,10'a inecek kadar gerçek işlem birikmeden başlamadığını ve sınavın gücünü gösterir.",
       karar_noktasi="ilk sınav yapılınca; gerçek-satır AUC'sinin aralığı 0,5'in bir tarafına geçince",
       karar_kurali="Otomatik (kodda): ilk sınav, havuzdaki gerçek işlemlerle AUC belirsizliği ±0,10'a inmeden (yaklaşık 70-85 gerçek işlem) başlamaz. Sınav geçse bile gerçek-satır AUC'si ≤ 0,50 ise sahibe 'sanal ağırlığı 0,5'e indir / modeli beklet' sorulur. `auc_saptanabilir` > 0,65 iken geçemeyen sınav 'model işe yaramaz' değil 'veri yetmedi' diye okunur.",
       yarar_kurali="Evet = gerçek satırlar modeli doğruluyor (AUC ≥ 0,5 + 1,645·se); hayır = gerçek satırlarda AUC ≤ 0,50; aksi halde henüz bilinmiyor.")
def _gercek_golge_payi(yon, D) -> dict:
    from . import ml1_ogren as OG
    og = yon.ogren
    if og is None:
        return {"durum": "veri_yok", "neden": "ogrenici_yok"}
    if not yon.saatlik("gercek_golge_payi", D):
        return yon.onceki("gercek_golge_payi")
    d = og.etiketli()
    n = len(d)
    ay = OG._sina_ayar(getattr(og, "sinama_ayar", None))
    se_maks = float(getattr(og, "sinama_gercek_se_maks", _ogrenme_cfg(yon).get("sinama_gercek_se_maks", OG.GERCEK_SE_MAKS)))
    sanal = d["sanal"].to_numpy(bool) if n else np.zeros(0, bool)
    n_gercek, n_sanal = int((~sanal).sum()), int(sanal.sum())
    ix = np.lexsort((d["k"].to_numpy(), pd.DatetimeIndex(d["decision_ts"]).asi8)) if n else np.zeros(0, int)
    havuz = ix[len(ix) - min(len(ix), int(math.ceil(float(ay["sinama_oos_oran"]) * len(ix)))):]
    yh, sh = d["y"].to_numpy(float)[havuz], sanal[havuz]
    kosul = OG.gercek_kosulu_hesapla(int(((yh > 0.5) & ~sh).sum()), int(((yh <= 0.5) & ~sh).sum()), se_maks, n_gercek)
    se0_h = _se0_auc(int((yh > 0.5).sum()), int((yh <= 0.5).sum()))
    z_k = OG.sinama_z(int(getattr(og, "sinama_deneme", 1)), getattr(og, "sinama_ayar", None))
    out: dict[str, Any] = {"n_etiketli": int(n), "n_gercek": n_gercek, "n_sanal": n_sanal, "gercek_pay": _yuvarla(n_gercek / n) if n else None, "kosul": kosul,
                           "sinav_gucu": {"z_k": _yuvarla(z_k), "se0_havuz": _yuvarla(se0_h), "auc_saptanabilir": None if se0_h is None else _yuvarla(0.5 + (z_k + 0.84) * se0_h)},
                           "sanal_secim": {k: int(v) for k, v in dict(getattr(og, "sanal_secim", {}) or {}).items()}}
    ss = getattr(og, "son_sinama", None)
    karar, g = "bekle", None
    if isinstance(ss, Mapping):
        g = ss.get("gercek") if isinstance(ss.get("gercek"), Mapping) else None
        out["son_sinav"] = {"gecti": ss.get("gecti"), "auc": ss.get("auc"), "n_sinama": ss.get("n_sinama"), "n_sinama_gercek": ss.get("n_sinama_gercek"), "gercek": dict(g) if g else None}
        if g and g.get("auc") is not None and g.get("n1") and g.get("n0"):
            se_g = _se0_auc(int(g["n1"]), int(g["n0"]))
            out["son_sinav"]["gercek_se0"] = _yuvarla(se_g)
            if float(g["auc"]) >= 0.5 + 1.645 * se_g:
                karar = "oner"
            elif float(g["auc"]) <= 0.5:
                karar = "kapat"
    else:
        out["son_sinav"] = {"gecti": None, "auc": None, "n_sinama": None, "n_sinama_gercek": None, "gercek": None}
    out["karar"] = karar
    gg = kosul.get("gercek_gerekli")
    out["ilerleme"] = None if gg is None else {"n": n_gercek, "hedef": max(int(gg), n_gercek) if kosul["tuttu"] else max(int(gg), 1), "birim": "gercek"}
    if n == 0:
        out["durum"] = "veri_yok"
    return out


# ----------------------------------------------------------------------------------------------------------- A3: etkin ornek sayisi
def _etkin(w: np.ndarray) -> float | None:
    s2 = float((w ** 2).sum())
    return None if len(w) == 0 or not s2 > 0 else float(w.sum()) ** 2 / s2


@olcum("etkin_orneklem", grup="Veri doğruluğu", soru="Yarı ömür ve yeni/eski ağırlık dengesi, etiketli satırların kaçını gerçekten etkin kılıyor?", bakis="veri", tur="ozet",
       baslik="Etkin örnek sayısı", aciklama="Eğitimde kullanılan ağırlıklarla etiketli satırların kaçının gerçekten etkin sayıldığını (ve bu hızda varılacak tavanı) ölçer.",
       karar_noktasi="n ≥ min_işlem iken etkin oran 0,5'in bir tarafına geçince",
       karar_kurali="Etiketli satırların yarısından azı etkin sayılıyorsa (yarı ömür veriyi hızdan çabuk eskitiyor) sahibe yarı ömrü uzatma (30 → 60 gün) sorulur; tavan (`denge_etkin_n`) < 150 ise bu hızda sınavın gücü hiç yetmeyecektir, aynı soru hemen sorulur. Otomatik değişiklik yok.",
       yarar_kurali="Evet = etkin oran < 0,5 (yarı ömür uzatılmalı); hayır = ≥ 0,5 (sorun yok); aksi halde henüz bilinmiyor.")
def _etkin_orneklem(yon, D) -> dict:
    from . import ml1_ogren as OG
    hiz_hesapla = OG.hiz_hesapla
    og = yon.ogren
    if og is None:
        return {"durum": "veri_yok", "neden": "ogrenici_yok"}
    if not yon.saatlik("etkin_orneklem", D):
        return yon.onceki("etkin_orneklem")
    d = og.etiketli()
    if len(d) == 0:
        return {"durum": "veri_yok"}
    simdi_ns = pd.Timestamp(D).as_unit("ns").value
    ts = pd.DatetimeIndex(d["decision_ts"]).as_unit("ns").asi8
    yas = (simdi_ns - ts) / 86_400e9
    d = d[yas <= OG.PENCERE_GUN].reset_index(drop=True)
    if len(d) == 0:
        return {"durum": "veri_yok"}
    yari = float(getattr(og, "yari_omur", OG.YARI_OMUR_GUN))
    w = OG.agirliklar(d, D, yari_omur_gun=yari, sanal_agirlik=og.etkin_sanal_agirlik())
    gm = ~d["sanal"].to_numpy(bool)
    n = len(d)
    en = _etkin(w)
    yas_gun = np.maximum((simdi_ns - pd.DatetimeIndex(d["decision_ts"]).as_unit("ns").asi8) / 86_400e9, 0.0)
    hiz, _ = hiz_hesapla(list(d["decision_ts"]), n, _min_islem(yon), D)
    denge = None if not hiz else 2.0 * hiz * yari / math.log(2.0)
    oran = None if en is None else en / n
    mn = _min_islem(yon)
    tavan_dusuk = bool(denge is not None and denge < 150)
    karar = "bekle"
    if oran is not None and n >= mn:
        karar = "kapat" if oran >= 0.5 else "oner"
    elif tavan_dusuk:
        karar = "oner"
    return {"n": int(n), "toplam_agirlik": _yuvarla(float(w.sum())), "etkin_n": _yuvarla(en), "gercek": {"n": int(gm.sum()), "toplam_agirlik": _yuvarla(float(w[gm].sum())),
            "etkin_n": _yuvarla(_etkin(w[gm]))}, "yas_medyan_gun": _yuvarla(float(np.median(yas_gun))), "yari_omur_gun": yari, "oran": _yuvarla(oran),
            "denge_etkin_n": _yuvarla(denge), "tavan_dusuk": tavan_dusuk, "gunluk_hiz": hiz, "karar": karar,
            "ilerleme": {"n": int(n), "hedef": int(n) if karar != "bekle" else max(mn, n), "birim": "etiketli"}}


# ----------------------------------------------------------------------------------------------------------- A2: geometri tabani
def _p0_blok(y, p0) -> dict:
    n = len(y)
    if n == 0:
        return {"n": 0, "ort_p0": None, "kazanma": None, "fark": None, "z": None}
    v = float((p0 * (1 - p0)).sum())
    return {"n": int(n), "ort_p0": _yuvarla(float(p0.mean())), "kazanma": _yuvarla(float(y.mean())), "fark": _yuvarla(float(y.mean() - p0.mean())),
            "z": _yuvarla((float(y.sum()) - float(p0.sum())) / math.sqrt(v)) if v > 0 else None}


def geometri_hesapla(d: pd.DataFrame, X: np.ndarray, adlar: list[str]) -> dict:
    """(a) Becerisiz kazanma orani: hedefli satirlarda p0 = 1/(1+rr), rr = tgt_stop_ratio. Saf; hedefsiz satirlar haric."""
    ix = {a: i for i, a in enumerate(adlar)}
    ht, rr = np.asarray(X, float)[:, ix["has_target"]], np.asarray(X, float)[:, ix["tgt_stop_ratio"]]
    ok = (ht == 1) & np.isfinite(rr) & (rr > 0)
    y = d["y"].to_numpy(float)
    sanal = d["sanal"].to_numpy(bool)
    p0 = np.where(ok, 1.0 / (1.0 + np.where(ok, rr, 1.0)), np.nan)
    out = {"n_haric": int((~ok).sum())}
    for ad, m in (("toplam", ok), ("gercek", ok & ~sanal), ("sanal", ok & sanal)):
        out[ad] = _p0_blok(y[m], p0[m])
    return out


@olcum("geometri_taban", grup="ML1 sağlığı", soru="Model geometriden (stop mesafesi, hedef oranı) fazlasını biliyor mu?", bakis="veri", tur="ozet",
       baslik="Geometri tabanı", aciklama="Ana modelin AUC'sini yalnız stop/hedef geometrisini bilen basit modelle kıyaslar ve hedefli işlemlerde becerisiz kazanma oranını hesaplar.",
       karar_noktasi="AUC farkı belirsizlik payını (1,645·√2·se) aşınca",
       karar_kurali="Ana modelin havuz AUC'si yalnız-geometri modelini belirsizlik payı (1,645·√2·se) kadar geçmeden model 'beceri gösterdi' sayılmaz: risk bantları açılsa da sahibe 'geometri öğrenmiş olabilir' notu düşülür. Geometri modeli aynı payla öndeyse sahibe 'modeli beklet' sorulur. Hedefli işlemlerde kazanma oranı becerisiz orandan z < 1,96 farklıysa giriş avantajı kanıtlanmamış sayılır.",
       yarar_kurali="Evet = model geometriden kanıtlı fazlasını biliyor; hayır = geometri en az model kadar iyi; aksi halde henüz bilinmiyor.")
def _geometri_taban(yon, D) -> dict:
    from . import ml1_ogren as OG
    from .ml1_ogren import M
    og = yon.ogren
    if og is None:
        return {"durum": "veri_yok", "neden": "ogrenici_yok"}
    onc = yon.onceki("geometri_taban")
    if not yon.saatlik("geometri_taban", D) and onc:
        return onc
    if not callable(getattr(og, "_tampon", None)):
        return {"durum": "veri_yok", "neden": "tampon_yok"}
    d, X = og._tampon()                                        # salt-okur
    if len(d) == 0:
        return {"durum": "veri_yok"}
    adlar = M.feature_names()
    out: dict[str, Any] = {"p0": geometri_hesapla(d, X, adlar), "karar": "bekle", "model_geometri": None}
    if og.esik_asildi() and getattr(yon, "_geo_n", None) != og.n_kapali:
        t0 = yon.now_fn()
        ix = [adlar.index(a) for a in ("stop_dist_atr", "tgt_stop_ratio", "has_target")]
        ortak = {"yari_omur_gun": og.yari_omur, "sanal_agirlik": og.etkin_sanal_agirlik(), "deneme": 1, "ayar": og.sinama_ayar}
        ana, geo = OG.sina(d, X, D, **ortak), OG.sina(d, X[:, ix], D, **ortak)
        yon._geo_n = og.n_kapali
        fark = None if ana.get("auc") is None or geo.get("auc") is None else _yuvarla(float(ana["auc"]) - float(geo["auc"]))
        ak = auc_fark_karari(fark, _se0_sinav(ana), n=int(ana.get("n_sinama") or 0)) if _se0_sinav(ana) is not None else _ga_dict(0, None, None, None, None, "bekle", None)
        out["model_geometri"] = {"n": int(len(d)), "ana": _sina_ozet(ana), "geo": _sina_ozet(geo), "auc_fark": fark, "auc_karar": ak,
                                 "sure_ms": round((yon.now_fn() - t0).total_seconds() * 1000.0, 1)}
        out["karar"] = ak["karar"]
        out["ilerleme"] = ilerleme_of({"n": ak["n"], "karar": ak["karar"], "n_gerekli": ak["n_gerekli"]}, "etiketli")
    elif onc.get("model_geometri") is not None:
        out["model_geometri"] = onc["model_geometri"]
        out["karar"] = onc.get("karar", "bekle")
        out["ilerleme"] = onc.get("ilerleme")
    return out


# ----------------------------------------------------------------------------------------------------------- A4: havuz seyri
def _iso_hafta(ts) -> str:
    c = pd.Timestamp(ts).isocalendar()
    return f"{int(c.year)}-H{int(c.week):02d}"


def _egim(y: list[float]) -> dict | None:
    """Dogrusal egim (hafta basina) ve %95 GA (z = 1,96). En az 3 nokta."""
    n = len(y)
    if n < 3:
        return None
    x = np.arange(n, dtype=float)
    yy = np.asarray(y, float)
    sxx = float(((x - x.mean()) ** 2).sum())
    b = float(((x - x.mean()) * (yy - yy.mean())).sum() / sxx)
    res = yy - (yy.mean() + b * (x - x.mean()))
    se = math.sqrt(float((res ** 2).sum()) / (n - 2) / sxx)
    return {"egim": _yuvarla(b), "alt": _yuvarla(b - Z_GA * se), "ust": _yuvarla(b + Z_GA * se), "n_hafta": n}


@olcum("havuz_seyri", grup="Kurulum havuzu", soru="Tüm adayların (gerçek + sanal) sonuçları zamanla nasıl gidiyor; sorun filtrede mi, kurulumlarda mı?", bakis="veri", tur="ozet",
       baslik="Havuz seyri", aciklama="Etiketli havuzun ortalama R'sini haftalık seyri, geçiş oranının eğimi ve son sınav denemeleriyle gösterir.",
       karar_noktasi="havuz ort. R'sinin %95 aralığı sıfırın bir tarafına geçince",
       karar_kurali="Tüm adayların ort. R'sinin %95 GA üst sınırı < 0 olduğu an sorun filtrede değil kurulumlardadır: model ayarlanmaz, `kol_karnesi` kapatma listesi sahibe sunulur. Geçiş oranının eğimi de GA'sıyla birlikte eksiyse hüküm kesinleşir. Alt sınır > 0 ise soru kapanır.",
       yarar_kurali="Evet = havuz ort. R'si kanıtlı eksi (sorun kurulumlarda); hayır = kanıtlı artı; aksi halde henüz bilinmiyor.")
def _havuz_seyri(yon, D) -> dict:
    if yon.ogren is None:
        return {"durum": "veri_yok", "neden": "ogrenici_yok"}
    if not yon.saatlik("havuz_seyri", D):
        return yon.onceki("havuz_seyri")
    d = _etiketli_temiz(yon)
    d = d[np.isfinite(d["r_net"].to_numpy(float))] if len(d) else d
    if len(d) == 0:
        return {"durum": "veri_yok", "sinav_seyri": _sinav_seyri(yon)}
    sanal = d["sanal"].to_numpy(bool)
    r = d["r_net"].to_numpy(float)
    out: dict[str, Any] = {"n": int(len(d))}
    for ad, m in (("toplam", np.ones(len(d), bool)), ("gercek", ~sanal), ("sanal", sanal)):
        k = ort_karari(list(r[m]), esik=0.05)
        out[ad] = {a: k[a] for a in ("n", "ort", "alt", "ust")}
    esik = _esik_ml1(yon)
    hf = d.assign(_h=[_iso_hafta(t) for t in d["decision_ts"]])
    hafta = []
    for h, g in hf.groupby("_h"):
        pu = g[np.isfinite(g["skor"].to_numpy(float))]
        gecis = float((pu["skor"].to_numpy(float) >= esik).mean()) if len(pu) else None
        hafta.append([h, int(len(g)), _yuvarla(float(g["r_net"].mean())), _yuvarla(float(g["y"].mean())), _yuvarla(gecis)])
    hafta.sort(key=lambda x: x[0])
    out["haftalik"] = hafta[-12:]
    puanli = [x[4] for x in out["haftalik"] if x[4] is not None]
    out["gecis_egimi"] = _egim(puanli) if len(puanli) >= 6 else None
    out["sinav_seyri"] = _sinav_seyri(yon)
    t = out["toplam"]
    out["karar"] = "oner" if t["ust"] is not None and t["ust"] < 0 else ("kapat" if t["alt"] is not None and t["alt"] > 0 else "bekle")
    if t["n"] < N_TABAN:
        out["karar"] = "bekle"
    out["ilerleme"] = ilerleme_of({"n": t["n"], "karar": out["karar"], "n_gerekli": ort_karari(list(r), esik=0.05)["n_gerekli"]}, "etiketli")
    return out


def _sinav_seyri(yon) -> list:
    f = getattr(yon.ogren, "sinama_gecmisi", None)
    try:
        return [list(x) for x in f()] if callable(f) else []
    except Exception:  # noqa: BLE001
        return []


# ----------------------------------------------------------------------------------------------------------- A5: kapi karnesi
KAPI_PENCERE = 300


@olcum("kapi_karnesi", grup="ML1 sağlığı", soru="ML1 kapısı doğru ayırıyor mu: reddettikleri aldıklarından kötü mü?", bakis="canli", tur="ozet",
       baslik="Kapı karnesi", aciklama="ML1'in reddettiği adayların (gölge ya da keşif sonucu) aldıklarından daha iyi olup olmadığını ölçer ve ters çalışıyorsa uyarır.",
       karar_noktasi="sürekli; reddedilen − kabul edilen farkının aralığı 0,10 R'nin bir tarafına geçince",
       karar_kurali="Yalnız uyarı. İki ardışık haftalık uyarı gelirse sahibe 'modeli duraklat (öğrenme aşamasına dön)' sorulur; otomatik geri alma ayrı sahip kararıdır.",
       yarar_kurali="Evet = reddedilenlerin ort. R'si kabul edilenlerden kanıtlı düşük (kapı doğru ayırıyor); hayır = ters çalışıyor; aksi halde henüz bilinmiyor.")
def _kapi_karnesi(yon, D) -> dict:
    og = yon.ogren
    if og is None or og.asama() != "suzme":
        return {"durum": "veri_yok", "neden": "suzme_asamasi_degil"}
    if not yon.saatlik("kapi_karnesi", D):
        return yon.onceki("kapi_karnesi")
    d = _etiketli_temiz(yon)
    if len(d) == 0:
        return {"durum": "veri_yok"}
    esik = _esik_ml1(yon)
    skor, r, sanal = d["skor"].to_numpy(float), d["r_net"].to_numpy(float), d["sanal"].to_numpy(bool)
    kes = d["kesif"].to_numpy(bool) if "kesif" in d.columns else np.zeros(len(d), bool)
    ok = np.isfinite(skor) & np.isfinite(r)
    ts = pd.DatetimeIndex(d["decision_ts"]).asi8

    def son(m):
        ix = np.flatnonzero(m)
        return ix[np.argsort(ts[ix], kind="stable")][-KAPI_PENCERE:]
    kabul = son(ok & ~sanal & ~kes & (skor >= esik))
    ret = son(ok & sanal & (skor < esik))
    kesif = son(ok & ~sanal & kes)
    kaynak, ret_r = "sanal", r[ret]
    if len(kesif) >= N_TABAN:
        kaynak, ret_r = "kesif", r[kesif]
    k = fark_karari(ret_r, r[kabul], esik=0.10)
    ters = k["karar"] == "oner"
    yarar = "evet" if (k["ust"] is not None and k["ust"] < 0 and k["n"] >= N_TABAN) else ("hayir" if ters else "bilinmiyor")
    return {"kaynak": kaynak, "kabul": _kesit_kisa(list(r[kabul])), "ret": _kesit_kisa(list(ret_r)), "fark": k, "ters": bool(ters), "uyari": bool(ters), "karar": k["karar"],
            "yarar": yarar, "ilerleme": ilerleme_of(k, "etiketli"), "esik": esik}


# ----------------------------------------------------------------------------------------------------------- A6: tarihsel tohumlu golge model
TOHUM_UYARI = ("55 kurulum kısmen 2024-2026 geçmişine bakılarak seçildi; tohum model aynı dönemde eğitildiği için o dönemdeki başarıyı olduğundan iyi görür. "
               "Taban kazanma oranı ve grup ağırlıkları iyimserdir. Kıyas yalnız 26.11.2026 sonrası sonuçlarla ve önce sıralama gücüyle (AUC) yapılır; log-kaybı ikincildir.")
TOHUM_SE_HEDEF = 0.07


@olcum("tohum_golge", grup="Alternatif modeller", soru="Geçmiş veriyle eğitilmiş tohum model, 26.11 sonrası gerçek sonuçlarda sıralama gücü gösteriyor mu?", bakis="veri", tur="ozet",
       baslik="Tarihsel tohum gölge modeli", aciklama="Geçmiş veriyle eğitilmiş tohum modelin 26.11 sonrası sonuçlardaki sıralama gücünü (AUC) yalnız kayıt amaçlı, karara karışmadan ölçer.",
       karar_noktasi="gerçek satırlarda AUC belirsizliği ±0,07'ye inince (yaklaşık 150-200 gerçek işlem)",
       karar_kurali="Tohum modelin 26.11 sonrası GERÇEK sonuçlardaki AUC'si şans çıtasını (0,5 + 1,96·se) geçerse VE canlı modelden aynı satırlarda belirsizlik payı kadar iyiyse (ya da canlı model henüz sınavı geçemediyse) sahibe 'geçmişle ön bilgi kullanılsın mı' sorulur; kullanmak ayrı sahip kararıdır. Belirsizlik ±0,07'ye indiği halde (yaklaşık 150-200 gerçek işlem) çıtayı geçemezse tohum dosyası silinir, satır kapanır. Eğitim penceresi 2024-01-01 → 26.11.2026; kurulum seçimiyle aynı dönem olduğu için tohumun kendi geçmiş başarısı kanıt sayılmaz.",
       yarar_kurali="Evet = tohum gerçek satırlarda şans çıtasını geçti; hayır = belirsizlik ±0,07'ye indiği halde geçemedi; aksi halde henüz bilinmiyor.")
def _tohum_golge(yon, D) -> dict:
    from .ml1_ogren import M
    og = yon.ogren
    yol = getattr(og, "tohum_yolu", None)
    if og is None or yol is None:
        return {"durum": "veri_yok", "neden": "paket_yok"}
    if not yon.saatlik("tohum_golge", D):
        return yon.onceki("tohum_golge")
    pkg, _ = M.load_package(yol)
    if pkg is None or (pkg.get("online") or {}).get("kaynak") != "tarihsel_tohum":
        return {"durum": "veri_yok", "neden": "paket_yok"}
    th = pkg.get("tohum") or (pkg.get("online") or {}).get("tohum") or {}
    out: dict[str, Any] = {"egitim": {"bas": th.get("egitim_bas"), "son": th.get("egitim_son"), "n": th.get("n"), "sha12": str(pkg.get("sha256", ""))[:12]},
                           "uyari": th.get("uyari") or TOHUM_UYARI, "karar": "bekle", "tohum": {"toplam": None, "gercek": None}, "ortak": None}
    d = _etiketli_temiz(yon)
    if len(d):
        st = d["skor_tohum"].to_numpy(float)
        ok = np.isfinite(st) & np.isfinite(d["y"].to_numpy(float))
        gm = ~d["sanal"].to_numpy(bool)
        y = d["y"].to_numpy(float)
        out["tohum"]["toplam"] = _auc_blok(st[ok], y[ok])
        gb = _auc_blok(st[ok & gm], y[ok & gm])
        out["tohum"]["gercek"] = gb
        sc = d["skor"].to_numpy(float)
        both = ok & np.isfinite(sc)
        if both.any():
            b = _auc_blok(st[both], y[both])
            bc = _auc_blok(sc[both], y[both])
            fark = None if b["auc"] is None or bc["auc"] is None else _yuvarla(float(b["auc"]) - float(bc["auc"]))
            out["ortak"] = {"n": int(both.sum()), "auc_canli": bc["auc"], "auc_tohum": b["auc"], "auc_fark": fark,
                            "karar": auc_fark_karari(fark, b["se0"], n=int(both.sum())) if b["se0"] else None}
        ss = getattr(og, "son_sinama", None)
        out["sinav_auc"] = ss.get("auc") if isinstance(ss, Mapping) else None
        if gb is not None and gb["se0"] is not None and gb["auc"] is not None:
            cita = 0.5 + 1.96 * float(gb["se0"])
            if float(gb["auc"]) >= cita:
                out["karar"] = "oner"
            elif float(gb["se0"]) <= TOHUM_SE_HEDEF:
                out["karar"] = "kapat"
            hedef = int(math.ceil(gb["n"] * (float(gb["se0"]) / TOHUM_SE_HEDEF) ** 2))
            out["ilerleme"] = {"n": int(gb["n"]), "hedef": max(hedef, int(gb["n"])) if float(gb["se0"]) <= TOHUM_SE_HEDEF else max(hedef, 1), "birim": "gercek"}
    return out


# ----------------------------------------------------------------------------------------------------------- D1: kesif payi
KESIF_BEDEL_UYARI_R = -20.0      # keşfin toplam bedeli bunu asarsa sahibe "payi azalt" sorulur


@olcum("kesif", grup="ML1 sağlığı", soru="ML1'in reddettiği bölgeden alınan küçük keşif işlemleri, kapının doğru reddettiğini gerçek veriyle doğruluyor mu?", bakis="canli", tur="ozet",
       baslik="Keşif işlemleri", aciklama="Yayın sonrası eşik altından rastgele alınan küçük riskli gerçek kâğıt işlemlerin sonucunu ML1'in aldıklarıyla ve gölge hesabıyla kıyaslar.",
       karar_noktasi="keşif − kabul farkının aralığı 0,10 R'nin bir tarafına geçince",
       karar_kurali="Keşif işlemlerinin ort. R'si ML1'in aldıklarından GA'sıyla düşükse kapı doğrulanmıştır; keşif payı sürer (ölçmeye devam). Keşif, aldıklarından ≥ 0,10 R iyiyse (GA alt > 0) `kapi_karnesi` uyarısı gerçek veriyle kesinleşir ve sahibe 'modeli duraklat' sorulur. Gölge-keşif farkı GA'sıyla ≥ 0,10 R ise reddedilen bölgede gölge etiketi yanlıdır: sahibe 'sanal ağırlığı düşür' sorulur. Keşfin toplam bedeli −20 R'yi aşarsa sahibe payı azaltma sorulur. Canlıda keşif YOK.",
       yarar_kurali="Evet = keşif sonuçları kabul edilenlerden kanıtlı düşük (model reddettiklerini haklı reddediyor); hayır = keşif kabul edilenlerden ≥ 0,10 R iyi (GA alt > 0); aksi halde henüz bilinmiyor.")
def _kesif(yon, D) -> dict:
    og = yon.ogren
    if og is None:
        return {"durum": "veri_yok", "neden": "ogrenici_yok"}
    if not yon.saatlik("kesif", D):
        return yon.onceki("kesif")
    gercek = list((getattr(og, "gercek", None) or {}).values())
    esik = _esik_ml1(yon)
    ks = [r for r in gercek if r.get("kesif") and _sayi(r.get("r_net"))]
    n_acik = sum(1 for r in (getattr(og, "bekleyen", None) or {}).values() if r.get("kesif"))
    if not ks and n_acik == 0:
        return {"durum": "veri_yok", "neden": "kesif_yok"}
    t0 = min([pd.Timestamp(r["decision_ts"]) for r in ks] + [pd.Timestamp(r["decision_ts"]) for r in (getattr(og, "bekleyen", None) or {}).values() if r.get("kesif")])
    kabul = [r for r in gercek if not r.get("kesif") and _sayi(r.get("skor")) and float(r["skor"]) >= esik and _sayi(r.get("r_net")) and pd.Timestamp(r["decision_ts"]) >= t0]
    d = _tam(og.etiketli())
    sr = d[(d["sanal"].to_numpy(bool)) & np.isfinite(d["skor"].to_numpy(float)) & (d["skor"].to_numpy(float) < esik) & (pd.DatetimeIndex(d["decision_ts"]) >= t0)] if len(d) else d
    kr, ar = [float(r["r_net"]) for r in ks], [float(r["r_net"]) for r in kabul]
    sr_r = [float(x) for x in sr["r_net"].to_numpy(float) if math.isfinite(x)] if len(sr) else []
    fark = fark_karari(kr, ar, esik=0.10)
    sapma = fark_karari(sr_r, kr, esik=0.10)
    toplam = float(sum(kr))
    k_s = _kesit_kisa(kr)
    a_s = _kesit_kisa(ar)
    yuz = lambda v: "—" if v is None else f"%{int(round(v * 100))}"  # noqa: E731
    out: dict[str, Any] = {"n_acik": int(n_acik), "n_kapali": len(ks), "kesif": {**k_s, "toplam_r": _yuvarla(toplam)}, "kabul": a_s,
                           "sanal_ret": {"n": len(sr_r), "ort_r": _yuvarla(_ort(sr_r))}, "fark": fark, "golge_sapma": sapma,
                           "pay_gerceklesen": _yuvarla((len(ks) + n_acik) / (len(ks) + n_acik + len(sr_r))) if (len(ks) + n_acik + len(sr_r)) else None,
                           "bedel_uyari": bool(toplam < KESIF_BEDEL_UYARI_R), "golge_yanli": bool(sapma["karar"] == "oner"),
                           "gosterim": [["Keşif işlemi", f"{len(ks)} kapalı, {n_acik} açık"],
                                        ["Keşif ort. sonuç", f"{_tr(k_s['ort_r'])} R ({yuz(k_s['kazanma'])} kazanma)"],
                                        ["ML1'in aldıkları", f"{_tr(a_s['ort_r'])} R ({yuz(a_s['kazanma'])} kazanma)"],
                                        ["Keşfin toplam bedeli", f"{_tr(toplam, 1)} R"]]}
    yarar = "evet" if (fark["ust"] is not None and fark["ust"] < 0 and fark["n"] >= N_TABAN) else ("hayir" if fark["karar"] == "oner" else "bilinmiyor")
    out["yarar"] = yarar
    out["karar"] = "oner" if (fark["karar"] == "oner" or out["bedel_uyari"] or out["golge_yanli"]) else ("kapat" if yarar == "evet" else "bekle")
    out["ilerleme"] = {"n": len(ks), "hedef": max(int(fark["n_gerekli"] or 0), N_TABAN, 1) if fark["karar"] == "bekle" else max(len(ks), 1), "birim": "ml1"}
    return out


# ----------------------------------------------------------------------------------------------------------- D3: yeni-eski kapisi
@olcum("yeni_eski_kiyas", grup="ML1 sağlığı", soru="Yeni model, sınav penceresinden önceki yayınlanmış modelden kötü mü (kötüyse yayınlanmaz)?", bakis="canli", tur="ozet",
       baslik="Yeni-eski kapısı", aciklama="Yeni paketi, sınav penceresinden önceki arşiv paketiyle aynı satırlarda kıyaslar; kanıtlı kötüyse yayını durdurur.",
       karar_noktasi="sürekli; art arda 3 engelleme olursa",
       karar_kurali="Otomatik (kodda): yeni paket, sınav penceresinden önceki yayınlanmış paketten aynı satırlarda %95 güvenle kötüyse yayınlanmaz. Art arda 3 engelleme olursa sahibe 'öğrenme bozuldu mu (veri kayması / gölge etiketi)' sorulur.",
       yarar_kurali="Evet = en az bir yayın engellendi; hayır = kıyas ≥ 5 kez yapıldı ve hiç engellemedi; aksi halde henüz bilinmiyor.")
def _yeni_eski_kiyas(yon, D) -> dict:
    og = yon.ogren
    if og is None:
        return {"durum": "veri_yok", "neden": "ogrenici_yok"}
    ss = getattr(og, "son_sinama", None)
    nedenler = list(og.sinama_nedenleri()) if callable(getattr(og, "sinama_nedenleri", None)) else []
    kiyas_n = int(og.sinama_kiyas_sayisi()) if callable(getattr(og, "sinama_kiyas_sayisi", None)) else 0
    kiyas = (ss or {}).get("kiyas") if isinstance(ss, Mapping) else None
    engel = sum(1 for x in nedenler if x == "sinama_eskiden_kotu")
    if kiyas is None and not nedenler:
        return {"durum": "veri_yok", "neden": "sinav_yok", "gosterim": [["Son kıyas", "yok (ilk yayın ya da arşiv kısa)"], ["Engellenen yayın", "0 / son 10 deneme"]]}
    if isinstance(kiyas, Mapping) and kiyas.get("fark_ort") is not None:
        f = float(kiyas["fark_ort"])
        son = f"yeni {_tr(f, 3)} log-kayıp ({'daha iyi' if f < 0 else 'daha kötü'}), {kiyas.get('n')} satır"
    else:
        son = "yok (ilk yayın ya da arşiv kısa)"
    yarar = "evet" if engel >= 1 else ("hayir" if kiyas_n >= 5 else "bilinmiyor")
    karar = "oner" if len(nedenler) >= 3 and all(x == "sinama_eskiden_kotu" for x in nedenler[-3:]) else ("kapat" if yarar == "hayir" else "bekle")
    return {"son": dict(kiyas) if isinstance(kiyas, Mapping) else None, "engellenen": int(engel), "kiyas_sayisi": kiyas_n, "karar": karar, "yarar": yarar,
            "gosterim": [["Son kıyas", son], ["Engellenen yayın", f"{engel} / son 10 deneme"]]}
