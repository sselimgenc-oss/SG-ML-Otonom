"""ML1 gorunum verisi (pano ML1 sekmesi, Telegram gunluk/haftalik ozet ve /ml1 AYNI sayilari kullanir). Yalniz stdlib, salt okunur.

`trader_core` `trader_ml`'i ice aktarmaz: kurulum -> fikir grubu eslemesi `trader_ml/ml1/groups.py::_GRUP_KURULUM`dan KOPYALANIR
(`GRUP_KURULUM`); ikisinin birebir ayni oldugu testle sinanir. Veri yeni tablo/sutun istemez: ML1'in her adaya verdigi puan karar
kaydinin `features` alaninda (`ml1_skor`, `ml1_esik`, `ml1_grup`), red nedeni `veto_reason`, girilen aday `final_action == "entered"`.
Esik koda yazilmaz: kaydin kendi `ml1_esik` degeri okunur. Eski tohum-ML1 sinavi (2026) YOK: ekranda yeni ML1'in durumu (asama, kapanan islem X/min_islem,
zaman dilimi sayilari, son orneklem-disi sinama) gosterilir.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any

from . import tg_sade as TS

TR = timezone(timedelta(hours=3))

# kurulum -> fikir grubu (trader_ml/ml1/groups.py::_GRUP_KURULUM ile birebir ayni olmali; testle sinanir)
GRUP_KURULUM: dict[str, tuple[str, ...]] = {
    "PULLBACK_1LEG": ("T1", "T1-SEVIYE", "IN1-MAGERI", "IN1-FIBO"),
    "PULLBACK_2LEG": ("H2",),
    "TREND_BREAKOUT": ("TF1", "IN1-HACIM"),
    "RANGE_EDGE": ("R1", "GF1-YATAY"),
    "LEVEL_RETEST": ("B1", "GF1-RETEST"),
    "FALSE_BREAK": ("F1", "GF1-SAHTE", "MF1-ICSAHTE"),
    "SQUEEZE_BREAK": ("S1",),
    "CHART_CONT": ("GF1-UCGEN", "GF1-BAYRAK"),
    "CHART_REVERSAL": ("GF1-IKILI", "GF1-OBO", "GF1-KAMA"),
    "CHANNEL_TLINE": ("GF1-KANAL", "PA2-TCIZGI"),
    "CANDLE_PIN": ("MF1-PINBAR",),
    "CANDLE_ENGULF": ("MF1-YUTAN",),
    "CANDLE_INSIDE": ("MF1-ICCUBUK",),
    "OSC_REVERSAL": ("IN1-RSI", "IN1-STOK", "IN1-UYUMSUZ"),
    "MA_CROSS": ("IN1-MAKESISIM", "IN1-MACD"),
    "MA_TREND_FLIP": ("IN1-KUMO",),
    "BAND_VWAP": ("IN1-BOLL", "IN1-BOLLKIR", "IN1-VWAP"),
    "SD_ZONE": ("PA2-BOLGE", "PA2-EMIRBLOK", "PA2-FVG", "PA2-ONCEKI"),
}
GRUP_AD: dict[str, str] = {
    "PULLBACK_1LEG": "Tek bacaklı geri çekilme", "PULLBACK_2LEG": "İki bacaklı geri çekilme", "TREND_BREAKOUT": "Trend kırılımı",
    "RANGE_EDGE": "Yatay piyasa kenarı", "LEVEL_RETEST": "Seviye yeniden testi", "FALSE_BREAK": "Sahte kırılım",
    "SQUEEZE_BREAK": "Sıkışma kırılımı", "CHART_CONT": "Grafik: devam formasyonu", "CHART_REVERSAL": "Grafik: dönüş formasyonu",
    "CHANNEL_TLINE": "Kanal / trend çizgisi", "CANDLE_PIN": "Mum: pin bar ailesi", "CANDLE_ENGULF": "Mum: yutan ailesi",
    "CANDLE_INSIDE": "Mum: iç çubuk ailesi",
    "OSC_REVERSAL": "Gösterge: aşırı satımdan dönüş", "MA_CROSS": "Gösterge: ortalama kesişimi",
    "MA_TREND_FLIP": "Gösterge: trend dönüşü", "BAND_VWAP": "Gösterge: bant / VWAP", "SD_ZONE": "Arz-talep bölgesi",
}
_SETUP_GRUP: dict[str, str] = {s: g for g, ss in GRUP_KURULUM.items() for s in ss}
ESKI_GRUP_AD = "Kaldırılan kollar (eski)"
DIGER_AD = "Diğer"

ZD_SIRA = ("1h", "4h", "1d")                  # giris zaman dilimleri (sahip karari: yalniz bu uc)
MIN_ISLEM_VARSAYILAN = 200                     # `ogrenme.min_islem` (durum dosyasi okunamazsa)
LIMIT_NEDENLERI = ("risk_denied", "max_positions", "entry_gate_closed")
AYNI_OLAY = "ml1_ayni_olay"
PAKET_YOK = "ml1_paket_yok"
OGRENME = "ogrenme"                            # features.ml1_neden: ogrenme asamasi (paket yok; aday puansiz gecer; ml1_skor yok)


# ----------------------------------------------------------------------------- adlar
def grup_kodu(setup: Any) -> str | None:
    """'T1@4h' / 'MF1-YUTAN' -> fikir grubu kodu; esleme yoksa (M1, DL1, HB1, C1 ve bilinmeyenler) None."""
    return _SETUP_GRUP.get(str(setup or "").partition("@")[0])


def grup_adi(kod: Any) -> str:
    """Grup kodu -> Turkce ad; bilinmeyen kod 'Diğer' (ham kod asla ekrana cikmaz)."""
    return GRUP_AD.get(str(kod or ""), DIGER_AD)


# ----------------------------------------------------------------------------- yardimcilar
def _f(x: Any) -> float | None:
    if isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _gun_basi(now: datetime, geri: int = 0) -> datetime:
    """TSI gunu baslangici (UTC), `geri` gun oncesi."""
    d0 = now.astimezone(TR).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=geri)
    return d0.astimezone(timezone.utc)


def _feat(d: Any, key: str) -> Any:
    ft = getattr(d, "features", None)
    return ft.get(key) if isinstance(ft, Mapping) else None


def skor(d: Any) -> float | None:
    """Kararin ML1 puani (sonlu sayi degilse None: puanlanmamis)."""
    return _f(_feat(d, "ml1_skor"))


def ogrenme_mi(d: Any) -> bool:
    """Kayit ogrenme asamasinda (puansiz) ML1 kapisindan gecmis mi (`features.ml1_neden == "ogrenme"`)."""
    return _feat(d, "ml1_neden") == OGRENME


def kesif_mi(d: Any) -> bool:
    """Kayit yayin sonrasi KESIF islemi mi (`features.ml1_kesif`). Kesif ML1'in aldigi islem sayilmaz (ML1 reddetti)."""
    return _feat(d, "ml1_kesif") is True


