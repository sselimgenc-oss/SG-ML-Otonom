"""Şans kontrolü: fiyata HİÇ bakmayan rastgele stratejiler aynı motordan ve aynı kapılardan geçirilir.
Kullanım: python3 kontrol_rastgele.py   ->  cikti/kontrol_rastgele.md  (oturumların çalıştırması gerekmez)

Amaç: bir ölçütün "bilgisiz" stratejilerin kaçını geçirdiğini doğrudan veriyle görmek.
Tarif (koşmadan önce sabit): 1000 strateji, tohum 20261206. Her strateji için yön {yalnız long, yalnız short, iki yön}
ve ortalama bekleme H {5, 10, 20, 40} bar sırayla atanır. Her barda 1/H olasılıkla giriş sinyali, 1/H olasılıkla çıkış sinyali
(yazı-tura; fiyattan bağımsız). Stop ve emir kuralları kitap_test/motor.py varsayılanı (2×ATR stop). Seriler: A/B testinin 5 serisi.
"""
import os, sys
import numpy as np, pandas as pd
import cekirdek as C, kos as K, karar

N, TOHUM = 1000, 20261206

if __name__ == "__main__":
    os.chdir(K.KITAP); sys.path.insert(0, str(K.KITAP))
    from motor import kos
    veri = {ad: C.veri_yukle(ad) for ad, _, _ in K.KITAP_SERI}
    satir = []
    for j in range(N):
        yon = ("long", "short", "iki")[j % 3]; H = (5, 10, 20, 40)[(j // 3) % 4]
        for si, (ad, ens, mal) in enumerate(K.KITAP_SERI):
            df = veri[ad]; idx = df.index; rng = np.random.default_rng([TOHUM, j, si])
            gir = rng.random(len(df)) < 1.0 / H; cik = rng.random(len(df)) < 1.0 / H; yuz = rng.random(len(df)) < 0.5
            lg = gir & (yuz if yon == "iki" else np.full(len(df), yon == "long")); sg = gir & ~lg if yon != "long" else np.zeros(len(df), bool)
            s = {"long_giris": pd.Series(lg, index=idx), "short_giris": pd.Series(sg, index=idx),
                 "long_cikis": pd.Series(cik, index=idx), "short_cikis": pd.Series(cik, index=idx)}
            kay, egri, pf2, mdd, sinir = {}, {}, {}, {}, {}
            for d, (b, e) in C.DONEM.items():
                kay[d], egri[d] = [], []; r = kos(df, s, mal, b, e, kayit=kay[d], egri=egri[d])
                g = np.array([k[4] for k in kay[d]], float)
                pf2[d] = C.pf_hesapla(g - 2 * mal * (C.MALIYET_KAT - 1)) if len(g) else np.nan
                mdd[d] = r["maks_dusus"]; sinir[d] = C.donem_sinir(idx, d)
            satir.append(K.satir_yaz(f"R{j:04d}-{yon}-H{H}", "RASTGELE", ad, ens, True, kay, egri, pf2, mdd, df.close.to_numpy(float), sinir))
    R = pd.DataFrame(satir); R.insert(0, "oturum", "KONTROL")
    R = karar.karar_ver(R); R["yon"] = R.id.str.split("-").str[1]
    L = ["# Şans kontrolü: rastgele stratejiler (betik çıktısı: kontrol_rastgele.py)\n",
         f"{N} rastgele strateji × {len(K.KITAP_SERI)} seri = {len(R)} satır. Sinyaller fiyattan bağımsızdır; hiçbirinde gerçek üstünlük YOKTUR.\n",
         "| Ölçüt | Geçen strateji | Geçen strateji×seri |\n|---|---|---|"]
    for ad, m in [(f"Önceki ölçüt (iki dönemde n≥{C.MIN_N}, PF>{C.MIN_PF})", R.eski_olcut), ("K1..K5 (anlamlılık hariç)", R.kalan_K5),
                  ("Aday kademesi (K1..K5 + iki dönemde p<0,05)", R.aday), ("Adil test, bütün kapılar (K1..K6)", R.gecti)]:
        L.append(f"| {ad} | {R[m].id.nunique()} | {int(m.sum())} |")
    L.append("\nÖnceki ölçütü geçen rastgele stratejilerin yön ve seri dağılımı (strateji×seri):\n")
    t = R[R.eski_olcut].groupby(["yon", "seri"]).size().unstack(fill_value=0)
    L.append(karar.tablo(["yön"] + list(t.columns), [[i] + list(map(int, r)) for i, r in t.iterrows()]) if len(t) else "yok\n")
    t2 = R.groupby("yon").apply(lambda x: pd.Series({"strateji": x.id.nunique(), "önceki ölçütü geçen": x[x.eski_olcut].id.nunique()}))
    L.append(karar.tablo(["yön", "strateji", "önceki ölçütü geçen strateji"], [[i, int(r.iloc[0]), int(r.iloc[1])] for i, r in t2.iterrows()]))
    (C.CIKTI / "kontrol_rastgele.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
