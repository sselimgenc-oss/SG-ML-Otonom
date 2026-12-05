# İncelenen repolar işlemi neye göre açıyor? Bizim 55 kurulumla karşılaştırma

Tarih: 28.11.2026. Kaynak: 4 grup bulgusu (`bulgular_s1.md` ... `bulgular_s4.md`, 20 repo) ve yerel klonlardan benim yaptığım doğrulamalar. Kod değiştirilmedi, hiçbir repo çalıştırılmadı.
Tekrar etmediğim eski raporlar: `repo_karsilastirma/rapor.md`, `kurulum_karsilastirma/rapor.md`, `ogretim_karsilastirma/rapor.md`.

İşaretler: **[D]** = kodda/dosyada kendim doğruladım. **[H]** = yalnız Haiku bulgusu, ben açıp bakmadım. **[?]** = şüpheli ya da yalnız README iddiası.

## Kısa cevap

- 20 reponun çoğu işlemi **tek bir sayıya** bakarak açıyor: bir modelin puanı eşiği geçerse gir. Bizim gibi 55 ayrı kural taşıyan **yok**.
- Bize en çok benzeyen dört repo: **tradingbot (Aurum)**, **regime-trading-bot**, **forex-gold**, **jesse**. Fikir olarak en yakın: **mlfinlab** (model yalnız süzgeç, bizim ML1 ile aynı rol).
- En önemli dış kanıt: bize en çok benzeyen Aurum (yaklaşık 20 strateji, 14 yıllık veri) kendi sayfasında "hiçbir stratejinin kanıtlanmış avantajı yok" yazıyor [D]. Bizim ham test sonucumuz da aynı yönde (aşağıda).
- Dürüst sonuç: eldeki kanıt "daha çok kurulum" fikrini desteklemiyor. "Çıkışlar kurtarır" fikri de **henüz ölçülmedi**, yani kanıt değil, varsayım. Önce ölçmek gerekiyor; kural değiştirmek gerekmiyor.

## 1. Tablo: kim işlemi nasıl açıyor

### A. Kural tabanlı (bize en yakın grup)
| Repo | İşlemi nasıl açıyor (tek satır) | Not |
|---|---|---|
| **BİZ** | 55 kural kurulumu (4 aile), 1s/4s/1g; kurulumun kendi mumu kapanınca aday çıkar, ML1 süzer, aynı olay bir kez sayılır | 162 kol |
| jesse | Elle yazılan kural (`should_long`), trend + osilatör | [H] Çerçeve; strateji sayısı kullanıcıya bağlı |
| regime-trading-bot | Önce piyasa durumu (trend/yatay/kırılım) belirlenir; 14 göstergeden **tek birleşik puan** ≥ 0.65 ve 15dk mum kapanışı; canlıda yapay zekâ (LLM) veto edebilir | [H] web. Yalnız alış yönü. Kendi notu: "henüz kârlı değil" [?] |
| PowerTrader_AI | Anlık fiyat, geçmiş örneklerden tahmin edilen "alt sınırın" altına inince al; mum kapanışı beklemez | [H] Stop yok, zararda ekleme yapar |

### B. Karışık (kural + model birlikte)
| Repo | İşlemi nasıl açıyor | Not |
|---|---|---|
| **tradingbot (Aurum)** | Yaklaşık 20 strateji (çoğu kural, 2-3 model, 1 RL) her biri −1…+1 arası "görüş" verir; görüşler ağırlıkla **toplanır**, tek pozisyon çıkar. Karar mum kapanışında, dolum sonraki mumun açılışında | [D] Bize en yakın. "Kanıtlanmış avantaj yok" (README 12-13) |
| forex-gold | Birbirinden ayrı 4 motor: dönüş (seviye), kırılım, trend-geri çekilme, "kur-unut". Kırılım ve trend motoru M15 mum kapanışında; dönüş motoru fiyat bölgeye **değince**. Model seviyeleri sıralar ve süzer | [D] tekrar eleme kodu; gerisi [H] |
| polymarket-btc-15-minutes | Model olasılığı + kural puanı harmanlanır; "bizim olasılık − piyasa fiyatı" farkı yeterliyse gir. 20'ye yakın kapının hepsi geçmeli | [H] İkili bahis piyasası, bizden farklı ürün |
| FTMO-TradingBot | Hisse endeksi: model puanı. BTC/döviz: basit ortalama kesişimi. Günde bir karar (günlük kapanış) | [H] |
| MATS | Yönü LLM ajanları oylar; üstüne kazanma olasılığı ve "inanç eşiği" kapıları | [H] |
| freqAI-LSTM | LSTM tahmini + elle ağırlıklı birleşik puan eşiği | [H] |
| QuickAdapter (freqai-strategies) | Model "dip/tepe" tahmin eder; ayarlanmış eşik + teyit | [H] |

