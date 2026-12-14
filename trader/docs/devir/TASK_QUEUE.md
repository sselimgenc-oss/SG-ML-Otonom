# Görev Kuyruğu (`TASK_QUEUE.md`)

## Tamamlananlar
- [x] **FAZ 1 FINAL + R1–R5**: 489/489 Neon testi Windows üzerinde korundu ve doğrulandı.
- [x] **FAZ A+B + R1 + R2**: Canlı yürütme kilidi (`LiveExecutionDisabledError`), çoklu piyasa/döviz izolasyonu, gap-stop muhasebesi, `conftest._REAL` izolasyonu.
- [x] **Paket 1 — Windows Uyumluluğu (`TD-015`)**: `trader_core/filelock.py` çapraz platform `flock` (Win32 `LockFileEx`), `shutil.disk_usage`, `GlobalMemoryStatusEx`, `GetProcessMemoryInfo`, çoklu süreç `StateStore` kilit testleri, POSIX yol ayırıcı/symlink düzeltmeleri.
- [x] **Paket 2 — FAZ C Gerçek Entegrasyon ve Bağımsız Denetim (`DENETİM-01..09`, `TD-016`, `TD-017`)**:
  - [x] **DENETİM-01 & 02**: 15 strateji-TF çiftinin ayrı ayrı pozitif `ENTRY_READY` + pozitif gelecek veri değişmezliği (`test_faz_c_audit_and_integration.py`).
  - [x] **DENETİM-03**: 97 enstrüman × 8 strateji çoklu-rejim kıyaslaması (8 stratejinin tamamı değerlendirildi ve sinyal üretti).
  - [x] **DENETİM-04**: `S05A` 1D/1W gerçek motor entegrasyonu + günlükten `4h`/`1h` upsampling engeli (`M05`, `M06`).
  - [x] **DENETİM-05**: 7 bağımsız çıkış politikası (`EX-A..EX-G`) gerçek `Engine.step_virtual_positions` + `SignalOnlyPipeline` + `SignalStore` + `LearningRecordLedger` yaşam döngüsüne bağlandı.
  - [x] **DENETİM-06**: Retest (`S02A`/`S02B`) ve Darvas (`S03B`) FSM durumları gerçek `StateStore` üzerinden kalıcı hale getirildi; kayan pencere + gerçek restart testleri + `build_signal_only_producer` zaman damgası sızıntı düzeltmesi + `F01–F26` gerçek sinyal zinciri bağlantısı tamamlandı.
  - [x] **DENETİM-07**: Emtia 539 USD / 799 USD farkı kanıtlandı ve test yorumu düzeltildi.
  - [x] **DENETİM-08 & 09**: 2.229/1.996 çakışma kanıtı (7.820 depo geneli benzersiz node ID) ve 151 hata (148 Sınıf C + 3 Sınıf A, Sınıf B = 0) dosya bazında doğrulandı.
  - [x] **Doküman Hizalama**: `STRATEGY_REGISTRY.md`, `KNOWN_ISSUES.md`, `PROJECT_STATE.md`, `TECHNICAL_DECISIONS.md`, `WINDOWS_SETUP.md`, `TEST_INSTRUCTIONS.md` doğrulanmış kodla hizalandı.

- [x] **DENETİM-10 & FAZ D/E Altyapı Hazırlığı (`TD-018`)**: Binance Public Data, Alpaca Basic, BIST DataStore resmi TOS/saklama koşulları doğrulandı; 2025–2026 resmi üretim takvim JSON'ları (`trader/config/calendars/`, `allow_fixture_calendars=False`), `TD-014` boş evren şablonu (`universe.template.json`) + `load_universe_config`, sağlayıcı ayrıştırıcıları + holdout-kilitli `SQLiteBarMarketDataAdapter` ve FAZ E maliyet sonrası net R değerlendirme çekirdeği çevrimdışı testlerle (`test_faz_d_e_readiness.py`) doğrulandı.

- [x] **SÖZLEŞME-TEYİT (`SWING_RESEARCH_R2_1.zip`)**: Arşiv (SHA256 `67b0a703116a9c3a95a7ba1efea9299cd6495026ca84821a6a6288c13b3b6e85`) doğrulandı (`SHA256SUMS.txt` 17/17 OK, `verify_quality_gate.py` **88/88 PASS**); `S03A`/`S03B` dahil tüm 8 strateji orijinal R2.1 sözleşmesiyle teyit edildi.
- [x] **ENSTRÜMAN-LİSTESİ & KÜRESEL MİMARİ (`TD-014` & `TD-020`)**: Proje sahibinin kesin 98 enstrümanlık listesi (30 BIST, 30 ABD incl. `SPCX`/`ANT`, 29 Kripto, 9 Emtia) `trader/config/universe.production.json` dosyasına işlendi; `COMMODITY_SPOT` profili + OKX/Kraken/KuCoin/Dukascopy (USX→USD `price_scale=0.01` dahil)/OANDA ayrıştırıcıları çevrimdışı testlerle doğrulandı.
- [x] **FAZ D1 — Kripto 29/29 Gerçek Veri İndirme (`< 2026-05-01` Holdout Kilitli)**: `trader/scripts/faz_d_ingest_crypto.py` ile 29/29 kripto enstrümanın (`Binance Spot/USD-M` + `OKX` + `KuCoin XMR-USDT`, `GRAM`→`TONUSDT` arşivi) `1h/4h/1d/1w` toplam **458.659 barı** yerel `trader/var/faz_d_bars.sqlite` deposuna yüklendi (`max_close_ts = 2026-04-30T23:00:00Z`; rapor `FAZ_D_INGEST_REPORT.json`).
- [x] **FAZ E1 — Kripto 29 Gerçek Veri Pilot Backtest (`< 2026-05-01` Holdout Kilitli)**: `trader/scripts/faz_e1_crypto_pilot.py` ile 29 kripto enstrüman (`2.404.760` bar değerlendirmesi, `34.228` `ENTRY_READY` sinyali) üzerinde 8 strateji × 7 çıkış (`EX-A..EX-G`) × 5/15/30/60 dk gecikme simülasyonu tamamlandı. Öne çıkan pozitif net-R kombinasyonları: `S05A|EX-D` (`+0.3136 R`, PF `1.74` @15dk; `+0.3047 R` @60dk), `S05A|EX-B` (`+0.1296 R`), `S05A|EX-F` (`+0.0909 R`), `S03A|EX-A` (`+0.0100 R` @15dk); raporlar `FAZ_E1_CRYPTO_PILOT_SUMMARY.md` ve `FAZ_E1_CRYPTO_PILOT_REPORT.json`.

## Açık / Sıradaki Görevler (`TD-021` Takım Lideri Otonomisi)
- [ ] **FAZ D2 — Kalan Piyasalar (`TD-020`, `< 2026-05-01`)**:
  - **ABD 30 (`Alpaca Basic`):** Ücretsiz kullanıcı API anahtarı sağlandığında (host erişimli).
  - **Emtia 9 (`OANDA Practice` / Yerel Dukascopy):** Bulut VM Dukascopy timeout nedeniyle ya kullanıcı OANDA Practice tokenı ya da yerel/Windows Dukascopy aktarımı.
  - **BIST 30 EOD (`BIST DataStore`):** Kullanıcı taahhütname teyidi sonrası.
- [ ] **FAZ E2, F, G, H**: 98 enstrümanlık tam evren backtesti, ML1 gölge eğitim/sıralama, yalnız proje sahibine özel salt-okunur panel & kontrollü Telegram ve sanal ileri test.
