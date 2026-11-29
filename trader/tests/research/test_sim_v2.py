"""research/sim_v2.py: yalniz sentetik veri (ag yok, veri dosyasi yok); motor config/ dosyasindan maliyet sabitleri okunur."""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from trader_core import arm_time as AT

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research"))
import sim_v2 as M  # noqa: E402

from evren_destek import genis_config_dir  # noqa: E402
CFG = M.SimCfg(config_dir=genis_config_dir())      # 29.11: hisse seans etiketleri SENTETIK genis config (gercek evren 6 cift)
NO_BE_PT = M.V(be=False, pt=False)


def test_import_has_no_side_effects():
    import arm_harness as H
    from trader_engine.holdout import HOLDOUT
    assert H.CUT == HOLDOUT[0]
    assert H.GRID_START == pd.Timestamp("2021-01-01", tz="UTC")


def test_cost_constants_come_from_engine_config():
    assert CFG.fee == CFG.cost.taker_fee
    assert CFG.costrate == pytest.approx(CFG.risk.fee_rate + CFG.risk.slippage_rate)
    assert CFG.base_slip == pytest.approx((CFG.cost.slip_entry_bps / 1e4, CFG.cost.slip_exit_bps / 1e4, CFG.cost.slip_stop_bps / 1e4))


@pytest.mark.parametrize("pair", ["BTC/USDT", "NVDA/USDT", "XAU/USDT"])
def test_tag_codes_match_session_tag(pair):
    cls = CFG.cls_of(pair)
    # 2026-03-04 .. 2026-03-20: ABD yaz saati gecisi (8 Mart) ve hafta sonlari dahil; 15 dk adim
    idx = pd.date_range("2026-03-04", "2026-03-20", freq="15min", tz="UTC")
    codes = M.tag_codes(idx.as_unit("ns").asi8, cls)
    exp = [AT.session_tag(cls, t.to_pydatetime()) for t in idx]
    assert [M.TAGS[c] for c in codes] == exp
    want = {"BTC/USDT": {"open"}, "NVDA/USDT": {"open", "closed", "weekend"}, "XAU/USDT": {"open", "weekend"}}[pair]
    assert set(exp) == want


def test_tag_codes_classes_resolved_from_config():
    assert CFG.cls_of("BTC/USDT") == AT.CLASS_CRYPTO
    assert CFG.cls_of("NVDA/USDT") == AT.CLASS_EQUITY
    assert CFG.cls_of("XAU/USDT") == AT.CLASS_COMMODITY


def _bars(ohlc, slip=(0.0, 0.0, 0.0)):
    """ohlc: [(o,h,l,c)] 1h barlar; kayma sifir (varsayilan) => fiyatlar tam."""
    n = len(ohlc)
    a = np.array(ohlc, float)
    t = pd.date_range("2026-01-01", periods=n, freq="1h", tz="UTC").as_unit("ns").asi8
    return SimpleNamespace(o=a[:, 0], h=a[:, 1], l=a[:, 2], c=a[:, 3], atr=np.full(n, 1.0), t_ns=t, gap=np.zeros(n, bool),
                           regime=np.array(["x"] * n, dtype=object), step_ns=3_600_000_000_000,
                           se=np.full(n, slip[0]), sx=np.full(n, slip[1]), ss=np.full(n, slip[2]))


def _U(eref, stop):
    return abs(eref - stop) + CFG.costrate * (eref + stop)


def _net(sgn, fill, x, U):
    return (sgn * (x - fill) - CFG.fee * (fill + x)) / U


FLAT = (100.0, 100.5, 99.5, 100.0)


def test_one_r_unit_is_planned_risk_plus_cost():
    # 1R = |planlanan giris - stop| + costrate x (giris + stop); dolum planlanan girisle ayni => hedef 1R'de net R'yi bu birim belirler
    b = _bars([FLAT, FLAT, (100, 104.5, 99.5, 104), FLAT])
    r = M.sim2(b, 0, 1.0, 98.0, 104.0, "target", NO_BE_PT, 50, 2.0, 100.0, None, CFG)
    U = abs(100.0 - 98.0) + 0.001 * (100.0 + 98.0)
    assert CFG.costrate == pytest.approx(0.001)
    assert U == pytest.approx(_U(100.0, 98.0))
    assert r[1] == pytest.approx(_net(1.0, 100.0, 104.0, U))


def test_stop_hit_long():
    b = _bars([FLAT, FLAT, (100, 100.5, 97.0, 98.5), FLAT])
    ns, r, k, fee = M.sim2(b, 0, 1.0, 98.0, 110.0, "target", NO_BE_PT, 50, 2.0, 100.0, None, CFG)
    assert k == 2 and ns == int(b.t_ns[2])
    assert r == pytest.approx(_net(1.0, 100.0, 98.0, _U(100.0, 98.0)))
    assert -1.0 < r < 0 and fee > 0


def test_stop_hit_short():
    b = _bars([FLAT, FLAT, (100, 103.0, 99.5, 102.5), FLAT])
    ns, r, k, fee = M.sim2(b, 0, -1.0, 102.0, 90.0, "target", NO_BE_PT, 50, 2.0, 100.0, None, CFG)
    assert k == 2
    assert r == pytest.approx(_net(-1.0, 100.0, 102.0, _U(100.0, 102.0)))


def test_target_hit():
    b = _bars([FLAT, FLAT, (100, 106.0, 99.5, 105.0), FLAT])
    ns, r, k, fee = M.sim2(b, 0, 1.0, 98.0, 105.0, "target", NO_BE_PT, 50, 2.0, 100.0, None, CFG)
    assert k == 2
    assert r == pytest.approx(_net(1.0, 100.0, 105.0, _U(100.0, 98.0)))
    assert r > 2.0


def test_invalid_fill_is_skipped():
    # giris acilisi stopun yanlis tarafinda (long, acilis < stop) => gecersiz dolum
    b = _bars([FLAT, (97.0, 98.0, 96.0, 97.0), FLAT])
    assert M.sim2(b, 0, 1.0, 98.0, 110.0, "target", NO_BE_PT, 50, 2.0, 100.0, None, CFG) == "skip"
    # hedef NaN (target modu) => skip
    b2 = _bars([FLAT, FLAT, FLAT])
    assert M.sim2(b2, 0, 1.0, 98.0, math.nan, "target", NO_BE_PT, 50, 2.0, 100.0, None, CFG) == "skip"


def test_rule_exit_next_bar_open():
    b = _bars([FLAT, FLAT, (100, 101.0, 99.5, 100.5), (101.0, 101.5, 100.5, 101.0), FLAT])
    rule = np.array([False, False, True, False, False])     # k=2 kapanisinda kural dogru -> k=3 acilisinda piyasadan cikis
    ns, r, k, fee = M.sim2(b, 0, 1.0, 98.0, 120.0, "target", NO_BE_PT, 50, 2.0, 100.0, rule, CFG)
    assert k == 2 and ns == int(b.t_ns[3])
    assert r == pytest.approx(_net(1.0, 100.0, 101.0, _U(100.0, 98.0)))


def test_time_stop_exit_and_open_trade():
    b = _bars([FLAT] * 6)
    ns, r, k, fee = M.sim2(b, 0, 1.0, 90.0, 120.0, "target", NO_BE_PT, 3, 2.0, 100.0, None, CFG)
    assert k == 3                                            # e=1; 3 bar sonra (k-e+1 >= 3) kapanista
    assert M.sim2(_bars([FLAT] * 3), 0, 1.0, 90.0, 120.0, "target", NO_BE_PT, 50, 2.0, 100.0, None, CFG) is None   # cozulmemis
