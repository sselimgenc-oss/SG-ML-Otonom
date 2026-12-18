"""Faz 1A + Faz 2 Zırhlama Testleri: 2027 Takvim, Kilit/Veri Hattı, LedgerConflict, next_tid, Stop Watcher, Chmod, Systemd."""
from __future__ import annotations

import dataclasses
import fcntl
import json
import os
import sqlite3
import stat
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

import crypto29_auto_scanner as SCANNER
import crypto29_paper_bridge as BRIDGE
import live_paper_tracker as TRACKER
import live_stop_watcher as WATCHER
import sync_panel_readonly as SYNC
from trader_core import ledger as L
from trader_engine.instruments import AssetClass, load_universe_config
from trader_engine.swing import load_paper_strategy_contract

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# 1. 2027 Takvim Güncellemesi Testleri
# ---------------------------------------------------------------------------
def test_calendars_cover_2027_and_valid_schema():
    cal_dir = REPO_TRADER / "config" / "calendars"
    expected_files = ("bist_equity.json", "us_equity.json", "cme_commodity.json", "crypto_24_7.json")
    loaded: dict[str, dict[str, Any]] = {}
    for fname in expected_files:
        doc = json.loads((cal_dir / fname).read_text(encoding="utf-8"))
        assert doc["schema"] == "market-calendar/1"
        assert doc["years_covered"] == [2025, 2026, 2027]
        assert doc["is_fixture"] is False
        loaded[fname] = doc

    # BIST 2027 resmi tatil & arefe erken kapanışları
    bist_h = set(loaded["bist_equity.json"]["holidays"])
    assert {"2027-01-01", "2027-03-09", "2027-03-10", "2027-03-11", "2027-04-23",
            "2027-05-16", "2027-05-19", "2027-07-15", "2027-08-30", "2027-10-29"} <= bist_h
    assert loaded["bist_equity.json"]["early_closes"]["2027-03-08"] == "13:00"
    assert loaded["bist_equity.json"]["early_closes"]["2027-10-28"] == "13:00"

    # US Equity 2027 resmi tatil & erken kapanışları
    us_h = set(loaded["us_equity.json"]["holidays"])
    assert {"2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31",
            "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24"} <= us_h
    assert loaded["us_equity.json"]["early_closes"]["2027-11-26"] == "13:00"

    # CME Commodity 2027 resmi tatil & erken kapanışları
    cme_h = set(loaded["cme_commodity.json"]["holidays"])
    assert {"2027-01-01", "2027-03-26", "2027-12-24"} <= cme_h
    assert loaded["cme_commodity.json"]["early_closes"]["2027-11-25"] == "12:00"
    assert loaded["cme_commodity.json"]["early_closes"]["2027-11-26"] == "12:45"

    # Crypto 24/7 tatil yok
    assert loaded["crypto_24_7.json"]["holidays"] == []
    assert loaded["crypto_24_7.json"]["early_closes"] == {}


