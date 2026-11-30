# Tur 1 ölçüm raporu
Üretim: 2026-11-30T05:10:45Z · kapanmış işlem n = 18 · yalnız ölçüm, bot değişmez.
**yetersiz örnek (n < 30): aşağıdaki sayılar yalnız bilgidir, sonuç çıkarılamaz.**

## 1. Basit rakip kıyası
- Bizim: n=18, toplam -0,97 R, ort -0,054 R/işlem
- Rastgele giriş (n=18, 500 sim.): ort toplam +1,35 R; bizim yüzdelik **37.0**, p=0.631 (yetersiz örnek)
  - Yan yana, eski sabit masrafla (k2: 2/5/5 bp): ort toplam +1,49 R, bizim yüzdelik 36.2, p=0.639
  - Masraf: kâğıt modeli (config kayma/komisyon); fonlama rakipte yok (k2 taşımaz), yani rakip bizden biraz ucuz.
- Al-tut (gerçek, long, eşit ağırlık, 10/10 enstrüman, 2026-11-26 → 2026-11-29, masrafsız): ort getiri %+0,3; bizim net/kasa başlangıcı %-0,6 (farklı risk büyüklüğü, doğrudan kıyas değil)
- Hep long (aynı giriş zamanları, tahmin): toplam -2,39 R, ort -0,133 R
- Hep short (aynı giriş zamanları, tahmin): toplam +1,52 R, ort +0,085 R
- Hiçbir şey yapmamak: 0 R

## 2. Gecikme / masraf dayanıklılığı
- Gerçek net: -0,97 R (n=18)
- Giriş 1_mum gecikmeli: n=18, net +1,35 R, kalan oran —; durum {'ok': 18}
- Giriş 2_mum gecikmeli: n=18, net +1,92 R, kalan oran —; durum {'ok': 14, 'kacirildi': 4}
- Masraf x1.5: net -1,50 R, kalan oran —
- Masraf x2.0: net -2,03 R, kalan oran —

## 3. Şans / kuyruk
- n=18 (yetersiz örnek), 10000 karıştırma
- Maks düşüş p5/p50/p95: %2.2 / %3.4 / %5.0; batış olasılığı (kasa <= %85): %0.00
- Blok örnekleme (ortalama blok 1.0 işlem, 10000 çekim, n=18) maks düşüş p5/p50/p95: %1.5 / %3.5 / %7.1; batış olasılığı: %0.00 (kayıp kümelenmesini korur; karıştırmayla yan yana)
- En iyi 1 işlem çıkarılırsa net: -2,59 R
- En iyi 2 işlem çıkarılırsa net: -4,19 R
- En iyi 5 işlem çıkarılırsa net: -6,74 R

## 4. Canlıya geçiş şartları (yetersiz örnek)
- **FAIL** En az 300 kapanmış işlem — n = 18
- **FAIL** Masraf sonrası net > 0 ve güven alt sınırı > 0 — net = -0.97 R; ort = -0.054 R; alt sınır = hesaplanamadı (gün sayısı 3 < 8)
- **FAIL** En az 2 rejimde pozitif (rejim başına >= 30 işlem ve gün kümeli güven alt sınırı > 0) — 0 rejim pozitif []; rejim n: trend_down=14, trend_up=2, unclear=2; alt sınır: 
- **FAIL** Rastgele giriş yüzdeliği >= 90 — yüzdelik = 37.0
- **FAIL** Masraf x1.5 altında net > 0 — net = -1.50 R
- **PASS** Monte Carlo %95 maks düşüş <= %15 (sermaye mandalı oranından türetilir: 1 - 0.85; karıştırma ve blok örneklemenin kötüsü) — p95 = %7.1 (n=18)
- **BİLGİ** Çoklu deneme: deflated Sharpe ve PBO (BİLGİ, geçme şartı değil) — DSR = 0.00 (kol sayısı 13); hesaplanamadı (3 gün < 32); n=18

## 5. Yön denetimi (yetersiz örnek)
- long: n=3, net -1,42 R
- short: n=15, net +0,45 R

## 6. Kayıp kümeleri (yetersiz örnek)
- 11 kayıp / 18 işlem, 10 küme
- GF1-UCLU@1h · trend_down · short · kripto · 12-16 UTC: 2 kayıp, -1,23 R (az örnek)
- IN1-RSI2@1h · trend_up · long · kripto · 12-16 UTC: 1 kayıp, -1,04 R (az örnek)
- T1@4h · trend_down · short · kripto · 00-04 UTC: 1 kayıp, -0,98 R (az örnek)
- PA2-ONCEKI@1h · trend_down · short · kripto · 04-08 UTC: 1 kayıp, -0,97 R (az örnek)
- T1@1h · trend_down · short · kripto · 20-24 UTC: 1 kayıp, -0,96 R (az örnek)

## 7. Başlangıç noktasına göre en kötü düşüş (n=18) (yetersiz örnek)
- Her işlemden başlasaydık (18 başlangıç): en kötü düşüş %3,4 (başlangıç: işlem 4, 2026-11-26); medyan %2,1; en iyi %0,2; ilk işlemden başlayan %3,4

## 8. Kazanç/kayıp koşu testi (n=18) (yetersiz örnek)
- yetersiz örnek: n=18 (en az 30); test yapılmadı

## 9. Zaman dilimi × masraf (n=18) (yetersiz örnek)
- 1h: n=14, brüt +0,45 R, masraf -0,91 R, net -0,46 R, masraf/brüt %202 (yetersiz örnek)
- 4h: n=4, brüt -0,36 R, masraf -0,15 R, net -0,51 R, masraf/brüt — (yetersiz örnek)

## 10. Giriş/çıkış verimliliği (n=18, MFE/MAE olan 18) (yetersiz örnek)
- Çıkış verimi %46,8 (n=18); giriş verimi %36,4 (n=18); ort geri verme +0,56 R; kazananlarda gerçekleşen/işlem içi en iyi %77,5 (n=7)

## 11. Düşüşten toparlanma süresi (n=18) (yetersiz örnek)
- En uzun düşüş: 3 işlem, 0.8 gün
- Şu an: zirvenin altında, 5 işlem, 0.3 gündür
