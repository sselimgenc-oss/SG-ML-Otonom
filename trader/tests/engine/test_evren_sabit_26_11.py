"""26.11 sahip karari: evren 107 cift SABIT (01.12: 50 kripto + 50 hisse + 7 emtia; hicbir sey otomatik degistiremez), giris zaman dilimleri 1h/4h/1d, 16 kurulum kaldirildi.
15m KARAR/CIKIS kadansi olarak KALIR (yalniz 15m giris kollari ve tf_15m golge blogu config'ten gitti)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from evren_destek import CONFIG_DISI_KURULUM, EVREN, GIRIS_TFS, GRUP_SAYISI, KALDIRILAN_KURULUM, KAYIT_KURULUM_SAYISI, KOL_SAYISI, KURULUM_SAYISI
from trader_engine import config as C
from trader_engine.config import SHADOW_BLOCK_KEYS, ConfigError, load_cli_config
from trader_engine.strategies import arms as ARMS

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config"


def _raw(ad: str) -> dict:
    return json.loads((CONFIG / ad).read_text(encoding="utf-8"))


@pytest.mark.parametrize("ad", ["engine.paper.json", "engine.live.json"])
def test_tam_107_cift_kume_ve_maliyet(ad):
    raw = _raw(ad)
    from evren_destek import EMTIA, HISSE_50, KRIPTO
    assert sorted(raw["pairs"]) == sorted(EVREN) and len(raw["pairs"]) == len(set(raw["pairs"])) == 107
    assert raw["retired_pairs"] == []
    assert set(raw["optional_pairs"]) == set(KRIPTO[19:]) | set(HISSE_50) | set(EMTIA) and len(raw["optional_pairs"]) == 88 and set(raw["optional_pairs"]) <= set(raw["pairs"])
    cl = {k: v["pairs"] for k, v in raw["clusters"].items()}
    assert set(cl) == {"kripto_buyuk", "kripto_diger", "hisse", "metal", "enerji_sanayi"}
    assert cl["kripto_buyuk"] == ["BTC/USDT", "ETH/USDT", "XRP/USDT", "BNB/USDT", "SOL/USDT"] and len(cl["kripto_diger"]) == 45
    assert cl["hisse"] == list(HISSE_50) and cl["metal"] == ["XAU/USDT", "XAG/USDT", "XPT/USDT", "XPD/USDT"] and cl["enerji_sanayi"] == ["BZ/USDT", "COPPER/USDT", "NATGAS/USDT"]
    assert all(v and set(v) <= set(raw["pairs"]) for v in cl.values())             # bos olmayan alt kume
    assert set(raw["cost_overrides"]) == set(HISSE_50) | set(EMTIA)                  # kripto icin override yok (yeni 31 istege bagli kripto dahil); hisse + emtia var
    assert raw["kume_risk"]["kumeler"] == {"kripto": {"ciftler": list(KRIPTO), "ayni_yon": 0.20},
                                           "hisse": {"ciftler": list(HISSE_50), "ayni_yon": 0.20},
                                           "emtia": {"ciftler": list(EMTIA), "ayni_yon": 0.10}}   # 01.12 sahip karari


@pytest.mark.parametrize("ad", ["engine.paper.json", "engine.live.json"])
def test_162_kol_15m_yok_16_kurulum_yok_55_kurulum(ad):
    arms = _raw(ad)["arms"]
    assert len(arms) == len(set(arms)) == KOL_SAYISI == 73
    setups, tfs = {a.partition("@")[0] for a in arms}, {a.partition("@")[2] for a in arms}
    assert tfs == set(GIRIS_TFS) and not any(a.endswith("@15m") for a in arms)
    assert len(setups) == KURULUM_SAYISI == 37 and not (setups & KALDIRILAN_KURULUM)
    assert not (set(ARMS.discover()) & KALDIRILAN_KURULUM)                        # Paket 3: config'te degil, kayitta da yok
    assert set(ARMS.list_arms()) - CONFIG_DISI_KURULUM == {a.split('@')[0] for a in arms} and len(ARMS.discover()) == KAYIT_KURULUM_SAYISI == 38   # kayit == config (kagit ve canli)
    assert "H2-YARI" not in _raw(ad)["exit_modes"] and set(_raw(ad)["exit_modes"]) == {"default"}


def test_yuklenen_yapilandirma_ve_parite_paper_live():
    p, l = load_cli_config(CONFIG, "learner", "paper"), load_cli_config(CONFIG, "learner", "live")
    assert len(p.pairs) == 107 and set(p.pairs) == set(EVREN) and len(p.arms) == 73 and not any(a.endswith("@15m") for a in p.arms)
    assert p.pairs == l.pairs and p.arms == l.arms and p.optional_pairs == l.optional_pairs and p.clusters == l.clusters
    assert p.cost_overrides == l.cost_overrides and p.exit_modes == l.exit_modes and p.shadow_blocks == l.shadow_blocks


def test_golge_blogu_tf_15m_kalkti_ama_anahtar_ve_defter_kisiti_kalir():
    for ad in ("engine.base.json", "engine.paper.json", "engine.live.json"):
        assert _raw(ad)["shadow_blocks"] == ["regime", "r1_disabled", "same_bar_reentry"]
    assert "tf_15m" in SHADOW_BLOCK_KEYS                                              # eski satirlar/CHECK icin anahtar yerinde
    from trader_core import ledger as L
    assert "tf_15m" in L._SHADOW_BLOCKS


def test_taban_5_kripto_ve_evren_dosyasi_hizali():
    assert _raw("engine.base.json")["pairs"] == ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "TRX/USDT"]
    u = _raw("universe.json")
    assert u["n_crypto"] == 50 and u["n_stocks"] == 50 and u["commodities"] == ["XAU/USDT", "XAG/USDT", "BZ/USDT", "COPPER/USDT", "XPT/USDT", "XPD/USDT", "NATGAS/USDT"]
    from evren_destek import HISSE_50
    assert u["stocks_ordered"] == list(HISSE_50)


def test_15m_karar_kadansi_kalir():
    from trader_core import arm_time as AT
    from trader_ml.ml1 import data as D
    assert AT.ARM_TFS == ("15m", "1h", "4h", "1d") and D.TFS == ("15m", "1h", "4h", "1d")


def test_kaplama_dosyasi_pairs_degistiremez(tmp_path):
    """Eski `var/universe/paper_pairs.json` kaplamasi (ya da bozuk hali) var olsa da paper/live evreni DEGISMEZ."""
    cfg = tmp_path / "config"
    shutil.copytree(CONFIG, cfg)
    base = load_cli_config(cfg, "learner", "paper")
    (tmp_path / "var" / "universe").mkdir(parents=True)
    ov = tmp_path / "var" / "universe" / "paper_pairs.json"
    ov.write_text(json.dumps({"schema": "universe/1", "pairs": ["BTC/USDT", "CRO/USDT"], "optional_pairs": ["CRO/USDT"]}), encoding="utf-8")
    for ic in (ov.read_text(), "{bozuk"):
        ov.write_text(ic, encoding="utf-8")
        for env in ("paper", "live"):
            c = load_cli_config(cfg, "learner", env)
            assert c.pairs == base.pairs and "CRO/USDT" not in c.pairs and len(c.pairs) == 107 and c.optional_pairs == base.optional_pairs
    assert not hasattr(C, "apply_universe_overlay")


def test_ml1_ogrenme_blogu_paper_sifirdan():
    p, l = _raw("engine.paper.json"), _raw("engine.live.json")
    assert p["ml1"] == {"aktif": True, "risk_bantlari": {"aktif": True, "bantlar": [[0.50, 0.005], [0.60, 0.010], [0.70, 0.015]], "tavan": 0.015, "min_islem": 100, "ece_maks": 0.10, "kalibrasyon_pencere": 300}, "ogrenme": {"aktif": True, "kuru": False, "min_islem": 200, "min_islem_tf": 0, "esik": 0.50, "kiyas_min_n": 30, "kiyas_isaret_min": 0.85, "kiyas_dr_maks": 0.30, "kiyas_dusuk_agirlik": 0.5, "sinama_dilim": 4, "sinama_dilim_min": 25, "sinama_oos_oran": 0.5, "sinama_egitim_min": 80, "sinama_z0": 1.645, "sinama_z_artis": 0.30, "sinama_z_tavan": 3.0, "arsiv_sakla": 50, "kayma_esik": 0.25, "kayma_pencere": 200, "kayma_min_n": 50, "sinama_gercek_se_maks": 0.10, "tohum_golge": True, "kesif_oran": 0.10, "kesif_risk": 0.005, "kesif_maks_acik": 2, "kesif_tohum": 20261128}}
    assert "ml1" not in l                                                              # ML1 yalniz paper
    assert not (ROOT / "models" / "ml1" / "ml1_package.json").exists()                 # tohum paket depoda yok
    assert "tohum_yolu" not in C._ML1_KEYS


def test_gruplar_ml1_gorunum_kopyasi_ayni():
    from trader_core import ml1_gorunum as MG
    from trader_ml.ml1 import groups as G
    assert MG.GRUP_KURULUM == G._GRUP_KURULUM and len(G.GRUP_ADLARI) == GRUP_SAYISI == 18
    assert len(G.GRUPLAR) == KAYIT_KURULUM_SAYISI == 38 and not (set(G.GRUPLAR) & KALDIRILAN_KURULUM)


def test_15m_giris_kolu_reddedilir_karar_kadansi_kalir():
    """Paket 3 (P1-02): 15m yalniz karar/cikis kadansi; 15m GIRIS kolu config'te ve lab'da reddedilir; hicbir kurulum 15m'i desteklemez."""
    from trader_engine import bars
    from trader_engine.strategies.base import StrategyError
    from trader_engine.strategies.lab import PriceActionLab
    assert bars.GIRIS_TFS == ("1h", "4h", "1d") and "15m" in bars.ARM_TFS
    with pytest.raises(ConfigError, match="15m giris kolu yok"):
        C._build_arms(["T1@15m"])
    assert C._build_arms(["T1@1h", "R1@4h"]) == ("T1@1h", "R1@4h")
    with pytest.raises(StrategyError, match="15m"):
        PriceActionLab(arms=("T1@15m",))
    for ad, mod in ARMS.discover().items():
        assert "15m" not in mod.TIMEFRAMES, ad


def test_cikis_simulatoru_ve_olu_paket_kodu_yok():
    import importlib.util
    import trader_core.ml_package as mp
    for ad in ("trader_ml.ml1.exitsim", "trader_ml.ml1.costs", "trader_core.ml_eval"):
        assert importlib.util.find_spec(ad) is None, ad
    assert not any(hasattr(mp, ad) for ad in ("PackageSet", "view_from_package", "load_package", "MlModelView"))
    assert hasattr(mp, "canon") and hasattr(mp, "sha256_text")
