> **Güncel Not (2026-12-17):** Aktif sözleşme `config/paper_strategies.json` üzerinde **32 bağımsız Ana strateji** (`one_position_per_instrument=false`, `notify=false`, 5 aile Türkçe isimleri) ve `config/universe.production.json` üzerinde **104 enstrüman**dır. Eski Binance Futures / live servis dosyaları temizlenmiştir.

# SG-ML-Otonom — Proje Durumu (`PROJECT_STATE.md`)

- **Güncelleme Tarihi**: 2026-12-14 (Paket 1 Windows Uyumluluğu + Paket 2 FAZ C Gerçek Entegrasyon ve Kalite Kapanışı)
- **Referans HEAD**: `0f28f37ccb6aa798c2e4aa365564df172d01d584` (Yerel geliştirme dalı: `development/swing-signal-system`; `main` korundu; commit/push yapılmadı)
- **Tek Ana Proje İlkesi**: `SG-ML-Otonom` tek depo ve tek ana motor olarak devam eder. Canlı/testnet emir gönderimi çekirdekten kalıcı olarak kilitlidir (`LiveExecutionDisabledError`).
- **Aktif Faz**: **Paket 1 + Paket 2 + `DENETİM-10` + FAZ D/E Çevrimdışı Altyapı Hazırlığı — TAMAMLANDI**
- **Sonraki Faz (Proje Sahibi Girdisi ve İzin Bekliyor)**: Resmi enstrüman listesi (`TD-014`) + gerçek veri indirme izni + isteğe bağlı `SWING_RESEARCH_R2_1.zip` ve yerel commit onayı.

## 1. Tamamlanan Kilometre Taşları
1. **FAZ 1 FINAL + R1–R5**: 489/489 Neon testi Windows + Python 3.12.10 üzerinde birebir doğrulandı (`489 passed, 0 failed`).
2. **FAZ A+B + R1 + R2 Finansal Denetim**: Canlı/testnet kilidi (`LiveExecutionDisabledError`), çoklu para birimi izolasyonu (`TRY/USD/USDT`), gap-stop komisyon muhasebesi, 100× emtia çarpanı ve `conftest._REAL` izolasyonu doğrulandı (`test_faz_ab_*`: **41/41 PASS**, `test_faz_c_and_ab_r2.py`: **9/9 PASS**, `PaperBroker`: **83/83 PASS**, `Ledger`: **364/364 PASS, 1 skipped**).
3. **Paket 1 — Windows Çapraz Platform Uyumluluğu (`trader_core/filelock.py`)**:
   - `fcntl` bağımlılıkları (5 çekirdek modül + 1 betik + testler) Linux `fcntl.flock` + Windows Win32 `LockFileEx`/`UnlockFileEx` (0 bayt güvenli, paylaşmalı+dışlayıcı+bloklamasız) ile çapraz platform hale getirildi.
   - İki bağımsız OS sürecinin aynı `StateStore` dosyasını eşzamanlı açamadığı ve süreç ani çöküşünde (`os._exit`) kilidin serbest kaldığı gerçek alt süreçlerle doğrulandı (`test_windows_cross_platform_locks.py`: **3/3 PASS**).
   - `os.statvfs` (`shutil.disk_usage`), `/proc/meminfo` (`GlobalMemoryStatusEx`), `resource` (`GetProcessMemoryInfo`), POSIX yol ayırıcı (`.as_posix()`) ve symlink testi giderildi.
