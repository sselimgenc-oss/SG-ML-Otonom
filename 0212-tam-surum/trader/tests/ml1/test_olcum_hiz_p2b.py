"""P2b/P2c kabul: 19 olcumun hepsi `ozet.json`'da; 1.000 etiketli satirla olcum adimi butce icinde (tests/hiz_olcek.py olcegi)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
pytest.importorskip("pyarrow")

import test_ml1_ogren as TO  # noqa: E402
from hiz_olcek import olcek  # noqa: E402

from trader_engine import ml1_ogren as OG  # noqa: E402
from trader_engine import olcumler as OL  # noqa: E402
from trader_ml.ml1 import groups as G  # noqa: E402

NOW = TO.NOW


def _ogr(tmp_path, n=1000):
    og = TO._ogrenici(tmp_path, TO.SahteDefter(), min_islem=200)
    rng = np.random.default_rng(3)
    arms = [f"{s}@{tf}" for s in ("T1", "R1", "IN1-RSI", "MF1-YUTAN", "GF1-KANAL") for tf in ("1h", "4h", "1d")]
    for i in range(n):
        a = arms[i % len(arms)]
        ts = pd.Timestamp(NOW) - pd.Timedelta(hours=3 * (n - i))
        y = float(rng.random() < 0.5)
        og._sn.append(og._demet(f"k{i}", ts.as_unit("ns").value, y, f"P{i % 14}/USDT", "long" if i % 2 else "short", a.split("@")[1], rng.normal(size=63).astype(np.float32),
                                bool(i % 3 == 0), (ts + pd.Timedelta(hours=2)).as_unit("ns").value, float(rng.normal()), a,
                                {"kume": "kripto", "ust_uyum": bool(i % 2), "yon_uyum_1g": bool(i % 2)}))
        if i % 3:
            og.gercek[i] = {"trade_id": i, "arm_id": a, "decision_ts": ts.isoformat(), "exit_ts": (ts + pd.Timedelta(hours=2)).isoformat(), "y": int(y),
                            "r_net": float(rng.normal()), "skor": float(0.5 + rng.random() / 2) if i % 2 else None, "tf": a.split("@")[1], "setup": a.split("@")[0]}
    og.n_kapali = n
    return og


def test_19_olcum_ozet_json_icinde_ve_adim_butcesi(tmp_path):
    og = _ogr(tmp_path)
    y = OL.OlcumYonetici(tmp_path / "olcum", now_fn=lambda: NOW, ml1_cfg={"ogrenme": {}, "risk_bantlari": {"bantlar": [[0.5, 0.005], [0.6, 0.01], [0.7, 0.015]]}}, ogren=og)
    assert y.baslat(NOW)
    t = time.perf_counter()
    y.adim(NOW)                                                                        # ilk adim: saatlik agir olcumler dahil
    agir = time.perf_counter() - t
    oz = json.loads((tmp_path / "olcum" / "ozet.json").read_text())["olcumler"]
    assert len(OL.KAYIT) == 19 and set(oz) == set(OL.KAYIT)
    assert oz["capraz_tf_tekrar"]["n_satir"] == 1000 and oz["baglam_kaydi"]["gercek"]["n"] > 0 and oz["kol_karnesi"]["durum"] in ("ok", "veri_yok")
    sk = olcek()
    sureler = []
    for k in range(1, 6):                                                              # ayni saat icinde: agir olcumler onbellekten
        t = time.perf_counter()
        y.adim(NOW + pd.Timedelta(minutes=k))
        sureler.append(time.perf_counter() - t)
    assert agir < 2.0 * sk and float(np.mean(sureler)) < 0.2 * sk, (agir, sureler)
