"""Pano (panel) gorunum verisi: yalniz GOSTERIM, salt okunur. Risk/motor hesabina dokunmaz.

Panelin yapisi (OZET, ACIK, KAPANAN, K/Z, ML1, TEKNIK) icin sade Turkce, zaten bicimlenmis alanlar uretir:
kol adi `tg_sade.kol_adi` (Telegram ile ayni), coin "SOL", yon long/short, saatler TSI, ham kod yok.
Gunluk zarar siniri tek kaynaktan: `panel_data.daily_loss_rate()` (sabit sayi yok).
Olculemeyen sayi uydurulmaz: {"olculemedi": "Henüz ölçülemedi (N işlem, en az M gerek)"}; bos kart hic uretilmez (None).
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import ledger as L
from . import ml1_gorunum as MG
from . import panel_data as P
from . import tg_sade as TS

TR = P.TR
MIN_ORAN = 5            # kazanma orani / ort. kazanc-kayip icin asgari kapanan islem
FARK_GOSTER = 1.0        # toplam K/Z dokumunde "diger fark" satiri: |fark| bu dolar tutarindan (1,00) kucukse gizlenir (yuvarlama gurultusu)

REJIM_TR = {"range": "yatay piyasa", "trend": "trend", "trending": "trend", "ranging": "yatay piyasa"}
# giris kapisi / duraklatma kodu -> kisa sade neden (ham kod gosterilmez)
NEDEN_KISA = {
    "user_cmd": "elle durdurdun", "manual": "elle durduruldu", "kill": "acil durdurma", "paused": "duraklatıldı",
    "drawdown_review": "risk incelemesi bekliyor", "capital_floor": "sermaye tabanı", "capital_latch": "ana para kilidi", "capital_missing": "sermaye kaydı yok",
    "ladder_invalid": "risk kaydı bozuk", "unknown_position": "tanınmayan pozisyon", "late_fill": "geç gelen emir",
    "exchange_ban": "borsa engeli", "exchange_auth": "borsa erişimi sorunlu", "exchange_unreachable": "borsaya ulaşılamıyor",
    "exchange_rate_limited": "borsa istek sınırı", "stale_data": "piyasa verisi eski", "day_start_missing": "gün başı bakiyesi yok",
    "clock_skew": "saat kayması", "order_unknown": "belirsiz emir", "exit_unknown": "belirsiz kapanış",
    "reconcile": "borsayla kayıtlar uyuşmuyor", "degraded": "kayıt sorunu", "equity_unreadable": "bakiye okunamadı",
    "ml_no_model": "ML1 modeli yok", "daily_loss": "günlük zarar limiti doldu",
}
GENEL_NEDEN = "güvenlik kuralı devrede"
SAGLIK_TR = {"OK": "Sistem sağlıklı", "WARN": "Dikkat", "CRIT": "Sorun var", "UNKNOWN": "Bilinmiyor", "SKIPPED": "Atlandı"}


# ----------------------------------------------------------------------------- bicim yardimcilari (veri katmani)
def _f(x: Any) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def tr_sayi(x: float, nd: int = 2) -> str:
    """1428.4 -> '1.428,40' (Turkce bicim; isaret yok)."""
    return f"{abs(float(x)):,.{nd}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def tsi_kisa(dt: datetime | None) -> str:
    """'19.11 21:05' (TSI, yil yok, UTC yok)."""
    return "—" if dt is None else dt.astimezone(TR).strftime("%d.%m %H:%M")


def tsi_gun(dt: datetime | None) -> str:
    return "—" if dt is None else dt.astimezone(TR).strftime("%d.%m")


sure_metni = TS.sure_metni          # tek biçim: tg_sade.sure_metni (Telegram ile ayni)


def neden_sade(kod: Any) -> str:
    return NEDEN_KISA.get(str(kod or ""), GENEL_NEDEN)


def olculemedi(n: int, en_az: int, birim: str = "işlem") -> dict:
    return {"olculemedi": f"Henüz ölçülemedi ({n} {birim}, en az {en_az} gerek)"}


def gun_basi(now: datetime, geri: int = 0) -> datetime:
    """TSI gunu baslangici (UTC olarak), `geri` gun oncesi. Yalniz gosterim araligi."""
    d0 = now.astimezone(TR).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=geri)
    return d0.astimezone(P.UTC)


PERIODS = ("bugun", "7g", "30g", "tumu")


def period_bounds(period: str, now: datetime) -> tuple[datetime | None, datetime | None]:
    if period == "bugun":
        return gun_basi(now), gun_basi(now, -1)
    if period == "7g":
        return gun_basi(now, 6), None
    if period == "30g":
        return gun_basi(now, 29), None
    return None, None


# ----------------------------------------------------------------------------- defter baglami
class Ctx:
    """Tek defter okumasi: kapanan/acik islemler, kararlar, kol eslemesi."""

    def __init__(self, path: str, bot: str = "learner"):
        led = P.open_ledger_ro(path, bot)
        try:
            self.closed: list[L.TradeRecord] = led.list_closed_trades(None, None, P.CLOSED_MAX)
            self.open: list[L.TradeRecord] = led.list_open_trades()
            self.decisions: list[L.DecisionRecord] = led.list_decisions()
        except P.SectionError:
            raise
        except Exception as e:  # noqa: BLE001
            raise P.SectionError(type(e).__name__) from None
        finally:
            led.close()
        self.dec = {d.id: d for d in self.decisions}                 # islem->karar eslemesi TUM kararlardan (filtresiz)
        bas = L.pano_baslangic_oku(path)                               # #19: ML1 karar sayilari kasa sifirlamadan onceki donemi icermez (kapananlarla tutarli)
        self.bas = bas
        if bas is not None:
            self.decisions = [d for d in self.decisions if d.bar_close_ts >= bas]

    def kol(self, t: L.TradeRecord) -> str:
        d = self.dec.get(t.decision_id)
        if d is not None:
            return TS.kol_adi(getattr(d, "arm_id", None) or d.setup, d.trigger_tf, t.side)
        return TS.kol_adi(t.setup, None, t.side)



def _puan(ctx: Any, t: L.TradeRecord) -> float | None:
    """ML1 puani (kararin `features.ml1_skor`); ML1 oncesi/yoksa None."""
    d = ctx.dec.get(t.decision_id)
    return MG.skor(d) if d is not None else None


def _kesif(ctx: Any, t: L.TradeRecord) -> bool:
    """Yayin sonrasi KESIF islemi mi (kararin `features.ml1_kesif`): gercek kagit islem; ayrintida tek alan."""
    d = ctx.dec.get(t.decision_id)
    return d is not None and MG.kesif_mi(d)


def _zd(ctx: Any, t: L.TradeRecord) -> str:
    d = ctx.dec.get(t.decision_id)
    return TS.zd_adi((d.trigger_tf if d is not None else None) or str(t.setup or "").partition("@")[2])


def _px(x: Any) -> float | None:
    v = _f(x)
    return v


def _kural_eki(t: Any) -> str:
    """#20: 'bot kapatti (kural/koruma)' (kod other) icin kurulumun cikis kuralinin adi (defterde ayri kural kodu yok; kurulum adi bilinirse yazilir)."""
    try:
        if str(t.exit_reason or "") == "other" and t.setup:
            return f" Çıkış kuralı: {TS.etiket(t.setup, t.side)}."
    except Exception:  # noqa: BLE001
        pass
    return ""


