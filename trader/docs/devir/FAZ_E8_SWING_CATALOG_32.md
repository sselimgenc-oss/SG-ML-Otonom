# FAZ E8 — 32 Strateji Al-Sat Kataloğu (Kategoriler, Benzerlik Oranları ve Saf Swing Metrikleri)

- **Al-tut karşılaştırması yok.** Tüm metrikler **gerçekçi 2× masraf + 0× kaldıraç spot + dinamik ATR + `risk_dist >= 0.25 ATR`** ile hesaplanmıştır.
- **Okuma anahtarı:** `WR`: Kazanma oranı · `PF`: Kâr faktörü · `2x`: 2× masraf sonrası işlem başı ortalama net R · `Gec`: +0.25 ATR geç girme + 2× masraf sonrası net R · `Ort`: Ortalama elde tutma süresi · `DD`: En büyük hesap düşüşü.
- **Benzerlik:** Aynı enstrümanda aynı barda/saatte birlikte sinyal üretme oranı (`Jaccard`: iki yönlü benzerlik, `kapsama`: küçük kümenin ne kadarı büyük kümenin içinde).

## 1. Trend Kırılımı (Breakout)

| Strateji | Açıklama | En Benzer 2 Strateji (Aynı Bar Çakışması) | BIST (2×) | ABD (2×) | Kripto (2×) | Emtia (2×) |
| --- | --- | --- | --- | --- | --- | --- |
| `S03A` | Çekirdek · Donchian kanal kırılımı | `C22` (%17 Jaccard / %57 kapsama), `C11` (%14 Jaccard / %64 kapsama) | `EX-F` WR %46 · PF 1.96 · 2x `+0.40R` (Gec `+0.30R`) · Ort 18 gün · DD %35 | `EX-D` WR %38 · PF 1.64 · 2x `+0.37R` (Gec `+0.22R`) · Ort 26 gün · DD %27 | `EX-D` WR %32 · PF 1.51 · 2x `+0.37R` (Gec `+0.22R`) · Ort 24 bar · DD %70 | `EX-F` WR %38 · PF 1.29 · 2x `+0.12R` (Gec `-0.03R`) · Ort 15 gün · DD %30 |
| `S03B` | Çekirdek · Darvas kutu kırılımı (FSM) | `C14` (%2 Jaccard / %19 kapsama), `S04A` (%2 Jaccard / %17 kapsama) | N=25 (<30) | N=29 (<30) | `EX-D` WR %19 · PF 1.29 · 2x `+0.14R` (Gec `+0.03R`) · Ort 21 bar · DD %45 | N=4 (<30) |
| `C09_TURTLE_55_BO` | Aday · 55-bar Turtle kırılımı | `C16` (%45 Jaccard / %65 kapsama), `C23` (%31 Jaccard / %61 kapsama) | `EX-F` WR %44 · PF 2.13 · 2x `+0.57R` (Gec `+0.43R`) · Ort 17 gün · DD %22 | `EX-G` WR %45 · PF 1.54 · 2x `+0.24R` (Gec `+0.14R`) · Ort 18 gün · DD %15 | `EX-D` WR %31 · PF 1.62 · 2x `+0.62R` (Gec `+0.44R`) · Ort 22 bar · DD %60 | `EX-F` WR %36 · PF 1.40 · 2x `+0.18R` (Gec `-0.00R`) · Ort 12 gün · DD %12 |
| `C10_KELTNER_BO` | Aday · Keltner üst bant kırılımı | `C16` (%17 Jaccard / %30 kapsama), `C11` (%17 Jaccard / %31 kapsama) | `EX-D` WR %43 · PF 2.32 · 2x `+0.63R` (Gec `+0.50R`) · Ort 30 gün · DD %21 | `EX-G` WR %49 · PF 1.78 · 2x `+0.35R` (Gec `+0.28R`) · Ort 30 gün · DD %22 | `EX-D` WR %34 · PF 1.78 · 2x `+0.55R` (Gec `+0.42R`) · Ort 29 bar · DD %26 | `EX-G` WR %42 · PF 1.33 · 2x `+0.17R` (Gec `+0.07R`) · Ort 24 gün · DD %14 |
| `C11_BB_UPPER_BO` | Aday · Bollinger üst bant kırılımı | `C15` (%20 Jaccard / %38 kapsama), `C10` (%17 Jaccard / %31 kapsama) | `EX-F` WR %50 · PF 1.71 · 2x `+0.33R` (Gec `+0.23R`) · Ort 23 gün · DD %26 | `EX-D` WR %39 · PF 1.71 · 2x `+0.32R` (Gec `+0.20R`) · Ort 28 gün · DD %15 | `EX-D` WR %33 · PF 1.58 · 2x `+0.45R` (Gec `+0.31R`) · Ort 26 bar · DD %59 | `EX-F` WR %44 · PF 1.27 · 2x `+0.19R` (Gec `+0.03R`) · Ort 19 gün · DD %14 |
| `C15_PIVOT_SH_RECLAIM` | Aday · Son onaylı tepe (pivot) kırılımı | `C22` (%26 Jaccard / %43 kapsama), `C19` (%22 Jaccard / %41 kapsama) | `EX-D` WR %40 · PF 2.13 · 2x `+0.51R` (Gec `+0.37R`) · Ort 28 gün · DD %39 | `EX-D` WR %40 · PF 1.61 · 2x `+0.25R` (Gec `+0.12R`) · Ort 27 gün · DD %15 | `EX-D` WR %34 · PF 1.96 · 2x `+0.55R` (Gec `+0.40R`) · Ort 27 bar · DD %52 | `EX-F` WR %44 · PF 1.62 · 2x `+0.35R` (Gec `+0.21R`) · Ort 19 gün · DD %16 |
| `C16_120BAR_HIGH_PROX_BO` | Aday · 120-bar zirve kırılımı | `C09` (%45 Jaccard / %65 kapsama), `C23` (%34 Jaccard / %63 kapsama) | `EX-F` WR %42 · PF 1.91 · 2x `+0.48R` (Gec `+0.34R`) · Ort 17 gün · DD %28 | `EX-D` WR %41 · PF 1.94 · 2x `+0.25R` (Gec `+0.11R`) · Ort 25 gün · DD %11 | `EX-D` WR %33 · PF 2.02 · 2x `+0.57R` (Gec `+0.40R`) · Ort 23 bar · DD %38 | `EX-G` WR %46 · PF 1.47 · 2x `+0.30R` (Gec `+0.23R`) · Ort 13 gün · DD %9 |

