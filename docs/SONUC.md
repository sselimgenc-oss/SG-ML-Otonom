# v4 sonucu (2026-12-04, config_v4.yaml, PLAN §12; yalnız BTCUSDT dev, holdout dokunulmadı)

**GATE: FAIL — v4 reddedildi** (varyant denenmez). Ham çıktı: `docs/v4_raw/BTC_wf.txt`; belirsizlik seçimleri: `docs/V4_NOTLAR.md`.
Başarısız kırılım (PDH/PDL süpürme), model logreg (sabit), GA %98.75 (K=4), OOS 2022-01..2025-11.

| arm | exp R | n | PF | maxDD R | %98.75 GA | gate |
|--|--|--|--|--|--|--|
| A | -0.101 | 147 | 0.86 | 24.5 | [-0.391, +0.198] | FAIL (exp, n, PF, DD, GA, C p49, cost2x -0.221) |
| B | +0.047 | 72 | 1.07 | 11.7 | [-0.359, +0.445] | FAIL (exp, n, PF, GA, C p74, D p76, cost2x -0.066) |

Maliyetsiz: A +0.020R, B +0.160R. TF bazlı B: 15m -0.383R (n=20), 1h +0.212R (n=52). Tüm dev A: -0.078R n=258.
Ek (aynı koşuda, bu bölümün parçası): XAU artık XAUUSDT perp (dev yok, yalnız ileri paper); PAXG/spot kodu kaldırıldı.

---
# v3 sonucu (2026-12-04, config_v3.yaml, PLAN §10; yalnız dev, holdout dokunulmadı)

**GATE: FAIL — v3 reddedildi** (hiçbir enstrümanda madde 1-3 geçmedi; varyant denenmez). Ham çıktılar: `docs/v3_raw/`.
Uygulama: stop = max(yapısal, 2·ATR14(1h), (2·taker + slip + slip_stop)·giriş / 0.10); bu, `costs.net_r`'nin stop çıkışında aldığı fee (giriş+çıkış) + giriş slip + stop slip'idir, funding hariç.
0.15R filtresi kapalı; zaman çıkışı 96h·(v3_stop/v2_stop)², üst sınır 240h; C kolu aynı kuralla. Testler: `tests/test_v3.py`.

| enstrüman | arm | exp R | n | PF | %95 GA | gate |
|--|--|--|--|--|--|--|
| BTC (OOS 2022-01..2025-11, hgb) | A | -0.046 | 581 | 0.93 | [-0.156, +0.068] | FAIL (exp, PF, DD 41.8, GA, C p32, cost2x -0.130) |
| BTC | B | +0.022 | 47 | 1.03 | [-0.390, +0.428] | FAIL (exp, n, PF, GA, C p57, D p85, cost2x -0.072) |
| XAU (OOS 2022-09..2025-11, hgb) | A | -0.021 | 118 | 0.94 | [-0.163, +0.125] | FAIL (exp, n, PF, GA, C p54, cost2x -0.106) |
| XAU | B | +0.030 | 110 | 1.10 | [-0.119, +0.188] | FAIL (exp, n, PF, GA, C p84, cost2x -0.055; D p95 OK) |
| SPX (2026-04..2026-11, WF yok) | A | -0.235 | 21 | 0.54 | [-0.568, +0.156] | yetersiz veri; kanıt değildir |
| OIL (2026-04..2026-11, WF yok) | A | -0.006 | 58 | 0.99 | [-0.349, +0.380] | yetersiz veri; kanıt değildir |

Maliyetsiz beklenti (OOS A): BTC +0.039R, XAU +0.064R. Karşılaştırma (tüm dev A): XAU v2 -0.282R n=48 -> v3 -0.049R n=186; BTC v2 -0.037R(OOS) -> -0.046R.
XAU maker duyarlılığı: atlandı: spot maker/taker ücret farkı doğrulanamadı (repoda maker ücreti belgesi yok).

---
# SONUC — Çoklu enstrüman (2026-12-04, config_v2.yaml, sgbot)

**GATE: FAIL — hiçbir enstrümanda kenar kanıtlanmadı; paper sonuçları kanıt değildir.** Holdout'a dokunulmadı.

