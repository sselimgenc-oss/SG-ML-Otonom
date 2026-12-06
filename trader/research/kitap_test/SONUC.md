# Kitap stratejileri geri testi (betik çıktısı)

## Veri

| seri | kaynak | ilk | son | bar |
|---|---|---|---|---|
| BTC_1d | Binance BTCUSDT | 2019-01-01 | 2026-12-06 | 2897 |
| BTC_4h | Binance BTCUSDT | 2019-01-01 | 2026-12-06 | 17374 |
| XAU_1d | Yahoo GC=F | 2019-01-02 | 2026-12-04 | 1996 |
| SPX_1d | Yahoo ^GSPC | 2019-01-02 | 2026-12-04 | 1993 |
| PETROL_1d | Yahoo BZ=F (Brent) | 2019-01-02 | 2026-12-04 | 1996 |

Kurallar: motor.py başındaki açıklama. Maliyet taraf başına: BTC 0.07%, XAU 0.03%, SPX 0.03%, PETROL 0.03%. İÇ = 2020-2023, DIŞ = 2024-veri sonu.

## Sayılar

- Kodlanan strateji: 2400 (A: 920, B: 1480)
- Kodlanmayan: 1419 (`kodlanmadi.csv`)
- Çalışırken hata veren strateji×seri: 0 (`hatalar.csv`)
- DIŞ dönemde ≥30 işlem ve PF>1,2 olan strateji×seri: 1416; en az bir seride geçen strateji: 1102
- Aynı seride hem İÇ hem DIŞ dönemde ≥30 işlem ve PF>1,2: 861 strateji×seri, 796 strateji
- UYARI: 2400 strateji × 5 seri denendi; çoklu test düzeltmesi yapılmadı. Bu kadar denemede bir kısmının şansla geçmesi beklenir.

## Al-ve-tut

| seri | donem | al_tut_getiri |
|---|---|---|
| BTC_1d | IC | 4.872 |
| BTC_1d | DIS | 0.011 |
| BTC_4h | IC | 4.852 |
| BTC_4h | DIS | 0.056 |
| XAU_1d | IC | 0.359 |
| XAU_1d | DIS | 0.825 |
| SPX_1d | IC | 0.464 |
| SPX_1d | DIS | 0.538 |
| PETROL_1d | IC | 0.163 |
| PETROL_1d | DIS | 0.207 |


## DIŞ dönemde geçen seri sayısına göre (≥30 işlem, PF>1,2), ilk 50

