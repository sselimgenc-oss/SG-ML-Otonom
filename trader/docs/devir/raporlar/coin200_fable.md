# "Yalnız 4s+1g, 200 coin" fikri: eleştirel değerlendirme

Tarih: 29.11.2026. Koda ve sunucuya dokunulmadı. Yeni test çalıştırılmadı; yalnız 50 coin testinin mevcut işlem dosyası üzerinde küçük hesaplar yapıldı.

## Karar

- **200 coine çıkmak: önermiyorum.**
- **1 saati kapatmak: ayrı bir soru. Kanıt bunu destekliyor, ama şimdi değil;** simülasyon doğrulaması bitince tek başına karara bağlanmalı.

Fikrin iki yarısı birbirinden bağımsız. Birini kabul etmek diğerini gerektirmiyor.

## Ana nedenler

1. **200 coin, 200 bağımsız bahis değil; yaklaşık 4 bahis.** 50 coin testinde coinlerin haftalık sonuçları arasındaki ortalama korelasyon 0,24. Bu korelasyonla 50 coin yaklaşık 3,9 bağımsız coine denk; 200 coin 4,1'e. Tavan 4,2. Aynı gün aynı yönde sinyal veren coin sayısının ortancası 50'de 44. Yani coinler birlikte hareket ediyor.
2. **Sıra düştükçe sonuç kötüleşiyor, tersine dair işaret yok.** 4s+1g'de ilk 10: −0,009 R; 11-25: −0,040; 26-50: −0,043. Pozitif coin sayısı 10'da 5, sonraki 40'ta 4. Sıra ile sonuç arasındaki sıra korelasyonu −0,36. 51-200'ün 26-50'den iyi olması için bir neden yok.
3. **51-200'de maliyet varsayımı tutmaz.** 50. coinin günlük hacmi yaklaşık 20 milyon USDT; 200. coin büyük olasılıkla birkaç milyon (ölçülmedi). Sim 2 bp kayma varsayıyor. 4s'te gidiş-dönüş her ek 10 bp yaklaşık −0,03 R demek; bu, 26-50 dilimini −0,07 civarına iter. Ayrıca küçük coinlerde fonlama uçlara gider ve sim fonlamayı hiç saymıyor; 1g'de pozisyon günlerce açık kalır.
4. **Gerçek işlem sayısı artmaz, çünkü sınır küme limiti.** Kripto aynı yön sınırı %3; %1 riskle 3 pozisyon. 200 coinin sinyallerinin neredeyse tamamı sınıra takılır. Artan şey gölge satırlar olur, gerçek işlem değil.
5. **Karar süresi kısalmaz.** Güven aralığını işlem sayısı değil, hafta sayısı ve bağımsız bahis sayısı daraltıyor. 152 hafta ve 292 bin işlemle aralık hâlâ ±0,03 R. Bir yıllık veriyle yaklaşık ±0,05 R; 50 coin de olsa 200 coin de olsa. Kazanç: en fazla %5-10 daha dar aralık.
6. **Kurallarınıza aykırı.** Dondurma sürüyor; 200 coin yeni karmaşıklık getirir: aylık liste yenileme, listeden kalkan coinler, coin bazlı maliyet ayarı, küme tanımları. ML1 tohumu 43 enstrümanla eğitildi; 150'den fazla tanımadığı coin sınavın ölçtüğü dağılımı değiştirir, sınav yeniden başlamak zorunda kalır. Ayrıca iki gün önce A'yı (evren aynı kalsın) siz seçtiniz ve o günden beri yeni kanıt gelmedi.

Sunucu yükü gerçek bir engel değil: 200 coin × 2 dilim, bugünkü 14 × 3'ten ağır ama Binance sınırlarının çok altında. Bunu karşı gerekçe olarak saymıyorum.

## 1 saati kapatmak

