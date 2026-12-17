"""32 Strateji Canlı Sanal İşlem Takipçisi + Telegram Tekil Strateji Takibi Testleri."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from trader_engine.errors import LiveExecutionDisabledError
from trader_telegram.config import ControlCenterConfig
from trader_telegram.menus import MenuRenderer
from trader_telegram.notifier import ControlCenterNotifier
from trader_telegram.reader import load_readonly_snapshot
from trader_telegram.state import BotStateStore

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[1]


def _load_tracker():
    scripts_dir = REPO_TRADER / "scripts"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    spec = importlib.util.spec_from_file_location("live_paper_tracker", scripts_dir / "live_paper_tracker.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["live_paper_tracker"] = mod
    spec.loader.exec_module(mod)
    return mod


def _create_paper_bars_db(db_path: Path, *, instrument_id: str, start: datetime, n_4h: int = 220, n_1d: int = 60, drop_last: bool = False) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    try:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS market_bars (
                instrument_id TEXT NOT NULL,
                provider TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                open_ts TEXT NOT NULL,
                close_ts TEXT NOT NULL,
                available_ts TEXT NOT NULL,
                open REAL NOT NULL,
                high REAL NOT NULL,
                low REAL NOT NULL,
                close REAL NOT NULL,
                volume REAL NOT NULL,
                currency TEXT NOT NULL,
                adjustment_type TEXT NOT NULL,
                is_complete INTEGER NOT NULL,
                PRIMARY KEY (instrument_id, timeframe, open_ts)
            )
            """
        )
        rows = []
        # 4H barları
        for i in range(n_4h):
            ots = start + timedelta(hours=4 * i)
            cts = ots + timedelta(hours=4)
            px = 100.0 + i * 0.1
            hi = px + 1.0
            lo = px - 1.0
            cl = px + 0.5
            if drop_last and i == n_4h - 1:
                # Stop-loss tetikleyen sert düşüş barı
                lo = 80.0
                cl = 85.0
                hi = px
            rows.append(
                (
                    instrument_id, "binance", "4h",
                    ots.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    cts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    cts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    px, hi, lo, cl, 1000.0, "USDT", "raw", 1,
                )
            )
        # 1D HTF barları
        d_start = start - timedelta(days=20)
        for i in range(n_1d):
            ots = d_start + timedelta(days=i)
            cts = ots + timedelta(days=1)
            px = 100.0 + i * 0.2
            rows.append(
                (
                    instrument_id, "binance", "1d",
                    ots.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    cts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    cts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    px, px + 2.0, px - 2.0, px + 1.0, 5000.0, "USDT", "raw", 1,
                )
            )
        with con:
            con.executemany(
                "INSERT OR REPLACE INTO market_bars VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
    finally:
        con.close()


class _FakeTelegramClient:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def send_message(self, chat_id: int, text: str, **kwargs: Any) -> dict[str, Any]:
        self.sent.append({"chat_id": chat_id, "text": text, **kwargs})
        return {"ok": True}


def test_live_paper_tracker_blocks_live_mode_and_research_db(tmp_path: Path):
    tracker = _load_tracker()
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)

    with pytest.raises(LiveExecutionDisabledError):
        tracker.run_live_paper_step(
            bars_db_path=tmp_path / "paper_live_bars.sqlite",
            universe_path=REPO_TRADER / "config" / "universe.production.json",
            paper_strategies_path=REPO_TRADER / "config" / "paper_strategies.json",
            learner_dir=tmp_path / "learner",
            markets=("crypto",),
            now_utc=now,
            mode="live",
        )

    with pytest.raises(ValueError, match="faz_d_bars.sqlite"):
        tracker.run_live_paper_step(
            bars_db_path=tmp_path / "faz_d_bars.sqlite",
            universe_path=REPO_TRADER / "config" / "universe.production.json",
            paper_strategies_path=REPO_TRADER / "config" / "paper_strategies.json",
            learner_dir=tmp_path / "learner",
            markets=("crypto",),
            now_utc=now,
            mode="paper",
        )


