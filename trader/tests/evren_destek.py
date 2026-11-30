"""26.11 sahip karari testleri icin ortak sabitler: evren 6 cift (29.11), giris zaman dilimleri 1h/4h/1d, 16 kurulum kaldirildi.
Kaldirilan kurulumlar koddan da silindi (Paket 3: discover() 55 kurulum; 30.11: 8 birlestirme -> 47; 5 kaldirma -> 42; 4 kaldirma -> 38); sabit 'kayitta da yok' negatif testleri icindir."""
from __future__ import annotations

EVREN = tuple(f"{b}/USDT" for b in ("BTC", "ETH", "SOL", "XRP", "TRX", "XAU"))      # 29.11 sahip karari: evren 6 cift
HISSELER = tuple(f"{b}/USDT" for b in ("AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA"))   # 29.11'de evrenden cikti; seans mantigi testleri icin sentetik
BZ = "BZ/USDT"                                                                       # 29.11'de evrenden cikti; seans mantigi testleri icin sentetik
EVREN_ESKI_14 = HISSELER + EVREN[:5] + ("XAU/USDT", BZ)
GIRIS_TFS = ("1h", "4h", "1d")
KALDIRILAN_KURULUM = frozenset({"S1-HACIM", "R1-ALT", "R1-ERKEN", "R1-HA", "TF1-FITIL", "TF1-HACIM", "H2-YARI", "B1-MUM", "F1-IKINCI",
                                "PA2-UCVURUS", "PA2-SEVIYE", "PA2-TUKENIS", "MF1-MARUBOZU", "MF1-TERSCEKIC", "MF1-UCASKER", "MF1-YILDIZ",
                                "IN1-HIZLIMA", "IN1-FIYATMA", "MF1-HARAMI", "MF1-DELICI", "MF1-CIMBIZ",
                                "T1-GERI3", "IN1-RSI2", "MF1-DISBAR", "IN1-TK"})   # 30.11: Fable notu 60 alti 5 kurulum kaldirildi (42); sahip karari 4 kurulum daha (38)
BIRLESEN_ESKI = frozenset({"B1-BOLGE", "S1-OLCULU", "GF1-KUPA", "GF1-UCLU", "GF1-FLAMA", "GF1-TREND", "IN1-RSIDONUS"})   # 30.11: kalan kimlige katildi
KOL_SAYISI, KURULUM_SAYISI, GRUP_SAYISI = 111, 38, 18      # 18 grup: CANDLE_STAR3 ve EXHAUSTION uyesiz kaldi


def config_kollari(arm_ids):
    """Modullerden turetilen kol kimliklerinden config'te OLMASI gerekenler (15m giris kolu ve kaldirilan 16 kurulum zaten kayitta yok)."""
    return [a for a in arm_ids if a.partition("@")[2] != "15m" and a.partition("@")[0] not in KALDIRILAN_KURULUM]


_GENIS = {}


def genis_config_dir():
    """SENTETIK genis evren: gercek config kopyasi + 7 hisse + BZ (eski 14 cift duzeni: kume, cost_overrides, kume_risk). Hisse/emtia SEANS
    mantigi (seans disi kapisi, kayma tablosu, stop tabani, MMR sinifi) testleri gercek evrene bagli olmasin diye. Gercek config'e DOKUNMAZ."""
    if "dir" in _GENIS:
        return _GENIS["dir"]
    import json
    import shutil
    import tempfile
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "config"
    d = Path(tempfile.mkdtemp(prefix="genis_evren_")) / "config"
    shutil.copytree(root, d)
    for ad in ("engine.paper.json", "engine.live.json"):
        f = d / ad
        raw = json.loads(f.read_text(encoding="utf-8"))
        tpl = raw["cost_overrides"]["XAU/USDT"]
        raw["pairs"] = list(HISSELER) + list(raw["pairs"]) + [BZ]
        raw["optional_pairs"] = list(HISSELER) + list(raw["optional_pairs"]) + [BZ]
        raw["max_positions"] = len(raw["pairs"])          # kural: hesap tavani = cift sayisi (genis evrende 14)
        raw["clusters"]["hisse"] = {"pairs": list(HISSELER)}
        raw["clusters"]["enerji_sanayi"] = {"pairs": [BZ]}
        raw["kume_risk"]["kumeler"]["hisse"] = {"ciftler": list(HISSELER), "ayni_yon": 0.03}
        raw["kume_risk"]["kumeler"]["emtia"]["ciftler"] = ["XAU/USDT", BZ]
        for p in list(HISSELER) + [BZ]:
            raw["cost_overrides"][p] = json.loads(json.dumps(tpl))
        f.write_text(json.dumps(raw), encoding="utf-8")
    _GENIS["dir"] = d
    return d