## 2. Sıkışma & Volatilite Patlaması (Squeeze / Compression)

| Strateji | Açıklama | En Benzer 2 Strateji (Aynı Bar Çakışması) | BIST (2×) | ABD (2×) | Kripto (2×) | Emtia (2×) |
| --- | --- | --- | --- | --- | --- | --- |
| `S01A` | Çekirdek · Volatilite sıkışma kırılımı A (4S) | `S01B` (%33 Jaccard / %76 kapsama), `C01` (%23 Jaccard / %75 kapsama) | - | - | `EX-D` WR %29 · PF 1.69 · 2x `+0.24R` (Gec `+0.07R`) · Ort 20 bar · DD %62 | - |
| `S01B` | Çekirdek · Volatilite sıkışma kırılımı B (4S) | `S01A` (%33 Jaccard / %76 kapsama), `C24` (%11 Jaccard / %36 kapsama) | - | - | `EX-D` WR %31 · PF 1.78 · 2x `+0.34R` (Gec `+0.16R`) · Ort 21 bar · DD %37 | - |
| `C06_INSIDE_BAR_BO` | Aday · Inside-bar (iç mum) kırılımı | `C13` (%46 Jaccard / %63 kapsama), `C07` (%21 Jaccard / %41 kapsama) | `EX-D` WR %32 · PF 1.85 · 2x `+0.84R` (Gec `+0.61R`) · Ort 24 gün · DD %27 | `EX-G` WR %43 · PF 1.39 · 2x `+0.14R` (Gec `+0.02R`) · Ort 15 gün · DD %17 | `EX-D` WR %30 · PF 2.10 · 2x `+0.53R` (Gec `+0.32R`) · Ort 21 bar · DD %48 | `EX-B` WR %34 · PF 1.59 · 2x `+0.31R` (Gec `+0.14R`) · Ort 12 gün · DD %11 |
| `C12_NR7_EXPANSION` | Aday · Son 7 barın en dar mumu (NR7) çıkışı | `C13` (%35 Jaccard / %63 kapsama), `C06` (%19 Jaccard / %40 kapsama) | `EX-D` WR %31 · PF 1.87 · 2x `+0.83R` (Gec `+0.59R`) · Ort 24 gün · DD %33 | `EX-D` WR %36 · PF 1.83 · 2x `+0.31R` (Gec `+0.12R`) · Ort 22 gün · DD %23 | `EX-D` WR %26 · PF 1.48 · 2x `+0.51R` (Gec `+0.28R`) · Ort 20 bar · DD %67 | `EX-F` WR %29 · PF 1.56 · 2x `+0.23R` (Gec `-0.01R`) · Ort 11 gün · DD %16 |
| `C13_NR4_INSIDE_BO` | Aday · Dar 4-bar + inside-bar çıkışı | `C06` (%46 Jaccard / %63 kapsama), `C12` (%35 Jaccard / %63 kapsama) | `EX-D` WR %31 · PF 1.91 · 2x `+0.80R` (Gec `+0.57R`) · Ort 24 gün · DD %37 | `EX-G` WR %42 · PF 1.32 · 2x `+0.13R` (Gec `+0.00R`) · Ort 14 gün · DD %12 | `EX-D` WR %26 · PF 1.61 · 2x `+0.58R` (Gec `+0.35R`) · Ort 20 bar · DD %56 | `EX-B` WR %34 · PF 1.54 · 2x `+0.29R` (Gec `+0.09R`) · Ort 12 gün · DD %14 |
| `C14_VCP_MINERVINI` | Aday · Volatilite daralması (VCP benzeri) kırılım | `C19` (%11 Jaccard / %60 kapsama), `C09` (%9 Jaccard / %41 kapsama) | `EX-D` WR %43 · PF 2.62 · 2x `+0.77R` (Gec `+0.64R`) · Ort 30 gün · DD %23 | `EX-D` WR %41 · PF 2.05 · 2x `+0.36R` (Gec `+0.24R`) · Ort 30 gün · DD %15 | `EX-D` WR %35 · PF 2.19 · 2x `+0.67R` (Gec `+0.52R`) · Ort 29 bar · DD %39 | `EX-B` WR %37 · PF 2.70 · 2x `+0.71R` (Gec `+0.48R`) · Ort 14 gün · DD %6 |

