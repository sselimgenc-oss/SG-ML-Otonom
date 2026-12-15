# Takım Lideri Devir Formu (ChatGPT / Yeni Oturum İçin)

**Tarih:** 2026-12-15  
**Depo:** `sselimgenc-oss/SG-ML-Otonom`  
**Aktif Dal:** `development/swing-signal-system` (PR #3 üzerinden `main`'e merge için hazır)  
**Ana Amaç:** 98 enstrüman (BIST 30, ABD 30, Kripto 29, Emtia 9) üzerinde **1–3 haftalık manuel swing trade** sinyalleri üreten, otomatik gerçek emir göndermeyen (`LiveExecutionDisabledError` kilitli), **Pano A (`trader_panel`) + Telegram** destekli paper test ve sürekli ML öğrenme sistemi.

---

## 1. Şu Ana Kadar Tamamlananlar (Doğrulanmış Durum)

### A. FAZ E8 Temiz Backtest & Strateji Seçimi
- Tüm 32 strateji (`8 çekirdek S01A..S05A` + `24 aday C01..C24`) sıfır-lookahead, `2× masraf`, `geç giriş (+0.25 ATR)` ve `0× kaldıraç spot MTM` ile test edildi (`trader/docs/devir/FAZ_E8_CLEAN_BACKTEST_SUMMARY.md`, `FAZ_E8_ALL_32_STRATEGIES_TABLE.md`, `FAZ_E8_SWING_CATALOG_32.md`).
- **Proje Sahibinin Onayladığı 3 Katmanlı Strateji Dağılımı (`trader/config/paper_strategies.json`):**
  - **🟢 Ana Bildirim (5 strateji — Telegram + Pano A Açık/Özet):** `C10`, `C14`, `C16`, `C20`, `C08`
  - **🟡 Gölge Takip (12 strateji — Bildirim yok, Pano A Gölge sekmesi):** `S03A`, `S05A`, `C09`, `C06`, `C15`, `C19`, `C03`, `C17`, `C05`, `C18`, `C23`, `C24`
  - **⚫ Gizli Arşiv (15 strateji — Bildirim yok, ana ekranda görünmez, sadece `hidden_archive.sqlite`):** `S01A`, `S01B`, `S02A`, `S02B`, `S03B`, `S04A`, `C01`, `C02`, `C04`, `C07`, `C11`, `C12`, `C13`, `C21`, `C22`
- **Dondurulmuş Risk & Manuel Kurallar:**
  - Risk: Kripto **%0,5**, ABD / BIST / Emtia **%1,0**.
  - Minimum stop mesafesi: `>= 0.25 ATR` (altındaysa iptal).
  - Geç giriş reddi: Fiyat `> 0.25 ATR` kaçtıysa giriş iptal.
  - Aynı enstrümanda tek pozisyon + aynı barda gelen birden fazla ana strateji sinyali **tek bildirimde birleştirilir**.
  - BIST işlemlerinde **hem TRY hem USD** karşılığı ayrı kaydedilir.

### B. Paper Test Altyapısı, ML1 & Pano A Bağlantısı
- **Çekirdek 32 Strateji Modülü:** `trader/src/trader_engine/swing/candidates.py` (`C01–C24` çekirdeğe taşındı, modül envanteri güncellendi).
- **ML1 32-Strateji Genişlemesi:** `trader/scripts/faz_f_ml1_shadow.py` (`main5`, `main_shadow`, `all32` ve `--save-model` destekli).
  - 17 strateji (`main_shadow`) üzerinde 47.401 örnekle eğitildi (`roc_auc = 0.5308`, model: `var/learner/ml1_ogren/model_32.json` — yerel `var/` gitignore altında).
- **Paper Test Motoru:** `trader/scripts/faz_h_paper_runner.py`
  - 98 enstrümanı tarayıp `main` → `var/learner/status.json` + `ledger.sqlite` + `notifications_main.jsonl`; `shadow` → `olcum/ozet.json` + `ml1_ogren/durum.json` + `shadow_trades.sqlite`; `hidden_archive` → `hidden_archive.sqlite` olarak işler.
  - Son doğrulamada: `ledger.sqlite` **309/309**, `shadow_trades.sqlite` **953/953**, `hidden_archive.sqlite` **1298/1298** kayıt ML1 skoruyla doldu; Pano A (`PanelData.pano("learner")`) `Pano OK: True` döndü.
- **Testler:** `84/84 PASS` (`test_paper_strategies_32.py`, `test_ml1_32_strategies.py`, `test_faz_h_paper_runner.py`, `test_engine_module_inventory.py`, `test_engine_holdout_lock.py`, `test_panel_pano.py`, `test_panel_server.py`).
- **Pano Kararı:** Proje sahibinin tek ana panosu **Pano A (`trader/src/trader_panel/`)**'dır; Pano B (`dashboard.html`) kullanılmayacaktır.

---

## 2. Sıradaki Görevler (Yeni Takım Liderinin Yapacakları)
1. **7/24 Paper Test & Sunucu Kurulumu (PC + Telefon Senkron Pano A):**
   - `trader/deploy/trader-panel.service` ve `trader_panel` (`127.0.0.1:8787`, salt-okunur) üzerinden Pano A'yı kullanıcının sunucusunda/PC'sinde ayağa kaldırıp **Tailscale / SSH tüneli** ile PC + telefondan senkron erişim sağlamak.
2. **Arka Plan Zamanlayıcısı (Cron / Systemd Timer):**
   - **Kripto 29 (`4h` + `1d`):** Her 4 saatlik mum kapanışında (ör. TSİ `03:01, 07:01, 11:01, 15:01, 19:01, 23:01`) güncel barları çekip `faz_h_paper_runner.py` çalıştıracak; açık pozisyon MTM/kaçan fiyat takibi için 15–30 dakikada bir hafif durum güncellemesi.
   - **ABD 30 / BIST 30 / Emtia 9 (`1d`):** Günde 1 kez borsa kapanışından sonra (canlı veri kaynakları/API anahtarları bağlandıkça).
3. **Gerçek Telegram Entegrasyonu:**
   - `trader/scripts/faz_g_telegram_digest.py` (şu an dry-run) + `notifications_main.jsonl` kuyruğunu sunucu ortam değişkenindeki `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` ile bağlamak (yalnızca **5 Ana strateji** bildirim gönderecek; Gölge ve Gizli Arşiv sessiz kalacak).
4. **Veri Kaynağı Bağlantıları (Kullanıcı Anahtar Sağladığında):**
   - ABD 30 (`Alpaca Basic`), Emtia 9 (`OANDA Practice` + `Dukascopy`), BIST 30 (`BIST DataStore` EOD). Şu an canlı ücretsiz API'miz **Kripto 29** için hazır (`faz_d_ingest_crypto.py`).

---

## 3. Kesin Kırmızı Çizgiler (Asla İhlal Etme)
- **Canlı Emir Kilidi:** `LiveExecutionDisabledError` asla kaldırılmaz/gevşetilmez.
- **Holdout Kilidi:** `2026-05-01` ve sonrası verilere araştırma/backtest eğitiminde asla erişilmez.
- **Sır Güvenliği:** `.env`, token, API anahtarı asla Git'e commit edilmez/loglanmaz.
- **Yasal Veri:** TradingView Essential ve Vakıfbank Mobil'den scraping/otomasyon yapılmaz.
- **Depo Kuralları:** `main` dalına doğrudan push/merge yok (PR ile); dosya silme, `force-push`, testleri `skip`/`xfail` ile bastırma yasak.
- **Dürüstlük & Dil:** Kullanıcıyla her zaman **sade, teknik jargonsuz Türkçe** konuş; veri/sonuç uydurma; nihai strateji kararlarını kullanıcıya bırak.
