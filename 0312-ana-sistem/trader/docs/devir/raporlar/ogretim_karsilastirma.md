# Başkaları makineyi nasıl eğitiyor, biz nasıl eğitiyoruz? (28 Kasım 2026)

**Soru:** Biz 55 kurulum verdik, "işlem aç, sonucundan öğren" dedik. İncelediğimiz 20 repo makineyi nasıl eğitiyor?

**Kısa cevap:** 20 reponun 15'i makineyi **geçmiş fiyat verisiyle** eğitiyor; kendi işlemlerinden öğrenmiyor. Bizim gibi yalnız kendi işlemlerinden öğrenen **tek** repo var (forex-gold); iki repo da karışık (MATS, polymarket). Yani azınlıktayız. Bu yanlış yolda olduğumuz anlamına gelmiyor: bize en çok benzeyen iki repo, "almadığımız işlemi de puanla" çözümünü bizimle aynı şekilde kurmuş. Ama ikisinin de kendi yazdığı sonuç ortak: **filtre, kazandırmayan bir kurulum havuzunu kurtaramıyor.**

**Nasıl çalışıldı:** 4 yardımcı okuma yaptı; önemli iddiaları ben yerel kodda tekrar kontrol ettim. "Doğrulandı" yazanlar benim baktıklarım. Kendi rakamlarımız da koddan doğrulandı (aşağıda).

---

## 0. Önce kendi tarafımız (koddan doğrulandı)

