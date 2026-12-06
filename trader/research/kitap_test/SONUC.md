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

- Kodlanan strateji: 920 (A: 920, B: 0)
- Kodlanmayan: 977 (`kodlanmadi.csv`)
- Çalışırken hata veren strateji×seri: 0 (`hatalar.csv`)
- DIŞ dönemde ≥30 işlem ve PF>1,2 olan strateji×seri: 520; en az bir seride geçen strateji: 430
- Aynı seride hem İÇ hem DIŞ dönemde ≥30 işlem ve PF>1,2: 313 strateji×seri, 298 strateji
- UYARI: 920 strateji × 5 seri denendi; çoklu test düzeltmesi yapılmadı. Bu kadar denemede bir kısmının şansla geçmesi beklenir.

## Al-ve-tut

| seri | donem | al_tut_getiri |
|---|---|---|
| BTC_1d | IC | 4.872 |
| BTC_1d | DIS | 0.002 |
| BTC_4h | IC | 4.852 |
| BTC_4h | DIS | 0.046 |
| XAU_1d | IC | 0.359 |
| XAU_1d | DIS | 0.825 |
| SPX_1d | IC | 0.464 |
| SPX_1d | DIS | 0.538 |
| PETROL_1d | IC | 0.163 |
| PETROL_1d | DIS | 0.207 |


## DIŞ dönemde geçen seri sayısına göre (≥30 işlem, PF>1,2), ilk 50

| index | id | seri_sayisi | seriler | sinif |
|---|---|---|---|---|
| 172 | d-kartlar#1179.0 | 4 | BTC_1d, PETROL_1d, SPX_1d, XAU_1d | A |
| 137 | c-kartlar#235.6 | 4 | BTC_1d, PETROL_1d, SPX_1d, XAU_1d | A |
| 142 | c-kartlar#40.1 | 3 | BTC_1d, BTC_4h, PETROL_1d | A |
| 351 | d-kartlar#46.6 | 3 | BTC_1d, SPX_1d, XAU_1d | A |
| 271 | d-kartlar#1996.0 | 3 | BTC_1d, SPX_1d, XAU_1d | A |
| 241 | d-kartlar#1746.2 | 3 | BTC_1d, BTC_4h, XAU_1d | A |
| 103 | b-kartlar#23.3 | 3 | BTC_1d, SPX_1d, XAU_1d | A |
| 369 | d-kartlar#555.0 | 3 | BTC_1d, PETROL_1d, XAU_1d | A |
| 287 | d-kartlar#213.5 | 2 | BTC_4h, SPX_1d | A |
| 95 | a-kartlar#77.4 | 2 | BTC_1d, XAU_1d | A |
| 352 | d-kartlar#460.0 | 2 | BTC_1d, PETROL_1d | A |
| 92 | a-kartlar#74.3 | 2 | BTC_1d, XAU_1d | A |
| 90 | a-kartlar#72.0 | 2 | SPX_1d, XAU_1d | A |
| 88 | a-kartlar#54.0 | 2 | BTC_1d, XAU_1d | A |
| 179 | d-kartlar#1206.1 | 2 | BTC_1d, SPX_1d | A |
| 84 | a-kartlar#46.0 | 2 | BTC_1d, XAU_1d | A |
| 358 | d-kartlar#480.3 | 2 | BTC_1d, SPX_1d | A |
| 97 | a-kartlar#77.7 | 2 | SPX_1d, XAU_1d | A |
| 278 | d-kartlar#2040.2 | 2 | BTC_1d, XAU_1d | A |
| 76 | a-kartlar#341.0 | 2 | PETROL_1d, XAU_1d | A |
| 398 | d-kartlar#902.0 | 2 | BTC_1d, BTC_4h | A |
| 190 | d-kartlar#1332.0 | 2 | BTC_1d, SPX_1d | A |
| 403 | d-kartlar#929.6 | 2 | BTC_1d, XAU_1d | A |
| 404 | d-kartlar#93.0 | 2 | BTC_1d, XAU_1d | A |
| 64 | a-kartlar#3.0 | 2 | SPX_1d, XAU_1d | A |
| 269 | d-kartlar#1965.5 | 2 | BTC_1d, SPX_1d | A |
| 56 | a-kartlar#245.5 | 2 | BTC_1d, XAU_1d | A |
| 201 | d-kartlar#1442.2 | 2 | BTC_1d, BTC_4h | A |
| 282 | d-kartlar#2066.1 | 2 | BTC_1d, XAU_1d | A |
| 312 | d-kartlar#2423.0 | 2 | BTC_1d, XAU_1d | A |
| 315 | d-kartlar#2433.6 | 2 | BTC_1d, XAU_1d | A |
| 138 | c-kartlar#24.3 | 2 | BTC_1d, BTC_4h | A |
| 150 | c-kartlar#59.5 | 2 | BTC_1d, BTC_4h | A |
| 133 | c-kartlar#202.1 | 2 | BTC_1d, XAU_1d | A |
| 328 | d-kartlar#2513.3 | 2 | BTC_1d, BTC_4h | A |
| 123 | c-kartlar#14.1 | 2 | PETROL_1d, SPX_1d | A |
| 119 | c-kartlar#108.4 | 2 | PETROL_1d, SPX_1d | A |
| 235 | d-kartlar#1728.2 | 2 | BTC_1d, BTC_4h | A |
| 164 | d-kartlar#1063.0 | 2 | BTC_1d, XAU_1d | A |
| 100 | a-kartlar#82.0 | 2 | BTC_1d, XAU_1d | A |
| 336 | d-kartlar#336.0 | 2 | BTC_1d, BTC_4h | A |
| 337 | d-kartlar#345.1 | 2 | PETROL_1d, XAU_1d | A |
| 338 | d-kartlar#345.5 | 2 | BTC_1d, PETROL_1d | A |
| 166 | d-kartlar#1114.0 | 2 | BTC_1d, XAU_1d | A |
| 291 | d-kartlar#2180.1 | 2 | BTC_1d, XAU_1d | A |
| 342 | d-kartlar#374.1 | 2 | BTC_1d, XAU_1d | A |
| 170 | d-kartlar#1145.2 | 2 | BTC_1d, BTC_4h | A |
| 346 | d-kartlar#430.4 | 2 | BTC_1d, BTC_4h | A |
| 347 | d-kartlar#432.0 | 2 | BTC_1d, XAU_1d | A |
| 53 | a-kartlar#239.2 | 2 | BTC_1d, BTC_4h | A |


