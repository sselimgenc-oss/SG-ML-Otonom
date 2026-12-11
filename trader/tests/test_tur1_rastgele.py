"""Unit tests for trader_core.tur1_rastgele."""
from __future__ import annotations

import unittest
import numpy as np

from trader_core import tur1_rastgele as TR


def _sample_mum(n: int = 40) -> dict:
    t0 = 1_700_000_000_000
    ms = np.arange(n, dtype=np.int64) * 3_600_000 + t0
    close = 100.0 + np.linspace(0.0, 4.0, n)
    return {
        "ms": ms,
        "open": close - 0.2,
        "high": close + 0.5,
        "low": close - 0.5,
        "close": close,
    }


class TestTur1Rastgele(unittest.TestCase):
    def test_cerceve_and_atr_onceki(self) -> None:
        mum = _sample_mum(30)
        df = TR.cerceve(mum)
        self.assertEqual(len(df), 30)
        self.assertTrue(df["date"].dt.tz is not None)
        giris = [int(mum["ms"][0]), int(mum["ms"][20]), int(mum["ms"][20]) + 123]
        atrs = TR.atr_onceki(mum, giris, periyot=14)
        self.assertTrue(np.isnan(atrs[0]))
        self.assertTrue(np.isfinite(atrs[1]) and atrs[1] > 0)
        self.assertTrue(np.isnan(atrs[2]))

    def test_k2_toplam(self) -> None:
        mum = _sample_mum(50)
        sat = [(int(mum["ms"][20]), 1, 1.5, 4), (int(mum["ms"][25]), -1, 1.5, 4)]
        gruplar = {("BTCUSDT", "1h", "once"): (mum, sat)}
        res = TR.k2_toplam(gruplar, gercek=0.1, b=20, seed=42, alt_sinir_ms=int(mum["ms"][0]))
        self.assertIn("p", res)
        self.assertIn("asama", res)
        self.assertGreater(len(res["sim"]), 0)


if __name__ == "__main__":
    unittest.main()