## 3. Trend İçi Geri Çekilme (Trend Pullback)

| Strateji | Açıklama | En Benzer 2 Strateji (Aynı Bar Çakışması) | BIST (2×) | ABD (2×) | Kripto (2×) | Emtia (2×) |
| --- | --- | --- | --- | --- | --- | --- |
| `S02A` | Çekirdek · Kırılım sonrası retest A (4S) | `S02B` (%5 Jaccard / %30 kapsama), `C10` (%3 Jaccard / %10 kapsama) | - | - | `EX-D` WR %23 · PF 1.41 · 2x `+0.22R` (Gec `+0.00R`) · Ort 16 bar · DD %54 | - |
| `S02B` | Çekirdek · Kırılım sonrası retest B (4S) | `S02A` (%5 Jaccard / %30 kapsama), `S01B` (%1 Jaccard / %9 kapsama) | - | - | `EX-D` WR %15 · PF 0.77 · 2x `-0.20R` (Gec `-0.35R`) · Ort 13 bar · DD %71 | - |
| `S04A` | Çekirdek · Trend içi geri çekilme (4S) | `C11` (%10 Jaccard / %42 kapsama), `C15` (%6 Jaccard / %35 kapsama) | - | - | `EX-D` WR %29 · PF 1.44 · 2x `+0.31R` (Gec `+0.14R`) · Ort 22 bar · DD %54 | - |
| `C01_EMA_STACK_PULLBACK` | Aday · EMA dizilimi üstünde geri çekilme | `S01A` (%23 Jaccard / %75 kapsama), `C24` (%21 Jaccard / %58 kapsama) | `EX-F` WR %40 · PF 1.61 · 2x `+0.28R` (Gec `+0.14R`) · Ort 18 gün · DD %37 | `EX-D` WR %33 · PF 1.50 · 2x `+0.35R` (Gec `+0.17R`) · Ort 23 gün · DD %25 | `EX-D` WR %31 · PF 1.86 · 2x `+0.48R` (Gec `+0.28R`) · Ort 22 bar · DD %57 | `EX-F` WR %36 · PF 1.56 · 2x `+0.31R` (Gec `+0.13R`) · Ort 15 gün · DD %22 |
| `C04_EMA50_DEEP_PB` | Aday · EMA50'ye derin geri çekilme | `C07` (%23 Jaccard / %41 kapsama), `C24` (%21 Jaccard / %38 kapsama) | `EX-F` WR %46 · PF 1.69 · 2x `+0.37R` (Gec `+0.25R`) · Ort 22 gün · DD %32 | `EX-D` WR %39 · PF 1.71 · 2x `+0.31R` (Gec `+0.16R`) · Ort 25 gün · DD %24 | `EX-D` WR %32 · PF 1.78 · 2x `+0.46R` (Gec `+0.29R`) · Ort 24 bar · DD %56 | `EX-B` WR %38 · PF 1.51 · 2x `+0.30R` (Gec `+0.14R`) · Ort 15 gün · DD %13 |
| `C05_PINBAR_EMA_REJECT` | Aday · EMA'dan uzun alt fitil (pinbar) reddi | `C01` (%8 Jaccard / %29 kapsama), `S01A` (%7 Jaccard / %13 kapsama) | `EX-D` WR %26 · PF 2.25 · 2x `+0.78R` (Gec `+0.44R`) · Ort 18 gün · DD %32 | `EX-B` WR %34 · PF 1.50 · 2x `+0.24R` (Gec `-0.00R`) · Ort 13 gün · DD %16 | `EX-D` WR %22 · PF 1.98 · 2x `+0.43R` (Gec `+0.16R`) · Ort 17 bar · DD %67 | `EX-F` WR %28 · PF 1.78 · 2x `+0.60R` (Gec `+0.30R`) · Ort 10 gün · DD %15 |
| `C07_3BAR_PB_REVERSAL` | Aday · 3 barlık geri çekilme dönüşü | `C04` (%23 Jaccard / %41 kapsama), `C06` (%21 Jaccard / %41 kapsama) | `EX-G` WR %46 · PF 1.42 · 2x `+0.22R` (Gec `+0.14R`) · Ort 17 gün · DD %20 | `EX-D` WR %38 · PF 1.81 · 2x `+0.33R` (Gec `+0.17R`) · Ort 24 gün · DD %29 | `EX-D` WR %30 · PF 1.88 · 2x `+0.45R` (Gec `+0.27R`) · Ort 22 bar · DD %53 | `EX-B` WR %36 · PF 1.60 · 2x `+0.26R` (Gec `+0.07R`) · Ort 14 gün · DD %19 |

