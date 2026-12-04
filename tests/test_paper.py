import copy
import json
import os

import numpy as np
import pandas as pd
import pytest

from btcbot import risk, state
from btcbot.backtest import NS15, Market, run, to_ns
from btcbot.engine import Engine, replay
from btcbot.run import main
from btcbot.strategy import build_frames, candidates
from conftest import synth
from test_ml import fund_for

H = 3600 * 10**9


def test_killswitch(cfg):
    s = dict(state.FRESH)
    ok, why = risk.allow_entry(cfg, s, 10 * H, 10 * H, NS15, False)
    assert ok and not why
    s.update(day_r=-2.5)                                         # günlük zarar + bayat veri birlikte
    ok, why = risk.allow_entry(cfg, s, 10 * H, 5 * H, NS15, False)
    assert not ok and {"daily_loss", "stale"} <= set(why)
    assert not risk.allow_entry(cfg, dict(state.FRESH), 10 * H, None, NS15, False)[0]   # veri yok = bayat (fail-closed)
    assert not risk.allow_entry(cfg, dict(state.FRESH), 10 * H, 10 * H, NS15, True)[0]  # KILL dosyası
    s = dict(state.FRESH)                                        # hata sayacı tek başarıyla sıfırlanmaz
    for _ in range(4):
        risk.on_cycle(cfg, s, False)
    risk.on_cycle(cfg, s, True)
    assert s["errors"] == 4 and s["halted"] is None
    risk.on_cycle(cfg, s, False)
    assert s["halted"] == "errors"
    for _ in range(10):
        risk.on_cycle(cfg, s, True)
    assert s["errors"] == 0 and s["halted"] == "errors"          # durma yalnız elle kalkar
    risk.reset(s)
    assert s["halted"] is None
    s = dict(state.FRESH)                                        # tepe-dip DD >= 8R
    for i in range(9):
        risk.record_pnl(cfg, s, -1.0, f"2024-01-{i + 1:02d}")
    assert s["halted"] == "dd" and not risk.allow_entry(cfg, s, 10 * H, 10 * H, NS15, False)[0]


def test_state(cfg, tmp_path, monkeypatch):
    c = copy.deepcopy(cfg)
    c["state_dir"] = str(tmp_path)
    sp, tp = state.paths(c)
    s = dict(state.FRESH, eq_r=1.5, position={"side": 1, "entry": 100.0})
    state.save(sp, s)

    def boom(*a, **k):
        raise OSError("çökme")
    monkeypatch.setattr(os, "replace", boom)                     # yazma ortasında çökme
    with pytest.raises(OSError):
        state.save(sp, dict(s, eq_r=99))
    monkeypatch.undo()
    assert json.loads(sp.read_text())["eq_r"] == 1.5 and state.load(sp)["position"]["entry"] == 100.0
    eng = Engine(c, fund_for(synth(n=100)))                      # yeniden başlatma pozisyonu geri yükler
    assert eng.s["position"] == {"side": 1, "entry": 100.0}
    state.append_trade(tp, {"a": 1, "b": 2})
    state.append_trade(tp, {"a": 3, "b": 4})
    assert len(tp.read_text().strip().splitlines()) == 3


def _same(cfg, df, tail, predict):
    fund = fund_for(df)
    start = df.index[-tail]
    eng = Engine(cfg, fund, predict=predict, persist=False)
    pt = replay(eng, df, str(start))
    fr = build_frames(cfg, df)
    c = candidates(cfg, fr)
    c = c[c["ctime"] >= start + pd.Timedelta("15min")]
    if predict is not None:
        from btcbot import features
        X = features.build(cfg, fr, candidates(cfg, fr), fund).loc[c.index]
        c = c[np.asarray(predict(X)) >= cfg["ml"]["threshold"]]
    bt = run(cfg, Market(df, fund), c.reset_index(drop=True))
    return pt, bt


@pytest.mark.parametrize("v2", [False, True])
def test_paper_equals_backtest(cfg, v2):
    c = copy.deepcopy(cfg)
    if v2:
        c["v2"] = {"stop_floor_atr1h": 2.0, "max_cost_r": 0.15, "hold_hours": 4}
    df = synth(n=5200, seed=SEEDS[v2], drift=0.0003)
    stub = lambda X: np.where(X["f_side"] > 0, 0.5, 0.3)  # noqa: E731
    for pred in (None, stub):
        pt, bt = _same(c, df, 400, pred)
        end = df.index[-1].value
        n15 = (c["v2"]["hold_hours"] * 4) if v2 else c["trade"]["time_exit_bars"] * 4
        bt = bt[bt["entry_t"] <= end - n15 * NS15]
        pt = pt[pt["entry_t"] <= end - n15 * NS15] if len(pt) else pt
        assert len(bt) >= 1
        assert len(pt) == len(bt)
        for k in ("entry_t", "exit_t", "side"):
            assert (pt[k].to_numpy() == bt[k].to_numpy()).all()
        for k in ("entry", "exit", "r"):
            assert np.allclose(pt[k].to_numpy(), bt[k].to_numpy(), rtol=0, atol=1e-9)


SEEDS = {False: 0, True: 0}


def test_live_disabled(cfg, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    p = str(__import__("pathlib").Path(__file__).parent.parent / "config.yaml")
    with pytest.raises(SystemExit):
        main(["live", "--config", p])
    open("GATE_PASSED", "w").close()                              # gate dosyası olsa bile live.enabled=false
    with pytest.raises(SystemExit):
        main(["live", "--config", p])


def test_holdout_once(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    p = str(__import__("pathlib").Path(__file__).parent.parent / "config.yaml")
    with pytest.raises(Exception) as e1:                          # veri yok: çöker ama kilit YAZILMIŞ olmalı
        main(["holdout", "--config", p])
    assert not isinstance(e1.value, SystemExit) and os.path.exists("holdout.lock")
    with pytest.raises(SystemExit):
        main(["holdout", "--config", p])