- **BTC** (BTCUSDT perp): refactor sonrası v2 dev WF yeniden koşuldu, aşağıdaki v2 raporuyla birebir aynı (A -0.037R n=630, B -0.059R n=430).
- **XAU** (PAXGUSDT spot, vekil): dev 2020-09..2025-11, OOS 2022-09..2025-11.
  A tüm dev -0.282R n=48 PF 0.53; OOS A -0.386R n=25, B (hgb) -0.151R n=11; maliyetsiz bile A -0.256R.
  Kapı: n>=300 dahil tüm maddeler FAIL. Strateji PAXG'da çok seyrek sinyal üretiyor; örneklem kanıt için yetersiz.
- **SPX** (SPYUSDT perp, S&P 500 vekili; 2026-04..2026-11, WF yok): arm A -0.617R n=9 PF 0.25. Örneklem çok kısa, kanıt değildir.
- **OIL** (CLUSDT perp, WTI; 2026-04..2026-11, WF yok): arm A -0.033R n=93 PF 0.95, %95 GA [-0.31, +0.24]. Örneklem çok kısa, kanıt değildir.

PAXG vekil doğrulaması (15m kapanışlar, PAXGUSDT spot vs XAUUSDT perp):
| ay | n | ort. prim % | maks sapma % | 15m getiri korelasyonu |
|--|--|--|--|--|
| 2025-12 | 1984 | 0.394 | 1.200 | 0.645 (XAUUSDT liste ayı) |
| 2026-03 | 2976 | 0.125 | 2.076 | 0.982 |
| 2026-06 | 2880 | -0.156 | 0.477 | 0.988 |
| 2026-09 | 2880 | -0.076 | 0.367 | 0.985 |

---
# SONUC — Dev (walk-forward OOS) raporu: v1 ve v2

Veri: binance.vision BTCUSDT-PERP 15m + fundingRate, 2020-01..2026-11. Dev = 2020-01..2025-11; OOS = 2022-01..2025-11 (ilk eğitim 24 ay, aylık WF, purge).
**Holdout'a dokunulmadı** (iki deneme de kapı madde 1-3'te kaldı; holdout çalıştırılmaz).

## KARAR: KENAR YOK
- **v1** (config.yaml): A -0.27R, B -0.20R/işlem; maliyetsiz ~+0.03R. Maliyet sonrası zararda.
- **v2** (config_v2.yaml; ön-kayıtlı tek deneme, PLAN §9): A -0.04R (PF 0.94), B -0.06R (PF 0.92); %95 GA sıfırı kapsıyor, maliyet x2'de -0.14R/-0.17R. Maliyetsiz brüt beklenti yalnız ~+0.05..0.06R: maliyeti karşılayacak kenar yok.
- Kapı madde 1-3 her iki sürümde A ve B için **geçmedi** (beklenti >= +0.10R, PF >= 1.20, DD <= 15R, GA alt sınır > 0, C/D p95, maliyet x2). v2 C yüzdeliği 88/70, D 66: ML filtresi rastgeleden ayırt edilemiyor.
- TF ayrımı (v2, OOS): 1h A kolu +0.05R/PF 1.08 (n=263), 15m A -0.10R; istatistiksel olarak anlamlı değil, post-hoc seçim yapılmadı. v3 yok, parametre değişmedi.
- Proje paper-only tamamlandı (adım 7-8); canlı kilitli.

---
# v1 raporu (config.yaml)

## Arm A, tüm dev (2020-01..2025-11, ML'siz)

| arm | exp R | n | PF | maxDD R | %95 GA |  |
|--|--|--|--|--|--|--|
| A tüm dev | -0.246 | 2940 | 0.70 | 728.4 | [-0.297, -0.194] |  |

## Model seçimi (dev WF, B kolu net beklenti, eşik 0.40)

- hgb: exp -0.900R, n=15
- logreg: exp -0.196R, n=925

## Dev walk-forward OOS (2022-01..2025-11), model=logreg

| arm | exp R | n | PF | maxDD R | %95 GA | notlar |
|--|--|--|--|--|--|--|
| A | -0.274 | 1910 | 0.67 | 524.2 | [-0.338, -0.213] | C pct 100 | cost2x -0.574 | zero-cost +0.026 |
| B | -0.196 | 925 | 0.75 | 187.5 | [-0.287, -0.105] | C pct 100 | cost2x -0.445 | D pct 100 | zero-cost +0.052 |

