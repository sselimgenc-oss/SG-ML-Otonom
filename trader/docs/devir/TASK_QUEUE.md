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

## Açık / Sıradaki Görevler (Proje Sahibi Onayı ve Girdisi Bekliyor)
- [ ] **SÖZLEŞME-TEYİT (`SWING_RESEARCH_R2_1.zip`)**: Yerel projeye `SWING_RESEARCH_R2_1.zip` (SHA256 `67b0a703...e85`) sağlandığında `verify_quality_gate.py` (88/88) ve özellikle `S03A`/`S03B` HTF kuralının orijinal R2.1 sözleşmesiyle teyidi.
- [ ] **ENSTRÜMAN-LİSTESİ-BEKLE (`TD-014`)**: FAZ D gerçek veri indirme öncesinde proje sahibinin kesin enstrüman listesini (BIST 30, ABD 25-30, Kripto 25-30, Emtia 6-7) `trader/config/universe.template.json` şemasıyla teslim al.
- [ ] **FAZ D Gerçek Veri İndirme (Onay + Liste Sonrası)**: Proje sahibi listesi ve gerçek veri indirme izni verildiğinde Binance Public Data (anahtarsız), Alpaca Basic (kullanıcı anahtarıyla, yalnız kişisel kullanım) ve BIST DataStore (kullanıcı taahhütname teyidi sonrası) verilerini `SQLiteBarMarketDataAdapter`'a yükle.
- [ ] **FAZ E, F, G, H**: Gerçek veri üzerinde backtest/optimizasyon (holdout `>= 2026-05-01` kilitli), ML eğitimi/sıralama, yalnız proje sahibine özel salt-okunur panel & kontrollü Telegram ve sanal ileri test.
