# FAZ E7 — Denetlenmiş Çift Dönem (2015–2020 vs 2020–2026) Backtest Özeti

- **Üretim (UTC):** `2026-12-15T01:59:47Z` | **Süre:** `100.428 sn`
- **Enstrüman:** `98` / `98` | **Taranan Bar:** `620929`
- **Holdout Kilidi:** `< 2026-05-01T00:00:00Z` | **ERA1:** `2015–2020` | **ERA2:** `2020–2026`
- **Ham Sinyal:** `246079` (Çekirdek 8: `54615`, Aday 24: `191464`)
- **Atlanan Sinyaller:** `no_future=0`, `gap_below_stop=466`, `delay_below_stop=0`, `zero_risk=0` | **Değerlendirilen:** `245613`

## Senaryo Karşılaştırma Özeti

| Senaryo | Giriş Fiyatı | Maliyet | İşlem Sayısı | Forced MTM | ERA1→ERA2 Sınır Geçen | DUAL_ERA_WINNER |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `next_open_1x` | `fut[0].open` | `1x` | 982452 | 5859 | 7272 (3.2%) | **356** |
| `next_open_2x_cost` | `fut[0].open` | `2x` | 982452 | 5859 | 7272 (3.2%) | **296** |
| `next_open_delay_2x` | `min(high, open+0.25*ATR)` | `2x` | 982452 | 6971 | 7512 (3.4%) | **198** |

## İlk 30 DUAL_ERA_WINNER (`next_open_1x` Sıralı — 3 Senaryo Karşılaştırmalı)

