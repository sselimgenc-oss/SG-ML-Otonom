# SG-ML-Otonom — Antigravity Ajan Bağlamı ve Kuralları (`GEMINI.md`)

> **Antigravity liderlik devri · 15 Aralık 2026**  
> Güncel başlangıç noktası `main`. Önce [takım devrini](trader/docs/devir/TAKIM_LIDERI_DEVIR_FORMU.md) ve [Telegram 12A planını](trader/docs/devir/TELEGRAM_12A.md) oku. İlk teslim yalnızca menü tasarımı ve veri incelemesi. Telegram öncelikli. Web yayını askıda. Eski görev sıraları ve önceki dal bilgileri tarihsel kayıttır. Güvenlik sınırları geçerlidir.

Bu dosya, `SG-ML-Otonom` projesini **Windows + Google Antigravity** ortamında devralacak yeni yapay zekâ ajanı için tek yetkili başlangıç kılavuzudur. İşe başlamadan önce `trader/docs/devir/` altındaki 7 devamlılık dokümanını (`PROJECT_STATE.md`, `TECHNICAL_DECISIONS.md`, `TASK_QUEUE.md`, `STRATEGY_REGISTRY.md`, `DATA_SOURCE_PLAN.md`, `KNOWN_ISSUES.md`, `NEXT_SESSION_HANDOVER.md`) oku.

## 1. Proje Kimliği ve Tek Proje Kuralı
- **Proje Adı**: `SG-ML-Otonom` (Referans taban `main`: `0f28f37ccb6aa798c2e4aa365564df172d01d584`, aktif dal `development/swing-signal-system`).
- **Tek Ana Proje İlkesi**: İkinci proje (`SG-ML Radar`), ayrı depo veya paralel ana motor **oluşturulmaz**. Tüm dönüşüm mevcut `trader/` çekirdeği üzerinde yürütülür.
- **Amaç**: Çoklu piyasa (**BIST 30, ABD 30 hisse, Kripto 29, Küresel Spot Emtia 9 — toplam 98 enstrüman**) **manuel yürütme destekli 1H/4H swing trade sinyal tespit, ML değerlendirme, sanal takip ve sürekli öğrenme sistemi**.
- **Nihai Kullanıcı Akışı**: Sistem otomatik gerçek emir göndermez; sinyalleri tespit eder, değerlendirir, (ileride) Telegram ve salt-okunur dashboard üzerinden sunar; nihai kullanıcı işlemleri manuel yapar.

## 2. Proje Geçmişi ve Mevcut Durum
1. **FAZ 1 FINAL + R1–R5 (Kabul Edildi)**: Mevcut motor, `PaperBroker`, `Ledger`, `StateStore` ve 489 Neon testi korunmuştur. `neon_v1` geçmiş araştırma olarak arşivlenmiştir (`signal_only` modunda varsayılan kullanımı kapalıdır).
2. **FAZ A+B + R1 + R2 Finansal Denetim (Tamamlandı)**:
   - Canlı/testnet emir gönderimi çekirdekten `LiveExecutionDisabledError` ile kalıcı olarak kilitlenmiştir.
   - `PaperBroker` çoklu para birimli enstrümanlarda `wallet_book=None` kabul etmez (`CurrencyMismatchError`, fail-closed); TRY/USD/USDT izolasyonu ve `StateStore` restart kalıcılığı doğrulanmıştır.
   - %0.1 komisyonlu Long (`-102.7991`) / Short (`-10.4102`) gap-stop muhasebesi sıfır komisyonlu testten ayrılmıştır.
   - `conftest._REAL` gölgeleme çakışması çözülmüştür (Sınıf F = 0).
