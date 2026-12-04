import pytest
"""PLAN §14.1: defter sürümü 2 (kilitsiz kanıt defteri, fund'suz model anahtarı, kilitli değerlendirme, registry)."""
import csv
from pathlib import Path

import numpy as np
import pandas as pd

from sgbot import eval14, ml, risk, state
from sgbot.backtest import NS15
from sgbot.data import inst_cfg, load_cfg

ROOT = Path(__file__).parent.parent
H = 3600 * 10**9


def test_evidence_ledger_has_no_dd_or_daily_lock(cfg):
    import copy
    c = copy.deepcopy(cfg)
    c["risk"]["evidence_ledger"] = True
    s = dict(state.FRESH)
    for i in range(30):                       # -30R: canlı kilitler tetiklenirdi
        risk.record_pnl(c, s, -1.0, "2026-12-01")
    assert s["halted"] is None
    assert risk.allow_entry(c, s, 10 * H, 10 * H, NS15, False) == (True, [])
    assert not risk.allow_entry(c, s, 10 * H, 10 * H, NS15, True)[0]      # KILL kalır
    assert not risk.allow_entry(c, s, 10 * H, 5 * H, NS15, False)[0]      # stale kalır
    s2 = dict(state.FRESH)
    s2.update(halted="feed")
    assert not risk.allow_entry(c, s2, 10 * H, 10 * H, NS15, False)[0]    # feed halt kalır
    live = copy.deepcopy(cfg)                                              # bayrak yoksa canlı kilitler duruyor
    s3 = dict(state.FRESH)
    for i in range(9):
        risk.record_pnl(live, s3, -1.0, "2026-12-01")
    assert s3["halted"] == "dd"


def test_v2_v4_cfg_flags():
    for f in ("config_v2.yaml", "config_v4.yaml"):
        c = inst_cfg(load_cfg(str(ROOT / f)), "BTC")
        assert c["ledger_version"] == 2 and c["risk"]["evidence_ledger"] is True
        assert c["ml"]["exclude_features"] == ["fund"] and c["eval"]["trials"] == 7


def test_model_dir_keyed_by_feature_set(tmp_path):
    base = {"model_dir": str(tmp_path / "models"), "ml": {"model": "logreg"}}
    assert ml.model_path(base) == tmp_path / "models"
    fx = {**base, "ml": {"model": "logreg", "exclude_features": ["fund"]}}
    assert ml.model_path(fx) == tmp_path / "models" / "x-fund"
    assert ml.model_path(fx, "other") == Path("other") / "x-fund"


def _ledger(tmp_path, n_per_month, months, r_win=2.0, r_loss=-1.0):
    """Sentetik defter: sabit fiyat/stop, funding kayıtları 8 saatte bir; her işlem 1 saat."""
    cfg = inst_cfg(load_cfg(str(ROOT / "config_v2.yaml")), "BTC")
    cfg["state_dir"], cfg["data_dir"] = str(tmp_path / "state"), str(tmp_path / "data")
    Path(cfg["data_dir"]).mkdir(parents=True)
    t0 = pd.Timestamp("2026-12-01")
    ft = pd.date_range(t0, periods=3 * 365, freq="8h")
    pd.DataFrame({"time": (ft.astype("datetime64[ms]").astype("int64")), "rate": 0.0001}).to_parquet(Path(cfg["data_dir"]) / "BTCUSDT_funding.parquet")
    rows = []
    for m in range(months):
        for k in range(n_per_month):
            tin = t0 + pd.DateOffset(months=m) + pd.Timedelta(hours=9 + 12 * k)  # funding 08/16 kaydı arasında
            tout = tin + pd.Timedelta(hours=1)
            win = k % 3 == 0
            ex = 100 + (2 if win else -1)
            rows.append(dict(entry_t=tin.value, exit_t=tout.value, side=1, entry=100.0, stop=99.0, exit=float(ex), kind="tgt" if win else "stop",
                             risk=1.0, r=0.0, r_ex_funding=0.0, funding_final=False, tf="1h", setup="x"))
    sp, tp = state.paths(cfg)
    tp.parent.mkdir(parents=True)
    pd.DataFrame(rows).to_csv(tp, index=False)
    state.save(sp, {**state.load(sp), "last_bar": int(ft[-1].value)})
    return cfg