Lehine:
- Sim: 1s −0,095 R (aralık −0,111 ... −0,078), 4s+1g −0,038 (−0,067 ... −0,008). Aralıklar örtüşmüyor. Mevcut 5 coinde de aynı: 1s −0,098, 4s+1g −0,012.
- Maliyet payı: 1s'te işlem başına 0,064 R, 4s'te 0,038, 1g'de 0,017.
- Gerçek işlemler: hisse tüm dilimlerde −0,11, 4s+1g'de −0,03.
- Kurala uyar: ekleme değil, çıkarma.

Aleyhine:
- 1s sinyallerin yaklaşık dörtte üçü (sim: 1s 1,04 milyon, 4s+1g 0,32 milyon). Kapatınca gerçek işlem akışı kabaca üçte bire iner; 300 işlem eşiği haftalar yerine aylar sürer. Bu tahmin kaba, küme sınırı zaten bir kısmını kesiyor.
- Sim ML1 kapısını içermiyor. Kapının işi tam da kötü 1s işlemlerini elemek; sınav bunu ölçüyor. 1s'i şimdi kapatmak sınavı sıfırlar ve bu soruyu cevapsız bırakır.
- Simin gerçek işlemlerle uyumu henüz doğrulanmadı.
- Gerçek kripto işlemlerinde 1s'in 4s+1g'den kötü olduğunu gösteren rakam elimde yok; yalnız hisse için var.

## Seçenekler

**A. Hiçbir şey değişmez (önerim).** Sınav sürer. Sınav zaten dilim bazında sonuç veriyor; 1s'in kapıdan sonraki gerçek performansı ek iş olmadan görülür.

**B. Yalnız 1s kapanır, evren aynı kalır.** Tek başına makul bir aday. Ancak iki şart: simülasyon doğrulaması "sim gerçek işlemlerle aynı yönde" demeli, ve sınav sayacı değişiklik anından yeniden başlamalı. Bugün değil; doğrulama sonucundan sonra sizin kararınız.

**C. 4s+1g ve 200 coin.** Önermiyorum. Israr ederseniz önce aşağıdaki test; test geçmeden canlıya hiçbir şey girmez.

## Test (yalnız C istenirse)

Benim beklentim testin kalır çıkması; o yüzden testi koşmayı da önermiyorum. İstenirse tek ve ucuz biçimi:

- **Evren:** Binance USDT-M, stabiller hariç, 26.11.2026'ya kadarki 90 günlük hacme göre 51-200. sıra. En az 12 ay verisi olanlar.
- **Dilim:** yalnız 4s ve 1g. 1s koşulmaz (yük küçük kalır).
- **Araç:** 50 coin testindeki `kos.py` aynen; 55 kurulum, filtresiz, 2024-01-01'den itibaren.
- **Maliyet (önceden sabit):** ücret 5 bp. Kayma giriş/çıkış/stop: 51-100 için 4/4/10 bp, 101-200 için 8/8/20 bp.
- **Ölçüm:** net R/işlem, haftalık blok bootstrap %95 aralık; ayrıca yalnız 2025-11 sonrası.
- **Karar kuralı (sonuca bakmadan önce yazıldı):**
  - Geçer: 51-200 grubunun aralığının alt sınırı −0,009'un (ilk 10'un ortalaması) üstünde VE 2025-11 sonrası ortalaması da −0,009'un üstünde.
  - Kalır: diğer her durum. Kalırsa konu 15 dakika gibi kalıcı kapanır, tekrar denenmez.
  - Geçerse bile bu yalnız "canlı gölgede izlemeye değer" demektir; küme sınırı ve sınav sayacı ayrıca sizin kararınız.

## Bu raporun sınırları

- Sim basit: kısmi çıkış, fonlama, ML1 kapısı yok. Mutlak seviyeler güvenilmez; yalnız göreli kıyas kullanıldı.
- Bağımsız bahis hesabı (yaklaşık 4) haftalık toplam R korelasyonuna dayanıyor ve 50 coinden 200'e uzatma bir varsayım.
- 51-200 için hacim, makas ve fonlama rakamları ölçülmedi; tahmin.
- 1s kapanınca işlem akışının üçte bire inmesi sim sinyal sayısından türetildi, canlıda ölçülmedi.
