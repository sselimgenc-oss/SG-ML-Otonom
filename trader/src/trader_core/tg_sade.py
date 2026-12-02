"""Telegram mesajlarini seyrek ve sade tutan katman (kullanici: teknik olmayan, Turkce).

Saf bicimleyiciler + kucuk bir durum defteri. Kurallar:
  * her mesaj "[ML] " ile baslar; en cok 6 satir (gunluk/haftalik ozet 10); mesaj basina en cok bir emoji (yalniz ilk satirda, izinli kume);
    dosya/servis/modul/kod adi, alt cizgi, journalctl/sunucu yok;
  * uyari sirasi: ne oldu -> ne yapiliyor -> "Senden: ..." (yalniz teknik olmayan biri bir sey yapabiliyorsa);
  * ayni uyari 6 saatte bir (EK_HATIRLATMA_SAAT); duzelince tek "Duzeldi"; "Bot durdu" bu kuraldan muaf;
  * gunluk zarar uyarisi sinirin %80'inde gunde bir kez.
Motor bu modulu ice aktarmaz; yalniz stdlib.
"""
from __future__ import annotations

import json
import logging
import os
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, NamedTuple

log = logging.getLogger(__name__)
ETIKET = "[ML] "
EK_HATIRLATMA_SAAT = 6
MAX_SATIR = 6
MAX_SATIR_OZET = 10
UYARI_ORANI = 0.80          # limitin %80'i
BOT_AD = {"learner": "öğrenen"}     # panelde gorunen ad (panel.js BOT_AD)
TR = timezone(timedelta(hours=3))

_YASAK = re.compile(r"journalctl|systemctl|sunucu|\.py\b|\.service\b|\.timer\b|\.json\b|\.sqlite\b|_", re.I)
# izinli emoji kumesi: acilis yonu, kapanis sonucu, dikkat, acil, duzeldi, gunluk, haftalik
EMOJI_IZINLI = ("🟩", "🟥", "🟢", "🔻", "⚪", "⚠", "🔴", "✅", "🌙", "🗓")
_EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2139\u2934\u2935\u3030\u303D]")


# ----------------------------------------------------------------------------- bicim
def sayi(x: float, nd: int = 2) -> str:
    """1234.5 -> '1.234,50' (Turkce)."""
    s = f"{abs(float(x)):,.{nd}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s


def isaretli(x: float, nd: int = 2) -> str:
    """Isaretli sayi; gosterilen basamaga yuvarlaninca sifir ise isaretsiz ('0,00')."""
    if round(float(x), nd) == 0:
        return sayi(0, nd)
    return ("+" if float(x) >= 0 else "−") + sayi(x, nd)


def yuzde_isaretli(x: float, nd: int = 2) -> str:
    """Isaretli yuzde: '−%0,18' / '+%1,20' (gosterilen basamaga yuvarlaninca sifir ise '%0,00')."""
    if round(float(x), nd) == 0:
        return "%" + sayi(0, nd)
    return ("+" if float(x) >= 0 else "−") + "%" + sayi(x, nd)


# ----------------------------------------------------------------------------- ortak gosterim tanimlari (pano + gunluk ozet + Telegram)
# KASA = equity (cuzdan + acik K/Z). Alt satir: "gerceklesen X · acik Y" (X + Y = kasa). Mutabakat'in cuzdan rakami "cuzdan" adini tasir.
BAYAT_SARI_S = 120        # durum dosyasi bu kadar sn'den eskiyse sari ("son bilinen" etiketi)
BAYAT_KIRMIZI_S = 600     # bu kadar sn'den eskiyse kirmizi ("Bot yanit vermiyor")


def bayat_seviyesi(age_s: Any) -> str:
    """TEK bayatlik kurali (pano, gunluk ozet, /durum): 'taze' (<=120 sn) | 'sari' (<=600 sn) | 'kirmizi'. Bilinmiyorsa 'kirmizi'."""
    try:
        a = float(age_s)
    except (TypeError, ValueError):
        return "kirmizi"
    if not math.isfinite(a):
        return "kirmizi"
    return "taze" if a <= BAYAT_SARI_S else ("sari" if a <= BAYAT_KIRMIZI_S else "kirmizi")


def acik_komisyon(pozisyonlar: Any) -> float | None:
    """Durum dosyasindaki acik pozisyonlarin giris komisyonu toplami (`fee_paid_entry`); alan yoksa (eski motor) None."""
    top = 0.0
    for p in pozisyonlar or []:
        v = p.get("fee_paid_entry") if isinstance(p, Mapping) else None
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            return None
        top += float(v)
    return top


def kasa_ayrisimi(equity: Any, unrealized: Any, giris_komisyon: Any = None) -> dict | None:
    """TEK kasa tanimi: kasa = equity; acik = acik K/Z (giris komisyonu dusulmus, yani NET); gerceklesen = kasa - acik. Her yerde ayni sayilar.
    equity yoksa None. unrealized yoksa acik/gerceklesen None."""
    eq, u = _sayi_mi(equity), _sayi_mi(unrealized)
    if eq is None:
        return None
    if u is None:
        return {"kasa": eq, "acik": None, "gerceklesen": None, "komisyon": None}
    k = _sayi_mi(giris_komisyon) or 0.0
    acik = u - k
    return {"kasa": eq, "acik": acik, "gerceklesen": eq - acik, "komisyon": k}


def kasa_alt_metni(k: Mapping | None) -> str:
    """'gerçekleşen 1.996,37 $ · açık +54,64 $' (yoksa '')."""
    if not k or k.get("acik") is None:
        return ""
    return f"gerçekleşen {sayi(k['gerceklesen'])} $ · açık {isaretli(k['acik'])} $"


def zirveden_dusus(equity: Any, zirve: Any, baslangic: Any = None) -> dict | None:
    """TEK zirveden dusus tanimi (pano, gunluk ozet, Telegram): donem basindan beri equity zirvesine gore GUNCEL dusus (kasa/zirve - 1).
    `zirve` (motorun yazdigi equity en yuksegi) yoksa tepe = max(baslangic, kasa) ('baslangic' kaynagi). {mutlak (<=0), yuzde (<=0), tepe, kaynak}."""
    eq = _sayi_mi(equity)
    if eq is None:
        return None
    z, b = _sayi_mi(zirve), _sayi_mi(baslangic)
    if z is not None and z > 0:
        kaynak, tepe = "zirve", max(z, eq)
    elif b is not None and b > 0:
        kaynak, tepe = "baslangic", max(b, eq)
    else:
        return None
    return {"mutlak": eq - tepe, "yuzde": (eq / tepe - 1.0) * 100.0, "tepe": tepe, "kaynak": kaynak}


def surum_kisa(release_file: str | None = None) -> str:
    """Calisan surumun kisa commit kodu (`/etc/trader-release` COMMIT=...; TRADER_RELEASE_FILE ile degisir); okunamazsa '?'."""
    yol = release_file or os.environ.get("TRADER_RELEASE_FILE") or "/etc/trader-release"
    try:
        for ln in Path(yol).read_text(encoding="utf-8", errors="replace").splitlines():
            if ln.startswith("COMMIT="):
                v = re.sub(r"[^0-9a-fA-F]", "", ln.partition("=")[2])[:7]
                return v.lower() or "?"
    except OSError:
        pass
    return "?"


def surum_damgasi(now: datetime, release_file: str | None = None) -> str:
    """'Sürüm 7191208 · 02.12 21:00 TSİ' (pano alt satiri ve gunluk ozet; surum + uretim zamani)."""
    return f"Sürüm {surum_kisa(release_file)} · {now.astimezone(TR).strftime('%d.%m %H:%M')} TSİ"