def test_finalize_uses_funding_records_in_interval(tmp_path):
    cfg = _ledger(tmp_path, 1, 1)
    led = eval14.load_ledger([cfg])
    r = led.iloc[0]
    # t_in 09:00 (+0 gün), t_out 10:00: [t_in,t_out) içinde kayıt yok -> funding 0
    from sgbot.costs import net_r_detail
    sc = risk.size_scale(cfg, 100.0, 99.0)
    assert abs(r["r_final"] - net_r_detail(cfg, 1, 100.0, r["exit"], 1.0, r["kind"], int(r["entry_t"]), int(r["exit_t"]), {0: 0.0, 10**30: 0.0})[0] * sc) < 1e-9
    assert r["final"] and r["r_x2"] < r["r_final"]


def test_not_a_look_gives_no_verdict(tmp_path):
    cfg = _ledger(tmp_path, 5, 2)
    out = eval14.evaluate([cfg], now=pd.Timestamp("2027-06-30"))
    assert "bakış değil — karar yok" in out and "SONUÇ" not in out and "GEÇTİ" not in out
    assert eval14.POWER_TABLE in out


def test_look_and_verdict_and_determinism(tmp_path):
    cfg = _ledger(tmp_path, 25, 13)                # 325 işlem, 13 ay
    out = eval14.evaluate([cfg], now=pd.Timestamp("2027-07-01"))   # >= 26 hafta
    assert "BAKIŞ: n=300" in out and "SONUÇ" in out and "KARAR:" in out
    assert out == eval14.evaluate([cfg], now=pd.Timestamp("2027-07-01"))   # sabit tohum
    early = eval14.evaluate([cfg], now=pd.Timestamp("2027-02-01"))         # n>=300 ama < 26 hafta
    assert "bakış değil — karar yok" in early and "BAKIŞ" not in early


def test_current_look_rules():
    assert eval14.current_look(299, 100) is None and eval14.current_look(300, 25) is None
    assert eval14.current_look(300, 26) == 300 and eval14.current_look(650, 40) == 600
    assert eval14.reached_looks(650, 40) == [300, 600] and eval14.reached_looks(650, 25) == []   # K3
    assert eval14.current_look(1500, 200) == 1500
    assert eval14.LEVEL == 1 - 0.00625


def test_block_bootstrap_lower_bound_sane():
    r = np.r_[np.full(120, 0.5), np.full(120, -0.1)]
    month = np.repeat(np.arange(12), 20)
    lo = eval14.block_boot_lower(r, month)
    assert lo < r.mean() and lo == eval14.block_boot_lower(r, month)


def test_power_table_matches_plan():
    plan = (ROOT / "PLAN.md").read_text()
    for line in eval14.POWER_TABLE.splitlines():
        assert line in plan


def test_registry_rows():
    rows = list(csv.reader(open(ROOT / "docs" / "arsiv" / "trial_registry.csv")))
    assert all(len(r) == len(rows[0]) for r in rows)
    txt = "\n".join(",".join(r) for r in rows)
    assert "-0.098" in txt and "444" in txt and "kontaminasyon" in txt.lower()


