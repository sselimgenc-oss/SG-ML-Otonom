"""Telegram Kontrol Merkezi menüleri, salt-okunur görünüm sözleşmesi ve navigasyon.

Tüm metinler sade Türkçe ve Telegram HTML biçimindedir (<b>, <i>, <code>, <pre>,
<blockquote expandable>). Saatler TSİ (UTC+3), kayıtlar UTC'dir.
Eksik veride asla sayı uydurulmaz; 'Veri yok' ve gerekçe yazılır.
"""
from __future__ import annotations

import html
import json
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

PORTFOLIO_PAGE_SIZE = 5
HISTORY_PAGE_SIZE = 5
STRATEGY_DETAIL_PAGE_SIZE = 5

MARKET_LABELS: dict[str, str] = {
    "all": "Tümü",
    "crypto": "Kripto",
    "us": "ABD",
    "bist": "BIST",
    "commodity": "Emtia",
}

PERIOD_LABELS: dict[str, str] = {
    "day": "Günlük",
    "week": "Haftalık",
    "month": "Aylık",
    "all": "Tümü",
}

TIER_TITLES: dict[str, tuple[str, str]] = {
    "main": ("🟢 Ana Strateji", "m:str:main"),
    "shadow": ("🟡 Gölge Strateji", "m:str:shadow"),
    "hidden": ("⚫ Gizli Arşiv", "m:str:hidden"),
}

# (anahtar, tam ekran etiketi, mobil buton etiketi <= 14 karakter)
PREF_SPECS: tuple[tuple[str, str, str], ...] = (
    ("signals", "Yeni sinyal (5 Ana)", "Yeni Sinyal"),
    ("stop_target", "Paper stop / hedef", "Stop / Hedef"),
    ("closes", "Paper kapanış", "Paper Kapanış"),
    ("daily_summary", "Günlük özet", "Günlük Özet"),
    ("weekly_summary", "Haftalık özet", "Haftalık Özet"),
    ("system_alerts", "Veri kesintisi / sistem", "Sistem Uyarı"),
)

# Geriye dönük uyumluluk için (key, label) çiftleri
PREF_LABELS: tuple[tuple[str, str], ...] = tuple((k, lbl) for k, lbl, _ in PREF_SPECS)

MAIN_MENU_ROUTES: tuple[tuple[tuple[str, str], tuple[str, str]], ...] = (
    (("🎯 Sinyaller", "m:sig:all:1"), ("💼 Portföy", "m:pf:all:1")),
    (("📊 Performans", "m:perf:all"), ("🧠 Yapay zekâ", "m:ai")),
    (("🌍 Piyasalar", "m:mkt"), ("🧪 Stratejiler", "m:str")),
    (("👁 Gölge takip", "m:shw"), ("📜 Geçmiş", "m:hist:closed:1")),
    (("🔔 Bildirimler", "m:notif"), ("⚙️ Sistem", "m:sys")),
    (("🔄 Yenile", "a:ref:m:home"), ("🏠 Ana menü", "m:home")),
)

_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _esc(val: Any) -> str:
    """Dinamik değerleri Telegram HTML için güvenli biçimde kaçırır."""
    return html.escape(str(val), quote=False)


def _safe_html(text: str, limit: int = 3800) -> str:
    """Kontrol karakterlerini temizler; Telegram 4096 sınırının altında tutar."""
    cleaned = _CTRL_RE.sub(" ", text)
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3] + "..."


def _pre(rows: list[str]) -> str:
    """Mobilde satır kaydırmayan, emojisiz hizalı monospace blok."""
    return "<pre>" + _esc("\n".join(rows)) + "</pre>"


def _short_sym(sym: Any, max_len: int = 8) -> str:
    """Tablo içi kısa sembol (AEFES/TRY -> AEFES, BTCUSDT -> BTC)."""
    s = str(sym or "?").strip()
    if "/" in s:
        s = s.split("/", 1)[0]
    elif s.endswith("USDT") and len(s) > 4:
        s = s[:-4]
    elif s.endswith(".IS") and len(s) > 3:
        s = s[:-3]
    return s[:max_len]


def _fmt_price(val: Any) -> str:
    """İnsan gözüne uygun yuvarlatılmış fiyat (ham 6 haneli ondalık göstermez)."""
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        v = float(val)
        av = abs(v)
        if av >= 10000:
            return f"{v:,.0f}".replace(",", ".")
        if av >= 100:
            return f"{v:.2f}"
        if av >= 1:
            return f"{v:.2f}"
        if av >= 0.01:
            return f"{v:.4f}"
        return f"{v:.6f}".rstrip("0").rstrip(".")
    return "Veri yok"


def _fmt_price_compact(val: Any) -> str:
    """Dar <pre> tablo sütunu için en fazla 7 karakterlik temiz fiyat."""
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        v = float(val)
        av = abs(v)
        if av >= 10000:
            return f"{v / 1000:.1f}k"
        if av >= 1000:
            return f"{v:.0f}"
        if av >= 100:
            return f"{v:.1f}"
        if av >= 1:
            return f"{v:.2f}"
        return f"{v:.4f}"
    return "—"


def _fmt_r(val: Any, compact: bool = False) -> str:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return f"{val:+.2f}R" if compact else f"{val:+.2f} R"
    return "—"


def _short_reason(reason: Any) -> str:
    r = str(reason or "-").strip()
    mapping = {
        "stop": "stop",
        "target": "hedef",
        "regime_flip": "rejim",
        "time_stop": "sure",
        "trailing_stop": "iz_stop",
        "late_entry_rejected": "gec_giris",
    }
    return mapping.get(r, r[:8])


