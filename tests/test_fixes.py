"""Doğruluk düzeltmeleri: gerçek funding kayıtları, r_ex_funding, ml.exclude_features, indirme boşluksuzluğu, katı JSON."""
import io
import json
import re
import zipfile

import numpy as np
import pandas as pd
import pytest

from conftest import synth
from sgbot import data, ml, state
from sgbot.backtest import Market, run
from sgbot.costs import net_r, net_r_detail
from sgbot.strategy import build_frames, candidates

H = 3600 * 10**9


def C(**cost):
    return {"costs": {"taker": 0.0005, "slip": 0.0002, "slip_stop": 0.0005, "funding_default_8h": 0.0001, **cost}}


def old_net_r(cfg, side, entry, exit_px, risk, kind, t_in, t_out, fund):
    """Eski 8h-ızgara uygulaması (referans)."""
    c = cfg["costs"]
    eff_in, eff_out = entry * (1 + side * c["slip"]), exit_px * (1 - side * (c["slip_stop"] if kind == "stop" else c["slip"]))
    k, tot = -(-t_in // (8 * H)) * 8 * H, 0.0
    while k < t_out:
        r = fund.get(k)
        tot += c["funding_default_8h"] if r is None else side * r
        k += 8 * H
    return (side * (eff_out - eff_in) - c["taker"] * (entry + exit_px) - tot * entry) / risk


def test_funding_btc_8h_identical_to_old():
    rng = np.random.default_rng(0)
    fund = {k * 8 * H: float(rng.normal(1e-4, 5e-5)) for k in range(0, 60)}
    for side in (1, -1):
        for t_in, t_out in [(3 * H, 30 * H), (8 * H, 16 * H), (0, 8 * H + 1), (5 * H, 7 * H), (100 * H, 250 * H)]:
            a = net_r(C(), side, 100.0, 101.0, 1.0, "target", t_in, t_out, fund)
            assert a == pytest.approx(old_net_r(C(), side, 100.0, 101.0, 1.0, "target", t_in, t_out, fund), abs=1e-12)


def test_funding_4h_symbol_actual_records():
    fund = {k * 4 * H: 0.0002 for k in range(0, 20)}
    r, r0, fin = net_r_detail(C(), 1, 100.0, 100.0, 1.0, "target", 1 * H, 13 * H, fund)  # 4h,8h,12h = 3 kayıt
    assert fin and (r0 - r) == pytest.approx(3 * 0.0002 * 100)
    r, r0, _ = net_r_detail(C(), -1, 100.0, 100.0, 1.0, "target", 4 * H, 12 * H, fund)  # [4h,12h): 4h,8h
    assert (r0 - r) == pytest.approx(-2 * 0.0002 * 100)  # short alır


def test_funding_missing_modes():
    fund = {0: 0.0001}  # t_out'tan sonra kayıt yok -> kapsanmıyor
    d = net_r_detail(C(), 1, 100.0, 100.0, 1.0, "target", 0, 16 * H, fund)
    assert d[2] is False and (d[1] - d[0]) == pytest.approx((0.0001 + 0.0001) * 100)  # 0 kaydı + 8h için default
    e = net_r_detail(C(funding_missing="exclude"), 1, 100.0, 100.0, 1.0, "target", 0, 16 * H, fund)
    assert e[2] is False and e[0] == e[1]
    assert net_r(C(funding_missing="default"), 1, 100.0, 100.0, 1.0, "target", 0, 16 * H, fund) == d[0]


def test_trade_rows_have_new_columns(cfg):
    df = synth(n=6000, seed=3)
    fund = pd.DataFrame({"rate": 1e-4}, index=pd.date_range(df.index[0], df.index[-1] + pd.Timedelta(days=2), freq="8h"))
    fund.index.name = "time"
    c = candidates(cfg, build_frames(cfg, df))
    t = run(cfg, Market(df, fund), c)
    assert len(t) and {"r_ex_funding", "funding_final"} <= set(t.columns)
    assert t["funding_final"].all() and (t["r_ex_funding"] >= t["r"]).sum() >= (t["side"] > 0).sum() - 1


def test_append_trade_never_rewrites(tmp_path):
    p = tmp_path / "trades.csv"
    state.append_trade(p, {"entry_t": 1, "exit_t": 2, "r": 0.5})
    before = p.read_text()
    state.append_trade(p, {"entry_t": 3, "exit_t": 4, "r": 1.0, "r_ex_funding": 1.1, "funding_final": True})
    assert p.read_text().startswith(before)
    assert pd.read_csv(p).shape == (2, 3)
    assert pd.read_csv(tmp_path / "trades_ext.csv")["funding_final"].tolist() == [True]


def test_exclude_features(cfg):
    ds = pd.DataFrame({"f_a": [1.0], "f_b": [2.0], "y": [1], "r": [0.0], "exit_t": [0], "ctime": [0]})
    assert ml.feature_cols(ds) == ["f_a", "f_b"] == ml.feature_cols(ds, cfg)
    cc = {"ml": {**cfg["ml"], "exclude_features": ["f_b"]}}
    assert ml.feature_cols(ds, cc) == ["f_a"]


def test_state_strict_json(tmp_path):
    p = tmp_path / "s.json"
    state.save(p, {"a": float("nan"), "b": float("inf"), "c": [1.0, float("-inf")], "d": np.float64(2.5)})
    txt = p.read_text()
    assert "NaN" not in txt and "Infinity" not in txt
    assert json.loads(txt, parse_constant=lambda x: pytest.fail(x))["a"] is None
    p.write_text('{"eq_r": NaN}')  # eski dosya
    assert state.load(p)["eq_r"] != state.load(p)["eq_r"]


# ---- indirme: soğuk başlangıç, sahte HTTP, "bugün" sonraki ayda ----
def _zip(df):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("x.csv", df.to_csv(index=False, header=False))
    return b.getvalue()


def _bars(a, b):
    idx = pd.date_range(a, b, freq="15min", inclusive="left")
    o = 100.0 + np.arange(len(idx)) * 0.01
    ms = (idx.astype("datetime64[ms]").astype("int64"))
    return pd.DataFrame({"t": ms, "o": o, "h": o + 1, "l": o - 1, "c": o, "v": 1.0, "ct": ms + 899_999,
                         "q": 1.0, "n": 1, "tb": 1.0, "tq": 1.0, "ig": 0})


def fake_http(skip=(), nov_monthly=False):
    def _get(url):
        if url.endswith(".CHECKSUM"):
            return None
        m = re.search(r"/(monthly|daily)/(klines|fundingRate)/\w+/(?:15m/)?\w+-(?:15m|fundingRate)-([\d-]+)\.zip", url)
        kind, what, d = m.groups()
        if what == "fundingRate":
            return None
        if d in skip or (nov_monthly and kind == "monthly" and d == "2026-11"):
            return None
        a = pd.Timestamp(d + ("-01" if kind == "monthly" else ""))
        return _zip(_bars(a, a + (pd.offsets.MonthBegin(1) if kind == "monthly" else pd.Timedelta(days=1))))
    return _get


def _cfg(tmp):
    return {"symbol": "TESTUSDT", "data_dir": str(tmp), "history_start": "2026-10", "paper": {"start": "2026-10-05"}}


def test_download_cold_start_no_gap(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "_get", fake_http(nov_monthly=True))  # Kasım aylığı henüz yok -> günlüklerle dolmalı
    rep = data.download(_cfg(tmp_path), strict=True, today="2026-12-03 10:00")
    k = pd.read_parquet(tmp_path / "TESTUSDT_15m.parquet")
    assert rep["missing"] == 0 and rep["missing_since"] == 0
    assert pd.Timestamp(k["open_time"].iloc[0], unit="ms") == pd.Timestamp("2026-10-01")
    assert pd.Timestamp(k["open_time"].iloc[-1], unit="ms") == pd.Timestamp("2026-12-02 23:45")  # dün


def test_download_strict_raises_on_gap(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "_get", fake_http(skip=("2026-12-01",)))
    with pytest.raises(ValueError, match="eksik bar"):
        data.download(_cfg(tmp_path), strict=True, today="2026-12-03")
    rep = data.download(_cfg(tmp_path), today="2026-12-03")  # strict değil: yalnız rapor
    assert rep["missing"] == 96 and rep["missing_since"] == 96


def test_refresh_funding_monthly(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    def _get2(url):
        if url.endswith(".CHECKSUM") or "2026-11" not in url:
            return None
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("f.csv", "calc_time,funding_interval_hours,last_funding_rate\n1790000000000,8,0.0001\n1790028800000,8,0.0002\n")
        return b.getvalue()
    monkeypatch.setattr(data, "_get", _get2)
    pd.DataFrame({"time": [1_790_000_000_000 - 8 * 3600_000 * 90], "rate": [0.0]}).to_parquet(tmp_path / "TESTUSDT_funding.parquet")
    n = data.refresh_funding(cfg, today="2026-12-03")
    assert n == 2 and len(pd.read_parquet(tmp_path / "TESTUSDT_funding.parquet")) == 3
    assert data.refresh_funding(cfg, today="2026-12-03") == 0  # idempotent