def _load(name):
    import importlib.util
    sp = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def test_migrate_and_diff(tmp_path):
    mig, dif = _load("ledger_v2_migrate"), _load("ledger_diff")
    br = tmp_path / "br"
    for d in ("state", "state_v4"):
        (br / d / "XAU").mkdir(parents=True)
        pd.DataFrame([dict(exit_t=5, r=1.0, r_ex_funding=1.0)]).to_csv(br / d / "XAU" / "trades.csv", index=False)
    (br / "state" / "state.json").write_text('{"last_bar": 10}')
    (br / "state" / "XAU" / "state.json").write_text('{"last_bar": 10}')
    assert mig.migrate(br) is True and not (br / "state").exists()
    assert (br / "archive/ledger_v1/state/XAU/trades.csv").exists() and (br / "archive/ledger_v1/state_v4/XAU/trades.csv").exists()
    for d in ("state", "state_v4"):                       # v2 yeniden oynatma
        (br / d / "XAU").mkdir(parents=True)
        pd.DataFrame([dict(exit_t=5, r=2.0, r_ex_funding=2.0), dict(exit_t=7, r=-1.0, r_ex_funding=-1.0), dict(exit_t=99, r=9.0, r_ex_funding=9.0)]
                     ).to_csv(br / d / "XAU" / "trades.csv", index=False)
    (br / "state" / "state.json").write_text('{"ledger_version": 2}')
    assert mig.migrate(br) is False                       # zaten v2: dokunma
    rows = dif.compare(br / "archive/ledger_v1/state", br / "state")
    assert rows == [("XAU", 1, 1.0, 2, 1.0, 10)]          # 99 > v1 last_bar: pencere dışı
    assert "| 1 | +1.000 | 2 | +1.000 |" in dif.render(rows)


def test_arms_cfg_and_random_predict():
    from sgbot import arms
    cs = arms.arm_cfgs(load_cfg(str(ROOT / "config_v2.yaml")))
    assert {k: c["state_dir"] for k, c in cs.items()} == {k: f"state_arms/BTC_{k}" for k in "ABC"}
    X = pd.DataFrame({"hsin": np.linspace(0, 1, 200), "hcos": 0.3, "dow": 2, "atr_pct": 0.01})
    p = arms.random_predict(X)
    assert (p == arms.random_predict(X)).all() and 0.3 < p.mean() < 0.7


def test_cutoff_and_look_log(tmp_path):  # Fable K2 + K4
    import json
    cfg = _ledger(tmp_path, 25, 13)
    log = tmp_path / "log.jsonl"
    out = eval14.evaluate([cfg], now=pd.Timestamp("2027-07-01"), log=str(log))
    assert "BAKIŞ: n=300" in out
    recs = [json.loads(x) for x in log.read_text().splitlines()]
    assert len(recs) == 1 and recs[0]["look"] == 300
    eval14.evaluate([cfg], now=pd.Timestamp("2027-08-01"), log=str(log))   # aynı örneklem: tekrar yazılmaz, hata yok
    assert len(log.read_text().splitlines()) == 1
    recs[0]["hash"] = "x"
    log.write_text(json.dumps(recs[0]) + "\n")
    with pytest.raises(SystemExit):
        eval14.evaluate([cfg], now=pd.Timestamp("2027-07-01"), log=str(log))
    # funding kesimi: funding dosyası ilk 2 aya kısalırsa sonrası sayılmaz -> bakış yok
    fp = Path(cfg["data_dir"]) / "BTCUSDT_funding.parquet"
    f = pd.read_parquet(fp)
    f[f["time"] < pd.Timestamp("2027-02-01").value // 10**6].to_parquet(fp)
    assert "bakış değil" in eval14.evaluate([cfg], now=pd.Timestamp("2027-07-01"))
    fp.unlink()   # funding dosyası yok: hata değil, işlem sayılmaz
    assert "bakış değil" in eval14.evaluate([cfg], now=pd.Timestamp("2027-07-01"))
    pd.DataFrame({"time": [pd.Timestamp("2028-01-01").value // 10**6], "rate": [0.0]}).to_parquet(fp)
    sp = state.paths(cfg)[0]
    state.save(sp, {**state.load(sp), "last_bar": pd.Timestamp("2027-01-15").value})   # kline geride -> kesim last_bar
    assert "bakış değil" in eval14.evaluate([cfg], now=pd.Timestamp("2027-07-01"))
