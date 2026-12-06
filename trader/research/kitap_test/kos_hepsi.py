"""Tüm stratejileri koşturur: python3 kos_hepsi.py
Seriler: BTC 1d + 4h, XAU/SPX/PETROL 1d. Dönemler: İÇ 2020-01-01..2023-12-31, DIŞ 2024-01-01..veri sonu.
Çıktı: sonuc.csv, kodlanmadi.csv, SONUC.md (hepsi betik çıktısı; elle sayı yok)."""
import sys, glob, json, importlib.util, traceback
import numpy as np, pandas as pd
sys.path.insert(0, ".")
from motor import kos, MALIYET

def md(t):
    t = t.reset_index() if not isinstance(t.index, pd.RangeIndex) else t
    c = list(t.columns); return "| " + " | ".join(map(str, c)) + " |\n|" + "---|" * len(c) + "\n" + "".join("| " + " | ".join(f"{x:.3f}" if isinstance(x, float) else str(x) for x in r) + " |\n" for r in t.itertuples(index=False))
SERI = [("BTC", "1d"), ("BTC", "4h"), ("XAU", "1d"), ("SPX", "1d"), ("PETROL", "1d")]
DONEM = {"IC": ("2020-01-01", "2024-01-01"), "DIS": ("2024-01-01", "2100-01-01")}
veri = {f"{a}_{t}": pd.read_csv(f"data/{a}_{t}.csv", index_col=0, parse_dates=True) for a, t in SERI}
kaynak = json.load(open("data/kaynak.json"))
satir, kod_yok, hata = [], [], []
for yol in sorted(glob.glob("stratejiler/[ab]*.py")):
    spec = importlib.util.spec_from_file_location(yol, yol); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    sinif = "A" if "/a" in yol else "B"
    for k, v in m.KODLANMADI.items(): kod_yok.append({"id": k, "sinif": sinif, "neden": v})
    for k, f in m.STRATEJILER.items():
        for (a, t) in SERI:
            df = veri[f"{a}_{t}"]
            try: s = f(df.copy())
            except Exception as e: hata.append({"id": k, "seri": f"{a}_{t}", "hata": repr(e)[:150]}); continue
            for d, (b, e) in DONEM.items():
                r = kos(df, s, MALIYET[a], b, e)
                satir.append({"id": k, "sinif": sinif, "seri": f"{a}_{t}", "donem": d, **r})
R = pd.DataFrame(satir); R.to_csv("sonuc.csv", index=False)
pd.DataFrame(kod_yok).to_csv("kodlanmadi.csv", index=False); pd.DataFrame(hata).to_csv("hatalar.csv", index=False)
# al-ve-tut
bh = []
for (a, t) in SERI:
    df = veri[f"{a}_{t}"]
    for d, (b, e) in DONEM.items():
        x = df.close[(df.index >= pd.Timestamp(b, tz="UTC")) & (df.index < pd.Timestamp(e, tz="UTC"))]
        bh.append({"seri": f"{a}_{t}", "donem": d, "al_tut_getiri": round(float(x.iloc[-1] / x.iloc[0] - 1), 4)})
BH = pd.DataFrame(bh)
D = R[R.donem == "DIS"].copy(); I = R[R.donem == "IC"].copy()
gec = D[(D.n >= 30) & (D.pf > 1.2)]
ozet = gec.groupby("id").agg(seri_sayisi=("seri", "nunique"), seriler=("seri", lambda x: ", ".join(sorted(x)))).reset_index()
ozet = ozet.merge(R[["id", "sinif"]].drop_duplicates(), on="id").sort_values("seri_sayisi", ascending=False)
ic_ok = I[(I.n >= 30) & (I.pf > 1.2)][["id", "seri"]]
ikisi = gec.merge(ic_ok, on=["id", "seri"])
with open("SONUC.md", "w") as f:
    f.write("# Kitap stratejileri geri testi (betik çıktısı)\n\n## Veri\n\n| seri | kaynak | ilk | son | bar |\n|---|---|---|---|---|\n")
    for k, v in kaynak.items(): f.write(f"| {k} | {v['kaynak']} | {v['ilk'][:10]} | {v['son'][:10]} | {v['bar']} |\n")
    f.write("\nKurallar: motor.py başındaki açıklama. Maliyet taraf başına: " + ", ".join(f"{k} {v:.2%}" for k, v in MALIYET.items()) + ". İÇ = 2020-2023, DIŞ = 2024-veri sonu.\n")
    nk = R.id.nunique()
    f.write(f"\n## Sayılar\n\n- Kodlanan strateji: {nk} (A: {R[R.sinif=='A'].id.nunique()}, B: {R[R.sinif=='B'].id.nunique()})\n- Kodlanmayan: {len(kod_yok)} (`kodlanmadi.csv`)\n- Çalışırken hata veren strateji×seri: {len(hata)} (`hatalar.csv`)\n")
    f.write(f"- DIŞ dönemde ≥30 işlem ve PF>1,2 olan strateji×seri: {len(gec)}; en az bir seride geçen strateji: {gec.id.nunique()}\n")
    f.write(f"- Aynı seride hem İÇ hem DIŞ dönemde ≥30 işlem ve PF>1,2: {len(ikisi)} strateji×seri, {ikisi.id.nunique()} strateji\n")
    f.write(f"- UYARI: {nk} strateji × 5 seri denendi; çoklu test düzeltmesi yapılmadı. Bu kadar denemede bir kısmının şansla geçmesi beklenir.\n")
    f.write("\n## Al-ve-tut\n\n" + md(BH) + "\n")
    f.write("\n## DIŞ dönemde geçen seri sayısına göre (≥30 işlem, PF>1,2), ilk 50\n\n" + md(ozet.head(50)) + "\n")
    f.write("\n## Hem İÇ hem DIŞ dönemde geçenler\n\n" + (md(ikisi.sort_values("pf", ascending=False).head(50)) if len(ikisi) else "yok") + "\n")
    f.write("\n## Kodlanmama nedenleri\n\n" + (md(pd.DataFrame(kod_yok).neden.str.split(":").str[0].value_counts().to_frame()) if kod_yok else "yok") + "\n")
print("bitti", nk, "strateji", len(R), "satır")