| index | id | seri_sayisi | seriler | sinif |
|---|---|---|---|---|
| 354 | c-kartlar#235.6 | 4 | BTC_1d, PETROL_1d, SPX_1d, XAU_1d | A |
| 467 | d-kartlar#1179.0 | 4 | BTC_1d, PETROL_1d, SPX_1d, XAU_1d | A |
| 510 | d-kartlar#1301.0 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 503 | d-kartlar#1276.2 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 486 | d-kartlar#122.2 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 80 | a-kartlar#198.1 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 77 | a-kartlar#197.0 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 762 | d-kartlar#2184.4 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 453 | d-kartlar#1121.2 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 153 | a-kartlar#329.3 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 949 | d-kartlar#555.0 | 3 | BTC_1d, PETROL_1d, XAU_1d | A |
| 439 | d-kartlar#1063.4 | 3 | BTC_1d, PETROL_1d, XAU_1d | B |
| 437 | d-kartlar#1061.4 | 3 | BTC_1d, PETROL_1d, XAU_1d | B |
| 436 | d-kartlar#1061.0 | 3 | BTC_1d, PETROL_1d, XAU_1d | B |
| 888 | d-kartlar#324.4 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 914 | d-kartlar#427.2 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 924 | d-kartlar#46.6 | 3 | BTC_1d, SPX_1d, XAU_1d | A |
| 381 | c-kartlar#57.4 | 3 | BTC_1d, PETROL_1d, XAU_1d | B |
| 937 | d-kartlar#49.6 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 851 | d-kartlar#2505.3 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 599 | d-kartlar#1580.4 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 609 | d-kartlar#1622.0 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 618 | d-kartlar#1657.2 | 3 | PETROL_1d, SPX_1d, XAU_1d | B |
| 125 | a-kartlar#283.3 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 560 | d-kartlar#146.1 | 3 | BTC_1d, PETROL_1d, SPX_1d | B |
| 107 | a-kartlar#239.3 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 635 | d-kartlar#1724.5 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 128 | a-kartlar#287.0 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 646 | d-kartlar#1746.2 | 3 | BTC_1d, BTC_4h, XAU_1d | A |
| 514 | d-kartlar#1307.4 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 647 | d-kartlar#175.2 | 3 | BTC_1d, PETROL_1d, XAU_1d | B |
| 681 | d-kartlar#1911.3 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 702 | d-kartlar#197.5 | 3 | BTC_1d, PETROL_1d, XAU_1d | B |
| 704 | d-kartlar#1978.1 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 711 | d-kartlar#1996.0 | 3 | BTC_1d, SPX_1d, XAU_1d | A |
| 718 | d-kartlar#2005.1 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 723 | d-kartlar#2030.1 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 742 | d-kartlar#2104.0 | 3 | BTC_1d, PETROL_1d, XAU_1d | B |
| 87 | a-kartlar#201.5 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 102 | a-kartlar#230.1 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 342 | c-kartlar#224.0 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 24 | a-kartlar#13.5 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 1053 | d-kartlar#91.1 | 3 | BTC_1d, BTC_4h, PETROL_1d | B |
| 989 | d-kartlar#681.0 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 334 | c-kartlar#213.0 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 278 | c-kartlar#143.0 | 3 | BTC_1d, PETROL_1d, XAU_1d | B |
| 219 | b-kartlar#23.3 | 3 | BTC_1d, SPX_1d, XAU_1d | A |
| 236 | b-kartlar#8.1 | 3 | BTC_1d, PETROL_1d, SPX_1d | B |
| 331 | c-kartlar#212.1 | 3 | BTC_1d, SPX_1d, XAU_1d | B |
| 264 | c-kartlar#124.5 | 3 | BTC_1d, SPX_1d, XAU_1d | B |


## Hem İÇ hem DIŞ dönemde geçenler

