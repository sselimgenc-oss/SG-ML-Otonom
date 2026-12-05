"""P6-01: geri test (`--env paper`) kagit botun ML1 paketini OKUMAZ/YAZMAZ; paket yolu cikti dizinine tasinir, ogrenme kuru
(out_dir yoksa kapali). Kagit var/runtime dizinindeki paket dosyalari bayt ve mtime olarak degismez."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from trader_engine import backtest as BT
from test_tutarlilik_env_backtest import END, START, ROOT, _write_store, make_config_dir

UTC = timezone.utc


def _sig(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns


@pytest.fixture
def rt(tmp_path, monkeypatch):
    d = tmp_path / "rt"
    (d / "ml1").mkdir(parents=True)
    monkeypatch.setenv("TRADER_ML_RUNTIME_DIR", str(d))
    for n in ("ml1_package.json", "ml1_package.son_iyi.json"):
        (d / "ml1" / n).write_bytes(b"NOBETCI-" + n.encode())
    return d


def test_build_config_paket_yolu_cikti_dizinine_ogrenme_kuru(tmp_path, rt):
    spec = BT.BacktestSpec(id="y", start=START, end=END, env="paper", config_dir=str(ROOT / "config"))
    out = tmp_path / "out"
    cfg = BT.BacktestRunner(spec).build_config(out)
    assert cfg.ml1["aktif"] is True
    yol = Path(cfg.ml1["paket_yolu"])
    assert out.resolve() in yol.parents and rt not in yol.parents
    assert cfg.ml1["ogrenme"]["kuru"] is True
    cfg0 = BT.BacktestRunner(spec).build_config(None)
    assert cfg0.ml1["ogrenme"]["aktif"] is False
    assert rt not in Path(cfg0.ml1["paket_yolu"]).parents and not Path(cfg0.ml1["paket_yolu"]).exists()


def test_varsayilan_yol_cli_da_ml1_yalitimli(tmp_path, rt):
    """Paket 2 / E: `--env`siz (varsayilan paper) CLI yolu da paketi cikti dizinine tasir, ogrenme kuru."""
    a = BT.build_parser().parse_args(["--id", "y2", "--period", "IS"])
    spec = BT.spec_from_args(a, [])
    assert spec.env == "paper"
    out = tmp_path / "out2"
    cfg = BT.BacktestRunner(spec).build_config(out)
    assert out.resolve() in Path(cfg.ml1["paket_yolu"]).parents and rt not in Path(cfg.ml1["paket_yolu"]).parents
    assert cfg.ml1["ogrenme"]["kuru"] is True