| Piyasa | Strateji | Çıkış | N | WR | 1x ExpR | 2x ExpR | Delay+2x ExpR | 1x PF | 1x MaxDD | MTM | ERA1 ExpR (N) | ERA2 ExpR (N) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `commodity_spot` | `C21_STOCH_TREND_PB` | `EX-D` | 381 | 27.8% | 1.3123R | 1.2439R | 1.0627R | 2.92 | 40.69R | 4 | 0.3011R (120) | 1.7772R (261) |
| `bist_equity` | `C16_120BAR_HIGH_PROX_BO` | `EX-D` | 1731 | 38.0% | 0.9877R | 0.9397R | 0.7517R | 2.70 | 81.66R | 20 | 0.9192R (606) | 1.0247R (1125) |
| `bist_equity` | `C09_TURTLE_55_BO` | `EX-D` | 1543 | 39.5% | 0.9712R | 0.9233R | 0.7331R | 2.74 | 61.10R | 20 | 0.8586R (518) | 1.0282R (1025) |
| `bist_equity` | `C23_KAUFMAN_ER_BO` | `EX-D` | 2445 | 36.3% | 0.9145R | 0.8580R | 0.6584R | 2.45 | 167.26R | 28 | 0.5799R (895) | 1.1077R (1550) |
| `commodity_spot` | `C21_STOCH_TREND_PB` | `EX-F` | 381 | 30.7% | 0.9102R | 0.8307R | 0.6585R | 2.37 | 43.55R | 0 | 0.0843R (120) | 1.2899R (261) |
| `bist_equity` | `C06_INSIDE_BAR_BO` | `EX-D` | 1726 | 35.0% | 0.8926R | 0.8252R | 0.6138R | 2.39 | 112.69R | 16 | 0.4793R (742) | 1.2043R (984) |
| `bist_equity` | `C12_NR7_EXPANSION` | `EX-D` | 2273 | 34.2% | 0.8909R | 0.8260R | 0.5968R | 2.39 | 119.05R | 18 | 0.4317R (944) | 1.2170R (1329) |
| `bist_equity` | `C13_NR4_INSIDE_BO` | `EX-D` | 1620 | 33.8% | 0.8681R | 0.7987R | 0.5756R | 2.33 | 107.85R | 12 | 0.4629R (789) | 1.2527R (831) |
| `bist_equity` | `C05_PINBAR_EMA_REJECT` | `EX-D` | 1197 | 27.4% | 0.8477R | 0.7434R | 0.4498R | 2.10 | 110.38R | 5 | 0.2483R (520) | 1.3080R (677) |
| `bist_equity` | `C14_VCP_MINERVINI` | `EX-D` | 356 | 42.4% | 0.8095R | 0.7716R | 0.6445R | 2.74 | 30.86R | 7 | 0.2262R (131) | 1.1492R (225) |
| `commodity_spot` | `C05_PINBAR_EMA_REJECT` | `EX-B` | 222 | 33.8% | 0.7811R | 0.7129R | 0.4010R | 2.13 | 26.65R | 0 | 0.0382R (70) | 1.1233R (152) |
| `commodity_spot` | `C14_VCP_MINERVINI` | `EX-F` | 84 | 51.2% | 0.7708R | 0.7345R | 0.6665R | 2.45 | 9.88R | 0 | 0.1985R (38) | 1.2437R (46) |
| `bist_equity` | `C19_OBV_BREAKOUT` | `EX-D` | 2058 | 42.9% | 0.7564R | 0.7204R | 0.6007R | 2.66 | 86.24R | 30 | 0.4944R (785) | 0.9179R (1273) |
| `commodity_spot` | `C14_VCP_MINERVINI` | `EX-B` | 84 | 45.2% | 0.7426R | 0.7063R | 0.6490R | 2.70 | 7.83R | 0 | 0.2224R (38) | 1.1722R (46) |
| `bist_equity` | `C20_MFI_TREND_PB` | `EX-D` | 383 | 33.9% | 0.7316R | 0.6893R | 0.5307R | 2.50 | 22.68R | 4 | 0.0700R (187) | 1.3628R (196) |
| `crypto` | `C14_VCP_MINERVINI` | `EX-D` | 875 | 36.7% | 0.7198R | 0.6669R | 0.5387R | 2.37 | 53.79R | 8 | 0.9406R (98) | 0.6919R (777) |
| `bist_equity` | `C24_ROLLING_VWAP_RECLAIM` | `EX-D` | 2187 | 34.9% | 0.6946R | 0.6378R | 0.4754R | 2.20 | 117.64R | 16 | 0.2222R (834) | 0.9858R (1353) |
| `bist_equity` | `C21_STOCH_TREND_PB` | `EX-D` | 1608 | 30.5% | 0.6799R | 0.6171R | 0.4121R | 2.17 | 101.32R | 9 | 0.2490R (596) | 0.9337R (1012) |
| `crypto` | `C09_TURTLE_55_BO` | `EX-D` | 3871 | 30.5% | 0.6744R | 0.6166R | 0.4458R | 2.03 | 171.64R | 33 | 0.1573R (333) | 0.7231R (3538) |
| `commodity_spot` | `C08_MACD_ZERO_PB` | `EX-D` | 196 | 37.8% | 0.6699R | 0.6432R | 0.5474R | 2.26 | 17.49R | 3 | 1.0313R (59) | 0.5143R (137) |
| `crypto` | `C13_NR4_INSIDE_BO` | `EX-D` | 4757 | 26.7% | 0.6683R | 0.5817R | 0.3725R | 1.93 | 177.89R | 28 | 0.3370R (559) | 0.7124R (4198) |
| `bist_equity` | `C10_KELTNER_BO` | `EX-D` | 1790 | 44.9% | 0.6603R | 0.6266R | 0.5097R | 2.59 | 45.82R | 19 | 0.4610R (644) | 0.7723R (1146) |
| `bist_equity` | `C08_MACD_ZERO_PB` | `EX-D` | 1073 | 36.4% | 0.6345R | 0.5916R | 0.4575R | 2.17 | 62.89R | 10 | 0.4838R (375) | 0.7155R (698) |
| `bist_equity` | `C04_EMA50_DEEP_PB` | `EX-D` | 2330 | 37.0% | 0.6332R | 0.5855R | 0.4359R | 2.17 | 166.75R | 25 | 0.0900R (933) | 0.9960R (1397) |
| `crypto` | `C16_120BAR_HIGH_PROX_BO` | `EX-D` | 3308 | 31.2% | 0.6289R | 0.5725R | 0.4062R | 1.98 | 135.84R | 24 | 0.1514R (285) | 0.6740R (3023) |
| `bist_equity` | `C18_ADX_DI_CROSS` | `EX-D` | 685 | 38.0% | 0.6289R | 0.5921R | 0.4549R | 2.34 | 24.95R | 8 | 0.0698R (251) | 0.9522R (434) |
| `crypto` | `C24_ROLLING_VWAP_RECLAIM` | `EX-D` | 5737 | 28.6% | 0.6231R | 0.5558R | 0.3778R | 1.99 | 275.88R | 37 | 0.1983R (470) | 0.6610R (5267) |
| `crypto` | `C23_KAUFMAN_ER_BO` | `EX-D` | 5169 | 28.9% | 0.6229R | 0.5524R | 0.3726R | 1.90 | 208.68R | 38 | 0.4779R (457) | 0.6370R (4712) |
| `bist_equity` | `C07_3BAR_PB_REVERSAL` | `EX-D` | 2149 | 35.9% | 0.6198R | 0.5690R | 0.4060R | 2.10 | 98.07R | 13 | 0.3450R (757) | 0.7693R (1392) |
| `crypto` | `C06_INSIDE_BAR_BO` | `EX-D` | 4265 | 27.3% | 0.6125R | 0.5317R | 0.3391R | 1.87 | 267.74R | 30 | 0.6659R (415) | 0.6067R (3850) |