3. **SWING_RESEARCH_R2_1.zip (Doğrulandı — SÖZLEŞME-TEYİT Kapandı)**: SHA256 `67b0a703116a9c3a95a7ba1efea9299cd6495026ca84821a6a6288c13b3b6e85`, `SHA256SUMS.txt` **17/17 OK** (18/18 dosya), `verify_quality_gate.py` çevrimdışı **88/88 PASS**. `S03A`/`S03B` dahil tüm 8 stratejinin koddaki sözleşme uyumu kanıtlandı.
4. **FAZ C & DENETİM-01..10 + TD-020 Hazırlığı (Tamamlandı)**:
   - `trader/src/trader_engine/swing/` altında 6 saf Python stdlib modülü (`__init__.py`, `indicators.py`, `exit_policies.py`, `strategies.py`, `lifecycle.py`, `features.py`) eklendi ve `ALLOWED_MODULES_B` envanterine işlendi.
   - 8 dondurulmuş R2.1 stratejisi (`S01A..S05A`, 15 strateji-TF), 7 çıkış politikası (`EX-A..EX-G`), 12 bildirim aşaması, 9 zaman damgası, 5/15/30/60 dk manuel gecikme değerlendiricisi, `F01–F26` ML özellik katmanı ve 7 öğrenme kayıt katmanı gerçek `Engine.run_signal_only_cycle` akışına bağlandı ve 10 bağımsız denetim maddesinin tamamı kapatıldı.

## 3. Onaylanmış FAZ D Mimari Kararları (`TD-010`, `TD-018`, `TD-020`)
1. **BIST 30 (30 Hisse)**: Şimdilik yalnızca **resmi ve izinli günlük/haftalık (1D/1W)** (`BIST DataStore` EOD) araştırma kapsamındadır. Çekirdekteki 1H/4H mimari desteği korunur.
2. **Emtia 9 (Küresel Eşdeğer Spot CFD/OTC Mimarisi — `TD-020`)**: Sabit 7-ETF kısıtı yerine kullanıcının seçtiği **9 emtianın** tamamı (`XAUUSD`, `XAGUSD`, `UKOIL/BRENTCMDUSD`, `NATURALGAS/GASCMDUSD`, `PALLADIUM/XPDCMDUSD`, `PLATINUM/XPTCMDUSD`, `WHEAT/WHEAT_USD`, `COFFEE/COFFEECMDUSX` `price_scale=0.01`, `COPPER/COPPERCMDUSD`) **Dukascopy Public Historical Datafeed (8/9) + OANDA v20 Practice (`WHEAT_USD`)** ile `COMMODITY_SPOT` profilinde izlenir (`shortable=True`).
3. **Kripto 29 (Çoklu Borsa Resmi Kaynaklar — `TD-020`)**: **Binance Public Data Spot** (23 coin `*USDT`, `GRAM`→`TONUSDT` arşiv fallback), **Binance Public Data USD-M Perpetual** (3 coin: `HYPEUSDT`, `CCUSDT`, `PIEVERSEUSDT`), **KuCoin Public** (`XMR-USDT`, holdout öncesi tam geçmiş) ve **OKX V5 Public** (`LEO-USDT`, `CRO-USDT`).
4. **ABD 30 (Alpaca Basic — `TD-020`)**: 30 hissenin tamamı (`SPCX` IPO 2026-06-12 ve `ANT` IPO 2026-11-19 dahil, tarihsel `IndexMembership.start_date` korumalı).

## 3A. Kesin Enstrüman Seçimi Kuralı (`TD-014` & `TD-020` — 2026-12-14)
- **Tüm enstrümanlar yalnızca proje sahibi tarafından belirlenir.** Ajan kendiliğinden hisse, kripto, emtia veya ETF **seçmez**.
- Proje sahibinin resmi **98 enstrümanlık listesi** [universe.production.json](trader/config/universe.production.json) dosyasına işlenmiştir ve `load_universe_config(..., allow_fixture=False)` ile doğrulanmıştır.
- Boş şablon ([universe.template.json](trader/config/universe.template.json)) geriye dönük sözleşme testi için korunur; test amaçlı sentetik enstrümanlar (`is_fixture=True` veya `SYN_*`) üretim evrenine **asla eklenmez**.

## 4. Kesin Güvenlik Sınırları ve Kırmızı Çizgiler
- **Canlı/Testnet Kilidi**: `LiveExecutionDisabledError` kilidini **ASLA** kaldırma veya gevşetme. Otomatik gerçek emir gönderimi yasaktır.
- **Holdout Koruması**: `2026-05-01` ve sonrası verilere / holdout dosyalarına **ASLA** erişme.
- **Sır ve Kimlik Güvenliği**: API anahtarlarını, `.env` sırlarını, tokenları veya kişisel bilgileri okuma, loglama, commit etme veya yedeklere dahil etme.
- **Yasal Veri Kuralı**: TradingView Essential ve Vakıfbank Mobil kullanıcı arayüzüdür; bunlardan kazıma (scraping), oturum çerezi (cookie) veya izinsiz otomasyon **ASLA** yapma.
- **Veri Dürüstlüğü**: Harici veri eksikliğinde ML özelliklerine (`F10, F13, F14, F23, F24`) sahte/sabit değer yazma (`None` + `missing_reason` koru); `open[t+1]` gelecek veri sızıntısına izin verme.
- **Depo Hijyeni & GitHub Sürekli Senkronu (`TD-021`)**: Proje sahibinin daimi yetkisi gereği `development/swing-signal-system` dalı doğrulanmış test kapısı sonrası otomatik `commit` + `push` ile güncel tutulur. `main` dalına merge/push, `force-push`, dosya silme, sır commit'i ve mevcut testleri `skip`/`xfail` ile bastırma kesinlikle yasaktır.

