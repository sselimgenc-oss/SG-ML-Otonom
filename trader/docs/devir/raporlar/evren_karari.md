# Evren kararı: hangi enstrümanlarda işlem yapılsın?

Tarih: 28.11.2026. Yalnız mevcut kanıt kullanıldı; yeni test çalıştırılmadı, koda dokunulmadı.

## 1. Öneri

**D seçeneği: hisseler çıkar, emtia (XAU, BZ) kalır, kripto 5'ten 10 coine çıkar.**
Küme risk sınırları aynı kalır (kripto %3, emtia %2). ML1 sıfırlanmaz.

Bu, 27.11'de konan "200 işleme kadar kural dondurma" kararına bir istisnadır. İstisnayı ancak siz verebilirsiniz. Onaylamazsanız doğru seçenek A'dır (hiçbir şey değişmez).

## 2. Neden

- **Hisse hiçbir ölçümde artıda değil.** Modelin görmediği Mayıs-Kasım döneminde, 4s+1g'de: kripto iki alt dönemde de artı (+0,14 R; kötümser alt sınır +0,075), hisse iki alt dönemde de eksi (yaklaşık −0,03 ile −0,05), emtia küçük artı (+0,07). Tüm zaman dilimlerinde hisse −0,11 R.
- **Aynı 14'lü sette hisseyi çıkarınca tablo:** 1.119 işlem / +0,040 R yerine 557 işlem / +0,128 R (kripto + emtia). Hisseler tek başına 562 işlem / −0,046 R.
- **Ek coinlerin lehine kanıt var.** Küçük setin dışındaki kripto 1.089 işlemde +0,146 R verdi. Bu coinler kâra göre seçilmemişti.
- **Hisse sözleşmeleri yapısal olarak zayıf.** 2026'da listelendiler, geçmişleri kısa, işlem hacimleri ince, hafta sonu ve tatilde yeni giriş zaten kapalı.
- **Şimdi değiştirmek en ucuzu.** Yalnız 19 işlem var. 150. işlemde değiştirmek aylar kaybettirir. Ayrıca 200 işlemde canlı veriyle hisse hakkında karar verilemez: yaklaşık 80 hisse işlemi, −0,05 R'lik bir farkı görmeye yetmez. Yani beklemek yeni bilgi getirmiyor.
- **Sadelik kuralına uyuyor.** Yalnız ayar dosyası değişir; yeni kod, yeni ölçüm yok. Hisse seans/tatil kapısı fiilen devreden çıkar.

Neden C değil: emtia artıda ve kriptodan bağımsız iki bahis (altın, petrol). Kripto tek başına yaklaşık 2 bağımsız bahis; emtiayı atmak çeşitlendirmeyi yarıya indirir.
Neden B değil: 5 coin + 2 emtia ile işlem sayısı çok düşer, ML1 daha yavaş öğrenir.

## 3. Riskler (açıkça)

1. **Sonuca bakıp sınıf atma riski.** Üç sınıftan en kötüsünü sonuçları gördükten sonra atıyoruz. Hissenin 4s+1g zararı istatistik olarak sıfırdan ayırt edilemiyor; kesin olan "kazandırdığına dair kanıt yok". Kripto sonucu ise üçte bir seçim payı düşülse de artıda kalıyor.
2. **Kanıt eski sisteme ait.** Test 71 kurulumlu eski sistemle yapıldı; bugünkü 55 kurulumla sınıf bazında temiz bir ölçüm yok. 55 kurulum bu geçmişe bakılarak seçildiyse sonuçlar olduğundan iyi görünüyor olabilir. Bugünkü basit simülasyon (HTF testi) mutlak olarak eksi çıktı; o test yalnız göreli kıyas için geçerli, ama "kripto kesin kazandırır" denemez.
3. **Tek dönem.** 7 ay, 31 hafta. Kripto bu dönemde iyi gitmiş olabilir.
4. **Çeşitlendirme azalır.** Hisseler birbirinden görece bağımsızdı (7 hisse ≈ 4 bahis). 10 coin hâlâ yaklaşık 2 bahis; aynı yönde 10 coin fiilen tek büyük BTC pozisyonudur.
5. **Gerçek işlem sayısı artmayabilir.** Kripto %3 sınırı aynı yönde en çok 3 pozisyona izin verir. Ek coinlerin çoğu sinyali sınıra takılır. Bunlar gölge öğrenmeye satır olarak girer, ama canlıya geçiş için gereken 300 gerçek işlem bugünkünden yavaş dolabilir.
6. **Sınırı yükseltmek sizin kararınız.** Kripto sınırını %4'e çıkarmak işlem sayısını artırır, ama tek bir risk faktörüne daha çok para bağlar. Önerim: şimdi dokunmayın, bir seferde tek değişiklik.
7. **Ek coinlerde kayma.** Daha az likit coinlerde gerçek maliyet varsayımdan yüksek olabilir. Bu yüzden seçim hacme göre yapılır ve testnet dolum ölçümü (P3) kontrol eder.
8. **ML1 verisi karışık kalır.** Eski satırların bir kısmı hisse işlemi. Sayı çok küçük olduğu için etkisi ihmal edilebilir.