## En Dayanıklı İlk 20 (`next_open_delay_2x` DUAL_ERA_WINNER)

| Piyasa | Strateji | Çıkış | N | WR | Delay+2x ExpR | PF | MaxDD | ERA1 ExpR (N) | ERA2 ExpR (N) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `commodity_spot` | `C21_STOCH_TREND_PB` | `EX-D` | 381 | 26.2% | 1.0627R | 2.47 | 44.59R | 0.0647R (120) | 1.5216R (261) |
| `bist_equity` | `C16_120BAR_HIGH_PROX_BO` | `EX-D` | 1731 | 36.3% | 0.7517R | 2.23 | 105.71R | 0.6838R (606) | 0.7883R (1125) |
| `bist_equity` | `C09_TURTLE_55_BO` | `EX-D` | 1543 | 37.9% | 0.7331R | 2.24 | 73.27R | 0.6230R (518) | 0.7888R (1025) |
| `commodity_spot` | `C14_VCP_MINERVINI` | `EX-F` | 84 | 50.0% | 0.6665R | 2.16 | 10.16R | 0.1331R (38) | 1.1072R (46) |
| `bist_equity` | `C23_KAUFMAN_ER_BO` | `EX-D` | 2445 | 34.5% | 0.6584R | 1.99 | 196.54R | 0.3448R (895) | 0.8395R (1550) |
| `commodity_spot` | `C14_VCP_MINERVINI` | `EX-B` | 84 | 42.9% | 0.6490R | 2.40 | 8.20R | 0.1550R (38) | 1.0571R (46) |
| `bist_equity` | `C14_VCP_MINERVINI` | `EX-D` | 356 | 40.7% | 0.6445R | 2.31 | 36.00R | 0.1103R (131) | 0.9555R (225) |
| `bist_equity` | `C06_INSIDE_BAR_BO` | `EX-D` | 1726 | 33.0% | 0.6138R | 1.90 | 157.06R | 0.2208R (742) | 0.9101R (984) |
| `bist_equity` | `C19_OBV_BREAKOUT` | `EX-D` | 2058 | 41.0% | 0.6007R | 2.25 | 108.10R | 0.3494R (785) | 0.7557R (1273) |
| `bist_equity` | `C12_NR7_EXPANSION` | `EX-D` | 2273 | 32.2% | 0.5968R | 1.88 | 157.40R | 0.1935R (944) | 0.8832R (1329) |
| `bist_equity` | `C13_NR4_INSIDE_BO` | `EX-D` | 1620 | 32.2% | 0.5756R | 1.83 | 166.55R | 0.1882R (789) | 0.9435R (831) |
| `bist_equity` | `S03A` | `EX-D` | 6092 | 37.8% | 0.5579R | 1.97 | 330.26R | 0.2444R (2409) | 0.7630R (3683) |
| `commodity_spot` | `C08_MACD_ZERO_PB` | `EX-D` | 196 | 35.7% | 0.5474R | 1.99 | 18.29R | 0.9284R (59) | 0.3833R (137) |
| `crypto` | `C14_VCP_MINERVINI` | `EX-D` | 875 | 35.4% | 0.5387R | 1.95 | 73.81R | 0.7431R (98) | 0.5129R (777) |
| `bist_equity` | `C10_KELTNER_BO` | `EX-D` | 1790 | 42.2% | 0.5097R | 2.15 | 58.54R | 0.3148R (644) | 0.6193R (1146) |
| `bist_equity` | `C24_ROLLING_VWAP_RECLAIM` | `EX-D` | 2187 | 32.8% | 0.4754R | 1.78 | 142.87R | 0.0511R (834) | 0.7369R (1353) |
| `bist_equity` | `C08_MACD_ZERO_PB` | `EX-D` | 1073 | 34.6% | 0.4575R | 1.80 | 79.00R | 0.3225R (375) | 0.5300R (698) |
| `bist_equity` | `C17_SUPERTREND_FLIP` | `EX-D` | 576 | 45.0% | 0.4529R | 2.13 | 45.73R | 0.0307R (229) | 0.7316R (347) |
| `crypto` | `C10_KELTNER_BO` | `EX-D` | 3783 | 33.4% | 0.4352R | 1.83 | 142.68R | 0.1300R (370) | 0.4683R (3413) |
| `crypto` | `C15_PIVOT_SH_RECLAIM` | `EX-D` | 5284 | 30.7% | 0.4189R | 1.72 | 312.21R | 0.3330R (460) | 0.4271R (4824) |
