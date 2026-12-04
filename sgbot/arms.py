"""PLAN §14.1 ek kollar (yalnız BTC, D1 config'i): eşli A (ML'siz) ve B (ML), ileri sabit-tohumlu rastgele C.
Her kol ayrı state'te (state_arms/BTC_<kol>), portföy tavanı dışında (kendi tek-enstrümanlı Portfolio'su), KARARA GİRMEZ.
C kolu = rastgele filtre (D tipi): aday özellik vektörünün sabit hash'inden türeyen düzgün sayı; keep_p oranında girer (tekrar oynatmada aynı)."""
import hashlib
import sys

import numpy as np

from .catchup import run_catchup
from .data import inst_cfg

C_SEED, C_KEEP_P = 20261204, 0.5  # varsayım: C giriş oranı %50 (karar dışı kol)


def random_predict(X) -> np.ndarray:
    """callable(X)->'olasılık': aday özelliklerinden deterministik U[0,1); eşik 0.40 yerine keep_p için 1-keep_p'ye göre çevrilir."""
    cols = [c for c in ("hsin", "hcos", "dow", "atr_pct", "f_tf", "f_side", "f_setup", "n24h") if c in X.columns]
    out = []
    for row in X[cols].to_numpy(float):
        h = hashlib.sha256((str(C_SEED) + "|" + ",".join(f"{v:.10g}" for v in row)).encode()).digest()
        out.append(int.from_bytes(h[:8], "big") / 2**64)
    u = np.asarray(out)
    return np.where(u < C_KEEP_P, 1.0, 0.0)  # >= threshold (0.40) olanlar girer


def arm_cfgs(base: dict) -> dict:
    out = {}
    for k in ("A", "B", "C"):
        c = inst_cfg(base, "BTC")
        c["state_dir"], c["arm"] = f"state_arms/BTC_{k}", k
        out[k] = c
    return out


def run_arms(base: dict, **kw) -> dict:
    """Kollar birbirinden bağımsız; biri hata verirse diğerleri sürer. Dönüş: {kol: sonuç | {'error': ...}}."""
    res = {}
    for k, c in arm_cfgs(base).items():
        pred = {"A": None, "B": "model", "C": random_predict}[k]
        try:
            res[k] = run_catchup([c], predict=pred, status_path=f"{c['state_dir']}/DURUM.md", **kw)
        except Exception as e:  # noqa: BLE001
            res[k] = {"error": f"{type(e).__name__}: {e}"[:200]}
            print(f"[arm {k}] hata: {res[k]['error']}", file=sys.stderr)
    return res
