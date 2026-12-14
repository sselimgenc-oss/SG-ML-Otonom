# FAZ H — Sanal İleri Test (Virtual Forward Shadow) Özeti

- **Güvenlik:** `LIVE EXECUTION DISABLED (live_execution_disabled=True)`
- **Holdout Kilidi:** `< 2026-05-01T00:00:00Z`
- **Simülasyon Penceresi:** `2026-04-01T00:00:00Z` .. `2026-04-30T20:00:00Z` (`4h` adım, `180` adım)
- **Stratejiler / Çıkış:** `S05A, S03A` / `EX-D`
- **Taranan Enstrüman / ENTRY_READY Sinyal:** `98` / `346`

## Kapanan vs Halen Açık Pozisyon Özeti

| Durum | Adet | Net / Unrealized R | Ortalama R | Win Rate | PF | Max DD R |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Kapalı (`closed`) | 177 | -193.19R | -1.091R | 0.0% | 0.00 | 193.19R |
| Halen Açık (`still_open`) | 169 | 194.33R | 1.150R | - | - | - |

## Strateji | Zaman Dilimi Kırılımı

| Çift | Kapalı | Net R | Avg R | Win Rate | PF | Halen Açık | Unrealized R |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `S03A|1d` | 29 | -32.02R | -1.104R | 0.0% | 0.00 | 70 | 35.08R |
| `S03A|4h` | 139 | -150.55R | -1.083R | 0.0% | 0.00 | 82 | 136.69R |
| `S05A|1d` | 9 | -10.62R | -1.180R | 0.0% | 0.00 | 17 | 22.56R |