### C. Yalnız model puanı (kural yok)
| Repo | İşlemi nasıl açıyor | Not |
|---|---|---|
| freqtrade FreqAI | Model tahmini eşiği geçince | [H] |
| alphastrike | 4 modelin ağırlıklı ortalaması > 0.70 ise | [H] |
| deepalpha | Tek model: "3 mum sonra yükselir mi" olasılığı > 0.58; 60 sn'de bir bakar, mum kapanışı beklemez [?] | Sabit %2 stop / %3 hedef [D] |
| moex-ml-trading | Tek model getiri tahmini ±0.0003 eşiğini geçince; her mumda | Sabit %2 stop / %3 hedef / 60 mum süre [D] |
| intelligent-trading-bot | İki yönlü model puanı farkı ≥ 0.08 | [H] Yalnız bildirim |
| ml-crypto-trading-bot | Sonraki mumun en yükseğini tahmin eder, hedef o | [H] Stop yok. Bize en uzak |
| mlfinlab | Basit bir birincil kural + model **yalnız süzgeç** (meta-etiket) | [?] Kapalı kaynak, yalnız kavram. ML1 ile aynı fikir |

### D. Sıralama (en iyi N'yi tut)
| Repo | İşlemi nasıl açıyor | Not |
|---|---|---|
| qlib | Model her hisseye puan verir; ilk 50'de olanı al, en kötü 5'i sat. Eşik yok, stop yok | [H] |
| autonomous-equity-trading-system | 30 günlük getiri tahmini, günlük sıralama; sıra düşünce sat. Stop **bilerek kapalı** | [D] `config.yaml:162-171` |

### E. RL (kendi kendine deneyerek öğrenen)
| Repo | İşlemi nasıl açıyor | Not |
|---|---|---|
| FinRL | Öğrenilmiş politika her adımda miktarı doğrudan seçer | [H] web |
| ReforceXY (freqai-strategies) | Aynı; kural ve eşik yok | [H] |

Sayım: 20 reponun 3'ü saf kural, 7'si karışık, 7'si yalnız model, 2'si sıralama, 2'si RL (freqai-strategies iki ayrı strateji olarak sayıldı; Aurum içinde 1 RL stratejisi de var).

## 2. En yakın repolar neyi farklı yapıyor

### Giriş mantığı
| Konu | Biz | Aurum | regime-trading-bot | forex-gold |
|---|---|---|---|---|
| Kaç kural | 55 | 20 | 14 gösterge, 1 puan | 4 motor |
| Kuralın çıktısı | "Kurulum var / yok" | −1…+1 arası güç | Tek puan | "Sinyal var / yok" |
| Tetik anı | Kurulum mumu kapanınca | Mum kapanınca, dolum sonraki açılışta [D] | 15dk kapanış + eşik | Kapanış ya da bölgeye temas |
| Zaman dilimi | 1s, 4s, 1g ayrı kollar | Ağırlıkla günlük/saatlik | 15dk | M15 ağırlıklı |
| Piyasa durumu | ML1 girdisi | Ayrı bir strateji | **Ön kapı**: belirsizse işlem yok | Motor başına |

Ana fark: bizde her kurulum **kendi başına** bir işlem adayı. Aurum ve regime-trading-bot'ta kurallar **tek karara** eritiliyor; işlem sayısı kural sayısıyla büyümüyor.

