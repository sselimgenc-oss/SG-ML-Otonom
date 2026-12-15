"""Telegram Kontrol Merkezi menüleri, salt-okunur görünüm sözleşmesi ve navigasyon.

Tüm metinler sade Türkçe, saatler TSİ (UTC+3), kayıtlar UTC'dir.
Eksik veride asla sayı uydurulmaz; 'Veri yok' ve gerekçe yazılır.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from trader_core.telegram import fit_text

from .config import ControlCenterConfig
from .state import BotStateStore

UTC = timezone.utc
TR = timezone(timedelta(hours=3))

PORTFOLIO_PAGE_SIZE = 5
HISTORY_PAGE_SIZE = 5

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

PREF_LABELS: tuple[tuple[str, str], ...] = (
    ("signals", "Yeni sinyal (5 Ana)"),
    ("stop_target", "Paper stop / hedef"),
    ("closes", "Paper kapanış"),
    ("daily_summary", "Günlük özet"),
    ("weekly_summary", "Haftalık özet"),
    ("system_alerts", "Veri kesintisi / sistem"),
)

MAIN_MENU_ROUTES: tuple[tuple[tuple[str, str], tuple[str, str]], ...] = (
    (("🎯 Sinyaller", "m:sig:all:1"), ("💼 Portföy", "m:pf:all:1")),
    (("📊 Performans", "m:perf:all"), ("🧠 Yapay zekâ", "m:ai")),
    (("🌍 Piyasalar", "m:mkt"), ("🧪 Stratejiler", "m:str")),
    (("👁 Gölge takip", "m:shw"), ("📜 Geçmiş", "m:hist:closed:1")),
    (("🔔 Bildirimler", "m:notif"), ("⚙️ Sistem", "m:sys")),
    (("🔄 Yenile", "a:ref:m:home"), ("🏠 Ana menü", "m:home")),
)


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
        return "Veri yok (tarama kaydı bulunamadı)"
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
    """12B temel salt-okunur okuyucu: yapılandırma dosyaları ve varsa status.json okur.

    12C aşamasında ledger.sqlite, olcum/ozet.json, ml1_ogren/durum.json ve notifications_main.jsonl
    bu fonksiyonun devamı olarak bağlanacaktır.
    """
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


class MenuRenderer:
    """12 butonlu ana menü ve tüm alt ekranların salt-okunur metin + buton üreticisi."""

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
        """Rotayı işler -> (mesaj_metni, reply_markup, callback_toast)."""
        route = (route or "m:home").strip()
        toast = ""

        # Eylem rotaları (salt-okunur yenileme veya yalnızca bot state_dir tercihi)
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
            fit_text("Geçersiz veya süresi dolmuş menü isteği. Ana menüyü kullanın."),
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
        n_closed = len(snap.closed_trades)
        if isinstance(wr, (int, float)) and n_closed > 0:
            wr_txt = f"%{wr:.1f} (n={n_closed})"
        else:
            wr_txt = f"Veri yok (n={n_closed})"

        lines = [
            f"🛡 SG-ML-Otonom · {mode_txt} ({lock_txt})",
            f"🕒 Son tarama: {fmt_tsi(snap.last_scan_at)}",
            f"⏱ Veri yaşı: {fmt_age_tr(snap.generated_at, snap.last_scan_at)}",
            f"🌐 Kapsam: {snap.active_instruments} aktif / {snap.target_instruments} hedef enstrüman",
            f"🎯 Yeni sinyal: {len(snap.signals)} · 💼 Açık: {len(snap.open_positions)} · 📜 Kapanan: {n_closed}",
            f"📊 Başarı oranı: {wr_txt}",
            "ℹ️ Yenile yalnızca son kaydı okur; tarama veya işlem başlatmaz.",
        ]
        return fit_text("\n".join(lines))

    def _render_signals(self, snap: ReadOnlySnapshot, market: str, page: int) -> tuple[str, dict[str, Any]]:
        items = [s for s in snap.signals if market == "all" or s.get("market") == market]
        favs = set(self.state.get_favorites())
        route = f"m:sig:{market}:{page}"
        lines = [
            f"🎯 Sinyaller · Piyasa: {MARKET_LABELS[market]} ({len(items)} kayıt)",
            "Yalnızca 5 Ana Strateji (C10, C14, C16, C20, C08) gösterilir.",
        ]
        rows: list[list[tuple[str, str]]] = [
            [
                ("Tümü", "m:sig:all:1"),
                ("Kripto", "m:sig:crypto:1"),
                ("ABD", "m:sig:us:1"),
                ("BIST", "m:sig:bist:1"),
                ("Emtia", "m:sig:commodity:1"),
            ]
        ]
        if not items:
            lines.append("Veri yok: Şu an geçerli yeni ana sinyal bulunmuyor.")
            if snap.expired_signals_count > 0:
                lines.append(f"({snap.expired_signals_count} süresi dolmuş tarihsel kayıt gizlendi.)")
            else:
                lines.append("Eski/tarihsel kayıtlar güncel sinyal olarak gösterilmez.")
        else:
            per_page = 5
            total_pages = max(1, (len(items) + per_page - 1) // per_page)
            page = min(page, total_pages)
            start = (page - 1) * per_page
            chunk = items[start : start + per_page]
            det_row: list[tuple[str, str]] = []
            for idx, sig in enumerate(chunk, start=start + 1):
                sym = str(sig.get("symbol") or sig.get("instrument_id") or "?")
                star = "⭐ " if sym.upper() in favs else ""
                direction = str(sig.get("direction") or "").upper()
                tf = str(sig.get("timeframe") or "-")
                strats = "+".join(sig.get("strategies") or [str(sig.get("strategy_id") or "-")])
                ml1 = sig.get("ml1_skor")
                ml1_txt = f"{ml1:.2f}" if isinstance(ml1, (int, float)) else "Veri yok"
                lines.append(f"{idx}) {star}{sym} · {direction} ({tf}) · {strats} · ML1: {ml1_txt}")
                det_row.append((f"{idx}) {sym[:10]}", f"m:sigd:{idx - 1}:{market}:{page}"))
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
        return fit_text("\n".join(lines)), _kb(rows)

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
        target_txt = str(sig.get("target") or f"Dinamik çıkış ({sig.get('exit_policy') or 'kural'})")
        ml1 = sig.get("ml1_skor")
        ml1_txt = f"{ml1:.2f} (sıralama puanı)" if isinstance(ml1, (int, float)) else "Veri yok"
        lines = [
            f"🎯 Sinyal Detayı · {sym}",
            f"• Yön / Süre: {str(sig.get('direction') or '-').upper()} · {sig.get('timeframe') or '-'}",
            f"• Birleşen stratejiler: {strats}",
            f"• Giriş: {sig.get('entry_price', 'Veri yok')} · Stop: {sig.get('stop', 'Veri yok')}",
            f"• Hedef / Çıkış: {target_txt}",
            f"• Son fiyat: {sig.get('last_price', 'Veri yok')} ({sig.get('last_price_ts', 'Veri yok')})",
            f"• Risk: %{float(sig.get('risk_pct', 0) or 0) * 100:.1f} · ML1: {ml1_txt}",
            f"• Geçerlilik: {sig.get('expiry_tsi', 'Veri yok')}",
        ]
        route = f"m:sigd:{index}:{market}:{page}"
        fav_lbl = "⭐ Favoriden çıkar" if is_fav else "⭐ Favoriye ekle"
        rows = [
            [(fav_lbl, f"a:fav:{sym[:16]}:{route}")],
            _nav_footer(route, back),
        ]
        return fit_text("\n".join(lines)), _kb(rows)

    def _render_portfolio(self, snap: ReadOnlySnapshot, market: str, page: int) -> tuple[str, dict[str, Any]]:
        items = [p for p in snap.open_positions if market == "all" or p.get("market") == market]
        total_pages = max(1, (len(items) + PORTFOLIO_PAGE_SIZE - 1) // PORTFOLIO_PAGE_SIZE)
        page = min(page, total_pages)
        route = f"m:pf:{market}:{page}"
        lines = [f"💼 Portföy · {MARKET_LABELS[market]} ({len(items)} açık işlem · Sayfa {page}/{total_pages})"]
        rows: list[list[tuple[str, str]]] = [
            [
                ("Tümü", "m:pf:all:1"),
                ("Kripto", "m:pf:crypto:1"),
                ("ABD", "m:pf:us:1"),
                ("BIST", "m:pf:bist:1"),
                ("Emtia", "m:pf:commodity:1"),
            ]
        ]
        if not items:
            lines.append("Veri yok: Seçili piyasada açık paper pozisyon bulunmuyor.")
        else:
            start = (page - 1) * PORTFOLIO_PAGE_SIZE
            for idx, p in enumerate(items[start : start + PORTFOLIO_PAGE_SIZE], start=start + 1):
                sym = str(p.get("pair") or p.get("instrument_id") or "?")
                side = str(p.get("side") or "-").upper()
                strat = str(p.get("strategy_id") or "-")
                entry = p.get("entry_price", "Veri yok")
                mark = p.get("mark", "Veri yok")
                stop = p.get("stop", "Veri yok")
                lines.append(f"{idx}) {sym} · {side} ({strat}) | Giriş: {entry} → Son: {mark} | Stop: {stop}")
                if p.get("market") == "bist" or p.get("quote_currency") == "TRY":
                    pnl_try = p.get("unrealized_pnl_try")
                    pnl_usd = p.get("unrealized_pnl_usd")
                    try_txt = f"{pnl_try:+.2f} TRY" if isinstance(pnl_try, (int, float)) else "Veri yok"
                    usd_txt = (
                        f"{pnl_usd:+.2f} USD"
                        if isinstance(pnl_usd, (int, float))
                        else "Veri yok (kur kaynağı bağlı değil)"
                    )
                    lines.append(f"   BIST K/Z: {try_txt} | USD: {usd_txt}")
            if total_pages > 1:
                pag: list[tuple[str, str]] = []
                if page > 1:
                    pag.append(("◀ Önceki", f"m:pf:{market}:{page - 1}"))
                pag.append((f"{page}/{total_pages}", route))
                if page < total_pages:
                    pag.append(("Sonraki ▶", f"m:pf:{market}:{page + 1}"))
                rows.append(pag)
        rows.append(_nav_footer(route, "m:home"))
        return fit_text("\n".join(lines)), _kb(rows)

    def _render_performance(self, snap: ReadOnlySnapshot, period: str) -> tuple[str, dict[str, Any]]:
        route = f"m:perf:{period}"
        data = snap.performance_by_period.get(period)
        lines = [f"📊 Performans · {PERIOD_LABELS[period]}"]
        if not data:
            lines.append("Veri yok: Bu dönem için kapanmış paper işlem verisi henüz bağlanmadı (12C).")
        else:
            n = int(data.get("n", 0) or 0)
            wr = data.get("win_rate")
            tot_r = data.get("total_r")
            avg_r = data.get("avg_r")
            pf = data.get("profit_factor")
            mdd = data.get("max_dd_r")
            lines.append(f"• Kapanan işlem: {n}")
            lines.append(f"• Başarı oranı: {f'%{wr:.1f} (n={n})' if isinstance(wr, (int, float)) and n > 0 else 'Veri yok'}")
            lines.append(
                f"• Toplam / Ort. R: {f'{tot_r:+.2f} R' if isinstance(tot_r, (int, float)) else 'Veri yok'} / "
                f"{f'{avg_r:+.2f} R' if isinstance(avg_r, (int, float)) else 'Veri yok'}"
            )
            lines.append(f"• Kâr faktörü: {f'{pf:.2f}' if isinstance(pf, (int, float)) else 'Veri yok'}")
            lines.append(f"• Maksimum düşüş (R): {f'{mdd:.2f} R' if isinstance(mdd, (int, float)) else 'Veri yok'}")
        lines.append("ℹ️ Farklı para birimleri (TRY/USD/USDT) doğrudan toplanmaz; ortak ölçü R'dir.")
        rows = [
            [
                ("Gün", "m:perf:day"),
                ("Hafta", "m:perf:week"),
                ("Ay", "m:perf:month"),
                ("Tümü", "m:perf:all"),
            ],
            [("📈 Kümülatif R Grafiği (PNG)", "a:chart:perf")],
            _nav_footer(route, "m:home"),
        ]
        return fit_text("\n".join(lines)), _kb(rows)

    def _render_ai(self, snap: ReadOnlySnapshot) -> tuple[str, dict[str, Any]]:
        ml1 = snap.ml1_summary
        lines = ["🧠 Yapay Zekâ (ML1)"]
        if not ml1:
            lines.append("• Model durumu: Veri yok (12C veri bağlantısı bekleniyor)")
            lines.append("• Eğitim örneklem sayısı: Veri yok")
            lines.append("• Kalibrasyon: Veri yok")
        else:
            lines.append(f"• Model durumu: {ml1.get('status', 'Veri yok')}")
            lines.append(f"• Eğitim örneği: {ml1.get('train_samples', 'Veri yok')}")
            lines.append(f"• Kalibrasyon: {ml1.get('calibration', 'Veri yok')}")
            buckets = ml1.get("buckets") or []
            if buckets:
                lines.append("• Puan aralığına göre gerçekleşen sonuç:")
                for b in buckets:
                    lines.append(f"  - {b}")
        lines.append("⚠️ Not: ML1 skoru sıralama puanıdır; kazanma olasılığı olarak yorumlanmaz.")
        return fit_text("\n".join(lines)), _kb([_nav_footer("m:ai", "m:home")])

    def _render_markets(self, snap: ReadOnlySnapshot, selected: str | None) -> tuple[str, dict[str, Any]]:
        if selected is None:
            lines = ["🌍 Piyasalar ve Veri Durumu"]
            for mkt in ("crypto", "us", "bist", "commodity"):
                status = "Bağlı" if snap.market_connected.get(mkt) else "Bağlı değil"
                target = snap.market_targets.get(mkt, 0)
                note = snap.market_notes.get(mkt, "")
                lines.append(f"• {MARKET_LABELS[mkt]} ({target}): {status} — {note}")
            rows = [
                [("₿ Kripto", "m:mkt:crypto"), ("🇺🇸 ABD", "m:mkt:us")],
                [("🇹🇷 BIST", "m:mkt:bist"), ("🪙 Emtia", "m:mkt:commodity")],
                _nav_footer("m:mkt", "m:home"),
            ]
            return fit_text("\n".join(lines)), _kb(rows)

        status = "Bağlı" if snap.market_connected.get(selected) else "Bağlı değil"
        target = snap.market_targets.get(selected, 0)
        risk_pct = snap.risk_pct_by_market.get(selected, 0.01) * 100.0
        note = snap.market_notes.get(selected, "Veri yok")
        lines = [
            f"🌍 Piyasa Detayı · {MARKET_LABELS[selected]}",
            f"• Hedef enstrüman: {target}",
            f"• İşlem başı risk: %{risk_pct:.1f}",
            f"• Veri durumu: {status} ({note})",
        ]
        return fit_text("\n".join(lines)), _kb([_nav_footer(f"m:mkt:{selected}", "m:mkt")])

    def _render_strategies(self, snap: ReadOnlySnapshot, sub: str) -> tuple[str, dict[str, Any]]:
        if sub == "hidden":
            lines = [
                f"⚫ Gizli Arşiv ({len(snap.hidden_strategies)} strateji — açık seçimle görüntülendi)",
                "Liste: " + ", ".join(snap.hidden_strategies),
                "ℹ️ Bildirim üretmez, ana ekranda görünmez, otomatik terfi yoktur.",
            ]
            return fit_text("\n".join(lines)), _kb([_nav_footer("m:str:hidden", "m:str")])

        if sub == "main":
            lines = [
                f"🟢 Ana Bildirim Stratejileri ({len(snap.main_strategies)})",
                "Liste: " + ", ".join(snap.main_strategies),
                "ℹ️ Yalnızca bu 5 strateji otomatik Telegram bildirimi üretebilir.",
            ]
            return fit_text("\n".join(lines)), _kb([_nav_footer("m:str:main", "m:str")])

        if sub == "shadow":
            lines = [
                f"🟡 Gölge Takip Stratejileri ({len(snap.shadow_strategies)})",
                "Liste: " + ", ".join(snap.shadow_strategies),
                "ℹ️ Bildirim üretmez; sessiz sanal takiptedir. Otomatik terfi yoktur.",
            ]
            return fit_text("\n".join(lines)), _kb([_nav_footer("m:str:shadow", "m:str")])

        lines = [
            "🧪 Strateji Katmanları (Onaylı 32 Strateji)",
            f"• 🟢 Ana Bildirim: {len(snap.main_strategies)} strateji ({', '.join(snap.main_strategies)})",
            f"• 🟡 Gölge Takip: {len(snap.shadow_strategies)} strateji (bildirimsiz)",
            f"• ⚫ Gizli Arşiv: {len(snap.hidden_strategies)} strateji (varsayılan gizli)",
            "ℹ️ Strateji ve risk kuralları Telegram'dan değiştirilemez.",
        ]
        rows = [
            [("🟢 5 Ana", "m:str:main"), ("🟡 12 Gölge", "m:str:shadow")],
            [("⚫ Gizli Arşivi Göster", "m:str:hidden")],
            _nav_footer("m:str", "m:home"),
        ]
        return fit_text("\n".join(lines)), _kb(rows)

    def _render_shadow(self, snap: ReadOnlySnapshot) -> tuple[str, dict[str, Any]]:
        lines = [f"👁 Gölge Takip ({len(snap.shadow_strategies)} strateji)"]
        if not snap.shadow_summary:
            lines.append("Veri yok: Gölge özet verisi henüz bağlanmadı (12C).")
        else:
            lines.append(str(snap.shadow_summary.get("summary_line") or "Veri yok"))
        lines.append("ℹ️ Gölge kayıtlar otomatik bildirime ve ana özetlere katılmaz; otomatik terfi yoktur.")
        return fit_text("\n".join(lines)), _kb([_nav_footer("m:shw", "m:home")])

    def _render_history(self, snap: ReadOnlySnapshot, tab: str, page: int) -> tuple[str, dict[str, Any]]:
        items = snap.closed_trades if tab == "closed" else snap.skipped_decisions
        tab_lbl = "Kapanan işlemler" if tab == "closed" else "Atlanan sinyaller"
        total_pages = max(1, (len(items) + HISTORY_PAGE_SIZE - 1) // HISTORY_PAGE_SIZE)
        page = min(page, total_pages)
        route = f"m:hist:{tab}:{page}"
        lines = [f"📜 Geçmiş · {tab_lbl} ({len(items)} kayıt · Sayfa {page}/{total_pages})"]
        if not items:
            lines.append(f"Veri yok: {tab_lbl} kaydı bulunamadı.")
        else:
            start = (page - 1) * HISTORY_PAGE_SIZE
            for idx, row in enumerate(items[start : start + HISTORY_PAGE_SIZE], start=start + 1):
                sym = str(row.get("pair") or row.get("instrument_id") or "?")
                strat = str(row.get("strategy_id") or row.get("setup") or "-")
                if tab == "closed":
                    r_val = row.get("r_multiple")
                    r_txt = f"{r_val:+.2f} R" if isinstance(r_val, (int, float)) else "Veri yok"
                    reason = str(row.get("exit_reason") or "-")
                    lines.append(f"{idx}) {sym} · {strat} · {r_txt} · {reason}")
                else:
                    reason = str(row.get("skip_reason") or row.get("veto_reason") or "-")
                    lines.append(f"{idx}) {sym} · {strat} · Atlama: {reason}")
        rows: list[list[tuple[str, str]]] = [
            [
                (f"✅ Kapananlar ({len(snap.closed_trades)})", "m:hist:closed:1"),
                (f"⏭ Atlananlar ({len(snap.skipped_decisions)})", "m:hist:skipped:1"),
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
        return fit_text("\n".join(lines)), _kb(rows)

    def _render_notifications(self, snap: ReadOnlySnapshot) -> tuple[str, dict[str, Any]]:
        prefs = self.state.get_prefs()
        lines = [
            "🔔 Bildirim Tercihleri",
            "Yalnızca 5 Ana Strateji (C10, C14, C16, C20, C08) otomatik bildirim üretebilir.",
            "İlk açılışta mevcut geçmiş kayıtlar tekrar gönderilmez.",
        ]
        rows: list[list[tuple[str, str]]] = []
        pair: list[tuple[str, str]] = []
        for key, label in PREF_LABELS:
            icon = "✅" if prefs.get(key, True) else "🔕"
            lines.append(f"• {label}: {icon} {'Açık' if prefs.get(key, True) else 'Kapalı'}")
            pair.append((f"{icon} {label[:18]}", f"a:nt:{key}"))
            if len(pair) == 2:
                rows.append(pair)
                pair = []
        if pair:
            rows.append(pair)
        rows.append(_nav_footer("m:notif", "m:home"))
        return fit_text("\n".join(lines)), _kb(rows)

    def _render_system(self, snap: ReadOnlySnapshot) -> tuple[str, dict[str, Any]]:
        disconnected = [MARKET_LABELS[m] for m, ok in snap.market_connected.items() if not ok]
        lines = [
            "⚙️ Sistem Durumu",
            f"• Mod: {snap.mode.upper()} (Canlı emir kilitli: {'Evet' if snap.live_execution_disabled else 'Hayır'})",
            f"• Son tarama: {fmt_tsi(snap.last_scan_at)}",
            f"• Planlı tarama: {snap.next_scan_note}",
            f"• Bağlı olmayan kaynaklar: {', '.join(disconnected) if disconnected else 'Yok'}",
            f"• Sürüm: {snap.version_label}",
        ]
        if snap.system_warnings:
            lines.append("• Uyarılar:")
            for w in snap.system_warnings[:4]:
                lines.append(f"  - {w}")
        else:
            lines.append("• Uyarılar: Kritik hata yok.")
        return fit_text("\n".join(lines)), _kb([_nav_footer("m:sys", "m:home")])
