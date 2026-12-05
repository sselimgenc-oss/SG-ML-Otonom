"""Tablo deposu: artimli ekleme == tam yeniden kurulum; arms_hash degisince yeniden kurulum; bos cikis alanlari; cikis kancasi."""
from __future__ import annotations

import importlib.util

import pandas as pd
import pytest

from trader_engine.marketdata.sources import pair_stem
from trader_ml.ml1 import build as B
from trader_ml.ml1 import data as D
from trader_ml.ml1 import scan as SC
from trader_ml.ml1 import table as T

from ml1_destek import PAIR, STARTUP, sentetik

TF = "4h"
KW = dict(startup=STARTUP, min_contig=5, warmup_bars=900, warmup_days=150)       # kucuk sentetik seri icin


@pytest.fixture()
def hist(tmp_path):
    b = sentetik(n=1500)
    d = b.reset_index().rename(columns={"index": "date"})
    d["date"] = d["date"].astype("datetime64[ms, UTC]")
    h = tmp_path / "hist"
    h.mkdir()
    d.to_feather(h / f"{pair_stem(PAIR)}-4h-futures.feather")
    return h


def _build(root, hist, until, **kw):
    tbl = T.CandidateTable(root)
    B.build(tbl, hist, [PAIR], [TF], until=pd.Timestamp(until).to_pydatetime(), log=lambda *_: None,
            **{**KW, **kw})
    return tbl


def test_gercek_hash_kol_kaynagina_duyarli(monkeypatch):
    h1 = SC.arms_hash()
    assert h1 == SC.arms_hash() and len(h1) == 64
    assert SC.arms_hash(["T1@1h"]) != h1                                   # kol listesi hash'e girer


def test_cikis_alanlari_bos_ve_guncellenebilir(tmp_path, hist, monkeypatch):
    son = sentetik(n=1500).index[-1] + pd.Timedelta("4h")
    tbl = _build(tmp_path / "t", hist, son)
    df = tbl.read()
    assert set(T.EXIT_COLUMNS) <= set(df.columns)
    assert df["exit_ts"].isna().all() and df["r_net"].isna().all() and df["exit_reason"].isna().all()
    assert len(tbl.read(only_pending_exit=True)) == len(df)
    # 26.11 sahip karari: cikis simulatoru kaldirildi; cikis sutunlari sema uyumu icin kalir ve her zaman null yazilir
    assert importlib.util.find_spec("trader_ml.ml1.exitsim") is None and importlib.util.find_spec("trader_ml.ml1.costs") is None
    assert not hasattr(B, "simulate_pending") and not hasattr(B, "exit_module") and not hasattr(B, "exit_hash")
    assert not hasattr(D, "load_15m")
    assert len(tbl.read(only_pending_exit=True)) == len(df)
    assert df[list(T.EXIT_COLUMNS)].isna().all().all()


