"""26.11 sahip karari testleri icin ortak sabitler: evren 107 cift (01.12), giris zaman dilimleri 1h/4h/1d, 16 kurulum kaldirildi.
Kaldirilan kurulumlar koddan da silindi (Paket 3: discover() 55 kurulum; 30.11: 8 birlestirme -> 47; 5 kaldirma -> 42; 4 kaldirma -> 38); sabit 'kayitta da yok' negatif testleri icindir."""
from __future__ import annotations

KRIPTO = tuple(f"{b}/USDT" for b in ("BTC", "ETH", "BNB", "SOL", "XRP", "DOGE", "ADA", "TRX", "LINK", "AVAX", "HYPE", "BCH", "XLM", "SUI", "HBAR", "LTC", "1000SHIB", "DOT", "XMR",
                                       "ZEC", "NEAR", "UNI", "INJ", "TAO", "QNT", "AAVE", "1000PEPE", "ENA", "ONDO", "ASTER", "PUMP", "SKY", "ICP", "MORPHO", "WLD", "ETC", "JUP", "ARB", "POL", "KAS", "RENDER", "ALGO", "ATOM", "CC", "M", "JST", "VVV", "PIEVERSE", "NIGHT", "LIT"))
HISSE_50 = tuple(f"{b}/USDT" for b in ("NVDA", "MSFT", "AAPL", "GOOGL", "AMZN", "META", "AVGO", "TSLA", "BRKB", "JPM", "LLY", "WMT", "V", "ORCL", "XOM", "NFLX", "PLTR", "COST", "AMD", "HD",
                                          "SPCX", "ANT", "MU", "JNJ", "ABBV", "KO", "CSCO", "MRK", "BAC", "PANW", "UNH", "INTC", "AMAT", "CAT", "TXN", "AMGN", "LRCX", "CRWD", "GS", "IBM", "ANET", "BABA", "DIS", "DELL", "GEV", "MCD", "C", "KLAC", "ARM", "QCOM"))
EMTIA = tuple(f"{b}/USDT" for b in ("XAU", "XAG", "BZ", "COPPER", "XPT", "XPD", "NATGAS"))
EVREN = KRIPTO + HISSE_50 + EMTIA      # 01.12 sahip karari: evren 107 cift (50 kripto + 50 hisse + 7 emtia; 43 cift uzerine 64 yeni, hepsi istege bagli)
HISSELER = tuple(f"{b}/USDT" for b in ("AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA"))   # 29.11'de evrenden cikti; seans mantigi testleri icin sentetik
BZ = "BZ/USDT"                                                                       # 29.11'de evrenden cikti; seans mantigi testleri icin sentetik
EVREN_ESKI_14 = HISSELER + EVREN[:5] + ("XAU/USDT", BZ)
GIRIS_TFS = ("4h", "1d")                                   # 01.12 gece sahip karari: config'te 1s kollari yok (kodda 1s hala desteklenir: bars.GIRIS_TFS)
KOD_GIRIS_TFS = ("1h", "4h", "1d")
KALDIRILAN_KURULUM = frozenset({"S1-HACIM", "R1-ALT", "R1-ERKEN", "R1-HA", "TF1-FITIL", "TF1-HACIM", "H2-YARI", "B1-MUM", "F1-IKINCI",
                                "PA2-UCVURUS", "PA2-SEVIYE", "PA2-TUKENIS", "MF1-MARUBOZU", "MF1-TERSCEKIC", "MF1-UCASKER", "MF1-YILDIZ",
                                "IN1-HIZLIMA", "IN1-FIYATMA", "MF1-HARAMI", "MF1-DELICI", "MF1-CIMBIZ",
                                "T1-GERI3", "IN1-RSI2", "MF1-DISBAR", "IN1-TK"})   # 30.11: Fable notu 60 alti 5 kurulum kaldirildi (42); sahip karari 4 kurulum daha (38)
BIRLESEN_ESKI = frozenset({"B1-BOLGE", "S1-OLCULU", "GF1-KUPA", "GF1-UCLU", "GF1-FLAMA", "GF1-TREND", "IN1-RSIDONUS"})   # 30.11: kalan kimlige katildi
KOL_SAYISI, KURULUM_SAYISI, GRUP_SAYISI = 73, 37, 18      # 01.12 gece: 1s kollari kalkti -> 73 kol (4s 37 + 1g 36), 37 etkin kurulum (IN1-VWAP yalniz 1s idi); 18 grup: CANDLE_STAR3 ve EXHAUSTION uyesiz kaldi
KAYIT_KURULUM_SAYISI = 38                                  # kod kaydi (arms.list_arms / G.GRUPLAR) hala 38: IN1-VWAP kodda kalir, config'te kolu yok
CONFIG_DISI_KURULUM = frozenset({"IN1-VWAP"})


def config_kollari(arm_ids):
    """Modullerden turetilen kol kimliklerinden config'te OLMASI gerekenler (15m giris kolu ve kaldirilan 16 kurulum zaten kayitta yok; 01.12 gece: 1s kollari config'ten kaldirildi)."""
    return [a for a in arm_ids if a.partition("@")[2] not in ("15m", "1h") and a.partition("@")[0] not in KALDIRILAN_KURULUM]   # 01.12 gece: 1s kollari config'te yok


def genis_config_dir():
    """01.12: gercek evren 107 cift (50 kripto + 50 hisse + 7 emtia) oldugundan sentetik genis kopya gerekmez; gercek config dizini."""
    from pathlib import Path
    return Path(__file__).resolve().parents[1] / "config"
