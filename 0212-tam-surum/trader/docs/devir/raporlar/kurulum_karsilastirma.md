# 55 kurulum, 3 zaman dilimi: başkaları nasıl yapıyor, biz neredeyiz? (28 Kasım 2026)

Kaynak: kodumuz (H2), kendi araştırma notlarımız (H1), güncel çerçevelerin GitHub sayfaları (H3).
Genel repo kıyası ayrı raporda: `scratchpad/repo_karsilastirma/rapor.md` (burada tekrarlanmadı).

**İşaretler:** `?` = bu turda sayfası açılamadı ya da sayfada yazmıyordu; genel bilgiye dayanır, doğrulanmadı (şüphe).
freqtrade.io, docs.jesse.trade ve nautilustrader.io sitelerine erişilemedi; yalnız GitHub sayfaları okundu.

## 0. Önce kendi rakamlarımızı düzeltelim (koddan)

| Söylediğimiz | Kodda olan |
|---|---|
| 4 aile | Kodda 11 aile öneki, ML için 18 "fikir grubu". 4 aile sizin kafanızdaki üst başlık; kodda böyle bir alan yok. |
| 55 kurulum × 14 enstrüman × 3 dilim = 162 kol | 162 = kurulum × dilim (1s 55, 4s 54, 1g 53). Enstrüman çarpan değil; her kol 14 enstrümanın hepsine bakar. Yani gerçekte ~2.270 "kol-enstrüman" köşesi var. |
| Model "net R" öğreniyor | Model yalnız **kazandı mı / kaybetti mi** (net R > 0) öğreniyor. +0,1R ile +3R aynı sayılıyor. |
| ML: 18 grup + oynaklık | 63 girdi: 21 fiyat hareketi, 8 rejim, 5 oynaklık, 4 teyit, 18 grup, 3 zaman dilimi, 4 stop/hedef. Enstrüman girdi değil. |
| 15 dk yalnız çıkış kontrolü | Giriş kolu değil, doğru. Ama motorun karar adımı da 15 dk (çıkışla sınırlı olduğu ayrıca doğrulanmadı, şüphe). |

Kurulum dağılımı dengesiz: 55'in 43'ü dört kütüphaneden (IN1 17, GF1 13, MF1 8, PA2 5); kalan 12'si eski 7 koldan.

## 1. Karşılaştırma tablosu

| Boyut | Biz | freqtrade + FreqAI | qlib | FinRL | jesse | Meta-etiketleme (López de Prado) | nautilus | Durum |
|---|---|---|---|---|---|---|---|---|
| Aday nasıl üretilir | 55 elle yazılmış kural adayı üretir | Tek strateji dosyası; ML tahmini kuralın içinde kullanılır | Kural yok; 158/360 hazır "faktör" | Kural yok; ajan doğrudan al/sat öğrenir | Tek strateji sınıfı | Bir "birincil" kural + onu eleyen ikinci model | Yalnız motor; strateji size kalır | **Eşit** (meta-etiketleme çizgisindeyiz; onlarda 1 kural, bizde 55) |
| Strateji sayısı, tekrar | 55 kurulum, 162 kol; aynı olay tekilleştirmesi var | Genelde 1 strateji | Faktörler çok ve birbirine benzer; ayıklamayı model yapar ? | 1 ajan (topluluk yalnız makalede) | 1 | 1 birincil kural | – | **Farklıyız**: kimse bu kadar kural taşımıyor. Çeşitlilik artı, kol başına veri eksi |
| Çoklu zaman dilimi | Her dilim ayrı kol; üst dilim teyidi yok (yalnız 4s rejim) | Üst dilim verisi tek modele ek girdi olur ? (notumuz: ml-faz-tasarimi.md:39) | Tek dilim (günlük) ? | Ele almıyor | Tek stratejide çoklu dilim | Konu dışı | Çoklu mum aboneliği ? | **Geride** (üst dilim bilgisini modele vermiyoruz) |
| ML'nin rolü | Yalnız eler + pozisyon boyutu | Doğrudan fiyat tahmini | Doğrudan getiri tahmini ? | Pekiştirmeli öğrenme | Giriş kapısı (olasılık eşiği) | Yalnız eler + boyut | ML kapsam dışı | **Eşit / önde** (en savunulabilir rol; jesse ve López de Prado ile aynı) |
| Girdiler | 63, elle seçilmiş | "10 bin+" girdi mümkün | 158-360 faktör | Fiyat + göstergeler ? | Kullanıcı seçer | Kullanıcı seçer | – | **Önde** (az girdi, az veriye uygun) |
| Etiket | Gerçek çıkıştan kazandı/kaybetti, masraf dahil; alınmayanlar gölge hesapla | Sabit ufuklu ileri fiyat (kullanıcı tanımlı) | Sonraki mum getirisi | Ödül (portföy değişimi) ? | Doğrulanamadı | Üçlü bariyer (stop/hedef/süre) ? | – | **Önde** (gerçek çıkış en dürüst etiket); eksik: büyüklük yok |
| Parametre başına örnek | İlk denemede 200 işlem / 63 girdi ≈ 3; sert ridge (50) telafi ediyor | Yıllarca mum, çok girdi | Yüzlerce hisse × yıllar | Yıllarca mum | Kullanıcıya bağlı | Kural yok; uyarı var ? | – | **Geride** (en zayıf noktamız; kaynak: sıfırdan öğrenme kararı) |
| Enstrümanları havuzlama | Tek model, 14 enstrüman bir arada; enstrüman girdi değil | Genelde çift başına ayrı model ? | Tam havuz (500 hisse) | Çoklu varlık portföyü ? | Yok | Konu dışı | – | **Eşit** (az veriyle tek doğru yol; kripto/hisse/metal farkını model göremiyor) |
| Rejim | 4s rejim: 8 girdi + kurulum başına izin listesi | Sık yeniden eğitim | Kayan pencereli yeniden eğitim | Ele almıyor | Yok | Konu dışı | – | **Önde** (hem kural hem girdi) |
| Büyük strateji hayvanat bahçesinde aşırı uyum | Model için: zaman sıralı sınav, ambargo. Kurulumlar için: çoklu deneme düzeltmesi **yok**; saklı dönem açıldı | Ele almıyor | Doğrulanamadı | Ele almıyor | Parametre taraması var, önlem yok | Arındırılmış sınav, DSR, PBO (yöntemin sahibi) ? | – | Çerçevelere göre **önde**, López de Prado ölçütüne göre **geride** |

