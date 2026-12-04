"""GitHub Actions paper: her saat kapalı barları yakala, kalıcı Engine'i sırayla ilerlet (replay ile aynı kod).
Her enstrüman bağımsız: biri hata verirse diğerleri sürer. Portföy limiti bu çalıştırmada bar-zamanı sırasıyla uygulanır
(çalıştırmalar arası veri gecikmesi farklıysa sıralama yaklaşıktır: belgelendi)."""
import sys
import time
from pathlib import Path

import pandas as pd

from . import evaluate, feed, risk, state
from .broker import NS15
from .data import download, load_funding, refresh_funding
from .engine import Engine, Portfolio

CONSEC_FAIL = 3  # ardışık hatalı döngü eşiği: CLI nonzero döner (Actions kırmızı)
MAX_DAYS_PER_RUN = 7  # varsayılan çalıştırma başına bar üst sınırı (gün); cfg["paper"]["max_days_per_run"] ile değişir
FREEZE_DAYS = 7       # last_bar / stale bu süreden uzun ilerlemezse sessiz donma alarmı (CLI nonzero)
DAY_NS = 86_400 * 10**9


def _bar_ns(df: pd.DataFrame) -> list[int]:
    return [int(v) for v in df.index.values.astype("datetime64[ns]").astype("int64")]


def _lag_limit(cfg: dict, src: str) -> float:
    return float(cfg["paper"]["max_lag_hours"][src])


def status_md(cfgs: list[dict], engs: dict, res: dict) -> str:
    lines = ["# DURUM (paper, GitHub Actions)", "", f"Güncelleme: {pd.Timestamp.now('UTC'):%Y-%m-%d %H:%M} UTC", ""]
    lines += ["| enstrüman | feed_src | last_bar (UTC) | açık pozisyon | kapalı işlem | net R | durma | hata |", "|--|--|--|--|--|--|--|--|"]
    for c in cfgs:
        n = c.get("inst", "BTC")
        e = engs.get(n)
        if e is None:
            lines.append(f"| {n} | - | - | - | - | - | - | {res.get(n, {}).get('error', '?')} |")
            continue
        s = e.s
        lb = f"{pd.Timestamp(s['last_bar']):%Y-%m-%d %H:%M}" if s["last_bar"] else "-"
        p = s["position"]
        pos = f"{'long' if p['side'] > 0 else 'short'} @ {p['entry']:.4g}" if p else ("bekleyen emir" if s["pending"] else "yok")
        lines.append(f"| {n} | {s['feed_src'] or '-'} | {lb} | {pos} | {s['n_trades']} | {s['eq_r']:.2f} | {s['halted'] or '-'} | {s['last_error'] or '-'} |")
    lines += ["", evaluate.GATE_LINE if any(evaluate.gate_banner(c) for c in cfgs) else "gate dosyası(ları) mevcut", ""]
    return "\n".join(lines)


def freeze_msg(cfg: dict, s: dict, now_ns: int) -> str | None:
    """halted=stale ya da last_bar ilerlemesi FREEZE_DAYS günden uzun (duvar saati) ise açıklama, yoksa None."""
    lim = FREEZE_DAYS * DAY_NS
    if s["last_bar"] is None and pd.Timestamp(cfg["paper"]["start"]).value > now_ns:
        return None  # paper henüz başlamadı
    for key, what in (("stale_since", "halted=stale"), ("last_adv", "last_bar ilerlemedi")):
        v = s.get(key)
        if v and now_ns - pd.Timestamp(v).value > lim:
            return f"{what} (>{FREEZE_DAYS} gün, {v} UTC'den beri; last_bar={pd.Timestamp(s['last_bar']) if s['last_bar'] else None})"
    return None


