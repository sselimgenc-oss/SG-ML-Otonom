# Sinyal hunisi teşhisi (yalnız DEV, v2 config)

Komut: `scripts/teshis.py` (2026-12-04 PAXG spot dönemi config'iyle koşuldu; script futures-only kararından sonra kaldırıldı, git geçmişinde). XAU bölümü PAXG spot dönemine aittir; güncel config'te XAU/SPX/OIL dev yok.
Config: `config_v2.yaml` + `inst_cfg`. Veri: `dev_slice` (BTC 2020-01..2025-11, XAU 2020-09..2025-11, SPX/OIL tüm veri 2026-04..2026-11); holdout kullanılmadı.
Yöntem: `build_frames`, `candidates`, `plan_trade`, `simulate` yeniden kullanıldı. `strategy._setups` içindeki ara aşamalar koddan ayrı ölçülemediği için
koşullar scriptte AYNEN yeniden hesaplandı; sonuç `candidates()` satır sayısıyla ve yürütme döngüsü `backtest.run()` işlem sayısıyla `assert` ile doğrulandı (tutarlı).
Yürütme aşaması `backtest.run` döngüsünün kopyasıdır (neden ayrımı için): sıra = açık pozisyon -> maliyet filtresi (`plan_trade` None) -> veri sonu -> işlem.
Not: "üst üste binme" tek-pozisyon kuralı ve aynı barda 1h/15m öncelik elemesini birlikte kapsar. Sütunlar kümülatiftir (her sütun öncekinin altkümesi); long+short toplamı.
Stop mesafesi/maliyet R: giriş = sinyal sonrası 15m open; maliyet = (2·taker + 2·slip)·giriş / risk (`plan_trade`'in filtre formülü).

### BTC  (dev 2020-01-01..2025-11-30, 207456 adet 15m bar)

Hunisi (kümülatif; yan = long+short toplamı):

| tf | setup | bar | htf_trend!=0 | trend_side | h1_ema_onay | pb_touch | pb_trig | stop_min_atr | bo_donchian | range_filtre | aday |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 15m | pullback | 207456 | 132672 | 132672 | 109020 | 45597 | 10563 | 10562 | - | - | 10562 |
| 15m | breakout | 207456 | 132672 | 132672 | 109020 | - | - | - | 4838 | 3274 | 3274 |
| 1h | pullback | 51864 | 33168 | 33168 | - | 15670 | 3242 | 3242 | - | - | 3242 |
| 1h | breakout | 51864 | 33168 | 33168 | - | - | - | - | 1633 | 1015 | 1015 |

Yürütme aşamaları (backtest.run sırasıyla, her aday tek nedenle düşer):

| tf | setup | aday | üst üste binme (açık pozisyon) | maliyet filtresi >0.15R | veri sonu | işlem | (bağımsız: maliyet>0.15R aday) |
|---|---|---|---|---|---|---|---|
| 15m | breakout | 3274 | 2999 | 124 | 0 | 151 | 437/3274 |
| 15m | pullback | 10562 | 9617 | 501 | 0 | 444 | 1592/10562 |
| 1h | breakout | 1015 | 870 | 35 | 0 | 110 | 93/1015 |
| 1h | pullback | 3242 | 2805 | 144 | 0 | 293 | 492/3242 |

Toplam aday 18093 -> işlem 998.  
Medyan yapısal stop mesafesi (taban öncesi, aday): %0.712; taban sonrası: %1.580; tabanın bağladığı aday oranı: 0.91.  
Medyan gidiş-dönüş maliyet (aday): 0.089 R; işlemler: stop %1.924, maliyet 0.073 R.

### XAU  (dev 2020-09-01..2025-11-30, 183939 adet 15m bar)

Hunisi (kümülatif; yan = long+short toplamı):

| tf | setup | bar | htf_trend!=0 | trend_side | h1_ema_onay | pb_touch | pb_trig | stop_min_atr | bo_donchian | range_filtre | aday |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 15m | pullback | 183939 | 113419 | 113419 | 90879 | 44842 | 7577 | 7570 | - | - | 7570 |
| 15m | breakout | 183939 | 113419 | 113419 | 90879 | - | - | - | 2816 | 2082 | 2082 |
| 1h | pullback | 45981 | 28353 | 28353 | - | 15788 | 2573 | 2573 | - | - | 2573 |
| 1h | breakout | 45981 | 28353 | 28353 | - | - | - | - | 1139 | 858 | 858 |

Yürütme aşamaları (backtest.run sırasıyla, her aday tek nedenle düşer):

| tf | setup | aday | üst üste binme (açık pozisyon) | maliyet filtresi >0.15R | veri sonu | işlem | (bağımsız: maliyet>0.15R aday) |
|---|---|---|---|---|---|---|---|
| 15m | breakout | 2082 | 162 | 1917 | 0 | 3 | 2062/2082 |
| 15m | pullback | 7570 | 760 | 6794 | 1 | 15 | 7459/7569 |
| 1h | breakout | 858 | 60 | 798 | 0 | 0 | 854/857 |
| 1h | pullback | 2573 | 218 | 2325 | 0 | 30 | 2494/2572 |

Toplam aday 13083 -> işlem 48.  
Medyan yapısal stop mesafesi (taban öncesi, aday): %0.309; taban sonrası: %0.617; tabanın bağladığı aday oranı: 0.91.  
Medyan gidiş-dönüş maliyet (aday): 0.454 R; işlemler: stop %2.221, maliyet 0.126 R.

### SPX  (dev 2026-04-06..2026-11-30, 22890 adet 15m bar)

Hunisi (kümülatif; yan = long+short toplamı):

| tf | setup | bar | htf_trend!=0 | trend_side | h1_ema_onay | pb_touch | pb_trig | stop_min_atr | bo_donchian | range_filtre | aday |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 15m | pullback | 22890 | 11776 | 11776 | 9716 | 3858 | 919 | 919 | - | - | 919 |
| 15m | breakout | 22890 | 11776 | 11776 | 9716 | - | - | - | 625 | 499 | 499 |
| 1h | pullback | 5722 | 2944 | 2944 | - | 1334 | 292 | 291 | - | - | 291 |
| 1h | breakout | 5722 | 2944 | 2944 | - | - | - | - | 199 | 153 | 153 |

Yürütme aşamaları (backtest.run sırasıyla, her aday tek nedenle düşer):

| tf | setup | aday | üst üste binme (açık pozisyon) | maliyet filtresi >0.15R | veri sonu | işlem | (bağımsız: maliyet>0.15R aday) |
|---|---|---|---|---|---|---|---|
| 15m | breakout | 499 | 60 | 439 | 0 | 0 | 493/499 |
| 15m | pullback | 919 | 148 | 765 | 0 | 6 | 908/919 |
| 1h | breakout | 153 | 22 | 131 | 0 | 0 | 148/153 |
| 1h | pullback | 291 | 53 | 235 | 0 | 3 | 277/291 |

Toplam aday 1862 -> işlem 9.  
Medyan yapısal stop mesafesi (taban öncesi, aday): %0.137; taban sonrası: %0.310; tabanın bağladığı aday oranı: 0.89.  
Medyan gidiş-dönüş maliyet (aday): 0.580 R; işlemler: stop %1.293, maliyet 0.139 R.

### OIL  (dev 2026-04-01..2026-11-30, 23388 adet 15m bar)

Hunisi (kümülatif; yan = long+short toplamı):

| tf | setup | bar | htf_trend!=0 | trend_side | h1_ema_onay | pb_touch | pb_trig | stop_min_atr | bo_donchian | range_filtre | aday |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 15m | pullback | 23388 | 13457 | 13457 | 10461 | 4213 | 906 | 905 | - | - | 905 |
| 15m | breakout | 23388 | 13457 | 13457 | 10461 | - | - | - | 550 | 424 | 424 |
| 1h | pullback | 5847 | 3365 | 3365 | - | 1435 | 322 | 321 | - | - | 321 |
| 1h | breakout | 5847 | 3365 | 3365 | - | - | - | - | 194 | 140 | 140 |

Yürütme aşamaları (backtest.run sırasıyla, her aday tek nedenle düşer):

| tf | setup | aday | üst üste binme (açık pozisyon) | maliyet filtresi >0.15R | veri sonu | işlem | (bağımsız: maliyet>0.15R aday) |
|---|---|---|---|---|---|---|---|
| 15m | breakout | 424 | 387 | 20 | 0 | 17 | 114/424 |
| 15m | pullback | 905 | 806 | 60 | 0 | 39 | 304/905 |
| 1h | breakout | 140 | 127 | 5 | 1 | 7 | 30/140 |
| 1h | pullback | 321 | 264 | 26 | 1 | 30 | 94/321 |

Toplam aday 1790 -> işlem 93.  
Medyan yapısal stop mesafesi (taban öncesi, aday): %0.673; taban sonrası: %1.394; tabanın bağladığı aday oranı: 0.87.  
Medyan gidiş-dönüş maliyet (aday): 0.129 R; işlemler: stop %1.858, maliyet 0.097 R.

## Özet tablo (script çıktısından)

| Enstrüman | aday | işlem | medyan stop % (aday, taban sonrası) | medyan maliyet R (aday) | maliyet>0.15R olan aday oranı | en çok eleyen aşama |
|---|---|---|---|---|---|---|
| BTC | 18093 | 998 | 1.580 | 0.089 | (437+1592+93+492)/18093 = 0.14 | açık pozisyon / üst üste binme (16 291 aday) |
| XAU | 13083 | 48 | 0.617 | 0.454 | (2062+7459+854+2494)/13082 = 0.98 | maliyet filtresi (11 834 aday) |
| SPX | 1862 | 9 | 0.310 | 0.580 | (493+908+148+277)/1862 = 0.98 | maliyet filtresi (1 570 aday) |
| OIL | 1790 | 93 | 1.394 | 0.129 | (114+304+30+94)/1790 = 0.30 | açık pozisyon / üst üste binme (1 584 aday) |

## Bulgular

- Tüm enstrümanlarda ham tetikleyici aşamaları (4h trend, pullback dokunuş+tetik, Donchian) trend!=0 barların yaklaşık %5-8'ini (pullback 15m) aday yapar; `stop_min_atr` (0.5 ATR alt sınır) neredeyse hiç eleme yapmaz (pullback, 15m+1h toplamı: BTC 1, XAU 7, SPX 1, OIL 2 sinyal); breakout `max_range_atr` filtresi breakout tetiklerinin yaklaşık %25-33'ünü eler (BTC 4838->3274 vb.). Üst stop sınırı v2'de yok.
- Yapısal stop tabanı (2·ATR14(1h)) adayların %87-91'inde bağlayıcıdır; yani v2'de stop mesafesi fiilen taban tarafından belirlenir.
- BTC: aday 18093, maliyet filtresi yalnız 804 adayı eler; en büyük eleme tek-pozisyon/üst üste binmedir (16 291 aday) -> 998 işlem.
- XAU: medyan stop %0.617 (taban sonrası), maliyetler BTC'nin ~2 katı (taker 0.001, slip 0.0004) -> medyan maliyet 0.454R; adayların %98'i 0.15R filtresini aşar. Sıralı döngüde 11 834 aday maliyet filtresinde düşer, kalan 48 işlem (15m breakout 3, 15m pullback 15, 1h pullback 30, 1h breakout 0). 48 işlemin nedeni baskın olarak maliyet filtresidir, trend/tetik aşaması değil (13 083 aday var).
- SPX: aday 1862 (dev yalnız ~8 ay); medyan stop %0.310, medyan maliyet 0.580R; adayların %98'i maliyet filtresinde düşer (1 570), 283 üst üste binme, 9 işlem (15m pullback 6, 1h pullback 3). Maliyet varsayımı (slip BTC'nin 2 katı) ve düşük oynaklık (ATR küçük) birlikte etkilidir; bu scriptte hangisinin payı olduğu ayrıştırılmadı.
- OIL: BTC'ye benzer yapı: medyan maliyet 0.129R, maliyet filtresi 111 adayı eler, 1 584 aday üst üste binme ile düşer -> 93 işlem.
- Sonuç: BTC/OIL'de baskın aşama tek-pozisyon/üst üste binme; XAU/SPX'te baskın aşama gidiş-dönüş maliyet / stop > 0.15R filtresidir.
