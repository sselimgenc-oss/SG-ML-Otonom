"""Çoklu enstrüman: sentetik veri, ağ yok."""
import copy
import pathlib

import numpy as np
import pytest

from conftest import synth
from sgbot import evaluate, feed
from sgbot.costs import net_r
from sgbot.data import inst_cfg, load_cfg, parse_klines
from sgbot.engine import Engine, Portfolio, replay
from sgbot.run import _banner, cycle, main
from test_ml import fund_for

CFG = str(pathlib.Path(__file__).parent.parent / "config_v2.yaml")
BASE = load_cfg(CFG)


def test_inst_cfg_merge():
    x, b = inst_cfg(BASE, "XAU"), inst_cfg(BASE, "BTC")
    assert (x["symbol"], x["market"], x["data_dir"], x["state_dir"]) == ("PAXGUSDT", "spot", "data/XAU", "state/XAU")
    assert x["costs"]["taker"] == 0.001 and x["signal"] == BASE["signal"] and "instruments" not in x
    assert (b["symbol"], b["data_dir"], b["state_dir"], b["dev"], b["holdout"]) == ("BTCUSDT", "data", "state", BASE["dev"], BASE["holdout"])
    assert b["costs"] == BASE["costs"]
    s = inst_cfg(BASE, "SPX")
    assert s["symbol"] == "SPYUSDT" and s["ml_mode"] == "shadow" and s["ml_model_dir"] == "models" and s["wf"] is False
    assert inst_cfg(BASE, "OIL")["symbol"] == "CLUSDT" and BASE["instruments"]["XAU"]["costs"]["taker"] == 0.001  # taban değişmez
    assert all(i["symbol"] != "SPXUSDT" for i in BASE["instruments"].values())


def test_spot_microsecond():
    ms = 1_700_000_000_000
    rows = "\n".join(f"{(ms + i * 900_000) * 1000},1,2,0.5,1,10,{(ms + i * 900_000 + 899_999) * 1000},10,5,5,5,0" for i in range(3))
    df = parse_klines(rows.encode())
    assert df["open_time"].iloc[0] == ms and df["close_time"].iloc[0] == ms + 899_999
    assert df["open_time"].diff().dropna().eq(900_000).all()
    ms_rows = f"{ms},1,2,0.5,1,10,{ms + 899_999},10,5,5,5,0"          # ms dosyası değişmez
    assert parse_klines(ms_rows.encode())["open_time"].iloc[0] == ms


def test_spot_zero_funding():
    H = 3600 * 10**9
    spot, um = inst_cfg(BASE, "XAU"), inst_cfg(BASE, "BTC")
    spot["costs"] = dict(spot["costs"], funding_default_8h=0.01)         # varsayılan bile uygulanmamalı
    um["costs"] = dict(spot["costs"])
    args = (1, 100.0, 100.0, 1.0, "time", 0, 24 * H, {})
    ref = dict(spot, costs=dict(spot["costs"], funding_default_8h=0.0))
    assert net_r(spot, *args) == net_r(ref, *args)
    assert net_r(um, *args) < net_r(spot, *args)                         # um funding öder


def _trades(cfg, predict, portfolio=None):
    df = synth(n=5200, seed=0, drift=0.0003)
    c = copy.deepcopy(cfg)
    eng = Engine(c, fund_for(df), predict=predict, persist=False, portfolio=portfolio)
    return eng, replay(eng, df, str(df.index[-400]))


def test_shadow_never_blocks():
    stub = lambda X: np.zeros(len(X))  # noqa: E731  (eşiğin altında)
    c = inst_cfg(BASE, "BTC")
    _, blocked = _trades(c, stub)
    assert len(blocked) == 0                                             # filter: engeller
    sh = inst_cfg(BASE, "SPX")
    _, t = _trades(sh, stub)
    _, free = _trades(c, None)
    assert len(t) == len(free) >= 1                                      # shadow: A koluyla aynı
    assert (t["ml_score"] == 0.0).all() and (t["ml_mode"] == "shadow").all() and (t["instrument"] == "SPX").all()
    assert (t["source"] == "SPYUSDT@um").all() and len(t["cfg_sha"].iloc[0]) == 12


