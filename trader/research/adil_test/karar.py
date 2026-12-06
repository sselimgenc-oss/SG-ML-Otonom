"""Adil test kararı. Kullanım: python3 karar.py   (cikti/olcum_*.csv dosyalarının hepsini okur)

Kapılar PLAN.md'de tanımlıdır ve cekirdek.py'deki sabit eşikleri kullanır. Çıktı (hepsi betik çıktısı, elle sayı yok):
  cikti/karar.csv     her strateji × seri satırı için K1..K6 sonuçları, aday işareti
  cikti/gecenler.csv  bütün kapıları geçen satırlar + tekil strateji grubu
  cikti/adaylar.csv   aday kademesi (K1..K5 + iki dönemde ayrı ayrı p<ALFA, çoklu test düzeltmesiz)
  cikti/RAPOR.md      huni (her kapıdan sonra kalan), geçenlerin listesi
"""
from __future__ import annotations
import glob, json, sys
import numpy as np
import pandas as pd
import cekirdek as C

KAPI = ["K1", "K2", "K3", "K4", "K5", "K6"]
ACIKLAMA = {
    "K1": "ileriye bakma yok (sinyal, veri sonundan 300 bar kesilince değişmiyor)",
    "K2": f"iç ve dış dönemde en az {C.MIN_N} işlem",
    "K3": f"iç ve dış dönemde PF > {C.MIN_PF} (önceki ölçüt K2+K3 idi)",
    "K4": f"maliyet {C.MALIYET_KAT:g} katına çıkınca iki dönemde de PF > {C.MIN_PF_STRES}",
    "K5": "piyasa yönünden arındırılmış getiri iki dönemde de > 0",
    "K6": f"arındırılmış getiri İKİ dönemde de sıfırdan anlamlı büyük; çoklu test düzeltmeli (BH, q={C.FDR_Q})",
}


def karar_ver(R: pd.DataFrame) -> pd.DataFrame:
    R = R.sort_values(["oturum", "kume", "id", "seri"], kind="stable").reset_index(drop=True)
    R["anahtar"] = R.seri + ":" + R.imza                       # aynı seride birebir aynı işlemler = tek sınama
    R["K1"] = R.nedensel.astype(bool)
    R["K2"] = (R.n_ic >= C.MIN_N) & (R.n_dis >= C.MIN_N)
    R["K3"] = (R.pf_ic > C.MIN_PF) & (R.pf_dis > C.MIN_PF)
    R["K4"] = (R.pf_stres_ic > C.MIN_PF_STRES) & (R.pf_stres_dis > C.MIN_PF_STRES)
    R["K5"] = (R.arin_toplam_ic > 0) & (R.arin_toplam_dis > 0)
    # K6: aile = K1 ve K2'yi geçen TEKİL sınamalar (kârlılığa bakılmadan seçilir).
    # Birleşik p = max(p_iç, p_dış)^2 : iki bağımsız dönemde de anlamlı olma olasılığı (sıfır hipotezi altında tekdüze).
    R["p_birlesik"] = np.fmax(R.p_arin_ic.fillna(1.0), R.p_arin_dis.fillna(1.0)) ** 2
    aile = R[R.K1 & R.K2].drop_duplicates("anahtar")
    R["K6"] = R.anahtar.isin(set(aile.anahtar[C.bh_kabul(aile.p_birlesik.to_numpy(), C.FDR_Q)]))
    R["aile"] = len(aile)
    # aday kademesi (düzeltmesiz): K1..K5 + iki dönemde ayrı ayrı p < ALFA
    R["anlamli_iki_donem"] = R.K1 & R.K2 & (R.p_arin_ic < C.ALFA) & (R.p_arin_dis < C.ALFA)
    R["aday"] = R[["K1", "K2", "K3", "K4", "K5"]].all(axis=1) & R.anlamli_iki_donem
    kum = np.ones(len(R), bool)
    for k in KAPI:
        kum &= R[k].to_numpy(); R[f"kalan_{k}"] = kum
    R["gecti"] = kum
    R["eski_olcut"] = R.K2 & R.K3
    return R


