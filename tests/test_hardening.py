"""Denetim düzeltmeleri: replay_diff birleşimi, pencereli sinyal eşitliği, çalıştırma başına bar sınırı, atomik step, donma alarmı, feed boşluk kontrolü."""
import importlib.util
import pathlib

import numpy as np
import pandas as pd
import pytest

from conftest import synth
from sgbot import catchup, engine, feed, state
from sgbot.catchup import freeze_msg, run_catchup
from sgbot.data import inst_cfg
from sgbot.engine import Engine, replay, trailing_window
from sgbot.run import main
from sgbot.strategy import build_frames, candidates
from test_catchup import BASE, CFG, DF, END_MS, START, STUB, go, mk, trades, upd
from test_ml import fund_for

ROOT = pathlib.Path(__file__).parent.parent
ROW = dict(entry_t=1, exit_t=5, side=1, entry=10.0, stop=9.0, exit=12.0, kind="tgt", risk=1.0, r_ex_funding=2.0, tf="1h", setup="x", r=1.0, funding_final=True)


def _rd():
    sp = importlib.util.spec_from_file_location("replay_diff", ROOT / "scripts" / "replay_diff.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def test_replay_diff_union_missing_side_fails(tmp_path):
    m = _rd()
    (tmp_path / "br" / "state" / "XAU").mkdir(parents=True)
    (tmp_path / "rp" / "state" / "XAU").mkdir(parents=True)
    (tmp_path / "br" / "state" / "XAU" / "state.json").write_text('{"last_bar": 10, "ledger_version": 2}')
    assert m.diff(tmp_path / "rp" / "state", tmp_path / "br" / "state") == []          # ikisi de boş
    pd.DataFrame([ROW]).to_csv(tmp_path / "rp" / "state" / "XAU" / "trades.csv", index=False)
    assert m.diff(tmp_path / "rp" / "state", tmp_path / "br" / "state") == [f"{pathlib.Path('XAU/trades.csv')}: işlem sayısı dal=0 replay=1"]
    pd.DataFrame([ROW]).to_csv(tmp_path / "br" / "state" / "XAU" / "trades.csv", index=False)   # ters yön
    (tmp_path / "rp" / "state" / "XAU" / "trades.csv").unlink()
    assert "dal=1 replay=0" in m.diff(tmp_path / "rp" / "state", tmp_path / "br" / "state")[0]


def test_window_equals_full_history_default():
    d = synth(n=70000, seed=3, drift=0.0002)
    cfg = inst_cfg(BASE, "BTC")
    assert len(d) > engine.WINDOW_BARS
    w = trailing_window(d, engine.WINDOW_BARS)
    assert len(w) <= engine.WINDOW_BARS and w.index[0] == w.index[0].normalize()
    full, win = build_frames(cfg, d), build_frames(cfg, w)
    for tf in ("15m", "1h", "4h"):
        a = full[tf].loc[win[tf].index[-2000:]]
        pd.testing.assert_frame_equal(a, win[tf].iloc[-2000:], rtol=1e-12, atol=0)
    a, b = candidates(cfg, full), candidates(cfg, win)
    a = a[a["time"] >= w.index[-2000]].reset_index(drop=True)
    b = b[b["time"] >= w.index[-2000]].reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b, rtol=1e-12, atol=0)


def test_engine_window_trades_identical(tmp_path):
    d = synth(n=9000, seed=4, drift=0.0003)
    out = []
    for wb in (None, 7000):
        c = mk(tmp_path / str(wb))
        c["engine"] = {"window_bars": wb}
        out.append(replay(Engine(c, fund_for(d), predict=STUB, persist=False), d, str(d.index[-1500])))
    assert len(out[0]) >= 2
    pd.testing.assert_frame_equal(out[0].drop(columns="cfg_sha"), out[1].drop(columns="cfg_sha"), rtol=1e-6)


def test_cap_chunks_equal_uncapped(tmp_path):
    a, b = mk(tmp_path / "a"), mk(tmp_path / "b")
    go([a], DF, max_days=None)
    runs = 0
    while True:
        r = go([b], DF, max_days=2)
        runs += 1
        assert r["BTC"]["bars"] <= 2 * 96 + 1
        if r["BTC"]["bars"] == 0:
            break
    assert runs > 5
    pd.testing.assert_frame_equal(trades(a).drop(columns="cfg_sha"), trades(b).drop(columns="cfg_sha"))
    sa, sb = (state.load(state.paths(c)[0]) for c in (a, b))
    for k in ("last_bar", "eq_r", "n_trades", "position", "pending"):
        assert sa[k] == sb[k]


