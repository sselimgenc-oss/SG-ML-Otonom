# Tur 1 ölçüm raporu
Üretim: 2026-12-01T05:10:26Z · kapanmış işlem n = 24 · yalnız ölçüm, bot değişmez.
**yetersiz örnek (n < 30): aşağıdaki sayılar yalnız bilgidir, sonuç çıkarılamaz.**

## 1. Basit rakip kıyası
- Bizim: n=24, toplam -2,96 R, ort -0,124 R/işlem
- Rastgele giriş (n=24, 500 sim.): ort toplam +2,78 R; bizim yüzdelik **23.4**, p=0.766 (yetersiz örnek)
  - Yan yana, eski sabit masrafla (k2: 2/5/5 bp): ort toplam +3,01 R, bizim yüzdelik 22.8, p=0.772
  - Masraf: kâğıt modeli (config kayma/komisyon); fonlama rakipte yok (k2 taşımaz), yani rakip bizden biraz ucuz.
- Al-tut (gerçek, long, eşit ağırlık, 11/11 enstrüman, 2026-11-26 → 2026-11-30, masrafsız): ort getiri %+0,1; bizim net/kasa başlangıcı %-4,6 (farklı risk büyüklüğü, doğrudan kıyas değil)
- Hep long (aynı giriş zamanları, tahmin): toplam -2,17 R, ort -0,090 R
- Hep short (aynı giriş zamanları, tahmin): toplam -0,47 R, ort -0,020 R
- Hiçbir şey yapmamak: 0 R

## 2. Gecikme / masraf dayanıklılığı
- Gerçek net: -2,96 R (n=24)
- Giriş 1_mum gecikmeli: n=24, net -1,29 R, kalan oran —; durum {'ok': 24}
- Giriş 2_mum gecikmeli: n=24, net -0,04 R, kalan oran —; durum {'ok': 19, 'kacirildi': 5}
- Masraf x1.5: net -3,69 R, kalan oran —
- Masraf x2.0: net -4,41 R, kalan oran —

## 3. Şans / kuyruk
- n=24 (yetersiz örnek), 10000 karıştırma
- Maks düşüş p5/p50/p95: %4.7 / %6.4 / %8.5; batış olasılığı (kasa <= %85): %0.00
- Blok örnekleme (ortalama blok 1.0 işlem, 10000 çekim, n=24) maks düşüş p5/p50/p95: %2.7 / %6.5 / %12.6; batış olasılığı: %1.00 (kayıp kümelenmesini korur; karıştırmayla yan yana)
- En iyi 1 işlem çıkarılırsa net: -4,59 R
- En iyi 2 işlem çıkarılırsa net: -6,18 R
- En iyi 5 işlem çıkarılırsa net: -8,74 R

## 4. Canlıya geçiş şartları (yetersiz örnek)
- **FAIL** En az 300 kapanmış işlem — n = 24
- **FAIL** Masraf sonrası net > 0 ve güven alt sınırı > 0 — net = -2.96 R; ort = -0.124 R; alt sınır = hesaplanamadı (gün sayısı 5 < 8)
- **FAIL** En az 2 rejimde pozitif (rejim başına >= 30 işlem ve gün kümeli güven alt sınırı > 0) — 0 rejim pozitif []; rejim n: trend_down=19, trend_up=2, unclear=3; alt sınır: 
- **FAIL** Rastgele giriş yüzdeliği >= 90 — yüzdelik = 23.4
- **FAIL** Masraf x1.5 altında net > 0 — net = -3.69 R
- **PASS** Monte Carlo %95 maks düşüş <= %15 (sermaye mandalı oranından türetilir: 1 - 0.85; karıştırma ve blok örneklemenin kötüsü) — p95 = %12.6 (n=24)
- **BİLGİ** Çoklu deneme: deflated Sharpe ve PBO (BİLGİ, geçme şartı değil) — DSR = 0.00 (kol sayısı 17); hesaplanamadı (5 gün < 32); n=24

## 5. Yön denetimi (yetersiz örnek)
- long: n=3, net -1,42 R
- short: n=21, net -1,55 R

## 6. Kayıp kümeleri (yetersiz örnek)
- 16 kayıp / 24 işlem, 15 küme
- GF1-UCLU@1h · trend_down · short · kripto · 12-16 UTC: 2 kayıp, -1,23 R (az örnek)
- IN1-RSI2@1h · trend_up · long · kripto · 12-16 UTC: 1 kayıp, -1,04 R (az örnek)
- T1@4h · trend_down · short · kripto · 00-04 UTC: 1 kayıp, -0,98 R (az örnek)
- IN1-KUMO@1h · trend_down · short · kripto · 16-20 UTC: 1 kayıp, -0,98 R (az örnek)
- MF1-YUTAN@1h · trend_down · short · kripto · 16-20 UTC: 1 kayıp, -0,98 R (az örnek)

## 7. Başlangıç noktasına göre en kötü düşüş (n=24) (yetersiz örnek)
- Her işlemden başlasaydık (24 başlangıç): en kötü düşüş %6,1 (başlangıç: işlem 11, 2026-11-27); medyan %5,9; en iyi %2,0; ilk işlemden başlayan %6,0

## 8. Kazanç/kayıp koşu testi (n=24) (yetersiz örnek)
- yetersiz örnek: n=24 (en az 30); test yapılmadı

## 9. Zaman dilimi × masraf (n=24) (yetersiz örnek)
- 1h: n=17, brüt -1,69 R, masraf -1,07 R, net -2,76 R, masraf/brüt — (yetersiz örnek)
- 4h: n=7, brüt +0,17 R, masraf -0,38 R, net -0,21 R, masraf/brüt %224 (yetersiz örnek)

## 10. Giriş/çıkış verimliliği (n=24, MFE/MAE olan 24) (yetersiz örnek)
- Çıkış verimi %41,6 (n=24); giriş verimi %40,2 (n=24); ort geri verme +0,67 R; kazananlarda gerçekleşen/işlem içi en iyi %66,6 (n=9)

## 11. Düşüşten toparlanma süresi (n=24) (yetersiz örnek)
- En uzun düşüş: 11 işlem, 1.4 gün (hâlâ sürüyor)
- Şu an: zirvenin altında, 11 işlem, 1.4 gündür
