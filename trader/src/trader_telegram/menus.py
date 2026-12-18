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
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .charts import (
    render_header_banner_png,
    render_home_card_png,
    render_performance_card_png,
    render_strategy_card_png,
)
from .config import ControlCenterConfig
from .state import BotStateStore

UTC = timezone.utc
TR = timezone(timedelta(hours=3))

PORTFOLIO_PAGE_SIZE = 5
HISTORY_PAGE_SIZE = 5
STRATEGY_LIST_PAGE_SIZE = 5
STRATEGY_DETAIL_PAGE_SIZE = 5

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

PREF_SPECS: tuple[tuple[str, str, str], ...] = (
    ("signals", "Yeni sinyal (10 Ana)", "Yeni sinyal"),
    ("stop_target", "Paper stop / hedef", "Stop / hedef"),
    ("closes", "Paper kapanış", "Sanal kapanış"),
    ("daily_summary", "Günlük özet", "Günlük özet"),
    ("weekly_summary", "Haftalık özet", "Haftalık özet"),
    ("system_alerts", "Veri kesintisi / sistem", "Sistem uyarısı"),
)

PREF_LABELS: tuple[tuple[str, str], ...] = tuple((k, lbl) for k, lbl, _ in PREF_SPECS)

# Özet ekranı: tam 3 satır x 2 sütun = 6 tuş (SG-ML-Telegram tasarımı)
MAIN_MENU_ROUTES: tuple[tuple[tuple[str, str], tuple[str, str]], ...] = (
    (("🎯 Sinyaller", "m:sig:all:1"), ("💼 Portföy", "m:pf:all:1")),
    (("📊 Performans", "m:perf:all"), ("🌐 Piyasalar", "m:mkt")),
    (("↻ Yenile", "a:ref:m:home"), ("••• Diğer", "m:more")),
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


def _safe_caption(text: str, limit: int = 1000) -> str:
    """Telegram fotoğraf açıklaması (1024) sınırı içinde güvenli HTML metin."""
    cleaned = _CTRL_RE.sub(" ", text).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3] + "..."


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


