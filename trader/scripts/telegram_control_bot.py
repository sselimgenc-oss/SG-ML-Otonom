#!/usr/bin/env python3
"""SG-ML-Otonom Telegram Kontrol Merkezi çalıştırıcısı (salt-okunur, long polling).

Kullanım:
  python3 trader/scripts/telegram_control_bot.py run
  python3 trader/scripts/telegram_control_bot.py --once
"""
from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SRC = _HERE.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from trader_core import proc_guard  # noqa: E402
from trader_core.telegram import mask  # noqa: E402
from trader_telegram.bot import ControlCenterBot  # noqa: E402
from trader_telegram.config import ControlCenterConfig  # noqa: E402

EXIT_OK = 0
EXIT_CONFIG = 1


def main(argv: list[str] | None = None, *, env: dict[str, str] | None = None, http_post=None) -> int:
    parser = argparse.ArgumentParser(prog="telegram_control_bot.py")
    parser.add_argument("mode", nargs="?", choices=("run", "once"), default="run")
    args = parser.parse_args(argv)

    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("urllib3").setLevel(logging.INFO)
    proc_guard.set_nondumpable()

    cfg = ControlCenterConfig.from_env(os.environ if env is None else env, repo_trader_dir=_HERE.parent)
    if cfg is None:
        print(
            "telegram_control_bot: eksik veya geçersiz ayar "
            "(TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_USER_ID zorunludur).",
            file=sys.stderr,
        )
        return EXIT_CONFIG

    try:
        bot = ControlCenterBot(cfg, http_post=http_post)
        if args.mode == "once":
            bot.poll_once()
            return EXIT_OK

        stop_flag = {"stop": False}
        signal.signal(signal.SIGTERM, lambda *_: stop_flag.update(stop=True))
        signal.signal(signal.SIGINT, lambda *_: stop_flag.update(stop=True))
        bot.run_forever(stop_fn=lambda: stop_flag["stop"])
        return EXIT_OK
    except Exception as exc:  # noqa: BLE001
        print(f"telegram_control_bot: hata: {mask(type(exc).__name__, cfg.token)}", file=sys.stderr)
        return EXIT_CONFIG


if __name__ == "__main__":
    sys.exit(main())
