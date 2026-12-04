"""Paper motoru: kapalı bar -> broker.on_bar -> (izin varsa) sinyal + ML filtresi -> emir. Replay ve canlı AYNI kod."""
from pathlib import Path

import numpy as np
import pandas as pd

from . import features, ml, risk, state
from .backtest import NS15, fund_dict, to_ns
from .broker import PaperBroker
from .strategy import build_frames, candidates


class Engine:
    def __init__(self, cfg: dict, fund: pd.DataFrame, predict="model", kill_path: str = "KILL", persist: bool = True):
        """predict: 'model' (aylık ML), None (filtresiz = A kolu) ya da callable(X)->olasılık dizisi."""
        self.cfg, self.fund, self.predict, self.kill, self.persist = cfg, fund, predict, kill_path, persist
        self.sp, self.tp = state.paths(cfg)
        self.s = state.load(self.sp) if persist else dict(state.FRESH)
        self.broker = PaperBroker(cfg, self.s, fund_dict(fund))
        self.trades: list[dict] = []
        self._models: dict = {}

    def _p(self, hist, X, T):
        if self.predict is None:
            return np.ones(len(X))
        if callable(self.predict):
            return np.asarray(self.predict(X))
        ms = pd.Timestamp(T).to_period("M").start_time
        if ms not in self._models:
            self._models[ms] = ml.month_model(self.cfg, hist, self.fund, ms)
        m = self._models[ms]
        return np.zeros(len(X)) if m is None else m.predict_proba(X)[:, 1]  # model yoksa giriş yok (fail-closed)

    def health(self, now_ns: int):
        """Her döngüde (veriden bağımsız) kill-switch değerlendirmesi."""
        return risk.allow_entry(self.cfg, self.s, now_ns, self.s["last_bar"], NS15, Path(self.kill).exists())

    def step(self, hist: pd.DataFrame, now_ns: int | None = None) -> list[dict]:
        cfg, s = self.cfg, self.s
        t = int(hist.index[-1].value)
        r = hist.iloc[-1]
        done = self.broker.on_bar(t, r["open"], r["high"], r["low"], r["close"])
        for tr in done:
            risk.record_pnl(cfg, s, tr["r"], pd.Timestamp(tr["exit_t"]).strftime("%Y-%m-%d"))
            if self.persist:
                state.append_trade(self.tp, tr)
        self.trades += done
        s["last_bar"] = T = t + NS15
        ok, _ = self.health(now_ns or T)
        if ok and s["position"] is None:
            fr = build_frames(cfg, hist)
            c = candidates(cfg, fr)
            sel = c[to_ns(c["ctime"]) == T]
            if len(sel):
                X = features.build(cfg, fr, c, self.fund).loc[sel.index]
                sel = sel[self._p(hist, X, hist.index[-1]) >= cfg["ml"]["threshold"]]
            if len(sel):
                cols = ["tf", "side", "atr", "stop", "stop_mult", "floor", "setup"]
                self.broker.submit(T, [{k: (v.item() if hasattr(v, "item") else v) for k, v in row.items()}
                                       for row in sel[cols].to_dict("records")])
        if self.persist:
            state.save(self.sp, s)
        return done


def replay(engine: Engine, df15: pd.DataFrame, start: str, end: str | None = None) -> pd.DataFrame:
    idx = df15.index
    i0 = int(idx.searchsorted(pd.Timestamp(start)))
    i1 = len(idx) if end is None else int(idx.searchsorted(pd.Timestamp(end)))
    for i in range(i0, i1):
        engine.step(df15.iloc[:i + 1])
    return pd.DataFrame(engine.trades)
