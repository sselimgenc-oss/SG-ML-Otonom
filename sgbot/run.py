"""CLI: download | backtest | wf | holdout | catchup | live | reset | evaluate (PLAN §14.1, kilitli); --config zorunlu; --inst NAME|all (varsayılan BTC)."""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import evaluate as ev
from .backtest import Market, run
from .data import dev_slice, download, inst_cfg, load_cfg, load_funding, load_klines
from .ml import build_dataset, feature_cols, fit_final, walk_forward
from .catchup import CONSEC_FAIL
from .risk import reset as risk_reset
from .strategy import build_frames


def _row(name, m, extra=""):
    return f"| {name} | {m['exp']:+.3f} | {m['n']} | {m['pf']:.2f} | {m['dd']:.1f} | [{m['ci_lo']:+.3f}, {m['ci_hi']:+.3f}] | {extra} |"


def _need_wf(cfg: dict, what: str) -> None:
    if not cfg.get("wf", True):
        raise SystemExit(f"{what} reddedildi: {cfg.get('inst', '?')} için veri çok kısa (wf: false); yalnız backtest (arm A) çalıştırılabilir")


def _banner(cfg: dict) -> str:
    b = ev.gate_banner(cfg)
    return b + "\n" if b else ""


def backtest(cfg: dict) -> str:
    from .strategy import candidates
    if not cfg.get("dev"):  # PLAN §11.3: dev'i olmayan enstrümanın verisi holdout'tur; metrik basılmaz
        raise SystemExit(f"backtest reddedildi: {cfg.get('inst', 'BTC')} için dev yok (veri holdout); yalnız ileri paper")
    df = dev_slice(cfg, load_klines(cfg))
    mk, fr = Market(df, load_funding(cfg)), build_frames(cfg, df)
    t = run(cfg, mk, candidates(cfg, fr))
    return f"{_banner(cfg)}[{cfg.get('inst', 'BTC')}] {ev.metrics(t['r'])}\n{ev.by_year(t).round(3) if len(t) else 'işlem yok'}"


def dev_report(cfg: dict) -> str:
    _need_wf(cfg, "WF")
    return _banner(cfg) + _dev_report(cfg)


def _dev_report(cfg: dict) -> str:
    df = dev_slice(cfg, load_klines(cfg))
    fund = load_funding(cfg)
    mk, frames = Market(df, fund), build_frames(cfg, df)
    ds = build_dataset(cfg, df, fund)
    S = cfg["eval"]["seeds"]
    lo, hi = pd.Timestamp(cfg["dev"]["start"]) + pd.DateOffset(months=cfg["ml"]["first_train_months"]), pd.Timestamp(cfg["dev"]["end"]) + pd.offsets.MonthBegin(1)
    first, last = lo.strftime("%Y-%m"), cfg["dev"]["end"]
    oos = (ds["ctime"] >= lo) & (ds["ctime"] < hi)
    thr = cfg["ml"]["threshold"]
    out, K = [], cfg["eval"].get("trials", 1)
    full_a = run(cfg, mk, ds)
    out.append(f"## Arm A, tüm dev ({cfg['dev']['start']}..{cfg['dev']['end']}, ML'siz)\n\n| arm | exp R | n | PF | maxDD R | %{100*(1-0.05/K):.2f} GA (K={K}) |  |\n|--|--|--|--|--|--|--|\n" + _row("A tüm dev", ev.metrics(full_a["r"], k=K)))
    A = run(cfg, mk, ds[oos])
    kind = cfg["ml"]["model"]  # PLAN §11.4: model önceden sabit, OOS'ta seçim yok
    p = walk_forward(cfg, ds, kind, first, last)
    B = run(cfg, mk, ds[oos & (p >= thr)])
    candB = ds[oos & (p >= thr)]
    st = {"A": (A, ds[oos]), "B": (B, candB)}
    stress = {k: ev.metrics(run(cfg, mk, c, cost_mult=2)["r"])["exp"] for k, (t, c) in st.items()}
    pool = None
    if cfg.get("v4"):  # C kolu: stop mesafesi dağılımı = OOS adaylarının |kapanış-stop|/ATR'si
        from .features import frames_close
        dd_ = ds[oos]
        pool = ((frames_close(frames, dd_) - dd_["stop"]).abs() / dd_["atr"]).dropna().to_numpy()
    rows, gates, pcts = [], {}, {}
    cdist = {}
    for k, (t, c) in st.items():
        m = ev.metrics(t["r"], k=K)
        cdist[k] = ev.random_entries(cfg, mk, frames, lo, hi, len(t), S, pool)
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
    out.append(f"\n## Dev walk-forward OOS ({first}..{last}), model={kind}\n\n| arm | exp R | n | PF | maxDD R | %{100*(1-0.05/K):.2f} GA (K={K}) | notlar |\n|--|--|--|--|--|--|--|\n" + "\n".join(rows))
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


