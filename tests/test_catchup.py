"""catchup: sentetik veri, ağ yok."""
import pathlib

import numpy as np
import pandas as pd
import pytest

from conftest import synth
from sgbot import feed, state
from sgbot.catchup import run_catchup
from sgbot.data import inst_cfg, load_cfg
from sgbot.engine import Engine, replay
from sgbot.run import main
from test_ml import fund_for

CFG = str(pathlib.Path(__file__).parent.parent / "config_v2.yaml")
BASE = load_cfg(CFG)
DF = synth(n=5200, seed=0, drift=0.0003)
STUB = lambda X: np.where(X["f_side"] > 0, 0.5, 0.3)  # noqa: E731
START = str(DF.index[-1500])
END_MS = int(DF.index[-1].value // 10**6) + 900_000  # son barın kapanışı


def mk(tmp, name="BTC", **over):
    c = inst_cfg(BASE, name)
    c["state_dir"] = str(tmp / name)
    c["paper"] = {"start": START, "max_lag_hours": {"live": 6, "daily_dump": 54}}
    c.update(over)
    return c


def upd(df, src="live"):
    return lambda cfg, now_ms: (df, src)


def go(cfgs, df, now_ms=END_MS, src="live", **k):
    k.setdefault("max_days", None)  # bar sınırı ayrı test edilir (test_hardening)
    return run_catchup(cfgs, now_ms, updater=upd(df, src), fund_fn=lambda c: fund_for(DF), predict=STUB, status_path=None, **k)


def trades(c):
    return pd.read_csv(state.paths(c)[1])


def test_idempotent_and_split_equals_replay(tmp_path):
    ref = Engine(mk(tmp_path / "ref"), fund_for(DF), predict=STUB, persist=False)
    full = replay(ref, DF, START)
    assert len(full) >= 2
    c = mk(tmp_path / "a")
    cut = DF.iloc[:-700]                                    # önce T'ye kadar, sonra sona
    go([c], cut, now_ms=int(cut.index[-1].value // 10**6) + 900_000)
    n1 = len(trades(c)) if state.paths(c)[1].exists() else 0
    r = go([c], DF)
    assert r["BTC"]["ok"] and r["BTC"]["bars"] == 700
    t = trades(c)
    assert len(t) == len(full) and len(t) >= n1
    assert np.allclose(t["r"], full["r"].to_numpy(), atol=1e-9) and (t["entry_t"].to_numpy() == full["entry_t"].to_numpy()).all()
    r2 = go([c], DF)                                        # tekrar: yeni bar yok, çift işlem yok
    assert r2["BTC"]["bars"] == 0 and len(trades(c)) == len(t)
    assert state.load(state.paths(c)[0])["heartbeat"]


def test_no_bars_before_paper_start(tmp_path):
    c = mk(tmp_path)
    c["paper"]["start"] = str(DF.index[-10])
    assert go([c], DF)["BTC"]["bars"] == 10


def test_daily_dump_source_recorded(tmp_path, monkeypatch):
    c = mk(tmp_path)

    class R:
        status_code, headers = 451, {}
    monkeypatch.setattr(feed.requests, "get", lambda *a, **k: R())
    monkeypatch.setattr(feed, "dump_fill", lambda cfg, now_ms=None: 0)
    (tmp_path / "d").mkdir()
    c["data_dir"] = str(tmp_path / "d")
    DF.assign(open_time=DF.index.as_unit("ms").astype("int64")).reset_index(drop=True).to_parquet(tmp_path / "d" / "BTCUSDT_15m.parquet")
    df, src = feed.catchup_cache(c, END_MS)
    assert src == "daily_dump" and len(df) == len(DF)
    go([c], df, src=src)
    s = state.load(state.paths(c)[0])
    assert s["feed_src"] == "daily_dump"
    assert (trades(c)["source"] == "BTCUSDT@um/daily_dump").all()


def test_lag_rule(tmp_path):
    late = END_MS + int(10 * 3.6e6)                         # veri 10 saat eski
    c1 = mk(tmp_path / "x")
    go([c1], DF, now_ms=late, src="live")                   # live sınırı 6 saat -> durur
    assert state.load(state.paths(c1)[0])["halted"] == "stale"
    c2 = mk(tmp_path / "y")
    go([c2], DF, now_ms=late, src="daily_dump")            # 54 saat -> durmaz
    assert state.load(state.paths(c2)[0])["halted"] is None
    go([c1], DF, now_ms=END_MS, src="live")                 # veri tazelenince kalkar
    assert state.load(state.paths(c1)[0])["halted"] is None
    c3 = mk(tmp_path / "z")
    go([c3], DF, now_ms=END_MS + int(60 * 3.6e6), src="daily_dump")
    assert state.load(state.paths(c3)[0])["halted"] == "stale"


def test_one_instrument_error_isolated(tmp_path):
    a, b = mk(tmp_path, "BTC"), mk(tmp_path, "XAU")

    def u(cfg, now_ms):
        if cfg["inst"] == "BTC":
            raise RuntimeError("boom")
        return DF, "live"
    r = run_catchup([a, b], END_MS, updater=u, fund_fn=lambda c: fund_for(DF), predict=STUB, status_path=str(tmp_path / "DURUM.md"))
    assert not r["BTC"]["ok"] and r["XAU"]["ok"] and r["XAU"]["bars"] > 0
    assert state.load(state.paths(b)[0])["last_bar"] is not None
    assert "boom" in state.load(state.paths(a)[0])["last_error"]
    txt = (tmp_path / "DURUM.md").read_text()
    assert "GATE: FAIL" in txt and "XAU" in txt


def test_cli_all_fail_exits_nonzero(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(feed, "catchup_cache", lambda cfg, now_ms=None: (_ for _ in ()).throw(RuntimeError("x")))
    with pytest.raises(SystemExit, match="tüm"):
        main(["catchup", "--inst", "all", "--config", CFG])


def test_dump_fill_daily_and_monthly(tmp_path, monkeypatch):
    import sgbot.data as data
    ms = lambda ix: ix.as_unit("ms").astype("int64")  # noqa: E731
    full = synth(n=96 * 6, seed=3, start="2026-11-29")
    full = full.assign(open_time=ms(full.index), close_time=ms(full.index) + 899_999)
    csv = lambda df: df.reset_index(drop=True).reindex(columns=["open_time", "open", "high", "low", "close", "volume", "close_time"]).assign(  # noqa: E731
        q=0.0, t=0.0, a=0.0, b=0.0, i=0).to_csv(header=False, index=False).encode()
    seen = []

    def fake(url):
        seen.append(url)
        day = url.rsplit("-15m-", 1)[1][:-4]
        if len(day) == 7:
            return None                                              # aylık yok -> günlüğe düş
        sel = full[pd.Series(full.index.strftime("%Y-%m-%d"), index=full.index) == day]
        return csv(sel) if len(sel) else None
    monkeypatch.setattr(data, "_fetch_zip", fake)
    c = {"symbol": "BTCUSDT", "market": "um", "data_dir": str(tmp_path)}
    base = full.iloc[:96 + 10]
    base.reset_index(drop=True).to_parquet(tmp_path / "BTCUSDT_15m.parquet")
    now = int(pd.Timestamp("2026-12-03 05:00").value // 10**6)       # dün = 12-02: 12-03 dosyası beklenmez
    n = feed.dump_fill(c, now)
    k = pd.read_parquet(tmp_path / "BTCUSDT_15m.parquet")
    assert n == 96 * 4 - 106
    assert k["open_time"].is_monotonic_increasing and not k["open_time"].duplicated().any()
    assert pd.Timestamp(k["open_time"].iloc[-1], unit="ms") == pd.Timestamp("2026-12-02 23:45")


def test_consecutive_errors_counter_and_cli_red(tmp_path, monkeypatch):
    c = mk(tmp_path)
    boom = lambda cfg, now_ms: (_ for _ in ()).throw(RuntimeError("boom"))  # noqa: E731
    fail = lambda: run_catchup([c], END_MS, updater=boom, fund_fn=lambda c_: fund_for(DF), predict=STUB, status_path=None)  # noqa: E731
    assert [fail()["BTC"]["err_consec"] for _ in range(2)] == [1, 2]
    assert go([c], DF)["BTC"]["err_consec"] == 0            # tek geçici hata/ardışık değil: sayaç sıfırlanır
    assert state.load(state.paths(c)[0])["errors"] == 2     # risk sayacı korunur (error_reset_ok kuralı)
    from sgbot import catchup
    for k, code in ((2, 0), (3, 1)):
        monkeypatch.setattr(catchup, "run_catchup", lambda cfgs, **kw: {"BTC": {"ok": True, "bars": 0, "error": None, "err_consec": k},
                                                                         "XAU": {"ok": True, "bars": 0, "error": None, "err_consec": 0}})
        monkeypatch.chdir(tmp_path)
        if code:
            with pytest.raises(SystemExit, match="ardışık"):
                main(["catchup", "--inst", "all", "--config", CFG])
        else:
            assert main(["catchup", "--inst", "all", "--config", CFG]) == 0


def test_config_required():
    with pytest.raises(SystemExit):
        main(["catchup", "--inst", "all"])


def test_errors_halt_not_sticky(tmp_path):  # Fable K1: Actions'ta reset yok -> errors durdurması sonraki başarılı koşuda kalkar
    c = mk(tmp_path)
    p = state.paths(c)[0]
    p.parent.mkdir(parents=True, exist_ok=True)
    s = state.load(p)
    s.update(halted="errors", errors=c["risk"]["max_errors"])
    state.save(p, s)
    go([c], DF)
    assert state.load(p)["halted"] is None


def test_setup_failure_counts_and_freezes(tmp_path):  # bağımsız denetim R1: Engine kurulamayan enstrüman sessiz kalmaz
    c1, c2 = mk(tmp_path, "BTC"), mk(tmp_path, "XAU")

    def upd2(cfg, now_ms):
        if cfg["inst"] == "XAU":
            raise RuntimeError("indirme hatası")
        return DF, "live"
    for _ in range(3):
        res = run_catchup([c1, c2], END_MS, updater=upd2, fund_fn=lambda c: fund_for(DF), predict=STUB, status_path=None, max_days=None)
    assert res["XAU"]["err_consec"] == 3 and res["BTC"]["ok"]
    later = END_MS + 8 * 86_400_000
    res = run_catchup([c1, c2], later, updater=upd2, fund_fn=lambda c: fund_for(DF), predict=STUB, status_path=None, max_days=None)
    assert res["XAU"]["frozen"]


def test_append_trade_no_duplicate(tmp_path):  # R3
    p = tmp_path / "t.csv"
    row = {"entry_t": 1, "exit_t": 2, "side": -1, "r": 0.5}
    state.append_trade(p, row)
    state.append_trade(p, row)
    state.append_trade(p, {**row, "exit_t": 3})
    assert len(pd.read_csv(p)) == 2
