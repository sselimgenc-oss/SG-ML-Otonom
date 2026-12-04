"""PLAN §14.1 kilitli değerlendirme: defter başına, enstrümanlar havuzlanmış, TEK komut (`run.py evaluate --config <cfg>`).
Parametre yok: bakışlar, eşikler, düzey, tohum ve tekrar sayısı sabit. Bakış değilse karar/verdict basılmaz."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .backtest import fund_dict
from .costs import net_r_detail
from .data import load_funding
from .risk import size_scale
from . import state

LOOKS = (300, 600, 1000, 1500)
FIRST_LOOK_WEEKS = 26
LEVEL = 1 - 0.00625            # 0.05 / (2 defter x 4 bakış), tek yönlü
BOOT, SEED = 10000, 20261204   # sabit
MIN_EXP, MIN_PF = 0.10, 1.20
NOT_LOOK = "bakış değil — karar yok"

POWER_TABLE = """| n | geçmek için gereken en düşük ortalama | güç, gerçek +0.10R | güç, gerçek +0.20R |
|--|--|--|--|
| 300 | +0.20R | %11 | %50 |
| 600 | +0.14R | %23 | %85 |
| 1000 | +0.11R | %41 | %98 |
| 1500 | +0.10R | %61 | ≈%100 |"""
POWER_NOTE = "Güç (yaklaşık, normal yaklaşım, σ=1.387; simüle edilmedi):"


def finalize(cfg: dict, tr: pd.DataFrame, fund: dict) -> pd.DataFrame:
    """Aylık funding dosyasından [t_in, t_out) gerçek kayıt toplamı ile net R (mult=1 ve 2). `final` = funding kesinleşmiş mi."""
    rows = []
    for t in tr.itertuples():
        t_in, t_out = int(t.entry_t), int(t.exit_t)
        sc = size_scale(cfg, t.entry, t.stop)
        r1, _, fin = net_r_detail(cfg, int(t.side), t.entry, t.exit, t.risk, t.kind, t_in, t_out, fund, 1.0)
        r2, _, _ = net_r_detail(cfg, int(t.side), t.entry, t.exit, t.risk, t.kind, t_in, t_out, fund, 2.0)
        rows.append((r1 * sc, r2 * sc, fin))
    out = tr.copy()
    out["r_final"], out["r_x2"], out["final"] = zip(*rows) if rows else ([], [], [])
    return out


def load_ledger(cfgs: list[dict]) -> pd.DataFrame:
    """Defterdeki tüm enstrümanların trades.csv'si (funding kesinleştirilmiş), exit_t sıralı."""
    parts, cut = [], None
    for c in cfgs:
        sp, tp = state.paths(c)
        try:
            fdf = load_funding(c)
            last = int(pd.Timestamp(fdf.index.max()).value) if len(fdf) else None
        except FileNotFoundError:
            fdf, last = None, None
        lb = state.load(sp).get("last_bar") if sp.exists() else None
        if last is not None and lb is not None:
            last = min(last, int(lb))  # kline akışı geride kalan enstrüman kesimi de sınırlar
        else:
            last = None
        cut = -1 if last is None else (last if cut is None else min(cut, last))
        if fdf is None:
            continue
        if not tp.exists() or not tp.stat().st_size:
            continue
        tr = pd.read_csv(tp)
        if len(tr) == 0:
            continue
        f = finalize(c, tr, fund_dict(fdf))
        f["inst"] = c.get("inst", "BTC")
        parts.append(f)
    if not parts:
        out = pd.DataFrame(columns=["entry_t", "exit_t", "r_final", "r_x2", "final", "inst"])
    else:
        out = pd.concat(parts).sort_values(["exit_t", "entry_t", "inst"], kind="stable").reset_index(drop=True)
    out.attrs["cutoff"] = -1 if cut is None else cut  # ortak kesim: enstrümanların son funding kaydının en küçüğü (Fable K2)
    return out


def block_boot_lower(r: np.ndarray, month: np.ndarray, level: float = LEVEL, boot: int = BOOT, seed: int = SEED) -> float:
    """Aylık blok bootstrap (ay = blok, yerine koyarak), ortalama R'nin tek yönlü alt sınırı (alt (1-level) yüzdelik)."""
    if len(r) == 0:
        return float("nan")
    keys, inv = np.unique(month, return_inverse=True)
    sums = np.bincount(inv, weights=r, minlength=len(keys))
    cnts = np.bincount(inv, minlength=len(keys)).astype(float)
    idx = np.random.default_rng(seed).integers(0, len(keys), (boot, len(keys)))
    means = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    return float(np.percentile(means, 100 * (1 - level)))


def reached_looks(n: int, weeks: float) -> list[int]:
    """Ulaşılmış tüm bakışlar (n >= L), sırayla; 26 hafta hepsine ön şart (Fable K3)."""
    return [L for L in LOOKS if n >= L] if weeks >= FIRST_LOOK_WEEKS else []


def current_look(n: int, weeks: float) -> int | None:
    r = reached_looks(n, weeks)
    return r[-1] if r else None


def stats(df: pd.DataFrame) -> dict:
    r, r2 = df["r_final"].to_numpy(float), df["r_x2"].to_numpy(float)
    gl = -r[r < 0].sum()
    month = pd.to_datetime(df["exit_t"], unit="ns").dt.strftime("%Y-%m").to_numpy()
    return dict(n=len(r), exp=float(r.mean()) if len(r) else float("nan"),
                pf=float(r[r > 0].sum() / gl) if gl > 0 else (float("inf") if len(r) else float("nan")),
                exp_x2=float(r2.mean()) if len(r) else float("nan"), ci_lo=block_boot_lower(r, month))


