"""GÖREV-12D bildirim motoru, ilk açılış geçmiş atlama, tekrar koruma ve PNG grafik testleri."""
from __future__ import annotations
from dataclasses import replace

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from trader_telegram.bot import ControlCenterBot
from trader_telegram.charts import render_cumulative_r_png
from trader_telegram.config import ControlCenterConfig
from trader_telegram.menus import ReadOnlySnapshot
from trader_telegram.notifier import build_periodic_summary

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[1]


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any], Any]] = []
        self._seq = 500

    def __call__(self, url: str, json: Any = None, timeout: Any = None, files: Any = None):
        method = url.rsplit("/", 1)[-1]
        self.calls.append((method, dict(json or {}), files))
        if method in ("sendMessage", "sendDocument", "sendPhoto"):
            self._seq += 1
            return 200, {"ok": True, "result": {"message_id": self._seq}}
        if method == "getUpdates":
            return 200, {"ok": True, "result": []}
        return 200, {"ok": True, "result": True}


def _cfg(tmp_path: Path) -> ControlCenterConfig:
    data_dir = tmp_path / "ro_data"
    state_dir = tmp_path / "bot_state"
    data_dir.mkdir(parents=True, exist_ok=True)
    return ControlCenterConfig(
        token="123456:FAKE_12D_TOKEN",
        chat_id=900111222,
        user_id=900111222,
        data_dir=data_dir,
        state_dir=state_dir,
        strategies_path=REPO_TRADER / "config" / "paper_strategies.json",
        universe_path=REPO_TRADER / "config" / "universe.production.json",
    )


