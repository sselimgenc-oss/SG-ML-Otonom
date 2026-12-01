"""`docs/guncel-rakamlar.md` sayilari koddan dogrulanir; guncel belgelerde eski rakamlar yok; tarihce belgelerinde yonlendirme notu var."""
from __future__ import annotations

import json
import re
from pathlib import Path

from trader_ml.ml1 import groups as G
from trader_ml.ml1 import model as M

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "guncel-rakamlar.md").read_text(encoding="utf-8")
NOT = "> 28.11.2026: Bu belge tarihçedir. Güncel rakamlar: docs/guncel-rakamlar.md."


def test_cumledeki_sayilar_koddan_dogrulanir():
    cfg = json.loads((ROOT / "config" / "engine.paper.json").read_text(encoding="utf-8"))
    assert len(cfg["pairs"]) == 107 and len(G.GRUPLAR) == 38 and len(G.GRUP_ADLARI) == 18 and len(G.rule_arm_ids()) == 111
    assert len(M.feature_names()) == 63 and M.TFS == ("1h", "4h", "1d")
    arms = G.rule_arm_ids()
    assert [sum(1 for a in arms if a.endswith("@" + tf)) for tf in ("1h", "4h", "1d")] == [38, 37, 36]
    cumle = re.search(r"\*\*(107 enstrüman.*?)\*\*", DOC).group(1)
    for parca in ("107 enstrüman", "3 giriş zaman dilimi", "38 kurulum", "18 fikir grubu", "111 kol", "1s 38 + 4s 37 + 1g 36", "model girdisi 63"):
        assert parca in cumle


def test_ust_aile_tablosu_ve_aile_onekleri():
    for g, u in G.UST_AILE.items():
        assert g in DOC and u in DOC
    assert len({G.family(s) for s in G.GRUPLAR}) == 11
    for a in {G.family(s) for s in G.GRUPLAR}:
        assert a in DOC


def test_guncel_belgelerde_eski_rakam_yok_tarihcede_not_var():
    for p in ("README.md", "docs/strateji-spec.md", "docs/kagit-degerlendirme-plani.md", "docs/ml-filtre-aktif-spec.md", "docs/panel-spec.md", "docs/telegram-spec.md"):
        t = (ROOT / p).read_text(encoding="utf-8")
        assert "44 enstrüman" not in t.replace("44 enstrüman tarihçedir", ""), p
        assert "15dk/1s/4s/1g" not in t and "4 zaman dilimi" not in t, p
    for p in [*(ROOT / "docs" / "motor").glob("dd12-*.md"), *(ROOT / "docs" / "ml").glob("*.md")]:
        assert p.read_text(encoding="utf-8").startswith(NOT), p.name
