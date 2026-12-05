import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from saglamlik.ortak import *
from saglamlik import senaryo
KEY = ["kod", "tf", "sinif"]
rd = lambda n: pd.read_csv(f"{OUT}/{n}.csv")

def liste_ve_huni():
    C = rd("T1_config"); D = C[KEY + ["G0", "T1_IS", "gecti"]].rename(columns={"gecti": "T1_OOS_hepsi"})
    D["T1_OOS"] = C.T1_OOS
    D = D.drop(columns="T1_OOS_hepsi"); D["T1"] = C.gecti
    for nm, f, col in (("T2", "T2_config", "gecti"), ("T4", "T4_config", "gecti"), ("T3H", "T3_config", "T3H"), ("T3S", "T3_config", "T3S"),
                       ("T8", "T8_config", "gecti"), ("T7", "T7_config", "gecti"), ("T5", "T5_config", "gecti"), ("T6", "T6_config", "gecti")):
        t = rd(f)[KEY + [col]].rename(columns={col: nm}); D = D.merge(t, on=KEY, how="left")
    D = D.rename(columns={"T1": "T1_gecti"})
    hard = [("G0", "G0"), ("T1", "T1_gecti"), ("T2", "T2"), ("T4", "T4"), ("T3H", "T3H"), ("T8", "T8"), ("T5", "T5"), ("T6", "T6")]
    el = []; liste = []
    for _, r in D.iterrows():
        e = ""
        for ad, col in hard:
            if r[col] is not True and r[col] != True: e = ad; break
        el.append(e)
        if e == "":
            s = [r["T3S"], r["T7"]]; nf = sum(1 for x in s if x != True)
            liste.append("A" if nf == 0 else ("B" if nf == 1 else "red"))
        else: liste.append("red" if e else "")
    D["elendigi_adim"] = el; D["liste"] = liste
    D = D.rename(columns={"T1_gecti": "T1"})
    D[["kod", "tf", "sinif", "G0", "T1_IS", "T1_OOS", "T2", "T4", "T3H", "T3S", "T8", "T7", "T5", "T6", "liste", "elendigi_adim"]].to_csv(f"{OUT}/HUNI_detay.csv", index=False)
    D["T1"] = D["T1"].astype(bool)
    n0 = len(D); rows = []; alive = D.G0.astype(bool)
    rows.append(("G0", n0, int(D.G0.sum()), n0 - int(D.G0.sum())))
    steps = [("T1 (IS secim + OOS onay)", "T1"), ("T2 (BH; aile m=%d T1_IS configleri, giren = T1 gecenler)" % int(D.T1_IS.sum()), "T2"), ("T4", "T4"),
             ("T3-H", "T3H"), ("T8", "T8"), ("T5", "T5"), ("T6", "T6")]
    for ad, col in steps:
        g = int(alive.sum()); alive = alive & (D[col] == True); rows.append((ad, g, int(alive.sum()), g - int(alive.sum())))
    soft = D[alive]
    rows.append(("T3-S (yumusak, elemez)", len(soft), int((soft.T3S == True).sum()), 0))
    rows.append(("T7 (yumusak, elemez)", len(soft), int((soft.T7 == True).sum()), 0))
    rows.append(("A listesi", len(soft), int((D.liste == "A").sum()), 0)); rows.append(("B listesi", len(soft), int((D.liste == "B").sum()), 0))
    H = pd.DataFrame(rows, columns=["adim", "giren", "gecen", "elenen"]); H.to_csv(f"{OUT}/HUNI.csv", index=False)
    # kisa liste
    K = D[D.liste.isin(["A", "B"])][KEY + ["liste"]]
    t4 = rd("T4_config")[KEY + ["PF_S2_OOS", "PF_S0", "PF_S1", "PF_S2", "ort_S2", "n_FULL", "kirilma_maliyeti", "fon_top"]]
    K = K.merge(t4, on=KEY).merge(rd("T3_config")[KEY + ["T3S", "medyan_maruz", "oran_MAR_ustun", "tek_yon"]], on=KEY).merge(
        rd("T8_config")[KEY + ["pay_en_iyi_sembol", "pay_en_iyi_yil"]], on=KEY).merge(rd("T7_config")[KEY + ["gecti"]].rename(columns={"gecti": "T7"}), on=KEY).merge(
        rd("T5_config")[KEY + ["PF_0", "medyan_PF_v", "min_PF_v_10"]], on=KEY).merge(rd("T6_config")[KEY + ["DD95", "P_zarar", "DD_gercek"]], on=KEY)
    K = K.merge(rd("T1_config")[KEY + ["PF_IS", "PF_OOS", "ort_OOS"]], on=KEY).sort_values(["liste", "PF_S2_OOS"], ascending=[True, False])
    K.round(4).to_csv(f"{OUT}/KISA_LISTE.csv", index=False)
    return D, H, K

