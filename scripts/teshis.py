"""Sinyal hunisi teşhisi (yalnız DEV penceresi; holdout'a dokunmaz). Kullanım: python scripts/teshis.py [BTC XAU SPX OIL]
Strateji/backtest fonksiyonları yeniden kullanılır (build_frames, candidates, plan_trade, simulate).
strategy._setups içindeki aşamalar tek tek ölçülemediği için koşulları AYNEN burada yeniden hesaplıyoruz
(sonunda candidates() sayısıyla doğrulanır: assert)."""
import sys

import numpy as np
import pandas as pd

from sgbot.backtest import Market, plan_trade, run, simulate, to_ns
from sgbot.data import dev_slice, inst_cfg, load_cfg, load_funding, load_klines
from sgbot.strategy import build_frames, candidates


def funnel(cfg, d, tf, side, setup):
    """Kümülatif aşama sayıları (strategy._setups ile aynı koşullar)."""
    s, v2 = cfg["signal"], cfg["v2"]
    o, h, l, c, a = d["open"], d["high"], d["low"], d["close"], d["atr"]
    t_ok = d["h4_trend"] == side
    st = {"trend_side": int(t_ok.sum())}
    if tf == "15m":
        t_ok = t_ok & ((d["h1_ema20"] > d["h1_ema50"]) if side == 1 else (d["h1_ema20"] < d["h1_ema50"]))
        st["h1_ema_onay"] = int(t_ok.sum())
    floor = v2["stop_floor_atr1h"] * (d["atr"] if tf == "1h" else d["h1_atr"])
    valid = a.notna() & floor.notna()
    if setup == "pullback":
        n = s["pullback_lookback"]
        if side == 1:
            touch = ((l <= d["ema20"]) & (c > d["ema50"])).astype(float).rolling(n).max() > 0
            trig = (c > h.shift(1)) & (c > o) & (c > d["ema20"])
            dist = c - (l.rolling(s["stop_swing_bars"]).min() - s["stop_atr_pad"] * a)
        else:
            touch = ((h >= d["ema20"]) & (c < d["ema50"])).astype(float).rolling(n).max() > 0
            trig = (c < l.shift(1)) & (c < o) & (c < d["ema20"])
            dist = (h.rolling(s["stop_swing_bars"]).max() + s["stop_atr_pad"] * a) - c
        m = t_ok
        for name, cond in (("pb_touch", touch), ("pb_trig", trig), ("stop_min_atr", dist >= s["stop_min_atr"] * a),
                           ("atr/floor_hazir", valid)):
            m = m & cond.fillna(False)
            st[name] = int(m.sum())
    else:
        brk = (c > d["dh"]) if side == 1 else (c < d["dl"])
        m = t_ok
        for name, cond in (("bo_donchian", brk), ("range_filtre", (h - l) <= s["max_range_atr"] * a),
                           ("atr/floor_hazir", valid)):
            m = m & cond.fillna(False)
            st[name] = int(m.sum())
    st["aday"] = st.pop("atr/floor_hazir")
    return st