def fmt_tsi(dt: datetime | None) -> str:
    if dt is None:
        return "Veri yok"
    return dt.astimezone(TR).strftime("%d.%m.%Y %H:%M TSİ")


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
    main_strategies: tuple[str, ...] = ("C10", "C14", "C16", "C20", "C08")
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
    skipped_decisions: tuple[dict[str, Any], ...] = ()
    performance_by_period: dict[str, dict[str, Any]] = field(default_factory=dict)
    ml1_summary: dict[str, Any] = field(default_factory=dict)
    shadow_summary: dict[str, Any] = field(default_factory=dict)
    hidden_summary: dict[str, Any] = field(default_factory=dict)
    strategy_details: dict[str, dict[str, Any]] = field(default_factory=dict)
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
    """12B temel salt-okunur okuyucu: yapılandırma dosyaları ve varsa status.json okur."""
    now = (now_fn or (lambda: datetime.now(UTC)))().astimezone(UTC)

    main_s = ("C10", "C14", "C16", "C20", "C08")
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
            if isinstance(s_list, list) and s_list:
                shadow_s = tuple(str(x) for x in s_list)
            if isinstance(h_list, list) and h_list:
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
        warnings.append("Durum dosyası (status.json) bulunamadı; 12C veri bağlantısı bekleniyor.")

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


def _nav_footer(current_route: str, back_route: str | None = None) -> list[tuple[str, str]]:
    row: list[tuple[str, str]] = []
    if back_route:
        row.append(("⬅ Geri", back_route))
    row.append(("🔄 Yenile", f"a:ref:{current_route}"))
    row.append(("🏠 Ana menü", "m:home"))
    return row


def _chunk_buttons(buttons: list[tuple[str, str]], per_row: int = 3) -> list[list[tuple[str, str]]]:
    return [buttons[i : i + per_row] for i in range(0, len(buttons), per_row)]


def _market_filter_row(prefix: str, active: str) -> list[tuple[str, str]]:
    order = (("all", "Tümü"), ("crypto", "Kripto"), ("us", "ABD"), ("bist", "BIST"), ("commodity", "Emtia"))
    return [(f"• {lbl}" if k == active else lbl, f"{prefix}:{k}:1") for k, lbl in order]


