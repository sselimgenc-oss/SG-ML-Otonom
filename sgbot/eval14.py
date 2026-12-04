"""PLAN §14.1 kilitli değerlendirme: defter başına, enstrümanlar havuzlanmış, TEK komut (`run.py evaluate --config <cfg>`).
Parametre yok: bakışlar, eşikler, düzey, tohum ve tekrar sayısı sabit. Bakış değilse karar/verdict basılmaz."""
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
    parts = []
    for c in cfgs:
        _, tp = state.paths(c)
        if not tp.exists() or not tp.stat().st_size:
            continue
        tr = pd.read_csv(tp)
        if len(tr) == 0:
            continue
        f = finalize(c, tr, fund_dict(load_funding(c)))
        f["inst"] = c.get("inst", "BTC")
        parts.append(f)
    if not parts:
        return pd.DataFrame(columns=["entry_t", "exit_t", "r_final", "r_x2", "final", "inst"])
    return pd.concat(parts).sort_values(["exit_t", "entry_t"]).reset_index(drop=True)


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


def current_look(n: int, weeks: float) -> int | None:
    """Ulaşılmış en yüksek bakış (n >= L; ilk bakış ayrıca >= 26 hafta). Yoksa None."""
    best = None
    for i, L in enumerate(LOOKS):
        if n >= L and (i > 0 or weeks >= FIRST_LOOK_WEEKS):
            best = L
    return best


def stats(df: pd.DataFrame) -> dict:
    r, r2 = df["r_final"].to_numpy(float), df["r_x2"].to_numpy(float)
    gl = -r[r < 0].sum()
    month = pd.to_datetime(df["exit_t"], unit="ns").dt.strftime("%Y-%m").to_numpy()
    return dict(n=len(r), exp=float(r.mean()) if len(r) else float("nan"),
                pf=float(r[r > 0].sum() / gl) if gl > 0 else (float("inf") if len(r) else float("nan")),
                exp_x2=float(r2.mean()) if len(r) else float("nan"), ci_lo=block_boot_lower(r, month))


def evaluate(cfgs: list[dict], now: pd.Timestamp | None = None) -> str:
    now = now or pd.Timestamp.now("UTC").tz_localize(None)
    now = pd.Timestamp(now).tz_localize(None) if pd.Timestamp(now).tzinfo else pd.Timestamp(now)
    start = pd.Timestamp(cfgs[0]["paper"]["start"])
    led = load_ledger(cfgs)
    nfin = int((~led["final"].astype(bool)).sum()) if len(led) else 0
    df = led[led["final"].astype(bool)] if len(led) else led  # funding'i kesinleşmemiş işlem sayılmaz (sonraki koşuda girer)
    weeks = (now - start).days / 7
    look = current_look(len(df), weeks)
    if look is not None:  # bakış L: çıkış zamanına göre İLK L işlem (sonraki işlemler sonraki bakışa kadar karara girmez)
        df = df.sort_values("exit_t", kind="stable").head(look)
    s = stats(df)
    out = [f"## Değerlendirme (PLAN §14.1) defter sürümü {cfgs[0].get('ledger_version', '?')}, enstrümanlar: {', '.join(c.get('inst', 'BTC') for c in cfgs)}",
           f"- kapalı işlem (funding kesin): n={s['n']} (funding kesinleşmemiş, hariç: {nfin}); paper.start'tan {weeks:.1f} hafta",
           f"- net beklenti {s['exp']:+.3f}R | PF {s['pf']:.2f} | maliyet×2 beklenti {s['exp_x2']:+.3f}R | "
           f"aylık blok bootstrap ({BOOT}, tohum {SEED}) tek yönlü alt sınır (düzey {LEVEL:.5f}) {s['ci_lo']:+.3f}R"]
    if look is None:
        out.append(NOT_LOOK + f" (bakışlar: n={'/'.join(map(str, LOOKS))}; ilk bakış ≥{FIRST_LOOK_WEEKS} hafta)")
    else:
        chk = {f"net beklenti >= +{MIN_EXP:.2f}R": s["exp"] >= MIN_EXP, f"PF >= {MIN_PF:.2f}": s["pf"] >= MIN_PF,
               "maliyet×2 beklenti >= 0": s["exp_x2"] >= 0, "bootstrap alt sınır > 0": s["ci_lo"] > 0}
        out.append(f"BAKIŞ: n={look} (çıkışa göre ilk {look} işlem; toplam kesin işlem {len(led) - nfin})")
        out += [f"- {k}: {'GEÇTİ' if v else 'GEÇMEDİ'}" for k, v in chk.items()]
        out.append("SONUÇ: " + ("GEÇTİ (canlı açılmaz; sonraki dev denemesi, tek atış holdout, §13 gölge aşaması gerekir)" if all(chk.values())
                                 else ("GEÇMEDİ — n=1500'de: kenar kanıtlanmadı (kesin)" if look == LOOKS[-1] else "GEÇMEDİ")))
    out += ["", POWER_NOTE, "", POWER_TABLE]
    return "\n".join(out)
