# FAZ E5 — Klasik Kitap Aday Strateji Araştırması (Long-Only, Zero Lookahead)

- **Üretim (UTC):** `2026-12-14T23:07:29Z` | **Süre:** `51.036s`
- **Holdout Kilidi:** `< 2026-05-01T00:00:00Z` | **Bölünme Tarihi:** `2025-07-01T00:00:00Z`
- **Timeframe:** `4h (HTF=1d)` & `1d (HTF=1w)` | **Yön:** `LONG-ONLY` | **Çıkışlar:** `EX-B, EX-D, EX-F, EX-G`
- **Taranan Enstrüman / Toplam Sinyal / Kararlı Aday (`STABLE_CANDIDATE`):** `98` / `18499` / `57`

## STABLE_CANDIDATE Listesi (Her İki Yarıda > 0 R & n_closed >= 50)

| Piyasa | Strateji | Çıkış | N | Tüm Exp R | Net R | WR | PF | MaxDD | H1 Exp R (N) | H2 Exp R (N) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `commodity_spot` | `C06_PINBAR_EMA_REJECTION` | `EX-B` | 425 | 0.6138R | 260.88R | 33.2% | 1.93 | 37.38R | 0.3546R (139) | 0.7398R (286) |
| `bist_equity` | `C06_PINBAR_EMA_REJECTION` | `EX-D` | 504 | 0.5883R | 296.50R | 28.2% | 1.72 | 48.41R | 0.3387R (83) | 0.6375R (421) |
| `bist_equity` | `C04_SUPERTREND_FLIP` | `EX-G` | 157 | 0.5204R | 81.70R | 52.9% | 2.00 | 12.14R | 0.5300R (36) | 0.5175R (121) |
| `commodity_spot` | `C01_EMA_CROSS_PULLBACK` | `EX-B` | 1146 | 0.5026R | 575.95R | 41.8% | 1.99 | 37.69R | 0.3027R (353) | 0.5915R (793) |
| `commodity_spot` | `C01_EMA_CROSS_PULLBACK` | `EX-F` | 1146 | 0.4719R | 540.80R | 41.0% | 2.04 | 29.24R | 0.2505R (353) | 0.5705R (793) |
| `commodity_spot` | `C02_RSI5_CONNORS_PULLBACK` | `EX-F` | 78 | 0.4650R | 36.27R | 38.5% | 1.95 | 6.96R | 0.0875R (38) | 0.8236R (40) |
| `bist_equity` | `C01_EMA_CROSS_PULLBACK` | `EX-D` | 1727 | 0.4449R | 768.31R | 34.2% | 1.71 | 84.66R | 0.2714R (304) | 0.4819R (1423) |
| `commodity_spot` | `C04_SUPERTREND_FLIP` | `EX-G` | 100 | 0.4262R | 42.62R | 47.0% | 1.77 | 8.38R | 0.5314R (29) | 0.3833R (71) |
| `commodity_spot` | `C06_PINBAR_EMA_REJECTION` | `EX-F` | 428 | 0.3983R | 170.47R | 27.6% | 1.73 | 35.13R | 0.1201R (139) | 0.5321R (289) |
| `commodity_spot` | `C02_RSI5_CONNORS_PULLBACK` | `EX-B` | 78 | 0.3966R | 30.94R | 38.5% | 1.71 | 7.07R | 0.0796R (38) | 0.6978R (40) |
| `bist_equity` | `C06_PINBAR_EMA_REJECTION` | `EX-B` | 503 | 0.3918R | 197.09R | 31.4% | 1.48 | 37.88R | 0.3597R (83) | 0.3982R (420) |
| `crypto` | `C05_TURTLE_55_BREAKOUT` | `EX-D` | 1204 | 0.3661R | 440.74R | 31.3% | 1.58 | 84.65R | 0.3372R (625) | 0.3972R (579) |
| `bist_equity` | `C04_SUPERTREND_FLIP` | `EX-F` | 167 | 0.3634R | 60.68R | 62.3% | 1.94 | 11.38R | 0.2926R (40) | 0.3857R (127) |
| `commodity_spot` | `C04_SUPERTREND_FLIP` | `EX-F` | 106 | 0.3565R | 37.79R | 63.2% | 1.95 | 10.56R | 0.4575R (34) | 0.3089R (72) |
| `us_equity` | `C02_RSI5_CONNORS_PULLBACK` | `EX-D` | 167 | 0.3533R | 59.01R | 34.7% | 1.76 | 8.11R | 0.3828R (42) | 0.3434R (125) |
| `commodity_spot` | `C01_EMA_CROSS_PULLBACK` | `EX-G` | 1146 | 0.3342R | 382.96R | 46.2% | 1.58 | 28.14R | 0.1363R (351) | 0.4215R (795) |
| `bist_equity` | `C02_RSI5_CONNORS_PULLBACK` | `EX-F` | 139 | 0.3337R | 46.39R | 48.2% | 1.70 | 8.46R | 0.7051R (27) | 0.2442R (112) |
| `us_equity` | `C03_KELTNER_BREAKOUT` | `EX-G` | 493 | 0.3325R | 163.91R | 44.0% | 1.56 | 21.45R | 0.3853R (169) | 0.3049R (324) |
| `bist_equity` | `C04_SUPERTREND_FLIP` | `EX-D` | 172 | 0.3025R | 52.03R | 41.9% | 1.81 | 15.09R | 0.3134R (42) | 0.2989R (130) |
| `us_equity` | `C03_KELTNER_BREAKOUT` | `EX-F` | 498 | 0.2964R | 147.62R | 52.6% | 1.65 | 18.26R | 0.3921R (172) | 0.2460R (326) |
| `bist_equity` | `C02_RSI5_CONNORS_PULLBACK` | `EX-G` | 139 | 0.2940R | 40.86R | 46.0% | 1.49 | 9.97R | 0.6274R (27) | 0.2136R (112) |
| `bist_equity` | `C02_RSI5_CONNORS_PULLBACK` | `EX-B` | 139 | 0.2832R | 39.36R | 43.9% | 1.60 | 8.37R | 0.4539R (27) | 0.2420R (112) |
| `bist_equity` | `C01_EMA_CROSS_PULLBACK` | `EX-B` | 1734 | 0.2814R | 487.95R | 37.8% | 1.48 | 64.20R | 0.1698R (305) | 0.3052R (1429) |
| `crypto` | `C03_KELTNER_BREAKOUT` | `EX-D` | 1261 | 0.2635R | 332.32R | 32.4% | 1.52 | 78.48R | 0.2851R (655) | 0.2402R (606) |
| `bist_equity` | `C06_PINBAR_EMA_REJECTION` | `EX-F` | 507 | 0.2624R | 133.02R | 24.9% | 1.42 | 35.32R | 0.3010R (83) | 0.2548R (424) |
| `us_equity` | `C03_KELTNER_BREAKOUT` | `EX-D` | 490 | 0.2619R | 128.34R | 41.2% | 1.58 | 22.61R | 0.3013R (169) | 0.2412R (321) |
| `us_equity` | `C02_RSI5_CONNORS_PULLBACK` | `EX-G` | 166 | 0.2588R | 42.95R | 41.0% | 1.42 | 9.74R | 0.2405R (41) | 0.2648R (125) |
| `bist_equity` | `C03_KELTNER_BREAKOUT` | `EX-D` | 670 | 0.2520R | 168.83R | 35.8% | 1.53 | 53.43R | 0.0940R (129) | 0.2897R (541) |
| `us_equity` | `C05_TURTLE_55_BREAKOUT` | `EX-G` | 425 | 0.2442R | 103.77R | 41.9% | 1.39 | 25.45R | 0.4191R (109) | 0.1838R (316) |
| `commodity_spot` | `C02_RSI5_CONNORS_PULLBACK` | `EX-G` | 78 | 0.2286R | 17.83R | 42.3% | 1.37 | 6.17R | 0.0523R (38) | 0.3961R (40) |
| `us_equity` | `C03_KELTNER_BREAKOUT` | `EX-B` | 502 | 0.2232R | 112.05R | 41.8% | 1.57 | 16.72R | 0.3049R (173) | 0.1802R (329) |
| `bist_equity` | `C01_EMA_CROSS_PULLBACK` | `EX-F` | 1734 | 0.2216R | 384.32R | 36.8% | 1.42 | 70.23R | 0.1870R (305) | 0.2290R (1429) |
| `us_equity` | `C05_TURTLE_55_BREAKOUT` | `EX-D` | 407 | 0.2167R | 88.18R | 35.4% | 1.36 | 41.18R | 0.2613R (105) | 0.2012R (302) |
| `commodity_spot` | `C04_SUPERTREND_FLIP` | `EX-D` | 107 | 0.2067R | 22.12R | 37.4% | 1.53 | 7.09R | 0.2362R (34) | 0.1930R (73) |
| `us_equity` | `C05_TURTLE_55_BREAKOUT` | `EX-F` | 420 | 0.2037R | 85.57R | 39.1% | 1.40 | 34.21R | 0.3829R (108) | 0.1417R (312) |
| `crypto` | `C04_SUPERTREND_FLIP` | `EX-D` | 288 | 0.1971R | 56.75R | 31.9% | 1.45 | 25.37R | 0.0462R (170) | 0.4144R (118) |
| `commodity_spot` | `C04_SUPERTREND_FLIP` | `EX-B` | 108 | 0.1954R | 21.10R | 45.4% | 1.62 | 6.69R | 0.2386R (34) | 0.1755R (74) |
| `us_equity` | `C05_TURTLE_55_BREAKOUT` | `EX-B` | 420 | 0.1877R | 78.84R | 39.5% | 1.37 | 31.32R | 0.3854R (108) | 0.1193R (312) |
| `commodity_spot` | `C06_PINBAR_EMA_REJECTION` | `EX-G` | 431 | 0.1840R | 79.32R | 42.0% | 1.29 | 20.16R | 0.0136R (139) | 0.2652R (292) |
| `bist_equity` | `C01_EMA_CROSS_PULLBACK` | `EX-G` | 1747 | 0.1777R | 310.43R | 42.9% | 1.27 | 42.12R | 0.2330R (302) | 0.1661R (1445) |
| `us_equity` | `C06_PINBAR_EMA_REJECTION` | `EX-D` | 502 | 0.1759R | 88.32R | 20.9% | 1.21 | 86.72R | 0.1879R (108) | 0.1726R (394) |
| `us_equity` | `C02_RSI5_CONNORS_PULLBACK` | `EX-F` | 167 | 0.1687R | 28.17R | 40.1% | 1.32 | 17.61R | 0.1223R (42) | 0.1843R (125) |
| `us_equity` | `C04_SUPERTREND_FLIP` | `EX-G` | 160 | 0.1675R | 26.80R | 38.8% | 1.26 | 22.90R | 0.4162R (40) | 0.0846R (120) |
| `us_equity` | `C02_RSI5_CONNORS_PULLBACK` | `EX-B` | 167 | 0.1635R | 27.31R | 39.5% | 1.32 | 15.90R | 0.2330R (42) | 0.1402R (125) |
| `bist_equity` | `C04_SUPERTREND_FLIP` | `EX-B` | 175 | 0.1455R | 25.47R | 40.6% | 1.40 | 15.95R | 0.0468R (42) | 0.1767R (133) |
| `us_equity` | `C01_EMA_CROSS_PULLBACK` | `EX-G` | 1596 | 0.1426R | 227.58R | 38.2% | 1.21 | 63.26R | 0.1709R (330) | 0.1352R (1266) |
| `us_equity` | `C01_EMA_CROSS_PULLBACK` | `EX-D` | 1591 | 0.1405R | 223.50R | 28.8% | 1.21 | 114.53R | 0.0996R (330) | 0.1512R (1261) |
| `bist_equity` | `C02_RSI5_CONNORS_PULLBACK` | `EX-D` | 145 | 0.1316R | 19.08R | 32.4% | 1.35 | 17.41R | 0.4439R (26) | 0.0633R (119) |
| `crypto` | `C01_EMA_CROSS_PULLBACK` | `EX-D` | 4125 | 0.1291R | 532.50R | 26.4% | 1.19 | 300.01R | 0.0750R (2306) | 0.1976R (1819) |
| `us_equity` | `C01_EMA_CROSS_PULLBACK` | `EX-F` | 1604 | 0.0849R | 136.12R | 32.4% | 1.16 | 106.18R | 0.2603R (332) | 0.0391R (1272) |
| `crypto` | `C05_TURTLE_55_BREAKOUT` | `EX-G` | 1208 | 0.0775R | 93.60R | 38.4% | 1.12 | 67.83R | 0.0463R (628) | 0.1112R (580) |
| `us_equity` | `C01_EMA_CROSS_PULLBACK` | `EX-B` | 1604 | 0.0733R | 117.60R | 32.7% | 1.12 | 124.93R | 0.2421R (333) | 0.0291R (1271) |
| `us_equity` | `C06_PINBAR_EMA_REJECTION` | `EX-F` | 505 | 0.0690R | 34.87R | 21.4% | 1.11 | 57.62R | 0.0745R (109) | 0.0675R (396) |
| `crypto` | `C06_PINBAR_EMA_REJECTION` | `EX-D` | 1588 | 0.0576R | 91.49R | 19.7% | 1.07 | 231.27R | 0.0025R (964) | 0.1428R (624) |
| `us_equity` | `C04_SUPERTREND_FLIP` | `EX-B` | 170 | 0.0569R | 9.68R | 37.1% | 1.16 | 8.98R | 0.1668R (46) | 0.0162R (124) |
| `crypto` | `C05_TURTLE_55_BREAKOUT` | `EX-B` | 1210 | 0.0508R | 61.52R | 36.4% | 1.10 | 88.91R | 0.0299R (628) | 0.0734R (582) |
| `crypto` | `C05_TURTLE_55_BREAKOUT` | `EX-F` | 1209 | 0.0494R | 59.73R | 35.6% | 1.09 | 86.53R | 0.0235R (628) | 0.0775R (581) |

