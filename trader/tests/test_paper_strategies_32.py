"""Adım 2 doğrulaması: 32 stratejili kağıt sözleşmesi ve C01..C24 çekirdek aday sinyal tarayıcısı."""
from __future__ import annotations

import copy
import importlib.util
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from trader_engine.errors import ConfigError
from trader_engine.marketdata.adapter import SWING_HOLDOUT_START, MarketBar
from trader_engine.swing.candidates import (
    CANDIDATE_IDS,
    _causal_pivot_series,
    load_paper_strategy_contract,
    scan_candidate_signals,
)
from trader_engine.swing.indicators import confirmed_pivots
from trader_engine.swing.strategies import FROZEN_8_SPECS

REPO = Path(__file__).resolve().parents[1]
UTC = timezone.utc


def _load_e5_script_module():
    script_path = REPO / "scripts" / "faz_e5_candidate_research.py"
    spec = importlib.util.spec_from_file_location("faz_e5_candidate_research_mod", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _build_synthetic_bars(
    *,
    instrument_id: str = "BINANCE:BTCUSDT:SPOT",
    start: datetime = datetime(2025, 1, 1, 0, 0, tzinfo=UTC),
    n_ltf: int = 340,
) -> tuple[list[MarketBar], list[MarketBar]]:
    """Pre-holdout (< 2026-05-01) deterministik 4h LTF ve 1d HTF mumları üretir."""
    ltf_bars: list[MarketBar] = []
    price = 100.0
    for i in range(n_ltf):
        open_ts = start + timedelta(hours=4 * i)
        close_ts = open_ts + timedelta(hours=4)
        # Yukarı trend + periyodik kısa geri çekilme + hacim artışı
        drift = 0.32
        wave = -1.6 if (i % 19 in (11, 12, 13)) else (1.9 if (i % 19 == 14) else 0.45 * math.sin(i / 5.0))
        o = price
        c = max(10.0, o + drift + wave)
        h = max(o, c) + 0.9 + (0.2 if i % 7 != 0 else 0.05)
        l = min(o, c) - 0.85 - (0.9 if i % 19 == 14 else 0.0)
        vol = 1000.0 + (2200.0 if i % 19 in (14, 15) else 150.0 * (i % 6))
        ltf_bars.append(
            MarketBar(
                instrument_id=instrument_id,
                provider="synthetic",
                timeframe="4h",
                open_ts=open_ts,
                close_ts=close_ts,
                available_ts=close_ts,
                open=round(o, 4),
                high=round(h, 4),
                low=round(l, 4),
                close=round(c, 4),
                volume=vol,
                currency="USDT",
            )
        )
        price = c

    htf_bars: list[MarketBar] = []
    n_htf = n_ltf // 6 + 30
    htf_start = start - timedelta(days=30)
    h_price = 75.0
    for j in range(n_htf):
        open_ts = htf_start + timedelta(days=j)
        close_ts = open_ts + timedelta(days=1)
        o = h_price
        c = o + 0.65 + 0.3 * math.sin(j / 7.0)
        h = max(o, c) + 1.1
        l = min(o, c) - 0.9
        htf_bars.append(
            MarketBar(
                instrument_id=instrument_id,
                provider="synthetic",
                timeframe="1d",
                open_ts=open_ts,
                close_ts=close_ts,
                available_ts=close_ts,
                open=round(o, 4),
                high=round(h, 4),
                low=round(l, 4),
                close=round(c, 4),
                volume=6000.0,
                currency="USDT",
            )
        )
        h_price = c

    return ltf_bars, htf_bars


def test_paper_strategy_contract_32_tiers_and_guards():
    contract = load_paper_strategy_contract("config/paper_strategies.json")
    assert contract["schema"] == "paper_strategies/1"
    assert contract["live_execution_disabled"] is True
    assert contract["holdout_cutoff_utc"] == "2026-05-01T00:00:00Z"

    tiers = contract["tiers"]
    main = tiers["main"]["strategies"]
    shadow = tiers["shadow"]["strategies"]
    hidden = tiers["hidden_archive"]["strategies"]

    expected_main = ['C16', 'C09', 'C10', 'C15', 'C11', 'S03A', 'S03B', 'C14', 'C06', 'C12', 'C13', 'S01A', 'S01B', 'C04', 'C01', 'C05', 'C07', 'S04A', 'S02A', 'S02B', 'C08', 'C20', 'C21', 'C03', 'C02', 'C19', 'C23', 'C24', 'C17', 'C22', 'C18', 'S05A']
    assert main == expected_main
    assert shadow == []
    assert hidden == []
    assert set(contract["exit_policies"].keys()) == set(expected_main)


def test_paper_strategy_contract_rejects_invalid_mutations(tmp_path):
    base = load_paper_strategy_contract(REPO / "config" / "paper_strategies.json")

    bad_live = copy.deepcopy(base)
    bad_live["live_execution_disabled"] = False
    p1 = tmp_path / "bad_live.json"
    p1.write_text(json.dumps(bad_live), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_paper_strategy_contract(p1)

    bad_holdout = copy.deepcopy(base)
    bad_holdout["holdout_cutoff_utc"] = "2026-06-01T00:00:00Z"
    p2 = tmp_path / "bad_holdout.json"
    p2.write_text(json.dumps(bad_holdout), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_paper_strategy_contract(p2)

    bad_dup = copy.deepcopy(base)
    bad_dup["tiers"]["shadow"]["strategies"] = [bad_dup["tiers"]["main"]["strategies"][0]]
    p3 = tmp_path / "bad_dup.json"
    p3.write_text(json.dumps(bad_dup), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_paper_strategy_contract(p3)


def test_candidate_ids_all_c01_to_c24_defined():
    assert len(CANDIDATE_IDS) == 24
    assert len(set(CANDIDATE_IDS)) == 24
    prefixes = [cid.split("_", 1)[0] for cid in CANDIDATE_IDS]
    assert prefixes == [f"C{i:02d}" for i in range(1, 25)]


def test_scan_candidate_signals_matches_faz_e5_script():
    if not (Path(__file__).resolve().parents[1] / 'scripts' / 'faz_e5_candidate_research.py').is_file():
        pytest.skip('faz_e5_candidate_research.py arşivlendi')
    e5_mod = _load_e5_script_module()
    assert tuple(e5_mod.CANDIDATE_STRATEGIES) == tuple(CANDIDATE_IDS)

    ltf_bars, htf_bars = _build_synthetic_bars()
    ph, _ = confirmed_pivots([b.high for b in ltf_bars], [b.low for b in ltf_bars], n=3)
    lh_series = _causal_pivot_series(ph, len(ltf_bars), n=3)

    expected = e5_mod.scan_instrument_timeframe(
        ltf_bars,
        htf_bars,
        instrument_id="BINANCE:BTCUSDT:SPOT",
        timeframe="4h",
        lh_series=lh_series,
    )
    actual = scan_candidate_signals(
        ltf_bars,
        htf_bars,
        instrument_id="BINANCE:BTCUSDT:SPOT",
        timeframe="4h",
        lh_series=lh_series,
    )
    actual_auto_lh = scan_candidate_signals(
        ltf_bars,
        htf_bars,
        instrument_id="BINANCE:BTCUSDT:SPOT",
        timeframe="4h",
    )

    assert len(actual) > 0
    assert actual == expected
    assert actual_auto_lh == expected

    required_keys = {
        "bar_index",
        "signal_id",
        "instrument_id",
        "strategy_id",
        "timeframe",
        "decision_ts",
        "entry_price",
        "initial_stop",
        "entry_atr",
    }
    for sig in actual:
        assert set(sig.keys()) == required_keys
        assert sig["strategy_id"] in CANDIDATE_IDS
        assert sig["decision_ts"] < SWING_HOLDOUT_START


def test_scan_candidate_signals_respects_holdout_cutoff():
    # Son barlar 2026-05-01 holdout sınırını geçse bile holdout içi sinyal üretilmemeli
    start = SWING_HOLDOUT_START - timedelta(hours=4 * 250)
    ltf_bars, htf_bars = _build_synthetic_bars(start=start, n_ltf=300)
    signals = scan_candidate_signals(
        ltf_bars,
        htf_bars,
        instrument_id="BINANCE:ETHUSDT:SPOT",
        timeframe="4h",
    )
    assert all(sig["decision_ts"] < SWING_HOLDOUT_START for sig in signals)
