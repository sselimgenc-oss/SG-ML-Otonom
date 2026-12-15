# FAZ E8 — Denetlenmiş Kontrol ve Benchmark Paketi Özeti

- **Üretim (UTC):** `2026-12-15T05:00:55Z` | **Süre:** `515.478 sn` | **Content Hash:** `5f475508d1b930ef`
- **Holdout Kilidi:** `< 2026-05-01T00:00:00Z` | **E8 Motoru:** `next_open` + `force_close_at_end=True` + bar-bazlı `atr14_series` + `min_risk_dist >= 0.25*ATR` + **Kronolojik MaxDD**
- **Aylık B&H Çıktısı:** `/tmp/e8_bh_monthly.json` | **BIST-USD İşlemler:** `1x=119624`, `2x=119624`

## 1A. Eşit Ağırlıklı Buy-and-Hold Benchmark (1D, < 2026-05-01, Aylık Seri: `2015-01..2026-04`)

| Piyasa | ERA1 Toplam (%) | ERA1 Yıllık (%) | N1 | ERA2 Toplam (%) | ERA2 Yıllık (%) | N2 | ALL Toplam (%) | ALL Yıllık (%) | Aylık Bileşik (%) | Aktif Ay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `bist_equity` | 129.2% | 18.1% | 29 | 1180.0% | 54.0% | 30 | 3219.6% | 38.6% | 3984.9% | 136/136 |
| `bist_equity_usd` | -10.5% | -2.2% | 29 | 85.8% | 11.1% | 30 | 90.4% | 6.2% | 110.6% | 136/136 |
| `us_equity` | 198.3% | 24.4% | 27 | 442.4% | 32.7% | 28 | 2295.2% | 34.2% | 1110.0% | 136/136 |
| `crypto` | 39.4% | 27.1% | 13 | 1299.0% | 75.7% | 25 | 3052.0% | 89.4% | 10135.0% | 104/136 |
| `commodity_spot` | 12.4% | 2.4% | 9 | 108.5% | 13.0% | 9 | 119.2% | 7.4% | 216.9% | 136/136 |

## 1B. Rastgele Giriş Placebo Monte Carlo (100 Tekrar, `seed=2026`, `atr14_series`, `>=0.25*ATR`)

