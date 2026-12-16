"""GÖREV-12D otomatik bildirim motoru (yalnızca 5 Ana Strateji, ilk açılış geçmiş atlama, dedup).

Güvenlik ve teslim kuralları:
- Yalnızca C10, C14, C16, C20, C08 (paper_strategies.json -> main) bildirim üretebilir.
- Gölge ve gizli arşiv kayıtları asla otomatik bildirime veya özetlere katılmaz.
- İlk açılışta mevcut notifications_main.jsonl geçmişi tamamen atlanır (watermark kaydedilir).
- Yeniden başlatma ve dosya yeniden yazımında aynı olay kimliği (group_id / signal_id) iki kez gönderilmez.
- Süresi dolmuş (expiry_ts < now) sinyaller gönderilmez.
- Ana 5 sanal kapanış bildirimleri (main_close_notification/1) tercih açıksa gönderilir.
- Gerçek mesaj yalnızca TelegramClient üzerinden gönderilir (testlerde mock).
"""
from __future__ import annotations

import hashlib
import html
import json
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from trader_core.telegram import TelegramClient

from .config import ControlCenterConfig
from .menus import ReadOnlySnapshot, _fmt_price, _pre, _safe_html, fmt_tsi, fmt_tsi_short, parse_iso_utc
from .state import BotStateStore

UTC = timezone.utc


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=False)


def _event_id(rec: Mapping[str, Any]) -> str:
    gid = str(rec.get("group_id") or "").strip()
    if gid:
        return f"grp:{gid}"
    sid = str(rec.get("selected_signal_id") or "").strip()
    if sid:
        return f"sig:{sid}"
    raw = json.dumps(rec, sort_keys=True, ensure_ascii=False, default=str)
    return "sha:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _extract_main_strategies(rec: Mapping[str, Any], main_set: set[str]) -> list[str]:
    s_ids = [str(s).strip().upper() for s in (rec.get("short_strategy_ids") or []) if str(s).strip()]
    if not s_ids:
        sel = str(rec.get("selected_strategy_id") or "").strip().upper()
        if sel:
            s_ids = [sel]
    return [s for s in s_ids if s in main_set]


def format_signal_notification(
    rec: Mapping[str, Any],
    *,
    main_strategies: list[str],
    risk_pct: float,
) -> str:
    """Sade Türkçe, TSİ zamanlı, HTML biçimli birleştirilmiş Ana 5 sinyal bildirimi."""
    inst_id = str(rec.get("instrument_id") or "?")
    sym = inst_id.split(":")[1] if ":" in inst_id else inst_id
    payload = rec.get("payload") if isinstance(rec.get("payload"), Mapping) else {}
    ts_block = payload.get("timestamps") if isinstance(payload.get("timestamps"), Mapping) else {}

    direction = str(payload.get("direction") or rec.get("direction") or "-").upper()
    tf = str(payload.get("timeframe") or rec.get("timeframe") or "-")
    entry = _fmt_price(payload.get("signal_close"))
    stop = _fmt_price(payload.get("initial_stop"))
    exit_pol = str(payload.get("exit_policy") or "-")
    expiry_dt = parse_iso_utc(rec.get("expiry_ts") or ts_block.get("expiry_ts"))
    decision_dt = parse_iso_utc(rec.get("decision_ts") or ts_block.get("bar_close_ts"))

    ml1 = rec.get("ml1_skor")
    ml1_txt = f"{float(ml1):.2f} (sıralama puanı)" if isinstance(ml1, (int, float)) else "Veri yok"
    strat_txt = " + ".join(main_strategies)
    merged_note = f" ({len(main_strategies)} strateji birleştirildi)" if len(main_strategies) > 1 else ""

    tbl = [
        f"Yon / TF : {direction} / {tf}",
        f"Giris    : {entry}",
        f"Stop     : {stop}",
        f"Cikis    : Dinamik ({exit_pol})",
        f"Risk     : %{risk_pct * 100.0:.1f}",
    ]
    lines = [
        f"🎯 <b>YENİ ANA SİNYAL (PAPER)</b> · <code>{_esc(sym)}</code>",
        f"🧪 Strateji: <b>{_esc(strat_txt)}</b>{_esc(merged_note)}",
        _pre(tbl),
        f"🧠 ML1: <code>{_esc(ml1_txt)}</code>",
        f"🕒 Sinyal: <code>{_esc(fmt_tsi_short(decision_dt))}</code> · Son: <code>{_esc(fmt_tsi_short(expiry_dt))}</code>",
        "<i>🔒 Otomatik gerçek emir kapalıdır; işlemler manuel değerlendirilir.</i>",
    ]
    return _safe_html("\n".join(lines))


