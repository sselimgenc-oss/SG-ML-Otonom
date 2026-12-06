# Adil test planı

Soru: önceki testte 891 strateji "geçti". Bu sayı gerçek bir üstünlüğü mü gösteriyor, yoksa ölçüt mü gevşekti?
Bu plan, teknik kuralların sınanmasında yerleşik ilkeleri (ileriye bakmama, maliyet, yeterli örnek, örneklem dışı doğrulama,
piyasa yönünden arındırma, çoklu deneme düzeltmesi, tekrarlanabilirlik) uygular. Eşikler aşağıda sabittir (`cekirdek.py`);
sonuca bakılarak değiştirilmez.

## Önceki ölçüt neden yetmiyordu

Önceki ölçüt: aynı seride iç (2020-2023) ve dış (2024-) dönemde en az 30 işlem ve PF > 1,2.

1. **Piyasa yönü ödüllendiriliyordu.** BTC, altın ve SPX bu yıllarda yükseldi; yükselen piyasada yalnız long duran her şey PF > 1,2 verir.
2. **Çoklu deneme düzeltmesi yoktu.** 2 521 strateji × 5-7 seri = 12 847 deneme yapıldı; bu kadar denemede şansla geçen çok olur.
3. **Aynı işlemleri üreten stratejiler ayrı sayılıyordu.**

Doğrudan kanıt (`kontrol_rastgele.py`, çıktı `cikti/kontrol_rastgele.md`): fiyata hiç bakmayan, yazı-turayla girip çıkan 1 000 rastgele
strateji aynı motordan geçirildi. **221'i (%22) önceki ölçütü geçti**; yalnız long olanların 334'ünden 162'si. Aynı rastgele
stratejilerden bu plandaki kapıların hepsini geçen: 0.

## Değişmeyenler

Stratejilerin kodu, motorlar (emir sonraki barın açılışında, 2×ATR stop, tek pozisyon, kaldıraçsız, bileşik), maliyetler
(kripto taraf başına %0,07; diğerleri %0,03), seriler ve dönemler önceki testlerle aynıdır. Motorlara yalnız işlem kaydı ve
sermaye eğrisini dışarı veren isteğe bağlı iki parametre eklendi; hesap değişmedi (MA sonuçları eski `sonuc_100.csv` ile aynı çıkıyor).

## Veri

`veri/` altında dondurulmuş tek veri seti; üç oturum aynı dosyaları kullanır, indirme yapmaz. Kaynak ve sha256: `veri/MANIFEST.json`.
BTC, XAU (GC=F), SPX (^GSPC), Brent (BZ=F): A/B testinin kullandığı dosyaların kopyası. ETH: Binance. Hepsi 2026-12-06 00:00 UTC'den
önceki barlar (tamamlanmamış son bar atıldı). İç dönem 2020-01-01..2023-12-31, dış dönem 2024-01-01..veri sonu.

## Kapılar (strateji × seri için sırayla; hepsi geçilmeli)

| Kapı | Koşul | İlke |
|---|---|---|
| K1 | Sinyaller, verinin son 300 barı kesilince ortak geçmişte değişmiyor | İleriye bakma yok |
| K2 | İç ve dış dönemde en az 30 işlem | Yeterli örnek |
| K3 | İç ve dış dönemde PF > 1,2 | Önceki ölçüt, aynen (K2+K3) |
| K4 | Maliyet 2 katına çıkınca iki dönemde de PF > 1,0 | Maliyete dayanıklılık |
| K5 | Piyasa yönünden arındırılmış getiri iki dönemde de > 0 | Kazanç zamanlamadan gelmeli, piyasanın yönünden değil |
| K6 | Arındırılmış getiri iki dönemde de sıfırdan anlamlı büyük; çoklu deneme düzeltmeli (Benjamini-Hochberg, q = 0,10) | Şansla açıklanamamalı |

**Arındırma (K5, K6).** Her barda stratejinin log getirisinden, "aynı yönde rastgele bir anda pozisyon taşımanın" beklenen getirisi
çıkarılır: `arin = bar getirisi − pozisyon yönü × serinin o dönemdeki ortalama bar getirisi`. Hep long duran bir strateji bu ölçüyle
sıfır alır; puan yalnız doğru zamanda içeride, yanlış zamanda dışarıda (ya da ters yönde) olmaktan gelir.

**Anlamlılık (K6).** Her dönem için `ortalama(arin) > 0` tek yönlü t-sınaması (p_iç, p_dış). İki dönem ayrı veridir; birleşik
p = max(p_iç, p_dış)². Aile = K1 ve K2'yi geçen bütün strateji×seri denemeleri (kârlılığa bakılmadan; birebir aynı işlemleri
üretenler tek deneme). Benjamini-Hochberg q = 0,10: geçenlerin beklenen şans payı en çok %10. Aile üç oturumun birleşimidir;
bu yüzden karar üç ölçüm dosyası toplandıktan sonra `karar.py` ile verilir.

## Sayım

Birim stratejidir: bir strateji kaç seride geçerse geçsin 1 sayılır. Ayrıca, herhangi bir seride birebir aynı işlemleri üreten
stratejiler tek "tekil strateji" olarak gruplanır (ör. MA setinde G7, S024 ve S087 aynı işlemleri üretiyor).

## Aday kademesi (kanıt değil)

K1..K5'i geçen ve iki dönemde ayrı ayrı p < 0,05 olanlar "aday" olarak ayrıca listelenir (`cikti/adaylar.csv`). Bu kademede
çoklu deneme düzeltmesi yoktur; rapor, hiç gerçek üstünlük olmasa bile şansla beklenen sayıyı (aile × 0,05²) yanında yazar.

## Çalıştırma

1. Her oturum kendi setini koşar: `python3 kos.py MA` / `python3 kos.py A` / `python3 kos.py B` → `cikti/olcum_<OTURUM>.csv`, `cikti/kos_<OTURUM>.json`. Ayrıntı: `OTURUM_TALIMATI.md`.
2. Üç ölçüm dosyası bir araya gelince: `python3 karar.py` → `cikti/RAPOR.md`, `cikti/gecenler.csv`, `cikti/adaylar.csv`, `cikti/karar.csv`.

Denetimler: `python3 -m unittest -v test_cekirdek` (t-dağılımı, BH, eğri-işlem tutarlılığı, al-tut puan almaz, geleceği gören hileli strateji geçer).

## Sınırlar

- Dış dönem önceki seçimde görülmüştü; gerçek ileri test paper dönemidir.
- Sınama istatistiği bir deneme koşusundan sonra kesinleşti: ilk tasarım işlem getirileri üzerindeydi; az kazanıp büyük kazanan (çarpık)
  stratejilerde güçsüz kaldığı için bar getirilerine geçildi. Eşikler (30 işlem, PF 1,2, maliyet ×2, q 0,10, p 0,05) değiştirilmedi.
- t-sınaması barlar arası bağımlılığı ve oynaklık kümelenmesini modellemez. Stratejiler birbirine benzer olduğundan geçenler birlikte geçer, birlikte kalır.
- Tekil sayım yalnız birebir aynı işlemleri birleştirir; çok benzer stratejiler ayrı sayılır.
- Sıfır geçen çıkması "hiçbiri çalışmaz" demek değildir; "bu veriyle şanstan ayırt edilemiyor" demektir.
