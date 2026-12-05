# 55 kurulum: tekrar ne kadar, hangileri birleşir?

Tarih: 28.11.2026. Yalnız inceleme; kod, ayar ve sunucu değişmedi.

## 1. Kısa cevap

- **Fikir doğru, ama aileleri isme göre değil, "aynı mumda mı sinyal veriyorlar" ölçüsüne göre kurmak gerekiyor.** Ölçünce isim aileleri tutmadı:
  - T1, T1-GERI3 ve T1-SEVIYE aynı adı taşıyor ama çoğunlukla **farklı mumlarda** sinyal veriyor (T1 ile T1-SEVIYE: %0 aynı mum).
  - T1-GERI3'ün gerçek ikizi **H2-MINI**. H2-MINI sinyallerinin %68'i T1-GERI3 ile aynı mumda; ikisi birlikte çıktığında stop ve sonuç %100 aynı.
- **Önerim: 8 birleştirme, 55 → 47 kurulum, 162 → 138 kol.** Hepsi ya gerçek kopya ya da zaten tek dedektörün iki hali (bölüm 4).
- **Tetik türünü ML1'e yeni girdi olarak eklemeyi şimdi önermiyorum.** İki neden:
  1. ML1 zaten 55 kurulumu ayrı görmüyor; yalnız 18 "fikir grubu" görüyor. T1, T1-GERI3 ve T1-SEVIYE bugün de model için tek işaret (PULLBACK_1LEG). Yani öneri girdi azaltmaz, **artırır**.
  2. 200 satır 63 girdiye zaten az (girdi başına 3 satır). Tetik başına düşen satır 0-3 olur; model bundan bir şey öğrenemez.
  - Bunun yerine tetik türü **kayıtta etiket olarak** kalsın. Hangi tetiğin işe yaradığına, veri birikince karne ile karar verilir (bölüm 8, kural K2). Böylece hiçbir bilgi kaybolmaz.
- **Beklentiyi doğru koymak gerek:** birleştirme işlem sayısını değiştirmez. "Aynı olay = tek giriş" kuralı kurulum adına bakmıyor; geçmiş veride olay sayısı her seçenekte aynı (178.859). Kazanç sadeliktir: daha az ad, daha temiz karne.
- **Asıl tekrar başka yerde.** Bir olayda ortalama 6,2 kurulum birden sinyal veriyor ve bunun büyük kısmı geniş gösterge kurulumlarından (IN1-BOLL, IN1-VWAP, IN1-HIZLIMA, IN1-BOLLKIR) geliyor. 8 birleştirme bu sayıyı 6,2'den 6,0'a indirir. Ad ailelerini birleştirmek (T1, H2, B1, S1) 6,1'e indirir.
- **Ne zaman:** dondurma sürerken motoru değiştirmeyin. Beklemek bir şey kaybettirmez, çünkü her kayıtta kurulum adı duruyor; eski satırlar sonradan aynı haritayla yeniden adlandırılabilir. Şimdi yalnız haritayı ve kuralları yazıya geçirin (bölüm 8).

## 2. Veri ve yöntem

- Kurallar koddan okundu: `src/trader_engine/strategies/arms/` ve `src/trader_core/signals.py`.
- Çakışma, çevrimdışı aday tablosundan ölçüldü (`scratchpad/env_work/sk_*.parquet`): 25 enstrüman, 2021-02 ... 2026-04, yalnız 1s/4s/1g, bugünkü 55 kurulum, 1.559.753 aday. Adayların %78'i 1 saatlik.
- **"Aynı mum %"**: A kurulumunun adaylarının yüzde kaçında, aynı enstrüman, aynı yön, aynı zaman dilimi ve **aynı mumda** B kurulumu da sinyal vermiş. Yön önemlidir: küçük kurulum büyüğün içinde %100 olabilir, tersi %13 olur.
- "Ort. R" basitleştirilmiş simülasyondan gelir (masraf dahil). Mutlak seviyeye güvenilmez; yalnız karşılaştırma içindir.
- Sınırlar:
  - Tablo 26.11'de üretildi; 27.11'deki stop tabanı değişikliğini içermez. Hangi mumda sinyal çıktığını bu değişiklik etkilemez.
  - Kurulumlar kısmen bu geçmişe bakılarak seçildi; R değerleri iyimserdir.
  - "Yaklaşık 20 gerçek etiketli satır" ve "200 satır" rakamlarını ben doğrulamadım (sunucudaki dosyalar bende yok); görevde verildiği gibi aldım.
- Hesap dosyaları: `scratchpad/kurulum_birlesme/ortusme.py`, `aile.py`, `olay.py`; sonuç `ortusme.csv`.

Önceki raporlarla uyum: htf_test ve coin50 raporları ham kurulumların hafif eksi olduğunu söylüyordu. Bu tabloda da 55 kurulumun **hepsinin** ham ortalaması eksi (-0,010 ile -0,177 R arası). Yani "birleştirince kanıtlanmış bir avantajı kaybederiz" diyebileceğimiz tek bir kurulum yok; ama "kaybetmeyiz" de kanıtlı değil.

## 3. 55 kurulum, tek tek

Hepsi için geçerli olanlar:

- **Yön:** 55 kurulumun hepsi iki yönlüdür (long ve short). Short, long kuralının fiyat aynasıdır. Tablolarda long hali yazılıdır.
- **Giriş fiyatı:** her zaman tetik mumunun kapanışı.
- **Çıkış kipleri:**
  - *İz süren*: hedef yok; stop fiyatın arkasından gelir, rejim bozulunca çıkılır.
  - *Hedef*: yazılı hedef + 48 mum zaman stopu.
  - *Hedef + kural*: hedefe ek olarak gösterge tersine dönünce çıkılır.
