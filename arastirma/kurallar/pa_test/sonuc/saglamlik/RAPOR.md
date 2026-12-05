# RAPOR (TEST_PROTOKOL, kurallar disinda yorum yok)

## Huni

| adim                                                      |   giren |   gecen |   elenen |
|:----------------------------------------------------------|--------:|--------:|---------:|
| G0                                                        |    2330 |    2208 |      122 |
| T1 (IS secim + OOS onay)                                  |    2208 |      44 |     2164 |
| T2 (BH; aile m=135 T1_IS configleri, giren = T1 gecenler) |      44 |       2 |       42 |
| T4                                                        |       2 |       2 |        0 |
| T3-H                                                      |       2 |       2 |        0 |
| T8                                                        |       2 |       1 |        1 |
| T5                                                        |       1 |       1 |        0 |
| T6                                                        |       1 |       1 |        0 |
| T3-S (yumusak, elemez)                                    |       1 |       1 |        0 |
| T7 (yumusak, elemez)                                      |       1 |       1 |        0 |
| A listesi                                                 |       1 |       1 |        0 |
| B listesi                                                 |       1 |       0 |        0 |

## A ve B listeleri

A:
| kod     | tf   | sinif   | liste   |   PF_S2_OOS |   PF_S0 |   PF_S1 |   PF_S2 |   ort_S2 |   n_FULL |   kirilma_maliyeti |   fon_top | T3S   |   medyan_maruz |   oran_MAR_ustun | tek_yon   |   pay_en_iyi_sembol |   pay_en_iyi_yil | T7   |   PF_0 |   medyan_PF_v |   min_PF_v_10 |   DD95 |   P_zarar |   DD_gercek |   PF_IS |   PF_OOS |   ort_OOS |
|:--------|:-----|:--------|:--------|------------:|--------:|--------:|--------:|---------:|---------:|-------------------:|----------:|:------|---------------:|-----------------:|:----------|--------------------:|-----------------:|:-----|-------:|--------------:|--------------:|-------:|----------:|------------:|--------:|---------:|----------:|
| PA_3110 | 4h   | kripto  | A       |      1.2421 |  1.7476 |  1.6655 |  1.6206 |   0.0223 |     7768 |             0.0141 |   29.4884 | True  |         0.2943 |              0.6 | False     |              0.1728 |           0.5461 | True | 1.6206 |        1.6109 |        1.6078 | 0.3406 |    0.0002 |      0.3532 |  2.0725 |   1.2942 |    0.0096 |

B:
(bos)

## Her adimda elenenler

T1: elenen config sayisi 2286; kural basina (bir config birden fazla kural kacirabilir; IS elemesi OOS kurallarini degerlendirmez):
| kural   |   adet |
|:--------|-------:|
| I5      |   1965 |
| I3      |   1894 |
| I6      |   1779 |
| I4      |   1666 |
| I1      |    262 |
| O2      |     82 |
| O5      |     81 |
| O4      |     75 |
| O3      |     74 |
| I2      |     31 |

T1_IS gecip T1_OOS kalan: 91 config

