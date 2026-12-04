import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

import btcbot.ml as ml
from btcbot import evaluate as ev
from btcbot.backtest import Market, run
from btcbot.features import build
from btcbot.labels import label
from btcbot.strategy import build_frames, candidates
from conftest import synth, zero_cost
from test_backtest import mk_market


def fund_for(df):
    idx = pd.date_range(df.index[0].floor("D"), df.index[-1], freq="8h")
    return pd.DataFrame({"rate": 0.0001}, index=idx.rename("time"))


def test_labels(cfg):
    c0 = zero_cost(cfg)
    flat = [100, 100.4, 99.6, 100]
    up, small_up, small_dn = [100, 102.5, 99.5, 102], [100, 100.5, 99.8, 100.5], [100, 100.2, 99.0, 99.5]
    rows = [flat, up] + [flat] * 5 + [[100, 100.4, 99.6, 100]] * 3
    cases = [(0, 1), (1, 0)]
    mk, idx = mk_market([flat, up, flat])          # j=0 giriş open 100 -> bar1 hedef
    cd = pd.DataFrame({"ctime": [idx[0]], "tf": "15m", "side": 1, "atr": 1.0, "stop": 99.0, "stop_mult": np.nan, "floor": 0.0})
    assert label(c0, mk, cd)["y"].iat[0] == 1
    mk, idx = mk_market([flat, [100, 100.2, 98.5, 99], flat])  # stop
    assert label(c0, mk, cd)["y"].iat[0] == 0
    mk, idx = mk_market([flat, [100, 100.4, 99.6, 100.5]] + [[100.5, 100.8, 100.2, 100.5]] * 60)  # zaman, +kâr
    assert label(c0, mk, cd)["y"].iat[0] == 1
    mk, idx = mk_market([flat] + [[99.5, 99.9, 99.2, 99.5]] * 60)  # zaman, -zarar (stop 99 değmez)
    r = label(c0, mk, cd)
    assert r["y"].iat[0] == 0 and r["r"].iat[0] < 0


def test_features_no_lookahead(cfg, df15):
    fund = fund_for(df15)
    fr = build_frames(cfg, df15)
    c = candidates(cfg, fr)
    X = build(cfg, fr, c, fund)
    rng = np.random.default_rng(3)
    for k in rng.integers(4000, len(df15), 50):
        cut = df15.iloc[:k]
        fr2 = build_frames(cfg, cut)
        c2 = candidates(cfg, fr2)
        X2 = build(cfg, fr2, c2, fund)
        n = len(c2)
        assert_frame_equal(X.iloc[:n].reset_index(drop=True), X2.reset_index(drop=True), check_exact=True)


def test_wf_purge(cfg, monkeypatch):
    df = synth(n=40000, seed=2)
    ds = ml.build_dataset(cfg, df, fund_for(df))
    assert len(ds) > 200
    seen = []

    class Dummy:
        def fit(self, X, y):
            self.idx = X.index
            return self

        def predict_proba(self, X):
            t0 = ds.loc[X.index, "ctime"].min().to_period("M").start_time.value
            seen.append((self.idx, t0))
            return np.full((len(X), 2), 0.5)

    monkeypatch.setattr(ml, "make_model", lambda *a, **k: Dummy())
    ml.walk_forward(cfg, ds, "hgb", "2021-03", "2021-09")
    assert seen
    for idx, t0 in seen:
        assert ds.loc[idx, "exit_t"].max() <= t0 and ds.loc[idx, "entry_t"].max() < t0


def test_random_baseline(cfg):
    df = synth(n=50000, seed=5, drift=0.0)
    fund = fund_for(df)
    mk, fr = Market(df, fund), build_frames(cfg, df)
    A = run(cfg, mk, candidates(cfg, fr))
    assert len(A) > 100 and A["r"].mean() < 0            # sürüklenmesiz yürüyüşte maliyet sonrası pozitif beklenti yok
    C = ev.random_entries(cfg, mk, fr, df.index[0], df.index[-1], len(A), 10)
    assert C.mean() < 0
