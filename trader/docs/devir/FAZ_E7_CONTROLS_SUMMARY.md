# FAZ E7 — Kritik Denetim Kontrolleri ve Benchmark Özeti

- **Üretim (UTC):** `2026-12-15T01:49:19Z` | **Süre:** `546.739 sn`
- **Holdout Kilidi:** `< 2026-05-01T00:00:00Z` | **Yürütme Modeli:** `next_open_1x` + `force_close_at_end=True` + **Kronolojik MaxDD**

## 1A. Eşit Ağırlıklı Buy-and-Hold Benchmark (1D, < 2026-05-01)

| Piyasa | ERA1 Toplam (%) | ERA1 Yıllık (%) | N1 | ERA2 Toplam (%) | ERA2 Yıllık (%) | N2 | ALL Toplam (%) | ALL Yıllık (%) | N_all |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `bist_equity` | 129.2% | 18.1% | 29 | 1180.0% | 54.0% | 30 | 3219.6% | 38.6% | 30 |
| `bist_equity_usd` | -10.5% | -2.2% | 29 | 85.8% | 11.1% | 30 | 90.4% | 6.2% | 30 |
| `us_equity` | 198.3% | 24.4% | 27 | 442.4% | 32.7% | 28 | 2295.2% | 34.2% | 28 |
| `crypto` | 39.4% | 27.1% | 13 | 1299.0% | 75.7% | 25 | 3052.0% | 89.4% | 25 |
| `commodity_spot` | 12.4% | 2.4% | 9 | 108.5% | 13.0% | 9 | 119.2% | 7.4% | 9 |

## 1B. Rastgele Giriş Placebo Monte Carlo (100 Tekrar, `seed=2026`, `~300` İşlem/Dönem)