def metr_seri(G):
    G = G.dropna(); n = len(G); eq = (1 + G).cumprod()
    yil = n / 365.0
    cagr = eq.iloc[-1] ** (1 / yil) - 1 if eq.iloc[-1] > 0 else -1.0
    vol = G.std() * np.sqrt(365); sh = G.mean() / G.std() * np.sqrt(365) if G.std() > 0 else 0.0
    dd = float((1 - eq / eq.cummax().clip(lower=1.0) ).max()) if False else float((1 - eq / np.maximum.accumulate(np.r_[1.0, eq.values])[1:]).max())
    ay = (1 + G).groupby([G.index.year, G.index.month]).prod() - 1
    return dict(CAGR=cagr, vol=vol, sharpe=sh, maxDD=dd, MAR=(cagr / dd if dd > 0 else 99.0), en_kotu_ay=float(ay.min())), G

def t9(K):
    A = K[K.liste == "A"].sort_values("PF_S2_OOS", ascending=False)
    cal = pd.date_range("2020-01-01", "2026-12-01", freq="D", tz="UTC")
    if len(A) == 0:
        pd.DataFrame().to_csv(f"{OUT}/T9_portfoy.csv"); return A, None
    Gs = {}
    for kod, tf, sinif, *_ in A[KEY].itertuples(index=False):
        L = []
        for s in SEMBOLLER[sinif]:
            e = pd.read_parquet(senaryo.yol("eq", "S2", kod, s, tf))["eq"]; e.index = pd.DatetimeIndex(e.index).tz_convert("UTC") if e.index.tz else pd.DatetimeIndex(e.index).tz_localize("UTC")
            e = e.reindex(cal.union(e.index)).ffill().reindex(cal)
            prev = e.shift(1); first = e.first_valid_index(); prev.loc[first] = 1.0
            L.append(e / prev - 1)
        Gs[f"{kod}|{tf}|{sinif}"] = pd.concat(L, axis=1).mean(axis=1, skipna=True)
    G = pd.DataFrame(Gs)
    acc = []; uy = []
    for c in G.columns:
        mx = max([G[c].corr(G[a]) for a in acc], default=np.nan)
        ok = len(acc) < 10 and (len(acc) == 0 or mx <= 0.70)
        if ok: acc.append(c)
        kod, tf, sinif = c.split("|"); mm = metr_seri(G[c])[0]
        uy.append(dict(kod=kod, tf=tf, sinif=sinif, PF_OOS_S2=float(A[(A.kod == kod) & (A.tf == tf)].PF_S2_OOS.iloc[0]), kabul=ok,
                       ret_sebebi="" if ok else ("kor>0.70" if len(acc) < 10 else "K>10"), max_korelasyon=mx, CAGR=mm["CAGR"], maxDD=mm["maxDD"], sharpe=mm["sharpe"]))
    P = G[acc].mean(axis=1, skipna=True); G["PORTFOY"] = P
    K_ = len(acc); kor = G[acc].corr(); ok_ = (kor.values[np.triu_indices(K_, 1)].mean() if K_ >= 2 else np.nan)
    rows = []
    for donem, ser in (("FULL", P), ("OOS", P[P.index >= pd.Timestamp("2024-01-01", tz="UTC")])):
        m, _ = metr_seri(ser); r = dict(donem=donem, K=K_, **m, ort_korelasyon=ok_)
        yr = (1 + ser).groupby(ser.index.year).prod() - 1
        for y in range(2020, 2027): r[f"y{y}"] = yr.get(y, np.nan)
        rows.append(r)
    nd = []
    o = rows[1]
    if not o["sharpe"] >= 1.0: nd.append("F1")
    if not o["maxDD"] <= 0.25: nd.append("F2")
    if not all(o[f"y{y}"] >= -0.05 for y in (2024, 2025, 2026)): nd.append("F3")
    if K_ >= 2 and not ok_ <= 0.50: nd.append("F4")
    for r in rows: r["gecti"] = not nd; r["neden"] = ";".join(nd)
    pd.DataFrame(rows).round(4).to_csv(f"{OUT}/T9_portfoy.csv", index=False)
    pd.DataFrame(uy).round(4).to_csv(f"{OUT}/T9_uyeler.csv", index=False)
    kor.round(4).to_csv(f"{OUT}/T9_korelasyon.csv"); G.to_parquet(f"{OUT}/T9_gunluk.parquet")
    return A, (K_, not nd, nd, acc, rows)

