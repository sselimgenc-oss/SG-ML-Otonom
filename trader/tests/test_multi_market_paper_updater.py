"""ABD 30, BIST 30 ve Emtia 9 (69 Enstrüman) Günlük Mum Kapanışı ve Tazelik Kontrolü Testleri."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from trader_engine.errors import LiveExecutionDisabledError
from trader_engine.instruments import load_universe_config
from trader_engine.market_calendar import load_production_calendars

UTC = timezone.utc
REPO_TRADER = Path(__file__).resolve().parents[1]


def _load_mod():
    spec = importlib.util.spec_from_file_location(
        "multi_market_paper_updater", REPO_TRADER / "scripts" / "multi_market_paper_updater.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["multi_market_paper_updater"] = mod
    spec.loader.exec_module(mod)
    return mod


def _yahoo_payload(
    timestamps: list[int],
    closes: list[float],
    *,
    meta: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    opens = [c - 1.0 for c in closes]
    highs = [c + 2.0 for c in closes]
    lows = [c - 2.0 for c in closes]
    vols = [100_000 for _ in closes]
    result: dict[str, Any] = {
        "timestamp": timestamps,
        "indicators": {
            "quote": [
                {
                    "open": opens,
                    "high": highs,
                    "low": lows,
                    "close": closes,
                    "volume": vols,
                }
            ]
        },
    }
    if meta is not None:
        result["meta"] = meta
    return 200, {"chart": {"result": [result]}}


def _get_inst(inst_id: str):
    u = load_universe_config(REPO_TRADER / "config" / "universe.production.json", allow_fixture=False)
    for inst in u.instruments:
        if inst.instrument_id == inst_id:
            return inst
    raise KeyError(inst_id)


def test_keyless_blocks_live_mode_and_research_db(tmp_path: Path):
    mod = _load_mod()
    now = datetime(2026, 12, 15, 16, 0, tzinfo=UTC)
    with pytest.raises(LiveExecutionDisabledError):
        mod.run_multi_market_update(
            bars_db_path=tmp_path / "paper_live_bars.sqlite",
            learner_dir=tmp_path / "learner",
            status_out_path=tmp_path / "status.json",
            now_override=now,
            mode="live",
        )
    with pytest.raises(ValueError, match="faz_d_bars.sqlite"):
        mod.run_multi_market_update(
            bars_db_path=tmp_path / "faz_d_bars.sqlite",
            learner_dir=tmp_path / "learner",
            status_out_path=tmp_path / "status.json",
            now_override=now,
            mode="paper",
        )


def test_keyless_updates_all_69_us_bist_commodity_with_closed_bars_only(tmp_path: Path):
    mod = _load_mod()
    # 14:00 UTC: BIST (17:00 TRT), ABD (09:00 EST) ve Emtia seansları henüz açık -> 2026-12-15 barı atılmalı.
    now = datetime(2026, 12, 15, 14, 0, tzinfo=UTC)
    closed_ts = int(datetime(2026, 12, 14, 0, 0, tzinfo=UTC).timestamp())
    open_today_ts = int(datetime(2026, 12, 15, 0, 0, tzinfo=UTC).timestamp())

    def _mock_yahoo(url: str, *, params=None, timeout=None):
        return _yahoo_payload([closed_ts, open_today_ts], [205.0, 208.0])

    db_path = tmp_path / "paper_live_bars.sqlite"
    res = mod.run_multi_market_update(
        bars_db_path=db_path,
        learner_dir=tmp_path / "learner",
        status_out_path=tmp_path / "multi_status.json",
        now_override=now,
        http_get=_mock_yahoo,
    )

    assert res["api_key_required"] is False
    assert res["markets"]["us"]["updated"] == 30
    assert res["markets"]["bist"]["updated"] == 30
    assert res["markets"]["commodity"]["updated"] == 9

    con = sqlite3.connect(str(db_path))
    try:
        total = con.execute("SELECT COUNT(*) FROM market_bars").fetchone()[0]
        assert total == 69
        coffee_c = con.execute(
            "SELECT close FROM market_bars WHERE instrument_id = 'GLOBAL:COFFEE:SPOT'"
        ).fetchone()[0]
        assert abs(coffee_c - 2.05) < 1e-6
    finally:
        con.close()


def test_bist_same_day_close_respects_closing_auction():
    mod = _load_mod()
    cals = load_production_calendars(REPO_TRADER / "config" / "calendars")
    thyao = _get_inst("BIST:THYAO:EQUITY")
    cal = cals.get(thyao.calendar_id, allow_fixture=False)

    # Yahoo BIST regular.end = 15:00 UTC (18:00 TRT), takvimde kapanış müzayedesi 18:10 TRT (15:10 UTC).
    bar_ts_16 = int(datetime(2026, 12, 16, 6, 30, tzinfo=UTC).timestamp())
    bar_ts_17 = int(datetime(2026, 12, 17, 6, 30, tzinfo=UTC).timestamp())
    meta_bist = {
        "exchangeTimezoneName": "Europe/Istanbul",
        "currentTradingPeriod": {
            "regular": {
                "start": int(datetime(2026, 12, 17, 6, 30, tzinfo=UTC).timestamp()),
                "end": int(datetime(2026, 12, 17, 15, 0, tzinfo=UTC).timestamp()),
            }
        },
    }

    def _mock_yahoo(url: str, *, params=None, timeout=None):
        return _yahoo_payload([bar_ts_16, bar_ts_17], [300.0, 305.0], meta=meta_bist)

    # 15:05 UTC (18:05 TRT) -> müzayede henüz bitmedi, 17 Aralık mumu atılmalı
    bars_before, _ = mod.fetch_yahoo_closed_1d_with_meta(
        thyao,
        now_utc=datetime(2026, 12, 17, 15, 5, tzinfo=UTC),
        calendar_spec=cal,
        http_get=_mock_yahoo,
    )
    assert len(bars_before) == 1
    assert bars_before[-1].open_ts == datetime(2026, 12, 16, 0, 0, tzinfo=UTC)

    # 15:20 UTC (18:20 TRT) -> aynı gün kapanışı (15:10 UTC) kesinleşti, 17 Aralık mumu alınmalı
    bars_after, _ = mod.fetch_yahoo_closed_1d_with_meta(
        thyao,
        now_utc=datetime(2026, 12, 17, 15, 20, tzinfo=UTC),
        calendar_spec=cal,
        http_get=_mock_yahoo,
    )
    assert len(bars_after) == 2
    assert bars_after[-1].open_ts == datetime(2026, 12, 17, 0, 0, tzinfo=UTC)
    assert bars_after[-1].close_ts == datetime(2026, 12, 17, 15, 10, tzinfo=UTC)


def test_us_dst_summer_winter_and_early_close():
    mod = _load_mod()
    cals = load_production_calendars(REPO_TRADER / "config" / "calendars")
    aapl = _get_inst("NASDAQ:AAPL:EQUITY")
    cal = cals.get(aapl.calendar_id, allow_fixture=False)

    # 1) Yaz saati (EDT, UTC-4): 2026-07-15 kapanış 16:00 EDT = 20:00 UTC
    ts_summer = int(datetime(2026, 7, 15, 13, 30, tzinfo=UTC).timestamp())
    meta_summer = {
        "exchangeTimezoneName": "America/New_York",
        "currentTradingPeriod": {
            "regular": {
                "start": int(datetime(2026, 7, 15, 13, 30, tzinfo=UTC).timestamp()),
                "end": int(datetime(2026, 7, 15, 20, 0, tzinfo=UTC).timestamp()),
            }
        },
    }
    b_summer_pre, _ = mod.fetch_yahoo_closed_1d_with_meta(
        aapl,
        now_utc=datetime(2026, 7, 15, 19, 55, tzinfo=UTC),
        calendar_spec=cal,
        http_get=lambda *a, **k: _yahoo_payload([ts_summer], [210.0], meta=meta_summer),
    )
    assert b_summer_pre == []
    b_summer_post, _ = mod.fetch_yahoo_closed_1d_with_meta(
        aapl,
        now_utc=datetime(2026, 7, 15, 20, 5, tzinfo=UTC),
        calendar_spec=cal,
        http_get=lambda *a, **k: _yahoo_payload([ts_summer], [210.0], meta=meta_summer),
    )
    assert len(b_summer_post) == 1
    assert b_summer_post[0].close_ts == datetime(2026, 7, 15, 20, 0, tzinfo=UTC)

    # 2) Kış saati (EST, UTC-5): 2026-12-15 kapanış 16:00 EST = 21:00 UTC
    ts_winter = int(datetime(2026, 12, 15, 14, 30, tzinfo=UTC).timestamp())
    b_winter_pre, _ = mod.fetch_yahoo_closed_1d_with_meta(
        aapl,
        now_utc=datetime(2026, 12, 15, 20, 30, tzinfo=UTC),
        calendar_spec=cal,
        http_get=lambda *a, **k: _yahoo_payload([ts_winter], [230.0]),
    )
    assert b_winter_pre == []
    b_winter_post, _ = mod.fetch_yahoo_closed_1d_with_meta(
        aapl,
        now_utc=datetime(2026, 12, 15, 21, 5, tzinfo=UTC),
        calendar_spec=cal,
        http_get=lambda *a, **k: _yahoo_payload([ts_winter], [230.0]),
    )
    assert len(b_winter_post) == 1
    assert b_winter_post[0].close_ts == datetime(2026, 12, 15, 21, 0, tzinfo=UTC)

    # 3) ABD erken kapanış: 2026-11-27 (Black Friday) 13:00 EST = 18:00 UTC (takvim ve sağlayıcı ile)
    ts_early = int(datetime(2026, 11, 27, 14, 30, tzinfo=UTC).timestamp())
    b_early_pre, _ = mod.fetch_yahoo_closed_1d_with_meta(
        aapl,
        now_utc=datetime(2026, 11, 27, 17, 55, tzinfo=UTC),
        calendar_spec=cal,
        http_get=lambda *a, **k: _yahoo_payload([ts_early], [225.0]),
    )
    assert b_early_pre == []
    b_early_post, _ = mod.fetch_yahoo_closed_1d_with_meta(
        aapl,
        now_utc=datetime(2026, 11, 27, 18, 5, tzinfo=UTC),
        calendar_spec=cal,
        http_get=lambda *a, **k: _yahoo_payload([ts_early], [225.0]),
    )
    assert len(b_early_post) == 1
    assert b_early_post[0].close_ts == datetime(2026, 11, 27, 18, 0, tzinfo=UTC)


def test_commodity_distinct_provider_sessions_no_hardcoded_utc():
    mod = _load_mod()
    cals = load_production_calendars(REPO_TRADER / "config" / "calendars")
    ukoil = _get_inst("GLOBAL:UKOIL:SPOT")
    wheat = _get_inst("GLOBAL:WHEAT:SPOT")
    gold = _get_inst("GLOBAL:XAUUSD:SPOT")
    cal_cme = cals.get(gold.calendar_id, allow_fixture=False)

    # 19:30 UTC'de üç emtianın sağlayıcı seans bitişleri farklıdır (sabit piyasa UTC saati yok):
    # - UKOIL (ICE): 18:00 UTC -> KAPALI
    # - WHEAT (CBOT): 19:20 UTC -> KAPALI
    # - XAUUSD (COMEX): 22:00 UTC -> HÂLÂ AÇIK
    now_u = datetime(2026, 12, 17, 19, 30, tzinfo=UTC)
    ts_16 = int(datetime(2026, 12, 16, 14, 0, tzinfo=UTC).timestamp())
    ts_17 = int(datetime(2026, 12, 17, 14, 0, tzinfo=UTC).timestamp())

    meta_ukoil = {
        "exchangeTimezoneName": "Europe/London",
        "currentTradingPeriod": {
            "regular": {
                "start": int(datetime(2026, 12, 17, 8, 0, tzinfo=UTC).timestamp()),
                "end": int(datetime(2026, 12, 17, 18, 0, tzinfo=UTC).timestamp()),
            }
        },
    }
    meta_wheat = {
        "exchangeTimezoneName": "America/Chicago",
        "currentTradingPeriod": {
            "regular": {
                "start": int(datetime(2026, 12, 17, 14, 30, tzinfo=UTC).timestamp()),
                "end": int(datetime(2026, 12, 17, 19, 20, tzinfo=UTC).timestamp()),
            }
        },
    }
    meta_gold = {
        "exchangeTimezoneName": "America/New_York",
        "currentTradingPeriod": {
            "regular": {
                "start": int(datetime(2026, 12, 17, 13, 20, tzinfo=UTC).timestamp()),
                "end": int(datetime(2026, 12, 17, 22, 0, tzinfo=UTC).timestamp()),
            }
        },
    }

    b_oil, _ = mod.fetch_yahoo_closed_1d_with_meta(
        ukoil,
        now_utc=now_u,
        calendar_spec=cal_cme,
        http_get=lambda *a, **k: _yahoo_payload([ts_16, ts_17], [73.0, 74.5], meta=meta_ukoil),
    )
    b_wheat, _ = mod.fetch_yahoo_closed_1d_with_meta(
        wheat,
        now_utc=now_u,
        calendar_spec=cal_cme,
        http_get=lambda *a, **k: _yahoo_payload([ts_16, ts_17], [550.0, 560.0], meta=meta_wheat),
    )
    b_gold, _ = mod.fetch_yahoo_closed_1d_with_meta(
        gold,
        now_utc=now_u,
        calendar_spec=cal_cme,
        http_get=lambda *a, **k: _yahoo_payload([ts_16, ts_17], [2650.0, 2665.0], meta=meta_gold),
    )

    assert b_oil[-1].close_ts == datetime(2026, 12, 17, 18, 0, tzinfo=UTC)
    assert b_wheat[-1].close_ts == datetime(2026, 12, 17, 19, 20, tzinfo=UTC)
    assert abs(b_wheat[-1].close - 5.60) < 1e-6  # 0.01 ölçek korundu
    assert len(b_gold) == 1  # 17 Aralık mumu 22:00 UTC kapanışı gelmediği için atıldı
    assert b_gold[-1].open_ts == datetime(2026, 12, 16, 0, 0, tzinfo=UTC)


def test_legacy_db_next_day_midnight_no_duplicate_and_no_reprocess(tmp_path: Path, monkeypatch):
    mod = _load_mod()
    db_path = tmp_path / "paper_live_bars.sqlite"
    learner_dir = tmp_path / "learner"

    # Mevcut DB'ye tüm BIST enstrümanları için 2026-12-17 seansını eski damgayla (ertesi gün 00:00Z) önceden yaz
    u = load_universe_config(REPO_TRADER / "config" / "universe.production.json", allow_fixture=False)
    bist_ids = [i.instrument_id for i in u.instruments if i.active and i.instrument_id.startswith("BIST:")]
    con = mod.SCANNER._init_paper_bars_db(db_path)
    try:
        for iid in bist_ids:
            con.execute(
                """
                INSERT INTO market_bars (
                    instrument_id, provider, timeframe, open_ts, close_ts, available_ts,
                    open, high, low, close, volume, currency, adjustment_type, is_complete, quality_flags_json
                ) VALUES (?, 'yahoo_finance', '1d', '2026-12-17T00:00:00Z', '2026-12-18T00:00:00Z',
                          '2026-12-18T00:00:00Z', 300.0, 310.0, 295.0, 305.0, 100000.0, 'TRY', 'raw', 1, '[]')
                """,
                (iid,),
            )
        con.commit()
    finally:
        con.close()

    tracker_calls: list[dict[str, Any]] = []

    def _spy_tracker(**kwargs):
        tracker_calls.append(kwargs)
        return {"emitted_entry_notifications": 0, "closed_this_step": 0}

    monkeypatch.setattr(mod.TRACKER, "run_live_paper_step", _spy_tracker)

    bar_ts_17 = int(datetime(2026, 12, 17, 6, 30, tzinfo=UTC).timestamp())
    meta_bist = {
        "exchangeTimezoneName": "Europe/Istanbul",
        "currentTradingPeriod": {
            "regular": {
                "start": int(datetime(2026, 12, 17, 6, 30, tzinfo=UTC).timestamp()),
                "end": int(datetime(2026, 12, 17, 15, 0, tzinfo=UTC).timestamp()),
            }
        },
    }

    res = mod.run_multi_market_update(
        bars_db_path=db_path,
        learner_dir=learner_dir,
        status_out_path=tmp_path / "status.json",
        now_override=datetime(2026, 12, 17, 15, 20, tzinfo=UTC),
        markets=("bist",),
        http_get=lambda *a, **k: _yahoo_payload([bar_ts_17], [305.0], meta=meta_bist),
    )

    # Aynı seans 2. kez kaydedilmemeli, close_ts yerinde güncellenmeli, yeniden sinyal taramasına girmemeli!
    con = sqlite3.connect(str(db_path))
    try:
        cnt = con.execute(
            "SELECT COUNT(*) FROM market_bars WHERE instrument_id = 'BIST:THYAO:EQUITY' AND timeframe = '1d'"
        ).fetchone()[0]
        cts = con.execute(
            "SELECT close_ts FROM market_bars WHERE instrument_id = 'BIST:THYAO:EQUITY' AND timeframe = '1d'"
        ).fetchone()[0]
        assert cnt == 1
        assert cts == "2026-12-17T15:10:00Z"
    finally:
        con.close()

    assert res["markets"]["bist"]["fresh_ready_count"] == 30
    assert res["markets"]["bist"]["already_processed_count"] == 30
    assert res["markets"]["bist"]["eligible_for_signals_count"] == 0
    assert res["eligible_signal_instruments"] == []
    assert len(tracker_calls) == 1
    assert tracker_calls[0]["scan_new_signals"] is False
    assert tracker_calls[0]["eligible_signal_instruments"] == set()


def test_delayed_data_blocks_stale_signals_tracks_timestamps_and_keeps_stop_tracking(tmp_path: Path, monkeypatch):
    mod = _load_mod()
    db_path = tmp_path / "paper_live_bars.sqlite"
    learner_dir = tmp_path / "learner"
    status_path = tmp_path / "status.json"

    tracker_calls: list[dict[str, Any]] = []

    def _spy_tracker(**kwargs):
        tracker_calls.append(kwargs)
        return {"emitted_entry_notifications": 0, "closed_this_step": 0}

    monkeypatch.setattr(mod.TRACKER, "run_live_paper_step", _spy_tracker)

    # Koşu 1 (16 Aralık 15:20 UTC): taze 16 Aralık verisi geldi -> başarılı veri zamanı kaydedilir
    ts_16 = int(datetime(2026, 12, 16, 6, 30, tzinfo=UTC).timestamp())
    meta_16 = {
        "exchangeTimezoneName": "Europe/Istanbul",
        "currentTradingPeriod": {
            "regular": {
                "start": int(datetime(2026, 12, 16, 6, 30, tzinfo=UTC).timestamp()),
                "end": int(datetime(2026, 12, 16, 15, 0, tzinfo=UTC).timestamp()),
            }
        },
    }
    res1 = mod.run_multi_market_update(
        bars_db_path=db_path,
        learner_dir=learner_dir,
        status_out_path=status_path,
        now_override=datetime(2026, 12, 16, 15, 20, tzinfo=UTC),
        markets=("bist",),
        http_get=lambda *a, **k: _yahoo_payload([ts_16], [300.0], meta=meta_16),
    )
    assert res1["last_attempt_utc"] == "2026-12-16T15:20:00Z"
    assert res1["last_successful_data_utc"] == "2026-12-16T15:20:00Z"
    assert res1["markets"]["bist"]["eligible_for_signals_count"] == 30
    assert tracker_calls[0]["scan_new_signals"] is True

    # Koşu 2 (17 Aralık 15:20 UTC): sağlayıcı gecikti, yalnızca eski 16 Aralık mumu dönüyor!
    res2 = mod.run_multi_market_update(
        bars_db_path=db_path,
        learner_dir=learner_dir,
        status_out_path=status_path,
        now_override=datetime(2026, 12, 17, 15, 20, tzinfo=UTC),
        markets=("bist",),
        http_get=lambda *a, **k: _yahoo_payload([ts_16], [300.0], meta=meta_16),
    )
    assert res2["last_attempt_utc"] == "2026-12-17T15:20:00Z"
    assert res2["last_successful_data_utc"] == "2026-12-16T15:20:00Z"
    assert res2["markets"]["bist"]["last_attempt_utc"] == "2026-12-17T15:20:00Z"
    assert res2["markets"]["bist"]["last_successful_data_utc"] == "2026-12-16T15:20:00Z"
    assert res2["markets"]["bist"]["fresh_ready_count"] == 0
    assert res2["markets"]["bist"]["stale_or_missing_count"] == 30
    assert res2["markets"]["bist"]["eligible_for_signals_count"] == 0
    assert res2["markets"]["bist"]["status"] == "stale_or_delayed"

    # Açık pozisyonların stop takibi (run_live_paper_step) yine de çalışır, ancak yeni sinyal taraması KAPALI!
    assert len(tracker_calls) == 2
    assert tracker_calls[1]["scan_new_signals"] is False
    assert tracker_calls[1]["eligible_signal_instruments"] == set()


def test_rerun_same_session_is_idempotent(tmp_path: Path, monkeypatch):
    mod = _load_mod()
    db_path = tmp_path / "paper_live_bars.sqlite"
    learner_dir = tmp_path / "learner"
    status_path = tmp_path / "status.json"

    tracker_calls: list[dict[str, Any]] = []

    def _spy_tracker(**kwargs):
        tracker_calls.append(kwargs)
        return {"emitted_entry_notifications": 0, "closed_this_step": 0}

    monkeypatch.setattr(mod.TRACKER, "run_live_paper_step", _spy_tracker)

    ts_17 = int(datetime(2026, 12, 17, 6, 30, tzinfo=UTC).timestamp())
    meta_17 = {
        "exchangeTimezoneName": "Europe/Istanbul",
        "currentTradingPeriod": {
            "regular": {
                "start": int(datetime(2026, 12, 17, 6, 30, tzinfo=UTC).timestamp()),
                "end": int(datetime(2026, 12, 17, 15, 0, tzinfo=UTC).timestamp()),
            }
        },
    }

    res1 = mod.run_multi_market_update(
        bars_db_path=db_path,
        learner_dir=learner_dir,
        status_out_path=status_path,
        now_override=datetime(2026, 12, 17, 15, 20, tzinfo=UTC),
        markets=("bist",),
        http_get=lambda *a, **k: _yahoo_payload([ts_17], [305.0], meta=meta_17),
    )
    assert res1["markets"]["bist"]["eligible_for_signals_count"] == 30
    assert res1["markets"]["bist"]["already_processed_count"] == 0
    assert tracker_calls[0]["scan_new_signals"] is True

    # Aynı seans 15 dk sonra tekrar çalışır -> yeni sinyal taraması yapılmaz, DB'de tek satır kalır
    res2 = mod.run_multi_market_update(
        bars_db_path=db_path,
        learner_dir=learner_dir,
        status_out_path=status_path,
        now_override=datetime(2026, 12, 17, 15, 35, tzinfo=UTC),
        markets=("bist",),
        http_get=lambda *a, **k: _yahoo_payload([ts_17], [305.0], meta=meta_17),
    )
    assert res2["markets"]["bist"]["eligible_for_signals_count"] == 0
    assert res2["markets"]["bist"]["already_processed_count"] == 30
    assert tracker_calls[1]["scan_new_signals"] is False
    assert tracker_calls[1]["eligible_signal_instruments"] == set()

    con = sqlite3.connect(str(db_path))
    try:
        total = con.execute("SELECT COUNT(*) FROM market_bars WHERE timeframe = '1d'").fetchone()[0]
        assert total == 30
    finally:
        con.close()


def test_state_lock_is_outside_fetch_and_covers_tracker(tmp_path: Path, monkeypatch):
    import fcntl

    mod = _load_mod()
    lock_path = tmp_path / "paper-state.lock"
    lock_path.touch()

    def probe_exclusive(nonblocking: bool) -> None:
        with lock_path.open("r+") as fd:
            flags = fcntl.LOCK_EX | (fcntl.LOCK_NB if nonblocking else 0)
            fcntl.flock(fd, flags)
            fcntl.flock(fd, fcntl.LOCK_UN)

    def http_probe(*args, **kwargs):
        probe_exclusive(nonblocking=True)
        return _yahoo_payload([ts_17], [305.0], meta=meta_17)

    ts_17 = int(datetime(2026, 12, 17, 6, 30, tzinfo=UTC).timestamp())
    meta_17 = {"exchangeTimezoneName": "Europe/Istanbul", "currentTradingPeriod": {"regular": {
        "start": ts_17, "end": int(datetime(2026, 12, 17, 15, 0, tzinfo=UTC).timestamp())}}}
    tracker_seen = []

    def tracker_probe(**kwargs):
        with lock_path.open("r+") as fd:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                tracker_seen.append(True)
            else:
                fcntl.flock(fd, fcntl.LOCK_UN)
        return {"emitted_entry_notifications": 0, "closed_this_step": 0}

    monkeypatch.setattr(mod.TRACKER, "run_live_paper_step", tracker_probe)
    result = mod.run_multi_market_update(
        bars_db_path=tmp_path / "bars.sqlite", learner_dir=tmp_path / "learner",
        status_out_path=tmp_path / "status.json", now_override=datetime(2026, 12, 17, 15, 20, tzinfo=UTC),
        markets=("bist",), http_get=http_probe, state_lock_path=lock_path,
    )
    assert result["markets"]["bist"]["eligible_for_signals_count"] == 30
    assert tracker_seen


def test_older_disjoint_market_run_preserves_newer_report(tmp_path: Path, monkeypatch):
    mod = _load_mod()
    learner = tmp_path / "learner"
    learner.mkdir()
    status = learner / "multi_market_status.json"
    newer = "2026-12-16T00:00:00Z"
    us_market = {"target": 30, "status": "ok", "last_attempt_utc": newer,
                 "last_successful_data_utc": newer, "signals_found": 7}
    status.write_text(json.dumps({"schema": "multi_market_paper_updater/4", "last_attempt_utc": newer,
                                  "last_successful_data_utc": newer, "markets": {"us": us_market}}))
    state_path = learner / "daily_scan_state.json"
    state_path.write_text(json.dumps({"schema": "daily_scan_state/1", "last_attempt_utc": newer,
                                      "processed_open_ts": {}}))
    monkeypatch.setattr(mod.TRACKER, "run_live_paper_step",
                        lambda **kw: {"emitted_entry_notifications": 0, "closed_this_step": 0})
    ts = int(datetime(2026, 12, 15, 7, 0, tzinfo=UTC).timestamp())
    meta = {"exchangeTimezoneName": "Europe/Istanbul", "currentTradingPeriod": {"regular": {
        "start": ts, "end": int(datetime(2026, 12, 15, 15, 0, tzinfo=UTC).timestamp())}}}

    def run(at):
        return mod.run_multi_market_update(
            bars_db_path=tmp_path / "bars.sqlite", learner_dir=learner, status_out_path=status,
            now_override=at, markets=("bist",), http_get=lambda *a, **k: _yahoo_payload([ts], [305.0], meta=meta),
        )

    first = run(datetime(2026, 12, 15, 16, 0, tzinfo=UTC))
    assert first["markets"]["bist"]["eligible_for_signals_count"] > 0
    second = run(datetime(2026, 12, 15, 16, 15, tzinfo=UTC))
    assert second["markets"]["bist"]["eligible_for_signals_count"] == 0
    persisted = json.loads(status.read_text())
    assert persisted["markets"]["us"] == us_market
    assert persisted["last_attempt_utc"] == newer
def test_interrupted_scan_after_db_write_retries_without_duplicate(tmp_path: Path, monkeypatch):
    """Mum DB'ye yazıldıktan sonra tarama yarıda kalırsa sonraki koşu aynı seansı tekrar taramalıdır."""
    mod = _load_mod()
    db_path = tmp_path / "paper_live_bars.sqlite"
    learner_dir = tmp_path / "learner"
    status_path = tmp_path / "status.json"

    ts_17 = int(datetime(2026, 12, 17, 6, 30, tzinfo=UTC).timestamp())
    meta_17 = {
        "exchangeTimezoneName": "Europe/Istanbul",
        "currentTradingPeriod": {
            "regular": {
                "start": int(datetime(2026, 12, 17, 6, 30, tzinfo=UTC).timestamp()),
                "end": int(datetime(2026, 12, 17, 15, 0, tzinfo=UTC).timestamp()),
            }
        },
    }

    tracker_calls: list[dict[str, Any]] = []

    def _flaky_tracker(**kwargs):
        tracker_calls.append(kwargs)
        if len(tracker_calls) == 1:
            raise RuntimeError("simule edilen yarida kalan tarama")
        return {"emitted_entry_notifications": 0, "closed_this_step": 0}

    monkeypatch.setattr(mod.TRACKER, "run_live_paper_step", _flaky_tracker)

    # Koşu 1: Mumlar DB'ye yazılır, ardından run_live_paper_step hata verip yarıda kalır
    with pytest.raises(RuntimeError, match="yarida kalan"):
        mod.run_multi_market_update(
            bars_db_path=db_path,
            learner_dir=learner_dir,
            status_out_path=status_path,
            now_override=datetime(2026, 12, 17, 15, 20, tzinfo=UTC),
            markets=("bist",),
            http_get=lambda *a, **k: _yahoo_payload([ts_17], [305.0], meta=meta_17),
        )

    # DB'de 30 BIST mumu yeni close_ts ile mevcut, ancak daily_scan_state henüz kaydedilmedi
    con = sqlite3.connect(str(db_path))
    try:
        assert con.execute("SELECT COUNT(*) FROM market_bars WHERE timeframe = '1d'").fetchone()[0] == 30
    finally:
        con.close()
    assert not (learner_dir / "daily_scan_state.json").exists()

    # Koşu 2: Yarıda kalan seans yanlışlıkla "işlendi" sayılmamalı, tekrar taranmalı!
    res2 = mod.run_multi_market_update(
        bars_db_path=db_path,
        learner_dir=learner_dir,
        status_out_path=status_path,
        now_override=datetime(2026, 12, 17, 15, 25, tzinfo=UTC),
        markets=("bist",),
        http_get=lambda *a, **k: _yahoo_payload([ts_17], [305.0], meta=meta_17),
    )
    assert res2["markets"]["bist"]["fresh_ready_count"] == 30
    assert res2["markets"]["bist"]["already_processed_count"] == 0
    assert res2["markets"]["bist"]["eligible_for_signals_count"] == 30
    assert tracker_calls[1]["scan_new_signals"] is True
    assert len(tracker_calls[1]["eligible_signal_instruments"]) == 30

    # Koşu 3: Artık tarama başarıyla tamamlandığı için tekrar koşuda işlendi sayılır
    res3 = mod.run_multi_market_update(
        bars_db_path=db_path,
        learner_dir=learner_dir,
        status_out_path=status_path,
        now_override=datetime(2026, 12, 17, 15, 30, tzinfo=UTC),
        markets=("bist",),
        http_get=lambda *a, **k: _yahoo_payload([ts_17], [305.0], meta=meta_17),
    )
    assert res3["markets"]["bist"]["already_processed_count"] == 30
    assert res3["markets"]["bist"]["eligible_for_signals_count"] == 0
    assert tracker_calls[2]["scan_new_signals"] is False

    # DB'de mükerrer satır oluşmadı
    con = sqlite3.connect(str(db_path))
    try:
        assert con.execute("SELECT COUNT(*) FROM market_bars WHERE timeframe = '1d'").fetchone()[0] == 30
    finally:
        con.close()