def ml1_mi(d: Any) -> bool:
    """ML1 kapisindan gecen kayit: puanli (suzme asamasi) YA DA ogrenme asamasi. Islem sayimlari bununla ayrilir (eski kol kaydi degil)."""
    return d is not None and (skor(d) is not None or ogrenme_mi(d))


def _nedenler(d: Any) -> set[str]:
    """Kararin red nedenleri (veto_reason ve skip_reason; 'gate:' oneki atilir)."""
    return {str(x).removeprefix("gate:") for x in (getattr(d, "veto_reason", None), getattr(d, "skip_reason", None)) if x}


def _istatistik(rows: Sequence[Any]) -> dict:
    """rows: kapanan islemler. n, kazanma (%), net_r, ort_r, kz. n == 0 -> sayilar None."""
    n = len(rows)
    if not n:
        return {"n": 0, "kazanma": None, "net_r": None, "ort_r": None, "kz": None}
    wins = sum(1 for t in rows if (t.realized_pnl or 0.0) > 0)
    net_r = math.fsum(r for r in (_f(t.r_multiple) for t in rows) if r is not None)
    return {"n": n, "kazanma": round(wins / n * 100.0, 1), "net_r": round(net_r, 4), "ort_r": round(net_r / n, 4),
            "kz": round(math.fsum(t.realized_pnl or 0.0 for t in rows), 4)}


def _toplam(rows: Sequence[Any]) -> dict:
    n = len(rows)
    return {"n": n, "net_r": round(math.fsum(r for r in (_f(t.r_multiple) for t in rows) if r is not None), 4),
            "kz": round(math.fsum(t.realized_pnl or 0.0 for t in rows), 4)}


