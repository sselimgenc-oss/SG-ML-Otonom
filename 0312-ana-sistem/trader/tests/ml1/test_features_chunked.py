"""Bellek-dostu (cift basina) ozellik kurulumu, eski tek-seferlik yolla ayni sonucu verir; parcali lojistik/standartlastirma da ayni."""
from __future__ import annotations

import numpy as np
import pandas as pd

from trader_ml.ml1 import features as F
from trader_ml.ml1 import model as M

from ml1_destek import PAIR


def _iki_cift(scanned: pd.DataFrame) -> pd.DataFrame:
    a = scanned.assign(pair=PAIR)
    b = scanned.iloc[::2].assign(pair="SYN2/USDT")
    c = pd.concat([a, b], ignore_index=True)
    c["r_net"] = 0.5
    c["exit_ts"] = c["decision_ts"] + pd.Timedelta(hours=8)
    c["status"] = "ok"
    c["censored"] = 0
    return c.sort_values(["decision_ts", "arm_id", "pair"], kind="stable").reset_index(drop=True)


def test_parcali_lojistik_ayni():
    rng = np.random.default_rng(1)
    n, k = 5000, 6
    X = rng.standard_normal((n, k))
    X[rng.random((n, k)) < 0.05] = np.nan
    y = (rng.random(n) < 0.5).astype(float)
    w = rng.uniform(0.2, 1.0, n)
    st1 = M.fit_standardizer(X, chunk=10 ** 9)
    st2 = M.fit_standardizer(X, rows=np.arange(n), chunk=700)
    for key in ("fill", "mean", "std"):
        np.testing.assert_allclose(st1[key], st2[key], rtol=1e-10)
    Z = M.standardize(X, st1)
    c1, b1 = M.fit_logistic(Z, y, w, 1.0, chunk=10 ** 9)
    c2, b2 = M.fit_logistic(M.standardize(X, st1, np.arange(n), dtype=np.float32, chunk=700), y, w, 1.0, chunk=700)
    np.testing.assert_allclose(c1, c2, atol=1e-4)
    assert abs(b1 - b2) < 1e-4