def test_legacy_db_interrupted_save_state_still_prevents_reprocess(tmp_path: Path, monkeypatch):
    """Eski T+1 00:00Z kayıtları güncellendikten sonra _save_daily_scan_state hata verse bile 2. koşuda çift işlenmez."""
    mod = _load_mod()
    db_path = tmp_path / "paper_live_bars.sqlite"
    learner_dir = tmp_path / "learner"
    status_path = tmp_path / "status.json"

    u = load_universe_config(REPO_TRADER / "config" / "universe.production.json", allow_fixture=False)
    bist_ids = [i.instrument_id for i in u.instruments if i.active and i.instrument_id.startswith("BIST:")]
    assert len(bist_ids) == 30

    con = mod.SCANNER._init_paper_bars_db(db_path)
    try:
        for iid in bist_ids:
            con.execute(
                """
                INSERT INTO market_bars (
                    instrument_id, provider, timeframe, open_ts, close_ts, available_ts,
                    open, high, low, close, volume, currency, adjustment_type, is_complete, quality_flags_json
                ) VALUES (?, 'yahoo_finance', '1d', '2026-12-17T00:00:00Z', '2026-12-18T00:00:00Z',
                          '2026-12-18T00:00:00Z', 300.0, 310.0, 295.0, 305.0, 100000.0, 'TRY', 'raw', 1, '[]')
                """,
                (iid,),
            )
        con.commit()
    finally:
        con.close()

    bar_ts_17 = int(datetime(2026, 12, 17, 6, 30, tzinfo=UTC).timestamp())
    meta_bist = {
        "exchangeTimezoneName": "Europe/Istanbul",
        "currentTradingPeriod": {
            "regular": {
                "start": int(datetime(2026, 12, 17, 6, 30, tzinfo=UTC).timestamp()),
                "end": int(datetime(2026, 12, 17, 15, 0, tzinfo=UTC).timestamp()),
            }
        },
    }

    tracker_calls: list[dict[str, Any]] = []

    def _spy_tracker(**kwargs):
        tracker_calls.append(kwargs)
        return {"emitted_entry_notifications": 0, "closed_this_step": 0}

    monkeypatch.setattr(mod.TRACKER, "run_live_paper_step", _spy_tracker)

    orig_save = mod._save_daily_scan_state
    save_calls = {"n": 0}

    def _flaky_save(path, state):
        save_calls["n"] += 1
        if save_calls["n"] == 1:
            raise OSError("simule edilen _save_daily_scan_state hatasi")
        return orig_save(path, state)

    monkeypatch.setattr(mod, "_save_daily_scan_state", _flaky_save)

    # Koşu 1: DB damgaları güncellenir, ardından _save_daily_scan_state hata verir
    with pytest.raises(OSError, match="_save_daily_scan_state"):
        mod.run_multi_market_update(
            bars_db_path=db_path,
            learner_dir=learner_dir,
            status_out_path=status_path,
            now_override=datetime(2026, 12, 17, 15, 20, tzinfo=UTC),
            markets=("bist",),
            http_get=lambda *a, **k: _yahoo_payload([bar_ts_17], [305.0], meta=meta_bist),
        )

    # Damgalar DB'de zaten yeni değere (15:10 UTC) dönmüş, state dosyası ise yazılmamış durumda
    con = sqlite3.connect(str(db_path))
    try:
        cts = con.execute(
            "SELECT close_ts FROM market_bars WHERE instrument_id = 'BIST:THYAO:EQUITY' AND timeframe = '1d'"
        ).fetchone()[0]
        assert cts == "2026-12-17T15:10:00Z"
    finally:
        con.close()
    assert not (learner_dir / "daily_scan_state.json").exists()

    # Koşu 2: Eski seans damgası değişmiş ve önceki koşu yarıda kalmış olsa da çift işlenmemeli!
    res2 = mod.run_multi_market_update(
        bars_db_path=db_path,
        learner_dir=learner_dir,
        status_out_path=status_path,
        now_override=datetime(2026, 12, 17, 15, 25, tzinfo=UTC),
        markets=("bist",),
        http_get=lambda *a, **k: _yahoo_payload([bar_ts_17], [305.0], meta=meta_bist),
    )
    assert res2["markets"]["bist"]["fresh_ready_count"] == 30
    assert res2["markets"]["bist"]["already_processed_count"] == 30
    assert res2["markets"]["bist"]["eligible_for_signals_count"] == 0
    assert res2["eligible_signal_instruments"] == []
    assert tracker_calls[1]["scan_new_signals"] is False
    assert tracker_calls[1]["eligible_signal_instruments"] == set()