T2: T1 gecenlerden elenen (q>0.10):
| kod          | tf   | sinif   |   ort_gercek |      p |      q |
|:-------------|:-----|:--------|-------------:|-------:|-------:|
| PA_10717     | 1d   | hisse   |       0.005  | 0.7483 | 1      |
| PA_11278     | 1d   | hisse   |       0.0038 | 0.7123 | 1      |
| PA_12149     | 1d   | hisse   |       0.0154 | 0.987  | 1      |
| PA_12149     | 4h   | emtia   |       0.0076 | 0.034  | 0.4585 |
| PA_12953     | 1d   | hisse   |       0.0094 | 0.6763 | 1      |
| PA_13699     | 1d   | hisse   |       0.0066 | 0.8272 | 1      |
| PA_13699     | 4h   | emtia   |       0.0026 | 0.0559 | 0.6294 |
| PA_14768     | 1d   | kripto  |       0.0038 | 0.3936 | 1      |
| PA_15287     | 4h   | emtia   |       0.0025 | 0.1419 | 1      |
| PA_1601      | 1d   | hisse   |       0.0039 | 0.961  | 1      |
| PA_16078     | 1d   | hisse   |       0.0174 | 0.7572 | 1      |
| PA_16377     | 1d   | hisse   |       0.0073 | 0.7403 | 1      |
| PA_17114     | 1d   | emtia   |       0.0401 | 0.9391 | 1      |
| PA_17114     | 1d   | hisse   |       0.0986 | 0.1558 | 1      |
| PA_17114     | 1h   | emtia   |       0.0039 | 0.4346 | 1      |
| PA_17114     | 4h   | hisse   |       0.0025 | 0.985  | 1      |
| PA_2159      | 1d   | hisse   |       0.0077 | 0.6693 | 1      |
| PA_2321      | 1d   | emtia   |       0.0257 | 0.024  | 0.3596 |
| PA_2387      | 1d   | hisse   |       0.0059 | 0.7962 | 1      |
| PA_2424      | 1d   | hisse   |       0.0085 | 0.7732 | 1      |
| PA_3036      | 1d   | hisse   |       0.0055 | 0.989  | 1      |
| PA_3082      | 1d   | hisse   |       0.0067 | 0.8432 | 1      |
| PA_3082      | 1d   | kripto  |       0.015  | 0.024  | 0.3596 |
| PA_3110      | 1d   | hisse   |       0.0303 | 0.9231 | 1      |
| PA_3110      | 1d   | kripto  |       0.0708 | 0.004  | 0.1079 |
| PA_3168      | 1d   | emtia   |       0.0177 | 0.1079 | 1      |
| PA_3168      | 1d   | hisse   |       0.0144 | 0.2188 | 1      |
| PA_3526      | 1d   | hisse   |       0.006  | 0.8581 | 1      |
| PA_3764      | 1d   | hisse   |       0.0086 | 0.4925 | 1      |
| PA_3822      | 1d   | kripto  |       0.0167 | 0.2797 | 1      |
| PA_5610      | 1d   | hisse   |       0.0095 | 1      | 1      |
| PA_5610      | 4h   | emtia   |       0.0114 | 0.038  | 0.4659 |
| PA_5797      | 1d   | hisse   |       0.0048 | 0.4835 | 1      |
| PA_5831      | 1d   | hisse   |       0.0049 | 0.7133 | 1      |
| PA_6218      | 1d   | emtia   |       0.0019 | 0.8671 | 1      |
| PA_6267      | 1d   | hisse   |       0.0125 | 0.4426 | 1      |
| PA_6578      | 1d   | hisse   |       0.0045 | 0.9321 | 1      |
| PA_6580      | 1d   | hisse   |       0.0151 | 0.3217 | 1      |
| PA_7017      | 4h   | emtia   |       0.0023 | 0.3037 | 1      |
| PA_7545      | 1d   | hisse   |       0.0079 | 0.6404 | 1      |
| PA_7910      | 1d   | hisse   |       0.0071 | 0.7562 | 1      |
| PA_PA-TRD-04 | 1d   | kripto  |       0.0481 | 0.003  | 0.1011 |

T2: T1_IS gecip T1 OOS'ta kalan ama q<=0.10 olan (bilgi): | kod     | tf   | sinif   |     q |
|:--------|:-----|:--------|------:|
| PA_3166 | 4h   | kripto  | 0.045 |

T4: elenen
(bos)

T3-H: elenen
(bos)

T8: elenen
| kod     | tf   | sinif   | neden   |
|:--------|:-----|:--------|:--------|
| PA_7885 | 1d   | kripto  | K1      |

T5: elenen
(bos)

T6: elenen
(bos)

## T5_eslenmeyen
| kod     | parametre   |   deger | sebep                                                                                                                                                     |
|:--------|:------------|--------:|:----------------------------------------------------------------------------------------------------------------------------------------------------------|
| PA_3110 | fe1         |      20 | fable_ekleri deger 'none; only the 20-bar channel exit': ayni 20 literali N_cikis ile ayni; ikinci bagimsiz parametre olarak konumlandirilamaz (belirsiz) |

