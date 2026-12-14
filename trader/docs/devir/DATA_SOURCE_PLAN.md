# FAZ D Ücretsiz Veri Kaynağı Fizibilite Planı (`DATA_SOURCE_PLAN.md`)

- **Bütçe Kısıtı**: **0 TL / 0 USD** (ücretli abonelik yok).
- **Yasal İlke**: Yalnızca resmi, açık dokümantasyonlu ve Kullanım Koşullarına (TOS) uyumlu veri kaynakları kullanılır. **TradingView Essential** ve **Vakıfbank Mobil** son kullanıcı arayüzüdür; otomatik veri çekme, oturum çerezi/cookie kullanımı veya HTML kazıma (scraping) **yasaktır ve kullanılmayacaktır**.

## 1. 10 Sütunlu Ücretsiz Veri Kaynağı Karşılaştırma Matrisi

| Piyasa | Kaynak / Sağlayıcı | Ücretsiz Plan | API Anahtarı | Zaman Dilimleri | Tarihsel Derinlik | Gecikme | Hız Limiti | Kurumsal Aksiyon / Takvim | Yasal / TOS Durumu ve Risk |
|---|---|---|---|---|---|---|---|---|---|
| **Kripto 30** | **Binance Public Data (`data.binance.vision`) + REST** | Evet ($0) | Gerekmez | 1m, 15m, 1h, 4h, 1d, 1w | Çok yıllık (2017+) ZIP + canlı REST | Gerçek zamanlı | 6.000 weight/dk (IP) | Funding rate dahil; 7/24 UTC | **Birincil Resmi Kaynak** — Tam uyumlu |
| **Kripto 30** | **Bybit V5 Public API** | Evet ($0) | Gerekmez | 1m–1M (1.000 bar/istek) | Çok yıllık | Gerçek zamanlı | 600 istek / 5 sn | Funding rate dahil; 7/24 UTC | **İkincil Resmi Yedek** — Tam uyumlu |
| **Kripto 30** | **OKX V5 Public API** | Evet ($0) | Gerekmez | 1m–1M (1.440 bar/istek) | Çok yıllık | Gerçek zamanlı | 20–40 istek / 2 sn | Funding rate dahil; 7/24 UTC | **Üçüncül Resmi Yedek** — Tam uyumlu |
| **ABD 30** | **Alpaca Market Data API (Basic)** | Evet ($0) | Ücretsiz anahtar | 1m, 1h, 4h (resamp), 1d | 2016+ (çok yıllık) | IEX anlık / SIP 15 dk gecikmeli | **200 istek/dk** | Split/temettü ayarlı (`adjustment=all`) | **Birincil Resmi Kaynak** — 30 hisse 1H için yeterli |
| **ABD 30** | **Twelve Data (Free)** | Evet ($0) | Ücretsiz anahtar | 1m–8h, 1d | 2022+ gün içi | Anlık ABD hisse | **800 istek/gün** | Sınırlı kurumsal aksiyon | **İkincil Yedek** — Gün içi kota dar, çapraz doğrulama için uygun |
| **ABD 30** | **Polygon.io / Massive (Stocks Basic)** | Evet ($0) | Ücretsiz anahtar | 1m, 1h, 1d | 2 yıl geriye dönük | EOD (gün sonu) | **5 istek/dk** | Kurumsal aksiyon uç noktası var | **Tarihsel & Kurumsal Aksiyon Yedeği** |
| **ABD 30** | **Alpha Vantage (Free)** | Evet ($0) | Ücretsiz anahtar | Günlük / sınırlı gün içi | 20+ yıl EOD | EOD | **25 istek/gün** | Split/temettü destekli | **EOD Doğrulama Yedeği** (NASDAQ lisanslı, 30 hisse 1H polling için yetersiz) |
| **Emtia 7** | **Alpaca ETF Vekilleri (`GLD`, `SLV`, `USO`, `UNG`, `CPER`, `DBA`, `DBC`)** | Evet ($0) | Ücretsiz anahtar | 1m, 1h, 4h (resamp), 1d | 2016+ | IEX anlık / SIP 15 dk | **200 istek/dk** | Rollover bozulması yok; ABD RTH takvimi | **Önerilen 0 TL 1H/4H Vekil Kaynak** — Resmi, yasal |
| **Emtia 7** | **Alpha Vantage / FRED Makro Spot** | Evet ($0) | Ücretsiz anahtar | 1D / 1W / 1M | Çok yıllık | EOD / Makro | AV 25/gün; FRED geniş | Makro referans (Altın, Gümüş, WTI, Doğalgaz, Bakır) | **1D/1W Referans Tamamlayıcı** (1H/4H vadeli CME kontratı 0 TL'de yok) |
| **BIST 30** | **Borsa İstanbul DataStore (`datastore.borsaistanbul.com`)** | Seçili EOD/referans $0 | Kayıt gerekli | EOD / seçili referans | Sınırlı ücretsiz set | EOD | Dosya indirme | Resmi endeks ve tatil duyuruları (`borsaistanbul.com/resmi-tatil-gunleri`) | **Dürüst Açık**: 0 TL'de yasal, resmi, gerçek zamanlı/1H BIST30 OHLCV + kurumsal aksiyon + tarihsel endeks üyeliği REST API'si **mevcut değildir**. |

## 2. Resmi Borsa Tatil ve Yarım Gün Takvimleri
- **Borsa İstanbul (BIST)**: `http://www.borsaistanbul.com/resmi-tatil-gunleri` ve resmi duyuru `15282` (2026 yılı resmi tatiller ve 13:00 TRT yarım gün seans kapanışı).
- **ABD (NYSE / NASDAQ)**: Resmi NYSE/NASDAQ tatil ve 13:00 ET erken kapanış takvimi (`exchange_calendars` / `pandas_market_calendars` ile çevrimdışı çapraz doğrulama).
- **Emtia (CME / ETF)**: Emtia ETF vekilleri ABD RTH takvimini izler; vadeli referans için CME Group resmi tatil takvimi kullanılır.

## 3. Teknik Lider Kararı Gerektiren 2 Açık Nokta
1. **BIST 30 (1H/4H vs EOD)**: 0 TL bütçede yasal 1H BIST30 REST API'si olmadığından FAZ D'de BIST30'un (a) yalnızca resmi DataStore EOD/1D-1W araştırma kapsamına alınması mı, yoksa (b) ileride lisanslı veri sağlayıcı (örn. Matriks/Foreks/BIST DataStore ücretli paket) eklenene kadar bekletilmesi mi tercih edilmektedir?
2. **Emtia 7 (ETF Vekili vs Doğrudan Vadeli)**: 0 TL bütçede 1H/4H swing için ABD ETF vekillerinin (`GLD, SLV, USO, UNG, CPER, DBA, DBC` — Alpaca 200/dk) birincil üretim kaynağı kabul edilmesi onaylanıyor mu?
## 4. Onaylanan Teknik Lider Kararları (2026-12-14)
1. **BIST 30**: Şimdilik resmi ve izinli **günlük/haftalık (1D/1W)** araştırma kapsamına alınmıştır. Çekirdekteki 1H/4H desteği korunur; ücretsiz/yasal veri alternatifleri araştırılmaya devam edilecektir.
2. **Emtia 7 ETF Vekilleri (Mimari Yaklaşım — Nihai Liste Proje Sahibinden Beklenir)**: Ayrı enstrüman kimlikli ETF vekili mimarisi kabul edilmiştir; ancak `GLD`, `SLV`, `USO`, `UNG`, `CPER`, `DBA`, `DBC` listesi **kesinleşmiş değildir**.
3. **Kripto & ABD Öncelikli Adaylar**: Binance Public Data ve Alpaca Basic öncelikli adaylardır; FAZ D veri indirme başlamadan önce güncel kullanım (TOS) ve veri saklama koşulları resmi belgelerden yeniden doğrulanacaktır (Bkz. `DENETİM-10`).
## 5. Ek Proje Kararı — Enstrüman Seçimi (2026-12-14)
- **Tüm enstrümanlar proje sahibi tarafından belirlenecektir.**
- Kendiliğinden hisse, kripto, emtia veya ETF seçilmeyecektir; önerilen ETF listesi kesinleşmiş kabul edilmeyecektir.
- FAZ D veri indirme öncesinde proje sahibinin resmi enstrüman listesi beklenecektir (`trader/config/universe.template.json` boş şablonu hazırdır).
- Veri ve strateji altyapısı tamamen **değiştirilebilir enstrüman listesiyle** çalışacaktır (`load_universe_config(..., allow_fixture=False)`).
- Test amaçlı sentetik enstrümanlar üretim listesine kesinlikle eklenmeyecektir.

## 6. DENETİM-10 Resmi TOS, Saklama ve Takvim Doğrulama Bulguları (2026-12-14)
1. **Alpaca Market Data API (Basic — \$0/ay):**
   - Limitler: REST **200 istek/dk**, WebSocket eşzamanlı en fazla **30 sembol** (yalnız IEX).
   - SIP Konsolide Veri: REST üzerinden **15 dk gecikmeli** (`parse_alpaca_bars_payload` içinde `feed='sip'` için `available_ts = close_ts + 15 dk` zorunlu kılındı); geçmiş derinlik **7+ yıl (2016+)**, split/temettü ayarı (`adjustment=all`).
   - **TOS & Yeniden Dağıtım Kısıtı:** Yalnızca hesap sahibinin **kişisel / dahili kullanımı** içindir; 3. kişilere yeniden dağıtım, kamuya açık panel yayını veya ticari veri satışı yasaktır. SG-ML-Otonom'un tek kullanıcılı özel kullanım modeliyle uyumludur; ileride dashboard/Telegram yalnızca proje sahibine özel tutulmalıdır.
2. **Binance Public Data (`data.binance.vision` + Resmi GitHub `binance/binance-public-data`):**
   - Resmi aylık/günlük ZIP arşivleri (Spot, USD-M, COIN-M); 2025+ Spot mikrosaniye (16 hane) ve klasik milisaniye (13 hane) desteği `parse_binance_kline_rows` içinde eklendi.
   - **TOS:** *Binance Vision Dataset Terms* (ADGM / Nest Exchange Limited) kapsamında makine okunur tarihsel araştırma kullanımına açık; ticari yeniden dağıtım ayrı izne tabidir.
3. **Borsa İstanbul DataStore (`datastore.borsaistanbul.com`):**
   - **TOS & Risk Uyarısı:** Platformdaki EOD/tarihsel veriler **Kullanıcı Taahhütnamesi**'ne tabidir; 3. kişilere paylaşım ve ticari kullanım kesinlikle yasaktır. Ücretsiz erişim ağırlıklı olarak **akademik başvuru** veya sınırlı referans setleriyle sınırlıdır; akademik olmayan bireysel 0 TL BIST 30 EOD indirmede taahhütname kapsamı kayıt aşamasında proje sahibi tarafından teyit edilmelidir.
4. **Doğrulanmış Resmi 2025–2026 Takvim JSON'ları (`trader/config/calendars/` — `allow_fixture_calendars=False`):**
   - `bist_equity.json` (`BIST_EQUITY`, `Europe/Istanbul`, 2025–2026 resmi tatiller + 13:00 TRT yarım günler: `2025-06-05`, `2025-10-28`, `2026-03-19`, `2026-05-26`, `2026-10-28`).
   - `us_equity.json` (`US_EQUITY`, `America/New_York`, NYSE/NASDAQ 2025–2026 tatiller + 13:00 ET erken kapanışlar; `2026-07-03` gözlemlenen tatil dahil).
   - `cme_commodity.json` (`CME_COMMODITY`, **`America/Chicago`** Central Time Globex takvimi ve 2025–2026 tatil/erken kapanışları).
   - `crypto_24_7.json` (`CRYPTO_24_7`, UTC kesintisiz).

## 7. TD-020 & Canlı Erişilebilirlik — 98 Enstrümanlık Küresel Eşdeğer Sağlayıcı Durumu (2026-12-14)
Proje sahibinin teslim ettiği kesin 98 enstrüman ([universe.production.json](file:///home/antigravity/sselimgenc-oss/SG-ML-Otonom/trader/config/universe.production.json)) eksiksiz/fazlasız şu ücretsiz ve TOS-uyumlu kaynaklara bağlanır:
1. **BIST 30 (30 Hisse):** `BIST DataStore` (resmi EOD 1D/1W, `bist_datastore`, TRY, `BIST_EQUITY`; `TRALT`/`TRMET` kod değişim geçmişi dikkate alınır; taahhütname teyidi bekliyor).
2. **ABD 30 (30 Hisse):** `Alpaca Market Data API (Basic)` (`alpaca_basic`, USD, `US_EQUITY`, `IEX` / `SIP +15 dk`); bulut VM'den `data.alpaca.markets` erişimi doğrulandı (0.2s, ücretsiz API anahtarı bekliyor). `NASDAQ:SPCX` (IPO `2026-06-12`) ve `NASDAQ:ANT` (IPO `2026-11-19`) tarihsel `IndexMembership.start_date` ile holdout öncesi (`< 2026-05-01`) hayatta kalma yanlılığından korunur.
3. **Kripto 29 (`*USDT` — İNDİRİLDİ 29/29, 458.659 bar, `< 2026-05-01`):**
   - **Binance Public Data Spot (`binance_public_spot`, 23 coin):** `BTC, ETH, BNB, XRP, SOL, TRX, ZEC, DOGE, LINK, ADA, XLM, BCH, NEAR, LTC, AVAX, UNI, SUI, GRAM (TONUSDT arşivi), HBAR, SHIB, TAO, PAXG, PEPE`.
   - **Binance Public Data USD-M Perpetual (`binance_public_um`, 3 coin, `shortable=True, has_funding=True`):** `HYPEUSDT`, `CCUSDT` (Canton), `PIEVERSEUSDT`.
   - **KuCoin Public REST (`kucoin_public`, 1 coin):** `XMR-USDT` (`parse_kucoin_candle_rows`, Kraken son-720-bar sınırı yerine holdout öncesi derin geçmiş).
   - **OKX V5 Public REST (`okx_public`, 2 coin):** `LEO-USDT`, `CRO-USDT` (`parse_okx_candle_rows`, `confirm='1'` kapalı mum filtresi).
   - *Kanıt:* [FAZ_D_INGEST_REPORT.json](file:///home/antigravity/sselimgenc-oss/SG-ML-Otonom/trader/docs/devir/FAZ_D_INGEST_REPORT.json) & yerel `trader/var/faz_d_bars.sqlite` (`max_close_ts = 2026-04-30T23:00:00Z`).
4. **Küresel Spot Emtia 9 (`commodity_spot`, `shortable=True`, `has_funding=False`, `CME_COMMODITY`):**
   - **Dukascopy Bank SA Historical Datafeed (`dukascopy_public`, 8/9):** `XAUUSD`, `XAGUSD`, `BRENTCMDUSD`, `GASCMDUSD`, `XPDCMDUSD`, `XPTCMDUSD`, `COFFEECMDUSX` (`price_scale=0.01`), `COPPERCMDUSD`. *(Not: Bulut VM çıkış IP'sinden `datafeed.dukascopy.com` zaman aşımı vermektedir; yerel/Windows indirme veya `api-fxpractice.oanda.com` alternatifidir.)*
   - **OANDA v20 Practice API (`oanda_practice`, `WHEAT_USD` + metal/enerji yedeği):** Bulut VM'den `api-fxpractice.oanda.com` erişimi doğrulandı (0.1s; ücretsiz Practice tokenı sağlandığında doğrudan çekilebilir).
