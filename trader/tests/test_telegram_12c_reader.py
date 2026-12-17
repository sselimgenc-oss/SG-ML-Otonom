"""GÖREV-12C salt-okunur veri okuyucu, performans, ML1 kovaları ve bütünlük testleri."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from trader_core import ledger as L
from trader_telegram.config import ControlCenterConfig
from trader_telegram.reader import load_readonly_snapshot

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[1]


def _make_cfg(tmp_path: Path) -> ControlCenterConfig:
    data_dir = tmp_path / "ro_data"
    state_dir = tmp_path / "bot_state"
    data_dir.mkdir(parents=True, exist_ok=True)
    return ControlCenterConfig(
        token="123456:FAKE_12C_TOKEN",
        chat_id=900111222,
        user_id=900111222,
        data_dir=data_dir,
        state_dir=state_dir,
        strategies_path=REPO_TRADER / "config" / "paper_strategies.json",
        universe_path=REPO_TRADER / "config" / "universe.production.json",
    )


def _seed_sample_data(data_dir: Path, now: datetime) -> None:
    # 1) ledger.sqlite (gerçek trader_core.ledger API ile)
    led = L.open_ledger(str(data_dir / "ledger.sqlite"), "learner", clock=lambda: now)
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
            reason="test_12c",
        )
        # 6 kapanan işlem (farklı ML1 skorları ve BIST TRY/USD)
        specs = [
            (1, "BTCUSDT", "C10", 0.65, 2.0, 200.0, now - timedelta(hours=3), "crypto", {}),
            (2, "ETHUSDT", "C14", 0.62, 1.5, 150.0, now - timedelta(days=2), "crypto", {}),
            (3, "SOLUSDT", "C16", 0.55, -1.0, -100.0, now - timedelta(days=3), "crypto", {}),
            (4, "AVAXUSDT", "C20", 0.45, 1.2, 120.0, now - timedelta(days=10), "crypto", {}),
            (5, "THYAO.IS", "C08", 0.68, 1.8, 1800.0, now - timedelta(days=1), "bist",
             {"instrument_id": "BIST:THYAO:EQUITY", "quote_currency": "TRY", "pnl_try": 1800.0, "pnl_usd": None}),
            (6, "LINKUSDT", "C10", 0.64, -1.0, -100.0, now - timedelta(days=1), "crypto", {}),
            (7, "DOGEUSDT", "C10", 0.70, 2.5, 250.0, now - timedelta(hours=5), "crypto", {}),
        ]
        for tid, pair, setup, score, r_mult, pnl, exit_ts, mkt, extra in specs:
            entry_ts = exit_ts - timedelta(hours=8)
            feats: dict[str, Any] = {
                "stop_dist_atr": 1.0,
                "atr_4h": 5.0,
                "atr_1h": 2.5,
                "ml1_skor": score,
                "ml1_esik": 0.5,
                "ml1_neden": "suzme",
                **extra,
            }
            did = led.record_decision(
                L.DecisionEvent(
                    bar_close_ts=entry_ts.replace(minute=0, second=0, microsecond=0),
                    trigger_tf="4h",
                    pair=pair,
                    side="long",
                    setup=setup,
                    regime="trend_up",
                    atr_ratio=0.02,
                    rh=None,
                    rl=None,
                    rh_touches=0,
                    rl_touches=0,
                    features=feats,
                    planned_entry=100.0,
                    planned_stop=95.0,
                    planned_target=None,
                    param_version_id=pvid,
                    veto_status="not_evaluated",
                    veto_reason=None,
                    risk_allowed=True,
                    risk_reason="ok",
                    size_qty=20.0,
                    size_notional=2000.0,
                    size_margin=2000.0,
                    size_risk_amount=100.0,
                    leverage=1,
                    final_action="entered",
                    skip_reason=None,
                    ml_score=score,
                    arm_id=f"{setup}@4h",
                    session_tag="open",
                    source="arm",
                )
            )
            led.record_trade_entry(
                L.TradeEntry(
                    trade_id=tid,
                    decision_id=did,
                    entry_ts=entry_ts,
                    entry_price=100.0,
                    qty=20.0,
                    leverage=1,
                    fee_entry=1.0,
                )
            )
            exit_px = 100.0 + (r_mult * 5.0)
            led.record_trade_exit(
                L.TradeExit(
                    trade_id=tid,
                    exit_ts=exit_ts,
                    exit_price=exit_px,
                    exit_reason="target" if r_mult > 0 else "stop",
                    planned_exit=None,
                    fee_exit=1.0,
                    funding_paid=0.0,
                    leg_exit_price=exit_px,
                )
            )

        # 1 atlanan karar
        led.record_decision(
            L.DecisionEvent(
                bar_close_ts=(now - timedelta(hours=2)).replace(minute=0, second=0, microsecond=0),
                trigger_tf="4h",
                pair="ADAUSDT",
                side="long",
                setup="C10",
                regime="trend_up",
                atr_ratio=0.02,
                rh=None,
                rl=None,
                rh_touches=0,
                rl_touches=0,
                features={"stop_dist_atr": 1.0, "atr_4h": 0.05, "atr_1h": 0.02, "ml1_skor": 0.58},
                planned_entry=1.0,
                planned_stop=0.95,
                planned_target=None,
                param_version_id=pvid,
                veto_status="not_evaluated",
                veto_reason="late_entry_rejected",
                risk_allowed=None,
                risk_reason=None,
                size_qty=None,
                size_notional=None,
                size_margin=None,
                size_risk_amount=None,
                leverage=None,
                final_action="skipped",
                skip_reason="other",
                ml_score=0.58,
                arm_id="C10@4h",
                session_tag="open",
                source="arm",
            )
        )
    finally:
        led.close()
    # Sunucudaki sg-sync-panel-data.py kopyası gibi journal_mode=DELETE yap
    con_j = sqlite3.connect(str(data_dir / "ledger.sqlite"))
    try:
        con_j.execute("PRAGMA journal_mode=DELETE")
    finally:
        con_j.close()

    # 2) status.json
    (data_dir / "status.json").write_text(
        json.dumps(
            {
                "mode": "paper",
                "loop_at": (now - timedelta(minutes=4)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "live_execution_disabled": True,
                "open_positions": [
                    {
                        "trade_id": 99,
                        "pair": "THYAO.IS",
                        "instrument_id": "BIST:THYAO:EQUITY",
                        "side": "long",
                        "entry_price": 290.0,
                        "mark": 300.0,
                        "stop": 280.0,
                        "quote_currency": "TRY",
                        "unrealized_pnl_try": 200.0,
                        "unrealized_pnl_usd": None,
                        "strategy_id": "C14",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    # 3) olcum/ozet.json & ml1_ogren/durum.json + model_32.json
    (data_dir / "olcum").mkdir(parents=True, exist_ok=True)
    (data_dir / "olcum" / "ozet.json").write_text(
        json.dumps(
            {
                "sema": 1,
                "guncellendi": now.isoformat(),
                "olcumler": {
                    "golge_havuzu": {
                        "durum": "ok",
                        "gosterim": [["Kapanan / Açık", "40 / 5"], ["Toplam Net R", "+6.40 R"]],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    (data_dir / "ml1_ogren").mkdir(parents=True, exist_ok=True)
    (data_dir / "ml1_ogren" / "durum.json").write_text(
        json.dumps({"asama": "suzme", "kapali_islem": 47, "gercek": 7, "sanal": 40, "kalibrasyon": None}),
        encoding="utf-8",
    )
    (data_dir / "ml1_ogren" / "model_32.json").write_text(
        json.dumps({"trained": True, "n_samples": 47401, "roc_auc": 0.5308}),
        encoding="utf-8",
    )

    # 4) notifications_main.jsonl: 1 geçerli ana, 1 süresi dolmuş ana, 1 gölge (reddedilmeli)
    notif_rows = [
        {
            "group_id": "G-FRESH",
            "instrument_id": "BINANCE:BTCUSDT:SPOT",
            "market": "crypto",
            "decision_ts": (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "short_strategy_ids": ["C10", "C14"],
            "ml1_skor": 0.67,
            "payload": {
                "direction": "long",
                "timeframe": "4h",
                "signal_close": 95000.0,
                "initial_stop": 93000.0,
                "exit_policy": "EX-D",
                "timestamps": {"expiry_ts": (now + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")},
            },
        },
        {
            "group_id": "G-OLD",
            "instrument_id": "BINANCE:ETHUSDT:SPOT",
            "market": "crypto",
            "decision_ts": (now - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "short_strategy_ids": ["C09"],
            "ml1_skor": 0.61,
            "payload": {
                "direction": "long",
                "timeframe": "4h",
                "signal_close": 3400.0,
                "initial_stop": 3300.0,
                "exit_policy": "EX-D",
                "timestamps": {"expiry_ts": (now - timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:%SZ")},
            },
        },
        {
            "group_id": "G-SHADOW-LEAK",
            "instrument_id": "BINANCE:SOLUSDT:SPOT",
            "market": "crypto",
            "decision_ts": (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "short_strategy_ids": ["X99_NON_MAIN"],  # Gölge strateji -> reddedilmeli!
            "ml1_skor": 0.72,
            "payload": {
                "direction": "long",
                "timeframe": "4h",
                "signal_close": 180.0,
                "initial_stop": 170.0,
                "exit_policy": "EX-D",
                "timestamps": {"expiry_ts": (now + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")},
            },
        },
    ]
    (data_dir / "notifications_main.jsonl").write_text(
        "\n".join(json.dumps(r) for r in notif_rows) + "\n",
        encoding="utf-8",
    )

    # 5) hidden_archive.sqlite
    con = sqlite3.connect(str(data_dir / "hidden_archive.sqlite"))
    try:
        con.execute("CREATE TABLE hidden_archive_trades (short_strategy_id TEXT, status TEXT, net_r REAL)")
        con.execute("INSERT INTO hidden_archive_trades VALUES ('S01A', 'closed', -0.45)")
        con.commit()
    finally:
        con.close()


def _dir_snapshot_hashes(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def test_12c_reader_loads_metrics_ml1_and_filters_stale_signals(tmp_path: Path):
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    cfg = _make_cfg(tmp_path)
    _seed_sample_data(cfg.data_dir, now)

    before_hashes = _dir_snapshot_hashes(cfg.data_dir)
    snap = load_readonly_snapshot(cfg, now_fn=lambda: now)
    after_hashes = _dir_snapshot_hashes(cfg.data_dir)

    # Salt-okunur bütünlük: data_dir içinde tek bayt bile değişmemeli, yeni dosya oluşmamalı
    assert before_hashes == after_hashes

    # Sinyaller: yalnız 1 geçerli Ana sinyal, 1 eski gizlendi, gölge S03A hiç alınmadı
    assert len(snap.signals) == 1
    assert snap.signals[0]["symbol"] == "BTCUSDT"
    assert snap.signals[0]["strategies"] == ["C10", "C14"]
    assert snap.expired_signals_count == 1

    # Performans: tüm dönem ve günlük dönem
    perf_all = snap.performance_by_period["all"]
    assert perf_all["n"] == 7
    assert perf_all["skipped_count"] == 1
    assert perf_all["profit_factor"] is not None and perf_all["profit_factor"] > 1.0
    assert perf_all["max_dd_r"] is not None and perf_all["max_dd_r"] <= 0.0
    assert snap.performance_by_period["day"]["n"] == 2

    # ML1 kovaları ve eğitim örneği
    assert snap.ml1_summary["train_samples"] == "47.401"
    assert snap.ml1_summary["scored_closed_n"] == 7
    assert any(b.startswith("0,60+:") and "%" in b for b in snap.ml1_summary["buckets"])

    # Gölge ve Gizli Arşiv
    assert "40 / 5" in snap.shadow_summary["summary_line"]
    assert snap.hidden_summary["closed"] == 1


def test_12c_reader_handles_missing_files_gracefully(tmp_path: Path):
    now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    cfg = _make_cfg(tmp_path)
    snap = load_readonly_snapshot(cfg, now_fn=lambda: now)
    assert snap.signals == ()
    assert snap.open_positions == ()
    assert snap.closed_trades == ()
    assert "Veri yok" in snap.ml1_summary["status"]
    assert len(snap.system_warnings) >= 1