### Çıkışlar
| Repo | Stop | Hedef / kâr | Süre | Not |
|---|---|---|---|---|
| Biz | ATR + maliyet tabanı | İz süren | Var | Kısmi çıkış var |
| Aurum | Kurala özel (ör. kanal + 2.5 ATR) | Kurala özel (ör. orta bant) | Bazılarında | Her stratejinin çıkışı kendi mantığına bağlı [H] |
| regime-trading-bot | 2.5 ATR | 3R'den sonra iz süren | Yok | Puan ters dönünce çık [H] |
| forex-gold | Yapıya göre + ATR tamponu | Kademeli hedefler, ilk hedeften sonra başabaş | — | [H] |
| deepalpha, moex | Sabit %2 | Sabit %3 | moex: 60 mum | Oynaklığa bakmaz [D] |
| autonomous, qlib | **Yok** | Yok | Min. tutma | Sıra düşünce çık [D] |

İki dikkat çeken dış kayıt:
- autonomous kendi testinde %8 stopun **her dönemde zarar verdiğini** yazıp kapatmış [D]. Uyarı: bu, günlük hisse sıralaması için; bize doğrudan taşınmaz. Ders şu: stop/çıkış ayarı **ölçülmeden iyi sayılmaz**.
- polymarket: erken satılan işlemler %23, sonuna kadar tutulanlar %87.5 kazanmış [H, README iddiası]. Aynı ders: erken çıkış her zaman iyilik değil.

Bizim çıkış tasarımımız (oynaklığa göre stop, iz süren, süre sınırı) bu gruptaki en özenlilerden. Sabit %2/%3 kullananlardan ilke olarak iyi. Ama "iyi tasarlanmış" ile "kanıtlanmış" aynı şey değil.

### Birden çok sinyali birleştirme
| Repo | Yöntem |
|---|---|
| Biz | Aynı olayı bir kez say (AYNI_OLAY), sonra ML1 süzer. Kurulumlar ağırlıklandırılmıyor |
| Aurum | Her stratejiye geçmiş başarısına göre ağırlık (maliyet düşülmüş, temkinli küçültülmüş); tek stratejiye en çok %40; **kazancı pozitif olmayan stratejiye pay verilmez** [D `combiner.py:54-89`] |
| regime-trading-bot | Piyasa durumuna göre değişen ağırlıklarla tek puan [H] |
| polymarket | Göstergeler **aileye** ayrılır, her aile tek oy; aynı aileden iki gösterge çift sayılmaz [H] |
| forex-gold | Aynı yön + aynı seviye (±3 puan) açıksa ya da kısa süre önce verildiyse atla [D `reversal_engine_service.py:715-732`] |
| alphastrike, moex | Modellerin ortalaması |

Bizim tekilleştirme forex-gold ile aynı sınıfta, sağlam. Eksik olan, Aurum'daki gibi **"hangi kurulum payını hak ediyor"** ölçüsü. Bizde bu işi dolaylı olarak ML1 yapıyor.

## 3. Sinyal üretiminde bizim artılar ve eksiler

### Artılar
1. **Giriş anı temiz.** Yalnız kapanmış mum. deepalpha, PowerTrader, ml-crypto oluşmakta olan mumla ya da anlık fiyatla giriyor; bu geriye dönük testte olduğundan iyi görünür. Biz bu hataya kapalıyız.
2. **Tekilleştirme var.** 20 repodan yalnız forex-gold ve polymarket benzerini yapıyor.
3. **Model yalnız süzgeç.** Yön kuraldan geliyor, model "bu adayı al/alma" diyor. Az veriyle en güvenli kullanım bu (mlfinlab fikri). Yalnız modele dayanan 7 repodan hiçbiri kanıtlı kazanç göstermiyor.
4. **Çıkışlar oynaklığa ve maliyete bağlı.** Sabit yüzde kullananlardan ilke olarak üstün.
5. **Öğrenirken sabit %1 risk.** Aurum ve regime-trading-bot sinyal gücüne göre büyüklük değiştiriyor; kanıt yokken bu ek risk. Bizimki doğru sırada.
6. **Çeşit.** 4 aile, 3 zaman dilimi: ML1'e öğrenecek geniş malzeme veriyor.

