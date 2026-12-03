"""Uygulama sanity testleri (spec testleri test_signals_spec.py'dedir)."""

import numpy as np
import pandas as pd
import pytest

from trader_core import ledger, regime, signals as S


def _t1_data(side="long", pullback=20):
    idx = pd.date_range("2025-01-01", periods=20, freq="1h", tz="UTC")
    df = pd.DataFrame({"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0}, index=idx)
    if side == "long":
        df.iloc[19] = [99.5, 101.0, 99.0, 100.5]
        lab = "trend_up"
    else:
        df.iloc[19] = [100.5, 101.0, 99.0, 99.5]
        lab = "trend_down"
    r = pd.DataFrame({"regime": lab, "rh": np.nan, "rl": np.nan, "rh_touches": 0, "rl_touches": 0,
                      "atr": 4.0, "atr_ratio": 1.0}, index=idx)
    return df, r


def test_params_match_ledger_and_regime():
    p = S.DEFAULT_SIGNAL_PARAMS
    for k, spec in ledger.PARAM_SPECS.items():
        if spec["kind"] == "float":
            assert S._FLOAT_SPECS[k] == (spec["lo"], spec["hi"]) or k == "pullback_ema"
    assert {k: getattr(p, k) for k in ledger.PARAM_KEYS}  # all 9 exist
    ledger._norm_params({k: getattr(p, k) for k in ledger.PARAM_KEYS})
    assert p.regime_params() == regime.DEFAULT_PARAMS


def test_params_validation():
    with pytest.raises(ValueError):
        S.SignalParams(pullback_ema=30)
    with pytest.raises(ValueError):
        S.SignalParams(pullback_ema="50")
    with pytest.raises(ValueError):
        S.SignalParams(rr_min=True)
    with pytest.raises(ValueError):
        S.SignalParams(trail_atr=float("nan"))
    with pytest.raises(ValueError):
        S.SignalParams(trigger_tf="4h")
    assert S.SignalParams(pullback_ema=50.0).pullback_ema == 50
    d = {k: getattr(S.DEFAULT_SIGNAL_PARAMS, k) for k in ledger.PARAM_KEYS}
    assert S.SignalParams.from_mapping(d) == S.DEFAULT_SIGNAL_PARAMS
    d2 = dict(d)
    d2.pop("rr_min")
    with pytest.raises(ValueError):
        S.SignalParams.from_mapping(d2)














def test_exit_helpers():
    s = S.trail_stop_path("long", 100.5, 98.4, [102.0, 103.0, 102.8], [0, 0, 0], [1.0, 1.0, 2.0], 3.0)
    assert list(s) == pytest.approx([98.4, 100.0, 100.0])
    s = S.trail_stop_path("short", 99.5, 101.6, [0, 0, 0], [98.0, 97.0, 97.2], [1.0, 1.0, 2.0], 3.0)
    assert list(s) == pytest.approx([101.6, 100.0, 100.0])
    assert not S.time_stop_due(47) and S.time_stop_due(48)
    assert not S.target_reached("long", 106.0, 105.9, 0) and S.target_reached("long", 106.0, 106.0, 0)
    assert not S.target_reached("short", 102.0, 999, 102.1) and S.target_reached("short", 102.0, 999, 102.0)
    assert S.regime_flip_exit("long", "trend_down") and not S.regime_flip_exit("long", "range")
    assert S.regime_flip_exit("short", "trend_up")


def test_input_validation():
    df, r = _t1_data()
    with pytest.raises(ValueError):
        S.compute_signals(df, r.iloc[:-1])
    with pytest.raises(ValueError):
        S.compute_signals(df.iloc[::-1], r.iloc[::-1])
    with pytest.raises(ValueError):
        S.compute_signals(df, r, params={"a": 1})
    with pytest.raises(ValueError):
        S.compute_signals(df.drop(columns="close"), r)