def _position_live_metrics(pos: Mapping[str, Any]) -> tuple[float | None, float | None]:
    """Sunum amaçlı anlık % değişim ve anlık R hesabı (kaynak kaydı değiştirmez)."""
    entry = pos.get("entry_price")
    mark = pos.get("mark")
    stop = pos.get("stop")
    side = str(pos.get("side") or "long").lower()
    if not (isinstance(entry, (int, float)) and isinstance(mark, (int, float)) and entry > 0):
        return None, None
    diff = (float(entry) - float(mark)) if side == "short" else (float(mark) - float(entry))
    pct = (diff / float(entry)) * 100.0
    live_r: float | None = None
    if isinstance(stop, (int, float)):
        risk = abs(float(entry) - float(stop))
        if risk > 1e-12:
            live_r = diff / risk
    return pct, live_r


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
    next_scan_note: str = "Planlı tarama henüz etkinleştirilmedi"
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
    signals: tuple[dict[str, Any], ...] = ()
    expired_signals_count: int = 0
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

    main_s = ("C09", "C10", "C14", "C12", "C04", "C05", "C08", "C17", "C24", "C15")
    shadow_s = (
        "S03A", "S05A", "C09", "C06", "C15", "C19",
        "C03", "C17", "C05", "C18", "C23", "C24",
    )
    hidden_s = (
        "S01A", "S01B", "S02A", "S02B", "S03B", "S04A",
        "C01", "C02", "C04", "C07", "C11", "C12", "C13", "C21", "C22",
    )
    risk_map = {"crypto": 0.005, "us": 0.01, "bist": 0.01, "commodity": 0.01}
    live_disabled = True

    strat_doc = _read_json_safe(cfg.strategies_path)
    if strat_doc:
        tiers = strat_doc.get("tiers") or {}
        if isinstance(tiers, Mapping):
            m_list = (tiers.get("main") or {}).get("strategies")
            s_list = (tiers.get("shadow") or {}).get("strategies")
            h_list = (tiers.get("hidden_archive") or {}).get("strategies")
            if isinstance(m_list, list) and m_list:
                main_s = tuple(str(x) for x in m_list)
            if isinstance(s_list, list):
                shadow_s = tuple(str(x) for x in s_list)
            if isinstance(h_list, list):
                hidden_s = tuple(str(x) for x in h_list)
        rules = strat_doc.get("rules") or {}
        if isinstance(rules, Mapping) and isinstance(rules.get("risk_pct_by_market"), Mapping):
            risk_map = {str(k): float(v) for k, v in rules["risk_pct_by_market"].items()}
        live_disabled = bool(strat_doc.get("live_execution_disabled", True))

    target_total = 98
    mkt_targets = {"crypto": 29, "us": 30, "bist": 30, "commodity": 9}
    uni_doc = _read_json_safe(cfg.universe_path)
    if uni_doc and isinstance(uni_doc.get("instruments"), list):
        insts = [x for x in uni_doc["instruments"] if isinstance(x, Mapping) and x.get("active", True)]
        target_total = len(insts)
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

    status_doc = _read_json_safe(cfg.data_dir / "status.json")
    last_scan_at = parse_iso_utc((status_doc or {}).get("loop_at"))
    mode = str((status_doc or {}).get("mode") or "paper")
    open_pos: list[dict[str, Any]] = []
    if status_doc and isinstance(status_doc.get("open_positions"), list):
        for p in status_doc["open_positions"]:
            if isinstance(p, Mapping):
                open_pos.append(dict(p))

    warnings: list[str] = []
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
        if route == "m:str:main":
            return self._render_strategies(snap, "main", 1)
        if route.startswith("m:str:shadow"):
            parts = route.split(":")
            page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
            return self._render_shadow(snap, max(1, page))
        if route.startswith("m:str:hidden"):
            parts = route.split(":")
            page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
            return self._render_strategies(snap, "hidden", max(1, page))
        if route.startswith("m:strd:"):
            parts = route.split(":")
            if len(parts) >= 4 and parts[2] in TIER_TITLES:
                tier = parts[2]
                sid = parts[3].strip().upper()
                page = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else 1
                return self._render_strategy_detail(snap, tier, sid, max(1, page))
            return self._unknown_route()
        if route == "m:shw" or route.startswith("m:shw:"):
            parts = route.split(":")
            page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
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
        png = render_header_banner_png(title, mode_badge=badge)
        return ScreenView(
            text=_safe_caption(text),
            reply_markup=_kb(rows),
            toast=toast,
            media_bytes=png,
            media_filename="banner.png",
            media_cache_key=f"banner:{title}:{badge}",
        )

    def _unknown_route(self) -> ScreenView:
        return ScreenView(
            text=_safe_caption("⚠️ <b>Geçersiz veya süresi dolmuş menü isteği.</b>\nÖzet ekranını kullanın."),
            reply_markup=self._home_kb(),
            toast="Geçersiz buton.",
            media_bytes=render_header_banner_png("SG-ML-Otonom"),
            media_filename="banner.png",
            media_cache_key="banner:SG-ML-Otonom:SANAL İŞLEM",
        )

    def _home_kb(self) -> dict[str, Any]:
        return _kb([[left, right] for left, right in MAIN_MENU_ROUTES])

    # ------------------------------------------------------------------
    # 0) ÖZET (ANA MENÜ) — 960x410 Dinamik Kart + 6 Buton
    # ------------------------------------------------------------------
    def _render_home(self, snap: ReadOnlySnapshot) -> ScreenView:
        lock_txt = "Otomatik Emir Kapalı" if snap.live_execution_disabled else "Kilit Kontrol Edilmeli"
        perf_all = snap.performance_by_period.get("all") or {}
        n_closed = len(snap.closed_trades)
        net_r = perf_all.get("total_r") if n_closed > 0 else None

        png = render_home_card_png(
            signals_count=len(snap.signals),
            open_count=len(snap.open_positions),
            closed_count=n_closed,
            net_r=float(net_r) if isinstance(net_r, (int, float)) else None,
            mode_badge=_mode_badge(snap),
        )

        scan_ts = fmt_tsi(snap.last_scan_at)
        age = fmt_age_tr(snap.generated_at, snap.last_scan_at)
        missing = _extract_missing_markets(snap)
        scope_line = f"<b>{snap.active_instruments}/{snap.target_instruments} güncel</b>"
        if missing:
            scope_line += f" · {_esc(', '.join(missing[:2]))}"

        lines = [
            f"<b>{_esc(lock_txt)}</b>",
            f"Son tarama {_esc(scan_ts)} · {_esc(age)} önce",
            f"<blockquote>{scope_line}</blockquote>",
        ]
        return ScreenView(
            text=_safe_caption("\n".join(lines)),
            reply_markup=self._home_kb(),
            media_bytes=png,
            media_filename="ozet_karti.png",
            media_cache_key=None,
        )

    # ------------------------------------------------------------------
    # 11) ••• DİĞER (İkinci Düzey Menü)
    # ------------------------------------------------------------------
    def _render_more(self, snap: ReadOnlySnapshot) -> ScreenView:
        rows = [
            [("🧪 Stratejiler", "m:str"), ("🧠 ML1", "m:ai")],
            [("📜 Geçmiş", "m:hist:closed:1"), ("🔔 Bildirimler", "m:notif")],
            [("⚙️ Sistem", "m:sys")],
            _nav_footer("m:more"),
        ]
        return self._banner_view(snap, "Diğer", "Analiz ve ayarlar", rows)

    # ------------------------------------------------------------------
    # 12) PİYASA FİLTRESİ SEÇİMİ
    # ------------------------------------------------------------------
    def _render_market_picker(
        self, snap: ReadOnlySnapshot, src: str, cur_mkt: str, cur_page: int
    ) -> ScreenView:
        def _lbl(key: str) -> str:
            return f"✓ {MARKET_LABELS[key]}" if key == cur_mkt else MARKET_LABELS[key]

        rows = [
            [(_lbl("all"), f"m:{src}:all:1")],
            [(_lbl("crypto"), f"m:{src}:crypto:1"), (_lbl("us"), f"m:{src}:us:1")],
            [(_lbl("bist"), f"m:{src}:bist:1"), (_lbl("commodity"), f"m:{src}:commodity:1")],
            _nav_footer(f"m:mktpick:{src}:{cur_mkt}:{cur_page}", f"m:{src}:{cur_mkt}:{cur_page}"),
        ]
        return self._banner_view(snap, "Piyasa filtresi", "Görüntülemek istediğiniz piyasayı seçin.", rows)

    # ------------------------------------------------------------------
    # 1) SİNYALLER & SİNYAL DETAYI
    # ------------------------------------------------------------------
    def _render_signals(self, snap: ReadOnlySnapshot, market: str, page: int) -> ScreenView:
        items = [s for s in snap.signals if market == "all" or s.get("market") == market]
        favs = set(self.state.get_favorites())
        route = f"m:sig:{market}:{page}"
        rows: list[list[tuple[str, str]]] = []

        if not items:
            lines = [
                "<b>Yeni sinyal yok</b>",
                f"{len(snap.main_strategies)} ana strateji · Son tarama {_esc(fmt_tsi_short(snap.last_scan_at))}",
            ]
            if snap.expired_signals_count > 0:
                lines.append(f"<blockquote>{snap.expired_signals_count} eski kayıt aktif listeye dahil değil.</blockquote>")
        else:
            per_page = 5
            total_pages = max(1, (len(items) + per_page - 1) // per_page)
            page = min(page, total_pages)
            start = (page - 1) * per_page
            chunk = items[start : start + per_page]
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
            if total_pages > 1:
                pag: list[tuple[str, str]] = []
                if page > 1:
                    pag.append(("← Önceki", f"m:sig:{market}:{page - 1}"))
                pag.append((f"{page} / {total_pages}", route))
                if page < total_pages:
                    pag.append(("Sonraki →", f"m:sig:{market}:{page + 1}"))
                rows.append(pag)

        rows.append([
            (f"Piyasa · {MARKET_LABELS[market]}", f"m:mktpick:sig:{market}:{page}"),
            ("Stratejiler", "m:str"),
        ])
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
                text=_safe_caption(f"{notice}\n\n{v.text}"),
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
    # 2) PORTFÖY (CANLI K/Z BUTONLARI) & POZİSYON DETAYI
    # ------------------------------------------------------------------
    def _render_portfolio(self, snap: ReadOnlySnapshot, market: str, page: int) -> ScreenView:
        items = [p for p in snap.open_positions if market == "all" or p.get("market") == market]
        total_pages = max(1, (len(items) + PORTFOLIO_PAGE_SIZE - 1) // PORTFOLIO_PAGE_SIZE)
        page = min(page, total_pages)
        route = f"m:pf:{market}:{page}"
        rows: list[list[tuple[str, str]]] = []

        if not items:
            lines = [
                f"<b>Açık pozisyon yok</b> · {_esc(MARKET_LABELS[market])}",
                "Seçili piyasada açık sanal işlem bulunmuyor.",
            ]
        else:
            # Anlık kâr/zarar özeti (sadece mevcut fiyatlardan hesaplanır)
            in_profit = 0
            in_loss = 0
            total_live_r = 0.0
            has_live_r = False
            for p in items:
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
                f"<b>{len(items)} açık pozisyon</b> · {_esc(MARKET_LABELS[market])} · Sayfa {page}/{total_pages}",
            ]
            if summary_parts:
                lines.append(" · ".join(summary_parts))
            lines.append("Giriş → Son fiyat · Detay için dokunun")

            start = (page - 1) * PORTFOLIO_PAGE_SIZE
            chunk = items[start : start + PORTFOLIO_PAGE_SIZE]
            bist_missing_fx = False

            for p in chunk:
                sym = str(p.get("pair") or p.get("instrument_id") or "?")
                short = _short_sym(sym, 8)
                ent = _fmt_price(p.get("entry_price"))
                mrk = _fmt_price(p.get("mark"))
                pct, _ = _position_live_metrics(p)
                if pct is not None:
                    dot = "🟢" if pct >= 0 else "🔴"
                    pct_txt = f"({_fmt_tr_num(pct, 1, signed=True)}%)"
                else:
                    dot = "⚪"
                    pct_txt = ""
                btn_lbl = f"{dot} {short} · {ent}→{mrk} {pct_txt}".strip()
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

        rows.append([
            (f"Piyasa · {MARKET_LABELS[market]}", f"m:mktpick:pf:{market}:{page}"),
            ("Geçmiş", "m:hist:closed:1"),
        ])
        rows.append(_nav_footer(route))
        return self._banner_view(snap, "Portföy", "\n".join(lines), rows)

    def _render_position_detail(
        self, snap: ReadOnlySnapshot, pos_key: str, market: str, page: int
    ) -> ScreenView:
        items = [p for p in snap.open_positions if market == "all" or p.get("market") == market]
        found = next((p for p in items if _position_key(p) == pos_key), None)
        if found is None:
            v = self._render_portfolio(snap, market, page)
            return ScreenView(
                text=v.text,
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

        pct_str = f"  ({'🟢 ' if pct >= 0 else '🔴 '}{_fmt_tr_num(pct, 2, signed=True)}%)" if pct is not None else ""
        lines = [
            f"<b>{_esc(self._sname(snap, strat))} · {_esc(side)} · Açık pozisyon</b>",
            "",
            f"Giriş　<b>{_esc(_fmt_price(found.get('entry_price')))}{_esc(q_sfx)}</b>",
            f"Son　　<b>{_esc(_fmt_price(found.get('mark')))}{_esc(q_sfx)}</b>{pct_str}",
            f"Stop　 <b>{_esc(_fmt_price(found.get('stop')))}{_esc(q_sfx)}</b>",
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
    # 3) PERFORMANS — Dinamik Kart (Hero Net R + Başarı Çubuğu + R Eğrisi)
    # ------------------------------------------------------------------
    def _render_performance(self, snap: ReadOnlySnapshot, period: str) -> ScreenView:
        route = f"m:perf:{period}"
        data = snap.performance_by_period.get(period)
        scope = _period_trade_scope(snap, period)
        r_vals = scope["r_values"]

        date_range = scope["date_range"]
        if not date_range and isinstance(data, Mapping):
            date_range = data.get("date_range") or _format_date_range_tr(
                data.get("date_start"), data.get("date_end")
            )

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

        png = render_performance_card_png(
            period_label=PERIOD_LABELS[period],
            perf_data=data,
            r_values=r_vals,
            mode_badge=_mode_badge(snap),
            date_range=date_range,
            strategy_count=strategy_count,
            history_truncated=history_truncated,
            history_limit=history_limit,
            total_available=total_available,
        )

        if not data or int(data.get("n", 0) or 0) == 0:
            lines = [
                f"<b>{_esc(PERIOD_LABELS[period])}</b> · Kapanan işlem yok",
                "<blockquote>R, farklı para birimlerini tek risk biriminde toplar.</blockquote>",
            ]
        else:
            avg_r = data.get("avg_r")
            pf = data.get("profit_factor")
            mdd = data.get("max_dd_r")
            pf_txt = _fmt_tr_num(float(pf), 2) if isinstance(pf, (int, float)) else "Veri yok"
            mdd_txt = f"{_fmt_tr_num(float(mdd), 2)} R" if isinstance(mdd, (int, float)) else "Veri yok"
            lines = [
                f"İşlem başına　<b>{_fmt_r(avg_r)}</b>",
                f"Kâr faktörü　 <b>{pf_txt}</b>",
                f"En büyük düşüş　<b>{mdd_txt}</b>",
                "<blockquote>R, sonuçları ortak risk birimiyle gösterir; TRY/USD/USDT doğrudan toplanmaz.</blockquote>",
            ]

        p_btns = [
            (f"✓ {lbl}" if k == period else lbl, f"m:perf:{k}")
            for k, lbl in (("all", "Tümü"), ("day", "Gün"), ("week", "Hafta"), ("month", "Ay"))
        ]
        rows = [
            p_btns,
            [("Geçmiş", "m:hist:closed:1"), ("ML1", "m:ai")],
            _nav_footer(route),
        ]
        return ScreenView(
            text=_safe_caption("\n".join(lines)),
            reply_markup=_kb(rows),
            media_bytes=png,
            media_filename=f"performans_{period}.png",
            media_cache_key=None,
        )

    # ------------------------------------------------------------------
    # 4) YAPAY ZEKÂ (ML1) — Kesilmeden, Durum ve Kalibrasyon Ayrı
    # ------------------------------------------------------------------
    def _render_ai(self, snap: ReadOnlySnapshot) -> ScreenView:
        ml1 = snap.ml1_summary
        if not ml1:
            lines = [
                "<b>Durum: Veri yok</b>",
                "Eğitim örneği ve kalibrasyon verisi bulunamadı.",
                "<blockquote>⚠️ ML1 puanı kazanma olasılığı değildir.</blockquote>",
            ]
        else:
            status = str(ml1.get("status", "Veri yok"))
            samples = str(ml1.get("train_samples", "Veri yok"))
            calib = str(ml1.get("calibration", "Veri yok"))
            lines = [
                f"<b>{_esc(status)}</b> · {_esc(samples)} eğitim örneği",
                f"<blockquote>⚠️ Kalibrasyon: {_esc(calib)}\nML1 puanı sıralama puanıdır; kazanma olasılığı değildir.</blockquote>",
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
            [("📊 ML1 Görsel Kartı", "a:chart:ai")],
            _nav_footer("m:ai", "m:more"),
        ]
        return self._banner_view(snap, "ML1 · Model puanı", "\n".join(lines), rows)

    # ------------------------------------------------------------------
    # 5) PİYASALAR — Eksik Veri Önde
    # ------------------------------------------------------------------
    def _render_markets(self, snap: ReadOnlySnapshot, selected: str | None) -> ScreenView:
        if selected is None:
            missing = _extract_missing_markets(snap)
            lines = [f"<b>{snap.active_instruments}/{snap.target_instruments} enstrüman güncel</b>"]
            if missing:
                lines.append(f"<blockquote>⚠️ {_esc(' · '.join(missing))}</blockquote>")
            lines.append("")
            for mkt in ("crypto", "us", "bist", "commodity"):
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

            rows = [
                [("Kripto", "m:mkt:crypto"), ("ABD", "m:mkt:us")],
                [("BIST", "m:mkt:bist"), ("Emtia", "m:mkt:commodity")],
                [("🖼 Piyasa Sağlık Kartı", "a:chart:mkt")],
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
        op = int(det.get("open", 0) or 0)
        cl = int(det.get("closed", 0) or 0)
        net_r = det.get("net_r")
        if op == 0 and cl == 0:
            return f"{sid}　—"
        r_txt = _fmt_r(net_r) if isinstance(net_r, (int, float)) else "—"
        return f"{sid}　{r_txt} ({op}/{cl})"

    def _render_strategies(self, snap: ReadOnlySnapshot, sub: str, page: int) -> ScreenView:
        if sub == "overview":
            if not snap.shadow_strategies and not snap.hidden_strategies:
                lines = [
                    f"<b>{len(snap.main_strategies)} Ana Strateji</b> · Salt okunur",
                    "Tüm stratejiler aktiftir; detay için dokunun.",
                ]
                sids = snap.main_strategies
                rows = [
                    [(self._strat_button_label(snap, s), f"m:strd:main:{s}:1") for s in sids[i : i + 2]]
                    for i in range(0, len(sids), 2)
                ]
                rows.append(_nav_footer("m:str", "m:more"))
                return self._banner_view(snap, "Stratejiler", "\n".join(lines), rows)
            total_s = len(snap.main_strategies) + len(snap.shadow_strategies) + len(snap.hidden_strategies)
            lines = [
                f"<b>{total_s} strateji</b> · Salt okunur",
                "Yalnızca ana grup otomatik sinyal bildirimi üretir.",
                f"<blockquote>Ana liste: {_esc(', '.join(self._sname(snap, s) for s in snap.main_strategies))}</blockquote>",
            ]
            tier_row = [(f"Ana · {len(snap.main_strategies)}", "m:str:main")]
            if snap.shadow_strategies:
                tier_row.append((f"Gölge · {len(snap.shadow_strategies)}", "m:shw:1"))
            rows = [tier_row]
            if snap.hidden_strategies:
                rows.append([(f"Arşiv · {len(snap.hidden_strategies)}", "m:str:hidden:1")])
            rows.append(_nav_footer("m:str", "m:more"))
            return self._banner_view(snap, "Stratejiler", "\n".join(lines), rows)

        if sub == "main":
            lines = [
                f"<b>{len(snap.main_strategies)} Ana Strateji</b>",
                "Detay için stratejiye dokunun.",
            ]
            sids = snap.main_strategies
            rows = [
                [(self._strat_button_label(snap, s), f"m:strd:main:{s}:1") for s in sids[i : i + 2]]
                for i in range(0, len(sids), 2)
            ]
            back_r = "m:more" if (not snap.shadow_strategies and not snap.hidden_strategies) else "m:str"
            rows.append(_nav_footer("m:str:main", back_r))
            return self._banner_view(snap, "Ana stratejiler", "\n".join(lines), rows)

        # sub == "hidden" (Gizli Arşiv — 5'erli sayfalı)
        sids = snap.hidden_strategies
        total_pages = max(1, (len(sids) + STRATEGY_LIST_PAGE_SIZE - 1) // STRATEGY_LIST_PAGE_SIZE)
        page = min(page, total_pages)
        start = (page - 1) * STRATEGY_LIST_PAGE_SIZE
        chunk = sids[start : start + STRATEGY_LIST_PAGE_SIZE]
        lines = [
            f"<b>Gizli Arşiv ({len(sids)} strateji)</b> · Sayfa {page}/{total_pages}",
            "<blockquote>Bildirim üretmez, ana ekranda görünmez; otomatik terfi yoktur.</blockquote>",
        ]
        rows = [[(self._strat_button_label(snap, sid), f"m:strd:hidden:{sid}:1")] for sid in chunk]
        if total_pages > 1:
            rows.append([
                (f"✓ {p}" if p == page else str(p), f"m:str:hidden:{p}")
                for p in range(1, total_pages + 1)
            ])
        rows.append(_nav_footer(f"m:str:hidden:{page}", "m:str"))
        return self._banner_view(snap, "Arşiv", "\n".join(lines), rows)

    def _render_shadow(self, snap: ReadOnlySnapshot, page: int = 1) -> ScreenView:
        sids = snap.shadow_strategies
        total_pages = max(1, (len(sids) + STRATEGY_LIST_PAGE_SIZE - 1) // STRATEGY_LIST_PAGE_SIZE)
        page = min(page, total_pages)
        start = (page - 1) * STRATEGY_LIST_PAGE_SIZE
        chunk = sids[start : start + STRATEGY_LIST_PAGE_SIZE]

        summary_line = str((snap.shadow_summary or {}).get("summary_line") or "Veri yok")
        lines = [
            f"<b>{_esc(summary_line)}</b>",
            "<blockquote>Ana özete ve otomatik bildirimlere katılmaz. Otomatik terfi yoktur.</blockquote>",
        ]
        rows = [[(self._strat_button_label(snap, sid), f"m:strd:shadow:{sid}:1")] for sid in chunk]
        if total_pages > 1:
            rows.append([
                (f"✓ {p}" if p == page else str(p), f"m:shw:{p}")
                for p in range(1, total_pages + 1)
            ])
        rows.append(_nav_footer(f"m:shw:{page}", "m:str"))
        return self._banner_view(snap, "Gölge takip", "\n".join(lines), rows)

    def _render_strategy_detail(
        self, snap: ReadOnlySnapshot, tier: str, sid: str, page: int
    ) -> ScreenView:
        tier_label, back_route = TIER_TITLES[tier]
        det = snap.strategy_details.get(sid) or {}
        op_cnt = int(det.get("open", 0) or 0)
        cl_cnt = int(det.get("closed", 0) or 0)
        avg_r = det.get("avg_r")

        png = render_strategy_card_png(tier_label, sid, det, mode_badge=_mode_badge(snap))

        open_list = list(det.get("open_trades") or [])
        closed_list = list(det.get("closed_trades") or [])
        combined: list[tuple[str, dict[str, Any]]] = (
            [("open", t) for t in open_list] + [("closed", t) for t in closed_list]
        )

        total_pages = max(1, (len(combined) + STRATEGY_DETAIL_PAGE_SIZE - 1) // STRATEGY_DETAIL_PAGE_SIZE)
        page = min(page, total_pages)
        route = f"m:strd:{tier}:{sid}:{page}"

        dname = self._sname(snap, sid)
        title_s = f"{dname} ({sid})" if dname != sid else sid
        lines = [f"<b>{_esc(title_s)}</b> · {_esc(tier_label)} · Ort. {_fmt_r(avg_r)}"]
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
                    icon = "✅" if isinstance(rv, (int, float)) and rv > 0 else "🔴"
                    rsn = _short_reason_tr(tr.get("exit_reason"))
                    lines.append(
                        f"{idx}) {icon} KAP. <b>{_esc(sym)}</b> ({_esc(tf)}) · {_fmt_r(rv)} · {_esc(rsn)}"
                    )

        if tier != "main":
            lines.append("<blockquote>Sessiz sanal takiptedir; otomatik bildirim üretmez.</blockquote>")

        rows: list[list[tuple[str, str]]] = []
        if total_pages > 1:
            pag: list[tuple[str, str]] = []
            if page > 1:
                pag.append(("← Önceki", f"m:strd:{tier}:{sid}:{page - 1}"))
            pag.append((f"{page} / {total_pages}", route))
            if page < total_pages:
                pag.append(("Sonraki →", f"m:strd:{tier}:{sid}:{page + 1}"))
            rows.append(pag)
        rows.append(_nav_footer(route, back_route))
        return ScreenView(
            text=_safe_caption("\n".join(lines)),
            reply_markup=_kb(rows),
            media_bytes=png,
            media_filename=f"strateji_{sid.lower()}.png",
            media_cache_key=None,
        )

    # ------------------------------------------------------------------
    # 8) GEÇMİŞ (KAPANAN / ATLANAN)
    # ------------------------------------------------------------------
    def _render_history(self, snap: ReadOnlySnapshot, tab: str, page: int) -> ScreenView:
        items = snap.closed_trades if tab == "closed" else snap.skipped_decisions
        tab_lbl = "Kapanan işlemler" if tab == "closed" else "Atlanan sinyaller"
        total_pages = max(1, (len(items) + HISTORY_PAGE_SIZE - 1) // HISTORY_PAGE_SIZE)
        page = min(page, total_pages)
        route = f"m:hist:{tab}:{page}"

        lines = [f"<b>{_esc(tab_lbl)} · {page}/{total_pages}</b>", ""]
        if not items:
            lines.append("Kayıt bulunamadı.")
        else:
            start = (page - 1) * HISTORY_PAGE_SIZE
            for row in items[start : start + HISTORY_PAGE_SIZE]:
                sym = _short_sym(row.get("pair") or row.get("instrument_id"), 9)
                strat = str(row.get("strategy_id") or row.get("setup") or "-")
                if tab == "closed":
                    rv = row.get("r_multiple")
                    icon = "🟢" if isinstance(rv, (int, float)) and rv > 0 else "🔴"
                    rsn = _short_reason_tr(row.get("exit_reason"))
                    lines.append(f"{icon} <b>{_esc(sym)}</b> ({_esc(strat)})　{_fmt_r(rv)} · {_esc(rsn)}")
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
    # 9) BİLDİRİMLER — Tekrar Yok, ✓ / ○ Doğrudan Tuşta
    # ------------------------------------------------------------------
    def _render_notifications(self, snap: ReadOnlySnapshot) -> ScreenView:
        prefs = self.state.get_prefs()
        lines = [
            "<b>✓ Açık　○ Kapalı</b>",
            "Tercihi değiştirmek için tuşa dokunun.",
            "<i>Yalnızca 10 Ana Strateji bildirim üretir; geçmiş kayıtlar tekrar gönderilmez.</i>",
        ]
        rows: list[list[tuple[str, str]]] = []
        pair: list[tuple[str, str]] = []
        for key, _, btn_label in PREF_SPECS:
            is_on = bool(prefs.get(key, True))
            mark = "✓ " if is_on else "○ "
            pair.append((f"{mark}{btn_label}", f"a:nt:{key}"))
            if len(pair) == 2:
                rows.append(pair)
                pair = []
        if pair:
            rows.append(pair)
        rows.append(_nav_footer("m:notif", "m:more"))
        return self._banner_view(snap, "Bildirimler", "\n".join(lines), rows)

    # ------------------------------------------------------------------
    # 10) SİSTEM — Temiz Telemetri + Canlı Planlı Tarama
    # ------------------------------------------------------------------
    def _render_system(self, snap: ReadOnlySnapshot) -> ScreenView:
        lock_txt = "Otomatik emir kapalı" if snap.live_execution_disabled else "Kilit kontrol edilmeli"
        mode_lbl = "Sanal işlem" if snap.mode == "paper" else snap.mode.upper()
        age = fmt_age_tr(snap.generated_at, snap.last_scan_at)
        lines = [
            f"<b>{_esc(mode_lbl)} · {_esc(lock_txt)}</b>",
            f"Son tarama: {_esc(fmt_tsi(snap.last_scan_at))} ({_esc(age)} önce)",
            f"Kapsam: {snap.active_instruments}/{snap.target_instruments} · Sürüm: {_esc(snap.version_label)}",
            f"Planlı tarama: {_esc(snap.next_scan_note)}",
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
