"""Meta-labeling modeli: eğit, walk-forward, kaydet/yükle."""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import features, labels
from .backtest import Market, to_ns
from .strategy import build_frames, candidates


def make_model(kind: str, seed: int = 0):
    if kind == "hgb":  # early_stopping kapalı: rastgele doğrulama bölmesi olmasın (deterministik)
        base = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200, min_samples_leaf=40,
                                              l2_regularization=1.0, early_stopping=False, random_state=seed)
        return CalibratedClassifierCV(base, method="sigmoid", cv=3)
    if kind == "logreg":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.5, max_iter=1000))
    raise ValueError(kind)


def build_dataset(cfg: dict, df15: pd.DataFrame, fund: pd.DataFrame) -> pd.DataFrame:
    """Tüm adaylar + özellikler + etiket (y, r, entry_t, exit_t). Etiketlenemeyenler elenir."""
    fr = build_frames(cfg, df15)
    c = candidates(cfg, fr)
    X = features.build(cfg, fr, c, fund)
    L = labels.label(cfg, Market(df15, fund), c)
    ds = c.join(X).join(L, how="inner")
    return ds


def feature_cols(ds: pd.DataFrame, cfg: dict | None = None) -> list[str]:
    meta = {"time", "ctime", "tf", "setup", "side", "atr", "stop", "stop_mult", "floor", "prio", "y", "r", "entry_t", "exit_t"}
    meta |= set(((cfg or {}).get("ml") or {}).get("exclude_features") or [])  # yoksa eski davranış
    return [c for c in ds.columns if c not in meta]


def walk_forward(cfg: dict, ds: pd.DataFrame, kind: str, first_test: str, last_test: str) -> pd.Series:
    """Genişleyen pencere, aylık yeniden eğitim, purge: train etiket bitişi <= test başlangıcı. OOS olasılıkları."""
    cols = feature_cols(ds, cfg)
    ct = to_ns(ds["ctime"])
    exit_t = ds["exit_t"].to_numpy()
    p = pd.Series(np.nan, index=ds.index)
    for m in pd.period_range(first_test, last_test, freq="M"):
        t0, t1 = m.start_time.value, (m + 1).start_time.value
        tr = (ct < t0) & (exit_t <= t0)
        te = (ct >= t0) & (ct < t1)
        if te.sum() == 0 or ds.loc[tr, "y"].nunique() < 2:
            continue
        mdl = make_model(kind, cfg["ml"]["seed"]).fit(ds.loc[tr, cols], ds.loc[tr, "y"])
        p[te] = mdl.predict_proba(ds.loc[te, cols])[:, 1]
    return p


def save(model, path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, path)


def load(path: str):
    return joblib.load(path)


def fit_final(cfg: dict, ds: pd.DataFrame, upto_ns: int):
    """Etiket bitişi <= upto_ns olan tüm örneklerle son modeli eğit (aylık yeniden eğitim ve holdout aynı kod)."""
    tr = (ds["exit_t"] <= upto_ns).to_numpy()
    if tr.sum() < 100 or ds.loc[tr, "y"].nunique() < 2:
        return None
    cols = feature_cols(ds, cfg)
    return make_model(cfg["ml"]["model"], cfg["ml"]["seed"]).fit(ds.loc[tr, cols], ds.loc[tr, "y"])


def model_path(cfg: dict, base: str | None = None) -> Path:
    """Model klasörü özellik kümesine göre anahtarlı: `exclude_features` varsa alt klasör `x-<ad>` (eski `fund`lu modeller yüklenmez)."""
    d = Path(base or cfg.get("model_dir", "models"))
    ex = sorted(((cfg.get("ml") or {}).get("exclude_features") or []))
    return d / ("x-" + "-".join(ex)) if ex else d


def month_model(cfg: dict, hist: pd.DataFrame, fund: pd.DataFrame, month_start: pd.Timestamp, model_dir: str | None = None):
    """Ay başında geçerli model: diskte varsa yükle, yoksa `month_start` öncesi veriyle eğit ve kaydet."""
    path = model_path(cfg, model_dir) / f"{cfg['ml']['model']}_{month_start:%Y-%m}.joblib"
    if path.exists():
        return load(str(path))
    h = hist[hist.index < month_start]
    m = fit_final(cfg, build_dataset(cfg, h, fund), month_start.value)
    if m is not None:
        save(m, str(path))
    return m
