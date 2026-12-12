from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from trader_core import signals as S
from trader_engine.strategies.registry import get_strategy, list_strategies
from trader_engine.strategies.base import StrategyContext, StrategyError, validate_table
from trader_engine.strategies.neon_v1 import SETUPS


def _make_bars(n: int, freq: str, seed: int = 42, drift: float = 0.0005) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-01-01", periods=n, freq=freq, tz="UTC")
    rets = drift + rng.normal(0.0, 0.012, size=n)
    close = 100.0 * np.exp(np.cumsum(rets))
    open_ = np.roll(close, 1)
    open_[0] = 100.0
    spread = np.abs(rng.normal(0.006, 0.004, size=n)) * close
    high = np.maximum(open_, close) + spread
    low = np.minimum(open_, close) - spread
    vol = rng.uniform(100.0, 2000.0, size=n)
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": vol}, index=idx)


def test_neon_v1_registered_and_info():
    assert "neon_v1" in list_strategies()
    st = get_strategy("neon_v1", mode="paper")
    assert st.info.name == "neon_v1"
    assert st.info.setups == SETUPS
    assert st.info.paper_allowed is True
    assert set(st.info.allowed_trigger_tfs) == {"15m", "1h"}


def test_neon_v1_set_arms():
    st = get_strategy("neon_v1", arms=["BEAR_TRAP", "DARVAS_BRK"])
    assert st._active_arms == {"BEAR_TRAP", "DARVAS_BRK"}
    with pytest.raises(StrategyError):
        get_strategy("neon_v1", arms=["UNKNOWN_SETUP"])
    with pytest.raises(StrategyError):
        st.set_arms([])


def test_neon_v1_compute_valid_table_and_zero_lookahead():
    st = get_strategy("neon_v1")
    b1h = _make_bars(1600, "1h", seed=7, drift=0.0008)
    b4h = _make_bars(400, "4h", seed=8, drift=0.002)
    params = dict(S.DEFAULT_SIGNAL_PARAMS.__dict__)
    ctx = StrategyContext(pair="BTC/USDT", D=datetime(2025, 3, 1, tzinfo=timezone.utc), tf="1h",
                          params=params, bars={"1h": b1h, "4h": b4h})
    out = st.compute(ctx)
    validate_table(out, st.info, b1h.index)
    assert len(out) == len(b1h)

    # Zero-lookahead check: altering future bars after cutoff must not change signals up to cutoff
    cut = 1000
    b1h_mut = b1h.copy()
    b1h_mut.iloc[cut:, b1h_mut.columns.get_loc("close")] *= 1.5
    b1h_mut.iloc[cut:, b1h_mut.columns.get_loc("high")] *= 1.5
    b4h_mut = b4h.copy()
    cut_4h = b4h.index.searchsorted(b1h.index[cut])
    b4h_mut.iloc[cut_4h:, b4h_mut.columns.get_loc("close")] *= 1.5

    ctx_mut = StrategyContext(pair="BTC/USDT", D=datetime(2025, 3, 1, tzinfo=timezone.utc), tf="1h",
                              params=params, bars={"1h": b1h_mut, "4h": b4h_mut})
    out_mut = st.compute(ctx_mut)
    pd.testing.assert_frame_equal(out.iloc[:cut], out_mut.iloc[:cut])


def test_learner_config_two_pairs_and_neon_v1():
    cfg_p = Path(__file__).resolve().parents[1] / "config" / "engine.learner.json"
    cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
    assert cfg["pairs"] == ["BTC/USDT", "XAU/USDT"]
    assert cfg["optional_pairs"] == ["XAU/USDT"]
    assert cfg["strategy"] == "neon_v1"
