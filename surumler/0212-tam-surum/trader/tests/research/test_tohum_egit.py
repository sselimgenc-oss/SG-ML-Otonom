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


def test_17_paket_yazilir_yuklenir_kaynak_egitim_son_sinirdan_once_uyari_dolu(paket, tmp_path):
    yol = tmp_path / "ml1_tohum" / "ml1_tohum_package.json"
    from trader_engine import ml1_ogren as OG
    OG._atomik_yaz_bayt(yol, json.dumps(paket, sort_keys=True, indent=1).encode())
    got, why = M.load_package(yol)
    assert got is not None and why is None and got["online"]["kaynak"] == "tarihsel_tohum"
    t = got["tohum"]
    assert pd.Timestamp(t["egitim_son"]) < pd.Timestamp(SINIR) and pd.Timestamp(t["egitim_bas"]) >= pd.Timestamp("2026-05-01", tz="UTC") and t["n"] == got["n_train"] > 50
    assert t["uyari"] == OL.TOHUM_UYARI and "iyimser" in t["uyari"] and "26.11.2026" in t["uyari"]
    assert list(got["feature_names"]) == M.feature_names() and got["threshold"] == 0.5


def test_17_sinirdan_sonra_cikan_satir_egitimde_yok_ve_varsayilan_sinir(paket, hist):
    erken = TE.egit(hist, ["BTC/USDT", "ETH/USDT"], tfs=("1h", "4h"), bas="2026-05-01", sinir="2026-08-01T00:00:00+00:00", log=lambda *a: None)
    assert erken["tohum"]["n"] < paket["tohum"]["n"] and pd.Timestamp(erken["tohum"]["egitim_son"]) < pd.Timestamp("2026-08-01", tz="UTC")
    assert OL.TEMIZ_SINAV_BASI == "2026-11-26T20:00:00+00:00" and TE.TEMIZ_SINAV_BASI == OL.TEMIZ_SINAV_BASI and TE.BAS_VARSAYILAN == "2024-01-01"


def test_17_cli_main_yazar_ve_kapi_yukler(hist, tmp_path):
    out = tmp_path / "t" / "ml1_tohum_package.json"
    assert TE.main(["--hist-dir", str(hist), "--out", str(out), "--bas", "2026-05-01", "--sinir", SINIR, "--pairs", "BTC/USDT,ETH/USDT", "--tf", "1h,4h"]) == 0
    from trader_engine.ml1_gate import Ml1Gate
    g = Ml1Gate({"paket_yolu": str(tmp_path / "x.json")})
    g.tohum_yolu = out
    assert g._tohum(pd.Timestamp("2026-12-01", tz="UTC")) is not None
