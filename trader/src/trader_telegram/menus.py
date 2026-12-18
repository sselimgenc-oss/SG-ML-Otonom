"""Telegram Kontrol Merkezi menüleri, salt-okunur görünüm sözleşmesi ve navigasyon.

SG-ML-Telegram koyu lacivert/turkuaz görsel sistemini kullanır:
- Özet, Performans ve Tekil Strateji ekranlarında dinamik 960 px PNG kartı
- Diğer ekranlarda ince 960x92 koyu lacivert/turkuaz başlık şeridi + temiz HTML metin
- Büyük siyah <pre> (copy) kod kutuları kullanılmaz
- Tüm saatler TSİ (UTC+3), kayıtlar UTC'dir; eksik veride sayı uydurulmaz.
"""
from __future__ import annotations

import hashlib
import html
import json
import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


from .config import ControlCenterConfig
from .state import BotStateStore

UTC = timezone.utc
TR = timezone(timedelta(hours=3))

SIGNALS_PAGE_SIZE = 3
PORTFOLIO_PAGE_SIZE = 3
HISTORY_PAGE_SIZE = 3
STRATEGY_LIST_PAGE_SIZE = 8
STRATEGY_DETAIL_PAGE_SIZE = 3

MARKET_LABELS: dict[str, str] = {
    "all": "Tümü",
    "crypto": "Kripto",
    "us": "ABD",
    "bist": "BIST",
    "commodity": "Emtia",
}

PERIOD_LABELS: dict[str, str] = {
    "all": "Tüm dönem",
    "day": "Günlük",
    "week": "Haftalık",
    "month": "Aylık",
}

TIER_TITLES: dict[str, tuple[str, str]] = {
    "main": ("Ana Strateji", "m:str:main"),
    "shadow": ("Gölge", "m:shw:1"),
    "hidden": ("Arşiv", "m:str:hidden:1"),
}

STRATEGY_PREF_KEYS: frozenset[str] = frozenset({"signals", "stop_target", "closes"})

PREF_SPECS: tuple[tuple[str, str, str], ...] = (
    ("signals", "Yeni sinyal", "Yeni sinyal"),
    ("stop_target", "Paper stop / hedef", "Stop / hedef"),
    ("closes", "Paper kapanış", "Sanal kapanış"),
)

PREF_LABELS: tuple[tuple[str, str], ...] = tuple((k, lbl) for k, lbl, _ in PREF_SPECS)

# Özet ekranı: tam 3 satır x 2 sütun = 6 tuş (SG-ML-Telegram tasarımı)
MAIN_MENU_ROUTES: tuple[tuple[tuple[str, str], tuple[str, str]], ...] = (
    (("🎯 Sinyaller", "m:sig:all:1"), ("💼 Portföy", "m:pf:all:1")),
    (("📊 Performans", "m:perf:all"), ("🌐 Piyasalar", "m:mkt")),
    (("••• Diğer", "m:more"), ("↻ Yenile", "a:ref:m:home")),
)

_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(frozen=True)
class ScreenView:
    """Tek sabit mesaj için görsel kart/şerit + HTML açıklama + klavye paketi."""

    text: str
    reply_markup: dict[str, Any]
    toast: str = ""
    media_bytes: bytes | None = None
    media_filename: str = "panel.png"
    media_cache_key: str | None = None


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=False)


_HTML_TAG_RE = re.compile(r"<(/?)([a-zA-Z0-9]+)(?:\s[^>]*)?>")
_CLOSABLE_TAGS: frozenset[str] = frozenset({"b", "strong", "i", "em", "u", "ins", "s", "strike", "del", "code", "pre", "blockquote", "a"})


def _safe_html_text(text: str, limit: int = 4000) -> str:
    """Telegram HTML (4096) sınırında etiketleri bozmadan güvenli kısaltma yapar."""
    cleaned = _CTRL_RE.sub(" ", str(text or "")).strip()
    if len(cleaned) <= limit:
        return cleaned

    # Kapanacak etiketler ve "..." için pay bırak
    budget = max(16, limit - 48)
    cut = cleaned[:budget]

    # Mümkünse son tam satır sınırından kes
    nl = cut.rfind("\n")
    if nl >= budget // 2:
        cut = cut[:nl]

    # Yarım kalmış HTML etiketi (<b...) veya HTML entity (&lt...) temizle
    last_lt = cut.rfind("<")
    last_gt = cut.rfind(">")
    if last_lt > last_gt:
        cut = cut[:last_lt]
    last_amp = cut.rfind("&")
    last_semi = cut.rfind(";")
    if last_amp > last_semi and (len(cut) - last_amp) <= 10:
        cut = cut[:last_amp]

    cut = cut.rstrip()

    # Açık kalmış HTML etiketlerini yığınla bul ve ters sırayla kapat
    stack: list[str] = []
    for m in _HTML_TAG_RE.finditer(cut):
        is_close = bool(m.group(1))
        tag = m.group(2).lower()
        if tag not in _CLOSABLE_TAGS:
            continue
        if not is_close:
            stack.append(tag)
        else:
            for idx in range(len(stack) - 1, -1, -1):
                if stack[idx] == tag:
                    del stack[idx]
                    break

    closing = "".join(f"</{t}>" for t in reversed(stack))
    suffix = "..." + closing
    if len(cut) + len(suffix) > limit:
        max_body = max(0, limit - len(suffix))
        cut = cut[:max_body].rstrip()
        last_lt2 = cut.rfind("<")
        last_gt2 = cut.rfind(">")
        if last_lt2 > last_gt2:
            cut = cut[:last_lt2].rstrip()
    return cut + suffix


def _safe_caption(text: str, limit: int = 1000) -> str:
    """Telegram fotoğraf açıklaması (1024) sınırı içinde güvenli HTML metin."""
    return _safe_html_text(text, limit=limit)


def _fmt_tr_num(val: float, dec: int = 2, signed: bool = False) -> str:
    sign = ""
    if signed:
        if val > 0:
            sign = "+"
        elif val < 0:
            sign = "−"
    elif val < 0:
        sign = "−"
    s = f"{abs(val):,.{dec}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{sign}{s}"


def _fmt_price(val: Any) -> str:
    """Türkçe ondalıklı, enstrüman hassasiyetini koruyan temiz fiyat."""
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        v = float(val)
        av = abs(v)
        if av >= 10000:
            return _fmt_tr_num(v, 0)
        if av >= 100:
            return _fmt_tr_num(v, 1)
        if av >= 1:
            return _fmt_tr_num(v, 2)
        if av >= 0.01:
            return _fmt_tr_num(v, 4)
        return f"{v:.6f}".rstrip("0").rstrip(".").replace(".", ",")
    return "Veri yok"


def _format_closed_r_display(rv: Any, *, win_icon: str = "🟢") -> tuple[str, str]:
    """Kapanan işlem R değerini kazanç / kayıp / başabaş / bilinmiyor olarak ayırır."""
    if isinstance(rv, (int, float)) and not isinstance(rv, bool):
        fval = float(rv)
        if math.isfinite(fval):
            if fval > 0.0:
                return win_icon, _fmt_r(fval)
            if fval < 0.0:
                return "🔴", f"{_fmt_r(fval)} (Kayıp)"
            return "⚪", "0,00 R (Başabaş)"
    return "⚪", "R bilinmiyor"


def _fmt_r(val: Any) -> str:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return f"{_fmt_tr_num(float(val), 2, signed=True)} R"
    return "—"


def _short_sym(sym: Any, max_len: int = 10) -> str:
    s = str(sym or "?").strip()
    if "/" in s:
        s = s.split("/", 1)[0]
    elif s.endswith("USDT") and len(s) > 4:
        s = s[:-4]
    elif s.endswith(".IS") and len(s) > 3:
        s = s[:-3]
    return s[:max_len]


def _short_reason_tr(reason: Any) -> str:
    r = str(reason or "-").strip().lower()
    mapping = {
        "stop": "Stop",
        "target": "Hedef",
        "regime_flip": "Rejim",
        "time_stop": "Süre",
        "trailing_stop": "İz stop",
        "late_entry_rejected": "Geç giriş",
    }
    return mapping.get(r, str(reason or "-")[:14])