| index | id | sinif | seri | donem | n | kazanma | pf | getiri | maks_dusus |
|---|---|---|---|---|---|---|---|---|---|
| 221 | d-kartlar#1339.0 | A | BTC_1d | DIS | 33 | 0.545 | 4.700 | 6.295 | -0.322 |
| 307 | d-kartlar#2428.3 | A | BTC_4h | DIS | 34 | 0.324 | 3.956 | 3.708 | -0.351 |
| 77 | a-kartlar#340.0 | A | BTC_4h | DIS | 34 | 0.265 | 3.919 | 2.286 | -0.306 |
| 182 | d-kartlar#761.6 | A | BTC_4h | DIS | 32 | 0.312 | 3.901 | 3.145 | -0.324 |
| 273 | d-kartlar#1954.4 | A | BTC_4h | DIS | 41 | 0.268 | 3.308 | 2.868 | -0.334 |
| 274 | d-kartlar#1965.6 | A | BTC_4h | DIS | 41 | 0.268 | 3.308 | 2.868 | -0.334 |
| 425 | c-kartlar#28.3 | B | PETROL_1d | DIS | 52 | 0.673 | 3.112 | 1.971 | -0.210 |
| 693 | d-kartlar#1206.0 | B | PETROL_1d | DIS | 52 | 0.673 | 3.112 | 1.971 | -0.210 |
| 683 | d-kartlar#1092.5 | B | PETROL_1d | DIS | 52 | 0.673 | 3.112 | 1.971 | -0.210 |
| 708 | d-kartlar#1300.0 | B | PETROL_1d | DIS | 52 | 0.673 | 3.112 | 1.971 | -0.210 |
| 495 | c-kartlar#183.3 | B | BTC_4h | DIS | 36 | 0.361 | 3.101 | 1.830 | -0.274 |
| 458 | c-kartlar#102.1 | B | BTC_4h | DIS | 36 | 0.361 | 3.101 | 1.830 | -0.274 |
| 473 | c-kartlar#133.2 | B | BTC_1d | DIS | 32 | 0.438 | 3.018 | 1.852 | -0.290 |
| 652 | d-kartlar#901.2 | B | BTC_1d | DIS | 32 | 0.375 | 2.976 | 2.790 | -0.418 |
| 266 | d-kartlar#1745.2 | A | BTC_1d | DIS | 32 | 0.375 | 2.976 | 2.790 | -0.418 |
| 410 | b-kartlar#39.4 | B | BTC_4h | DIS | 37 | 0.243 | 2.965 | 2.240 | -0.346 |
| 191 | d-kartlar#945.5 | A | BTC_4h | DIS | 38 | 0.316 | 2.904 | 2.034 | -0.389 |
| 844 | d-kartlar#2444.0 | B | BTC_4h | DIS | 43 | 0.279 | 2.885 | 2.362 | -0.501 |
| 526 | d-kartlar#3.3 | B | BTC_4h | DIS | 43 | 0.279 | 2.885 | 2.362 | -0.501 |
| 775 | d-kartlar#1949.6 | B | BTC_4h | DIS | 39 | 0.282 | 2.831 | 2.122 | -0.419 |
| 578 | d-kartlar#374.4 | B | BTC_4h | DIS | 39 | 0.282 | 2.831 | 2.122 | -0.419 |
| 560 | d-kartlar#210.3 | B | BTC_4h | DIS | 39 | 0.282 | 2.831 | 2.122 | -0.419 |
| 480 | c-kartlar#152.1 | B | BTC_4h | DIS | 39 | 0.282 | 2.831 | 2.122 | -0.419 |
| 496 | c-kartlar#183.5 | B | BTC_4h | DIS | 39 | 0.282 | 2.831 | 2.122 | -0.419 |
| 464 | c-kartlar#109.4 | B | BTC_4h | DIS | 39 | 0.282 | 2.831 | 2.122 | -0.419 |
| 472 | c-kartlar#133.1 | B | BTC_4h | DIS | 39 | 0.282 | 2.831 | 2.122 | -0.419 |
| 217 | d-kartlar#1145.2 | A | BTC_1d | DIS | 33 | 0.364 | 2.738 | 2.505 | -0.418 |
| 55 | a-kartlar#211.2 | A | BTC_1d | DIS | 30 | 0.367 | 2.667 | 2.033 | -0.414 |
| 721 | d-kartlar#1383.2 | B | BTC_1d | DIS | 35 | 0.457 | 2.657 | 2.750 | -0.304 |
| 547 | d-kartlar#151.3 | B | BTC_4h | DIS | 41 | 0.268 | 2.640 | 1.846 | -0.431 |
| 673 | d-kartlar#1029.0 | B | BTC_1d | DIS | 45 | 0.533 | 2.607 | 2.926 | -0.264 |
| 677 | d-kartlar#1061.0 | B | PETROL_1d | DIS | 67 | 0.687 | 2.596 | 2.007 | -0.244 |
| 679 | d-kartlar#1061.4 | B | PETROL_1d | DIS | 67 | 0.687 | 2.596 | 2.007 | -0.244 |
| 119 | d-kartlar#122.6 | A | BTC_4h | DIS | 53 | 0.377 | 2.577 | 2.690 | -0.239 |
| 589 | d-kartlar#482.2 | B | BTC_4h | DIS | 43 | 0.279 | 2.566 | 1.846 | -0.411 |
| 71 | a-kartlar#316.0 | A | BTC_4h | DIS | 72 | 0.319 | 2.559 | 3.660 | -0.358 |
| 525 | c-kartlar#234.3 | B | BTC_4h | DIS | 36 | 0.222 | 2.527 | 1.405 | -0.408 |
| 413 | b-kartlar#58.0 | B | BTC_4h | DIS | 46 | 0.261 | 2.526 | 0.976 | -0.207 |
| 440 | c-kartlar#67.3 | B | BTC_1d | DIS | 30 | 0.500 | 2.513 | 1.558 | -0.439 |
| 244 | d-kartlar#1716.0 | A | BTC_4h | DIS | 49 | 0.224 | 2.507 | 2.174 | -0.432 |
| 254 | d-kartlar#2050.1 | A | BTC_4h | DIS | 49 | 0.224 | 2.507 | 2.174 | -0.432 |
| 764 | d-kartlar#1864.0 | B | BTC_4h | DIS | 31 | 0.387 | 2.491 | 1.059 | -0.295 |
| 13 | a-kartlar#47.0 | A | BTC_1d | DIS | 31 | 0.387 | 2.486 | 1.452 | -0.366 |
| 7 | a-kartlar#19.2 | A | BTC_1d | DIS | 35 | 0.314 | 2.470 | 1.653 | -0.424 |
| 280 | d-kartlar#2271.4 | A | BTC_1d | DIS | 39 | 0.359 | 2.466 | 2.447 | -0.358 |
| 474 | c-kartlar#135.1 | B | BTC_4h | DIS | 59 | 0.339 | 2.465 | 2.307 | -0.230 |
| 787 | d-kartlar#2030.0 | B | BTC_1d | DIS | 40 | 0.475 | 2.447 | 2.161 | -0.323 |
| 684 | d-kartlar#1092.6 | B | BTC_4h | DIS | 37 | 0.270 | 2.444 | 1.425 | -0.341 |
| 343 | a-kartlar#126.5 | B | BTC_4h | DIS | 38 | 0.289 | 2.357 | 1.144 | -0.453 |
| 812 | d-kartlar#2223.1 | B | BTC_4h | DIS | 68 | 0.279 | 2.355 | 2.178 | -0.356 |


