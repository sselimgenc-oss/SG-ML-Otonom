# FAZ E8 — Tüm 32 Strateji Karşılaştırma Tablosu (Hiçbir Strateji Elenmedi)

Her strateji için her piyasada **en yüksek `2x` Spot-MTM Sharpe** veren çıkış politikası gösterilir (`0x` kaldıraç, `%1` girişte sabit risk, `risk_dist >= 0.25 ATR`, dinamik `atr14`, zorunlu MTM, gelecek-bar-bağımsız `delay_2x`).

| Strateji | BIST-TRY (`Çıkış` · 1x/2x/Delay CAGR · DD · Sh) | BIST-USD (`Çıkış` · 1x CAGR · DD · Sh) | ABD (`Çıkış` · 1x/2x/Delay CAGR · DD · Sh) | Kripto (`Çıkış` · 1x/2x/Delay CAGR · DD · Sh) | Emtia (`Çıkış` · 1x/2x/Delay CAGR · DD · Sh) |
| --- | --- | --- | --- | --- | --- |
| `S01A` | N=0 | - | N=0 | `EX-B` N=8268 | N=0 |
| `S01B` | N=0 | - | N=0 | `EX-B` N=3946 | N=0 |
| `S02A` | N=0 | - | N=0 | `EX-B` N=2450 | N=0 |
| `S02B` | N=0 | - | N=0 | `EX-B` N=480 | N=0 |
| `S03A` | `EX-B` N=6088 | - | `EX-B` N=6359 | `EX-B` N=19519 | `EX-B` N=1653 |
| `S03B` | N=25 | - | N=29 | `EX-B` N=165 | N=4 |
| `S04A` | N=0 | - | N=0 | `EX-B` N=2168 | N=0 |
| `S05A` | `EX-B` N=1323 | - | `EX-B` N=1303 | `EX-B` N=506 | `EX-B` N=215 |
| `C01_EMA_STACK_PULLBACK` | `EX-B` N=4475 | - | `EX-B` N=5419 | `EX-B` N=13581 | `EX-B` N=885 |
| `C02_RSI5_CONNORS_PB` | `EX-B` N=435 | - | `EX-B` N=416 | `EX-B` N=700 | `EX-B` N=96 |
| `C03_RSI2_EXTREME_PB` | `EX-B` N=812 | - | `EX-B` N=873 | `EX-B` N=1462 | `EX-B` N=233 |
| `C04_EMA50_DEEP_PB` | `EX-B` N=2329 | - | `EX-B` N=2688 | `EX-B` N=6749 | `EX-B` N=479 |
| `C05_PINBAR_EMA_REJECT` | `EX-B` N=1189 | - | `EX-B` N=1647 | `EX-B` N=5171 | `EX-B` N=221 |
| `C06_INSIDE_BAR_BO` | `EX-B` N=1723 | - | `EX-B` N=1553 | `EX-B` N=4265 | `EX-B` N=301 |
| `C07_3BAR_PB_REVERSAL` | `EX-B` N=2147 | - | `EX-B` N=2374 | `EX-B` N=5794 | `EX-B` N=388 |
| `C08_MACD_ZERO_PB` | `EX-B` N=1072 | - | `EX-B` N=1132 | `EX-B` N=2294 | `EX-B` N=196 |
| `C09_TURTLE_55_BO` | `EX-B` N=1542 | - | `EX-B` N=1170 | `EX-B` N=3871 | `EX-B` N=243 |
| `C10_KELTNER_BO` | `EX-B` N=1790 | - | `EX-B` N=1506 | `EX-B` N=3783 | `EX-B` N=355 |
| `C11_BB_UPPER_BO` | `EX-B` N=1542 | - | `EX-B` N=1470 | `EX-B` N=4943 | `EX-B` N=292 |
| `C12_NR7_EXPANSION` | `EX-B` N=2272 | - | `EX-B` N=2299 | `EX-B` N=6340 | `EX-B` N=577 |
| `C13_NR4_INSIDE_BO` | `EX-B` N=1618 | - | `EX-B` N=1230 | `EX-B` N=4757 | `EX-B` N=315 |
| `C14_VCP_MINERVINI` | `EX-B` N=356 | - | `EX-B` N=399 | `EX-B` N=875 | `EX-B` N=84 |
| `C15_PIVOT_SH_RECLAIM` | `EX-B` N=2280 | - | `EX-B` N=2545 | `EX-B` N=5284 | `EX-B` N=547 |
| `C16_120BAR_HIGH_PROX_BO` | `EX-B` N=1730 | - | `EX-B` N=1950 | `EX-B` N=3308 | `EX-B` N=369 |
| `C17_SUPERTREND_FLIP` | `EX-B` N=576 | - | `EX-B` N=644 | `EX-B` N=885 | `EX-B` N=184 |
| `C18_ADX_DI_CROSS` | `EX-B` N=685 | - | `EX-B` N=632 | `EX-B` N=1870 | `EX-B` N=92 |
| `C19_OBV_BREAKOUT` | `EX-B` N=2058 | - | `EX-B` N=2328 | `EX-B` N=3752 | `EX-B` N=326 |
| `C20_MFI_TREND_PB` | `EX-B` N=383 | - | `EX-B` N=480 | `EX-B` N=1333 | `EX-B` N=254 |
| `C21_STOCH_TREND_PB` | `EX-B` N=1605 | - | `EX-B` N=1435 | `EX-B` N=3410 | `EX-B` N=376 |
| `C22_CCI_100_BREAK` | `EX-B` N=2396 | - | `EX-B` N=2635 | `EX-B` N=6123 | `EX-B` N=448 |
| `C23_KAUFMAN_ER_BO` | `EX-B` N=2444 | - | `EX-B` N=2584 | `EX-B` N=5169 | `EX-B` N=599 |
| `C24_ROLLING_VWAP_RECLAIM` | `EX-B` N=2184 | - | `EX-B` N=2138 | `EX-B` N=5737 | `EX-B` N=410 |
