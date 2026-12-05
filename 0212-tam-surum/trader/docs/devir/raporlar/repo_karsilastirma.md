# Diğer botlara göre neredeyiz? (28 Kasım 2026)

**Kısa cevap:** Araştırma disiplini, veri temizliği ve işletme tarafında incelediğimiz küçük botların çoğundan ilerideyiz, ciddi olanlarla aynı çizgideyiz. Ama iki şeyde gerideyiz ve ikisi de önemli: (1) **gerçek borsada hiç emir doldurmadık**, (2) **ML'nin "ben öğrendim" sınavı çok zayıf**. Ayrıca bugün ML, başta kendi koyduğumuz bir kuralı (ML pozisyon büyütemez) çiğniyor. Botun para kazandığına dair kanıt henüz yok; bu rapor yalnız yöntem ve yapı karşılaştırmasıdır.

**Yöntem notu (dürüstlük için):**
- Bu oturumda yardımcı ajan başlatma aracı yoktu; işi tek başıma yaptım (dosyalar ve kod doğrudan okundu).
- GitHub erişimi kapalıydı; büyük çatıların (freqtrade, qlib, nautilus vb.) **bugünkü** sürüm/yıldız bilgisi yenilenmedi. Onlar hakkındaki satırlar bilinen, yerleşik özelliklerine ve Kasım'daki kendi klon incelememize dayanır.
- Kod hakkındaki her iddia dosyada doğrulandı (dosya adları parantez içinde). Hiçbir test/bot çalıştırılmadı.

---

## 1. Hangi repolar, hangi dersler

**Tarama:** 6 turda ~246 repo tarandı; 16'sı satır satır okundu, 83 öneri 25 maddeye indirildi (`repo-denetim-onay-listesi.md`, 17 Kasım).

| Kaynak | Ne aldık | Nasıl |
|---|---|---|
| Aurum v2 (MIT) | Şans düzeltmeli ölçüler (DSR, PBO), sızıntısız zaman bölmeleri | **Kod** (`trader_core/stats/`) |
| regime-trading-bot (MIT) | Gösterge ve piyasa durumu iskeleti | **Kod** |
| freqtrade / FreqAI (GPL) | Kağıt-geri test tutarlılığı, art arda stop molası fikri | Fikir; freqtrade 17 Kasım'da tamamen çıkarıldı, kendi motorumuz var |
| forex-gold (AGPL) | Rastgele giriş kıyası, almadığımız işlemi gerçek çıkışla puanlama, çıkış karnesi | Fikir |
| qlib (MIT) | "Yeni model eskisinden gerçekten iyi mi", coinler arası birliktelik | Fikir |
| MATS, AETS, FTMO-Bot, polymarket, alphastrike | Ön kayıtlı değerlendirme planı, günlük sapma izleyicisi, kapı karnesi | Fikir |
| FinRL ve diğer RL repoları | Hiçbir şey | Bilerek kapsam dışı |

**En önemli dersler (o günkü sözlerimizle):**
1. Hiçbir botta "sihirli yöntem" yok; hızlı öğrendiğini söyleyenler zarar etmiş ya da kapatılmış.
2. Önce ölç, sonra kural yaz; ölçüyü sonucu görmeden yaz (ön kayıt).
3. Almadığımız işlemin sonucunu da gerçek çıkış kuralıyla hesapla.
4. Girişimiz yazı-turadan iyi mi, onu sına.
5. **ML yalnız işlem eler; pozisyon boyutu belirlemez** (kaynak botlarda zarar ettirdi).
6. Sınırsız ayar taraması ve "her gün kendini yenileyen model" alınmaz.

**Önemli bir değişiklik:** Bu dersler 17 Kasım'daki bot için yazıldı (10 coin, tek strateji, LLM vetosu, ders servisi). 23-27 Kasım'da bot baştan kuruldu (14 enstrüman, 55 kurulum, sıfırdan öğrenen ML1). Derslerin bir kısmı yeni bota taşındı, bir kısmı (ör. madde 5) geride kaldı.

---

## 2. Karşılaştırma tablosu

"Onlar" = o konudaki en iyi örnek. İleride / Eşit / Geride bize göre.

