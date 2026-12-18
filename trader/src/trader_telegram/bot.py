"""Telegram Kontrol Merkezi long-polling bot çekirdeği (salt-okunur, düz HTML + 3 mobil grafik)."""
from __future__ import annotations

import html
import logging
import time
from collections import deque
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from typing import Any

from trader_core.telegram import TelegramClient, TelegramError, mask

from .auth import authorize_callback, authorize_message
from .charts import (
    render_market_contribution_png,
    render_performance_card_png,
    render_strategy_card_png,
    render_strategy_ranking_png,
)
from .config import ControlCenterConfig
from .menus import (
    PERIOD_LABELS,
    TIER_TITLES,
    MenuRenderer,
    ReadOnlySnapshot,
    ScreenView,
    _format_date_range_tr,
    _mode_badge,
    _period_trade_scope,
    fmt_tsi,
)
from .notifier import ControlCenterNotifier
from .reader import load_readonly_snapshot
from .state import BotStateStore

log = logging.getLogger("trader.telegram.control")

MAX_SEEN_UPDATES = 2000
MAX_BANNER_FILE_IDS = 128

ALLOWED_TEXT_COMMANDS: dict[str, str] = {
    "/start": "m:home",
    "/menu": "m:home",
    "/yardim": "m:home",
    "/sinyaller": "m:sig:all:1",
    "/portfoy": "m:pf:all:1",
    "/performans": "m:perf:all",
    "/ml1": "m:ai",
    "/piyasalar": "m:mkt",
    "/stratejiler": "m:str",
    "/golge": "m:shw:1",
    "/gecmis": "m:hist:closed:1",
    "/bildirimler": "m:notif",
    "/sistem": "m:sys",
}


