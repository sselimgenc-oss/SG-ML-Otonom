# Sonraki Oturum Devir Notu (`NEXT_SESSION_HANDOVER.md`)

## 1. Güncel Durum (2026-12-14)
- **Depo & Dal**: `SG-ML-Otonom`, dal `development/swing-signal-system` (`main` korundu; taban `3bee9d6`, `TD-020` güncellemeleri commit onayı bekliyor).
- **Bağımsız Yedek**: `C:\Projects\SG-ML-Otonom-Backups\backup_20261214_193441\` (referans kaynak arşivi + 2 aktarım dosyası + SHA256 manifesti).
- **Tamamlanan Paketler**:
  - **Paket 1 (Windows & Çapraz Platform Uyumluluğu — `TD-015`)**: `trader_core/filelock.py` (`flock` / `LockFileEx`, `disk_free_bytes`, `system_meminfo_bytes`, `peak_rss_mib`), çoklu süreç `StateStore` kilidi (3/3 PASS).
  - **Paket 2 (FAZ C Gerçek Entegrasyon ve Denetim)**: `build_signal_only_producer` zaman damgası + `F01–F26`, `StateStore` Retest/Darvas FSM + sanal çıkış kalıcılığı, 7 çıkış politikası (`EX-A..EX-G`) gerçek sanal yaşam döngüsü + `LearningRecordLedger`/`SignalStore`, günlükten 4H/1H upsampling engeli, 15 strateji-TF pozitif+nedensellik testi (`test_faz_c_audit_and_integration.py`: 20/20 PASS).
  - **DENETİM-10 + FAZ D/E Hazırlık (`TD-018`)**: Resmi TOS/saklama doğrulamaları, 2025–2026 resmi üretim takvim JSON'ları (`trader/config/calendars/`), holdout-kilitli `SQLiteBarMarketDataAdapter` ve FAZ E maliyet sonrası net R değerlendirme çekirdeği.
  - **`SWING_RESEARCH_R2_1.zip` Sözleşme Teyidi (`SÖZLEŞME-TEYİT`)**: SHA256 `67b0a703...e85` doğrulandı (`SHA256SUMS` 17/17 OK, `verify_quality_gate.py` 88/88 PASS), `S03A`/`S03B` HTF kuralı dahil 8 stratejinin birebir uyumu teyit edildi.
  - **`TD-020` 98 Enstrümanlık Küresel Çoklu Sağlayıcı Mimarisi**: [universe.production.json](file:///home/antigravity/sselimgenc-oss/SG-ML-Otonom/trader/config/universe.production.json) (30 BIST, 30 ABD incl. `SPCX`/`ANT`, 29 Kripto, 9 Küresel Spot Emtia), `COMMODITY_SPOT` short desteği, OKX/Kraken/Dukascopy (USX→USD `0.01` ölçekleme dahil)/OANDA ayrıştırıcıları ve `TD-019` Gemini-öncelikli havuz rotasyonu tamamlandı.
- **Doğrulanmış Linux Test Kapısı (`3bee9d6` + `TD-020`)**: Çekirdek **119/119 PASS** (`test_faz_d_e_readiness.py` 7/7 dahil), Neon **489/489 PASS**, PaperBroker/Ledger **456+1**, Sınıf B regresyon = **0**.

## 2. Bir Sonraki Aşama İçin Beklenen Girdiler (Proje Sahibinden)
1. **Commit Onayı & FAZ D İndirme İzni:** `development/swing-signal-system` dalındaki `TD-020` + devir güncellemeleri için commit/push onayı ve anahtarsız **Kripto 29 + Dukascopy Emtia 8/9** tarihsel veri (`< 2026-05-01`) indirme izni.
2. **Sağlayıcı Anahtarları / Taahhütname (Aşamalı):**
   - **ABD 30 (`Alpaca Basic`)**: Ücretsiz kişisel kullanım API anahtarı (güvenli kimlik kartıyla alınır).
   - **Emtia `WHEAT` (`OANDA Practice`)**: Ücretsiz Practice hesap tokenı (güvenli kimlik kartıyla alınır).
   - **BIST 30 (`BIST DataStore`)**: Ücretsiz EOD erişim taahhütname teyidi.

## 3. Kırmızı Çizgiler (Değiştirilmeyecek Kurallar)
- Canlı/testnet emir kilidini (`LiveExecutionDisabledError`) ASLA gevşetme.
- Holdout dönemine (`>= 2026-05-01`) ASLA erişme.
- Enstrüman seçme (`TD-014`); TradingView Essential / Vakıfbank Mobil kazıma yapma.
- Harici veri eksikliğinde `F10/F13/F14/F23/F24` için sahte sayı üretme (`None` + `missing_reason` koru).