## Kodlanmama nedenleri

| neden | count |
|---|---|
| filtre | 613 |
| saat penceresi | 331 |
| çoklu varlık | 154 |
| saat penceresi (Z) | 77 |
| tanımsız kavram | 61 |
| vadeli verisi yok | 54 |
| risk/çıkış/emir yönetimi | 23 |
| çoklu varlık (M) | 23 |
| vadeli verisi yok (F) | 14 |
| çıkış kuralı | 12 |
| mekanikleştirilemiyor | 8 |
| saat penceresi (takvim) | 7 |
| çoklu varlık + vadeli verisi yok | 3 |
| yalnız zaman bazlı çıkış kuralı | 2 |
| açılış boşluğunda giriş | 2 |
| vadeli verisi yok (F); çoklu varlık (M) | 2 |
| alt zaman dilimi (1m/5m) verisi yok; tek df ile 3 zaman dilimi kurulamaz | 1 |
| giriş kuralı değil | 1 |
| formasyon tanımı yok | 1 |
| alt zaman dilimi (15m) verisi yok; 1h+15m ikili kurulamaz | 1 |
| saat penceresi; çoklu varlık | 1 |
| ölçüm/istatistik önerisi, giriş koşulu yok | 1 |
| beş sinyalin tanımı kartta yok; yalnız genel fikir | 1 |
| meta rejim aktivasyonu | 1 |
| formasyon tanımı yok ('yukarıdaki kalıplar' atıf), giriş koşulu yok | 1 |
| çıkış kuralı testi | 1 |
| yalnız stop yönetimi | 1 |
| sinyalsiz sabit aralıklı alım (DCA) | 1 |
| giriş ölçeklendirme/DCA | 1 |
| sepet içi göreli düşüş sıralaması gerekir (çoklu varlık), tek varlıkla kurulamaz | 1 |
| yalnız çıkış/giriş-yasağı kuralı | 1 |
| ATR ile varlık eleme/sıralama | 1 |
| genel tetik+filtre şablonu | 1 |
| ML özelliği/ileri getiri ölçümü | 1 |
| yalnız izleyen stop (çıkış) kuralı | 1 |
| Ichimoku periyodu kartta yok ve üst zaman dilimi filtresi | 1 |
| çıkış/yönetim kuralı | 1 |
| etiket/özellik | 1 |
| emir geçerlilik kuralı | 1 |
| Hilbert/sinewave formülü kartta yok | 1 |
| risk kuralı | 1 |
| onay mantığı tanımsız | 1 |
| risk/stop kuralı | 1 |
| etiket | 1 |
| pozisyon yönetimi | 1 |
| çıkış kuralı karşılaştırması | 1 |
| yön yok, mekanikleştirilemiyor | 1 |
| filtre/seviye | 1 |
| filtre/etiket | 1 |