## 4. Osilatör Destekli Geri Çekilme (Oscillator Pullback)

| Strateji | Açıklama | En Benzer 2 Strateji (Aynı Bar Çakışması) | BIST (2×) | ABD (2×) | Kripto (2×) | Emtia (2×) |
| --- | --- | --- | --- | --- | --- | --- |
| `C02_RSI5_CONNORS_PB` | Aday · RSI(5) < 25 aşırı satım dönüşü | `C03` (%31 Jaccard / %72 kapsama), `C21` (%7 Jaccard / %35 kapsama) | `EX-F` WR %45 · PF 1.50 · 2x `+0.23R` (Gec `+0.17R`) · Ort 24 gün · DD %20 | `EX-D` WR %35 · PF 1.57 · 2x `+0.31R` (Gec `+0.16R`) · Ort 18 gün · DD %20 | `EX-D` WR %29 · PF 1.49 · 2x `+0.27R` (Gec `+0.13R`) · Ort 19 bar · DD %35 | `EX-F` WR %36 · PF 1.34 · 2x `+0.18R` (Gec `+0.06R`) · Ort 17 gün · DD %17 |
| `C03_RSI2_EXTREME_PB` | Aday · RSI(2) aşırı dip dönüşü | `C02` (%31 Jaccard / %72 kapsama), `C07` (%11 Jaccard / %40 kapsama) | `EX-F` WR %46 · PF 1.74 · 2x `+0.27R` (Gec `+0.19R`) · Ort 23 gün · DD %26 | `EX-D` WR %39 · PF 1.79 · 2x `+0.28R` (Gec `+0.13R`) · Ort 20 gün · DD %18 | `EX-D` WR %30 · PF 1.81 · 2x `+0.49R` (Gec `+0.32R`) · Ort 22 bar · DD %44 | `EX-D` WR %24 · PF 1.34 · 2x `+0.32R` (Gec `+0.13R`) · Ort 16 gün · DD %20 |
| `C08_MACD_ZERO_PB` | Aday · MACD pozitifken histogram sıfır geçişi | `C22` (%11 Jaccard / %34 kapsama), `C15` (%10 Jaccard / %29 kapsama) | `EX-D` WR %37 · PF 2.08 · 2x `+0.60R` (Gec `+0.44R`) · Ort 27 gün · DD %24 | `EX-D` WR %37 · PF 1.66 · 2x `+0.27R` (Gec `+0.14R`) · Ort 26 gün · DD %23 | `EX-D` WR %32 · PF 1.88 · 2x `+0.51R` (Gec `+0.35R`) · Ort 26 bar · DD %48 | `EX-D` WR %36 · PF 2.18 · 2x `+0.64R` (Gec `+0.47R`) · Ort 27 gün · DD %11 |
| `C20_MFI_TREND_PB` | Aday · Para akışı (MFI) geri çekilme dönüşü | `C04` (%13 Jaccard / %68 kapsama), `C07` (%7 Jaccard / %36 kapsama) | `EX-D` WR %31 · PF 2.00 · 2x `+0.69R` (Gec `+0.51R`) · Ort 26 gün · DD %23 | `EX-B` WR %45 · PF 1.68 · 2x `+0.35R` (Gec `+0.22R`) · Ort 20 gün · DD %10 | `EX-D` WR %34 · PF 2.03 · 2x `+0.39R` (Gec `+0.24R`) · Ort 25 bar · DD %33 | `EX-G` WR %45 · PF 1.48 · 2x `+0.22R` (Gec `+0.15R`) · Ort 18 gün · DD %14 |
| `C21_STOCH_TREND_PB` | Aday · Stochastic aşırı satım dönüşü | `C07` (%11 Jaccard / %26 kapsama), `C03` (%11 Jaccard / %29 kapsama) | `EX-F` WR %35 · PF 1.70 · 2x `+0.37R` (Gec `+0.19R`) · Ort 17 gün · DD %37 | `EX-B` WR %36 · PF 1.46 · 2x `+0.28R` (Gec `+0.10R`) · Ort 16 gün · DD %18 | `EX-D` WR %26 · PF 1.70 · 2x `+0.28R` (Gec `+0.08R`) · Ort 18 bar · DD %55 | `EX-F` WR %33 · PF 1.48 · 2x `+0.30R` (Gec `+0.06R`) · Ort 13 gün · DD %15 |

