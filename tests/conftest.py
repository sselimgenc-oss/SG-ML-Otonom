import copy
import numpy as np
import pandas as pd
import pytest
import yaml

from btcbot.data import load_cfg


@pytest.fixture(scope="session")
def cfg():
    return load_cfg("config.yaml")


def synth(n=12000, seed=1, drift=0.0, vol=0.002, start="2021-01-01"):
    """Sürüklenmesiz (varsayılan) geometrik rastgele yürüyüş 15m barları."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=n, freq="15min")
    c = 20000 * np.exp(np.cumsum(rng.normal(drift, vol, n)))
    o = np.r_[c[0], c[:-1]]
    hi = np.maximum(o, c) * (1 + np.abs(rng.normal(0, vol / 2, n)))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, vol / 2, n)))
    v = rng.uniform(100, 200, n)
    df = pd.DataFrame({"open": o, "high": hi, "low": lo, "close": c, "volume": v,
                       "taker_buy_base": v * rng.uniform(0.4, 0.6, n), "trades": rng.integers(500, 900, n).astype(float)}, index=idx)
    df.index.name = "time"
    return df


@pytest.fixture(scope="session")
def df15():
    return synth()


def zero_cost(cfg):
    c = copy.deepcopy(cfg)
    c["costs"] = {"taker": 0.0, "slip": 0.0, "slip_stop": 0.0, "funding_default_8h": 0.0}
    return c
