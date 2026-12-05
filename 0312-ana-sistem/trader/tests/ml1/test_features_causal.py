"""Ozellikler nedensel: veri/aday kesilince (decision_ts <= X) onceki satirlarin ozellikleri DEGISMEZ; konfluans yalniz <= D sayar."""
from __future__ import annotations

import numpy as np
import pandas as pd

from trader_ml.ml1 import features as F

from ml1_destek import PAIR, TF


def _cand(rows):
    df = pd.DataFrame(rows, columns=["decision_ts", "pair", "tf", "side", "group", "arm_id"])
    df["decision_ts"] = pd.to_datetime(df["decision_ts"], utc=True)
    return df


def test_konfluans_yalniz_D_ve_oncesini_sayar():
    # 1h; k=3: pencere [D-3h, D]
    c = _cand([("2024-01-01 10:00", "P", "1h", "long", "A", "a1"), ("2024-01-01 09:00", "P", "1h", "long", "B", "b1"),
               ("2024-01-01 08:00", "P", "1h", "long", "C", "c1"), ("2024-01-01 06:00", "P", "1h", "long", "D", "d1"),   # pencere disi
               ("2024-01-01 11:00", "P", "1h", "long", "E", "e1"),                                                     # gelecek (D=10:00 icin)
               ("2024-01-01 10:00", "P", "1h", "short", "A", "s1"), ("2024-01-01 10:00", "Q", "1h", "long", "A", "q1")])
    f = F.confluence(c, k=3)
    r = f.loc[0]                                             # D = 10:00 long: 09:00, 08:00 (6:00 pencere disi, 11:00 gelecek)
    assert r["conf_same_tf"] == 2 and r["conf_all_tf"] == 2 and r["conf_groups"] == 2
    assert r["conf_opp"] == 1                                # ayni anda short
    assert f.loc[3, "conf_all_tf"] == 0                      # 06:00: oncesinde kimse yok (gelecek sayilmaz)
    assert f.loc[4, "conf_all_tf"] == 3                      # 11:00: 10:00, 09:00, 08:00
    assert f.loc[6, "conf_all_tf"] == 0                      # baska cift sayilmaz


def test_konfluans_tf_arasi_zaman_damgasina_gore():
    c = _cand([("2024-01-01 12:00", "P", "4h", "long", "A", "a@4h"), ("2024-01-01 12:00", "P", "1h", "long", "B", "b@1h"),
               ("2024-01-01 06:00", "P", "1h", "long", "C", "c@1h")])
    f = F.confluence(c, k=3)                                 # 4h satiri icin pencere 12 saat: 1h adaylari da sayilir
    assert f.loc[0, "conf_same_tf"] == 0 and f.loc[0, "conf_all_tf"] == 2
    assert f.loc[1, "conf_same_tf"] == 0 and f.loc[1, "conf_all_tf"] == 1     # 1h satiri: 3 saat penceresinde yalniz 12:00 4h


def test_olay_agirligi():
    c = _cand([("2024-01-01 01:00", "P", "1h", "long", "A", "a"), ("2024-01-01 02:00", "P", "1h", "long", "B", "b"),
               ("2024-01-01 03:00", "P", "1h", "long", "C", "c"), ("2024-01-01 12:00", "P", "1h", "long", "A", "a"),
               ("2024-01-01 02:00", "P", "1h", "short", "A", "a")])
    e = F.events(c, k=3)
    assert e["event_id"].nunique() == 3
    assert list(np.round(e["event_weight"], 6)) == [round(1 / 3, 6)] * 3 + [1.0, 1.0]
    assert abs(e["event_weight"].sum() - 3) < 1e-9           # olay basina toplam agirlik 1