## 5. Momentum, Trend Dönüşü & Hacim Akışı (Momentum / Flow)

| Strateji | Açıklama | En Benzer 2 Strateji (Aynı Bar Çakışması) | BIST (2×) | ABD (2×) | Kripto (2×) | Emtia (2×) |
| --- | --- | --- | --- | --- | --- | --- |
| `S05A` | Çekirdek · Weinstein haftalık/günlük faz geçişi | `C04` (%6 Jaccard / %27 kapsama), `C21` (%6 Jaccard / %18 kapsama) | `EX-F` WR %41 · PF 1.49 · 2x `+0.18R` (Gec `+0.10R`) · Ort 20 gün · DD %32 | `EX-D` WR %38 · PF 1.61 · 2x `+0.21R` (Gec `+0.06R`) · Ort 20 gün · DD %21 | `EX-D` WR %32 · PF 3.06 · 2x `+0.77R` (Gec `+0.57R`) · Ort 21 bar · DD %29 | `EX-F` WR %38 · PF 1.77 · 2x `+0.37R` (Gec `+0.26R`) · Ort 19 gün · DD %8 |
| `C17_SUPERTREND_FLIP` | Aday · Supertrend yukarı dönüşü | `C18` (%4 Jaccard / %9 kapsama), `C15` (%4 Jaccard / %21 kapsama) | `EX-D` WR %45 · PF 2.47 · 2x `+0.55R` (Gec `+0.44R`) · Ort 33 gün · DD %25 | `EX-G` WR %45 · PF 1.43 · 2x `+0.35R` (Gec `+0.24R`) · Ort 46 gün · DD %19 | `EX-D` WR %37 · PF 1.83 · 2x `+0.36R` (Gec `+0.27R`) · Ort 30 bar · DD %36 | `EX-F` WR %52 · PF 1.46 · 2x `+0.27R` (Gec `+0.18R`) · Ort 27 gün · DD %15 |
| `C18_ADX_DI_CROSS` | Aday · ADX güçlü iken +DI/-DI kesişimi | `C04` (%7 Jaccard / %32 kapsama), `C24` (%6 Jaccard / %24 kapsama) | `EX-D` WR %38 · PF 2.41 · 2x `+0.59R` (Gec `+0.44R`) · Ort 28 gün · DD %16 | `EX-D` WR %38 · PF 1.45 · 2x `+0.23R` (Gec `+0.12R`) · Ort 27 gün · DD %19 | `EX-D` WR %31 · PF 1.28 · 2x `+0.12R` (Gec `+0.01R`) · Ort 26 bar · DD %60 | `EX-G` WR %45 · PF 1.46 · 2x `+0.24R` (Gec `+0.15R`) · Ort 24 gün · DD %13 |
| `C19_OBV_BREAKOUT` | Aday · OBV hacim zirve kırılımı | `C23` (%36 Jaccard / %60 kapsama), `C16` (%26 Jaccard / %44 kapsama) | `EX-D` WR %42 · PF 2.01 · 2x `+0.72R` (Gec `+0.58R`) · Ort 31 gün · DD %25 | `EX-D` WR %42 · PF 1.73 · 2x `+0.27R` (Gec `+0.16R`) · Ort 29 gün · DD %11 | `EX-D` WR %35 · PF 1.83 · 2x `+0.48R` (Gec `+0.36R`) · Ort 28 bar · DD %45 | `EX-B` WR %39 · PF 1.40 · 2x `+0.20R` (Gec `+0.12R`) · Ort 15 gün · DD %11 |
| `C22_CCI_100_BREAK` | Aday · CCI > 100 momentum kırılımı | `C15` (%26 Jaccard / %43 kapsama), `S03A` (%17 Jaccard / %57 kapsama) | `EX-G` WR %46 · PF 1.51 · 2x `+0.24R` (Gec `+0.15R`) · Ort 23 gün · DD %36 | `EX-D` WR %39 · PF 1.65 · 2x `+0.28R` (Gec `+0.15R`) · Ort 27 gün · DD %19 | `EX-D` WR %34 · PF 1.92 · 2x `+0.55R` (Gec `+0.39R`) · Ort 26 bar · DD %62 | `EX-F` WR %44 · PF 1.21 · 2x `+0.12R` (Gec `-0.02R`) · Ort 20 gün · DD %14 |
| `C23_KAUFMAN_ER_BO` | Aday · Kaufman verimlilik (ER) kırılımı | `C19` (%36 Jaccard / %60 kapsama), `C16` (%34 Jaccard / %63 kapsama) | `EX-D` WR %33 · PF 1.93 · 2x `+0.86R` (Gec `+0.65R`) · Ort 25 gün · DD %30 | `EX-F` WR %38 · PF 1.74 · 2x `+0.20R` (Gec `+0.09R`) · Ort 17 gün · DD %12 | `EX-D` WR %30 · PF 1.63 · 2x `+0.55R` (Gec `+0.36R`) · Ort 21 bar · DD %58 | `EX-F` WR %33 · PF 1.42 · 2x `+0.15R` (Gec `-0.03R`) · Ort 11 gün · DD %13 |
| `C24_ROLLING_VWAP_RECLAIM` | Aday · 20-bar VWAP üstüne geri çıkış | `C04` (%21 Jaccard / %38 kapsama), `C01` (%21 Jaccard / %58 kapsama) | `EX-F` WR %44 · PF 1.98 · 2x `+0.40R` (Gec `+0.24R`) · Ort 20 gün · DD %33 | `EX-D` WR %39 · PF 1.65 · 2x `+0.31R` (Gec `+0.15R`) · Ort 25 gün · DD %25 | `EX-D` WR %32 · PF 2.04 · 2x `+0.56R` (Gec `+0.35R`) · Ort 23 bar · DD %56 | `EX-F` WR %38 · PF 1.27 · 2x `+0.29R` (Gec `+0.15R`) · Ort 17 gün · DD %11 |

