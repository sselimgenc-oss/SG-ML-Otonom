# 50 coin testi (çevrimdışı, sunucuya dokunulmadı)

## Sonuç
Geniş bir kenar YOK. Havuzdaki 45 coinin 4s+1g net beklentisi -0.038 R, güven aralığı (-0.067 ... -0.008) tamamen sıfırın altında. Karar kuralına göre likit coin eklemeyi destekleyen bir kanıt yok. Kripto kenarı şans ya da birkaç coine yoğunlaşmış olabilir. Kıdemli 5'te de kenar kanıtlanmadı (aralık sıfırı kapsıyor).

## Ne yaptım
- Evren: Binance USDT-M, stabil baz hariç, 2024-01-01 öncesi verisi olan, son 90 günlük (2026-08-29 ... 2026-11-26) 1g kline kote hacmine göre ilk 50. Liste ve hacimler: `liste.csv`. Mevcut 5'in beşi de listede (TRX 32. sırada).
- Veri: data.binance.vision, 1s/4s/1g, 2023-10 ... 2026-11-26. Engel yok, 30'a düşmeye gerek kalmadı.
- Harness: htf_test kos.py aynen (55 kurulum, ücret 5 bp, kayma 2/2/5 bp), filtresiz. Değerlendirme 2024-01-01'den itibaren. Güven aralığı: haftalık blok bootstrap (3000 tekrar).

## (a)(b)(c) Ana tablo (net R/işlem, %95 GA, toplam R)
| Grup | Dilim | n | Beklenti | GA | Toplam R |
|---|---|---|---|---|---|
| (a) 45 coin | 4s+1g | 291.854 | -0.038 | -0.067 ... -0.008 | -11.051 |
| (a) 45 coin | 4s | 251.776 | -0.041 | -0.069 ... -0.010 | -10.395 |
| (a) 45 coin | 1g | 40.078 | -0.016 | -0.066 ... +0.034 | -656 |
| (a) 45 coin | 1s (ayrı) | 954.951 | -0.095 | -0.111 ... -0.078 | -90.261 |
| (b) mevcut 5 | 4s+1g | 31.892 | -0.012 | -0.056 ... +0.031 | -373 |
| (b) mevcut 5 | 1g | 4.591 | +0.028 | -0.044 ... +0.102 | +128 |
| (b) mevcut 5 | 1s (ayrı) | 88.507 | -0.098 | -0.119 ... -0.078 | -8.712 |
| (c) hisse/emtia (htf_test) | 4s+1g | 11.017 | -0.118 | -0.158 ... -0.079 | -1.299 |

Hisse ve emtia en kötüsü. Coinler ondan belirgin iyi, ama sıfırın altında.

## (d) Coin dağılımı (4s+1g)
- 45 coinin yalnızca 8'i pozitif toplam R veriyor (50'de 9).
- En iyi 5 coin (ZEC, MOVR, WLD, 1000PEPE, HBAR) toplam +696 R. Havuzun toplamı negatif (-11.051), bu yüzden "pay" oranı tanımsız. Bu 5'i çıkarınca 40 coin: -0.045 (-0.074 ... -0.014). Yani kazanç az sayıda coinde, çoğunluk negatif.
- En kötüler: QNT -771, LTC -652, CRV -612 R.

## (e) Yürüme-ileri 2025-11 ... 2026-11 (4s+1g)
- 45 coin: -0.034 (-0.078 ... +0.010), n 106.544.
- Mevcut 5: -0.010 (-0.095 ... +0.077), n 11.448. (1g: +0.103, -0.025 ... +0.241, kanıt sayılmaz.)
- Hisse/emtia: veri zaten 2026'da başladığından tüm dönemle aynı (-0.118).
Alt sınır yine sıfırın altında ama aralık sıfıra yaklaştı.

## (f) Hacim dilimi (4s+1g, 5 dahil)
| Dilim | n | Beklenti | GA |
|---|---|---|---|
| 1-10 | 65.238 | -0.009 | -0.042 ... +0.028 |
| 11-25 | 96.218 | -0.040 | -0.069 ... -0.009 |
| 26-50 | 162.290 | -0.043 | -0.072 ... -0.013 |

26-50 diliminin beklentisi ilk 10'dan kötü ve alt sınırı negatif. 11-25 ile aynı seviyede. Mevcut 5'i çıkarınca da aynı (1-10: -0.007, 26-50: -0.045). Sonuç: yaklaşık 10 coinde kalmak mantıklı. Ilk 10'un ucuz tarafı bile sıfırı kapsıyor, kanıt değil.

## Uyarılar
- Simülasyon basitleştirilmiş: kısmi çıkış yok, fonlama yok, ML1 yok. Mutlak seviyeler güvenilmez, yalnızca göreli karşılaştırma geçerli.
- Bazı kurulumlar bu geçmiş üzerinde seçildi (bulaşma). Yürüme-ileri dönem daha temiz ama kısa.
- 55 kurulum aynı barlarda çakışıyor. Bu yüzden n çok büyük görünüyor, gerçek bağımsız örnek çok daha az. Haftalık blok bootstrap zamandaki bağımlılığı kısmen yakalar, kurulumlar arası bağımlılığı yakalamaz. GA'lar muhtemelen fazla dar.
- Hacim sıralaması kural gereği mekanik: ZEC, QNT, LIT, ONE, IOST gibi alışılmadık isimler üst sırada. Sonuca bakarak değiştirilmedi.

Dosyalar: `liste.csv`, `islemler.parquet`, `sonuc.csv`, `coin_bazli.csv`, `kos.py`, `analiz.py`.
