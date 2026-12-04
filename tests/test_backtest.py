import numpy as np
import pandas as pd

from btcbot.backtest import Market, simulate
from btcbot.costs import net_r
from btcbot.risk import size
from conftest import zero_cost


def mk_market(rows):
    rows = list(rows) + [[100, 100.4, 99.6, 100]] * 60
    idx = pd.date_range("2022-01-01", periods=len(rows), freq="15min")
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx)
    return Market(df, pd.DataFrame({"rate": []}, index=pd.DatetimeIndex([]))), idx


def sim(cfg, mk, idx, j, side=1, stop=99.0):
    return simulate(zero_cost(cfg), mk, int(idx[j].value), "15m", side, 1.0, stop, float("nan"))


def test_backtest_fills(cfg):
    flat = [100, 100.4, 99.6, 100]
    # giriş = sinyal barından sonraki barın open'ı (j=1 -> open 100); hedef 102 sonra vurulur
    mk, idx = mk_market([flat, flat, [100, 102.5, 99.5, 102], flat])
    t = sim(cfg, mk, idx, 2)
    assert t["entry"] == 100 and t["kind"] == "target" and abs(t["r"] - 2) < 1e-12
    # aynı barda stop ve hedef -> stop önce
    mk, idx = mk_market([flat, [100, 103, 98.5, 100], flat])
    t = sim(cfg, mk, idx, 1)
    assert t["kind"] == "stop" and abs(t["r"] + 1) < 1e-12
    # gap: open stop'un altında -> open'dan dolum (-2R)
    mk, idx = mk_market([flat, [100, 100.2, 99.9, 100], [98, 98.5, 97.5, 98], flat])
    t = sim(cfg, mk, idx, 1)
    assert t["kind"] == "stop" and abs(t["r"] + 2) < 1e-12
    # zaman çıkışı: 48 bar sonra son kapanış
    rows = [flat] * 20
    rows[10] = [100, 100.5, 99.5, 100.5]
    mk, idx = mk_market(rows)
    t = sim(cfg, mk, idx, 0)
    assert t["kind"] == "time" and t["exit_t"] == int(idx[47].value) + 15 * 60 * 10**9 and abs(t["r"]) < 1e-12


def test_costs(cfg):
    H = 3600 * 10**9
    fund = {0: 0.0001, 8 * H: -0.0002}
    r = net_r(cfg, 1, 100.0, 102.0, 1.0, "target", 0, 16 * H, fund)
    exp = (102 * (1 - 0.0002) - 100 * (1 + 0.0002)) - 0.0005 * 202 - (0.0001 - 0.0002) * 100
    assert abs(r - exp) < 1e-9
    # stop çıkışı slippage 0.05%, short, funding verisi yok -> 8h için %0.01 aleyhte
    r = net_r(cfg, -1, 100.0, 101.0, 1.0, "stop", 0, 8 * H, {})
    exp = -(101 * (1 + 0.0005) - 100 * (1 - 0.0002)) - 0.0005 * 201 - 0.0001 * 100
    assert abs(r - exp) < 1e-9


def test_sizing(cfg):
    assert abs(size(cfg, 10000, 100, 99) * 1 - 50) < 1e-9          # risk %0.5
    q = size(cfg, 10000, 100, 99.9)                                  # nominal kırpma
    assert abs(q * 100 - 30000) < 1e-6
