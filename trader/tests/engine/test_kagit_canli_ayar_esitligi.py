"""Paper Neon profile and the separate live profile deliberately have different trading universes."""
from __future__ import annotations

import json
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[2] / "config"
def _oku(ad):
    return json.loads((CONFIG / ad).read_text(encoding="utf-8"))


def test_paper_neon_scope_is_separate_from_live_scope():
    p, c = _oku("engine.paper.json"), _oku("engine.live.json")
    assert p["strategy"] == "neon_v1" and p["pairs"] == ["BTC/USDT", "XAU/USDT"]
    assert c["strategy"] == "bos" and len(c["pairs"]) == 107
    assert p["clusters"] and set(p["cost_overrides"]) <= set(p["pairs"])
    assert set(c["clusters"]) != set(p["clusters"])
    assert p["risk"]["daily_max_loss"] == 0.20 and c["risk"]["daily_max_loss"] == 0.05
    assert (c["risk"]["max_open_risk"], c["risk"]["max_same_dir_risk"]) == (0.06, 0.04)
    assert p["max_positions"] == c["max_positions"] == 50
    assert p["exit_modes"] == c["exit_modes"]