def _tf_of(t: Any, d: Any) -> str:
    tf = str(getattr(d, "trigger_tf", "") or "")
    return tf or str(getattr(t, "setup", "") or "").partition("@")[2]


# ----------------------------------------------------------------------------- ozet
def ml1_ozet(decisions: Sequence[Any], closed: Sequence[Any], open_: Sequence[Any], now: datetime, ogr_durum: Any = None) -> dict:
    """Saf ozet: esik (kayittan), eleme (bugun / 7g), zaman dilimi tablosu, ogrenme durumu (`ogr`), ML1 toplami, ML1 oncesi islemler.
    `ogr_durum`: ogrenicinin `durum.json` icerigi (yoksa None: sayilar yalniz defterden)."""
    dec = {d.id: d for d in decisions}
    puanli = [d for d in decisions if skor(d) is not None]
    son = max(puanli, key=lambda d: d.bar_close_ts, default=None)
    esik = _f(_feat(son, "ml1_esik")) if son is not None else None

    def eleme(a: datetime) -> dict:
        sel = [d for d in puanli if d.bar_close_ts >= a]
        gecen = [d for d in sel if (e := _f(_feat(d, "ml1_esik"))) is not None and skor(d) >= e]
        islem = [d for d in sel if d.final_action == "entered" and not kesif_mi(d)]
        alinmayan = {"ayni_olay": 0, "limit": 0, "diger": 0}
        for d in gecen:
            if d.final_action == "entered":
                continue
            r = _nedenler(d)
            alinmayan["ayni_olay" if AYNI_OLAY in r else ("limit" if r & set(LIMIT_NEDENLERI) else "diger")] += 1
        return {"puanlanan": len(sel), "gecen": len(gecen), "islem": len(islem),
                "gecme_yuzde": round(len(gecen) / len(sel) * 100.0, 1) if sel else None, "alinmayan": alinmayan}

    ml1_islem, eski = [], []
    for t in closed:
        if t.exit_ts is None:
            continue
        d = dec.get(t.decision_id)
        if kesif_mi(d):
            continue                                                  # kesif: gercek kagit islem ama ML1'in aldigi degil (GOLGE sekmesinde)
        (ml1_islem if ml1_mi(d) else eski).append(t)
    acik_tf: dict[str, int] = {}
    for t in open_:
        d = dec.get(t.decision_id)
        if ml1_mi(d) and not kesif_mi(d):
            tf = _tf_of(t, d)
            acik_tf[tf] = acik_tf.get(tf, 0) + 1
    zd = []
    for kod in ZD_SIRA:
        sel = [t for t in ml1_islem if _tf_of(t, dec.get(t.decision_id)) == kod]
        zd.append({"kod": kod, "ad": TS.zd_adi(kod), **_istatistik(sel), "acik": acik_tf.get(kod, 0)})

    ilk7 = _gun_basi(now, 6)

    def ogrenme(a: datetime) -> dict:
        """Ogrenme asamasinda (puansiz) kapidan gecen adaylar ve bunlardan acilan islemler."""
        sel = [d for d in decisions if ogrenme_mi(d) and d.bar_close_ts >= a]
        return {"aday": len(sel), "islem": sum(1 for d in sel if d.final_action == "entered")}
    tum = _istatistik(ml1_islem)
    return {"esik": esik, "ogrenme": {"bugun": ogrenme(_gun_basi(now)), "7g": ogrenme(ilk7), "son_sinama": _sinama_of(ogr_durum)},
            "ogr": ogr_durumu(ogr_durum, len(ml1_islem), {z["kod"]: z["n"] for z in zd}, bool(puanli)),
            "eleme": {"bugun": eleme(_gun_basi(now)), "7g": eleme(_gun_basi(now, 6))},
            "zd": zd,
            "toplam": {k: tum[k] for k in ("n", "kazanma", "net_r", "kz")},
            "eski": {"n": len(eski), "kz": round(math.fsum(t.realized_pnl or 0.0 for t in eski), 4)} if eski else None}


# ----------------------------------------------------------------------------- fikir grubu tablosu
def _grup_adi_islem(t: Any, d: Any, *, eski_ayri: bool) -> str:
    kod = _feat(d, "ml1_grup") if d is not None else None
    kod = str(kod) if kod else grup_kodu(getattr(t, "setup", None))
    if kod is None:
        return ESKI_GRUP_AD if eski_ayri else DIGER_AD
    return grup_adi(kod)


