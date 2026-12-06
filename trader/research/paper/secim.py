"""Paper teste girecek strateji×seri listesini üretir (secilen.csv).

Kaynak: üç test oturumunun sonuç dosyaları (kaynak/ altında, oturum dallarından aynen kopyalandı):
  MA_G = ma_test/sonuc.csv (MA oturumu, G/F/E stratejileri)
  MA_S = ma_test/sonuc_100.csv (MA oturumu, S001-S100)
  A    = kitap_test A oturumu sonuc.csv
  B    = kitap_test B oturumu sonuc.csv (yalnız sinif == B)
Ölçüt (kullanıcı seçimi): AYNI seride hem İÇ (2020-2023) hem DIŞ (2024-) dönemde n >= 30 ve PF > 1.2.
"""
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
K = HERE / "kaynak"
MIN_N, MIN_PF = 30, 1.2


def gecenler(df, id_kol, donem_ic, donem_dis):
    d = df.assign(d=df.donem.map(lambda x: "IC" if x.startswith(donem_ic) else ("DIS" if x.startswith(donem_dis) else None)))
    p = d.pivot_table(index=[id_kol, "seri"], columns="d", values=["n", "pf"], aggfunc="first")
    ok = (p["n"]["IC"] >= MIN_N) & (p["pf"]["IC"] > MIN_PF) & (p["n"]["DIS"] >= MIN_N) & (p["pf"]["DIS"] > MIN_PF)
    q = p[ok].reset_index()
    return pd.DataFrame({"id": q[id_kol], "seri": q["seri"], "ic_n": q["n"]["IC"], "ic_pf": q["pf"]["IC"],
                         "dis_n": q["n"]["DIS"], "dis_pf": q["pf"]["DIS"]})


if __name__ == "__main__":
    parca = []
    for kaynak, dosya, id_kol, ic, dis in [("MA_G", "sonuc_MA_G.csv", "strateji", "İç", "Dış"),
                                           ("MA_S", "sonuc_MA_S.csv", "no", "İç", "Dış"),
                                           ("A", "sonuc_A.csv", "id", "IC", "DIS"),
                                           ("B", "sonuc_B.csv", "id", "IC", "DIS")]:
        g = gecenler(pd.read_csv(K / dosya), id_kol, ic, dis); g.insert(0, "kaynak", kaynak); parca.append(g)
        print(kaynak, "strateji×seri", len(g), "strateji", g.id.nunique())
    s = pd.concat(parca, ignore_index=True)
    s.to_csv(HERE / "secilen.csv", index=False)
    print("toplam", len(s))