# ---------------------------------------------------------------------------
# 2. Crypto29 Köprüsü: Kilit Dışı Ağ Çekimi, Kısmi Hata & Ertelenmiş State Yazımı
# ---------------------------------------------------------------------------
def _make_kline_rows(now_utc: datetime, tf: str, n: int = 3) -> list[list[Any]]:
    step_ms = (4 * 3600 * 1000) if tf == "4h" else (86400 * 1000)
    now_ms = int(now_utc.timestamp() * 1000)
    last_close = (now_ms // step_ms) * step_ms
    rows = []
    for i in range(n):
        c_ms = last_close - (n - 1 - i) * step_ms
        o_ms = c_ms - step_ms
        rows.append([o_ms, "100.0", "105.0", "95.0", "102.0", "1000.0", c_ms - 1, "0", 10, "0", "0", "0"])
    return rows


def test_bridge_network_outside_lock_partial_error_and_deferred_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    now = datetime(2026, 12, 18, 16, 15, tzinfo=UTC)
    learner_dir = tmp_path / "learner"
    bars_db = tmp_path / "paper_live_bars.sqlite"
    lock_path = learner_dir / ".paper-state.lock"
    state_path = learner_dir / "crypto29_scan_state.json"

    universe = load_universe_config(SCANNER.DEFAULT_UNIVERSE_PATH, allow_fixture=False)
    crypto_insts = [i for i in universe.instruments if i.active and i.asset_class == AssetClass.CRYPTO]
    failing_inst = crypto_insts[0]

    lock_held_during_http: list[bool] = []

    def mock_http(url: str, params: dict[str, Any] | None = None, **_: Any) -> tuple[int, Any]:
        # Ağ çağrısı sırasında .paper-state.lock TUTULMAMALI
        if lock_path.exists():
            with lock_path.open("a+b") as lf:
                try:
                    fcntl.flock(lf.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
                    lock_held_during_http.append(False)
                except BlockingIOError:
                    lock_held_during_http.append(True)
        else:
            lock_held_during_http.append(False)

        sym = str((params or {}).get("symbol") or (params or {}).get("instId") or "")
        tf = str((params or {}).get("interval") or "4h")
        if sym == failing_inst.provider_symbol and tf == "4h":
            raise RuntimeError("simulated_provider_timeout")
        if "okx.com" in url:
            bar_code = str((params or {}).get("bar") or "4H")
            t_tf = "4h" if bar_code == "4H" else "1d"
            rows = _make_kline_rows(now, t_tf, 2)
            return 200, {"code": "0", "data": [[str(r[0]), r[1], r[2], r[3], r[4], r[5], "0", "0", "1"] for r in rows]}
        if "kucoin.com" in url:
            ktype = str((params or {}).get("type") or "4hour")
            t_tf = "4h" if ktype == "4hour" else "1d"
            rows = _make_kline_rows(now, t_tf, 2)
            return 200, {"code": "200000", "data": [[str(r[0] // 1000), r[1], r[4], r[2], r[3], r[5], "0"] for r in rows]}
        return 200, _make_kline_rows(now, tf, 2)

    captured_eligible: list[Any] = []

    # 1) Tracker hata fırlatırsa crypto29_scan_state.json YAZILMAMALI
    def failing_tracker(**kwargs: Any) -> dict[str, Any]:
        captured_eligible.append(list(kwargs.get("eligible_signal_instruments") or []))
        raise RuntimeError("tracker_crash_before_commit")

    monkeypatch.setattr(BRIDGE.TRACKER, "run_live_paper_step", failing_tracker)
    with pytest.raises(RuntimeError, match="tracker_crash_before_commit"):
        BRIDGE.run_bridge_cycle(
            bars_db_path=bars_db,
            learner_dir=learner_dir,
            state_lock_path=lock_path,
            now_override=now,
            mode="paper",
            http_get=mock_http,
        )
    assert not state_path.exists()
    assert lock_held_during_http and all(v is False for v in lock_held_during_http)
    assert failing_inst.instrument_id not in captured_eligible[0]
    assert len(captured_eligible[0]) == len(crypto_insts) - 1

    # 2) Tracker başarılı olursa state yazılır ve kısmi hata sayısı state'te görünür
    def ok_tracker(**kwargs: Any) -> dict[str, Any]:
        captured_eligible.append(list(kwargs.get("eligible_signal_instruments") or []))
        return {"emitted_entry_notifications": 0}

    monkeypatch.setattr(BRIDGE.TRACKER, "run_live_paper_step", ok_tracker)
    res = BRIDGE.run_bridge_cycle(
        bars_db_path=bars_db,
        learner_dir=learner_dir,
        state_lock_path=lock_path,
        now_override=now,
        mode="paper",
        http_get=mock_http,
    )
    assert state_path.is_file()
    saved_state = json.loads(state_path.read_text(encoding="utf-8"))
    assert saved_state["errors"] == 1
    assert saved_state["last_processed_4h_close_utc"] == res["scan"]["latest_4h_close_utc"]
    assert failing_inst.instrument_id not in captured_eligible[-1]


# ---------------------------------------------------------------------------
# 3. next_tid SQL Testi (LIST_CLOSED_MAX = 10000 bağımsızlığı)
# ---------------------------------------------------------------------------
def _make_decision(
    *,
    ts: datetime,
    pair: str,
    tf: str,
    setup: str,
    entry: float,
    stop: float,
    target: float,
    pvid: int,
    features: dict[str, Any],
) -> L.DecisionEvent:
    full_feats = {
        "stop_dist_atr": 2.0,
        "atr_4h": 2.0,
        "atr_1h": 2.0,
        "drift_atr": 0.0,
        **features,
    }
    return L.DecisionEvent(
        bar_close_ts=ts,
        trigger_tf=tf,
        pair=pair,
        side="long",
        setup=setup,
        regime="trend_up",
        atr_ratio=0.02,
        rh=None,
        rl=None,
        rh_touches=0,
        rl_touches=0,
        features=full_feats,
        planned_entry=entry,
        planned_stop=stop,
        planned_target=target,
        param_version_id=pvid,
        veto_status="not_evaluated",
        veto_reason=None,
        risk_allowed=True,
        risk_reason="ok",
        size_qty=1.0,
        size_notional=entry,
        size_margin=entry,
        size_risk_amount=abs(entry - stop),
        leverage=1,
        final_action="entered",
        skip_reason=None,
        ml_score=0.7,
        arm_id=f"{setup}@{tf}",
        session_tag="open",
        source="arm",
    )


def test_next_tid_sql_exceeds_list_closed_max(tmp_path: Path):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    ledger_path = tmp_path / "ledger.sqlite"
    led = L.open_ledger(str(ledger_path), "learner", clock=lambda: now)
    try:
        pvid = led.init_params(TRACKER.DEFAULT_LEDGER_PARAMS, reason="test_next_tid")
        did = led.record_decision(
            _make_decision(
                ts=now,
                pair="BTCUSDT",
                tf="4h",
                setup="C10",
                entry=50000.0,
                stop=48000.0,
                target=54000.0,
                pvid=pvid,
                features={"instrument_id": "BINANCE:BTCUSDT:SPOT"},
            )
        )
        high_tid = L.Ledger.LIST_CLOSED_MAX + 5000  # 15000
        led.record_trade_entry(
            L.TradeEntry(
                trade_id=high_tid,
                decision_id=did,
                entry_ts=now,
                entry_price=50000.0,
                qty=0.1,
                leverage=1.0,
                fee_entry=5.0,
            )
        )
        led.record_trade_exit(
            L.TradeExit(
                trade_id=high_tid,
                exit_ts=now + timedelta(hours=4),
                exit_price=52000.0,
                exit_reason="target",
                planned_exit=52000.0,
                fee_exit=5.2,
                funding_paid=0.0,
                leg_exit_price=52000.0,
            )
        )
        assert TRACKER._next_trade_id(led, ledger_path) == high_tid + 1
    finally:
        led.close()


# ---------------------------------------------------------------------------
# 4. LedgerConflictError Idempotency Testi (live_paper_tracker.py)
# ---------------------------------------------------------------------------
def test_live_paper_tracker_skips_ledger_conflict_and_continues(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    now = datetime(2026, 12, 18, 16, 15, tzinfo=UTC)
    learner_dir = tmp_path / "learner"
    bars_db = tmp_path / "paper_live_bars.sqlite"
    universe = load_universe_config(SCANNER.DEFAULT_UNIVERSE_PATH, allow_fixture=False)
    cryptos = [i for i in universe.instruments if i.active and i.asset_class == AssetClass.CRYPTO][:2]
    inst_a, inst_b = cryptos[0], cryptos[1]

    con = SCANNER._init_paper_bars_db(bars_db)
    try:
        rows = []
        for inst in (inst_a, inst_b):
            for tf, count, step_h in (("4h", 210, 4), ("1d", 60, 24)):
                base = now - timedelta(hours=step_h * count)
                for k in range(count):
                    ots = base + timedelta(hours=step_h * k)
                    cts = ots + timedelta(hours=step_h)
                    px = 100.0 + k * 0.05
                    rows.append((
                        inst.instrument_id, inst.provider, tf,
                        ots.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        cts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        cts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        px, px + 1.0, px - 1.0, px + 0.5, 1000.0,
                        inst.quote_currency.value, "none", 1, "[]",
                    ))
        with con:
            con.executemany(
                "INSERT INTO market_bars VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
    finally:
        con.close()

    def fake_scan_all_32(*, meta: Any, ltf_bars: Any, **kwargs: Any) -> list[dict[str, Any]]:
        bar_ts = ltf_bars[-1].close_ts
        return [
            {
                "signal_id": f"SIG_{meta.symbol}",
                "strategy_id": "C10_DONCHIAN_BREAKOUT",
                "short_strategy_id": "C10",
                "direction": "long",
                "entry_price": 100.0,
                "initial_stop": 95.0,
                "entry_atr": 2.5,
                "stop_dist_atr": 2.0,
                "timeframe": "4h",
                "decision_ts": bar_ts,
                "regime": "trend_up",
            }
        ]

    monkeypatch.setattr(TRACKER, "_scan_all_32_on_latest_bar", fake_scan_all_32)

    orig_record_trade_entry = L.Ledger.record_trade_entry
    call_count = {"n": 0}

    def flaky_record_trade_entry(self: L.Ledger, entry: L.TradeEntry) -> Any:
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise L.LedgerConflictError("duplicate_trade_entry_conflict")
        return orig_record_trade_entry(self, entry)

    monkeypatch.setattr(L.Ledger, "record_trade_entry", flaky_record_trade_entry)

    res = TRACKER.run_live_paper_step(
        bars_db_path=bars_db,
        universe_path=SCANNER.DEFAULT_UNIVERSE_PATH,
        paper_strategies_path=SCANNER.DEFAULT_PAPER_STRATEGIES_PATH,
        learner_dir=learner_dir,
        markets=("crypto",),
        now_utc=now,
        mode="paper",
        scan_new_signals=True,
        eligible_signal_instruments=[inst_a.instrument_id, inst_b.instrument_id],
    )
    # İlk enstrüman LedgerConflictError ile atlandı, ikincisi çökmeden açıldı!
    assert call_count["n"] == 2
    assert res["main_opened"] == 1
    assert res["main_open_total"] == 1


# ---------------------------------------------------------------------------
# 5. Stop Watcher: Spot 5m Kline, Fallback, Kilit Dışı Ağ, Multiplier, Partial, Bars Held
# ---------------------------------------------------------------------------
def test_stop_watcher_spot_5m_klines_and_fallback():
    universe = load_universe_config(SCANNER.DEFAULT_UNIVERSE_PATH, allow_fixture=False)
    btc = next(i for i in universe.instruments if i.active and i.provider_symbol == "BTCUSDT")

    called_urls: list[str] = []

    def mock_spot_klines(url: str, params: dict[str, Any] | None = None, **_: Any) -> tuple[int, Any]:
        called_urls.append(url)
        assert "fapi.binance.com" not in url
        assert url == WATCHER.BINANCE_SPOT_KLINES
        assert params == {"symbol": "BTCUSDT", "interval": "5m", "limit": 3}
        return 200, [
            [1, "100", "104", "99", "102", "10"],
            [2, "102", "103", "94.5", "101", "10"],  # fitil 94.5'e inip 101'de kapandı
            [3, "101", "105", "100", "103", "10"],
        ]

    q = WATCHER.fetch_live_quote(btc, http_get=mock_spot_klines)
    assert q == {"price": 103.0, "high": 105.0, "low": 94.5}

    # Kline başarısız -> fallback yine Spot ticker (fapi DEĞİL)
    fb_urls: list[str] = []

    def mock_spot_fallback(url: str, params: dict[str, Any] | None = None, **_: Any) -> tuple[int, Any]:
        fb_urls.append(url)
        assert "fapi.binance.com" not in url
        if "klines" in url:
            return 500, {}
        return 200, {"symbol": "BTCUSDT", "price": "101.25"}

    q_fb = WATCHER.fetch_live_quote(btc, http_get=mock_spot_fallback)
    assert q_fb == {"price": 101.25, "high": 101.25, "low": 101.25}
    assert any("api/v3/ticker/price" in u for u in fb_urls)


def test_stop_watcher_wick_stop_bars_held_multiplier_partial_and_unlocked_http(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    now = datetime(2026, 12, 18, 20, 0, tzinfo=UTC)
    entry_ts = now - timedelta(hours=12)  # 4h barlarda 3 bar!
    learner_dir = tmp_path / "learner"
    learner_dir.mkdir(parents=True)
    lock_path = learner_dir / ".paper-state.lock"
    ledger_path = learner_dir / "ledger.sqlite"
    status_path = learner_dir / "status.json"

    universe = load_universe_config(SCANNER.DEFAULT_UNIVERSE_PATH, allow_fixture=False)
    btc_meta = next(i for i in universe.instruments if i.active and i.provider_symbol == "BTCUSDT")
    orig_comm = next(i for i in universe.instruments if i.active and i.asset_class == AssetClass.COMMODITY)
    comm_meta = dataclasses.replace(orig_comm, contract_multiplier=10.0)
    patched_insts = tuple(comm_meta if i.instrument_id == orig_comm.instrument_id else i for i in universe.instruments)
    patched_universe = dataclasses.replace(universe, instruments=patched_insts)
    monkeypatch.setattr(WATCHER, "load_universe_config", lambda *a, **kw: patched_universe)

    led = L.open_ledger(str(ledger_path), "learner", clock=lambda: entry_ts)
    try:
        pvid = led.init_params(TRACKER.DEFAULT_LEDGER_PARAMS, reason="test_watcher")
        d1 = led.record_decision(
            _make_decision(
                ts=entry_ts,
                pair="BTCUSDT",
                tf="4h",
                setup="C10",
                entry=100.0,
                stop=95.0,
                target=110.0,
                pvid=pvid,
                features={"instrument_id": btc_meta.instrument_id, "exit_policy": "EX-D"},
            )
        )
        led.record_trade_entry(
            L.TradeEntry(trade_id=1, decision_id=d1, entry_ts=entry_ts, entry_price=100.0, qty=2.0, leverage=1.0, fee_entry=0.2)
        )

        d2 = led.record_decision(
            _make_decision(
                ts=entry_ts,
                pair=comm_meta.symbol,
                tf="1d",
                setup="C14",
                entry=50.0,
                stop=45.0,
                target=60.0,
                pvid=pvid,
                features={"instrument_id": comm_meta.instrument_id, "exit_policy": "EX-A"},
            )
        )
        led.record_trade_entry(
            L.TradeEntry(trade_id=2, decision_id=d2, entry_ts=entry_ts, entry_price=50.0, qty=4.0, leverage=1.0, fee_entry=1.0)
        )
    finally:
        led.close()

    status_path.write_text(
        json.dumps(
            {
                "schema": "engine-status/1",
                "mode": "paper",
                "live_execution_disabled": True,
                "open_positions": [
                    {"trade_id": 1, "instrument_id": btc_meta.instrument_id, "stop": 95.0, "qty": 2.0, "partial_taken": False},
                    {"trade_id": 2, "instrument_id": comm_meta.instrument_id, "stop": 45.0, "qty": 2.0, "partial_taken": True},
                ],
            }
        ),
        encoding="utf-8",
    )

    lock_held: list[bool] = []

    def mock_http(url: str, params: dict[str, Any] | None = None, **_: Any) -> tuple[int, Any]:
        if lock_path.exists():
            with lock_path.open("a+b") as lf:
                try:
                    fcntl.flock(lf.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
                    lock_held.append(False)
                except BlockingIOError:
                    lock_held.append(True)
        else:
            lock_held.append(False)

        if "api.binance.com/api/v3/klines" in url:
            # BTC son kapanış 101 ama 5m fitil 94.0 -> stop=95.0 tetiklenmeli!
            return 200, [[1, "100", "102", "94.0", "101.0", "10"]]
        # Commodity Yahoo chart -> fiyat 55 (stop üstünde)
        return 200, {
            "chart": {
                "result": [
                    {
                        "meta": {"regularMarketPrice": 55.0},
                        "indicators": {"quote": [{"close": [55.0], "high": [56.0], "low": [54.0]}]},
                    }
                ]
            }
        }

    res = WATCHER.run_live_stop_watch(
        learner_dir=learner_dir,
        state_lock_path=lock_path,
        now_override=now,
        mode="paper",
        http_get=mock_http,
    )
    assert lock_held and all(v is False for v in lock_held)
    assert res["closed"] == 1
    assert res["updated_marks"] == 1

    # Kapanış bildiriminde bars_held == 3 (12 saat / 4h)
    notifs = [json.loads(line) for line in (learner_dir / "notifications_main.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(notifs) == 1
    assert notifs[0]["trade_id"] == 1
    assert notifs[0]["bars_held"] == 3

    # Açık kalan emtia pozisyonunda partial_taken=True kalan miktar (2.0) ve contract_multiplier uygulanmış olmalı
    updated_status = json.loads(status_path.read_text(encoding="utf-8"))
    assert len(updated_status["open_positions"]) == 1
    pos2 = updated_status["open_positions"][0]
    assert pos2["trade_id"] == 2
    assert pos2["qty"] == pytest.approx(2.0)
    assert pos2["partial_taken"] is True
    expected_mult = float(comm_meta.contract_multiplier)
    _, y_mult = WATCHER.MMU.resolve_yahoo_symbol(comm_meta)
    expected_px = 55.0 * y_mult
    assert pos2["unrealized_pnl_usd"] == pytest.approx((expected_px - 50.0) * 2.0 * expected_mult, rel=1e-4)
    assert pos2["notional_usd"] == pytest.approx(2.0 * expected_px * expected_mult, rel=1e-4)


# ---------------------------------------------------------------------------
# 6. Snapshot Alt Dizin İzni (0o755) Testi
# ---------------------------------------------------------------------------
def test_publish_snapshot_chmods_subdirectories_0755_under_strict_umask(tmp_path: Path):
    src = tmp_path / "src_learner"
    dst = tmp_path / "dst_panel"
    (src / "olcum").mkdir(parents=True)
    (src / "ml1_ogren").mkdir(parents=True)
    (src / "status.json").write_text('{"mode":"paper"}\n', encoding="utf-8")
    (src / "olcum" / "ozet.json").write_text('{"ok":true}\n', encoding="utf-8")
    (src / "ml1_ogren" / "durum.json").write_text('{"aktif":true}\n', encoding="utf-8")

    old_umask = os.umask(0o077)
    try:
        SYNC.publish_snapshot(src, dst)
    finally:
        os.umask(old_umask)

    current = (dst / "current").resolve()
    assert stat.S_IMODE(current.stat().st_mode) == 0o755
    assert stat.S_IMODE((current / "olcum").stat().st_mode) == 0o755
    assert stat.S_IMODE((current / "ml1_ogren").stat().st_mode) == 0o755


# ---------------------------------------------------------------------------
# 7. Systemd Birim Zırhlama Testi
# ---------------------------------------------------------------------------
def test_systemd_units_hardened_and_ml1_calibration_added():
    sd = REPO_TRADER / "deploy" / "systemd"

    crypto_svc = (sd / "sg-crypto29-bridge.service").read_text(encoding="utf-8")
    assert "flock" not in crypto_svc
    assert "TimeoutStartSec=300s" in crypto_svc
    assert "--state-lock" in crypto_svc

    watcher_svc = (sd / "sg-live-stop-watcher.service").read_text(encoding="utf-8")
    assert "flock" not in watcher_svc
    assert "TimeoutStartSec=180s" in watcher_svc
    assert "--state-lock" in watcher_svc

    for daily in ("sg-bist-daily.service", "sg-us-daily.service", "sg-commodity-daily.service"):
        assert "TimeoutStartSec=300s" in (sd / daily).read_text(encoding="utf-8")

    us_timer = (sd / "sg-us-daily.timer").read_text(encoding="utf-8")
    assert "21:18:00 UTC" in us_timer
    assert "RandomizedDelaySec=15" in us_timer

    comm_timer = (sd / "sg-commodity-daily.timer").read_text(encoding="utf-8")
    assert "22:18:00 UTC" in comm_timer
    assert "RandomizedDelaySec=15" in comm_timer

    cal_svc = (sd / "sg-ml1-calibration.service").read_text(encoding="utf-8")
    assert "ml1_paper_calibration.py" in cal_svc
    cal_timer = (sd / "sg-ml1-calibration.timer").read_text(encoding="utf-8")
    assert "22:40:00 UTC" in cal_timer
    assert "Unit=sg-ml1-calibration.service" in cal_timer