## En Yüksek Sinyal Çakışması Olan 12 Çift (Aynı Anda Benzer Sinyal Verenler)

| Strateji 1 | Strateji 2 | Ortak Sinyal | Jaccard Benzerlik | Kapsama Oranı |
| --- | --- | ---: | ---: | ---: |
| `C06_INSIDE_BAR_BO` | `C13_NR4_INSIDE_BO` | 4979 | %46.2 | %63.5 |
| `C09_TURTLE_55_BO` | `C16_120BAR_HIGH_PROX_BO` | 4404 | %45.0 | %64.5 |
| `C19_OBV_BREAKOUT` | `C23_KAUFMAN_ER_BO` | 5110 | %36.1 | %60.4 |
| `C12_NR7_EXPANSION` | `C13_NR4_INSIDE_BO` | 5008 | %34.8 | %63.2 |
| `C16_120BAR_HIGH_PROX_BO` | `C23_KAUFMAN_ER_BO` | 4603 | %34.0 | %62.6 |
| `S01A` | `S01B` | 3013 | %32.7 | %76.4 |
| `C09_TURTLE_55_BO` | `C23_KAUFMAN_ER_BO` | 4143 | %30.7 | %60.7 |
| `C02_RSI5_CONNORS_PB` | `C03_RSI2_EXTREME_PB` | 1181 | %30.7 | %71.7 |
| `C15_PIVOT_SH_RECLAIM` | `C22_CCI_100_BREAK` | 4575 | %25.9 | %42.9 |
| `C16_120BAR_HIGH_PROX_BO` | `C19_OBV_BREAKOUT` | 3249 | %25.8 | %44.2 |
| `C04_EMA50_DEEP_PB` | `C07_3BAR_PB_REVERSAL` | 4356 | %23.4 | %40.7 |
| `S01A` | `C01_EMA_STACK_PULLBACK` | 6189 | %23.4 | %74.9 |
