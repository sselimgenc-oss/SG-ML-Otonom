"""Paket 2 / B: orneklem-disi sinama motor tarafinda KAPATILAMAZ: `engine.py` kurucuya `sinama` gecirmez, config'ten okunmaz."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ml1"))
pytest.importorskip("pyarrow")

import ml1_motor_destek as T  # noqa: E402


@pytest.fixture(scope="module")
def hist(tmp_path_factory):
    d = tmp_path_factory.mktemp("sinama_hist") / "hist"
    T.write_history(d)
    return d


def test_config_sinama_false_olsa_da_motorda_sinama_acik(tmp_path, hist):
    ml1 = {"aktif": True, "paket_yolu": str(tmp_path / "models" / "ml1_package.json"),
           "ogrenme": {"aktif": True, "kuru": False, "min_islem": 6, "min_islem_tf": 0, "esik": 0.50}}
    eng = T.make_engine(tmp_path, hist, ml1)
    assert eng.ogren is not None and eng.ogren.sinama is True
    ml1["ogrenme"]["sinama"] = False                         # bilinmeyen anahtar: config reddeder (okunmaz)
    from trader_engine.config import ConfigError
    with pytest.raises(ConfigError):
        T.make_engine(tmp_path / "b", hist, ml1)


def test_motor_yeni_sinama_ayarlarini_ogreniciye_gecirir(tmp_path, hist):
    ml1 = {"aktif": True, "paket_yolu": str(tmp_path / "models" / "ml1_package.json"),
           "ogrenme": {"aktif": True, "kuru": False, "min_islem": 6, "min_islem_tf": 0, "esik": 0.50, "sinama_dilim": 5, "sinama_z0": 1.8, "sinama_z_artis": 0.2,
                       "sinama_z_tavan": 2.5, "arsiv_sakla": 7}}
    eng = T.make_engine(tmp_path, hist, ml1)
    assert eng.ogren.sinama is True and eng.ogren.sinama_deneme == 1 and eng.ogren.arsiv_sakla == 7
    assert eng.ogren.sinama_ayar == {"sinama_dilim": 5, "sinama_z0": 1.8, "sinama_z_artis": 0.2, "sinama_z_tavan": 2.5}
    assert eng.ml1.kume_fn is not None and eng.ml1.risk_bant_izni is False
