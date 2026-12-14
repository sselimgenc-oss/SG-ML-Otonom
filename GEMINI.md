# SG-ML-Otonom — Antigravity Ajan Bağlamı ve Kuralları (`GEMINI.md`)

Bu dosya, `SG-ML-Otonom` projesini **Windows + Google Antigravity** ortamında devralacak yeni yapay zekâ ajanı için tek yetkili başlangıç kılavuzudur. İşe başlamadan önce `trader/docs/devir/` altındaki 7 devamlılık dokümanını (`PROJECT_STATE.md`, `TECHNICAL_DECISIONS.md`, `TASK_QUEUE.md`, `STRATEGY_REGISTRY.md`, `DATA_SOURCE_PLAN.md`, `KNOWN_ISSUES.md`, `NEXT_SESSION_HANDOVER.md`) oku.

## 1. Proje Kimliği ve Tek Proje Kuralı
- **Proje Adı**: `SG-ML-Otonom` (Referans Git HEAD: `0f28f37ccb6aa798c2e4aa365564df172d01d584`).
- **Tek Ana Proje İlkesi**: İkinci proje (`SG-ML Radar`), ayrı depo veya paralel ana motor **oluşturulmaz**. Tüm dönüşüm mevcut `trader/` çekirdeği üzerinde yürütülür.
- **Amaç**: Çoklu piyasa (BIST 30, ABD 30 hisse, Kripto 30, Emtia 7 ETF vekili) **manuel yürütme destekli 1H/4H swing trade sinyal tespit, ML değerlendirme, sanal takip ve sürekli öğrenme sistemi**.
- **Nihai Kullanıcı Akışı**: Sistem otomatik gerçek emir göndermez; sinyalleri tespit eder, değerlendirir, (ileride) Telegram ve salt-okunur dashboard üzerinden sunar; nihai kullanıcı işlemleri manuel yapar.

## 2. Proje Geçmişi ve Mevcut Durum
1. **FAZ 1 FINAL + R1–R5 (Kabul Edildi)**: Mevcut motor, `PaperBroker`, `Ledger`, `StateStore` ve 489 Neon testi korunmuştur. `neon_v1` geçmiş araştırma olarak arşivlenmiştir (`signal_only` modunda varsayılan kullanımı kapalıdır).
2. **FAZ A+B + R1 + R2 Finansal Denetim (Tamamlandı)**:
   - Canlı/testnet emir gönderimi çekirdekten `LiveExecutionDisabledError` ile kalıcı olarak kilitlenmiştir.
   - `PaperBroker` çoklu para birimli enstrümanlarda `wallet_book=None` kabul etmez (`CurrencyMismatchError`, fail-closed); TRY/USD/USDT izolasyonu ve `StateStore` restart kalıcılığı doğrulanmıştır.
   - %0.1 komisyonlu Long (`-102.7991`) / Short (`-10.4102`) gap-stop muhasebesi sıfır komisyonlu testten ayrılmıştır.
   - `conftest._REAL` gölgeleme çakışması çözülmüştür (Sınıf F = 0).
3. **SWING_RESEARCH_R2_1.zip (Doğrulandı)**: SHA256 `67b0a703116a9c3a95a7ba1efea9299cd6495026ca84821a6a6288c13b3b6e85`, 18/18 dosya, `verify_quality_gate.py` çevrimdışı **88/88 PASS**.
4. **FAZ C Tam Uygulama (Koşullu Değerlendirme Aşamasında)**:
   - `trader/src/trader_engine/swing/` altında 6 saf Python stdlib modülü (`__init__.py`, `indicators.py`, `exit_policies.py`, `strategies.py`, `lifecycle.py`, `features.py`) eklendi ve `ALLOWED_MODULES_B` envanterine işlendi.
   - 8 dondurulmuş R2.1 stratejisi (`S01A..S05A`, 15 strateji-TF), 7 çıkış politikası (`EX-A..EX-G`), 12 bildirim aşaması, 9 zaman damgası, 5/15/30/60 dk manuel gecikme değerlendiricisi, `F01–F26` ML özellik katmanı ve 7 öğrenme kayıt katmanı gerçek `Engine.run_signal_only_cycle` akışına bağlandı.
   - **ÖNEMLİ**: FAZ C henüz **koşullu değerlendirme** aşamasındadır. Yeni faz koduna geçmeden önce `KNOWN_ISSUES.md` ve `TASK_QUEUE.md` içinde listelenen **10 bağımsız denetim maddesi** tamamlanmalıdır.

## 3. Onaylanmış FAZ D Mimari Kararları
1. **BIST 30**: Şimdilik yalnızca **resmi ve izinli günlük/haftalık (1D/1W)** araştırma kapsamına alınacaktır. Çekirdekteki 1H/4H mimari desteği korunacak, ücretsiz/yasal veri alternatifleri araştırılmaya devam edilecektir.
2. **Emtia 7 (Mimari Yaklaşım — Liste Kesinleşmedi)**: Emtia için ayrı enstrüman kimlikli ETF vekili mimarisi kabul edilmiştir; ancak daha önce örneklenen ETF listesi (`GLD`, `SLV`, `USO`, `UNG`, `CPER`, `DBA`, `DBC`) **kesinleşmiş değildir**. Nihai liste proje sahibi tarafından verilecektir.
3. **Kripto & ABD Öncelikli Adaylar**: Kripto için **Binance Public Data**, ABD için **Alpaca Basic** öncelikli adaylardır; güncel kullanım (TOS) ve veri saklama (retention/redistribution) koşulları resmi belgeler üzerinden ayrıca doğrulanacaktır.