def _hash(df: pd.DataFrame) -> str:
    cols = ["inst", "entry_t", "exit_t", "r_final", "r_x2"]
    return hashlib.sha256(df[cols].round(10).to_csv(index=False).encode()).hexdigest()[:16]


def _check_log(log: Path, rec: dict) -> None:
    """Bakış kaydı yalnız eklemeli; aynı bakış farklı sonuçla yeniden hesaplanırsa hata (Fable K4)."""
    old = [json.loads(x) for x in log.read_text().splitlines() if x.strip()] if log.exists() else []
    same = [o for o in old if o["ledger"] == rec["ledger"] and o["look"] == rec["look"]]
    if same:
        if any(o["hash"] != rec["hash"] or o["verdict"] != rec["verdict"] for o in same):
            raise SystemExit(f"bakış {rec['look']} daha önce farklı örneklem/sonuçla kaydedildi: {log}")
        return
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")


def evaluate(cfgs: list[dict], now: pd.Timestamp | None = None, log: str | None = None) -> str:
    now = now or pd.Timestamp.now("UTC").tz_localize(None)
    now = pd.Timestamp(now).tz_localize(None) if pd.Timestamp(now).tzinfo else pd.Timestamp(now)
    start = pd.Timestamp(cfgs[0]["paper"]["start"])
    led = load_ledger(cfgs)
    cut = led.attrs.get("cutoff", -1)
    # yalnız ortak kesime kadar çıkan işlemler sayılır: bu küme kesim ilerledikçe yalnız sona eklenir (ilk-L kararlı)
    df = led[led["exit_t"].astype("int64") <= cut] if len(led) else led
    nout = len(led) - len(df)
    ref = min(now, pd.Timestamp(cut)) if cut > 0 else start  # 26 hafta veri kesimine göre (duvar saati değil)
    weeks = max((ref - start).days, 0) / 7
    looks = reached_looks(len(df), weeks)
    s = stats(df)
    ledger = f"{cfgs[0].get('state_dir', '?')}@v{cfgs[0].get('ledger_version', '?')}"
    out = [f"## Değerlendirme (PLAN §14.1) defter {ledger}, enstrümanlar: {', '.join(c.get('inst', 'BTC') for c in cfgs)}",
           f"- ortak funding kesimi: {pd.Timestamp(cut) if cut > 0 else 'yok'}; sayılan kapalı işlem n={s['n']} (kesim sonrası, hariç: {nout}); "
           f"paper.start'tan {weeks:.1f} hafta",
           f"- tüm sayılan işlemler (bilgi, karar değil): net beklenti {s['exp']:+.3f}R | PF {s['pf']:.2f} | maliyet×2 {s['exp_x2']:+.3f}R"]
    if not looks:
        out.append(NOT_LOOK + f" (bakışlar: n={'/'.join(map(str, LOOKS))}; hepsi ≥{FIRST_LOOK_WEEKS} hafta)")
    karar = None
    for L in looks:  # ulaşılmış tüm bakışlar sırayla; bakış L = çıkışa göre ilk L işlem
        d = df.head(L)
        b = stats(d)
        chk = {f"net beklenti >= +{MIN_EXP:.2f}R": b["exp"] >= MIN_EXP, f"PF >= {MIN_PF:.2f}": b["pf"] >= MIN_PF,
               "maliyet×2 beklenti >= 0": b["exp_x2"] >= 0, "bootstrap alt sınır > 0": b["ci_lo"] > 0}
        ok = all(chk.values())
        verdict = "GEÇTİ" if ok else ("GEÇMEDİ_KESİN" if L == LOOKS[-1] else "GEÇMEDİ")
        if karar is None and (ok or L == LOOKS[-1]):
            karar = (L, verdict)
        out.append(f"BAKIŞ: n={L} (çıkışa göre ilk {L} işlem)")
        out.append(f"- net beklenti {b['exp']:+.3f}R | PF {b['pf']:.2f} | maliyet×2 {b['exp_x2']:+.3f}R | "
                   f"aylık blok bootstrap ({BOOT}, tohum {SEED}) tek yönlü alt sınır (düzey {LEVEL:.5f}) {b['ci_lo']:+.3f}R")
        out += [f"- {k}: {'GEÇTİ' if v else 'GEÇMEDİ'}" for k, v in chk.items()]
        out.append("SONUÇ: " + ("GEÇTİ (canlı açılmaz; sonraki dev denemesi, tek atış holdout, §13 gölge aşaması gerekir)" if ok
                                 else ("GEÇMEDİ — n=1500'de: kenar kanıtlanmadı (kesin)" if L == LOOKS[-1] else "GEÇMEDİ")))
        if log:
            _check_log(Path(log), dict(ledger=ledger, look=L, hash=_hash(d), verdict=verdict, exp=round(b["exp"], 6),
                                       pf=round(b["pf"], 6), exp_x2=round(b["exp_x2"], 6), ci_lo=round(b["ci_lo"], 6),
                                       last_exit=str(pd.Timestamp(int(d["exit_t"].iloc[-1]))), computed=str(now)))
    if looks:  # tek karar satırı: ilk GEÇTİ bakışı; yoksa n=1500'de kesin GEÇMEDİ; ikisi de yoksa karar beklemede
        out.append(f"KARAR: {karar[1]} (bakış n={karar[0]})" if karar else "KARAR: henüz yok (geçen bakış yok; sonraki bakış bekleniyor)")
    out += ["", POWER_NOTE, "", POWER_TABLE]
    return "\n".join(out)
