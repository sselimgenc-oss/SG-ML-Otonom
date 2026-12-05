"""Birim testleri. Çalıştırma: python3 -m unittest -v test_motor

- Sinyallerin geleceğe bakmadığını önek (prefix) testiyle sınar: veri kesildiğinde
  geçmiş barların sinyalleri değişmemeli.
- Emirlerin sinyal barından SONRAKİ açılışta işlendiğini sınar.
- Stop ve maliyet muhasebesini sınar.
"""
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from motor import simulate
from strateji import Sinyal, build_all

DATA = Path(__file__).resolve().parent / "data"


def _series(vals, idx):
    return pd.Series(vals, index=idx)


class LookaheadTest(unittest.TestCase):
    def test_signals_do_not_depend_on_future_bars(self):
        p = DATA / "BTC_1d.csv"
        if not p.exists():
            self.skipTest("veri yok: önce indir.py")
        full = pd.read_csv(p, parse_dates=["date"]).set_index("date").sort_index()
        full = full[["open", "high", "low", "close"]].astype(float).iloc[:1600]
        k = 1200
        s_full = build_all(full)
        s_pre = build_all(full.iloc[:k])
        margin = 5  # pivot (merkez pencere) ve kayan pencerelerin son barları için tampon
        for name in s_full:
            for attr in ("ev_up", "ev_dn", "allow_long", "allow_short", "trail_up_exit", "trail_dn_exit"):
                a = getattr(s_full[name], attr).to_numpy()[: k - margin]
                b = getattr(s_pre[name], attr).to_numpy()[: k - margin]
                self.assertTrue(np.array_equal(a, b), f"{name}.{attr} gelecek veriye bağlı")


class ExecutionTest(unittest.TestCase):
    N = 30

    def _flat_series(self):
        idx = pd.RangeIndex(self.N)
        o = 100.0 + np.arange(self.N, dtype=float)
        h = o + 0.5
        l = o - 0.5
        c = o + 0.2
        return idx, o, h, l, c

    def test_entry_and_exit_at_next_open_with_cost(self):
        idx, o, h, l, c = self._flat_series()
        ev_up = np.zeros(self.N, bool); ev_up[5] = True
        ev_dn = np.zeros(self.N, bool); ev_dn[10] = True
        sig = Sinyal(ev_up=_series(ev_up, idx), ev_dn=_series(ev_dn, idx),
                     atr=_series(np.full(self.N, 1e6), idx), mode="flat")
        sig.allow_long = _series(np.ones(self.N, bool), idx)
        sig.allow_short = _series(np.ones(self.N, bool), idx)
        sig.trail_up_exit = _series(np.zeros(self.N, bool), idx)
        sig.trail_dn_exit = _series(np.zeros(self.N, bool), idx)
        cost = 0.001
        r = simulate(o, h, l, c, sig, cost, 0, self.N)
        self.assertEqual(r.n, 1)
        expected = (o[11] * (1 - cost)) / (o[6] * (1 + cost)) - 1  # sinyal 5 -> giriş 6; sinyal 10 -> çıkış 11
        self.assertAlmostEqual(r.trades[0], expected, places=12)

    def test_stop_fills_at_stop_level_when_hit_in_bar(self):
        idx, o, h, l, c = self._flat_series()
        ev_up = np.zeros(self.N, bool); ev_up[5] = True
        atr = np.full(self.N, 1.0)  # stop = giriş - 2
        l2 = l.copy(); l2[8] = o[6] - 3  # 8. barda stop (o6-2) delinir
        sig = Sinyal(ev_up=_series(ev_up, idx), ev_dn=_series(np.zeros(self.N, bool), idx),
                     atr=_series(atr, idx), mode="flat")
        sig.allow_long = _series(np.ones(self.N, bool), idx)
        sig.allow_short = _series(np.ones(self.N, bool), idx)
        sig.trail_up_exit = _series(np.zeros(self.N, bool), idx)
        sig.trail_dn_exit = _series(np.zeros(self.N, bool), idx)
        cost = 0.0
        r = simulate(o, h, l2, c, sig, cost, 0, self.N)
        self.assertEqual(r.n, 1)
        self.assertAlmostEqual(r.trades[0], (o[6] - 2) / o[6] - 1, places=12)

    def test_no_signals_no_trades(self):
        idx, o, h, l, c = self._flat_series()
        z = _series(np.zeros(self.N, bool), idx)
        sig = Sinyal(ev_up=z, ev_dn=z, atr=_series(np.ones(self.N), idx), mode="flip")
        sig.allow_long = _series(np.ones(self.N, bool), idx)
        sig.allow_short = _series(np.ones(self.N, bool), idx)
        sig.trail_up_exit = z; sig.trail_dn_exit = z
        r = simulate(o, h, l, c, sig, 0.001, 0, self.N)
        self.assertEqual(r.n, 0)
        self.assertEqual(r.ret, 0.0)


if __name__ == "__main__":
    unittest.main()
