import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from btcbot.bars import align_htf
from btcbot.strategy import build_frames, candidates


def test_no_lookahead(cfg, df15):
    full = candidates(cfg, build_frames(cfg, df15))
    assert len(full) > 20
    rng = np.random.default_rng(0)
    for k in rng.integers(3000, len(df15), 50):
        cut = df15.iloc[:k]
        last_close = cut.index[-1] + pd.Timedelta("15min")
        part = candidates(cfg, build_frames(cfg, cut))
        ref = full[full["ctime"] <= last_close].reset_index(drop=True)
        assert_frame_equal(part, ref, check_exact=True)


def test_htf_align(cfg, df15):
    f = build_frames(cfg, df15)
    h4 = f["4h"].copy()
    h4["ct"] = h4["ctime"]
    a = align_htf(f["15m"], h4, ["ct"], "x_").dropna()
    assert (a["x_ct"] <= f["15m"].loc[a.index, "ctime"]).all()          # kapanmamış HTF barı yok
    assert (f["15m"].loc[a.index, "ctime"] - a["x_ct"] < pd.Timedelta("4h")).all()  # en SON kapalı bar
