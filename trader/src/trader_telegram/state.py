"""Botun kendi ayrı yazılabilir durum deposu (/var/lib/trader-telegram/).

Motor veritabanlarına ve salt-okunur kopya dizinine asla yazmaz.
Yalnızca offset, bildirim tercihleri, favoriler, bildirim yüksek-su işareti ve maskeli denetim kaydı tutar.
"""
from __future__ import annotations

import json
import os
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from trader_core.telegram import atomic_write_json, mask

DEFAULT_NOTIFICATION_PREFS: dict[str, bool] = {
    "signals": True,
    "stop_target": True,
    "closes": True,
    "daily_summary": True,
    "weekly_summary": True,
    "system_alerts": True,
}


class BotStateStore:
    """Atomik dosya tabanlı durum deposu (saf Python stdlib)."""

    def __init__(
        self,
        state_dir: Path | str,
        *,
        now_fn: Callable[[], datetime] | None = None,
        token_for_mask: str | None = None,
    ) -> None:
        self.root = Path(state_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        self._now = now_fn or (lambda: datetime.now(timezone.utc))
        self._token = token_for_mask
        self._offset_path = self.root / "offset.json"
        self._prefs_path = self.root / "prefs.json"
        self._favorites_path = self.root / "favorites.json"
        self._watermark_path = self.root / "watermark.json"
        self._audit_path = self.root / "audit.jsonl"

    def _read_json(self, path: Path) -> dict[str, Any]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    # -- Telegram update offset ---------------------------------------------
    def get_offset(self) -> int | None:
        val = self._read_json(self._offset_path).get("offset")
        return val if isinstance(val, int) and not isinstance(val, bool) else None

    def set_offset(self, update_id: int) -> None:
        atomic_write_json(self._offset_path, {"offset": int(update_id) + 1})

    # -- Bildirim tercihleri ------------------------------------------------
    def get_prefs(self) -> dict[str, bool]:
        raw = self._read_json(self._prefs_path)
        prefs = dict(DEFAULT_NOTIFICATION_PREFS)
        for key in DEFAULT_NOTIFICATION_PREFS:
            if isinstance(raw.get(key), bool):
                prefs[key] = raw[key]
        return prefs

    def toggle_pref(self, key: str) -> dict[str, bool]:
        if key not in DEFAULT_NOTIFICATION_PREFS:
            raise ValueError(f"Bilinmeyen bildirim tercihi: {key}")
        prefs = self.get_prefs()
        prefs[key] = not prefs[key]
        atomic_write_json(self._prefs_path, prefs)
        return prefs

    # -- Favori enstrümanlar ------------------------------------------------
    def get_favorites(self) -> list[str]:
        raw = self._read_json(self._favorites_path).get("items")
        if not isinstance(raw, list):
            return []
        return sorted({str(x).strip().upper() for x in raw if str(x).strip()})

    def toggle_favorite(self, symbol: str) -> tuple[bool, list[str]]:
        sym = symbol.strip().upper()
        if not sym:
            raise ValueError("Boş enstrüman kodu")
        favs = set(self.get_favorites())
        if sym in favs:
            favs.remove(sym)
            added = False
        else:
            favs.add(sym)
            added = True
        ordered = sorted(favs)
        atomic_write_json(self._favorites_path, {"items": ordered})
        return added, ordered

    # -- Bildirim geçmişi / watermark (12D hazırlığı) -----------------------
    def get_watermark(self) -> dict[str, Any]:
        raw = self._read_json(self._watermark_path)
        seen = raw.get("seen_ids")
        return {
            "initialized": bool(raw.get("initialized", False)),
            "byte_offset": int(raw.get("byte_offset", 0) or 0),
            "seen_ids": list(seen) if isinstance(seen, list) else [],
        }

    def save_watermark(self, *, byte_offset: int, seen_ids: list[str], initialized: bool = True) -> None:
        # Son 2000 olay kimliğini tut (hafif bellek/disk)
        trimmed = list(dict.fromkeys(str(x) for x in seen_ids if x))[-2000:]
        atomic_write_json(
            self._watermark_path,
            {
                "initialized": bool(initialized),
                "byte_offset": max(0, int(byte_offset)),
                "seen_ids": trimmed,
                "updated_at_utc": self._now().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        )

    # -- Maskeli denetim günlüğü --------------------------------------------
    def append_audit(self, event: str, **fields: Any) -> None:
        rec: dict[str, Any] = {
            "ts_utc": self._now().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "event": str(event),
        }
        for k, v in fields.items():
            rec[str(k)] = mask(v, self._token) if isinstance(v, str) else v
        line = json.dumps(rec, ensure_ascii=False) + "\n"
        with open(self._audit_path, "a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
