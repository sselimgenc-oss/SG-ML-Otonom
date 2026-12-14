# Sonraki Oturum Devir Notu (`NEXT_SESSION_HANDOVER.md`)

## 1. Güncel Durum (2026-12-14)
- **Depo & Dal**: `SG-ML-Otonom`, yerel dal `development/swing-signal-system` (`main` korundu, HEAD `0f28f37ccb6aa798c2e4aa365564df172d01d584`, commit/push yapılmadı).
- **Bağımsız Yedek**: `C:\Projects\SG-ML-Otonom-Backups\backup_20261214_193441\` (referans kaynak arşivi + 2 aktarım dosyası + SHA256 manifesti).
- **İzole Python Ortamı**: Proje kökünde `C:\Projects\SG-ML-Otonom\.venv` (Python 3.12.10, Windows bağımlılıkları kurulu, Git takibi dışında).
- **Tamamlanan Paketler**:
  - **Paket 1 (Windows Uyumluluğu)**: Çapraz platform `trader_core/filelock.py` (`flock` / `LockFileEx`, `disk_free_bytes`, `system_meminfo_bytes`, `peak_rss_mib`), çoklu süreç `StateStore` kilidi (3/3 PASS), tüm çekirdek paketler Windows'ta çalışır durumda.
  - **Paket 2 (FAZ C Gerçek Entegrasyon ve Denetim)**: `build_signal_only_producer` zaman damgası + `F01–F26`, `StateStore` Retest/Darvas FSM + sanal çıkış kalıcılığı, 7 çıkış politikası (`EX-A..EX-G`) gerçek sanal yaşam döngüsü + `LearningRecordLedger`/`SignalStore`, günlükten 4H/1H upsampling engeli, 15 strateji-TF pozitif+nedensellik testi ve 8 stratejinin tamamını tetikleyen 97 enstrüman testi (`test_faz_c_audit_and_integration.py`: 20/20 PASS).
  - **DENETİM-10 + FAZ D/E Hazırlık (`TD-018`)**: Binance Public Data, Alpaca Basic ve BIST DataStore resmi TOS/saklama koşulları doğrulandı; 2025–2026 resmi üretim takvim JSON'ları (`trader/config/calendars/`), `TD-014` boş evren şablonu (`universe.template.json`), sağlayıcı ayrıştırıcıları + holdout-kilitli `SQLiteBarMarketDataAdapter` ve FAZ E maliyet sonrası net R değerlendirme çekirdeği (`test_faz_d_e_readiness.py`: 5/5 PASS) kuruldu.
- **Doğrulanmış Test Kapısı**: Paket 1+2+FAZ A-E Hazırlık+Mimari+ML1 Gate **117/117 PASS**, Neon **489/489 PASS**, PaperBroker **83/83 PASS**, Ledger **364/364 PASS (1 skipped)**, ML1+Panel **417 PASS (7 skipped, 2 Linux-only `os.getuid` fail)**, Sınıf B regresyon = **0**.

## 2. Bir Sonraki Aşama İçin Beklenen Girdiler (Proje Sahibinden)
1. **Commit Onayı:** `development/swing-signal-system` dalındaki tüm doğrulanmış değişikliklerin yerel commit onayı.
2. **Resmi Enstrüman Listesi (`TD-014`) + Gerçek Veri İndirme İzni:** BIST 30, ABD 25-30, Kripto 25-30 ve Emtia 6-7 kesin sembol listesi (`universe.template.json` şemasına uygun).
3. **BIST DataStore & Alpaca Hesap Kararı:** Alpaca Basic ücretsiz API anahtarı (kişisel kullanım) ve BIST DataStore ücretsiz EOD taahhütname teyidi.
4. **`SWING_RESEARCH_R2_1.zip` Temini:** `S03A`/`S03B` HTF kuralı dahil R2.1 matematiksel sözleşmesinin bağımsız doğrulanması için arşiv.

## 3. Kırmızı Çizgiler (Değiştirilmeyecek Kurallar)
- Canlı/testnet emir kilidini (`LiveExecutionDisabledError`) ASLA gevşetme.
- Holdout dönemine (`>= 2026-05-01`) ASLA erişme.
- Enstrüman seçme (`TD-014`); TradingView Essential / Vakıfbank Mobil kazıma yapma.
- Harici veri eksikliğinde `F10/F13/F14/F23/F24` için sahte sayı üretme (`None` + `missing_reason` koru).
