#!/usr/bin/env python3
"""Tarihsel TOHUM gölge ML1 modelini eğitir (28.11, A6). Motor dışı, ELLE çalıştırılır; sunucuda tek seferlik iş.

  python research/ml1/tohum_egit.py --hist-dir var/history --out var/learner/ml1_tohum/ml1_tohum_package.json --bas 2024-01-01

Tarihsel adaylar (`trader_ml.ml1.scan` + `features.build_features`) -> etiket `ml1_sanal.simule` (gölge öğrenmeyle AYNI çıkış kuralları ve `Maliyet`;
`HistoricalSource` üzerinde `veri_al`) -> `ml1_ogren.uydur` (`yari_omur_gun=1e9`, `pencere_gun=1e9`: eskitme yok) -> `yeni_paket` + `online.kaynak = "tarihsel_tohum"`
+ `tohum: {egitim_bas, egitim_son, n, uyari}` -> atomik yazım.

Eğitim penceresi: `--bas` (varsayılan 2024-01-01) <= `decision_ts` ve `exit_ts` < `TEMIZ_SINAV_BASI` (2026-11-26 20:00Z; `--sinir` yalnız test içindir). Kullanılan aralık pakete yazılır.
HİÇBİR karar/risk/sıralama/defter alanı bu modeli okumaz; kapı yalnız puan kaydı için yükler (`olcumler.tohum_golge`). Paket yokken her şey `veri_yok`."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from trader_engine import ml1_ogren as OG  # noqa: E402
from trader_engine import ml1_sanal as SN  # noqa: E402
from trader_engine.marketdata.sources import HistoricalSource  # noqa: E402
from trader_engine.olcumler import TEMIZ_SINAV_BASI, TOHUM_UYARI  # noqa: E402
from trader_ml.ml1 import data as D  # noqa: E402
from trader_ml.ml1 import features as F  # noqa: E402
from trader_ml.ml1 import model as M  # noqa: E402
from trader_ml.ml1 import scan as SC  # noqa: E402

BAS_VARSAYILAN = "2024-01-01"
HEDEF_YOL = ROOT / "var" / "learner" / "ml1_tohum" / "ml1_tohum_package.json"


def _etiketle(src: HistoricalSource, c: pd.DataFrame, sinir: pd.Timestamp, mal: SN.Maliyet) -> pd.DataFrame:
    """Her aday icin golge simulasyonu; yalniz `exit_ts < sinir` olan, cozulmus satirlar kalir. Sutunlar: y, r_net, exit_ts."""
    ys, rs, ex = [], [], []
    for r in c.itertuples(index=False):
        rec = {"pair": r.pair, "tf": r.tf, "side": r.side, "decision_ts": r.decision_ts.isoformat(), "entry_ref": float(r.entry_ref), "stop": float(r.stop),
               "target": None if not np.isfinite(r.target) else float(r.target), "mod": r.exit_mode, "time_stop": None if r.exit_mode == "trail" else int(r.time_stop),
               "trail_atr": float(r.trail_atr)}
        try:
            # veri_al "simdi"ye biten SON n mumu verir: tarihsel adayda pencere karar anina yakin olmali (simdi = min(sinir, D + ufuk + 1g))
            simdi = min(sinir, pd.Timestamp(rec["decision_ts"]) + pd.Timedelta(days=SN.MAKS_GUN + 1))
            b15, trig, fon = SN.veri_al(src, rec, simdi, rec["mod"] == "trail")
            res = SN.simule(rec, b15, trig, mal, fon, simdi)
        except Exception:  # noqa: BLE001 - veri eksigi: aday atlanir
            res = None
        if res is None or not res.exit_ts < sinir:
            ys.append(np.nan), rs.append(np.nan), ex.append(pd.NaT)
        else:
            ys.append(res.y), rs.append(res.r_net), ex.append(res.exit_ts)
    return c.assign(y=ys, r_net=rs, exit_ts=pd.to_datetime(ex, utc=True))


def egit(hist_dir, pairs: list[str], *, tfs=D.MODEL_TFS, bas: str = BAS_VARSAYILAN, sinir: str = TEMIZ_SINAV_BASI, esik: float = 0.50,
         mal: SN.Maliyet | None = None, log=print) -> dict:
    """Paketi (dict) kurar; yazmaz. Egitilecek satir yoksa / tek sinifsa ValueError."""
    sinir_t, bas_t = pd.Timestamp(sinir), pd.Timestamp(bas, tz="UTC") if pd.Timestamp(bas).tzinfo is None else pd.Timestamp(bas)
    mal = mal or SN.Maliyet()
    src = HistoricalSource(str(hist_dir), granularity="15m", synthetic_rules=True)
    parcalar, mum = [], {}
    for pair in pairs:
        for tf in tfs:
            got = D.load_pair_tf(hist_dir, pair, tf)
            if got is None:
                log(f"{pair} {tf}: veri yok")
                continue
            trig, h4 = got
            mum[(pair, tf)] = got
            c = SC.scan_pair_tf(pair, tf, trig, h4)
            c = c[(c["decision_ts"] >= bas_t) & (c["decision_ts"] < sinir_t)].reset_index(drop=True)
            parcalar.append(c)
            log(f"{pair} {tf}: {len(c)} aday")
    if not parcalar:
        raise ValueError("aday yok")
    c = pd.concat(parcalar, ignore_index=True)
    full = F.build_features(c, lambda p, t: mum.get((p, t)))                 # konfluans/olay tum adaylarla; mum ozellikleri tarihsel mumlardan
    lab = _etiketle(src, c, sinir_t, mal)
    ok = lab["y"].notna().to_numpy()
    if ok.sum() == 0:
        raise ValueError("etiketlenen aday yok")
    full = full[ok].reset_index(drop=True)
    lab = lab[ok].reset_index(drop=True)
    X = M.design_matrix(full, M.feature_names())
    d = pd.DataFrame({"k": [f"{p}|{a}|{s}|{t.isoformat()}" for p, a, s, t in zip(lab["pair"], lab["arm_id"], lab["side"], lab["decision_ts"])],
                      "decision_ts": lab["decision_ts"], "pair": lab["pair"], "side": lab["side"], "tf": lab["tf"], "y": lab["y"].astype(float),
                      "sanal": np.zeros(len(lab), bool)})
    r = OG.uydur(d, X, sinir_t, yari_omur_gun=1e9, pencere_gun=1e9, maks_satir=10 ** 9)
    if r is None:
        raise ValueError("model uydurulamadi (tek sinif / veri yok)")
    pkg = OG.yeni_paket(r, esik=esik, surum=1, simdi=sinir_t)
    pkg = json.loads(json.dumps(pkg))
    pkg.pop("sha256", None)
    pkg["online"]["kaynak"] = "tarihsel_tohum"
    pkg["tohum"] = {"egitim_bas": pd.Timestamp(r["bas"]).isoformat(), "egitim_son": pd.Timestamp(r["son"]).isoformat(), "n": int(r["n_sonuc"]), "uyari": TOHUM_UYARI}
    pkg = M._clean(pkg)
    pkg["sha256"] = M.package_hash(pkg)
    return pkg


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hist-dir", default=str(ROOT / "var" / "history"))
    ap.add_argument("--out", default=str(HEDEF_YOL))
    ap.add_argument("--bas", default=BAS_VARSAYILAN)
    ap.add_argument("--sinir", default=TEMIZ_SINAV_BASI, help="yalniz test: egitim cikis siniri (varsayilan 26.11.2026 temiz sinav basi)")
    ap.add_argument("--pairs", default="all")
    ap.add_argument("--tf", default=",".join(D.MODEL_TFS))
    a = ap.parse_args(argv)
    pairs = json.loads((ROOT / "config" / "engine.paper.json").read_text(encoding="utf-8"))["pairs"] if a.pairs == "all" else [x for x in a.pairs.split(",") if x]
    t0 = time.time()
    pkg = egit(a.hist_dir, pairs, tfs=tuple(x for x in a.tf.split(",") if x), bas=a.bas, sinir=a.sinir)
    OG._atomik_yaz_bayt(Path(a.out), json.dumps(pkg, sort_keys=True, indent=1).encode("utf-8"))
    got, why = M.load_package(a.out)
    if got is None:
        print(f"HATA: yazilan paket dogrulanamadi: {why}", file=sys.stderr)
        return 1
    print(f"tohum paket yazildi: {a.out} sha={pkg['sha256'][:12]} n={pkg['tohum']['n']} egitim {pkg['tohum']['egitim_bas'][:10]} -> "
          f"{pkg['tohum']['egitim_son'][:10]} ({time.time() - t0:.0f} sn)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
