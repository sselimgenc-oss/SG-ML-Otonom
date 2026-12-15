# DENETİM PAKETİ — FAZ E5/E6 (Strateji Araştırması)  
Üretim: 2026-12-14 | Dal: development/swing-signal-system | Bu belge kendi içinde yeterlidir; tam sonuçlar `AUDIT_FAZ_E6_ALL_RESULTS.csv` (512 satır) dosyasındadır.

## 1. Amaç
SG-ML-Otonom: 98 enstrümanlık (BIST30, ABD30, Kripto29, Emtia9) evrende, **manuel yürütmeli, yalnız-LONG, 4H/1G/1H swing sinyal sistemi**. Bu testlerin amacı: (a) 8 mevcut "çekirdek" stratejiyi (S01A..S05A) ve 24 yeni aday stratejiyi (C01..C24) iki ayrı dönemde (2015-2020, 2020-2026) test etmek, (b) iki dönemde de pozitif beklenti veren kombinasyonları bulmak, (c) adayların çekirdekten gerçekten iyi olup olmadığını görmek. Henüz canlı/sanal ileri test yoktur. Para-gerçek emir yoktur.

## 2. Veri ve tarihler
- Holdout: `>= 2026-05-01` hiç kullanılmadı. Veri `< 2026-05-01`.
- E6 dönemleri (sinyal `decision_ts`'ye göre): ERA1 2015-01-01..2020-01-01, ERA2 2020-01-01..2026-01-01. Veri 2014-01-01'den (ısınma).
- E5 (ilk aday taraması): ~2024-01..2026-04, yarı bölme 2025-07-01 (kısa, ayrı veritabanı `faz_d_bars.sqlite`).
- Uzun veri DB: `trader/var/faz_d_long_bars.sqlite` (620.958 bar).

| Piyasa | Kaynak | TF | Kapsam |
|--|--|--|--|
| BIST 30 | Yahoo chart API | 1G, 1H | 30/30 enstrüman, 2014→2026-04 |
| ABD 30 | Yahoo chart API | 1G, 1H | **28/30** (SPCX, ANT pre-holdout verisi yok) |
| Emtia 9 | Yahoo **sürekli vadeli** (GC=F, SI=F, BZ=F, NG=F, PA=F, PL=F, ZW=F×0.01, KC=F×0.01, HG=F) | 1G, 1H | 9/9 (spot Dukascopy/OANDA DEĞİL) |
| Kripto 29 | Binance Public Data (spot, USD-M) | 4S, 1G, 1H | **25/29** veri var; BTC/ETH 2017-08'den; HYPE 2025-05, CC 2025-10, PIEVERSE 2025-11'den |
Veri **olmayanlar**: SPCX, ANT, LEO, XMR (KuCoin), GRAM, CRO (KuCoin/OKX/GRAM fallback alınmadı).  
**BIST/ABD/Emtia için 4S verisi yok** (Yahoo saatlik sınırı) → bu piyasalarda 2015-2026 sonuçları fiilen yalnız 1G (HTF=1H). 4S yalnız kriptoda.
Yahoo "adjustment" etiketi `total_return` ama gerçekte yalnız Yahoo'nun döndürdüğü OHLC saklandı (bölünme-ayarlı olabilir, temettü ayarı **doğrulanmadı**). Veri doğruluğu bağımsız kaynakla çapraz teyit edilmedi.

## 3. Yöntem
- Sinyal bar kapanışında; **giriş fiyatı = sinyal barının kapanışı + slipaj** (sonraki açılış DEĞİL; iyimser olabilir). Manuel gecikme E5/E6'da modellenmedi.
- Maliyet (bps; ücret/taraf, giriş slip, çıkış slip, stop slip): kripto 10/2/2/5, ABD 1/1.5/1.5/4, emtia 3/2/2/5, BIST 10/3/3/6. Sabit varsayım; spread/borç/vergi yok.
- Çıkışlar: EX-B (tek yönlü Chandelier), EX-D (yapısal trend kırılımı, nedensel pivot n=3), EX-F (≥1R MFE'de başabaş + Chandelier), EX-G (sabit R hedef, SL önce). İleri pencere 120 bar. Strateji başına 3 bar soğuma. Net-R = maliyet sonrası.
- Pivotlar `p+3` doğrulamasıyla ileri doldurulmuş (nedensel).
- Metrikler: N, WR, Net R toplamı, Beklenti(Exp R), PF, MaxDD(R) — her (piyasa×strateji×çıkış) kovası için, tüm/ERA1/ERA2.
- **DUAL_ERA_WINNER**: iki dönemde de N>=30 ve Exp R>0. Sonuç: 245.791 sinyal, 98 enstrüman, **369 kazanan kombinasyon** (kripto 99, BIST 99, ABD 104, emtia 67). Süre 261 sn.

## 4. Stratejiler
**Çekirdek 8** (`trader/src/trader_engine/swing/strategies.py`, donmuş R2.1): S01A, S01B, S02A, S02B, S03A, S03B, S04A, S05A. Tetik TF: S01*/S02*/S04A yalnız 1H/4S; S03A/S03B 4S/1G; S05A yalnız 1G. Dolayısıyla BIST/ABD/emtiada (yalnız 1G) yalnızca S03A, S03B, S05A üretebildi.  
**24 aday** (`trader/scripts/faz_e5_candidate_research.py`, kural/eşikler orada): C01 EMA yığını pullback, C02 RSI5 Connors pullback, C03 RSI2 aşırı pullback, C04 EMA50 derin pullback, C05 Pin-bar EMA reddi, C06 Inside-bar kırılımı, C07 3-bar pullback dönüşü, C08 MACD sıfır pullback, C09 Turtle-55 kırılımı, C10 Keltner kırılımı, C11 Bollinger üst kırılım, C12 NR7 genişleme, C13 NR4 inside kırılımı, C14 VCP/Minervini, C15 pivot tepe reclaim, C16 120-bar zirve kırılımı, C17 Supertrend dönüşü, C18 ADX/DI kesişimi, C19 OBV kırılımı, C20 MFI trend pullback, C21 Stochastic trend pullback, C22 CCI>100 kırılımı, C23 Kaufman ER kırılımı, C24 yuvarlanan VWAP reclaim. Stop mesafesi filtresi 0.4–3.5 ATR(14); HTF trend filtresi (EMA20>EMA50 vb.). **Eşikler harici bir yapay zekâ "işçi" tarafından yazıldı; kitap/kaynak doğrulaması yapılmadı.**

## 5. Sonuçlar
Tüm 512 satır: `AUDIT_FAZ_E6_ALL_RESULTS.csv` (kolonlar: N, WR, NetR_sum, ExpR, PF, MaxDD_R × {tüm, ERA1, ERA2}). Aşağıda iki dönemde de pozitif ve min(Exp1,Exp2) en yüksek ilk 60 / 369 kombinasyon:

| Piyasa | Strateji | Çıkış | N1 | WR1 | Exp1 | PF1 | N2 | WR2 | Exp2 | PF2 |
|--|--|--|--|--|--|--|--|--|--|--|
| crypto | C14_VCP_MINERVINI | EX-D | 97 | 0.40 | 0.878 | 2.87 | 770 | 0.36 | 0.571 | 2.06 |
| bist_equity | C16_120BAR_HIGH_PROX_BO | EX-D | 598 | 0.35 | 0.526 | 1.85 | 1117 | 0.40 | 0.981 | 2.72 |
| bist_equity | C09_TURTLE_55_BO | EX-D | 510 | 0.36 | 0.516 | 1.89 | 1015 | 0.41 | 0.966 | 2.75 |
| crypto | C08_MACD_ZERO_PB | EX-D | 172 | 0.38 | 0.526 | 1.98 | 2103 | 0.31 | 0.483 | 1.83 |
| crypto | C22_CCI_100_BREAK | EX-D | 488 | 0.36 | 0.510 | 1.95 | 5581 | 0.32 | 0.477 | 1.85 |
| commodity_spot | C06_INSIDE_BAR_BO | EX-F | 99 | 0.35 | 0.564 | 1.99 | 211 | 0.38 | 0.454 | 1.84 |
| crypto | C01_EMA_STACK_PULLBACK | EX-D | 1119 | 0.28 | 0.588 | 1.87 | 12385 | 0.27 | 0.450 | 1.66 |
| crypto | C05_PINBAR_EMA_REJECT | EX-D | 428 | 0.20 | 0.462 | 1.56 | 4722 | 0.21 | 0.447 | 1.54 |
| crypto | C06_INSIDE_BAR_BO | EX-D | 415 | 0.30 | 0.670 | 1.97 | 3820 | 0.26 | 0.445 | 1.63 |
| commodity_spot | C06_INSIDE_BAR_BO | EX-B | 99 | 0.38 | 0.635 | 1.98 | 211 | 0.39 | 0.444 | 1.75 |
| commodity_spot | C03_RSI2_EXTREME_PB | EX-B | 89 | 0.39 | 0.541 | 1.88 | 152 | 0.39 | 0.433 | 1.62 |
| commodity_spot | C03_RSI2_EXTREME_PB | EX-D | 89 | 0.37 | 0.417 | 1.89 | 151 | 0.32 | 0.551 | 2.01 |
| crypto | C23_KAUFMAN_ER_BO | EX-D | 454 | 0.29 | 0.414 | 1.60 | 4677 | 0.28 | 0.432 | 1.62 |
| commodity_spot | C08_MACD_ZERO_PB | EX-B | 60 | 0.43 | 0.477 | 2.07 | 139 | 0.39 | 0.413 | 1.90 |
| crypto | C15_PIVOT_SH_RECLAIM | EX-D | 455 | 0.32 | 0.411 | 1.74 | 4767 | 0.33 | 0.407 | 1.75 |
| commodity_spot | C08_MACD_ZERO_PB | EX-F | 60 | 0.43 | 0.401 | 1.75 | 139 | 0.45 | 0.452 | 1.93 |
| commodity_spot | C03_RSI2_EXTREME_PB | EX-F | 89 | 0.36 | 0.424 | 1.69 | 152 | 0.37 | 0.390 | 1.58 |
| commodity_spot | C02_RSI5_CONNORS_PB | EX-B | 41 | 0.37 | 0.452 | 1.82 | 59 | 0.34 | 0.384 | 1.58 |
| bist_equity | C09_TURTLE_55_BO | EX-F | 519 | 0.42 | 0.380 | 1.80 | 1026 | 0.48 | 0.614 | 2.52 |
| crypto | C04_EMA50_DEEP_PB | EX-D | 525 | 0.28 | 0.378 | 1.61 | 6163 | 0.30 | 0.372 | 1.62 |
| bist_equity | C09_TURTLE_55_BO | EX-B | 519 | 0.43 | 0.364 | 1.73 | 1026 | 0.49 | 0.595 | 2.45 |
| commodity_spot | C02_RSI5_CONNORS_PB | EX-F | 41 | 0.37 | 0.491 | 1.93 | 59 | 0.32 | 0.363 | 1.54 |
| crypto | C19_OBV_BREAKOUT | EX-D | 323 | 0.34 | 0.445 | 1.82 | 3388 | 0.34 | 0.356 | 1.70 |
| crypto | C07_3BAR_PB_REVERSAL | EX-D | 538 | 0.29 | 0.485 | 1.76 | 5216 | 0.28 | 0.347 | 1.54 |
| crypto | C13_NR4_INSIDE_BO | EX-D | 559 | 0.23 | 0.342 | 1.45 | 4170 | 0.27 | 0.468 | 1.65 |
| bist_equity | C10_KELTNER_BO | EX-D | 639 | 0.42 | 0.334 | 1.74 | 1133 | 0.47 | 0.718 | 2.82 |
| us_equity | C05_PINBAR_EMA_REJECT | EX-D | 740 | 0.26 | 0.333 | 1.42 | 928 | 0.26 | 0.431 | 1.57 |
| bist_equity | C23_KAUFMAN_ER_BO | EX-D | 888 | 0.32 | 0.332 | 1.50 | 1533 | 0.39 | 1.025 | 2.67 |
| commodity_spot | C20_MFI_TREND_PB | EX-B | 85 | 0.45 | 0.387 | 1.83 | 176 | 0.41 | 0.331 | 1.59 |
| us_equity | C21_STOCH_TREND_PB | EX-B | 635 | 0.37 | 0.417 | 1.70 | 807 | 0.35 | 0.328 | 1.54 |
| us_equity | C05_PINBAR_EMA_REJECT | EX-B | 741 | 0.30 | 0.332 | 1.45 | 930 | 0.28 | 0.328 | 1.45 |
| crypto | C12_NR7_EXPANSION | EX-D | 683 | 0.24 | 0.326 | 1.44 | 5624 | 0.26 | 0.455 | 1.63 |
| bist_equity | C13_NR4_INSIDE_BO | EX-D | 790 | 0.29 | 0.326 | 1.44 | 824 | 0.40 | 1.189 | 3.03 |
| us_equity | C23_KAUFMAN_ER_BO | EX-D | 1151 | 0.35 | 0.335 | 1.54 | 1425 | 0.35 | 0.325 | 1.52 |
| commodity_spot | C06_INSIDE_BAR_BO | EX-D | 99 | 0.33 | 0.398 | 1.54 | 207 | 0.28 | 0.322 | 1.44 |
| commodity_spot | C20_MFI_TREND_PB | EX-F | 85 | 0.46 | 0.319 | 1.68 | 176 | 0.44 | 0.440 | 1.83 |
| us_equity | C01_EMA_STACK_PULLBACK | EX-D | 2430 | 0.34 | 0.359 | 1.58 | 2999 | 0.34 | 0.316 | 1.53 |
| crypto | C03_RSI2_EXTREME_PB | EX-D | 122 | 0.25 | 0.459 | 1.89 | 1324 | 0.31 | 0.315 | 1.67 |
| commodity_spot | C21_STOCH_TREND_PB | EX-D | 123 | 0.23 | 0.311 | 1.45 | 262 | 0.32 | 0.604 | 1.92 |
| us_equity | C20_MFI_TREND_PB | EX-B | 210 | 0.41 | 0.310 | 1.62 | 273 | 0.48 | 0.497 | 2.29 |
| us_equity | S03A | EX-D | 2784 | 0.38 | 0.308 | 1.55 | 3549 | 0.38 | 0.322 | 1.58 |
| us_equity | C20_MFI_TREND_PB | EX-F | 208 | 0.42 | 0.306 | 1.59 | 273 | 0.49 | 0.438 | 2.08 |
| bist_equity | C13_NR4_INSIDE_BO | EX-B | 794 | 0.36 | 0.303 | 1.48 | 832 | 0.46 | 0.837 | 2.71 |
| us_equity | C10_KELTNER_BO | EX-G | 619 | 0.45 | 0.301 | 1.50 | 859 | 0.47 | 0.428 | 1.77 |
| bist_equity | C16_120BAR_HIGH_PROX_BO | EX-B | 608 | 0.40 | 0.300 | 1.58 | 1127 | 0.48 | 0.547 | 2.29 |
| us_equity | S03A | EX-F | 2804 | 0.42 | 0.299 | 1.64 | 3560 | 0.40 | 0.303 | 1.64 |
| us_equity | C12_NR7_EXPANSION | EX-D | 1052 | 0.32 | 0.298 | 1.43 | 1252 | 0.30 | 0.339 | 1.50 |
| us_equity | C17_SUPERTREND_FLIP | EX-G | 255 | 0.45 | 0.357 | 1.62 | 332 | 0.44 | 0.298 | 1.50 |
| bist_equity | C08_MACD_ZERO_PB | EX-D | 372 | 0.33 | 0.294 | 1.51 | 692 | 0.38 | 0.676 | 2.29 |
| us_equity | S03A | EX-B | 2805 | 0.43 | 0.312 | 1.65 | 3560 | 0.40 | 0.290 | 1.59 |
| bist_equity | C16_120BAR_HIGH_PROX_BO | EX-F | 608 | 0.39 | 0.289 | 1.58 | 1127 | 0.46 | 0.538 | 2.29 |
| us_equity | S03A | EX-G | 2808 | 0.44 | 0.313 | 1.52 | 3572 | 0.43 | 0.286 | 1.47 |
| us_equity | C14_VCP_MINERVINI | EX-D | 223 | 0.39 | 0.286 | 1.59 | 177 | 0.38 | 0.349 | 1.74 |
| bist_equity | C07_3BAR_PB_REVERSAL | EX-D | 756 | 0.33 | 0.284 | 1.49 | 1382 | 0.38 | 0.737 | 2.35 |
| us_equity | C03_RSI2_EXTREME_PB | EX-B | 367 | 0.41 | 0.287 | 1.59 | 503 | 0.39 | 0.284 | 1.58 |
| us_equity | C09_TURTLE_55_BO | EX-G | 528 | 0.44 | 0.283 | 1.45 | 649 | 0.45 | 0.324 | 1.54 |
| bist_equity | C19_OBV_BREAKOUT | EX-D | 774 | 0.39 | 0.283 | 1.56 | 1254 | 0.46 | 0.800 | 2.86 |
| us_equity | C19_OBV_BREAKOUT | EX-G | 1007 | 0.43 | 0.282 | 1.46 | 1277 | 0.44 | 0.305 | 1.51 |
| commodity_spot | C14_VCP_MINERVINI | EX-B | 38 | 0.47 | 0.280 | 1.63 | 47 | 0.49 | 0.405 | 2.03 |
| bist_equity | C06_INSIDE_BAR_BO | EX-D | 740 | 0.29 | 0.279 | 1.38 | 975 | 0.40 | 1.127 | 2.97 |

### Çekirdek vs aday (N>=30, tüm dönem) — benim ilk yorumum (test edilecek iddia)
| Piyasa | En iyi çekirdek (Exp R, N) | En iyi aday (Exp R, N) | Pozitif kombinasyon çekirdek/aday |
|--|--|--|--|
| Kripto | S05A EX-D +0.663 (505) | C14 EX-D +0.605 (867) | 23/32 vs 89/96 |
| BIST | S03A EX-D +0.643 (6043) | C05 EX-D +0.850 (1208) | 8/8 vs 96/96 |
| ABD | S05A EX-F +0.324 (1301) | C20 EX-B +0.416 (483) | 8/8 vs 96/96 |
| Emtia | S05A EX-F +0.406 (217) | C05 EX-B +0.880 (225) | 8/8 vs 95/96 |
Medyan Exp R çekirdek/aday: kripto 0.076/0.114, BIST 0.364/0.385, ABD 0.301/0.257, emtia 0.144/0.243. Sonuç iddiası: "adaylar çekirdekten belirgin üstün değil".

## 6. Kullanıcının aklına gelmemiş olabilecek sınırlamalar / yanlılıklar
1. **Hayatta kalma/seçim yanlılığı**: evren proje sahibinin bugün seçtiği 98 enstrüman (bugünün kazananları ağırlıklı).
2. **Çoklu test / veri avcılığı**: 32×4×4=512 kombinasyon aynı veride hem seçildi hem sıralandı; düzeltme yok; holdout'a dokunulmadı (kasıtlı) ama hiç dış-örneklem testi yok. 369/512 "kazanan" oranı çok yüksek → test ya aşırı gevşek ya da veri/varsayım yanlılığı (uzun-yönlü boğa piyasası, giriş=kapanış, maliyet düşüklüğü) şüphesi.
3. Giriş kapanışta dolum; sonraki açılış/manuel gecikme yok. Gap riski yalnız stop slipajıyla.
4. N örtüşen sinyalleri sayar (yalnız 3 bar soğuma); Net R toplamı portföy eğrisi değil; pozisyon limiti/korelasyon/boyutlandırma yok; MaxDD işlem-sırası üzerinden.
5. Dönem karşılaştırılamazlığı: kriptoda ERA1 çok az enstrüman/işlem (ör. C14 kripto ERA1 N=97, ERA2 N=770); ERA2 güçlü boğa fazları içerir; yalnız-long yanlılığı.
6. Emtia = Yahoo sürekli vadeli (roll boşlukları düzeltilmemiş), spot değil.
7. Yahoo 1G zaman damgaları oturum açılışı; close_ts = açılış+1G/+7G varsayıldı (HTF hizası hafif muhafazakâr). Bölünme/temettü doğrulaması yok.
8. Çekirdek motor E6'da hız için 300-bar kayan pencere + önbellekli göstergeli sürüm (`_CachedFrozen8Engine`) ile çalıştı; orijinal motorla birebir eşdeğerlik **bağımsız doğrulanmadı** (FSM tabanlı S02A/S02B/S03B etkilenebilir). İlk çalıştırmada hata nedeniyle 0 çekirdek sinyal çıkmıştı, düzeltildi.
9. Aday eşiklerinin kaynağı doğrulanmadı; parametre ayarlama riski.
10. Maliyetler sabit bps; enstrüman bazlı doğrulanmadı; BIST'te komisyon dışı maliyet (BSMV vb.) yok.
11. WR tek başına karar metriği değil: üst sonuçların birçoğunda WR %27–40, PF 1.5–2.5 (trend-takip profili).
12. Kapsam: BIST short/VIOP ve kripto vadeli kapalı (proje yalnız-long kararı). 4S yalnız kripto.

## 7. Yeniden üretim
```
PYTHONPATH=trader/src python3 trader/scripts/faz_d3_ingest_long_history.py   # veri
PYTHONPATH=trader/src python3 trader/scripts/faz_e6_era_backtest.py          # E6 (~5 dk)
PYTHONPATH=trader/src python3 trader/scripts/faz_e5_candidate_research.py    # E5
```
Rapor: `FAZ_E6_ERA_BACKTEST_REPORT.json/SUMMARY.md`, `FAZ_E5_CANDIDATE_RESEARCH_*`. Denetçiye eklenmesi gerekenler: bu md, CSV, `faz_e6_era_backtest.py`, `faz_e5_candidate_research.py`, `swing/exit_policies.py`, `swing/strategies.py`, `swing/indicators.py`, `swing/features.py` (varsa) ve cost modülü. (Denetçi GitHub'a erişemiyorsa dosyaları ayrıca vermelisiniz.)