Notlarımızdaki küçük repolardan: yalnız eleyen ML kullananlar (shoaib, pettekay, flukelaster) bizimle aynı çizgide; DSR/çoklu pencere kapısı olanlar (the-trader-bot, trialgate, guarded-trader) aşırı uyum konusunda bizden ileride (tur6-karsilastirma/D-sentez.md:22). Notlar 26.11 öncesi tasarımı (44 enstrüman, 4 dilim) anlatır; tarihçe olarak okunmalı.

## 2. Artılarımız

1. **ML'ye doğru işi verdik.** "Fiyat nereye gider" değil, "bu aday alınmalı mı" sorusu. Kaynakların en savunduğu rol bu; jesse de aynı yöne gitmiş.
2. **Etiket gerçek.** Model, kendi stop/hedef/masrafımızla biten işlemin sonucunu öğreniyor. Diğerleri "N mum sonra fiyat" gibi kağıt hedefler kullanıyor.
3. **Çeşitli aday kaynağı.** Trend, dönüş, fiyat hareketi, mum: tek stratejiye bağlı değiliz; bir aile sustuğunda diğeri çalışabilir.
4. **Az ve anlamlı girdi + sert fren (ridge).** 10 bin girdili yaklaşımlara göre az veriye çok daha uygun.
5. **Aynı olay iki kez sayılmıyor** (aynı enstrüman, yön, dilimde 3 mum içinde). Çoğu çerçevede böyle bir kavram yok.
6. **Alınmayan adaylardan da öğreniyoruz** (gölge). Modelin yalnız kendi seçtiklerini görme sorununu azaltır.
7. **Rejim iki katmanlı**: kural izin listesi ve model girdisi.

## 3. Eksilerimiz

1. **Çok kol, az veri (en büyüğü).** 162 kol × 14 enstrüman; ilk model 200 işlemde denenecek, girdi başına ~3 örnek. Model büyük ihtimalle uzun süre "kararsız" kalır; kurulumları birbirinden ayırmak aylar alır.
2. **Kurulumlar için şans düzeltmesi yok.** 55 kurulum arasından bazıları sırf şansla iyi görünecek. DSR/PBO ya da deneme sayısı cezası kodda yok. (Önceki rapor madde 7 buna "kurulum karnesi" önermişti.)
3. **Saklı dönem artık bağımsız değil.** Aşağıda, bölüm 5.
4. **Dilimler arası tekrar ölçülmüyor.** Tekilleştirme anahtarında dilim var: aynı hareket 1s ve 4s'te ayrı olay sayılır. Aynı olay iki satır olarak eğitime girerse veri olduğundan fazla görünür. Büyüklüğü bilinmiyor.
5. **Üst dilim bilgisi kullanılmıyor.** 1s adayına "günlük trend ne yönde" bilgisi girdi olarak verilmiyor; FreqAI'nin temel fikri bu.
6. **Etiket büyüklüğü atıyor.** Çok küçük kazançlarla az sayıda büyük kayıp varsa model "iyi" der ama kasa erir.
7. **Model enstrüman türünü görmüyor.** Kripto, hisse, altın tek kalıpta; tür farkı varsa yakalayamaz.
8. **Dengesiz kütüphane.** 55 kurulumun 30'u iki kütüphaneden (IN1, GF1); işlemlerin çoğu oradan gelirse model fiilen onları öğrenir.
9. **Belge ile kod dili ayrışmış** (4 aile / 11 önek / 18 grup; "162" hesabı). Karar verirken yanıltır.

## 4. İyileştirmeler