| Dediğimiz | Kodda | Not |
|---|---|---|
| 63 girdi | 63 | `model.feature_names()` sayıldı |
| Yarı ömür 30 gün | 30 gün | `ml1_ogren.py:45` |
| Sınav 200'de | 200 | **Ama 200'e gölge etiketler de sayılıyor** (`ml1_ogren.py:979`). "200 işlem" aslında "200 etiketli satır": gerçek + gölge |
| Etiket: net R > 0 | Öyle | Masraflar dahil |
| Geçmişle ön eğitim yok | Yok | "Tohum paket yoktur" |
| Model açılınca reddedilen aday | **Gölgede izlenmeye devam ediyor** | Kapıya ulaşıp alınmayan her aday, modelin puanı ne olursa olsun, gölgeye girer (`ml1_gate.py:291-318`). Olay başına en çok bir tane |
| Rastgele keşif payı | Yok | Bilerek (sahip kararı #11) |
| Yeniden eğitim | Her kapanan işlemde, sınavla | Sınavı geçemeyen model yayınlanmaz |

Bir düzeltme: `ml1_ogren.py` başındaki not hâlâ "model yalnız kendi geçirdiği işlemleri görür" diyor. Gölge öğrenme eklendikten sonra bu doğru değil; not eskimiş.

---

## 1. Karşılaştırma tablosu

Repoları eğitim biçimine göre dört gruba ayırdım:

- **A. Geçmiş fiyatla eğitenler (13):** FreqAI, freqai-strategies, freqAI-LSTM, intelligent-trading-bot, qlib, autonomous-equity, FTMO-Bot, alphastrike, Aurum v2, PowerTrader, deepalpha, moex, ml-crypto
- **B. Kendi işlemlerinden öğrenenler (3):** forex-gold, MATS, polymarket (ana modeli geçmişten, ikinci modeli kendi işlem günlüğünden)
- **C. Farklı türler (4):** FinRL (pekiştirmeli öğrenme), jesse (yalnız tanıtım yazısı okunabildi), regime-trading-bot (öğrenme yok, sabit kural), mlfinlab / López de Prado kitabı (kod kapalı)

| Boyut | A grubu | B grubu | Biz | Durum |
|---|---|---|---|---|
| 1. Veri kaynağı | Geçmiş mumlar | forex-gold: yalnız kendi sinyalleri. MATS: kendi + gölge + zayıf geçmiş. polymarket: ikisi | Yalnız kendi kağıt işlemleri + gölge | **Farklı yol.** Azınlıktayız (20'de 1 tam benzer) |
| 2. Ön eğitim, ilk gün | İlk günden model var (geçmişten) | forex-gold: yok, 15 işlemde başlar. MATS: geçmişi çok düşük ağırlıkla (0,1) ön bilgi yapar, 2 saatte bir tazeler | Yok; 200'e kadar model yok | **Hızda geride, temkinde ileride** |
| 3. Eğitim satırı ve etiket | Her mum; "N mum sonra fiyat yukarıda mı" | Her kapanan sinyal; gerçek sonuç (forex-gold: masraf sonrası R) | Her kapanan aday; gerçek çıkışta net R > 0 | **İleride** (A'ya göre), B ile **eşit** |
| 4. Model türü | Çoğu ağaç modeli (LightGBM/XGBoost), bazısı sinir ağı | Küçük veri için basit: polymarket ve MATS lojistik | Ridge lojistik | **Eşit**; veri boyutuna uygun |
| 5. Yeniden eğitim | Saatlik-haftalık takvim; çoğunda eskime ağırlığı yok | forex-gold: 5 işlemde bir. MATS: her sonuçta küçük adım | Her kapanan işlemde, sınavla; 30 gün yarı ömür | **Eşit** |
| 6. Yayın öncesi sınav | Değişken. İyileri: Aurum, FTMO, autonomous-equity, polymarket. Zayıfları: ml-crypto (hiç yok), deepalpha, moex | forex-gold: 200 örnek + başarı çıtası. MATS: sınav yok | Çok dilimli sınav, her denemede yükselen çıta | **İleride.** Tek eksik: "yenisi eskisinden iyi mi" kıyası |
| 7. En az veri | Çoğunda sayı yok | forex-gold 15 / 200, MATS 10 | 200 etiketli satır | **İleride** (gölge payı notuyla) |
| 8. Her işlemde mi, toplu mu | Toplu | forex-gold karma, MATS her işlemde | Toplu, her işlemde yeniden | **Eşit** |
| 9. Keşif | Yok (0/13) | MATS'ta var ama ana keşif düğmesi kapalı; diğer ikisinde yok | Yok | **Eşit.** Kimse düzgün yapmıyor |
| 10. Seçim yanlılığı | Sorun yok: her mumu etiketliyorlar | forex-gold: her sinyali sanal izler, kapı yalnız gerçek emri keser. MATS: gölge. polymarket: sorunu yazmış, çözmemiş | Reddedileni gölgede izliyoruz | **B'nin iyisiyle eşit**, A'da sorun hiç doğmuyor |
| 11. İzleme, geri alma | Çoğunda yok. İyileri: polymarket (başarı düşerse eski modele dön), autonomous-equity, FTMO | forex-gold: yan yana kıyas. MATS: aşırı güvenli modelde boyutu yarıya indirir | Arşiv, kayma uyarısı, bozuk modelde geri dönüş | **Eşit.** Eksik: başarı düşüşüne bağlı uyarı |

C grubu: FinRL etiket değil ödül öğrenir; bizimle kıyaslanamaz. regime-trading-bot kendi yazısında "kanıtlanmış avantajı yok, para koymayın" diyor. López de Prado'nun yöntemi (kural sinyal üretir, ikinci model "al/alma" der) bizim yapıyla aynı; fark şu: kitapta ikinci model **geçmiş sinyallerin sonucuyla** eğitilir. Bu bilgi kitaptan, bu turda sayfası açılamadı: **şüphe** olarak okuyun.

---

## 2. Bize en yakın repolar ve farkları

**forex-gold (en yakın; doğrulandı).** Geçmişle ön eğitim yok, kendi sinyallerinin gerçek sonucundan öğreniyor, etiketi masraf sonrası R. Farkları:
- **Her sinyali sanal olarak izliyor; model yalnız gerçek emri engelliyor.** Yani öğrenme havuzu hiç daralmıyor. Bizdeki gölge aynı işi görüyor ama bizim gölge, gerçek kağıt işlemden daha kaba bir hesap.
- 15 işlemde modeli devreye alıyor (biz 200). Bizimki daha sağlam.
- **Kendi yazdığı iki ders:** (1) Model iyileştikçe daha çok engelledi: gerçek emre dönen sinyal oranı %31'den %11'e düştü. Sebep: havuzun ortalaması zaten eksiydi. Kendi cümlesi: "bu bir filtre değil, sinyal üreticisi hakkında bir hüküm". (2) 1.902 sinyalde kazanma oranı %75,2 çıktı; hiç becerisi olmayan girişin aynı stop/hedef mesafesiyle beklenen oranı %75,4. Yani yüksek kazanma oranı tamamen stop-hedef geometrisinden geliyordu.

**MATS (ikinci yakın; doğrulandı).** Her sonuçta güncellenen lojistik model, gölge sinyallerden öğrenme var. Farkları:
- Veri kaynağına ağırlık veriyor: gerçek para 4, kağıt 2, gölge 1, geçmişten gelen 0,1. Biz gerçek ve gölgeyi eşit sayıyoruz (uyum düşükse 0,5).
- Sınavı yok. Kendi denetimi modelini "tahmin gücü sıfır" diye işaretlemiş. Sınavsız sürekli öğrenmenin sonucu bu.

**polymarket (üçüncü).** İkinci modeli kendi işlem günlüğünden, bizim gibi basit lojistik. Reddedilen işlemlerin etiketi olmadığını yazmış ama çözmemiş. Bizden iyi yanı: yeni model eskisinden belirgin kötüyse yayınlanmıyor; canlıda başarı 10 puan düşerse eski modele dönüyor.

---

## 3. Artılarımız

1. **Etiketimiz gerçek.** A grubunun 13'ü "birkaç mum sonra fiyat nerede" sorusunu öğreniyor; bu, stop, hedef ve masrafla ilgisiz. Biz işlemin gerçekten para kazanıp kazanmadığını öğretiyoruz.
2. **Sınavsız model yayınlamıyoruz.** B grubunda bunu yapan tek repo forex-gold; onda da çıta bizden düşük.
3. **Seçim yanlılığına karşı önlemimiz var.** Reddedilen aday gölgede izleniyor. 20 repoda bunu yapan iki repo daha var.
4. **Geçmiş-canlı uyumsuzluğu taşımıyoruz.** Geçmişle eğitenlerin en büyük derdi bu.
5. **Sızıntı korumamız var.** İki repoda gerçek sızıntı doğrulandı: deepalpha 4 saatlik göstergeyi, o 4 saat bitmeden önceki saatlere yazıyor (model 1-3 saat ilerisini görüyor); moex modeli tahmin etmesi gereken mumun kendi getirisini hedef alıyor. Bizde sonuç bilgisinin girdiye karışmasını engelleyen yasak liste kodda duruyor.

---

## 4. Eksilerimiz

1. **Yavaş başlıyoruz.** 15 repo ilk günden modelle çalışıyor; biz 200 satır bekliyoruz. Bu bilinçli bir tercih, ama bedeli haftalar.
2. **"200" sanıldığı kadar gerçek işlem değil.** Gölge etiketler de sayılıyor. Gölge hesabı gerçek kağıt işlemden kaba (15 dakikalık mum, bazı çıkış kuralları yok).
3. **Model açılınca veri iki ayrı kaynağa bölünecek, en önemli risk bu.** Modelin beğendiği adaylar gerçek kağıt işlem olur; beğenmedikleri yalnız gölgede kalır. Gölge hesabı sistemli olarak biraz kötümser ya da iyimserse, model bunu "benim reddettiklerim gerçekten kötüymüş" diye okur ve kendi kararını kendi doğrular. Bugünkü gölge-gerçek uyum ölçümü yalnız **alınan** işlemlerde yapılabiliyor; reddedilen bölgede gölgenin doğruluğunu ölçecek hiçbir veri olmayacak.
4. **Reddedilenlerden yalnız en yüksek puanlı olan gölgeye giriyor** (olay başına bir tane). En düşük puanlı adaylar hakkında en az şey öğreniyoruz.
5. **Keşif yok.** Diğerlerinde de yok, o yüzden geride değiliz; ama madde 3'ün tek kesin ilacı bu.
6. **"Yenisi eskisinden iyi mi" kıyası yok.** Sınav, modeli "hiçbir şey bilmeyen"e karşı ölçüyor; yayındaki modele karşı ölçmüyor.
7. **Geometri tuzağı ölçülmüyor.** Etiket "R > 0". Yakın hedefli kurulum daha sık kazanır ama az kazanır. Model stop/hedef oranını girdi olarak görüyor; "yakın hedef = kazanır" diye öğrenip bunu beceri sanabilir.

---

## 5. Somut dersler (yalnız yeniler)

Önceki raporlarda ve P1/P2/P2b işlerinde olanlar (çok dilimli sınav, kalibrasyon karnesi, gölge-gerçek uyumu, model arşivi, kayma uyarısı, yalın model, kol karnesi, rastgele giriş kıyası) burada tekrar edilmedi.

| # | Ders | Kaynak | Etiket |
|---|---|---|---|
| 1 | **200'ün içini göster:** kaç gerçek, kaç gölge. Sınav sonucunu yalnız gerçek satırlarda da ayrıca raporla. | Kendi kodumuz, MATS | **Dondurmaya uyar** (ölçüm) |
| 2 | **Geometri kıyası:** sınavda modeli, yalnız stop/hedef mesafesini bilen çıplak bir modelle karşılaştır. Fark yoksa model beceri değil geometri öğrenmiştir. | forex-gold | **Dondurmaya uyar** (ölçüm) |
| 3 | **Havuzun kendisi kazanıyor mu:** gerçek + gölge tüm adayların ortalama R'sini ve modelin geçirdiği oranın zaman içindeki seyrini izle. Ortalama eksiyse ve geçiş oranı sürekli düşüyorsa sorun filtrede değil kurulumlarda. | forex-gold | **Dondurmaya uyar** (ölçüm) |
| 4 | **Etkin örnek sayısı:** 30 günlük yarı ömür eski işlemleri zayıflatır. "200 satır aslında kaç satır ediyor" sayısını sınavın yanına yaz. | forex-gold | **Dondurmaya uyar** (ölçüm) |
| 5 | **Küçük keşif payı:** model açıldıktan sonra reddettiği adayların küçük bir kısmını (örnek: 10'da 1) en düşük riskle gerçek kağıt işlem olarak aç ve "keşif" diye işaretle. Böylece reddedilen bölgede gölgenin doğruluğu ölçülebilir ve model kendi kararını kendi doğrulayamaz. Kağıtta bunun para maliyeti yok. Sahip kararı #11'i değiştirir. | Eksi 3'ün ilacı; MATS'ta fikri var | **200'ü bekler** + sahip kararı |
| 6 | **Reddedilenlerden rastgele gölge:** olay başına en yüksek puanlı yerine rastgele birini gölgeye al. | Eksi 4 | **200'ü bekler** (öğrenme verisini değiştirir) |
| 7 | **Yeni-eski kıyası:** yeni model, yayındaki modelden aynı sınav diliminde kötüyse yayınlanmasın. | polymarket, autonomous-equity, FTMO | **200'ü bekler** (ilk modelden önce anlamı yok) |
| 8 | **Kapı karnesi uyarısı:** model açıkken reddettiklerinin gölge sonucu, aldıklarının sonucundan iyi çıkıyorsa uyar. Otomatik geri alma değil, yalnız uyarı. | polymarket | Uyarı **dondurmaya uyar**; otomatik geri alma **200'ü bekler** |
| 9 | **Geçmişten zayıf ön bilgi, yalnız yan yana:** geçmişte taranan adaylarla eğitilmiş bir modeli karar vermeden yalnız puan yazdır; 200'de "geçmişle başlasak daha mı iyi olurdu" sorusu veriyle cevaplanır. Kullanmak ayrı bir sahip kararıdır. | 15 repo, MATS (0,1 ağırlık) | Yan yana puan **dondurmaya uyar**; kullanmak **200'ü bekler** + sahip kararı |
| 10 | **Eskimiş notu düzelt:** `ml1_ogren.py` başındaki "model yalnız geçirdiği işlemleri görür" cümlesi. | Kendi kodumuz | **Dondurmaya uyar** (belge) |

**Almamamız gerekenler değişmedi:** sınavsız her işlemde güncellenen model (MATS'ın kendi denetimi sıfır tahmin gücü buldu), kayma alarmıyla otomatik yeniden eğitim (polymarket bunu kendisi kapalı tutuyor), 15 işlemde model açmak (forex-gold).

---

## 6. Emin olmadıklarımız

- **jesse:** yalnız tanıtım yazısı okundu; eğitim kodu bulunamadı.
- **FinRL, regime-trading-bot:** yalnız web üzerinden okundu, ben ayrıca doğrulamadım.
- **mlfinlab:** kodu kapalı. Kitap bilgisi hafızadan.
- **forex-gold:** geçmiş mumlardan sinyal üreten bir aracı var; bunun modeli eğitip eğitmediğine bakılmadı (adları araştırma aracı olduğunu düşündürüyor).
- **moex:** hedefin aynı mum olduğu doğrulandı; tahmin anında bir kaydırma yapılıp yapılmadığına bakılmadı.
- **freqAI-LSTM** hedefinin geleceğe bakıp bakmadığı ve **MATS**'ta sonradan oluşan iki değerin girişte kullanılıp kullanılmadığı doğrulanmadı.
- Yardımcı raporlardaki satır numaralarının hepsi tek tek kontrol edilmedi; yukarıda "doğrulandı" denenler edildi: deepalpha, moex, forex-gold, MATS, polymarket ve kendi kodumuz.
- Eksi 3'teki "kendi kararını kendi doğrulama" riski bir **akıl yürütme**; ölçülmüş bir bulgu değil. Model henüz açılmadığı için ölçülemez. Ders 1, 3 ve 8 bunu görünür kılar.

Ayrıntı: `bulgular_o1.md` .. `bulgular_o4.md` (aynı klasör).
