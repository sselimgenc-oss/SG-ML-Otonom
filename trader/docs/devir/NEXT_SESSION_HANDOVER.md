# Sonraki Oturum Devir Notu (`NEXT_SESSION_HANDOVER.md`)

## 1. Güncel Durum (2026-12-14)
- **Depo & Dal**: `SG-ML-Otonom`, dal `development/swing-signal-system` (`main` korundu; `520c742` pushlandı, `TD-021` + Kripto-29 kapanışı otomatik commit/push ile senkronlanır).
- **Bağımsız Yedek**: `C:\Projects\SG-ML-Otonom-Backups\backup_20261214_193441\` (referans kaynak arşivi + 2 aktarım dosyası + SHA256 manifesti).
- **Tamamlanan Paketler**:
  - **Paket 1 (Windows & Çapraz Platform Uyumluluğu — `TD-015`)**: `trader_core/filelock.py` (`flock` / `LockFileEx`, `disk_free_bytes`, `system_meminfo_bytes`, `peak_rss_mib`), çoklu süreç `StateStore` kilidi (3/3 PASS).
  - **Paket 2 (FAZ C Gerçek Entegrasyon ve Denetim)**: `build_signal_only_producer` zaman damgası + `F01–F26`, `StateStore` Retest/Darvas FSM + sanal çıkış kalıcılığı, 7 çıkış politikası (`EX-A..EX-G`) gerçek sanal yaşam döngüsü + `LearningRecordLedger`/`SignalStore`, günlükten 4H/1H upsampling engeli, 15 strateji-TF pozitif+nedensellik testi (`test_faz_c_audit_and_integration.py`: 20/20 PASS).
  - **DENETİM-10 + FAZ D/E Hazırlık (`TD-018`)**: Resmi TOS/saklama doğrulamaları, 2025–2026 resmi üretim takvim JSON'ları (`trader/config/calendars/`), holdout-kilitli `SQLiteBarMarketDataAdapter` ve FAZ E maliyet sonrası net R değerlendirme çekirdeği.
  - **`SWING_RESEARCH_R2_1.zip` Sözleşme Teyidi (`SÖZLEŞME-TEYİT`)**: SHA256 `67b0a703...e85` doğrulandı (`SHA256SUMS` 17/17 OK, `verify_quality_gate.py` 88/88 PASS), `S03A`/`S03B` HTF kuralı dahil 8 stratejinin birebir uyumu teyit edildi.
  - **`TD-020` & `TD-021` (98 Enstrümanlık Küresel Mimari + Sürekli GitHub Senkronu)**: [universe.production.json](file:///home/antigravity/sselimgenc-oss/SG-ML-Otonom/trader/config/universe.production.json) (30 BIST, 30 ABD incl. `SPCX`/`ANT`, 29 Kripto, 9 Küresel Spot Emtia), `COMMODITY_SPOT` short desteği, OKX/Kraken/KuCoin/Dukascopy/OANDA ayrıştırıcıları, `TD-019` Gemini-öncelikli havuz ve `TD-021` otomatik GitHub senkronizasyonu tamamlandı.
  - **FAZ D1 — Kripto 29/29 Canlı Tarihsel Veri İndirme (`< 2026-05-01`)**: `trader/scripts/faz_d_ingest_crypto.py` ile **29/29 kripto coin, 458.659 bar** (`1h/4h/1d/1w`, `max_close_ts=2026-04-30T23:00:00Z`) yerel gitignored `trader/var/faz_d_bars.sqlite` deposuna yüklendi ([FAZ_D_INGEST_REPORT.json](file:///home/antigravity/sselimgenc-oss/SG-ML-Otonom/trader/docs/devir/FAZ_D_INGEST_REPORT.json)).
  - **FAZ E1 — Kripto 29 Gerçek Veri Pilot Backtest (`< 2026-05-01`)**: [faz_e1_crypto_pilot.py](file:///home/antigravity/sselimgenc-oss/SG-ML-Otonom/trader/scripts/faz_e1_crypto_pilot.py) ile `34.228` `ENTRY_READY` sinyali üzerinde 8 strateji × 7 çıkış × 5/15/30/60 dk gecikme değerlendirildi ([FAZ_E1_CRYPTO_PILOT_SUMMARY.md](file:///home/antigravity/sselimgenc-oss/SG-ML-Otonom/trader/docs/devir/FAZ_E1_CRYPTO_PILOT_SUMMARY.md), [FAZ_E1_CRYPTO_PILOT_REPORT.json](file:///home/antigravity/sselimgenc-oss/SG-ML-Otonom/trader/docs/devir/FAZ_E1_CRYPTO_PILOT_REPORT.json)). En güçlü kombinasyon `S05A|EX-D` (`+0.3136 R`, PF `1.74`); 1H stratejileri maliyet sonrası negatif.
- **Doğrulanmış Linux Test Kapısı (`TD-020`/`TD-021`)**: Çekirdek + Mimari + ML1 **119/119 PASS** (`test_faz_d_e_readiness.py` 7/7 dahil), Neon **489/489 PASS**, PaperBroker/Ledger **456+1**, Sınıf B regresyon = **0**.

## 2. Sıradaki Adım ve Sağlayıcı Durumu
1. **Kullanıcı Anahtarları / Taahhütname (FAZ D2 — Hazır Olduğunda):**
   - **ABD 30 (`Alpaca Basic`)**: `data.alpaca.markets` erişimli (0.2s); ücretsiz kişisel API anahtarı bekliyor.
   - **Emtia 9 (`OANDA Practice` / Yerel Dukascopy)**: `api-fxpractice.oanda.com` erişimli (0.1s); bulut VM'den `datafeed.dukascopy.com` zaman aşımı nedeniyle ücretsiz OANDA Practice tokenı veya yerel Dukascopy aktarımı gerekir.
   - **BIST 30 (`BIST DataStore`)**: Ücretsiz EOD erişim taahhütname teyidi.
2. **FAZ E1 Sonrası Strateji/ML1 Değerlendirmesi**: Kripto-29 pilot bulgularına göre `S05A` / `S03A` dışındaki `1H` maliyet erozyonunun incelenmesi ve FAZ D2 verileri gelince FAZ E2 tam evren karşılaştırması.

## 3. Kırmızı Çizgiler (Değiştirilmeyecek Kurallar)
- Canlı/testnet emir kilidini (`LiveExecutionDisabledError`) ASLA gevşetme.
- Holdout dönemine (`>= 2026-05-01`) ASLA erişme.
- Enstrüman seçme (`TD-014`); TradingView Essential / Vakıfbank Mobil kazıma yapma.
- Harici veri eksikliğinde `F10/F13/F14/F23/F24` için sahte sayı üretme (`None` + `missing_reason` koru).
