# FAZ F2 — ML1 Ensemble Gölge Karşılaştırma Özeti

- **Üretim (UTC):** `2026-12-14T22:36:43Z`
- **Holdout Kilidi:** `< 2026-05-01T00:00:00Z`
- **Stratejiler / Örnek:** `S05A, S03A` / `13331` (Purge: `5` gün)

## Birleşik Out-of-Sample (Pooled OOS) Model Karşılaştırması

| Model | ROC-AUC | Baseline Avg R | Top %30 Avg R (WR / PF) | Top %50 Avg R (WR / PF) |
| --- | ---: | ---: | --- | --- |
| `logistic` | 0.5112 | -0.0464R | -0.0069R (36.4% / 0.98) | -0.0471R (34.8% / 0.89) |
| `ridge` | 0.5098 | -0.0464R | -0.0064R (36.4% / 0.98) | -0.0389R (35.2% / 0.91) |
| `boosted_stumps` | 0.4940 | -0.0464R | -0.0833R (33.2% / 0.82) | -0.0851R (33.0% / 0.82) |
| `ensemble` | 0.5077 | -0.0464R | -0.0177R (35.5% / 0.96) | -0.0578R (34.1% / 0.87) |
