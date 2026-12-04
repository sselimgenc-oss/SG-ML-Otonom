"""Triple-barrier etiket: aday sinyal için backtest ile AYNI simülasyon (+2R / -1R / 48 bar)."""
import numpy as np
import pandas as pd

from .backtest import Market, simulate, to_ns


def label(cfg: dict, mk: Market, cands: pd.DataFrame) -> pd.DataFrame:
    """Her aday için y, net r, giriş/çıkış zamanı (ns). Simüle edilemeyenler (veri sonu) elenir. İndeks = aday indeksi."""
    ct = to_ns(cands["ctime"])
    rows = {}
    for i, (tf, side, a, st, sm, fl) in enumerate(zip(cands["tf"], cands["side"], cands["atr"], cands["stop"], cands["stop_mult"], cands["floor"])):
        t = simulate(cfg, mk, int(ct[i]), tf, int(side), a, st, sm, fl)
        if t is None:
            continue
        y = int(t["kind"] == "target" or (t["kind"] == "time" and t["r"] > 0))
        rows[cands.index[i]] = (y, t["r"], t["entry_t"], t["exit_t"])
    return pd.DataFrame.from_dict(rows, orient="index", columns=["y", "r", "entry_t", "exit_t"])
