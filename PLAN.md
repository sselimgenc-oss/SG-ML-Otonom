# PLAN — Basit BTCUSDT Perp Trend Botu (`sgbot`)

Karar: 56k satırlık `trader/` motoru bırakılıyor; yerine < 2.5k satırlık taze paket yazılıyor.
Gerekçe: mevcut 1h stratejisi maliyet sonrası zararda (IS -0.09R, WF -0.05R), motor hataları
(bayat veride kill switch, hata sayacı reset, ledger yolu) karmaşıklıktan doğuyor; LLM veto/lesson/
budget/panel yeni hedefte yok.

## 1. Sakla / Sil
Silmeden önce: `git tag arsiv-v1 && git push --tags` (her şey geri alınabilir kalır).

**Sil:**
- `trader/` (tamamı: src, tests, deploy, docker-compose, user_data, config, docs, scripts, shared)
- `fikirler/` (19MB), `WhatsApp Video 2026-11-21 at 17.02.03.mp4`
- `otonom-trading-arastirma/` (3.5MB; tag'de duruyor)
- `.github/workflows/`: `agent-sdk-deneme.yml`, `ajan-gorev.yml`, `denetim-duzeltme.yml`,
  `derin-denetim.yml`, `dl1-egitim.yml`, `kol-arastirma.yml`, `yeni-kol-test.yml`

**Sakla / taşı:**
- `trader/research/trial_registry.csv` -> `docs/arsiv/trial_registry.csv` (eski deneme kaydı; kanıt)
- `.github/workflows/tests.yml` -> yeniden yaz (pip install -e .[dev] + pytest; requirements.lock yok)

**Port (kopyala değil, referans alıp sadeleştir):**
- `trader/src/trader_engine/marketdata/rest_public.py` (250 satır) -> `sgbot/feed.py` public kline çekimi
- Başka hiçbir modül taşınmıyor (ledger/lesson/veto/budget/telegram/panel/freqtrade hepsi dışarıda).

## 2. Paket düzeni (kök dizinde)
```
pyproject.toml        # deps: numpy, pandas, scikit-learn, requests, pyyaml, joblib; dev: pytest
config.yaml           # tüm parametreler tek yerde (aşağıdaki sayılar)
sgbot/data.py        # binance.vision aylık 15m kline + fundingRate indir, doğrula, parquet/csv cache
sgbot/bars.py        # 15m -> 1h/4h resample, kapalı-bar hizalama (merge_asof)
sgbot/indicators.py  # EMA, ATR, RSI, ADX, Donchian (saf pandas)
sgbot/strategy.py    # HTF trend, pullback, breakout -> aday sinyaller (Signal dataclass)
sgbot/costs.py       # fee, slippage, funding
sgbot/backtest.py    # olay-bazlı simülasyon, tek pozisyon, R muhasebesi
sgbot/features.py    # sinyal anı özellik vektörü
sgbot/labels.py      # triple-barrier etiket
sgbot/ml.py          # eğit, walk-forward, tahmin, model kaydet/yükle
sgbot/evaluate.py    # metrikler, rastgele baseline'lar, bootstrap, gate raporu
sgbot/risk.py        # pozisyon boyutu, kill switch
sgbot/state.py       # state.json atomik yaz/oku, trades.csv ekle
sgbot/feed.py        # canlı kapalı-bar poll (paper/live)
sgbot/broker.py      # PaperBroker; LiveBroker stub (NotImplementedError, gate kapalı)
sgbot/run.py         # CLI: download | backtest | wf | holdout | paper | live
tests/                # bkz. bölüm 8
docs/SONUC.md         # worker'ın yazacağı dürüst sonuç raporu
```

## 3. Strateji (yalnız BTCUSDT USDT-M perp)
Veri: `data/futures/um/monthly/klines/BTCUSDT/15m/` 2020-01..2026-11; 1h ve 4h 15m'den türetilir.
Sinyal TF'leri: 15m ve 1h. Tüm göstergeler yalnız **kapanmış** barlardan.

**HTF trend (4h):** UP = EMA50 > EMA200 ve close > EMA50 ve EMA50 > EMA50[3 bar önce]. DOWN = ayna.
Aksi halde işlem yok. 15m sinyalleri ek olarak 1h EMA20 > EMA50 (long) ister.

**Pullback (long; short ayna):** sinyal TF'de son 3 barın birinde `low <= EMA20` ve o barda
`close > EMA50`; tetik barı: `close > önceki high`, `close > open`, `close > EMA20`.
Stop = son 5 barın min low'u − 0.1·ATR14. Stop mesafesi [0.5, 2.5]·ATR dışındaysa sinyal atılır.

**Breakout (long; short ayna):** `close > önceki 20 barın max high'ı` (Donchian20, mevcut bar hariç),
tetik barı aralığı <= 2·ATR14. Stop = giriş − 1.5·ATR14.

**Giriş/çıkış:** giriş sinyal barından sonraki barın **open**'ı. Hedef = +2R, stop = −1R,
zaman çıkışı 48 bar (kapanışta). Aynı barda stop ve hedef değerse **stop önce** sayılır.
Gap'te stop dolumu = min(stop, open) (long). Aynı anda **tek pozisyon**; çakışmada 1h > 15m,
pullback > breakout. Açık pozisyon varken yeni sinyal işleme girmez (ama ML için aday olarak kaydedilir).

**Boyut:** risk = özsermayenin %0.5'i; qty = risk / |giriş − stop|; nominal <= 3x özsermaye, değilse kırp.
**Maliyet:** taker %0.05/yön; slippage %0.02/yön (stop çıkışında %0.05); funding = binance.vision
`fundingRate` gerçek değerleri, eksikse 8 saatte %0.01 **aleyhte**. Tüm sonuçlar net R olarak.
**Lookahead yasağı:** HTF değeri, HTF barının kapanış zamanı <= sinyal barı kapanış zamanı olacak
şekilde `merge_asof` ile; özellikler yalnız sinyal barı kapanışına kadar; scaler/model yalnız train'e fit.

## 4. ML (meta-labeling filtresi)
Örneklem: pozisyon durumundan bağımsız **tüm aday sinyaller** (iki TF, iki setup, iki yön).
**Etiket:** y=1 hedef (+2R) stop'tan (−1R) önce; zaman çıkışında y = (net R > 0). Net R de saklanır.
**Özellikler (~22):** setup, tf, yön; ATR/fiyat; stop mesafesi/ATR; close'un EMA20/50/200'e
uzaklığı/ATR (sinyal TF ve 4h); 4h EMA50 eğimi; ADX14; RSI14; 4/16/96 bar getirisi; kısa/uzun
realize vol oranı; tetik barı gövde/aralık ve fitil oranı; hacim z-skoru(50); taker-buy oranı;
Donchian genişliği/ATR; trend başlangıcından bu yana 4h bar sayısı; saat sin/cos; haftanın günü;
son funding oranı; son 24 saatteki aday sinyal sayısı.
**Model:** `HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200,
min_samples_leaf=40, l2_regularization=1.0)` + sigmoid kalibrasyon. Kıyas: `LogisticRegression(C=0.5)`
(standardize). Hiperparametre taraması **yok**; dev WF'de daha iyi olan tek model seçilir.
**Walk-forward:** dev = 2020-01..2025-11, holdout = 2025-12..2026-11 (**bir kez** dokunulur).
Genişleyen pencere, ilk eğitim 24 ay, her ay yeniden eğit, sonraki ay test. Purge: etiket bitiş
zamanı test başlangıcını aşan train örnekleri atılır. Canlıda da ayda bir yeniden eğitim (aynı kod).
**Eşik:** p >= 0.40 sabit (2R'de başabaş ~0.36). 0.35/0.45 duyarlılığı yalnız dev'de raporlanır.
**Dürüst değerlendirme (aynı OOS aylarında, net R):**
- A: filtresiz strateji; B: ML filtreli;
- C: rastgele giriş — aynı işlem sayısı, HTF trend yönünde, 1.5·ATR stop / 2R / 48 bar, 200 tohum;
- D: rastgele filtre — B'nin attığı oranda rastgele sinyal atma, 200 tohum.
Metrikler: beklenti (R), PF, max DD (R), işlem sayısı, bootstrap %95 GA, yıl-bazlı tablo, maliyet x2 stresi.
Sonuç olumsuzsa `docs/SONUC.md` bunu açıkça yazar; parametre kurcalayıp tekrar deneme **yasak**.

## 5. Çalışma modları
- `backtest` / `wf` / `holdout`: yukarıdaki; holdout komutu çalıştığında `holdout.lock` yazar, ikinci kez reddeder.
- `paper`: her 15m kapanışında kapalı barları çek (`fapi/v1/klines`, URL config'ten; konteynerde
  geo-blok varsa `--replay` ile indirilen veriden bar-bar oynatma). PaperBroker backtest ile **aynı**
  dolum/maliyet kodunu kullanır.
- `live`: `LiveBroker` stub; `live.enabled: false` + `GATE_PASSED` dosyası yoksa başlamaz. Bu planda yazılmaz.
- **Kill switch (fail-closed, her döngüde veri durumundan bağımsız değerlendirilir):** `KILL` dosyası;
  günlük zarar >= 2R; tepe-dip DD >= 8R; son kapalı bar > 2·TF bayat -> yeni giriş yok, açık pozisyonun
  stop/hedefi korunur; ardışık hata >= 5 -> dur (sayaç yalnız 10 ardışık başarılı döngüden sonra sıfırlanır).
  DD/hata durması yalnız elle (`run.py reset`) kalkar.
- **Durum:** tek `state/state.json` (tmp + `os.replace`), `state/trades.csv` ekleme; yol yalnız config'te.
  Yeniden başlatmada açık pozisyon state'ten yüklenir.

## 6. Canlıya geçiş kapısı (hepsi birden)
1. Dev WF OOS: net beklenti >= +0.10R, işlem >= 300, PF >= 1.20, max DD <= 15R, bootstrap alt sınır > 0 (düzey 1−0.05/K; şu an K=7, sonraki deneme /8).
2. Seçilen kol (A veya B) C'nin 95. yüzdeliğini geçer; B seçildiyse D'nin 95. yüzdeliğini de geçer.
3. Maliyet x2 stresinde beklenti >= 0.
4. Holdout (tek atış): net beklenti >= +0.05R, işlem >= 60, max DD <= 10R.
5. Paper: >= 8 hafta ve >= 40 işlem, net beklenti >= 0, backtest-paper sapması <= 0.05R/işlem,
   kill switch testleri yeşil, plansız çökme yok.
6. Canlı önkoşulu (§14.1 sonrası): portföy düzeyinde DD kilidi kodlanmış ve testli olmalı.
7. Sonra canlı: risk %0.25, kaldıraç <= 2x; ilk 30 işlemde DD >= 5R ise dur. Sahip onayı şart.
Kapı geçilmezse bot paper'da kalır; canlı kodu yazılmaz.

## 7. Uygulama adımları (tamamlandı; tarihsel)
1. `git tag arsiv-v1`; bölüm 1 silme/taşıma; yeni `pyproject.toml`, `config.yaml`, `tests.yml`.
2. `data.py`: indir (zip -> csv, checksum, eksik/çift bar kontrolü), cache; `bars.py` resample.
3. `indicators.py` + `strategy.py` (aday sinyaller) + lookahead testi.
4. `costs.py`, `risk.py` (boyut), `backtest.py`; A kolu dev sonuçları.
5. `labels.py`, `features.py`, `ml.py` (WF); `evaluate.py` (A/B/C/D, bootstrap, gate tablosu).
6. `docs/SONUC.md` dev raporu -> **dur, sahibe/karar vericiye raporla**; holdout ancak onayla, bir kez.
7. `state.py`, kill switch, `broker.py` (Paper), `feed.py`, `run.py paper` + `--replay`.
8. Replay ile paper = backtest eşitlik testi; README (kısa, Türkçe kullanım).

## 8. Kabul testleri (`tests/`)
- `test_no_lookahead`: veri t'de kesilince <= t sinyal ve özellikleri bit-bit aynı (>= 50 rastgele t).
- `test_htf_align`: 4h değeri kapanmamış bardan asla gelmez.
- `test_backtest_fills`: sentetik barlarda giriş=sonraki open, aynı barda stop önce, gap dolumu, zaman çıkışı.
- `test_costs`: elle hesaplanan fee+slippage+funding ile net R eşit (1e-9).
- `test_sizing`: risk %0.5, 3x nominal sınırı.
- `test_labels`: triple-barrier bilinen yollarda doğru; `test_wf_purge`: train etiket bitişi < test başlangıcı.
- `test_random_baseline`: sürüklenmesiz rastgele yürüyüşte A ve C beklentisi ~ −maliyet (pozitif değil).
- `test_killswitch`: bayat veri + günlük zarar birlikte -> durur; hata sayacı tek başarıyla sıfırlanmaz; KILL dosyası.
- `test_state`: yazma ortasında çökme simülasyonu -> eski state sağlam; yeniden başlatma pozisyonu geri yükler.
- `test_paper_equals_backtest`: replay paper işlemleri = backtest işlemleri.
- `test_live_disabled`: gate dosyası yokken `live` reddedilir; `test_holdout_once`: ikinci çalıştırma reddedilir.
- Boyut: `sgbot/` <= 2500 satır; tüm testler CI'da < 10 dk. (Fable 2026-12-04: gerçek replay = backtest eşitlik testleri kısaltılmaz; hiçbir test silinmez/gevşetilmez.)

## 9. v2 — ön-kayıtlı TEK deneme (2026-12-03, v1 dev sonucu: A -0.27R, B -0.20R, maliyetsiz ~+0.01R)
Teşhis: v1'de stop mesafesi küçük, gidiş-dönüş maliyet ~0.3R; kısa ufukta brüt kenar yok.
v2 yalnız yapısal değişiklik içerir, sonuç görüldükten sonra **hiçbir parametre değişmez, v3 yok**:
- Sinyal kuralları (4h trend, pullback, breakout; 15m ve 1h) **aynı**.
- Stop mesafesi = max(v1 yapısal mesafe, 2.0·ATR14(**1h**)) — 15m sinyalleri için de 1h ATR. Üst kırpma kalkar.
- Maliyet filtresi: gidiş-dönüş (fee+slippage) / stop mesafesi > 0.15R ise sinyal atılır.
- Hedef +2R aynı; zaman çıkışı 96 **saat** (1h: 96 bar, 15m: 384 bar). Tek pozisyon, risk %0.5 aynı.
- ML aynı (özellikler, logreg vs HGB, eşik 0.40, aylık WF, purge yeni etiket ufkuna göre).
- Rapor: A/B/C/D + maliyetsiz + maliyet x2 + **TF bazlı (15m / 1h) ayrı tablo**; C kolu da aynı stop kuralıyla.
- Karar: bölüm 6 madde 1-3 geçerse dur ve raporla (holdout onayla, bir kez). Geçmezse holdout'a
  **dokunulmaz**, "kenar yok" sonucu SONUC.md'ye yazılır ve proje paper-only olarak tamamlanır.
Her iki durumda adım 7-8 (state, kill switch, PaperBroker, feed, `paper --replay`, aylık yeniden
eğitim, live stub kilitli, README) yapılır; paper v2 config + B filtresiyle çalışır, canlı kilitli kalır.
`docs/arsiv/trial_registry.csv`'ye v1 ve v2 satırı eklenir.

## 10. v3 ön-kayıtlı deneme (2026-12-04, sonuç görülmeden sabitlendi)

Gerekçe: `docs/TESHIS.md` — XAU/SPX'te adayların çoğu maliyet/stop > 0.15R filtresine takılıyor (medyan maliyet 0.454R / 0.580R).

Tek kural değişikliği (v2 üzerine, `config_v3.yaml`):
- stop mesafesi = max(yapısal, 2.0*ATR14(1h), gidiş-dönüş maliyet% / 0.10)  → maliyet tanım gereği <= 0.10R.
- 0.15R maliyet filtresi kaldırılır.
- Hedef 2R aynı. Zaman çıkışı = 96 saat * (yeni_stop / v2_stop)^2, üst sınır 240 saat (10 gün).
- Sinyaller, özellikler, ML (logreg/hgb seçimi aynı yöntem), eşik 0.40, tek pozisyon kuralı, maliyetler (XAU taker %0.1) aynı.

Değerlendirme: yalnız dev, tek koşu, enstrüman başına A/B/C/D, aynı kapı (madde 1-3). Holdout'a dokunulmaz.
Geçmezse v3 reddedilir; 0.08/0.12 gibi varyantlar denenmez. SPX/OIL'de WF yok (veri kısa), arm A "yetersiz veri" etiketiyle raporlanır.
Ön beklenti (ölçülmedi, danışman): maliyet sürtünmesini çözer, kenar üretmesi beklenmez; XAU maliyetsiz de negatifti.
Duyarlılık (karar metriği değil): XAU pullback girişlerinde maker ücreti, limit fiyatı en az bir tick geçilirse dolum; ayrı etiketli raporlanır.

## 11. Yöntem kararları (Fable denetimi, 2026-12-04)

1. Günlük zarar kilidi gün değişince sıfırlanır (önceden kalıcıydı: risk.py).
2. (Sahip kararı 2026-12-04: yalnız Binance USDⓈ-M futures, spot yok.) XAU = XAUUSDT perp; taker %0.05, kayma BTC'nin 2 katı (varsayım). PAXG/spot hiçbir amaçla kullanılmaz.
3. Tek küresel takvim: dev <= 2025-11, 2025-12 sonrası her enstrümanda holdout. Dev verisi yalnız BTCUSDT'de vardır. XAUUSDT (2025-12'den), SPYUSDT ve CLUSDT (2026-04'ten) için dev yoktur: kapı kararı verilmez, parametre/kural seçimi için bu veriye bakılmaz; yalnız ileri paper (ML shadow, kaynak BTC).
4. WF'de model önceden sabit: logreg (OOS'ta model seçimi yok). Kapı GA düzeyi 1-0.05/K, K = kayıtlı deneme sayısı; en çok K=5, sonrası yalnız ileri paper kanıt sayılır.
5. v3 reddedildi (stop maliyeti izliyordu; XAU'da çıkışların çoğu zaman çıkışı). Sonraki denemelerde stop yalnız yapısal.

## 12. v4 ön-kayıtlı deneme (2026-12-04, sonuç görülmeden; Fable metni)

Gerekçe: v1-v3 trend-devam girişiydi. Ortogonal ilke: destek/dirençte başarısız kırılım (Wyckoff spring/upthrust).
- Seviye: önceki UTC gününün high/low'u (PDH/PDL), kapalı 15m barlardan.
- Bağlam: 4h trend tanımı aynı. UP -> yalnız PDL long; DOWN -> yalnız PDH short (spot'ta yok).
- Tetik (15m ve 1h, kapalı bar; long, short ayna): son 3 barın min low'u < PDL, tetik barında close > PDL ve close > open. Gün başına, seviye başına, TF başına ilk tetik.
- Giriş: sonraki 15m open. Stop = süpürme dibi - 0.1*ATR14; taban yok. Gidiş-dönüş maliyet/stop > 0.15R ise atla.
- Hedef 2R, zaman çıkışı 96 saat, tek pozisyon, 1h > 15m.
- Maliyetler, özellikler, eşik 0.40, aylık WF ve purge aynı; model logreg.
- Değerlendirme: yalnız BTCUSDT dev (WF OOS 2022-01..2025-11), tek koşu, A/B/C/D (C: aynı trend yönünde rastgele giriş, aynı stop dağılımı); kapı madde 1-3 aynen (n >= 300 gevşetilmez; n < 300 = FAIL), GA %98.75 (K=4). XAU/SPX/OIL'de v4 aynı kuralla yalnız ileri paper'da izlenir, kanıt sayılmaz.
- Varyant yok; holdout'a dokunulmaz. Ön beklenti: geçme olasılığı düşük; ölçülmedi.
Paper v2 ile altyapı doğrulaması olarak sürer.

## 13. Paper etiketi ve canlı öncesi şart (Fable, futures-only sonrası)
- GitHub runner'larından fapi 451: dört enstrüman da binance.vision günlük dump ile beslenir = "yaklaşık 1 gün gecikmeli deterministik simülasyon". Bayatlık sınırı 54 saat; `live: 6` yalnız fapi açılırsa.
- Bu düzende backtest-paper sapması tanım gereği ~0'dır, icra gerçekçiliğini ölçmez: canlı öncesi gerçek zamanlı kotasyonla ayrı gölge aşaması şart.
- PAXG dönemine ait paper state arşivlenir; XAUUSDT temiz state ile başlar.

## 14. İleri paper kanıt protokolü (ön-kayıt, Fable, 2026-12-04)

- İki defter, 2026-12-01'den, dört enstrüman, parametre dondurulmuş: D1 = `config_v2` (şimdiki), D2 = `config_v4` (ayrı `state_v4/`, ayrı `models_v4/`). `paper.yml` ikisini sırayla koşar.
- ML: BTC'de logreg filtre (eşik 0.40, aylık yeniden eğitim); XAU/SPX/OIL'de arm A, BTC modeliyle gölge skor.
- Tek değerlendirme, defter başına havuzlanmış: kapalı işlem >= 300 ve süre >= 26 hafta dolunca bir kez. Ara bakış karar değildir; yalnız kill-switch çalışır.
- Geçme (hepsi): net beklenti >= +0.10R, PF >= 1.20, maliyet x2 beklenti >= 0, bootstrap GA alt sınırı > 0 (%97.5 düzeyi, iki defter).
- Geçerse canlı açılmaz: K=5 aynı kuralın dev doğrulamasına harcanır, sonra tek atış holdout, sonra §13 gerçek zamanlı gölge aşaması.
- Geçmezse veya n dolmazsa paper aynen sürer, proje kapanmaz, parametre değişmez. (Dev'de v2 BTC ayda ~9-13 işlem üretti; 300 işlem büyük olasılıkla 1.5 yıldan uzun sürer.)
- K=5 şimdi harcanmaz: tek aday fikir ("yalnız 1h") v2/v4 sonuçlarından sonra görüldüğü için veri gözetlemesidir.

## 14.1 Defter sürüm 2 (ön-kayıt, 2026-12-04; §14'ün yerine geçer; Fable metni)

- Gerekçe ileri sonuç değil, dev ölçümü ve kod denetimidir. Sürüm 1 state'i arşivlenir; D1 (`config_v2`) ve D2 (`config_v4`) 2026-12-01'den deterministik yeniden oynatılır.
- Kanıt defterinde DD ve günlük zarar kilidi yoktur (backtest'te de yok); yalnız KILL, feed ve stale durdurur. Kilitler testte ve canlı önkoşulunda kalır.
- Funding: `[t_in, t_out)` içindeki gerçek kayıtların toplamı. İşlem satırı funding hariç R ve `funding_final=false` ile yazılır; kesin funding değerlendirme komutunda aylık dosyadan hesaplanır. `trades.csv` yalnız eklemelidir.
- Model: `fund` özelliği çıkarılır. v2 dev satırı korunur; yeni satır registry'ye eklenir, K'ya sayılmaz.
- Dev denemeleri için GA düzeyi 1−0.05/7; sonraki deneme /8.
- Ek kollar (BTC'de eşli A/B, ileri rastgele C) ayrı state'te, portföy tavanı dışında, karara girmez.
- Değerlendirme: defter başına havuzlanmış, kilitli tek komut. Bakışlar kapalı işlem n = 300, 600, 1000, 1500; ilk bakış ayrıca ≥ 26 hafta. Başka bakış karar değildir.
- Geçme (bir bakışta hepsi): net beklenti ≥ +0.10R; PF ≥ 1.20; maliyet×2 beklenti ≥ 0; aylık blok bootstrap (10000) tek yönlü alt sınır > 0, düzey 1−0.00625 (0.05 / 2 defter × 4 bakış; tek yönlü; yararsızlık durdurması yok).
- Güç (yaklaşık, normal yaklaşım, σ=1.387; simüle edilmedi):

| n | geçmek için gereken en düşük ortalama | güç, gerçek +0.10R | güç, gerçek +0.20R |
|--|--|--|--|
| 300 | +0.20R | %11 | %50 |
| 600 | +0.14R | %23 | %85 |
| 1000 | +0.11R | %41 | %98 |
| 1500 | +0.10R | %61 | ≈%100 |

- Geçerse canlı açılmaz: sonraki dev denemesi, tek atış holdout ve §13 gölge aşaması gerekir.
- n=1500'de geçmezse sonuç "kenar kanıtlanmadı" olarak kesinleşir. Paper kapanmaz; yeni kural ancak yeni defter sürümü ve ön-kayıtla girer.
- Parametre değişmez.

## 14.2 Uygulama netleştirmeleri (2026-12-04, ileri sonuç görülmeden)

- Bakış L, çıkış zamanına göre ilk L işlemle değerlendirilir; yalnız ortak funding kesimine (enstrümanların son funding kaydı ve son işlenen barının en küçüğü) kadar çıkan işlemler sayılır. Ulaşılmış tüm bakışlar sırayla raporlanır ve kaydedilir; karar ilk GEÇTİ bakışıdır. 26 hafta her bakışa ön şarttır ve ortak kesime göre ölçülür. Her bakış sonucu `<state_dir>/bakis_log.jsonl` dosyasına yalnız eklenerek yazılır; aynı bakış farklı örneklem/sonuçla yeniden hesaplanırsa komut hata verir. Komut: `python -m sgbot.run evaluate --config <cfg>`.
- Teknik hata durdurması (ardışık hata) kanıt defterinde de kalır ama kalıcı değildir: stale gibi sonraki başarılı koşuda kalkar; 3 ardışık hata işi kırmızı yapar.
- Ek kollar (`state_arms/`, yalnız BTC, D1 ayarları): A = ML yok, B = ML, C = adaylara sabit tohumlu deterministik rastgele filtre, tutma oranı %50. Karara girmez.
- XAU/SPX/OIL kendi modeli: o enstrümanın ≥ 24 ay verisi olunca (XAU en erken 2027-12, SPX/OIL en erken 2028-04) ve yalnız yeni defter sürümü + ön-kayıtla. O zamana kadar BTC kaynaklı gölge model.
- Bilinen, belgeli paper–replay ayrışma kaynakları (karar kuralını etkilemez; replay denetimi kırmızıyla gösterir): stale durdurması duvar saatine bağlıdır; aylık model eğitim etiketi o an yayımlanmış funding'e bağlıdır (ölçüm: 4271 etiketten 1); gölge skor (`ml_score`, `model_ver`) diskteki BTC modeline bağlıdır, işlemleri etkilemez.