## Gate (dev, madde 1-3)

- A: exp>=0.10=FAIL, n>=300=OK, pf>=1.20=FAIL, dd<=15=FAIL, ci_lo>0=FAIL, C_p95=OK, cost2x>=0=FAIL, ALL=FAIL
- B: exp>=0.10=FAIL, n>=300=OK, pf>=1.20=FAIL, dd<=15=FAIL, ci_lo>0=FAIL, C_p95=OK, cost2x>=0=FAIL, D_p95=OK, ALL=FAIL

## TF bazlı (OOS, net R)

| arm | tf | exp R | n | PF |
|--|--|--|--|--|
| A | 15m | -0.336 | 1324 | 0.61 |
| A | 1h | -0.136 | 586 | 0.81 |
| B | 15m | -0.260 | 492 | 0.69 |
| B | 1h | -0.123 | 433 | 0.83 |

## Eşik duyarlılığı (yalnız dev)

- eşik 0.35: exp -0.209R, n=1479, PF 0.73
- eşik 0.45: exp -0.100R, n=386, PF 0.86

## Yıl bazlı (net R)

A:
```
        n    exp      sum
time                     
2022  459 -0.312 -143.144
2023  491 -0.376 -184.691
2024  515 -0.135  -69.340
2025  445 -0.285 -127.012
```
B:
```
        n    exp     sum
time                    
2022  215 -0.230 -49.520
2023  259 -0.353 -91.366
2024  254  0.021   5.370
2025  197 -0.234 -46.057
```

---
# v2 raporu (config_v2.yaml)

v2: stop = max(yapısal, 2.0*ATR14(1h)), üst kırpma yok, gidiş-dönüş maliyet/stop > 0.15R ise sinyal atılır, zaman çıkışı 96 saat. C kolu aynı stop kuralıyla.

## Arm A, tüm dev (2020-01..2025-11, ML'siz)

| arm | exp R | n | PF | maxDD R | %95 GA |  |
|--|--|--|--|--|--|--|
| A tüm dev | -0.023 | 998 | 0.97 | 66.4 | [-0.111, +0.062] |  |

## Model seçimi (dev WF, B kolu net beklenti, eşik 0.40)

- hgb: exp -0.244R, n=91
- logreg: exp -0.059R, n=430

## Dev walk-forward OOS (2022-01..2025-11), model=logreg

| arm | exp R | n | PF | maxDD R | %95 GA | notlar |
|--|--|--|--|--|--|--|
| A | -0.037 | 630 | 0.94 | 39.2 | [-0.141, +0.072] | C pct 88 | cost2x -0.137 | zero-cost +0.062 |
| B | -0.059 | 430 | 0.92 | 46.8 | [-0.195, +0.070] | C pct 70 | cost2x -0.169 | D pct 66 | zero-cost +0.051 |

## Gate (dev, madde 1-3)

- A: exp>=0.10=FAIL, n>=300=OK, pf>=1.20=FAIL, dd<=15=FAIL, ci_lo>0=FAIL, C_p95=FAIL, cost2x>=0=FAIL, ALL=FAIL
- B: exp>=0.10=FAIL, n>=300=OK, pf>=1.20=FAIL, dd<=15=FAIL, ci_lo>0=FAIL, C_p95=FAIL, cost2x>=0=FAIL, D_p95=FAIL, ALL=FAIL

## TF bazlı (OOS, net R)

| arm | tf | exp R | n | PF |
|--|--|--|--|--|
| A | 15m | -0.100 | 367 | 0.86 |
| A | 1h | +0.050 | 263 | 1.08 |
| B | 15m | +0.001 | 243 | 1.00 |
| B | 1h | -0.136 | 187 | 0.81 |

## Eşik duyarlılığı (yalnız dev)

- eşik 0.35: exp -0.042R, n=580, PF 0.94
- eşik 0.45: exp -0.230R, n=167, PF 0.70

## Yıl bazlı (net R)

A:
```
        n    exp     sum
time                    
2022  165 -0.203 -33.566
2023  146  0.085  12.422
2024  183  0.033   5.989
2025  136 -0.062  -8.390
```
B:
```
        n    exp     sum
time                    
2022   98 -0.206 -20.215
2023   96 -0.002  -0.153
2024  139 -0.005  -0.751
2025   97 -0.042  -4.109
```
