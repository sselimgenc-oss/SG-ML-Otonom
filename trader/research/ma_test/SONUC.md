# MA stratejileri geri testi: SONUC

Üretim: `calistir.py` (bu dosyanın tabloları `sonuc.csv`'den üretilmiştir).

## Kurulum ve sınırlar

- Veri: BTC/ETH Binance (`data-api.binance.vision`) 1d ve 4h; XAUUSD = Yahoo `GC=F` (vadeli altın), Brent = `BZ=F`, SPX500 = `^GSPC`; yalnız 1d. Veri `indir.py` ile indirildi, commit edilmedi (`.gitignore`).
- Sinyal bar kapanışında, giriş/çıkış sonraki barın açılışında (ileriye bakma yok; `test_motor.py`).
- Tek pozisyon, long/short, %100 büyüklük, bileşik. Maliyet: kripto taraf başına 0,07% (0,05 komisyon + 0,02 kayma), diğerleri 0,03%.
- Stop: giriş ∓ 2×ATR(14) (ortak kural). Hedef yok. Çıkış: ters sinyal (flip) ya da stop.
- Maks. düşüş: barlık mark-to-market sermaye eğrisi üzerinden. Profit factor: işlem getirilerinin brüt kâr / brüt zarar oranı.
- İç örneklem 2020-01-01..2023-12-31; dış örneklem 2024-01-01..veri sonu. Her dönem sıfır pozisyonla başlar; göstergeler tüm geçmişle ısınır.
- Parametre optimizasyonu yok. Yetersiz örnek: işlem sayısı < 30 (satırda **yetersiz** olarak işaretli).
- Kartta olmayan kurallar için kullanılan varsayımlar `README.md` içinde listelenmiştir.

## Veri kaynakları (her seri için; `indir_log.json` ve yüklenen dosyadan)

| Seri | Kaynak / sembol | İlk bar | Son bar | Bar sayısı |
|---|---|---|---|---|
| BTC 1d | Binance data-api.binance.vision / BTCUSDT | 2019-01-01 00:00:00 | 2026-12-05 00:00:00 | 2896 |
| BTC 4h | Binance data-api.binance.vision / BTCUSDT | 2019-01-01 00:00:00 | 2026-12-05 20:00:00 | 17371 |
| ETH 1d | Binance data-api.binance.vision / ETHUSDT | 2019-01-01 00:00:00 | 2026-12-05 00:00:00 | 2896 |
| ETH 4h | Binance data-api.binance.vision / ETHUSDT | 2019-01-01 00:00:00 | 2026-12-05 20:00:00 | 17371 |
| XAUUSD 1d (GC=F) | Yahoo chart API / GC=F | 2019-01-02 05:00:00 | 2026-12-04 05:00:00 | 1996 |
| Brent 1d (BZ=F) | Yahoo chart API / BZ=F | 2019-01-02 05:00:00 | 2026-12-04 05:00:00 | 1996 |
| SPX500 1d (^GSPC) | Yahoo chart API / ^GSPC | 2019-01-02 14:30:00 | 2026-12-04 14:30:00 | 1993 |

## Özet: dış örneklemde profit factor > 1,2 (≥30 işlem) enstrüman sayısı

| Strateji | Geçen enstrüman sayısı | Enstrümanlar |
|---|---|---|
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | 4 | BTC/USDT, ETH/USDT, XAUUSD, Brent |
| G15 Yüzde bantlı EMA20 (%1) | 4 | BTC/USDT, ETH/USDT, XAUUSD, SPX500 |
| G6 EMA20 geri çekilme | 3 | BTC/USDT, ETH/USDT, SPX500 |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | 3 | BTC/USDT, ETH/USDT, XAUUSD |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | 2 | BTC/USDT, ETH/USDT |
| G2 Çapraz + RSI14/MACD onayı | 2 | BTC/USDT, ETH/USDT |
| G3 EMA50/200 altın/ölüm haçı | 2 | BTC/USDT, ETH/USDT |
| G4 Fiyat-SMA20 kesişimi | 2 | BTC/USDT, ETH/USDT |
| G5 RSI14 / EMA21(RSI) çaprazı | 2 | BTC/USDT, ETH/USDT |
| G7 EMA50 geri çekilme | 2 | BTC/USDT, ETH/USDT |
| G8 EMA20 geri çekilme + mum onayı | 2 | BTC/USDT, ETH/USDT |
| G10 EMA20 üstü pivot kırılımı | 2 | BTC/USDT, ETH/USDT |
| G11a HMA(40) kapanış kırılımı | 2 | BTC/USDT, ETH/USDT |
| G12 Sahte kırılım tuzağı (EMA20) | 2 | ETH/USDT, XAUUSD |
| G14 MA zarfı (EMA5 High/Low) | 2 | BTC/USDT, ETH/USDT |
| G19 KAMA kesişimi | 2 | BTC/USDT, ETH/USDT |
| F1 Fiyat-EMA50 tarafı | 2 | BTC/USDT, ETH/USDT |
| F2 EMA200 rejim | 2 | BTC/USDT, ETH/USDT |
| F3 MA dizilimi EMA20>50>200 | 2 | BTC/USDT, ETH/USDT |
| F4 EMA50-100 bandında işlem yok | 2 | BTC/USDT, ETH/USDT |
| F5 Yavaş MA (EMA50) eğimi | 2 | BTC/USDT, ETH/USDT |
| E1 Ters çaprazda çıkış (flat) | 2 | BTC/USDT, ETH/USDT |
| G9 Sıkışma sonrası bant kırılımı | 1 | ETH/USDT |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | 1 | SPX500 |
| G13 Tükenme sonrası EMA20 kısa | 0 | - |
| G17 SMA20'den 2 ATR sapma, ters yön | 0 | - |
| F6 Sermaye eğrisi SMA(10) üstü | 0 | - |
| E2 SMA10 iz süren çıkış | 0 | - |

Geçen (PF > 1,2, ≥30 işlem) dış örneklem satırları, her biri betik çıktısından:

| Strateji | Seri | İşlem | PF | Toplam getiri | Maks. düşüş | Al-ve-tut getiri |
|---|---|---|---|---|---|---|
| G4 Fiyat-SMA20 kesişimi | BTC 1d | 112 | 1.64 | 139.56% | -49.43% | 2.95% |
| G5 RSI14 / EMA21(RSI) çaprazı | BTC 1d | 164 | 1.34 | 88.08% | -48.39% | 2.95% |
| G6 EMA20 geri çekilme | BTC 1d | 127 | 1.54 | 98.82% | -48.82% | 2.95% |
| G8 EMA20 geri çekilme + mum onayı | BTC 1d | 50 | 2.29 | 222.81% | -50.02% | 2.95% |
| G10 EMA20 üstü pivot kırılımı | BTC 1d | 44 | 1.96 | 156.32% | -40.82% | 2.95% |
| G11a HMA(40) kapanış kırılımı | BTC 1d | 144 | 1.44 | 125.58% | -51.53% | 2.95% |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | BTC 1d | 140 | 1.49 | 103.38% | -41.99% | 2.95% |
| G14 MA zarfı (EMA5 High/Low) | BTC 1d | 96 | 1.43 | 68.86% | -54.21% | 2.95% |
| G15 Yüzde bantlı EMA20 (%1) | BTC 1d | 71 | 1.84 | 149.16% | -42.53% | 2.95% |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | BTC 1d | 40 | 1.95 | 135.58% | -63.18% | 2.95% |
| G19 KAMA kesişimi | BTC 1d | 146 | 1.44 | 94.07% | -40.31% | 2.95% |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | BTC 4h | 116 | 1.78 | 182.13% | -42.76% | 3.15% |
| G2 Çapraz + RSI14/MACD onayı | BTC 4h | 108 | 1.41 | 62.10% | -41.53% | 3.15% |
| G3 EMA50/200 altın/ölüm haçı | BTC 4h | 35 | 2.08 | 80.47% | -40.16% | 3.15% |
| G7 EMA50 geri çekilme | BTC 4h | 38 | 3.93 | 493.69% | -32.36% | 3.15% |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | BTC 4h | 279 | 1.25 | 79.89% | -50.34% | 3.15% |
| F1 Fiyat-EMA50 tarafı | BTC 4h | 116 | 1.78 | 182.13% | -42.76% | 3.15% |
| F2 EMA200 rejim | BTC 4h | 65 | 1.99 | 104.83% | -31.65% | 3.15% |
| F3 MA dizilimi EMA20>50>200 | BTC 4h | 41 | 1.74 | 35.17% | -37.15% | 3.15% |
| F4 EMA50-100 bandında işlem yok | BTC 4h | 103 | 1.92 | 209.67% | -40.87% | 3.15% |
| F5 Yavaş MA (EMA50) eğimi | BTC 4h | 105 | 1.46 | 71.25% | -41.56% | 3.15% |
| E1 Ters çaprazda çıkış (flat) | BTC 4h | 77 | 1.97 | 144.26% | -36.92% | 3.15% |
| G4 Fiyat-SMA20 kesişimi | ETH 1d | 107 | 1.62 | 222.66% | -51.52% | -41.33% |
| G5 RSI14 / EMA21(RSI) çaprazı | ETH 1d | 192 | 1.29 | 55.66% | -78.13% | -41.33% |
| G6 EMA20 geri çekilme | ETH 1d | 108 | 2.16 | 676.48% | -38.22% | -41.33% |
| G10 EMA20 üstü pivot kırılımı | ETH 1d | 48 | 1.41 | 48.05% | -55.37% | -41.33% |
| G11a HMA(40) kapanış kırılımı | ETH 1d | 138 | 1.45 | 157.40% | -60.96% | -41.33% |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | ETH 1d | 123 | 1.49 | 160.28% | -58.04% | -41.33% |
| G12 Sahte kırılım tuzağı (EMA20) | ETH 1d | 30 | 2.61 | 197.24% | -55.77% | -41.33% |
| G14 MA zarfı (EMA5 High/Low) | ETH 1d | 90 | 1.43 | 94.34% | -54.83% | -41.33% |
| G15 Yüzde bantlı EMA20 (%1) | ETH 1d | 82 | 1.60 | 175.74% | -49.57% | -41.33% |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | ETH 1d | 38 | 2.26 | 298.70% | -56.91% | -41.33% |
| G19 KAMA kesişimi | ETH 1d | 129 | 1.67 | 292.10% | -55.42% | -41.33% |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | ETH 4h | 125 | 1.71 | 310.80% | -52.53% | -41.38% |
| G2 Çapraz + RSI14/MACD onayı | ETH 4h | 118 | 1.68 | 246.31% | -52.53% | -41.38% |
| G3 EMA50/200 altın/ölüm haçı | ETH 4h | 33 | 2.18 | 119.13% | -63.50% | -41.38% |
| G7 EMA50 geri çekilme | ETH 4h | 44 | 3.35 | 728.79% | -46.77% | -41.38% |
| G8 EMA20 geri çekilme + mum onayı | ETH 4h | 343 | 1.32 | 173.51% | -51.35% | -41.38% |
| G9 Sıkışma sonrası bant kırılımı | ETH 4h | 120 | 1.40 | 81.17% | -57.95% | -41.38% |
| G10 EMA20 üstü pivot kırılımı | ETH 4h | 281 | 1.29 | 133.16% | -70.55% | -41.38% |
| G12 Sahte kırılım tuzağı (EMA20) | ETH 4h | 255 | 1.30 | 88.11% | -67.45% | -41.38% |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | ETH 4h | 283 | 1.35 | 190.84% | -52.99% | -41.38% |
| F1 Fiyat-EMA50 tarafı | ETH 4h | 125 | 1.71 | 310.80% | -52.53% | -41.38% |
| F2 EMA200 rejim | ETH 4h | 73 | 1.81 | 175.85% | -45.30% | -41.38% |
| F3 MA dizilimi EMA20>50>200 | ETH 4h | 47 | 1.65 | 65.26% | -42.97% | -41.38% |
| F4 EMA50-100 bandında işlem yok | ETH 4h | 102 | 1.57 | 148.23% | -50.99% | -41.38% |
| F5 Yavaş MA (EMA50) eğimi | ETH 4h | 118 | 1.84 | 412.61% | -51.50% | -41.38% |
| E1 Ters çaprazda çıkış (flat) | ETH 4h | 86 | 2.11 | 426.22% | -42.94% | -41.38% |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | XAUUSD 1d (GC=F) | 87 | 1.22 | 16.71% | -32.49% | 82.42% |
| G12 Sahte kırılım tuzağı (EMA20) | XAUUSD 1d (GC=F) | 34 | 2.09 | 44.95% | -26.27% | 82.42% |
| G15 Yüzde bantlı EMA20 (%1) | XAUUSD 1d (GC=F) | 44 | 1.24 | 14.00% | -33.85% | 82.42% |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | XAUUSD 1d (GC=F) | 31 | 1.59 | 27.42% | -20.61% | 82.42% |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | Brent 1d (BZ=F) | 103 | 1.25 | 18.69% | -45.24% | 18.61% |
| G6 EMA20 geri çekilme | SPX500 1d (^GSPC) | 67 | 1.34 | 15.85% | -14.29% | 53.69% |
| G15 Yüzde bantlı EMA20 (%1) | SPX500 1d (^GSPC) | 35 | 1.21 | 6.49% | -22.78% | 53.69% |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | SPX500 1d (^GSPC) | 37 | 1.42 | 18.55% | -19.36% | 53.69% |

## Tüm sonuçlar (strateji × seri × dönem)

| Strateji | Seri | Dönem | İşlem | Kazanma | PF | Toplam getiri | Maks. düşüş | Al-ve-tut getiri | Al-ve-tut maks. düşüş | Not |
|---|---|---|---|---|---|---|---|---|---|---|
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | BTC 1d | İç | 21 | 52.4% | 7.66 | 1454.08% | -39.54% | 486.84% | -76.63% | yetersiz örnek |
| G2 Çapraz + RSI14/MACD onayı | BTC 1d | İç | 21 | 52.4% | 7.66 | 1454.08% | -39.54% | 486.84% | -76.63% | yetersiz örnek |
| G3 EMA50/200 altın/ölüm haçı | BTC 1d | İç | 9 | 22.2% | 4.01 | 138.14% | -69.45% | 486.84% | -76.63% | yetersiz örnek |
| G4 Fiyat-SMA20 kesişimi | BTC 1d | İç | 181 | 20.4% | 1.30 | 51.76% | -71.62% | 486.84% | -76.63% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | BTC 1d | İç | 235 | 26.8% | 1.26 | 65.64% | -65.88% | 486.84% | -76.63% |  |
| G6 EMA20 geri çekilme | BTC 1d | İç | 164 | 23.2% | 1.58 | 294.51% | -54.53% | 486.84% | -76.63% |  |
| G7 EMA50 geri çekilme | BTC 1d | İç | 7 | 42.9% | 13.17 | 881.15% | -53.14% | 486.84% | -76.63% | yetersiz örnek |
| G8 EMA20 geri çekilme + mum onayı | BTC 1d | İç | 65 | 30.8% | 1.97 | 298.62% | -61.57% | 486.84% | -76.63% |  |
| G9 Sıkışma sonrası bant kırılımı | BTC 1d | İç | 24 | 45.8% | 6.12 | 1415.31% | -37.61% | 486.84% | -76.63% | yetersiz örnek |
| G10 EMA20 üstü pivot kırılımı | BTC 1d | İç | 67 | 31.3% | 1.72 | 285.93% | -57.83% | 486.84% | -76.63% |  |
| G11a HMA(40) kapanış kırılımı | BTC 1d | İç | 215 | 27.0% | 1.28 | 75.10% | -64.99% | 486.84% | -76.63% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | BTC 1d | İç | 174 | 29.3% | 1.73 | 687.01% | -54.00% | 486.84% | -76.63% |  |
| G12 Sahte kırılım tuzağı (EMA20) | BTC 1d | İç | 38 | 23.7% | 3.98 | 464.25% | -58.94% | 486.84% | -76.63% |  |
| G13 Tükenme sonrası EMA20 kısa | BTC 1d | İç | 3 | 33.3% | 4.73 | 48.11% | -20.00% | 486.84% | -76.63% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | BTC 1d | İç | 138 | 27.5% | 1.16 | -12.94% | -65.90% | 486.84% | -76.63% |  |
| G15 Yüzde bantlı EMA20 (%1) | BTC 1d | İç | 103 | 29.1% | 1.87 | 572.67% | -45.46% | 486.84% | -76.63% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | BTC 1d | İç | 64 | 20.3% | 0.90 | -62.99% | -86.58% | 486.84% | -76.63% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | BTC 1d | İç | 44 | 22.7% | 0.69 | -80.33% | -92.44% | 486.84% | -76.63% |  |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | BTC 1d | İç | 62 | 35.5% | 1.08 | -22.45% | -77.56% | 486.84% | -76.63% |  |
| G19 KAMA kesişimi | BTC 1d | İç | 201 | 20.4% | 1.30 | 62.87% | -62.97% | 486.84% | -76.63% |  |
| F1 Fiyat-EMA50 tarafı | BTC 1d | İç | 21 | 52.4% | 7.66 | 1454.08% | -39.54% | 486.84% | -76.63% | yetersiz örnek |
| F2 EMA200 rejim | BTC 1d | İç | 11 | 63.6% | 18.51 | 907.58% | -40.84% | 486.84% | -76.63% | yetersiz örnek |
| F3 MA dizilimi EMA20>50>200 | BTC 1d | İç | 7 | 71.4% | 25.85 | 933.81% | -37.38% | 486.84% | -76.63% | yetersiz örnek |
| F4 EMA50-100 bandında işlem yok | BTC 1d | İç | 18 | 61.1% | 10.64 | 1840.72% | -38.26% | 486.84% | -76.63% | yetersiz örnek |
| F5 Yavaş MA (EMA50) eğimi | BTC 1d | İç | 21 | 52.4% | 7.66 | 1454.08% | -39.54% | 486.84% | -76.63% | yetersiz örnek |
| F6 Sermaye eğrisi SMA(10) üstü | BTC 1d | İç | 3 | 66.7% | 189.67 | 476.31% | -25.17% | 486.84% | -76.63% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | BTC 1d | İç | 13 | 61.5% | 15.51 | 1486.56% | -29.60% | 486.84% | -76.63% | yetersiz örnek |
| E2 SMA10 iz süren çıkış | BTC 1d | İç | 21 | 52.4% | 5.33 | 254.01% | -22.11% | 486.84% | -76.63% | yetersiz örnek |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | BTC 1d | Dış | 19 | 26.3% | 0.49 | -38.26% | -47.85% | 2.95% | -65.03% | yetersiz örnek |
| G2 Çapraz + RSI14/MACD onayı | BTC 1d | Dış | 19 | 26.3% | 0.49 | -38.26% | -47.85% | 2.95% | -65.03% | yetersiz örnek |
| G3 EMA50/200 altın/ölüm haçı | BTC 1d | Dış | 3 | 66.7% | 10.91 | 62.11% | -28.56% | 2.95% | -65.03% | yetersiz örnek |
| G4 Fiyat-SMA20 kesişimi | BTC 1d | Dış | 112 | 27.7% | 1.64 | 139.56% | -49.43% | 2.95% | -65.03% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | BTC 1d | Dış | 164 | 34.1% | 1.34 | 88.08% | -48.39% | 2.95% | -65.03% |  |
| G6 EMA20 geri çekilme | BTC 1d | Dış | 127 | 24.4% | 1.54 | 98.82% | -48.82% | 2.95% | -65.03% |  |
| G7 EMA50 geri çekilme | BTC 1d | Dış | 5 | 40.0% | 7.30 | 94.04% | -36.50% | 2.95% | -65.03% | yetersiz örnek |
| G8 EMA20 geri çekilme + mum onayı | BTC 1d | Dış | 50 | 28.0% | 2.29 | 222.81% | -50.02% | 2.95% | -65.03% |  |
| G9 Sıkışma sonrası bant kırılımı | BTC 1d | Dış | 19 | 26.3% | 2.09 | 63.86% | -56.57% | 2.95% | -65.03% | yetersiz örnek |
| G10 EMA20 üstü pivot kırılımı | BTC 1d | Dış | 44 | 36.4% | 1.96 | 156.32% | -40.82% | 2.95% | -65.03% |  |
| G11a HMA(40) kapanış kırılımı | BTC 1d | Dış | 144 | 34.0% | 1.44 | 125.58% | -51.53% | 2.95% | -65.03% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | BTC 1d | Dış | 140 | 27.9% | 1.49 | 103.38% | -41.99% | 2.95% | -65.03% |  |
| G12 Sahte kırılım tuzağı (EMA20) | BTC 1d | Dış | 34 | 23.5% | 1.00 | -29.97% | -63.70% | 2.95% | -65.03% |  |
| G13 Tükenme sonrası EMA20 kısa | BTC 1d | Dış | 3 | 33.3% | 7.64 | 107.53% | -32.32% | 2.95% | -65.03% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | BTC 1d | Dış | 96 | 39.6% | 1.43 | 68.86% | -54.21% | 2.95% | -65.03% |  |
| G15 Yüzde bantlı EMA20 (%1) | BTC 1d | Dış | 71 | 28.2% | 1.84 | 149.16% | -42.53% | 2.95% | -65.03% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | BTC 1d | Dış | 40 | 35.0% | 1.95 | 135.58% | -63.18% | 2.95% | -65.03% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | BTC 1d | Dış | 28 | 14.3% | 0.51 | -64.20% | -73.00% | 2.95% | -65.03% | yetersiz örnek |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | BTC 1d | Dış | 51 | 39.2% | 0.84 | -43.56% | -55.47% | 2.95% | -65.03% |  |
| G19 KAMA kesişimi | BTC 1d | Dış | 146 | 26.0% | 1.44 | 94.07% | -40.31% | 2.95% | -65.03% |  |
| F1 Fiyat-EMA50 tarafı | BTC 1d | Dış | 19 | 26.3% | 0.49 | -38.26% | -47.85% | 2.95% | -65.03% | yetersiz örnek |
| F2 EMA200 rejim | BTC 1d | Dış | 11 | 36.4% | 0.85 | -10.48% | -33.76% | 2.95% | -65.03% | yetersiz örnek |
| F3 MA dizilimi EMA20>50>200 | BTC 1d | Dış | 8 | 37.5% | 1.24 | 3.24% | -22.97% | 2.95% | -65.03% | yetersiz örnek |
| F4 EMA50-100 bandında işlem yok | BTC 1d | Dış | 16 | 25.0% | 0.51 | -35.02% | -46.02% | 2.95% | -65.03% | yetersiz örnek |
| F5 Yavaş MA (EMA50) eğimi | BTC 1d | Dış | 18 | 22.2% | 0.27 | -47.70% | -48.12% | 2.95% | -65.03% | yetersiz örnek |
| F6 Sermaye eğrisi SMA(10) üstü | BTC 1d | Dış | 7 | 14.3% | 0.05 | -32.09% | -32.09% | 2.95% | -65.03% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | BTC 1d | Dış | 15 | 20.0% | 0.27 | -45.05% | -52.05% | 2.95% | -65.03% | yetersiz örnek |
| E2 SMA10 iz süren çıkış | BTC 1d | Dış | 19 | 31.6% | 0.56 | -21.09% | -32.94% | 2.95% | -65.03% | yetersiz örnek |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | BTC 4h | İç | 171 | 20.5% | 1.39 | 114.36% | -59.97% | 486.84% | -77.04% |  |
| G2 Çapraz + RSI14/MACD onayı | BTC 4h | İç | 161 | 21.1% | 1.45 | 157.81% | -59.86% | 486.84% | -77.04% |  |
| G3 EMA50/200 altın/ölüm haçı | BTC 4h | İç | 37 | 27.0% | 5.31 | 647.59% | -57.22% | 486.84% | -77.04% |  |
| G4 Fiyat-SMA20 kesişimi | BTC 4h | İç | 995 | 21.4% | 1.15 | 84.80% | -64.71% | 486.84% | -77.04% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | BTC 4h | İç | 1479 | 23.9% | 0.94 | -82.03% | -91.05% | 486.84% | -77.04% |  |
| G6 EMA20 geri çekilme | BTC 4h | İç | 1044 | 21.4% | 1.16 | 87.11% | -80.21% | 486.84% | -77.04% |  |
| G7 EMA50 geri çekilme | BTC 4h | İç | 53 | 20.8% | 4.44 | 831.91% | -49.90% | 486.84% | -77.04% |  |
| G8 EMA20 geri çekilme + mum onayı | BTC 4h | İç | 413 | 24.2% | 1.13 | -2.11% | -70.19% | 486.84% | -77.04% |  |
| G9 Sıkışma sonrası bant kırılımı | BTC 4h | İç | 166 | 25.9% | 1.56 | 207.21% | -67.83% | 486.84% | -77.04% |  |
| G10 EMA20 üstü pivot kırılımı | BTC 4h | İç | 391 | 29.2% | 1.28 | 187.62% | -72.24% | 486.84% | -77.04% |  |
| G11a HMA(40) kapanış kırılımı | BTC 4h | İç | 1209 | 27.5% | 0.93 | -85.14% | -91.25% | 486.84% | -77.04% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | BTC 4h | İç | 1072 | 25.4% | 1.02 | -47.77% | -84.82% | 486.84% | -77.04% |  |
| G12 Sahte kırılım tuzağı (EMA20) | BTC 4h | İç | 294 | 20.1% | 0.98 | -48.63% | -79.13% | 486.84% | -77.04% |  |
| G13 Tükenme sonrası EMA20 kısa | BTC 4h | İç | 26 | 30.8% | 3.02 | 157.57% | -35.13% | 486.84% | -77.04% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | BTC 4h | İç | 723 | 31.4% | 1.04 | -36.18% | -80.48% | 486.84% | -77.04% |  |
| G15 Yüzde bantlı EMA20 (%1) | BTC 4h | İç | 397 | 29.2% | 1.28 | 214.41% | -67.09% | 486.84% | -77.04% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | BTC 4h | İç | 360 | 27.8% | 1.05 | -23.20% | -74.58% | 486.84% | -77.04% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | BTC 4h | İç | 223 | 28.3% | 0.87 | -73.35% | -81.25% | 486.84% | -77.04% |  |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | BTC 4h | İç | 398 | 42.5% | 0.98 | -54.47% | -85.03% | 486.84% | -77.04% |  |
| G19 KAMA kesişimi | BTC 4h | İç | 1269 | 20.3% | 0.92 | -86.77% | -92.83% | 486.84% | -77.04% |  |
| F1 Fiyat-EMA50 tarafı | BTC 4h | İç | 171 | 20.5% | 1.39 | 114.36% | -59.97% | 486.84% | -77.04% |  |
| F2 EMA200 rejim | BTC 4h | İç | 103 | 24.3% | 2.07 | 539.72% | -51.84% | 486.84% | -77.04% |  |
| F3 MA dizilimi EMA20>50>200 | BTC 4h | İç | 70 | 20.0% | 1.81 | 143.20% | -49.72% | 486.84% | -77.04% |  |
| F4 EMA50-100 bandında işlem yok | BTC 4h | İç | 149 | 23.5% | 1.69 | 394.20% | -54.34% | 486.84% | -77.04% |  |
| F5 Yavaş MA (EMA50) eğimi | BTC 4h | İç | 159 | 20.1% | 1.40 | 110.37% | -57.66% | 486.84% | -77.04% |  |
| F6 Sermaye eğrisi SMA(10) üstü | BTC 4h | İç | 8 | 25.0% | 0.94 | -3.51% | -28.15% | 486.84% | -77.04% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | BTC 4h | İç | 114 | 27.2% | 2.17 | 789.68% | -48.31% | 486.84% | -77.04% |  |
| E2 SMA10 iz süren çıkış | BTC 4h | İç | 170 | 29.4% | 0.98 | -15.98% | -46.12% | 486.84% | -77.04% |  |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | BTC 4h | Dış | 116 | 30.2% | 1.78 | 182.13% | -42.76% | 3.15% | -66.30% |  |
| G2 Çapraz + RSI14/MACD onayı | BTC 4h | Dış | 108 | 29.6% | 1.41 | 62.10% | -41.53% | 3.15% | -66.30% |  |
| G3 EMA50/200 altın/ölüm haçı | BTC 4h | Dış | 35 | 22.9% | 2.08 | 80.47% | -40.16% | 3.15% | -66.30% |  |
| G4 Fiyat-SMA20 kesişimi | BTC 4h | Dış | 720 | 20.8% | 0.95 | -51.09% | -75.40% | 3.15% | -66.30% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | BTC 4h | Dış | 1049 | 25.0% | 0.91 | -67.31% | -78.90% | 3.15% | -66.30% |  |
| G6 EMA20 geri çekilme | BTC 4h | Dış | 794 | 20.8% | 0.93 | -56.55% | -79.32% | 3.15% | -66.30% |  |
| G7 EMA50 geri çekilme | BTC 4h | Dış | 38 | 26.3% | 3.93 | 493.69% | -32.36% | 3.15% | -66.30% |  |
| G8 EMA20 geri çekilme + mum onayı | BTC 4h | Dış | 316 | 25.0% | 1.09 | 4.80% | -63.64% | 3.15% | -66.30% |  |
| G9 Sıkışma sonrası bant kırılımı | BTC 4h | Dış | 127 | 23.6% | 1.12 | 1.54% | -56.43% | 3.15% | -66.30% |  |
| G10 EMA20 üstü pivot kırılımı | BTC 4h | Dış | 287 | 33.1% | 1.18 | 46.40% | -52.18% | 3.15% | -66.30% |  |
| G11a HMA(40) kapanış kırılımı | BTC 4h | Dış | 875 | 28.2% | 0.91 | -64.69% | -76.65% | 3.15% | -66.30% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | BTC 4h | Dış | 805 | 26.8% | 0.94 | -49.39% | -69.36% | 3.15% | -66.30% |  |
| G12 Sahte kırılım tuzağı (EMA20) | BTC 4h | Dış | 244 | 17.2% | 1.09 | -3.90% | -50.87% | 3.15% | -66.30% |  |
| G13 Tükenme sonrası EMA20 kısa | BTC 4h | Dış | 31 | 22.6% | 0.78 | -22.83% | -46.46% | 3.15% | -66.30% |  |
| G14 MA zarfı (EMA5 High/Low) | BTC 4h | Dış | 567 | 33.0% | 1.05 | -0.35% | -47.44% | 3.15% | -66.30% |  |
| G15 Yüzde bantlı EMA20 (%1) | BTC 4h | Dış | 259 | 32.4% | 1.19 | 47.45% | -62.55% | 3.15% | -66.30% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | BTC 4h | Dış | 279 | 31.9% | 1.25 | 79.89% | -50.34% | 3.15% | -66.30% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | BTC 4h | Dış | 181 | 28.7% | 0.93 | -37.32% | -46.32% | 3.15% | -66.30% |  |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | BTC 4h | Dış | 321 | 42.1% | 1.06 | 5.20% | -53.87% | 3.15% | -66.30% |  |
| G19 KAMA kesişimi | BTC 4h | Dış | 904 | 22.8% | 1.02 | -18.06% | -68.33% | 3.15% | -66.30% |  |
| F1 Fiyat-EMA50 tarafı | BTC 4h | Dış | 116 | 30.2% | 1.78 | 182.13% | -42.76% | 3.15% | -66.30% |  |
| F2 EMA200 rejim | BTC 4h | Dış | 65 | 32.3% | 1.99 | 104.83% | -31.65% | 3.15% | -66.30% |  |
| F3 MA dizilimi EMA20>50>200 | BTC 4h | Dış | 41 | 29.3% | 1.74 | 35.17% | -37.15% | 3.15% | -66.30% |  |
| F4 EMA50-100 bandında işlem yok | BTC 4h | Dış | 103 | 31.1% | 1.92 | 209.67% | -40.87% | 3.15% | -66.30% |  |
| F5 Yavaş MA (EMA50) eğimi | BTC 4h | Dış | 105 | 28.6% | 1.46 | 71.25% | -41.56% | 3.15% | -66.30% |  |
| F6 Sermaye eğrisi SMA(10) üstü | BTC 4h | Dış | 9 | 22.2% | 0.24 | -16.32% | -24.58% | 3.15% | -66.30% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | BTC 4h | Dış | 77 | 35.1% | 1.97 | 144.26% | -36.92% | 3.15% | -66.30% |  |
| E2 SMA10 iz süren çıkış | BTC 4h | Dış | 111 | 27.9% | 0.51 | -41.24% | -44.34% | 3.15% | -66.30% |  |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | ETH 1d | İç | 25 | 40.0% | 5.30 | 912.15% | -71.63% | 1664.23% | -79.30% | yetersiz örnek |
| G2 Çapraz + RSI14/MACD onayı | ETH 1d | İç | 23 | 34.8% | 5.64 | 886.57% | -71.63% | 1664.23% | -79.30% | yetersiz örnek |
| G3 EMA50/200 altın/ölüm haçı | ETH 1d | İç | 7 | 14.3% | 0.26 | -50.39% | -67.82% | 1664.23% | -79.30% | yetersiz örnek |
| G4 Fiyat-SMA20 kesişimi | ETH 1d | İç | 157 | 23.6% | 1.77 | 799.95% | -60.06% | 1664.23% | -79.30% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | ETH 1d | İç | 233 | 30.0% | 1.38 | 188.68% | -78.28% | 1664.23% | -79.30% |  |
| G6 EMA20 geri çekilme | ETH 1d | İç | 175 | 24.0% | 1.84 | 873.62% | -60.83% | 1664.23% | -79.30% |  |
| G7 EMA50 geri çekilme | ETH 1d | İç | 8 | 37.5% | 23.17 | 1343.96% | -57.20% | 1664.23% | -79.30% | yetersiz örnek |
| G8 EMA20 geri çekilme + mum onayı | ETH 1d | İç | 53 | 24.5% | 2.19 | 139.47% | -70.68% | 1664.23% | -79.30% |  |
| G9 Sıkışma sonrası bant kırılımı | ETH 1d | İç | 26 | 11.5% | 2.81 | 39.75% | -75.45% | 1664.23% | -79.30% | yetersiz örnek |
| G10 EMA20 üstü pivot kırılımı | ETH 1d | İç | 63 | 36.5% | 2.37 | 1173.77% | -55.77% | 1664.23% | -79.30% |  |
| G11a HMA(40) kapanış kırılımı | ETH 1d | İç | 235 | 27.2% | 1.14 | -34.72% | -82.80% | 1664.23% | -79.30% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | ETH 1d | İç | 172 | 27.3% | 1.34 | 51.59% | -84.29% | 1664.23% | -79.30% |  |
| G12 Sahte kırılım tuzağı (EMA20) | ETH 1d | İç | 56 | 26.8% | 3.47 | 704.80% | -66.70% | 1664.23% | -79.30% |  |
| G13 Tükenme sonrası EMA20 kısa | ETH 1d | İç | 5 | 0.0% | 0.00 | -52.67% | -64.31% | 1664.23% | -79.30% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | ETH 1d | İç | 138 | 31.2% | 1.22 | -11.13% | -86.93% | 1664.23% | -79.30% |  |
| G15 Yüzde bantlı EMA20 (%1) | ETH 1d | İç | 107 | 29.0% | 2.22 | 1831.81% | -60.59% | 1664.23% | -79.30% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | ETH 1d | İç | 54 | 29.6% | 1.63 | 118.15% | -75.50% | 1664.23% | -79.30% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | ETH 1d | İç | 30 | 23.3% | 1.37 | -16.84% | -79.80% | 1664.23% | -79.30% |  |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | ETH 1d | İç | 68 | 35.3% | 1.11 | -48.51% | -88.26% | 1664.23% | -79.30% |  |
| G19 KAMA kesişimi | ETH 1d | İç | 197 | 23.9% | 1.59 | 326.17% | -83.72% | 1664.23% | -79.30% |  |
| F1 Fiyat-EMA50 tarafı | ETH 1d | İç | 25 | 40.0% | 5.30 | 912.15% | -71.63% | 1664.23% | -79.30% | yetersiz örnek |
| F2 EMA200 rejim | ETH 1d | İç | 13 | 46.2% | 10.20 | 1357.53% | -61.85% | 1664.23% | -79.30% | yetersiz örnek |
| F3 MA dizilimi EMA20>50>200 | ETH 1d | İç | 9 | 44.4% | 17.17 | 832.68% | -61.61% | 1664.23% | -79.30% | yetersiz örnek |
| F4 EMA50-100 bandında işlem yok | ETH 1d | İç | 21 | 42.9% | 6.39 | 1236.13% | -66.42% | 1664.23% | -79.30% | yetersiz örnek |
| F5 Yavaş MA (EMA50) eğimi | ETH 1d | İç | 24 | 37.5% | 5.21 | 789.80% | -71.63% | 1664.23% | -79.30% | yetersiz örnek |
| F6 Sermaye eğrisi SMA(10) üstü | ETH 1d | İç | 4 | 75.0% | 64.41 | 1181.63% | -49.77% | 1664.23% | -79.30% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | ETH 1d | İç | 16 | 37.5% | 7.74 | 1028.63% | -66.97% | 1664.23% | -79.30% | yetersiz örnek |
| E2 SMA10 iz süren çıkış | ETH 1d | İç | 25 | 48.0% | 1.40 | 16.25% | -29.53% | 1664.23% | -79.30% | yetersiz örnek |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | ETH 1d | Dış | 17 | 41.2% | 2.13 | 95.14% | -48.98% | -41.33% | -72.25% | yetersiz örnek |
| G2 Çapraz + RSI14/MACD onayı | ETH 1d | Dış | 17 | 41.2% | 2.13 | 95.14% | -48.98% | -41.33% | -72.25% | yetersiz örnek |
| G3 EMA50/200 altın/ölüm haçı | ETH 1d | Dış | 7 | 14.3% | 0.59 | -28.84% | -63.46% | -41.33% | -72.25% | yetersiz örnek |
| G4 Fiyat-SMA20 kesişimi | ETH 1d | Dış | 107 | 25.2% | 1.62 | 222.66% | -51.52% | -41.33% | -72.25% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | ETH 1d | Dış | 192 | 24.0% | 1.29 | 55.66% | -78.13% | -41.33% | -72.25% |  |
| G6 EMA20 geri çekilme | ETH 1d | Dış | 108 | 33.3% | 2.16 | 676.48% | -38.22% | -41.33% | -72.25% |  |
| G7 EMA50 geri çekilme | ETH 1d | Dış | 10 | 10.0% | 0.34 | -48.00% | -74.01% | -41.33% | -72.25% | yetersiz örnek |
| G8 EMA20 geri çekilme + mum onayı | ETH 1d | Dış | 29 | 27.6% | 2.10 | 121.51% | -52.80% | -41.33% | -72.25% | yetersiz örnek |
| G9 Sıkışma sonrası bant kırılımı | ETH 1d | Dış | 19 | 36.8% | 1.66 | 50.44% | -58.20% | -41.33% | -72.25% | yetersiz örnek |
| G10 EMA20 üstü pivot kırılımı | ETH 1d | Dış | 48 | 35.4% | 1.41 | 48.05% | -55.37% | -41.33% | -72.25% |  |
| G11a HMA(40) kapanış kırılımı | ETH 1d | Dış | 138 | 31.9% | 1.45 | 157.40% | -60.96% | -41.33% | -72.25% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | ETH 1d | Dış | 123 | 26.8% | 1.49 | 160.28% | -58.04% | -41.33% | -72.25% |  |
| G12 Sahte kırılım tuzağı (EMA20) | ETH 1d | Dış | 30 | 20.0% | 2.61 | 197.24% | -55.77% | -41.33% | -72.25% |  |
| G13 Tükenme sonrası EMA20 kısa | ETH 1d | Dış | 3 | 0.0% | 0.00 | -24.69% | -30.78% | -41.33% | -72.25% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | ETH 1d | Dış | 90 | 33.3% | 1.43 | 94.34% | -54.83% | -41.33% | -72.25% |  |
| G15 Yüzde bantlı EMA20 (%1) | ETH 1d | Dış | 82 | 28.0% | 1.60 | 175.74% | -49.57% | -41.33% | -72.25% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | ETH 1d | Dış | 38 | 36.8% | 2.26 | 298.70% | -56.91% | -41.33% | -72.25% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | ETH 1d | Dış | 22 | 31.8% | 1.56 | 43.77% | -68.34% | -41.33% | -72.25% | yetersiz örnek |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | ETH 1d | Dış | 46 | 28.3% | 0.65 | -80.12% | -83.58% | -41.33% | -72.25% |  |
| G19 KAMA kesişimi | ETH 1d | Dış | 129 | 26.4% | 1.67 | 292.10% | -55.42% | -41.33% | -72.25% |  |
| F1 Fiyat-EMA50 tarafı | ETH 1d | Dış | 17 | 41.2% | 2.13 | 95.14% | -48.98% | -41.33% | -72.25% | yetersiz örnek |
| F2 EMA200 rejim | ETH 1d | Dış | 7 | 42.9% | 1.29 | 4.59% | -30.89% | -41.33% | -72.25% | yetersiz örnek |
| F3 MA dizilimi EMA20>50>200 | ETH 1d | Dış | 5 | 40.0% | 1.49 | 7.83% | -27.68% | -41.33% | -72.25% | yetersiz örnek |
| F4 EMA50-100 bandında işlem yok | ETH 1d | Dış | 11 | 36.4% | 1.82 | 31.97% | -49.34% | -41.33% | -72.25% | yetersiz örnek |
| F5 Yavaş MA (EMA50) eğimi | ETH 1d | Dış | 16 | 43.8% | 2.34 | 112.45% | -44.46% | -41.33% | -72.25% | yetersiz örnek |
| F6 Sermaye eğrisi SMA(10) üstü | ETH 1d | Dış | 8 | 37.5% | 1.35 | 8.20% | -41.20% | -41.33% | -72.25% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | ETH 1d | Dış | 11 | 54.5% | 3.64 | 152.47% | -32.82% | -41.33% | -72.25% | yetersiz örnek |
| E2 SMA10 iz süren çıkış | ETH 1d | Dış | 17 | 17.6% | 0.58 | -24.95% | -37.23% | -41.33% | -72.25% | yetersiz örnek |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | ETH 4h | İç | 158 | 29.7% | 1.84 | 805.76% | -46.61% | 1664.23% | -81.12% |  |
| G2 Çapraz + RSI14/MACD onayı | ETH 4h | İç | 152 | 28.9% | 1.74 | 477.83% | -60.45% | 1664.23% | -81.12% |  |
| G3 EMA50/200 altın/ölüm haçı | ETH 4h | İç | 47 | 19.1% | 1.19 | 0.40% | -73.10% | 1664.23% | -81.12% |  |
| G4 Fiyat-SMA20 kesişimi | ETH 4h | İç | 938 | 25.6% | 1.38 | 1586.11% | -65.29% | 1664.23% | -81.12% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | ETH 4h | İç | 1456 | 25.7% | 1.04 | -48.91% | -81.79% | 1664.23% | -81.12% |  |
| G6 EMA20 geri çekilme | ETH 4h | İç | 1013 | 23.9% | 1.46 | 2874.40% | -54.71% | 1664.23% | -81.12% |  |
| G7 EMA50 geri çekilme | ETH 4h | İç | 57 | 21.1% | 2.97 | 595.75% | -66.42% | 1664.23% | -81.12% |  |
| G8 EMA20 geri çekilme + mum onayı | ETH 4h | İç | 423 | 23.4% | 1.17 | 34.07% | -75.02% | 1664.23% | -81.12% |  |
| G9 Sıkışma sonrası bant kırılımı | ETH 4h | İç | 159 | 28.3% | 1.59 | 318.39% | -52.40% | 1664.23% | -81.12% |  |
| G10 EMA20 üstü pivot kırılımı | ETH 4h | İç | 383 | 31.3% | 1.36 | 402.97% | -78.44% | 1664.23% | -81.12% |  |
| G11a HMA(40) kapanış kırılımı | ETH 4h | İç | 1214 | 28.7% | 1.01 | -66.45% | -86.52% | 1664.23% | -81.12% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | ETH 4h | İç | 1009 | 29.5% | 1.32 | 1321.35% | -77.16% | 1664.23% | -81.12% |  |
| G12 Sahte kırılım tuzağı (EMA20) | ETH 4h | İç | 300 | 18.7% | 1.10 | -26.27% | -74.76% | 1664.23% | -81.12% |  |
| G13 Tükenme sonrası EMA20 kısa | ETH 4h | İç | 23 | 26.1% | 0.85 | -17.73% | -36.86% | 1664.23% | -81.12% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | ETH 4h | İç | 743 | 33.6% | 1.14 | 43.66% | -83.56% | 1664.23% | -81.12% |  |
| G15 Yüzde bantlı EMA20 (%1) | ETH 4h | İç | 458 | 31.7% | 1.50 | 1626.86% | -69.70% | 1664.23% | -81.12% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | ETH 4h | İç | 326 | 33.4% | 1.45 | 596.28% | -73.00% | 1664.23% | -81.12% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | ETH 4h | İç | 238 | 23.9% | 0.67 | -97.96% | -98.40% | 1664.23% | -81.12% |  |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | ETH 4h | İç | 416 | 43.8% | 1.13 | 52.66% | -80.86% | 1664.23% | -81.12% |  |
| G19 KAMA kesişimi | ETH 4h | İç | 1240 | 21.9% | 0.94 | -91.82% | -97.83% | 1664.23% | -81.12% |  |
| F1 Fiyat-EMA50 tarafı | ETH 4h | İç | 158 | 29.7% | 1.84 | 805.76% | -46.61% | 1664.23% | -81.12% |  |
| F2 EMA200 rejim | ETH 4h | İç | 96 | 32.3% | 2.61 | 1327.06% | -43.81% | 1664.23% | -81.12% |  |
| F3 MA dizilimi EMA20>50>200 | ETH 4h | İç | 62 | 33.9% | 3.27 | 985.43% | -37.25% | 1664.23% | -81.12% |  |
| F4 EMA50-100 bandında işlem yok | ETH 4h | İç | 141 | 31.9% | 2.08 | 1388.38% | -46.61% | 1664.23% | -81.12% |  |
| F5 Yavaş MA (EMA50) eğimi | ETH 4h | İç | 149 | 27.5% | 1.68 | 339.65% | -56.16% | 1664.23% | -81.12% |  |
| F6 Sermaye eğrisi SMA(10) üstü | ETH 4h | İç | 25 | 44.0% | 5.45 | 397.27% | -31.21% | 1664.23% | -81.12% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | ETH 4h | İç | 107 | 32.7% | 2.24 | 837.04% | -59.41% | 1664.23% | -81.12% |  |
| E2 SMA10 iz süren çıkış | ETH 4h | İç | 155 | 37.4% | 1.29 | 56.58% | -35.60% | 1664.23% | -81.12% |  |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | ETH 4h | Dış | 125 | 24.8% | 1.71 | 310.80% | -52.53% | -41.38% | -73.35% |  |
| G2 Çapraz + RSI14/MACD onayı | ETH 4h | Dış | 118 | 25.4% | 1.68 | 246.31% | -52.53% | -41.38% | -73.35% |  |
| G3 EMA50/200 altın/ölüm haçı | ETH 4h | Dış | 33 | 18.2% | 2.18 | 119.13% | -63.50% | -41.38% | -73.35% |  |
| G4 Fiyat-SMA20 kesişimi | ETH 4h | Dış | 784 | 22.2% | 1.09 | 10.35% | -69.86% | -41.38% | -73.35% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | ETH 4h | Dış | 1124 | 23.8% | 0.96 | -67.01% | -79.83% | -41.38% | -73.35% |  |
| G6 EMA20 geri çekilme | ETH 4h | Dış | 847 | 22.6% | 0.99 | -53.70% | -80.81% | -41.38% | -73.35% |  |
| G7 EMA50 geri çekilme | ETH 4h | Dış | 44 | 25.0% | 3.35 | 728.79% | -46.77% | -41.38% | -73.35% |  |
| G8 EMA20 geri çekilme + mum onayı | ETH 4h | Dış | 343 | 28.0% | 1.32 | 173.51% | -51.35% | -41.38% | -73.35% |  |
| G9 Sıkışma sonrası bant kırılımı | ETH 4h | Dış | 120 | 20.0% | 1.40 | 81.17% | -57.95% | -41.38% | -73.35% |  |
| G10 EMA20 üstü pivot kırılımı | ETH 4h | Dış | 281 | 29.2% | 1.29 | 133.16% | -70.55% | -41.38% | -73.35% |  |
| G11a HMA(40) kapanış kırılımı | ETH 4h | Dış | 906 | 27.4% | 1.07 | 5.99% | -64.19% | -41.38% | -73.35% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | ETH 4h | Dış | 789 | 25.7% | 0.99 | -54.65% | -82.45% | -41.38% | -73.35% |  |
| G12 Sahte kırılım tuzağı (EMA20) | ETH 4h | Dış | 255 | 21.2% | 1.30 | 88.11% | -67.45% | -41.38% | -73.35% |  |
| G13 Tükenme sonrası EMA20 kısa | ETH 4h | Dış | 26 | 19.2% | 1.84 | 49.42% | -50.48% | -41.38% | -73.35% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | ETH 4h | Dış | 562 | 32.0% | 1.04 | -28.97% | -62.72% | -41.38% | -73.35% |  |
| G15 Yüzde bantlı EMA20 (%1) | ETH 4h | Dış | 320 | 29.7% | 1.18 | 46.04% | -60.41% | -41.38% | -73.35% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | ETH 4h | Dış | 283 | 31.1% | 1.35 | 190.84% | -52.99% | -41.38% | -73.35% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | ETH 4h | Dış | 175 | 29.1% | 1.03 | -23.01% | -53.00% | -41.38% | -73.35% |  |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | ETH 4h | Dış | 304 | 42.1% | 1.09 | 11.59% | -53.39% | -41.38% | -73.35% |  |
| G19 KAMA kesişimi | ETH 4h | Dış | 944 | 22.1% | 0.99 | -55.28% | -81.74% | -41.38% | -73.35% |  |
| F1 Fiyat-EMA50 tarafı | ETH 4h | Dış | 125 | 24.8% | 1.71 | 310.80% | -52.53% | -41.38% | -73.35% |  |
| F2 EMA200 rejim | ETH 4h | Dış | 73 | 23.3% | 1.81 | 175.85% | -45.30% | -41.38% | -73.35% |  |
| F3 MA dizilimi EMA20>50>200 | ETH 4h | Dış | 47 | 23.4% | 1.65 | 65.26% | -42.97% | -41.38% | -73.35% |  |
| F4 EMA50-100 bandında işlem yok | ETH 4h | Dış | 102 | 24.5% | 1.57 | 148.23% | -50.99% | -41.38% | -73.35% |  |
| F5 Yavaş MA (EMA50) eğimi | ETH 4h | Dış | 118 | 26.3% | 1.84 | 412.61% | -51.50% | -41.38% | -73.35% |  |
| F6 Sermaye eğrisi SMA(10) üstü | ETH 4h | Dış | 4 | 50.0% | 9.49 | 58.25% | -10.75% | -41.38% | -73.35% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | ETH 4h | Dış | 86 | 29.1% | 2.11 | 426.22% | -42.94% | -41.38% | -73.35% |  |
| E2 SMA10 iz süren çıkış | ETH 4h | Dış | 123 | 32.5% | 1.06 | 0.82% | -43.54% | -41.38% | -73.35% |  |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | XAUUSD 1d (GC=F) | İç | 24 | 20.8% | 0.40 | -25.62% | -30.43% | 36.39% | -21.19% | yetersiz örnek |
| G2 Çapraz + RSI14/MACD onayı | XAUUSD 1d (GC=F) | İç | 17 | 29.4% | 0.59 | -12.65% | -19.64% | 36.39% | -21.19% | yetersiz örnek |
| G3 EMA50/200 altın/ölüm haçı | XAUUSD 1d (GC=F) | İç | 10 | 20.0% | 0.35 | -13.77% | -21.31% | 36.39% | -21.19% | yetersiz örnek |
| G4 Fiyat-SMA20 kesişimi | XAUUSD 1d (GC=F) | İç | 124 | 21.0% | 0.60 | -43.82% | -48.04% | 36.39% | -21.19% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | XAUUSD 1d (GC=F) | İç | 164 | 32.9% | 1.12 | 10.46% | -27.20% | 36.39% | -21.19% |  |
| G6 EMA20 geri çekilme | XAUUSD 1d (GC=F) | İç | 127 | 18.9% | 0.70 | -32.36% | -44.85% | 36.39% | -21.19% |  |
| G7 EMA50 geri çekilme | XAUUSD 1d (GC=F) | İç | 6 | 33.3% | 1.75 | 6.31% | -23.18% | 36.39% | -21.19% | yetersiz örnek |
| G8 EMA20 geri çekilme + mum onayı | XAUUSD 1d (GC=F) | İç | 47 | 31.9% | 1.42 | 14.82% | -17.57% | 36.39% | -21.19% |  |
| G9 Sıkışma sonrası bant kırılımı | XAUUSD 1d (GC=F) | İç | 17 | 41.2% | 1.52 | 12.00% | -16.77% | 36.39% | -21.19% | yetersiz örnek |
| G10 EMA20 üstü pivot kırılımı | XAUUSD 1d (GC=F) | İç | 49 | 24.5% | 0.57 | -31.04% | -38.35% | 36.39% | -21.19% |  |
| G11a HMA(40) kapanış kırılımı | XAUUSD 1d (GC=F) | İç | 136 | 36.0% | 1.00 | -4.00% | -32.13% | 36.39% | -21.19% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | XAUUSD 1d (GC=F) | İç | 116 | 28.4% | 0.81 | -20.47% | -34.02% | 36.39% | -21.19% |  |
| G12 Sahte kırılım tuzağı (EMA20) | XAUUSD 1d (GC=F) | İç | 39 | 23.1% | 0.63 | -18.98% | -35.21% | 36.39% | -21.19% |  |
| G13 Tükenme sonrası EMA20 kısa | XAUUSD 1d (GC=F) | İç | 8 | 12.5% | 0.17 | -17.98% | -19.08% | 36.39% | -21.19% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | XAUUSD 1d (GC=F) | İç | 88 | 31.8% | 0.84 | -17.34% | -28.54% | 36.39% | -21.19% |  |
| G15 Yüzde bantlı EMA20 (%1) | XAUUSD 1d (GC=F) | İç | 53 | 28.3% | 0.56 | -33.91% | -40.31% | 36.39% | -21.19% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | XAUUSD 1d (GC=F) | İç | 45 | 26.7% | 0.43 | -32.84% | -37.85% | 36.39% | -21.19% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | XAUUSD 1d (GC=F) | İç | 26 | 30.8% | 1.18 | 6.38% | -16.61% | 36.39% | -21.19% | yetersiz örnek |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | XAUUSD 1d (GC=F) | İç | 44 | 36.4% | 1.07 | 1.48% | -27.21% | 36.39% | -21.19% |  |
| G19 KAMA kesişimi | XAUUSD 1d (GC=F) | İç | 126 | 31.0% | 1.02 | -1.34% | -27.03% | 36.39% | -21.19% |  |
| F1 Fiyat-EMA50 tarafı | XAUUSD 1d (GC=F) | İç | 24 | 20.8% | 0.40 | -25.62% | -30.43% | 36.39% | -21.19% | yetersiz örnek |
| F2 EMA200 rejim | XAUUSD 1d (GC=F) | İç | 16 | 18.8% | 0.31 | -21.10% | -26.21% | 36.39% | -21.19% | yetersiz örnek |
| F3 MA dizilimi EMA20>50>200 | XAUUSD 1d (GC=F) | İç | 9 | 22.2% | 0.36 | -10.98% | -16.74% | 36.39% | -21.19% | yetersiz örnek |
| F4 EMA50-100 bandında işlem yok | XAUUSD 1d (GC=F) | İç | 21 | 23.8% | 0.46 | -21.24% | -26.34% | 36.39% | -21.19% | yetersiz örnek |
| F5 Yavaş MA (EMA50) eğimi | XAUUSD 1d (GC=F) | İç | 20 | 25.0% | 0.55 | -15.07% | -20.57% | 36.39% | -21.19% | yetersiz örnek |
| F6 Sermaye eğrisi SMA(10) üstü | XAUUSD 1d (GC=F) | İç | 12 | 16.7% | 0.44 | -12.42% | -18.09% | 36.39% | -21.19% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | XAUUSD 1d (GC=F) | İç | 16 | 25.0% | 0.44 | -18.13% | -23.43% | 36.39% | -21.19% | yetersiz örnek |
| E2 SMA10 iz süren çıkış | XAUUSD 1d (GC=F) | İç | 24 | 20.8% | 0.19 | -23.95% | -24.33% | 36.39% | -21.19% | yetersiz örnek |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | XAUUSD 1d (GC=F) | Dış | 5 | 40.0% | 5.21 | 58.01% | -26.84% | 82.42% | -33.90% | yetersiz örnek |
| G2 Çapraz + RSI14/MACD onayı | XAUUSD 1d (GC=F) | Dış | 5 | 40.0% | 5.21 | 58.01% | -26.84% | 82.42% | -33.90% | yetersiz örnek |
| G3 EMA50/200 altın/ölüm haçı | XAUUSD 1d (GC=F) | Dış | 3 | 33.3% | 0.95 | -1.19% | -11.59% | 82.42% | -33.90% | yetersiz örnek |
| G4 Fiyat-SMA20 kesişimi | XAUUSD 1d (GC=F) | Dış | 97 | 20.6% | 1.05 | -0.96% | -33.81% | 82.42% | -33.90% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | XAUUSD 1d (GC=F) | Dış | 134 | 32.1% | 0.70 | -38.32% | -52.05% | 82.42% | -33.90% |  |
| G6 EMA20 geri çekilme | XAUUSD 1d (GC=F) | Dış | 98 | 24.5% | 1.09 | 3.23% | -25.76% | 82.42% | -33.90% |  |
| G7 EMA50 geri çekilme | XAUUSD 1d (GC=F) | Dış | 1 | 100.0% | ∞ | 86.09% | -33.90% | 82.42% | -33.90% | yetersiz örnek |
| G8 EMA20 geri çekilme + mum onayı | XAUUSD 1d (GC=F) | Dış | 28 | 39.3% | 1.89 | 42.03% | -20.81% | 82.42% | -33.90% | yetersiz örnek |
| G9 Sıkışma sonrası bant kırılımı | XAUUSD 1d (GC=F) | Dış | 8 | 50.0% | 8.82 | 131.33% | -13.10% | 82.42% | -33.90% | yetersiz örnek |
| G10 EMA20 üstü pivot kırılımı | XAUUSD 1d (GC=F) | Dış | 41 | 26.8% | 0.94 | -9.96% | -36.77% | 82.42% | -33.90% |  |
| G11a HMA(40) kapanış kırılımı | XAUUSD 1d (GC=F) | Dış | 116 | 29.3% | 0.94 | -10.90% | -29.74% | 82.42% | -33.90% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | XAUUSD 1d (GC=F) | Dış | 87 | 29.9% | 1.22 | 16.71% | -32.49% | 82.42% | -33.90% |  |
| G12 Sahte kırılım tuzağı (EMA20) | XAUUSD 1d (GC=F) | Dış | 34 | 23.5% | 2.09 | 44.95% | -26.27% | 82.42% | -33.90% |  |
| G13 Tükenme sonrası EMA20 kısa | XAUUSD 1d (GC=F) | Dış | 6 | 33.3% | 0.85 | -6.60% | -27.52% | 82.42% | -33.90% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | XAUUSD 1d (GC=F) | Dış | 67 | 35.8% | 1.07 | 0.23% | -31.65% | 82.42% | -33.90% |  |
| G15 Yüzde bantlı EMA20 (%1) | XAUUSD 1d (GC=F) | Dış | 44 | 27.3% | 1.24 | 14.00% | -33.85% | 82.42% | -33.90% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | XAUUSD 1d (GC=F) | Dış | 31 | 32.3% | 1.59 | 27.42% | -20.61% | 82.42% | -33.90% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | XAUUSD 1d (GC=F) | Dış | 27 | 14.8% | 0.55 | -33.86% | -50.97% | 82.42% | -33.90% | yetersiz örnek |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | XAUUSD 1d (GC=F) | Dış | 37 | 16.2% | 0.22 | -60.43% | -64.48% | 82.42% | -33.90% |  |
| G19 KAMA kesişimi | XAUUSD 1d (GC=F) | Dış | 98 | 21.4% | 0.91 | -14.51% | -35.93% | 82.42% | -33.90% |  |
| F1 Fiyat-EMA50 tarafı | XAUUSD 1d (GC=F) | Dış | 5 | 40.0% | 5.21 | 58.01% | -26.84% | 82.42% | -33.90% | yetersiz örnek |
| F2 EMA200 rejim | XAUUSD 1d (GC=F) | Dış | 3 | 66.7% | 17.35 | 76.07% | -20.34% | 82.42% | -33.90% | yetersiz örnek |
| F3 MA dizilimi EMA20>50>200 | XAUUSD 1d (GC=F) | Dış | 1 | 100.0% | ∞ | 68.15% | -17.23% | 82.42% | -33.90% | yetersiz örnek |
| F4 EMA50-100 bandında işlem yok | XAUUSD 1d (GC=F) | Dış | 4 | 50.0% | 6.15 | 61.72% | -26.84% | 82.42% | -33.90% | yetersiz örnek |
| F5 Yavaş MA (EMA50) eğimi | XAUUSD 1d (GC=F) | Dış | 5 | 40.0% | 5.21 | 58.01% | -26.84% | 82.42% | -33.90% | yetersiz örnek |
| F6 Sermaye eğrisi SMA(10) üstü | XAUUSD 1d (GC=F) | Dış | 3 | 0.0% | 0.00 | -14.29% | -14.80% | 82.42% | -33.90% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | XAUUSD 1d (GC=F) | Dış | 4 | 25.0% | 0.64 | -6.03% | -16.19% | 82.42% | -33.90% | yetersiz örnek |
| E2 SMA10 iz süren çıkış | XAUUSD 1d (GC=F) | Dış | 5 | 40.0% | 0.48 | -3.57% | -7.64% | 82.42% | -33.90% | yetersiz örnek |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | Brent 1d (BZ=F) | İç | 17 | 47.1% | 3.73 | 156.81% | -58.34% | 15.83% | -71.95% | yetersiz örnek |
| G2 Çapraz + RSI14/MACD onayı | Brent 1d (BZ=F) | İç | 16 | 50.0% | 3.95 | 163.30% | -57.29% | 15.83% | -71.95% | yetersiz örnek |
| G3 EMA50/200 altın/ölüm haçı | Brent 1d (BZ=F) | İç | 5 | 40.0% | 4.68 | 60.17% | -39.35% | 15.83% | -71.95% | yetersiz örnek |
| G4 Fiyat-SMA20 kesişimi | Brent 1d (BZ=F) | İç | 96 | 31.2% | 1.77 | 140.31% | -64.27% | 15.83% | -71.95% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | Brent 1d (BZ=F) | İç | 165 | 30.9% | 1.64 | 161.78% | -56.77% | 15.83% | -71.95% |  |
| G6 EMA20 geri çekilme | Brent 1d (BZ=F) | İç | 109 | 29.4% | 1.82 | 174.98% | -50.67% | 15.83% | -71.95% |  |
| G7 EMA50 geri çekilme | Brent 1d (BZ=F) | İç | 6 | 50.0% | 3.24 | 32.50% | -34.32% | 15.83% | -71.95% | yetersiz örnek |
| G8 EMA20 geri çekilme + mum onayı | Brent 1d (BZ=F) | İç | 33 | 30.3% | 2.13 | 124.03% | -54.51% | 15.83% | -71.95% |  |
| G9 Sıkışma sonrası bant kırılımı | Brent 1d (BZ=F) | İç | 17 | 11.8% | 0.42 | -42.26% | -56.95% | 15.83% | -71.95% | yetersiz örnek |
| G10 EMA20 üstü pivot kırılımı | Brent 1d (BZ=F) | İç | 48 | 29.2% | 1.37 | 11.65% | -73.12% | 15.83% | -71.95% |  |
| G11a HMA(40) kapanış kırılımı | Brent 1d (BZ=F) | İç | 145 | 33.8% | 1.29 | 39.56% | -56.68% | 15.83% | -71.95% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | Brent 1d (BZ=F) | İç | 116 | 36.2% | 1.80 | 209.08% | -46.07% | 15.83% | -71.95% |  |
| G12 Sahte kırılım tuzağı (EMA20) | Brent 1d (BZ=F) | İç | 35 | 17.1% | 0.90 | -26.52% | -55.70% | 15.83% | -71.95% |  |
| G13 Tükenme sonrası EMA20 kısa | Brent 1d (BZ=F) | İç | 4 | 25.0% | 9.85 | 180.22% | -42.58% | 15.83% | -71.95% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | Brent 1d (BZ=F) | İç | 88 | 36.4% | 1.85 | 213.67% | -53.85% | 15.83% | -71.95% |  |
| G15 Yüzde bantlı EMA20 (%1) | Brent 1d (BZ=F) | İç | 71 | 31.0% | 2.00 | 199.61% | -67.89% | 15.83% | -71.95% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | Brent 1d (BZ=F) | İç | 40 | 37.5% | 1.28 | 8.92% | -60.94% | 15.83% | -71.95% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | Brent 1d (BZ=F) | İç | 30 | 20.0% | 0.41 | -72.56% | -76.68% | 15.83% | -71.95% |  |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | Brent 1d (BZ=F) | İç | 44 | 36.4% | 1.10 | -20.66% | -48.82% | 15.83% | -71.95% |  |
| G19 KAMA kesişimi | Brent 1d (BZ=F) | İç | 122 | 28.7% | 1.91 | 273.45% | -49.78% | 15.83% | -71.95% |  |
| F1 Fiyat-EMA50 tarafı | Brent 1d (BZ=F) | İç | 17 | 47.1% | 3.73 | 156.81% | -58.34% | 15.83% | -71.95% | yetersiz örnek |
| F2 EMA200 rejim | Brent 1d (BZ=F) | İç | 10 | 50.0% | 5.20 | 161.11% | -57.34% | 15.83% | -71.95% | yetersiz örnek |
| F3 MA dizilimi EMA20>50>200 | Brent 1d (BZ=F) | İç | 6 | 33.3% | 1.59 | 8.85% | -23.41% | 15.83% | -71.95% | yetersiz örnek |
| F4 EMA50-100 bandında işlem yok | Brent 1d (BZ=F) | İç | 16 | 50.0% | 3.97 | 163.82% | -58.34% | 15.83% | -71.95% | yetersiz örnek |
| F5 Yavaş MA (EMA50) eğimi | Brent 1d (BZ=F) | İç | 15 | 46.7% | 4.20 | 158.61% | -55.48% | 15.83% | -71.95% | yetersiz örnek |
| F6 Sermaye eğrisi SMA(10) üstü | Brent 1d (BZ=F) | İç | 6 | 50.0% | 10.77 | 164.57% | -55.61% | 15.83% | -71.95% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | Brent 1d (BZ=F) | İç | 10 | 40.0% | 5.65 | 155.48% | -55.61% | 15.83% | -71.95% | yetersiz örnek |
| E2 SMA10 iz süren çıkış | Brent 1d (BZ=F) | İç | 15 | 40.0% | 1.31 | 6.71% | -17.66% | 15.83% | -71.95% | yetersiz örnek |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | Brent 1d (BZ=F) | Dış | 14 | 50.0% | 2.23 | 33.20% | -35.63% | 18.61% | -39.53% | yetersiz örnek |
| G2 Çapraz + RSI14/MACD onayı | Brent 1d (BZ=F) | Dış | 13 | 46.2% | 2.13 | 29.08% | -35.18% | 18.61% | -39.53% | yetersiz örnek |
| G3 EMA50/200 altın/ölüm haçı | Brent 1d (BZ=F) | Dış | 5 | 40.0% | 3.52 | 29.73% | -39.53% | 18.61% | -39.53% | yetersiz örnek |
| G4 Fiyat-SMA20 kesişimi | Brent 1d (BZ=F) | Dış | 110 | 24.5% | 0.86 | -34.61% | -57.54% | 18.61% | -39.53% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | Brent 1d (BZ=F) | Dış | 130 | 29.2% | 0.87 | -38.01% | -59.38% | 18.61% | -39.53% |  |
| G6 EMA20 geri çekilme | Brent 1d (BZ=F) | Dış | 119 | 18.5% | 0.67 | -62.90% | -67.74% | 18.61% | -39.53% |  |
| G7 EMA50 geri çekilme | Brent 1d (BZ=F) | Dış | 7 | 14.3% | 0.12 | -26.91% | -37.77% | 18.61% | -39.53% | yetersiz örnek |
| G8 EMA20 geri çekilme + mum onayı | Brent 1d (BZ=F) | Dış | 28 | 25.0% | 0.83 | -29.52% | -49.79% | 18.61% | -39.53% | yetersiz örnek |
| G9 Sıkışma sonrası bant kırılımı | Brent 1d (BZ=F) | Dış | 10 | 30.0% | 0.73 | -10.10% | -27.06% | 18.61% | -39.53% | yetersiz örnek |
| G10 EMA20 üstü pivot kırılımı | Brent 1d (BZ=F) | Dış | 29 | 44.8% | 1.33 | 9.61% | -38.57% | 18.61% | -39.53% | yetersiz örnek |
| G11a HMA(40) kapanış kırılımı | Brent 1d (BZ=F) | Dış | 110 | 24.5% | 1.04 | -12.78% | -48.66% | 18.61% | -39.53% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | Brent 1d (BZ=F) | Dış | 103 | 34.0% | 1.25 | 18.69% | -45.24% | 18.61% | -39.53% |  |
| G12 Sahte kırılım tuzağı (EMA20) | Brent 1d (BZ=F) | Dış | 37 | 21.6% | 0.91 | -16.57% | -43.63% | 18.61% | -39.53% |  |
| G13 Tükenme sonrası EMA20 kısa | Brent 1d (BZ=F) | Dış | 4 | 0.0% | 0.00 | -30.91% | -45.97% | 18.61% | -39.53% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | Brent 1d (BZ=F) | Dış | 79 | 24.1% | 0.84 | -36.92% | -62.19% | 18.61% | -39.53% |  |
| G15 Yüzde bantlı EMA20 (%1) | Brent 1d (BZ=F) | Dış | 59 | 27.1% | 0.93 | -25.39% | -56.74% | 18.61% | -39.53% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | Brent 1d (BZ=F) | Dış | 33 | 27.3% | 0.34 | -57.05% | -70.15% | 18.61% | -39.53% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | Brent 1d (BZ=F) | Dış | 17 | 41.2% | 1.63 | 32.77% | -41.92% | 18.61% | -39.53% | yetersiz örnek |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | Brent 1d (BZ=F) | Dış | 26 | 34.6% | 0.80 | -30.18% | -39.16% | 18.61% | -39.53% | yetersiz örnek |
| G19 KAMA kesişimi | Brent 1d (BZ=F) | Dış | 114 | 22.8% | 0.93 | -30.22% | -61.38% | 18.61% | -39.53% |  |
| F1 Fiyat-EMA50 tarafı | Brent 1d (BZ=F) | Dış | 14 | 50.0% | 2.23 | 33.20% | -35.63% | 18.61% | -39.53% | yetersiz örnek |
| F2 EMA200 rejim | Brent 1d (BZ=F) | Dış | 9 | 33.3% | 0.49 | -14.75% | -35.83% | 18.61% | -39.53% | yetersiz örnek |
| F3 MA dizilimi EMA20>50>200 | Brent 1d (BZ=F) | Dış | 5 | 40.0% | 0.59 | -5.83% | -27.82% | 18.61% | -39.53% | yetersiz örnek |
| F4 EMA50-100 bandında işlem yok | Brent 1d (BZ=F) | Dış | 13 | 46.2% | 2.13 | 29.28% | -35.63% | 18.61% | -39.53% | yetersiz örnek |
| F5 Yavaş MA (EMA50) eğimi | Brent 1d (BZ=F) | Dış | 13 | 46.2% | 2.13 | 29.08% | -35.18% | 18.61% | -39.53% | yetersiz örnek |
| F6 Sermaye eğrisi SMA(10) üstü | Brent 1d (BZ=F) | Dış | 1 | 100.0% | ∞ | 0.73% | -9.29% | 18.61% | -39.53% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | Brent 1d (BZ=F) | Dış | 9 | 44.4% | 2.38 | 28.00% | -35.18% | 18.61% | -39.53% | yetersiz örnek |
| E2 SMA10 iz süren çıkış | Brent 1d (BZ=F) | Dış | 14 | 57.1% | 2.41 | 23.02% | -11.37% | 18.61% | -39.53% | yetersiz örnek |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | SPX500 1d (^GSPC) | İç | 18 | 16.7% | 0.35 | -27.72% | -34.51% | 46.92% | -33.92% | yetersiz örnek |
| G2 Çapraz + RSI14/MACD onayı | SPX500 1d (^GSPC) | İç | 17 | 17.6% | 0.37 | -25.91% | -32.87% | 46.92% | -33.92% | yetersiz örnek |
| G3 EMA50/200 altın/ölüm haçı | SPX500 1d (^GSPC) | İç | 6 | 33.3% | 0.90 | -4.16% | -24.98% | 46.92% | -33.92% | yetersiz örnek |
| G4 Fiyat-SMA20 kesişimi | SPX500 1d (^GSPC) | İç | 98 | 30.6% | 1.13 | 8.18% | -31.01% | 46.92% | -33.92% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | SPX500 1d (^GSPC) | İç | 188 | 26.6% | 0.99 | -11.17% | -50.00% | 46.92% | -33.92% |  |
| G6 EMA20 geri çekilme | SPX500 1d (^GSPC) | İç | 98 | 23.5% | 0.54 | -45.72% | -47.46% | 46.92% | -33.92% |  |
| G7 EMA50 geri çekilme | SPX500 1d (^GSPC) | İç | 8 | 25.0% | 1.75 | 12.35% | -28.52% | 46.92% | -33.92% | yetersiz örnek |
| G8 EMA20 geri çekilme + mum onayı | SPX500 1d (^GSPC) | İç | 12 | 33.3% | 2.02 | 21.40% | -14.44% | 46.92% | -33.92% | yetersiz örnek |
| G9 Sıkışma sonrası bant kırılımı | SPX500 1d (^GSPC) | İç | 22 | 27.3% | 0.45 | -21.62% | -31.91% | 46.92% | -33.92% | yetersiz örnek |
| G10 EMA20 üstü pivot kırılımı | SPX500 1d (^GSPC) | İç | 45 | 46.7% | 2.03 | 55.83% | -20.71% | 46.92% | -33.92% |  |
| G11a HMA(40) kapanış kırılımı | SPX500 1d (^GSPC) | İç | 142 | 35.2% | 1.04 | -2.39% | -41.03% | 46.92% | -33.92% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | SPX500 1d (^GSPC) | İç | 119 | 29.4% | 0.89 | -16.54% | -39.11% | 46.92% | -33.92% |  |
| G12 Sahte kırılım tuzağı (EMA20) | SPX500 1d (^GSPC) | İç | 40 | 35.0% | 1.55 | 24.10% | -16.47% | 46.92% | -33.92% |  |
| G13 Tükenme sonrası EMA20 kısa | SPX500 1d (^GSPC) | İç | 4 | 25.0% | 4.21 | 25.13% | -25.43% | 46.92% | -33.92% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | SPX500 1d (^GSPC) | İç | 120 | 33.3% | 0.80 | -31.32% | -50.67% | 46.92% | -33.92% |  |
| G15 Yüzde bantlı EMA20 (%1) | SPX500 1d (^GSPC) | İç | 55 | 38.2% | 1.35 | 21.56% | -27.23% | 46.92% | -33.92% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | SPX500 1d (^GSPC) | İç | 33 | 39.4% | 1.90 | 41.44% | -24.42% | 46.92% | -33.92% |  |
| G17 SMA20'den 2 ATR sapma, ters yön | SPX500 1d (^GSPC) | İç | 44 | 27.3% | 0.90 | -14.08% | -29.50% | 46.92% | -33.92% |  |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | SPX500 1d (^GSPC) | İç | 52 | 30.8% | 0.75 | -28.32% | -34.76% | 46.92% | -33.92% |  |
| G19 KAMA kesişimi | SPX500 1d (^GSPC) | İç | 134 | 30.6% | 1.00 | -4.09% | -36.56% | 46.92% | -33.92% |  |
| F1 Fiyat-EMA50 tarafı | SPX500 1d (^GSPC) | İç | 18 | 16.7% | 0.35 | -27.72% | -34.51% | 46.92% | -33.92% | yetersiz örnek |
| F2 EMA200 rejim | SPX500 1d (^GSPC) | İç | 11 | 27.3% | 0.68 | -8.43% | -22.02% | 46.92% | -33.92% | yetersiz örnek |
| F3 MA dizilimi EMA20>50>200 | SPX500 1d (^GSPC) | İç | 7 | 14.3% | 0.34 | -11.36% | -21.55% | 46.92% | -33.92% | yetersiz örnek |
| F4 EMA50-100 bandında işlem yok | SPX500 1d (^GSPC) | İç | 18 | 16.7% | 0.35 | -27.72% | -34.51% | 46.92% | -33.92% | yetersiz örnek |
| F5 Yavaş MA (EMA50) eğimi | SPX500 1d (^GSPC) | İç | 17 | 17.6% | 0.37 | -25.91% | -32.87% | 46.92% | -33.92% | yetersiz örnek |
| F6 Sermaye eğrisi SMA(10) üstü | SPX500 1d (^GSPC) | İç | 8 | 0.0% | 0.00 | -23.21% | -23.21% | 46.92% | -33.92% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | SPX500 1d (^GSPC) | İç | 14 | 21.4% | 0.44 | -20.15% | -29.12% | 46.92% | -33.92% | yetersiz örnek |
| E2 SMA10 iz süren çıkış | SPX500 1d (^GSPC) | İç | 17 | 23.5% | 0.27 | -16.60% | -18.78% | 46.92% | -33.92% | yetersiz örnek |
| G1 Hızlı/yavaş EMA20/50 çaprazı (referans) | SPX500 1d (^GSPC) | Dış | 7 | 42.9% | 2.14 | 11.50% | -16.13% | 53.69% | -18.90% | yetersiz örnek |
| G2 Çapraz + RSI14/MACD onayı | SPX500 1d (^GSPC) | Dış | 7 | 42.9% | 2.14 | 11.50% | -16.13% | 53.69% | -18.90% | yetersiz örnek |
| G3 EMA50/200 altın/ölüm haçı | SPX500 1d (^GSPC) | Dış | 2 | 50.0% | 3.36 | 14.39% | -13.73% | 53.69% | -18.90% | yetersiz örnek |
| G4 Fiyat-SMA20 kesişimi | SPX500 1d (^GSPC) | Dış | 84 | 27.4% | 0.89 | -10.93% | -21.98% | 53.69% | -18.90% |  |
| G5 RSI14 / EMA21(RSI) çaprazı | SPX500 1d (^GSPC) | Dış | 143 | 26.6% | 0.63 | -34.91% | -36.18% | 53.69% | -18.90% |  |
| G6 EMA20 geri çekilme | SPX500 1d (^GSPC) | Dış | 67 | 34.3% | 1.34 | 15.85% | -14.29% | 53.69% | -18.90% |  |
| G7 EMA50 geri çekilme | SPX500 1d (^GSPC) | Dış | 4 | 0.0% | 0.00 | -10.63% | -25.57% | 53.69% | -18.90% | yetersiz örnek |
| G8 EMA20 geri çekilme + mum onayı | SPX500 1d (^GSPC) | Dış | 17 | 41.2% | 1.20 | 3.88% | -23.72% | 53.69% | -18.90% | yetersiz örnek |
| G9 Sıkışma sonrası bant kırılımı | SPX500 1d (^GSPC) | Dış | 18 | 11.1% | 0.39 | -18.63% | -26.99% | 53.69% | -18.90% | yetersiz örnek |
| G10 EMA20 üstü pivot kırılımı | SPX500 1d (^GSPC) | Dış | 43 | 27.9% | 0.69 | -19.34% | -31.54% | 53.69% | -18.90% |  |
| G11a HMA(40) kapanış kırılımı | SPX500 1d (^GSPC) | Dış | 147 | 24.5% | 0.56 | -41.94% | -44.42% | 53.69% | -18.90% |  |
| G11b SMA5 %0,1 eşik + RSI5 kırılımı | SPX500 1d (^GSPC) | Dış | 96 | 32.3% | 0.82 | -16.10% | -26.02% | 53.69% | -18.90% |  |
| G12 Sahte kırılım tuzağı (EMA20) | SPX500 1d (^GSPC) | Dış | 28 | 25.0% | 0.65 | -12.98% | -28.56% | 53.69% | -18.90% | yetersiz örnek |
| G13 Tükenme sonrası EMA20 kısa | SPX500 1d (^GSPC) | Dış | 7 | 28.6% | 0.93 | -1.17% | -11.92% | 53.69% | -18.90% | yetersiz örnek |
| G14 MA zarfı (EMA5 High/Low) | SPX500 1d (^GSPC) | Dış | 88 | 30.7% | 0.75 | -22.26% | -31.21% | 53.69% | -18.90% |  |
| G15 Yüzde bantlı EMA20 (%1) | SPX500 1d (^GSPC) | Dış | 35 | 22.9% | 1.21 | 6.49% | -22.78% | 53.69% | -18.90% |  |
| G16 BBMA sadeleştirme (MA5/MA10 + SMA20) | SPX500 1d (^GSPC) | Dış | 29 | 20.7% | 0.73 | -12.63% | -28.12% | 53.69% | -18.90% | yetersiz örnek |
| G17 SMA20'den 2 ATR sapma, ters yön | SPX500 1d (^GSPC) | Dış | 26 | 19.2% | 0.48 | -23.05% | -31.58% | 53.69% | -18.90% | yetersiz örnek |
| G18 Bant dışı kapanış -> bant içi (ortalamaya dönüş) | SPX500 1d (^GSPC) | Dış | 37 | 43.2% | 1.42 | 18.55% | -19.36% | 53.69% | -18.90% |  |
| G19 KAMA kesişimi | SPX500 1d (^GSPC) | Dış | 109 | 26.6% | 0.83 | -16.95% | -29.52% | 53.69% | -18.90% |  |
| F1 Fiyat-EMA50 tarafı | SPX500 1d (^GSPC) | Dış | 7 | 42.9% | 2.14 | 11.50% | -16.13% | 53.69% | -18.90% | yetersiz örnek |
| F2 EMA200 rejim | SPX500 1d (^GSPC) | Dış | 4 | 75.0% | 8.09 | 20.71% | -8.30% | 53.69% | -18.90% | yetersiz örnek |
| F3 MA dizilimi EMA20>50>200 | SPX500 1d (^GSPC) | Dış | 2 | 100.0% | ∞ | 8.88% | -6.10% | 53.69% | -18.90% | yetersiz örnek |
| F4 EMA50-100 bandında işlem yok | SPX500 1d (^GSPC) | Dış | 6 | 50.0% | 3.22 | 15.63% | -16.13% | 53.69% | -18.90% | yetersiz örnek |
| F5 Yavaş MA (EMA50) eğimi | SPX500 1d (^GSPC) | Dış | 7 | 42.9% | 2.14 | 11.50% | -16.13% | 53.69% | -18.90% | yetersiz örnek |
| F6 Sermaye eğrisi SMA(10) üstü | SPX500 1d (^GSPC) | Dış | 1 | 0.0% | 0.00 | -3.57% | -3.57% | 53.69% | -18.90% | yetersiz örnek |
| E1 Ters çaprazda çıkış (flat) | SPX500 1d (^GSPC) | Dış | 4 | 75.0% | 6.37 | 19.77% | -7.03% | 53.69% | -18.90% | yetersiz örnek |
| E2 SMA10 iz süren çıkış | SPX500 1d (^GSPC) | Dış | 7 | 57.1% | 2.13 | 5.10% | -4.52% | 53.69% | -18.90% | yetersiz örnek |

## Al-ve-tut (aynı dönemler, aynı maliyet)

| Seri | Dönem | Başlangıç | Bitiş | Bar | Getiri | Maks. düşüş |
|---|---|---|---|---|---|---|
| BTC 1d | İç | 2020-01-01 | 2023-12-31 | 1461 | 486.84% | -76.63% |
| BTC 1d | Dış | 2024-01-01 | 2026-12-05 | 1070 | 2.95% | -65.03% |
| BTC 4h | İç | 2020-01-01 | 2023-12-31 | 8765 | 486.84% | -77.04% |
| BTC 4h | Dış | 2024-01-01 | 2026-12-05 | 6420 | 3.15% | -66.30% |
| ETH 1d | İç | 2020-01-01 | 2023-12-31 | 1461 | 1664.23% | -79.30% |
| ETH 1d | Dış | 2024-01-01 | 2026-12-05 | 1070 | -41.33% | -72.25% |
| ETH 4h | İç | 2020-01-01 | 2023-12-31 | 8765 | 1664.23% | -81.12% |
| ETH 4h | Dış | 2024-01-01 | 2026-12-05 | 6420 | -41.38% | -73.35% |
| XAUUSD 1d (GC=F) | İç | 2020-01-02 | 2023-12-29 | 1007 | 36.39% | -21.19% |
| XAUUSD 1d (GC=F) | Dış | 2024-01-02 | 2026-12-04 | 737 | 82.42% | -33.90% |
| Brent 1d (BZ=F) | İç | 2020-01-02 | 2023-12-29 | 1007 | 15.83% | -71.95% |
| Brent 1d (BZ=F) | Dış | 2024-01-02 | 2026-12-04 | 737 | 18.61% | -39.53% |
| SPX500 1d (^GSPC) | İç | 2020-01-02 | 2023-12-29 | 1006 | 46.92% | -33.92% |
| SPX500 1d (^GSPC) | Dış | 2024-01-02 | 2026-12-04 | 735 | 53.69% | -18.90% |

## Uyarılar

- 28 varyant × 7 seri kombinasyonunda çoklu test düzeltmesi yapılmadı; dış örneklemde PF eşiğini geçen bazı satırlar şans olabilir.
- Yukarıdaki geçen satırların çoğu günlük (1d) seriden; 4h satırları tabloda ayrıca bakılmalı.
- Bu tablolar bir strateji seçimi veya canlı kullanım önerisi değildir.
