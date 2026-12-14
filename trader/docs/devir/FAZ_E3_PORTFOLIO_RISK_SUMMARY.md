# FAZ E3 — Portföy & Küme Risk Simülasyonu Özeti

- **Üretim (UTC):** `2026-12-14T22:42:03Z`
- **Kısıtlar:** `max_open=8`, `max_per_market=3`, `risk/trade=0.75%` (`compound`), `initial_capital=10000.0`

## Portföy Performans & Risk Özeti

| Metrik | Değer |
| --- | ---: |
| Toplam Sinyal / Kabul / Kota Ret (`SKIPPED_CAPACITY`) | 297 / 49 / 248 (16.5%) |
| Maksimum Eşzamanlı Açık Pozisyon | 8 |
| Başlangıç / Bitiş Sermayesi | 10000.00 / 7856.11 |
| Toplam Getiri (%) | -21.44% |
| Maksimum Drawdown (%) | 21.57% (2157.39) |
| Net R Toplam / Ortalama | -31.52R / -0.643R |
| Win Rate / Profit Factor | 14.3% / 0.13 |
| Sharpe Benzeri R-Oranı (`mean/std * sqrt(N)`) | -6.588 (per-trade `-0.941`) |

## Piyasa Grubu Bazlı Kabul / Ret Dağılımı

| Piyasa | Toplam | Kabul | Kota Ret | Max-Open Ret | Max-Market Ret | Net R | PnL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `bist` | 55 | 4 | 51 | 48 | 3 | -1.60R | -112.41 |
| `commodity` | 51 | 11 | 40 | 37 | 3 | -8.87R | -618.48 |
| `crypto` | 128 | 22 | 106 | 99 | 7 | -13.78R | -917.07 |
| `us` | 63 | 12 | 51 | 51 | 0 | -7.27R | -495.93 |
