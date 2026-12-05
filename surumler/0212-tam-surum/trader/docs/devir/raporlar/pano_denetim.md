# Pano + Telegram kalite denetimi — sonuç raporu

Tarih: 28.11 (canlı görüntü 14:00 TSİ). Beş ayrı incelemenin (P1–P5) bulguları tek tek koda ve canlı veriye karşı kontrol edildi, tekrarlar birleştirildi, yanlış çıkanlar atıldı.

- **doğrulandı** = kodda ve/veya canlı veride kendim gördüm.
- **şüphe** = mantıklı ama tam kanıtlanamadı; düzeltmeden önce bir kez daha bakılmalı.
- Toplam 31 madde: 13 veri, 6 mükerrer, 7 görsel, 5 kaldırılabilir.

Canlı rakamlar (kontrol için): kasa 993,82 $ · kapanan 11 işlem toplamı +8,17 $ · açık 6 işlem · bugün +10,67 $.

---

## 1) Yanlış / tutarsız veri

| ID | Önem | Sorun | Düzeltme | Durum |
|----|------|-------|----------|-------|
| V-01 | yüksek | "Açık K/Z" iki ayrı rakam: üst şerit, Özet ve Açık'ta −13,45 $; K/Z sekmesinde −14,40 $ (fark: giriş komisyonu). Ayrıca Özet'teki "Toplam K/Z −13,45 $" aslında yalnız açık işlemler; şeritteki "Toplam K/Z −6,18 $" ile aynı adı taşıyor. | Her yerde tek rakam (komisyon düşülmüş) göster; Özet'teki etiketi "Açık K/Z" yap. | doğrulandı |
| V-02 | yüksek | Bugünkü +10,67 $ için şeritte "+%1,09", K/Z sekmesinde "+%1,07" yazıyor (biri gün başı kasaya, diğeri 1.000 $'a bölüyor). | Yüzdeyi tek yerden hesapla, iki yerde aynısını göster. | doğrulandı |
| V-03 | yüksek | Özet'teki ML1 kartı "Bugün: puanlanacak aday çıkmadı" diyor; oysa bugün 48 aday geldi, 1'i işleme döndü (7 günde 408 aday, 17 işlem). Bu sayılar hesaplanıyor ama hiç gösterilmiyor. | Satırı "Bugün 48 aday geldi, 1 işleme döndü; puanlama henüz başlamadı" yap. | doğrulandı |
| V-04 | yüksek | Telegram /durum: botun son sinyal zamanı okunamazsa "Bot çalışıyor." yazıyor. Veri eskiyse başlık yine "Anlık durum", eski rakamlar güncel gibi, uyarı en altta. | Zaman okunamıyorsa "Bot durumu doğrulanamadı"; veri eskiyse başlık "Son bilinen durum (N dk önce)". | doğrulandı |
| V-05 | yüksek | Ana para kilidi devreye girince (yeni girişler kapanır) Telegram'a ayrı uyarı gitmiyor gibi görünüyor; hazır metin ("açmak için /devam yaz") Telegram yolunda kullanılmıyor. | Kilit devreye girince tek seferlik açık bir mesaj gönder. | şüphe (başka bir yoldan mesaj gidiyor olabilir) |
| V-06 | orta | Günlük özet "Yeni işlemler duraklatıldı." diyor ama nedenini ve nasıl açılacağını yazmıyor. | Nedeni ve yapılacak işi aynı satıra ekle. | doğrulandı |
| V-07 | orta | Telegram açılış mesajındaki "Tutar 535 $" pozisyon büyüklüğü (3x kaldıraçlı); yatırılan teminat bunun üçte biri. Etiket bunu söylemiyor. | "Pozisyon 535 $ (teminat ~178 $)" yaz. | doğrulandı |
| V-08 | orta | "Zirveden düşüş −14,34 $" hesabında zirve yalnız kapanan işlemlerden, şimdiki kasa ise açık işlemler dahil alınıyor; yani rakamın çoğu açık zarar. | Zirveyi de açık dahil kasadan tut ya da etiketi "kapananlara göre" diye netleştir. | doğrulandı |
| V-09 | orta | ML1 sekmesinde aynı işlem "Mum: yutan", Kapanan ve Özet'te "Mum: ayı yutan" adıyla geçiyor. | ML1 sekmesinde de yönlü adı kullan. | doğrulandı |
| V-10 | orta | İşlem kontrolü mesajı "5 uyuşmazlık bulundu" deyip yalnız 3'ünü gösteriyor; kalanı sessizce düşüyor. | Sonuna "… ve 2 tane daha" ekle. | doğrulandı |
| V-11 | orta | Çok küçük zararda "−0,00 $" ve zarar işareti çıkıyor (pano ve Telegram). | Yuvarlanınca sıfırsa işaretsiz "0,00 $" ve nötr simge. | doğrulandı |
| V-12 | orta | Haftalık özetin başlığı takvim günlerini (Pzt–Paz) yazıyor, ama sayım "son 7×24 saat"; önceki pazarın son saatlerindeki işlem haftaya karışabilir. Not: incelemedeki "16–22 Kasım, 4 işlem, +23,20 $" örneği test verisiydi, gerçek değil (sistem 26.11'de sıfırlandı). | Sayımı başlıktaki günlerle aynı sınıra bağla. | doğrulandı (kodda); etkisi küçük |
| V-13 | orta | Panoyla birlikte yayınlanan özet dosyası (gunluk_ozet_v1.json) kasayı 1.008,17 $ gösteriyor, pano 993,82 $ (dosya açık işlemleri saymıyor). Pano ve Telegram bu dosyayı kullanmıyor; dışarıdan okuyan varsa yanlış rakam görür. İçinde kurulum başına "sanal kasa" rakamları da var. | Dosyadaki kasayı panoyla aynı formülle hesapla. | rakam doğrulandı; kimin okuduğu şüphe |

Küçük notlar (ayrı madde sayılmadı): K/Z sekmesindeki "Kazanan %45" hangi dönem olduğunu söylemiyor (Kapanan'da bugün %50); Açık tablosundaki "%" fiyat hareketi, Kapanan'daki "%" net getiri (şüphe); Telegram'da sıfır K/Z işlem "zarar" sayılıyor; "Bugün 80 $ kaybedildi" açık işlemleri de içeriyor; limit mesajında "00:00" için TSİ yazmıyor.

**Atılan / düzeltilen bulgular**
- "Statik sayfada Yenile işe yaramıyor, bayat eşiği yanlış": YANLIŞ. Pano 5 dakikada bir yeniden yayınlanıyor; Yenile yeni sürümü getirir, 10 dakikalık bayat uyarısı da buna uygun.
- "Saatte 20'den fazla açılışta tekil mesaj gitmiyor": hata değil, bilinçli sel koruması (sahip kabul etti). Yalnız iki küçük iş kaldı: kod içi notlar hâlâ "4" diyor; taşma özeti "Son 1 saatte 5 işlem daha" yerine bunların *ayrıca* olduğunu daha açık söylemeli.
- Haftalık özet "kritik" değil; orta seviyeye indirildi (V-12).
- Kontrol edilip temiz çıkanlar: kapanan işlem toplamı ve sayısı her yerde aynı (11 işlem, +8,17 $); yön/stop tarafları doğru; saatler TSİ; "15m" hiçbir yerde yok; ML1 "sanal" notu yalnız ML1 sekmesinde.

---

## 2) Mükerrer

| ID | Önem | Sorun | Düzeltme | Durum |
|----|------|-------|----------|-------|
| M-01 | orta | Açık işlem sayısı (6) beş yerde, dört farklı adla: "Açık poz.", "Adet", "Açık işlem", "Açık pozisyon sayısı". Özet kartındaki "Adet 6 / Toplam K/Z" şeridin birebir tekrarı. | Tek ad: "Açık işlem". Özet kartında yalnız En iyi / En kötü kalsın; Teknik'teki tekrar satırı kalksın. | doğrulandı |
| M-02 | orta | ML1 durumu tekrar ediyor: Özet kartı ML1 sekmesinin üst satırlarının kopyası; ML1 sekmesinde aynı durum iki cümleyle; "1s 8 · 4s 3 · 1g 0" satırı hemen altındaki tabloyla aynı. | Özet'te tek satır "Durum"; ML1 sekmesinde durum bir kez, sayılar yalnız tabloda. | doğrulandı |
| M-03 | orta | Sayfa yaşı iki kez: sarı bant "43 dk önce üretildi" ve altında "son güncelleme 43 dk önce". | Bant görünürken alttaki satırı gizle. | doğrulandı |
| M-04 | orta | K/Z sekmesi Kapanan'daki Bugün / 7 gün / 30 gün rakamlarını tekrar ediyor; Masraflar'da "30 gün" ve "toplam" aynı rakam (7,40 $). | Masraflarda tek satır; dönem kartları tek sekmede. | doğrulandı |
| M-05 | orta | Pazar günü günlük ve haftalık Telegram mesajı art arda aynı Kasa ve ML1 satırlarını tekrar ediyor. Günlük özet ayrıca daha önce gönderilmiş alarm/limit uyarılarını yineliyor. | Haftalıkta yalnız haftanın sonucu ve en iyi/en kötü kalsın. | doğrulandı (kodda) |
| M-06 | düşük | Aynı şey farklı kelimeyle: Özet "Sistem sağlıklı" / Teknik "Sağlam"; "En iyi/En kötü" panoda açık işlemler, haftalık mesajda kapanan işlemler. | Tek kelime seç; etikete "açık" / "hafta" ekle. | doğrulandı |

---

## 3) Görsel (telefon)

Yatay kaydırma sorunu yok (390 ve 360 px'te sayfa taşmıyor).

| ID | Önem | Sorun | Düzeltme | Durum |
|----|------|-------|----------|-------|
| G-01 | yüksek | ML1 tablolarında başlıklar kelime ortasından bölünüyor: "İŞLE/M", "KAZA/NAN", "AÇI/K", "KAZAN/AN". | Başlıkları kısalt ("Adet", "Kazanma"), bölünmeyi kapat; gerekirse "Açık" sütununu kaldır. | doğrulandı (ekran görüntüsü) |
| G-02 | yüksek | Kapanan tablosunda "BÜYÜKLÜ/K" bölünüyor; "Bot kapattı (kural/koruma)" dört satıra kırılıp "(kural/k / oruma)" okunuyor. | Neden metnini kısalt ("Bot kapattı"); Büyüklük sütununu kaldır (bkz. K-03). | doğrulandı (ekran görüntüsü) |
| G-03 | orta | Rakam ile birimi ayrı satıra düşüyor: "+15,34 / $", "+1,59 / R", şeritte "−13,45 / $". | Rakam ve birimi tek parça tut (bölünmesin). | doğrulandı |
| G-04 | orta | Şerit kartı başlığı "BUGÜN KAPANAN…" diye kesik görünüyor. | "BUGÜN K/Z" yap. | doğrulandı |
| G-05 | orta | Telefonda çok küçük yazılar: şerit etiketleri 9,5 px, sekme adları 10,5 px. | En az 11,5–12 px. | doğrulandı (ölçüm) |
| G-06 | orta | Sekmeler 36 px, Yenile/Tema 30 px yüksekliğinde; parmakla basmak için küçük. | En az 40 px. | doğrulandı (ölçüm) |
| G-07 | orta | Anlaşılmaz kısaltma ve terimler: "1s 8 · 4s 3 · 1g 0", "süzme", "eşik", "PA:". Kasa yanındaki "?" açıklaması telefonda açılmıyor. | Düz Türkçe yaz ("1 saat: 8"); "?" açıklamasını dokununca görünür yap ya da kaldır. | doğrulandı |

---

## 4) Kaldırılabilir

| ID | Önem | Sorun | Düzeltme | Durum |
|----|------|-------|----------|-------|
| K-01 | orta | Teknik sekmesinde sizin için işe yaramayan kartlar: "Yapay zekâ harcaması 0,25 $ / 20 $", "Aşırı uyum riski %66" (açıklamasız), "Kayıtlar" (11 / 6 / 838), her şey yolundayken "Sağlık: Sağlam". | Kartları kaldır; sağlık ve harcama yalnız sorun olunca görünsün. | doğrulandı |
| K-02 | orta | ML1 sekmesinde hiç dolmayan satırlar: "Hız: henüz ölçülemedi", "eşik (henüz okunamadı)". K/Z'de "Diğer fark +0,06 $ (incelenmeli)" — sizin yapacağınız bir şey yok. | Veri gelene kadar gösterme; fark 1 $'ın altındaysa gizle. | doğrulandı |
| K-03 | orta | Kapanan tablosundaki "Büyüklük" sütunu telefonda yer kaplıyor; aynı bilgi satıra dokununca açılan ayrıntıda zaten var. | Sütunu kaldır (G-02'yi de çözer). | doğrulandı |
| K-04 | düşük | K/Z sekmesindeki "Fikir grubuna göre" kartı yalnız ML1 sekmesine giden bir bağlantı; kendi bilgisi yok. | Kartı kaldır. | doğrulandı |
| K-05 | düşük | Ekranda görünmeyen ölü kod: kullanılmayan 3 pano fonksiyonu ve birkaç stil, hiç çağrılmayan bir Telegram metni, panonun kullanmadığı veri uçları, hiç dolmayan "Dayanıklılık" kartı, ikinci bot kalıntıları. | Temizle (görünüm değişmez). | kısmen doğrulandı (4 fonksiyon doğrulandı, kalanı şüphe) |

**Sizin kararınız gereken (hata değil):** Telegram açılış mesajındaki "ML1 puanı 0,63", kapanıştaki "(+1,22 R)" ve her mesajın başındaki "[ML]" kalsın mı? Kapanış mesajına kurulum adı eklensin mi (şu an yalnız açılışta var)? Genel ML1 durum satırı günlük/haftalık Telegram mesajında kalsın mı?

**Dokunulmaması gerekenler (kontrol edildi):** kademe komutları (kullanımda), risk limiti çubukları, saatlik taşma özeti.

---

## Önerilen düzeltme paketleri

| Paket | İçerik | Kaba boyut |
|-------|--------|------------|
| **A — Veri hataları** | V-01 … V-13 (+ küçük notlar). Önce V-01, V-02, V-03, V-04; V-05 önce teyit edilecek. | Orta–büyük: 13 madde, pano ve Telegram'ın hesap/metin tarafı; testlerle birlikte yaklaşık 2 çalışma turu. |
| **B — Tekrar ve kaldırma** | M-01 … M-06, K-01 … K-05. | Orta: çoğu satır/kart silme ve etiket birleştirme; 1 tur. K-05 (ölü kod) ayrı küçük tur olabilir. |
| **C — Görsel (telefon)** | G-01 … G-07. | Küçük–orta: ağırlıkla stil ve başlık metinleri; 1 tur, sonunda 390/360 px ekran görüntüsüyle kontrol. |

Önerilen sıra: A → C → B (B'deki K-03, C'deki G-02 ile aynı anda yapılırsa tek iş olur).

---

## Ek (28.11): verilen kararlar ve şüphelerin sonucu

**Kararlar**
1. Telegram açılış mesajından "ML1 puanı", kapanış mesajından "(… R)" ve "%" kalkıyor; yalnız $ kalıyor. "[ML]" öneki kalıyor (bu botu diğer projenizden ayırıyor). Puan ve R panoda satır ayrıntısında durmaya devam eder.
2. Kapanış mesajına kurulum adı ekleniyor (açılıştaki adın aynısı).
3. ML1 durumu günlük özette tek satır olarak kalıyor; haftalık mesajdan Kasa ve ML1 satırları çıkıyor. Sanal bilgi Telegram'da hiçbir yerde yok.

**Şüphelerin sonucu**
- V-05 doğrulandı: ana para kilidi için Telegram uyarısı gerçekten gitmiyor; düzeltme listesine alındı.
- V-13 düşürüldü: özet dosyasındaki kasa bilinçli olarak "yalnız kapanan işlemler" diye tanımlı (kendi belgesinde yazıyor); hata değil.
- Açık / Kapanan "%" farkı düşürüldü: ikisi aynı tabana bölünüyor, fark yalnız komisyon.
- K-05 daraltıldı: yalnız ekranda kullanılmayan 3 pano fonksiyonu ve 3 stil silinecek; veri uçları ve diğerleri bu işin dışında bırakıldı.

Uygulama ayrıntısı: `duzeltme_spec.md` (aynı klasör).