| Piyasa | Mod | Çıkış | Ort Exp R | Medyan Exp R | p95 Exp R | ERA1 p95 | ERA2 p95 | DUAL_ERA_WINNER % |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `bist_equity` | `htf_trend_random` | `EX-B` | 0.3439R | 0.3576R | 0.4788R | 0.2981R | 0.7585R | 88.0% (88/100) |
| `bist_equity` | `htf_trend_random` | `EX-D` | 0.6073R | 0.5905R | 0.8991R | 0.5031R | 1.3996R | 89.0% (89/100) |
| `bist_equity` | `htf_trend_random` | `EX-F` | 0.2802R | 0.2916R | 0.3990R | 0.2287R | 0.6766R | 82.0% (82/100) |
| `bist_equity` | `htf_trend_random` | `EX-G` | 0.1461R | 0.1459R | 0.2365R | 0.1575R | 0.3850R | 72.0% (72/100) |
| `bist_equity` | `unfiltered_random` | `EX-B` | 0.3656R | 0.3706R | 0.5069R | 0.3390R | 0.8600R | 90.0% (90/100) |
| `bist_equity` | `unfiltered_random` | `EX-D` | 0.5809R | 0.5921R | 0.8340R | 0.5903R | 1.3543R | 90.0% (90/100) |
| `bist_equity` | `unfiltered_random` | `EX-F` | 0.3014R | 0.3059R | 0.4291R | 0.2852R | 0.7432R | 85.0% (85/100) |
| `bist_equity` | `unfiltered_random` | `EX-G` | 0.1642R | 0.1663R | 0.2690R | 0.1657R | 0.4337R | 74.0% (74/100) |
| `commodity_spot` | `htf_trend_random` | `EX-B` | 0.3333R | 0.3444R | 0.4964R | 0.5109R | 0.6006R | 99.0% (99/100) |
| `commodity_spot` | `htf_trend_random` | `EX-D` | 0.2735R | 0.2722R | 0.4855R | 0.4028R | 0.6659R | 84.0% (84/100) |
| `commodity_spot` | `htf_trend_random` | `EX-F` | 0.2923R | 0.2964R | 0.4405R | 0.4810R | 0.5319R | 99.0% (99/100) |
| `commodity_spot` | `htf_trend_random` | `EX-G` | 0.1226R | 0.1205R | 0.2255R | 0.2158R | 0.3042R | 78.0% (78/100) |
| `commodity_spot` | `unfiltered_random` | `EX-B` | 0.2181R | 0.2155R | 0.3538R | 0.3152R | 0.5250R | 83.0% (83/100) |
| `commodity_spot` | `unfiltered_random` | `EX-D` | 0.1626R | 0.1584R | 0.3158R | 0.1884R | 0.5545R | 56.0% (56/100) |
| `commodity_spot` | `unfiltered_random` | `EX-F` | 0.1841R | 0.1842R | 0.3235R | 0.2793R | 0.4652R | 79.0% (79/100) |
| `commodity_spot` | `unfiltered_random` | `EX-G` | 0.1131R | 0.1082R | 0.2337R | 0.1799R | 0.3261R | 72.0% (72/100) |
| `crypto` | `htf_trend_random` | `EX-B` | 0.1101R | 0.1009R | 0.2193R | 0.3893R | 0.2328R | 50.0% (50/100) |
| `crypto` | `htf_trend_random` | `EX-D` | 0.3583R | 0.3561R | 0.5850R | 0.6915R | 0.8347R | 87.0% (87/100) |
| `crypto` | `htf_trend_random` | `EX-F` | 0.0870R | 0.0815R | 0.1942R | 0.3371R | 0.2255R | 45.0% (45/100) |
| `crypto` | `htf_trend_random` | `EX-G` | -0.0505R | -0.0452R | 0.0373R | 0.0627R | 0.1009R | 7.0% (7/100) |
| `crypto` | `unfiltered_random` | `EX-B` | 0.0129R | 0.0080R | 0.1619R | 0.2008R | 0.2112R | 25.0% (25/100) |
| `crypto` | `unfiltered_random` | `EX-D` | 0.1919R | 0.1773R | 0.4681R | 0.3194R | 0.8297R | 60.0% (60/100) |
| `crypto` | `unfiltered_random` | `EX-F` | -0.0090R | -0.0132R | 0.1321R | 0.1689R | 0.1666R | 25.0% (25/100) |
| `crypto` | `unfiltered_random` | `EX-G` | -0.0857R | -0.0851R | -0.0030R | 0.0171R | 0.0622R | 1.0% (1/100) |
| `us_equity` | `htf_trend_random` | `EX-B` | 0.3746R | 0.3843R | 0.5033R | 0.6182R | 0.5280R | 100.0% (100/100) |
| `us_equity` | `htf_trend_random` | `EX-D` | 0.3672R | 0.3640R | 0.5288R | 0.6081R | 0.5691R | 99.0% (99/100) |
| `us_equity` | `htf_trend_random` | `EX-F` | 0.3186R | 0.3325R | 0.4406R | 0.5462R | 0.4861R | 100.0% (100/100) |
| `us_equity` | `htf_trend_random` | `EX-G` | 0.2079R | 0.2097R | 0.2965R | 0.3551R | 0.3173R | 100.0% (100/100) |
| `us_equity` | `unfiltered_random` | `EX-B` | 0.4007R | 0.3923R | 0.5563R | 0.6559R | 0.6009R | 100.0% (100/100) |
| `us_equity` | `unfiltered_random` | `EX-D` | 0.3980R | 0.3948R | 0.5873R | 0.7419R | 0.5781R | 99.0% (99/100) |
| `us_equity` | `unfiltered_random` | `EX-F` | 0.3387R | 0.3377R | 0.4778R | 0.6032R | 0.4982R | 100.0% (100/100) |
| `us_equity` | `unfiltered_random` | `EX-G` | 0.2321R | 0.2337R | 0.3467R | 0.3841R | 0.3640R | 100.0% (100/100) |

## 2. Kripto Common-7 (2018-06-01 Öncesi Sabit 7 Coin — Apples-to-Apples ERA1 vs ERA2)

- **Evren (`7` Coin):** `BINANCE:BTCUSDT:SPOT, BINANCE:ETHUSDT:SPOT, BINANCE:BNBUSDT:SPOT, BINANCE:LTCUSDT:SPOT, BINANCE:ADAUSDT:SPOT, BINANCE:XRPUSDT:SPOT, BINANCE:XLMUSDT:SPOT`
- **Medyan ERA1 Exp R (Tüm / N>=30):** `0.2651R` / `0.2787R` | **Medyan N1:** `262.5` (Toplam `39172`)
- **Medyan ERA2 Exp R (Tüm / N>=30):** `0.1182R` / `0.1185R` | **Medyan N2:** `1378.0` (Toplam `195028`)
- **DUAL_ERA_WINNER (N1>=30 & N2>=30 & ExpR>0):** `96` / `128` (Herhangi N>0 ile çift-pozitif: `97`)

