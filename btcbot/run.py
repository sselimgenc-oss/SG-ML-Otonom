"""CLI: download | backtest | wf (dev raporu). holdout/paper/live sonraki adımlarda."""
import argparse
import sys

import numpy as np
import pandas as pd

from . import evaluate as ev
from .backtest import Market, run, to_ns
from .data import dev_slice, download, load_cfg, load_funding, load_klines
from .ml import build_dataset, feature_cols, fit_final, walk_forward
from .risk import reset as risk_reset
from .strategy import build_frames


def _row(name, m, extra=""):
    return f"| {name} | {m['exp']:+.3f} | {m['n']} | {m['pf']:.2f} | {m['dd']:.1f} | [{m['ci_lo']:+.3f}, {m['ci_hi']:+.3f}] | {extra} |"


def dev_report(cfg: dict) -> str:
    df = dev_slice(cfg, load_klines(cfg))
    fund = load_funding(cfg)
    mk, frames = Market(df, fund), build_frames(cfg, df)
    ds = build_dataset(cfg, df, fund)
    S = cfg["eval"]["seeds"]
    lo, hi = pd.Timestamp(cfg["dev"]["start"]) + pd.DateOffset(months=cfg["ml"]["first_train_months"]), pd.Timestamp(cfg["dev"]["end"]) + pd.offsets.MonthBegin(1)
    first, last = lo.strftime("%Y-%m"), cfg["dev"]["end"]
    oos = (ds["ctime"] >= lo) & (ds["ctime"] < hi)
    thr = cfg["ml"]["threshold"]
    out = []
    full_a = run(cfg, mk, ds)
    out.append(f"## Arm A, tüm dev ({cfg['dev']['start']}..{cfg['dev']['end']}, ML'siz)\n\n| arm | exp R | n | PF | maxDD R | %95 GA |  |\n|--|--|--|--|--|--|--|\n" + _row("A tüm dev", ev.metrics(full_a["r"])))
    A = run(cfg, mk, ds[oos])
    res = {}
    for kind in ("hgb", "logreg"):
        p = walk_forward(cfg, ds, kind, first, last)
        mB = run(cfg, mk, ds[oos & (p >= thr)])
        res[kind] = (p, mB)
    out.append("\n## Model seçimi (dev WF, B kolu net beklenti, eşik %.2f)\n\n" % thr + "\n".join(
        f"- {k}: exp {ev.metrics(v[1]['r'])['exp']:+.3f}R, n={len(v[1])}" for k, v in res.items()))
    best = max(res, key=lambda k: np.nan_to_num(ev.metrics(res[k][1]["r"])["exp"], nan=-9))
    p, B = res[best]
    candB = ds[oos & (p >= thr)]
    st = {"A": (A, ds[oos]), "B": (B, candB)}
    stress = {k: ev.metrics(run(cfg, mk, c, cost_mult=2)["r"])["exp"] for k, (t, c) in st.items()}
    rows, gates, pcts = [], {}, {}
    cdist = {}
    for k, (t, c) in st.items():
        m = ev.metrics(t["r"])
        cdist[k] = ev.random_entries(cfg, mk, frames, lo, hi, len(t), S)
        pcts[k] = ev.pctile(m["exp"], cdist[k])
        extra = f"C pct {pcts[k]:.0f} | cost2x {stress[k]:+.3f}"
        if k == "B":
            keep = len(candB)
            dd = ev.random_filter(cfg, mk, ds[oos], keep, S)
            pcts["D"] = ev.pctile(m["exp"], dd)
            extra += f" | D pct {pcts['D']:.0f}"
        zc = ev.metrics(run(cfg, mk, c, cost_mult=0)["r"])["exp"]
        extra += f" | zero-cost {zc:+.3f}"
        rows.append(_row(k, m, extra))
        gates[k] = ev.gate_dev(cfg, m, m["exp"] > np.percentile(cdist[k], 95),
                               (m["exp"] > np.percentile(dd, 95)) if k == "B" else None, stress[k])
    out.append(f"\n## Dev walk-forward OOS ({first}..{last}), model={best}\n\n| arm | exp R | n | PF | maxDD R | %95 GA | notlar |\n|--|--|--|--|--|--|--|\n" + "\n".join(rows))
    out.append("\n## Gate (dev, madde 1-3)\n\n" + "\n".join(f"- {k}: " + ", ".join(f"{a}={'OK' if b else 'FAIL'}" for a, b in g.items()) for k, g in gates.items()))
    tfr = []
    for k, (t, c) in st.items():
        for tf in ("15m", "1h"):
            m = ev.metrics(t.loc[t["tf"] == tf, "r"], boot=200)
            tfr.append(f"| {k} | {tf} | {m['exp']:+.3f} | {m['n']} | {m['pf']:.2f} |")
    out.append("\n## TF bazlı (OOS, net R)\n\n| arm | tf | exp R | n | PF |\n|--|--|--|--|--|\n" + "\n".join(tfr))
    sens = []
    for t_ in (0.35, 0.45):
        m = ev.metrics(run(cfg, mk, ds[oos & (p >= t_)])["r"])
        sens.append(f"- eşik {t_}: exp {m['exp']:+.3f}R, n={m['n']}, PF {m['pf']:.2f}")
    out.append("\n## Eşik duyarlılığı (yalnız dev)\n\n" + "\n".join(sens))
    out.append("\n## Yıl bazlı (net R)\n\nA:\n```\n" + ev.by_year(A).round(3).to_string() + "\n```\nB:\n```\n" + ev.by_year(B).round(3).to_string() + "\n```")
    return "\n".join(out)