def test_failed_bar_retried_and_equals_replay(tmp_path):
    full = replay(Engine(mk(tmp_path / "ref"), fund_for(DF), predict=STUB, persist=False), DF, START)
    c = mk(tmp_path / "a")
    calls = {"n": 0, "boom": True}

    def flaky(X):
        calls["n"] += 1
        if calls["boom"] and calls["n"] == 2:
            raise RuntimeError("enjekte hata")
        return STUB(X)
    r = run_catchup([c], END_MS, updater=upd(DF), fund_fn=lambda c: fund_for(DF), predict=flaky, status_path=None, max_days=None)
    assert not r["BTC"]["ok"] and "enjekte" in r["BTC"]["error"]
    s = state.load(state.paths(c)[0])
    assert s["last_bar"] is not None and s["last_bar"] < END_MS * 10**6 - 900 * 10**9 * 4  # hatalı barda kaldı
    calls["boom"] = False
    r = run_catchup([c], END_MS, updater=upd(DF), fund_fn=lambda c: fund_for(DF), predict=flaky, status_path=None, max_days=None)
    assert r["BTC"]["ok"]
    t = trades(c)
    assert len(t) == len(full) and np.allclose(t["r"], full["r"].to_numpy(), atol=1e-9)
    assert (t["entry_t"].to_numpy() == full["entry_t"].to_numpy()).all()


def test_freeze_alarm(tmp_path, monkeypatch):
    c = mk(tmp_path)
    go([c], DF)
    p = state.paths(c)[0]
    s = state.load(p)
    assert s["last_adv"]
    s["last_adv"] = (pd.Timestamp(END_MS, unit="ms") - pd.Timedelta(days=8)).isoformat()
    state.save(p, s)
    r = go([c], DF)                                         # bar yok -> ilerleme yok -> >7 gün
    assert r["BTC"]["frozen"] and "last_bar" in r["BTC"]["frozen"]
    s = state.load(p)
    s["last_adv"] = pd.Timestamp(END_MS, unit="ms").isoformat()
    s["halted"] = "stale"
    s["stale_since"] = (pd.Timestamp(END_MS, unit="ms") - pd.Timedelta(days=8)).isoformat()
    assert "stale" in freeze_msg(c, s, END_MS * 10**6)
    s["stale_since"] = (pd.Timestamp(END_MS, unit="ms") - pd.Timedelta(days=6)).isoformat()
    assert freeze_msg(c, s, END_MS * 10**6) is None
    monkeypatch.setattr(catchup, "run_catchup", lambda *a, **k: {"BTC": dict(ok=True, bars=0, error=None, err_consec=0, frozen="x donmuş")})
    with pytest.raises(SystemExit, match="DONMA"):
        main(["catchup", "--config", CFG, "--inst", "BTC"])


def _cache(tmp_path, df):
    (tmp_path / "d").mkdir()
    DF2 = df.assign(open_time=df.index.as_unit("ms").astype("int64"))
    DF2["close_time"] = DF2["open_time"] + 899_999
    DF2.reset_index(drop=True).to_parquet(tmp_path / "d" / "BTCUSDT_15m.parquet")
    return {"symbol": "BTCUSDT", "data_dir": str(tmp_path / "d"), "paper": {"start": str(df.index[-300])}}


def test_feed_rejects_gap_in_paper_window(tmp_path, monkeypatch):
    base = DF.iloc[:-100]
    cfg = _cache(tmp_path, base)
    nxt = DF.iloc[-100:]

    def fetch(gap_at):
        def f(cfg, start_ms=None, limit=1500, retries=3):
            x = nxt.iloc[gap_at:]
            x = x.assign(open_time=x.index.as_unit("ms").astype("int64"))
            x["close_time"] = x["open_time"] + 899_999
            return x.reset_index(drop=True)
        return f
    monkeypatch.setattr(feed, "fetch_klines", fetch(3))     # 3 bar atlandı, paper penceresinde
    with pytest.raises(ValueError, match="eksik bar"):
        feed.update_cache(cfg, END_MS)
    assert len(pd.read_parquet(tmp_path / "d" / "BTCUSDT_15m.parquet")) == len(base)  # cache bozulmadı
    monkeypatch.setattr(feed, "fetch_klines", fetch(0))
    assert len(feed.update_cache(cfg, END_MS)) == len(DF)
    cfg["paper"]["start"] = str(DF.index[-1])               # boşluk paper başlangıcından ÖNCE ise sorun yok
    feed.check_gaps(cfg, DF.iloc[:-60].pipe(lambda d: pd.concat([d.iloc[:-5], d.iloc[-3:]])).assign(open_time=lambda d: d.index.as_unit("ms").astype("int64")))