## Fonlama kapsami
| sembol   |   olay |   slot |   kapsam |
|:---------|-------:|-------:|---------:|
| BTCUSDT  |   7578 |   7578 |   1      |
| ETHUSDT  |   7578 |   7578 |   1      |
| SOLUSDT  |   6881 |   6807 |   1.0109 |
| XRPUSDT  |   7561 |   7562 |   0.9999 |
| BNBUSDT  |   7457 |   7457 |   1      |
| TRXUSDT  |   7535 |   7535 |   1      |
| ADAUSDT  |   7487 |   7487 |   1      |
| DOGEUSDT |   7003 |   7004 |   0.9999 |
| DOTUSDT  |   6875 |   6876 |   0.9999 |
| LINKUSDT |   7529 |   7529 |   1      |
| LTCUSDT  |   7553 |   7553 |   1      |
| BCHUSDT  |   7578 |   7578 |   1      |
| AVAXUSDT |   6779 |   6780 |   0.9999 |
| ATOMUSDT |   7465 |   7466 |   0.9999 |
| ETCUSDT  |   7532 |   7532 |   1      |
| XLMUSDT  |   7520 |   7520 |   1      |
| UNIUSDT  |   6794 |   6795 |   0.9999 |
| FILUSDT  |   6710 |   6711 |   0.9999 |
| NEARUSDT |   6713 |   6713 |   1      |
| AAVEUSDT |   6710 |   6711 |   0.9999 |

## T9 portfoy

| donem   |   K |   CAGR |    vol |   sharpe |   maxDD |    MAR |   en_kotu_ay |   ort_korelasyon |    y2020 |    y2021 |    y2022 |    y2023 |   y2024 |   y2025 |   y2026 | gecti   | neden    |
|:--------|----:|-------:|-------:|---------:|--------:|-------:|-------------:|-----------------:|---------:|---------:|---------:|---------:|--------:|--------:|--------:|:--------|:---------|
| FULL    |   1 | 0.3278 | 0.312  |   1.0636 |  0.3981 | 0.8234 |      -0.1199 |              nan |   0.3312 |   2.7157 |  -0.1679 |   0.4079 |  0.5786 | -0.1943 | -0.0341 | False   | F1;F2;F3 |
| OOS     |   1 | 0.073  | 0.2713 |   0.3943 |  0.3981 | 0.1833 |      -0.1199 |              nan | nan      | nan      | nan      | nan      |  0.5786 | -0.1943 | -0.0341 | False   | F1;F2;F3 |

A listesinde 1 config: portfoy yok (K=1; tek config tek basina portfoy olarak raporlandi).

## T3 / T7 yumusak testler
| kod     | tf   | sinif   |   medyan_maruz |   medyan_uzun_oran | T3H   |   oran_MAR_ustun |   medyan_net_s |   medyan_net_b | T3S   |   n_long |   PF_long |   ort_long |   n_short |   PF_short |   ort_short | tek_yon   |   neden |
|:--------|:-----|:--------|---------------:|-------------------:|:------|-----------------:|---------------:|---------------:|:------|---------:|----------:|-----------:|----------:|-----------:|------------:|:----------|--------:|
| PA_3110 | 4h   | kripto  |         0.2943 |             0.0099 | True  |              0.6 |         1.6862 |         1.1919 | True  |     7768 |    1.6206 |     0.0223 |         0 |     0      |      0      | False     |     nan |
| PA_7885 | 1d   | kripto  |         0.6114 |             0.0187 | True  |              0.4 |        -0.348  |         0.1576 | False |     5341 |    1.4849 |     0.0218 |      4257 |     0.8057 |     -0.0077 | True      |     nan |
| kod     | tf   | sinif   |   n_tanimsiz |   n_BOGA |   PF_BOGA |   ort_BOGA |   n_AYI |   PF_AYI |   ort_AYI |   n_YATAY |   PF_YATAY |   ort_YATAY |   n_YUKSEK |   PF_YUKSEK |   ort_YUKSEK |   n_DUSUK |   PF_DUSUK |   ort_DUSUK | gecti   |   neden |
|:--------|:-----|:--------|-------------:|---------:|----------:|-----------:|--------:|---------:|----------:|----------:|-----------:|------------:|-----------:|------------:|-------------:|----------:|-----------:|------------:|:--------|--------:|
| PA_3110 | 4h   | kripto  |          815 |     2539 |    1.6479 |     0.0241 |    3458 |    1.542 |     0.017 |       956 |     1.1886 |      0.0075 |       2503 |       1.254 |       0.0111 |      4450 |      1.754 |      0.0223 | True    |     nan |