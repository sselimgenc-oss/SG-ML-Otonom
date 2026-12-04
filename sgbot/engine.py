"""Paper motoru: kapalı bar -> broker.on_bar -> (izin varsa) sinyal + ML filtresi -> emir. Replay ve canlı AYNI kod."""
import copy
from pathlib import Path

import numpy as np
import pandas as pd

from . import evaluate, features, ml, risk, state
from .backtest import NS15, fund_dict, to_ns
from .data import cfg_hash
from .broker import PaperBroker
from .strategy import build_frames, candidates


# Sinyal/özellik penceresi (15m bar). En uzun hafıza: 4h EMA200 (adjust=False) -> (1-2/201)^k; k=3700 4h-bar (59 200 15m) için <1e-16.
# 64 000 > bu: pencere float hassasiyetinde tam geçmişle aynı sonucu verir (test_hardening + gerçek veriyle tam/pencere karşılaştırması).
# cfg["engine"]["window_bars"]: 0/None = tüm geçmiş. ML eğitimi (ml.month_model) HER ZAMAN tam geçmişi alır.
WINDOW_BARS = 64_000


def trailing_window(hist: pd.DataFrame, n: int | None) -> pd.DataFrame:
    """Son ~n bar; başlangıç UTC gün sınırına (1h/4h/gün hizalı) yuvarlanır, böylece resample/önceki-gün seviyeleri aynı kalır."""
    if not n or len(hist) <= n:
        return hist
    i = len(hist) - n
    first = hist.index[i]
    day = first.normalize()
    if day != first:
        i = int(hist.index.searchsorted(day + pd.Timedelta(days=1)))
    return hist.iloc[i:]


class Portfolio:
    """Enstrümanlar arası toplam açık risk (R) sınırı: açık pozisyon/bekleyen emir = 1R."""

    def __init__(self, max_open_r: float):
        self.max_open_r, self.engines = max_open_r, []

    def allow(self, eng: "Engine", r: float = 1.0) -> bool:
        return sum(e.open_r() for e in self.engines if e is not eng) + r <= self.max_open_r