def closed_row(t: L.TradeRecord, ctx: Ctx) -> dict:
    notional = (t.entry_price or 0) * (t.qty or 0)
    pnl = t.realized_pnl or 0.0
    kod = TS.kapanis_kodu(t, getattr(ctx, "bas", None))                  # Telegram ile ayni kural: kasa sifirlama kapanisi 'kasa sifirlandi'
    return {"id": t.trade_id, "coin": TS.coin(t.pair), "yon": TS.yon(t.side), "kol": ctx.kol(t),
            "kapanis": tsi_kisa(t.exit_ts), "acilis": tsi_kisa(t.entry_ts),
            "kz": pnl, "kz_yuzde": (pnl / notional * 100.0) if notional else None,
            "neden": (neden := TS.ilk_buyuk(TS.kapanis_neden(kod, pnl, t.setup, t.planned_target))),
            "neden_kisa": neden.partition(" (")[0],
            "neden_aciklama": TS.kapanis_aciklama(kod, pnl, t.setup, t.planned_target) + _kural_eki(t),
            "r": _f(t.r_multiple), "ml1_puan": _puan(ctx, t), "zd": _zd(ctx, t), "kesif": _kesif(ctx, t),
            "giris": _px(t.entry_price), "cikis": _px(t.exit_price), "sure": sure_metni(t.entry_ts, t.exit_ts),
            "komisyon": (t.fee_entry or 0.0) + (t.fee_exit or 0.0), "fonlama": t.funding_paid or 0.0,
            "buyukluk": notional, "kaldirac": t.leverage,
            "marj": (notional / t.leverage) if (notional and t.leverage) else None,
            "kapanis_ts": t.exit_ts.timestamp() if t.exit_ts else None, "acilis_ts": t.entry_ts.timestamp() if t.entry_ts else None}


def closed_view(path: str, bot: str, period: str, now: datetime, limit: int = 200) -> dict:
    if period not in PERIODS:
        raise P.SectionError("gecersiz_donem")
    ctx = Ctx(path, bot)
    a, b = period_bounds(period, now)
    sel = [t for t in ctx.closed if t.exit_ts is not None and (a is None or t.exit_ts >= a) and (b is None or t.exit_ts < b)]
    n = len(sel)
    wins = sum(1 for t in sel if (t.realized_pnl or 0) > 0)
    net = math.fsum(t.realized_pnl or 0.0 for t in sel)
    rs = [t.r_multiple for t in sel if t.r_multiple is not None]
    return {"period": period, "n": n, "kazanan_yuzde": (wins / n * 100.0) if n else None, "net": net,
            "toplam_r": math.fsum(rs) if rs else None,
            "rows": [closed_row(t, ctx) for t in sel[:limit]], "daha_fazla": max(n - limit, 0)}