def run_catchup(cfgs: list[dict], now_ms: int | None = None, updater=None, fund_fn=None, predict="model",
                status_path: str | None = "state/DURUM.md", max_days: float | None = -1) -> dict:
    """Dönüş: {inst: {"ok": bool, "bars": n, "error": str|None, "frozen": str|None}}.
    max_days: çalıştırma başına işlenecek bar günü (t_min + max_days'e kadar, enstrümanlar arası zaman sırasıyla);
    -1 = cfg["paper"]["max_days_per_run"] (varsayılan 7), None/0 = sınırsız. Birikmiş iş sonraki çalıştırmalarda erir."""
    if max_days == -1:
        max_days = cfgs[0]["paper"].get("max_days_per_run", MAX_DAYS_PER_RUN)
    now_ms = now_ms or int(time.time() * 1000)
    updater = updater or feed.catchup_cache
    fund_fn = fund_fn or load_funding
    pf = Portfolio(cfgs[0].get("portfolio", {}).get("max_open_r", 3.0))
    res, engs, work = {}, {}, []  # work: (bar_open_ns, sıra, inst, df, i)
    for order, cfg in enumerate(cfgs):
        n = cfg.get("inst", "BTC")
        res[n] = {"ok": True, "bars": 0, "error": None, "err_consec": 0, "frozen": None}
        try:
            if updater is feed.catchup_cache:  # ilk kurulum (boş cache): Engine funding okumadan ÖNCE geçmişi indir
                d = Path(cfg["data_dir"])
                if not ((d / f"{cfg['symbol']}_15m.parquet").exists() and (d / f"{cfg['symbol']}_funding.parquet").exists()):
                    download(cfg, strict=True)  # paper penceresinde eksik bar varsa hata
                try:  # funding yalnız aylık dosyalarla ilerler; ağ hatası paper'ı durdurmaz (eski funding + funding_final=False)
                    refresh_funding(cfg)
                except Exception as e:  # noqa: BLE001
                    print(f"[{n}] funding yenileme hatası: {type(e).__name__}: {e}", file=sys.stderr)
            eng = Engine(cfg, fund_fn(cfg), predict=predict, portfolio=pf)
            engs[n] = eng
            s = eng.s
            try:
                df, src = updater(cfg, now_ms)
            except Exception as e:  # noqa: BLE001
                s["last_error"] = f"{type(e).__name__}: {e}"[:200]
                raise
            s["feed_src"], s["last_error"] = src, None
            eng.meta["source"] = f"{cfg['symbol']}@{cfg.get('market', 'um')}/{src}"
            ts = _bar_ns(df)
            if s["last_bar"] is None:
                t0 = pd.Timestamp(cfg["paper"]["start"]).value
                idx = [i for i, t in enumerate(ts) if t >= t0]
            else:
                idx = [i for i, t in enumerate(ts) if t >= s["last_bar"]]
            # bayatlık: veri kullanılabilirliğine göre (en son kapalı bar, şimdiye göre)
            lag_h = (now_ms * 10**6 - (ts[-1] + NS15)) / 3.6e12 if ts else float("inf")
            s["lag_h"] = round(lag_h, 2)
            if s["halted"] in ("stale", "errors"):  # teknik durdurmalar kalıcı değil (Fable K1); err_consec>=3 işi kırmızı yapar
                s["halted"] = None
            if lag_h > _lag_limit(cfg, src) and s["halted"] is None:
                s["halted"] = "stale"
            work += [(ts[i], order, n, df, i) for i in idx]
        except Exception as e:  # noqa: BLE001
            res[n].update(ok=False, error=f"{type(e).__name__}: {e}"[:200])
            print(f"[{n}] catchup hatası: {res[n]['error']}", file=sys.stderr)
            if n in engs:
                engs[n].s["last_error"] = res[n]["error"]
    failed = {n for n, r in res.items() if not r["ok"]}
    last0 = {n: e.s["last_bar"] for n, e in engs.items()}
    if max_days and work:
        tmin = min(w[0] for w in work)
        work = [w for w in work if w[0] <= tmin + int(max_days * DAY_NS)]
    for t, _, n, df, i in sorted(work, key=lambda w: (w[0], w[1])):
        if n in failed:
            continue
        try:
            engs[n].step(df.iloc[:i + 1], t + NS15)  # now = bar kapanışı: step içi bayatlık kontrolü no-op, lag kuralı yukarıda
            res[n]["bars"] += 1
        except Exception as e:  # noqa: BLE001
            failed.add(n)
            res[n].update(ok=False, error=f"step {type(e).__name__}: {e}"[:200])
            engs[n].s["last_error"] = res[n]["error"]
            print(f"[{n}] step hatası: {res[n]['error']}", file=sys.stderr)
    hb = pd.Timestamp.now("UTC").isoformat()
    now_iso = pd.Timestamp(now_ms, unit="ms").isoformat()
    cfg_by = {c.get("inst", "BTC"): c for c in cfgs}
    for n, e in engs.items():
        risk.on_cycle(cfg_by[n], e.s, res[n]["ok"])  # hata sayacı (max_errors -> halted=errors)
        res[n]["err_consec"] = e.s["err_consec"]
        e.s["heartbeat"] = hb
        if e.s["last_bar"] != last0[n] or not e.s.get("last_adv"):
            e.s["last_adv"] = now_iso
        e.s["stale_since"] = (e.s.get("stale_since") or now_iso) if e.s["halted"] == "stale" else None
        res[n]["frozen"] = freeze_msg(cfg_by[n], e.s, now_ms * 10**6)
        state.save(e.sp, e.s)
    for n, r in res.items():  # Engine kurulamadan hata veren enstrüman: diskteki state'te sayaç + donma alarmı (sessiz donma yok)
        if n in engs or r["ok"]:
            continue
        sp, _ = state.paths(cfg_by[n])
        s0 = state.load(sp)
        risk.on_cycle(cfg_by[n], s0, False)
        r["err_consec"] = s0["err_consec"]
        s0["last_error"], s0["heartbeat"] = r["error"], hb
        s0["last_adv"] = s0.get("last_adv") or now_iso
        r["frozen"] = freeze_msg(cfg_by[n], s0, now_ms * 10**6)
        state.save(sp, s0)
    if status_path:
        p = Path(status_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(status_md(cfgs, engs, res))
    return res
