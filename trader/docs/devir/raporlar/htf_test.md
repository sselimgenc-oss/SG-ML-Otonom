# Üst zaman dilimi (HTF) trend filtresi testi - kısa rapor

## Sonuç (tek cümle)
Filtre hiçbir zaman diliminde önerilecek kadar işe yaramıyor. 15 dakika kalıcı olarak kapatılmalı.

## Ne yaptım
- 14 sembolün Binance USDT-M verisi (data.binance.vision, indirme sorunsuz). Hisse, XAU ve BZ sembolleri 2026'da listelendiği için yalnızca son aylarda işlem üretir. Test 2024-01-01 ile 2026-11-26 arasını kapsar.
- Paper ayarındaki 54 kural kurulumunun hepsi tüm geçmişte çalıştırıldı (config'te 55 kod yazıyor, 54'ü sonuç verdi). Kullandığım araçlar: repodaki `ml1/scan.py` adaylar için, `arm_harness.simulate` işlemler için.
- Maliyet: taker ücreti 5 bp, kayma 2/2/5 bp (giriş/çıkış/stop).
- Trend tanımı P2b kaydıyla aynı: yön = sign(kapanış - EMA).
  - 4s: EMA50, 1g: EMA20, 1h: EMA50. Hafta: EMA10, haftalık kapanışlardan.
  - Yalnızca kapanmış mumlar kullanılır.
  - Filtre: gereken tüm üst dilimler işlem yönüyle aynı olmalı.
  - 15m için P2b'de tanım yoktu. Aynı kuralı 1h EMA50 ve 4h EMA50 ile uyguladım. Bu benim varsayımım.
- Filtre işlemden önce uygulanır. Filtreye takılan sinyal yerine sonraki uygun sinyal alınır.

## Sonuçlar (net beklenti, R/işlem; parantez içi %95 güven aralığı)
Tüm dönem (2024-01 ... 2026-11)

| Zaman dilimi | Filtresiz n | Filtresiz net R | Filtreli n | Filtreli net R | Toplam R (filtresiz / filtreli) | Ücret (R/işlem) |
|---|---|---|---|---|---|---|
| 15m (1h+4s) | 247.540 | -0.176 (-0.181 ... -0.171) | 127.147 | -0.178 (-0.186 ... -0.170) | -43.546 / -22.656 | 0.121 / 0.127 |
| 1h (4s+1g) | 112.250 | -0.109 (-0.117 ... -0.101) | 61.194 | -0.092 (-0.103 ... -0.080) | -12.214 / -5.614 | 0.084 / 0.084 |
| 4s (1g) | 36.509 | -0.045 (-0.062 ... -0.028) | 23.309 | -0.026 (-0.045 ... -0.004) | -1.628 / -599 | 0.057 / 0.055 |
| 1g (1h) | 6.400 | -0.007 (-0.045 ... +0.031) | 3.873 | -0.042 (-0.092 ... +0.005) | -44 / -163 | 0.029 / 0.027 |

Yürüme-ileri dönem (2025-11 ... 2026-11, daha az "bulaşmış")

| Zaman dilimi | Filtresiz n | Filtresiz net R | Filtreli n | Filtreli net R | Fark (filtreli - filtresiz) |
|---|---|---|---|---|---|
| 15m | 106.270 | -0.212 (-0.220 ... -0.204) | 54.373 | -0.233 (-0.244 ... -0.222) | -0.021 (-0.034 ... -0.007) |
| 1h | 53.325 | -0.125 (-0.137 ... -0.114) | 29.196 | -0.104 (-0.120 ... -0.088) | +0.021 (+0.002 ... +0.041) |
| 4s | 19.017 | -0.074 (-0.096 ... -0.051) | 12.265 | -0.030 (-0.059 ... +0.002) | +0.044 (+0.006 ... +0.080) |
| 1g | 3.448 | -0.001 (-0.053 ... +0.050) | 2.018 | -0.057 (-0.120 ... +0.004) | -0.056 (-0.139 ... +0.025) |

Ücret payı: ücret ve kayma, işlem başına 15m'de 0.12 R, 1h'de 0.08 R, 4s'te 0.06 R, 1g'de 0.03 R götürüyor. 15m ve 1h'de brüt beklenti zaten negatif olduğundan ücret tek başına zararı açıklamıyor, ama kenarı tamamen yiyor. Ayrıntı: `sonuc.csv`, `fark.csv`.

## Karar kuralları
- **15m: KAPALI (kalıcı).** n ≥ 200 şartı sağlanıyor ama güven aralığının alt sınırı sıfırın çok altında (-0.186), ayrıca 1h'den kötü (-0.178'e karşı -0.092). Yürüme-ileri dönemde filtre durumu daha da kötüleştiriyor.
- **1h, 4s, 1g: filtre önerilmiyor.** Fark ≥ 0.10 R eşiğine ulaşan yok (en iyisi 4s yürüme-ileri +0.044) ve hiçbirinde net beklentinin güven aralığı sıfırın üstünde değil. 1g'de filtre durumu kötüleştiriyor. 4s ve 1h'deki küçük iyileşme gerçek görünüyor ama ekonomik olarak yetersiz: filtreli sonuçlar hâlâ negatif.

## Dikkat edilecek noktalar (önemli)
1. 55 kurulum bu geçmişin bir kısmı üzerinde seçildi. Sonuçlar iyimser olmalı, yani gerçek durum bundan iyi olamaz. Yürüme-ileri (2025-11 ...) ayrı verildi ve genel tabloyla aynı yönde.
2. Bu, üretimdeki simülasyonun tam kopyası değil. Eksikler: dakikalık çözünürlük, kısmi kâr alma / başabaş, kural çıkışları, stop tabanı, fonlama, hisse oturumlarına göre kayma, ML1 kapısı ve pozisyon sınırları. Bu yüzden mutlak seviyeler (neredeyse hepsi eksi) üretimden farklı olabilir. Kıyaslama aynı koşullarda yapıldığı için filtreli/filtresiz fark yine de anlamlı.
3. Tüm 54 kurulum bir arada ağırlıksız toplandı. Tek tek iyi kurulumlarda filtrenin etkisi bakılmadı. İstenirse ayrı bir çalışma olur.
4. Bir işlem birçok kurulumda tekrar görünebilir (aynı mumda birden çok kurulum sinyal verebilir). Güven aralıkları işlemleri bağımsız sayar, bu yüzden dar çıkıyor olabilir.
5. 15m için trend tanımı benim varsayımım (yukarıya bakın).
6. Veri 2026-11-26 sonuna kadar kullanıldı. Yürüme-ileri dönemin bir kısmı kilit açılmış (2026-05 ...) dönemi içeriyor.

Dosyalar: `islemler.parquet` (tüm işlemler), `kos.py` (çalıştırıcı), `analiz.py`.