| Konu | Biz bugün | Onlar (en iyi örnek) | Durum |
|---|---|---|---|
| Ön kayıt, canlıya geçiş şartları | 6 şart koda yazılı: 300 işlem, güven alt sınırı > 0, rastgele girişin %90'ından iyi, masraf 1,5 katında da artı, 2 piyasa durumu, düşüş sınırı (`tur1_olcum.py`) | Çoğunda hiç yok; birkaç ciddi repoda benzer | **İleride** |
| Sızıntı temizliği (model geleceği görmesin) | İzin listesi + yasaklı alanlar; denetim-2 sızıntı bulmadı | FreqAI kullanıcılarında sık yapılan hata; freqtrade'in hazır "ileriye bakma" tarayıcısı var | **Eşit / hafif ileride** |
| Etiket (model neyi öğreniyor) | Gerçek çıkışla net sonuç (ücret + fonlama dahil); kural aday üretir, ML eler | López de Prado "meta-etiketleme" ile aynı fikir; çoğu repo sabit ufuklu basit etiket | **Eşit / ileride** |
| Almadığımız işlemden öğrenme | Var (27 Kasım, `ml1_sanal.py`) | Çok az repoda var | **İleride** (ama 4. bölüm madde 4'e bakın) |
| ML sınavı | Tek sınav: en yeni %20 (200 işlemde ~40 satır); geçemezse +100'de yeniden dener | qlib: kayan pencereli çok dönemli sınav; López de Prado: arındırılmış çapraz doğrulama; FreqAI: kayan yeniden eğitim | **Geride** |
| Olasılık ayarı (kalibrasyon) | Üretimde yok; ham puan riski 0,5 / 1 / 1,5 yapıyor | López de Prado: önce kalibre et, sonra boyutla | **Geride** |
| Model girdilerinde kayma izleme | Yok (izleyici işlem sıklığı/maliyet/kâr-zarara bakıyor) | FreqAI: aykırı veri tespiti hazır geliyor | **Geride** |
| Örnek sayısı | 200 işlem, 63 girdi, 162 kol | qlib/FreqAI on binlerce satırla eğitir | **Geride** (yapısal; ancak zamanla düzelir) |
| Gerçek borsa deneyimi | Sıfır. Canlı kod hiç koşmadı; kayma varsayım | freqtrade, hummingbot, nautilus: yıllarca canlı kullanım | **Çok geride** |
| Dolum gerçekçiliği | 1 dakikalık mum, sabit kayma varsayımı; mumu gelmeyen dakikada stop bakılmıyor (denetim-3 B7) | nautilus: emir defteri ve gecikme benzetimi | **Geride** |
| Risk kuralları | İşlem başı risk, küme tavanları, tasfiye mesafesi kapısı, stop tabanı, kapat/duraklat anahtarı | Çoğunda düz pozisyon sayısı; freqtrade'de hazır korumalar | **İleride / eşit** |
| Test ve otomatik kurulum | ~5.650 test fonksiyonu (çoğaltmalarla 8.000+), otomatik kurulum, mutabakat, sağlık kontrolü | freqtrade/nautilus benzer; küçük repolarda yok | **Eşit** (küçüklere göre ileride) |
| Güvenlik | Sunucu, tek bir GitHub dalına yazabilen herkese yönetici yetkisi veriyor; pano açık; Telegram tek adım (denetim-3) | Büyük projeler sürüm imzalı, elle güncellenir | **Geride** |
| İzleme (pano, Telegram, günlük rapor) | Var, kapsamlı | freqtrade: olgun arayüz | **Eşit** |
| Tasarım istikrarı | 11 günde iki kez köklü değişti (740 commit) | Olgun projeler yavaş değişir | **Geride** |

---

## 3. Güçlü yanlarımız

1. **Kendimizi kandırmamak için kurallar koda yazılı.** Canlıya geçiş şartları sonuç görülmeden sabitlendi. İncelediğimiz 246 reponun çoğunda bu yok.
2. **Rastgele giriş kıyası her gün koşuyor.** "Girişimiz yazı-turadan iyi mi" sorusuna veri birikince dürüst cevap alacağız.
3. **Model doğru soruyu öğreniyor.** "İşlem masraflar sonrası kazandı mı" (gerçek çıkışla). İlk denememizde (19c) soru yanlıştı; düzeltildi.
4. **Sızıntı yok** (bağımsız denetimle doğrulandı).
5. **Model sınavı geçemezse yayımlanmıyor**, bozulursa bir öncekine dönüyor. Bu, denetim-2'nin "yüksek" bulgusuydu; kapatılmış.
6. **Risk tarafı sıkı:** küme tavanları, tasfiye mesafesi kapısı, kapat/duraklat anahtarı hata halinde güvenli tarafa düşüyor.
7. **Bağımlılık az** (hazır çatı yok, kilitli paketler); kodun tamamı bizim elimizde.

---

## 4. Kalan zayıflıklar (önem sırasıyla)

1. **Hiç gerçek dolum görmedik.** Bütün sonuçlar kağıt üstünde; kayma bir tahmin. İşlem başı kâr inceyse birkaç baz puan sonucu tersine çevirir. Büyük çatıların asıl üstünlüğü budur ve bunu kod yazarak kapatamayız, ancak testnet ve küçük canlıyla.
2. **ML sınavı zayıf, şansa açık.** 200 işlemde sınav ~40 satır. 40 satırda hiçbir şey bilmeyen bir model bile "rastgeleden iyi" şartını (AUC > 0,5) kabaca iki denemede bir geçer; ikinci şart (log-kayıp) bunu azaltır ama ne kadar azalttığı ölçülmedi. Üstelik her +100 işlemde yeniden deneniyor ve deneme sayısı cezası yok: yeterince denenince işe yaramayan model de geçer. Daha sağlam sınav kodu depoda duruyor (`stats/splits.py`) ama üretimde kullanılmıyor.
3. **ML pozisyon büyütüyor, olasılığı ise ayarlanmamış.** Model "%70 eminim" derse risk 1,5 katına çıkıyor (`engine.paper.json`). Bu puanın gerçekten %70 anlamına geldiği hiç ölçülmedi. 17 Kasım'da tam bunu "önerilmiyor" listesine yazmıştık.
4. **Gölge işlemler gerçek işlemle aynı değil.** Almadığımız işlemin sonucu 15 dakikalık mumla, varsayılan ayarla hesaplanıyor; gerçek işlem 1 dakikalıkla. İkisi eğitimde aynı ağırlıkta (1,0) ve aradaki fark ölçülmüyor. Sınav kümesi de gölge satır içerebiliyor.
5. **Çok kol, az veri.** 162 kol, 200 işlem: kol başına ortalama 1-2 işlem. Hangi kurulumun işe yaradığını ayırmak aylar sürer; bu arada bazıları şans eseri iyi görünecek.
6. **Model girdileri izlenmiyor, eski modeller saklanmıyor.** Piyasa değişip girdiler kayarsa uyarı yok. Yalnız "etkin" ve "son iyi" model duruyor; geçmişe dönük karşılaştırma yapılamaz.
7. **Kağıt borsa bazı stopları kaçırabiliyor** (mum gelmeyen dakika). Bu, hem sonucu hem ML etiketini iyimser kirletir; büyüklüğü ölçülmedi.
8. **Güvenlik açıkları canlıdan önce kapanmalı** (tek dala güvenen otomatik güncelleme, açık pano, Telegram tek adım). Kağıtta zarar yok, canlıda var.
9. **Sık değişen tasarım.** 11 günde 44 enstrümandan 14'e, LLM vetosundan ML1'e geçtik. Her değişiklik sayacı sıfırlıyor; "200 işleme kadar kural dondurma" kararı bu yüzden doğru ve korunmalı.

---

## 5. En değerli 7 iyileştirme

"Dondurmaya uyar" = işlem kurallarına dokunmaz, 200 etiketli işlem beklenmeden yapılabilir.

| # | İş | Değer | Emek | Dondurma |
|---|---|---|---|---|
| 1 | **ML sınavını güçlendir:** tek %20 yerine çok dönemli sınav (kod hazır: `stats/splits.py`), sonuca güven aralığı, her yeniden denemede çıtayı yükselt. İlk deneme (200) gelmeden yazılmalı. | Çok yüksek | Küçük-orta | **Uyar** (yalnız yayın kapısını sıkılaştırır) |
| 2 | **Puan-sonuç karnesi:** her adayın ML puanı ile gerçek sonucunu yan yana kaydet; "model %70 dediğinde gerçekten %70 mi" tablosu. | Yüksek | Küçük | **Uyar** (yalnız ölçüm) |
| 3 | **Risk bantlarını karne kanıtlayana kadar düz %1'e çek.** | Yüksek | Çok küçük (ayar) | **Beklemeli / sahip kararı** (işlem kuralı değişir; bantlar zaten ilk model yayımlanınca devreye girer, karar o eşikte verilebilir) |
| 4 | **Gölge-gerçek uyum ölçümü:** alınan işlemleri de gölge hesabından geçir, farkı raporla; fark büyükse gölge ağırlığını düşür. | Yüksek | Orta | **Uyar** (ölçüm); ağırlık değişimi ML ayarıdır, işlem kuralı değil |
| 5 | **Testnette gerçek dolum ölçümü:** kağıtla yan yana, kayma varsayımını gerçekle karşılaştır. | Çok yüksek | Orta-büyük | **Uyar** (kağıt kuralları değişmez); gerçek para ise 300 işlem şartını **bekler** |
| 6 | **Canlı öncesi güvenlik paketi:** dal koruması/imzalı sürüm, pano parolası, Telegram ikinci adım; kağıt borsada kaçan stop düzeltmesi. | Yüksek (canlı için şart) | Orta | **Uyar** (stop düzeltmesi hata onarımıdır; sonuçları hafif değiştirir, tarihi not edilmeli) |
| 7 | **Kolları budama:** kurulum karnesi (çoklu deneme düzeltmeli), işe yaramayanı emekli et, yeniden ayarlama yapma. Yanına girdi kayması uyarısı ve model arşivi. | Orta-yüksek | Orta | Karne, uyarı, arşiv **uyar**; kol kapatmak **beklemeli** (200 sonrası) |

**Sıra önerisi:** 1 ve 2 hemen (ilk model denemesinden önce yapılmazsa değerini kaybeder), sonra 4 ve 6, paralelde 5. Madde 3 ve 7'nin kural kısmı 200 işlem eşiğinde sahip kararıyla.

**Büyük çatılardan almamamız gerekenler değişmedi:** sınırsız ayar taraması, büyük sinir ağları, pekiştirmeli öğrenme, her gün sınavsız yenilenen model. Bunlar 200 işlemlik veriyle zarar verir.