def _grup_satirlari(pairs: Sequence[tuple[Any, Any]], *, eski_ayri: bool) -> list[dict]:
    by: dict[str, list[tuple[Any, Any]]] = {}
    for t, d in pairs:
        by.setdefault(_grup_adi_islem(t, d, eski_ayri=eski_ayri), []).append((t, d))
    out = []
    for ad, items in by.items():
        kol: dict[tuple[str, str], list[Any]] = {}
        for t, d in items:
            kol.setdefault((TS.kurulum_adi(getattr(t, "setup", None), getattr(t, "side", None)), TS.zd_adi(_tf_of(t, d))), []).append(t)
        kollar = []
        for (kad, zf), ts in kol.items():
            st = _istatistik(ts)
            kollar.append({"kol": kad, "zd": zf, **{k: st[k] for k in ("n", "kazanma", "net_r", "kz")}})
        kollar.sort(key=lambda r: (-(r["net_r"] or 0.0), r["kol"], r["zd"]))
        st = _istatistik([t for t, _ in items])
        out.append({"grup": ad, **{k: st[k] for k in ("n", "kazanma", "net_r", "kz")}, "kollar": kollar})
    out.sort(key=lambda r: (r["grup"] == ESKI_GRUP_AD, -(r["net_r"] or 0.0), r["grup"]))
    return out


def gruplar(decisions: Sequence[Any], closed: Sequence[Any]) -> dict:
    """{"ml1": ML1'in aldigi islemler, "tumu": tum kapanan islemler}; yalniz islemi olan gruplar/kollar. 'Kaldirilan kollar (eski)'
    yalniz `tumu` icinde ve en sonda."""
    dec = {d.id: d for d in decisions}
    kap = [(t, dec.get(t.decision_id)) for t in closed if t.exit_ts is not None]
    ml1 = [(t, d) for t, d in kap if ml1_mi(d) and not kesif_mi(d)]
    return {"ml1": _grup_satirlari(ml1, eski_ayri=False), "tumu": _grup_satirlari(kap, eski_ayri=True)}


# ----------------------------------------------------------------------------- durum rozeti ve sinav
def durum(decisions: Sequence[Any], now: datetime, aktif: Any) -> dict:
    """Ilk eslesen: ayarda kapali -> gri; son 24 saatte paket yok -> kirmizi; puanlanan var -> yesil; yoksa sari."""
    if aktif is not True:
        return {"metin": "Kapalı: adayları ML1 seçmiyor", "renk": "gri"}
    son24 = [d for d in decisions if d.bar_close_ts >= now - timedelta(hours=24)]
    if any(PAKET_YOK in _nedenler(d) for d in son24):
        return {"metin": "Sorun: ML1 modeli yüklenemedi; kural adayları atlanıyor", "renk": "kirmizi"}
    if any(skor(d) is not None for d in son24):
        return {"metin": "Açık: adayları ML1 seçiyor", "renk": "yesil"}
    if any(ogrenme_mi(d) for d in son24):
        return {"metin": "Öğrenme aşaması: model henüz yok, adaylar puanlanmadan alınıyor", "renk": "sari"}
    return {"metin": "Açık: son 24 saatte puanlanacak aday çıkmadı", "renk": "sari"}


SINAMA_NEDEN_METNI = {"sinama_eskiden_kotu": "yeni model öncekinden kötü"}


def sinama_metni(s: Any) -> str | None:
    """Ogrenicinin son orneklem-disi sinama denemesi (`durum.json` `son_sinama`) gecmediyse 'son deneme: geçmedi (<neden>)'; gectiyse/yoksa None."""
    if not isinstance(s, dict) or s.get("gecti") is not False:
        return None
    neden = s.get("neden") or "bilinmiyor"
    return f"son deneme: geçmedi ({SINAMA_NEDEN_METNI.get(str(neden), neden)})"


def _sinama_of(d: Any) -> dict | None:
    s = d.get("son_sinama") if isinstance(d, Mapping) else None
    return dict(s) if isinstance(s, Mapping) else None


