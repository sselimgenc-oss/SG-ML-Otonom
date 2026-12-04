"""extends katmanları: v2/v4 efektif cfg ve cfg_hash, refactor ÖNCESİ dondurulan değerlerle aynı olmalı."""
import json
from pathlib import Path

import pytest

from sgbot.data import cfg_hash, inst_cfg, load_cfg

ROOT = Path(__file__).parent.parent
FROZEN = json.loads((Path(__file__).parent / "frozen_cfg.json").read_text())


@pytest.mark.parametrize("f", ["config_v2.yaml", "config_v4.yaml"])
def test_effective_cfg_and_hash_frozen(f):
    b = load_cfg(str(ROOT / f))
    assert "extends" not in b
    assert json.loads(json.dumps(b, default=str)) == FROZEN[f]["base"]
    assert {n: cfg_hash(inst_cfg(b, n)) for n in b["instruments"]} == FROZEN[f]["hash"]


@pytest.mark.parametrize("f", ["config.yaml", "config_v2.yaml", "config_v3.yaml", "config_v4.yaml"])
def test_spx_oil_dev_null(f):
    b = load_cfg(str(ROOT / f))
    for n in ("SPX", "OIL"):
        assert "dev" in b["instruments"][n] and b["instruments"][n]["dev"] is None
        assert inst_cfg(b, n)["dev"] is None


def test_extends_relative_and_override(tmp_path):
    (tmp_path / "a.yaml").write_text("x: {p: 1, q: 2}\ny: 3\n")
    (tmp_path / "b.yaml").write_text("extends: a.yaml\nx: {q: 9}\n")
    assert load_cfg(str(tmp_path / "b.yaml")) == {"x": {"p": 1, "q": 9}, "y": 3}


def test_state_json_never_nan(tmp_path):
    import numpy as np
    from sgbot import state
    s = state.load(tmp_path / "s.json")
    s["eq_r"], s["lag_h"], s["position"] = float("nan"), np.float64("inf"), {"x": [float("-inf"), np.float64("nan")]}
    state.save(tmp_path / "s.json", s)

    def bad(c):
        raise AssertionError(f"yasak sabit: {c}")
    d = json.loads((tmp_path / "s.json").read_text(), parse_constant=bad)
    assert d["eq_r"] is None and d["lag_h"] is None and d["position"] == {"x": [None, None]}


def test_replay_diff(tmp_path):
    import importlib.util
    sp = importlib.util.spec_from_file_location("replay_diff", ROOT / "scripts" / "replay_diff.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    row = dict(entry_t=1, exit_t=5, side=1, entry=10.0, stop=9.0, exit=12.0, kind="tgt", risk=1.0, r_ex_funding=2.0, tf="1h", setup="x")
    import pandas as pd
    for d, extra in (("br", dict(r=1.9, funding_final=True)), ("rp", dict(r=2.0, funding_final=False))):
        (tmp_path / d / "state").mkdir(parents=True)
        pd.DataFrame([{**row, **extra}]).to_csv(tmp_path / d / "state" / "trades.csv", index=False)
    (tmp_path / "br" / "state" / "state.json").write_text('{"last_bar": 10, "ledger_version": 2}')
    assert m.diff(tmp_path / "rp" / "state", tmp_path / "br" / "state") == []
    pd.DataFrame([{**row, "stop": 8.0}]).to_csv(tmp_path / "rp" / "state" / "trades.csv", index=False)
    assert m.diff(tmp_path / "rp" / "state", tmp_path / "br" / "state") == ["trades.csv: sütun stop uyuşmuyor"]
