"""Tüm stratejileri tüm serilerde iç/dış örneklemde çalıştırır; sonuc.csv ve SONUC.md yazar.

Parametre optimizasyonu YOK: her strateji tek sabit kurulumla çalışır.
Komut: python3 calistir.py   (önce python3 indir.py)
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from motor import buy_hold, simulate
from strateji import build_all

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"

SERIES = [  # (etiket, dosya, enstrüman, maliyet/taraf)
    ("BTC 1d", "BTC_1d", "BTC/USDT", 0.0007),
    ("BTC 4h", "BTC_4h", "BTC/USDT", 0.0007),
    ("ETH 1d", "ETH_1d", "ETH/USDT", 0.0007),
    ("ETH 4h", "ETH_4h", "ETH/USDT", 0.0007),
    ("XAUUSD 1d (GC=F)", "XAU_1d", "XAUUSD", 0.0003),
    ("Brent 1d (BZ=F)", "BRENT_1d", "Brent", 0.0003),
    ("SPX500 1d (^GSPC)", "SPX_1d", "SPX500", 0.0003),
]
PERIODS = {
    "İç (2020-01-01..2023-12-31)": (pd.Timestamp("2020-01-01"), pd.Timestamp("2023-12-31 23:59:59")),
    "Dış (2024-01-01..bugün)": (pd.Timestamp("2024-01-01"), pd.Timestamp("2100-01-01")),
}
MIN_N = 30


def load(ad: str) -> pd.DataFrame | None:
    p = DATA / f"{ad}.csv"
    if not p.exists():
        return None
    df = pd.read_csv(p, parse_dates=["date"]).set_index("date").sort_index()
    df = df[~df.index.duplicated()]
    return df[["open", "high", "low", "close"]].astype(float)


def fmt(x, pct=True, d=2):
    if x is None or (isinstance(x, float) and (math.isnan(x))):
        return "-"
    if isinstance(x, float) and math.isinf(x):
        return "∞"
    return f"{x*100:.{d}f}%" if pct else f"{x:.{d}f}"


def main() -> None:
    rows = []
    bh_rows = []
    info = []
    log = json.loads((DATA / "indir_log.json").read_text(encoding="utf-8")) if (DATA / "indir_log.json").exists() else {}
    for label, ad, inst, cost in SERIES:
        df = load(ad)
        if df is None:
            print("VERİ YOK:", ad)
            info.append({"seri": label, "durum": "veri yok (indirilemedi)"})
            continue
        info.append({"seri": label, "kaynak": log.get(ad, {}).get("kaynak", "?") + " / " + log.get(ad, {}).get("sembol", "?"),
                     "ilk": str(df.index[0]), "son": str(df.index[-1]), "bar": len(df)})
        sigs = build_all(df)
        o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
        idx = df.index
        for pname, (ps, pe) in PERIODS.items():
            i0 = int(idx.searchsorted(ps))
            i1 = int(idx.searchsorted(pe, side="right"))
            if i1 - i0 < 10:
                continue
            bh, bh_dd = buy_hold(o, c, cost, i0, i1)
            bh_rows.append({"seri": label, "donem": pname, "bh_ret": bh, "bh_mdd": bh_dd,
                            "bas": str(idx[i0].date()), "son": str(idx[i1 - 1].date()), "bar": i1 - i0})
            for sname, sig in sigs.items():
                r = simulate(o, h, l, c, sig, cost, i0, i1)
                rows.append({"strateji": sname, "instrument": inst, "seri": label, "donem": pname,
                             "n": r.n, "win": r.win, "pf": r.pf, "ret": r.ret, "mdd": r.mdd,
                             "bh_ret": bh, "bh_mdd": bh_dd, "cost": cost,
                             "yetersiz": r.n < MIN_N})
        print("tamam:", label)

    out = pd.DataFrame(rows)
    out.to_csv(HERE / "sonuc.csv", index=False)
    pd.DataFrame(bh_rows).to_csv(HERE / "al_ve_tut.csv", index=False)
    write_md(out, pd.DataFrame(bh_rows), info)
    print("yazıldı: sonuc.csv, al_ve_tut.csv, SONUC.md")


def write_md(out: pd.DataFrame, bh: pd.DataFrame, info: list) -> None:
    L = []
    L.append("# MA stratejileri geri testi: SONUC\n")
    L.append("Üretim: `calistir.py` (bu dosyanın tabloları `sonuc.csv`'den üretilmiştir).\n")
    L.append("## Kurulum ve sınırlar\n")
    L.append("- Veri: BTC/ETH Binance (`data-api.binance.vision`) 1d ve 4h; XAUUSD = Yahoo `GC=F` (vadeli altın), Brent = `BZ=F`, SPX500 = `^GSPC`; yalnız 1d. Veri `indir.py` ile indirildi, commit edilmedi (`.gitignore`).")
    L.append("- Sinyal bar kapanışında, giriş/çıkış sonraki barın açılışında (ileriye bakma yok; `test_motor.py`).")
    L.append("- Tek pozisyon, long/short, %100 büyüklük, bileşik. Maliyet: kripto taraf başına 0,07% (0,05 komisyon + 0,02 kayma), diğerleri 0,03%.")
    L.append("- Stop: giriş ∓ 2×ATR(14) (ortak kural). Hedef yok. Çıkış: ters sinyal (flip) ya da stop.")
    L.append("- Maks. düşüş: barlık mark-to-market sermaye eğrisi üzerinden. Profit factor: işlem getirilerinin brüt kâr / brüt zarar oranı.")
    L.append("- İç örneklem 2020-01-01..2023-12-31; dış örneklem 2024-01-01..veri sonu. Her dönem sıfır pozisyonla başlar; göstergeler tüm geçmişle ısınır.")
    L.append("- Parametre optimizasyonu yok. Yetersiz örnek: işlem sayısı < 30 (satırda **yetersiz** olarak işaretli).")
    L.append("- Kartta olmayan kurallar için kullanılan varsayımlar `README.md` içinde listelenmiştir.\n")
    L.append("## Veri kaynakları (her seri için; `indir_log.json` ve yüklenen dosyadan)\n")
    L.append("| Seri | Kaynak / sembol | İlk bar | Son bar | Bar sayısı |\n|---|---|---|---|---|")
    for x in info:
        if "durum" in x:
            L.append(f"| {x['seri']} | {x['durum']} | - | - | - |")
        else:
            L.append(f"| {x['seri']} | {x['kaynak']} | {x['ilk']} | {x['son']} | {x['bar']} |")
    L.append("")

    # dış örneklem özet tablosu: strateji x enstrüman (en iyi seri)
    L.append("## Özet: dış örneklemde profit factor > 1,2 (≥30 işlem) enstrüman sayısı\n")
    dis = out[out.donem.str.startswith("Dış")]
    summ = []
    for s, g in dis.groupby("strateji", sort=False):
        pass_inst = []
        for inst, gi in g.groupby("instrument", sort=False):
            ok = gi[(gi.pf > 1.2) & (~gi.yetersiz)]
            if len(ok):
                pass_inst.append(inst)
        summ.append((s, len(pass_inst), ", ".join(pass_inst)))
    summ.sort(key=lambda x: -x[1])
    L.append("| Strateji | Geçen enstrüman sayısı | Enstrümanlar |\n|---|---|---|")
    for s, k, names in summ:
        L.append(f"| {s} | {k} | {names or '-'} |")
    L.append("")
    L.append("Geçen (PF > 1,2, ≥30 işlem) dış örneklem satırları, her biri betik çıktısından:\n")
    L.append("| Strateji | Seri | İşlem | PF | Toplam getiri | Maks. düşüş | Al-ve-tut getiri |\n|---|---|---|---|---|---|---|")
    for _, r in dis[(dis.pf > 1.2) & (~dis.yetersiz) & (dis.pf != float("inf"))].iterrows():
        L.append(f"| {r.strateji} | {r.seri} | {int(r.n)} | {r.pf:.2f} | {fmt(r.ret)} | {fmt(r.mdd)} | {fmt(r.bh_ret)} |")
    L.append("")

    # ana tablo
    L.append("## Tüm sonuçlar (strateji × seri × dönem)\n")
    L.append("| Strateji | Seri | Dönem | İşlem | Kazanma | PF | Toplam getiri | Maks. düşüş | Al-ve-tut getiri | Al-ve-tut maks. düşüş | Not |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for _, r in out.iterrows():
        not_ = "yetersiz örnek" if r.yetersiz else ""
        pf = "∞" if (isinstance(r.pf, float) and math.isinf(r.pf)) else ("-" if pd.isna(r.pf) else f"{r.pf:.2f}")
        L.append(f"| {r.strateji} | {r.seri} | {r.donem.split(' ')[0]} | {int(r.n)} | {fmt(r.win,d=1)} | {pf} | {fmt(r.ret)} | {fmt(r.mdd)} | {fmt(r.bh_ret)} | {fmt(r.bh_mdd)} | {not_} |")
    L.append("")

    L.append("## Al-ve-tut (aynı dönemler, aynı maliyet)\n")
    L.append("| Seri | Dönem | Başlangıç | Bitiş | Bar | Getiri | Maks. düşüş |\n|---|---|---|---|---|---|---|")
    for _, r in bh.iterrows():
        L.append(f"| {r.seri} | {r.donem.split(' ')[0]} | {r.bas} | {r.son} | {int(r.bar)} | {fmt(r.bh_ret)} | {fmt(r.bh_mdd)} |")
    L.append("")
    L.append("## Uyarılar\n")
    L.append("- 28 varyant × 7 seri kombinasyonunda çoklu test düzeltmesi yapılmadı; dış örneklemde PF eşiğini geçen bazı satırlar şans olabilir.")
    L.append("- Yukarıdaki geçen satırların çoğu günlük (1d) seriden; 4h satırları tabloda ayrıca bakılmalı.")
    L.append("- Bu tablolar bir strateji seçimi veya canlı kullanım önerisi değildir.\n")
    (HERE / "SONUC.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
