"""Faz 1 — İndikatör Motoru Eşitlik ve Regresyon Testleri.

trader_core.indicators (pandas/numpy) ile trader_engine.swing.indicators (saf Python)
arasında EMA, ATR, SMA, True Range, RSI ve Bollinger hesaplarının makine hassasiyetinde
(< 1e-12) birebir aynı sonuç ürettiğini ve NaN durum taşıma politikasının korunduğunu doğrular.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from trader_core import indicators as tc
from trader_core.regime import classify_last
from trader_engine.swing import indicators as sw


def _make_ohlcv(seed: int = 42, n: int = 200) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 100.0 + np.cumsum(rng.normal(0.15, 2.2, size=n))
    high = close + rng.uniform(0.4, 3.2, size=n)
    low = close - rng.uniform(0.4, 3.2, size=n)
    open_ = np.r_[close[0], close[:-1]]
    vol = rng.uniform(1000.0, 50000.0, size=n)
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": vol})


def _assert_series_equal(a, b, atol: float = 1e-12) -> None:
    arr_a = np.asarray(a, dtype=float)
    arr_b = np.asarray(b, dtype=float)
    assert arr_a.shape == arr_b.shape
    nan_a = np.isnan(arr_a)
    nan_b = np.isnan(arr_b)
    assert np.array_equal(nan_a, nan_b), f"NaN maskesi uyusmuyor: {np.where(nan_a != nan_b)}"
    valid = ~nan_a
    if valid.any():
        max_diff = float(np.max(np.abs(arr_a[valid] - arr_b[valid])))
        assert max_diff < atol, f"Maksimum fark cok yuksek: {max_diff}"


@pytest.mark.parametrize("seed", [7, 42, 123])
@pytest.mark.parametrize("length", [5, 14, 20, 50])
def test_ema_and_atr_parity_with_swing_indicators(seed: int, length: int) -> None:
    df = _make_ohlcv(seed=seed, n=220)
    h, l, c = df["high"].tolist(), df["low"].tolist(), df["close"].tolist()

    _assert_series_equal(tc.ema(df["close"], length), sw.ema(c, length))
    _assert_series_equal(tc.ema(df["close"], length), tc.ema_np(df["close"].to_numpy(), length))
    _assert_series_equal(tc.atr(df, length), sw.wilder_atr(h, l, c, length))
    _assert_series_equal(tc.sma(df["close"], length), sw.sma(c, length))


def test_tr_rsi_bollinger_parity() -> None:
    df = _make_ohlcv(seed=99, n=200)
    h, l, c = df["high"].tolist(), df["low"].tolist(), df["close"].tolist()

    _assert_series_equal(tc.true_range(df), sw.true_range(h, l, c))
    _assert_series_equal(tc.rsi(c, 14), sw.wilder_rsi(c, 14))
    m1, lo1, hi1 = tc.bollinger(c, 20, 2.0)
    m2, hi2, lo2, _ = sw.bollinger_bands(c, 20, 2.0)
    _assert_series_equal(m1, m2)
    _assert_series_equal(hi1, hi2)
    _assert_series_equal(lo1, lo2)


def test_nan_warmup_and_state_carrying_policy() -> None:
    s = pd.Series([np.nan, 10.0, 20.0, np.nan, 30.0, 40.0, 50.0], name="px")
    res = tc.ema(s, 3)
    assert res.name == "px"
    # Ilk 3 gecerli deger: 10, 20, 30 -> index 4'te SMA tohumu = 20.0
    assert np.isnan(res.iloc[0])
    assert np.isnan(res.iloc[1])
    assert np.isnan(res.iloc[2])
    assert np.isnan(res.iloc[3])
    assert res.iloc[4] == pytest.approx(20.0)
    # Sonraki adimlarda alpha = 2/(3+1) = 0.5
    assert res.iloc[5] == pytest.approx(30.0)
    assert res.iloc[6] == pytest.approx(40.0)


def test_mid_series_nan_carries_state() -> None:
    s = pd.Series([10.0, 20.0, 30.0, np.nan, 40.0])
    res = tc.ema(s, 3)
    assert res.iloc[2] == pytest.approx(20.0)
    assert np.isnan(res.iloc[3])
    assert res.iloc[4] == pytest.approx(30.0)


def test_edge_cases_length_one_and_short_series() -> None:
    s = pd.Series([5.0, 10.0, 15.0])
    _assert_series_equal(tc.ema(s, 1), sw.ema(s.tolist(), 1))
    assert tc.ema(s, 5).isna().all()
    assert tc.ema(pd.Series([np.nan, np.nan, np.nan]), 2).isna().all()


def test_regime_classify_last_smoke() -> None:
    df = _make_ohlcv(seed=11, n=180)
    res = classify_last(df)
    assert res.regime is not None
    assert res.atr is not None and res.atr > 0
