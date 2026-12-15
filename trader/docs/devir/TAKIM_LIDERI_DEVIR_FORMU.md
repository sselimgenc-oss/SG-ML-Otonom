# Antigravity takım liderliği devri

**15 Aralık 2026 · SG-ML-Otonom · başlangıç dalı `main`**

Proje sahibi liderliği Antigravity'ye devrediyor. İlk görev **12A, Telegram menü tasarımı ve veri incelemesi**. Henüz bot kurulmadı. Kullanıcı telefonda çalışabiliyor. Kısa Türkçe yanıt ver, tek seferde uygulanabilir adımlar sun. Strateji kararları kullanıcıya ait.

98 enstrümanda (BIST 30, ABD 30, Kripto 29, Emtia 9) 1–3 haftalık manuel swing sinyalleri, ML1 puanlama ve sanal işlem takibi hedefleniyor. Canlı veri kullanılsa bile tüm gerçek işlemleri kullanıcı manuel yapar.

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
- Telegram günlük takip için ana arayüz olacak. Web geliştirmesi askıda. Pano A kaynakları ve hesapları korunacak. Pano B açılmayacak.

---

## 2. Sunucu ve son doğrulama

Aşağıdaki bilgiler kullanıcının kurulum çıktılarından alındı. Yeniden kurmadan önce güncel durumu doğrula.

- Debian 12, Python 3.11, 2 GB RAM, 2 GB swap, 20 GB disk, UTC. VM'de `/opt/trader` proje dizini, `.venv` sanal ortam, motor hesabı `trader`. Kurulan Git sürümü `ce97e6cfc364`. VM ve Antigravity çalışma ortamı ayrı.
- Özel üretim yedeğinden dokuz dosya geri yüklendi. Dört SQLite bütünlük kontrolü geçti. Orijinal dosyaların üzerine yeniden yedek açma. Üretim ile araştırma yedeklerini ayrı ve özel tut.
- Geçmiş aktarımda 786.733 bar, modelde 47.401 eğitim örneği vardı. 309 puanlı kararın 201'i atlandı. 108 girişin 30'u açık, 78'i kapalıydı. 953 gölge ve 1.298 gizli kayıt vardı. Bunlar geçmiş kontrol değerleri. Yeni taramalar için sabit test koşulu yapma.
- VM'deki dört seçili test dosyasında Node.js kurulduktan sonra 73/73 geçti. Yukarıdaki eski test raporu farklı bir kapsama ait. İki ardışık yenilemede 108/108 ML1 puanı HTML içinde doğrulandı.
- 11A kapsamında `/usr/local/sbin/sg-sync-panel-data.py` motor hesabıyla `/opt/trader/var/learner/` içinden sadece `status.json`, `ledger.sqlite`, `olcum/ozet.json`, `ml1_ogren/durum.json` kopyalıyor. Hedef `/var/lib/trader-panel/learner/`. SQLite Backup API ve geçici kopyada `journal_mode=DELETE` salt okunur açılış sorununu çözdü. Orijinal WAL ayarını koru. `trader-panel` yalnızca kopyaları okuyabiliyor. Ayarlar `/etc/trader-panel/panel.json` içinde. Dört kopya tüm bot ekranlarını karşılamayabilir.
- 11B–11D kapsamında özel depoya tek seferlik `pano/latest.html` yüklendi. Yayın ve görüntüleme hesapları bu dosyayla sınırlı. 8787 kapalıydı. Cloud Run üzerinde IAM, IAP ve özel OAuth ile yalnızca deneme sayfası PC'de açıldı. Telefon ve ikinci hesapla ret testi doğrulanmadı. 11E gerçek pano yayını uygulanmadı. Web kaynaklarını silme, erişimi genişletme veya yeniden dağıtma. Kullanılmayan kaynakların maliyetini ve deneme kredisi süresini ayrıca gözden geçir.
- Zamanlayıcı, otomatik veri yenileme ve Telegram gönderimi henüz etkinleştirilmedi. Eski durum uyarısını saklama. [Telegram görev planını](TELEGRAM_12A.md) izle.

## 3. Kesin Kırmızı Çizgiler (Asla İhlal Etme)
- **Canlı Emir Kilidi:** `LiveExecutionDisabledError` asla kaldırılmaz/gevşetilmez.
- **Holdout Kilidi:** `2026-05-01` ve sonrası verilere araştırma/backtest eğitiminde asla erişilmez.
- **Sır Güvenliği:** `.env`, token, API anahtarı asla Git'e commit edilmez/loglanmaz.
- **Yasal Veri:** TradingView Essential ve Vakıfbank Mobil'den scraping/otomasyon yapılmaz.
- **Depo Kuralları:** `main` dalına doğrudan push/merge yok (PR ile); dosya silme, `force-push`, testleri `skip`/`xfail` ile bastırma yasak.
- **Dürüstlük & Dil:** Kullanıcıyla her zaman **sade, teknik jargonsuz Türkçe** konuş; veri/sonuç uydurma; nihai strateji kararlarını kullanıcıya bırak.
