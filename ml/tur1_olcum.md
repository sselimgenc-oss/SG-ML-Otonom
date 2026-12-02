# Tur 1 ölçüm raporu
Üretim: 2026-12-02T05:10:16Z · kapanmış işlem n = 1 · yalnız ölçüm, bot değişmez.
**yetersiz örnek (n < 30): aşağıdaki sayılar yalnız bilgidir, sonuç çıkarılamaz.**

## 1. Basit rakip kıyası
- Bizim: n=1, toplam -0,18 R, ort -0,182 R/işlem
- Rastgele giriş (n=1, 500 sim.): ort toplam +0,32 R; bizim yüzdelik **41.6**, p=0.585 (yetersiz örnek)
  - Yan yana, eski sabit masrafla (k2: 2/5/5 bp): ort toplam +0,32 R, bizim yüzdelik 41.6, p=0.585
  - Masraf: kâğıt modeli (config kayma/komisyon); fonlama rakipte yok (k2 taşımaz), yani rakip bizden biraz ucuz.
- Al-tut (gerçek, long, eşit ağırlık, 1/1 enstrüman, 2026-12-01 → 2026-12-02, masrafsız): ort getiri %+0,7; bizim net/kasa başlangıcı %-0,4 (farklı risk büyüklüğü, doğrudan kıyas değil)
- Hep long (aynı giriş zamanları, tahmin): toplam +0,16 R, ort +0,163 R
- Hep short (aynı giriş zamanları, tahmin): toplam -0,18 R, ort -0,182 R
- Hiçbir şey yapmamak: 0 R

## 2. Gecikme / masraf dayanıklılığı
- Gerçek net: -0,18 R (n=1)
- Giriş 1_mum gecikmeli: n=1, net -0,27 R, kalan oran —; durum {'ok': 1}
- Giriş 2_mum gecikmeli: n=1, net -0,17 R, kalan oran —; durum {'ok': 1}
- Masraf x1.5: net -0,19 R, kalan oran —
- Masraf x2.0: net -0,19 R, kalan oran —

## 3. Şans / kuyruk
- n=1 (yetersiz örnek), 10000 karıştırma
- Maks düşüş p5/p50/p95: %0.4 / %0.4 / %0.4; batış olasılığı (kasa <= %85): %0.00
- Blok örnekleme (ortalama blok 1.0 işlem, 10000 çekim, n=1) maks düşüş p5/p50/p95: %0.4 / %0.4 / %0.4; batış olasılığı: %0.00 (kayıp kümelenmesini korur; karıştırmayla yan yana)
- En iyi 1 işlem çıkarılırsa net: — R
- En iyi 2 işlem çıkarılırsa net: — R
- En iyi 5 işlem çıkarılırsa net: — R

## 4. Canlıya geçiş şartları (yetersiz örnek)
- **FAIL** En az 300 kapanmış işlem — n = 1
- **FAIL** Masraf sonrası net > 0 ve güven alt sınırı > 0 — net = -0.18 R; ort = -0.182 R; alt sınır = hesaplanamadı (gün sayısı 1 < 8)
- **FAIL** En az 2 rejimde pozitif (rejim başına >= 30 işlem ve gün kümeli güven alt sınırı > 0) — 0 rejim pozitif []; rejim n: trend_down=1; alt sınır: 
- **FAIL** Rastgele giriş yüzdeliği >= 90 — yüzdelik = 41.6
- **FAIL** Masraf x1.5 altında net > 0 — net = -0.19 R
- **PASS** Monte Carlo %95 maks düşüş <= %15 (sermaye mandalı oranından türetilir: 1 - 0.85; karıştırma ve blok örneklemenin kötüsü) — p95 = %0.4 (n=1)
- **BİLGİ** Çoklu deneme: deflated Sharpe ve PBO (BİLGİ, geçme şartı değil) — hesaplanamadı (en az 3 işlem ve sıfırdan farklı dağılım gerekir); hesaplanamadı (en az 2 kol gerekir); n=1

## 5. Yön denetimi (yetersiz örnek)
- short: n=1, net -0,18 R

## 6. Kayıp kümeleri (yetersiz örnek)
- 1 kayıp / 1 işlem, 1 küme
- IN1-KUMO@1h · trend_down · short · kripto · 20-24 UTC: 1 kayıp, -0,18 R (az örnek)

## 7. Başlangıç noktasına göre en kötü düşüş (n=1) (yetersiz örnek)
- Her işlemden başlasaydık (1 başlangıç): en kötü düşüş %0,4 (başlangıç: işlem 59, 2026-12-01); medyan %0,4; en iyi %0,4; ilk işlemden başlayan %0,4

## 8. Kazanç/kayıp koşu testi (n=1) (yetersiz örnek)
- yetersiz örnek: n=1 (en az 30); test yapılmadı

## 9. Zaman dilimi × masraf (n=1) (yetersiz örnek)
- 1h: n=1, brüt -0,17 R, masraf -0,01 R, net -0,18 R, masraf/brüt — (yetersiz örnek)

## 10. Giriş/çıkış verimliliği (n=1, MFE/MAE olan 1) (yetersiz örnek)
- Çıkış verimi %7,0 (n=1); giriş verimi %63,6 (n=1); ort geri verme +0,55 R; kazananlarda gerçekleşen/işlem içi en iyi — (n=0)

## 11. Düşüşten toparlanma süresi (n=1) (yetersiz örnek)
- En uzun düşüş: 1 işlem, 0.1 gün (hâlâ sürüyor)
- Şu an: zirvenin altında, 1 işlem, 0.1 gündür