def test_commodity_ignores_yahoo_synthetic_24h_regular_window_and_uses_cme_close():
    mod = _load_mod()
    cals = load_production_calendars(REPO_TRADER / "config" / "calendars")
    gold = _get_inst("GLOBAL:XAUUSD:SPOT")
    cal_cme = cals.get(gold.calendar_id, allow_fixture=False)

    now_u = datetime(2026, 12, 18, 22, 18, tzinfo=UTC)
    ts_17 = int(datetime(2026, 12, 17, 5, 0, tzinfo=UTC).timestamp())
    ts_18 = int(datetime(2026, 12, 18, 5, 0, tzinfo=UTC).timestamp())
    meta_yahoo_24h = {
        "exchangeTimezoneName": "America/New_York",
        "currentTradingPeriod": {
            "regular": {
                "start": int(datetime(2026, 12, 18, 5, 0, tzinfo=UTC).timestamp()),
                "end": int(datetime(2026, 12, 19, 4, 59, tzinfo=UTC).timestamp()),
            }
        },
    }

    bars, meta = mod.fetch_yahoo_closed_1d_with_meta(
        gold,
        now_utc=now_u,
        calendar_spec=cal_cme,
        http_get=lambda *a, **k: _yahoo_payload([ts_17, ts_18], [2650.0, 2675.0], meta=meta_yahoo_24h),
    )
    assert len(bars) == 2
    assert bars[-1].open_ts == datetime(2026, 12, 18, 0, 0, tzinfo=UTC)
    assert bars[-1].close_ts == datetime(2026, 12, 18, 22, 0, tzinfo=UTC)

    exp_d, exp_c = mod.expected_latest_closed_session(
        gold, now_utc=now_u, meta=meta, calendar_spec=cal_cme
    )
    assert exp_d == datetime(2026, 12, 18).date()
    assert exp_c == datetime(2026, 12, 18, 22, 0, tzinfo=UTC)
