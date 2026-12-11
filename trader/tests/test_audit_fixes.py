"""Denetim duzeltmeleri dogrulama testleri (KR-1, KR-2, YK-1, YK-2)."""
from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

TRADER_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = TRADER_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from trader_core import counterfactual as CF  # noqa: E402
from trader_core import exit_counterfactual as ECF  # noqa: E402
from trader_core import risk as R  # noqa: E402
from trader_engine import holdout as H  # noqa: E402
from trader_engine import ml1_ogren as OG  # noqa: E402
from trader_ml.ml1 import model as M  # noqa: E402


def _sentetik_ml1_veri(n: int = 240, *, seed: int = 42):
    rng = np.random.default_rng(seed)
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    simdi = t0 + timedelta(days=n + 5)
    fnames = M.feature_names()
    X = rng.normal(0.0, 1.0, size=(n, len(fnames)))
    # Ilk iki ozellik uzerinden temiz ayrilabilir sinyal
    logit = 1.8 * X[:, 0] - 1.2 * X[:, 1]
    prob = 1.0 / (1.0 + np.exp(-logit))
    y = (rng.uniform(0.0, 1.0, size=n) < prob).astype(float)
    ts_list = [t0 + timedelta(days=i) for i in range(n)]
    ex_list = [t + timedelta(hours=12) for t in ts_list]
    d = pd.DataFrame({
        "k": np.arange(n, dtype=int),
        "decision_ts": pd.DatetimeIndex(ts_list),
        "exit_ts": pd.DatetimeIndex(ex_list),
        "pair": [f"PAIR{i % 10}/USDT" for i in range(n)],
        "side": ["long" if i % 2 == 0 else "short" for i in range(n)],
        "tf": ["4h" for _ in range(n)],
        "y": y,
        "sanal": [bool(i % 3 == 0) for i in range(n)],
    })
    return d, X, simdi


class TestAuditFixes(unittest.TestCase):
    def test_kr1_holdout_lock_enabled_and_synced(self):
        self.assertFalse(H.KILIT_ACIK)
        self.assertFalse(CF.KILIT_ACIK)
        self.assertFalse(ECF.KILIT_ACIK)
        self.assertTrue(H.in_holdout(datetime(2026, 6, 1, tzinfo=timezone.utc)))
        self.assertFalse(H.in_holdout(datetime(2026, 4, 30, 23, tzinfo=timezone.utc)))
        with self.assertRaises(H.BacktestArgError):
            H.check_holdout(
                datetime(2026, 4, 15, tzinfo=timezone.utc),
                datetime(2026, 5, 15, tzinfo=timezone.utc),
            )

    def test_kr2_live_limits_and_config_within_hard_limits(self):
        for k in ("max_trade_risk", "target_trade_risk", "daily_max_loss", "max_open_risk", "max_same_dir_risk", "max_notional_ratio"):
            self.assertLessEqual(R.LIVE_LIMITS[k], R.HARD_LIMITS[k], f"LIVE_LIMITS[{k}] HARD_LIMITS'i asiyor")

        cfg = json.loads((TRADER_ROOT / "config/engine.live.json").read_text(encoding="utf-8"))
        rcfg = cfg["risk"]
        self.assertLessEqual(rcfg["target_trade_risk"], R.HARD_LIMITS["target_trade_risk"])
        self.assertLessEqual(rcfg["max_open_risk"], R.HARD_LIMITS["max_open_risk"])
        self.assertLessEqual(rcfg["max_same_dir_risk"], R.HARD_LIMITS["max_same_dir_risk"])
        self.assertLessEqual(rcfg["daily_max_loss"], R.HARD_LIMITS["daily_max_loss"])

    def test_yk1_weighted_metrics_present_in_sina(self):
        d, X, simdi = _sentetik_ml1_veri(n=400, seed=7)
        res = OG._sina(
            d, X, simdi,
            yari_omur_gun=90.0, pencere_gun=365.0, maks_satir=500, ridge=25.0, sanal_agirlik=0.5,
        )
        self.assertTrue(res["gecti"], f"Gercek sentetik veride gecmeliydi: {res}")
        self.assertIn("ll_model_w", res)
        self.assertIn("ll_taban_w", res)
        self.assertIsNotNone(res["ll_model_w"])
        self.assertIsNotNone(res["ll_taban_w"])
        self.assertLess(res["ll_model_w"], res["ll_taban_w"])
        evaluated_slices = [dl for dl in res["dilimler"] if dl["ll_model"] is not None]
        self.assertGreater(len(evaluated_slices), 0)
        for dl in evaluated_slices:
            self.assertIn("ll_model_w", dl)
            self.assertIn("ll_taban_w", dl)
            self.assertIsNotNone(dl["ll_model_w"])
            self.assertIsNotNone(dl["ll_taban_w"])

    def test_yk2_label_shuffling_fails_gate(self):
        d, X, simdi = _sentetik_ml1_veri(n=400, seed=11)
        rng = np.random.default_rng(123)
        d_shuf = d.copy()
        d_shuf["y"] = rng.permutation(d["y"].to_numpy())
        res = OG._sina(
            d_shuf, X, simdi,
            yari_omur_gun=90.0, pencere_gun=365.0, maks_satir=500, ridge=25.0, sanal_agirlik=0.5,
        )
        self.assertFalse(res["gecti"], f"Karistirilmis etiketlerde kapi gecmemeliydi: {res}")
        if res.get("auc") is not None:
            self.assertLess(res["auc"], 0.60)


if __name__ == "__main__":
    unittest.main()