- "Çakışma" sütunundaki yüzde, o satırdaki kurulumun adaylarının kaçının diğer kurulumla aynı mumda olduğudur.

### 3.1 Temel price action (12)

| Kurulum | Ne arar | Giriş tetiği | Stop | Çıkış | En çok çakıştığı (aynı mum %) | Neden çakışıyor |
|---|---|---|---|---|---|---|
| T1 | Trendde ortalamaya (EMA) geri çekilme | Mum EMA'ya değer, üstünde gövdeli yükselişle kapanır | Son 5 mumun dibi - 0,3 ATR | İz süren | IN1-FIYATMA %41, IN1-VWAP %36, T1-GERI3 %26 | Aynı mum: ortalamanın üstüne kapanış |
| T1-GERI3 | Trendde üç düşen tepeli kısa geri çekilme | Üç düşen tepe, sonra son tepenin üstüne kapanış | Son 4 mumun dibi | İz süren | **H2-MINI %56**, IN1-VWAP %28, T1 %9 | H2-MINI ile aynı tetik, aynı stop |
| T1-SEVIYE | Trendde kırılmış eski dirence ilk dönüş | Seviyeye değip üstünde yükselişle kapanış | Son 2 mumun dibi | İz süren | GF1-RETEST %29, IN1-HACIM %24, T1 %0 | Aslında bir "kırılım sonrası geri test" |
| H2 | Trendde iki bacaklı geri çekilme | İkinci bacak biter, kapanış önceki mumun tepesini aşar | Geri çekilmenin dibi - 0,3 ATR | İz süren | T1-GERI3 %42, H2-MINI %41 | Aynı fikir, kısmen aynı mum |
| H2-MINI | Trendde üç düşen tepeden çizilen kısa çizginin kırılımı | Kapanış kısa çizgiyi aşar; EMA20 yukarı | Son 4 mumun dibi | İz süren | **T1-GERI3 %68**, H2 %11 | T1-GERI3 ile aynı tetik, aynı stop |
| TF1 | Trend yönünde yeni zirve kırılımı | Kapanış son 50 mumun en yüksek kapanışını 0,2 ATR aşar | Kırılan seviye - 1 ATR | İz süren | IN1-BOLLKIR %49, GF1-YATAY %34 | Aynı mum: yukarı kırılım |
| B1 | Seviye kırılır, sonra seviyeye geri test | Kırılımdan sonra 10 mum içinde seviyeye dönüp üstünde kapanış | Kırılımdan beri en düşük - 0,3 ATR | Hedef (2R) | **B1-BOLGE %78**, GF1-RETEST %42, T1-SEVIYE %31 | B1-BOLGE aynı kırılımın gevşek hali |
| B1-BOLGE | B1 ile aynı; seviye yerine 1 ATR'lik bölge | Bölgeye dönüp bölge dibinin üstünde yükseliş kapanışı | Kırılımdan beri en düşük (tamponsuz) | Hedef (2R) | **B1 %61**, GF1-RETEST %32 | Aynı kırılım, aynı geri test |
| S1 | Dar kutudan (sıkışma) çıkış | Kapanış 8 mumluk kutunun üstünü gövdeli aşar | Kutu dibi - 0,2 ATR | İz süren | MF1-ICCUBUK %38, IN1-BOLLKIR %28, S1-OLCULU %13 | İç mum kutunun parçası |
| S1-OLCULU | S1'in aynısı, ölçülü hedefli | S1 ile aynı mum | S1 ile aynı | **Hedef** (kutu dibi + direk boyu) | **S1 %100**, GF1-BAYRAK %52 | Giriş S1'in kendisi; yalnız çıkış farklı |
| F1 | Dip seviyesinin altına sarkıp geri dönen sahte kırılım | Süpürme sonrası seviyenin üstüne yükseliş kapanışı | Süpürme dibi - 0,2 ATR | Hedef (son 20 mumun tepesi) | IN1-BOLL %37, GF1-KANAL %31, PA2-ONCEKI %27 | Aynı mum: dipten dönüş |
| R1 | Yatay bandın alt kenarından ret | Alt kenar bölgesinde uzun alt fitilli mum | Mumun dibi - 0,3 ATR | Hedef (bandın %75'i) | IN1-BOLL %49, GF1-KANAL %13 | Aynı mum: bant dibinden dönüş |

### 3.2 GF1 grafik formasyonları (13)

| Kurulum | Ne arar | Giriş tetiği | Stop | Çıkış | En çok çakıştığı (aynı mum %) | Neden çakışıyor |
|---|---|---|---|---|---|---|
| GF1-YATAY | İki yakın tepeden oluşan direncin ilk kırılımı | Kapanış direnci ilk kez aşar | Direnç ya da mum dibi (düşük olan) | Hedef (direnç + yükseklik) | IN1-BOLLKIR %57, IN1-HACIM %44, GF1-KUPA %6 | Aynı mum: yukarı kırılım |
| GF1-KUPA | Fincan-kulp; kenarın kırılımı | GF1-YATAY kırılımı + fincan derin, kulp sığ | Kulp dibi | Hedef (kenar + derinlik) | **GF1-YATAY %87**, GF1-BAYRAK %65 | Kodda YATAY kırılımının alt kümesi |
| GF1-RETEST | Kırılmış yatay dirence ilk dönüş | Seviyeye değip üstünde yükseliş kapanışı | Seviye ya da mum dibi | Hedef (seviye + yükseklik) | T1-SEVIYE %36, IN1-HACIM %19, B1 %12 | Aynı fikir: geri test |
| GF1-IKILI | İkili dip, boyun kırılımı | Kapanış boynu ilk kez aşar | Diplerin düşüğü | Hedef (boyun + yükseklik) | IN1-BOLLKIR %46, **GF1-UCLU %30** | Üçlü dibin son iki dibi de ikili diptir |
| GF1-UCLU | Üçlü dip, boyun kırılımı | Kapanış boynu ilk kez aşar | Diplerin en düşüğü | Hedef (boyun + yükseklik) | IN1-BOLLKIR %56, **GF1-IKILI %44** | Aynı şekil, bir dip fazla |
| GF1-OBO | Ters omuz baş omuz | Kapanış boyun çizgisini aşar | Başın dibi | Hedef (boyun + derinlik) | IN1-BOLLKIR %46, GF1-UCGEN %35 | 5 yılda yalnız 125 aday: fiilen çok seyrek |
| GF1-BAYRAK | Sert yükseliş sonrası sığ bayrak kırılımı | Kapanış bayrağın tepesini aşar | Bayrak dibi | Hedef (seviye + direk) | IN1-HACIM %28, IN1-BOLLKIR %28, GF1-FLAMA %0 | FLAMA ile aynı kod, tek fark "daralıyor mu" |
| GF1-FLAMA | Bayrağın daralan hali | Aynı; düzeltme daralıyorsa | Aynı | Aynı | MF1-ICCUBUK %27, GF1-YATAY %26 | 842 aday; BAYRAK'ın %2'si kadar |
| GF1-KAMA | Düşen kama, üst çizgi kırılımı | Kapanış düşen üst çizgiyi ilk kez aşar; çizgiler yakınsıyor | Son pivot dip | Hedef (kamanın başındaki tepe) | IN1-HIZLIMA %25, GF1-TREND %0 | TREND ile aynı kod, tek fark "yakınsıyor mu" |
| GF1-TREND | Düşen kanal, üst çizgi kırılımı | Aynı; çizgiler yakınsamıyor | Son pivot dip | Hedef (2R) | IN1-BOLLKIR %24, IN1-FIYATMA %23 | KAMA'nın öteki yarısı |
| GF1-UCGEN | Yükselen ya da simetrik üçgen kırılımı | Kapanış üst çizgiyi ilk kez aşar | Son pivot dip | Hedef (çizgi + genişlik) | IN1-BOLLKIR %28, IN1-HIZLIMA %22 | Kendi ailesinde çakışma yok |
| GF1-KANAL | Yatay kanalın dibinden dönüş | Kanal dibine değip üstünde yükseliş kapanışı | Kanal dibi ya da mum dibi | Hedef (kanal tepesi) | IN1-BOLL %50, GF1-SAHTE %27 | Aynı mum: dipten dönüş |
| GF1-SAHTE | İkili dip seviyesinin altına 1-3 mum sarkıp geri dönüş | Seviyenin üstüne geri kapanış | Sarkmanın dibi | Hedef (2R) | IN1-BOLL %60, **GF1-KANAL %57**, PA2-ONCEKI %35 | KANAL ile aynı iki dibi kullanır |

### 3.3 MF1 mum formasyonları (8)

Hepsinde stop mumun (ya da iki mumun) dibi, çıkış "hedef (2R) + 48 mum".

| Kurulum | Ne arar | Giriş tetiği | Stop | En çok çakıştığı (aynı mum %) | Neden çakışıyor |
|---|---|---|---|---|---|
| MF1-PINBAR | Dipte uzun alt fitilli mum | Pin bar kapanışı | Mum dibi | **IN1-BOLL %70** | Aynı mum, aynı stop; yalnız hedef farklı |
| MF1-CIMBIZ | Dipte iki mumun dibi aynı | İkinci mum yukarı kapanır | İki mumun dibi | IN1-BOLL %48, MF1-DELICI %22 | Dipten dönüş mumu |
| MF1-DELICI | Düşüş mumunun ortasını geçen yükseliş mumu | Delici mum kapanışı | İki mumun dibi | IN1-BOLL %52, MF1-CIMBIZ %28 | Dipten dönüş mumu |
| MF1-HARAMI | Büyük düşüş mumunun içinde küçük yükseliş mumu | Harami kapanışı | İki mumun dibi | IN1-BOLL %48, MF1-CIMBIZ %21 | Dipten dönüş mumu |
| MF1-YUTAN | Düşüş mumunu yutan yükseliş mumu | Yutan mum kapanışı | Mum dibi | IN1-VWAP %33, IN1-BOLL %25 | Güçlü yükseliş mumu |
| MF1-DISBAR | Önceki mumu iki yönde aşan, tepesinin üstünde kapanan mum | Dış bar kapanışı | Mum dibi | IN1-VWAP %38, MF1-YUTAN %31 | Yutan ile yakın şekil |
| MF1-ICCUBUK | İç mumdan sonra ana mumun tepesinin kırılımı | Kapanış ana mumun tepesini aşar | Ana mumun dibi | IN1-VWAP %22, IN1-HIZLIMA %19 | 81.504 aday: çok geniş |
| MF1-ICSAHTE | İç mumun aşağı sahte kırılımı | Ana mumun dibi süpürülür, yukarı kapanış | Mum dibi | IN1-BOLL %21, MF1-DISBAR %18 | Düşük çakışma |

### 3.4 IN1 göstergeler (17)

| Kurulum | Ne arar | Giriş tetiği | Stop | Çıkış | En çok çakıştığı (aynı mum %) | Neden çakışıyor |
|---|---|---|---|---|---|---|
| IN1-RSI | Yükseliş trendinde RSI 30'un altına iniş | RSI 30'u aşağı keser; SMA50 > SMA200 | Son 10 mumun dibi | Hedef 2R + kural (RSI > 70) | **IN1-BOLL %70**; 3 mum içinde IN1-RSIDONUS %80 | RSIDONUS aynı olayın bir sonraki adımı |
| IN1-RSIDONUS | RSI'nin 30'un üstüne geri dönüşü | RSI 30'u yukarı keser | Son 10 mumun dibi | Hedef 2R + kural (RSI > 70) | IN1-BOLL %46 | IN1-RSI ile aynı gösterge, aynı stop, aynı çıkış |
| IN1-RSI2 | Uzun trend içinde çok kısa vadeli aşırı satış | RSI(2) < 15 ve fiyat SMA200 üstünde | 2 ATR | Hedef 2R + kural (RSI2 > 85) | IN1-BOLL %13 | **Ayrı**: en yüksek çakışma %13 |
| IN1-STOK | Stokastik dipte yukarı kesişim | K, D'yi 20 altında yukarı keser; fiyat SMA50 üstünde | Son 10 mumun dibi | Hedef 2R + kural (K > 80) | IN1-FIYATMA %27, IN1-BOLL %24 | Aynı mumda düşük; 3 mum içinde IN1-RSI2 %64 |
| IN1-UYUMSUZ | Fiyat alt dip, RSI üst dip (uyumsuzluk) | İkinci dipten 2 mum sonra tepesinin üstüne kapanış | İkinci dip | Hedef (iki dip arası tepe) | IN1-HIZLIMA %22, IN1-MACD %21 | Dönüşün ilk mumu |
| IN1-BOLL | Alt Bollinger bandından dönüş | Mum alt banda değer, dibinin üstünde kapanır | Mum dibi | Hedef (orta bant) + kural | IN1-RSI2 %11 | 158.603 aday: çok geniş; 14 kurulumun birinci eşi |
| IN1-BOLLKIR | Üst Bollinger bandının kırılımı | Kapanış üst bandı aşar; MACD sinyalin üstünde | Orta bant | Hedef 2R + kural (orta bandın altı) | IN1-HACIM %32, GF1-YATAY %26 | Kırılım kurulumlarının ortak eşi |
| IN1-HACIM | Hacimli 20 mum zirve kırılımı | Hacim ortalamanın 2 katı, kapanış 20 mum tepesini aşar | Mum dibi | Hedef 2R | **IN1-BOLLKIR %52**, GF1-BAYRAK %34 | Aynı mum: kırılım |
| IN1-HIZLIMA | Hızlı ortalama kesişimi | EMA4, EMA9'u yukarı keser | 2 ATR | Hedef 2R + kural (EMA4 < EMA9) | IN1-VWAP %36, IN1-MACD %22 | Aynı dönüşün ilk mumları |
| IN1-MACD | MACD kesişimi | MACD sinyal çizgisini yukarı keser | 2 ATR | Hedef 2R + kural (MACD < sinyal) | IN1-HIZLIMA %29 | 3 mum içinde HIZLIMA %76 |
| IN1-FIYATMA | Fiyatın SMA50 üstüne geçişi | Kapanış SMA50'yi yukarı keser | 2 ATR | Hedef 2R + kural (kapanış < SMA50) | IN1-VWAP %26, IN1-HIZLIMA %23 | Aynı dönüş, farklı ölçü |
| IN1-KUMO | Ichimoku bulutunun üstüne çıkış | Kapanış bulutun üst kenarını aşar | Kijun ya da bulut dibi | Hedef 2R + kural (kapanış < Kijun) | IN1-FIYATMA %28 | Orta vadeli ortalama geçişi |
| IN1-TK | Tenkan-Kijun kesişimi, bulut üstünde | Tenkan Kijun'u yukarı keser | Kijun | Hedef 2R + kural | IN1-BOLLKIR %23, IN1-KUMO %18 | Düşük çakışma |
| IN1-MAKESISIM | Altın kesişim | SMA50, SMA200'ü yukarı keser | 2 ATR | Hedef 2R + kural (SMA50 < SMA200) | IN1-VWAP %8 | **Ayrı**: en yüksek %8 |
| IN1-VWAP | Günlük VWAP üstüne geçiş (yalnız 1s) | Kapanış VWAP'ı yukarı keser | 2 ATR | Hedef 2R + kural (kapanış < VWAP) | IN1-HIZLIMA %24 | 160.964 aday: çok geniş; 1 saatlikte her şeyin eşi |
| IN1-MAGERI | Trendde EMA20'ye ilk dokunuş | Mum EMA20'ye değer, üstünde yükselişle kapanır | Mum dibi | Hedef 2R | IN1-VWAP %21, T1 %0 | T1 ile aynı fikir ama farklı mum |
| IN1-FIBO | %50 düzeltmeye ilk dönüş | Mum %50'ye değer, %61,8 üstünde yükseliş kapanışı | %78,6 seviyesi | Hedef (önceki tepe) | IN1-VWAP %16 | **Ayrı**: düşük çakışma |

### 3.5 PA2 fiyat bölgeleri (5)

| Kurulum | Ne arar | Giriş tetiği | Stop | Çıkış | En çok çakıştığı (aynı mum %) | Neden çakışıyor |
|---|---|---|---|---|---|---|
| PA2-BOLGE | Güçlü yükseliş öncesi dar mumların talep bölgesine ilk dönüş | Bölgeye değen yükseliş mumu | Bölge dibi | Hedef (3R) | IN1-BOLL %20 | **Ayrı** |
| PA2-EMIRBLOK | Güçlü yükseliş öncesi son düşüş mumuna (emir bloğu) ilk dönüş | Bloğa değen yükseliş mumu | Blok dibi | Hedef (son tepe ya da 2R) | IN1-BOLL %17, PA2-BOLGE %11 | **Ayrı**; yalnız 688 aday |
| PA2-FVG | Üç mumluk boşluğa (değer boşluğu) ilk dönüş | Boşluğun alt kenarına değen yükseliş mumu | Boşluk öncesi mumun dibi | Hedef (son tepe ya da 2R) | IN1-BOLLKIR %8 | **Ayrı**: en yüksek %8 |
| PA2-ONCEKI | Önceki gün (1s) / hafta (4s) dibinin süpürülmesi | Dip aşağı geçilir, üstüne yükseliş kapanışı | Süpürme dibi | Hedef (önceki dönemin ortası ya da 2R) | **IN1-BOLL %60**, GF1-KANAL %29, F1 %12 | Aynı mum: dipten dönüş |
| PA2-TCIZGI | Yükselen trend çizgisine dokunuş | Çizgiye değip üstünde yükseliş kapanışı | 1 ATR | Hedef (2,5R) | IN1-VWAP %22, IN1-BOLL %19 | Düşük çakışma |

## 4. Önerilen aileler

### 4.1 Ölçülen iki farklı durum

- **Kopya:** iki kurulum aynı mumda sinyal veriyor. Birleştirmek gerçek tekrarı siler.
- **Akraba:** fikir aynı ama mumlar farklı. Birleştirmek yalnız ad sayısını azaltır.

Sizin iki örneğiniz için ölçüm:

| Çift | A'nın B ile aynı mumda olan payı | B'nin A ile aynı mumda olan payı | Sonuç |
|---|---|---|---|
| T1 - T1-GERI3 | %26 | %9 | Akraba, zayıf |
| T1 - T1-SEVIYE | %0 | %0 | Ayrı fikir |
| T1-GERI3 - T1-SEVIYE | %0 | %1 | Ayrı fikir |
| H2 - H2-MINI | %41 | %11 | Akraba |
| **T1-GERI3 - H2-MINI** | **%56** | **%68** | **Kopya**: birlikte çıktıklarında stop ve sonuç %100 aynı (25.741 mum) |

T1 + T1-GERI3 + T1-SEVIYE birleşirse aday satırı yalnız %6 azalır. T1-GERI3 + H2-MINI + H2 birleşirse %32 azalır.

### 4.2 Önerilen 8 birleştirme (A paketi)

| # | Yeni tek kurulum | Üyeler | Aynı mum % | Gerekçe | Tetik etiketi |
|---|---|---|---|---|---|
| 1 | T1-GERI3 ("üç düşen tepe") | T1-GERI3 + H2-MINI | %56 / %68 | Aynı üç-tepe tetiği, aynı stop, aynı çıkış. Fark: H2-MINI ek olarak EMA20 eğimi ve derinlik ister | geri3 / mini |
| 2 | B1 | B1 + B1-BOLGE | %78 / %61 | Aynı kırılım, aynı geri test, aynı hedef. Fark: bölge genişliği ve 0,3 ATR stop tamponu | seviye / bölge |
| 3 | S1 | S1 + S1-OLCULU | %13 / %100 | S1-OLCULU'nun girişi S1'in kendisi. Yalnız çıkışı farklı; bu bir kurulum değil, bir çıkış denemesi | (çıkış notu) |
| 4 | GF1-YATAY | GF1-YATAY + GF1-KUPA | %6 / %87 | Kupa, kodda yatay kırılımın alt kümesi; hedefleri aynı formül | yatay / kupa |
| 5 | GF1-BAYRAK | GF1-BAYRAK + GF1-FLAMA | %0 / %0 | Tek dedektör; tek fark "düzeltme daralıyor mu". Stop, hedef, çıkış aynı | bayrak / flama |
| 6 | GF1-DUSEN ("düşen yapı kırılımı") | GF1-KAMA + GF1-TREND | %0 / %0 | Tek dedektör; tek fark "çizgiler yakınsıyor mu". Stop aynı | kama / kanal |
| 7 | GF1-DIP ("çoklu dip") | GF1-IKILI + GF1-UCLU | %30 / %44 | Aynı boyun kırılımı, aynı stop ve hedef mantığı. Birlikte çıktıklarında yön uyumu %96 | ikili / üçlü |
| 8 | IN1-RSI ("RSI 30") | IN1-RSI + IN1-RSIDONUS | 3 mum içinde %80 | Aynı gösterge, aynı stop, aynı kural çıkışı; biri 30'a inişte, öteki dönüşte girer | iniş / dönüş |

5 ve 6 tekrar değildir (aynı mumda hiç çıkmazlar). Bunlar "tek kural, bir açık/kapalı işaret" durumudur; sizin "varyant bir özellik olsun" fikrinin en temiz örneğidir ve kayıp riski sıfırdır.

### 4.3 İkinci aşama adayları (şimdi değil)

| Aday | Ölçüm | Neden bekliyor |
|---|---|---|
| H2'yi "üç düşen tepe" ailesine katmak | H2'nin %42'si T1-GERI3 ile aynı mum | H2'nin stopu belirgin farklı (tüm geri çekilmenin dibi) |
| GF1-OBO'yu GF1-DIP'e katmak | 5 yılda 125 aday | Çok seyrek; karnesi hiç dolmayabilir |
| GF1-RETEST'i B1'e katmak | B1'in %42'si RETEST ile aynı mum, tersi %12 | Seviye tanımı farklı (pivot / en yüksek) |
| GF1-SAHTE ile GF1-KANAL | SAHTE'nin %57'si KANAL ile aynı mum | Fikir farklı (süpürme / dokunma), hedef farklı |

### 4.4 Birleştirilmemesi gerekenler

- **Gerçekten ayrı olanlar** (en yüksek aynı-mum çakışması düşük): IN1-RSI2 (%13), IN1-MAKESISIM (%8), PA2-FVG (%8), PA2-BOLGE, PA2-EMIRBLOK, IN1-FIBO, IN1-MAGERI, IN1-TK, PA2-TCIZGI, MF1-ICSAHTE, GF1-UCGEN.
- **T1 ve T1-SEVIYE**: adları benzer ama %0 aynı mum. T1 ortalamaya dokunuş, T1-SEVIYE eski dirence geri test.
- **Çıkışı farklı türden olanlar**: TF1 (iz süren) ile IN1-BOLLKIR (kural çıkışı), IN1-HACIM ve GF1-YATAY (hedef) aynı kırılım mumunda buluşuyor; ama birleştirmek tek bir çıkış seçmeyi zorlar. Bu bir ad değişikliği değil, gerçek kural değişikliği olur.
- **Ortalama geçişi kümesi** (IN1-HIZLIMA, IN1-MACD, IN1-FIYATMA, IN1-KUMO, IN1-VWAP): 3 mum içinde %40-76 çakışıyorlar ama aynı mumda yalnız %11-36. Her birinin kimliği kendi kural çıkışı.
- **Dip mumu kümesi** (MF1-PINBAR, CIMBIZ, DELICI, HARAMI ile IN1-BOLL): %48-70 aynı mum, ama farklı kütüphane ve farklı hedef. "Aynı olay = tek giriş" kuralı bunu zaten tek işleme indiriyor.

## 5. Sonuçta kaç kurulum, kaç kol

| Seçenek | Kurulum | Kol (1s + 4s + 1g) | Aday satırı azalması | Olay başına kurulum |
|---|---|---|---|---|
| Bugün | 55 | 162 (55 + 54 + 53) | - | 6,22 |
| Yalnız ad aileleri (T1×3, H2×2, B1×2, S1×2) | 50 | 147 | %0,8 | 6,07 |
| **A paketi (öneri)** | **47** | **138 (47 + 46 + 45)** | %2,4 | 5,99 |
| A + H2 ve GF1-OBO da katılırsa | 45 | 132 | - | - |
| Her şeyi 18 fikir grubuna indirmek | 18 | 54 | %5,8 | 4,76 |

- Olay sayısı her satırda aynıdır: 178.859. İşlem sayısı değişmez.
- 18 gruba inmek önerilmez: her grupta farklı stop ve çıkış var (özellikle gösterge kurulumlarının kural çıkışları); tek çıkış seçmek 55 kurulumun çoğunun kuralını değiştirir.

## 6. ML1'e etkisi

### 6.1 Bugünkü durum

- Model girdisi 63: 21 mum şekli, 8 rejim, 5 oynaklık, 4 çakışma sayısı, **18 fikir grubu**, 3 zaman dilimi, 4 diğer (yön, stop mesafesi, hedef/stop oranı, hedef var mı).
- Kurulum adı model girdisi **değildir**. Model yalnız grubu görür. Örnek: T1, T1-GERI3, T1-SEVIYE, IN1-MAGERI, IN1-FIBO hepsi tek işarettir (PULLBACK_1LEG).
- Varyant farkının bir kısmı zaten girdide var: stop mesafesi, hedef/stop oranı, "hedef var mı". Örneğin S1 ile S1-OLCULU'yu "hedef var mı" girdisi ayırıyor.

### 6.2 A paketinde gruplar

18 grup → **18 grup** (boşalan grup yok), girdi sayısı **63 kalır**. Yalnız üç birleştirme grup sınırını aşıyor; hangi gruba yazılacağı önceden sabitlenmeli:

| Birleşen | Bugünkü gruplar | Önerilen grup |
|---|---|---|
| T1-GERI3 + H2-MINI | PULLBACK_1LEG / PULLBACK_2LEG | PULLBACK_1LEG |
| GF1-YATAY + GF1-KUPA | RANGE_EDGE / CHART_REVERSAL | RANGE_EDGE |
| GF1-KAMA + GF1-TREND | CHART_REVERSAL / CHANNEL_TLINE | CHANNEL_TLINE |

### 6.3 Tetik türü girdi olursa: sayılar

| Kodlama | Yeni girdi | Toplam girdi | 200 satırda girdi başına satır |
|---|---|---|---|
| Hiç eklenmez, tetik yalnız kayıtta etiket (**öneri**) | 0 | 63 | 3,2 |
| Gruplu: tek sayı, "bu mumda ailede kaç tetik çıktı" | 1 | 64 | 3,1 |
| Aile başına bir açık/kapalı işaret (A paketi) | 8 | 71 | 2,8 |
| Her kurulum için ayrı işaret (tam one-hot) | 55 | 118 | 1,7 |

- Kaba ölçü: bu tür bir modelde girdi başına 10-20 satır istenir. 63 girdi için bu 630-1.260 satır demektir. 200 satır bugün de yetersiz; bu yüzden zaten "20 girdili yalın model" ölçümü (`yalin_model`) var.
- Asıl sorun tetik başına satır: 200 satır 47 kuruluma bölününce kurulum başına yaklaşık 4 satır düşer. Seyrek tetiklerde (GF1-FLAMA adayların %0,05'i, GF1-KUPA %0,12'si) 200 satırda beklenen sayı 0-1'dir. Model bu işaretlerden hiçbir şey öğrenemez; yalnız girdi sayısı şişer.
- Tam one-hot hiçbir aşamada önerilmez.
- Not: iki tetiğin aynı mumda birlikte çıkması bilgi taşıyor olabilir. T1-GERI3 tek başına -0,102 R, H2-MINI tek başına -0,086 R, ikisi birlikte -0,049 R (örneklem içi, bağımsız değil; kanıt değil). Bu bilgi bugün "çakışma sayısı" girdisinde duruyor. Birleştirince kaybolmaması için ya çakışma sayımı tetikleri eskisi gibi ayrı saymalı ya da ileride tek sayılık "kaç tetik" girdisi denenmeli.

## 7. Tekilleştirme, stop ve çıkış

### 7.1 Tekilleştirme ("aynı olay")

- Anahtar: enstrüman + yön + zaman dilimi, 3 mum. Kurulum adı anahtarda **yok**. Bu yüzden birleştirme hangi olayın işlem olacağını değiştirmez.
- Öğrenme aşamasında aynı olaydaki adaylardan öncelik sırası küçük olan alınır (T1 10, T1-GERI3 11, ..., H2-MINI 51). Yani T1-GERI3 ile H2-MINI birlikte çıkınca bugün de T1-GERI3 alınıyor; H2-MINI satırı "aynı olay" diye reddediliyor.
- Değişen şey: çakışma sayısı girdileri ikizlerin çıktığı mumlarda 1 azalır (satırların yaklaşık %2,4'ü). Önceki ölçüm (`kurulum_cikarma_olcum.md`): 19 kopya çıkarıldığında ML1 kararlarının %0,2'sinden azı değişmişti. Etki küçük ama sıfır değil.

### 7.2 Birleşik kurulum stopu nasıl seçer

Aile içi farklar:

| Aile | Stop farkı | Hedef / çıkış farkı |
|---|---|---|
| T1-GERI3 + H2-MINI | Yok (ikisi de son 4 mumun dibi) | Yok |
| B1 + B1-BOLGE | B1'de 0,3 ATR tampon var, BOLGE'de yok | Yok (2R) |
| S1 + S1-OLCULU | Yok | **Çıkış kipi farklı**: iz süren / ölçülü hedef |
| GF1-YATAY + GF1-KUPA | Yatay: direnç ya da mum dibi (dar). Kupa: kulp dibi (geniş) | Yok |
| GF1-BAYRAK + GF1-FLAMA | Yok | Yok |
| GF1-KAMA + GF1-TREND | Yok | Kama: kamanın başındaki tepe. Trend: 2R |
| GF1-IKILI + GF1-UCLU | İki dibin / üç dibin en düşüğü | Aynı formül |
| IN1-RSI + IN1-RSIDONUS | Yok | Yok |

Önerilen kural (makine stop seçmez; kural sabittir):

1. **Her tetik kendi stopunu ve hedefini korur.** Yeni stop kuralı icat edilmez.
2. **Aynı mumda iki tetik çıkarsa bugünkü öncelik sırası karar verir.** Bu bugünkü davranışın aynısıdır. Böylece birleştirme sonrası işlemler birebir aynı kalır.
3. **Çıkış kipi aile başına tektir**, ana kolunki. S1 iz süren kalır; S1-OLCULU'nun ölçülü hedefi uygulanmaz, yalnız "bu hedef olsaydı ne olurdu" kaydı olarak tutulur.
4. **Stopları tek kurala indirmek ayrı bir karardır** ve ölçümle verilir. Elimizdeki tek ipucu: aynı mumda GF1-YATAY stopu -0,092 R, GF1-KUPA stopu -0,037 R (1.639 mum; örneklem içi, kanıt değil).

Bu dört maddeyle birleştirme bir **yeniden adlandırma** olur; hiçbir giriş, stop ya da çıkış değişmez. Yayınlanmış model aşamasında küçük bir fark kalır: bugün model ikizler arasından puanı yüksek olanı seçebiliyor (fiilen stopu o seçiyor); birleşince bunu öncelik sırası belirler.

## 8. Riskler, iş büyüklüğü, zamanlama

### 8.1 Riskler

| Risk | Değerlendirme |
|---|---|
| Ayrı bir avantajı kaybetmek | Düşük. 7.2'deki kuralla işlemler aynı kalır ve tetik etiketi kayıtta durur. Ayrıca hiçbir kurulumun kanıtlanmış avantajı yok. |
| Karnelerin bulanması | Orta. `kol_karnesi` bugün kurulum başına tutuluyor. Birleşince iyi ve kötü tetik tek satırda karışır. Çözüm: karneyi tetik etiketiyle de dökmek. |
| Model girdisinin kayması | Küçük. Çakışma sayıları ikiz mumlarda 1 azalır. |
| Hata riski | Orta. 7 kural dosyası ve çok sayıda test etkilenir. Koruma: K1'deki "işlem listesi birebir aynı" sınaması. |
| Değerlendirme penceresinin sıfırlanması | Kağıt değerlendirme planına göre strateji sürümü değişince pencere sıfırdan başlar. Bugün bedeli küçük (yaklaşık 20 gerçek işlem), ama dondurma kuralını çiğner. |

### 8.2 İş büyüklüğü (tahmin)

- **Yalnız görünüm** (panoda ve Telegram'da aile adıyla gösterme, motor aynı): tek eşleme tablosu, yaklaşık 50-100 satır. Kural değişikliği değildir.
- **Gerçek birleştirme (A paketi):** 7 kural dosyası (`t1v`, `h2v`, `b1v`, `s1v`, `gf1`, `in1` ve `b1`), grup eşlemesi, ayar dosyasında 24 kolun silinmesi, 15-25 test dosyası, "güncel rakamlar" belgesi (55 / 162), öğrenici kayıtlarını yeniden adlandıran küçük bir betik, çevrimdışı aday tablosunun ve tohum modelin yeniden üretilmesi. Yaklaşık 300-500 satır değişiklik ve testler; 1-2 günlük iş.

### 8.3 Mevcut etiketli satırlar

- Her satırda kurulum adı (`arm_id`), 63 sayılık girdi dizisi ve özellik sürümü (`oz`) duruyor.
- Yeni girdi eklenmezse: satırlar uyumlu kalır. Yalnız ad değişir (ör. H2-MINI → T1-GERI3, tetik = mini). Grup değiştiren üç ailede eski satırların grup işaretleri aynı betikle düzeltilir. İş mekaniktir, addan türetilir.
- Yeni girdi eklenirse: girdi listesi değiştiği için mevcut paket geçersiz olur, tüm satırlara yeni sütun yazılır (addan türetilebilir), model yeniden eğitilir. Ayrıca "model girdileri ilgili ölçüm 'öner' demeden değişmez" kuralına (`docs/arayuz/inceleme-200.md`) aykırıdır.
- Öğrenme aşamasında alınan gerçek işlemler çoğunlukla zaten ailenin öncelikli üyesi adına yazılmıştır; etkilenen gerçek satır çok az olur.

### 8.4 Ne zaman: öneri

**Öneri: şimdi motoru değiştirmeyin; haritayı ve kuralları şimdi yazın; birleştirmeyi dondurma bitince, işlemleri değiştirmeyen biçimde yapın.**

- Sadelik kuralı birleştirmeyi destekliyor; dondurma kuralı ertelemeyi. İkisi çelişmiyor, çünkü beklemek bedelsiz: kurulum adı her kayıtta olduğu için eski satırlar sonradan aynı haritayla aile adına çevrilebilir.
- Acele etmenin tek gerekçesi "pencere şimdi sıfırlanırsa az şey kaybedilir" olur. Kazanç yalnız görünüm sadeliği olduğu için bu, dondurmayı bozmaya değmez.
- İsterseniz bugün, kural değişikliği sayılmayan tek adım atılabilir: panoda ve raporlarda 47 aile adıyla gösterim.

### 8.5 Önceden yazılan gözden geçirme kuralları

Bugün deneme defterine yazılır; sonradan değiştirilmez.

| Kural | Ne zaman | Karar |
|---|---|---|
| **K1. Birleştirme uygulanır mı?** | Dondurma bittiğinde | Geçmiş veride birleştirme öncesi ve sonrası işlem listesi (enstrüman, zaman, yön, giriş, stop, hedef, çıkış kipi) **birebir aynıysa** uygulanır. Tek satır fark varsa uygulanmaz, hata aranır. |
| **K2. Hangi tetik elenir?** | Bir ailede her tetikte en az 30 gerçek kapanmış işlem olunca | İki tetiğin ortalama R farkının %95 güven aralığı sıfırı dışlıyor ve fark en az 0,10 R ise zayıf tetiği kapatmak sahibe önerilir. Aralığın üst ucu 0,10 R'nin altındaysa tetikler eşdeğer sayılır, soru kapanır. Aksi halde daha çok veri beklenir. |
| **K3. Tetik ML1 girdisi olur mu?** | En az 1.000 gerçek etiketli satır ve ilgili tetikte en az 50 satır olunca | `yalin_model` ile aynı ölçü: aynı satırlarda AUC farkı belirsizlik payını (1,645·√2·se) aşmalı ve bir hafta arayla iki ölçümde tutmalı. Tutmazsa eklenmez. Daha önce denenmez. |
| **K4. Geri alma** | Birleştirmeden sonraki ilk 2 hafta | Aday sayısı ya da alınan işlem sayısı, eski adlarla yapılan paralel sayımdan %1'den fazla saparsa birleştirme geri alınır. |
| **K5. Stop sadeleştirme** | Bir ailede aynı mumda iki tetiğin birlikte çıktığı en az 30 gerçek işlem olunca | Eşli R farkının %95 güven aralığı sıfırı dışlıyor ve fark en az 0,10 R ise tek stop kuralına geçmek sahibe önerilir. Aksi halde 7.2'deki kural kalır. |