**Önceki raporda zaten var, tekrar etmiyorum:** çok dilimli ML sınavı, puan-sonuç (kalibrasyon) karnesi, gölge-gerçek uyum ölçümü, testnet dolumları, model arşivi ve girdi kayması uyarısı, kaçan stop düzeltmesi, çoklu deneme düzeltmeli kurulum karnesi. Hepsi geçerli; 1 ve 2 hâlâ en acil.

**Bu karşılaştırmadan çıkan yeniler:**

| # | İş | Neden | Etiket |
|---|---|---|---|
| 1 | **Dili tekleştir:** belgelerde "55 kurulum, 18 fikir grubu, 3 dilim, 162 kol, 14 enstrüman" yaz; 4 ana aileyi 18 grubun üst başlığı olarak tabloya bağla. Etiketi "kazandı/kaybetti" diye an. | Yanlış rakamla karar verilmesin | **Dondurmaya uyar** (yalnız belge) |
| 2 | **Dilimler arası tekrar ölçümü:** aynı enstrüman+yönde 1s/4s/1g'de birbirine yakın kaç aday çıkıyor, sonuçları ne kadar aynı? "Gerçek bağımsız olay sayısı"nı raporla. | 200 işlem aslında kaç bağımsız örnek, bilmiyoruz | Ölçüm **dondurmaya uyar**; tekilleştirme anahtarını değiştirmek **200'ü bekler** |
| 3 | **Deneme defteri + yeni saklı dönem ilanı:** bugüne kadar denenen kurulum/varyant/ayar sayısını yaz; "bağımsız sınav = 26.11 sonrası kağıt işlemler" diye sabitle. | DSR ileride ancak deneme sayısı biliniyorsa hesaplanır; eski saklı dönem kullanıldı | **Dondurmaya uyar** (kayıt) |
| 4 | **Üst dilim ve enstrüman türünü şimdiden kaydet, sonra dene:** her adayın yanına günlük/4s trend yönü ve küme (kripto/hisse/metal/enerji) sütunu yazılsın; modele girmesin. 200'de "girdi olunca sınav iyileşiyor mu" bakılır. | Geride olduğumuz iki boyut; veriyi şimdi toplamazsak sonra geri gelmez | Kayıt **dondurmaya uyar**; modele girdi yapmak **200'ü bekler** |
| 5 | **Yalın model kuru koşuda yan yana:** ~20 girdili (grup + dilim + birkaç oynaklık/rejim) ikinci model yalnız puan yazsın, karar vermesin. | Girdi başına örnek 3'ten ~10'a çıkar; hangisi daha iyi, veriyle görülür | **Dondurmaya uyar** (kuru, karar etkilemez); etkin modeli değiştirmek **200'ü bekler** |
| 6 | **Büyüklüğü de karneye yaz:** model "evet" dediği işlemlerde ortalama R ve en kötü %10; ileride büyüklük ağırlıklı etiket denemesi. | Kazanma oranı iyi ama kasa eriyen durumu erken görmek | Karne **dondurmaya uyar**; etiketi değiştirmek **200'ü bekler** |
| 7 | **Kütüphane payı tavanı kararı:** işlemlerin ne kadarı IN1/GF1'den geliyor, izle; tek kütüphane %50'yi aşarsa sahip kararı. | Dengesizlik modeli tek aileye kilitlemesin | İzleme **dondurmaya uyar**; tavan koymak **200'ü bekler** |

Yapmamamız gerekenler değişmedi: kurulum sayısını artırmak, sınırsız ayar taraması, pekiştirmeli öğrenme, binlerce girdi.

## 5. Saklı dönem (holdout) şüphesi: doğrulandı, ama canlı ML1'i etkilemiyor

- **Gerçek mi?** Evet, ve bilinçli. 23.11.2026'da sizin kararınızla kilit açıldı (`trader/src/trader_engine/holdout.py:12-15`, `trader/src/trader_ml/config.py:10-15`). Kilit açıkken eğitim kesimi veri sonuna kayıyor; yani Mayıs-Ekim 2026 artık araştırma ve eğitim tarafından okunabiliyor. Kodda not: "bağımsız sınav hakkı bilerek terk edildi".
- **Canlı (kağıt) ML1'i etkiler mi?** Hayır. Canlı öğrenici (`trader/src/trader_engine/ml1_ogren.py:36-37`) yalnız girdi ve model modüllerini kullanıyor; kilit/takvim modüllerini hiç çağırmıyor. Geçmiş veriyle eğitilmiş tohum model yok; yalnız 26.11 sonrası kendi kağıt işlemlerinden öğreniyor ve kendi sınavını en yeni %20 ile yapıyor.
- **Neyi etkiler?** Yalnız araştırma/backtest: Mayıs-Ekim 2026 üzerindeki hiçbir geçmiş test sonucu artık "görülmemiş veri" kanıtı sayılamaz. Dolaylı etki: 55 kurulum bu dönem görülerek seçildiyse, kurulum listesi o döneme biraz fazla uymuş olabilir. Tek temiz sınav bundan sonraki kağıt işlemlerdir (iyileştirme 3).