### Eksiler
1. **Ham kurulumlar birlikte negatif.** `coin50/rapor.md`: 45 coin, 4s+1g, işlem başına −0.038 R, güven aralığı tamamen sıfırın altında. `htf_test/rapor.md`: 1s −0.109 R, 4s −0.045 R, 1g −0.007 R (sıfırdan ayırt edilemiyor). Test basitleştirilmiş (kısmi çıkış, ML1 yok), mutlak sayılar kesin değil; ama yön açık.
2. **55 kurulum fazla ve birbirini tekrar ediyor.** Hiçbir repo bu kadar kural taşımıyor; en çok taşıyan Aurum (20) bile avantaj kanıtlayamadı. 162 kol demek 162 ayrı deneme demek: şansla iyi görünen kol çıkması beklenir. Aynı mumda birden çok kurulum çakışıyor; gerçek bağımsız örnek sayısı göründüğünden çok az.
3. **Zaman dilimleri arası tekrar ölçülmüyor.** Aynı hareket 1s ve 4s'te ayrı olay sayılıyor (bkz. `kurulum_karsilastirma/rapor.md` madde 4).
4. **1s kolları en zayıf halka.** 162 kolun 55'i 1s; ham testte en kötü dilim bu ve maliyet işlem başına ~0.08 R götürüyor (1g'de 0.03 R). Aurum, FTMO, autonomous, qlib günlük karar veriyor; bunun bir nedeni maliyet.
5. **Kurulum başına karne yok.** Aurum her stratejiyi maliyet sonrası puanlıyor ve çoklu deneme düzeltmesi (DSR) uyguluyor. Bizde 55'in hangisi taşıyor, hangisi yük, bilinmiyor.
6. **Çıkışların katkısı ölçülmedi.** "Kazanç çıkış yönetiminden gelecek" diyoruz, ama bunu gösteren bir test yok. İki dış kayıt (autonomous, polymarket) çıkış kurallarının zarar da verebildiğini gösteriyor.
7. **Piyasa durumu ön kapısı yok.** regime-trading-bot belirsiz piyasada hiç işlem açmıyor. Not: bizim üst-dilim trend süzgeci testimiz yeterli fayda göstermedi; bu yüzden bunu eksik değil, "denenmiş, işe yaramamış" saymak daha doğru.

### Az ama güçlü kurulum mu, çıkış iyileştirmesi mi?
- Kanıt **"daha çok kurulum"u desteklemiyor**: havuzun tamamı negatif, en yakın repo 20 stratejiyle avantaj bulamadı.
- Kanıt **"az ama güçlü"yü dolaylı destekliyor**: kazanç az sayıda coin ve üst zaman diliminde toplanıyor; maliyet payı üst dilimde düşük. Ama hangi kurulumların güçlü olduğu **henüz ölçülmedi**; geçmişe bakıp seçmek şans seçmek olur.
- Kanıt **çıkışlar hakkında sessiz**: ne iyi ne kötü. Test edilmedi.
- Bu yüzden doğru sıra: önce ölç (kurulum karnesi + çıkış katkısı), sonra veri yetince buda. Şimdi kural eklemek ya da silmek kanıtsız olur.

## 4. Öğrenilecekler (değer sırasıyla)

