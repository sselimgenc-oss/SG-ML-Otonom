"""v7 — Piyasa Bazlı Ayrım (--markets), 15dk Canlı Stop İzleyici ve Zamanlayıcı Testleri."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import install_v7_timers as INSTALLER
import live_stop_watcher as WATCHER
import multi_market_paper_updater as MMU
from trader_core import ledger as L
from trader_engine.errors import LiveExecutionDisabledError

UTC = timezone.utc


def _seed_open_trade(
    tmp_path: Path,
    *,
    pair: str = "BTC/USDT",
    inst_id: str = "BINANCE:BTCUSDT:SPOT",
    market: str = "crypto",
    entry: float = 100.0,
    stop: float = 95.0,
) -> Path:
    learner_dir = tmp_path / "learner"
    learner_dir.mkdir(parents=True, exist_ok=True)
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    led = L.open_ledger(str(learner_dir / "ledger.sqlite"), "learner", clock=lambda: now)
    try:
        pvid = led.init_params(
            {
                "range_width_atr": 4.0,
                "vol_ratio_max": 1.5,
                "edge_zone_atr": 0.25,
                "pullback_ema": 50,
                "stop_buffer_atr": 0.3,
                "trail_atr": 3.0,
                "range_target_frac": 0.75,
                "rr_min": 1.5,
                "trigger_tf": "1h",
            },
            reason="test_v7",
        )
        dec_id = led.record_decision(
            L.DecisionEvent(
                bar_close_ts=now,
                trigger_tf="4h" if market == "crypto" else "1d",
                pair=pair,
                side="long",
                setup="C16",
                regime="trend_up",
                atr_ratio=0.02,
                rh=None,
                rl=None,
                rh_touches=0,
                rl_touches=0,
                features={
                    "instrument_id": inst_id,
                    "exit_policy": "EX-D",
                    "strategy_id": "C16",
                    "atr_1h": 2.0,
                    "atr_4h": 2.5,
                    "stop_dist_atr": 2.0,
                },
                planned_entry=entry,
                planned_stop=stop,
                planned_target=None,
                param_version_id=pvid,
                veto_status="not_evaluated",
                veto_reason=None,
                risk_allowed=True,
                risk_reason="ok",
                size_qty=10.0,
                size_notional=1000.0,
                size_margin=1000.0,
                size_risk_amount=50.0,
                leverage=1,
                final_action="entered",
                skip_reason=None,
                ml_score=0.65,
                arm_id="C16@4h",
                session_tag="open",
                source="arm",
            )
        )
        led.record_trade_entry(
            L.TradeEntry(
                trade_id=1,
                decision_id=dec_id,
                entry_ts=now,
                entry_price=entry,
                qty=10.0,
                leverage=1,
                fee_entry=1.0,
            )
        )
    finally:
        led.close()

    status_doc = {
        "schema": "engine-status/1",
        "bot": "learner",
        "mode": "paper",
        "live_execution_disabled": True,
        "open_positions": [
            {
                "trade_id": 1,
                "pair": pair,
                "instrument_id": inst_id,
                "market": market,
                "side": "long",
                "qty": 10.0,
                "entry_price": entry,
                "stop": stop,
                "mark": entry,
                "unrealized_r": 0.0,
                "unrealized_pct": 0.0,
            }
        ],
    }
    (learner_dir / "status.json").write_text(json.dumps(status_doc), encoding="utf-8")
    return learner_dir


def test_live_stop_watcher_blocks_live_mode(tmp_path: Path) -> None:
    with pytest.raises(LiveExecutionDisabledError):
        WATCHER.run_live_stop_watch(learner_dir=tmp_path, mode="live")


def test_live_stop_watcher_updates_mark_when_above_stop(tmp_path: Path) -> None:
    learner_dir = _seed_open_trade(tmp_path, entry=100.0, stop=95.0)

    def fake_http(url: str, params=None, timeout=12.0):
        return 200, {"symbol": "BTCUSDT", "price": "106.50"}

    res = WATCHER.run_live_stop_watch(
        learner_dir=learner_dir,
        now_override=datetime(2026, 12, 16, 13, 15, tzinfo=UTC),
        http_get=fake_http,
    )
    assert res["checked"] == 1
    assert res["closed"] == 0
    assert res["updated_marks"] == 1
    st = json.loads((learner_dir / "status.json").read_text(encoding="utf-8"))
    assert len(st["open_positions"]) == 1
    assert st["open_positions"][0]["mark"] == pytest.approx(106.5)
    assert st["open_positions"][0]["unrealized_pct"] == pytest.approx(6.5)
    assert not (learner_dir / "notifications_main.jsonl").exists()


def test_live_stop_watcher_closes_and_notifies_immediately_on_stop_hit(tmp_path: Path) -> None:
    learner_dir = _seed_open_trade(tmp_path, entry=100.0, stop=95.0)
    sync_dir = tmp_path / "readonly_sync"

    def fake_http(url: str, params=None, timeout=12.0):
        return 200, {"symbol": "BTCUSDT", "price": "94.20"}

    res = WATCHER.run_live_stop_watch(
        learner_dir=learner_dir,
        sync_dest_dir=sync_dir,
        now_override=datetime(2026, 12, 16, 13, 30, tzinfo=UTC),
        http_get=fake_http,
    )
    assert res["checked"] == 1
    assert res["closed"] == 1
    assert res["emitted_close_notifications"] == 1

    # status.json'dan kalkmış olmalı
    st = json.loads((learner_dir / "status.json").read_text(encoding="utf-8"))
    assert st["open_positions"] == []

    # notifications_main.jsonl anında main_close_notification/1 içermeli
    lines = (learner_dir / "notifications_main.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    notif = json.loads(lines[0])
    assert notif["schema"] == "main_close_notification/1"
    assert notif["source"] == "live_stop_watcher_15m"
    assert notif["net_r"] < 0
    assert (sync_dir / "notifications_main.jsonl").is_file()


def test_live_stop_watcher_bist_intraday_yahoo_stop_hit(tmp_path: Path) -> None:
    learner_dir = _seed_open_trade(
        tmp_path,
        pair="THYAO",
        inst_id="BIST:THYAO:EQUITY",
        market="bist",
        entry=300.0,
        stop=285.0,
    )

    def fake_http(url: str, params=None, timeout=12.0):
        if "USDTRY" in url:
            return 200, {"chart": {"result": [{"indicators": {"quote": [{"close": [35.5]}]}}]}}
        return 200, {
            "chart": {
                "result": [
                    {
                        "meta": {"regularMarketPrice": 286.0},
                        "indicators": {
                            "quote": [
                                {
                                    "close": [288.0, 286.0],
                                    "high": [290.0, 287.0],
                                    "low": [284.5, 285.2],
                                }
                            ]
                        },
                    }
                ]
            }
        }

    res = WATCHER.run_live_stop_watch(
        learner_dir=learner_dir,
        now_override=datetime(2026, 12, 16, 13, 45, tzinfo=UTC),
        http_get=fake_http,
    )
    assert res["checked"] == 1
    assert res["closed"] == 1
    assert res["emitted_close_notifications"] == 1
    lines = (learner_dir / "notifications_main.jsonl").read_text(encoding="utf-8").strip().splitlines()
    notif = json.loads(lines[0])
    assert notif["market"] == "bist"
    assert notif["usdtry_rate"] == pytest.approx(35.5)


def test_multi_market_updater_rejects_invalid_markets(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        MMU.run_multi_market_update(
            bars_db_path=tmp_path / "bars.sqlite",
            learner_dir=tmp_path / "learner",
            markets=("invalid_market",),
        )


def test_install_v7_timers_parses_and_builds_all_8_units() -> None:
    sample_svc = """[Service]
User=root
Group=trader
WorkingDirectory=/opt/trader
ExecStart=/opt/trader/.venv/bin/python /opt/trader/scripts/multi_market_paper_updater.py --bars-db /opt/trader/var/paper_live_bars.sqlite --learner-dir /opt/trader/var/learner --sync-dest /opt/trader/var/panel_readonly --mode paper
"""
    info = INSTALLER.parse_existing_service_args(sample_svc)
    assert info["sync_dest"] == "/opt/trader/var/panel_readonly"
    units = INSTALLER.build_unit_files(info)
    assert len(units) == 8
    assert "--markets bist" in units["sg-bist-daily.service"]
    assert "Mon..Fri 15:20:00 UTC" in units["sg-bist-daily.timer"]
    assert "--markets us" in units["sg-us-daily.service"]
    assert "Mon..Fri 21:15:00 UTC" in units["sg-us-daily.timer"]
    assert "--markets commodity" in units["sg-commodity-daily.service"]
    assert "Mon..Fri 22:15:00 UTC" in units["sg-commodity-daily.timer"]
    assert "*:00,15,30,45" in units["sg-live-stop-watcher.timer"]
