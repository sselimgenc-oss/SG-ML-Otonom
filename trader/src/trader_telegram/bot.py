"""Telegram Kontrol Merkezi long-polling bot çekirdeği (salt-okunur, tek sabit fotoğraf mesajı)."""
from __future__ import annotations

import html

import logging
import time
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from typing import Any

from trader_core.telegram import TelegramClient, TelegramError, mask

from .auth import authorize_callback, authorize_message
from .charts import (
    render_cumulative_r_png,
    render_markets_card_png,
    render_ml1_card_png,
    render_strategy_card_png,
)
from .config import ControlCenterConfig
from .menus import TIER_TITLES, MenuRenderer, ReadOnlySnapshot, ScreenView, fmt_tsi
from .notifier import ControlCenterNotifier
from .reader import load_readonly_snapshot
from .state import BotStateStore

log = logging.getLogger("trader.telegram.control")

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
        # Sabit 960x92 başlık şeritleri için Telegram file_id önbelleği (anında geçiş)
        self._banner_file_ids: dict[str, str] = {}

    def _cache_photo_file_id(self, cache_key: str | None, res: Any) -> None:
        if not cache_key or not isinstance(res, Mapping):
            return
        photos = res.get("photo")
        if isinstance(photos, list) and photos:
            last = photos[-1]
            if isinstance(last, Mapping):
                fid = last.get("file_id")
                if isinstance(fid, str) and fid:
                    self._banner_file_ids[cache_key] = fid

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
                # Eski metin-tabanlı mesajdan basılan butonlarda güvenli geçiş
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
            if "message is not modified" not in str(exc).lower():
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
                self._seen_updates.add(uid)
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

    def _handle_chart_callback(self, uid: int, cb_id: str, data: str) -> None:
        snap = self._snapshot_fn()
        png: bytes | None = None
        filename = "kart.png"
        caption = ""
        empty_msg = "Görsel kart için yeterli veri yok."

        if data == "a:chart:perf":
            r_vals = [
                float(t["r_multiple"])
                for t in reversed(snap.closed_trades)
                if isinstance(t.get("r_multiple"), (int, float))
            ]
            perf_all = snap.performance_by_period.get("all")
            png = render_cumulative_r_png(
                r_vals,
                title="Kümülatif R Performans Kartı",
                subtitle=f"10 Ana Strateji · {len(r_vals)} kapanan işlem · {fmt_tsi(snap.last_scan_at)}",
                stats=perf_all,
            )
            filename = "performans_r_egrisi.png"
            caption = f"📈 <b>Kümülatif R Performans Kartı</b> (<code>n={len(r_vals)}</code> kapanan ana işlem)"
            empty_msg = "Grafik için en az 2 kapanan işlem gerekir."
        elif data == "a:chart:ai":
            png = render_ml1_card_png(snap.ml1_summary)
            filename = "ml1_kalibrasyon_karti.png"
            caption = "🧠 <b>Yapay Zekâ (ML1) Görsel Kartı</b> · <i>Sıralama puanıdır, kazanma olasılığı değildir.</i>"
            empty_msg = "Görsel kart için sunucuda Pillow (PIL) paketi gerekir."
        elif data == "a:chart:mkt":
            png = render_markets_card_png(
                snap.market_targets,
                snap.market_connected,
                snap.market_notes,
                snap.risk_pct_by_market,
                last_scan_str=fmt_tsi(snap.last_scan_at),
            )
            filename = "piyasalar_saglik_karti.png"
            caption = f"🌐 <b>Piyasalar ve Veri Sağlığı</b> · <code>{html.escape(str(fmt_tsi(snap.last_scan_at)))}</code>"
            empty_msg = "Görsel kart için sunucuda Pillow (PIL) paketi gerekir."
        elif data.startswith("a:chart:str:"):
            parts = data.split(":")
            if len(parts) >= 5 and parts[3] in TIER_TITLES:
                tier = parts[3]
                sid = parts[4].strip().upper()
                tier_label = TIER_TITLES[tier][0]
                det = snap.strategy_details.get(sid) or {}
                png = render_strategy_card_png(tier_label, sid, det)
                filename = f"strateji_{sid.lower()}_karti.png"
                caption = f"🧪 <b>Strateji Kartı · {html.escape(sid)}</b> ({html.escape(tier_label)})"
                empty_msg = "Grafik için yeterli işlem veya Pillow paketi bulunamadı."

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
            )
            if cb_id:
                self.client.answer_callback_query(cb_id, "Görsel kart gönderildi.")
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

        if data.startswith("a:chart:"):
            self._handle_chart_callback(uid, cb_id, data)
            return

        view = self.renderer.render_screen(data)
        if isinstance(message_id, int) and not isinstance(message_id, bool):
            self._edit_view(message_id, view)
        if cb_id:
            self.client.answer_callback_query(cb_id, view.toast)
        self.state.append_audit("callback_ok", update_id=uid, route=data)
