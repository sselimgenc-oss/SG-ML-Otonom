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
  - **FAZ E1 — Kripto 29 Gerçek Veri Pilot Backtest (`< 2026-05-01`)**: [faz_e1_crypto_pilot.py](file:///home/antigravity/sselimgenc-oss/SG-ML-Otonom/trader/scripts/faz_e1_crypto_pilot.py) ile `34.228` `ENTRY_READY` sinyali değerlendirildi (`S05A|EX-D` `+0.3136 R`, PF `1.74`).
  - **FAZ D2 & E2/E3 — Tam Evren (96/96 Aktif Enstrüman, 786.733 Bar)**: Ücretsiz Yahoo Finance v8 ile BIST-30 + ABD-28 + Emtia-9 indirildi (`faz_d_ingest_yahoo.py`), `faz_e2_full_universe.py` (`BIST S03A|EX-B +0.3334 R`, `Emtia S05A|EX-F +0.5225 R`) ve `faz_e3_portfolio_risk_sim.py` tamamlandı.
  - **FAZ F1/F2 — ML1 Gölge Sıralama**: `faz_f_ml1_shadow.py` (`13.331` örnek, `Top %30 +28.03 R` vs `Baseline -370.98 R`, `AUC 0.5208`) ve `faz_f2_ml1_ensemble.py` tamamlandı.
  - **FAZ G/H & Ops — Panel, Telegram Dry-Run, Sanal İleri Test & Orkestratör**: `faz_g_build_dashboard.py`, `faz_g_serve_readonly.py`, `faz_g_telegram_digest.py`, `faz_h_virtual_forward.py` (`346` sinyal: `177` kapalı `-193.19 R`, `169` açık `+194.33 R` unrealized), `faz_ops_health_check.py` (`4/4 PASS`), `faz_run_all_pipeline.py --mode quick` (`4/4 PASS`) ve [SWING_SYSTEM_OPERATIONS_GUIDE.md](file:///home/antigravity/sselimgenc-oss/SG-ML-Otonom/trader/docs/devir/SWING_SYSTEM_OPERATIONS_GUIDE.md) tamamlandı.

## 2. Sıradaki Adım
1. **Bağımsız Denetim & Operasyon**: `faz_run_all_pipeline.py --mode quick` ile tek komutluk doğrulama her zaman çalışır; canlı Telegram bildirimi istenirse yalnızca `sent_over_network=False` dry-run katmanına tek yönlü bot tokenı bağlanır (gerçek emir kilidi `LiveExecutionDisabledError` asla açılmaz).

## 3. Kırmızı Çizgiler (Değiştirilmeyecek Kurallar)
- Canlı/testnet emir kilidini (`LiveExecutionDisabledError`) ASLA gevşetme.
- Holdout dönemine (`>= 2026-05-01`) ASLA erişme.
- Enstrüman seçme (`TD-014`); TradingView Essential / Vakıfbank Mobil kazıma yapma.
- Harici veri eksikliğinde `F10/F13/F14/F23/F24` için sahte sayı üretme (`None` + `missing_reason` koru).