def test_32_strategy_open_close_isolation_and_telegram_tracking(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    tracker = _load_tracker()
    bars_db = tmp_path / "paper_live_bars.sqlite"
    learner_dir = tmp_path / "learner"
    state_dir = tmp_path / "tg_state"
    start = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    inst_id = "BINANCE:BTCUSDT:SPOT"

    _create_paper_bars_db(bars_db, instrument_id=inst_id, start=start, n_4h=220, n_1d=60, drop_last=False)
    bar_219_close = start + timedelta(hours=4 * 220)

    # 1. adım: Aynı barda 3 katmandan 1'er sinyal gelsin (Main=C10, Shadow=S03A, Hidden=S01A)
    def _fake_scan_open(**kwargs):
        meta = kwargs["meta"]
        if meta.instrument_id != inst_id:
            return []
        ltf_bars = kwargs["ltf_bars"]
        b = ltf_bars[-1]
        return [
            {
                "signal_id": f"C10_TEST|{inst_id}|4h|{b.close_ts.strftime('%Y-%m-%dT%H:%M:%SZ')}|long",
                "bar_index": len(ltf_bars) - 1,
                "instrument_id": inst_id,
                "strategy_id": "C10_VOLATILITY_SQUEEZE",
                "short_strategy_id": "C10",
                "timeframe": "4h",
                "direction": "long",
                "decision_ts": b.close_ts,
                "entry_price": float(b.close),
                "initial_stop": float(b.close) - 5.0,
                "entry_atr": 2.0,
                "stop_dist_atr": 2.5,
                "breakout_level": None,
                "retest_bars_waited": None,
            },
            {
                "signal_id": f"S03A|{inst_id}|4h|{b.close_ts.strftime('%Y-%m-%dT%H:%M:%SZ')}|long",
                "bar_index": len(ltf_bars) - 1,
                "instrument_id": inst_id,
                "strategy_id": "S03A",
                "short_strategy_id": "S03A",
                "timeframe": "4h",
                "direction": "long",
                "decision_ts": b.close_ts,
                "entry_price": float(b.close),
                "initial_stop": float(b.close) - 5.0,
                "entry_atr": 2.0,
                "stop_dist_atr": 2.5,
                "breakout_level": None,
                "retest_bars_waited": None,
            },
            {
                "signal_id": f"S01A|{inst_id}|4h|{b.close_ts.strftime('%Y-%m-%dT%H:%M:%SZ')}|long",
                "bar_index": len(ltf_bars) - 1,
                "instrument_id": inst_id,
                "strategy_id": "S01A",
                "short_strategy_id": "S01A",
                "timeframe": "4h",
                "direction": "long",
                "decision_ts": b.close_ts,
                "entry_price": float(b.close),
                "initial_stop": float(b.close) - 5.0,
                "entry_atr": 2.0,
                "stop_dist_atr": 2.5,
                "breakout_level": None,
                "retest_bars_waited": None,
            },
        ]

    monkeypatch.setattr(tracker, "_scan_all_32_on_latest_bar", _fake_scan_open)

    strat_cfg = json.loads((REPO_TRADER / "config" / "paper_strategies.json").read_text(encoding="utf-8"))
    strat_cfg["tiers"]["main"]["notify"] = True
    strat_cfg["tiers"]["main"]["strategies"] = [s for s in strat_cfg["tiers"]["main"]["strategies"] if s not in ("S03A", "S01A")]
    strat_cfg["tiers"]["main"]["notify"] = True
    strat_cfg["tiers"]["main"]["strategies"] = [s for s in strat_cfg["tiers"]["main"]["strategies"] if s not in ("S03A", "S01A")]
    strat_cfg["tiers"]["shadow"]["strategies"] = ["S03A"]
    strat_cfg["tiers"]["hidden_archive"]["strategies"] = ["S01A"]
    for s in ("S03A", "S01A"):
        strat_cfg["exit_policies"][s] = {"crypto": "EX-D", "us": "EX-D", "bist": "EX-D", "bist_usd": "EX-D", "commodity": "EX-D"}
    test_strat_path = tmp_path / "paper_strategies_test.json"
    test_strat_path.write_text(json.dumps(strat_cfg), encoding="utf-8")

    res1 = tracker.run_live_paper_step(
        bars_db_path=bars_db,
        universe_path=REPO_TRADER / "config" / "universe.production.json",
        paper_strategies_path=test_strat_path,
        learner_dir=learner_dir,
        markets=("crypto",),
        now_utc=bar_219_close + timedelta(minutes=2),
        mode="paper",
    )
    assert res1["main_opened"] == 1
    assert res1["shadow_opened"] == 1
    assert res1["hidden_opened"] == 1
    assert res1["emitted_entry_notifications"] == 1
    assert res1["emitted_close_notifications"] == 0

    # notifications_main.jsonl SADECE Ana 5 (C10) içermeli; S03A veya S01A ASLA olmamalı
    notif_lines = [
        json.loads(x)
        for x in (learner_dir / "notifications_main.jsonl").read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    assert len(notif_lines) == 1
    assert notif_lines[0]["short_strategy_ids"] == ["C10"]

    # Telegram salt-okunur okuyucu ve menü doğrulaması (açık işlemler)
    cfg = ControlCenterConfig(
        token="123456:FAKE_TOKEN",
        chat_id=1001,
        user_id=1001,
        data_dir=learner_dir,
        state_dir=state_dir,
        strategies_path=test_strat_path,
        universe_path=REPO_TRADER / "config" / "universe.production.json",
    )
    snap1 = load_readonly_snapshot(cfg, now_fn=lambda: bar_219_close + timedelta(minutes=5))
    assert len(snap1.strategy_details) == 32
    assert snap1.strategy_details["C10"]["open"] == 1
    assert snap1.strategy_details["S03A"]["open"] == 1
    assert snap1.strategy_details["S01A"]["open"] == 1

    state = BotStateStore(state_dir)
    renderer = MenuRenderer(cfg, state, snapshot_fn=lambda: snap1)

    # m:str gizli arşivi gizli tutar
    txt_str, _, _ = renderer.render("m:str")
    assert "S01A" not in txt_str

    # m:strd:<tier>:<sid>:1 her 3 katmanda da açık işlemi gösterir
    for tier, sid in (("main", "C10"), ("shadow", "S03A"), ("hidden", "S01A")):
        txt_det, kb_det, _ = renderer.render(f"m:strd:{tier}:{sid}:1")
        assert sid in txt_det
        assert "AÇIK" in txt_det
        assert "BTC" in txt_det
        for row in kb_det["inline_keyboard"]:
            for btn in row:
                assert len(btn["callback_data"].encode("utf-8")) <= 64

    # 2. adım: Stop-loss tetikleyen yeni bir 4H barı ekle -> 3 katmandaki işlemler de otomatik kapansın
    _create_paper_bars_db(bars_db, instrument_id=inst_id, start=start, n_4h=221, n_1d=60, drop_last=True)
    bar_220_close = start + timedelta(hours=4 * 221)
    monkeypatch.setattr(tracker, "_scan_all_32_on_latest_bar", lambda **kwargs: [])

    # Notifier ilk açılışta mevcut giriş geçmişini atlar
    fake_client = _FakeTelegramClient()
    notifier = ControlCenterNotifier(cfg, fake_client, state, now_fn=lambda: bar_219_close + timedelta(minutes=6))
    assert notifier.poll_signal_notifications() == 0

    res2 = tracker.run_live_paper_step(
        bars_db_path=bars_db,
        universe_path=REPO_TRADER / "config" / "universe.production.json",
        paper_strategies_path=test_strat_path,
        learner_dir=learner_dir,
        markets=("crypto",),
        now_utc=bar_220_close + timedelta(minutes=2),
        mode="paper",
    )
    assert res2["main_closed"] == 1
    assert res2["shadow_closed"] == 1
    assert res2["hidden_closed"] == 1
    assert res2["main_open_total"] == 0
    assert res2["shadow_open_total"] == 0
    assert res2["hidden_open_total"] == 0
    assert res2["emitted_close_notifications"] == 1

    # Notifier yalnızca Ana 5 (C10) kapanış bildirimini gönderir
    notifier.now_fn = lambda: bar_220_close + timedelta(minutes=3)
    sent_n = notifier.poll_signal_notifications()
    assert sent_n == 1
    assert len(fake_client.sent) == 1
    assert "PAPER İŞLEM KAPANDI" in fake_client.sent[0]["text"]
    assert "C10" in fake_client.sent[0]["text"]
    assert "S03A" not in fake_client.sent[0]["text"]
    assert "S01A" not in fake_client.sent[0]["text"]

    # Tekrar poll edildiğinde aynı kapanış ikinci kez gönderilmez (dedup)
    assert notifier.poll_signal_notifications() == 0

    # Telegram okuyucu kapananları tüm 32 stratejide doğru gösterir ve kapanış bildirimini aktif sinyal saymaz
    snap2 = load_readonly_snapshot(cfg, now_fn=lambda: bar_220_close + timedelta(minutes=5))
    assert snap2.strategy_details["C10"]["closed"] == 1
    assert snap2.strategy_details["S03A"]["closed"] == 1
    assert snap2.strategy_details["S01A"]["closed"] == 1
    assert all(s.get("schema") != "main_close_notification/1" for s in snap2.signals)

    renderer2 = MenuRenderer(cfg, state, snapshot_fn=lambda: snap2)
    for tier, sid in (("main", "C10"), ("shadow", "S03A"), ("hidden", "S01A")):
        txt_det, _, _ = renderer2.render(f"m:strd:{tier}:{sid}:1")
        assert "KAP." in txt_det
        assert "BTC" in txt_det
