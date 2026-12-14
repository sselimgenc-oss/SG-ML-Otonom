# Bilinen Sorunlar, Denetim Kanıtları ve Açık Kısıtlar (`KNOWN_ISSUES.md`)

- **Güncelleme Tarihi**: 2026-12-14 (Paket 1 + Paket 2 Denetim Kapanışı)

## 1. Açık Kalan Maddeler (Araştırma Sözleşmesi ve FAZ D Dış Kısıtları)
1. **`SWING_RESEARCH_R2_1.zip` Yerel Depoda Eksik (Sözleşme Teyidi Açık):** Beklenen SHA256 `67b0a703116a9c3a95a7ba1efea9299cd6495026ca84821a6a6288c13b3b6e85` arşivi henüz yerel projede bulunmamaktadır. Bu nedenle özellikle **`S03A` ve `S03B` stratejilerinde HTF barlarının şu an yalnızca ısınma kontrolünde kullanılıp `_eval_s03a`/`_eval_s03b` karar koşuluna girmemesi** kasıtlı olarak değiştirilmemiş, orijinal R2.1 sözleşmesi gelene kadar açık madde olarak işaretlenmiştir (varsayımla kural uydurulmadı).
2. **Harici Veri Gerektiren ML Özellikleri (Kodla Hizalandı):** Gerçek `swing/features.py` uygulamasında yerel OHLCV+HTF olmadan `None` + `external_data_required_*` dönen 5 özellik **`F10` (universe RS), `F13` (sektör RS), `F14` (benchmark korelasyon), `F23` (endeks+sektör hizası — henüz parametre almaz) ve `F24` (bilanço/olay takvimi)**'dir. `F15` (likidite), `F16` (tazelik), `F25` (gece gap riski) ve `F26` (onaylı HTF pivot S/R mesafesi; uygun pivot yoksa `no_confirmed_htf_*` döner) yerel veriden hesaplanmaktadır.
3. **Linux-Only POSIX Dizin İzni Testleri (2 Node ID):** `tests/test_panel_readonly.py` içindeki `test_wal_readonly_dir_writer_running_opens` ve `test_wal_readonly_dir_writer_stopped_fails_closed` testleri Linux `os.getuid()` + `setpriv` + `chmod 0o555` davranışı gerektirir; Windows'ta çalışmaz (testler silinmedi/atlatılmadı). Benzer şekilde `trader/scripts/live_preflight.py` (`pwd`/`grp`) ve `test_dd9_spec.py` / `test_readiness_drills.py` (`os.geteuid`) Linux sunucu operasyon testleridir.
4. **BIST 30 Ücretsiz 1H API ve Doğrudan CME Vadeli Emtia 1H Eksikliği (FAZ D Dış Kısıt):** 0 TL bütçede yasal/TOS-uyumlu 1H BIST30 API'si ve rollover metaverili 1H CME vadeli veri akışı yoktur. TradingView Essential ve Vakıfbank Mobil UI-only olup kazıma/çerez otomasyonu yasaktır.
5. **Fikstür Takvim Uyarısı:** FAZ C testleri `allow_fixture_calendars=True` kullanır; FAZ D'de resmi borsa tatil JSON'ları yüklendikten sonra üretimde `allow_fixture_calendars=False` zorunludur.
6. **Enstrüman Listesi Kesinleşmedi (TD-014):** BIST, ABD, Kripto ve Emtia/ETF sembolleri proje sahibi tarafından verilecektir.

## 2. Kapatılan Bağımsız Denetim Maddeleri ve Kanıtlar (`DENETİM-01..09`)
- **DENETİM-01..06 (Kapatıldı):** `tests/engine/test_faz_c_audit_and_integration.py` (20/20 PASS) ile 15 strateji-TF pozitif `ENTRY_READY` + pozitif gelecek veri değişmezliği, `S05A` 1D/1W gerçek motor akışı, günlükten 4H/1H upsampling engeli, `build_signal_only_producer` zaman damgası sızıntı düzeltmesi, 7 çıkış politikası (`EX-A..EX-G`) gerçek sanal yaşam döngüsü + `StateStore` restart, `F01–F26` gerçek sinyal zinciri, Retest/Darvas FSM `StateStore` restart kalıcılığı ve 8 stratejinin tamamını tetikleyen 97 enstrüman çoklu-rejim kıyaslaması doğrulandı.
- **DENETİM-07 — Emtia 539 USD vs 799 USD Farkı (Kapatıldı):** `COMMODITY_FUTURE` `max_leverage=5` tavanı nedeniyle `2300→2310` (+539 USD net; `notional=230.000`, `margin=46.000 > 23.551,90`) kasaya sığmadığından `1000→1010` (`notional=100.000`, `margin=20.000 < 23.551,90`, brüt `+1000`, %0.1 çift yön komisyon `100+101=201`, net `+799 USD`) kullanılmıştır. `test_faz_c_and_ab_r2.py:199` hatalı `lev=10, margin 10000` yorum satırı `lev=5, margin 20000` olarak düzeltildi.
- **DENETİM-08 — 2.229 Kategori Toplamı vs 1.996 Benzersiz Node ID Farkı (Kanıtlandı):** Çoklu anahtar kelime içeren test dosyalarının birden fazla kategori glob'una girmesinden kaynaklanmaktadır (`pytest --collect-only` doğrulaması: örn. `test_neon_ledger_boundaries.py` [111] ve `test_neon_ledger_contract.py` [42] hem `neon` hem `ledger`; `test_ml1_paper_gate.py` [10] hem `ml1` hem `paper`; `test_panel_ml1.py` [17] hem `ml1` hem `panel`; ayrıca `test_neon_ml_*` kesişimleri). Depo genelinde benzersiz toplam **7.820 node ID (310 dosya)**'dır.
- **DENETİM-09 — 151 Başarısız Testin Nihai Sınıflandırması (Windows'ta Yeniden Doğrulandı):**
  - **Sınıf C (148 node ID — kasıtlı `LiveExecutionDisabledError` kilidi):**
    - `tests/engine/test_risk_ladder_impl.py`: **42**
    - `tests/engine/test_risk_ladder_spec.py`: **35** *(Risk ladder toplam: 77)*
    - `tests/engine/test_smoke_live.py`: **35**
    - `tests/engine/test_smoke_testnet.py`: **36** *(Smoke live/testnet toplam: 71)*
  - **Sınıf A (3 node ID — temiz HEAD `0f28f37` mevcut hataları):**
    - `tests/test_kume_risk_ve_hiz.py` *(Not: `tests/engine/` değil `tests/` altındadır)*: `test_ayar_yuklenir_ve_risk_config_kume_tasir`, `test_ayar_dogrulama[<lambda>2]`, `test_paper_live_kume_esit` (`engine.paper.json` 2-çift profilinde `hisse` kümesi olmaması).
  - **Sınıf B (Regresyon): 0** | **Sınıf F (`conftest._REAL`): 0**.
- **DENETİM-10 (FAZ D Öncesi Açık):** Binance Public Data, Alpaca Basic ve BIST DataStore güncel TOS/retention belgelerinin resmi doğrulaması FAZ D başlangıcında yapılacaktır.