| Durum | Strateji | Çıkış | N_all | WR | Exp R | Net R | MaxDD | ERA1 Exp R (N1) | ERA2 Exp R (N2) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `REJECTED` | `S05A` | `EX-D` | 220 | 32.3% | 1.3264R | 291.80R | 25.68R | -0.6063R (16) | 1.4779R (204) |
| `REJECTED` | `S03B` | `EX-D` | 61 | 19.7% | 1.1647R | 71.05R | 22.96R | -0.3929R (11) | 1.5074R (50) |
| `DUAL_ERA_WINNER` | `C09_TURTLE_55_BO` | `EX-D` | 1660 | 33.2% | 1.1438R | 1898.70R | 86.15R | 0.2647R (262) | 1.3085R (1398) |
| `DUAL_ERA_WINNER` | `C16_120BAR_HIGH_PROX_BO` | `EX-D` | 1445 | 35.0% | 1.1259R | 1626.89R | 49.97R | 0.2240R (238) | 1.3037R (1207) |
| `DUAL_ERA_WINNER` | `C23_KAUFMAN_ER_BO` | `EX-D` | 2215 | 30.6% | 1.0186R | 2256.31R | 127.57R | 0.6391R (374) | 1.0958R (1841) |
| `DUAL_ERA_WINNER` | `C10_KELTNER_BO` | `EX-D` | 1591 | 37.8% | 0.9047R | 1439.33R | 50.85R | 0.3218R (295) | 1.0373R (1296) |
| `DUAL_ERA_WINNER` | `C15_PIVOT_SH_RECLAIM` | `EX-D` | 2233 | 34.0% | 0.9023R | 2014.80R | 116.93R | 0.6245R (368) | 0.9571R (1865) |
| `DUAL_ERA_WINNER` | `C22_CCI_100_BREAK` | `EX-D` | 2510 | 33.8% | 0.8562R | 2149.00R | 136.16R | 0.6449R (383) | 0.8942R (2127) |
| `DUAL_ERA_WINNER` | `C19_OBV_BREAKOUT` | `EX-D` | 1621 | 37.2% | 0.8556R | 1387.00R | 63.89R | 0.5853R (263) | 0.9080R (1358) |
| `DUAL_ERA_WINNER` | `C14_VCP_MINERVINI` | `EX-D` | 442 | 35.5% | 0.7979R | 352.66R | 24.71R | 1.0482R (85) | 0.7383R (357) |
| `DUAL_ERA_WINNER` | `C13_NR4_INSIDE_BO` | `EX-D` | 2089 | 25.2% | 0.7926R | 1655.71R | 113.62R | 0.3717R (460) | 0.9114R (1629) |
| `DUAL_ERA_WINNER` | `C06_INSIDE_BAR_BO` | `EX-D` | 1855 | 25.5% | 0.7728R | 1433.63R | 167.26R | 0.7873R (334) | 0.7697R (1521) |
| `DUAL_ERA_WINNER` | `C04_EMA50_DEEP_PB` | `EX-D` | 2762 | 30.2% | 0.7548R | 2084.90R | 148.05R | 0.5116R (408) | 0.7970R (2354) |
| `DUAL_ERA_WINNER` | `C01_EMA_STACK_PULLBACK` | `EX-D` | 5659 | 27.1% | 0.7452R | 4216.96R | 447.36R | 0.6818R (889) | 0.7570R (4770) |
| `DUAL_ERA_WINNER` | `C03_RSI2_EXTREME_PB` | `EX-D` | 602 | 30.4% | 0.7353R | 442.67R | 34.93R | 0.4148R (100) | 0.7992R (502) |

## 3. BIST 30 USD Bazlı (Enflasyon/Kurdan Arındırılmış) vs Nominal BIST-TRY

- **BIST-USD (`next_open_1x`):** Medyan ERA1 `-0.0796R` | Medyan ERA2 `0.0423R` | Medyan ALL `-0.0007R` | **DUAL_ERA_WINNER:** `27` / `108`
- **Nominal BIST-TRY (`next_open_1x` aynı protokol):** Medyan ERA1 `0.1159R` | Medyan ERA2 `0.4523R` | Medyan ALL `0.3144R` | **DUAL_ERA_WINNER:** `90` / `108`

### BIST-USD En İyi 15 Strateji (Nominal BIST-TRY ile Yan Yana)

