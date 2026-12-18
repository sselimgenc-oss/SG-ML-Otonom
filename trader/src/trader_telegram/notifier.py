"""GÖREV-12D otomatik bildirim motoru (yalnızca 10 Ana Strateji, ilk açılış geçmiş atlama, dedup).

Güvenlik ve teslim kuralları:
- Yalnızca C10, C14, C16, C20, C08 (paper_strategies.json -> main) bildirim üretebilir.
- Gölge ve gizli arşiv kayıtları asla otomatik bildirime veya özetlere katılmaz.
- İlk açılışta mevcut notifications_main.jsonl geçmişi tamamen atlanır (watermark kaydedilir).
- Yeniden başlatma ve dosya yeniden yazımında aynı olay kimliği (group_id / signal_id) iki kez gönderilmez.
- Süresi dolmuş (expiry_ts < now) sinyaller gönderilmez.
- Ana 5 sanal kapanış bildirimleri (main_close_notification/1) tercih açıksa gönderilir.
- Gerçek mesaj yalnızca TelegramClient üzerinden gönderilir (testlerde mock).
- Büyük siyah <pre> (copy) kod kutuları kullanılmaz; temiz HTML tipografi kullanılır.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from .snapshot import pin_data_dir
from pathlib import Path
from typing import Any

from trader_core.telegram import TelegramClient

from .config import ControlCenterConfig
from .menus import ReadOnlySnapshot, _fmt_price, fmt_tsi, fmt_tsi_short, parse_iso_utc
from .state import BotStateStore

UTC = timezone.utc
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_EXIT_REASON_TR: dict[str, str] = {
    "stop": "Stop Tetiklendi",
    "target": "Hedef Gerçekleşti",
    "regime_flip": "Rejim Değişimi",
    "timeout": "Süre Dolumu",
    "trailing_stop": "İz Süren Stop",
    "manual": "Manuel",
}


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=False)


def _safe_msg_html(text: str, limit: int = 3800) -> str:
    cleaned = _CTRL_RE.sub(" ", text).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3] + "..."


def _event_id(rec: Mapping[str, Any]) -> str:
    gid = str(rec.get("group_id") or "").strip()
    if gid:
        return f"grp:{gid}"
    sid = str(rec.get("selected_signal_id") or "").strip()
    if sid:
        return f"sig:{sid}"
    raw = json.dumps(rec, sort_keys=True, ensure_ascii=False, default=str)
    return "sha:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _read_notification_bytes(path: Path) -> bytes | None:
    try:
        return path.read_bytes() if path.is_file() else None
    except OSError:
        return None


def _extract_main_strategies(rec: Mapping[str, Any], main_set: set[str]) -> list[str]:
    raw_s_ids = rec.get("short_strategy_ids", [])
    if raw_s_ids is None:
        raw_s_ids = []
    if not isinstance(raw_s_ids, list) or any(not isinstance(s, str) for s in raw_s_ids):
        return []
    s_ids = [s.strip().upper() for s in raw_s_ids if s.strip()]
    if not s_ids:
        sel = str(rec.get("selected_strategy_id") or "").strip().upper()
        if sel:
            s_ids = [sel]
    return [s for s in s_ids if s in main_set]


def _dir_tr(direction: str) -> str:
    d = direction.strip().upper()
    if d == "LONG":
        return "LONG (Alış)"
    if d == "SHORT":
        return "SHORT (Satış)"
    return d or "-"


def format_signal_notification(
    rec: Mapping[str, Any],
    *,
    main_strategies: list[str],
    risk_pct: float,
) -> str:
    """Sade Türkçe, TSİ zamanlı, <pre> kutusuz temiz HTML Ana 5 sinyal bildirimi."""
    inst_id = str(rec.get("instrument_id") or "?")
    sym = inst_id.split(":")[1] if ":" in inst_id else inst_id
    payload = rec.get("payload") if isinstance(rec.get("payload"), Mapping) else {}
    ts_block = payload.get("timestamps") if isinstance(payload.get("timestamps"), Mapping) else {}

    direction = str(payload.get("direction") or rec.get("direction") or "-").upper()
    tf = str(payload.get("timeframe") or rec.get("timeframe") or "-")
    raw_entry = payload.get("signal_close")
    raw_stop = payload.get("initial_stop")
    entry = _fmt_price(raw_entry)
    stop = _fmt_price(raw_stop)

    stop_dist_txt = ""
    if (
        isinstance(raw_entry, (int, float))
        and isinstance(raw_stop, (int, float))
        and float(raw_entry) > 0
    ):
        dist_pct = abs(float(raw_entry) - float(raw_stop)) / float(raw_entry) * 100.0
        stop_dist_txt = f" (%{dist_pct:.1f} mesafe)"

    exit_pol = str(payload.get("exit_policy") or "-")
    expiry_dt = parse_iso_utc(rec.get("expiry_ts") or ts_block.get("expiry_ts"))
    decision_dt = parse_iso_utc(rec.get("decision_ts") or ts_block.get("bar_close_ts"))

    ml1 = rec.get("ml1_skor")
    ml1_txt = f"{float(ml1):.2f} (sıralama puanı)" if isinstance(ml1, (int, float)) else "Veri yok"
    strat_txt = " + ".join(main_strategies)
    merged_note = f" ({len(main_strategies)} strateji birleştirildi)" if len(main_strategies) > 1 else ""

    lines = [
        f"🎯 <b>YENİ ANA SİNYAL · {_esc(sym)}</b>",
        f"<i>{_esc(_dir_tr(direction))} · {_esc(tf)} · {_esc(strat_txt)}{_esc(merged_note)}</i>",
        "",
        f"Giriş: <b>{_esc(entry)}</b>  ·  Stop: <b>{_esc(stop)}</b>{_esc(stop_dist_txt)}",
        f"Çıkış: Dinamik ({_esc(exit_pol)})  ·  Risk: <b>%{risk_pct * 100.0:.1f}</b>",
        f"ML1 puanı: <b>{_esc(ml1_txt)}</b>",
        f"Geçerlilik: <b>{_esc(fmt_tsi_short(decision_dt))} → {_esc(fmt_tsi_short(expiry_dt))}</b>",
        "",
        "<blockquote>🔒 Paper modu · Otomatik gerçek emir kapalıdır; işlemler manuel değerlendirilir.</blockquote>",
    ]
    return _safe_msg_html("\n".join(lines))


def format_close_notification(
    rec: Mapping[str, Any],
    *,
    main_strategies: list[str],
) -> str:
    """Sade Türkçe, TSİ zamanlı, <pre> kutusuz temiz HTML Ana 5 sanal kapanış bildirimi."""
    inst_id = str(rec.get("instrument_id") or "?")
    sym = str(rec.get("symbol") or (inst_id.split(":")[1] if ":" in inst_id else inst_id))
    direction = str(rec.get("direction") or "-").upper()
    tf = str(rec.get("timeframe") or "-")
    strat_txt = " + ".join(main_strategies)
    raw_entry = rec.get("entry_price")
    raw_exit = rec.get("exit_price")
    entry_px = _fmt_price(raw_entry)
    exit_px = _fmt_price(raw_exit)

    pct_txt = ""
    if (
        isinstance(raw_entry, (int, float))
        and isinstance(raw_exit, (int, float))
        and float(raw_entry) > 0
    ):
        raw_pct = (float(raw_exit) - float(raw_entry)) / float(raw_entry) * 100.0
        if direction == "SHORT":
            raw_pct = -raw_pct
        pct_txt = f" ({raw_pct:+.2f}%)"

    raw_reason = str(rec.get("exit_reason") or "-")
    reason_tr = _EXIT_REASON_TR.get(raw_reason.lower(), raw_reason)
    exit_pol = str(rec.get("exit_policy") or "-")
    bars_held = rec.get("bars_held")
    net_r = rec.get("net_r")
    exit_dt = parse_iso_utc(rec.get("exit_ts"))

    icon = "🟢" if isinstance(net_r, (int, float)) and float(net_r) > 0 else "🔴"
    r_txt = f"{float(net_r):+.2f} R" if isinstance(net_r, (int, float)) else "Veri yok"
    held_txt = f"{int(bars_held)} bar" if isinstance(bars_held, int) else "-"

    lines = [
        f"{icon} <b>PAPER İŞLEM KAPANDI · {_esc(sym)}</b>",
        f"<i>{_esc(_dir_tr(direction))} · {_esc(tf)} · {_esc(strat_txt)}</i>",
        "",
        f"Sonuç: <b>{_esc(r_txt)}</b>{_esc(pct_txt)}  ·  Süre: <b>{_esc(held_txt)}</b>",
        f"Giriş: <b>{_esc(entry_px)}</b>  →  Çıkış: <b>{_esc(exit_px)}</b>",
        f"Neden: <b>{_esc(reason_tr)}</b> ({_esc(exit_pol)})",
        f"Kapanış: <b>{_esc(fmt_tsi_short(exit_dt))}</b>",
        "",
        "<blockquote>🔒 Paper modu · Sanal takip sonucudur, gerçek emir iletilmez.</blockquote>",
    ]
    return _safe_msg_html("\n".join(lines))


def build_periodic_summary(snap: ReadOnlySnapshot, *, period: str) -> str:
    """Günlük ('day') veya Haftalık ('week') <pre> kutusuz HTML özet metni (yalnız Ana 5)."""
    title = "🌙 Günlük Paper Özeti" if period == "day" else "📅 Haftalık Paper Özeti"
    perf = snap.performance_by_period.get(period) or {}
    n = int(perf.get("n", 0) or 0)
    wr = perf.get("win_rate")
    tot_r = perf.get("total_r")
    avg_r = perf.get("avg_r")
    pf = perf.get("profit_factor")
    skipped = int(perf.get("skipped_count", 0) or 0)

    wr_txt = f"%{wr:.1f} (n={n})" if isinstance(wr, (int, float)) and n > 0 else f"Veri yok (n={n})"
    r_txt = (
        f"{tot_r:+.2f} R (ort. {avg_r:+.2f} R)"
        if isinstance(tot_r, (int, float)) and isinstance(avg_r, (int, float))
        else "Veri yok"
    )
    pf_txt = f"{pf:.2f}" if isinstance(pf, (int, float)) else "Veri yok"

    lines = [
        f"<b>{_esc(title)}</b> · <i>{_esc(fmt_tsi(snap.generated_at))}</i>",
        "",
        f"Net R: <b>{_esc(r_txt)}</b>",
        f"Kapanan: <b>{n}</b>  ·  Başarı: <b>{_esc(wr_txt)}</b>  ·  Kâr faktörü: <b>{_esc(pf_txt)}</b>",
        f"Açık pozisyon: <b>{len(snap.open_positions)}</b>  ·  Atlanan: <b>{skipped}</b>",
        "",
        "<blockquote>ℹ️ Yalnızca ana paper stratejiler dahildir; gölge ve gizli arşiv dışarıda tutulur.</blockquote>",
    ]
    return _safe_msg_html("\n".join(lines))



def _is_main_notify_enabled(cfg: ControlCenterConfig) -> bool:
    """Fail-closed: yalnızca tiers.main.notify gerçek JSON boolean true ise True döner."""
    try:
        p = Path(cfg.strategies_path)
        if p.is_file():
            doc = json.loads(p.read_text(encoding="utf-8"))
            tiers = doc.get("tiers") if isinstance(doc, Mapping) else None
            main_t = tiers.get("main") if isinstance(tiers, Mapping) else None
            if isinstance(main_t, Mapping):
                return main_t.get("notify") is True
    except Exception:
        return False
    return False


def _load_main_strategies(cfg: ControlCenterConfig) -> tuple[str, ...]:
    try:
        p = Path(cfg.strategies_path)
        if p.is_file():
            doc = json.loads(p.read_text(encoding="utf-8"))
            tiers = doc.get("tiers") if isinstance(doc, Mapping) else None
            main_t = tiers.get("main") if isinstance(tiers, Mapping) else None
            strats = main_t.get("strategies") if isinstance(main_t, Mapping) else None
            if isinstance(strats, list):
                return tuple(
                    s.strip().upper()
                    for s in strats
                    if isinstance(s, str) and s.strip()
                )
    except Exception:
        return ()
    return ()


class ControlCenterNotifier:
    """Salt-okunur notifications_main.jsonl izleyicisi ve tekrar-korumalı gönderici."""

    def __init__(
        self,
        cfg: ControlCenterConfig,
        client: TelegramClient,
        state: BotStateStore,
        *,
        now_fn: Callable[[], datetime] | None = None,
        main_strategies: tuple[str, ...] | None = None,
        risk_pct_by_market: Mapping[str, float] | None = None,
    ) -> None:
        self.cfg = cfg
        self.client = client
        self.state = state
        self.now_fn = now_fn or (lambda: datetime.now(UTC))
        resolved_strats = _load_main_strategies(cfg) if main_strategies is None else main_strategies
        self.main_set = {s.strip().upper() for s in resolved_strats if str(s).strip()}
        self.risk_map = dict(
            risk_pct_by_market or {"crypto": 0.005, "us": 0.01, "bist": 0.01, "commodity": 0.01}
        )

    def poll_signal_notifications(self, *, jsonl_path: Path | None = None) -> int:
        """Yeni Ana 5 giriş ve kapanış bildirimlerini kontrol eder. İlk açılışta mevcut geçmişi atlar (0 gönderim)."""
        if jsonl_path is None:
            with pin_data_dir(self.cfg.data_dir) as data_dir:
                raw_bytes = _read_notification_bytes(data_dir / "notifications_main.jsonl")
        else:
            raw_bytes = _read_notification_bytes(jsonl_path)
        if raw_bytes is None:
            return 0
        file_size = len(raw_bytes)
        if not _is_main_notify_enabled(self.cfg):
            wm_s = self.state.get_watermark()
            if file_size != wm_s.get("byte_offset") or not wm_s.get("initialized"):
                self.state.save_watermark(byte_offset=file_size, seen_ids=list(wm_s.get("seen_ids", [])), initialized=True)
            return 0
        wm = self.state.get_watermark()
        seen: list[str] = list(wm["seen_ids"])
        seen_set: set[str] = set(seen)

        # İLK AÇILIŞ KORUMASI: mevcut tüm geçmişi "görüldü" işaretle, asla gönderme!
        if not wm["initialized"]:
            for line in raw_bytes.decode("utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, Mapping):
                    eid = _event_id(rec)
                    if eid not in seen_set:
                        seen.append(eid)
                        seen_set.add(eid)
            self.state.save_watermark(byte_offset=file_size, seen_ids=seen, initialized=True)
            self.state.append_audit("watermark_initialized", skipped_history=len(seen), bytes=file_size)
            return 0

        start_offset = wm["byte_offset"] if file_size >= wm["byte_offset"] else 0
        chunk_text = raw_bytes[start_offset:].decode("utf-8", errors="replace")
        if not chunk_text.strip():
            if file_size != wm["byte_offset"]:
                self.state.save_watermark(byte_offset=file_size, seen_ids=seen, initialized=True)
            return 0

        now = self.now_fn().astimezone(UTC)
        prefs = self.state.get_prefs()
        signals_enabled = bool(prefs.get("signals", True))
        closes_enabled = bool(prefs.get("closes", True))
        stop_target_enabled = bool(prefs.get("stop_target", True))
        sent_count = 0

        for line in chunk_text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, Mapping):
                continue

            eid = _event_id(rec)
            if eid in seen_set:
                continue

            seen.append(eid)
            seen_set.add(eid)

            allowed_strats = _extract_main_strategies(rec, self.main_set)
            if not allowed_strats:
                continue

            schema = str(rec.get("schema") or "")
            if schema == "main_close_notification/1":
                reason_l = str(rec.get("exit_reason") or "").lower()
                is_st = any(k in reason_l for k in ("stop", "target"))
                if not (closes_enabled or (is_st and stop_target_enabled)):
                    continue
                text = format_close_notification(rec, main_strategies=allowed_strats)
                self.client.send_message(self.cfg.chat_id, text, disable_notification=False, parse_mode="HTML")
                self.state.append_audit("close_sent", event_id=eid, strategies=",".join(allowed_strats))
                sent_count += 1
                continue

            payload = rec.get("payload") if isinstance(rec.get("payload"), Mapping) else {}
            ts_block = payload.get("timestamps") if isinstance(payload.get("timestamps"), Mapping) else {}
            expiry_dt = parse_iso_utc(rec.get("expiry_ts") or ts_block.get("expiry_ts"))
            if expiry_dt is not None and expiry_dt < now:
                continue

            if not signals_enabled:
                continue

            mkt = str(rec.get("market") or "crypto").lower()
            text = format_signal_notification(
                rec,
                main_strategies=allowed_strats,
                risk_pct=float(self.risk_map.get(mkt, 0.01)),
            )
            self.client.send_message(self.cfg.chat_id, text, disable_notification=False, parse_mode="HTML")
            self.state.append_audit("signal_sent", event_id=eid, strategies=",".join(allowed_strats))
            sent_count += 1

        self.state.save_watermark(byte_offset=file_size, seen_ids=seen, initialized=True)
        return sent_count

    def send_periodic_summary(self, snap: ReadOnlySnapshot, *, period: str) -> bool:
        """Günlük veya haftalık özeti tercih açıksa gönderir."""
        pref_key = "daily_summary" if period == "day" else "weekly_summary"
        if not self.state.get_prefs().get(pref_key, True):
            return False
        text = build_periodic_summary(snap, period=period)
        self.client.send_message(self.cfg.chat_id, text, disable_notification=True, parse_mode="HTML")
        self.state.append_audit("summary_sent", period=period)
        return True