def _position_key(pos: Mapping[str, Any]) -> str:
    """Aynı sembolde birden fazla pozisyonu ayıran kararlı kısa kimlik."""
    raw = "|".join(
        str(pos.get(k) or "")
        for k in ("trade_id", "pair", "instrument_id", "strategy_id", "side", "entry_price")
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def _signal_record_id(sig: Mapping[str, Any]) -> str:
    for k in ("selected_signal_id", "signal_id", "group_id"):
        v = str(sig.get(k) or "").strip()
        if v:
            return v
    return ""


def _signal_key(sig: Mapping[str, Any]) -> str:
    """Sinyal detay butonu için liste sırasından bağımsız kalıcı kısa kayıt kimliği."""
    rec_id = _signal_record_id(sig)
    if rec_id:
        return hashlib.sha1(f"sigid:{rec_id}".encode("utf-8")).hexdigest()[:12]
    raw = "|".join(
        str(sig.get(k) or "")
        for k in (
            "instrument_id",
            "symbol",
            "market",
            "direction",
            "timeframe",
            "strategy_id",
            "entry_price",
            "stop",
            "decision_ts",
            "expiry_tsi",
        )
    )
    return hashlib.sha1(f"sigraw:{raw}".encode("utf-8")).hexdigest()[:12]


def _signal_matches_key(sig: Mapping[str, Any], sig_key: str) -> bool:
    if not sig_key:
        return False
    if _signal_key(sig) == sig_key:
        return True
    for k in ("selected_signal_id", "signal_id", "group_id"):
        v = str(sig.get(k) or "").strip()
        if v and v == sig_key:
            return True
    return False


def _finite_num(val: Any) -> float | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    fv = float(val)
    return fv if math.isfinite(fv) else None


def _position_live_metrics(pos: Mapping[str, Any]) -> tuple[float | None, float | None]:
    """Sunum amaçlı anlık % değişim ve anlık R hesabı (trailing/başabaş stop'ta patlamaz)."""
    entry = _finite_num(pos.get("entry_price"))
    mark = _finite_num(pos.get("mark"))
    side = str(pos.get("side") or "long").lower()
    if entry is None or mark is None or entry <= 0.0:
        return None, None

    diff = (entry - mark) if side == "short" else (mark - entry)
    pct = (diff / entry) * 100.0

    # 1) Öncelik: status.json / ledger üzerinden hesaplanmış unrealized_r
    unreal_r = _finite_num(pos.get("unrealized_r"))
    if unreal_r is not None:
        return pct, unreal_r

    # 2) İkinci öncelik: başlangıç stop'u (initial_stop / planned_stop)
    init_stop = _finite_num(pos.get("initial_stop"))
    if init_stop is None:
        init_stop = _finite_num(pos.get("planned_stop"))
    if init_stop is not None:
        risk = abs(entry - init_stop)
        if risk > entry * 1e-6:
            return pct, diff / risk
        return pct, None

    # 3) Son çare: pos["stop"] yalnızca başabaşa çekilmemişse (>= %0.01 mesafe)
    stop = _finite_num(pos.get("stop"))
    if stop is not None:
        risk = abs(entry - stop)
        if risk >= entry * 1e-4:
            return pct, diff / risk
    return pct, None


def _unique_instrument_count(positions: Sequence[Mapping[str, Any]]) -> int:
    """Açık pozisyonlardaki benzersiz enstrüman sayısını hesaplar."""
    uniq: set[str] = set()
    for p in positions:
        key = str(p.get("instrument_id") or p.get("pair") or p.get("symbol") or "").strip().upper()
        if key:
            uniq.add(key)
    return len(uniq)


def _position_mark_time_dt(pos: Mapping[str, Any]) -> datetime | None:
    return parse_iso_utc(pos.get("mark_ts") or pos.get("price_ts"))


def _position_mark_time_text(pos: Mapping[str, Any]) -> str:
    """Pozisyon son fiyat zamanını döndürür; doğrulanmış zaman yoksa 'Bilinmiyor' yazar."""
    dt = _position_mark_time_dt(pos)
    if dt is not None:
        return fmt_tsi_short(dt)
    raw = str(pos.get("mark_tsi") or "").strip()
    if raw and raw.lower() not in ("veri yok", "bilinmiyor", "-", "none"):
        return raw
    return "Bilinmiyor"


def _portfolio_mark_time_summary(positions: Sequence[Mapping[str, Any]]) -> str:
    """Portföy listesi için son fiyat zamanı özeti; bilinmiyorsa açıkça belirtir."""
    if not positions:
        return "Bilinmiyor"
    dts: list[datetime] = []
    text_vals: list[str] = []
    unknown_count = 0
    for p in positions:
        dt = _position_mark_time_dt(p)
        if dt is not None:
            dts.append(dt)
            continue
        txt = _position_mark_time_text(p)
        if txt == "Bilinmiyor":
            unknown_count += 1
        else:
            text_vals.append(txt)
    if dts:
        latest = fmt_tsi_short(max(dts))
        return f"{latest} (bazıları bilinmiyor)" if unknown_count > 0 else latest
    if text_vals:
        uniq = list(dict.fromkeys(text_vals))
        base = uniq[0]
        return f"{base} (bazıları bilinmiyor)" if unknown_count > 0 else base
    return "Bilinmiyor"


_MARKET_CANONICAL_ORDER: dict[str, int] = {
    "crypto": 0,
    "us": 1,
    "bist": 2,
    "commodity": 3,
}


def _market_priority_key(snap: "ReadOnlySnapshot", mkt: str) -> tuple[int, int]:
    """Piyasalar ekranında geciken/eksik/doğrulanamayan piyasaları öne alan sıralama anahtarı."""
    tie = _MARKET_CANONICAL_ORDER.get(mkt, 99)
    det = snap.market_details.get(mkt) if isinstance(snap.market_details, Mapping) else None
    conn = bool(snap.market_connected.get(mkt))
    if isinstance(det, Mapping):
        tgt = int(det.get("target_count", snap.market_targets.get(mkt, 0)) or 0)
        fc = det.get("fresh_count")
        verified = bool(det.get("freshness_verified", False))
        st = str(det.get("status") or "")
        is_outdated = bool(det.get("is_outdated_copy", False))
        if is_outdated or st == "stale_or_delayed" or (verified and isinstance(fc, int) and fc == 0):
            return (0, tie)
        if verified and isinstance(fc, int) and tgt > 0 and fc < tgt:
            return (1, tie)
        if st in ("legacy_unverified", "unverified") or not verified:
            return (2, tie)
        if not conn:
            return (3, tie)
        return (4, tie)
    note = str(snap.market_notes.get(mkt) or "")
    m_rat = re.search(r"(\d+)/(\d+)", note)
    if not conn:
        return (0, tie)
    if m_rat and m_rat.group(1) != m_rat.group(2):
        return (1, tie)
    return (4, tie)


def _market_status_icon(snap: "ReadOnlySnapshot", mkt: str) -> str:
    det = snap.market_details.get(mkt) if isinstance(snap.market_details, Mapping) else None
    conn = bool(snap.market_connected.get(mkt))
    if isinstance(det, Mapping):
        tgt = int(det.get("target_count", snap.market_targets.get(mkt, 0)) or 0)
        fc = det.get("fresh_count")
        verified = bool(det.get("freshness_verified", False))
        st = str(det.get("status") or "")
        is_outdated = bool(det.get("is_outdated_copy", False))
        if is_outdated:
            return "🔴"
        if verified and isinstance(fc, int):
            if st == "stale_or_delayed" or fc == 0:
                return "🔴"
            if fc < tgt:
                return "🟡"
            return "🟢"
        if st in ("legacy_unverified", "unverified"):
            return "🟡"
        return "🔴"
    note = str(snap.market_notes.get(mkt) or "")
    m_rat = re.search(r"(\d+)/(\d+)", note)
    if conn and m_rat and m_rat.group(1) != m_rat.group(2):
        return "🟡"
    return "🟢" if conn else "🔴"


def fmt_tsi(dt: datetime | None) -> str:
    if dt is None:
        return "Veri yok"
    return dt.astimezone(TR).strftime("%d.%m.%Y %H:%M TSİ")


def _fmt_holding_duration(entry_dt: datetime, end_dt: datetime) -> str:
    """İki zaman damgası arasındaki taşıma süresini sade Türkçe gösterir."""
    secs = max(0, int((end_dt - entry_dt).total_seconds()))
    if secs < 3600:
        return "< 1 saat"
    hours = secs // 3600
    if hours < 24:
        return f"{hours} saat"
    days = hours // 24
    rem_h = hours % 24
    if days < 7 and rem_h > 0:
        return f"{days} gün {rem_h} saat"
    return f"{days} gün"


def fmt_tsi_short(dt: datetime | None) -> str:
    if dt is None:
        return "Veri yok"
    return dt.astimezone(TR).strftime("%d.%m %H:%M TSİ")


def parse_iso_utc(raw: Any) -> datetime | None:
    if isinstance(raw, datetime):
        return raw.astimezone(UTC) if raw.tzinfo else raw.replace(tzinfo=UTC)
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def fmt_age_tr(now: datetime, dt: datetime | None) -> str:
    if dt is None:
        return "Veri yok"
    sec = max(0, int((now.astimezone(UTC) - dt.astimezone(UTC)).total_seconds()))
    if sec < 60:
        return f"{sec} sn"
    mins = sec // 60
    if mins < 120:
        return f"{mins} dk"
    hours = mins // 60
    if hours < 48:
        return f"{hours} saat"
    return f"{hours // 24} gün"


def _mode_badge(snap: ReadOnlySnapshot) -> str:
    m = str(snap.mode or "").strip().lower()
    if m == "paper":
        return "SANAL İŞLEM"
    if m == "live":
        return "CANLI MOD"
    return (m.upper()[:14] or "BİLİNMİYOR")


@dataclass(frozen=True)
class ReadOnlySnapshot:
    """12B/12C ortak salt-okunur veri anlık görüntüsü (ekranlar yalnız bunu okur)."""

    generated_at: datetime
    mode: str = "paper"
    live_execution_disabled: bool = True
    last_scan_at: datetime | None = None
    next_scan_note: str = "Planlı tarama doğrulanamadı"
    active_instruments: int = 0
    target_instruments: int = 98
    market_targets: dict[str, int] = field(
        default_factory=lambda: {"crypto": 29, "us": 30, "bist": 30, "commodity": 9}
    )
    market_connected: dict[str, bool] = field(
        default_factory=lambda: {"crypto": False, "us": False, "bist": False, "commodity": False}
    )
    market_notes: dict[str, str] = field(
        default_factory=lambda: {
            "crypto": "Otomatik 4H tarama henüz etkin değil",
            "us": "Bağlı değil (sonraki aşama)",
            "bist": "Bağlı değil (sonraki aşama)",
            "commodity": "Bağlı değil (sonraki aşama)",
        }
    )
    market_details: dict[str, dict[str, Any]] = field(default_factory=dict)
    main_strategies: tuple[str, ...] = ("C09", "C10", "C14", "C12", "C04", "C05", "C08", "C17", "C24", "C15")
    shadow_strategies: tuple[str, ...] = (
        "S03A", "S05A", "C09", "C06", "C15", "C19",
        "C03", "C17", "C05", "C18", "C23", "C24",
    )
    hidden_strategies: tuple[str, ...] = (
        "S01A", "S01B", "S02A", "S02B", "S03B", "S04A",
        "C01", "C02", "C04", "C07", "C11", "C12", "C13", "C21", "C22",
    )
    risk_pct_by_market: dict[str, float] = field(
        default_factory=lambda: {"crypto": 0.005, "us": 0.01, "bist": 0.01, "commodity": 0.01}
    )
    strategy_notifications_enabled: bool = False
    signals: tuple[dict[str, Any], ...] = ()
    expired_signals_count: int = 0
    signal_source_status: str = "ok"
    signal_source_error: str | None = None
    open_positions: tuple[dict[str, Any], ...] = ()
    closed_trades: tuple[dict[str, Any], ...] = ()
    closed_trades_truncated: bool = False
    closed_trades_limit: int | None = None
    closed_trades_total: int | None = None
    skipped_decisions: tuple[dict[str, Any], ...] = ()
    performance_by_period: dict[str, dict[str, Any]] = field(default_factory=dict)
    ml1_summary: dict[str, Any] = field(default_factory=dict)
    shadow_summary: dict[str, Any] = field(default_factory=dict)
    hidden_summary: dict[str, Any] = field(default_factory=dict)
    strategy_details: dict[str, dict[str, Any]] = field(default_factory=dict)
    strategy_display_names: dict[str, str] = field(default_factory=dict)
    system_warnings: tuple[str, ...] = ()
    version_label: str = "main"


def _read_json_safe(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def build_default_snapshot(
    cfg: ControlCenterConfig,
    now_fn: Callable[[], datetime] | None = None,
) -> ReadOnlySnapshot:
    now = (now_fn or (lambda: datetime.now(UTC)))().astimezone(UTC)

    main_s: tuple[str, ...] = ()
    shadow_s: tuple[str, ...] = ()
    hidden_s: tuple[str, ...] = ()
    risk_map = {"crypto": 0.005, "us": 0.01, "bist": 0.01, "commodity": 0.01}
    live_disabled = True
    strat_notify_enabled = False
    warnings: list[str] = []

    strat_doc = _read_json_safe(cfg.strategies_path)
    if strat_doc is not None:
        raw_tiers = strat_doc.get("tiers")
        if not isinstance(raw_tiers, Mapping):
            warnings.append("paper_strategies.json: tiers alanı beklenen sözlük türünde değil.")
        else:
            parsed_tiers: dict[str, tuple[str, ...]] = {}
            for t_name in ("main", "shadow", "hidden_archive"):
                if t_name not in raw_tiers:
                    parsed_tiers[t_name] = ()
                    continue
                t_val = raw_tiers.get(t_name)
                if not isinstance(t_val, Mapping):
                    warnings.append(f"paper_strategies.json: tiers.{t_name} beklenen sözlük türünde değil.")
                    parsed_tiers[t_name] = ()
                    continue
                raw_list = t_val.get("strategies")
                if raw_list is None:
                    parsed_tiers[t_name] = ()
                elif not isinstance(raw_list, list):
                    warnings.append(f"paper_strategies.json: tiers.{t_name}.strategies liste türünde değil.")
                    parsed_tiers[t_name] = ()
                else:
                    clean_ids = [s.strip() for s in raw_list if isinstance(s, str) and s.strip()]
                    parsed_tiers[t_name] = tuple(clean_ids)
                if t_name == "main":
                    raw_notify = t_val.get("notify")
                    if raw_notify is not None and not isinstance(raw_notify, bool):
                        warnings.append("paper_strategies.json: tiers.main.notify boolean olmalıdır (kapalı varsayıldı).")
                    strat_notify_enabled = raw_notify is True
            main_s = parsed_tiers.get("main", ())
            shadow_s = parsed_tiers.get("shadow", ())
            hidden_s = parsed_tiers.get("hidden_archive", ())
        rules = strat_doc.get("rules") or {}
        if isinstance(rules, Mapping) and isinstance(rules.get("risk_pct_by_market"), Mapping):
            risk_map = {str(k): float(v) for k, v in rules["risk_pct_by_market"].items()}
        live_disabled = bool(strat_doc.get("live_execution_disabled", True))
    else:
        warnings.append("paper_strategies.json okunamadı (strateji yapılandırması eksik).")

    target_total = 0
    mkt_targets = {"crypto": 0, "us": 0, "bist": 0, "commodity": 0}
    uni_doc = _read_json_safe(cfg.universe_path)
    if uni_doc is not None and isinstance(uni_doc.get("instruments"), list):
        insts = [x for x in uni_doc["instruments"] if isinstance(x, Mapping) and x.get("active", True)]
        counts = {"crypto": 0, "us": 0, "bist": 0, "commodity": 0}
        for inst in insts:
            ac = str(inst.get("asset_class") or "").lower()
            it = str(inst.get("instrument_type") or "").lower()
            if ac == "crypto":
                counts["crypto"] += 1
            elif ac == "commodity":
                counts["commodity"] += 1
            elif it == "bist_equity":
                counts["bist"] += 1
            else:
                counts["us"] += 1
        mkt_targets = counts
        target_total = sum(mkt_targets.values())
        if target_total <= 0:
            warnings.append("universe.production.json içinde aktif enstrüman bulunamadı.")
    else:
        warnings.append("universe.production.json okunamadı (evren yapılandırması eksik).")

    status_doc = _read_json_safe(cfg.data_dir / "status.json")
    last_scan_at = parse_iso_utc((status_doc or {}).get("loop_at"))
    mode = str((status_doc or {}).get("mode") or "paper")
    open_pos: list[dict[str, Any]] = []
    if status_doc and isinstance(status_doc.get("open_positions"), list):
        for p in status_doc["open_positions"]:
            if isinstance(p, Mapping):
                open_pos.append(dict(p))

    if status_doc is None:
        warnings.append("Durum dosyası (status.json) bulunamadı.")

    return ReadOnlySnapshot(
        generated_at=now,
        mode=mode,
        live_execution_disabled=live_disabled,
        last_scan_at=last_scan_at,
        active_instruments=0,
        target_instruments=target_total,
        market_targets=mkt_targets,
        main_strategies=main_s,
        shadow_strategies=shadow_s,
        hidden_strategies=hidden_s,
        risk_pct_by_market=risk_map,
        strategy_notifications_enabled=strat_notify_enabled,
        open_positions=tuple(open_pos),
        system_warnings=tuple(warnings),
    )


def _kb(rows: list[list[tuple[str, str]]]) -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [{"text": label, "callback_data": data} for label, data in row]
            for row in rows
            if row
        ]
    }


