# SG-ML-Otonom — Swing Sistem Operasyon Kılavuzu (FAZ D–H)

Bu kılavuz, 98 enstrümanlık üretim evreni (`BIST 30 / ABD 30 / Kripto 29 / Emtia 9`) üzerinde veri indirme, maliyet sonrası backtest, ML1 gölge sıralama, salt-okunur panel, Telegram dry-run ve operasyonel denetim adımlarını özetler.

## 1. Veri İndirme (FAZ D)

Tüm barlar `trader/var/faz_d_bars.sqlite` veritabanına idempotent olarak (`upsert_bars`) ve `< 2026-05-01T00:00:00Z` holdout kilidi altında yazılır.

```bash
# Kripto (29 enstrüman, 1h / 4h / 1d / 1w)
PYTHONPATH=trader/src python3 trader/scripts/faz_d_ingest_crypto.py

# BIST 30 + ABD 30 + Emtia 9 (Yahoo Finance + ölçekleme: ZW=F/KC=F x0.01)
PYTHONPATH=trader/src python3 trader/scripts/faz_d_ingest_yahoo.py
```

* İsteğe bağlı ikincil sağlayıcılar: `faz_d_ingest_alpaca.py` (`APCA_API_KEY_ID`, `APCA_API_SECRET_KEY`) ve `faz_d_ingest_oanda.py` (`OANDA_API_TOKEN`, gerekirse `--all-commodities`).
* Raporlar: `trader/docs/devir/FAZ_D2_YAHOO_REPORT.json` (ve varsa Alpaca/OANDA raporları).

## 2. Backtest & Portföy Risk Simülasyonu (FAZ E)

```bash
# Kripto pilot backtest (5 / 15 / 30 / 60 dk gecikme, 8 strateji x 7 çıkış)
PYTHONPATH=trader/src python3 trader/scripts/faz_e1_crypto_pilot.py

# Tam evren (98 enstrüman) backtest
PYTHONPATH=trader/src python3 trader/scripts/faz_e2_full_universe.py

# Portföy & küme risk simülasyonu (max 8 açık, piyasa başına max 3, %0.75 risk)
PYTHONPATH=trader/src python3 trader/scripts/faz_e3_portfolio_risk_sim.py \
  --max-open-positions 8 \
  --max-per-market 3 \
  --risk-per-trade-pct 0.75 \
  --initial-capital 10000.0
```

* Çıktılar: `FAZ_E1_CRYPTO_PILOT_REPORT.json`, `FAZ_E2_FULL_UNIVERSE_REPORT.json`, `FAZ_E3_PORTFOLIO_RISK_REPORT.json` & `FAZ_E3_PORTFOLIO_RISK_SUMMARY.md`.

## 3. ML1 Gölge Eğitim & Sıralama (FAZ F)

Tamamen saf NumPy ile, `4` genişleyen (expanding) pencere ve `5 gün` purge boşluğuyla (`zero lookahead`) çalışır.

```bash
# L2 Logistic Regression gölge sıralama (F01-F26, fold içi medyan impute + eksik maskesi)
PYTHONPATH=trader/src python3 trader/scripts/faz_f_ml1_shadow.py --strategies S05A,S03A

# Ensemble karşılaştırma (Logistic + Ridge + Boosted Stumps + piyasa one-hot)
PYTHONPATH=trader/src python3 trader/scripts/faz_f2_ml1_ensemble.py --strategies S05A,S03A
```

* Çıktılar: `FAZ_F_ML1_SHADOW_REPORT.json` / `.md` ve `FAZ_F2_ML1_ENSEMBLE_REPORT.json` / `.md`.

## 4. Panel, Telegram Dry-Run & Sanal İleri Test (FAZ G–H)

```bash
# Son 30 gün (2026-04-01 .. 2026-04-30) 4h adımlı sanal ileri test (EX-D)
PYTHONPATH=trader/src python3 trader/scripts/faz_h_virtual_forward.py

# Çevrimdışı, CDN'siz, tek dosyalık salt-okunur HTML panel üretimi
python3 trader/scripts/faz_g_build_dashboard.py

# Yerel salt-okunur HTTP sunucu (yalnızca 127.0.0.1, GET/HEAD izinli, POST/DELETE -> 405)
python3 trader/scripts/faz_g_serve_readonly.py --host 127.0.0.1 --port 8787

# Telegram dry-run sinyal & günlük özet önizleme (ağ çağrısı yok, sent_over_network=False)
PYTHONPATH=trader/src python3 trader/scripts/faz_g_telegram_digest.py
```

* Çıktılar: `trader/var/dashboard.html`, `trader/var/telegram_dry_run_digest.json` / `.txt`, `FAZ_H_VIRTUAL_FORWARD_REPORT.json` / `.md`.

## 5. Sağlık Denetimi, Orkestratör & Kırmızı Çizgiler

```bash
# Tek komutla uçtan uca denetim (holdout ihlalinde exit code 2 ile fail-closed)
PYTHONPATH=trader/src python3 trader/scripts/faz_ops_health_check.py

# Hızlı doğrulama hattı (audit + dashboard + telegram dry-run + pytest)
python3 trader/scripts/faz_run_all_pipeline.py --mode quick

# Tam hat (ingest atlamak için --skip-ingest eklenebilir)
python3 trader/scripts/faz_run_all_pipeline.py --mode full --skip-ingest
```

### Kırmızı Çizgiler (Değiştirilemez Güvenlik Kuralları)

1. **Canlı Emir Kilidi (`LiveExecutionDisabledError`):** Canlı veya testnet emir gönderimi çekirdekten kalıcı olarak kapalıdır (`live_execution_disabled=True`). Yerel HTTP sunucu tüm yazma isteklerini `405 Method Not Allowed` ile reddeder.
2. **Holdout Kilidi (`< 2026-05-01T00:00:00Z`):** `SWING_HOLDOUT_START` ve sonrası hiçbir bar indirilemez, veritabanına yazılamaz, backtest/ML/sanal ileri testte kullanılamaz. İhlal tespitinde `faz_ops_health_check.py` exit code `2` ile fail-closed durur.
3. **Ağ İzolasyonu (Dry-Run):** Telegram özetleyici gerçek API çağrısı yapmaz (`sent_over_network=False`); dashboard harici CDN/URL içermez.