| Strateji | Çıkış | USD Durum | USD Exp R (N) | USD ERA1 | USD ERA2 | USD MaxDD | TRY Durum | TRY Exp R (N) | TRY ERA1 | TRY ERA2 |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| `C16_120BAR_HIGH_PROX_BO` | `EX-D` | `DUAL_ERA_WINNER` | 0.5738R (973) | 1.0761R | 0.2392R | 108.08R | `DUAL_ERA_WINNER` | 0.9877R (1731) | 0.9192R | 1.0247R |
| `C09_TURTLE_55_BO` | `EX-D` | `DUAL_ERA_WINNER` | 0.4571R (903) | 0.9043R | 0.1818R | 84.91R | `DUAL_ERA_WINNER` | 0.9712R (1543) | 0.8586R | 1.0282R |
| `C10_KELTNER_BO` | `EX-D` | `DUAL_ERA_WINNER` | 0.3316R (1204) | 0.4069R | 0.2822R | 68.72R | `DUAL_ERA_WINNER` | 0.6603R (1790) | 0.4610R | 0.7723R |
| `C23_KAUFMAN_ER_BO` | `EX-D` | `DUAL_ERA_WINNER` | 0.2931R (1516) | 0.6440R | 0.0757R | 152.29R | `DUAL_ERA_WINNER` | 0.9145R (2445) | 0.5799R | 1.1077R |
| `S03A` | `EX-D` | `DUAL_ERA_WINNER` | 0.2369R (5462) | 0.2739R | 0.2081R | 373.06R | `REJECTED` | 0.0013R (6092) | -1.5129R | 0.9917R |
| `C19_OBV_BREAKOUT` | `EX-D` | `DUAL_ERA_WINNER` | 0.1927R (1265) | 0.4697R | 0.0030R | 99.50R | `DUAL_ERA_WINNER` | 0.7564R (2058) | 0.4944R | 0.9179R |
| `C14_VCP_MINERVINI` | `EX-D` | `DUAL_ERA_WINNER` | 0.1839R (197) | 0.0669R | 0.3147R | 30.75R | `DUAL_ERA_WINNER` | 0.8095R (356) | 0.2262R | 1.1492R |
| `C06_INSIDE_BAR_BO` | `EX-D` | `REJECTED` | 0.1808R (772) | -0.2346R | 0.4749R | 146.24R | `DUAL_ERA_WINNER` | 0.8926R (1726) | 0.4793R | 1.2043R |
| `C16_120BAR_HIGH_PROX_BO` | `EX-F` | `DUAL_ERA_WINNER` | 0.1598R (973) | 0.2591R | 0.0937R | 78.83R | `DUAL_ERA_WINNER` | 0.3800R (1731) | 0.2617R | 0.4437R |
| `C11_BB_UPPER_BO` | `EX-D` | `DUAL_ERA_WINNER` | 0.1483R (1077) | 0.1364R | 0.1553R | 116.27R | `DUAL_ERA_WINNER` | 0.4862R (1543) | 0.1698R | 0.6988R |
| `C08_MACD_ZERO_PB` | `EX-D` | `DUAL_ERA_WINNER` | 0.1473R (571) | 0.2521R | 0.0912R | 95.36R | `DUAL_ERA_WINNER` | 0.6345R (1073) | 0.4838R | 0.7155R |
| `C16_120BAR_HIGH_PROX_BO` | `EX-B` | `DUAL_ERA_WINNER` | 0.1436R (973) | 0.2437R | 0.0769R | 75.21R | `DUAL_ERA_WINNER` | 0.3777R (1731) | 0.2457R | 0.4488R |
| `C10_KELTNER_BO` | `EX-G` | `DUAL_ERA_WINNER` | 0.1366R (1204) | 0.0607R | 0.1864R | 74.24R | `DUAL_ERA_WINNER` | 0.3764R (1790) | 0.1692R | 0.4929R |
| `C10_KELTNER_BO` | `EX-F` | `DUAL_ERA_WINNER` | 0.1286R (1204) | 0.0726R | 0.1654R | 56.13R | `DUAL_ERA_WINNER` | 0.3729R (1790) | 0.2414R | 0.4468R |
| `C07_3BAR_PB_REVERSAL` | `EX-D` | `DUAL_ERA_WINNER` | 0.1239R (1303) | 0.1707R | 0.1020R | 143.70R | `DUAL_ERA_WINNER` | 0.6198R (2149) | 0.3450R | 0.7693R |