def holdout(cfg: dict, lock: str | None = None) -> str:
    """TEK ATIŞ: kilidi ÖNCE yazar; ikinci çalıştırma reddedilir. Son model dev verisiyle eğitilir."""
    _need_wf(cfg, "holdout")
    inst = cfg.get("inst", "BTC")
    lock = lock or ("holdout.lock" if inst == "BTC" else f"holdout_{inst}.lock")  # BTC kilidi eskisi gibi
    if Path(lock).exists():
        raise SystemExit("holdout zaten çalıştırıldı (holdout.lock): reddedildi")
    Path(lock).write_text(pd.Timestamp.now().isoformat())
    df, fund = load_klines(cfg), load_funding(cfg)
    ds = build_dataset(cfg, df, fund)
    h0 = pd.Timestamp(cfg["holdout"]["start"])
    ho = ds[(ds["ctime"] >= h0) & (ds["ctime"] < pd.Timestamp(cfg["holdout"]["end"]) + pd.offsets.MonthBegin(1))]
    mdl = fit_final(cfg, ds, h0.value)
    p = mdl.predict_proba(ho[feature_cols(ds, cfg)])[:, 1]
    mk = Market(df, fund)
    A, B = run(cfg, mk, ho), run(cfg, mk, ho[p >= cfg["ml"]["threshold"]])
    return _banner(cfg) + "\n".join(f"{k}: {ev.metrics(t['r'])}" for k, t in (("A", A), ("B", B)))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sgbot")
    ap.add_argument("cmd", choices=["download", "backtest", "wf", "holdout", "catchup", "live", "reset", "evaluate", "arms"])
    ap.add_argument("--config", required=True, help="config yolu (örn. config_v2.yaml); varsayılan yok")
    ap.add_argument("--inst", default="BTC", help="BTC|XAU|SPX|OIL|all (varsayılan BTC)")
    ap.add_argument("--no-cap", action="store_true", help="catchup: çalıştırma başına bar sınırını kapat (replay)")
    a = ap.parse_args(argv)
    base = load_cfg(a.config)
    names = list(base.get("instruments", {"BTC": 0})) if a.inst == "all" else [a.inst]
    cfgs = [inst_cfg(base, n) for n in names]
    if a.cmd == "evaluate":  # PLAN §14.1: kilitli tek komut, defter başına havuzlanmış (tüm enstrümanlar; --inst yok sayılır)
        from .eval14 import evaluate
        ec = [inst_cfg(base, n) for n in base.get("instruments", {"BTC": 0})]
        print(evaluate(ec, log=str(Path(base["state_dir"]) / "bakis_log.jsonl")))
        return 0
    if a.cmd == "arms":  # PLAN §14.1: BTC ek kolları (A/B/C), karar dışı; hata iş durumunu etkilemez (çıkış her zaman 0)
        from .arms import run_arms
        for k, r in run_arms(base).items():
            print(f"[arm {k}] {r}")
        return 0
    if a.cmd == "catchup":
        from .catchup import run_catchup
        res = run_catchup(cfgs, status_path=str(Path(cfgs[0].get("state_dir", "state")) / "DURUM.md"),
                         max_days=None if a.no_cap else -1)
        for n, r in res.items():
            print(f"[{n}] {'ok' if r['ok'] else 'HATA'}: {r['bars']} bar" + (f" ({r['error']})" if r["error"] else ""))
        froze = [f"{n}: {r['frozen']}" for n, r in res.items() if r.get("frozen")]
        if froze:  # sessiz donma alarmı: iş kırmızı
            raise SystemExit("catchup DONMA ALARMI: " + "; ".join(froze))
        if not any(r["ok"] for r in res.values()):
            raise SystemExit("catchup: tüm enstrümanlar hata verdi")
        bad = [n for n, r in res.items() if r["err_consec"] >= CONSEC_FAIL]
        if bad:  # tek geçici hata yeşil kalır; ardışık 3 hatalı döngü kırmızı
            raise SystemExit(f"catchup: {', '.join(bad)} {CONSEC_FAIL} ardışık döngü hatası")
        return 0
    for cfg in cfgs:
        try:
            if a.cmd == "download":
                print(download(cfg))
            elif a.cmd == "backtest":
                print(backtest(cfg))
            elif a.cmd == "wf":
                print(dev_report(cfg))
            elif a.cmd == "holdout":
                print(holdout(cfg))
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
                print("durma kaldırıldı:", cfg.get("inst", "BTC"), s)
        except SystemExit as e:
            if len(cfgs) == 1:
                raise
            print(f"[{cfg.get('inst')}] atlandı: {e}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
