# Hareketli ortalama (MA) stratejileri: kitap kartlarından çıkarım

Kaynak: `ma_aday.json` (395 aday; `id` = dosya#satır). Kurallar yalnız kartta yazanlardan alındı; kartta olmayan alan 'kartta yok' olarak işaretlendi. Aynı `id` aynı karttaki birden fazla fikri gösterebilir.

Sınıflandırma: **Çekirdek** = MA kesişimi, MA'ya geri çekilme, MA kırılımı, MA eğimi/sıralaması ile trend yönü, MA zarfı/bandı, MA'dan sapma veya MA tabanlı çıkış kuralı stratejinin ana koşuluysa. **Yan filtre** = MA yalnız başka bir sinyali süzüyor veya teyit ediyorsa. **Atıldı** = MA ile ilgisi yok ya da yalnız genel anlatım.

Not: Bazı kartlarda (`derin_kartlar`) yalnız `ne` açıklaması vardır; bu kartlarda kural ve zaman dilimi alanı yoktur, satırlarda 'kartta yok' yazılı veya özet `ne` alanından alınmıştır.

## Kesişim (63 aday)

| Strateji | Kural | Zaman dilimi | Kaynak kitap | Kart id'leri |
|---|---|---|---|---|
| Hızlı/yavaş MA çaprazı ile giriş (ters çaprazda çıkış) (23) | Kısa ve uzun MA (EMA/SMA/WMA) kesişiminde kesişim yönünde işlem; ters kesişimde çıkış; kimi kartlarda yön için ek onay (EMA 9/13/50, 20/60, 10/20 SMA, 5/10 EMA vb.) | 4h-1d ; 5m (gün içi, düşük öncelik) ; 1d (1h'de test edilebilir) ; 1h, 4h, 1d ; 5m-1h ; 1d ; 4h, 1d ; 1d, 4h ; 1h ; 1h-4h ; 15m / 1h / 1d ; 1h-1d ; 15m, 1h | ETF Stratejileri ve Taktikleri - Değişen Piyasalarda Portföyünüzü Koruyun - Laurence M. Ro / Dinamik Trend Trading - Frank R. Bunn (151 sayfa) - @eseckal / 9 Kazançlı Trading Stratejisi - Roman Sadowski (42 sayfa) - @eseckal / Swing Trade Stratejileri - Simon Jordan (208 sayfa) - @eseckal / Strategy 10 – Fast Track Trade for  living / Yeni Başlayanlar için Swing Tading Rehberi - Smart Webb (85 sayfa) - @eseckal / Swing Trading - Brian Price - Orijinal (118 sayfa) - @eseckal / Swing Trading Kuralları - Paul Welch (51 sayfa) - @eseckal / SWING TRADING / Forex Swing Trading - Abraham Robert C. (50 sayfa) - @eseckal / Stock market analysis using the SAS system : technical analysis / Dinamit TNT Forex Sistemi (95 sayfa) - @eseckal / Forex - Mutlaka Sahip Olunması Gerekenler - Keshav Bhanot - Orijinal Kaynak (117 sayfa) - / Otomatik Trading - Kenny Scott (54 sayfa) - @eseckal / ChatGPT ve Power BI ile Finansın Geleceği - James Bryant ve Aloke Mukherjee (358 sayfa) - / Opsiyon Trading 2021 - J. James Ernings (311 sayfa) - @eseckal / Emtia Yatırımı El Kitabı - Frank J. Fabozzi, Roland Füss ve Dieter G. Kaiser (951 sayfa) - / Day Trading Crypto currency For A Living / Algorithmic Trading For Beginners: Different Tools And Strategies Used In Algo Trading / Korkuyu Al, Açgözlülüğü Sat - Traderlar İçin 7 Davranışsal Kantitatif Strateji - Larry Con / ChatGPT ve Python ile Yatırım - DR Cadic Philippe - Türkçe ve İngilizce (370 sayfa) - @ese / Kara Kutunun İçinde - Rishi K Narang (299 sayfa) - @eseckal | a-kartlar#17, a-kartlar#19, a-kartlar#111, a-kartlar#179, a-kartlar#188, b-kartlar#23, b-kartlar#33, b-kartlar#43, b-kartlar#45, b-kartlar#59, d-kartlar#193, d-kartlar#374, d-kartlar#404, d-kartlar#1179, d-kartlar#1451, d-kartlar#1497, d-kartlar#1643, d-kartlar#1997, derin_kartlar#4, derin_kartlar#98, derin_kartlar#113, derin_kartlar#121, ml-kartlar#4 |
| Kısa vadeli (1-5 dk) EMA/MA çaprazı scalp (11) | 1-5 dakikalık grafikte kısa periyotlu EMA/SMA çaprazı (ör. 10/21, 5/13, 3/6, 1 dk MA) ile çok kısa vadeli giriş; sıkı stop ve kısa hedef; çoğu kartta kanıt yok | 1m, 5m ; 1m / 5m ; 1m-5m ; 1m ; 1m ve 5m ; 5m (1h/4h trend filtresiyle birlikte) ; 15m ; 15m (kisa vadeli kol için ileride degerlendirilebilir) ; 5m | Forex İçin Gelişmiş Teknik Analiz - Wayne Walker (58 sayfa) - @eseckal / Kusursuz Günlük Trading - Ivan Cavric (139 sayfa) - @eseckal / Hareketli Ortalamalarla Piyasa Zamanlaması - Valeriy Zakamulin (291 sayfa) - @eseckal / Otomatik Trading - Kenny Scott (54 sayfa) - @eseckal / Finansal Piyasada Trading Taktikleri - Performansı Artırmak İçin Matematiksel Yöntemler - / Day Trade Forex Sistemi (44 sayfa) - @eseckal / Forex Eğitimi - Market Makers Method (22 sayfa) - @eseckal / Forexten Para Kazanın - Stephen Benjamin (42 sayfa) - @eseckal / EMA_ların Gücü - Soulz (19 sayfa) - @eseckal / tooI_bill | c-kartlar#4, d-kartlar#76, d-kartlar#201, d-kartlar#1179, d-kartlar#1830, d-kartlar#2035, d-kartlar#2071, d-kartlar#2271, d-kartlar#2513, ml-kartlar#4, d-kartlar#480 |
| MA çaprazı + osilatör/hacim/MACD onayı (15) | EMA/SMA çaprazı tetikleyici; RSI>50, stokastik, MACD histogramı, hacim ortalama üstü veya ATR genişlemesi gibi ek teyitle giriş | 4s filtre, 5/15dk giris ; 5m, 15m (kisa vade; dusuk oncelik) ; 1d ; 5m-15m ; 15m ; 4h, 1d ; 1h, 4h, 1d ; 4s/1s (trend), 15dk (giris) ; 4h ve 1d ; 1h ; 1d'den haftaliga toplanir | 20 Trading Stratejisi (28 sayfa) - @eseckal / Forex Trend Following Strategies: How To Make Big Gains With Low Risk Currency Trading / Forex Trend Takip Stratejileri - Thomas Carter (37 sayfa) - @eseckal / EMA14 ve EMA50 Scalping Stratejisi - Waqar - Türkçe ve İngilizce (28 sayfa) - @eseckal / 2023_te Etkili Swing Trading Stratejileri - Dennis Sharpe (45 sayfa) - @eseckal / Kazançlı Gold Stratejisi - Learn Price Action (12 sayfa) - @eseckal / Trend Kırılımı Strateji Rehberi - Trading Strategy Guide (14 sayfa) - @eseckal / Yeni Başlayanlar için Teknik Analiz - Charles G. Koonitz (139 sayfa) - @eseckal / Volume Trading - Jayesh Shah (35 sayfa) - @eseckal / Forex Gizli Trading Modeli - Rich Finegan (33 sayfa) - @eseckal / Kanıtlanmış Hisse Seçimi ve Piyasa Zamanlama Araçlarıyla Kazanın - Gerald Appel (185 sayfa / İndikatörlerle Kazanç Sağlamak - Jeff Drake (50 sayfa) - @eseckal / Otomatik Trading - Kenny Scott (54 sayfa) - @eseckal / Python Algoritmik Trading Kitabı - Pushpak Dagade - Orijinal (515 sayfa) - @eseckal | a-kartlar#77, a-kartlar#145, a-kartlar#149, a-kartlar#172, a-kartlar#225, a-kartlar#241, a-kartlar#336, c-kartlar#104, d-kartlar#122, d-kartlar#1286, d-kartlar#1546, d-kartlar#1754, derin_kartlar#14, derin_kartlar#154 |
| MA çaprazı ile çıkış (kısmi veya tam) (3) | Ters MA çaprazında pozisyonun tamamı veya bir kısmı kapatılır | 4h, 1d ; 1h, 4h ; 1d | Dual Momentum Trend Trading - Lee Tang (35 sayfa) - @eseckal / 20 Forex Stratejisi - Thomas Carter (32 sayfa) - @eseckal / Yüksek İvmeli Hisselerde İşlem Yapmayı Öğrenin - Matthew R. Kratter (59 sayfa) - @eseckal | a-kartlar#117, a-kartlar#245, d-kartlar#177 |
| 50/200 MA altın/ölüm haçı (6) | 50 ile 200 (SMA/EMA) kesişimi; yukarı kesişte uzun, aşağı kesişte kısa rejim varsayımı | 1d ; 1d, 4h ; 1h, 4h, 1d | Yüksek İvmeli Hisselerde İşlem Yapmayı Öğrenin - Matthew R. Kratter (59 sayfa) - @eseckal / Algorithmic Trading For Beginners: Different Tools And Strategies Used In Algo Trading / Forex - David Borman (230 sayfa) - @eseckal / EMA_ların Gücü - Soulz (19 sayfa) - @eseckal / Online Trading - Andrea Fiorini (468 sayfa) - @eseckal | d-kartlar#177, d-kartlar#505, d-kartlar#1680, d-kartlar#2513, d-kartlar#2287, ml-kartlar#25 |
| Fiyatın MA'yı kesmesi (fiyat-MA kesişimi) (3) | Fiyatın tek bir MA'yı (ör. 15 dk, 20 SMA, 200 MA, 200 EMA) yukarı/aşağı kapanışla kesmesi giriş tetikleyicisi | 15m ; 1h / 4h / 1d | Geçimini Sağlamak İçin Günlük Alım Satım - Borsa Piyasasında Yön Bulmak İçin 5 Uzman Siste / Basitleştirilmiş Hareketli Ortalamalar - Clif Droke (82 sayfa) - @eseckal / Otomatik Trading - Kenny Scott (54 sayfa) - @eseckal | d-kartlar#512, d-kartlar#1319, derin_kartlar#14 |
| RSI ile RSI/MA çaprazı (2) | RSI(14) veya RSI'nın EMA(21) ya da VWMA(20) ile kesişimi; RSI 50 ve MA yönü teyidi | 1h, 4h ; 1h ve 4h | Günlük Alım Satım Stratejileri - Scotty Ratford (48 sayfa) - @eseckal / Al ve Sat Günlük Trading Sinyalleri - 2022 Baskısı (61 sayfa) - @eseckal | a-kartlar#266, d-kartlar#1576 |

## Geri çekilme (39 aday)

| Strateji | Kural | Zaman dilimi | Kaynak kitap | Kart id'leri |
|---|---|---|---|---|
| Kısa vadeli EMA/SMA'ya (5-21) geri çekilme (20) | Trend yönünde fiyatın 5, 8, 10, 13, 20 veya 21 EMA/SMA'ya geri çekilip ortalamadan yön değiştirmesi ile giriş; bazı kartlarda eğim veya EMA dizilimi filtresi | 1h, 4h ; 4h, 1d ; 5dk giris, 15dk trend filtresi ; 1d (4h ile test edilebilir) ; 5m (giris), trend icin ayni TF ; 1m-5m (gün içi) ; 1h ve 4h ; 5m-15m (gün içi); 1h/4h'e uyarlanabilir ; 5dk giris, gunluk trend filtresi ; 1h-4h (scalp için 5m denenebilir) ; 5m ; 1h, 4h, 1d ; 5m (ileride scalp kolu için) ; 5m (1m-5m scalp, düşük öncelik) ; 1h (ana), 15m (giriş) ; 1m-5m (kisa vade, dusuk oncelik) ; 1d; test icin 4h ; 15m-1h | Forex İçin Gelişmiş Teknik Analiz - Wayne Walker (58 sayfa) - @eseckal / Dinamik Trend Trading - Frank R. Bunn (151 sayfa) - @eseckal / 20 Trading Stratejisi (28 sayfa) - @eseckal / Teknik ve Zihinsel Stratejilerle Başarılı Trading - Mario Kofler (169 sayfa) - @eseckal / 5 Dakikalık Scalp Stratejisi (8 sayfa) - @eseckal / Scalping Stratejileri - S. Connell (33 sayfa) - @eseckal / Kazandıran Stratejiler - TradersGPS (35 sayfa) - @eseckal / En İyi 10 Forex Stratejisi - Authentic FX (43 sayfa) - @eseckal / Hisse Senedi Ticaretinde Zafer - 2020 ABD Yatırım Şampiyonunu Stratejisi ve Taktikleri - O / Swing Yatırımcıları için Trend Takibi Stratejileri - Aaron Lee Johnson (149 sayfa) - @esec / Ayı Piyasasında Resesyona Dayanıklı Kanıtlanmış 21 Borsa Yatırım Stratejisi - Matt Giannin / Swing Trading ile Basit Kazançlar - Jea Yu (118 sayfa) - @eseckal / Price Action El Kitabı (68 sayfa) - @eseckal / Hareketli Ortalamalar 101 - Borsada Para Kazandıracak İnanılmaz Sinyaller (76 sayfa) - @es / Trading Sırları - Alwin Ng (97 sayfa) - @eseckal / Baby Pips Forex Kursu - Türkçe ve İngilizce (138 sayfa) - @eseckal / The Damn Wiki - Hari Seldon / TRADING SYSTEM COMPLETO: Come Sfruttare Al Massimo Un Trend di Mercato (Italian Edition) / Forexten Para Kazanın - Stephen Benjamin (42 sayfa) - @eseckal / Günlük Alım Satım - Tam Bir Yeni Başlayan Kılavuzu - Oyunu Ustalaşarak Öğrenin - Luke Sutt | c-kartlar#4, a-kartlar#19, a-kartlar#77, a-kartlar#106, a-kartlar#163, a-kartlar#177, a-kartlar#211, a-kartlar#224, a-kartlar#272, a-kartlar#275, a-kartlar#322, b-kartlar#37, c-kartlar#89, d-kartlar#478, d-kartlar#761, d-kartlar#1856, d-kartlar#1894, d-kartlar#2145, d-kartlar#2271, d-kartlar#1525 |
| Orta/uzun MA'ya geri çekilme (50/100/200) (11) | Fiyatın 50, 100 veya 200 EMA/SMA bölgesine (ör. EMA 200/633, EMA50-EMA200 bandı) geri çekilip trend yönünde dönmesi; bazı kartlarda trend çizgisi şartı | 1h/4h/1d ; 1h, 4h, 1d ; 4h, 1d ; 1d ; 5m (giriş), 15m (trend teyidi) ; 1h giriş, 1d onay ; 1h karar, 4h trend ; 4h / 1d ; 1h, 4h | Forex Trading Stratejileri için Kapsamlı Kılavuz - Luis Risueno Gomez (150 sayfa) - @eseck / 2023_te Etkili Swing Trading Stratejileri - Dennis Sharpe (45 sayfa) - @eseckal / İndikatörleri Birleştirerek Geliştireceğin Güçlü Stratejilerle _80_e Varan Kazanç Elde Et / Swing Tradinge Giriş - T. Livingston (59 sayfa) - @eseckal / Pivotlar Formasyonlar ve Gün İçi Swing İşlemleri - M. William Scheier (224 sayfa) - @eseck / Welcome to Your Roadmap To 3DPrinting! / İçgüdüsel Trading - Sağ Beyin İçgüdülerini ve Sol Beyin Zekasını Kullanarak Usta Bir Trade / Forex Day Trading - Gavin Wallace (69 sayfa) - @eseckal / Forex Eğitimi - Market Makers Method (22 sayfa) - @eseckal / EMA_ların Gücü - Soulz (19 sayfa) - @eseckal / Forex Bounce Trading Stratejisi - Nikos Mermigas (27 sayfa) - @eseckal | a-kartlar#109, a-kartlar#225, a-kartlar#298, b-kartlar#54, b-kartlar#60, c-kartlar#108, d-kartlar#1430, d-kartlar#1440, d-kartlar#2071, d-kartlar#2513, a-kartlar#101 |
| İki bacaklı geri çekilme / yakınsama (4) | İki bacaklı düzeltmede ikinci bacağın MA'yı tutması veya MA'ların yakınsayıp ayrışması sonrası giriş | 4h ; 1h ve 4h ; 1h, 4h | H4 Zaman Diliminde 200 ve 50 EMA ile Strateji Oluşturma (3 sayfa) - @eseckal / Yüksek Olasılıklı İşlemler için İleri Düzey Grafik Teknikleri - Joseph R. Hooper, Aaron R. / Price Action (243 sayfa) - @eseckal / Profesyonel Price Action Trading Rehberi - Kenny Brandon (65 sayfa) - @eseckal | a-kartlar#173, c-kartlar#51, c-kartlar#181, c-kartlar#38 |
| Geri çekilme + mum dönüş onayı (4) | MA'ya temasta reddetme, yutan mum, pin bar veya dönüş mumu onayı ile giriş | 1h, 4h ; 1m, 5m (gun ici) ; 1h / 4h | Swing Trade Stratejileri - Simon Jordan (208 sayfa) - @eseckal / BBMA - 1_ Forex Society - Türkçe ve İngilizce (92 sayfa) - @eseckal / Yakın Plan Piyasa Yapısı - Fiyat Hareketiyle İşlem Rehberi - Radar Bintara (153 sayfa) - @ | a-kartlar#179, d-kartlar#1238, d-kartlar#1608 |

## Kırılım (16 aday)

| Strateji | Kural | Zaman dilimi | Kaynak kitap | Kart id'leri |
|---|---|---|---|---|
| Sıkışma sonrası kırılım (bant genişliği/EMA sıkışması) (4) | Bollinger bant genişliğinin son N mumun en düşük yüzdeliğinde olması (ya da EMA'ların sıkışması) ardından kapanışla ve çoğu kartta hacim/orta bant teyidiyle kırılım yönünde giriş | 1h ve 4h ; 1h, 4h, 1d ; 5m-15m ; 15m, 1h | Neredeyse Kurşun Geçirmez Kurulumlar - Kanıtlanmış 29 Hisse Senedi Piyasası Trading Yöntem / BBMA Trading Stratejisi - John Ray (54 sayfa) - @eseckal / Pivotlar Formasyonlar ve Gün İçi Swing İşlemleri - M. William Scheier (224 sayfa) - @eseck / Teknik Analiz Kursu - Bull and Bear Academy (61 sayfa) - @eseckal | a-kartlar#4, a-kartlar#141, b-kartlar#60, c-kartlar#46 |
| Pivot/EMA üstü kırılım (ilk pivot) (4) | EMA-20 üstü pivot tepenin kırılımı; ilk geri çekilme yerine pivot kırılım onayı; 15 dk/1 s varyantı | 1d (1h'ye de uyarlanabilir) ; 1d ; 15m, 1h (kısa zaman dilimi, düşük öncelik) | 20 EMA Stratejisi - Jayesh Shah (31 sayfa) - @eseckal | a-kartlar#291 |
| MA kapanış kırılımı (fiyat, SMA5 eşiği, HMA, ATR bantlı) (5) | Fiyatın MA'yı kapanışla geçmesi; ATR bandı dışında ve N bar üst üste (29), 5 SMA + 10 pip eşik + RSI(5) (32), HMA(40) (119), Stokastik RSI + HMA(30) (99), Granville kontrarian (165) varyantları | 1h ve 4h ; 1d (kisa zaman dilimine uyarlamak icin degerlendirme yapilmamali, kitap gunluk) ; 5m ; 4h ve 1d (kitap haftalık grafikte gösteriyor) ; 4h ve 1d | Al ve Tut Stratejisini Yenen 5 Hareketli Ortalama Sinyali - Steve Burns ve Holly Burns (32 / SIMPLE STRATEGY…………………………………………………………………………………………… / Yüksek Başarı Olasılığına Sahip Scalping Stratejileri El Kitabı - Zackary Carson (99 sayfa / Bitcoin Günlük Alım Satım Stratejileri - Lawrence Keaton (68 sayfa) - @eseckal / How technical analysis works | a-kartlar#84, a-kartlar#94, a-kartlar#267, a-kartlar#323, c-kartlar#113 |
| Sahte kırılım tuzağı (1) | MA'nın kırılıp 2 mum içinde geri alınması sahte kırılım sayılır, ters yönde işlem | 1h ve 4h | Kaybedenlerin Kitabı - Manipülasyon ve Tuzaklar - Golden Pips Generator (52 sayfa) - @esec | d-kartlar#89 |
| Tükenme sonrası kısa tetik (1) | Fiyat 10 EMA'dan aşırı uzaklaşıp hacimle dönerse tepe; 20 EMA kırılınca kısa | 1h, 4h | Hisse Senedi Ticaretinde Zafer - 2020 ABD Yatırım Şampiyonunu Stratejisi ve Taktikleri - O | a-kartlar#272 |
| Dikdörtgen kırılımı (MA seviyeleri) (1) | 20 MA, 200 MA, önceki kapanış ve gün içi aralıktan oluşan dikdörtgenin kırılımı | 5dk veya 15dk | Güniçi Trading ile Servet Oluşturmak - Maddy (29 sayfa) - @eseckal | d-kartlar#116 |

## Trend filtresi ve sıralama (59 aday)

| Strateji | Kural | Zaman dilimi | Kaynak kitap | Kart id'leri |
|---|---|---|---|---|
| Fiyat-MA tarafı (tek MA üstü/altı yön kuralı) (17) | Fiyat MA üstündeyse yalnız long, altındaysa yalnız short aday (ör. 16 ve 8-10 MA, 100 EMA, SMA 5, 100 SMA, 50 EMA, 10 EMA eğimi, 20 SMA) | 1m-5m ; 4h, 1d ; 15m, 1h, 4h, 1d (kitap her zaman dilimi onerir) ; 4h ve 1d ; 5m (kısa vade, düşük öncelik) ; 1h, 4h, 1d (15m'de gürültülü olabilir) ; 15m (scalp), 1h-4h (trend) ; 1h, 4h ; 15m ; 1h ve 4h ; 1d (kripto için 1d, 4h da denenebilir) ; 1d ; 4s (test icin 1s ile karsilastirma) ; 1d (kitapta gunluk); 4h ve 1h'ye uyarlanabilir ; 1h, 4h, 1d ; 1d, 4h | Günlük Trading Stratejilerinde İndikatörlerin Kullanımı - Lawrence Keaton (77 sayfa) - @es / İndikatörleri Birleştirerek Geliştireceğin Güçlü Stratejilerle _80_e Varan Kazanç Elde Et / 5 SMA 5 RSI Forex Trading Stratejisi (7 sayfa) - @eseckal / Teknik Analiz Dersi (182 sayfa) - @eseckal / Başarılı Traderların Sırları - İkinci Baskı - MetaStock (40 sayfa) - @eseckal / Yeni Başlayanlar İçin Forex Rehberi - Benjamin Daniel (107 sayfa) - @eseckal / Yeni Başlayanlar için Hisse Senedi Ticareti - Irvin Tarr (104 sayfa) - @eseckal / Yüksek Kazanç Oranlı Günlük Trading Kurulumları - Marcel Robbinson (70 sayfa) - @eseckal / Otomatik Trading - Kenny Scott (54 sayfa) - @eseckal / 18 Trading Şampiyonu En Yüksek Karlara Ulaşmanın Anahtarlarını Paylaşıyor (20 sayfa) - @es / Finansal Piyasada Trading Taktikleri - Performansı Artırmak İçin Matematiksel Yöntemler - / Piyasa Zamanlaması ve Hareketli Ortalamalar - Paskalis Glabadanidis (177 sayfa) - @eseckal / Madam Lim Trading Sistemi - World Class Trading Stars (50 sayfa) - @eseckal / TRADING SYSTEM COMPLETO: Come Sfruttare Al Massimo Un Trend di Mercato (Italian Edition) / Komple Trading Sistemi - Casey Stubbs (221 sayfa) - @eseckal / Kolay Anlatımlı Opsiyonlar Trading - Travis Wilkerson (Aka Trader Travis) (157 sayfa) - @e | a-kartlar#54, a-kartlar#298, a-kartlar#305, c-kartlar#235, d-kartlar#333, d-kartlar#370, d-kartlar#427, d-kartlar#974, d-kartlar#1179, d-kartlar#1401, d-kartlar#1830, d-kartlar#1996, d-kartlar#2091, d-kartlar#2145, d-kartlar#2209, d-kartlar#2462 |
| Uzun vadeli MA rejim filtresi (200 MA/SMA, 30 hafta, 10 ay, endeks) (25) | Uzun periyotlu MA (200 günlük/periyot, 40 haftalık, 10 aylık, 200 EMA, 34 EMA bandı) üstünde/altında olma durumuna göre yalnız long veya yalnız short; endeks ve makro rejim varyantları dahil | 1d (filtre), giriş için 1h/4h ; 1d (rejim), 1h/4h giriş sinyalleri ; 4h ve 1d (sinyal 15m/1h, filtre yuksek TF) ; 1d / haftalık ; 1d (haftalık için 1d'den türetilmiş) ; 1d, 4h ; 1h / 4h / 1d ; 1d (1h tarafında 200 saatlik eşdeğeri ayrıca test edilebilir) ; 1d ve haftalik teyit ; 1d (sinyal), 4h (uygulama) ; 1d ; 1d rejim, 1h/4h giris ; 1h, 4h ; 4h + 1h ; 1d/1w (aylık yeniden dengeleme) ; 1d (rejim), 4h (giriş) ; 1d (rejim), sinyal 1h/4h üzerinde uygulanabilir ; 1d (haftalık kapanışla teyit) ; 4h (yon), giris icin 4h ; 1s giris, 4s/1g onay ; 4h, 1d ; 1h-1d | Bull or Bear? Mastering Cyclical Market Strategies. / Al ve Tut Stratejisini Yenen 5 Hareketli Ortalama Sinyali - Steve Burns ve Holly Burns (32 / Trend Traderinin El Kitabı - Güçlü Trend Ticareti - James Muranno (81 sayfa) - @eseckal / Büyük Para, Az Çaba - Karlı Uzun Vadeli Yatırım için Kazandıran Strateji - Mark Shipman (1 / Swing Trading: How To Achieve The Best Income From Your Investing In The Short Term And Pr / 12 Simple Technical Indicators that Really Work Course Book with DVD (Trade Secrets (Marke / Forex Trading - Yeni Başlayanlar için Kapsamlı Rehber - Giovanni Del Toro (211 sayfa) - @e / Hareketli Ortalamalar 101 - Borsada Para Kazandıracak İnanılmaz Sinyaller (76 sayfa) - @es / Online Trading ve Yatırımın 10 Sırrı - Jim Berg ve John Atkinson (88 sayfa) - @eseckal / Uzun Vadeli Hisse Yatırımı - Jeremy J. Siegel (507 sayfa) - @eseckal / Yeni Başlayanlar için Borsa Yatırım Planı - Kevin J. Davey (120 sayfa) - @eseckal / Algoritmik Trading Kısayol Kodları - Kevin J. Davey - Orijinal (193 sayfa) - @eseckal / Buy Signals Sell Signals - Steve and Holly Burns (67 sayfa) - @eseckal / Destek Direnç Bölgeleriyle Günlük Trade - Laurentiu Damir (25 sayfa) - @eseckal / Kendi Kendine Finansal Danışman - Wesley R. Gray, Jack R. Vogel ve David P. Foulke (218 sa / Mevsimsel Hisse Senedi Piyasası Eğilimleri - Jay Kaeppel (293 sayfa) - @eseckal / Yatırımın Birinci Kuralı - Mike Turner (202 sayfa) - @eseckal / Yeni Günlük Trader Avantajı - Jon D. Markman (302 sayfa) - @eseckal / Yenilmez - Yatırım Devlerinin Kullandığı Gizli Silah Huanfang Kantitatif Fonlarına Dair Ka / Haftada 5 Saat Forex - Raghee Horner (197 sayfa) - @eseckal / H4 Zaman Diliminde 200 ve 50 EMA ile Strateji Oluşturma (3 sayfa) - @eseckal / Nasdaq Trading Stratejisi - Thabang Lebese (21 sayfa) - @eseckal / Relatif Güç ve Genişlik Analizi Kullanarak Piyasaların Üzerinde Performans Göstermek - Pra / Miracle Forex Sırları (61 sayfa) - @eseckal | a-kartlar#65, a-kartlar#84, a-kartlar#248, a-kartlar#324, b-kartlar#56, c-kartlar#164, d-kartlar#38, d-kartlar#478, d-kartlar#606, d-kartlar#662, d-kartlar#1062, d-kartlar#1271, d-kartlar#1384, d-kartlar#1724, d-kartlar#1780, d-kartlar#1807, d-kartlar#2062, d-kartlar#2220, derin_kartlar#145, d-kartlar#2390, a-kartlar#173, a-kartlar#189, d-kartlar#1819, d-kartlar#620 |
| MA dizilimi / hizalama (10) | Birden fazla MA'nın sıralı dizilimi (ör. 3>5>13>21, 9>13>50, 6>12>24>48, 10>30>100>200, EMA50>EMA100>LWMA240) ile yön ve rejim tanımı | 1d (aday), 1h/15m (tetik) ; 4h ; 1h, 4h, 1d (15m'de gürültülü olabilir) ; 1m, 5m ; 1h, 4h, 1d ; 1h ve 4h ; 4sa-1gün ; 4h ve 1d (15m/1h icin de denenebilir) | Her Operasyonda Kazanma Stratejileri - Oliver L. Velez (191 sayfa) - @eseckal / 17 Forex Trading Stratejisi - Thomas Carter (34 sayfa) - @eseckal / Kazandıran Stratejiler - TradersGPS (35 sayfa) - @eseckal / 20 Forex Stratejisi - Thomas Carter (32 sayfa) - @eseckal / Swing ve Günlük Trading - Jeremy Walters (220 sayfa) - @eseckal / Yüksek Olasılıklı İşlemler için İleri Düzey Grafik Teknikleri - Joseph R. Hooper, Aaron R. / MT4 ve MT5 Üzerinde Yüksek Kazançlı Trading Yöntemleri - Jim Brown (60 sayfa) - @eseckal / Forex Trading Sırları - Chris William (146 sayfa) - @eseckal / Coffee Grounds Trading Sistemi - P. K. Tournis (48 sayfa) - @eseckal / Emtia ve Finansal Vadeli İşlemler Ticareti - Piyasaları Ustaca Yönetmek için Adım Adım Reh | a-kartlar#5, a-kartlar#139, a-kartlar#211, a-kartlar#245, b-kartlar#26, c-kartlar#51, d-kartlar#151, d-kartlar#200, d-kartlar#1289, d-kartlar#2078 |
| Fiyat iki MA arası işlem yapmama (bant içi) (3) | Fiyat iki ortalama (ör. EMA 50 ile EMA 100, EMA 34 bandı) arasında kaldığında sinyal yok | 1h, 4h, 1d (15m'de test edilebilir ama gurultu artar) ; 1h-4h ; 15m, 1h, 4h (kripto ve hisse icin) | Forex Trend Following Strategies: How To Make Big Gains With Low Risk Currency Trading / Forex Trend Takip Stratejileri - Thomas Carter (37 sayfa) - @eseckal / Basitleştirilmiş Forex - Alpha Balde (19 sayfa) - @eseckal | a-kartlar#145, a-kartlar#149, d-kartlar#1023 |
| Piyasa evresi / rejim sınıflandırma (MA konumu ve eğimi) (4) | MA konumu ve eğimine göre trend/yatay evre ayrımı (SMA30 dört aşama, SMA10/20, 10/40 EMA, piyasa fazı) | 1d ve 4h (1h ile doğrulama) ; 1h, 4h, 1d (15m'de gürültülü olabilir) ; 1d ; 1h-1d | Yeni Başlayanlar için Teknik Analiz - Charles G. Koonitz (139 sayfa) - @eseckal / Yatırımcı için Teknik Analizin Entegrasyonu - Bc Low (139 sayfa) - @eseckal / Yeni Başlayanlar İçin Kripto Para Yatırımı ve Alım Satımı Rehberi - DIH Publications (388 / Forex - Richard Taylor (45 sayfa) - @eseckal | c-kartlar#104, c-kartlar#172, d-kartlar#546, d-kartlar#693 |

## Zarf ve bant (17 aday)

| Strateji | Kural | Zaman dilimi | Kaynak kitap | Kart id'leri |
|---|---|---|---|---|
| MA zarfı / kanal kırılımı (yüksek-düşük MA) (6) | Yüksek ve düşük fiyata uygulanan MA zarfı (SMMA55, LWMA(5) high/low, EMA(High)/EMA(Low) 5, MA kanalı) dışına kapanış veya mum taşması ile yön | M5 ve üzeri; M1 gürültülü olabilir ; M5-H4 ; 4 saat (kitap); botta 1h/4h/1d ; 1h, 4h, 1d ; 15m, 1h, 4h ; 15m ve 1h (kripto), 1h ve 4h (hisse/emtia) | Golden Strateji - Russ Horn (11 sayfa) - @eseckal / H4 EMA5 GBP Stratejisi - İngilizce ve Türkçe (20 sayfa) - @eseckal / Borsada İşe Yarayan Stratejiler - Jake Bernstein ve Elliott Bernstein (186 sayfa) - @eseck / BBMA Trading Stratejisi - John Ray (54 sayfa) - @eseckal / Karlı Kısa Vadeli Trading Stratejileri - Rakesh Bansal (193 sayfa) - @eseckal | a-kartlar#43, a-kartlar#62, a-kartlar#105, a-kartlar#141, a-kartlar#201 |
| Sabit yüzde veya ATR bantlı MA filtresi (5) | MA etrafında yüzde (ör. %1) veya ATR çarpanlı bant; bant dışı kapanış kırılım veya bant filtresi; ATR bantlı supertrend/PMax varyantı | 1h, 4h, 1d ; 1h, 4h | Algoritmik Trading Stratejileri - Scotty Ratford (83 sayfa) - @eseckal / Teknik Analiz ve Algoritmik İşlemler - Bist 100 Endeksi Üzerine Bir Uygulama - Yüksek Lisa / Stock market analysis using the SAS system : technical analysis | a-kartlar#199, c-kartlar#69, d-kartlar#193, derin_kartlar#107, ml-kartlar#26 |
| MA5/MA10 ve Bollinger orta bant teyidi (6) | MA5/MA10 zarfı (BBMA) ve Bollinger orta bant (SMA20 ya da 9 EMA) ile giriş; bant genişliği ve trend yönü filtreleri | 1m, 5m ; 1h, 4h (test edilmemiş) ; 1h, 4h ; 1h ve 4h ; 5m (1h trend filtresi ile) ; 1h, 4h, 1d | BBMA Trading Stratejisi - John Ray (54 sayfa) - @eseckal / 51 Trading Stratejisi (433 sayfa) - @eseckal / Basitleştiririlmiş Swing Trading - Richard Godwin (171 sayfa) - @eseckal / Short - Dr. Alexander Elder (132 sayfa) - @eseckal / tooI_bill / Bollinger Band Trading - Kazançlı Bir Trading Sistemi Nasıl Oluşturulur - Glenn Wilson (28 | a-kartlar#141, a-kartlar#316, b-kartlar#35, d-kartlar#52, d-kartlar#480, d-kartlar#1574 |

## Ortalamaya dönüş (17 aday)

| Strateji | Kural | Zaman dilimi | Kaynak kitap | Kart id'leri |
|---|---|---|---|---|
| MA'dan ATR/SD sapmada ters yön (10) | Fiyatın MA'dan belirli ATR katı veya standart sapma kadar uzaklaşıp momentum zayıflamasında ters işlem; hedef ortalama (VIX ve spread varyantları dahil) | 1h, 4h ; 1d sinyal, 5dk giriş ; 5dk, 1s ; 4h, 1d ; 1h ; 15m-1h (test edilmeli) ; 15m ve 1h ; 1d (ana), 4h (doğrulama) ; 1d (kitap gunluk veriyle calisiyor); kriptoya uyarlamak icin 4h/1d ; 1s, 4s, 1g | Borsa ve Piyasalar Anatomisi - Tarkan Özhan (210 sayfa) - @eseckal / Güniçi Trading ile Servet Oluşturmak - Maddy (29 sayfa) - @eseckal / Büyük Hatalar - Michael Batnick (158 sayfa) - @eseckal / Piyasa Sihirbazları - Jack D. Schwager (543 sayfa) - @eseckal / Algorithmic Trading For Beginners: Different Tools And Strategies Used In Algo Trading / Trading Sanatı - Brent Donnelly (381 sayfa) - @eseckal / Piyasaları Haritalamak - Borsa Analizi İçin Bir Rehber - Deborah Owen ve Robin Griffiths ( / Piyasa İndikatörleri - Richard Sipley (223 sayfa) - @eseckal / Pairs Trading El Kitabı - Douglas S. Ehrman (235 sayfa) - @eseckal | d-kartlar#61, d-kartlar#116, d-kartlar#379, d-kartlar#459, d-kartlar#505, d-kartlar#854, d-kartlar#1092, d-kartlar#217, d-kartlar#2479 |
| Bant dışı kapanış → orta banda/ortalamaya dönüş (7) | Bollinger veya zarf bant dışına kapanıp bant içine dönüş; hedef orta bant/MA; yatay rejimde geçerli | 1h, 4h ; 15m-1h ; 5m (scalp) ; 15m-30m ; 5m, 15m (gün içi scalp denemesi) ; 1h, 4h, 1d | Ortalama Dönüşüne Dayalı Günlük Alım Satım Stratejisi Kitabı - Rob Teally (64 sayfa) - @es / Mastering Intraday Trading: Proven Strategies for Success by Lalit Mohanty / Hero Lead Magnet Five Strategies / Teknik Analiz ve Algoritmik İşlemler - Bist 100 Endeksi Üzerine Bir Uygulama - Yüksek Lisa / Kazandıran Forex Trading Sistemi - Axi Trader - Orijinal (63 sayfa) - @eseckal / Yüksek Kazanma Oranına Sahip İndikatör ile Trading El Kitabı - Robb Teally (136 sayfa) - @ / BBMA - 1_ Forex Society - Türkçe ve İngilizce (92 sayfa) - @eseckal | a-kartlar#195, a-kartlar#256, a-kartlar#344, c-kartlar#69, d-kartlar#359, d-kartlar#1381, d-kartlar#1238 |

## Trend takibi ve iz süren çıkış (8 aday)

| Strateji | Kural | Zaman dilimi | Kaynak kitap | Kart id'leri |
|---|---|---|---|---|
| MA ile iz süren / kayan stop veya kısmi kâr (8) | Stopun 10 SMA, 20-40 MA veya EMA'yı izlemesi; 50 MA kırılımında çıkış; EMA'dan uzatmalarda kısmi kâr; sepet erken çıkışı; MA veya zarf hedefi | 1d ; 1h ve 4h, gunluk ; 1h, 4h ; 1h, 4h, 1d ; 4h ve 1d (trend), 1h'de kısa versiyon ; 5m ve 15m (gün içi, kısa vade) ; 4s | 17 Forex Trading Stratejisi - Thomas Carter (34 sayfa) - @eseckal / The Value and Momentum Trader - Grant Henning (230 sayfa) - @eseckal / Hisse Senedi Ticaretinde Zafer - 2020 ABD Yatırım Şampiyonunu Stratejisi ve Taktikleri - O / Trend Trading - Başarıya Giden Yedi Adımlı Yaklaşım - Daryl Guppy (416 sayfa) - @eseckal / Kar Almayı, Zararları Kesmeyi ve Fiyat Düşüşlerinden Yararlanmayı Öğrenin - Alexander Elde / Money Management For Traders / Başarılı Trader Olmanın Sırları - Eddie Z ve Russ Hazelcorn (210 sayfa) - @eseckal / Madam Lim Trading Sistemi - World Class Trading Stars (50 sayfa) - @eseckal | a-kartlar#139, a-kartlar#168, a-kartlar#272, a-kartlar#300, d-kartlar#171, d-kartlar#976, d-kartlar#1276, d-kartlar#2091 |

## Diğer (12 aday)

| Strateji | Kural | Zaman dilimi | Kaynak kitap | Kart id'leri |
|---|---|---|---|---|
| Adaptif / türev MA (KAMA, MOM/MA, HMA) (2) | Yön verimliliğine göre uyarlanan MA (KAMA); MOM/MA oranı ile alım zamanlaması | 1d ; 1h ve 4h (1d ile doğrulama) | Borsada İşe Yarayan Stratejiler - Jake Bernstein ve Elliott Bernstein (186 sayfa) - @eseck / Daha Akıllı Trading - Perry J. Kaufman (240 sayfa) - @eseckal | a-kartlar#105, d-kartlar#1502 |
| MA periyodu seçimi ve tür karşılaştırma (4) | Fibonacci periyotları (3,5,8,13,21), zaman dilimine göre periyot (10-20/50/100-200), SMA/EMA/WMA karşılaştırması, MA kesişim test çerçevesi | 15m, 1h, 4h ; 1h, 4h ; 15m, 1h, 4h, 1d | Hareketli Ortalamalarla Strateji Rehberi - John Person (16 sayfa) - @eseckal / Trading - Teknik Analiz Uzmanlığı - Finansal Piyasaları Ustaca Öğrenin - Rolf Schlotmann v / Forexten Para Kazanın - Stephen Benjamin (42 sayfa) - @eseckal / The Ultimate Algorithmic Trading System - Orijinal - George Pruitt (342 sayfa) - @eseckal | a-kartlar#191, c-kartlar#174, d-kartlar#2271, derin_kartlar#69 |
| MA kümelenmesi / kuyruk teorisi (2) | Birden fazla MA'nın yakınlaşma ve kesişme yoğunluğu, çok zaman dilimli MA seviyelerinin kümelenmesi | 4h ve 1d | Swing Traderlar için Zamanlama Çözümleri - Robert T.H. Lee ve Peter A. Tryde (192 sayfa) - / Hareketli Ortalamalar 101 - Borsada Para Kazandıracak İnanılmaz Sinyaller (76 sayfa) - @es | b-kartlar#21, d-kartlar#478 |
| Strateji aktivasyonu (sermaye eğrisi MA) (1) | Stratejinin sermaye eğrisi kendi kısa MA'sının üstündeyse aktif | 1d ve 4h | Trading Sistemleri - Sistem Optimizasyonu ve Portföy Oluşturma için Yeni Bir Yaklaşım - Em | d-kartlar#471 |
| Genişlik (breadth) MA ayrışması (1) | Bileşenlerin kendi MA'sının üstündeki oranı ile endeks ayrışması | 1d | Borsada Ustalaşmak - John L. Person (323 sayfa) - @eseckal | d-kartlar#694 |
| EMA dizilimi + osilatör scalp (2) | EMA'ların aşırı bölgede sıkışması (devam tuzağı) ve EMA + stokastik 1-5 dk scalp | 15m-4h ; 1m-5m | Payapa Scalping Stratejisi - Türkçe ve İngilizce (12 sayfa) - @eseckal | a-kartlar#8 |

## Yan filtre olarak MA kullananlar

- Stokastik çaprazı + EMA dizilimi ile giriş onayi — `a-kartlar#8`
- Üst zaman dilimi yönüyle hizalanmış giriş — `a-kartlar#30`
- CCI(5) asiri satim donusu ile trend yonunde giris — `a-kartlar#35`
- Ust zaman dilimi onayi (4h) ile alt zaman dilimi girisi — `a-kartlar#44`
- RSI(8) ile fiyat MA uyumunda trend yönü girişi — `a-kartlar#46`
- Osilatör giriş + çoklu hareketli ortalama trend filtresi — `a-kartlar#54`
- Uzun vadeli trend için 500/800 MA filtresi (düşük zaman dilimlerinde) — `a-kartlar#54`
- Piyasa ortamina gore gosterge secimi — `a-kartlar#70`
- 200 SMA üstünde RSI(2) geri çekilme alımı — `a-kartlar#72`
- Aşırı alım sonrası kısa satış (200 SMA altı) — `a-kartlar#72`
- MACD sifir gecisi penceresi ve 50/100 EMA ustunde kismi kapama — `a-kartlar#77`
- CCI(21) sifir gecisi ile EMA 40/80 yon filtresi — `a-kartlar#77`
- RSI + fiyat hareketli ortalamasi uyumu ile trend yonunde giris — `a-kartlar#82`
- Birincil trend yonu filtresi (karsi trend sinyallerini ele) — `a-kartlar#86`
- Endeks yönüne göre yön yetkilendirmesi — `a-kartlar#112`
- RSI'nin önceki salınım trend çizgisini kırması — `a-kartlar#119`
- Hiçbir şey yapmama (no-trade) filtresi — `a-kartlar#137`
- Bollinger alt/ust bant + stokastik asiri bolge + mum formasyonu + seviye birlesimi — `a-kartlar#139`
- Inside bar kirilimi (yone gore) ve sabit pip stop — `a-kartlar#139`
- CMF sifir cizgisi kesisimi ile EMA filtresi — `a-kartlar#147`
- Dönem bazlı rejim farkındalığı (risk-off) — `a-kartlar#170`
- Pivot noktası destek/direncinde MA ile birleşik giriş — `a-kartlar#191`
- MACD + Bollinger bant kirilimi ile trend teyidi — `a-kartlar#199`
- M1 EMA50/100 + Stokastik(5,3,3) scalp girisi — `a-kartlar#220`
- Daha yuksek zaman dilimi trend filtresi (200 EMA) — `a-kartlar#223`
- Ust zaman dilimi trend hizalamasi (1d -> 4h giris) — `a-kartlar#233`
- Rejime gore cikis modu secimi — `a-kartlar#236`
- Kırılım yönünde trendle hizalama — `a-kartlar#239`
- Williams %R ve SMMA bandi ile giris — `a-kartlar#245`
- Dakikalik gun ici trend filtresi (scalp kolu) — `a-kartlar#248`
- Yutan mum (engulfing) ile trend donus onayi — `a-kartlar#248`
- %b ile aşırı satım geri çekilmesinde limit alım — `a-kartlar#264`
- Yükseliş rejiminde sadece long geri çekilme — `a-kartlar#264`
- Üst zaman dilimi trend filtresi (uzun SMA üstü = sadece long) — `a-kartlar#267`
- Terk edilmis bebek (Abandoned Baby) + EMA(5) gunluk filtresi — `a-kartlar#292`
- Seviye birlesimli pin bar reddi — `a-kartlar#296`
- EMA 21/55 kesişimini plan bileşeni yap — `a-kartlar#304`
- Sinyal ile yon onyargisi cakisirsa sinyali gecersiz say (kontrol testi) — `a-kartlar#309`
- Kisa vadeli (1-5 dk) trend kirilim scalp kolu — `a-kartlar#327`
- Haftalık/aylık yön hizalaması filtresi — `a-kartlar#343`
- Uzun vadeli yön filtresi ile kısa işlem izni — `a-kartlar#346`
- Kısa yön yoğunlaşmasına karşı filtre — `a-kartlar#346`
- HA renk degisimi + stokastik kesisim giris filtresi — `b-kartlar#9`
- Renkli trend filtresi: kısa vade sinyali yalnızca uzun vade yönünde — `b-kartlar#21`
- Endeks rejimine gore short yon kapisi — `b-kartlar#46`
- 5-8-13 ayarli hizli SMA ve Bollinger ile scalp — `b-kartlar#53`
- Simetrik üçgen kırılımında yön onayı — `c-kartlar#21`
- Ust zaman dilimi trend filtresi (4s islemi, 1g EMA yonu) — `c-kartlar#29`
- Haftalik kural ile uzun vade yon filtresi — `c-kartlar#57`
- Uzun vadeli trend yonu filtresi — `c-kartlar#62`
- Ana trend filtresiyle ikincil trend geri cekilmelerini ayirma — `c-kartlar#64`
- Parabolik tükenme filtresi — `c-kartlar#109`
- Üst zaman dilimi izin filtresi — `c-kartlar#131`
- Nyquist sifiri ile gurultu temizleme (N=4 SMA) — `c-kartlar#154`
- Bayrak (flag) geri çekilmesi kısa devam kalıbı — `c-kartlar#172`
- Fibonacci %50 geri çekilme bölgesini onay seviyesi olarak kullanma — `c-kartlar#177`
- HTF yönüne göre LTF (1m) giriş zamanlaması — `c-kartlar#183`
- Kilit seviyede reddetme mumu teyidi — `c-kartlar#198`
- Strateji aktivasyonunu piyasa rejimine gore acip kapatma — `c-kartlar#204`
- Cekic/asili adam fitil oranli destek donusu — `c-kartlar#232`
- Yutma formasyonunu trend ve S/R ile filtrelemek — `d-kartlar#41`
- Trend zayıfken tüm pozisyonları kapatıp trend onayına kadar dışarıda kalma — `d-kartlar#135`
- Yutma mumu ile trend sonu filtresi — `d-kartlar#164`
- Göreceli güç (RS) sıralamasıyla momentum hisse seçimi — `d-kartlar#173`
- Trend icinde iç bar devam sinyali — `d-kartlar#194`
- 200 EMA ile trend yönü filtresi — `d-kartlar#211`
- Trendle hizalı işlem filtresi — `d-kartlar#214`
- Gunluk/4 saatlik ana trend ile geri cekilme ayrimi — `d-kartlar#374`
- Trend rejiminde RSI asiri alim sinyalini filtrele — `d-kartlar#468`
- Wave ile piyasa rejimine gore momentum/swing secimi — `d-kartlar#555`
- Pivot noktalarindan destek/direnc ve kesisim (confluence) bolgesi — `d-kartlar#630`
- Pivot noktasi ortalama sistemi (trend yonu filtresi) — `d-kartlar#630`
- Formasyonu aşırı alım/satım ile teyit etme — `d-kartlar#744`
- Yutan mumu yalnızca anahtar seviyede onayla — `d-kartlar#795`
- Sinyal catismasinda (cok zaman dilimi uyumsuzlugu) islem yasagi — `d-kartlar#829`
- Trend filtreli kısa zirve (200 MA altı) — `d-kartlar#859`
- Piyasa ddongusu mitlerinin sinanmasi (yukselişte alim) — `d-kartlar#908`
- Yüksek zaman dilimi trend yönü filtresi — `d-kartlar#927`
- 20 EMA ve MACD birlesik trend onayi — `d-kartlar#1056`
- Trend yönlü sinyal ile karşıt-trend sinyal ayrımı — `d-kartlar#1113`
- Yön yoğunlaşmasını trend/yatay rejim ayrımıyla yönetme — `d-kartlar#1145`
- Ucuz gorunen varligi trend aleyhine almama filtresi — `d-kartlar#1208`
- Tükenme boşluğu ters yön (fade) testi — `d-kartlar#1216`
- Short için yazılı tez ve geçerli-short tanımı — `d-kartlar#1229`
- RSI aşırılıklarında hareketli ortalama filtresiyle ortalamaya dönüş (5m-15m) — `d-kartlar#1253`
- Daha yuksek zaman dilimi trend uyum filtresi — `d-kartlar#1304`
- Mum formasyonuna gosterge onayi sarti — `d-kartlar#1332`
- Fantastik nesne: aşırı hikaye ve ivme filtresi — `d-kartlar#1370`
- Yüksek aşırı uzamış hisseden short (overextended stock) — `d-kartlar#1380`
- Yutma (engulfing) formasyonunu seviye testiyle birlikte filtrelemek — `d-kartlar#1383`
- Üçlü ekran (çoklu zaman dilimi) filtresi — `d-kartlar#1417`
- Rejim farkında strateji kapatma (yatay piyasa filtresi) — `d-kartlar#1431`
- Mr. Market: aşırı fiyat sapmasında kontrarian giriş — `d-kartlar#1449`
- Dinamik destek/direnc kenarindan tepki islemi — `d-kartlar#1497`
- Yon ile kapanis uyumu — `d-kartlar#1513`
- Pin bar'i seviye ustune yerlestirme (confluence skoru) — `d-kartlar#1513`
- Çoklu gösterge uyumu şartı — `d-kartlar#1519`
- Ortalama hareketli ortalama konumuna göre kalıp filtresi — `d-kartlar#1526`
- MACD histogram donusu ile kisa vade scalp — `d-kartlar#1534`
- Zayif sektor rejiminde o sektorden uzak durma — `d-kartlar#1589`
- Ust zaman dilimi yonune gore alt zaman dilimi girisi — `d-kartlar#1601`
- Fitil seviye dışına taşarsa mum reddi (uzun fitil) — `d-kartlar#1608`
- Kazanan pozisyona azalan boyutlu piramitleme — `d-kartlar#1613`
- Kazanan pozisyonda kademeli kapama ve son parçayı çıkış sinyaline bırakma — `d-kartlar#1660`
- Ayı piyasası rejim filtresi — `d-kartlar#1661`
- Dolar gücüne göre emtia long cezası — `d-kartlar#1709`
- Yari-pasif birikim (PAC) icin teknik analizle mod degisimi — `d-kartlar#1712`
- Yuksek zaman dilimi yon filtresi — `d-kartlar#1741`
- Kisa vade (15m-1h) BTC'ye karsi goreli guc oranı — `d-kartlar#1819`
- Fibonacci geri çekilme bölgeleri 1h/4h'de ortak seviye olarak — `d-kartlar#1856`
- Pin bar + SMA100/200 trend filtresi — `d-kartlar#1911`
- Gap sonrası sert satış ve VWAP üstü toparlanma ile uzun giriş — `d-kartlar#2090`
- Trend yonunde islem filtresi — `d-kartlar#2099`
- Duygusal kacis yerine hizli rejim ayrimi: 'gurultu mu, gercek kirilim mi?' sorusu — `d-kartlar#2161`
- Formasyon + asiri alim/satim + kritik seviye birlesimi — `d-kartlar#2205`
- Kazanç açıklaması + 200 günlük ortalama filtresi — `d-kartlar#2220`
- Yavaş stokastik (14/7/3) ve 200 SMA ile trend-uyumlu geri çekilme filtresi — `d-kartlar#2288`
- Uc zaman dilimi ekran sistemi (trend + giris) — `d-kartlar#2327`
- Parabolik (blowoff) faz tespiti ile yeni giris engeli — `d-kartlar#2398`
- Ayi rejiminde sahte toparlanma (bear rally) shortu — `d-kartlar#2422`
- Spread üzerinde teknik göstergeler — `d-kartlar#2479`
- Kısa zaman dilimi için 5 dakikalık fraktal kırılım (düşük öncelik) — `d-kartlar#2507`
- Ada tersine dönüşü (island reversal) tespiti — `d-kartlar#2514`
- Kademeli ölçekleme (1-2-3-4 birim) ve 200 günlük MA filtresi — `derin_kartlar#21`
- Bileşik göstergeler (RSI+MACD, RSI+MA, RSI+Bollinger) — `derin_kartlar#101`
- 200 SMA trendi + kısa RSI aşırı satım geri çekilmesi — `ml-kartlar#5`
- Kisa vadede (5m) RSI + 200 EMA + 1m MACD birlestirilmis scalp girisi — `ml-kartlar#30`
- Trend filtresi ile formasyonu birlestirme (RSI/hareketli ortalama) — `ml-kartlar#31`

## Atılanlar (MA çekirdeği yok)

- Üçgen/kama sıkışması ile kırılım yönü tahmini — `a-kartlar#91`
- ADX-MACD ayrışma (divergence) filtresi — `a-kartlar#96`
- Kama (wedge) kenarından sıçrama — `a-kartlar#101`
- Bollinger bant dışına taşma sonrası hızlı geri dönüş (aşırı ısınma) — `a-kartlar#106`
- Yüksek zaman dilimi momentum yönü filtresi — `a-kartlar#244`
- Paralel kanal ve kama sinirlarina yakinlik — `a-kartlar#287`
- Sektör/tema ETF'leri ile dolaylı takip — `b-kartlar#27`
- Düşen/yükselen kama kırılımı — `c-kartlar#1`
- Kama içinde sahte kırılım sonrası dönüş — `c-kartlar#1`
- Üç itmeli kama (wedge) tersine dönüşü — `c-kartlar#119`
- Uc itmeli kama (wedge) donusu — `c-kartlar#138`
- Gecikmeli gösterge yerine fiyat kırılımında erken giriş — `c-kartlar#157`
- Bayrak/kama kirilim hedefi olcumu — `c-kartlar#207`
- Impulse renk rejimi: yeşil/kırmızı/mavi — `d-kartlar#52`
- Kredi genişleme rejimi filtresi — `d-kartlar#187`
- Sıfır çizgisi ile yön dengeleme filtresi — `d-kartlar#278`
- Kama (wedge) kalıbı kırılım takibi — `d-kartlar#295`
- Formasyon hedef olcumu (olculu hareket) — `d-kartlar#404`
- Kama (wedge) kirilimi sonrasi likidite avi ve donus — `d-kartlar#581`
- Kuvvet alanı analizi ile sinyal gerekçe kontrolü — `d-kartlar#642`
- Haber anahtar kelimesi + düşük hacim momentumu (mesai sonrası) — `d-kartlar#643`
- Trend x volatilite iki boyutlu rejim matrisi — `d-kartlar#702`
- Daralan kama (diyagonal) bitişinde hacim düşüşü ve fırlatma kırılımı — `d-kartlar#883`
- Megatrend temalı sepet rotasyonu — `d-kartlar#1201`
- Kama formasyonu tespiti — `d-kartlar#1301`
- Kama içinde 5 dakikalık uç noktalardan scalp — `d-kartlar#1313`
- Formasyon tanımlarının (kulplu fincan, kama, bayrak) sistematik kodlanması — `d-kartlar#1678`
- Yutan mum (engulfing) trend dibinde — `d-kartlar#2235`
- Iki MACD cizgisi uyumsuzlugu (nadir) — `d-kartlar#2327`
- MACD sıfır çizgisi geçişiyle rejim filtresi — `d-kartlar#2428`
- Celisen senaryo kapisi (belirsizlik filtresi) — `d-kartlar#2501`
- Batch normalization (EMA tabanlı) — `derin_kartlar#1`
- Yön/kenar kural koşulu ile çıkış kombinasyonu (MA + stop) — `derin_kartlar#14`
- Gerçekleşen ve ima edilen volatilite tahmini (EWMA, GARCH, HMA-VIX) — `derin_kartlar#103`
- Zikzak desen tanıyıcıları (baş-omuz, çift/üçlü tepe, bayrak, flama, kama) — `derin_kartlar#152`
- Sonlu durum makinesi (FSM) ile ajan tasarımı ve kurtarma — `derin_kartlar#157`

## Sayım özeti

- Toplam aday: 395
- Çekirdek (aday bazında): 231; birleştirilmiş strateji satırı: 34
- Yan filtre: 128
- Atılan: 36
- Kontrol toplamı: 395 (= 395)