def donem_metni(bas_ts: Any, bakiye: Any = None) -> str | None:
    """'Dönem: 02.12 04:00 TSİ'den beri (kasa 2.000,00 $ ile sıfırlandı)' (pano_baslangic.json'dan; yoksa None)."""
    try:
        d = datetime.fromisoformat(str(bas_ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    b = _sayi_mi(bakiye)
    return f"Dönem: {d.astimezone(TR).strftime('%d.%m %H:%M')} TSİ'den beri" + (f" (kasa {sayi(b)} $ ile başladı)" if b else "")


def _sayi_mi(x: Any) -> float | None:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return float(x) if math.isfinite(x) else None


def coin(pair: Any) -> str:
    """'SOL/USDT' -> 'SOL'."""
    s = str(pair or "?").upper().split(":")[0]
    for suf in ("/USDT", "/USDC", "/BUSD", "USDT"):
        if s.endswith(suf) and len(s) > len(suf):
            return s[: -len(suf)]
    return s.split("/")[0]


def yon(side: Any) -> str:
    return "long" if str(side).lower() in ("long", "buy", "b", "uzun") else "short"


def yon_tr(side: Any) -> str:
    """Mesaj metinleri icin 'uzun'/'kısa' (karsilastirmalar `yon()` ile 'long'/'short' kalir)."""
    return "uzun" if yon(side) == "long" else "kısa"


def fiyat_hane(v: float) -> int:
    """Gosterilecek ondalik sayisi: en az 4 anlamli hane (>= 1000 $ icin 2 ondalik). 9,051 / 0,1234 / 0,003508. Pano (panel.js px) AYNI kurali uygular."""
    a = abs(float(v))
    if a == 0 or a >= 1000:
        return 2
    e = int(f"{a:.16e}".split("e")[1])                # ondalik us: floor(log10(a)); metinden okunur (JS toExponential ile ayni)
    return max(2, min(3 - e, 12))


def fiyat(x: Any) -> str:
    """TEK fiyat bicimi (Telegram + pano): en az 4 anlamli hane, en az 2 ondalik (sondaki gereksiz sifirlar atilir); Turkce ayraclar.
    Ornek: 2.001,00 · 9,051 · 8,87 · 0,1234 · 0,003508 (1000PEPE). Sayi degilse '?'."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "?"
    if not math.isfinite(v):
        return "?"
    nd = fiyat_hane(v)
    t = sayi(v, nd)
    if "," in t and nd > 2:
        ip, ond = t.split(",")
        t = ip + "," + ond.rstrip("0").ljust(2, "0")
    return ("-" if v < 0 and any(c in "123456789" for c in t) else "") + t


def temizle(text: str) -> str:
    """Kullaniciya gitmemesi gereken izleri atar: alt cizgi, dosya/servis adi, sunucu/journalctl."""
    t = re.sub(r"\b[\w-]+\.(py|service|timer|json|sqlite|sh|md)\b", "", str(text))
    t = re.sub(r"journalctl\S*|systemctl\S*", "", t, flags=re.I)
    t = re.sub(r"\bsunucu(da|dan|nun|ya|yu)?\b", "bilgisayar", t, flags=re.I)
    t = t.replace("_", " ")
    return re.sub(r"[ \t]{2,}", " ", t).strip()


def etiketle(text: str) -> str:
    return text if text.startswith(ETIKET) else ETIKET + text


def kontrol(text: str, max_satir: int = MAX_SATIR) -> list[str]:
    """Bicim ihlalleri (bos liste = uygun). Testler ve savunma amacli."""
    out = []
    if not text.startswith(ETIKET):
        out.append("onek")
    if len(text.splitlines()) > max_satir:
        out.append("satir")
    if _YASAK.search(re.sub(r"(?<![\w.])/[a-z0-9_]+", "", text)):          # komut adlari (/hepsini_kapat) alt cizgi sayilmaz
        out.append("yasak")
    emojiler = _EMOJI_RE.findall(text)
    if len(emojiler) > 1 or any(e not in EMOJI_IZINLI for e in emojiler) or _EMOJI_RE.search("\n".join(text.splitlines()[1:])):
        out.append("emoji")
    return out


def _bagla(satirlar: list[str], max_satir: int = MAX_SATIR) -> str:
    satirlar = [s for s in satirlar if s]
    return etiketle("\n".join(satirlar[:max_satir]))


# ----------------------------------------------------------------------------- kol adi
_TF_TR = {"1h": "1 saat", "4h": "4 saat", "1d": "1 gün", "5m": "5 dakika", "1m": "1 dakika",
          "30m": "30 dakika", "1w": "1 hafta"}
# kurulum kodu -> Turkce ad (kaynak: src/trader_engine/strategies/arms/*.py belge dizgileri)
# 30.11: H2-MINI, B1-BOLGE, S1-OLCULU, GF1-KUPA/UCLU/FLAMA/TREND, IN1-RSIDONUS kalan kimlige katildi (arms.BIRLESEN_KURULUM); bu adlar YALNIZ eski defter/
# acik pozisyon satirlarinin gosterimi icin kalir (yeni sinyal kalan kimlikle, alt tur `alt:<KOD>` etiketiyle gelir).
KURULUM_AD = {"T1": "Trend geri çekilmesi", "R1": "Yatay piyasa kenarı", "TF1": "Trend kırılımı", "B1": "Kırılım yeniden testi",
              "H2": "İki bacaklı geri çekilme", "S1": "Sıkışma kırılımı", "F1": "Sahte kırılım dönüşü",
              # 24.11 kullanici karari: formasyon kutuphanesi (MF1 mum formasyonlari)
              "MF1-DELICI": "Mum: delici çizgi",
              "MF1-ICSAHTE": "Mum: iç çubuk sahte kopuş", "MF1-DISBAR": "Mum: dış bar", "MF1-YUTAN": "Mum: yutan",
              "MF1-HARAMI": "Mum: harami", "MF1-CIMBIZ": "Mum: cımbız dip",
              "MF1-PINBAR": "Mum: pin bar", "MF1-ICCUBUK": "Mum: iç çubuk",
              # 24.11 kullanici karari: PA varyantlari (ana kol kimligi + varyant)
              "B1-BOLGE": "Kırılım yeniden testi: bölge", "H2-MINI": "İki bacaklı geri çekilme: mini çizgi", "S1-OLCULU": "Sıkışma kırılımı: ölçülü hedef", "T1-GERI3": "Trend geri çekilmesi: 3 düşen tepe", "T1-SEVIYE": "Trend geri çekilmesi: eski direnç",
              # 24.11 kullanici karari: formasyon kutuphanesi (GF1 grafik + IN1 gosterge)
              "GF1-OBO": "Grafik: ters omuz baş omuz",
              "GF1-UCLU": "Grafik: üçlü dip",
              "GF1-KUPA": "Grafik: kupa kulp",
              "GF1-IKILI": "Grafik: ikili dip",
              "GF1-KAMA": "Grafik: düşen kama",
              "GF1-UCGEN": "Grafik: üçgen",
              "GF1-BAYRAK": "Grafik: bayrak",
              "GF1-FLAMA": "Grafik: flama",
              "GF1-RETEST": "Grafik: kırılım retesti",
              "GF1-SAHTE": "Grafik: sahte kırılım",
              "GF1-TREND": "Grafik: düşen kanal",
              "GF1-KANAL": "Grafik: kanal dibi",
              "GF1-YATAY": "Grafik: yatay direnç kırılımı",
              "IN1-UYUMSUZ": "Gösterge: RSI uyumsuzluğu",
              "IN1-MAKESISIM": "Gösterge: SMA50/200 kesişimi",
              "IN1-KUMO": "Gösterge: bulut üstü kırılımı",
              "IN1-TK": "Gösterge: tenkan/kijun kesişimi",
              "IN1-FIBO": "Gösterge: fibonacci geri çekilme",
              "IN1-HACIM": "Gösterge: hacimli kırılım",
              "IN1-RSI": "Gösterge: RSI 30 dönüşü",
              "IN1-RSIDONUS": "Gösterge: RSI 30 üstüne dönüş",
              "IN1-RSI2": "Gösterge: RSI(2) dip",
              "IN1-STOK": "Gösterge: stokastik kesişimi",
              "IN1-MACD": "Gösterge: MACD kesişimi",
              "IN1-MAGERI": "Gösterge: EMA20 geri çekilmesi",
              "IN1-BOLLKIR": "Gösterge: Bollinger üst bant kırılımı",
              "IN1-VWAP": "Gösterge: VWAP üstüne geçiş",
              "IN1-FIYATMA": "Gösterge: fiyat SMA50 üstüne geçiş",
              "IN1-HIZLIMA": "Gösterge: EMA4/EMA9 kesişimi",
              "IN1-BOLL": "Gösterge: Bollinger alt bant dönüşü",
              # 24.11 kullanici karari: formasyon kutuphanesi (PA2 price action formasyonlari)
              "PA2-EMIRBLOK": "Fiyat: emir bloğu", "PA2-BOLGE": "Fiyat: talep bölgesi", "PA2-FVG": "Fiyat: değer boşluğu",
              "PA2-ONCEKI": "Fiyat: önceki dönem dibi", "PA2-TCIZGI": "Fiyat: trend çizgisi",
              }


# Short yon etiketleri: kutuphane/PA dedektorleri long uzayinda yazilir, short = fiyat aynasi (o,h,l,c -> -o,-l,-h,-c); burada
# her kurulumun AYNALANMIS anlami yazilir (KURULUM_AD long sozlugunun karsiligi). Her etkin kurulum burada bulunmak zorunda.
KURULUM_AD_SHORT = {
    "T1": "Düşüş trendi: tepkiden satış", "R1": "Yatay piyasa üst kenarı", "TF1": "Trend aşağı kırılımı", "B1": "Aşağı kırılım yeniden testi",
    "H2": "Düşüş trendi: iki bacaklı tepkiden satış", "S1": "Sıkışma aşağı kırılımı", "F1": "Sahte yukarı kırılım dönüşü",
    "MF1-DELICI": "Mum: kara bulut örtüsü", "MF1-ICSAHTE": "Mum: iç çubuk sahte yukarı kopuş", "MF1-DISBAR": "Mum: ayı dış bar",
    "MF1-YUTAN": "Mum: ayı yutan", "MF1-HARAMI": "Mum: ayı harami", "MF1-CIMBIZ": "Mum: cımbız tepe",
    "MF1-PINBAR": "Mum: pin bar (üst fitil)", "MF1-ICCUBUK": "Mum: iç çubuk aşağı kırılımı",
    "B1-BOLGE": "Aşağı kırılım yeniden testi: bölge", "H2-MINI": "Düşüş trendi: iki bacaklı tepkiden satış (mini çizgi)",
    "S1-OLCULU": "Sıkışma aşağı kırılımı: ölçülü hedef", "T1-GERI3": "Düşüş trendi: 3 yükselen dibin kırılımıyla satış",
    "T1-SEVIYE": "Düşüş trendi: eski destekten (artık direnç) satış",
    "GF1-OBO": "Grafik: omuz baş omuz", "GF1-UCLU": "Grafik: üçlü tepe", "GF1-KUPA": "Grafik: ters kupa kulp",
    "GF1-IKILI": "Grafik: ikili tepe", "GF1-KAMA": "Grafik: yükselen kama", "GF1-UCGEN": "Grafik: üçgen aşağı kırılımı",
    "GF1-BAYRAK": "Grafik: ayı bayrağı", "GF1-FLAMA": "Grafik: ayı flaması", "GF1-RETEST": "Grafik: aşağı kırılım retesti",
    "GF1-SAHTE": "Grafik: sahte yukarı kırılım", "GF1-TREND": "Grafik: yükselen kanal", "GF1-KANAL": "Grafik: kanal tepesi",
    "GF1-YATAY": "Grafik: yatay destek kırılımı",
    "IN1-UYUMSUZ": "Gösterge: RSI ayı uyumsuzluğu", "IN1-MAKESISIM": "Gösterge: SMA50/200 ölüm kesişimi",
    "IN1-KUMO": "Gösterge: bulut altı kırılımı", "IN1-TK": "Gösterge: tenkan/kijun aşağı kesişimi",
    "IN1-FIBO": "Gösterge: fibonacci tepkisinden satış", "IN1-HACIM": "Gösterge: hacimli aşağı kırılım",
    "IN1-RSI": "Gösterge: RSI 70 dönüşü", "IN1-RSIDONUS": "Gösterge: RSI 70 altına dönüş", "IN1-RSI2": "Gösterge: RSI(2) tepe",
    "IN1-STOK": "Gösterge: stokastik aşağı kesişimi", "IN1-MACD": "Gösterge: MACD aşağı kesişimi",
    "IN1-MAGERI": "Gösterge: EMA20'ye tepkiden satış", "IN1-BOLLKIR": "Gösterge: Bollinger alt bant kırılımı",
    "IN1-VWAP": "Gösterge: VWAP altına geçiş", "IN1-FIYATMA": "Gösterge: fiyat SMA50 altına geçiş",
    "IN1-HIZLIMA": "Gösterge: EMA4/EMA9 aşağı kesişimi", "IN1-BOLL": "Gösterge: Bollinger üst bant dönüşü",
    "PA2-EMIRBLOK": "Fiyat: satış emir bloğu", "PA2-BOLGE": "Fiyat: arz bölgesi", "PA2-FVG": "Fiyat: düşüş değer boşluğu",
    "PA2-ONCEKI": "Fiyat: önceki dönem tepesi", "PA2-TCIZGI": "Fiyat: düşen trend çizgisi",
}


def etiket_kodu(setup: Any) -> str:
    return str(setup or "?").strip().partition("@")[0]


def kurulum_adi(setup: Any, side: Any = None) -> str:
    """Kurulum kodu -> okunur ad. `side` verilir ve short ise aynalanmis (short) ad; yoksa/long ise long ad (eski davranis)."""
    s = etiket_kodu(setup)
    if side is not None and yon(side) == "short":
        return KURULUM_AD_SHORT.get(s) or KURULUM_AD.get(s, s)
    return KURULUM_AD.get(s, s)


def etiket(setup: Any, side: Any = None) -> str:
    """Yon duyarli kurulum etiketi (kurulum_adi ile ayni; Telegram ve panel bu adla cagirir)."""
    return kurulum_adi(setup, side)


def kol_adi(setup: Any, tf: Any = None, side: Any = None) -> str:
    """Kol/kurulum kimligi -> okunur Turkce ad: 'T1@4h' -> 'Trend geri çekilmesi · 4 saat', 'R1@1d' -> 'Yatay piyasa kenarı · 1 gün'.
    `tf` ayrica verilirse (setup '@' icermiyorsa) o kullanilir. `side` short ise yon duyarli (aynalanmis) ad. Telegram ve panel AYNI fonksiyonu kullanir."""
    s = str(setup or "?").strip()
    _, _, zf = s.partition("@")
    zf = zf or str(tf or "")
    ad = kurulum_adi(s, side)
    return f"{ad} · {_TF_TR.get(zf, zf)}" if zf else ad


def trade_kol(t: Any) -> str:
    """Ledger TradeRecord -> kol adi (arm_id yoksa setup@trigger_tf)."""
    return kol_adi(getattr(t, "arm_id", None) or getattr(t, "setup", None), getattr(t, "trigger_tf", None), getattr(t, "side", None))


# ----------------------------------------------------------------------------- islem mesajlari
def ilk_buyuk(t: str) -> str:
    """Turkce baş harf büyütme ('iz süren stop' -> 'İz süren stop')."""
    return {"i": "İ", "ı": "I"}.get(t[:1], t[:1].upper()) + t[1:]


def sure_metni(a: datetime | None, b: datetime | None) -> str:
    """'45 dk', '6s 20dk', '2g 3s' (pano ve Telegram ayni biçim)."""
    if a is None or b is None:
        return "—"
    m = max(int((b - a).total_seconds() // 60), 0)
    if m < 60:
        return f"{m} dk"
    if m < 1440:
        return f"{m // 60}s {m % 60}dk" if m % 60 else f"{m // 60}s"
    return f"{m // 1440}g {(m % 1440) // 60}s" if (m % 1440) // 60 else f"{m // 1440}g"


def zd_adi(zd: Any) -> str:
    """'4h' -> '4 saat' (zaman dilimi kodu ya da hazır ad)."""
    z = str(zd or "")
    return _TF_TR.get(z, z)


def iyelik_belirtme(n: int) -> str:
    """Sayi + 3. kisi iyelik + belirtme eki, sayinin okunusuna gore: 9 -> "'unu" (dokuzu), 61 -> "'ini" (altmis biri), 2 -> "'sini"."""
    n = abs(int(n))
    t = {0: "'ı", 1: "'ini", 2: "'sini", 3: "'ünü", 4: "'ünü", 5: "'ini", 6: "'sını", 7: "'sini", 8: "'ini", 9: "'unu"}
    o = {1: "'unu", 2: "'sini", 3: "'unu", 4: "'ını", 5: "'sini", 6: "'ını", 7: "'ini", 8: "'ini", 9: "'ını"}      # on, yirmi, otuz, ...
    if n == 0:
        return t[0]
    if n % 10:
        return t[n % 10]
    if n % 100:
        return o[(n % 100) // 10]
    if n % 1000:
        return "'ünü"                       # yuz
    if n % 1000000:
        return "'ini"                       # bin
    return "'unu"                           # milyon


def puan_metni(puan: Any) -> str | None:
    """ML1 puani 2 ondalik ('0,63'); sayi degilse None."""
    try:
        v = float(puan)
    except (TypeError, ValueError):
        return None
    return sayi(v, 2) if math.isfinite(v) else None


def _tutar(x: Any, kucuk_nd: int = 2) -> str:
    """Dolar tutari: 10 $ ve ustu tam sayi, 10 $ alti 2 ondalik (0,40 $ '0 $' gorunmez)."""
    v = abs(float(x))
    return sayi(x, 0 if v >= 10 else kucuk_nd)


def islem_acildi(kol: str, pair: Any, side: Any, giris: Any, tutar: Any, stop: Any, *, zd: Any = None, puan: Any = None,
                 risk: Any = None, kaldirac: Any = None, hedef: Any = None) -> str:
    """En cok 4 satir: yon/coin/zaman dilimi · kurulum adi · giris/stop/hedef · pozisyon buyuklugu (+ kaldirac, teminat, risk). `kol` kurulum adi ya da
    'kurulum · zaman dilimi' olabilir. Bilinmeyen ('?') ya da 0 degerler yazilmaz, satir atlanir. `puan` verilebilir ama mesajda gosterilmez."""
    ad, _, zf = str(kol).partition(" · ")
    ad = "" if ad.strip() in ("", "?") else ad
    zd_t = zd_adi(zd) or zf
    fiy = [f"{e} {fiyat(v)}" for e, v in (("Giriş", giris), ("Stop", stop), ("Hedef", hedef)) if fiyat(v) != "?" and (e != "Hedef" or _pozitif(v) is not None)]
    tt = _pozitif(tutar)
    poz = ""
    if tt is not None:
        poz = f"{_tutar(tt)} $"
        kal = _pozitif(kaldirac)
        if kal is not None:
            poz += f" ({sayi(kal, 0 if float(kal).is_integer() else 1)}x, teminat {_tutar(tt / kal)} $)"
    rk = _pozitif(risk)
    r = f"Risk {_tutar(rk)} $" if rk is not None else ""
    son = " · ".join(x for x in ((f"Pozisyon {poz}" if poz else ""), r) if x)
    return _bagla([f"{'🟩' if yon(side) == 'long' else '🟥'} {coin(pair)} {yon_tr(side)} açıldı" + (f" · {zd_t}" if zd_t else ""),
                   ad, " · ".join(fiy), son])


def _pozitif(x: Any) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def _sonlu(x: Any) -> bool:
    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


# kaldirilan kol aileleri (motordaki KALDIRILAN_KOLLAR ile esitligi testle sinanir; trader_engine ice aktarilmaz)
KALDIRILAN_AILELER = ("M1", "DL1", "HB1", "C1")


def kol_ailesi(setup: Any) -> str:
    return str(setup or "").partition("@")[0].split("-")[0]


# defter kodu -> (etiket, aciklama). stop / force_exit kosula gore ayrilir (kapanis_neden)
KAPANIS_NEDEN = {
    "stop": ("stop", "Zarar durdurma seviyesine geldi."),
    "trail_stop": ("iz süren stop", "Fiyatı izleyen stop çalıştı."),
    "target": ("kâr al", "Hedef fiyata ulaştı."),
    "time_stop": ("süre doldu", "İşlem izin verilen sürede sonuçlanmadı; bot kapattı."),
    "regime_flip": ("piyasa değişti", "Piyasa yapısı işlemin tersine döndü; bot kapattı."),
    "other": ("bot kendi kuralıyla kapattı",
              "Stop ya da hedefe gelmeden bot kendi kuralıyla kapattı (formasyonun çıkış kuralı ya da koruma)."),
    "kasa_sifirla": ("kasa sıfırlandı", "Kasa sıfırlama için pozisyon kapatıldı (işlem sonucu değildi)."),
    "manual": ("elle (borsadan)", "Pozisyon bot dışında, borsadan kapatıldı."),
    "liquidation": ("tasfiye", "Borsa pozisyonu zorla kapattı."),
}
_STOP_KAR = ("kâr al (stop)", "Stop kâra taşınmıştı; kârla kapandı.")
_KOL_KALDIRILDI = ("kol kaldırıldı", "Bu işlemi açan kol sistemden kaldırıldı; bot açık pozisyonunu kapattı.")
_ZORUNLU = ("bot kapattı (zorunlu)", "Acil durdurma ya da zorunlu kapatma.")
_BILINMIYOR = ("bilinmiyor", "Kapanış nedeni kayıtta yok.")


def _kapanis(kod: Any, pnl: float | None, setup: Any, hedef: Any = None) -> tuple[str, str]:
    k = str(kod or "")
    # Hedefli (iz sürmeyen) kolda stop yalnız başa-baş ile taşınabilir; motor bu çıkışı `trail_stop` diye kaydeder (ML1 simülasyonuyla
    # birebir eşdeğerlik için kayıt kodu değişmez) -> gösterimde kârdaysa "kâr al (stop)".
    if k == "trail_stop" and hedef is not None and pnl is not None and pnl > 0:
        return _STOP_KAR
    if k == "stop" and pnl is not None and pnl > 0:
        return _STOP_KAR
    if k == "force_exit":
        return _KOL_KALDIRILDI if kol_ailesi(setup) in KALDIRILAN_AILELER else _ZORUNLU
    return KAPANIS_NEDEN.get(k, _BILINMIYOR)


def kapanis_neden(kod: Any, pnl: float | None = None, setup: Any = None, hedef: Any = None) -> str:
    """Kapanis nedeni -> dürüst sade etiket (Telegram ve pano ayni fonksiyon). 'elle' yalniz `manual` (borsadan, bot disi) icindir;
    bilinmeyen/bos kod 'bilinmiyor' olur."""
    return _kapanis(kod, pnl, setup, hedef)[0]


def kapanis_aciklama(kod: Any, pnl: float | None = None, setup: Any = None, hedef: Any = None) -> str:
    return _kapanis(kod, pnl, setup, hedef)[1]


def kapanis_kodu(t: Any, pano_bas: Any) -> Any:
    """Kasa sifirlama kapanisi (kod `manual`, cikis zamani pano_baslangic'tan once) 'elle (borsadan)' DEGIL 'kasa sıfırlandı' gorunur (Telegram + pano ayni kural)."""
    try:
        if t.exit_reason == "manual" and pano_bas is not None and t.exit_ts is not None and t.exit_ts < pano_bas:
            return "kasa_sifirla"
    except Exception:  # noqa: BLE001
        pass
    return t.exit_reason


def islem_kapandi(kol: str, pair: Any, side: Any, pnl: float, notional: float | None, neden: Any, kritik: bool = False, *,
                  r: Any = None, zd: Any = None, sure: str | None = None, setup: Any = None, hedef: Any = None, kasa: Any = None) -> str:
    """En cok 4 satir: sonuc ($) · kurulum adi + zaman dilimi (`kol`) · neden + sure · 'R -0,9 · kasanın -%0,18' (R ve kasa bilinmiyorsa satir yok).
    `kasa` = yuzde tabani (kapanis sonrasi kasa)."""
    p = round(float(pnl), 2)
    isaret = "🔴" if kritik else ("🟢" if p > 0 else ("🔻" if p < 0 else "⚪"))
    et = kapanis_neden(neden, pnl, setup, hedef)
    son = "Kol kaldırıldı: bot pozisyonu kapattı" if et == "kol kaldırıldı" else ilk_buyuk(et)
    ad = str(kol or "").strip()
    ad = "" if ad == "?" else ad
    if ad and " · " not in ad and zd:
        ad += f" · {zd_adi(zd)}"
    elif not ad and zd:
        son += f" · {zd_adi(zd)}"
    if sure and sure != "—":
        son += f" · {sure} sürdü"
    parca = []
    rv = _sayi_mi(r)
    if rv is not None:
        parca.append(f"R {isaretli(rv, 1)}")
    kv = _pozitif(kasa)
    if kv is not None and _sayi_mi(pnl) is not None:
        parca.append(f"kasanın {yuzde_isaretli(float(pnl) / kv * 100.0)}")
    return _bagla([f"{isaret} {coin(pair)} {yon_tr(side)} kapandı · {isaretli(pnl)} $", ad, son, " · ".join(parca)])


def islemler_acildi(satirlar: list[tuple]) -> str:
    """Ayni dakikadaki acilislar tek mesaj; her satir (kol, pair, side, giris, tutar, stop[, zd, puan, risk, kaldirac]). Tek islem -> `islem_acildi`."""
    rows = [tuple(x) + (None,) * (10 - len(x)) for x in satirlar]
    if len(rows) == 1:
        k, pr, sd, g, t, st, zd, pu, rk, kl = rows[0]
        return islem_acildi(k, pr, sd, g, t, st, zd=zd, puan=pu, risk=rk, kaldirac=kl)
    out = [f"🟩 {len(rows)} işlem açıldı"]
    for k, pr, sd, g, t, st, zd, pu, rk, kl in rows[:4]:
        zf = zd_adi(zd) or str(k).partition(" · ")[2]
        out.append(f"{coin(pr)} {yon_tr(sd)}" + (f" · {zf}" if zf else "") + f" · {sayi(t, 0)} $")
    if len(rows) > 4:
        out.append(f"… ve {len(rows) - 4} işlem daha")
    return _bagla(out)


def saatlik_ozet(acilan: int, kapanan: int, net: float) -> str:
    return _bagla([f"Önceki saatte ayrıca {acilan + kapanan} işlem (tek tek bildirilmedi): {acilan} açıldı, {kapanan} kapandı · net {isaretli(net)} $"])


# ----------------------------------------------------------------------------- gunluk zarar
def limit_orani(config_dir: str | Path | None, mode: Any = "paper") -> float:
    """Gunluk zarar orani: kagitta engine.base/learner/paper, canlida (23.11 kullanici karari: canli = kagit) engine.base/learner/live
    ayarindaki risk.daily_max_loss (risk.paper_config / risk.live_config ile dogrulanir). Okunamazsa LOCKED_CFG.
    trader_engine ice aktarilmaz."""
    from . import risk as R  # noqa: PLC0415
    canli = str(mode) == "live"
    try:
        v = _risk_sozlugu(config_dir, canli).get("daily_max_loss")
        if v is None:
            return R.LOCKED_CFG.daily_max_loss
        return (R.live_config if canli else R.paper_config)(daily_max_loss=float(v)).daily_max_loss
    except (OSError, ValueError, TypeError):
        return R.LOCKED_CFG.daily_max_loss


def _ayar_dizini(config_dir: str | Path | None) -> str:
    return str(config_dir) if config_dir else ((os.environ.get("ENGINE_CONFIG_DIR") or "").strip()
                                               or str(Path(__file__).resolve().parent.parent.parent / "config"))


def motor_ayari(config_dir: str | Path | None, canli: bool = False) -> dict:
    """engine.base/learner/(live|paper) ayar dosyalarinin birlesimi (motorun kullandigi sira; ust anahtarlar, sozluk bolumleri
    birlesir). Dosya yoksa atlanir; bozuk dosya OSError/ValueError firlatir."""
    out: dict = {}
    for ad in ("engine.base.json", "engine.learner.json", "engine.live.json" if canli else "engine.paper.json"):
        p = Path(_ayar_dizini(config_dir)) / ad
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            for k, v in d.items():
                if isinstance(v, dict) and isinstance(out.get(k), dict):
                    out[k].update(v)
                else:
                    out[k] = v
    return out


def _risk_sozlugu(config_dir: str | Path | None, canli: bool) -> dict:
    """engine.base/learner/(live|paper) ayar dosyalarindaki `risk` bolumu (motorun kullandigi birlesim)."""
    r = motor_ayari(config_dir, canli).get("risk")
    return dict(r) if isinstance(r, dict) else {}


def risk_ayari(config_dir: str | Path | None, mode: Any = "paper"):
    """Kipin ayar dosyasindaki risk limitleri (max_open_risk, max_same_dir_risk, daily_max_loss); okunamazsa LOCKED_CFG."""
    from . import risk as R  # noqa: PLC0415
    canli = str(mode) == "live"
    try:
        kw = {k: float(v) for k, v in _risk_sozlugu(config_dir, canli).items() if k in R.PAPER_KEYS and k != "target_trade_risk"}
        return (R.live_config if canli else R.paper_config)(**kw)
    except (OSError, ValueError, TypeError):
        return R.LOCKED_CFG


def limit_uyari(zarar: float, limit: float) -> str:
    return _bagla(["⚠️ Günlük zarar sınırına yaklaşıldı",
                   f"Bugün kasa {sayi(zarar, 0)} $ düştü (açık işlemler dahil); sınır {sayi(limit, 0)} $ (%80'i doldu).",
                   "Sınır dolarsa bugün yeni işlem açılmaz."])


def limit_doldu(zarar: float, limit: float) -> str:
    return _bagla(["🔴 Günlük zarar sınırı doldu",
                   f"Bugün kasa {sayi(zarar, 0)} $ düştü (açık işlemler dahil; sınır {sayi(limit, 0)} $).",
                   "Açık işlemler stoplarıyla izleniyor; yarın 00:00'a (TSİ) kadar yeni işlem açılmaz."])


def _no_sil(x: Any) -> str:
    """'#12 SOL long: ...' -> 'SOL long: ...' (islem numarasi yerine coin adi kalir)."""
    return re.sub(r"\s*#\d+\s*", " ", str(x)).strip()


def islem_kontrolu(doc: Mapping[str, Any] | int) -> str:
    """Sorun bildirimi (yalniz gercek sorun varsa gonderilir): coin adli sade satirlar, islem numarasi yok. Sayi verilirse tek satir."""
    if not isinstance(doc, Mapping):
        return etiketle(f"⚠️ İşlem kontrolünde {int(doc)} uyuşmazlık bulundu")
    return islem_kontrolu_sorun(doc)


def islem_kontrolu_sorun(doc: Mapping[str, Any]) -> str:
    """doc['sorunlar'] (mutabakat.sorunlar) -> ilk satirda tek ⚠️ + en fazla 3 sorun satiri (toplam 4 satir)."""
    sor = [_no_sil(x)[:140] for x in list(doc.get("sorunlar") or [])]
    if not sor:
        return _bagla(["⚠️ İşlem kontrolünde sorun bulundu"])
    n = doc.get("uyusmazlik_sayisi")                          # pano ile AYNI sayi (her uyusmazlik ayri sayilir); yoksa satir sayisi
    n = int(n) if isinstance(n, int) and not isinstance(n, bool) and n >= len(sor) else len(sor)
    ust = f"⚠️ İşlem kontrolünde {n} uyuşmazlık bulundu"
    if n > 3:
        return _bagla([ust] + sor[:2] + [f"… ve {n - 2} uyuşmazlık daha"], 4)
    return _bagla([ust] + sor, 4)


def islem_kontrolu_ozet(doc: Mapping[str, Any]) -> str:
    """Islem mutabakati ozeti (<=4 satir; en fazla 3 ornek; sade Turkce, simge/formul yok)."""
    satir = doc.get("satirlar") or []
    long_n = sum(1 for r in satir if r.get("yon") == "long")
    short_n = sum(1 for r in satir if r.get("yon") == "short")
    kasa = next((k for k in doc.get("kontroller") or [] if str(k.get("ad", "")).startswith("Kasa")), None)
    kasa_t = "kasa tutuyor" if kasa and kasa.get("sonuc") == "geçti" else (
        "kasa tutmuyor" if kasa and kasa.get("sonuc") == "kaldı" else "kasa ölçülemedi")
    n, z = int(doc.get("islem_sayisi") or 0), int(doc.get("uyusmazlik_sayisi") or 0)
    sat = [f"İşlem kontrolü: {n} işlem (açık {int(doc.get('acik') or 0)} / kapanan {int(doc.get('kapanan') or 0)} · "
           f"uzun {long_n} / kısa {short_n}) · uyuşmazlık {z} · {kasa_t}"]
    sat += [f"- {_no_sil(u)[:120]}" for u in list(doc.get("uyusmazliklar") or [])[:3]]
    bek = [i for i in (doc.get("fiyat_bekleniyor") or []) if isinstance(i, int)]
    if bek:                                       # nötr bilgi satırı: uyuşmazlık sayılmaz
        coinler = {r.get("islem_no"): r.get("coin") for r in satir if isinstance(r, Mapping)}
        ad = [str(coinler[i]) for i in bek[:6] if coinler.get(i)]
        bilinmeyen = len(bek) - len(ad)
        sat.append("Fiyat bekleniyor (piyasa kapalı/veri yok): " + ", ".join(ad + ([f"{bilinmeyen} işlem"] if bilinmeyen > 0 else [])))
    return _bagla(sat)


# ----------------------------------------------------------------------------- sembol (dayaniklilik)
def sembol_disi(pair: Any, pozisyon_var: bool) -> str:
    c = coin(pair)
    if pozisyon_var:
        return _bagla([f"🔴 {c} borsada işlem dışı ve açık pozisyon var.", "Bot zorla kapatmıyor; stop borsada bekliyor."])
    return _bagla([f"⚠️ {c} borsada işlem dışı; bu coinde yeni işlem açılmıyor."])


def sembol_geri(pair: Any) -> str:
    return _bagla([f"✅ Düzeldi: {coin(pair)} yeniden işlemde."])


# ----------------------------------------------------------------------------- bot durdu
def _pozisyonlar(status_path: str | None) -> tuple[int | None, str | None]:
    """(acik pozisyon sayisi, kip); okunamazsa (None, None)."""
    try:
        st = json.loads(Path(str(status_path)).read_text(encoding="utf-8"))
        return len(st.get("open_positions") or []), str(st.get("mode") or "")
    except Exception:  # noqa: BLE001
        return None, None


def bot_durdu(status_path: str | None = None, ne: str = "Bot durdu") -> str:
    """Kagitta stop 'benzetilmis borsa'da (engine surecinin icinde; brokers/paper.py:298 place_stop, :545 stop_hit yalniz
    motor `advance` cagirinca) izlenir: motor durunca stoplar izlenmez. Canlida STOP_MARKET emri borsada durur
    (brokers/binance_futures.py:1129)."""
    n, mod = _pozisyonlar(status_path)
    if n is None:
        poz = "Açık pozisyon bilgisi okunamadı."
    elif n == 0:
        poz = "Açık pozisyon yok."
    elif mod == "live":
        poz = f"Açık pozisyon: {n}; stop emirleri borsada duruyor."
    else:
        poz = f"Açık pozisyon: {n}; bot durmuşken stoplar izlenmiyor."
    return _bagla([f"🔴 {ne}", poz, "Otomatik yeniden başlatma deneniyor."])


def bot_duzeldi() -> str:
    return _bagla(["✅ Düzeldi: bot yeniden çalışıyor."])


def duzeldi(ne: str) -> str:
    ne = temizle(ne).rstrip(".")
    kisalt = ne[1:2].isupper() or ne[:2].isupper()          # 'ML1 modeli ...' gibi kisaltmanin ilk harfi kucultulmez
    return _bagla([f"✅ Düzeldi: {ne if kisalt else ne[:1].lower() + ne[1:]}."])


# ----------------------------------------------------------------------------- saglik uyarilari
class Saglik(NamedTuple):
    """Tek saglik tablosu girdisi. `ne`: ne oldu (panel cumlesi de bu); `yap`: ne yapiliyor; `senden`: kullanicidan istenen (yoksa None);
    `duz`: 'Duzeldi' cumlesi; `tg`: True ise Telegram'a ozel metinle gider (False: panelde adiyla gorunur, Telegram'a yalniz CRIT'te genel cumleyle gider)."""
    ne: str
    yap: str
    senden: str | None
    duz: str
    tg: bool = True


def _ek(ne: str, senden: str | None = None) -> Saglik:
    return Saglik(ne, "Açık pozisyonlar stoplarıyla izleniyor; inceleniyor.", senden, "sorunlu sistem kontrolü yeniden normal", False)


# kod ya da kontrol adi -> Saglik. TEK sozluk (Telegram + panel). Arama sirasi: once KOD, sonra kontrol adi (bkz. `saglik_girdisi`).
SAGLIK: dict[str, Saglik] = {
    "capital_latch": Saglik("Ana para kilidi devrede: kasa ana paranın %15 altına indi.",
                            "Yeni işlem açılmıyor; açık işlemler stoplarıyla izleniyor.", "Açmak için /devam yaz.",
                            "ana para kilidi kaldırıldı"),
    "ml_no_model": Saglik("ML1 modeli yüklenemedi.", "Kural adayları atlanıyor; açık işlemler stoplarıyla izleniyor.", None,
                          "ML1 modeli yüklendi"),
    "exchange_ban_open_positions": Saglik("Borsa geçici engel koydu, açık pozisyon var.",
                                          "Borsadaki stoplar yerinde; engel bitince bot emir göndermeye devam eder.",
                                          "Gerekirse pozisyonu Binance uygulamasından elle kapat.", "borsa engeli kalktı"),
    "exchange_ban": Saglik("Borsa geçici engel koydu.", "Bot engel bitene kadar emir göndermiyor.", None, "borsa engeli kalktı"),
    "account_mode_drift": Saglik("Hesap ayarı değişmiş, yeni işlem açılmıyor.", "Açık pozisyonlar stoplarıyla izleniyor.",
                                 "Binance'te kaldıraç ya da marjin tipini elle değiştirdiysen eski haline getir.",
                                 "hesap ayarı yeniden doğru"),
    "naked_position": Saglik("Stopu olmayan açık pozisyon var!", "Bot stop koymayı deniyor.",
                             "Binance uygulamasında pozisyona stop koy ya da kapat.", "stopsuz pozisyon kalmadı"),
    "exchange_unreachable": Saglik("Borsaya ulaşılamıyor.", "Bağlantı yeniden deneniyor.", None, "borsa bağlantısı yeniden sağlandı"),
    "disk_dolu": Saglik("Disk dolmak üzere.", "Haftalık bakım eski dosyaları temizliyor.", "Yetmezse yer açılması için bana haber ver.",
                        "disk doluluğu normale döndü"),
    "disk_kritik": Saglik("Disk neredeyse dolu.", "Dolarsa kayıtlar yazılamaz.", "Hemen yer açılması gerekiyor; bana haber ver.",
                          "disk doluluğu kritik seviyeden indi"),
    "disk_low": Saglik("Disk neredeyse dolu.", "Dolarsa kayıtlar yazılamaz.", "Hemen yer açılması gerekiyor; bana haber ver.",
                       "disk doluluğu normale döndü"),
    "candle_age": Saglik("Piyasa verisi güncel değil.", "Yeni işlem açılmıyor; veri bekleniyor.", None, "piyasa verisi güncel"),
    "market_bar_age": Saglik("Piyasa verisi güncel değil.", "Yeni işlem açılmıyor; veri bekleniyor.", None, "piyasa verisi güncel"),
    "market_bars_stale": Saglik("Piyasa verisi güncel değil.", "Yeni işlem açılmıyor; veri bekleniyor.", None, "piyasa verisi güncel"),
    "ledger_write_age": Saglik("Kayıt defterine uzun süredir yazılmadı.", "Kayıtlar gecikmiş olabilir; izleniyor.", None,
                               "kayıt defterine yeniden yazılıyor"),
    "ledger_gate": Saglik("İşlem kayıt sistemi giriş kapısı kapalı.", "Yeni işlem açılmıyor; açık pozisyonlar izleniyor.", None,
                          "kayıt sistemi yeniden açık"),
    "ledger_errors": Saglik("Kayıt defterinde yazma hatası sayıldı.", "Girişler açık; işlemler izleniyor.", None,
                            "kayıt defteri hatası yok"),
    "spool_corrupt": Saglik("Deftere yazılamayan bozuk kayıt var.", "Kayıtlar incelenmeli; açık pozisyonlar izleniyor.", "Bana haber ver.",
                            "bozuk kayıt kalmadı"),
    "spool_pending": Saglik("Deftere yazılmayı bekleyen kayıt birikti.", "Kayıtlar yeniden deneniyor; yeni işlem açılmıyor.", None,
                            "bekleyen kayıt kalmadı"),
    "unledgered_trades": Saglik("Deftere işlenmemiş işlem var.", "Yeni işlem açılmıyor; açık pozisyonlar izleniyor.", "Bana haber ver.",
                                "deftere işlenmemiş işlem kalmadı"),
    "schema": Saglik("Kayıt defteri şeması beklenenden farklı.", "Yeni işlem açılmıyor; açık pozisyonlar izleniyor.", "Bana haber ver.",
                     "kayıt defteri şeması yeniden doğru"),
    "no_active_params": Saglik("Bot ayarları (aktif parametreler) bulunamadı.", "Yeni işlem açılmıyor; açık pozisyonlar izleniyor.",
                               "Bana haber ver.", "bot ayarları yeniden bulundu"),
    "capital_floor": Saglik("Sermaye koruma alt sınırına inildi (son taban).", "Yeni işlem açılmıyor; açık işlemler stoplarıyla izleniyor.",
                            "Yeniden başlamak yazılı karar ister; bana haber ver.", "sermaye koruma alt sınırı kalktı"),
    "drawdown_review": Saglik("Zirveden düşüş sınırı aşıldı; inceleme gerekiyor.",
                              "Yeni işlem açılmıyor; açık işlemler stoplarıyla izleniyor.",
                              "Durumu değerlendirip bana haber ver; incelemeyi birlikte kapatırız.", "zirveden düşüş incelemesi kapandı"),
    "backup_age": Saglik("Yedek alınmıyor ya da çok eski.", "Yedekleme yeniden deneniyor.", None, "yedekleme düzenli"),
    "container_restarts": Saglik("Bot sık sık yeniden başlıyor.", "Kendini toparlıyor; izleniyor.", None, "bot kararlı çalışıyor"),
    # panelde adiyla gorunen, Telegram'a yalniz CRIT'te genel cumleyle giden kodlar
    "disk_unknown": _ek("Disk doluluğu okunamıyor"), "no_backup": _ek("Henüz yedek alınmamış"),
    "clock_skew": _ek("Bilgisayar saati ile kayıt zamanları uyuşmuyor"),
    "internal_error": _ek("Sağlık kontrolü kendi içinde hata verdi"), "missing_check": _ek("Bir sağlık kontrolü çalışmadı"),
    "loop_unknown": _ek("Bot döngüsü doğrulanamıyor"), "container_not_running": _ek("Bot çalışmıyor"),
    "container_restarted": _ek("Bot yeniden başladı"), "container_unknown": _ek("Bot çalışma durumu okunamıyor"),
    "oom_killed": _ek("Bot bellek yetmediği için kapandı"), "restart_loop": _ek("Bot sık sık yeniden başlıyor"),
    "engine_gate_closed": _ek("Yeni işlem kapısı kapalı"),
    "engine_kill": _ek("Acil durdurma anahtarı açık; yeni işlem açılmıyor", "İstemeden açıldıysa bana haber ver."),
    "gate_unknown": _ek("Yeni işlem kapısı durumu okunamıyor"), "naked_unknown": _ek("Stop emirleri doğrulanamıyor"),
    "exchange_unknown": _ek("Borsa bağlantısı doğrulanamıyor"), "exchange_ban_file_corrupt": _ek("Borsa engel kaydı bozuk"),
    "market_db_missing": _ek("Piyasa veri dosyası yok"), "market_db_unreadable": _ek("Piyasa veri dosyası okunamıyor"),
    "candle_unknown": _ek("Piyasa mumları doğrulanamıyor"), "pairs_unknown": _ek("İşlem çiftleri doğrulanamıyor"),
    "ledger_age_unknown": _ek("Kayıt defteri son yazım zamanı okunamıyor"),
    "spool_corrupt_unreadable": _ek("Bozuk kayıt dosyası okunamıyor"),
    "ladder_missing": _ek("Risk kademesi bilgisi yok"), "ladder_invalid": _ek("Risk kademesi bilgisi geçersiz"),
    "capital_missing": _ek("Sermaye bilgisi okunamıyor"), "equity_unreadable": _ek("Kasa bilgisi okunamıyor"),
    "account_mode_unverified": _ek("Hesap ayarı doğrulanamadı, bir giriş atlandı"),
    "account_mode_unknown": _ek("Hesap ayarı bilgisi okunamıyor"),
    "live_paths_mismatch": _ek("Canlı bot ayar yolları tutarsız", "Kurulumun yeniden çalıştırılması gerekiyor; bana haber ver."),
    # kod taninmazsa kontrol adinin (':bot' oncesi) genel cumlesi
    "disk_free": _ek("Bilgisayarda boş disk alanı azaldı"), "bot_loop_age": _ek("Bot döngüsü durmuş görünüyor"),
    "account_mode": _ek("Hesap ayarı bilgisi sorunlu"), "exchange_reachable": _ek("Borsaya ulaşılamıyor"),
    "risk_ladder": _ek("Risk kademesi sorunlu"), "live_paths": _ek("Canlı bot ayar yolları tutarsız"),
}
SAGLIK_BILINMEYEN = "Bir sistem kontrolü uyarı veriyor (kod gösterilmez)"


def saglik_girdisi(name: Any, code: Any) -> Saglik | None:
    """(kontrol adi, kod) -> Saglik. Once KOD (ayni kontrol adi altinda farkli kodlar var: ledger_gate altinda spool_pending, unledgered_trades ...),
    sonra kontrol adi (':bot' oncesi). `_warmup` eki (motor yeni basladi) kodun anlamini degistirmez."""
    c = str(code or "")
    if c.endswith("_warmup"):
        c = c[: -len("_warmup")]
    return SAGLIK.get(c) or SAGLIK.get(str(name or "").partition(":")[0])


def saglik_cumlesi(name: Any, code: Any) -> tuple[str, str | None]:
    """Panel icin: saglik kontrolu (ad, kod) -> (sade Turkce cumle, Senden | None); bilinmeyen -> SAGLIK_BILINMEYEN."""
    e = saglik_girdisi(name, code)
    return (e.ne.rstrip("."), e.senden) if e is not None else (SAGLIK_BILINMEYEN, None)


# bu kodlar/adlar kullaniciya hic gitmez (yapabilecegi bir sey yok ya da isleme etkisi yok)
_SUSTUR = frozenset({
    "heartbeat_send_failed", "state_reset", "exchange_ban_file_corrupt", "account_mode_unverified", "account_mode_unknown",
    "live_paths_mismatch", "multiple"})
_BOT_DURDU = frozenset({"bot_loop_age", "engine_retry_exhausted"})


def _kod_ad(alert: Any) -> tuple[str, str]:
    code = str(getattr(alert, "code", "") or "")
    fp = str(getattr(alert, "fingerprint", "") or "")
    return code, fp.split("|")[0].split(":")[0]


def alarm_anahtari(alert: Any) -> str:
    """Kararli anahtar: zaman damgasi / 'duzeldi' eki atilir ('disk|dolu|<iso>' ve 'disk|dolu|duzeldi|<iso>' -> 'disk|dolu')."""
    fp = str(getattr(alert, "fingerprint", "") or getattr(alert, "code", ""))
    parts = fp.split("|")
    return "|".join(parts[:2])


def saglik_mesaji(alert: Any, status_path: str | None = None) -> tuple[str, str | None, str]:
    """Alert -> (tur, metin|None, anahtar). tur: 'alarm' | 'duzeldi' | 'bot_durdu' | 'bot_duzeldi' | 'sustur'.
    Metin None -> hicbir sey gonderilmez."""
    code, ad = _kod_ad(alert)
    key = alarm_anahtari(alert)
    lvl = str(getattr(getattr(alert, "level", ""), "value", getattr(alert, "level", ""))).upper()
    bot = code in _BOT_DURDU or ad in _BOT_DURDU
    ok = lvl in ("OK", "INFO")
    if code in _SUSTUR or ad in _SUSTUR or "@testnet" in str(getattr(alert, "fingerprint", "")):   # testnet golge botu Telegram'a gitmez
        return "sustur", None, key
    if bot:
        return ("bot_duzeldi", bot_duzeldi(), key) if ok else ("bot_durdu", bot_durdu(status_path), key)
    ent = saglik_girdisi(ad, code)            # once kod, sonra kontrol adi
    kritik = lvl in ("CRIT", "CRITICAL", "UNKNOWN", "FAIL")
    if ent is None:
        # bilinmeyen kontrol: yalniz kritikse tek sade satir (kod adi sizmaz)
        if ok or not kritik:
            log.info("saglik uyarisi Telegram'a gitmedi (eslesen metin yok): %s", ad or "?")
            return "sustur", None, key
        return "alarm", _bagla(["🔴 Bir sistem kontrolü ciddi şekilde sorunlu.", "Açık pozisyonlar stoplarıyla izleniyor; inceleniyor."]), key
    if not ent.tg and not kritik:              # panelde adiyla gorunur; Telegram'a yalniz CRIT'te gider
        if not ok:
            log.info("saglik uyarisi Telegram'a gitmedi (WARN, yalniz panelde): %s", ad or code)
        return "sustur", None, key
    ne, yap, senden, duz = ent.ne, ent.yap, ent.senden, ent.duz
    if ok:
        return "duzeldi", duzeldi(duz), key
    if code in ("disk_dolu", "disk_kritik"):
        m = re.search(r"%(\d+)", str(getattr(alert, "title", "")))
        if m:
            ne = ne.rstrip(".") + f" (%{m.group(1)})."
    ikon = "🔴" if kritik else "⚠️"
    return "alarm", _bagla([f"{ikon} {ne.rstrip('.') + '.'}", yap, f"Senden: {senden}" if senden else ""]), key


def birim_adi(birim: str) -> str:
    """systemd birim adi -> okunur gorev adi ('trader-telegram-report.service' -> 'günlük özet')."""
    b = str(birim).strip().removesuffix(".service").removesuffix(".timer")
    b = re.sub(r"@.*$", "", b)
    b = b[len("trader-"):] if b.startswith("trader-") else b
    return BIRIM_AD.get(b, "arka plan görevi")


BIRIM_AD = {
    "telegram-report": "günlük özet", "telegram": "Telegram botu", "mutabakat": "işlem kontrolü", "weekly-summary": "haftalık özet",
    "weekly-collect": "haftalık veri toplama", "health": "sağlık kontrolü", "bakim": "haftalık bakım", "yorumcu": "yapay zekâ yorumu",
    "oi": "açık pozisyon verisi toplama", "haber": "haber toplama", "piyasa-veri": "piyasa verisi toplama", "durum-yayin": "durum yayını",
    "panel-publish": "pano yayını", "backup": "yedekleme", "tutarlilik": "tutarlılık kontrolü", "tur1-olcum": "ölçüm", "tur1-haftalik": "haftalık ölçüm",
    "counterfactual": "alınmayan fırsat ölçümü", "exit-counterfactual": "çıkış ölçümü", "drift": "model kayması ölçümü",
    "oto-guncelle": "otomatik güncelleme", "kurulum-gozcu": "kurulum denetimi", "health-fail": "hata bildirimi",
}


def birim_metni(birim: str, status_path: str | None = None) -> str | None:
    """'Birim basarisiz: trader-xyz.service' (systemd OnFailure) -> sade metin. Her birim icin mesaj gider (sessiz basarisizlik yok):
    motor -> 'Bot durdu', fiyat akisi, yedekleme ozel metin; digerleri '⚠️ <gorev adi> çalışmadı'."""
    b = str(birim)
    if "engine" in b:
        return bot_durdu(status_path)
    if "feed" in b:
        return _bagla(["🔴 Fiyat akışı durdu", "Yeni işlem açılmıyor; yeniden başlatma deneniyor."])
    if "backup" in b:
        return _bagla(["⚠️ Yedekleme başarısız oldu", "Bir sonraki turda yeniden denenecek."])
    ad = birim_adi(b)
    return _bagla([f"⚠️ {ilk_buyuk(ad)} çalışmadı", "Bir sonraki turda yeniden denenecek; sürerse bana haber ver."])


# ----------------------------------------------------------------------------- durum defteri
class Kayit:
    """Alarm tekrar sinirlayici + gunluk-bir-kez isaretleri. Dosya: <var>/alarm_kaydi.json (bozuksa bos baslar)."""

    def __init__(self, path: str | Path, now_fn: Callable[[], datetime]):
        self.path, self.now = Path(path), now_fn

    def _oku(self) -> dict:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _yaz(self, d: dict) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(d), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass

    def gonder_mi(self, key: str, saat: float = EK_HATIRLATMA_SAAT) -> bool:
        """Ayni uyari son `saat` icinde gittiyse False. Gidiyorsa kaydeder (aktif)."""
        d = self._oku()
        a = d.setdefault("alarm", {})
        e = a.get(key) if isinstance(a.get(key), dict) else {}
        now = self.now().timestamp()
        if e and now - float(e.get("son", 0)) < saat * 3600:
            return False
        a[key] = {"son": now}
        self._yaz(d)
        return True

    def isaretle(self, key: str) -> None:
        """6 saat kurali olmadan aktif isaretler (Bot durdu)."""
        d = self._oku()
        d.setdefault("alarm", {})[key] = {"son": self.now().timestamp()}
        self._yaz(d)

    def aktif_mi(self, key: str) -> bool:
        a = self._oku().get("alarm", {})
        return isinstance(a, dict) and key in a

    def kapat(self, key: str) -> bool:
        """Uyari kaydini siler; kayit varsa True (Duzeldi gonderilir)."""
        d = self._oku()
        a = d.get("alarm", {})
        if isinstance(a, dict) and key in a:
            del a[key]
            self._yaz(d)
            return True
        return False

    def durum(self, key: str) -> dict:
        v = self._oku().get("durum", {})
        e = v.get(key) if isinstance(v, dict) else None
        return e if isinstance(e, dict) else {}

    def durum_yaz(self, key: str, val: dict) -> None:
        d = self._oku()
        d.setdefault("durum", {})[key] = val
        self._yaz(d)

    def gunde_bir(self, key: str, gun: str) -> bool:
        """key bugun (gun) daha once isaretlenmediyse isaretler ve True doner."""
        d = self._oku()
        g = d.setdefault("gunluk", {})
        if g.get(key) == gun:
            return False
        g[key] = gun
        self._yaz(d)
        return True