| Piyasa | Mod | Çıkış | Ort ExpR | Pooled p95 | Equal-Era p95 | ERA1 p95 | ERA2 p95 | DUAL_ERA_WINNER % |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `bist_equity` | `htf_trend_random` | `EX-B` | 0.3588R | 0.5191R | 0.5191R | 0.2404R | 0.9212R | 67.0% (67/100) |
| `bist_equity` | `htf_trend_random` | `EX-D` | 0.6073R | 0.8991R | 0.8991R | 0.5031R | 1.3996R | 89.0% (89/100) |
| `bist_equity` | `htf_trend_random` | `EX-F` | 0.3126R | 0.4629R | 0.4629R | 0.2210R | 0.8740R | 67.0% (67/100) |
| `bist_equity` | `htf_trend_random` | `EX-G` | 0.1461R | 0.2365R | 0.2365R | 0.1575R | 0.3850R | 72.0% (72/100) |
| `bist_equity` | `unfiltered_random` | `EX-B` | 0.4063R | 0.5721R | 0.5721R | 0.3011R | 0.9938R | 84.0% (84/100) |
| `bist_equity` | `unfiltered_random` | `EX-D` | 0.5809R | 0.8340R | 0.8340R | 0.5903R | 1.3543R | 90.0% (90/100) |
| `bist_equity` | `unfiltered_random` | `EX-F` | 0.3576R | 0.5056R | 0.5056R | 0.3102R | 0.9014R | 81.0% (81/100) |
| `bist_equity` | `unfiltered_random` | `EX-G` | 0.1642R | 0.2690R | 0.2690R | 0.1657R | 0.4337R | 74.0% (74/100) |
| `commodity_spot` | `htf_trend_random` | `EX-B` | 0.3008R | 0.4837R | 0.4837R | 0.4902R | 0.6267R | 99.0% (99/100) |
| `commodity_spot` | `htf_trend_random` | `EX-D` | 0.2735R | 0.4855R | 0.4855R | 0.4028R | 0.6659R | 84.0% (84/100) |
| `commodity_spot` | `htf_trend_random` | `EX-F` | 0.2764R | 0.4483R | 0.4483R | 0.4582R | 0.5892R | 98.0% (98/100) |
| `commodity_spot` | `htf_trend_random` | `EX-G` | 0.1226R | 0.2255R | 0.2255R | 0.2158R | 0.3042R | 78.0% (78/100) |
| `commodity_spot` | `unfiltered_random` | `EX-B` | 0.2025R | 0.3621R | 0.3621R | 0.3082R | 0.4783R | 80.0% (80/100) |
| `commodity_spot` | `unfiltered_random` | `EX-D` | 0.1626R | 0.3158R | 0.3158R | 0.1884R | 0.5545R | 56.0% (56/100) |
| `commodity_spot` | `unfiltered_random` | `EX-F` | 0.1787R | 0.3268R | 0.3268R | 0.2852R | 0.4577R | 78.0% (78/100) |
| `commodity_spot` | `unfiltered_random` | `EX-G` | 0.1131R | 0.2337R | 0.2337R | 0.1799R | 0.3261R | 72.0% (72/100) |
| `crypto` | `htf_trend_random` | `EX-B` | 0.1501R | 0.2856R | 0.2856R | 0.4641R | 0.3098R | 65.0% (65/100) |
| `crypto` | `htf_trend_random` | `EX-D` | 0.3583R | 0.5850R | 0.5850R | 0.6915R | 0.8347R | 87.0% (87/100) |
| `crypto` | `htf_trend_random` | `EX-F` | 0.1217R | 0.2521R | 0.2521R | 0.4186R | 0.2799R | 61.0% (61/100) |
| `crypto` | `htf_trend_random` | `EX-G` | -0.0505R | 0.0373R | 0.0373R | 0.0627R | 0.1009R | 7.0% (7/100) |
| `crypto` | `unfiltered_random` | `EX-B` | 0.0479R | 0.2243R | 0.2243R | 0.3237R | 0.3002R | 36.0% (36/100) |
| `crypto` | `unfiltered_random` | `EX-D` | 0.1919R | 0.4681R | 0.4681R | 0.3194R | 0.8297R | 60.0% (60/100) |
| `crypto` | `unfiltered_random` | `EX-F` | 0.0257R | 0.1777R | 0.1777R | 0.2322R | 0.2897R | 31.0% (31/100) |
| `crypto` | `unfiltered_random` | `EX-G` | -0.0857R | -0.0030R | -0.0030R | 0.0171R | 0.0622R | 1.0% (1/100) |
| `us_equity` | `htf_trend_random` | `EX-B` | 0.2984R | 0.4084R | 0.4084R | 0.5022R | 0.4690R | 98.0% (98/100) |
| `us_equity` | `htf_trend_random` | `EX-D` | 0.3672R | 0.5288R | 0.5288R | 0.6081R | 0.5691R | 99.0% (99/100) |
| `us_equity` | `htf_trend_random` | `EX-F` | 0.2665R | 0.3856R | 0.3856R | 0.4686R | 0.4243R | 98.0% (98/100) |
| `us_equity` | `htf_trend_random` | `EX-G` | 0.2079R | 0.2965R | 0.2965R | 0.3551R | 0.3173R | 100.0% (100/100) |
| `us_equity` | `unfiltered_random` | `EX-B` | 0.3435R | 0.4937R | 0.4937R | 0.5469R | 0.5648R | 100.0% (100/100) |
| `us_equity` | `unfiltered_random` | `EX-D` | 0.3980R | 0.5873R | 0.5873R | 0.7419R | 0.5781R | 99.0% (99/100) |
| `us_equity` | `unfiltered_random` | `EX-F` | 0.3008R | 0.4531R | 0.4531R | 0.4968R | 0.4768R | 100.0% (100/100) |
| `us_equity` | `unfiltered_random` | `EX-G` | 0.2321R | 0.3467R | 0.3467R | 0.3841R | 0.3640R | 100.0% (100/100) |

## 2. Kripto Common-7 (2018-06-01 Öncesi Sabit 7 Coin — E8 Motoru)

- **Evren (`7` Coin):** `BINANCE:BTCUSDT:SPOT, BINANCE:ETHUSDT:SPOT, BINANCE:BNBUSDT:SPOT, BINANCE:LTCUSDT:SPOT, BINANCE:ADAUSDT:SPOT, BINANCE:XRPUSDT:SPOT, BINANCE:XLMUSDT:SPOT`
- **Atlanan Sinyaller:** `gap_below_stop=0`, `min_risk_floor(<0.25ATR)=0`, `no_future=0` | **Değerlendirilen:** `58626` | **>20R Uç Değer:** `851`
- **Medyan ERA1 / ERA2 / Equal-Era ExpR (N>=30):** `0.2913R` / `0.1822R` / `0.2664R`
- **DUAL_ERA_WINNER:** `96` / `128` (Herhangi N>0 ile çift-pozitif: `96`)