def tekil_grup(G: pd.DataFrame) -> pd.Series:
    """Geçen satırlarda, herhangi bir seride birebir aynı işlemleri üreten stratejileri tek grupta toplar (birleşim-bul)."""
    sk = (G.oturum + "|" + G.kume + "|" + G.id.astype(str)).to_numpy(); ata = {s: s for s in sk}
    def bul(x):
        while ata[x] != x: ata[x] = ata[ata[x]]; x = ata[x]
        return x
    for _, g in pd.DataFrame({"s": sk, "a": G.anahtar.to_numpy()}).groupby("a"):
        ilk = bul(g.s.iloc[0])
        for s in g.s.iloc[1:]: ata[bul(s)] = ilk
    kok = [bul(s) for s in sk]; no = {k: i + 1 for i, k in enumerate(dict.fromkeys(kok))}
    return pd.Series([no[k] for k in kok], index=G.index)


def say(R, maske):
    x = R[maske]; sid = x.oturum + "|" + x.kume + "|" + x.id.astype(str)
    return len(x), sid.nunique()


def tablo(bas, satirlar):
    return "| " + " | ".join(bas) + " |\n|" + "---|" * len(bas) + "\n" + "".join("| " + " | ".join(map(str, s)) + " |\n" for s in satirlar)


def liste(G):
    g2 = G.sort_values(["grup", "oturum", "id", "seri"])
    return tablo(["Grup", "Oturum", "Strateji", "Seri", "İç n", "İç PF", "İç p", "Dış n", "Dış PF", "Dış p", "Dış getiri", "Dış maks. düşüş"],
                 [[r.grup, r.oturum, r.id, r.seri, int(r.n_ic), f"{r.pf_ic:.2f}", f"{r.p_arin_ic:.2g}", int(r.n_dis), f"{r.pf_dis:.2f}",
                   f"{r.p_arin_dis:.2g}", f"{r.getiri_dis:.1%}", f"{r.maks_dusus_dis:.1%}"] for r in g2.itertuples()])