def analyse(inst, cfg0):
    cfg = inst_cfg(cfg0, inst)
    df = dev_slice(cfg, load_klines(cfg))
    mk, fr = Market(df, load_funding(cfg)), build_frames(cfg, df)
    cands = candidates(cfg, fr)
    out = {"inst": inst, "range": f"{df.index[0]:%Y-%m-%d}..{df.index[-1]:%Y-%m-%d}", "bars15": len(df)}
    rows = []
    for tf in ("15m", "1h"):
        d = fr[tf]
        row_base = {"tf": tf, "bar": len(d), "htf_trend!=0": int((d["h4_trend"].fillna(0) != 0).sum())}
        for setup in ("pullback", "breakout"):
            agg = {}
            for side in (1, -1):
                for k, v in funnel(cfg, d, tf, side, setup).items():
                    agg[k] = agg.get(k, 0) + v
            cc = cands[(cands.tf == tf) & (cands.setup == setup)]
            assert agg["aday"] == len(cc), (inst, tf, setup, agg["aday"], len(cc))
            rows.append({**row_base, "setup": setup, **agg})
    out["funnel"] = rows
    # --- yürütme aşamaları (backtest.run döngüsünün birebir kopyası, nedenleri ayırır) ---
    v2, c = cfg["v2"], cfg["costs"]
    free, ct = 0, to_ns(cands["ctime"])
    res = {}
    trades = []
    ent_pct, cost_r, struct_pct, floor_bind, cand_cost_fail = {}, {}, {}, {}, {}
    for i in range(len(cands)):
        tf, setup, side = cands["tf"].iat[i], cands["setup"].iat[i], int(cands["side"].iat[i])
        key = (tf, setup)
        r = res.setdefault(key, dict(aday=0, maliyet_filtresi=0, ust_uste_binme=0, veri_sonu=0, islem=0))
        r["aday"] += 1
        a, stp, sm, fl = cands["atr"].iat[i], cands["stop"].iat[i], cands["stop_mult"].iat[i], cands["floor"].iat[i]
        j = int(np.searchsorted(mk.t, ct[i]))
        entry = mk.o[j] if j < len(mk.t) and mk.t[j] == ct[i] else np.nan
        # bağımsız (pozisyondan bağımsız) ölçümler
        if entry == entry:
            sr = side * (entry - (entry - side * sm * a if sm == sm else stp))
            rk = max(sr, fl)
            ent_pct.setdefault(key, []).append(rk / entry * 100)
            struct_pct.setdefault(key, []).append(sr / entry * 100)
            floor_bind.setdefault(key, []).append(fl > sr)
            cr = (2 * c["taker"] + 2 * c["slip"]) * entry / rk
            cost_r.setdefault(key, []).append(cr)
            cand_cost_fail.setdefault(key, []).append(cr > v2["max_cost_r"])
        if ct[i] < free:
            r["ust_uste_binme"] += 1
            continue
        if entry == entry and plan_trade(cfg, tf, side, entry, a, stp, sm, fl) is None:
            r["maliyet_filtresi"] += 1
            continue
        tr = simulate(cfg, mk, int(ct[i]), tf, side, a, stp, sm, fl)
        if tr is None:
            r["veri_sonu"] += 1
            continue
        r["islem"] += 1
        trades.append((tf, setup, tr))
        free = tr["exit_t"]
    ref = run(cfg, mk, cands)
    assert len(ref) == len(trades), (inst, len(ref), len(trades))
    out["exec"] = res
    out["indep_cost_fail"] = {k: (int(np.sum(v)), len(v)) for k, v in cand_cost_fail.items()}
    allv = lambda dct: np.concatenate([np.array(v, float) for v in dct.values()]) if dct else np.array([])
    out["stat"] = {
        "yapisal_stop_%_med": float(np.median(allv(struct_pct))) if struct_pct else np.nan,
        "stop_%_med_aday": float(np.median(allv(ent_pct))) if ent_pct else np.nan,
        "maliyet_R_med_aday": float(np.median(allv(cost_r))) if cost_r else np.nan,
        "taban_baglayan_oran": float(np.mean(np.concatenate([np.array(v) for v in floor_bind.values()]))) if floor_bind else np.nan,
        "stop_%_med_islem": float(np.median([t["risk"] / t["entry"] * 100 for _, _, t in trades])) if trades else np.nan,
        "maliyet_R_med_islem": float(np.median([(2 * c["taker"] + 2 * c["slip"]) * t["entry"] / t["risk"] for _, _, t in trades])) if trades else np.nan,
        "islem": len(trades), "aday": len(cands),
    }
    return out


def md(o):
    L = [f"### {o['inst']}  (dev {o['range']}, {o['bars15']} adet 15m bar)", ""]
    L += ["Hunisi (kümülatif; yan = long+short toplamı):", ""]
    cols = ["tf", "setup", "bar", "htf_trend!=0", "trend_side", "h1_ema_onay", "pb_touch", "pb_trig", "stop_min_atr",
            "bo_donchian", "range_filtre", "aday"]
    L += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in o["funnel"]:
        L.append("| " + " | ".join(str(r.get(k, "-")) for k in cols) + " |")
    L += ["", "Yürütme aşamaları (backtest.run sırasıyla, her aday tek nedenle düşer):", "",
          "| tf | setup | aday | üst üste binme (açık pozisyon) | maliyet filtresi >0.15R | veri sonu | işlem | (bağımsız: maliyet>0.15R aday) |",
          "|---|---|---|---|---|---|---|---|"]
    for (tf, su), r in sorted(o["exec"].items()):
        ic = o["indep_cost_fail"].get((tf, su), (0, 0))
        L.append(f"| {tf} | {su} | {r['aday']} | {r['ust_uste_binme']} | {r['maliyet_filtresi']} | {r['veri_sonu']} | {r['islem']} | {ic[0]}/{ic[1]} |")
    s = o["stat"]
    L += ["", f"Toplam aday {s['aday']} -> işlem {s['islem']}.  ",
          f"Medyan yapısal stop mesafesi (taban öncesi, aday): %{s['yapisal_stop_%_med']:.3f}; taban sonrası: %{s['stop_%_med_aday']:.3f}; "
          f"tabanın bağladığı aday oranı: {s['taban_baglayan_oran']:.2f}.  ",
          f"Medyan gidiş-dönüş maliyet (aday): {s['maliyet_R_med_aday']:.3f} R; işlemler: stop %{s['stop_%_med_islem']:.3f}, maliyet {s['maliyet_R_med_islem']:.3f} R.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    cfg0 = load_cfg("config_v2.yaml")
    for inst in (sys.argv[1:] or ["BTC", "XAU", "SPX", "OIL"]):
        print(md(analyse(inst, cfg0)))