def holdout(cfg: dict, lock: str = "holdout.lock") -> str:
    """TEK ATIŞ: kilidi ÖNCE yazar; ikinci çalıştırma reddedilir. Son model dev verisiyle eğitilir."""
    from pathlib import Path
    if Path(lock).exists():
        raise SystemExit("holdout zaten çalıştırıldı (holdout.lock): reddedildi")
    Path(lock).write_text(pd.Timestamp.now().isoformat())
    df, fund = load_klines(cfg), load_funding(cfg)
    ds = build_dataset(cfg, df, fund)
    h0 = pd.Timestamp(cfg["holdout"]["start"])
    ho = ds[(ds["ctime"] >= h0) & (ds["ctime"] < pd.Timestamp(cfg["holdout"]["end"]) + pd.offsets.MonthBegin(1))]
    mdl = fit_final(cfg, ds, h0.value)
    p = mdl.predict_proba(ho[feature_cols(ds)])[:, 1]
    mk = Market(df, fund)
    A, B = run(cfg, mk, ho), run(cfg, mk, ho[p >= cfg["ml"]["threshold"]])
    return "\n".join(f"{k}: {ev.metrics(t['r'])}" for k, t in (("A", A), ("B", B)))


def paper(cfg: dict, replay_from: str | None, replay_to: str | None) -> None:
    import time
    from . import feed, risk, state
    from .broker import NS15
    from .engine import Engine, replay
    eng = Engine(cfg, load_funding(cfg))
    if replay_from:
        t = replay(eng, load_klines(cfg), replay_from, replay_to)
        print(f"replay: {len(t)} işlem, net R {t['r'].sum() if len(t) else 0:.2f}")
        return
    while True:
        ok = True
        try:
            df = feed.update_cache(cfg)
            last = eng.s["last_bar"]
            for i in range(len(df)):
                if last is None or df.index[i].value + NS15 > last:
                    if last is None and i < len(df) - 1:
                        continue  # ilk açılışta yalnız en son kapalı barı işle
                    eng.step(df.iloc[:i + 1], time.time_ns())
        except Exception as e:  # noqa: BLE001
            ok = False
            print("döngü hatası:", e, file=sys.stderr)
        risk.on_cycle(cfg, eng.s, ok)
        eng.health(time.time_ns())
        state.save(eng.sp, eng.s)
        if eng.s["halted"] == "errors":
            raise SystemExit("ardışık hata: durdu (run.py reset ile kaldırın)")
        time.sleep(NS15 / 1e9 - (time.time() % (NS15 / 1e9)) + 5)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="btcbot")
    ap.add_argument("cmd", choices=["download", "backtest", "wf", "holdout", "paper", "live", "reset"])
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--replay", dest="replay_from", help="paper: indirilen veriden bu tarihten itibaren oynat")
    ap.add_argument("--to", dest="replay_to")
    a = ap.parse_args(argv)
    cfg = load_cfg(a.config)
    if a.cmd == "download":
        print(download(cfg))
    elif a.cmd == "backtest":
        df = dev_slice(cfg, load_klines(cfg))
        mk, fr = Market(df, load_funding(cfg)), build_frames(cfg, df)
        from .strategy import candidates
        t = run(cfg, mk, candidates(cfg, fr))
        print(ev.metrics(t["r"]))
        print(ev.by_year(t).round(3))
    elif a.cmd == "wf":
        print(dev_report(cfg))
    elif a.cmd == "holdout":
        print(holdout(cfg))
    elif a.cmd == "paper":
        paper(cfg, a.replay_from, a.replay_to)
    elif a.cmd == "live":
        from .broker import LiveBroker, check_live
        check_live(cfg)
        LiveBroker()
    else:
        from . import state
        sp, _ = state.paths(cfg)
        s = state.load(sp)
        risk_reset(s)
        state.save(sp, s)
        print("durma kaldırıldı:", s)


if __name__ == "__main__":
    sys.exit(main())
