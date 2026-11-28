"""P2b kesin siniri: olcum/kayit isleri islem kararini, x'i, paketi ve defteri DEGISTIRMEZ (olcum acik == olcum=None)."""
from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("pyarrow")

import ml1_motor_destek as T  # noqa: E402

from trader_engine import ml1_ogren as OG  # noqa: E402
from trader_ml.ml1 import model as M  # noqa: E402


@pytest.fixture(scope="module")
def hist(tmp_path_factory):
    d = tmp_path_factory.mktemp("karar_hist") / "hist"
    T.write_history(d)
    return d


def _kos(tmp, hist, olcum_acik):
    ml1 = {"aktif": True, "paket_yolu": str(tmp / "models" / "ml1_package.json"),
           "ogrenme": {"aktif": True, "kuru": False, "min_islem": 200, "min_islem_tf": 0, "esik": 0.50}}
    eng = T.make_engine(tmp, hist, ml1)
    if not olcum_acik:
        eng.olcum = None
    else:
        assert eng.olcum is not None
    eng.run_range(T.START, T.START + timedelta(days=3))
    d = Path(eng.cfg.path("ml1_ogren"))
    alinan = [json.loads(x) for f in sorted(d.glob("alinanlar-*.jsonl")) for x in f.read_text().splitlines()]
    islemler = [(t.trade_id, t.pair, t.side, str(t.entry_ts), t.r_multiple) for t in eng.ledger.list_closed_trades(limit=10000)] + \
               [(t.trade_id, t.pair, t.side, str(t.entry_ts)) for t in eng.ledger.list_open_trades()]
    paket = (tmp / "models" / "ml1_package.json")
    return eng, T.decisions(eng), alinan, islemler, (paket.read_bytes() if paket.exists() else None)


def test_olcum_acik_ve_kapali_ayni_kararlar_x_defter_paket(tmp_path, hist):
    a, da, xa, ia, pa = _kos(tmp_path / "acik", hist, True)
    b, db, xb, ib, pb = _kos(tmp_path / "kapali", hist, False)
    assert da and da == db                                                       # karar listesi: cift, kol, yon, D, alindi/atlandi nedeni, Verdict ozellikleri
    assert [r["x"] for r in xa] == [r["x"] for r in xb] and xa
    assert ia == ib and pa == pb
    assert len(xa[0]["x"]) == len(M.feature_names())                              # model girdisi 63: `baglam` x'e girmez
    assert any(r.get("baglam") is not None for r in xa) and all("baglam" in r for r in xa)         # kayit var (karar yok)
    assert (Path(a.cfg.path("olcum")) / "ozet.json").exists() and not Path(b.cfg.path("olcum")).exists()