| Durum | Strateji | Çıkış | N_all | WR | Equal-Era ExpR | Pooled ExpR | 1% Trim ExpR | >20R | MaxDD | ERA1 ExpR (N1) | ERA2 ExpR (N2) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `REJECTED` | `S02B` | `EX-D` | 198 | 18.2% | 1.4980R | 0.3575R | 0.2460R | 2 | 34.38R | 3.0034R (24) | -0.0075R (174) |
| `REJECTED` | `S02B` | `EX-B` | 198 | 20.7% | 1.0974R | 0.1856R | 0.0160R | 1 | 67.36R | 2.3009R (24) | -0.1061R (174) |
| `REJECTED` | `S02B` | `EX-F` | 198 | 17.2% | 1.0535R | 0.1039R | 0.0143R | 0 | 47.78R | 2.3072R (24) | -0.2001R (174) |
| `DUAL_ERA_WINNER` | `S02A` | `EX-D` | 1050 | 20.9% | 0.9652R | 0.4887R | 0.1157R | 12 | 79.78R | 1.6305R (149) | 0.2998R (901) |
| `DUAL_ERA_WINNER` | `C14_VCP_MINERVINI` | `EX-D` | 442 | 35.5% | 0.8932R | 0.7979R | 0.4975R | 5 | 25.30R | 1.0482R (85) | 0.7383R (357) |
| `DUAL_ERA_WINNER` | `C23_KAUFMAN_ER_BO` | `EX-D` | 2215 | 30.6% | 0.8675R | 1.0186R | 0.5464R | 34 | 106.95R | 0.6391R (374) | 1.0958R (1841) |
| `DUAL_ERA_WINNER` | `C15_PIVOT_SH_RECLAIM` | `EX-D` | 2233 | 34.0% | 0.7908R | 0.9023R | 0.5144R | 30 | 94.32R | 0.6245R (368) | 0.9571R (1865) |
| `DUAL_ERA_WINNER` | `C09_TURTLE_55_BO` | `EX-D` | 1660 | 33.2% | 0.7866R | 1.1438R | 0.6492R | 26 | 77.09R | 0.2647R (262) | 1.3085R (1398) |
| `DUAL_ERA_WINNER` | `C06_INSIDE_BAR_BO` | `EX-D` | 1855 | 25.5% | 0.7785R | 0.7728R | 0.3494R | 28 | 151.86R | 0.7873R (334) | 0.7697R (1521) |
| `DUAL_ERA_WINNER` | `C22_CCI_100_BREAK` | `EX-D` | 2510 | 33.8% | 0.7695R | 0.8562R | 0.4856R | 34 | 121.30R | 0.6449R (383) | 0.8942R (2127) |
| `DUAL_ERA_WINNER` | `C16_120BAR_HIGH_PROX_BO` | `EX-D` | 1445 | 35.0% | 0.7639R | 1.1259R | 0.6893R | 23 | 58.71R | 0.2240R (238) | 1.3037R (1207) |
| `DUAL_ERA_WINNER` | `C19_OBV_BREAKOUT` | `EX-D` | 1621 | 37.2% | 0.7467R | 0.8556R | 0.5135R | 18 | 55.83R | 0.5853R (263) | 0.9080R (1358) |
| `DUAL_ERA_WINNER` | `C01_EMA_STACK_PULLBACK` | `EX-D` | 5659 | 27.1% | 0.7194R | 0.7452R | 0.3133R | 80 | 385.91R | 0.6818R (889) | 0.7570R (4770) |
| `DUAL_ERA_WINNER` | `C17_SUPERTREND_FLIP` | `EX-D` | 375 | 36.0% | 0.6921R | 0.6185R | 0.3269R | 5 | 41.44R | 0.7962R (55) | 0.5880R (320) |
| `DUAL_ERA_WINNER` | `C10_KELTNER_BO` | `EX-D` | 1591 | 37.8% | 0.6796R | 0.9047R | 0.5131R | 15 | 42.56R | 0.3218R (295) | 1.0373R (1296) |

## 3. BIST 30 USD Bazlı (`1x` & `2x`) vs Nominal BIST-TRY (`1x`, E8 Motoru)

- **BIST-USD (`1x`):** Medyan ERA1 `-0.0224R` | Medyan ERA2 `0.0540R` | Equal-Era `0.0280R` | **DUAL_ERA_WINNER:** `41` / `108` | **>20R:** `146` | `min_risk_floor` atlanan: `95`
- **BIST-USD (`2x`):** Medyan ERA1 `-0.0744R` | Medyan ERA2 `0.0190R` | Equal-Era `-0.0198R` | **DUAL_ERA_WINNER:** `30` / `108`
- **Nominal BIST-TRY (`1x`):** Medyan ERA1 `0.1050R` | Medyan ERA2 `0.5702R` | Equal-Era `0.3253R` | **DUAL_ERA_WINNER:** `92` / `108` | **>20R:** `471`