## 4. Coin seçim kuralı (ön kayıt; listeye bakmadan önce sabitlendi)

1. Mevcut 5 coin kalır: BTC, ETH, SOL, XRP, TRX. (Çıkarma yok; böylece kâra göre eleme yapılmaz.)
2. Aday havuzu: Binance USDT-M sürekli vadeli, durumu TRADING olan kripto. Stabil coinler ve sarılı/stake kopyalar hariç (mevcut evren kuralındaki hariç listesi).
3. Geçmiş şartı: sözleşme 28.11.2023 veya öncesinde listelenmiş olmalı (en az 3 yıl veri).
4. Likidite şartı: 28.11.2026 itibarıyla son 90 günün ortanca günlük işlem hacmi en az 100 milyon USDT.
5. Kalan adaylar bu hacme göre büyükten küçüğe sıralanır; ilk 5'i eklenir. Şartı 5'ten az coin geçerse o kadar eklenir.
6. Kâr, test sonucu veya korelasyon sıralamasına bakılmaz. Liste bir sonraki gözden geçirmeye kadar değişmez. Tek istisna: borsa coini kaldırırsa çıkar, yerine yenisi alınmaz.

**Örnek liste (HACİM KONTROLÜ GEREKLİ, kesin değil):** BTC, ETH, SOL, XRP, TRX + DOGE, BNB, ADA, LINK, AVAX. Yedek sıra: SUI, LTC, BCH. HYPE geçmiş şartına takılır (2025'te listelendi). Kesin liste, kural gerçek hacim verisiyle bir kez çalıştırılınca belli olur.

## 5. Operasyonel olarak ne değişir

Yalnız `config/engine.paper.json`:
- `pairs`: 7 hisse çıkar, 5 yeni coin girer (toplam 12 enstrüman).
- Açık hisse pozisyonu varsa o hisse `retired_pairs` listesine alınır: pozisyon normal yönetilir, yeni giriş açılmaz. Kapanınca tamamen silinir. (Bu mekanizma kodda hazır.)
- `optional_pairs`: hisseler çıkar; XAU, BZ kalır.
- `kume_risk.kumeler.kripto.ciftler` ve `clusters`: yeni coinler **mutlaka** eklenir. Eklenmezse yeni coinler %3 sınırının dışında kalır. Hisse kümesi, son hisse pozisyonu kapanınca silinir.
- Sınırlar değişmez: kripto %3, emtia %2, genel %6/%12, en çok 14 pozisyon.
- Yeni coinlerin geçmiş verisi sunucuda hazır olmalı (kurulumların ısınması için). Eski 43'lük listede olanların verisi zaten var.

Testler: tam test takımı, küme risk testi, ayar doğrulaması, parite testleri. Ek kontrol: `pairs` içindeki her enstrüman bir risk kümesinde mi.

Sıfırlama: **gerekmez.** ML1'in 19 etiketli satırı kalır; model enstrüman adını girdi olarak kullanmıyor görünüyor (kurulumda bir kez doğrulanmalı). Tohum model eski 43 enstrümanla eğitildiği için yeni coinleri tanıyor.

Sizin karar vermeniz gereken iki nokta:
- Dondurma kuralına istisna (evet/hayır).
- Canlıya geçiş sayacı (≥300 gerçek işlem, ≥8 hafta): önerim, sayacı değişiklik anından yeniden başlatmak. Kayıp 2 gün; karşılığında ölçüt tek bir evrene ait olur.

## 6. Gözden geçirme kuralı (ön kayıt, sonradan değişmez)

- **300 gerçek işleme kadar evren bir daha değişmez** (yalnız hata düzeltmesi ve borsanın kaldırdığı coin).
- **300 gerçek işlemde, bir kez bakılır** (canlıya geçiş kontrolüyle aynı gün, yeni ölçüm eklemeden):
  - Eklenen 5 coinin toplamı en az 60 işlem yapmışsa ve maliyet sonrası ortalama R'sinin %90 üst sınırı sıfırın altındaysa: eklenen coinler çıkarılır, eski 5 coine dönülür.
  - Emtia en az 40 işlem yapmışsa ve aynı ölçüt (üst sınır < 0) tutuyorsa: emtia çıkarılır.
  - Diğer her durumda evren aynı kalır. İşlem sayısı yetmiyorsa karar verilmez, +100 işlem sonra tekrar bakılır.
- **Kayma kuralı:** testnet dolum ölçümünde bir coinin ortanca kayması varsayımın 2 katını aşarsa o coin çıkar, yerine yenisi alınmaz.
- **Hisse geri dönüş şartı:** yalnız 28.11.2026 sonrası veride, en az 6 ay ve en az 300 hisse işlemiyle, o günkü kurulumlarla, 1s/4s/1g'de maliyet sonrası ortalama R'nin kötümser alt sınırı (p5) sıfırın üstündeyse. Tek deneme; ayar değiştirip tekrar yok.
- **Kripto sınırı (%3):** 100 gerçek işlemde, küme sınırına takılan kripto sinyali sayısı size raporlanır; %4 kararı sizindir. Otomatik değişmez.