## Hem İÇ hem DIŞ dönemde geçenler

| index | id | sinif | seri | donem | n | kazanma | pf | getiri | maks_dusus |
|---|---|---|---|---|---|---|---|---|---|
| 222 | d-kartlar#1339.0 | A | BTC_1d | DIS | 33 | 0.545 | 4.708 | 6.323 | -0.322 |
| 308 | d-kartlar#2428.3 | A | BTC_4h | DIS | 34 | 0.324 | 3.964 | 3.725 | -0.351 |
| 77 | a-kartlar#340.0 | A | BTC_4h | DIS | 34 | 0.265 | 3.929 | 2.299 | -0.306 |
| 183 | d-kartlar#761.6 | A | BTC_4h | DIS | 32 | 0.312 | 3.910 | 3.160 | -0.324 |
| 274 | d-kartlar#1954.4 | A | BTC_4h | DIS | 41 | 0.268 | 3.316 | 2.887 | -0.334 |
| 275 | d-kartlar#1965.6 | A | BTC_4h | DIS | 41 | 0.268 | 3.316 | 2.887 | -0.334 |
| 267 | d-kartlar#1745.2 | A | BTC_1d | DIS | 32 | 0.375 | 2.982 | 2.804 | -0.418 |
| 192 | d-kartlar#945.5 | A | BTC_4h | DIS | 38 | 0.316 | 2.913 | 2.049 | -0.389 |
| 218 | d-kartlar#1145.2 | A | BTC_1d | DIS | 33 | 0.364 | 2.744 | 2.518 | -0.418 |
| 55 | a-kartlar#211.2 | A | BTC_1d | DIS | 30 | 0.367 | 2.673 | 2.044 | -0.414 |
| 120 | d-kartlar#122.6 | A | BTC_4h | DIS | 53 | 0.377 | 2.583 | 2.705 | -0.239 |
| 71 | a-kartlar#316.0 | A | BTC_4h | DIS | 72 | 0.319 | 2.564 | 3.679 | -0.358 |
| 255 | d-kartlar#2050.1 | A | BTC_4h | DIS | 49 | 0.224 | 2.512 | 2.186 | -0.432 |
| 245 | d-kartlar#1716.0 | A | BTC_4h | DIS | 49 | 0.224 | 2.512 | 2.186 | -0.432 |
| 13 | a-kartlar#47.0 | A | BTC_1d | DIS | 31 | 0.387 | 2.486 | 1.452 | -0.366 |
| 7 | a-kartlar#19.2 | A | BTC_1d | DIS | 35 | 0.314 | 2.477 | 1.664 | -0.424 |
| 281 | d-kartlar#2271.4 | A | BTC_1d | DIS | 39 | 0.359 | 2.470 | 2.459 | -0.358 |
| 37 | a-kartlar#141.0 | A | BTC_1d | DIS | 38 | 0.316 | 2.348 | 1.824 | -0.387 |
| 148 | d-kartlar#415.1 | A | BTC_4h | DIS | 70 | 0.314 | 2.323 | 2.559 | -0.305 |
| 129 | d-kartlar#151.0 | A | BTC_4h | DIS | 47 | 0.213 | 2.318 | 1.687 | -0.355 |
| 31 | a-kartlar#117.5 | A | BTC_4h | DIS | 36 | 0.194 | 2.314 | 1.129 | -0.359 |
| 139 | d-kartlar#460.6 | A | BTC_1d | DIS | 33 | 0.333 | 2.260 | 1.930 | -0.497 |
| 156 | d-kartlar#555.0 | A | BTC_1d | DIS | 41 | 0.317 | 2.242 | 1.836 | -0.344 |
| 79 | b-kartlar#9.0 | A | BTC_4h | DIS | 93 | 0.290 | 2.238 | 2.873 | -0.261 |
| 113 | c-kartlar#235.6 | A | BTC_1d | DIS | 67 | 0.209 | 2.228 | 2.019 | -0.377 |
| 5 | a-kartlar#18.0 | A | BTC_1d | DIS | 36 | 0.417 | 2.213 | 2.096 | -0.488 |
| 169 | d-kartlar#967.0 | A | BTC_1d | DIS | 31 | 0.355 | 2.212 | 1.690 | -0.373 |
| 193 | d-kartlar#967.1 | A | BTC_4h | DIS | 36 | 0.222 | 2.210 | 1.033 | -0.333 |
| 259 | d-kartlar#2099.0 | A | BTC_4h | DIS | 70 | 0.243 | 2.176 | 1.903 | -0.312 |
| 251 | d-kartlar#1741.0 | A | BTC_4h | DIS | 70 | 0.243 | 2.176 | 1.903 | -0.312 |
| 227 | d-kartlar#1197.2 | A | BTC_1d | DIS | 33 | 0.333 | 2.170 | 1.477 | -0.499 |
| 49 | a-kartlar#191.4 | A | BTC_1d | DIS | 47 | 0.340 | 2.163 | 1.873 | -0.327 |
| 293 | d-kartlar#2513.3 | A | BTC_1d | DIS | 31 | 0.323 | 2.129 | 1.436 | -0.505 |
| 2 | a-kartlar#4.4 | A | BTC_4h | DIS | 32 | 0.219 | 2.071 | 0.601 | -0.226 |
| 249 | d-kartlar#1728.6 | A | BTC_4h | DIS | 64 | 0.281 | 2.068 | 1.847 | -0.315 |
| 75 | a-kartlar#331.6 | A | BTC_4h | DIS | 64 | 0.281 | 2.068 | 1.847 | -0.315 |
| 58 | a-kartlar#219.5 | A | BTC_4h | DIS | 64 | 0.281 | 2.068 | 1.847 | -0.315 |
| 285 | d-kartlar#2340.1 | A | BTC_4h | DIS | 64 | 0.281 | 2.068 | 1.847 | -0.315 |
| 152 | d-kartlar#458.1 | A | BTC_4h | DIS | 64 | 0.281 | 2.068 | 1.847 | -0.315 |
| 250 | d-kartlar#1753.6 | A | BTC_4h | DIS | 64 | 0.281 | 2.068 | 1.847 | -0.315 |
| 9 | a-kartlar#19.3 | A | BTC_4h | DIS | 41 | 0.220 | 2.066 | 0.861 | -0.382 |
| 190 | d-kartlar#929.0 | A | BTC_4h | DIS | 34 | 0.176 | 2.061 | 0.804 | -0.482 |
| 73 | a-kartlar#330.1 | A | BTC_4h | DIS | 41 | 0.220 | 2.055 | 0.904 | -0.448 |
| 261 | d-kartlar#2161.2 | A | BTC_4h | DIS | 40 | 0.225 | 2.054 | 0.988 | -0.481 |
| 247 | d-kartlar#1728.2 | A | BTC_1d | DIS | 33 | 0.424 | 2.050 | 1.345 | -0.521 |
| 153 | d-kartlar#462.2 | A | BTC_4h | DIS | 82 | 0.341 | 2.042 | 2.453 | -0.445 |
| 295 | ml-kartlar#4.0 | A | BTC_4h | DIS | 52 | 0.231 | 2.040 | 1.353 | -0.378 |
| 143 | d-kartlar#283.1 | A | BTC_4h | DIS | 59 | 0.203 | 2.029 | 1.359 | -0.372 |
| 144 | d-kartlar#345.5 | A | BTC_1d | DIS | 31 | 0.484 | 2.024 | 1.134 | -0.368 |
| 197 | d-kartlar#1179.0 | A | BTC_1d | DIS | 81 | 0.235 | 2.012 | 1.689 | -0.379 |


## Kodlanmama nedenleri

| neden | count |
|---|---|
| filtre | 348 |
| saat penceresi | 331 |
| çoklu varlık | 154 |
| vadeli verisi yok | 54 |
| risk/çıkış/emir yönetimi | 23 |
| çıkış kuralı | 12 |
| mekanikleştirilemiyor | 8 |
| saat penceresi (takvim) | 7 |
| çoklu varlık + vadeli verisi yok | 3 |
| yalnız zaman bazlı çıkış kuralı | 2 |
| açılış boşluğunda giriş | 2 |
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

