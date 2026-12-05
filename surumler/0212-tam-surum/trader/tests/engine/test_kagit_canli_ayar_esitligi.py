"""25.11 denetim #16: ortak ayar dosyasi yerine esitlik testi. Kagit ve canli ayar dosyalarinda kol/kume/risk/cikis/masraf/tavan
bloklari birebir ayni olmali ("kagit = canli")."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

CONFIG = Path(__file__).resolve().parents[2] / "config"
ORTAK = ("arms", "clusters", "risk", "exit_modes", "cost_overrides", "max_positions")


def _oku(ad):
    return json.loads((CONFIG / ad).read_text(encoding="utf-8"))


@pytest.mark.parametrize("anahtar", ORTAK)
def test_kagit_ve_canli_ortak_blok_birebir_ayni(anahtar):
    p, c = _oku("engine.paper.json"), _oku("engine.live.json")
    assert anahtar in p and anahtar in c, anahtar
    if anahtar == "risk":                                   # 01.12 aksam: canli ayri temkinli set; yalniz gunluk zarar farkli (paper 0.20 / canli 0.08)
        assert (p[anahtar]["daily_max_loss"], c[anahtar]["daily_max_loss"]) == (0.20, 0.08)
        p, c = {anahtar: {k: v for k, v in p[anahtar].items() if k != "daily_max_loss"}}, {anahtar: {k: v for k, v in c[anahtar].items() if k != "daily_max_loss"}}
    assert p[anahtar] == c[anahtar], anahtar