| # | Öğrenim | Kaynak | Neden değerli | Etiket |
|---|---|---|---|---|
| 1 | **Kurulum/aile başına karne**: maliyet sonrası net R, işlem sayısı, 162 deneme için düzeltilmiş güven. Yalnız rapor, kural değişmez | Aurum (DSR, maliyetli puanlama) | "Hangisi taşıyor" sorusunun tek dürüst cevabı. Budama kararının ön şartı | **şimdi küçük** (yalnız ölçüm) |
| 2 | **Çıkış katkısı ölçümü**: aynı girişler, çıkışlar açık/kapalı (iz süren, süre, kısmi) çevrimdışı karşılaştırma | autonomous (stop testi), polymarket | "Kenar çıkıştan gelir" varsayımını kanıta ya da çürütmeye çevirir | **şimdi küçük** (yalnız ölçüm) |
| 3 | **Gerçek bağımsız olay sayısı**: 1s/4s/1g arası aynı hareketin kaç kez sayıldığını raporla | forex-gold, polymarket (aile başına tek oy) | 200 işlem aslında kaç örnek, bilmeden "veri yetti" denemez | **şimdi küçük** (yalnız ölçüm; önceki raporda da var) |
| 4 | **Ham sonuçları açıkça yaz**: "kanıtlanmış avantaj yok" cümlesi panelde/raporda dursun | Aurum README | Yanlış güveni önler; karar eşiğini önceden sabitler | **şimdi küçük** |
| 5 | **Negatif kurulumu kapat (budama)**: karnede maliyet sonrası güven aralığı tamamen sıfırın altında olan kollar durur | Aurum (pozitif olmayana pay yok) | Havuz küçülür, maliyet azalır, ML1'in işi kolaylaşır | **veri yetince** |
| 6 | **1s kollarını ayrı değerlendir**; kanıt gelmezse azalt | htf_test, günlük çalışan repolar | En çok maliyet yiyen ve en negatif dilim | **veri yetince** |
| 7 | **Aile başına tek aday**: aynı mumda aynı aileden birden çok kurulum çıkarsa bir tanesi | polymarket | Tekrarı azaltır; ama AYNI_OLAY bunu kısmen yapıyor, önce #3'ü ölç | **veri yetince** |
| 8 | **Kurulumlara ağırlık vermek** (başarıya göre pay) | Aurum combiner | Fikir iyi, ama az veriyle ağırlık öğrenmek şansı öğrenmektir; ML1 zaten süzüyor | **veri yetince** (şimdilik hayır) |
| 9 | Sinyal gücüne göre pozisyon büyüklüğü | Aurum, regime-trading-bot | Kanıt yokken riski büyütür | **yapma** (sabit %1 kalsın) |
| 10 | Yönü modele ya da RL'ye bırakmak | 7 model reposu, FinRL | Hiçbiri kanıtlı kazanç göstermiyor; çok veri ister | **yapma** |
| 11 | Yapay zekâ (LLM) veto katmanı | regime-trading-bot, MATS, Aurum | Karmaşıklık, ölçülmesi zor, kanıt yok | **yapma** |
| 12 | Sabit yüzde stop/hedef, stopsuz çalışma, zararda ekleme | deepalpha, moex, PowerTrader | Bizim ATR tabanlı düzenden geri adım | **yapma** |
| 13 | Yeni kurulum eklemek | — | Sorun azlık değil, fazlalık | **yapma** |
| 14 | Oluşan mumda / anlık fiyatta giriş | deepalpha, PowerTrader | Test sonuçlarını yanıltır | **yapma** |

"Şimdi küçük" denen dört madde yalnız **ölçüm ve yazı**; hiçbir kuralı, eşiği ya da canlı davranışı değiştirmez, dondurma kuralına uyar.

## Sınırlar
- 20 repodan 16'sı yerel klon; FinRL, mlfinlab, jesse, regime-trading-bot web üzerinden okundu. Bize en yakın görünen regime-trading-bot yerelde yok, o satırlar [H].
- Benim doğruladıklarım: Aurum README "avantaj yok" cümlesi, strateji sayısı (dosyalarda 18 sınıf sayıldı; bulgu 20 diyor, fark alt sınıf/varyant olabilir), mum kapanışı-sonraki açılış dolumu, combiner kuralları; forex-gold tekrar eleme; autonomous stop kapatma gerekçesi; moex ve deepalpha sabit %2/%3.
- Hiçbir repo çalıştırılmadı. Repoların kârlılık iddiaları kendi beyanları; bağımsız sınanmadı.
- Bizim ham test sonuçları basitleştirilmiş simülasyondan; mutlak seviye değil yön güvenilir.