class MenuRenderer:
    """12 butonlu ana menü ve tüm alt ekranların HTML + buton üreticisi."""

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
        """Rotayı işler -> (html_metni, reply_markup, callback_toast)."""
        route = (route or "m:home").strip()
        toast = ""

        if route.startswith("a:ref:"):
            target = route[len("a:ref:") :] or "m:home"
            text, markup, _ = self.render(target)
            return text, markup, "Son kayıt yeniden okundu."

        if route.startswith("a:nt:"):
            pref_key = route[len("a:nt:") :]
            try:
                prefs = self.state.toggle_pref(pref_key)
                status_txt = "Açık" if prefs[pref_key] else "Kapalı"
                toast = f"Tercih güncellendi: {status_txt}"
            except ValueError:
                return self._unknown_route()
            text, markup, _ = self.render("m:notif")
            return text, markup, toast

        if route.startswith("a:fav:"):
            parts = route.split(":", 3)
            if len(parts) < 4:
                return self._unknown_route()
            sym, back_route = parts[2], parts[3]
            added, _ = self.state.toggle_favorite(sym)
            toast = f"{sym} favorilere eklendi." if added else f"{sym} favorilerden çıkarıldı."
            text, markup, _ = self.render(back_route)
            return text, markup, toast

        snap = self._snapshot_fn()

        if route == "m:home":
            return self._render_home(snap), self._home_kb(), toast
        if route.startswith("m:sig:"):
            parts = route.split(":")
            mkt = parts[2] if len(parts) > 2 and parts[2] in MARKET_LABELS else "all"
            page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
            return *self._render_signals(snap, mkt, max(1, page)), toast
        if route.startswith("m:sigd:"):
            parts = route.split(":")
            if len(parts) >= 5 and parts[2].isdigit() and parts[4].isdigit():
                return *self._render_signal_detail(snap, int(parts[2]), parts[3], int(parts[4])), toast
            return self._unknown_route()
        if route.startswith("m:pf:"):
            parts = route.split(":")
            mkt = parts[2] if len(parts) > 2 and parts[2] in MARKET_LABELS else "all"
            page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
            return *self._render_portfolio(snap, mkt, max(1, page)), toast
        if route.startswith("m:perf:"):
            period = route.split(":")[2] if len(route.split(":")) > 2 else "all"
            if period not in PERIOD_LABELS:
                period = "all"
            return *self._render_performance(snap, period), toast
        if route == "m:ai":
            return *self._render_ai(snap), toast
        if route == "m:mkt":
            return *self._render_markets(snap, None), toast
        if route.startswith("m:mkt:"):
            mkt = route.split(":")[2]
            if mkt not in ("crypto", "us", "bist", "commodity"):
                return self._unknown_route()
            return *self._render_markets(snap, mkt), toast
        if route in ("m:str", "m:str:main", "m:str:shadow", "m:str:hidden"):
            sub = route.split(":")[2] if len(route.split(":")) > 2 else "overview"
            return *self._render_strategies(snap, sub), toast
        if route.startswith("m:strd:"):
            parts = route.split(":")
            if len(parts) >= 4 and parts[2] in TIER_TITLES:
                tier = parts[2]
                sid = parts[3].strip().upper()
                page = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else 1
                return *self._render_strategy_detail(snap, tier, sid, max(1, page)), toast
            return self._unknown_route()
        if route == "m:shw":
            return *self._render_shadow(snap), toast
        if route.startswith("m:hist:"):
            parts = route.split(":")
            tab = parts[2] if len(parts) > 2 and parts[2] in ("closed", "skipped") else "closed"
            page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1
            return *self._render_history(snap, tab, max(1, page)), toast
        if route == "m:notif":
            return *self._render_notifications(snap), toast
        if route == "m:sys":
            return *self._render_system(snap), toast

        return self._unknown_route()

    def _unknown_route(self) -> tuple[str, dict[str, Any], str]:
        return (
            _safe_html("⚠️ <b>Geçersiz veya süresi dolmuş menü isteği.</b>\nAna menüyü kullanın."),
            self._home_kb(),
            "Geçersiz buton.",
        )

    def _home_kb(self) -> dict[str, Any]:
        return _kb([[left, right] for left, right in MAIN_MENU_ROUTES])

    def _render_home(self, snap: ReadOnlySnapshot) -> str:
        mode_txt = "PAPER MODU" if snap.mode == "paper" else snap.mode.upper()
        lock_txt = "Otomatik Emir Kapalı" if snap.live_execution_disabled else "Kilit Kontrol Edilmeli"
        perf_all = snap.performance_by_period.get("all") or {}
        wr = perf_all.get("win_rate")
        tot_r = perf_all.get("total_r")
        n_closed = len(snap.closed_trades)
        wr_txt = f"%{wr:.1f}" if isinstance(wr, (int, float)) and n_closed > 0 else "—"
        r_txt = _fmt_r(tot_r, compact=True) if n_closed > 0 else "—"

        table_rows = [
            f"Kapsam    : {snap.active_instruments}/{snap.target_instruments} enstruman",
            f"Veri Yasi : {fmt_age_tr(snap.generated_at, snap.last_scan_at)}",
            f"Sinyal    : {len(snap.signals):<3} | Acik : {len(snap.open_positions)}",
            f"Kapanan   : {n_closed:<3} | WR   : {wr_txt}",
            f"Net R     : {r_txt}",
        ]
        lines = [
            f"🛡 <b>SG-ML-Otonom</b> · <code>{_esc(mode_txt)}</code>",
            f"🔒 <i>{_esc(lock_txt)}</i>",
            f"🕒 Son tarama: <code>{_esc(fmt_tsi(snap.last_scan_at))}</code>",
            _pre(table_rows),
            "<i>ℹ️ Yenile yalnızca son kaydı okur; tarama veya işlem başlatmaz.</i>",
        ]
        return _safe_html("\n".join(lines))

    def _render_signals(self, snap: ReadOnlySnapshot, market: str, page: int) -> tuple[str, dict[str, Any]]:
        items = [s for s in snap.signals if market == "all" or s.get("market") == market]
        favs = set(self.state.get_favorites())
        route = f"m:sig:{market}:{page}"
        lines = [
            f"🎯 <b>Sinyaller</b> · <code>{_esc(MARKET_LABELS[market])}</code> ({len(items)} kayıt)",
            "<i>Yalnızca 5 Ana Strateji (C10, C14, C16, C20, C08) gösterilir.</i>",
        ]
        rows: list[list[tuple[str, str]]] = [_market_filter_row("m:sig", market)]

        if not items:
            lines.append("\n📭 <b>Şu an geçerli yeni ana sinyal bulunmuyor.</b>")
            if snap.expired_signals_count > 0:
                lines.append(
                    f"<blockquote expandable>ℹ️ {snap.expired_signals_count} süresi dolmuş tarihsel kayıt gizlendi.\n"
                    "Süresi geçen sinyaller canlı fırsat gibi gösterilmez.</blockquote>"
                )
            else:
                lines.append("<i>Eski/tarihsel kayıtlar güncel sinyal olarak gösterilmez.</i>")
        else:
            per_page = 5
            total_pages = max(1, (len(items) + per_page - 1) // per_page)
            page = min(page, total_pages)
            start = (page - 1) * per_page
            chunk = items[start : start + per_page]

            tbl = ["SEMBOL   YON  STR      ML1", "────────────────────────────"]
            det_row: list[tuple[str, str]] = []
            for idx, sig in enumerate(chunk, start=start + 1):
                sym = str(sig.get("symbol") or sig.get("instrument_id") or "?")
                direction = str(sig.get("direction") or "-").upper()[:4]
                strats = "+".join(sig.get("strategies") or [str(sig.get("strategy_id") or "-")])
                ml1 = sig.get("ml1_skor")
                ml1_txt = f"{ml1:.2f}" if isinstance(ml1, (int, float)) else "—"
                star = "*" if sym.upper() in favs else " "
                tbl.append(f"{star}{_short_sym(sym, 7):<7} {direction:<4} {strats[:8]:<8} {ml1_txt:>4}")
                det_row.append((f"{idx}) {_short_sym(sym, 9)}", f"m:sigd:{idx - 1}:{market}:{page}"))
            lines.append(_pre(tbl))

            if det_row:
                rows.append(det_row[:3])
                if len(det_row) > 3:
                    rows.append(det_row[3:])
            if total_pages > 1:
                pag: list[tuple[str, str]] = []
                if page > 1:
                    pag.append(("◀ Önceki", f"m:sig:{market}:{page - 1}"))
                pag.append((f"{page}/{total_pages}", route))
                if page < total_pages:
                    pag.append(("Sonraki ▶", f"m:sig:{market}:{page + 1}"))
                rows.append(pag)

        rows.append(_nav_footer(route, "m:home"))
        return _safe_html("\n".join(lines)), _kb(rows)

    def _render_signal_detail(
        self, snap: ReadOnlySnapshot, index: int, market: str, page: int
    ) -> tuple[str, dict[str, Any]]:
        items = [s for s in snap.signals if market == "all" or s.get("market") == market]
        back = f"m:sig:{market}:{page}"
        if index < 0 or index >= len(items):
            return self._render_signals(snap, market, page)
        sig = items[index]
        sym = str(sig.get("symbol") or sig.get("instrument_id") or "?")
        is_fav = sym.upper() in set(self.state.get_favorites())
        strats = "+".join(sig.get("strategies") or [str(sig.get("strategy_id") or "-")])
        target_txt = str(sig.get("target") or f"Dinamik ({sig.get('exit_policy') or 'kural'})")
        ml1 = sig.get("ml1_skor")
        ml1_txt = f"{ml1:.2f}" if isinstance(ml1, (int, float)) else "Veri yok"
        risk_pct = float(sig.get("risk_pct", 0) or 0) * 100.0

        tbl = [
            f"Yon / TF   : {str(sig.get('direction') or '-').upper()} / {sig.get('timeframe') or '-'}",
            f"Strateji   : {strats}",
            f"Giris      : {_fmt_price(sig.get('entry_price'))}",
            f"Stop       : {_fmt_price(sig.get('stop'))}",
            f"Son Fiyat  : {_fmt_price(sig.get('last_price'))}",
            f"Risk / ML1 : %{risk_pct:.1f} / {ml1_txt}",
        ]
        lines = [
            f"🎯 <b>Sinyal Detayı</b> · <code>{_esc(sym)}</code>",
            _pre(tbl),
            f"🎯 Hedef / Çıkış: <code>{_esc(target_txt)}</code>",
            f"⏳ Geçerlilik: <code>{_esc(sig.get('expiry_tsi', 'Veri yok'))}</code>",
            "<i>⚠️ ML1 sıralama puanıdır; kazanma olasılığı değildir.</i>",
        ]
        route = f"m:sigd:{index}:{market}:{page}"
        fav_lbl = "⭐ Favoriden çıkar" if is_fav else "⭐ Favoriye ekle"
        rows = [
            [(fav_lbl, f"a:fav:{sym[:16]}:{route}")],
            _nav_footer(route, back),
        ]
        return _safe_html("\n".join(lines)), _kb(rows)

    def _render_portfolio(self, snap: ReadOnlySnapshot, market: str, page: int) -> tuple[str, dict[str, Any]]:
        items = [p for p in snap.open_positions if market == "all" or p.get("market") == market]
        total_pages = max(1, (len(items) + PORTFOLIO_PAGE_SIZE - 1) // PORTFOLIO_PAGE_SIZE)
        page = min(page, total_pages)
        route = f"m:pf:{market}:{page}"
        lines = [
            f"💼 <b>Portföy</b> · <code>{_esc(MARKET_LABELS[market])}</code> "
            f"({len(items)} açık · Sayfa {page}/{total_pages})"
        ]
        rows: list[list[tuple[str, str]]] = [_market_filter_row("m:pf", market)]

        if not items:
            lines.append("\n📭 Seçili piyasada açık paper pozisyon bulunmuyor.")
        else:
            start = (page - 1) * PORTFOLIO_PAGE_SIZE
            chunk = items[start : start + PORTFOLIO_PAGE_SIZE]
            tbl = [
                "SEMBOL   STR  GIRIS     SON",
                "─────────────────────────────",
            ]
            detail_lines: list[str] = []
            for idx, p in enumerate(chunk, start=start + 1):
                sym = str(p.get("pair") or p.get("instrument_id") or "?")
                strat = str(p.get("strategy_id") or "-")[:4]
                ent_c = _fmt_price_compact(p.get("entry_price"))
                mrk_c = _fmt_price_compact(p.get("mark"))
                stp_txt = _fmt_price(p.get("stop"))
                tbl.append(f"{_short_sym(sym, 8):<8} {strat:<4} {ent_c:>7} {mrk_c:>7}")

                if p.get("market") == "bist" or p.get("quote_currency") == "TRY":
                    pnl_try = p.get("unrealized_pnl_try")
                    pnl_usd = p.get("unrealized_pnl_usd")
                    try_txt = f"{pnl_try:+.2f} TRY" if isinstance(pnl_try, (int, float)) else "Veri yok"
                    usd_txt = (
                        f"{pnl_usd:+.2f} USD"
                        if isinstance(pnl_usd, (int, float))
                        else "Veri yok (kur kaynağı bağlı değil)"
                    )
                    detail_lines.append(
                        f"{idx}) <b>{_esc(sym)}</b> ({_esc(strat)}) · Stop: <code>{_esc(stp_txt)}</code>\n"
                        f"   K/Z: <code>{_esc(try_txt)}</code> | USD: <code>{_esc(usd_txt)}</code>"
                    )
                else:
                    side = str(p.get("side") or "-").upper()
                    detail_lines.append(
                        f"{idx}) <b>{_esc(sym)}</b> · {_esc(side)} ({_esc(strat)}) · Stop: <code>{_esc(stp_txt)}</code>"
                    )

            lines.append(_pre(tbl))
            lines.append("<blockquote expandable>" + "\n".join(detail_lines) + "</blockquote>")

            if total_pages > 1:
                pag: list[tuple[str, str]] = []
                if page > 1:
                    pag.append(("◀ Önceki", f"m:pf:{market}:{page - 1}"))
                pag.append((f"{page}/{total_pages}", route))
                if page < total_pages:
                    pag.append(("Sonraki ▶", f"m:pf:{market}:{page + 1}"))
                rows.append(pag)

        rows.append(_nav_footer(route, "m:home"))
        return _safe_html("\n".join(lines)), _kb(rows)

    def _render_performance(self, snap: ReadOnlySnapshot, period: str) -> tuple[str, dict[str, Any]]:
        route = f"m:perf:{period}"
        data = snap.performance_by_period.get(period)
        lines = [f"📊 <b>Performans</b> · <code>{_esc(PERIOD_LABELS[period])}</code>"]

        if not data:
            lines.append("\n📭 Bu dönem için kapanmış paper işlem verisi henüz yok.")
        else:
            n = int(data.get("n", 0) or 0)
            wr = data.get("win_rate")
            tot_r = data.get("total_r")
            avg_r = data.get("avg_r")
            pf = data.get("profit_factor")
            mdd = data.get("max_dd_r")
            tbl = [
                f"Kapanan Islem : {n}",
                f"Basari Orani  : {f'%{wr:.1f} (n={n})' if isinstance(wr, (int, float)) and n > 0 else 'Veri yok'}",
                f"Toplam Net R  : {_fmt_r(tot_r)}",
                f"Ortalama R    : {_fmt_r(avg_r)}",
                f"Kar Faktoru   : {f'{pf:.2f}' if isinstance(pf, (int, float)) else 'Veri yok'}",
                f"Maks. Dusus   : {f'{mdd:.2f} R' if isinstance(mdd, (int, float)) else 'Veri yok'}",
            ]
            lines.append(_pre(tbl))

        lines.append("<i>ℹ️ Farklı para birimleri (TRY/USD/USDT) doğrudan toplanmaz; ortak ölçü R'dir.</i>")

        p_btns = [
            (f"• {lbl}" if k == period else lbl, f"m:perf:{k}")
            for k, lbl in (("day", "Gün"), ("week", "Hafta"), ("month", "Ay"), ("all", "Tümü"))
        ]
        rows = [
            p_btns,
            [("📈 Performans Kartı (Görsel)", "a:chart:perf")],
            _nav_footer(route, "m:home"),
        ]
        return _safe_html("\n".join(lines)), _kb(rows)

    def _render_ai(self, snap: ReadOnlySnapshot) -> tuple[str, dict[str, Any]]:
        ml1 = snap.ml1_summary
        lines = ["🧠 <b>Yapay Zekâ (ML1)</b>"]
        if not ml1:
            lines.append(_pre([
                "Durum    : Veri yok",
                "Egitim   : Veri yok",
                "Kalibr.  : Veri yok",
            ]))
        else:
            status = str(ml1.get("status", "Veri yok"))
            samples = str(ml1.get("train_samples", "Veri yok"))
            calib = str(ml1.get("calibration", "Veri yok"))
            tbl = [
                f"Durum  : {status[:21]}",
                f"Egitim : {samples} ornek",
                f"Kalib. : {calib[:21]}",
            ]
            buckets = list(ml1.get("buckets") or [])
            if buckets:
                tbl.append("─────────────────────────────")
                tbl.append("PUAN ARALIGI VE SONUC")
                for b in buckets:
                    tbl.append(str(b)[:29])
            lines.append(_pre(tbl))

        lines.append("⚠️ <i>Not: ML1 skoru sıralama puanıdır; kazanma olasılığı olarak yorumlanmaz.</i>")
        rows = [
            [("📊 ML1 Görsel Kartı", "a:chart:ai")],
            _nav_footer("m:ai", "m:home"),
        ]
        return _safe_html("\n".join(lines)), _kb(rows)

    def _render_markets(self, snap: ReadOnlySnapshot, selected: str | None) -> tuple[str, dict[str, Any]]:
        if selected is None:
            lines = ["🌍 <b>Piyasalar ve Veri Durumu</b>"]
            tbl = [
                "PIYASA   DURUM  GUNCEL  RISK",
                "─────────────────────────────",
            ]
            notes_detail: list[str] = []
            for mkt in ("crypto", "us", "bist", "commodity"):
                conn = bool(snap.market_connected.get(mkt))
                st_txt = "OK" if conn else "KAPALI"
                target = int(snap.market_targets.get(mkt, 0) or 0)
                note = str(snap.market_notes.get(mkt, ""))
                risk_pct = float(snap.risk_pct_by_market.get(mkt, 0.01) or 0.01) * 100.0
                m_rat = re.search(r"(\d+/\d+)", note)
                cnt_txt = m_rat.group(1) if m_rat else (f"{target}/{target}" if conn else f"0/{target}")
                tbl.append(f"{MARKET_LABELS[mkt]:<8} {st_txt:<6} {cnt_txt:>6}  %{risk_pct:.1f}")
                icon = "🟢" if conn else "🔴"
                notes_detail.append(f"{icon} <b>{_esc(MARKET_LABELS[mkt])}:</b> {_esc(note or st_txt)}")

            lines.append(_pre(tbl))
            lines.append("<blockquote expandable>" + "\n".join(notes_detail) + "</blockquote>")
            rows = [
                [("₿ Kripto", "m:mkt:crypto"), ("🇺🇸 ABD", "m:mkt:us")],
                [("🇹🇷 BIST", "m:mkt:bist"), ("🪙 Emtia", "m:mkt:commodity")],
                [("🖼 Piyasa Sağlık Kartı", "a:chart:mkt")],
                _nav_footer("m:mkt", "m:home"),
            ]
            return _safe_html("\n".join(lines)), _kb(rows)

        status = "Bağlı" if snap.market_connected.get(selected) else "Bağlı değil"
        target = snap.market_targets.get(selected, 0)
        risk_pct = snap.risk_pct_by_market.get(selected, 0.01) * 100.0
        note = snap.market_notes.get(selected, "Veri yok")
        tbl = [
            f"Durum     : {status}",
            f"Hedef     : {target} enstruman",
            f"Islem Risk: %{risk_pct:.1f}",
        ]
        lines = [
            f"🌍 <b>Piyasa Detayı</b> · <code>{_esc(MARKET_LABELS[selected])}</code>",
            _pre(tbl),
            f"📡 Veri notu: <code>{_esc(note)}</code>",
        ]
        return _safe_html("\n".join(lines)), _kb([_nav_footer(f"m:mkt:{selected}", "m:mkt")])

    def _strategy_table_rows(self, snap: ReadOnlySnapshot, sids: tuple[str, ...]) -> list[str]:
        rows = [
            "STR   ACIK  KAP   WR    NET R",
            "─────────────────────────────",
        ]
        for sid in sids:
            det = snap.strategy_details.get(sid) or {}
            op = int(det.get("open", 0) or 0)
            cl = int(det.get("closed", 0) or 0)
            wr = det.get("win_rate")
            net_r = det.get("net_r")
            wr_txt = f"%{wr:.0f}" if isinstance(wr, (int, float)) and cl > 0 else "—"
            r_txt = _fmt_r(net_r, compact=True) if (op or cl) else "—"
            rows.append(f"{sid:<5} {op:>4} {cl:>4} {wr_txt:>4} {r_txt:>7}")
        return rows

    def _strategy_buttons(self, snap: ReadOnlySnapshot, tier: str, sids: tuple[str, ...]) -> list[list[tuple[str, str]]]:
        btns: list[tuple[str, str]] = []
        for sid in sids:
            det = snap.strategy_details.get(sid) or {}
            op = int(det.get("open", 0) or 0)
            cl = int(det.get("closed", 0) or 0)
            badge = f"{sid} ({op}/{cl})" if (op or cl) else sid
            btns.append((badge, f"m:strd:{tier}:{sid}:1"))
        return _chunk_buttons(btns, per_row=3)

    def _render_strategies(self, snap: ReadOnlySnapshot, sub: str) -> tuple[str, dict[str, Any]]:
        if sub == "hidden":
            lines = [
                f"⚫ <b>Gizli Arşiv</b> ({len(snap.hidden_strategies)} strateji)",
                _pre(self._strategy_table_rows(snap, snap.hidden_strategies)),
                "<i>ℹ️ Detay için strateji butonuna dokunun. Bildirim üretmez, ana ekranda görünmez, otomatik terfi yoktur.</i>",
            ]
            rows = self._strategy_buttons(snap, "hidden", snap.hidden_strategies)
            rows.append(_nav_footer("m:str:hidden", "m:str"))
            return _safe_html("\n".join(lines)), _kb(rows)

        if sub == "main":
            lines = [
                f"🟢 <b>Ana Bildirim Stratejileri</b> ({len(snap.main_strategies)})",
                _pre(self._strategy_table_rows(snap, snap.main_strategies)),
                "<i>ℹ️ Detay için strateji butonuna dokunun. Yalnızca bu 5 strateji otomatik Telegram bildirimi üretebilir.</i>",
            ]
            rows = self._strategy_buttons(snap, "main", snap.main_strategies)
            rows.append(_nav_footer("m:str:main", "m:str"))
            return _safe_html("\n".join(lines)), _kb(rows)

        if sub == "shadow":
            lines = [
                f"🟡 <b>Gölge Takip Stratejileri</b> ({len(snap.shadow_strategies)})",
                _pre(self._strategy_table_rows(snap, snap.shadow_strategies)),
                "<i>ℹ️ Detay için strateji butonuna dokunun. Bildirim üretmez; sessiz sanal takiptedir. Otomatik terfi yoktur.</i>",
            ]
            rows = self._strategy_buttons(snap, "shadow", snap.shadow_strategies)
            rows.append(_nav_footer("m:str:shadow", "m:str"))
            return _safe_html("\n".join(lines)), _kb(rows)

        tbl = [
            f"Ana Bildirim : {len(snap.main_strategies):>2} strateji",
            f"Golge Takip  : {len(snap.shadow_strategies):>2} strateji",
            f"Gizli Arsiv  : {len(snap.hidden_strategies):>2} strateji",
        ]
        lines = [
            "🧪 <b>Strateji Katmanları</b> (Onaylı 32 Strateji)",
            _pre(tbl),
            f"🟢 Ana liste: <code>{_esc(', '.join(snap.main_strategies))}</code>",
            "<i>ℹ️ Her stratejinin tek tek sanal işlemlerini görmek için katman seçin. Strateji ve risk kuralları Telegram'dan değiştirilemez.</i>",
        ]
        rows = [
            [("🟢 5 Ana", "m:str:main"), ("🟡 12 Gölge", "m:str:shadow")],
            [("⚫ Gizli Arşivi Göster", "m:str:hidden")],
            _nav_footer("m:str", "m:home"),
        ]
        return _safe_html("\n".join(lines)), _kb(rows)

    def _render_strategy_detail(
        self, snap: ReadOnlySnapshot, tier: str, sid: str, page: int
    ) -> tuple[str, dict[str, Any]]:
        tier_label, back_route = TIER_TITLES[tier]
        det = snap.strategy_details.get(sid) or {}
        op_cnt = int(det.get("open", 0) or 0)
        cl_cnt = int(det.get("closed", 0) or 0)
        wr = det.get("win_rate")
        net_r = det.get("net_r")
        avg_r = det.get("avg_r")

        wr_txt = f"%{wr:.1f} (n={cl_cnt})" if isinstance(wr, (int, float)) and cl_cnt > 0 else "Veri yok"
        net_txt = _fmt_r(net_r) if (op_cnt or cl_cnt) else "0.00 R"
        avg_txt = _fmt_r(avg_r) if cl_cnt > 0 else "Veri yok"

        open_list = list(det.get("open_trades") or [])
        closed_list = list(det.get("closed_trades") or [])
        combined: list[tuple[str, dict[str, Any]]] = (
            [("open", t) for t in open_list] + [("closed", t) for t in closed_list]
        )

        total_pages = max(1, (len(combined) + STRATEGY_DETAIL_PAGE_SIZE - 1) // STRATEGY_DETAIL_PAGE_SIZE)
        page = min(page, total_pages)
        route = f"m:strd:{tier}:{sid}:{page}"

        kpi_tbl = [
            f"Acik / Kap. : {op_cnt} / {cl_cnt}",
            f"Basari      : {wr_txt}",
            f"Toplam Net R: {net_txt}",
            f"Ortalama R  : {avg_txt}",
        ]
        lines = [
            f"{tier_label} · <b>{_esc(sid)}</b>",
            _pre(kpi_tbl),
        ]

        if not combined:
            lines.append("📭 Bu strateji için henüz açık veya kapanmış sanal işlem kaydı yok.")
        else:
            start = (page - 1) * STRATEGY_DETAIL_PAGE_SIZE
            tr_tbl = [
                f"ISLEMLER (Sayfa {page}/{total_pages})",
                "TIP SEMBOL   YON   NET R",
                "─────────────────────────────",
            ]
            detail_notes: list[str] = []
            for idx, (kind, tr) in enumerate(combined[start : start + STRATEGY_DETAIL_PAGE_SIZE], start=start + 1):
                sym = str(tr.get("symbol") or tr.get("pair") or tr.get("instrument_id") or "?")
                side = str(tr.get("direction") or tr.get("side") or "-").upper()[:4]
                tf = str(tr.get("timeframe") or "-")
                if kind == "open":
                    ur = tr.get("unrealized_r")
                    tr_tbl.append(f"ACK {_short_sym(sym, 8):<8} {side:<4} {_fmt_r(ur, compact=True):>7}")
                    ent_txt = _fmt_price(tr.get("entry_price"))
                    stp_txt = _fmt_price(tr.get("stop"))
                    ts_txt = fmt_tsi_short(parse_iso_utc(tr.get("entry_ts")))
                    detail_notes.append(
                        f"{idx}) 🟡 AÇIK <b>{_esc(sym)}</b> ({_esc(tf)}) · Giriş: <code>{_esc(ent_txt)}</code> · Stop: <code>{_esc(stp_txt)}</code> ({_esc(ts_txt)})"
                    )
                else:
                    rv = tr.get("net_r") if tr.get("net_r") is not None else tr.get("r_multiple")
                    tr_tbl.append(f"KAP {_short_sym(sym, 8):<8} {side:<4} {_fmt_r(rv, compact=True):>7}")
                    icon = "✅" if isinstance(rv, (int, float)) and rv > 0 else "🔴"
                    reason = str(tr.get("exit_reason") or "-")
                    ts_txt = fmt_tsi_short(parse_iso_utc(tr.get("exit_ts")))
                    detail_notes.append(
                        f"{idx}) {icon} KAP. <b>{_esc(sym)}</b> ({_esc(tf)}) · <code>{_esc(_fmt_r(rv))}</code> · {_esc(reason)} ({_esc(ts_txt)})"
                    )
            lines.append(_pre(tr_tbl))
            lines.append("<blockquote expandable>" + "\n".join(detail_notes) + "</blockquote>")

        if tier != "main":
            lines.append("<i>ℹ️ Bu strateji sessiz sanal takiptedir; otomatik bildirim üretmez.</i>")

        rows: list[list[tuple[str, str]]] = []
        if total_pages > 1:
            pag: list[tuple[str, str]] = []
            if page > 1:
                pag.append(("◀ Önceki", f"m:strd:{tier}:{sid}:{page - 1}"))
            pag.append((f"{page}/{total_pages}", route))
            if page < total_pages:
                pag.append(("Sonraki ▶", f"m:strd:{tier}:{sid}:{page + 1}"))
            rows.append(pag)
        rows.append([(f"📈 {sid} Görsel Kartı", f"a:chart:str:{tier}:{sid}")])
        rows.append(_nav_footer(route, back_route))
        return _safe_html("\n".join(lines)), _kb(rows)

    def _render_shadow(self, snap: ReadOnlySnapshot) -> tuple[str, dict[str, Any]]:
        lines = [f"👁 <b>Gölge Takip</b> ({len(snap.shadow_strategies)} strateji)"]
        if not snap.shadow_summary:
            lines.append("<i>Veri yok: Gölge özet verisi henüz bağlanmadı.</i>")
        else:
            lines.append(f"<code>{_esc(snap.shadow_summary.get('summary_line') or 'Veri yok')}</code>")
        lines.append(_pre(self._strategy_table_rows(snap, snap.shadow_strategies)))
        lines.append("<i>ℹ️ Gölge kayıtlar otomatik bildirime ve ana özetlere katılmaz; otomatik terfi yoktur.</i>")
        rows = self._strategy_buttons(snap, "shadow", snap.shadow_strategies)
        rows.append(_nav_footer("m:shw", "m:home"))
        return _safe_html("\n".join(lines)), _kb(rows)

    def _render_history(self, snap: ReadOnlySnapshot, tab: str, page: int) -> tuple[str, dict[str, Any]]:
        items = snap.closed_trades if tab == "closed" else snap.skipped_decisions
        tab_lbl = "Kapanan işlemler" if tab == "closed" else "Atlanan sinyaller"
        total_pages = max(1, (len(items) + HISTORY_PAGE_SIZE - 1) // HISTORY_PAGE_SIZE)
        page = min(page, total_pages)
        route = f"m:hist:{tab}:{page}"
        lines = [
            f"📜 <b>Geçmiş</b> · <code>{_esc(tab_lbl)}</code> "
            f"({len(items)} kayıt · Sayfa {page}/{total_pages})"
        ]

        if not items:
            lines.append(f"\n📭 {tab_lbl} kaydı bulunamadı.")
        else:
            start = (page - 1) * HISTORY_PAGE_SIZE
            chunk = items[start : start + HISTORY_PAGE_SIZE]
            if tab == "closed":
                tbl = [
                    "SEMBOL   STR   NET R  NEDEN",
                    "─────────────────────────────",
                ]
                for row in chunk:
                    sym = _short_sym(row.get("pair") or row.get("instrument_id"), 8)
                    strat = str(row.get("strategy_id") or row.get("setup") or "-")[:4]
                    r_txt = _fmt_r(row.get("r_multiple"), compact=True)
                    rsn = _short_reason(row.get("exit_reason"))
                    tbl.append(f"{sym:<8} {strat:<4} {r_txt:>7}  {rsn:<6}")
            else:
                tbl = [
                    "SEMBOL   STR  ATLAMA NEDENI",
                    "─────────────────────────────",
                ]
                for row in chunk:
                    sym = _short_sym(row.get("pair") or row.get("instrument_id"), 8)
                    strat = str(row.get("strategy_id") or row.get("setup") or "-")[:4]
                    rsn = _short_reason(row.get("skip_reason") or row.get("veto_reason"))
                    tbl.append(f"{sym:<8} {strat:<4} {rsn:<14}")
            lines.append(_pre(tbl))

        cl_lbl = f"• Kapananlar ({len(snap.closed_trades)})" if tab == "closed" else f"Kapananlar ({len(snap.closed_trades)})"
        sk_lbl = f"• Atlananlar ({len(snap.skipped_decisions)})" if tab == "skipped" else f"Atlananlar ({len(snap.skipped_decisions)})"
        rows: list[list[tuple[str, str]]] = [
            [
                (cl_lbl, "m:hist:closed:1"),
                (sk_lbl, "m:hist:skipped:1"),
            ]
        ]
        if total_pages > 1:
            pag: list[tuple[str, str]] = []
            if page > 1:
                pag.append(("◀ Önceki", f"m:hist:{tab}:{page - 1}"))
            pag.append((f"{page}/{total_pages}", route))
            if page < total_pages:
                pag.append(("Sonraki ▶", f"m:hist:{tab}:{page + 1}"))
            rows.append(pag)
        rows.append(_nav_footer(route, "m:home"))
        return _safe_html("\n".join(lines)), _kb(rows)

    def _render_notifications(self, snap: ReadOnlySnapshot) -> tuple[str, dict[str, Any]]:
        prefs = self.state.get_prefs()
        lines = [
            "🔔 <b>Bildirim Tercihleri</b>",
            "<i>Yalnızca 5 Ana Strateji (C10, C14, C16, C20, C08) otomatik bildirim üretebilir.</i>",
            "",
        ]
        rows: list[list[tuple[str, str]]] = []
        pair: list[tuple[str, str]] = []
        for key, full_label, btn_label in PREF_SPECS:
            is_on = bool(prefs.get(key, True))
            dot = "🟢" if is_on else "🔴"
            btn_icon = "✅" if is_on else "🔕"
            lines.append(f"{dot} <b>{_esc(full_label)}:</b> {'Açık' if is_on else 'Kapalı'}")
            pair.append((f"{btn_icon} {btn_label}", f"a:nt:{key}"))
            if len(pair) == 2:
                rows.append(pair)
                pair = []
        if pair:
            rows.append(pair)
        lines.append("\n<i>ℹ️ İlk açılışta mevcut geçmiş kayıtlar tekrar gönderilmez.</i>")
        rows.append(_nav_footer("m:notif", "m:home"))
        return _safe_html("\n".join(lines)), _kb(rows)

    def _render_system(self, snap: ReadOnlySnapshot) -> tuple[str, dict[str, Any]]:
        disconnected = [MARKET_LABELS[m] for m, ok in snap.market_connected.items() if not ok]
        lock_txt = "Evet" if snap.live_execution_disabled else "Hayır"
        tbl = [
            f"Mod       : {snap.mode.upper()}",
            f"Emir Kilit: {lock_txt}",
            f"Son Tarama: {fmt_tsi_short(snap.last_scan_at)}",
            f"Kapsam    : {snap.active_instruments}/{snap.target_instruments}",
            f"Kopuk     : {', '.join(disconnected) if disconnected else 'Yok'}",
            f"Surum     : {snap.version_label}",
        ]
        lines = [
            "⚙️ <b>Sistem Durumu</b>",
            _pre(tbl),
            f"⏱ <b>Planlı tarama:</b> <code>{_esc(snap.next_scan_note)}</code>",
        ]
        if snap.system_warnings:
            warn_lines = "\n".join(f"• {_esc(w)}" for w in snap.system_warnings[:5])
            lines.append(f"<blockquote expandable>⚠️ <b>Uyarılar ({len(snap.system_warnings)}):</b>\n{warn_lines}</blockquote>")
        else:
            lines.append("🟢 <b>Uyarılar:</b> Kritik hata yok.")
        return _safe_html("\n".join(lines)), _kb([_nav_footer("m:sys", "m:home")])