# ----------------------------------------------------------------------------- acik islemler
def open_view(ctx: Ctx, status: Mapping | None, now: datetime) -> dict:
    """status: read_status() `data` (canliysa) ya da None. Motor durumu fiyat/K-Z verir; defter kol/kaldirac/aciklama verir.
    Acik K/Z her yerde TEK NET deger: anlik K/Z - giris komisyonu (kasa tanimiyla ayni)."""
    live = {p.get("trade_id"): p for p in ((status or {}).get("open_positions") or []) if isinstance(p, Mapping)}
    rows = []
    for t in ctx.open:
        p = live.get(t.trade_id) or {}
        d = ctx.dec.get(t.decision_id)
        notional = _f(p.get("notional_usd"))
        if notional is None:
            notional = (t.entry_price or 0) * (t.qty or 0)
        reg = REJIM_TR.get(str(getattr(d, "regime", "") or t.regime or ""))
        kol = ctx.kol(t)
        brut = _f(p.get("unrealized_pnl_usd"))
        kz = (brut - (getattr(t, "fee_entry", None) or 0.0)) if brut is not None else None
        mark = _f(p.get("mark"))
        stop = _f(p.get("stop")) if p.get("stop") is not None else _px(t.planned_stop)
        ref = mark if mark else _px(t.entry_price)
        risk = _f(getattr(t, "planned_risk", None))
        rows.append({"id": t.trade_id, "coin": TS.coin(t.pair), "yon": TS.yon(t.side), "kol": kol, "giris": _px(t.entry_price),
                     "kol_ad": TS.kurulum_adi(t.setup, t.side),
                     "simdi": mark, "kz": kz,
                     "fiyat_bekleniyor": status is not None and mark is None,   # piyasa kapali / veri yok: K/Z sayisi yerine metin
                     "kz_yuzde": (kz / notional * 100.0) if (kz is not None and notional) else _f(p.get("unrealized_pct")), "sure": sure_metni(t.entry_ts, now),
                     "stop": stop,
                     "stop_uzaklik_yuzde": (abs(ref - stop) / ref * 100.0) if (ref and stop) else None,
                     "risk": risk if risk and risk > 0 else None, "r_simdi": (kz / risk) if (kz is not None and risk and risk > 0) else None,
                     "hedef": _px(t.planned_target), "buyukluk": notional, "kaldirac": t.leverage,
                     "ml1_puan": _puan(ctx, t), "zd": _zd(ctx, t), "kesif": _kesif(ctx, t),
                     "acilis": tsi_kisa(t.entry_ts), "acilis_ts": t.entry_ts.timestamp() if t.entry_ts else None,
                     "rejim": reg or "",
                     "neden": f"{TS.etiket(t.setup, t.side)} sinyali" + (f", {reg}" if reg else ""),
                     "_marj": (notional / t.leverage) if (notional and t.leverage) else None})
    kz = [r["kz"] for r in rows if r["kz"] is not None]
    eq = _f((status or {}).get("equity"))
    marj = math.fsum(r["_marj"] for r in rows if r["_marj"] is not None)
    en_iyi = max((r for r in rows if r["kz"] is not None), key=lambda r: r["kz"], default=None)
    en_kotu = min((r for r in rows if r["kz"] is not None), key=lambda r: r["kz"], default=None)
    for r in rows:
        r.pop("_marj", None)
    return {"n": len(rows), "kz": math.fsum(kz) if kz else None,
            "kasa_yuzde": (marj / eq * 100.0) if (eq and eq > 0 and rows) else None,
            "en_iyi": {"coin": en_iyi["coin"], "kz": en_iyi["kz"]} if en_iyi else None,
            "en_kotu": {"coin": en_kotu["coin"], "kz": en_kotu["kz"]} if en_kotu and en_kotu is not en_iyi else None,
            "rows": rows}