if __name__ == "__main__":
    dosyalar = sorted(glob.glob(str(C.CIKTI / "olcum_*.csv")))
    if not dosyalar: raise SystemExit("cikti/olcum_*.csv yok; önce kos.py")
    R = karar_ver(pd.concat([pd.read_csv(d, dtype={"id": str}) for d in dosyalar], ignore_index=True))
    oturumlar = list(dict.fromkeys(R.oturum))
    kol = ["oturum", "kume", "id", "seri", "enstruman", "grup", "n_ic", "pf_ic", "pf_stres_ic", "arin_toplam_ic", "p_arin_ic",
           "n_dis", "pf_dis", "pf_stres_dis", "arin_toplam_dis", "p_arin_dis", "p_birlesik", "getiri_ic", "getiri_dis", "maks_dusus_ic",
           "maks_dusus_dis", "piyasada_ic", "piyasada_dis", "long_pay_ic", "long_pay_dis", "imza"]
    G, A = R[R.gecti].copy(), R[R.aday].copy()
    for X, ad in ((G, "gecenler.csv"), (A, "adaylar.csv")):
        X["grup"] = tekil_grup(X) if len(X) else pd.Series(dtype=int)
        X[kol].sort_values(["grup", "oturum", "id", "seri"]).to_csv(C.CIKTI / ad, index=False, float_format="%.10g")
    R.drop(columns=["anahtar"]).to_csv(C.CIKTI / "karar.csv", index=False, float_format="%.10g")

    m = int(R.aile.iloc[0]); fam = R[R.K1 & R.K2].drop_duplicates("anahtar")
    v_iki = int(R[R.anlamli_iki_donem].anahtar.nunique()); bek = m * C.ALFA ** 2
    L = ["# Adil test raporu (betik çıktısı: karar.py)\n",
         f"Okunan dosyalar: {', '.join(d.split('/')[-1] for d in dosyalar)}. Oturumlar: {', '.join(oturumlar)}.",
         "Kapıların tanımı ve gerekçesi: `PLAN.md`. Sayım birimi: strateji (kaç seride geçerse geçsin 1 sayılır).\n",
         "## Huni: her kapıdan sonra kalan (kapılar sırayla, birikimli)\n"]
    bas = ["Kapı", "Koşul"] + [f"{o} strateji" for o in oturumlar] + ["Toplam strateji", "Toplam strateji×seri"]
    sat = [["-", "sınanan"] + [say(R, R.oturum == o)[1] for o in oturumlar] + [say(R, R.index >= 0)[1], len(R)]]
    for k in KAPI:
        mk = R[f"kalan_{k}"]
        sat.append([k, ACIKLAMA[k]] + [say(R, mk & (R.oturum == o))[1] for o in oturumlar] + [say(R, mk)[1], int(mk.sum())])
    L.append(tablo(bas, sat))
    es = say(R, R.eski_olcut)
    L += [f"- Önceki ölçüt (yalnız K2+K3: aynı seride iki dönemde n≥{C.MIN_N} ve PF>{C.MIN_PF}) bu veriyle: **{es[1]} strateji**, {es[0]} strateji×seri.",
          f"- K6 ailesi (K1+K2'yi geçen, birebir aynı işlemler teke indirilmiş strateji×seri sınaması): {m}.",
          f"- Nedensellik denetimini (K1) geçemeyen: {say(R, ~R.K1)[1]} strateji, {int((~R.K1).sum())} strateji×seri.\n",
          "## Sonuç\n",
          f"**Bütün kapıları geçen: {say(R, R.gecti)[1]} strateji** ({len(G)} strateji×seri). "
          f"Birebir aynı işlemleri üretenler tek sayılınca: **{G.grup.nunique() if len(G) else 0} tekil strateji**. "
          f"Bu kademede geçenlerin şansla geçmiş olma payı beklenen değerde en çok %{C.FDR_Q*100:.0f}'dur (BH).\n"]
    if len(G): L += ["### Geçenler (grup = birebir aynı işlemleri üretenler)\n", liste(G)]
    L += ["## Aday kademesi (çoklu test düzeltmesi YOK; kanıt değil, izleme listesi)\n",
          f"Koşul: K1..K5 ve arındırılmış getiri iki dönemde AYRI AYRI p < {C.ALFA}. "
          f"**{say(R, R.aday)[1]} strateji** ({len(A)} strateji×seri), {A.grup.nunique() if len(A) else 0} tekil strateji.",
          f"Şans ölçüsü: ailedeki {m} sınamadan, hiçbirinde gerçek üstünlük olmasa bile, iki dönemde birden p < {C.ALFA} çıkması beklenen sayı "
          f"{m} × {C.ALFA}² = {bek:.1f}. Gözlenen (K3..K5'e bakılmadan, tekil sınama): {v_iki}. "
          + (f"Buna göre iki dönemde anlamlı çıkanların kabaca %{min(1.0, bek / v_iki) * 100:.0f}'i şans olabilir.\n" if v_iki else "\n")]
    if len(A): L += ["### Adaylar\n", liste(A)]
    L += ["## Sınırlar\n",
          "- Dış dönem (2024-) önceki seçimde görülmüştü; gerçek ileri test paper dönemidir. Bu rapor canlı kullanım önerisi değildir.",
          "- p-değerleri bar log getirilerinde tek yönlü t-sınamasıdır; barlar arası bağımlılık ve oynaklık kümelenmesi modellenmedi.",
          "- Stratejilerin çoğu aynı seride birbirine benzer (ilişkili) sonuç üretir: geçenler birlikte geçer, birlikte kalır. BH pozitif bağımlılıkta geçerlidir ama gerçekleşen şans payı oynaktır.",
          "- Tekil sayım yalnız BİREBİR aynı işlemleri birleştirir; çok benzer stratejiler ayrı sayılır.",
          "- Kaldıraç, fonlama, vade kaydırma ve likidite modellenmedi (önceki testlerle aynı)."]
    (C.CIKTI / "RAPOR.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print("Yazıldı: cikti/karar.csv, cikti/gecenler.csv, cikti/adaylar.csv, cikti/RAPOR.md")
