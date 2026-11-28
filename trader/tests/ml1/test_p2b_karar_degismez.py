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


# ------------------------------------------------------------------------------------------------ P2c-15/16: tohum paketi VAR/YOK
class _SinamasizOgrenici(OG.Ml1Ogrenici):
    """min_islem = 6 mekanik kosu (n kucuk): orneklem-disi sinama yalniz test icin kapali (motor `sinama` gecirmez)."""

    def __init__(self, *a, **kw):
        kw["sinama"] = False
        super().__init__(*a, **kw)


def _tohum_yaz(yol, *, bozuk_ad=False):
    import numpy as np
    names = M.feature_names()
    k = len(names)
    st = {"fill": np.zeros(k), "mean": np.zeros(k), "std": np.ones(k)}
    rng = np.random.default_rng(1)
    pkg = M.build_package(names, st, rng.normal(size=k) * 0.2, 0.0, 0.5, 1.0, train_start="2024-01-01", train_end="2026-11-01", n_train=100)
    pkg = json.loads(json.dumps(pkg))
    pkg.pop("sha256")
    pkg["online"] = {"surum": 1, "kaynak": "tarihsel_tohum"}
    pkg["tohum"] = {"egitim_bas": "2024-01-01", "egitim_son": "2026-11-01", "n": 100, "uyari": "x"}
    pkg = M._clean(pkg)
    pkg["sha256"] = M.package_hash(pkg)
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(pkg))


def _kos_tohum(tmp, hist, tohum_var, monkeypatch, *, patla=None):
    mp = monkeypatch
    mp.setattr(OG, "Ml1Ogrenici", _SinamasizOgrenici)
    ml1 = {"aktif": True, "paket_yolu": str(tmp / "models" / "ml1_package.json"),
           "ogrenme": {"aktif": True, "kuru": False, "min_islem": 6, "min_islem_tf": 0, "esik": 0.50, "sinama_gercek_se_maks": 0.0}}
    eng = T.make_engine(tmp, hist, ml1)
    if tohum_var:
        _tohum_yaz(Path(eng.cfg.path("ml1_tohum")) / "ml1_tohum_package.json")
    if patla is not None:
        patla(eng)
    eng.run_range(T.START, T.START + timedelta(days=4))
    d = Path(eng.cfg.path("ml1_ogren"))
    oku = lambda ad: [json.loads(x) for f in sorted(d.glob(f"{ad}-*.jsonl")) for x in f.read_text().splitlines()]  # noqa: E731
    islemler = [(t.trade_id, t.pair, t.side, str(t.entry_ts), t.r_multiple) for t in eng.ledger.list_closed_trades(limit=10000)]
    paket = (tmp / "models" / "ml1_package.json")
    return eng, T.decisions(eng), oku("alinanlar"), oku("sonuclar"), islemler, (paket.read_bytes() if paket.exists() else None)


def test_15_tohum_paketi_var_yok_karar_verdict_defter_x_ve_yayinlanan_paket_ayni_fark_yalniz_skor_tohum(tmp_path, hist, monkeypatch):
    a, da, xa, sa, ia, pa = _kos_tohum(tmp_path / "var", hist, True, monkeypatch)
    b, db, xb, sb, ib, pb = _kos_tohum(tmp_path / "yok", hist, False, monkeypatch)
    assert da and da == db                                                                     # karar listesi + Verdict ozellikleri (features)
    assert ia and ia == ib and pa is not None and pa == pb                                      # defter ve yayinlanan paket (sha dahil) BIREBIR
    assert [r["x"] for r in xa] == [r["x"] for r in xb] and xa
    assert any("skor_tohum" in r and 0.0 < r["skor_tohum"] < 1.0 for r in xa) and not any("skor_tohum" in r for r in xb)
    sade = lambda rows: [{k: v for k, v in r.items() if k != "skor_tohum"} for r in rows]  # noqa: E731
    assert sade(xa) == xb and sade(sa) == sb                                                    # fark YALNIZ skor_tohum
    assert any("skor_tohum" in r for r in sa)
    assert a.ml1.counters["ml1_tohum_hata"] == 0 and a.ogren.etiketli()["skor_tohum"].notna().any() and b.ogren.etiketli()["skor_tohum"].isna().all()


def test_16_paths_tohum_yolunu_icermez_ve_tohum_hatasi_adayi_durdurmaz(tmp_path, hist, monkeypatch):
    from types import SimpleNamespace

    from trader_engine import ml1_gate as MG
    tohum_sha = {}

    def patla(eng):
        assert eng.ml1._paths == (Path(eng.ml1._paths[0]),) and eng.ml1.tohum_yolu is not None and eng.ml1.tohum_yolu not in eng.ml1._paths
        real = MG.M
        tohum_sha["s"] = json.loads(eng.ml1.tohum_yolu.read_text())["sha256"]

        def score(pkg, df):
            if pkg.get("sha256") == tohum_sha["s"]:
                raise RuntimeError("tohum patladi")
            return real.score(pkg, df)
        monkeypatch.setattr(MG, "M", SimpleNamespace(load_package=real.load_package, score=score))
    a, da, xa, sa, ia, pa = _kos_tohum(tmp_path / "var", hist, True, monkeypatch, patla=patla)
    b, db, xb, sb, ib, pb = _kos_tohum(tmp_path / "yok", hist, False, monkeypatch)
    assert a.ml1.counters["ml1_tohum_hata"] > 0                                                 # istisna sayildi
    assert da == db and ia == ib and [r["x"] for r in xa] == [r["x"] for r in xb] and pa == pb  # aday yine islendi: hicbir sey degismedi
    assert not any("skor_tohum" in r for r in xa)
