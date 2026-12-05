"""P2c A6: `research/ml1/tohum_egit.py` (tarihsel tohum golge model egitimi) sentetik gecmisle."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "ml1"))
pytest.importorskip("pyarrow")

import ml1_motor_destek as T  # noqa: E402

from trader_engine import olcumler as OL  # noqa: E402
from trader_ml.ml1 import model as M  # noqa: E402

_spec = importlib.util.spec_from_file_location("tohum_egit", ROOT / "research" / "ml1" / "tohum_egit.py")
TE = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(TE)

SINIR = "2026-10-20T00:00:00+00:00"            # sentetik gecmiste (nisan-kasim) bir sinir: sonrasi egitime girmez


@pytest.fixture(scope="module")
def hist(tmp_path_factory):
    d = tmp_path_factory.mktemp("tohum_hist") / "hist"
    T.write_history(d)
    return d


@pytest.fixture(scope="module")
def paket(hist):
    return TE.egit(hist, ["BTC/USDT", "ETH/USDT"], tfs=("1h", "4h"), bas="2026-05-01", sinir=SINIR, log=lambda *a: None)


