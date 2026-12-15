# FAZ E4 — Yalnızca 4H & 1D (1H Kapalı) · Long vs Short (BIST VIOP & Kripto Futures Dahil)

- **Kapsam:** `96` enstrüman, süre `221.67s`, holdout kilidi `< 2026-05-01`
- **Timeframe Kuralı:** Yalnızca `4h` (HTF `1d`) ve `1d` (HTF `1w`) girişleri; `1h` kapalı.
- **Short Testi:** BIST-30 (VIOP proxy) ve tüm Kripto-29 (Futures proxy) için `shortable=True` ile test edildi.

## Piyasa × Yön Bazlı En İyi 3 Strateji-Çıkış (15 dk Gecikme, min 15 işlem)

| Piyasa | Yön | Strateji | Çıkış | İşlem | Win Rate | Net R | Beklenti (Net R) | PF | Max DD |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| `bist_equity` | `LONG` | `S03A` | `EX-B` | 1199 | %41.8 | +399.69 | +0.3334 | 1.64 | 76.7 |
| `bist_equity` | `LONG` | `S05A` | `EX-G` | 140 | %45.7 | +45.27 | +0.3233 | 1.56 | 19.2 |
| `bist_equity` | `LONG` | `S03A` | `EX-F` | 1206 | %40.9 | +389.25 | +0.3228 | 1.64 | 55.5 |
| `bist_equity` | `SHORT` | `S05A` | `EX-A` | 81 | %27.2 | -12.17 | -0.1503 | 0.39 | 13.8 |
| `bist_equity` | `SHORT` | `S03A` | `EX-A` | 709 | %18.8 | -334.02 | -0.4711 | 0.20 | 334.0 |
| `bist_equity` | `SHORT` | `S03A` | `EX-E` | 702 | %27.2 | -344.65 | -0.4910 | 0.06 | 344.7 |
| `commodity_spot` | `LONG` | `S05A` | `EX-F` | 25 | %48.0 | +43.25 | +1.7298 | 5.16 | 5.2 |
| `commodity_spot` | `LONG` | `S05A` | `EX-C` | 24 | %50.0 | +40.37 | +1.6822 | 4.27 | 7.0 |
| `commodity_spot` | `LONG` | `S05A` | `EX-B` | 25 | %40.0 | +35.52 | +1.4206 | 4.08 | 4.8 |
| `commodity_spot` | `SHORT` | `S03B` | `EX-A` | 22 | %31.8 | -0.74 | -0.0337 | 0.86 | 3.5 |
| `commodity_spot` | `SHORT` | `S03B` | `EX-B` | 18 | %33.3 | -0.85 | -0.0471 | 0.88 | 5.2 |
| `commodity_spot` | `SHORT` | `S03B` | `EX-D` | 21 | %33.3 | -3.45 | -0.1641 | 0.59 | 5.2 |
| `crypto` | `LONG` | `S05A` | `EX-D` | 94 | %27.7 | +29.48 | +0.3136 | 1.74 | 24.5 |
| `crypto` | `LONG` | `S05A` | `EX-B` | 92 | %34.8 | +11.92 | +0.1296 | 1.22 | 27.5 |
| `crypto` | `LONG` | `S05A` | `EX-F` | 92 | %33.7 | +8.37 | +0.0909 | 1.15 | 31.1 |
| `crypto` | `SHORT` | `S03B` | `EX-A` | 17 | %29.4 | +2.75 | +0.1615 | 1.40 | 6.0 |
| `crypto` | `SHORT` | `S05A` | `EX-G` | 94 | %39.4 | +14.76 | +0.1570 | 1.25 | 13.8 |
| `crypto` | `SHORT` | `S03B` | `EX-B` | 15 | %26.7 | +2.00 | +0.1333 | 1.29 | 6.9 |
| `us_equity` | `LONG` | `S03A` | `EX-B` | 1054 | %37.2 | +326.91 | +0.3102 | 1.59 | 51.7 |
| `us_equity` | `LONG` | `S03A` | `EX-C` | 1046 | %40.2 | +316.79 | +0.3029 | 1.48 | 54.6 |
| `us_equity` | `LONG` | `S03A` | `EX-F` | 1058 | %35.7 | +312.61 | +0.2955 | 1.61 | 47.3 |
| `us_equity` | `SHORT` | `S05A` | `EX-A` | 66 | %30.3 | -13.20 | -0.2000 | 0.29 | 13.5 |
| `us_equity` | `SHORT` | `S05A` | `EX-D` | 65 | %23.1 | -22.93 | -0.3527 | 0.41 | 25.0 |
| `us_equity` | `SHORT` | `S05A` | `EX-G` | 63 | %25.4 | -22.55 | -0.3579 | 0.59 | 33.1 |
