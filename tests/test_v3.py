import copy

import pandas as pd

from sgbot.backtest import Market, plan_trade, run
from sgbot.strategy import build_frames, candidates
from conftest import synth

FUND = pd.DataFrame({"rate": []}, index=pd.DatetimeIndex([]))


def v2cfg(cfg):
    c = copy.deepcopy(cfg)
    c["v2"] = {"stop_floor_atr1h": 2.0, "max_cost_r": 0.15, "hold_hours": 96}
    return c


def v3cfg(cfg):
    c = v2cfg(cfg)
    c["v3"] = {"max_cost_r": 0.10, "hold_cap_hours": 240}
    return c


def _trades(c, df):
    return run(c, Market(df, FUND), candidates(c, build_frames(c, df)))


def test_v3_absent_identical_to_v2(cfg):
    df = synth(n=20000, seed=3, vol=0.004)
    c2 = v2cfg(cfg)
    c2["v3"] = None  # blok yok sayılır
    a, b = _trades(v2cfg(cfg), df), _trades(c2, df)
    assert len(a) > 5
    pd.testing.assert_frame_equal(a, b, check_exact=True)
    # düşük vol'da v3 farklı sonuç vermeli (testin anlamlı olduğunu doğrular)
    lo = synth(n=20000, seed=3, vol=0.0004)
    x, y = _trades(v2cfg(cfg), lo), _trades(v3cfg(cfg), lo)
    assert len(x) != len(y) or not x["risk"].equals(y["risk"])


def test_v3_cost_le_010R(cfg):
    df = synth(n=20000, seed=3, vol=0.0004)  # düşük vol: v2 filtresi hep takılırdı
    c = v3cfg(cfg)
    t = _trades(c, df)
    assert len(t) > 5
    k = c["costs"]
    rt = 2 * k["taker"] + k["slip"] + k["slip_stop"]
    assert (rt * t["entry"] / t["risk"] <= 0.10 + 1e-12).all()


def test_v3_time_exit_scaling_and_cap(cfg):
    c = v3cfg(cfg)
    k = c["costs"]
    rt = 2 * k["taker"] + k["slip"] + k["slip_stop"]
    entry = 100.0
    cf = rt * entry / 0.10  # BTC maliyetleri: 0.0017*100/0.1 = 1.7
    # v2 stopu maliyet tabanının üstünde -> v3 değişmez, 96h = 384 bar
    _, risk, _, n = plan_trade(c, "1h", 1, entry, 1.0, entry - 2 * cf, float("nan"), 0.0)
    assert abs(risk - 2 * cf) < 1e-12 and n == 384
    # v2 stopu 0.5 -> v3 stopu cf; saat = 96*(cf/0.5)^2 (sınır altında kalacak şekilde)
    v2_stop = cf / 1.2
    _, risk, _, n = plan_trade(c, "1h", 1, entry, 1.0, entry - v2_stop, float("nan"), 0.0)
    assert abs(risk - cf) < 1e-12 and n == round(96 * 1.2 ** 2 * 4)
    # büyük oran -> 240h sınırı = 960 bar
    _, risk, _, n = plan_trade(c, "1h", 1, entry, 1.0, entry - cf / 5, float("nan"), 0.0)
    assert n == 960