def test_portfolio_cap():
    c = inst_cfg(BASE, "BTC")
    pf = Portfolio(1.0)
    other = Engine(inst_cfg(BASE, "OIL"), fund_for(synth(n=100)), persist=False, portfolio=pf)
    other.s["position"] = {"x": 1}                                       # 1R açık
    eng, t = _trades(c, None, pf)
    assert len(t) == 0 and eng.s["skipped_cap"] >= 1
    _, t2 = _trades(c, None, Portfolio(2.0))
    assert len(t2) >= 1


def test_451_halts_only_that_instrument(monkeypatch, tmp_path):
    df = synth(n=300)
    df.index = df.index + (np.datetime64("now", "ns") - df.index[-1].to_datetime64()).astype("timedelta64[ns]")  # taze bar
    cfgs = {}
    for n in ("BTC", "XAU"):
        c = inst_cfg(BASE, n)
        c["state_dir"] = str(tmp_path / n)
        cfgs[n] = c

    def fake(cfg, now_ms=None):
        if cfg["market"] == "um":
            raise feed.FeedBlocked("451")
        return df
    monkeypatch.setattr(feed, "update_cache", fake)
    engs = {n: Engine(c, fund_for(df), persist=True) for n, c in cfgs.items()}
    for n, e in engs.items():
        cycle(e, cfgs[n])
    assert engs["BTC"].s["halted"] == "feed" and engs["XAU"].s["halted"] is None
    assert engs["XAU"].s["last_bar"] is not None and engs["XAU"].s["heartbeat"]


def test_feed_urls_and_451(monkeypatch):
    assert feed.kline_url({"market": "spot"}) == "https://data-api.binance.vision/api/v3/klines"
    assert feed.kline_url({"market": "um"}) == "https://fapi.binance.com/fapi/v1/klines"

    class R:
        status_code, headers = 451, {}
    monkeypatch.setattr(feed.requests, "get", lambda *a, **k: R())
    with pytest.raises(feed.FeedBlocked):
        feed.fetch_klines(inst_cfg(BASE, "BTC"))


def test_wf_refused(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for cmd in ("wf", "holdout"):
        with pytest.raises(SystemExit, match="wf: false"):
            main([cmd, "--inst", "SPX", "--config", CFG])
    assert not list(tmp_path.glob("holdout*.lock"))


def test_gate_banner(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert evaluate.GATE_LINE in _banner(inst_cfg(BASE, "XAU"))


class _Const:
    def __init__(self, p):
        self.p = p

    def predict_proba(self, X):
        return np.column_stack([1 - np.full(len(X), self.p), np.full(len(X), self.p)])


def test_shadow_no_future_model(tmp_path):
    """Gölge skor, işlem ayından SONRAKİ ay modelini asla kullanmaz (replay sızıntısı)."""
    import joblib
    joblib.dump(_Const(0.1), tmp_path / "logreg_2021-01.joblib")
    joblib.dump(_Const(0.9), tmp_path / "logreg_2021-03.joblib")
    c = dict(inst_cfg(BASE, "SPX"), ml_model_dir=str(tmp_path))
    c["ml"] = dict(c["ml"], model="logreg")
    eng = Engine(c, fund_for(synth(n=100)), persist=False)
    X = np.zeros((2, 3))
    sc, ver = eng._score(None, X, "2021-02-15")
    assert ver == "logreg_2021-01" and np.allclose(sc, 0.1)
    assert eng._score(None, X, "2021-03-01")[1] == "logreg_2021-03"
    assert eng._score(None, X, "2020-12-31") == (None, "none")
