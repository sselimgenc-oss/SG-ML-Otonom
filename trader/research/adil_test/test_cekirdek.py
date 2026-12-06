"""Çekirdek denetimleri: python3 -m unittest -v test_cekirdek   (bu dizinde)"""
import os, sys, unittest
import numpy as np, pandas as pd
import cekirdek as C, kos as K, karar

os.chdir(K.KITAP); sys.path.insert(0, str(K.KITAP))
from motor import kos as motor_kos


def olc(df, s, mal=0.0007):
    kay, egri, pf2, mdd, sinir = {}, {}, {}, {}, {}
    for d, (b, e) in C.DONEM.items():
        kay[d], egri[d] = [], []; r = motor_kos(df, s, mal, b, e, kayit=kay[d], egri=egri[d])
        pf2[d] = np.nan; mdd[d] = r["maks_dusus"]; sinir[d] = C.donem_sinir(df.index, d)
    return K.satir_yaz("x", "T", "BTC_1d", "BTC", True, kay, egri, pf2, mdd, df.close.to_numpy(float), sinir), kay, egri


class T(unittest.TestCase):
    def test_t_dagilimi(self):          # bilinen tablo değerleri
        self.assertAlmostEqual(C.t_ust_kuyruk(2.045, 29), 0.025, places=4)
        self.assertAlmostEqual(C.t_ust_kuyruk(12.706, 1), 0.025, places=4)
        self.assertAlmostEqual(C.t_ust_kuyruk(1.6449, 10**6), 0.05, places=4)
        self.assertAlmostEqual(C.t_ust_kuyruk(-2.045, 29), 0.975, places=4)

    def test_bh(self):
        self.assertEqual(C.bh_kabul([0.001, 0.02, 0.03, 0.5, np.nan], 0.1).tolist(), [True, True, True, False, False])
        self.assertFalse(C.bh_kabul([0.06, 0.2, 0.9], 0.1).any())

    def test_egri_ve_islemler_tutarli(self):   # bar log getirilerinin toplamı = işlemlerin bileşik getirisi
        df = C.veri_yukle("BTC_1d"); c = df.close
        s = {"long_giris": (c > c.rolling(20).mean()) & (c.shift(1) <= c.rolling(20).mean().shift(1)),
             "short_giris": (c < c.rolling(20).mean()) & (c.shift(1) >= c.rolling(20).mean().shift(1))}
        r, kay, egri = olc(df, s)
        for d in ("IC", "DIS"):
            self.assertAlmostEqual(np.log(egri[d][-1]), np.log1p(r[f"getiri_{d.lower()}"]), places=9)
            self.assertEqual(len(egri[d]), r[f"bar_{d.lower()}"])

    def test_al_tut_puan_almaz(self):   # hep long duran strateji: arındırılmış getiri ~ yalnız maliyet kadar eksi
        df = C.veri_yukle("BTC_1d")
        s = {"long_giris": pd.Series(True, index=df.index), "stop_atr": 1e9}
        r, _, _ = olc(df, s)
        self.assertGreater(r["getiri_ic"], 1.0)                 # ham getiri büyük (BTC 2020-2023)
        self.assertLess(abs(r["arin_toplam_ic"]), 0.02)         # arındırılınca sıfıra yakın
        self.assertGreater(r["p_arin_ic"], 0.4)

    def test_gercek_ustunluk_gecer(self):   # geleceği gören (hileli) strateji kapılardan geçmeli: sınama kör değil
        df = C.veri_yukle("BTC_1d"); ileri = df.close.shift(-5) / df.close - 1
        s = {"long_giris": ileri > 0.03, "short_giris": ileri < -0.03, "long_cikis": ileri < 0, "short_cikis": ileri > 0}
        r, _, _ = olc(df, s); r["pf_stres_ic"] = r["pf_stres_dis"] = 9.0
        R = karar.karar_ver(pd.DataFrame([r]).assign(oturum="T"))
        self.assertTrue(bool(R.gecti.iloc[0]))


if __name__ == "__main__":
    unittest.main()