## 3A. Kesin Enstrüman Seçimi Kuralı (Ek Proje Kararı — 2026-12-14)
- **Tüm enstrümanlar yalnızca proje sahibi tarafından belirlenecektir.**
- Ajan kendiliğinden hisse, kripto, emtia veya ETF **seçmez**.
- Daha önce önerilen ETF listesi (`GLD, SLV, USO, UNG, CPER, DBA, DBC` dahil) **kesinleşmiş kabul edilmez**.
- Gerçek veri indirme veya üretim evreni oluşturmadan önce **kullanıcının (proje sahibinin) resmi enstrüman listesi beklenir**.
- Altyapı her zaman **değiştirilebilir (yapılandırılabilir) enstrüman listesiyle** çalışacak şekilde tasarlanır ve korunur.
- Test amaçlı sentetik enstrümanlar (`is_fixture=True` veya `SYN_*`) üretim enstrüman listesine **asla eklenmez**.

## 4. Kesin Güvenlik Sınırları ve Kırmızı Çizgiler
- **Canlı/Testnet Kilidi**: `LiveExecutionDisabledError` kilidini **ASLA** kaldırma veya gevşetme. Otomatik gerçek emir gönderimi yasaktır.
- **Holdout Koruması**: `2026-05-01` ve sonrası verilere / holdout dosyalarına **ASLA** erişme.
- **Sır ve Kimlik Güvenliği**: API anahtarlarını, `.env` sırlarını, tokenları veya kişisel bilgileri okuma, loglama, commit etme veya yedeklere dahil etme.
- **Yasal Veri Kuralı**: TradingView Essential ve Vakıfbank Mobil kullanıcı arayüzüdür; bunlardan kazıma (scraping), oturum çerezi (cookie) veya izinsiz otomasyon **ASLA** yapma.
- **Veri Dürüstlüğü**: Harici veri eksikliğinde ML özelliklerine (`F13, F15, F16, F24, F25, F26`) sahte/sabit değer yazma (`None` + `missing_reason` koru); `open[t+1]` gelecek veri sızıntısına izin verme.
- **Depo Hijyeni**: Teknik Lider açık onayı olmadan `git commit`, `git push`, PR veya dosya silme işlemi yapma; mevcut testleri silme, `skip`/`xfail` ile bastırma veya gevşetme.

## 5. Kalan Görevler (Öncelik Sırasıyla)
1. **Önce — FAZ C Bağımsız Denetim (10 Madde)**: `TASK_QUEUE.md` ve `KNOWN_ISSUES.md` içindeki 10 bağımsız denetim maddesini gerçek testlerle kanıtla ve Teknik Lider'e sun.
2. **Sonra — FAZ D Veri Sağlayıcı TOS Doğrulaması & İndirme Hattı**: Binance Public Data + Alpaca Basic + BIST resmi EOD + resmi borsa tatil takvimleri (`allow_fixture_calendars=False`).
3. **İleride — FAZ E & F**: Gerçek veri üzerinde 8 strateji × 7 çıkış × manuel gecikme backtesti, ML1 gölge eğitim ve salt-okunur panel / kontrollü Telegram entegrasyonu.

## 6. Çoklu Model ve Kota Tasarrufu Protokolü (TD-019 — 2026-12-14)
- **Çift Havuz Rotasyonu (Rutin İşlerin %80'i — Tek Sohbet + Orchestrator)**:
  - **1. Öncelik (Claude havuzu doluyken)**: `Orchestrator` → Planner: `Claude Opus 5.5 (Medium)`, Executor: `Claude Sonnet 5.5 (Low/Medium)`. Gemini kotası korunur.
  - **2. Öncelik (Claude havuzu düşünce)**: `Orchestrator` → Planner: `Gemini 4 Neon (Medium)`, Executor: `Gemini 4 Hydrogen (Medium)`. (`High`/`Extra` yalnız çok zor mimari/hata anlarında.)
  - **Küçük/tekil işler** (belge güncelleme, tek dosya düzeltme, test koşma): Doğrudan `Gemini 4 Hydrogen`.
- **Büyük Fazlar ve Bağımsız Denetim (`/swarm` — Yalnız Kullanıcı `/swarm` Başlattığında)**:
  - İşçi (`coder`): Önce `Claude Sonnet 5.5`; kotası biterse işçi silinmeden canlı model değişimiyle `Gemini 4 Hydrogen`'a geçirilir.
  - Denetçi (`auditor`): `Claude Opus 5.5`; tüm repoyu değil, yalnız `git diff` ve test çıktısını inceler.
  - Üst Akıl Danışmanı (`advisor`): `Gemini 4 Carbon`; yalnız kritik karar kapılarında (FAZ E backtest geçerlilik onayı, ML sızıntı/overfitting kapısı, dondurulmuş strateji kural değişikliği) tek sayfalık sıkıştırılmış özet + tek net soruyla çağrılır; boştayken uyur (0 token).
- **Bağlam Hijyeni & Bulut–GitHub Senkronu**:
  - Çalışma ortamı bulut VM + GitHub senkronu (`development/swing-signal-system` dalı, mobil/iPhone erişimine uygun).
  - `1 iş paketi = 1 temiz sohbet`; paket kapanışında devir belgeleri güncellenir ve proje sahibi onayıyla `git commit` + `git push` yapılır.
  - Yeni sohbette gereksiz dosya okuma yapılmaz; sadece ilgili 1–2 devir dosyası (`NEXT_SESSION_HANDOVER.md`, `TASK_QUEUE.md`) + görev dosyaları okunur.