class ControlCenterBot:
    """Tek süreç, webhook gerektirmeyen, tamamen salt-okunur Telegram Kontrol Merkezi."""

    def __init__(
        self,
        cfg: ControlCenterConfig,
        *,
        client: TelegramClient | None = None,
        http_post: Callable | None = None,
        now_fn: Callable[[], datetime] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        snapshot_fn: Callable[[], ReadOnlySnapshot] | None = None,
    ) -> None:
        self.cfg = cfg
        self.now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self.sleep_fn = sleep_fn
        self.start_ts = self.now_fn().timestamp()
        self.client = client or TelegramClient(cfg.token, http_post=http_post, sleep=sleep_fn)
        self.state = BotStateStore(cfg.state_dir, now_fn=self.now_fn, token_for_mask=cfg.token)
        self._snapshot_fn = snapshot_fn or (lambda: load_readonly_snapshot(cfg, now_fn=self.now_fn))
        self.renderer = MenuRenderer(cfg, self.state, snapshot_fn=self._snapshot_fn)
        self.notifier = ControlCenterNotifier(cfg, self.client, self.state, now_fn=self.now_fn)
        self._seen_updates: set[int] = set()
        self._seen_updates_order: deque[int] = deque()
        self._banner_file_ids: dict[str, str] = {}

    def _remember_update(self, uid: int) -> None:
        if uid in self._seen_updates:
            return
        self._seen_updates.add(uid)
        self._seen_updates_order.append(uid)
        while len(self._seen_updates_order) > MAX_SEEN_UPDATES:
            oldest = self._seen_updates_order.popleft()
            self._seen_updates.discard(oldest)

    def _cache_photo_file_id(self, cache_key: str | None, res: Any) -> None:
        if not cache_key or not isinstance(res, Mapping):
            return
        photos = res.get("photo")
        if isinstance(photos, list) and photos:
            last = photos[-1]
            if isinstance(last, Mapping):
                fid = last.get("file_id")
                if isinstance(fid, str) and fid:
                    if cache_key in self._banner_file_ids:
                        self._banner_file_ids.pop(cache_key, None)
                    elif len(self._banner_file_ids) >= MAX_BANNER_FILE_IDS:
                        oldest_key = next(iter(self._banner_file_ids))
                        self._banner_file_ids.pop(oldest_key, None)
                    self._banner_file_ids[cache_key] = fid

    def _delete_message(self, message_id: int) -> bool:
        try:
            del_fn = getattr(self.client, "delete_message", None)
            if callable(del_fn):
                del_fn(self.cfg.chat_id, message_id)
            else:
                self.client.call("deleteMessage", {"chat_id": self.cfg.chat_id, "message_id": message_id})
            return True
        except TelegramError:
            return False

    def _send_view(self, view: ScreenView) -> None:
        if view.media_bytes:
            try:
                res = self.client.send_photo(
                    self.cfg.chat_id,
                    view.media_filename,
                    view.media_bytes,
                    caption=view.text,
                    disable_notification=True,
                    parse_mode="HTML",
                    reply_markup=view.reply_markup,
                )
                self._cache_photo_file_id(view.media_cache_key, res)
                return
            except TelegramError:
                pass
        self.client.send_message(
            self.cfg.chat_id,
            view.text,
            disable_notification=True,
            reply_markup=view.reply_markup,
            parse_mode="HTML",
        )

    def _edit_view(self, message_id: int, view: ScreenView) -> None:
        if view.media_bytes:
            cached_id = self._banner_file_ids.get(view.media_cache_key) if view.media_cache_key else None
            try:
                res = self.client.edit_message_media(
                    self.cfg.chat_id,
                    message_id,
                    filename=view.media_filename,
                    content=None if cached_id else view.media_bytes,
                    media_file_id=cached_id,
                    caption=view.text,
                    reply_markup=view.reply_markup,
                    parse_mode="HTML",
                )
                if not cached_id:
                    self._cache_photo_file_id(view.media_cache_key, res)
                return
            except TelegramError as exc:
                low = str(exc).lower()
                if "message is not modified" in low:
                    return
                if cached_id and ("wrong file identifier" in low or "file_id" in low):
                    if view.media_cache_key:
                        self._banner_file_ids.pop(view.media_cache_key, None)
                    try:
                        res = self.client.edit_message_media(
                            self.cfg.chat_id,
                            message_id,
                            filename=view.media_filename,
                            content=view.media_bytes,
                            caption=view.text,
                            reply_markup=view.reply_markup,
                            parse_mode="HTML",
                        )
                        self._cache_photo_file_id(view.media_cache_key, res)
                        return
                    except TelegramError as exc2:
                        if "message is not modified" in str(exc2).lower():
                            return
                        low = str(exc2).lower()
                if any(
                    k in low
                    for k in (
                        "there is no media",
                        "no media",
                        "can't be edited",
                        "message to edit not found",
                        "bad request",
                    )
                ):
                    try:
                        self.client.edit_message_text(
                            self.cfg.chat_id,
                            message_id,
                            view.text,
                            reply_markup=view.reply_markup,
                            parse_mode="HTML",
                        )
                        return
                    except TelegramError as exc3:
                        if "message is not modified" in str(exc3).lower():
                            return
                        self._send_view(view)
                        return
                raise

        try:
            self.client.edit_message_text(
                self.cfg.chat_id,
                message_id,
                view.text,
                reply_markup=view.reply_markup,
                parse_mode="HTML",
            )
        except TelegramError as exc:
            low = str(exc).lower()
            if "message is not modified" in low:
                return
            # Eski fotoğraf mesajından basılan butonlarda güvenli düz HTML geçişi
            if any(
                k in low
                for k in (
                    "no text in the message",
                    "there is no text",
                    "can't be edited",
                    "message to edit not found",
                    "bad request",
                )
            ):
                self._send_view(view)
                return
            raise

    def process_updates(self, updates: list[Mapping[str, Any]]) -> int:
        """Gelen güncellemeleri işler ve offset'i ilerletir. Dönen değer işlenen güncelleme sayısıdır."""
        processed = 0
        for upd in updates:
            uid = upd.get("update_id")
            if not isinstance(uid, int) or isinstance(uid, bool):
                continue
            if uid not in self._seen_updates:
                try:
                    self._handle_update(upd)
                except Exception as exc:  # noqa: BLE001
                    log.error("guncelleme hatasi: %s", mask(type(exc).__name__, self.cfg.token))
                    self.state.append_audit("error", update_id=uid, kind=type(exc).__name__)
                self._remember_update(uid)
                processed += 1
            self.state.set_offset(uid)
        return processed

    def poll_once(self) -> int:
        offset = self.state.get_offset()
        updates = self.client.get_updates(offset, timeout=self.cfg.poll_timeout_s)
        count = self.process_updates(updates)
        self.notifier.poll_signal_notifications()
        return count

    def run_forever(self, stop_fn: Callable[[], bool] | None = None) -> None:
        should_stop = stop_fn or (lambda: False)
        backoff = 2.0
        while not should_stop():
            try:
                self.poll_once()
                backoff = 2.0
            except TelegramError as exc:
                log.warning("poll hatasi: %s", mask(str(exc), self.cfg.token))
                self.sleep_fn(backoff)
                backoff = min(30.0, backoff * 2.0)
            except Exception as exc:  # noqa: BLE001
                log.warning("beklenmeyen poll hatasi: %s", mask(type(exc).__name__, self.cfg.token))
                self.sleep_fn(backoff)
                backoff = min(30.0, backoff * 2.0)

    def _handle_update(self, upd: Mapping[str, Any]) -> None:
        uid = int(upd["update_id"])
        if "callback_query" in upd:
            self._handle_callback(uid, upd.get("callback_query"))
            return
        if "message" in upd:
            self._handle_message(uid, upd.get("message"))
            return
        self.state.append_audit("ignored_update_type", update_id=uid)

    def _handle_message(self, uid: int, msg: Any) -> None:
        auth = authorize_message(
            self.cfg,
            msg,
            now_ts=self.now_fn().timestamp(),
            daemon_start_ts=self.start_ts,
        )
        if not auth.ok:
            self.state.append_audit("rejected_message", update_id=uid, reason=auth.reason)
            return

        raw_text = str(msg.get("text") or "").strip()
        cmd = raw_text.split()[0].lower() if raw_text else ""
        if "@" in cmd:
            cmd = cmd.split("@", 1)[0]

        route = ALLOWED_TEXT_COMMANDS.get(cmd)
        if route is None:
            self.state.append_audit("unknown_command", update_id=uid, cmd=cmd[:24])
            self.client.send_message(
                self.cfg.chat_id,
                "Bu bot salt-okunur kontrol merkezidir. Emir veya ayar değişikliği yapılmaz. Menüyü açmak için /start yazın.",
                disable_notification=True,
            )
            return

        view = self.renderer.render_screen(route)
        self._send_view(view)
        self.state.append_audit("command_ok", update_id=uid, cmd=cmd, route=route)

    @staticmethod
    def _chart_markup(back_label: str, back_route: str) -> dict[str, Any]:
        return {
            "inline_keyboard": [
                [
                    {"text": back_label, "callback_data": back_route},
                    {"text": "✕ Kapat", "callback_data": "a:delmsg"},
                ]
            ]
        }

    def _handle_chart_callback(self, uid: int, cb_id: str, data: str) -> None:
        snap = self._snapshot_fn()
        if data.startswith("a:chart:str:"):
            parts = data.split(":")
            if len(parts) >= 5 and parts[3] in ("shadow", "hidden"):
                tier = parts[3]
                tier_ids = snap.shadow_strategies if tier == "shadow" else snap.hidden_strategies
                if not tier_ids:
                    view = self.renderer.render_screen("m:str")
                    self._send_view(view)
                    tier_name = "Gölge" if tier == "shadow" else "Arşiv"
                    self.client.answer_callback_query(
                        cb_id, f"{tier_name} katmanı yapılandırılmıyor; paper strateji listesi açıldı."
                    )
                    self.state.append_audit("chart_callback", update_id=uid, route=data, ok=False)
                    return

        # Eski ML1 grafik rotaları (a:chart:ml1 / a:chart:ai) temiz HTML metne güvenli döner
        if data in ("a:chart:ml1", "a:chart:ai"):
            ai_view = self.renderer.render_screen("m:ai")
            self.client.send_message(
                self.cfg.chat_id,
                ai_view.text,
                disable_notification=True,
                parse_mode="HTML",
                reply_markup=self._chart_markup("← ML1", "m:ai"),
            )
            if cb_id:
                self.client.answer_callback_query(cb_id, "ML1 özeti metin olarak açıldı.")
            self.state.append_audit("chart_callback", update_id=uid, route=data, ok=True)
            return

        png: bytes | None = None
        filename = "kart.png"
        caption = ""
        empty_msg = "Görsel grafik için yeterli veri yok."
        reply_markup: dict[str, Any] | None = None

        if data == "a:chart:perf" or data.startswith("a:chart:perf:"):
            parts = data.split(":")
            raw_period = parts[3] if len(parts) >= 4 else "all"
            period = raw_period if raw_period in PERIOD_LABELS else "all"
            period_label = PERIOD_LABELS[period]

            scope = _period_trade_scope(snap, period)
            r_vals = list(scope["r_values"])
            perf_data = snap.performance_by_period.get(period)

            date_range = scope["date_range"]
            if not date_range and isinstance(perf_data, Mapping):
                date_range = perf_data.get("date_range") or _format_date_range_tr(
                    perf_data.get("date_start"), perf_data.get("date_end")
                )

            strat_count = scope["strategy_count"]
            if strat_count is None and isinstance(perf_data, Mapping):
                raw_sc = perf_data.get("strategy_count")
                if isinstance(raw_sc, int) and raw_sc > 0:
                    strat_count = raw_sc

            hist_trunc = bool(
                snap.closed_trades_truncated
                or (isinstance(perf_data, Mapping) and perf_data.get("history_truncated"))
            )
            hist_limit = (
                (perf_data.get("history_limit") if isinstance(perf_data, Mapping) else None)
                or snap.closed_trades_limit
            )
            total_avail = (
                (perf_data.get("total_available") if isinstance(perf_data, Mapping) else None)
                or snap.closed_trades_total
            )

            if r_vals:
                png = render_performance_card_png(
                    period_label=period_label,
                    perf_data=perf_data,
                    r_values=r_vals,
                    mode_badge=_mode_badge(snap),
                    date_range=date_range,
                    strategy_count=strat_count,
                    history_truncated=hist_trunc,
                    history_limit=hist_limit,
                    total_available=total_avail,
                )
            filename = "performans_r_egrisi.png" if period == "all" else f"performans_{period}_r_egrisi.png"
            scope_part = f", {strat_count} strateji" if strat_count else ""
            range_part = f" · {html.escape(str(date_range))}" if date_range else ""
            trunc_part = ""
            if hist_trunc:
                if hist_limit and total_avail:
                    trunc_part = f" · Sınırlı geçmiş: son {hist_limit}/{total_avail}"
                elif hist_limit:
                    trunc_part = f" · Sınırlı geçmiş: son {hist_limit}"
                else:
                    trunc_part = " · Sınırlı geçmiş"
            caption = (
                f"📈 <b>Kümülatif R + Drawdown · {html.escape(period_label)}</b> "
                f"(<code>n={len(r_vals)}</code> kapanan işlem{scope_part}{range_part}{trunc_part} · Risk birimi)"
            )
            empty_msg = f"{period_label} için grafik üretilecek kapanan işlem yok."
            reply_markup = self._chart_markup(f"← Performans ({period_label})", f"m:perf:{period}")

        elif data == "a:chart:rank":
            sids = list(snap.main_strategies) + list(snap.shadow_strategies) + list(snap.hidden_strategies)
            png = render_strategy_ranking_png(
                snap.strategy_details,
                strategy_ids=sids or None,
                display_names=snap.strategy_display_names,
                mode_badge=_mode_badge(snap),
            )
            filename = "strateji_eleme_panosu.png"
            caption = "📊 <b>Eleme Panosu · Strateji Karşılaştırması</b> · <i>Soluk çubuklar: n &lt; 30 (erken örneklem)</i>"
            empty_msg = "Eleme panosu için kapanan işlemli strateji verisi yok."
            reply_markup = self._chart_markup("← Stratejiler", "m:str")

        elif data == "a:chart:mktcontrib" or data.startswith("a:chart:mktcontrib:") or data == "a:chart:mkt":
            parts = data.split(":")
            raw_period = parts[3] if (data.startswith("a:chart:mktcontrib:") and len(parts) >= 4) else "all"
            period = raw_period if raw_period in PERIOD_LABELS else "all"
            period_label = PERIOD_LABELS[period]
            perf_data = snap.performance_by_period.get(period) if isinstance(snap.performance_by_period, Mapping) else None
            by_market = perf_data.get("by_market") if isinstance(perf_data, Mapping) else None
            png = render_market_contribution_png(
                by_market=by_market,
                market_details=snap.market_details,
                market_targets=snap.market_targets,
                market_connected=snap.market_connected,
                period_label=period_label,
                mode_badge=_mode_badge(snap),
            )
            filename = "piyasa_katki_grafigi.png"
            caption = (
                f"🌐 <b>4 Piyasa Katkı Grafiği · {html.escape(period_label)}</b> · "
                f"<code>{html.escape(str(fmt_tsi(snap.last_scan_at)))}</code>"
            )
            empty_msg = "Görsel grafik üretilemedi (sunucuda Pillow veya TTF font eksik)."
            back_route = f"m:perf:{period}" if data.startswith("a:chart:mktcontrib:") else "m:mkt"
            back_lbl = f"← Performans ({period_label})" if data.startswith("a:chart:mktcontrib:") else "← Piyasalar"
            reply_markup = self._chart_markup(back_lbl, back_route)

        elif data.startswith("a:chart:str:"):
            parts = data.split(":")
            if len(parts) >= 5 and parts[3] in TIER_TITLES:
                tier = parts[3]
                sid = parts[4].strip().upper()
                detail_page = max(1, int(parts[5])) if len(parts) >= 6 and parts[5].isdigit() else 1
                list_page = max(1, int(parts[6])) if len(parts) >= 7 and parts[6].isdigit() else 1
                tier_label = TIER_TITLES[tier][0]
                det = snap.strategy_details.get(sid) or {}
                png = render_strategy_card_png(tier_label, sid, det, mode_badge=_mode_badge(snap))
                filename = f"strateji_{sid.lower()}_karti.png"
                caption = f"🧪 <b>Strateji Grafiği · {html.escape(sid)}</b> ({html.escape(tier_label)})"
                empty_msg = "Grafik üretilemedi (yeterli veri veya font/Pillow yok)."
                reply_markup = self._chart_markup(
                    f"← {sid} Detayı", f"m:strd:{tier}:{sid}:{detail_page}:{list_page}"
                )

        if png is None:
            if cb_id:
                self.client.answer_callback_query(cb_id, empty_msg)
        else:
            self.client.send_photo(
                self.cfg.chat_id,
                filename,
                png,
                caption=caption,
                disable_notification=True,
                parse_mode="HTML",
                reply_markup=reply_markup,
            )
            if cb_id:
                self.client.answer_callback_query(cb_id, "Grafik gönderildi.")
        self.state.append_audit("chart_callback", update_id=uid, route=data, ok=png is not None)

    def _handle_callback(self, uid: int, cb: Any) -> None:
        auth = authorize_callback(
            self.cfg,
            cb,
            now_ts=self.now_fn().timestamp(),
            min_message_ts=self.start_ts - self.cfg.max_callback_age_s,
        )
        if not auth.ok:
            self.state.append_audit("rejected_callback", update_id=uid, reason=auth.reason)
            if isinstance(cb, Mapping) and auth.reason in ("stale_button", "expired_session_button"):
                cb_id = cb.get("id")
                if isinstance(cb_id, str) and cb_id:
                    try:
                        self.client.answer_callback_query(
                            cb_id, "Bu butonun süresi doldu. /start ile menüyü yenileyin."
                        )
                    except TelegramError:
                        pass
            return

        cb_id = str(cb.get("id") or "")
        data = str(cb.get("data") or "").strip()
        msg = cb.get("message") or {}
        message_id = msg.get("message_id")

        if data == "a:delmsg":
            deleted = False
            if isinstance(message_id, int) and not isinstance(message_id, bool):
                deleted = self._delete_message(message_id)
            if cb_id:
                self.client.answer_callback_query(cb_id, "Kapatıldı." if deleted else "Mesaj kapatılamadı.")
            self.state.append_audit("delete_msg", update_id=uid, ok=deleted)
            return

        if data.startswith("a:chart:"):
            self._handle_chart_callback(uid, cb_id, data)
            return

        view = self.renderer.render_screen(data)
        if isinstance(message_id, int) and not isinstance(message_id, bool):
            self._edit_view(message_id, view)
        if cb_id:
            self.client.answer_callback_query(cb_id, view.toast)
        self.state.append_audit("callback_ok", update_id=uid, route=data)