def ogr_durumu(d: Any, kapanan_defter: int, tf: Mapping[str, int], puanli_var: bool) -> dict:
    """Yeni ML1'in durumu. Ogrenicinin `durum.json` varsa (asama, kapanan_islem, min_islem, kapali_islem_tf, son_sinama) o esas; yoksa defterden:
    asama = puanli karar var mi (suzme) yoksa ogrenme; kapanan = ML1 islemi sayisi."""
    d = d if isinstance(d, Mapping) else {}
    asama = d.get("asama") if d.get("asama") in ("ogrenme", "suzme") else ("suzme" if puanli_var else "ogrenme")
    kap = d.get("kapali_islem")
    mn = d.get("min_islem")
    tfd = d.get("kapali_islem_tf")
    return {"asama": asama, "kapanan": int(kap) if isinstance(kap, int) and not isinstance(kap, bool) else int(kapanan_defter),
            "min_islem": int(mn) if isinstance(mn, int) and not isinstance(mn, bool) and mn > 0 else MIN_ISLEM_VARSAYILAN,
            "tf": {k: int(tfd.get(k, 0)) for k in ZD_SIRA} if isinstance(tfd, Mapping) else {k: int(tf.get(k, 0)) for k in ZD_SIRA},
            "son_sinama": _sinama_of(d), "kaynak": "durum" if d else "defter",
            "sanal": int(d["sanal"]) if isinstance(d.get("sanal"), int) and not isinstance(d.get("sanal"), bool) else None,
            "gunluk_hiz": _f(d.get("gunluk_hiz")), "tahmini_varis": d.get("tahmini_varis") if isinstance(d.get("tahmini_varis"), str) else None,
            "gunluk_hiz_gercek": _f(d.get("gunluk_hiz_gercek")),
            "tahmini_varis_gercek": d.get("tahmini_varis_gercek") if isinstance(d.get("tahmini_varis_gercek"), str) else None,
            "sanal_kiyas": dict(d["sanal_kiyas"]) if isinstance(d.get("sanal_kiyas"), Mapping) else None, "sanal_agirlik_etkin": _f(d.get("sanal_agirlik_etkin")),
            "gercek": int(d["gercek"]) if isinstance(d.get("gercek"), int) and not isinstance(d.get("gercek"), bool) else None,
            "kalibrasyon": dict(d["kalibrasyon"]) if isinstance(d.get("kalibrasyon"), Mapping) else None,
            "gercek_kosulu": dict(d["gercek_kosulu"]) if isinstance(d.get("gercek_kosulu"), Mapping) else None}


def kalibrasyon_satiri(oz: Mapping) -> str | None:
    """Risk bandi kalibrasyon satiri (pano + Telegram AYNI metin). Blok yok ya da ogrenme asamasi: None."""
    o = oz.get("ogr") or {}
    k = o.get("kalibrasyon")
    if not isinstance(k, Mapping) or o.get("asama") == "ogrenme":
        return None
    n, mn = k.get("n"), k.get("min_islem")
    if not (isinstance(n, int) and isinstance(mn, int)):
        return None
    ece, mx = _f(k.get("ece")), _f(k.get("ece_maks"))
    yuzde = lambda v: int(round(v * 100))  # noqa: E731
    if n < mn:
        return f"Risk ayarı: her işlemde kasanın %1'i (puana göre ayarlama kapalı); açmak için {n}/{mn} ML1 işlemi gerekiyor"
    if not k.get("gecti"):
        return f"Risk ayarı: her işlemde kasanın %1'i (puana göre ayarlama kapalı); puanlar tutmadı (sapma %{yuzde(ece or 0.0)}, sınır %{yuzde(mx if mx is not None else 0.10)})"
    return f"Risk ayarı: puana göre ayarlama açık (puanlar tuttu: {mn}+ işlem, sapma %{yuzde(ece or 0.0)})"


def kayma_uyarisi(blok: Any) -> str | None:
    """Girdi kaymasi uyarisi (Telegram, sade Turkce; ozellik adi/PSI yok). Uyari yoksa None."""
    if not isinstance(blok, Mapping) or not blok.get("uyari"):
        return None
    asan = set(blok.get("asan") or [])
    en = [(a, v) for a, v in (blok.get("en_yuksek") or []) if a in asan and isinstance(v, (int, float))]
    if not en:
        return None
    return (f"Model verisi değişmiş: modelin kullandığı {len(asan) or len(en)} veri, eğitildiği dönemdekinden belirgin farklı davranıyor. "
            "Model, eğitildiği döneme benzemeyen veriyle puan veriyor olabilir.")