def format_close_notification(
    rec: Mapping[str, Any],
    *,
    main_strategies: list[str],
) -> str:
    """Sade Türkçe, TSİ zamanlı, HTML biçimli Ana 5 sanal işlem kapanış bildirimi."""
    inst_id = str(rec.get("instrument_id") or "?")
    sym = str(rec.get("symbol") or (inst_id.split(":")[1] if ":" in inst_id else inst_id))
    direction = str(rec.get("direction") or "-").upper()
    tf = str(rec.get("timeframe") or "-")
    strat_txt = " + ".join(main_strategies)
    entry_px = _fmt_price(rec.get("entry_price"))
    exit_px = _fmt_price(rec.get("exit_price"))
    reason = str(rec.get("exit_reason") or "-")
    exit_pol = str(rec.get("exit_policy") or "-")
    bars_held = rec.get("bars_held")
    net_r = rec.get("net_r")
    exit_dt = parse_iso_utc(rec.get("exit_ts"))

    icon = "✅" if isinstance(net_r, (int, float)) and float(net_r) > 0 else "🔴"
    r_txt = f"{float(net_r):+.2f} R" if isinstance(net_r, (int, float)) else "Veri yok"
    held_txt = f"{int(bars_held)} bar" if isinstance(bars_held, int) else "-"

    tbl = [
        f"Yon / TF : {direction} / {tf}",
        f"Strateji : {strat_txt}",
        f"Giris    : {entry_px}",
        f"Cikis    : {exit_px}",
        f"Sonuc    : {r_txt} ({held_txt})",
        f"Neden    : {reason} ({exit_pol})",
    ]
    lines = [
        f"{icon} <b>PAPER İŞLEM KAPANDI (ANA)</b> · <code>{_esc(sym)}</code>",
        _pre(tbl),
        f"🕒 Kapanış: <code>{_esc(fmt_tsi_short(exit_dt))}</code>",
        "<i>🔒 Otomatik gerçek emir kapalıdır; bu sanal (paper) takip sonucudur.</i>",
    ]
    return _safe_html("\n".join(lines))


def build_periodic_summary(snap: ReadOnlySnapshot, *, period: str) -> str:
    """Günlük ('day') veya Haftalık ('week') HTML özet metni (yalnız Ana 5, R bazlı, gölge/gizli hariç)."""
    title = "🌙 Günlük Paper Özeti" if period == "day" else "📅 Haftalık Paper Özeti"
    perf = snap.performance_by_period.get(period) or {}
    n = int(perf.get("n", 0) or 0)
    wr = perf.get("win_rate")
    tot_r = perf.get("total_r")
    avg_r = perf.get("avg_r")
    pf = perf.get("profit_factor")
    skipped = int(perf.get("skipped_count", 0) or 0)

    wr_txt = f"%{wr:.1f} (n={n})" if isinstance(wr, (int, float)) and n > 0 else f"Veri yok (n={n})"
    r_txt = f"{tot_r:+.2f} R (ort. {avg_r:+.2f} R)" if isinstance(tot_r, (int, float)) and isinstance(avg_r, (int, float)) else "Veri yok"
    pf_txt = f"{pf:.2f}" if isinstance(pf, (int, float)) else "Veri yok"

    tbl = [
        f"Mod       : {snap.mode.upper()} (Emir Kapali)",
        f"Kapanan   : {n} | Basari: {wr_txt}",
        f"Net R     : {r_txt}",
        f"Kar Fakt. : {pf_txt}",
        f"Acik      : {len(snap.open_positions)} | Atlanan: {skipped}",
    ]
    lines = [
        f"<b>{_esc(title)}</b> · <code>{_esc(fmt_tsi(snap.generated_at))}</code>",
        _pre(tbl),
        "<i>ℹ️ Yalnızca 5 Ana Strateji dahildir; gölge ve gizli arşiv dışarıda tutulur.</i>",
    ]
    return _safe_html("\n".join(lines))


class ControlCenterNotifier:
    """Salt-okunur notifications_main.jsonl izleyicisi ve tekrar-korumalı gönderici."""

    def __init__(
        self,
        cfg: ControlCenterConfig,
        client: TelegramClient,
        state: BotStateStore,
        *,
        now_fn: Callable[[], datetime] | None = None,
        main_strategies: tuple[str, ...] = ("C10", "C14", "C16", "C20", "C08"),
        risk_pct_by_market: Mapping[str, float] | None = None,
    ) -> None:
        self.cfg = cfg
        self.client = client
        self.state = state
        self.now_fn = now_fn or (lambda: datetime.now(UTC))
        self.main_set = {s.strip().upper() for s in main_strategies}
        self.risk_map = dict(
            risk_pct_by_market or {"crypto": 0.005, "us": 0.01, "bist": 0.01, "commodity": 0.01}
        )

    def poll_signal_notifications(self, *, jsonl_path: Path | None = None) -> int:
        """Yeni Ana 5 giriş ve kapanış bildirimlerini kontrol eder. İlk açılışta mevcut geçmişi atlar (0 gönderim)."""
        path = jsonl_path or (self.cfg.data_dir / "notifications_main.jsonl")
        if not path.is_file():
            return 0

        raw_bytes = path.read_bytes()
        file_size = len(raw_bytes)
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
