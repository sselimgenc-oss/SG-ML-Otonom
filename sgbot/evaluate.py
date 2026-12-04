"""Metrikler, rastgele baseline'lar (C/D), bootstrap, gate raporu."""
import numpy as np
import pandas as pd

from .backtest import Market, run, to_ns

GATE_LINE = "GATE: FAIL — kenar kanıtlanmadı; paper sonuçları kanıt değildir"


def gate_passed(cfg: dict) -> bool:
    """Enstrümana özel gate dosyası (BTC: GATE_PASSED, diğerleri: GATE_PASSED_<INST>) yoksa gate geçmedi sayılır."""
    from pathlib import Path
    inst = cfg.get("inst", "BTC")
    g = cfg.get("live", {}).get("gate_file", "GATE_PASSED")
    return Path(g if inst == "BTC" else f"{g}_{inst}").exists()


def gate_banner(cfg: dict) -> str:
    return "" if gate_passed(cfg) else GATE_LINE


def metrics(r: pd.Series, seed: int = 0, boot: int = 2000, k: int = 1) -> dict:
    """GA düzeyi = 1-0.05/k (iki yönlü; k=1 -> %95, eski davranış)."""
    r = np.asarray(r, float)
    if len(r) == 0:
        return dict(exp=np.nan, n=0, pf=np.nan, dd=np.nan, ci_lo=np.nan, ci_hi=np.nan)
    cum = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.r_[0, cum]) - np.r_[0, cum]).max())
    gl = -r[r < 0].sum()
    pf = r[r > 0].sum() / gl if gl > 0 else np.inf
    rng = np.random.default_rng(seed)
    bm = r[rng.integers(0, len(r), (boot, len(r)))].mean(axis=1)
    return dict(exp=float(r.mean()), n=len(r), pf=float(pf), dd=dd, ci_lo=float(np.percentile(bm, 100 * 0.025 / k)),
                ci_hi=float(np.percentile(bm, 100 - 100 * 0.025 / k)))


def by_year(tr: pd.DataFrame) -> pd.DataFrame:
    g = tr.groupby(tr["time"].dt.year)["r"]
    return pd.DataFrame({"n": g.size(), "exp": g.mean(), "sum": g.sum()})


def random_entries(cfg: dict, mk: Market, frames: dict, lo: str, hi: str, n: int, seeds: int,
                   stop_atr_pool: np.ndarray | None = None) -> np.ndarray:
    """C: HTF trend yönünde rastgele 15m girişler (1.5 ATR stop, 2R, 48 bar); seed başına ortalama net R."""
    f = frames["15m"]
    v2 = cfg.get("v2")  # C kolu da aynı stop kuralı: max(1.5 ATR15m, taban)
    fl = v2["stop_floor_atr1h"] * f["h1_atr"].shift(1) if v2 else 0.0
    g = pd.DataFrame({"trend": f["h4_trend"].shift(1), "atr": f["atr"].shift(1), "floor": fl}, index=f.index)  # bir önceki KAPALI bar bilgisi
    g = g[(g.index >= lo) & (g.index < hi) & (g["trend"].fillna(0) != 0) & g["atr"].notna() & g["floor"].notna()]
    pool = pd.DataFrame({"ctime": g.index, "tf": "15m", "setup": "rand", "side": g["trend"].astype(int),
                         "atr": g["atr"], "stop": np.nan, "stop_mult": cfg["eval"]["random_stop_atr"], "prio": 0,
                         "floor": g["floor"]})
    out = []
    for s in range(seeds):
        rng = np.random.default_rng(s)
        pick = pool.iloc[np.sort(rng.choice(len(pool), min(len(pool), 4 * n), replace=False))].reset_index(drop=True)
        if stop_atr_pool is not None and len(stop_atr_pool):  # v4: stop mesafesi (ATR cinsinden) A adaylarının ampirik dağılımından
            pick["stop_mult"] = rng.choice(stop_atr_pool, len(pick))
        tr = run(cfg, mk, pick)
        r = tr["r"].to_numpy() if "r" in tr else np.array([])
        # hiç işlem yoksa (örn. tüm rastgele girişler maliyet filtresine takıldı) NaN: karşılaştırma yapılamaz
        out.append(rng.choice(r, min(n, len(r)), replace=False).mean() if len(r) and n else np.nan)
    return np.array(out)


def random_filter(cfg: dict, mk: Market, cands: pd.DataFrame, keep: int, seeds: int) -> np.ndarray:
    """D: adaylardan rastgele `keep` tanesini bırak (B'nin attığı oranda at)."""
    out = []
    for s in range(seeds):
        rng = np.random.default_rng(1000 + s)
        sel = np.sort(rng.choice(len(cands), keep, replace=False))
        tr = run(cfg, mk, cands.iloc[sel].reset_index(drop=True))
        out.append(tr["r"].mean() if "r" in tr and len(tr) else np.nan)
    return np.array(out)


def pctile(x: float, dist: np.ndarray) -> float:
    d = dist[~np.isnan(dist)]
    return float((d < x).mean() * 100) if len(d) else float("nan")  # NaN -> kapı C/D FAIL (muhafazakâr)


def gate_dev(cfg: dict, m: dict, c_pct_ok: bool, d_ok: bool | None, stress_exp: float) -> dict:
    g = cfg["gate"]
    res = {"exp>=%.2f" % g["min_exp"]: m["exp"] >= g["min_exp"], "n>=%d" % g["min_trades"]: m["n"] >= g["min_trades"],
           "pf>=%.2f" % g["min_pf"]: m["pf"] >= g["min_pf"], "dd<=%.0f" % g["max_dd"]: m["dd"] <= g["max_dd"],
           "ci_lo>0": m["ci_lo"] > 0, "C_p95": c_pct_ok, "cost2x>=0": stress_exp >= 0}
    if d_ok is not None:
        res["D_p95"] = d_ok
    res["ALL"] = all(res.values())
    return res
