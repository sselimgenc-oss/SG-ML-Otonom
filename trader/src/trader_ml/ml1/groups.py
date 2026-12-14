"""ML1: kurulum (setup) -> fikir grubu eslemesi (42 kurulum, 18 grup; sahip karari ile 16 kurulum kaldirildi, 30.11'de 8 ikiz kurulum birlesti (55 -> 47; eski ad -> kalan kimlik: arms.BIRLESEN_KURULUM), 30.11'de Fable notu 60 alti 5 kurulum kaldirildi (47 -> 42), uyeleri kalmayan CANDLE_STAR3 ve EXHAUSTION gruplari da) ve kural kolu listesi.

`family` ve `tf` ayri sutunlar olarak tutulur; grup yalniz fikir (ornek: PULLBACK_1LEG) sinifidir.
M1 (ML kolu), DL1 ve HB1 kaldirildi (25.11); kural kolu degildir: aday tablosuna girmez."""
from __future__ import annotations

import json
from pathlib import Path

# grup -> kurulumlar (kurulum = SETUP; formasyon kollari `AILE-KOD`)
_GRUP_KURULUM: dict[str, tuple[str, ...]] = {
    "PULLBACK_1LEG": ("T1", "T1-SEVIYE", "IN1-MAGERI", "IN1-FIBO"),
    "PULLBACK_2LEG": ("H2",),
    "TREND_BREAKOUT": ("TF1", "IN1-HACIM", "TREND_BAR_BRK"),
    "RANGE_EDGE": ("R1", "GF1-YATAY"),
    "LEVEL_RETEST": ("B1", "GF1-RETEST"),
    "FALSE_BREAK": ("F1", "GF1-SAHTE", "MF1-ICSAHTE", "BEAR_TRAP"),
    "SQUEEZE_BREAK": ("S1", "DARVAS_BRK"),
    "CHART_CONT": ("GF1-UCGEN", "GF1-BAYRAK"),
    "CHART_REVERSAL": ("GF1-IKILI", "GF1-OBO", "GF1-KAMA"),
    "CHANNEL_TLINE": ("GF1-KANAL", "PA2-TCIZGI"),
    "CANDLE_PIN": ("MF1-PINBAR",),
    "CANDLE_ENGULF": ("MF1-YUTAN",),
    "CANDLE_INSIDE": ("MF1-ICCUBUK",),
    "OSC_REVERSAL": ("IN1-RSI", "IN1-STOK", "IN1-UYUMSUZ", "ATR_ASYM_REV"),
    "MA_CROSS": ("IN1-MAKESISIM", "IN1-MACD"),
    "MA_TREND_FLIP": ("IN1-KUMO",),
    "BAND_VWAP": ("IN1-BOLL", "IN1-BOLLKIR", "IN1-VWAP"),
    "SD_ZONE": ("PA2-BOLGE", "PA2-EMIRBLOK", "PA2-FVG", "PA2-ONCEKI"),
}
GRUP_ADLARI: tuple[str, ...] = tuple(_GRUP_KURULUM)
# 18 grup -> 4 ust baslik (YALNIZ yalin model olcumu `yalin_model` ve belgeler; etkin modelin girdisi degildir)
UST_AILE: dict[str, str] = {
    **dict.fromkeys(("PULLBACK_1LEG", "PULLBACK_2LEG", "TREND_BREAKOUT", "SQUEEZE_BREAK", "MA_CROSS", "MA_TREND_FLIP"), "TREND"),
    **dict.fromkeys(("RANGE_EDGE", "FALSE_BREAK", "OSC_REVERSAL", "BAND_VWAP"), "DONUS"),
    **dict.fromkeys(("LEVEL_RETEST", "CHART_CONT", "CHART_REVERSAL", "CHANNEL_TLINE", "SD_ZONE"), "FIYAT_HAREKETI"),
    **dict.fromkeys(("CANDLE_PIN", "CANDLE_ENGULF", "CANDLE_INSIDE"), "MUM"),
}
UST_AILE_ADLARI: tuple[str, ...] = ("TREND", "DONUS", "FIYAT_HAREKETI", "MUM")
GRUPLAR: dict[str, str] = {s: g for g, ss in _GRUP_KURULUM.items() for s in ss}      # setup -> grup
DISLANAN_AILELER = ("M1", "DL1", "HB1")                                                # kural kolu degil
CONFIG_YOLU = Path(__file__).resolve().parents[3] / "config" / "engine.paper.json"


def split_arm_id(arm_id: str) -> tuple[str, str]:
    """`IN1-RSI@1h` -> (`IN1-RSI`, `1h`)."""
    setup, _, tf = arm_id.partition("@")
    return setup, tf


def family(arm_id_or_setup: str) -> str:
    """`MF1-YUTAN@1h` -> `MF1`; `T1@4h` -> `T1`."""
    return split_arm_id(arm_id_or_setup)[0].split("-")[0]


def group(arm_id_or_setup: str) -> str:
    """Fikir grubu; bilinmeyen kurulum KeyError (sessiz varsayilan yok)."""
    return GRUPLAR[split_arm_id(arm_id_or_setup)[0]]


def rule_arm_ids(config_path: str | Path | None = None) -> list[str]:
    """config/engine.paper.json `arms` icinden kural kollari (M1/DL1/HB1 haric), config sirasiyla."""
    cfg = json.loads(Path(config_path or CONFIG_YOLU).read_text(encoding="utf-8"))
    return [a for a in (cfg.get("arms") or []) if family(a) not in DISLANAN_AILELER]