4. **Paket 2 — FAZ C Gerçek Motor Entegrasyonu ve Kalite Kapanışı**:
   - `build_signal_only_producer` kapanmış bar zaman damgası sızıntısı giderildi ve nedensel `F01–F26` özellik katmanı gerçek sinyal üretim zincirine bağlandı (harici veri eksikleri `None` + `missing_reason`, sahte değer yok).
   - Retest (`S02A`/`S02B`) ve Darvas (`S03B`) FSM durumları gerçek `Engine.run_signal_only_cycle` -> `StateStore` (`swing_fsm_state`) üzerinden kalıcı hale getirildi; kayan pencere ve gerçek `build_engine` restart testleriyle doğrulandı.
   - 7 bağımsız çıkış politikası (`EX-A`..`EX-G`) gerçek `SignalOnlyPipeline` + `Engine.step_virtual_positions` + `StateStore` (`virtual_exit_states`) + `SignalStore` + `LearningRecordLedger` (kabul edilen + karşı-olgu reddedilen sinyaller dahil) zincirine bağlandı.
   - Günlük (`1d`) veya üst zaman dilimi barlarından `4h`/`1h` bar üretimi (`upsampling`) `market_calendar.py`, `strategy_runner.py` ve `precomputed.py` içinde engellendi; `M05` (`1w,1d,4h,1h`) ve `M06` (`1w,1d`) profilleri eklendi.
   - 15 strateji-TF çiftinin tamamı gerçek OHLCV ile ayrı ayrı pozitif `ENTRY_READY` + pozitif gelecek veri değişmezliği açısından doğrulandı (`test_faz_c_audit_and_integration.py`: **20/20 PASS**).

## 2. Doğrulanmış Windows Test ve Performans Özeti (Python 3.12.10, İzole Kök `.venv`)
- **Depo Toplam Toplanabilir Test Envanteri:** `7.820` benzersiz node ID, `310` test dosyası (0 toplama hatası).
- **Çalıştırılan Çevrimdışı Paketler:**
  - Paket 1+2 + FAZ A+B+C + Mimari + ML1 Gate + FAZ D/E Hazırlık (`12` dosya): **117 PASSED, 0 FAILED** (`locks`: 3, `faz_ab`: 41, `faz_c_r2`: 9, `faz_c_audit`: 20, `faz_d_e_readiness`: 5, Mimari 5 dosya: 29, `ml1_paper_gate`: 10).
  - Korunan Neon Regresyonları: **489 PASSED, 0 FAILED**.
  - PaperBroker (`test_engine_03_*`): **83 PASSED, 0 FAILED**.
  - Ledger (5 dosya): **364 PASSED, 1 SKIPPED, 0 FAILED**.
  - ML1 (tam `tests/ml1/`) + Panel (`tests/test_panel*.py`, `tests/test_pano*.py`): **417 PASSED, 7 SKIPPED, 2 Linux-only `os.getuid` FAILED** (`test_panel_readonly.py` POSIX `chmod 0o555`/`setpriv` testleri).
  - Bilinen Kasıtlı / Mevcut Hatalar (Sınıf B Regresyon = **0**): **148 Sınıf C** (`LiveExecutionDisabledError`: `test_risk_ladder_impl` 42, `test_risk_ladder_spec` 35, `test_smoke_live` 35, `test_smoke_testnet` 36) + **3 Sınıf A** (`tests/test_kume_risk_ve_hiz.py` temiz HEAD mevcut hataları).
- **Yenilenen 97 Enstrüman × 8 Strateji Çoklu-Rejim Gerçek Motor Kıyaslaması:**
  - Duvar süresi: **7.2713 s** (10 FSM ön-ısınma + 96 geçerli enstrüman nihai döngü + dedup döngüsü) | CPU: **7.0781 s** | Tepe RSS: **108.16 MiB**.
  - Ham sinyal: **185**, İlk dağıtım: **185**, Tekrar dedup: **0**, `IndicatorCache`: **2.856 hit / 1.488 miss** (%65.7 isabet).
  - Strateji başına nihai döngü dağılımı (değerlendirilen / `ENTRY_READY`): `S01A` (312/24), `S01B` (312/12), `S02A` (312/24), `S02B` (312/24), `S03A` (336/41), `S03B` (336/12), `S04A` (312/36), `S05A` (24/12).

## 3. Enstrüman Seçimi Kuralı (TD-014 — 2026-12-14)
- Tüm enstrümanlar proje sahibi tarafından belirlenecektir; kendiliğinden sembol seçilmez, önerilen ETF listesi kesinleşmiş sayılmaz ve sentetik test enstrümanları üretim listesine eklenmez.
