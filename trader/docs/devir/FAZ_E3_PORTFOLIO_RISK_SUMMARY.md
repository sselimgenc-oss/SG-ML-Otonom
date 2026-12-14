# FAZ E3 — Portföy & Küme Risk Simülasyonu Özeti

- **Üretim (UTC):** `2026-12-14T22:38:50Z`
- **Kısıtlar:** `max_open=8`, `max_per_market=3`, `risk/trade=0.75%` (`compound`), `initial_capital=10000.0`

## Portföy Performans & Risk Özeti

| Metrik | Değer |
| --- | ---: |
| Toplam Sinyal / Kabul / Kota Ret (`SKIPPED_CAPACITY`) | 177 / 47 / 130 (26.6%) |
| Maksimum Eşzamanlı Açık Pozisyon | 8 |
| Başlangıç / Bitiş Sermayesi | 10000.00 / 6588.12 |
| Toplam Getiri (%) | -34.12% |
| Maksimum Drawdown (%) | 34.12% (3411.88) |
| Net R Toplam / Ortalama | -52.62R / -1.120R |
| Win Rate / Profit Factor | 0.0% / 0.00 |
| Sharpe Benzeri R-Oranı (`mean/std * sqrt(N)`) | -44.069 (per-trade `-6.428`) |

## Piyasa Grubu Bazlı Kabul / Ret Dağılımı

| Piyasa | Toplam | Kabul | Kota Ret | Max-Open Ret | Max-Market Ret | Net R | PnL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `bist` | 24 | 6 | 18 | 18 | 0 | -6.35R | -437.38 |
| `commodity` | 34 | 11 | 23 | 20 | 3 | -11.88R | -789.07 |
| `crypto` | 69 | 20 | 49 | 38 | 11 | -21.97R | -1413.71 |
| `us` | 50 | 10 | 40 | 24 | 16 | -12.42R | -771.72 |
