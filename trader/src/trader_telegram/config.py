"""Telegram Kontrol Merkezi yapılandırması (fail-closed, salt-okunur ayrım)."""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class ConfigError(ValueError):
    """Eksik veya güvensiz yapılandırma hatası."""


def _parse_positive_int(raw: str | None) -> int | None:
    if raw is None:
        return None
    s = raw.strip()
    if not s or not s.isdigit():
        return None
    val = int(s)
    return val if val > 0 else None


def _is_same_or_subpath(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


@dataclass(frozen=True)
class ControlCenterConfig:
    """Bot yapılandırması. Eksik token, chat_id veya user_id durumunda bot açılmaz."""

    token: str
    chat_id: int
    user_id: int
    data_dir: Path
    state_dir: Path
    strategies_path: Path
    universe_path: Path
    poll_timeout_s: int = 30
    max_command_age_s: int = 120
    max_callback_age_s: int = 86400

    def __post_init__(self) -> None:
        if not self.token or not self.token.strip():
            raise ConfigError("TELEGRAM_BOT_TOKEN zorunludur")
        if isinstance(self.chat_id, bool) or not isinstance(self.chat_id, int) or self.chat_id <= 0:
            raise ConfigError("TELEGRAM_CHAT_ID pozitif tam sayı (özel sohbet) olmalıdır")
        if isinstance(self.user_id, bool) or not isinstance(self.user_id, int) or self.user_id <= 0:
            raise ConfigError("TELEGRAM_USER_ID pozitif tam sayı olmalıdır")
        if _is_same_or_subpath(self.state_dir, self.data_dir) or _is_same_or_subpath(
            self.data_dir, self.state_dir
        ):
            raise ConfigError("state_dir ve data_dir birbirinden tamamen ayrı olmalıdır")

    @classmethod
    def from_env(
        cls,
        env: Mapping[str, str] | None = None,
        *,
        repo_trader_dir: Path | None = None,
    ) -> "ControlCenterConfig | None":
        """Ortam değişkenlerinden yapılandırma üretir; eksik/geçersiz ayarda None döner (fail-closed)."""
        src = os.environ if env is None else env
        token = (src.get("TELEGRAM_BOT_TOKEN") or "").strip()
        chat_id = _parse_positive_int(src.get("TELEGRAM_CHAT_ID"))
        user_id = _parse_positive_int(src.get("TELEGRAM_USER_ID"))
        if not token or chat_id is None or user_id is None:
            return None

        root = repo_trader_dir or Path(__file__).resolve().parents[2]
        data_dir = Path((src.get("TELEGRAM_DATA_DIR") or "/var/lib/trader-panel/learner").strip())
        state_dir = Path((src.get("TELEGRAM_STATE_DIR") or "/var/lib/trader-telegram").strip())
        strategies_path = Path(
            (src.get("PAPER_STRATEGIES_PATH") or str(root / "config" / "paper_strategies.json")).strip()
        )
        universe_path = Path(
            (src.get("UNIVERSE_PATH") or str(root / "config" / "universe.production.json")).strip()
        )

        try:
            return cls(
                token=token,
                chat_id=chat_id,
                user_id=user_id,
                data_dir=data_dir,
                state_dir=state_dir,
                strategies_path=strategies_path,
                universe_path=universe_path,
            )
        except ConfigError:
            return None