def t10(K, res):
    L1 = "# T10 paper-forward plani\n\nStatu: TEST_PROTOKOL.md sec. T10. Hicbir esik degistirilmedi.\n\n"
    if res is None or not res[1]:
        L1 += "## Karar\nT9 go/no-go GECMEDI veya A listesi bos: paper'a gidecek config YOK.\n" + (f"Basarisiz kurallar: {res[2]}\n" if res else "")
        uyeler = []
    else:
        L1 += "## Karar\nT9 go/no-go gecti (tek config, K=1; F4 uygulanmaz).\n"; uyeler = res[3]
    L1 += "\n## Kimler\n"
    for u in uyeler:
        kod, tf, sinif = u.split("|")
        L1 += f"- {kod} tf={tf} sinif={sinif}: sinifin tum sembolleri (kripto: 20 Binance USDT-M surekli kontrat). Kripto oldugu icin beklemede degil.\n"
    L1 += """
Strateji kodu ve parametreler T1-T9 icin kullanilan commit'te dondurulur; her degisiklik saati sifirlar. B listesi paper'a gitmez (sahip varsayilani).

## Boyutlandirma
Her config 1/K paper sermaye; config icinde her sembol 1/A_sinif (kripto 20); her birim = o dilimin 1/max_birim'i (motorla ayni, max_birim=3 bu config icin). 1x'ten fazla kaldirac yok.

## Kayit semasi (append-only; T10_log_semasi.csv)
- signal: ts_bar_kapanis, kod, sembol, tf, yon, giris_tipi, seviye, stop, hedef, sinyal_fiyati
- fill: ts_dolum, dolum_fiyati, birim_no, nominal, komisyon
- exit: ts_cikis, cikis_fiyati, cikis_sebebi (stop|hedef|sinyal|ters), komisyon, fonlama_toplam, net_getiri
- daily: gun, config, ozkaynak, acik_pozisyon_sayisi, portfoy_ozkaynak
- shadow backtest (gunde bir kez, taze veri, S2 ayarlari, paper donemi): kod, sembol, tf, yon, giris_bar, bt_giris, bt_cikis, bt_getiri, kayma_giris = yon*(dolum-bt_giris)/bt_giris, kayma_cikis
- eksik/fazla islemler: backtest eslesmesi olmayan paper islemleri ve paper eslesmesi olmayan backtest islemleri

## Sure
En az 90 takvim gunu VE portfoy genelinde >=100 kapanmis islem. Kesin ust sinir 180 gun (180. gunde eldekiyle karar). Config bireysel olarak >=30 kapanmis islemden sonra degerlendirilir.

## Basari olcutleri (hepsi saglanmali)
- L1 uygulama sadakati: eslesen / max(paper, backtest islem sayisi) >= 0.90
- L2 maliyet: taraf basina ortalama gerceklesen toplam maliyet (komisyon + |olumsuz kayma|) <= 0.0015
- L3 sonuc: portfoy paper net getiri >= 0 VE paper PF >= 1.00
- L4 tutarlilik: paper final ozkaynak >= uye configlerin S2 OOS islemlerinin T6-(b) tarzi bootstrap'inin %5'lik dilimi (paper donemindeki islem sayisinda; M=5000, test_no=6, key="PORTFOY")
- L5 dusus: portfoy paper max DD <= 0.15

## Durdurma anahtarlari
- portfoy paper DD > 0.20 -> her sey durur
- >=30 kapanmis islemli config'in kumulatif paper getirisi kendi bootstrap'inin %1'lik diliminin altinda -> yalniz o config durur (sermayesi atil, yeniden agirliklandirma yok)
- ilk 50 islemden sonra L1 eslesme orani < 0.70 -> dur, botu duzelt, saat sifirlanir

## Sonrasi
L1-L5 hepsi gecerse gercek para adayi (ayri sahip karari). Biri bile basarisizsa gercek para yok; sonuclar oldugu gibi raporlanir.
"""
    open(f"{OUT}/T10_plan.md", "w").write(L1)
    cols = "ts_bar_kapanis,kod,sembol,tf,yon,giris_tipi,seviye,stop,hedef,sinyal_fiyati,ts_dolum,dolum_fiyati,birim_no,nominal,komisyon,ts_cikis,cikis_fiyati,cikis_sebebi,fonlama_toplam,net_getiri,olay"
    open(f"{OUT}/T10_log_semasi.csv", "w").write(cols + "\n")