def _nav_footer(current_route: str, back_route: str | None = "m:home") -> list[tuple[str, str]]:
    row: list[tuple[str, str]] = []
    if back_route:
        row.append(("← Geri", back_route))
    row.append(("↻ Yenile", f"a:ref:{current_route}"))
    row.append(("⌂ Özet", "m:home"))
    return row


def _extract_missing_markets(snap: ReadOnlySnapshot) -> list[str]:
    out: list[str] = []
    for mkt in ("crypto", "us", "bist", "commodity"):
        det = snap.market_details.get(mkt) if isinstance(snap.market_details, Mapping) else None
        target = int(snap.market_targets.get(mkt, 0) or 0)
        note = str(snap.market_notes.get(mkt) or "")
        conn = bool(snap.market_connected.get(mkt))
        if isinstance(det, Mapping):
            st = str(det.get("status") or "")
            if st == "stale_or_delayed":
                lbl = "yeni tarama bekleniyor" if det.get("is_outdated_copy") else "gecikmiş"
                out.append(f"{MARKET_LABELS[mkt]} {lbl}")
                continue
            if st in ("legacy_unverified", "unverified") or (conn and not det.get("freshness_verified", False)):
                out.append(f"{MARKET_LABELS[mkt]} güncellik doğrulanamadı")
                continue
            if not conn:
                out.append(f"{MARKET_LABELS[mkt]} bağlı değil")
                continue
            fc = det.get("fresh_count")
            tc = int(det.get("target_count", target) or 0)
            if isinstance(fc, int) and tc > 0 and fc < tc:
                out.append(f"{MARKET_LABELS[mkt]} {tc - fc} eksik")
            continue
        if not conn:
            out.append(f"{MARKET_LABELS[mkt]} bağlı değil")
            continue
        m = re.search(r"(\d+)\s*/\s*(\d+)", note)
        if m:
            fresh, tot = int(m.group(1)), int(m.group(2))
            if fresh < tot:
                out.append(f"{MARKET_LABELS[mkt]} {tot - fresh} eksik")
    return out


def _period_cutoff_tr_utc(now: datetime, period: str) -> datetime | None:
    days_back_map = {"day": 0, "week": 6, "month": 29}
    days_back = days_back_map.get(period)
    if days_back is None:
        return None
    local = now.astimezone(TR) - timedelta(days=days_back)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


def _format_date_range_tr(start_ts: Any, end_ts: Any) -> str | None:
    d0 = parse_iso_utc(start_ts)
    d1 = parse_iso_utc(end_ts)
    if d0 is None and d1 is None:
        return None
    if d0 is None:
        d0 = d1
    if d1 is None:
        d1 = d0
    assert d0 is not None and d1 is not None
    if d0 > d1:
        d0, d1 = d1, d0
    s0 = d0.astimezone(TR).strftime("%d.%m.%Y")
    s1 = d1.astimezone(TR).strftime("%d.%m.%Y")
    return s0 if s0 == s1 else f"{s0} – {s1}"


def _period_trade_scope(snap: ReadOnlySnapshot, period: str) -> dict[str, Any]:
    cutoff = _period_cutoff_tr_utc(snap.generated_at, period)
    vals: list[float] = []
    dts: list[datetime] = []
    strats: set[str] = set()
    for t in reversed(snap.closed_trades):
        dt = parse_iso_utc(t.get("exit_ts"))
        if cutoff is not None and (dt is None or dt < cutoff):
            continue
        rv = t.get("r_multiple")
        if not isinstance(rv, (int, float)):
            continue
        vals.append(float(rv))
        if dt is not None:
            dts.append(dt)
        sid = str(t.get("strategy_id") or t.get("setup") or "").strip().upper()
        if sid:
            strats.add(sid)
    date_range = _format_date_range_tr(min(dts), max(dts)) if dts else None
    return {
        "r_values": vals,
        "date_range": date_range,
        "strategy_count": len(strats) if strats else None,
    }


def _period_r_values(snap: ReadOnlySnapshot, period: str) -> list[float]:
    return list(_period_trade_scope(snap, period)["r_values"])