## En Yüksek Beklentili İlk 20 Kombinasyon (Tüm Piyasalar)

| Durum | Piyasa | Strateji | Çıkış | N | Exp R | Net R | PF | H1 Exp R | H2 Exp R |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `STABLE_CANDIDATE` | `commodity_spot` | `C06_PINBAR_EMA_REJECTION` | `EX-B` | 425 | 0.6138R | 260.88R | 1.93 | 0.3546R | 0.7398R |
| `STABLE_CANDIDATE` | `bist_equity` | `C06_PINBAR_EMA_REJECTION` | `EX-D` | 504 | 0.5883R | 296.50R | 1.72 | 0.3387R | 0.6375R |
| `STABLE_CANDIDATE` | `bist_equity` | `C04_SUPERTREND_FLIP` | `EX-G` | 157 | 0.5204R | 81.70R | 2.00 | 0.5300R | 0.5175R |
| `STABLE_CANDIDATE` | `commodity_spot` | `C01_EMA_CROSS_PULLBACK` | `EX-B` | 1146 | 0.5026R | 575.95R | 1.99 | 0.3027R | 0.5915R |
| `STABLE_CANDIDATE` | `commodity_spot` | `C01_EMA_CROSS_PULLBACK` | `EX-F` | 1146 | 0.4719R | 540.80R | 2.04 | 0.2505R | 0.5705R |
| `STABLE_CANDIDATE` | `commodity_spot` | `C02_RSI5_CONNORS_PULLBACK` | `EX-F` | 78 | 0.4650R | 36.27R | 1.95 | 0.0875R | 0.8236R |
| `STABLE_CANDIDATE` | `bist_equity` | `C01_EMA_CROSS_PULLBACK` | `EX-D` | 1727 | 0.4449R | 768.31R | 1.71 | 0.2714R | 0.4819R |
| `STABLE_CANDIDATE` | `commodity_spot` | `C04_SUPERTREND_FLIP` | `EX-G` | 100 | 0.4262R | 42.62R | 1.77 | 0.5314R | 0.3833R |
| `REJECTED` | `commodity_spot` | `C01_EMA_CROSS_PULLBACK` | `EX-D` | 1104 | 0.4198R | 463.51R | 1.68 | -0.1197R | 0.6703R |
| `REJECTED` | `commodity_spot` | `C06_PINBAR_EMA_REJECTION` | `EX-D` | 419 | 0.3988R | 167.10R | 1.52 | -0.1824R | 0.6812R |
| `STABLE_CANDIDATE` | `commodity_spot` | `C06_PINBAR_EMA_REJECTION` | `EX-F` | 428 | 0.3983R | 170.47R | 1.73 | 0.1201R | 0.5321R |
| `STABLE_CANDIDATE` | `commodity_spot` | `C02_RSI5_CONNORS_PULLBACK` | `EX-B` | 78 | 0.3966R | 30.94R | 1.71 | 0.0796R | 0.6978R |
| `STABLE_CANDIDATE` | `bist_equity` | `C06_PINBAR_EMA_REJECTION` | `EX-B` | 503 | 0.3918R | 197.09R | 1.48 | 0.3597R | 0.3982R |
| `STABLE_CANDIDATE` | `crypto` | `C05_TURTLE_55_BREAKOUT` | `EX-D` | 1204 | 0.3661R | 440.74R | 1.58 | 0.3372R | 0.3972R |
| `STABLE_CANDIDATE` | `bist_equity` | `C04_SUPERTREND_FLIP` | `EX-F` | 167 | 0.3634R | 60.68R | 1.94 | 0.2926R | 0.3857R |
| `STABLE_CANDIDATE` | `commodity_spot` | `C04_SUPERTREND_FLIP` | `EX-F` | 106 | 0.3565R | 37.79R | 1.95 | 0.4575R | 0.3089R |
| `STABLE_CANDIDATE` | `us_equity` | `C02_RSI5_CONNORS_PULLBACK` | `EX-D` | 167 | 0.3533R | 59.01R | 1.76 | 0.3828R | 0.3434R |
| `STABLE_CANDIDATE` | `commodity_spot` | `C01_EMA_CROSS_PULLBACK` | `EX-G` | 1146 | 0.3342R | 382.96R | 1.58 | 0.1363R | 0.4215R |
| `STABLE_CANDIDATE` | `bist_equity` | `C02_RSI5_CONNORS_PULLBACK` | `EX-F` | 139 | 0.3337R | 46.39R | 1.70 | 0.7051R | 0.2442R |
| `STABLE_CANDIDATE` | `us_equity` | `C03_KELTNER_BREAKOUT` | `EX-G` | 493 | 0.3325R | 163.91R | 1.56 | 0.3853R | 0.3049R |
