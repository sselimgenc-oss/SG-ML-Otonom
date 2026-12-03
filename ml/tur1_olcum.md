# Tur 1 ölçüm raporu
Üretim: 2026-12-03T05:10:29Z · kapanmış işlem n = 13 · yalnız ölçüm, bot değişmez.
**yetersiz örnek (n < 30): aşağıdaki sayılar yalnız bilgidir, sonuç çıkarılamaz.**

## 1. Basit rakip kıyası
- Bizim: n=13, toplam -1,51 R, ort -0,116 R/işlem
- Rastgele giriş (n=13, 500 sim.): ort toplam -3,57 R; bizim yüzdelik **72.8**, p=0.273 (yetersiz örnek)
  - Yan yana, eski sabit masrafla (k2: 2/5/5 bp): ort toplam -3,55 R, bizim yüzdelik 72.4, p=0.277
  - Masraf: kâğıt modeli (config kayma/komisyon); fonlama rakipte yok (k2 taşımaz), yani rakip bizden biraz ucuz.
- Al-tut (gerçek, long, eşit ağırlık, 12/12 enstrüman, 2026-12-01 → 2026-12-02, masrafsız): ort getiri %-0,5; bizim net/kasa başlangıcı %-3,0 (farklı risk büyüklüğü, doğrudan kıyas değil)
- Hep long (aynı giriş zamanları, tahmin): toplam -2,37 R, ort -0,182 R
- Hep short (aynı giriş zamanları, tahmin): toplam -0,40 R, ort -0,031 R
- Hiçbir şey yapmamak: 0 R

## 2. Gecikme / masraf dayanıklılığı
- Gerçek net: -1,51 R (n=13)
- Giriş 1_mum gecikmeli: n=13, net -4,30 R, kalan oran —; durum {'ok': 12, 'kacirildi': 1}
- Giriş 2_mum gecikmeli: n=13, net -4,83 R, kalan oran —; durum {'ok': 12, 'kacirildi': 1}
- Masraf x1.5: net -1,74 R, kalan oran —
- Masraf x2.0: net -1,96 R, kalan oran —

## 3. Şans / kuyruk
- n=13 (yetersiz örnek), 10000 karıştırma
- Maks düşüş p5/p50/p95: %3.0 / %3.5 / %4.2; batış olasılığı (kasa <= %85): %0.00
- Blok örnekleme (ortalama blok 1.0 işlem, 10000 çekim, n=13) maks düşüş p5/p50/p95: %0.9 / %3.4 / %7.3; batış olasılığı: %0.00 (kayıp kümelenmesini korur; karıştırmayla yan yana)
- En iyi 1 işlem çıkarılırsa net: -1,82 R
- En iyi 2 işlem çıkarılırsa net: -1,99 R
- En iyi 5 işlem çıkarılırsa net: -2,23 R

## 4. Canlıya geçiş şartları (yetersiz örnek)
- **FAIL** En az 300 kapanmış işlem — n = 13
- **FAIL** Masraf sonrası net > 0 ve güven alt sınırı > 0 — net = -1.51 R; ort = -0.116 R; alt sınır = hesaplanamadı (gün sayısı 2 < 8)
- **FAIL** En az 2 rejimde pozitif (rejim başına >= 30 işlem ve gün kümeli güven alt sınırı > 0) — 0 rejim pozitif []; rejim n: trend_down=5, trend_up=1, unclear=7; alt sınır: 
- **FAIL** Rastgele giriş yüzdeliği >= 90 — yüzdelik = 72.8
- **FAIL** Masraf x1.5 altında net > 0 — net = -1.74 R
- **PASS** Monte Carlo %95 maks düşüş <= %15 (sermaye mandalı oranından türetilir: 1 - 0.85; karıştırma ve blok örneklemenin kötüsü) — p95 = %7.3 (n=13)
- **BİLGİ** Çoklu deneme: deflated Sharpe ve PBO (BİLGİ, geçme şartı değil) — DSR = 0.00 (kol sayısı 7); hesaplanamadı (2 gün < 32); n=13

## 5. Yön denetimi (yetersiz örnek)
- long: n=2, net -0,62 R
- short: n=11, net -0,90 R

## 6. Kayıp kümeleri (yetersiz örnek)
- 6 kayıp / 13 işlem, 6 küme
- S1@1h · unclear · short · kripto · 20-24 UTC: 1 kayıp, -1,00 R (az örnek)
- IN1-KUMO@4h · unclear · long · kripto · 04-08 UTC: 1 kayıp, -0,35 R (az örnek)
- GF1-UCGEN@1h · trend_down · short · kripto · 20-24 UTC: 1 kayıp, -0,32 R (az örnek)
- GF1-IKILI@1h · trend_up · long · kripto · 08-12 UTC: 1 kayıp, -0,26 R (az örnek)
- IN1-KUMO@1h · trend_down · short · kripto · 20-24 UTC: 1 kayıp, -0,18 R (az örnek)

## 7. Başlangıç noktasına göre en kötü düşüş (n=13) (yetersiz örnek)
- Her işlemden başlasaydık (13 başlangıç): en kötü düşüş %3,9 (başlangıç: işlem 59, 2026-12-01); medyan %0,5; en iyi %0,0; ilk işlemden başlayan %3,9

## 8. Kazanç/kayıp koşu testi (n=13) (yetersiz örnek)
- yetersiz örnek: n=13 (en az 30); test yapılmadı

## 9. Zaman dilimi × masraf (n=13) (yetersiz örnek)
- 1h: n=12, brüt -0,73 R, masraf -0,42 R, net -1,16 R, masraf/brüt — (yetersiz örnek)
- 4h: n=1, brüt -0,33 R, masraf -0,02 R, net -0,35 R, masraf/brüt — (yetersiz örnek)

## 10. Giriş/çıkış verimliliği (n=13, MFE/MAE olan 13) (yetersiz örnek)
- Çıkış verimi %25,1 (n=13); giriş verimi %65,2 (n=13); ort geri verme +0,65 R; kazananlarda gerçekleşen/işlem içi en iyi %19,6 (n=7)

## 11. Düşüşten toparlanma süresi (n=13) (yetersiz örnek)
- En uzun düşüş: 13 işlem, 0.6 gün (hâlâ sürüyor)
- Şu an: zirvenin altında, 13 işlem, 0.6 gündür