def kapi_uyarisi(blok: Any) -> str | None:
    """`kapi_karnesi` uyarisi (Telegram, sade Turkce). `uyari` True degilse None. Sayilar blogun kendi `ret` / `kabul` kesitlerinden."""
    if not isinstance(blok, Mapping) or blok.get("uyari") is not True:
        return None
    ret, kabul = blok.get("ret"), blok.get("kabul")
    if not (isinstance(ret, Mapping) and isinstance(kabul, Mapping)):
        return None
    kaynak = " (deneme olarak açılanlar)" if blok.get("kaynak") == "kesif" else " (bot açsaydı)"
    return (f"Model bazı işlemleri yanlış eliyor olabilir: reddettiği {int(ret.get('n') or 0)} işlem{kaynak} ortalama {r_metni(ret.get('ort_r'))}, "
            f"aldığı {int(kabul.get('n') or 0)} işlem ortalama {r_metni(kabul.get('ort_r'))} getirdi. Otomatik işlem yapılmadı.")


def _varis_gg(v: Any) -> str | None:
    try:
        return f"{v[8:10]}.{v[5:7]}"
    except (TypeError, IndexError):
        return None


def hiz_satiri(oz: Mapping) -> str | None:
    """'Hız: son 7 günde günde ortalama 1,2 gerçek işlem · doğruluk testine (28/~72) tahmini varış: 14.12' (pano + Telegram AYNI metin).
    Tahmini varış gerçek-işlem şartına bağlıysa (sınav tarihi gerçek işlemden geliyorsa) hız GERÇEK işlem hızıdır; yoksa sonucu bilinen (simülasyon dahil)
    işlem hızı. Ölçülemediyse None (satır gösterilmez)."""
    o = oz.get("ogr") or {}
    v = o.get("tahmini_varis")
    hg, vg = o.get("gunluk_hiz_gercek"), o.get("tahmini_varis_gercek")
    gercek_mi = bool(hg and hg > 0 and vg and v == vg)
    h = hg if gercek_mi else o.get("gunluk_hiz")
    if not h or h <= 0 or not v:
        return None
    gg = _varis_gg(v)
    if gg is None:
        return None
    k, g = o.get("gercek_kosulu"), o.get("gercek")
    gerekli = k.get("gercek_gerekli") if isinstance(k, Mapping) else None
    if isinstance(gerekli, int) and not isinstance(gerekli, bool):
        hedef = f"doğruluk testine ({int(g) if isinstance(g, int) and not isinstance(g, bool) else 0}/~{gerekli} gerçek işlem)"
    else:
        hedef = f"{o.get('min_islem', MIN_ISLEM_VARSAYILAN)} işleme"
    birim = "gerçek işlem" if gercek_mi else "sonucu bilinen işlem (simülasyon dahil)"
    return f"Hız: son 7 günde günde ortalama {TS.sayi(h, 1)} {birim} · {hedef} tahmini varış: {gg}"


def durum_satiri(oz: Mapping) -> str:
    """Öğrenme: 'ML1 öğrenme aşamasında, henüz puan vermiyor: gerçek işlem 28/72, simülasyon işlemi 278, sonucu bilinen toplam 306; doğruluk testi henüz yapılmadı'
    (pano + Telegram AYNI metin; başlık gerçek işlem sayısını gerekenle gösterir). Puan verme aşamasında: 'ML1 puan veriyor: N kapanan işlem'.
    Son örneklem-dışı sınama geçmediyse '(son deneme: geçmedi (<neden>))'; hiç deneme yoksa 'doğruluk testi henüz yapılmadı'."""
    o = oz.get("ogr") or {}
    n = o.get("kapanan", 0)
    mn = o.get("min_islem", MIN_ISLEM_VARSAYILAN)
    y, g = o.get("sanal"), o.get("gercek")
    k = o.get("gercek_kosulu")
    gerekli = k.get("gercek_gerekli") if isinstance(k, Mapping) else None
    gerekli = gerekli if isinstance(gerekli, int) and not isinstance(gerekli, bool) else None
    gi = isinstance(g, int) and not isinstance(g, bool)
    if o.get("asama") == "suzme":
        t = f"ML1 puan veriyor: {n} kapanan işlem"
    else:
        if gi and gerekli:
            t = f"ML1 öğrenme aşamasında, henüz puan vermiyor: gerçek işlem {g}/{gerekli}"
            if isinstance(y, int) and not isinstance(y, bool) and y > 0:
                t += f", simülasyon işlemi {y}"
            t += f", sonucu bilinen toplam {n}"
        elif gi and isinstance(y, int) and not isinstance(y, bool) and y > 0:
            t = f"ML1 öğrenme aşamasında, henüz puan vermiyor: gerçek işlem {g}, simülasyon işlemi {y} (sonucu bilinen {n}/{mn})"
        else:
            t = f"ML1 öğrenme aşamasında, henüz puan vermiyor: sonucu bilinen işlem {n}/{mn}"
    sn = sinama_metni(o.get("son_sinama"))
    if sn:
        t += f" ({sn})"
    elif o.get("asama") != "suzme" and not o.get("son_sinama"):
        t += "; doğruluk testi henüz yapılmadı"
    return t