class MenuRenderer:
    """SG-ML-Telegram görsel panel üreticisi (6 tuşlu Özet + tüm alt ekranlar)."""

    def __init__(
        self,
        cfg: ControlCenterConfig,
        state: BotStateStore,
        snapshot_fn: Callable[[], ReadOnlySnapshot] | None = None,
    ) -> None:
        self.cfg = cfg
        self.state = state
        self._snapshot_fn = snapshot_fn or (lambda: build_default_snapshot(cfg))

    def render(self, route: str) -> tuple[str, dict[str, Any], str]:
        """Geriye dönük uyumlu çağrı -> (html_metni, reply_markup, toast)."""
        view = self.render_screen(route)
        return view.text, view.reply_markup, view.toast

    def render_screen(self, route: str) -> ScreenView:
        """Rotayı işler -> ScreenView (PNG kart/şerit + HTML açıklama + klavye + toast)."""
        route = (route or "m:home").strip()
        toast = ""

        if route.startswith("a:ref:"):
            target = route[len("a:ref:") :] or "m:home"
            v = self.render_screen(target)
            return ScreenView(
                text=v.text,
                reply_markup=v.reply_markup,
                toast="Son kayıt yeniden okundu.",
                media_bytes=v.media_bytes,
                media_filename=v.media_filename,
                media_cache_key=v.media_cache_key,
            )

        if route.startswith("a:nt:"):
            pref_key = route[len("a:nt:") :]
            allowed_keys = {key for key, _, _ in PREF_SPECS}
            if pref_key not in allowed_keys:
                v = self.render_screen("m:notif")
                return ScreenView(v.text, v.reply_markup, toast="Bu bildirim tercihi artık desteklenmiyor.",
                                  media_bytes=v.media_bytes, media_filename=v.media_filename,
                                  media_cache_key=v.media_cache_key)
            try:
                prefs = self.state.toggle_pref(pref_key)
                status_txt = "Açık" if prefs[pref_key] else "Kapalı"
                toast = f"Tercih güncellendi: {status_txt}"
            except ValueError:
                return self._unknown_route()
            v = self.render_screen("m:notif")
            return ScreenView(
                text=v.text,
                reply_markup=v.reply_markup,
                toast=toast,
                media_bytes=v.media_bytes,
                media_filename=v.media_filename,
                media_cache_key=v.media_cache_key,
            )

        if route.startswith("a:fav:"):
            parts = route.split(":", 3)
            if len(parts) < 4:
                return self._unknown_route()
            sym, back_route = parts[2], parts[3]
            added, _ = self.state.toggle_favorite(sym)
            toast = f"{sym} favorilere eklendi." if added else f"{sym} favorilerden çıkarıldı."
            v = self.render_screen(back_route)
            return ScreenView(
                text=v.text,
                reply_markup=v.reply_markup,
                toast=toast,
                media_bytes=v.media_bytes,
                media_filename=v.media_filename,
                media_cache_key=v.media_cache_key,
            )

        snap = self._snapshot_fn()

        if route == "m:home":
            return self._render_home(snap)
        if route == "m:more":
            return self._render_more(snap)
        if route.startswith("m:mktpick:"):
            parts = route.split(":")
            if len(parts) >= 5 and parts[2] in ("sig", "pf"):
                src = parts[2]
                cur_mkt = parts[3] if parts[3] in MARKET_LABELS else "all"
                cur_page = int(parts[4]) if parts[4].isdigit() else 1
                return self._render_market_picker(snap, src, cur_mkt, max(1, cur_page))
            return self._unknown_route()
        if route.startswith("m:sig:"):
            parts = route.split(":")
            mkt = parts[2] if len(parts) > 2 and parts[2] in MARKET_LABELS else "all"
            page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
            return self._render_signals(snap, mkt, max(1, page))
        if route.startswith("m:sigd:"):
            parts = route.split(":")
            if len(parts) >= 5 and parts[2] and parts[4].isdigit():
                mkt = parts[3] if parts[3] in MARKET_LABELS else "all"
                return self._render_signal_detail(snap, parts[2], mkt, max(1, int(parts[4])))
            return self._unknown_route()
        if route.startswith("m:pf:"):
            parts = route.split(":")
            mkt = parts[2] if len(parts) > 2 and parts[2] in MARKET_LABELS else "all"
            page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
            return self._render_portfolio(snap, mkt, max(1, page))
        if route.startswith("m:pfd:"):
            parts = route.split(":")
            if len(parts) >= 5:
                pos_key = parts[2]
                mkt = parts[3] if parts[3] in MARKET_LABELS else "all"
                page = int(parts[4]) if parts[4].isdigit() else 1
                return self._render_position_detail(snap, pos_key, mkt, max(1, page))
            return self._unknown_route()
        if route.startswith("m:perf:"):
            period = route.split(":")[2] if len(route.split(":")) > 2 else "all"
            if period not in PERIOD_LABELS:
                period = "all"
            return self._render_performance(snap, period)
        if route == "m:ai":
            return self._render_ai(snap)
        if route == "m:mkt":
            return self._render_markets(snap, None)
        if route.startswith("m:mkt:"):
            mkt = route.split(":")[2]
            if mkt not in ("crypto", "us", "bist", "commodity"):
                return self._unknown_route()
            return self._render_markets(snap, mkt)
        if route == "m:str":
            return self._render_strategies(snap, "overview", 1)
        if route == "m:str:main" or route.startswith("m:str:main:"):
            parts = route.split(":")
            page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
            return self._render_strategies(snap, "main", max(1, page))
        if route.startswith("m:str:shadow"):
            parts = route.split(":")
            page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
            if not snap.shadow_strategies:
                return self._missing_tier_view(snap)
            return self._render_shadow(snap, max(1, page))
        if route.startswith("m:str:hidden"):
            parts = route.split(":")
            page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
            if not snap.hidden_strategies:
                return self._missing_tier_view(snap)
            return self._render_strategies(snap, "hidden", max(1, page))
        if route.startswith("m:strd:"):
            parts = route.split(":")
            if len(parts) >= 4 and parts[2] in TIER_TITLES:
                tier = parts[2]
                if tier != "main" and not self._tier_configured(snap, tier):
                    return self._missing_tier_view(snap)
                sid = parts[3].strip().upper()
                page = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else 1
                list_page = int(parts[5]) if len(parts) > 5 and parts[5].isdigit() else 1
                return self._render_strategy_detail(snap, tier, sid, max(1, page), max(1, list_page))
            return self._unknown_route()
        if route == "m:shw" or route.startswith("m:shw:"):
            parts = route.split(":")
            page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
            if not snap.shadow_strategies:
                return self._missing_tier_view(snap)
            return self._render_shadow(snap, max(1, page))
        if route.startswith("m:hist:"):
            parts = route.split(":")
            tab = parts[2] if len(parts) > 2 and parts[2] in ("closed", "skipped") else "closed"
            page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
            return self._render_history(snap, tab, max(1, page))
        if route == "m:notif":
            return self._render_notifications(snap)
        if route == "m:sys":
            return self._render_system(snap)

        return self._unknown_route()

    def _banner_view(
        self,
        snap: ReadOnlySnapshot,
        title: str,
        text: str,
        rows: list[list[tuple[str, str]]],
        toast: str = "",
    ) -> ScreenView:
        badge = _mode_badge(snap)
        hdr = f"<b>{_esc(title)}</b> · <code>{_esc(badge)}</code>"
        body = f"{hdr}\n\n{text}" if text else hdr
        return ScreenView(
            text=_safe_html_text(body),
            reply_markup=_kb(rows),
            toast=toast,
            media_bytes=None,
            media_filename="",
            media_cache_key=None,
        )

    def _unknown_route(self) -> ScreenView:
        return ScreenView(
            text=_safe_html_text("⚠️ <b>Geçersiz veya süresi dolmuş menü isteği.</b>\nÖzet ekranını kullanın."),
            reply_markup=self._home_kb(),
            toast="Geçersiz buton.",
            media_bytes=None,
            media_filename="",
            media_cache_key=None,
        )

    @staticmethod
    def _inline_market_filter_row(src: str, current_mkt: str) -> list[tuple[str, str]]:
        return [
            (f"✓ {MARKET_LABELS[k]}" if k == current_mkt else MARKET_LABELS[k], f"m:{src}:{k}:1")
            for k in ("all", "crypto", "us", "bist", "commodity")
        ]

    @staticmethod
    def _tier_configured(snap: ReadOnlySnapshot, tier: str) -> bool:
        return bool(snap.shadow_strategies if tier == "shadow" else snap.hidden_strategies)

    def _missing_tier_view(self, snap: ReadOnlySnapshot) -> ScreenView:
        view = self._render_strategies(snap, "main", 1)
        return ScreenView(view.text, view.reply_markup,
                          toast="Bu strateji grubu yapılandırılmamış. Paper strateji listesi açıldı.",
                          media_bytes=view.media_bytes, media_filename=view.media_filename,
                          media_cache_key=view.media_cache_key)

    def _home_kb(self) -> dict[str, Any]:
        return _kb([[left, right] for left, right in MAIN_MENU_ROUTES])

    # ------------------------------------------------------------------
    # 0) ÖZET (ANA MENÜ) — 960x410 Dinamik Kart + 2x2 + Diğer/Yenile
    # ------------------------------------------------------------------
    def _render_home(self, snap: ReadOnlySnapshot) -> ScreenView:
        lock_txt = "Otomatik Emir Kapalı" if snap.live_execution_disabled else "Kilit Kontrol Edilmeli"
        open_count = len(snap.open_positions)
        uniq_count = _unique_instrument_count(snap.open_positions)
        missing = _extract_missing_markets(snap)
        badge = _mode_badge(snap)

        scan_ts = fmt_tsi(snap.last_scan_at)
        age = fmt_age_tr(snap.generated_at, snap.last_scan_at)
        scope_line = (
            f"<b>{snap.active_instruments}/{snap.target_instruments} enstrüman güncel</b>"
            if snap.target_instruments > 0
            else "<b>Kapsam doğrulanamadı</b>"
        )
        if missing:
            scope_line += f" · ⚠️ {_esc(', '.join(missing[:2]))}"

        lines = [
            f"<b>SG-ML-Otonom</b> · <code>{_esc(badge)}</code>",
            "",
            f"<b>{_esc(lock_txt)}</b> · <b>{len(snap.signals)}</b> yeni sinyal",
            f"Açık işlem: <b>{open_count}</b> · Benzersiz enstrüman: <b>{uniq_count}</b>",
            f"Son tarama {_esc(scan_ts)} · {_esc(age)} önce",
            f"<blockquote>{scope_line}</blockquote>",
        ]
        return ScreenView(
            text=_safe_html_text("\n".join(lines)),
            reply_markup=self._home_kb(),
            media_bytes=None,
            media_filename="",
            media_cache_key=None,
        )

    # ------------------------------------------------------------------
    # 11) ••• DİĞER (İkinci Düzey Menü)
    # ------------------------------------------------------------------
    def _render_more(self, snap: ReadOnlySnapshot) -> ScreenView:
        single_tier = bool(snap.main_strategies) and not snap.shadow_strategies and not snap.hidden_strategies
        strat_lbl = "🧪 Paper stratejiler" if single_tier else "🧪 Stratejiler"
        rows: list[list[tuple[str, str]]] = [
            [(strat_lbl, "m:str"), ("📜 Geçmiş", "m:hist:closed:1")],
        ]
        if snap.shadow_strategies:
            rows.append([("👁 Gölge", "m:shw:1"), ("🧠 ML1", "m:ai")])
            rows.append([("⚙️ Sistem", "m:sys")])
        else:
            rows.append([("🧠 ML1", "m:ai"), ("⚙️ Sistem", "m:sys")])
        rows.append(_nav_footer("m:more"))
        return self._banner_view(snap, "Diğer", "Stratejiler, geçmiş, model puanı ve sistem durumu.", rows)

    # ------------------------------------------------------------------
    # 12) PİYASA FİLTRESİ SEÇİMİ
    # ------------------------------------------------------------------
    def _render_market_picker(
        self, snap: ReadOnlySnapshot, src: str, cur_mkt: str, cur_page: int
    ) -> ScreenView:
        source_items = snap.signals if src == "sig" else snap.open_positions
        counts: dict[str, int] = {"all": len(source_items), "crypto": 0, "us": 0, "bist": 0, "commodity": 0}
        for it in source_items:
            mk = str(it.get("market") or "").lower()
            if mk in counts:
                counts[mk] += 1

        def _lbl(key: str) -> str:
            base = f"{MARKET_LABELS[key]} ({counts.get(key, 0)})"
            return f"✓ {base}" if key == cur_mkt else base

        src_title = "Sinyaller" if src == "sig" else "Portföy"
        rows = [
            [(_lbl("all"), f"m:{src}:all:1")],
            [(_lbl("crypto"), f"m:{src}:crypto:1"), (_lbl("us"), f"m:{src}:us:1")],
            [(_lbl("bist"), f"m:{src}:bist:1"), (_lbl("commodity"), f"m:{src}:commodity:1")],
            _nav_footer(f"m:mktpick:{src}:{cur_mkt}:{cur_page}", f"m:{src}:{cur_mkt}:{cur_page}"),
        ]
        return self._banner_view(
            snap,
            f"Piyasa filtresi · {src_title}",
            f"Görüntülemek istediğiniz piyasayı seçin. Mevcut filtre: <b>{_esc(MARKET_LABELS[cur_mkt])}</b>",
            rows,
        )

    # ------------------------------------------------------------------
    # 1) SİNYALLER (Sayfa Başına 3 Kayıt) & SİNYAL DETAYI
    # ------------------------------------------------------------------
    def _render_signals(self, snap: ReadOnlySnapshot, market: str, page: int) -> ScreenView:
        items = [s for s in snap.signals if market == "all" or s.get("market") == market]
        favs = set(self.state.get_favorites())
        total_pages = max(1, (len(items) + SIGNALS_PAGE_SIZE - 1) // SIGNALS_PAGE_SIZE)
        page = max(1, min(page, total_pages))
        route = f"m:sig:{market}:{page}"
        rows: list[list[tuple[str, str]]] = [self._inline_market_filter_row("sig", market)]

        if snap.signal_source_status == "missing":
            lines = [
                f"<b>Sinyal kaynağı bulunamadı</b> · {_esc(MARKET_LABELS[market])}",
                f"Son tarama {_esc(fmt_tsi_short(snap.last_scan_at))}",
                "<blockquote>⚠️ Sinyal dosyası (notifications_main.jsonl) bulunamadı.</blockquote>",
            ]
        elif snap.signal_source_status == "unreadable":
            err_msg = snap.signal_source_error or "notifications_main.jsonl okunamadı."
            lines = [
                f"<b>Sinyal kaynağı okunamadı</b> · {_esc(MARKET_LABELS[market])}",
                f"Son tarama {_esc(fmt_tsi_short(snap.last_scan_at))}",
                f"<blockquote>⚠️ {_esc(err_msg)}</blockquote>",
            ]
        elif not items:
            strat_lbl = (
                f"{len(snap.main_strategies)} strateji"
                if snap.main_strategies
                else "Strateji yapılandırması yok"
            )
            lines = [
                f"<b>Yeni sinyal yok</b> · {_esc(MARKET_LABELS[market])}",
                f"{strat_lbl} · Son tarama {_esc(fmt_tsi_short(snap.last_scan_at))}",
            ]
            if snap.signal_source_error:
                lines.append(f"<blockquote>⚠️ {_esc(snap.signal_source_error)}</blockquote>")
            if snap.expired_signals_count > 0:
                lines.append(f"<blockquote>{snap.expired_signals_count} eski kayıt aktif listeye dahil değil.</blockquote>")
        else:
            start = (page - 1) * SIGNALS_PAGE_SIZE
            chunk = items[start : start + SIGNALS_PAGE_SIZE]
            lines = [
                f"<b>{len(items)} geçerli sinyal</b> · {_esc(MARKET_LABELS[market])}",
                f"Sayfa {page}/{total_pages} · Detay için sinyale dokunun",
            ]
            for idx, sig in enumerate(chunk, start=start + 1):
                sym = str(sig.get("symbol") or sig.get("instrument_id") or "?")
                star = "⭐ " if sym.upper() in favs else ""
                direction = str(sig.get("direction") or "").upper()
                strats = "+".join(self._sname(snap, x) for x in (sig.get("strategies") or [str(sig.get("strategy_id") or "-")]))
                exp = str(sig.get("expiry_tsi") or "")
                skey = _signal_key(sig)
                rows.append([(f"{star}{_short_sym(sym, 9)} · {direction} · {strats[:14]}", f"m:sigd:{skey}:{market}:{page}")])
                if exp:
                    lines.append(f"{idx}) <b>{_esc(sym)}</b> {direction} ({_esc(strats)}) · Son: {_esc(exp)}")
                else:
                    lines.append(f"{idx}) <b>{_esc(sym)}</b> {direction} ({_esc(strats)})")
            if snap.signal_source_error:
                lines.append(f"<i>⚠️ {_esc(snap.signal_source_error)}</i>")
            if total_pages > 1:
                pag: list[tuple[str, str]] = []
                if page > 1:
                    pag.append(("← Önceki", f"m:sig:{market}:{page - 1}"))
                pag.append((f"{page} / {total_pages}", route))
                if page < total_pages:
                    pag.append(("Sonraki →", f"m:sig:{market}:{page + 1}"))
                rows.append(pag)

        rows.append([("🧪 Stratejiler", "m:str")])
        rows.append(_nav_footer(route))
        return self._banner_view(snap, "Sinyaller", "\n".join(lines), rows)

    def _render_signal_detail(
        self, snap: ReadOnlySnapshot, sig_key: str, market: str, page: int
    ) -> ScreenView:
        items = [s for s in snap.signals if market == "all" or s.get("market") == market]
        back = f"m:sig:{market}:{page}"
        sig = next((s for s in items if _signal_matches_key(s, sig_key)), None)
        if sig is None and market != "all":
            sig = next((s for s in snap.signals if _signal_matches_key(s, sig_key)), None)
        if sig is None:
            v = self._render_signals(snap, market, page)
            notice = "<blockquote>⚠️ Bu sinyal kaydı artık aktif değil (süresi dolmuş veya kapanmış). Liste yenilendi.</blockquote>"
            return ScreenView(
                text=_safe_html_text(f"{notice}\n\n{v.text}"),
                reply_markup=v.reply_markup,
                toast="Bu sinyal kaydı artık aktif değil; liste yenilendi.",
                media_bytes=v.media_bytes,
                media_filename=v.media_filename,
                media_cache_key=v.media_cache_key,
            )
        sym = str(sig.get("symbol") or sig.get("instrument_id") or "?")
        is_fav = sym.upper() in set(self.state.get_favorites())
        strats = " + ".join(self._sname(snap, x) for x in (sig.get("strategies") or [str(sig.get("strategy_id") or "-")]))
        target_txt = str(sig.get("target") or f"Dinamik ({sig.get('exit_policy') or 'kural'})")
        ml1 = sig.get("ml1_skor")
        ml1_txt = f"{_fmt_tr_num(float(ml1), 2)} (sıralama puanı)" if isinstance(ml1, (int, float)) else "Veri yok"
        risk_pct = float(sig.get("risk_pct", 0) or 0) * 100.0

        lines = [
            f"<b>{_esc(strats)} · {str(sig.get('direction') or '-').upper()} ({_esc(sig.get('timeframe') or '-')})</b>",
            "",
            f"Giriş　<b>{_esc(_fmt_price(sig.get('entry_price')))}</b>",
            f"Stop　 <b>{_esc(_fmt_price(sig.get('stop')))}</b>",
            f"Son　　<b>{_esc(_fmt_price(sig.get('last_price')))}</b>",
            f"Hedef　{_esc(target_txt)}",
            f"Risk　 %{_fmt_tr_num(risk_pct, 1)} · ML1 {_esc(ml1_txt)}",
            f"<blockquote>Geçerlilik: {_esc(sig.get('expiry_tsi', 'Veri yok'))}</blockquote>",
        ]
        stable_key = _signal_key(sig)
        route = f"m:sigd:{stable_key}:{market}:{page}"
        fav_lbl = "⭐ Favoriden çıkar" if is_fav else "⭐ Favoriye ekle"
        rows = [
            [(fav_lbl, f"a:fav:{sym[:16]}:{route}")],
            _nav_footer(route, back),
        ]
        return self._banner_view(snap, sym, "\n".join(lines), rows)

    # ------------------------------------------------------------------
    # 2) PORTFÖY (Sayfa Başına 3 Kayıt, Açık İşlem & Benzersiz Enstrüman Ayrı) & POZİSYON DETAYI
    # ------------------------------------------------------------------
    def _render_portfolio(self, snap: ReadOnlySnapshot, market: str, page: int) -> ScreenView:
        items = [p for p in snap.open_positions if market == "all" or p.get("market") == market]
        total_pages = max(1, (len(items) + PORTFOLIO_PAGE_SIZE - 1) // PORTFOLIO_PAGE_SIZE)
        page = max(1, min(page, total_pages))
        route = f"m:pf:{market}:{page}"
        rows: list[list[tuple[str, str]]] = [self._inline_market_filter_row("pf", market)]

        if not items:
            lines = [
                f"<b>Açık işlem yok</b> · {_esc(MARKET_LABELS[market])}",
                "0 açık işlem · 0 benzersiz enstrüman",
                "Seçili piyasada açık sanal işlem bulunmuyor.",
            ]
        else:
            open_count = len(items)
            uniq_count = _unique_instrument_count(items)
            mark_time_txt = _portfolio_mark_time_summary(items)

            # Anlık kâr/zarar özeti (doğrulanmamış toplam risk gösterilmez)
            in_profit = 0
            in_loss = 0
            total_live_r = 0.0
            has_live_r = False
            sym_counts: dict[str, int] = {}
            for p in items:
                skey_norm = str(p.get("instrument_id") or p.get("pair") or p.get("symbol") or "").strip().upper()
                if skey_norm:
                    sym_counts[skey_norm] = sym_counts.get(skey_norm, 0) + 1
                pct, lr = _position_live_metrics(p)
                if pct is not None:
                    if pct > 0:
                        in_profit += 1
                    elif pct < 0:
                        in_loss += 1
                if lr is not None:
                    total_live_r += lr
                    has_live_r = True

            summary_parts: list[str] = []
            if in_profit or in_loss:
                summary_parts.append(f"🟢 {in_profit} kârda · 🔴 {in_loss} zararda")
            if has_live_r:
                summary_parts.append(f"Anlık {_fmt_r(total_live_r)}")

            lines = [
                f"<b>{open_count} açık işlem</b> · <b>{uniq_count} benzersiz enstrüman</b> · {_esc(MARKET_LABELS[market])}",
                f"Sayfa {page}/{total_pages} · Son fiyat zamanı: <b>{_esc(mark_time_txt)}</b>",
            ]
            if summary_parts:
                lines.append(" · ".join(summary_parts))
            lines.append("Giriş → Son fiyat · Detay için dokunun")

            start = (page - 1) * PORTFOLIO_PAGE_SIZE
            chunk = items[start : start + PORTFOLIO_PAGE_SIZE]
            bist_missing_fx = False

            for p in chunk:
                sym = str(p.get("pair") or p.get("instrument_id") or "?")
                sym_norm = str(p.get("instrument_id") or p.get("pair") or p.get("symbol") or "").strip().upper()
                short = _short_sym(sym, 8)
                strat_lbl = self._sname(snap, str(p.get("strategy_id") or "-"))[:10]
                ent = _fmt_price(p.get("entry_price"))
                mrk = _fmt_price(p.get("mark"))
                pct, _ = _position_live_metrics(p)
                if pct is not None:
                    dot = "🟢" if pct >= 0 else "🔴"
                    pct_txt = f"({_fmt_tr_num(pct, 1, signed=True)}%)"
                else:
                    dot = "⚪"
                    pct_txt = ""
                sym_part = f"{short} ({strat_lbl})" if sym_counts.get(sym_norm, 0) > 1 else short
                btn_lbl = f"{dot} {sym_part} · {ent}→{mrk} {pct_txt}".strip()
                pk = _position_key(p)
                rows.append([(btn_lbl, f"m:pfd:{pk}:{market}:{page}")])

                if (p.get("market") == "bist" or p.get("quote_currency") == "TRY") and not isinstance(
                    p.get("unrealized_pnl_usd"), (int, float)
                ):
                    bist_missing_fx = True

            if bist_missing_fx:
                bist_syms = [
                    str(p.get("pair") or p.get("instrument_id") or "?")
                    for p in chunk
                    if p.get("market") == "bist" or p.get("quote_currency") == "TRY"
                ]
                lines.append(
                    f"<blockquote>{_esc(', '.join(bist_syms[:3]))}: USD karşılığı Veri yok (kur kaynağı bağlı değil)</blockquote>"
                )

            if total_pages > 1:
                pag: list[tuple[str, str]] = []
                if page > 1:
                    pag.append(("← Önceki", f"m:pf:{market}:{page - 1}"))
                pag.append((f"{page} / {total_pages}", route))
                if page < total_pages:
                    pag.append(("Sonraki →", f"m:pf:{market}:{page + 1}"))
                rows.append(pag)

        rows.append([("📜 Geçmiş", "m:hist:closed:1"), ("🧪 Stratejiler", "m:str")])
        rows.append(_nav_footer(route))
        return self._banner_view(snap, "Portföy", "\n".join(lines), rows)

    def _render_position_detail(
        self, snap: ReadOnlySnapshot, pos_key: str, market: str, page: int
    ) -> ScreenView:
        items = [p for p in snap.open_positions if market == "all" or p.get("market") == market]
        found = next((p for p in items if _position_key(p) == pos_key), None)
        if found is None and market != "all":
            found = next((p for p in snap.open_positions if _position_key(p) == pos_key), None)
        if found is None:
            v = self._render_portfolio(snap, market, page)
            notice = "<blockquote>⚠️ Bu pozisyon artık aktif değil (kapanmış veya değişmiş). Liste yenilendi.</blockquote>"
            return ScreenView(
                text=_safe_html_text(f"{notice}\n\n{v.text}"),
                reply_markup=v.reply_markup,
                toast="Bu pozisyon kapanmış veya değişmiş; liste yenilendi.",
                media_bytes=v.media_bytes,
                media_filename=v.media_filename,
                media_cache_key=v.media_cache_key,
            )

        sym = str(found.get("pair") or found.get("instrument_id") or "?")
        side = str(found.get("side") or "long").upper()
        strat = str(found.get("strategy_id") or "-")
        quote = str(found.get("quote_currency") or "").upper()
        q_sfx = f" {quote}" if quote else ""
        pct, live_r = _position_live_metrics(found)
        mark_time_txt = _position_mark_time_text(found)

        pct_str = f"  ({'🟢 ' if pct >= 0 else '🔴 '}{_fmt_tr_num(pct, 2, signed=True)}%)" if pct is not None else ""
        lines = [
            f"<b>{_esc(self._sname(snap, strat))} · {_esc(side)} · Açık işlem</b>",
            "",
            f"Giriş　<b>{_esc(_fmt_price(found.get('entry_price')))}{_esc(q_sfx)}</b>",
            f"Son　　<b>{_esc(_fmt_price(found.get('mark')))}{_esc(q_sfx)}</b>{pct_str}",
            f"Stop　 <b>{_esc(_fmt_price(found.get('stop')))}{_esc(q_sfx)}</b>",
            f"Son fiyat zamanı　<b>{_esc(mark_time_txt)}</b>",
        ]
        if live_r is not None:
            lines.append(f"Anlık R　<b>{_fmt_r(live_r)}</b>")
        entry_dt = parse_iso_utc(found.get("entry_ts") or found.get("opened_at"))
        if entry_dt is not None:
            held_txt = _fmt_holding_duration(entry_dt, snap.generated_at)
            lines.append(f"Açılış　<b>{_esc(fmt_tsi(entry_dt))}</b> ({_esc(held_txt)})")
        else:
            lines.append("Açılış　<b>Tarih kaydı yok</b>")

        if found.get("market") == "bist" or quote == "TRY":
            pnl_try = found.get("unrealized_pnl_try")
            pnl_usd = found.get("unrealized_pnl_usd")
            try_txt = f"{_fmt_tr_num(float(pnl_try), 2, signed=True)} TRY" if isinstance(pnl_try, (int, float)) else "Veri yok"
            usd_txt = (
                f"{_fmt_tr_num(float(pnl_usd), 2, signed=True)} USD"
                if isinstance(pnl_usd, (int, float))
                else "Veri yok (kur kaynağı bağlı değil)"
            )
            lines.append(f"<blockquote>Kâr/zarar　<b>{try_txt}</b>\nUSD karşılığı　<b>{usd_txt}</b></blockquote>")

        route = f"m:pfd:{pos_key}:{market}:{page}"
        rows = [_nav_footer(route, f"m:pf:{market}:{page}")]
        return self._banner_view(snap, sym, "\n".join(lines), rows)

    # ------------------------------------------------------------------
    # 3) PERFORMANS — Metin Öncelikli Özet + Seçili Dönem Grafiği Butonla
    # ------------------------------------------------------------------
    def _render_performance(self, snap: ReadOnlySnapshot, period: str) -> ScreenView:
        route = f"m:perf:{period}"
        data = snap.performance_by_period.get(period)
        scope = _period_trade_scope(snap, period)

        date_range = scope["date_range"]
        if not date_range and isinstance(data, Mapping):
            date_range = data.get("date_range") or _format_date_range_tr(
                data.get("date_start"), data.get("date_end")
            )
        date_range_txt = str(date_range) if date_range else "Veri yok"

        strategy_count = scope["strategy_count"]
        if strategy_count is None and isinstance(data, Mapping):
            raw_sc = data.get("strategy_count")
            if isinstance(raw_sc, int) and raw_sc > 0:
                strategy_count = raw_sc

        perf_trunc = bool(data.get("history_truncated")) if isinstance(data, Mapping) else False
        history_truncated = bool(snap.closed_trades_truncated or perf_trunc)
        history_limit = (
            (data.get("history_limit") if isinstance(data, Mapping) else None)
            or snap.closed_trades_limit
        )
        total_available = (
            (data.get("total_available") if isinstance(data, Mapping) else None)
            or snap.closed_trades_total
        )

        n_closed = int(data.get("n", 0) or 0) if isinstance(data, Mapping) else len(scope["r_values"])
        total_r = data.get("total_r") if isinstance(data, Mapping) else (sum(scope["r_values"]) if scope["r_values"] else None)

        lines = [
            f"<b>Dönem: {_esc(PERIOD_LABELS[period])}</b>",
            f"Veri aralığı: <b>{_esc(date_range_txt)}</b>",
        ]
        if n_closed <= 0:
            lines.append("Kapanan işlem: <b>0</b> · Net R: <b>Veri yok</b>")
            if history_truncated:
                if history_limit and total_available:
                    lines.append(
                        f"<i>Geçmiş sınırı: son {history_limit} / {total_available} kapanan işlem okunur.</i>"
                    )
                elif history_limit:
                    lines.append(f"<i>Geçmiş sınırı: son {history_limit} kapanan işlem okunur.</i>")
                else:
                    lines.append("<i>Geçmiş sınırı nedeniyle tüm kayıtlar gösterilemiyor.</i>")
            lines.append("<blockquote>Bu dönemde kapanan işlem yok. R, farklı para birimlerini tek risk biriminde toplar.</blockquote>")
        else:
            net_r_txt = _fmt_r(total_r) if isinstance(total_r, (int, float)) else "Veri yok"
            lines.append(f"Kapanan işlem: <b>{n_closed}</b> · Net R: <b>{_esc(net_r_txt)}</b>")
            avg_r = data.get("avg_r") if isinstance(data, Mapping) else (float(total_r) / n_closed if isinstance(total_r, (int, float)) else None)
            pf = data.get("profit_factor") if isinstance(data, Mapping) else None
            mdd = data.get("max_dd_r") if isinstance(data, Mapping) else None
            avg_txt = _fmt_r(avg_r) if isinstance(avg_r, (int, float)) else "Veri yok"
            pf_txt = _fmt_tr_num(float(pf), 2) if isinstance(pf, (int, float)) else "Veri yok"
            mdd_txt = f"{_fmt_tr_num(float(mdd), 2)} R" if isinstance(mdd, (int, float)) else "Veri yok"
            lines.append(f"İşlem başına: <b>{_esc(avg_txt)}</b> · Kâr faktörü: <b>{_esc(pf_txt)}</b>")
            extra_strat = f" · {strategy_count} strateji" if strategy_count else ""
            lines.append(f"En büyük düşüş: <b>{_esc(mdd_txt)}</b>{_esc(extra_strat)}")
            if history_truncated:
                if history_limit and total_available:
                    lines.append(
                        f"<i>Geçmiş sınırı: son {history_limit} / {total_available} kapanan işlem gösterilir.</i>"
                    )
                elif history_limit:
                    lines.append(f"<i>Geçmiş sınırı: son {history_limit} kapanan işlem gösterilir.</i>")
                else:
                    lines.append("<i>Geçmiş sınırı nedeniyle tüm kayıtlar gösterilemiyor.</i>")
            lines.append("<blockquote>R, sonuçları ortak risk birimiyle gösterir; parasal getiri değildir.</blockquote>")

        p_btns = [
            (f"✓ {lbl}" if k == period else lbl, f"m:perf:{k}")
            for k, lbl in (("all", "Tümü"), ("day", "Gün"), ("week", "Hafta"), ("month", "Ay"))
        ]
        rows = [
            p_btns,
            [(f"📈 Kümülatif R + DD ({PERIOD_LABELS[period]})", f"a:chart:perf:{period}")],
            [("🌐 4 Piyasa Katkı Grafiği", f"a:chart:mktcontrib:{period}")],
            [("🧪 Stratejiler", "m:str"), ("📜 Geçmiş", "m:hist:closed:1")],
            _nav_footer(route),
        ]
        return self._banner_view(snap, "Performans", "\n".join(lines), rows)

    # ------------------------------------------------------------------
    # 4) YAPAY ZEKÂ (ML1) — Sıralama Puanı, Örneklem Sayısı ve Kalibrasyon
    # ------------------------------------------------------------------
    def _render_ai(self, snap: ReadOnlySnapshot) -> ScreenView:
        ml1 = snap.ml1_summary
        if not ml1:
            lines = [
                "<b>Durum: Veri yok</b>",
                "Sıralama puanı: <b>Veri yok</b>",
                "Örneklem sayısı: <b>Veri yok</b>",
                "Kalibrasyon: <b>Veri yok</b>",
                "<blockquote>⚠️ ML1 puanı sıralama puanıdır; kazanma olasılığı değildir.</blockquote>",
            ]
        else:
            status = str(ml1.get("status") or "Veri yok").strip() or "Veri yok"
            score_dist = str(ml1.get("score_dist") or "Veri yok").strip() or "Veri yok"
            raw_samples = ml1.get("train_samples")
            train_samples = str(raw_samples).strip() if raw_samples not in (None, "") else "Veri yok"
            raw_scored_n = ml1.get("scored_closed_n")
            scored_closed_txt = str(raw_scored_n) if isinstance(raw_scored_n, int) else "Veri yok"
            calib = str(ml1.get("calibration") or "Veri yok").strip() or "Veri yok"
            lines = [
                f"<b>Durum: {_esc(status)}</b>",
                f"Sıralama puanı: <b>{_esc(score_dist)}</b>",
                f"Örneklem sayısı: <b>Eğitim {_esc(train_samples)} · Puanlı kapanış {_esc(scored_closed_txt)}</b>",
                f"Kalibrasyon: <b>{_esc(calib)}</b>",
                "<blockquote>⚠️ ML1 puanı sıralama puanıdır; kazanma olasılığı değildir.</blockquote>",
            ]
            buckets = list(ml1.get("buckets") or [])
            if buckets:
                lines.append("")
                for b in buckets:
                    parts = str(b).split(":", 1)
                    if len(parts) == 2:
                        lines.append(f"<b>{_esc(parts[0].strip())}</b> · {_esc(parts[1].strip())}")
                    else:
                        lines.append(_esc(b))

        rows = [
            _nav_footer("m:ai", "m:more"),
        ]
        return self._banner_view(snap, "ML1 · Model puanı", "\n".join(lines), rows)

    # ------------------------------------------------------------------
    # 5) PİYASALAR — Eksik Veri Önde
    # ------------------------------------------------------------------
    def _render_markets(self, snap: ReadOnlySnapshot, selected: str | None) -> ScreenView:
        if selected is None:
            missing = _extract_missing_markets(snap)
            scope_hdr = (
                f"<b>{snap.active_instruments}/{snap.target_instruments} enstrüman güncel</b>"
                if snap.target_instruments > 0
                else "<b>Kapsam doğrulanamadı</b>"
            )
            lines = [scope_hdr]
            if missing:
                lines.append(f"<blockquote>⚠️ {_esc(' · '.join(missing))}</blockquote>")
            lines.append("")
            ordered_markets = sorted(
                ("crypto", "us", "bist", "commodity"),
                key=lambda m: _market_priority_key(snap, m),
            )
            for mkt in ordered_markets:
                det = snap.market_details.get(mkt) if isinstance(snap.market_details, Mapping) else None
                conn = bool(snap.market_connected.get(mkt))
                target = int(snap.market_targets.get(mkt, 0) or 0)
                if isinstance(det, Mapping):
                    tgt = int(det.get("target_count", target) or 0)
                    fc = det.get("fresh_count")
                    lsc = det.get("last_scan_fresh_count")
                    verified = bool(det.get("freshness_verified", False))
                    st = str(det.get("status") or "")
                    is_outdated = bool(det.get("is_outdated_copy", False))
                    bar_dt = det.get("latest_closed_bar_utc")
                    att_dt = det.get("last_attempt_utc")
                    bar_txt = fmt_tsi_short(bar_dt) if isinstance(bar_dt, datetime) else "Doğrulanamadı"
                    att_txt = fmt_tsi_short(att_dt) if isinstance(att_dt, datetime) else "Veri yok"
                    if is_outdated:
                        icon = "🔴"
                        cnt = f"0/{tgt}"
                        scan_note = f" · Son tarama: {lsc}/{tgt}" if isinstance(lsc, int) else ""
                        extra = f" · ⚠️ Yeni tarama bekleniyor{scan_note}"
                    elif verified and isinstance(fc, int):
                        cnt = f"{fc}/{tgt}"
                        if st == "stale_or_delayed" or fc == 0:
                            icon = "🔴"
                        elif fc < tgt:
                            icon = "🟡"
                        else:
                            icon = "🟢"
                        extra = " · ⚠️ Gecikmiş" if st == "stale_or_delayed" else ""
                    elif st in ("legacy_unverified", "unverified"):
                        icon = "🟡"
                        cnt = f"?/{tgt}"
                        scan_note = f" (son tarama {lsc}/{tgt})" if isinstance(lsc, int) else ""
                        extra = f" · Güncellik doğrulanamadı{scan_note}"
                    elif tgt <= 0:
                        cnt = "Kapsam doğrulanamadı"
                        icon = "🟡"
                        extra = ""
                    else:
                        cnt = f"0/{tgt}"
                        icon = "🔴"
                        extra = " · Güncellik doğrulanamadı"
                    lines.append(
                        f"{icon} <b>{_esc(MARKET_LABELS[mkt])}</b>　Taze: <b>{cnt}</b>{_esc(extra)}\n"
                        f"　 Mum: {_esc(bar_txt)} · Deneme: {_esc(att_txt)}"
                    )
                else:
                    note = str(snap.market_notes.get(mkt) or "")
                    m_rat = re.search(r"(\d+/\d+)", note)
                    cnt = m_rat.group(1) if m_rat else (f"{target}/{target}" if conn else f"0/{target}")
                    icon = "🟡" if (conn and m_rat and m_rat.group(1).split("/")[0] != m_rat.group(1).split("/")[1]) else ("🟢" if conn else "🔴")
                    lines.append(
                        f"{icon} <b>{_esc(MARKET_LABELS[mkt])}</b>　Taze: <b>{cnt}</b>\n"
                        f"　 Mum: Doğrulanamadı · Deneme: {_esc(fmt_tsi_short(snap.last_scan_at))}"
                    )

            mkt_btns = [
                (f"{_market_status_icon(snap, m)} {MARKET_LABELS[m]}", f"m:mkt:{m}")
                for m in ordered_markets
            ]
            rows = [
                mkt_btns[:2],
                mkt_btns[2:4],
                [("🌐 4 Piyasa Katkı Grafiği", "a:chart:mktcontrib")],
                _nav_footer("m:mkt"),
            ]
            return self._banner_view(snap, "Piyasalar", "\n".join(lines), rows)

        det = snap.market_details.get(selected) if isinstance(snap.market_details, Mapping) else None
        conn = bool(snap.market_connected.get(selected))
        target = int(snap.market_targets.get(selected, 0) or 0)
        risk_pct = float(snap.risk_pct_by_market.get(selected, 0.01) or 0.01) * 100.0
        note = str(snap.market_notes.get(selected) or "Veri yok")
        if isinstance(det, Mapping):
            tgt = int(det.get("target_count", target) or 0)
            fc = det.get("fresh_count")
            lsc = det.get("last_scan_fresh_count")
            verified = bool(det.get("freshness_verified", False))
            st = str(det.get("status") or "")
            is_outdated = bool(det.get("is_outdated_copy", False))
            bar_dt = det.get("latest_closed_bar_utc")
            exp_dt = det.get("expected_closed_bar_utc")
            att_dt = det.get("last_attempt_utc")
            suc_dt = det.get("last_successful_data_utc")
            if is_outdated:
                status_txt = "Güncel değil (yeni tarama bekleniyor)"
            elif st == "stale_or_delayed":
                status_txt = "Gecikmiş / eksik veri"
            elif st == "legacy_unverified":
                status_txt = "Güncellik doğrulanamadı (eski durum dosyası)"
            elif st == "unverified":
                status_txt = "Güncellik doğrulanamadı (takvim veya zaman bilgisi yetersiz)"
            elif conn and verified:
                status_txt = "Güncel"
            else:
                status_txt = "Bağlı değil"
            fresh_txt = (
                f"{fc}/{tgt}"
                if (verified and isinstance(fc, int))
                else "Doğrulanamadı"
            )
            last_scan_txt = f"{lsc}/{tgt}" if isinstance(lsc, int) else "Veri yok"
            bar_txt = fmt_tsi(bar_dt) if isinstance(bar_dt, datetime) else "Doğrulanamadı"
            att_txt = fmt_tsi(att_dt) if isinstance(att_dt, datetime) else "Veri yok"
            lines = [
                f"<b>{_esc(status_txt)}</b> · Risk %{_fmt_tr_num(risk_pct, 1)}",
                "",
                f"Taze / Hedef　<b>{_esc(fresh_txt)}</b>",
                f"Son tarama sonucu　<b>{_esc(last_scan_txt)}</b>",
                f"Son kapanmış mum　<b>{_esc(bar_txt)}</b>",
            ]
            if is_outdated and isinstance(exp_dt, datetime):
                lines.append(f"Beklenen son mum　<b>{_esc(fmt_tsi(exp_dt))}</b>")
            lines.append(f"Son tarama denemesi　<b>{_esc(att_txt)}</b>")
            if isinstance(suc_dt, datetime):
                lines.append(f"Son başarılı veri　<b>{_esc(fmt_tsi(suc_dt))}</b>")
            if is_outdated:
                lines.append(
                    "<blockquote>⚠️ Durum dosyası eski bir seansa ait; takvime göre daha yeni tarama bekleniyor.</blockquote>"
                )
            elif st == "stale_or_delayed":
                lines.append("<blockquote>⚠️ Veri gecikmiş veya eksik; eski mumdan yeni sinyal üretilmez.</blockquote>")
            elif not verified:
                lines.append("<blockquote>⚠️ Güncellik doğrulanamadı (eski durum dosyası veya yetersiz takvim/zaman bilgisi).</blockquote>")
        else:
            status_txt = "Bağlı" if conn else "Bağlı değil"
            lines = [
                f"<b>{_esc(status_txt)}</b> · Hedef {target} enstrüman · Risk %{_fmt_tr_num(risk_pct, 1)}",
                "",
                f"Taze / Hedef　<b>Doğrulanamadı (Hedef {target})</b>",
                "Son kapanmış mum　<b>Doğrulanamadı</b>",
                f"Son tarama denemesi　<b>{_esc(fmt_tsi(snap.last_scan_at))}</b>",
                f"<blockquote>{_esc(note)}</blockquote>",
            ]
        rows = [_nav_footer(f"m:mkt:{selected}", "m:mkt")]
        return self._banner_view(snap, MARKET_LABELS[selected], "\n".join(lines), rows)

    # ------------------------------------------------------------------
    # 6) STRATEJİLER (ANA / GÖLGE / ARŞİV) & TEKİL STRATEJİ DETAYI
    # ------------------------------------------------------------------
    @staticmethod
    def _sname(snap: ReadOnlySnapshot, sid: str) -> str:
        s = str(sid or "").strip()
        if not s:
            return "-"
        return snap.strategy_display_names.get(s.upper(), s)

    def _strat_button_label(self, snap: ReadOnlySnapshot, sid: str) -> str:
        det = snap.strategy_details.get(sid) or {}
        cl = int(det.get("closed", 0) or 0)
        net_r = _finite_num(det.get("net_r"))
        if cl <= 0:
            return f"{sid} · Veri yok"
        r_txt = f"{_fmt_tr_num(net_r, 1, signed=True)}R" if net_r is not None else "—"
        return f"{sid} · {r_txt} (n={cl})"

    def _strat_summary_line(self, snap: ReadOnlySnapshot, sid: str) -> str:
        det = snap.strategy_details.get(sid) or {}
        cl = int(det.get("closed", 0) or 0)
        op = int(det.get("open", 0) or 0)
        net_r = _finite_num(det.get("net_r"))
        avg_r = _finite_num(det.get("avg_r"))
        dd_r = _finite_num(det.get("max_dd_r"))
        dname = self._sname(snap, sid)
        lbl = f"{dname} ({sid})" if dname != sid else sid
        if cl <= 0:
            op_sfx = f" · {op} açık" if op > 0 else ""
            return f"• <b>{_esc(lbl)}</b> · Veri yok (n=0{op_sfx})"
        net_txt = _fmt_r(net_r) if net_r is not None else "—"
        avg_txt = _fmt_r(avg_r) if avg_r is not None else "—"
        dd_txt = f"{_fmt_tr_num(dd_r, 2)} R" if dd_r is not None else "—"
        warn = " ⚠️" if cl < 30 else ""
        return (
            f"• <b>{_esc(lbl)}</b> · Net <b>{_esc(net_txt)}</b> · "
            f"n={cl}{warn} · Ort. R {_esc(avg_txt)} · Max DD {_esc(dd_txt)}"
        )

    @staticmethod
    def _pair_buttons(items: list[tuple[str, str]]) -> list[list[tuple[str, str]]]:
        return [items[i : i + 2] for i in range(0, len(items), 2)]

    def _render_strategies(self, snap: ReadOnlySnapshot, sub: str, page: int) -> ScreenView:
        if sub == "overview":
            if not snap.shadow_strategies and not snap.hidden_strategies:
                return self._render_strategies(snap, "main", page)
            total_s = len(snap.main_strategies) + len(snap.shadow_strategies) + len(snap.hidden_strategies)
            notif_summary = (
                "Otomatik strateji bildirimleri açık."
                if snap.strategy_notifications_enabled
                else "Strateji bildirimleri şu anda gönderilmiyor; paper stratejiler panodan takip edilir."
            )
            lines = [
                f"<b>{total_s} strateji</b> · Salt okunur",
                notif_summary,
            ]
            if snap.main_strategies:
                lines.append(
                    f"<blockquote>Ana liste: {_esc(', '.join(self._sname(snap, s) for s in snap.main_strategies))}</blockquote>"
                )
            else:
                lines.append("<blockquote>Ana strateji listesi: Veri yok</blockquote>")
            tier_row = [(f"Ana · {len(snap.main_strategies)}", "m:str:main:1")]
            if snap.shadow_strategies:
                tier_row.append((f"Gölge · {len(snap.shadow_strategies)}", "m:shw:1"))
            rows = [tier_row]
            if snap.hidden_strategies:
                rows.append([(f"Arşiv · {len(snap.hidden_strategies)}", "m:str:hidden:1")])
            rows.append([("📊 Eleme Panosu (Karşılaştırma)", "a:chart:rank")])
            rows.append(_nav_footer("m:str", "m:more"))
            return self._banner_view(snap, "Stratejiler", "\n".join(lines), rows)

        if sub == "main":
            sids = snap.main_strategies
            total_pages = max(1, (len(sids) + STRATEGY_LIST_PAGE_SIZE - 1) // STRATEGY_LIST_PAGE_SIZE)
            page = max(1, min(page, total_pages))
            start = (page - 1) * STRATEGY_LIST_PAGE_SIZE
            chunk = sids[start : start + STRATEGY_LIST_PAGE_SIZE]
            route = f"m:str:main:{page}"
            lines = [
                f"<b>{len(sids)} {'Paper Stratejisi' if not snap.shadow_strategies and not snap.hidden_strategies else 'Ana Strateji'}</b> · Sayfa {page}/{total_pages}",
            ]
            if chunk:
                for sid in chunk:
                    lines.append(self._strat_summary_line(snap, sid))
                lines.append("")
                lines.append("<i>Detay için stratejiye dokunun. (⚠️ n &lt; 30 erken örneklem)</i>")
            else:
                lines.append("Kayıt bulunamadı (Veri yok).")
            strat_btns = [(self._strat_button_label(snap, sid), f"m:strd:main:{sid}:1:{page}") for sid in chunk]
            rows = self._pair_buttons(strat_btns)
            if total_pages > 1:
                pag: list[tuple[str, str]] = []
                if page > 1:
                    pag.append(("← Önceki", f"m:str:main:{page - 1}"))
                pag.append((f"{page} / {total_pages}", route))
                if page < total_pages:
                    pag.append(("Sonraki →", f"m:str:main:{page + 1}"))
                rows.append(pag)
            rows.append([("📊 Eleme Panosu (Karşılaştırma)", "a:chart:rank")])
            back_r = "m:more" if (not snap.shadow_strategies and not snap.hidden_strategies) else "m:str"
            rows.append(_nav_footer(route, back_r))
            title = "Paper stratejiler" if not snap.shadow_strategies and not snap.hidden_strategies else "Ana stratejiler"
            return self._banner_view(snap, title, "\n".join(lines), rows)

        # sub == "hidden" (Gizli Arşiv — 8'erli sayfalı)
        sids = snap.hidden_strategies
        total_pages = max(1, (len(sids) + STRATEGY_LIST_PAGE_SIZE - 1) // STRATEGY_LIST_PAGE_SIZE)
        page = max(1, min(page, total_pages))
        start = (page - 1) * STRATEGY_LIST_PAGE_SIZE
        chunk = sids[start : start + STRATEGY_LIST_PAGE_SIZE]
        route = f"m:str:hidden:{page}"
        lines = [
            f"<b>Gizli Arşiv ({len(sids)} strateji)</b> · Sayfa {page}/{total_pages}",
            "<blockquote>Bildirim üretmez, ana ekranda görünmez; otomatik terfi yoktur.</blockquote>",
        ]
        if chunk:
            for sid in chunk:
                lines.append(self._strat_summary_line(snap, sid))
        else:
            lines.append("Kayıt bulunamadı (Veri yok).")
        strat_btns = [(self._strat_button_label(snap, sid), f"m:strd:hidden:{sid}:1:{page}") for sid in chunk]
        rows = self._pair_buttons(strat_btns)
        if total_pages > 1:
            pag_h: list[tuple[str, str]] = []
            if page > 1:
                pag_h.append(("← Önceki", f"m:str:hidden:{page - 1}"))
            pag_h.append((f"{page} / {total_pages}", route))
            if page < total_pages:
                pag_h.append(("Sonraki →", f"m:str:hidden:{page + 1}"))
            rows.append(pag_h)
        rows.append(_nav_footer(route, "m:str"))
        return self._banner_view(snap, "Arşiv", "\n".join(lines), rows)

    def _render_shadow(self, snap: ReadOnlySnapshot, page: int = 1) -> ScreenView:
        sids = snap.shadow_strategies
        total_pages = max(1, (len(sids) + STRATEGY_LIST_PAGE_SIZE - 1) // STRATEGY_LIST_PAGE_SIZE)
        page = max(1, min(page, total_pages))
        start = (page - 1) * STRATEGY_LIST_PAGE_SIZE
        chunk = sids[start : start + STRATEGY_LIST_PAGE_SIZE]
        route = f"m:shw:{page}"

        summary_line = str((snap.shadow_summary or {}).get("summary_line") or "Veri yok")
        lines = [
            f"<b>{_esc(summary_line)}</b> · Sayfa {page}/{total_pages}",
            "<blockquote>Ana özete ve otomatik bildirimlere katılmaz. Otomatik terfi yoktur.</blockquote>",
        ]
        if chunk:
            for sid in chunk:
                lines.append(self._strat_summary_line(snap, sid))
        else:
            lines.append("Gölge strateji kaydı bulunamadı (Veri yok).")
        strat_btns = [(self._strat_button_label(snap, sid), f"m:strd:shadow:{sid}:1:{page}") for sid in chunk]
        rows = self._pair_buttons(strat_btns)
        if total_pages > 1:
            pag: list[tuple[str, str]] = []
            if page > 1:
                pag.append(("← Önceki", f"m:shw:{page - 1}"))
            pag.append((f"{page} / {total_pages}", route))
            if page < total_pages:
                pag.append(("Sonraki →", f"m:shw:{page + 1}"))
            rows.append(pag)
        rows.append(_nav_footer(route, "m:more"))
        return self._banner_view(snap, "Gölge takip", "\n".join(lines), rows)

    def _render_strategy_detail(
        self, snap: ReadOnlySnapshot, tier: str, sid: str, page: int, list_page: int = 1
    ) -> ScreenView:
        tier_label, _ = TIER_TITLES[tier]
        if tier == "main":
            back_route = f"m:str:main:{list_page}"
        elif tier == "shadow":
            back_route = f"m:shw:{list_page}"
        else:
            back_route = f"m:str:hidden:{list_page}"

        det = snap.strategy_details.get(sid) or {}
        avg_r = det.get("avg_r")
        net_r = det.get("net_r")

        open_list = list(det.get("open_trades") or [])
        closed_list = list(det.get("closed_trades") or [])
        combined: list[tuple[str, dict[str, Any]]] = (
            [("open", t) for t in open_list] + [("closed", t) for t in closed_list]
        )

        total_pages = max(1, (len(combined) + STRATEGY_DETAIL_PAGE_SIZE - 1) // STRATEGY_DETAIL_PAGE_SIZE)
        page = max(1, min(page, total_pages))
        route = f"m:strd:{tier}:{sid}:{page}:{list_page}"

        dname = self._sname(snap, sid)
        title_s = f"{dname} ({sid})" if dname != sid else sid
        cl_cnt = int(det.get("closed", 0) or 0)
        dd_r = _finite_num(det.get("max_dd_r"))
        net_r_num = _finite_num(net_r)
        avg_r_num = _finite_num(avg_r)
        net_r_txt = _fmt_r(net_r_num) if (cl_cnt > 0 and net_r_num is not None) else "Veri yok"
        avg_r_txt = _fmt_r(avg_r_num) if (cl_cnt > 0 and avg_r_num is not None) else "Veri yok"
        dd_r_txt = f"{_fmt_tr_num(dd_r, 2)} R" if (cl_cnt > 0 and dd_r is not None) else "Veri yok"
        lines = [
            f"<b>{_esc(title_s)}</b> · {_esc(tier_label)} · n={cl_cnt}",
            f"Net R: <b>{_esc(net_r_txt)}</b> · Ort. R: <b>{_esc(avg_r_txt)}</b> · Max DD: <b>{_esc(dd_r_txt)}</b>",
        ]
        if not combined:
            lines.append("Bu strateji için henüz açık veya kapanmış sanal işlem kaydı yok.")
        else:
            lines.append(f"İşlemler (Sayfa {page}/{total_pages}):")
            start = (page - 1) * STRATEGY_DETAIL_PAGE_SIZE
            for idx, (kind, tr) in enumerate(combined[start : start + STRATEGY_DETAIL_PAGE_SIZE], start=start + 1):
                sym = str(tr.get("symbol") or tr.get("pair") or tr.get("instrument_id") or "?")
                tf = str(tr.get("timeframe") or "-")
                if kind == "open":
                    ur = tr.get("unrealized_r")
                    lines.append(
                        f"{idx}) 🟡 AÇIK <b>{_esc(sym)}</b> ({_esc(tf)}) · {_fmt_r(ur)}"
                    )
                else:
                    rv = tr.get("net_r") if tr.get("net_r") is not None else tr.get("r_multiple")
                    icon, r_disp = _format_closed_r_display(rv, win_icon="✅")
                    rsn = _short_reason_tr(tr.get("exit_reason"))
                    lines.append(
                        f"{idx}) {icon} KAP. <b>{_esc(sym)}</b> ({_esc(tf)}) · {_esc(r_disp)} · {_esc(rsn)}"
                    )

        if tier != "main":
            lines.append("<blockquote>Sessiz sanal takiptedir; otomatik bildirim üretmez.</blockquote>")

        rows: list[list[tuple[str, str]]] = []
        if total_pages > 1:
            pag: list[tuple[str, str]] = []
            if page > 1:
                pag.append(("← Önceki", f"m:strd:{tier}:{sid}:{page - 1}:{list_page}"))
            pag.append((f"{page} / {total_pages}", route))
            if page < total_pages:
                pag.append(("Sonraki →", f"m:strd:{tier}:{sid}:{page + 1}:{list_page}"))
            rows.append(pag)
        rows.append([("📊 Strateji Kartı", f"a:chart:str:{tier}:{sid}:{page}:{list_page}")])
        rows.append(_nav_footer(route, back_route))
        return self._banner_view(snap, title_s, "\n".join(lines), rows)

    # ------------------------------------------------------------------
    # 8) GEÇMİŞ (KAPANAN / ATLANAN — Sayfa Başına 3 Kayıt)
    # ------------------------------------------------------------------
    def _render_history(self, snap: ReadOnlySnapshot, tab: str, page: int) -> ScreenView:
        items = snap.closed_trades if tab == "closed" else snap.skipped_decisions
        tab_lbl = "Kapanan işlemler" if tab == "closed" else "Atlanan sinyaller"
        total_pages = max(1, (len(items) + HISTORY_PAGE_SIZE - 1) // HISTORY_PAGE_SIZE)
        page = max(1, min(page, total_pages))
        route = f"m:hist:{tab}:{page}"

        lines = [f"<b>{_esc(tab_lbl)} · Sayfa {page}/{total_pages}</b>", ""]
        if not items:
            lines.append("Kayıt bulunamadı (Veri yok).")
        else:
            start = (page - 1) * HISTORY_PAGE_SIZE
            for row in items[start : start + HISTORY_PAGE_SIZE]:
                sym = _short_sym(row.get("pair") or row.get("instrument_id"), 9)
                strat = str(row.get("strategy_id") or row.get("setup") or "-")
                if tab == "closed":
                    rv = row.get("r_multiple")
                    icon, r_disp = _format_closed_r_display(rv, win_icon="🟢")
                    rsn = _short_reason_tr(row.get("exit_reason"))
                    lines.append(f"{icon} <b>{_esc(sym)}</b> ({_esc(strat)})　{_esc(r_disp)} · {_esc(rsn)}")
                    e_dt = parse_iso_utc(row.get("entry_ts"))
                    x_dt = parse_iso_utc(row.get("exit_ts"))
                    if e_dt is not None and x_dt is not None:
                        d_str = f"{e_dt.astimezone(TR):%d.%m.%Y} → {x_dt.astimezone(TR):%d.%m.%Y} ({_fmt_holding_duration(e_dt, x_dt)})"
                        lines.append(f"<i>　{_esc(d_str)}</i>")
                    elif x_dt is not None:
                        lines.append(f"<i>　Kapanış {x_dt.astimezone(TR):%d.%m.%Y %H:%M} TSİ</i>")
                else:
                    rsn = _short_reason_tr(row.get("skip_reason") or row.get("veto_reason"))
                    ts_dt = parse_iso_utc(row.get("ts"))
                    ts_sfx = f" · {ts_dt.astimezone(TR):%d.%m %H:%M}" if ts_dt is not None else ""
                    lines.append(f"• <b>{_esc(sym)}</b> ({_esc(strat)})　{_esc(rsn)}{_esc(ts_sfx)}")

        if tab == "closed" and snap.closed_trades_truncated:
            lines.append("")
            if snap.closed_trades_limit and snap.closed_trades_total:
                lines.append(
                    f"<i>Geçmiş sınırı: son {snap.closed_trades_limit} / {snap.closed_trades_total} kapanan işlem gösterilir.</i>"
                )
            elif snap.closed_trades_limit:
                lines.append(f"<i>Geçmiş sınırı: son {snap.closed_trades_limit} kapanan işlem gösterilir.</i>")
            else:
                lines.append("<i>Geçmiş sınırı nedeniyle tüm kayıtlar gösterilemiyor.</i>")

        cl_lbl = f"{'✓ ' if tab == 'closed' else ''}Kapanan · {len(snap.closed_trades)}"
        sk_lbl = f"{'✓ ' if tab == 'skipped' else ''}Atlanan · {len(snap.skipped_decisions)}"
        rows: list[list[tuple[str, str]]] = [[(cl_lbl, "m:hist:closed:1"), (sk_lbl, "m:hist:skipped:1")]]
        if total_pages > 1:
            pag: list[tuple[str, str]] = []
            if page > 1:
                pag.append(("← Önceki", f"m:hist:{tab}:{page - 1}"))
            pag.append((f"{page} / {total_pages}", route))
            if page < total_pages:
                pag.append(("Sonraki →", f"m:hist:{tab}:{page + 1}"))
            rows.append(pag)
        rows.append(_nav_footer(route, "m:more"))
        return self._banner_view(snap, "Geçmiş", "\n".join(lines), rows)

    # ------------------------------------------------------------------
    # 9) BİLDİRİMLER — Mevcut Tercihler Açık / Kapalı + Tek Dokunuşla Değiştir
    # ------------------------------------------------------------------
    def _render_notifications(self, snap: ReadOnlySnapshot) -> ScreenView:
        prefs = self.state.get_prefs()
        lines = [
            "<b>Mevcut bildirim tercihleri</b>",
            "",
        ]
        rows: list[list[tuple[str, str]]] = []
        pair: list[tuple[str, str]] = []
        for key, _, btn_label in PREF_SPECS:
            if key in STRATEGY_PREF_KEYS and not snap.strategy_notifications_enabled:
                lines.append(f"○ {_esc(btn_label)}: <b>Kapalı (gönderim kapalı)</b>")
                continue
            is_on = bool(prefs.get(key, True))
            state_txt = "Açık" if is_on else "Kapalı"
            mark = "✓ " if is_on else "○ "
            lines.append(f"{mark}{_esc(btn_label)}: <b>{state_txt}</b>")
            pair.append((f"{mark}{btn_label}", f"a:nt:{key}"))
            if len(pair) == 2:
                rows.append(pair)
                pair = []
        if pair:
            rows.append(pair)
        if snap.strategy_notifications_enabled:
            scope_note = "Otomatik strateji bildirimleri açık; geçmiş kayıtlar tekrar gönderilmez."
        else:
            count = len(snap.main_strategies)
            scope_note = (f"Strateji bildirimleri gönderilmiyor. {count} paper stratejiyi panodan takip edebilirsin."
                          if count else "Strateji bildirimleri gönderilmiyor; yapılandırılmış paper strateji listesi yok.")
        lines.append("")
        lines.append(f"<i>{_esc(scope_note)}</i>")
        rows.append(_nav_footer("m:notif", "m:more"))
        return self._banner_view(snap, "Bildirimler", "\n".join(lines), rows)

    # ------------------------------------------------------------------
    # 10) SİSTEM — Son Başarılı Tarama ve Geciken Veri Ayrı
    # ------------------------------------------------------------------
    def _render_system(self, snap: ReadOnlySnapshot) -> ScreenView:
        lock_txt = "Otomatik emir kapalı" if snap.live_execution_disabled else "Kilit kontrol edilmeli"
        mode_lbl = "Sanal işlem" if snap.mode == "paper" else (snap.mode.upper() if snap.mode else "Veri yok")

        # Son başarılı veri/tarama zamanı ile son deneme zamanını ayır
        success_dts: list[datetime] = []
        attempt_dts: list[datetime] = []
        if isinstance(snap.market_details, Mapping):
            for det in snap.market_details.values():
                if not isinstance(det, Mapping):
                    continue
                sd = det.get("last_successful_data_utc")
                ad = det.get("last_attempt_utc")
                if isinstance(sd, datetime):
                    success_dts.append(sd)
                if isinstance(ad, datetime):
                    attempt_dts.append(ad)

        last_success_dt = max(success_dts) if success_dts else (snap.last_scan_at if not snap.market_details else None)
        last_attempt_dt = max(attempt_dts) if attempt_dts else snap.last_scan_at

        if last_success_dt is not None:
            suc_age = fmt_age_tr(snap.generated_at, last_success_dt)
            suc_txt = f"{fmt_tsi(last_success_dt)} ({suc_age} önce)"
        else:
            suc_txt = "Veri yok"

        att_txt = fmt_tsi(last_attempt_dt) if last_attempt_dt is not None else "Veri yok"

        has_market_source = bool(snap.market_details or any(snap.market_connected.values()))
        missing = _extract_missing_markets(snap) if has_market_source else []
        if not has_market_source:
            delayed_txt = "Veri yok"
        elif missing:
            delayed_txt = " · ".join(missing)
        elif snap.target_instruments > 0 and snap.active_instruments >= snap.target_instruments:
            delayed_txt = "Yok (tüm piyasalar güncel)"
        else:
            delayed_txt = "Yok"

        scope_txt = (
            f"{snap.active_instruments}/{snap.target_instruments}"
            if snap.target_instruments > 0
            else "Kapsam doğrulanamadı"
        )
        ver_txt = str(snap.version_label or "").strip() or "Veri yok"
        sched_txt = str(snap.next_scan_note or "").strip() or "Planlı tarama doğrulanamadı"

        lines = [
            f"<b>{_esc(mode_lbl)} · {_esc(lock_txt)}</b>",
            f"Son başarılı veri: <b>{_esc(suc_txt)}</b>",
            f"Son tarama denemesi: <b>{_esc(att_txt)}</b>",
            f"Geciken veri: <b>{_esc(delayed_txt)}</b>",
            f"Kapsam: <b>{_esc(scope_txt)}</b> · Sürüm: <b>{_esc(ver_txt)}</b>",
            f"Planlı tarama: {_esc(sched_txt)}",
        ]
        if snap.system_warnings:
            w_txt = "\n".join(f"• {_esc(w)}" for w in snap.system_warnings[:3])
            lines.append(f"<blockquote>⚠️ {w_txt}</blockquote>")
        else:
            lines.append("<blockquote>Yenile, son kaydı okur. Tarama veya işlem başlatmaz.</blockquote>")

        rows = [
            [("🌐 Piyasalar", "m:mkt")],
            _nav_footer("m:sys", "m:more"),
        ]
        return self._banner_view(snap, "Sistem", "\n".join(lines), rows)