def _sig_rec(
    gid: str,
    symbol: str,
    strategies: list[str],
    now: datetime,
    *,
    expired: bool = False,
) -> dict[str, Any]:
    exp = now - timedelta(hours=1) if expired else now + timedelta(hours=3)
    return {
        "group_id": gid,
        "instrument_id": f"BINANCE:{symbol}:SPOT",
        "market": "crypto",
        "decision_ts": (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "short_strategy_ids": strategies,
        "ml1_skor": 0.66,
        "payload": {
            "direction": "long",
            "timeframe": "4h",
            "signal_close": 95000.0,
            "initial_stop": 93000.0,
            "exit_policy": "EX-D",
            "timestamps": {"expiry_ts": exp.strftime("%Y-%m-%dT%H:%M:%SZ")},
        },
    }


def test_initial_startup_skips_existing_history_and_dedups_across_restart(tmp_path: Path):
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    cfg = _cfg(tmp_path)
    notif_path = cfg.data_dir / "notifications_main.jsonl"

    # Başlangıçta dosyada 3 geçmiş kayıt var
    old_lines = [
        json.dumps(_sig_rec(f"OLD-{i}", "BTCUSDT", ["C10"], now))
        for i in range(1, 4)
    ]
    notif_path.write_text("\n".join(old_lines) + "\n", encoding="utf-8")

    sp = tmp_path / "notify_test_strat.json"
    sp.write_text(json.dumps({"tiers": {"main": {"notify": True, "strategies": ["C10", "C14", "C16", "C20", "C08"]}}}), encoding="utf-8")
    cfg = replace(cfg, strategies_path=sp)
    tr1 = FakeTransport()
    bot1 = ControlCenterBot(cfg, http_post=tr1, now_fn=lambda: now)
    assert bot1.notifier.poll_signal_notifications() == 0
    assert [c for c in tr1.calls if c[0] == "sendMessage"] == []

    # Yeni 1 Ana (C10+C14), 1 Gölge (S03A), 1 Gizli (S01A), 1 süresi dolmuş Ana ekle
    new_lines = [
        json.dumps(_sig_rec("NEW-MAIN-1", "ETHUSDT", ["C10", "C14"], now)),
        json.dumps(_sig_rec("NEW-SHADOW", "SOLUSDT", ["S03A"], now)),
        json.dumps(_sig_rec("NEW-HIDDEN", "ADAUSDT", ["S01A"], now)),
        json.dumps(_sig_rec("NEW-EXPIRED", "AVAXUSDT", ["C20"], now, expired=True)),
    ]
    with open(notif_path, "a", encoding="utf-8") as fh:
        fh.write("\n".join(new_lines) + "\n")

    sent = bot1.notifier.poll_signal_notifications()
    assert sent == 1
    msgs = [c[1]["text"] for c in tr1.calls if c[0] == "sendMessage"]
    assert len(msgs) == 1
    assert "ETHUSDT" in msgs[0]
    assert "C10 + C14" in msgs[0]
    assert "birleştirildi" in msgs[0]
    assert "kazanma olasılığı" not in msgs[0].lower()

    # Yeniden başlatma + dosya baştan yazılsa bile aynı kayıtlar tekrar gönderilmez
    notif_path.write_text("\n".join(old_lines + new_lines) + "\n", encoding="utf-8")
    tr2 = FakeTransport()
    bot2 = ControlCenterBot(cfg, http_post=tr2, now_fn=lambda: now)
    assert bot2.notifier.poll_signal_notifications() == 0
    assert [c for c in tr2.calls if c[0] == "sendMessage"] == []


def test_signal_pref_disabled_suppresses_delivery(tmp_path: Path):
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    cfg = _cfg(tmp_path)
    notif_path = cfg.data_dir / "notifications_main.jsonl"
    notif_path.write_text("", encoding="utf-8")

    tr = FakeTransport()
    bot = ControlCenterBot(cfg, http_post=tr, now_fn=lambda: now)
    bot.notifier.poll_signal_notifications()  # watermark init
    bot.state.toggle_pref("signals")  # kapat

    notif_path.write_text(json.dumps(_sig_rec("NEW-OFF", "BTCUSDT", ["C08"], now)) + "\n", encoding="utf-8")
    assert bot.notifier.poll_signal_notifications() == 0
    assert [c for c in tr.calls if c[0] == "sendMessage"] == []


def test_periodic_summary_and_png_chart_generation(tmp_path: Path):
    now = datetime(2026, 12, 15, 18, 0, tzinfo=UTC)
    snap = ReadOnlySnapshot(
        generated_at=now,
        closed_trades=({"r_multiple": 1.5}, {"r_multiple": -1.0}, {"r_multiple": 2.0}),
        performance_by_period={
            "day": {"n": 3, "win_rate": 66.7, "total_r": 2.5, "avg_r": 0.83, "profit_factor": 3.5, "skipped_count": 2},
            "week": {"n": 3, "win_rate": 66.7, "total_r": 2.5, "avg_r": 0.83, "profit_factor": 3.5, "skipped_count": 2},
        },
    )
    daily_txt = build_periodic_summary(snap, period="day")
    assert "Günlük Paper Özeti" in daily_txt
    assert "yapılandırılmış ana paper stratejiler" in daily_txt.lower()
    assert "+2.50 R" in daily_txt

    # Saf Python stdlib PNG üretimi
    assert render_cumulative_r_png([1.0]) is None
    png = render_cumulative_r_png([1.5, -1.0, 2.0, 0.5])
    assert png is not None
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png) > 100

    # Bot üzerinden grafik callback testi
    cfg = _cfg(tmp_path)
    tr = FakeTransport()
    bot = ControlCenterBot(cfg, http_post=tr, now_fn=lambda: now, snapshot_fn=lambda: snap)
    ts = int(now.timestamp())
    bot.process_updates(
        [
            {
                "update_id": 1,
                "callback_query": {
                    "id": "cb-chart",
                    "data": "a:chart:perf",
                    "from": {"id": cfg.user_id, "is_bot": False},
                    "message": {
                        "message_id": 10,
                        "date": ts,
                        "chat": {"id": cfg.chat_id, "type": "private"},
                    },
                },
            }
        ]
    )
    photo_calls = [c for c in tr.calls if c[0] == "sendPhoto"]
    assert len(photo_calls) == 1
    assert photo_calls[0][2]["photo"][0] == "performans_r_egrisi.png"
    assert photo_calls[0][2]["photo"][1].startswith(b"\x89PNG\r\n\x1a\n")
