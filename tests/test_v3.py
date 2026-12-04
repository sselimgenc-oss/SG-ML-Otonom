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


def test_daily_lock_resets_on_new_utc_day(cfg):
    from sgbot import risk, state
    D = 86400 * 10**9
    s = dict(state.FRESH)
    s.update(day="1970-01-01", day_r=-2.5)
    assert "daily_loss" in risk.allow_entry(cfg, s, 10 * 3600 * 10**9, 10 * 3600 * 10**9, 900 * 10**9, False)[1]
    assert "daily_loss" not in risk.allow_entry(cfg, s, D + 3600 * 10**9, D + 3600 * 10**9, 900 * 10**9, False)[1]
    s.update(halted="dd", day_r=-2.5)
    risk.reset(s)
    assert s["day_r"] == 0.0


def test_ci_level_uses_trials():
    import numpy as np
    from sgbot import evaluate as ev
    r = np.random.default_rng(0).normal(0.0, 1, 500)
    m1, m4 = ev.metrics(r, k=1), ev.metrics(r, k=4)
    assert m4["ci_lo"] < m1["ci_lo"] and m4["ci_hi"] > m1["ci_hi"]
    assert ev.metrics(r) == m1


def test_no_dev_instruments_backtest_note():
    from sgbot.data import inst_cfg, load_cfg
    import pytest
    from sgbot.run import backtest
    for name in ("XAU", "SPX", "OIL"):  # PLAN §11.3: dev yok -> holdout verisine hiç bakılmaz
        c = inst_cfg(load_cfg("config_v2.yaml"), name)
        assert c["dev"] is None and c["wf"] is False
        with pytest.raises(SystemExit, match="dev yok"):
            backtest(c)


def _v4cfg(cfg):
    c = copy.deepcopy(cfg)
    c["v4"] = {"sweep_bars": 3, "pad_atr": 0.1, "max_cost_r": 0.15, "hold_hours": 96}
    return c


def test_v4_sweep_rules(cfg):
    from sgbot.strategy import candidates as cand
    c = _v4cfg(cfg)
    df = synth(n=20000, seed=5, vol=0.004)
    fr = build_frames(c, df)
    cs = cand(c, fr)
    assert len(cs) > 0 and (cs["setup"] == "sweep").all() and cs["floor"].eq(0).all()
    # long: stop süpürme ucunun altında, giriş tetik kapanışı üstünde; gün/TF/yön başına tek tetik
    f = fr["15m"]
    cl = cs[cs["tf"] == "15m"]
    for _, r in cl.head(20).iterrows():
        bar = f.loc[r["time"]]
        assert (r["stop"] < bar["close"]) if r["side"] == 1 else (r["stop"] > bar["close"])
        assert bar["h4_trend"] == r["side"]
    assert not cs.assign(day=pd.DatetimeIndex(cs["time"]).normalize()).duplicated(["day", "tf", "side"]).any()
    t = run(c, Market(df, FUND), cs)
    assert len(t) > 0 and (t["risk"] > 0).all()