## 5. Önceki faz planı (tarihsel)
1. **Şimdi — FAZ D Kalan Piyasalar & FAZ E Kripto-29 Pilot Backtest (`TD-020`/`TD-021`)**:
   - **Tamamlandı (29/29):** Kripto 29 (Binance Spot/USD-M + KuCoin + OKX — **458.659 bar**, `< 2026-05-01`) yerel `trader/var/faz_d_bars.sqlite` deposuna indirildi.
   - **Hemen Şimdi (Takım Lideri İnisiyatifiyle):** Kripto 29 gerçek verisi üzerinde **FAZ E Pilot Backtest** (8 strateji × 7 çıkış × 5/15/30/60 dk manuel gecikme, maliyet sonrası net-R).
   - **Anahtar/Onay Bekleyen Veri Kaynakları:** ABD 30 (`Alpaca Basic`), Emtia 9 (`OANDA Practice` / yerel Dukascopy), BIST 30 EOD (`BIST DataStore`).
2. **Sonra — FAZ E Tam Evren Backtest:** ABD/Emtia/BIST verileri eklenince 98 enstrümanlık tam karşılaştırma.
3. **İleride — FAZ F–H**: ML1 gölge eğitim/sıralama, yalnızca proje sahibine özel salt-okunur panel / kontrollü Telegram entegrasyonu ve sanal ileri test.

## 6. Çoklu Model ve Kota Tasarrufu Protokolü (`TD-019` — Güncellendi 2026-12-14)
- **Çift Havuz Rotasyonu (Rutin İşler — Tek Sohbet + Orchestrator)**:
  - **1. Öncelik (Varsayılan — Gemini Havuzu)**: `Orchestrator` → Planner: `Gemini 4 Neon (Medium)`, Executor: `Gemini 4 Hydrogen (Medium)`. (`High`/`Extra` yalnız çok zor mimari/hata anlarında.)
  - **2. Öncelik (Acil / Zor İşler — Claude Rezerv Havuzu)**: `Claude Opus 5.5` / `Claude Sonnet 5.5` yalnızca kritik mimari kararlar, zor hatalar veya bağımsız denetim için saklanır.
  - **Küçük/tekil işler** (belge güncelleme, tek dosya düzeltme, test koşma): Doğrudan `Gemini 4 Hydrogen`.
- **Büyük Fazlar ve Bağımsız Denetim (`/swarm` — Yalnız Kullanıcı `/swarm` Başlattığında)**:
  - İşçi (`coder`): `Gemini 4 Hydrogen` (veya karmaşık durumda `Claude Sonnet 5.5`).
  - Denetçi (`auditor`): `Claude Opus 5.5` (yalnız `git diff` ve test çıktısını inceler).
  - Üst Akıl Danışmanı (`advisor`): `Gemini 4 Carbon` (yalnız kritik kapılarda tek sayfa özet + tek soru; boştayken 0 token).
- **Bağlam Hijyeni & Bulut–GitHub Senkronu**:
  - Çalışma ortamı bulut VM + GitHub senkronu (`development/swing-signal-system` dalı, mobil/iPhone erişimine uygun).
  - `1 iş paketi = 1 temiz sohbet`; paket kapanışında devir belgeleri güncellenir ve doğrulanmış kapı sonrası otomatik `git commit` + `git push` yapılır (`TD-021`).
  - Yeni sohbette gereksiz dosya okuma yapılmaz; sadece ilgili 1–2 devir dosyası (`NEXT_SESSION_HANDOVER.md`, `TASK_QUEUE.md`) + görev dosyaları okunur.
