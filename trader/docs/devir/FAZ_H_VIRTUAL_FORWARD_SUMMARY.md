# FAZ H — Sanal İleri Test (Virtual Forward Shadow) Özeti

- **Güvenlik:** `LIVE EXECUTION DISABLED (live_execution_disabled=True)`
- **Holdout Kilidi:** `< 2026-05-01T00:00:00Z`
- **Simülasyon Penceresi:** `2026-04-01T00:00:00Z` .. `2026-04-30T20:00:00Z` (`4h` adım, `180` adım)
- **Stratejiler / Çıkış:** `S05A, S03A` / `EX-D`
- **Taranan Enstrüman / ENTRY_READY Sinyal:** `98` / `421`

## Kapanan vs Halen Açık Pozisyon Özeti

| Durum | Adet | Net / Unrealized R | Ortalama R | Win Rate | PF | Max DD R |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Kapalı (`closed`) | 297 | -132.03R | -0.445R | 21.2% | 0.40 | 132.03R |
| Halen Açık (`still_open`) | 124 | 114.22R | 0.921R | - | - | - |

## Strateji | Zaman Dilimi Kırılımı

| Çift | Kapalı | Net R | Avg R | Win Rate | PF | Halen Açık | Unrealized R |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `S03A|1d` | 35 | -33.49R | -0.957R | 5.7% | 0.00 | 64 | 37.36R |
| `S03A|4h` | 246 | -89.25R | -0.363R | 24.0% | 0.49 | 47 | 57.77R |
| `S05A|1d` | 16 | -9.30R | -0.581R | 12.5% | 0.11 | 13 | 19.09R |
