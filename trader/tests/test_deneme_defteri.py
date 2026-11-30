"""Deneme defteri (`docs/deneme-defteri.md`) ile `olcumler.DENEME_SAYISI` / `TEMIZ_SINAV_BASI` sabitleri ayni; sayi depodan dogrulanir."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pandas as pd

from trader_engine import olcumler as OL
from trader_ml.ml1 import groups as G

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "deneme-defteri.md").read_text(encoding="utf-8")


def test_belge_ve_sabitler_esit():
    n = re.search(r"^DENEME_SAYISI = (\d+)$", DOC, re.M)
    t = re.search(r"^TEMIZ_SINAV_BASI = (\S+)$", DOC, re.M)
    assert n and t and int(n.group(1)) == OL.DENEME_SAYISI and pd.Timestamp(t.group(1)) == pd.Timestamp(OL.TEMIZ_SINAV_BASI)
    assert OL.DENEME_SAYISI >= 71


def test_sayi_depodan_dogrulanir():
    kurulum = len(G.GRUPLAR) + 16 + 8 + 5 + 4                                     # 38 aktif + 16 kaldirilan + 8 birlesen + 5 + 4 kaldirilan (30.11; groups.py doc-string'i)
    assert "16 kurulum kaldirildi" in (ROOT / "src" / "trader_ml" / "ml1" / "groups.py").read_text(encoding="utf-8")
    csv_n = len(list(csv.DictReader(open(ROOT / "research" / "trial_registry.csv", encoding="utf-8"))))
    ek_n = len(json.loads((ROOT / "research" / "extra_registry.json").read_text(encoding="utf-8")))
    assert kurulum == 71 and OL.DENEME_SAYISI == kurulum + csv_n + ek_n + 1                 # +1: 28.11 tarihsel tohumlu golge ML1 (belgede satir)
    assert "Tarihsel tohumlu gölge ML1 (yalnız puan)" in DOC and OL.DENEME_SAYISI == 131


def test_belge_ilani_ve_kurali_iceriyor_ve_dogrulanmadi_isareti():
    assert "26.11.2026 sıfırlamasından sonraki kâğıt işlemler" in DOC and "saklı dönemi 23.11.2026'da açıldı" in DOC and "yeni kurulum/ayar denemesi" in DOC
    assert "doğrulandı 28.11, sunucu defteri: ilk giriş 2026-11-26T20:00Z" in DOC and "DOĞRULANMADI" not in DOC