# ----------------------------------------------------------------------------- serit
def _yas_metni(age_s: float | None) -> str:
    if age_s is None:
        return ""
    m = int(age_s // 60)
    return f"{m} dk önce" if m < 120 else f"{m // 60} sa önce"


def risk_durumu(status: Mapping | None, state: str, kill_file: bool | None, pnl_bugun: float, age_s: float | None = None,
                seviye: str = "taze") -> dict:
    """Tek Turkce risk durumu. renk: yesil Guvenli / sari Limite yakin (>=%70) / kirmizi Durdu: neden / gri Bilinmiyor
    (durum bilgisi eski ya da kasa/gun basi bakiyesi okunamadi: limit ve kalan gosterilmez, eski sayi canli gibi sunulmaz).
    Limit tek kaynaktan: panel_data.daily_loss_rate(mode) x gun basi equity."""
    d = status or {}
    rate = P.daily_loss_rate(d.get("mode") or "paper")
    dse = _f(d.get("day_start_equity"))
    eq = _f(d.get("equity"))
    limit = rate * dse if dse and dse > 0 else None
    kullanilan = max(0.0, dse - eq) if (dse is not None and dse > 0 and eq is not None) else max(0.0, -pnl_bugun)   # motor kapisi equity tabanli
    kalan = max(limit - kullanilan, 0.0) if limit is not None else None
    oran = (kullanilan / limit) if limit else None
    alt = f"günlük limite kalan {tr_sayi(kalan)} $" if kalan is not None else "günlük limite kalan —"
    out = {"limit": limit, "limit_orani": rate, "kullanilan": kullanilan, "kalan": kalan, "oran": oran}
    if kill_file or d.get("kill"):
        return {**out, "renk": "kirmizi", "metin": "Durdu: acil durdurma", "alt": alt}
    if state != "live" or seviye == "kirmizi":
        why = "durum bilgisi eski" if (state == "stale" or seviye == "kirmizi") else "durum bilgisi okunamıyor"
        yas = _yas_metni(age_s) if why == "durum bilgisi eski" else ""
        return {**out, "limit": None, "kalan": None, "oran": None, "renk": "gri", "metin": f"Bilinmiyor ({why})",
                "alt": "günlük limite kalan —" + (f" · son durum {yas}" if yas else "")}
    if seviye == "sari" and age_s is not None:                       # 2-10 dk eski: deger gosterilir, yas etiketi eklenir
        alt = f"{alt} · {_yas_metni(age_s)}ki durum"
    if eq is None or dse is None or dse <= 0:
        return {**out, "limit": None, "kalan": None, "oran": None, "renk": "gri",
                "metin": "Bilinmiyor (kasa ya da gün başı bakiyesi okunamadı)", "alt": "günlük limite kalan —"}
    if oran is not None and oran >= 1.0:
        return {**out, "renk": "kirmizi", "metin": "Durdu: günlük zarar limiti doldu", "alt": alt}
    if d.get("entries_open") is False:
        kod = d.get("entries_blocked_reason") or d.get("gate_code")
        neden = neden_sade(kod) if kod not in (None, "ok") else "yeni işlemler kapalı"
        return {**out, "renk": "kirmizi", "metin": f"Durdu: {neden}", "alt": alt}
    if oran is not None and oran >= 0.70:
        return {**out, "renk": "sari", "metin": "Limite yakın", "alt": alt}
    return {**out, "renk": "yesil", "metin": "Güvenli", "alt": alt}


def kz_donem(trades: list, a: datetime | None, b: datetime | None = None) -> float:
    return math.fsum(t.realized_pnl or 0.0 for t in trades
                     if t.exit_ts is not None and (a is None or t.exit_ts >= a) and (b is None or t.exit_ts < b))


def bugun_yuzde(pnl: float, dse: Any, start: Any) -> float | None:
    """Bugunku K/Z yuzdesi tek yerden: taban = gun basi kasa (gecerliyse), yoksa baslangic sermayesi."""
    base = _f(dse)
    if base is None or base <= 0:
        base = _f(start)
    return (pnl / base * 100.0) if base else None


def toplam_kz(ctx: Ctx, status: Mapping | None, state: str, start: float | None) -> dict:
    """TOPLAM K/Z tek kaynak: kasa - baslangic sermayesi (acik islemler dahil; motorun `equity` degeri). Yalniz kapanan islemlerin toplami
    ayri ad ('Kapanan islemlerden'). Canli degilse (durum bayat/okunamiyor) ya da kasa/baslangic sayi degilse kapanan toplami gosterilir
    (`kaynak == "kapanan"`). `fark` = toplam - kapanan - acik (fonlama vb.; beklenen ~0)."""
    kapanan = math.fsum(t.realized_pnl or 0.0 for t in ctx.closed)
    d = status or {}
    eq, st = _f(d.get("equity")), _f(start)
    if state == "live" and eq is not None and st is not None:
        toplam = eq - st
        unreal = _f(d.get("unrealized_pnl_usd"))
        komisyon = -math.fsum(t.fee_entry or 0.0 for t in ctx.open)
        acik = (unreal + komisyon) if unreal is not None else None
        fark = (toplam - kapanan - acik) if acik is not None else None
        return {"toplam": toplam, "kapanan": kapanan, "acik": acik, "acik_brut": unreal,
                "acik_komisyon": komisyon if unreal is not None else None, "fark": fark, "kaynak": "kasa",
                "fark_goster": fark is not None and abs(fark) >= FARK_GOSTER}
    return {"toplam": kapanan, "kapanan": kapanan, "acik": None, "acik_brut": None, "acik_komisyon": None, "fark": None, "kaynak": "kapanan", "fark_goster": False}


def serit_view(ctx: Ctx, status: Mapping | None, state: str, kill_file: bool | None, start: float | None, now: datetime,
               curve: Mapping | None, age_s: float | None = None, tk: Mapping | None = None, seviye: str = "taze",
               donem: str | None = None) -> dict:
    d = status or {}
    eq = _f(d.get("equity"))
    pnl_bugun = kz_donem(ctx.closed, gun_basi(now), gun_basi(now, -1))
    tk = tk if tk is not None else toplam_kz(ctx, status, state, start)
    toplam = tk["toplam"]                                                # TOPLAM K/Z: kz_view ile ayni nesne
    acik_n = len(d.get("open_positions") or []) if state == "live" else len(ctx.open)
    # kasa = equity; alt satir "gerceklesen X · acik Y" (tg_sade.kasa_ayrisimi: Telegram gunluk ozetiyle AYNI tanim); acik K/Z TEK NET deger
    ka = TS.kasa_ayrisimi(eq, d.get("unrealized_pnl_usd"), -tk["acik_komisyon"] if tk.get("acik_komisyon") is not None else None) if state == "live" else None
    unreal = ka["acik"] if ka else None
    # zirveden dusus: TEK tanim (tg_sade.zirveden_dusus): motorun donem basindan beri equity zirvesi; yoksa baslangic kasasina gore
    dd = TS.zirveden_dusus(eq, d.get("equity_hwm"), start) if state == "live" else None
    dse = _f(d.get("day_start_equity"))
    bugun_kasa = (eq - dse) if (state == "live" and eq is not None and dse is not None and dse > 0) else None
    return {"kasa": eq, "baslangic": start,
            "kasa_gerceklesen": ka["gerceklesen"] if ka else None, "kasa_acik": unreal,
            "kasa_alt": TS.kasa_alt_metni(ka),
            "bugun": pnl_bugun, "bugun_yuzde": bugun_yuzde(pnl_bugun, d.get("day_start_equity"), start),
            "toplam": toplam, "toplam_yuzde": (toplam / start * 100.0) if (start and toplam is not None) else None,
            "toplam_kaynak": tk["kaynak"],
            "acik": acik_n, "acik_kz": unreal,
            "dusus": dd["mutlak"] if dd else None, "dusus_yuzde": dd["yuzde"] if dd else None,
            "dusus_kaynak": dd["kaynak"] if dd else None,
            "bugun_kasa_degisim": bugun_kasa,
            "durum_yasi_s": age_s, "seviye": seviye, "donem": donem,
            "risk": risk_durumu(d if state == "live" else None, state, kill_file, pnl_bugun, age_s, seviye)}


# ----------------------------------------------------------------------------- K/Z
def kz_view(ctx: Ctx, start: float | None, now: datetime, curve: Mapping | None, tk: Mapping | None = None,
            day_start_equity: Any = None, equity: Any = None) -> dict:
    """K/Z sekmesi. `tk` = toplam_kz sonucu (ust seritle ayni nesne); verilmezse yalniz kapanan toplami hesaplanir. `equity` verilirse egrinin
    SON NOKTASI guncel kasadir (acik K/Z dahil)."""
    cl = [t for t in ctx.closed if t.exit_ts is not None]
    d30 = gun_basi(now, 29)
    donemler = {}
    for ad, a in (("bugun", gun_basi(now)), ("7g", gun_basi(now, 6)), ("30g", d30)):
        v = kz_donem(cl, a, gun_basi(now, -1) if ad == "bugun" else None)
        donemler[ad] = {"kz": v, "yuzde": bugun_yuzde(v, day_start_equity, start) if ad == "bugun" else ((v / start * 100.0) if start else None)}
    # 7g / 30g karti Bugun ile ayni sayiyi gosteriyorsa (gecmis henuz o kadar uzun degil) gizlenir
    for ad in ("7g", "30g"):
        donemler[ad]["gizli"] = abs(donemler[ad]["kz"] - donemler["bugun"]["kz"]) < 0.005 and abs((donemler[ad]["yuzde"] or 0.0) - (donemler["bugun"]["yuzde"] or 0.0)) < 0.005
    egri = []
    if curve and curve.get("points"):
        egri = [[tsi_gun(P.parse_z(p[0])), p[1]] for p in curve["points"] if (P.parse_z(p[0]) or now) >= d30]
    eq = _f(equity)
    if eq is not None and (egri or start):
        if not egri and start:
            egri = [[tsi_gun(now), start]]
        egri.append([tsi_gun(now), eq])                           # son nokta = guncel kasa (acik K/Z dahil); egri onceki noktalarda kapanan K/Z'dir
    wins = [t.realized_pnl for t in cl if (t.realized_pnl or 0) > 0]
    loss = [t.realized_pnl for t in cl if (t.realized_pnl or 0) <= 0]
    rs = [t.r_multiple for t in cl if t.r_multiple is not None]
    if len(cl) >= MIN_ORAN:
        oran = {"kazanma_yuzde": len(wins) / len(cl) * 100.0, "n": len(cl),
                "ort_kazanc": math.fsum(wins) / len(wins) if wins else None,
                "ort_kayip": math.fsum(loss) / len(loss) if loss else None,
                "ort_r": math.fsum(rs) / len(rs) if rs else None, "toplam_r": math.fsum(rs) if rs else None}
    else:
        oran = olculemedi(len(cl), MIN_ORAN)
        if rs:
            oran["toplam_r"] = math.fsum(rs)

    def maliyet(a):
        sel = [t for t in cl if a is None or t.exit_ts >= a]
        return {"komisyon": math.fsum((t.fee_entry or 0.0) + (t.fee_exit or 0.0) for t in sel),
                "fonlama": math.fsum(t.funding_paid or 0.0 for t in sel)}
    mdd = None
    if curve and curve.get("points") and curve.get("max_dd_abs") is not None and curve["max_dd_abs"] < 0:
        mdd = {"mutlak": curve["max_dd_abs"], "yuzde": (curve["max_dd_pct"] * 100.0) if curve.get("max_dd_pct") is not None else None}
    return {"toplam": dict(tk) if tk is not None else toplam_kz(ctx, None, "stale", start),
            "donemler": donemler, "egri": egri if len(egri) >= 2 else None, "oran": oran if cl else None,
            "en_buyuk_dusus": mdd,
            "masraf": {"30g": maliyet(d30), "tumu": maliyet(None)} if cl else None}


# ----------------------------------------------------------------------------- ML1
def risk_metni(ml1_cfg: Any) -> str:
    """#18: 'R' aciklamasi ayardan (ml1.risk_bantlari bantlar/tavan + kesif_risk); okunamazsa genel metin (sayi uydurulmaz)."""
    try:
        bant = ml1_cfg["risk_bantlari"]["bantlar"]
        oranlar = [float(b[1]) for b in bant]
        if ml1_cfg["risk_bantlari"].get("aktif") and oranlar:
            a, b = min(oranlar), max(oranlar)
            return f"R = bir işlemde riske atılan tutar (kasanın %{tr_sayi(a * 100, 1)} – %{tr_sayi(b * 100, 1)}’i; puana göre)."
    except (KeyError, TypeError, ValueError, IndexError):
        pass
    return "R = bir işlemde riske atılan tutar (kasanın küçük bir yüzdesi)."


def ml1_view(ctx: Ctx, now: datetime, *, aktif: Any = None, ogr_durum: Any = None, ml1_cfg: Any = None) -> dict:
    """ML1 sekmesi ve OZET karti. Sayilar `ml1_gorunum.ml1_ozet` (Telegram ile ayni); eski kol kapanis kaydi OKUNMAZ. `aktif` = motor ayarindaki
    `ml1.aktif`. Islemi olmayan kol/grup hicbir yerde listelenmez."""
    oz = MG.ml1_ozet(ctx.decisions, ctx.closed, ctx.open, now, ogr_durum)
    return {"durum": MG.durum(ctx.decisions, now, aktif), **oz, "gruplar": MG.gruplar(ctx.decisions, ctx.closed), "durum_satiri": MG.durum_satiri(oz), "tf_satiri": MG.tf_satiri(oz), "hiz_satiri": MG.hiz_satiri(oz),
            "sanal_notu": MG.sanal_notu(oz), "risk_metni": risk_metni(ml1_cfg), "kalibrasyon_satiri": MG.kalibrasyon_satiri(oz),
            "sifirlama_notu": getattr(ctx, "bas", None) is not None,
            "aciklama_satiri": MG.aciklama_satiri(oz),
            "eleme_notu": MG.eleme_notu(oz),
            "sifirlama_satiri": ("Öğrenme sayıları kasa sıfırlamadan önceki işlemleri de içerir; aşağıdaki tablolar yalnız yeni dönemi gösterir."
                                 if getattr(ctx, "bas", None) is not None else None)}


# ----------------------------------------------------------------------------- teknik
# ----------------------------------------------------------------------------- GOLGE sekmesi (olcum ozeti; karar/ISIK/OZET/ACIK/KAPANAN/KZ/TEKNIK bu veriyi OKUMAZ)
GOLGE_BAYAT_S = 2 * 3600
GOLGE_DURUM = {"ok": ("çalışıyor", "iyi"), "veri_yok": ("veri bekliyor", "uyar"), "hata": ("hata", "kotu")}
GOLGE_YARAR = {"evet": "evet", "hayir": "hayır", "bilinmiyor": "henüz bilinmiyor"}
GOLGE_YIL_GUN = 365
GOLGE_DIGER = "Diğer"
GOLGE_GRUP_SIRA = ("Veri doğruluğu", "ML1 sağlığı", "Alternatif modeller", "Kurulum havuzu", "Kural soruları")   # olcumler.GRUPLAR ile AYNI (test pinler)


def _golge_kalan(il: Mapping | None, ogr: Mapping | None) -> int | None:
    if not isinstance(il, Mapping) or not il.get("hedef"):
        return None
    n, hedef = il.get("n"), il.get("hedef")
    if not (isinstance(n, (int, float)) and isinstance(hedef, (int, float))):
        return None
    if n >= hedef:
        return 0
    anahtar = {"etiketli": "gunluk_hiz", "gercek": "gunluk_hiz_gercek"}.get(str(il.get("birim")))
    hiz = _f((ogr or {}).get(anahtar)) if anahtar else None
    if not hiz or hiz <= 0:
        return None
    return int(math.ceil((hedef - n) / hiz))


_GRUP_KOD = re.compile(r"\b(" + "|".join(sorted([*MG.GRUP_AD, "DIGER"], key=len, reverse=True)) + r")\b")


def _grup_tr(x: Any) -> str:
    """#17: ham fikir grubu kodlarini (PULLBACK_1LEG, DIGER ...) Turkce adlara cevirir; baska metne dokunmaz."""
    return _GRUP_KOD.sub(lambda m: MG.GRUP_AD.get(m.group(1), MG.DIGER_AD), str(x))


def _golge_satir(kimlik: str, b: Mapping, ogr: Mapping | None, now: datetime, *, cevrimdisi: bool = False) -> dict:
    tamam = bool(cevrimdisi and b.get("tamam"))
    if tamam:
        durum, renk = "bitti", "iyi"
        yarar, il = "bilinmiyor", None
    elif cevrimdisi:
        durum, renk = "sırada / çevrimdışı", "notr"
        yarar, il = "bilinmiyor", None
    else:
        durum, renk = GOLGE_DURUM.get(str(b.get("durum")), ("veri bekliyor", "uyar"))
        yarar = b.get("yarar") if b.get("yarar") in GOLGE_YARAR else "bilinmiyor"
        raw = b.get("ilerleme") if isinstance(b.get("ilerleme"), Mapping) else None
        il = None
        if raw is not None and _f(raw.get("n")) is not None and _f(raw.get("hedef")):
            n, h = int(raw["n"]), int(raw["hedef"])
            il = {"n": n, "hedef": h, "yuzde": min(100, int(math.floor(100.0 * n / h))), "birim": raw.get("birim")}
    kalan = _golge_kalan(il, ogr)
    if il is None or kalan is None:
        tarih = None
    elif kalan == 0:
        tarih = "şimdi bakılır"
    elif kalan > GOLGE_YIL_GUN:
        tarih = "1 yıldan uzun"
    else:
        tarih = tsi_gun(now + timedelta(days=kalan))
    gos = [[_grup_tr(x[0]), _grup_tr(x[1])] for x in b["gosterim"] if isinstance(x, (list, tuple)) and len(x) == 2] if isinstance(b.get("gosterim"), list) else []
    return {"kimlik": kimlik, "baslik": str(b.get("baslik") or kimlik), "aciklama": str(b.get("aciklama") or ""), "durum": durum, "durum_renk": renk,
            "yarar": GOLGE_YARAR[yarar], "yarar_kurali": str(b.get("yarar_kurali") or ""), "ilerleme": None if il is None else {k: il[k] for k in ("n", "hedef", "yuzde")},
            "kalan_gun": kalan, "karar_tarihi": tarih, "karar_noktasi": str(b.get("karar_noktasi") or ""),
            "karar_kurali": str(b.get("karar_kurali") or ""),
            "gosterim": gos, "grup": str(b.get("grup") or GOLGE_DIGER), "tamam": tamam, "sonuc": str(b.get("sonuc") or "") if tamam else "",
            "beklemede": (not tamam) and il is None and renk == "uyar"}


def _golge_gruplar(satirlar: list[dict], durumlar: Mapping) -> list[dict]:
    """Ana basliklar: sirayi ilk gorulme belirler; her baslikta calisan / veri bekleyen / hatali / biten sayisi ve en yakin karar (ad + tahmini tarih)."""
    var = {r["grup"] for r in satirlar}
    sira = [g for g in GOLGE_GRUP_SIRA if g in var] + sorted(var - set(GOLGE_GRUP_SIRA), key=lambda g: (g == GOLGE_DIGER, g))
    out = []
    for ad in sira:
        rs = [r for r in satirlar if r["grup"] == ad]
        d = [durumlar.get(r["kimlik"]) for r in rs if not r["tamam"]]
        aday = [r for r in rs if not r["tamam"] and isinstance(r["kalan_gun"], int) and r["karar_tarihi"]]
        en = min(aday, key=lambda r: r["kalan_gun"]) if aday else None
        out.append({"ad": ad, "kimlikler": [r["kimlik"] for r in rs], "sayi": len(rs), "calisan": d.count("ok"), "hata": d.count("hata"),
                    "bekleyen": len(d) - d.count("ok") - d.count("hata"), "biten": sum(1 for r in rs if r["tamam"]),
                    "en_yakin": None if en is None else {"ad": en["baslik"], "tarih": en["karar_tarihi"]}})
    return out


def golge_view(ozet: Mapping | None, ogr: Mapping | None, now: datetime) -> dict:
    """GOLGE sekmesi: `olcum/ozet.json` blogundan sade kartlar (tum metin ozetten; `trader_engine` ice aktarilmaz). Yalniz olcer, islem kararini etkilemez.
    `ozet` yoksa bos liste + `bayat`. Ust verisiz eski blok: `baslik` = kimlik; firlatmaz."""
    if not isinstance(ozet, Mapping) or not isinstance(ozet.get("olcumler"), Mapping):
        return {"guncellendi": None, "bayat": True, "ozet_satiri": "Ölçüm özeti yok.", "satirlar": [], "gruplar": []}
    bloklar = {k: v for k, v in ozet["olcumler"].items() if isinstance(v, Mapping)}
    sira = [k for k in (ozet.get("sira") or []) if k in bloklar] + [k for k in bloklar if k not in (ozet.get("sira") or [])]
    satirlar = [_golge_satir(k, bloklar[k], ogr, now) for k in sira]
    n_ok = sum(1 for k in sira if bloklar[k].get("durum") == "ok")
    n_hata = sum(1 for k in sira if bloklar[k].get("durum") == "hata")
    n_bek = len(sira) - n_ok - n_hata
    biten = 0
    for c in ozet.get("cevrimdisi") or []:
        if not isinstance(c, Mapping):
            continue
        if c.get("tamam"):                                   # biten isler kart olarak gosterilmez (yalniz ozet satirinda sayilir)
            biten += 1
            continue
        satirlar.append(_golge_satir(str(c.get("kimlik") or "cevrimdisi"), c, ogr, now, cevrimdisi=True))
    g = None
    try:
        g = datetime.fromisoformat(str(ozet.get("guncellendi")))
        g = g if g.tzinfo else g.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        g = None
    bayat = g is None or (now - g).total_seconds() > GOLGE_BAYAT_S
    return {"guncellendi": None if g is None else tsi_kisa(g), "bayat": bool(bayat),
            "ozet_satiri": f"{len(sira)} gölge iş: {n_ok} çalışıyor, {n_bek} veri bekliyor, {n_hata} hata" + (f" · {biten} iş bitti" if biten else ""),
            "satirlar": satirlar,
            "gruplar": _golge_gruplar(satirlar, {k: bloklar[k].get("durum") for k in sira})}


def _testnet_alarmi(a: Mapping) -> bool:
    """Testnet golge botuna ait kontrol (ad ':<bot>' ekinde 'testnet'): kagit botu etkilemez; yalniz TEKNIK'te gri bilgi."""
    return "testnet" in str(a.get("name") or "").partition(":")[2].lower()


def _testnet_cumlesi(a: Mapping) -> str:
    if str(a.get("code") or "").removesuffix("_warmup") == "capital_missing":
        return "Testnet botu: sermaye kaydı girilmemiş (gerçek paraya geçişte yapılacak)"
    s, _ = TS.saglik_cumlesi(a.get("name"), a.get("code"))
    return "Testnet botu: " + s[:1].lower() + s[1:]


def _saglik_cumleleri(alerts: list) -> tuple[list[str], list[str]]:
    """Sorunlu saglik kontrolleri -> (sade cumleler, 'Senden' eylemleri). Telegram'a gitmeyen kontroller de adiyla gorunur
    (WARN/CRIT hicbir kontrol panelde adsiz kalmaz); tek sozluk: tg_sade.saglik_cumlesi. OK/SKIPPED duzeyli kayitlar atlanir."""
    out: list[str] = []
    senden: list[str] = []
    for a in alerts:
        if str(a.get("level") or "").upper() in ("OK", "SKIPPED", "INFO") or _testnet_alarmi(a):
            continue
        s, yap = TS.saglik_cumlesi(a.get("name"), a.get("code"))
        if s not in out:
            out.append(s)
        if yap and yap not in senden:
            senden.append(yap)
    return out[:8], senden[:3]


MUTABAKAT_ESKI_S = 26 * 3600      # gunluk kontrol; bu kadar eskiyse uyari


def mutabakat_view(path: str, now: datetime | None = None) -> dict | None:
    """`var/durum/mutabakat_v1.json` -> {"son": "20.11 04:40" (TSI), "islem": N, "uyusmazlik": N}; yok/bozuk/yanlis sema -> None (satir gizlenir)."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(d, dict) or d.get("sema") != "ml.mutabakat.v1":
        return None
    made = P.parse_z(d.get("uretim"))
    n, u = d.get("islem_sayisi"), d.get("uyusmazlik_sayisi")
    if made is None or not all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in (n, u)):
        return None
    now = now or datetime.now(P.UTC)
    yas = max((now - made).total_seconds(), 0.0)
    return {"son": tsi_kisa(made), "islem": n, "uyusmazlik": u, "yas_s": yas, "eski": yas > MUTABAKAT_ESKI_S}


def teknik_view(*, health: Mapping | None, risk_rows: list | None, budget: Mapping | None = None, tut: Mapping | None = None,
                pbo: Mapping | None = None, ctx: Ctx | None = None,
                mutabakat: Mapping | None = None, dayaniklilik: Mapping | None = None, loop_at: Any = None,
                age_s: float | None = None) -> dict:
    out: dict[str, Any] = {}
    if isinstance(dayaniklilik, Mapping):
        sem = [f"{r.get('cift')}: borsada işlem dışı, yeni giriş yok" + (" (açık pozisyon var)" if r.get("open") else "")
               for r in dayaniklilik.get("sembol") or [] if isinstance(r, Mapping)]
        if sem:
            out["dayaniklilik"] = {"sembol": sem}
    if mutabakat:
        out["mutabakat"] = dict(mutabakat)
    if health:
        ov = str(health.get("overall") or "UNKNOWN")
        alerts = health.get("alerts") or []
        uy, senden = _saglik_cumleleri(alerts)
        diger = []
        for a in alerts:
            if isinstance(a, Mapping) and str(a.get("level") or "").upper() not in ("OK", "SKIPPED", "INFO") and _testnet_alarmi(a):
                c = _testnet_cumlesi(a)
                if c not in diger:
                    diger.append(c)
        if diger and ov in ("WARN", "CRIT"):          # genel durum yalniz testnet'ten geliyorsa kagit botu sorunsuz sayilir
            lv = {str(a.get("level") or "").upper() for a in alerts if isinstance(a, Mapping) and not _testnet_alarmi(a)}
            ov = "CRIT" if "CRIT" in lv else ("WARN" if "WARN" in lv else ("UNKNOWN" if "UNKNOWN" in lv else "OK"))
        if ov in ("WARN", "CRIT", "UNKNOWN") and not uy:      # sorun var ama adi okunamadi: yine de gorunur (adsiz ama dürüst)
            uy = [TS.SAGLIK_BILINMEYEN]
        son_dongu = None
        la = P.parse_z(loop_at) if isinstance(loop_at, str) else None
        if la is not None:
            son_dongu = f"{la.astimezone(TR).strftime('%d.%m %H:%M:%S')} TSİ" + (f" ({_yas_metni(age_s)})" if age_s is not None else "")
        out["saglik"] = {"son_dongu": son_dongu, "durum": SAGLIK_TR.get(ov, "Bilinmiyor"), "renk": {"OK": "yesil", "WARN": "sari", "CRIT": "kirmizi"}.get(ov, "sari"),
                         "uyarilar": uy, "senden": senden, "kontrol_bayat": bool(health.get("check_stale")),
                         "diger_botlar": diger[:4]}
    if risk_rows:
        out["limitler"] = [{"ad": r["label"], "kullanilan": r["used"], "limit": r["limit"], "yuzde": r["pct"], "birim": r.get("birim", "$")}
                           for r in risk_rows if r.get("label") != "Günlük zarar"]          # ŞERİT 'Risk durumu' ile ayni sayi: tekrar edilmez
    # #14: butce / kayitlar / dogrulama (tutarlilik, PBO) panoda cizilmiyordu; yuk ve bayat veri olmasin diye uretilmez (bayat tutarlilik atilir)
    return out


def _ilk_sorun(saglik: Mapping) -> str:
    uy = saglik.get("uyarilar") or []
    return (str(uy[0]) + (f" (+{len(uy) - 1} uyarı daha)" if len(uy) > 1 else "")) if uy else "ayrıntı TEKNİK sekmesinde"


def _problem(saglik: Mapping | None, state: str, risk: Mapping, budget: Mapping | None, ml1: Mapping | None = None,
             seviye: str = "taze", son: str | None = None) -> dict:
    sebepler = []
    if state != "live":
        sebepler.append("Bot yanıt vermiyor" + (f" (son güncelleme {son})" if son else ""))
    if saglik and saglik.get("renk") == "kirmizi":
        sebepler.append("Sağlık kontrolü sorun bildiriyor: " + _ilk_sorun(saglik))
    if saglik and saglik.get("kontrol_bayat"):
        sebepler.append("Sağlık kontrolü güncel değil")
    if budget and str(budget.get("month_state") or "") in ("exhausted", "blocked"):
        sebepler.append("Yapay zekâ bütçesi doldu")
    if ml1 and (ml1.get("durum") or {}).get("renk") == "kirmizi":
        sebepler.append("ML1 modeli yüklenemedi")
    if sebepler:
        return {"renk": "kirmizi", "metin": "; ".join(sebepler[:2])}
    if seviye == "sari":
        return {"renk": "sari", "metin": "Bot geç yanıt veriyor" + (f" (son güncelleme {son})" if son else "") + "; değerler son bilinen değerlerdir"}
    if saglik and saglik.get("renk") == "sari":
        return {"renk": "sari", "metin": "Sağlık uyarısı: " + _ilk_sorun(saglik)}
    return {"renk": "yesil", "metin": "Sistem sağlıklı"}


def saglik_yapmali(saglik: Mapping | None) -> str | None:
    """Saglik WARN/CRIT ise 'Ne yapmaliyim?' cumlesi (kullanici eylemi gerekiyorsa o, degilse 'bir sey gerekmiyor'); yoksa None."""
    if not saglik or saglik.get("renk") not in ("sari", "kirmizi") or not saglik.get("uyarilar"):
        return None
    uy = [str(u).rstrip(".") for u in saglik["uyarilar"][:2]]
    sorun = "; ".join(uy) + (f" (+{len(saglik['uyarilar']) - 2} uyarı daha)" if len(saglik["uyarilar"]) > 2 else "")
    if saglik.get("senden"):
        return f"Sağlık uyarısı: {sorun}. " + " ".join(saglik["senden"][:2])
    return f"Bir şey yapmanız gerekmiyor; sağlık uyarısı inceleniyor: {sorun}."


def _ne_yapmali_temel(state: str, risk: Mapping, acik_n: int, kismi: list[str] | None = None) -> str:
    if state != "live":
        return "Bot yanıt vermiyor; ekrandaki değerler son bilinen değerlerdir. Uzun sürerse bana haber ver."
    if risk["renk"] == "kirmizi":
        return "Yeni işlemler kapalı; açık işlemler stoplarla izleniyor. Şimdilik yapılacak bir şey yok."
    if risk["renk"] == "sari":
        return "Günlük zarar limitine yaklaşıldı; limit dolarsa yeni işlem durur. Yapılacak bir şey yok."
    if kismi:
        return "Bir şey yapmanız gerekmiyor; " + "; ".join(kismi) + "."
    if acik_n:
        return f"Bir şey yapmanız gerekmiyor; bot çalışıyor, {acik_n} açık işlem izleniyor."
    return "Bir şey yapmanız gerekmiyor; bot çalışıyor, uygun fırsat bekleniyor."


def ne_yapmali(state: str, risk: Mapping, acik_n: int, kismi: list[str] | None = None, saglik: Mapping | None = None) -> str:
    """Her durumda saglik WARN/CRIT'i anar (bot/risk durumu once gelir, saglik cumlesi arkasina eklenir)."""
    t = _ne_yapmali_temel(state, risk, acik_n, kismi)
    sy = saglik_yapmali(saglik)
    if not sy:
        return t
    if state == "live" and risk["renk"] == "yesil":
        return sy + (" Ayrıca: " + "; ".join(kismi) + "." if kismi else "")      # genel "bir sey gerekmiyor" cümlesinin yerine
    return t + " " + sy
