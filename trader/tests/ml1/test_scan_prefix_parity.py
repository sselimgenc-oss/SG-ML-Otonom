"""Tam tarih taramasindaki satir i = canli yol (yalniz i'ye kadar prefix + mod.compute son satir). Ileriye bakis testi."""
from __future__ import annotations

import numpy as np
import pandas as pd

from trader_ml.ml1 import scan as SC

from ml1_destek import PAIR, TF

BASE = ("T1", "R1", "TF1", "B1", "H2", "S1", "F1")
FORM = ("MF1", "GF1", "IN1", "PA2")


def _eq(p: dict, r: pd.Series) -> bool:
    return (p is not None and p["side"] == r["side"] and np.isclose(p["entry"], r["entry_ref"], rtol=1e-9)
            and np.isclose(p["stop"], r["stop"], rtol=1e-9) and np.isclose(p["target"], r["target"], rtol=1e-9, equal_nan=True))


def _ornek(scanned: pd.DataFrame, aileler, n: int) -> pd.DataFrame:
    sub = scanned[scanned["family"].isin(aileler) | scanned["arm_id"].str.split("@").str[0].isin(aileler)]
    assert len(sub) >= n, (len(sub), aileler)
    return sub.sample(n, random_state=3)


def test_after_ns_ile_ms_indeksli_seri(bars4h):
    # feather tarihi ms birimli; build.py `since - 1ns` (ns) verir: birim uyusmazligi ValueError vermemeli
    ms = bars4h.copy()
    ms.index = ms.index.as_unit("ms")
    after = ms.index[800] + pd.Timedelta("4h") - pd.Timedelta(1, "ns")
    df = SC.scan_pair_tf(PAIR, TF, ms, ms, after=after)
    assert len(df) == 0 or (df["decision_ts"] >= ms.index[800] + pd.Timedelta("4h")).all()