def aciklama_satiri(oz: Mapping) -> str:
    """Panel ML1 sekmesi: asamaya gore 'ML1 ne yapiyor?' cumlesi (ogrenmede puan YOK; puanlamada esik)."""
    o = oz.get("ogr") or {}
    if o.get("asama") != "suzme":
        return ("Şu an öğrenme aşaması: kurallar aday bulur, ML1 henüz puan vermez; adaylar puanlanmadan alınır ve sonuçlarından model öğrenir. "
                "Aynı fırsat için tek işlem açılır.")
    esik = oz.get("esik")
    return ("Kurallar aday bulur; ML1 her adaya puan verir, puanı " + (f"{TS.sayi(esik, 2)} ve üstü olanlar" if isinstance(esik, (int, float)) else "yeterince yüksek olanlar")
            + " işleme girer. Aynı fırsat için tek işlem açar.")


def eleme_notu(oz: Mapping) -> str:
    """'Aday eleme' kartinda puanlanan aday yokken gosterilen not (ogrenmede aday puanlanmaz; sayilar tabloda)."""
    return "Öğrenme aşamasında aday puanlanmaz; adaylar puanlanmadan alınır."


def sanal_notu(oz: Mapping) -> str | None:
    """Yalniz panel ML1 sekmesinde kucuk gri not: simulasyon islemlerinin gercekle kiyasi / agirligi (sayilar `durum_satiri`nda; tekrar yok).
    Kiyas ve agirlik bilgisi yoksa None."""
    o = oz.get("ogr") or {}
    y = o.get("sanal")
    if not (isinstance(y, int) and y > 0):
        return None
    parca = []
    k = o.get("sanal_kiyas")
    if isinstance(k, Mapping):
        n, uyum, dr = k.get("n"), _f(k.get("isaret_uyumu")), _f(k.get("ort_mutlak_dr"))
        if isinstance(n, int) and not isinstance(n, bool) and n >= 1 and uyum is not None and dr is not None:
            parca.append(f"simülasyon gerçekle kıyaslandı (n={n}): yön uyumu %{int(round(uyum * 100))}, ort. |ΔR| {TS.sayi(dr, 2)}")
    w = _f(o.get("sanal_agirlik_etkin"))
    if w is not None and w < 1.0:
        parca.append("simülasyon işlemlerinin ağırlığı " + TS.sayi(w, 2).rstrip("0").rstrip(","))
    return ("Öğrenme verisi: " + " · ".join(parca)) if parca else None


def tf_satiri(oz: Mapping) -> str:
    """'Zaman dilimine göre kapanan işlem sayısı: 1 saat 12 · 4 saat 5 · 1 gün 3'."""
    tf = (oz.get("ogr") or {}).get("tf") or {}
    kisa = {"1h": "1 saat", "4h": "4 saat", "1d": "1 gün"}
    return "Zaman dilimine göre kapanan işlem sayısı: " + " · ".join(f"{kisa[k]} {int(tf.get(k, 0))}" for k in ZD_SIRA)


# ----------------------------------------------------------------------------- Telegram metinleri (pano ile ayni sayilar)
def r_metni(x: Any) -> str:
    v = _f(x)
    return "—" if v is None else f"{TS.isaretli(v)} R"


def usd_metni(x: Any) -> str:
    v = _f(x)
    return "—" if v is None else f"{TS.isaretli(v)} $"