### BIST-USD En İyi 15 Strateji (`equal_era_exp_r` Sıralı — `1x` / `2x` / `TRY` Karşılaştırması)

| Strateji | Çıkış | USD1x Durum | USD Eq-Era | USD Trim1% | USD2x Eq-Era | USD N | USD MaxDD | TRY Durum | TRY Eq-Era | TRY ERA1 | TRY ERA2 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| `C16_120BAR_HIGH_PROX_BO` | `EX-D` | `DUAL_ERA_WINNER` | 0.6634R | 0.3108R | 0.6159R | 971 | 79.39R | `DUAL_ERA_WINNER` | 0.9742R | 0.9237R | 1.0247R |
| `C09_TURTLE_55_BO` | `EX-D` | `DUAL_ERA_WINNER` | 0.5534R | 0.2498R | 0.5060R | 900 | 69.49R | `DUAL_ERA_WINNER` | 0.9459R | 0.8635R | 1.0282R |
| `C13_NR4_INSIDE_BO` | `EX-D` | `DUAL_ERA_WINNER` | 0.4440R | 0.1661R | 0.3746R | 937 | 82.79R | `DUAL_ERA_WINNER` | 0.8611R | 0.4664R | 1.2559R |
| `C06_INSIDE_BAR_BO` | `EX-D` | `DUAL_ERA_WINNER` | 0.3882R | 0.1995R | 0.3188R | 759 | 72.83R | `DUAL_ERA_WINNER` | 0.8492R | 0.4915R | 1.2069R |
| `C23_KAUFMAN_ER_BO` | `EX-D` | `DUAL_ERA_WINNER` | 0.3641R | 0.0419R | 0.3093R | 1514 | 135.45R | `DUAL_ERA_WINNER` | 0.8451R | 0.5826R | 1.1077R |
| `C10_KELTNER_BO` | `EX-D` | `DUAL_ERA_WINNER` | 0.3457R | 0.1753R | 0.3131R | 1203 | 71.85R | `DUAL_ERA_WINNER` | 0.6167R | 0.4610R | 0.7723R |
| `C16_120BAR_HIGH_PROX_BO` | `EX-F` | `DUAL_ERA_WINNER` | 0.2575R | 0.1314R | 0.2079R | 971 | 79.88R | `DUAL_ERA_WINNER` | 0.4674R | 0.2611R | 0.6738R |
| `S03A` | `EX-D` | `DUAL_ERA_WINNER` | 0.2552R | 0.0779R | 0.2078R | 5454 | 378.00R | `DUAL_ERA_WINNER` | 0.7105R | 0.4285R | 0.9924R |
| `C06_INSIDE_BAR_BO` | `EX-F` | `DUAL_ERA_WINNER` | 0.2440R | 0.1174R | 0.1720R | 759 | 52.47R | `DUAL_ERA_WINNER` | 0.4316R | 0.1330R | 0.7303R |
| `C13_NR4_INSIDE_BO` | `EX-F` | `DUAL_ERA_WINNER` | 0.2388R | 0.0974R | 0.1669R | 937 | 66.76R | `DUAL_ERA_WINNER` | 0.4943R | 0.2159R | 0.7727R |
| `C12_NR7_EXPANSION` | `EX-D` | `DUAL_ERA_WINNER` | 0.2384R | 0.0194R | 0.1752R | 1559 | 147.01R | `DUAL_ERA_WINNER` | 0.8254R | 0.4317R | 1.2190R |
| `C16_120BAR_HIGH_PROX_BO` | `EX-B` | `DUAL_ERA_WINNER` | 0.2378R | 0.1174R | 0.1883R | 971 | 76.28R | `DUAL_ERA_WINNER` | 0.4443R | 0.1832R | 0.7054R |
| `C19_OBV_BREAKOUT` | `EX-D` | `DUAL_ERA_WINNER` | 0.2364R | -0.0065R | 0.2019R | 1265 | 105.76R | `DUAL_ERA_WINNER` | 0.7062R | 0.4944R | 0.9179R |
| `C13_NR4_INSIDE_BO` | `EX-B` | `DUAL_ERA_WINNER` | 0.2315R | 0.0921R | 0.1595R | 937 | 62.82R | `DUAL_ERA_WINNER` | 0.5111R | 0.2174R | 0.8048R |
| `C09_TURTLE_55_BO` | `EX-F` | `DUAL_ERA_WINNER` | 0.2257R | 0.0794R | 0.1760R | 900 | 73.46R | `DUAL_ERA_WINNER` | 0.5438R | 0.3156R | 0.7720R |