def rapor(D, H, K, res):
    md = lambda df: df.round(4).to_markdown(index=False) if len(df) else "(bos)"
    o = ["# RAPOR (TEST_PROTOKOL, kurallar disinda yorum yok)\n", "## Huni\n", md(H), "\n## A ve B listeleri\n"]
    o.append("A:\n" + md(K[K.liste == "A"])); o.append("\nB:\n" + md(K[K.liste == "B"]))
    o.append("\n## Her adimda elenenler\n")
    C1 = rd("T1_config"); nd = C1[~C1.gecti & C1.G0].neden.str.split(";").explode().value_counts()
    o.append("T1: elenen config sayisi %d; kural basina (bir config birden fazla kural kacirabilir; IS elemesi OOS kurallarini degerlendirmez):\n" % int((~C1.gecti).sum()) + md(nd.rename_axis("kural").reset_index(name="adet")))
    o.append("\nT1_IS gecip T1_OOS kalan: %d config\n" % int((C1.T1_IS & ~C1.T1_OOS).sum()))
    T2 = rd("T2_config").merge(C1[KEY + ["gecti"]].rename(columns={"gecti": "T1"}), on=KEY)
    o.append("T2: T1 gecenlerden elenen (q>0.10):\n" + md(T2[T2.T1 & ~T2.gecti][KEY + ["ort_gercek", "p", "q"]]))
    o.append("\nT2: T1_IS gecip T1 OOS'ta kalan ama q<=0.10 olan (bilgi): " + md(T2[~T2.T1 & T2.gecti][KEY + ["q"]]))
    for nm, f in (("T4", "T4_config"), ("T3-H", "T3_config"), ("T8", "T8_config"), ("T5", "T5_config"), ("T6", "T6_config")):
        t = rd(f); col = "T3H" if nm == "T3-H" else "gecti"
        o.append(f"\n{nm}: elenen\n" + md(t[~t[col]][KEY + ["neden"]]) if "neden" in t else "")
    o.append("\n## T5_eslenmeyen\n" + md(rd("T5_eslenmeyen")))
    o.append("\n## Fonlama kapsami\n" + md(rd("fonlama_kapsam")))
    o.append("\n## T9 portfoy\n")
    o.append(md(rd("T9_portfoy")) if res else "A listesi bos.")
    if res and res[0] < 2: o.append("\nA listesinde 1 config: portfoy yok (K=1; tek config tek basina portfoy olarak raporlandi).")
    o.append("\n## T3 / T7 yumusak testler\n" + md(rd("T3_config")) + "\n" + md(rd("T7_config")))
    open(f"{OUT}/RAPOR.md", "w").write("\n".join(o))

if __name__ == "__main__":
    D, H, K = liste_ve_huni(); A, res = t9(K); t10(K, res); rapor(D, H, K, res)
    print(H.to_string()); print(K.round(3).T.to_string())
    print(pd.read_csv(f"{OUT}/T9_portfoy.csv").round(3).T.to_string())
