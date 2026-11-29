# Tur 1 ölçüm raporu
Üretim: 2026-11-29T05:10:55Z · kapanmış işlem n = 11 · yalnız ölçüm, bot değişmez.
**yetersiz örnek (n < 30): aşağıdaki sayılar yalnız bilgidir, sonuç çıkarılamaz.**

## 1. Basit rakip kıyası
- Bizim: n=11, toplam +0,47 R, ort +0,043 R/işlem
- Rastgele giriş (n=11, 500 sim.): ort toplam +6,41 R; bizim yüzdelik **18.2**, p=0.818 (yetersiz örnek)
  - Yan yana, eski sabit masrafla (k2: 2/5/5 bp): ort toplam +6,45 R, bizim yüzdelik 18.2, p=0.818
  - Masraf: kâğıt modeli (config kayma/komisyon); fonlama rakipte yok (k2 taşımaz), yani rakip bizden biraz ucuz.
- Al-tut (gerçek, long, eşit ağırlık, 6/6 enstrüman, 2026-11-26 → 2026-11-28, masrafsız): ort getiri %-1,8; bizim net/kasa başlangıcı %+0,8 (farklı risk büyüklüğü, doğrudan kıyas değil)
- Hep long (aynı giriş zamanları, tahmin): toplam -2,37 R, ort -0,215 R
- Hep short (aynı giriş zamanları, tahmin): toplam +2,40 R, ort +0,218 R
- Hiçbir şey yapmamak: 0 R

## 2. Gecikme / masraf dayanıklılığı
- Gerçek net: +0,47 R (n=11)
- Giriş 1_mum gecikmeli: n=11, net +1,91 R, kalan oran +4,02; durum {'ok': 11}
- Giriş 2_mum gecikmeli: n=11, net +2,42 R, kalan oran +5,10; durum {'ok': 7, 'kacirildi': 4}
- Masraf x1.5: net +0,07 R, kalan oran +0,15
- Masraf x2.0: net -0,34 R, kalan oran -0,71

## 3. Şans / kuyruk
- n=11 (yetersiz örnek), 10000 karıştırma
- Maks düşüş p5/p50/p95: %1.6 / %2.5 / %3.8; batış olasılığı (kasa <= %85): %0.00
- Blok örnekleme (ortalama blok 1.0 işlem, 10000 çekim, n=11) maks düşüş p5/p50/p95: %1.0 / %2.5 / %5.6; batış olasılığı: %0.00 (kayıp kümelenmesini korur; karıştırmayla yan yana)
- En iyi 1 işlem çıkarılırsa net: -1,15 R
- En iyi 2 işlem çıkarılırsa net: -2,74 R
- En iyi 5 işlem çıkarılırsa net: -5,04 R

## 4. Canlıya geçiş şartları (yetersiz örnek)
- **FAIL** En az 300 kapanmış işlem — n = 11
- **FAIL** Masraf sonrası net > 0 ve güven alt sınırı > 0 — net = +0.47 R; ort = +0.043 R; alt sınır = hesaplanamadı (gün sayısı 3 < 8)
- **FAIL** En az 2 rejimde pozitif (rejim başına >= 30 işlem ve gün kümeli güven alt sınırı > 0) — 0 rejim pozitif []; rejim n: trend_down=10, trend_up=1; alt sınır: 
- **FAIL** Rastgele giriş yüzdeliği >= 90 — yüzdelik = 18.2
- **PASS** Masraf x1.5 altında net > 0 — net = +0.07 R
- **PASS** Monte Carlo %95 maks düşüş <= %15 (sermaye mandalı oranından türetilir: 1 - 0.85; karıştırma ve blok örneklemenin kötüsü) — p95 = %5.6 (n=11)
- **BİLGİ** Çoklu deneme: deflated Sharpe ve PBO (BİLGİ, geçme şartı değil) — DSR = 0.00 (kol sayısı 9); hesaplanamadı (3 gün < 32); n=11

## 5. Yön denetimi (yetersiz örnek)
- long: n=1, net -1,04 R
- short: n=10, net +1,51 R

## 6. Kayıp kümeleri (yetersiz örnek)
- 6 kayıp / 11 işlem, 6 küme
- IN1-RSI2@1h · trend_up · long · kripto · 12-16 UTC: 1 kayıp, -1,04 R (az örnek)
- T1@4h · trend_down · short · kripto · 00-04 UTC: 1 kayıp, -0,98 R (az örnek)
- PA2-ONCEKI@1h · trend_down · short · kripto · 04-08 UTC: 1 kayıp, -0,97 R (az örnek)
- T1@1h · trend_down · short · kripto · 20-24 UTC: 1 kayıp, -0,96 R (az örnek)
- T1-GERI3@1h · trend_down · short · kripto · 20-24 UTC: 1 kayıp, -0,96 R (az örnek)

## 7. Başlangıç noktasına göre en kötü düşüş (n=11) (yetersiz örnek)
- Her işlemden başlasaydık (11 başlangıç): en kötü düşüş %3,4 (başlangıç: işlem 4, 2026-11-26); medyan %1,2; en iyi %0,0; ilk işlemden başlayan %3,4

## 8. Kazanç/kayıp koşu testi (n=11) (yetersiz örnek)
- yetersiz örnek: n=11 (en az 30); test yapılmadı

## 9. Zaman dilimi × masraf (n=11) (yetersiz örnek)
- 1h: n=8, brüt +1,48 R, masraf -0,69 R, net +0,79 R, masraf/brüt %47 (yetersiz örnek)
- 4h: n=3, brüt -0,19 R, masraf -0,12 R, net -0,31 R, masraf/brüt — (yetersiz örnek)

## 10. Giriş/çıkış verimliliği (n=11, MFE/MAE olan 11) (yetersiz örnek)
- Çıkış verimi %50,7 (n=11); giriş verimi %43,1 (n=11); ort geri verme +0,57 R; kazananlarda gerçekleşen/işlem içi en iyi %86,3 (n=5)

## 11. Düşüşten toparlanma süresi (n=11) (yetersiz örnek)
- En uzun düşüş: 3 işlem, 0.8 gün
- Şu an: zirvede