class Engine:
    def __init__(self, cfg: dict, fund: pd.DataFrame, predict="model", kill_path: str = "KILL", persist: bool = True,
                 portfolio: Portfolio | None = None):
        """predict: 'model' (aylık ML), None (filtresiz = A kolu) ya da callable(X)->olasılık dizisi.
        cfg["ml_mode"]: filter (eşik engeller) | shadow (skor loglanır, asla engellemez)."""
        self.cfg, self.fund, self.predict, self.kill, self.persist = cfg, fund, predict, kill_path, persist
        self.portfolio = portfolio
        if portfolio is not None:
            portfolio.engines.append(self)
        self.meta = {"instrument": cfg.get("inst", "BTC"), "source": f"{cfg['symbol']}@{cfg.get('market', 'um')}",
                     "cfg_sha": cfg_hash(cfg), "ml_mode": cfg.get("ml_mode", "filter")}
        self.sp, self.tp = state.paths(cfg)
        self.s = state.load(self.sp) if persist else dict(state.FRESH)
        self.s["ledger_version"] = cfg.get("ledger_version")
        self.broker = PaperBroker(cfg, self.s, fund_dict(fund))
        self.trades: list[dict] = []
        self._models: dict = {}
        self.window_bars = (cfg.get("engine") or {}).get("window_bars", WINDOW_BARS)

    def open_r(self) -> float:
        return 1.0 if (self.s["position"] or self.s["pending"]) else 0.0

    def _score(self, hist, X, T):
        """(skorlar | None, model sürümü). None = skor yok (filtresiz arm)."""
        if self.predict is None:
            return None, "none"
        if callable(self.predict):
            return np.asarray(self.predict(X), float), "callable"
        ex = [c for c in (self.cfg.get("ml", {}).get("exclude_features") or []) if hasattr(X, "columns") and c in X.columns]
        if ex:  # model bu sütunlarsız eğitildi
            X = X.drop(columns=ex)
        ms = pd.Timestamp(T).to_period("M").start_time
        if self.meta["ml_mode"] == "shadow":  # kaynak enstrümanın o ana kadar geçerli SON modeli (gelecek ay modeli = sızıntı)
            files = sorted(f for f in ml.model_path(self.cfg, self.cfg["ml_model_dir"]).glob(f"{self.cfg['ml']['model']}_*.joblib")
                           if f.stem.rsplit("_", 1)[-1] <= f"{ms:%Y-%m}")
            if not files:
                return None, "none"
            return ml.load(str(files[-1])).predict_proba(X)[:, 1], files[-1].stem
        if ms not in self._models:
            self._models[ms] = ml.month_model(self.cfg, hist, self.fund, ms)
        m = self._models[ms]
        if m is None:  # model yoksa giriş yok (fail-closed)
            return np.zeros(len(X)), "none"
        return m.predict_proba(X)[:, 1], f"{self.cfg['ml']['model']}_{ms:%Y-%m}"

    def health(self, now_ns: int):
        """Her döngüde (veriden bağımsız) kill-switch değerlendirmesi."""
        return risk.allow_entry(self.cfg, self.s, now_ns, self.s["last_bar"], NS15, Path(self.kill).exists())

    def step(self, hist: pd.DataFrame, now_ns: int | None = None) -> list[dict]:
        """Atomik: hata olursa state/trades bu bar öncesine döner (last_bar ilerlemez; bar sonraki çalıştırmada yeniden denenir)."""
        snap, n_tr = copy.deepcopy(self.s), len(self.trades)
        try:
            return self._step(hist, now_ns)
        except BaseException:
            self.s.clear()
            self.s.update(snap)
            del self.trades[n_tr:]
            raise

    def _step(self, hist: pd.DataFrame, now_ns: int | None = None) -> list[dict]:
        cfg, s = self.cfg, self.s
        t = int(hist.index[-1].value)
        r = hist.iloc[-1]
        done = self.broker.on_bar(t, r["open"], r["high"], r["low"], r["close"])
        for tr in done:
            tr.update(self.meta)
            risk.record_pnl(cfg, s, tr["r"], pd.Timestamp(tr["exit_t"]).strftime("%Y-%m-%d"))
        self.trades += done
        s["last_bar"] = T = t + NS15
        s["gate"] = evaluate.gate_banner(cfg) or "gate geçti"
        ok, _ = self.health(now_ns or T)
        if ok and s["position"] is None:
            fr = build_frames(cfg, trailing_window(hist, self.window_bars))
            c = candidates(cfg, fr)
            sel = c[to_ns(c["ctime"]) == T]
            if len(sel):
                X = features.build(cfg, fr, c, self.fund).loc[sel.index]
                sc, ver = self._score(hist, X, hist.index[-1])
                keep = np.ones(len(sel), bool) if (sc is None or self.meta["ml_mode"] == "shadow") else sc >= cfg["ml"]["threshold"]
                cols = ["tf", "side", "atr", "stop", "stop_mult", "floor", "setup"]
                recs = []
                for i, row in enumerate(sel[cols].to_dict("records")):
                    if keep[i]:
                        d = {k: (v.item() if hasattr(v, "item") else v) for k, v in row.items()}
                        d.update(ml_score=None if sc is None or sc[i] != sc[i] else float(sc[i]), model_ver=ver)
                        recs.append(d)
                if recs and self.portfolio is not None and not self.portfolio.allow(self):
                    s["skipped_cap"] += 1
                    print(f"[{self.meta['instrument']}] portföy limiti: giriş atlandı (açık risk > {self.portfolio.max_open_r}R)")
                elif recs:
                    self.broker.submit(T, recs)
        if self.persist:  # yazma en sonda: hata durumunda csv/state'e yarım bar işlenmez
            for tr in done:
                state.append_trade(self.tp, tr)
            state.save(self.sp, s)
        return done


def replay(engine: Engine, df15: pd.DataFrame, start: str, end: str | None = None) -> pd.DataFrame:
    idx = df15.index
    i0 = int(idx.searchsorted(pd.Timestamp(start)))
    i1 = len(idx) if end is None else int(idx.searchsorted(pd.Timestamp(end)))
    for i in range(i0, i1):
        engine.step(df15.iloc[:i + 1])
    return pd.DataFrame(engine.trades)
