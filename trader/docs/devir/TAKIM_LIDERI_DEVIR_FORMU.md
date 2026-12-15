# SG-ML-Otonom · Güncel Takım Lideri Devir Formu

**15 Aralık 2026 · Güncel dal: `main` · Tamamlanan PR'lar: #5 → #14 (ve bu devir PR #15)**

Bu belge, projeyi devralacak sonraki yapay zekâ ajanı (Antigravity veya Gemini Masaüstü) için **güncel ve doğrulanmış tek başlangıç özetidir**.

---

## 1. Canlı Sistem Durumu (Google Cloud VM — `sg-ml-otonom` · %100 Aktif)

- **Ana Arayüz:** Telegram Kontrol Merkezi (`sg-telegram-control.service` — `active (running)`, ~28 MB RAM, `trader-panel` hesabıyla **%100 salt-okunur**, long polling, webhook/web yok).
- **Yetki & Güvenlik:** Yalnızca proje sahibinin sayısal `TELEGRAM_USER_ID` + `TELEGRAM_CHAT_ID` özel sohbeti kabul edilir (`/etc/trader-telegram/env`, `chmod 640`, Git'e asla eklenmez). Botun kendi yazılabilir alanı `/var/lib/trader-telegram/` motor veritabanlarından tamamen ayrıdır (`trader` hesabı erişemez).
- **Salt-Okunur Kopyalama (`trader/scripts/sync_panel_readonly.py`):** Motor dizininden (`/opt/trader/var/learner/`) `/var/lib/trader-panel/learner/` içine **10 dosya** (SQLite Online Backup API + kopyada `journal_mode=DELETE`, orijinal WAL korunur) kopyalanır:
  - `status.json`, `ledger.sqlite`, `olcum/ozet.json`, `ml1_ogren/durum.json`, `ml1_ogren/model_32.json`, `notifications_main.jsonl`, `shadow_trades.sqlite`, `hidden_archive.sqlite`, `crypto29_scan_state.json`, `multi_market_status.json`.
- **98 Enstrüman Otomatik Tarama (Sıfır Piyasa API Anahtarı):**
  - **Kripto 29 (`sg-crypto29-bridge.timer`):** Her 4 saatte bir (`00:03, 04:03, 08:03, 12:03, 16:03, 20:03 UTC`) Binance Spot/UM + OKX + KuCoin public uçlarından yalnızca kesin kapanmış `4h` + `1d` mumları `/opt/trader/var/paper_live_bars.sqlite` deposuna çeker, tazelik (`>= %80`) ve yeni bar kontrolünden sonra 5 Ana Stratejiyi tarar ve salt-okunur kopyayı yeniler. Canlı doğrulama: **28/29 (%96,55) taze, 0 hata**.
  - **ABD 30 + BIST 30 + Emtia 9 + USD/TRY + ML1 Kalibrasyon (`sg-multimarket-daily.timer`):** Her gün `21:30 UTC` (`00:30 TSİ`) sıfır API anahtarlı Yahoo Finance public chart ucundan 69 enstrüman + `USDTRY=X` kurunu çeker, haftalık (`1w`) HTF barlarını üretir, 5 Ana Stratejiyi tarar, `ml1_paper_calibration.py` ile `durum.json` kalibrasyonunu günceller ve 10 dosyayı senkronize eder. Canlı doğrulama: **ABD 30/30, BIST 30/30, Emtia 9/9, 0 hata**.
- **Web Pano Temizliği (Tamamlandı):** Proje sahibinin kararıyla artık web pano kullanılmıyor. Repodan kullanılmayan web arayüzü dosyaları (`trader_panel/static/`, `server.py`, `snapshot.py`, `__main__.py` ve web testleri — **PR #12**) silindi; Google Cloud'da Cloud Run servisi (`sg-ml-pano`), `sg-ml-otonom-pano-2026`, `run-sources-...` kovaları ve Artifact Registry kalıntısı temizlendi. Yalnızca VM sunucusu ve `sg-ml-otonom-backup-2026` yedek kovası korundu.

---

## 2. Onaylanan Stratejiler, Risk Kuralları ve ML1 Durumu

- **3 Katmanlı 32 Strateji (`trader/config/paper_strategies.json`):**
  - **🟢 Ana Bildirim (5):** `C10`, `C14`, `C16`, `C20`, `C08` *(yalnızca bu 5 strateji otomatik Telegram bildirimi üretebilir; aynı bar + enstrüman tek bildirimde birleştirilir)*.
  - **🟡 Gölge Takip (12):** `S03A`, `S05A`, `C09`, `C06`, `C15`, `C19`, `C03`, `C17`, `C05`, `C18`, `C23`, `C24` *(bildirim yok, otomatik terfi yok)*.
  - **⚫ Gizli Arşiv (15):** `S01A`, `S01B`, `S02A`, `S02B`, `S03B`, `S04A`, `C01`, `C02`, `C04`, `C07`, `C11`, `C12`, `C13`, `C21`, `C22` *(yalnızca kullanıcı açıkça seçerse görünür)*.
- **Dondurulmuş Risk Kuralları:** Kripto `%0,5`, ABD/BIST/Emtia `%1,0`; min stop `>= 0.25 ATR`; geç giriş `> 0.25 ATR` reddi; aynı enstrümanda tek pozisyon; BIST TRY + USD ayrı takip.
- **ML1 Durumu:** `model_32.json` (47.401 örneklem, `roc_auc = 0.5308`) gölge skorlama modunda aktif. `ml1_paper_calibration.py` gerçek kapanmış paper işlemler üzerinden `ECE`, skor kovaları ve Üst %30 vs Taban sıralama farkını ölçer (`otomatik_degisiklik: False`). Yeterli yeni paper kanıtı birikip proje sahibi onayladığında ML1 süzme moduna geçilebilir.

---

## 3. Tamamlanan PR Özeti (15 Aralık 2026)

| PR | Kapsam |
| --- | --- |
| **PR #5** | Telegram Kontrol Merkezi (12B–12E): `trader/src/trader_telegram/`, 12 butonlu menü, güvenlik kapısı, veri okuyucu, bildirim motoru, PNG R grafiği, `TELEGRAM_12E_KURULUM.md` |
| **PR #6** | Kripto 29 Otomatik 4H + 1D Kapanmış Mum Tarayıcısı (`scripts/crypto29_auto_scanner.py`) |
| **PR #7** | Kripto 29 → Ana 5 Sinyal Köprüsü (`scripts/crypto29_paper_bridge.py`), 8 dosyalık salt-okunur sync (`scripts/sync_panel_readonly.py`), `CRYPTO29_4H_OTOMASYON.md` |
| **PR #8** | Paper Performans & ML1 Kalibrasyon Ölçücüsü (`scripts/ml1_paper_calibration.py`) |
| **PR #9 & #10** | ABD 30 + BIST 30 + Emtia 9 Anahtarsız Günlük Güncelleyici (`scripts/multi_market_paper_updater.py`, sıfır piyasa API anahtarı) |
| **PR #11** | Canlı sunucu `scan_candidate_signals` imza düzeltmesi + 260 bar çekimi |
| **PR #12** | Kullanılmayan web pano dosyalarının (HTML/CSS/JS/server/snapshot) repodan temizlenmesi |
| **PR #13 & #14** | 98 enstrümanın tamamında 5 Ana Strateji Telegram sinyali, 10 dosyalık sync, BIST `USDTRY=X` kuru ve Telegram 4 piyasa canlı görünümü |

---

## 4. Sonraki Oturum İçin Önerilen Görevler

1. **Canlı Paper İşlem Takibi & Kapanış Bildirimleri:** Yeni gelen 4H/1D canlı sinyallerin `ledger.sqlite` içinde otomatik sanal pozisyon açma/kapanış (stop/hedef/çıkış) döngüsünü ve Telegram kapanış bildirimlerini gözlemle/geliştir.
2. **OKX 2 Coin (LEO-USDT, CRO-USDT) 205+ Bar Geçmişi:** OKX tek sayfada 100 bar döndürdüğü için `crypto29_auto_scanner.py` içinde 2-3 sayfalık geriye dönük çekim eklenerek 29/29 kripto tam bar derinliğine çıkarılabilir.
3. **ML1 Yeniden Eğitim & Süzme Kararı:** Canlı paper işlemler biriktikçe `ml1_paper_calibration.py` çıktısı proje sahibiyle incelenip onay verilirse ML1 süzme eşiği etkinleştirilebilir.

---

## 5. Değişmez Kırmızı Çizgiler

- **Canlı Emir Kilidi:** `LiveExecutionDisabledError` asla gevşetilmez; tüm gerçek işlemler kullanıcı tarafından manuel yapılır.
- **Holdout Kilidi:** Araştırma/backtest eğitiminde `2026-05-01` ve sonrası verilere asla erişilmez; canlı paper tarama yalnızca ayrı `paper_live_bars.sqlite` deposunu kullanır (`faz_d_bars.sqlite` korunur).
- **Sır Güvenliği:** Token, kimlik, `.env` ve yedek dosyaları asla Git'e veya loglara girmez.
- **Yasal Veri:** TradingView Essential ve Vakıfbank Mobil'den kazıma/otomasyon yapılmaz.
- **İletişim:** Kullanıcıyla her zaman **sade, teknik jargonsuz Türkçe** konuş; veri uydurma; strateji kararlarını kullanıcıya bırak.
