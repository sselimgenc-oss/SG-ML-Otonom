# Gece kararları (25→26 Kasım 2026)

Sen uyurken onaylar Fable'dan alındı. Canlı, para, limit değerleri ve anahtarlar kapsam dışı.
Saatler TSİ.

| Saat | Konu | Karar | Kim | Gerekçe |
|---|---|---|---|---|
| 01:35 | Beklenen-R karar kuralı | Alınmadı, kod dala girmedi | Kontrolör | Saklı veride −0,0055R, mevcut kuraldan kötü; fayda yok |
| 01:45 | Kâğıtta sadece 4h/1d mi? | Hayır, 15m, 1h, 4h, 1d hepsi açık kalır (sen de onayladın). 4h/1d canlıya aday olarak ayrıca raporlanır (defterde zaman dilimi zaten kayıtlı, kod gerekmez) | Fable | Kâğıtta kayıp maliyetsiz, veri değerli; saklı veri bu seçim için artık temiz kanıt değil |
| 01:45 | Son sınav ölçütü (taslak, sınavdan önce dondurulacak) | 4h+1d birlikte tek hipotez; ölçüt: ortalama R > 0 ve haftalık blok bootstrap %90 alt sınırı > 0; geçmezse canlı yok | Fable önerisi | Sınavdan önce yazılı dondurulacak; senin onayın gerekecek |

**Sınavdan önce kontrol edilecek riskler (Fable):** işlemlerin aynı güne yığılması (gerçek örneklem küçük olabilir), kârın birkaç aya/coine/tek yöne toplanması, funding maliyeti, delist edilen coinler, çoklu karşılaştırma.

## Olay günlüğü (TSİ)
- 02:17 ML1 kâğıt kapısı GitHub testlerinden geçti (74f218c). Sunucu kendisi kuracak; sunucunun saatlik durum kaydından izleniyor.
- 02:40 Ders sistemi silme hazır (141 dosya, ~16.500 satır silindi; motor koduna dokunulmadı). Tam test bu makinede yeniden çalıştırılıyor.
- 02:20 ML1 sunucuda kuruldu, bot yeniden başladı. 03:00 kaydı: ilk 40 dakikada 3 aday ML1'den geçti, 26 aday eşik altında kaldı; hata sayaçları sıfır, girişler açık, 8 açık pozisyon.
- 03:15 **Karar (Fable): ML1 gece eğitimi rafa kaldırıldı, sunucuya gitmedi.** Gerekçe: eğitim verisi kilit nedeniyle 30.04.2026'da bitiyor, her gece aynı model çıkar; son sınav donmuş model ister; yeni iş/zamanlayıcı/sağlık kontrolü sadece arıza kaynağı olur. Kod yerel dalda ve /home/user/raf/ yamasında saklı; sınavdan sonra yeniden değerlendirilir.
- 03:40 **Karar (Fable): ders silme GÖNDERİLDİ (e3cc0e2).** Tam test: 8239 geçti, 2 bilinen konteyner testi; duman testi geçti. GitHub testleri yeşilse ~05:00 TSİ'de kurulur. Fable notu: test kırmızı olursa sabaha bırak.
- 04:00 Sadeleşme 2 (kol tavanları, kademeli küçültme, kol karantinası, M1 kolu) hazır: ~1.900 satır silindi, limit değerleri değişmedi. Ders silme üstüne taşınıyor; ölü kalan M1 eğitim servisi de bu adımda kaldırılıyor. Açık M1 pozisyonu varsa kurulumda piyasa fiyatından kapatılır (durum kaydında kurulum bilgisi yok, kontrol edilemedi).
- 04:20 Sadeleşme 2 hazır ve doğrulandı (32c6601): 99 dosya, ~3.800 satır silindi; M1 gece eğitim servisi de kalktı. Tam test: yalnız bilinen 2 konteyner testi + 1 düzeltilen test. Ders silme kurulunca Fable onayına gidecek.
- 04:20 Sadeleşme 3 (frenler 3 kata: işlem başı risk, günlük kayıp sınırı, toplam açık pozisyon) hazırlığı başladı. Kural: hiçbir limit değeri değişmez, yeni limit icat edilmez, belirsiz olan kalır.
- 04:22 Ders silme GitHub testlerinden geçti (e3cc0e2); sunucu kurulumu izleniyor.
- 04:26 Ders silme sunucuda kuruldu. 05:00 kaydı: hata sayaçları sıfır, girişler açık, 10 açık pozisyon, ML1 puanlıyor (2 geçti, 49 eşik altı).
- 05:05 **Karar (Fable): Sadeleşme 2 GÖNDERİLDİ (32c6601).** Kurulum önceki izleme penceresinden sonra düşer. Açık M1 pozisyonu varsa kurulumda kapanır (sabah raporda belirtilecek). Test kırmızıysa yeniden denenmez.
- 05:15 Sadeleşme 3 hazır (eac6e8c): kaldırılan frenler: kayıp serisi freni (5 kayıp/%4 günde riski yarıya indiren), korelasyon grubu (aynı yönde en fazla 4), 3x toplam büyüklük tavanı, 1d yön filtresi, küme tavanları. Kalanlar (değerleri aynı): işlem başı risk %1, günlük kayıp %8, toplam açık risk %12, aynı yön risk %6, en fazla 36 pozisyon, kaldıraç ve tasfiye mesafesi korumaları. **Risk merdiveni KALDI** (sermaye koruma durakları: tabandan −%20 inceleme, yatırılanın %60'ı taban, %85 kilit; canlı ön kontrolü buna bağlı) — bu para/limit konusu, kararı senin. Tam test: yalnız bilinen 2 konteyner testi.
- 05:15 Sadeleşme 4 (bekçi + Telegram outbox izin sorununun kalıcı çözümü) hazırlığı başladı.
- 05:30 **Senin kararın: risk merdiveni (sermaye koruma durakları) KALIYOR.**
- 05:55 Sadeleşme 2 GitHub testlerinden geçti; sunucu kurulumu izleniyor.
- 06:10 Sadeleşme 4 hazır (24d7aea): Telegram outbox izin sorunu kalıcı çözüldü (kök neden: root olarak çalışan bekçi 'sent' klasörünü root sahipli oluşturuyordu; artık klasör sahibine uyuyor, kurulum her seferinde sahipliği düzeltiyor, okuyucular takılmıyor). Bekçi ~25 denetimden ~15'e indi: bot çalışıyor mu, veri geliyor mu, defter yazılıyor mu, sermaye durakları, disk, yedek, yeniden başlama/bellek taşması, canlıya özel denetimler. Not: defter hatası ve sermaye durağı uyarıları artık Telegram'a da düşecek (önceden sessizdi). Testler + shellcheck geçti.
- 06:04 Sadeleşme 2 sunucuda kuruldu. 07:00 kaydı: hata yok, girişler açık, 9 açık pozisyon (önceki 10; biri kapanmış ya da M1 idi), ML1 puanlıyor.
- 07:05 **Karar (Fable): Sadeleşme 3 (frenler) GÖNDERİLDİ (eac6e8c).** Fable notu: yoğunlaşmayı artık yalnız %12 açık risk, %6 aynı yön riski ve kaldıraç tavanı sınırlıyor; ilk gün aynı yönde birikime bakılmalı.
- 08:27 Sadeleşme 3 GitHub testlerinden geçti (8065 geçti; bu sefer GitHub makinesi yavaştı, 84 dk sürdü, 90 dk sınırına yakın). Sunucu kurulumu izleniyor.
- 08:33 Sadeleşme 3 sunucuda kuruldu. 09:05 kaydı: hata yok, girişler açık, 9 açık pozisyon, ML1 puanlıyor (113 aday, 83 eşik altı, 106'sı stop genişliği nedeniyle elendi).
- 09:10 **Karar (Fable): Sadeleşme 4 (bekçi + outbox) GÖNDERİLDİ (24d7aea).** Kurulum önceki izleme penceresinden sonra düşer (GitHub testleri en az 50 dk). Fable notu: defter hatası ve sermaye durağı uyarıları artık Telegram'a gelir (gece uyandırabilir); bellek/swap denetimi kaldırıldı.
- 10:14 Sadeleşme 4 GitHub testlerinden geçti (24d7aea); sunucu kurulumu izleniyor.
- 10:18 Sadeleşme 4 sunucuda kuruldu. 11:00 kaydı: hata yok, girişler açık, 7 açık pozisyon, ML1 puanlıyor.

## Özet (11:00)
Gece 5 değişiklik sırayla sunucuya gitti, hepsi sorunsuz kuruldu: ML1 kâğıt kapısı, ders silme, kol sadeleştirme (+M1), frenler, bekçi + outbox izin düzeltmesi.
Rafa kalan: ML1 gece eğitimi (veri kilidi nedeniyle anlamsız), beklenen-R kuralı (fayda yok).

**Sana kalanlar:**
1. Telegram'da mutabakat ve "gönderildi" klasörü sorunsuz mu (sunucuda `ls -la` ile sent/ sahibi trader:trader-tg olmalı).
2. Aynı yönde pozisyon birikimine bir gün göz at (frenler azaldı; sınır artık %12 toplam / %6 aynı yön risk).
3. Son sınav ölçütünü (taslak yukarıda) onaylaman gerekiyor; sonra Mayıs–Ağustos verisi bir kez açılır.
4. GitHub testleri 84 dk'ya çıktı (sınır 90); taşarsa kurulum durur. Testleri hızlandırma/azaltma ayrı iş olarak önerilir.
- 11:10 **Son sınav protokolü donduruldu (Fable).** Commit 1532fc08c763b73021c2ba37034d98e9bb340b2b, protokol sha256 537eeb4ca4123b4328233361c455183cfd853fa01a348ced30180f0644696823. Birincil hipotez 4h+1d; kriter N≥60 ve ≥10 hafta, ortalama net R>0, haftalık blok bootstrap %5 alt sınırı>0. Sınav bir kez çalıştırılacak.
- 11:15 Son sınavı başlatma isteği güvenlik denetimince reddedildi (geri alınamaz tek atımlık iş). Senin açık onayını bekliyor; protokol dondurulmuş ve hazır.
- 11:25 Sınav öncesi ayrıntılı rapor hazır (zaman dilimi ve fikir grubu bazında): /home/user/ml1-ayrintili-rapor.md. Mayıs–Ağustos sınavı senin onayını bekliyor.
- 11:50 **Senin onayın: son sınav başlatıldı** (dondurulmuş protokol 1532fc0, tek atım).
- 12:05 Telegram outbox izinleri sunucuda doğrulandı: outbox ve sent/ trader:trader-tg 2770, dosyalar 0660 (kalıcı düzeltme çalışıyor).
- 12:07 **SON SINAV: GEÇTİ** (d6b73e6). 4h+1d: 1175 işlem, 19 hafta, ortalama +0,110 R, bootstrap %5 alt sınırı +0,050 (bağımsız yeniden hesapla doğrulandı). Uyarılar: tüm TF havuzu −0,007 R (15m −0,043 R zarar), Temmuz–Ağustos zayıf (+0,013/+0,038), kazancın neredeyse tamamı OSC_REVERSAL grubunda. Canlı kararı sende.
- 14:05 **Senin onayın: Pano + Telegram sadeleştirme GÖNDERİLDİ (5432468).** Tam test: 8006 geçti, yalnız bilinen 2 konteyner testi. GitHub testleri yeşilse sunucu kurar.
- 14:45 Bulgu: ORCL, HD, BRKB, JPM vb. Binance vadelide Mayıs 2026'da açıldı (NVDA Mart, TSLA Ocak); ML1 eğitim verisi 30.04.2026'da bitiyor → 18 enstrüman eğitimde yoktu.
- 14:50 **Senin kararın: "olanı kadar öğrensin".** Fable önerisi: ML1 ana modeli bir kez 43 enstrüman + 25.11'e kadarki veriyle yeniden eğitilir (gecelik döngü açılmaz). Önce ara kontrol: Ağustos sonuna kadar eğit, Eylül–Kasım'da eski modelle yan yana dene; geçerse son eğitim. Sıra: pano → anında öğrenme → yeni ana model, her biri ayrı kurulum.
- 14:50 **Senin kararların:** (1) ML1 canlıya bağlanacak — sıraya alındı, ucuz modelle az tokenle yapılacak; kurulum sırası: pano → anında öğrenme → yeni ML1 modeli → ML1 canlı bağlantısı. (2) Canlı kasa: **2.000 $** (yapılandırmada zaten 2.000 $, değişiklik gerekmiyor). (3) Canlıya geçiş şimdilik yok; geliştirmeye devam.
- 15:27 **Senin düzeltmen: eğitilenler tekrar eğitilmez, yalnız eksikler eğitilir.** Mevcut ML1 modeli başlangıç noktası kalır; yalnız eğitimde olmayan 18 enstrümanın Binance'teki tüm geçmişiyle güncellenir (anında öğrenmeyle aynı yöntem). Sıfırdan 43 enstrüman eğitimi iptal. Kısa kontrol: eski 25'te bozulma yok mu, yeni 18'de sonuç ne.
- 15:32 Pano + Telegram (5432468) GitHub testlerinden geçti (87 dk, sınıra 3 dk kala). Sunucu kurulumu izleniyor.
- 15:35 **18 enstrüman eğitimi BAŞARISIZ, kullanılmadı.** Eski modeli yalnız 18 enstrümanın geçmişiyle güncelleyince (Eylül–Kasım, 4s+1g): eski 25'te +0,115 R → +0,028 R, yeni 18'de −0,000 R → −0,062 R, geçme oranı %6,6 → %2,0. Paket atıldı. Fable: aynı matematik anında öğrenmede de 18'in kötü sonuçlarıyla eski 25'i bozabilir; öneri: anında öğrenme yalnız eski 25'ten öğrensin (18 yine işlem açar, kaydedilir). Kontrolör kararı: anında öğrenme gönderimi BEKLETİLDİ; Eylül–Kasım ileri doğru deneme yapılıyor (öğrenmesiz / 43'ten öğrenen / yalnız 25'ten öğrenen).
- 15:40 **Senin kararın: anında öğrenme bekletilmeyecek, gidecek.** Pano sunucuda kurulduğu doğrulanınca (16:09 kontrol) anında öğrenme + test hızlandırma (95e73e5) birlikte gönderilir. İleri doğru deneme arka planda sürer; sonucu bilgi için raporlanır.
- 16:10 **Denetim bitti** (/home/user/denetim-raporu.md): 165 bulgu, kritik 0, yüksek 0, orta 9; para/risk hesabında hata yok. **Senin onayın: Fable'ın önerdiği düzeltmelerin hepsi**, sırayla ve her biri ayrı kurulum: A) rapor çökmesi + pano uçları + Telegram kuyruğu + başa-baş etiketi (işleme dokunmaz) → B) ±5 kırpma (anında öğrenme oturduktan sonra) → C) kol sadeleştirme (R1-ALT/ERKEN'den biri, H2-YARI; önce ML1 etkisi ölçülüyor) → D) ölü kod temizliği (küçük partiler). Kayıt adımı kalıyor (Fable).
- 15:35 **Pano + Telegram sunucuda kuruldu** (motor 15:35:54'te yeniden başladı). 16:04 kaydı: hata yok, girişler açık, koruma normal, bakiye 916,55 $.
- 16:12 **ML1 anında öğrenme + test hızlandırma GÖNDERİLDİ (95e73e5)** — senin onayınla.
- 16:25 Senin isteğin: grup içi korelasyon ölçümü başladı (kripto/hisse/emtia, bağımsız bahis sayısı, işlem kümelenmesi). Senin onayın: korelasyon bitince "az enstrüman mı çok enstrüman mı" denemesi başlatılacak (A: 25 eğit/25 işlem, B: 25 eğit/küçük set işlem, C: küçük set eğit/küçük set işlem; küçük set kâra göre değil, likidite + bağımsızlık kuralıyla; görülmemiş dönemde).
- 16:45 Korelasyon sonucu: 19 kripto ≈ 2 bağımsız bahis (ort. korelasyon 0,64); ML1 kripto işlemlerinin ~1/3'ü bağımsız bilgi; XAU–XAG 0,86; petrol diğer her şeyden bağımsız (metallere −0,4). Rapor: scratchpad/korelasyon_raporu.md. Az/çok enstrüman denemesi başladı; küçük set önceden kayda alındı (kucuk_set_onkayit.md): BTC ETH TRX XMR HYPE + Mag7 + XAU BZ.
- 16:45 Anında öğrenme (95e73e5) GitHub testlerinden geçti: **34 dk** (paralel test; önce 87 dk). Sunucu kurulumu bekleniyor.
- 16:50 **ML1 anında öğrenme sunucuda kuruldu** (motor 16:50:41'de başladı). 17:04 kaydı: hata yok, girişler açık, koruma normal, bakiye 908,26 $; ML1 puanlıyor (ilk 14 dk: 37 aday tamponda, 26 eşik altı). Öğrenmenin kendi adım süresi durum kaydında yok; sunucuda dosyadan bakılacak.
- 17:55 **A paketi GÖNDERİLDİ (1fd021c)** — rapor çökmesi, pano veri uçları, Telegram kuyruğu, başa-baş etiketi. Tam test: 8034 geçti, yalnız bilinen 2 konteyner testi.
- 18:00 Kurulum çıkarma ölçümü (Ocak–Nisan 2026): 19 kopyayı çıkarmak güvenli (kararların %0,19'u değişir, 4s+1g +0,095→+0,103 R). Zayıf 59'u çıkarmak eğitimsiz modelde tüm TF'yi +78 R→~+340 R yapıyor ama %11,5 karar değişiyor (teyit sayısı düşünce eşik gevşiyor) — başka dönemde doğrulanmalı. Yeniden eğitim bu haliyle çok az işlem açıyor. Katalog: /home/user/kurulum-katalogu.pdf. Bulgu: ML1'den geçenlerin %72'si tek kurulum (IN1-RSI2).

## 18:16 TSİ — A paketi (1fd021c) kurulum kontrolü
- tests.yml #208 yeşil (bitti 17:58 TSİ).
- canli-durum 18:00 anlık görüntü: motor started_at hâlâ 16:50:41 (önceki kurulum) → A paketi henüz kurulmamış. Girişler açık, hata sayaçları 0, 7 açık pozisyon.
- 50 dk sonra (≈19:06 TSİ) tekrar kontrol planlandı.
- Aynı saatlerde: 71 kurulum puan tabloları (Fable kuralı, Haiku hesap) → /home/user/kurulum-puanlari.pdf. Güçlü 0, orta 2 (GF1-BAYRAK, IN1-RSI2), kopya 19. Silme kararı kullanıcıda.

## ~19:00 TSİ — Fable kesin kurulum kararı (öneri, kullanıcı kararı bekliyor)
- 4 grup (PA+PA2 29, GF1 13, MF1 12, IN1 17). 71 → 55; 16 çıkar.
- Çıkar: S1-HACIM, R1-ALT, R1-ERKEN, R1-HA, TF1-FITIL, TF1-HACIM, H2-YARI, B1-MUM, F1-IKINCI, PA2-UCVURUS, PA2-SEVIYE, PA2-TUKENIS, MF1-MARUBOZU, MF1-TERSCEKIC, MF1-UCASKER, MF1-YILDIZ.
- 16 birlikte (Oca–Nis 2026, yeniden eğitimsiz, konfluans dahil): flip %0,12; tüm TF 8494→8356 işlem, +77→+118R; 4h+1d ort 0,095→0,107.
- Betikler: scratchpad/fable_son/.

## 19:08 TSİ — A paketi kuruldu
- Motor started_at 15:04:50Z (18:04 TSİ), CI 14:58Z sonrası → 1fd021c kurulu. Girişler açık, callback/ledger hata 0.

## ~20:00 TSİ — 14 enstrüman / ML1 sıfırdan paketi gönderildi (kullanıcı "ok")
- Commit 63e3a26: 14 sabit enstrüman (otomatik evren kaldırıldı), 1h/4h/1d, 55 kurulum (162 kol, 18 grup), ML1 tohum silindi,
  öğrenme aşamasında her sinyal açılır, yalnız açılıp kapanan işlemden öğrenir, 200 işlem sonra eşik 0.50 ile süzer.
- Kullanıcı kararları: geçmiş öğrenme ve veriler arşivsiz silinecek; pano/pozisyon sıfırlanacak; 15m öğrenmesi yok.
- Yerel tam test: 8039 geçti, 2 bilinen WAL. Kurulumdan sonra kullanıcı deploy/sifirla_14.sh çalıştıracak.

## 20:10 TSİ — 63e3a26 kuruldu
- CI #209 yeşil (16:53Z), motor 16:56Z yeniden başladı, ayar_surumu 54cb95… (yeni). Girişler açık, hata 0. 7 eski açık pozisyon duruyor → sıfırlama bekleniyor.

## 20:15 TSİ — Sıfırlama doğrulandı
- sifirla_14.sh çalıştı (kullanıcı). Motor+feed 17:11Z'den beri çalışıyor. ML1 durum: asama ogrenme, kapali_islem 0, min_islem 200, esik 0.5, surum 0.
- Defter boş (trade_entries 0, açık pozisyon yok). Yeni dönem başladı.

## ~21:30 TSİ — Denetim 2 ve kararlar
- Denetim raporu: /home/user/denetim-raporu-2.md (kritik 1, yüksek 2, orta 21, düşük 50; ML sızıntı yok).
- Kullanıcı: "Hepsi Fable'ın önerisi gibi" → 14 sahip kararı Fable önerisiyle kabul (scratchpad/denetim2/duzeltme_plani.md):
  1 ilk paket öncesi son %20 sınaması; 2 dal koruma (GitHub ayarı); 3 pano parolası; 4 max_positions 14; 5 kütüphane R/R belgelensin;
  6 ölü kod ayrı pakette silinsin; 7 testnet ayarı kaldırılsın; 8 ölü mum ayıklama şimdi; 9 parametre okunamazsa son bilinenle çık + alarm;
  10 ML1 kurulamazsa giriş dur + Telegram; 11 reddedilenden öğrenmeme belgelensin; 12 geri test varsayılanı paper; 13 trail TIME_STOP sabiti sil; 14 hisse_teknoloji sil.
- Paket 1 (11 hata düzeltmesi, davranış değişmez) yazılıyor.

## CANLIYA GEÇİŞ ÖNCESİ SORULACAKLAR (kullanıcı: "canlıya geçiyoruz dersem önüme getir")
- Pano parolası (P7-09; Cloudflare Secret PANO_PAROLA + panel_worker Basic Auth; spec denetim2/paket2_3_spec.md S2).
- GitHub dal koruması (P7-02; ruleset + oto_guncelle event=push/ata denetimi; spec S1).
- GitHub hesabında iki adımlı doğrulama.
→ Bu üçü denetim paketlerinden çıkarıldı (kullanıcı kararı ~21:45 TSİ).

## ~22:10 TSİ — Paket 1 gönderildi (6f78460)
- P6-01 geri test ML1 yalıtımı + servis kilidi; sifirla_14 sağlamlık; P5-01, P5-02, P7-08; yorum düzeltmeleri. Yerel tam test 8050 geçti, 2 bilinen WAL.
- Paket 2 (sahip kararları; pano parolası ve dal koruması HARİÇ) yazılıyor.

## 21:09 TSİ — Sıfırlama sonrası ilk durum kaydı (18:02Z)
- Motor 17:11:52Z'den beri, girişler açık, hata 0, açık pozisyon 0. mutabakat_v1.json henüz yok (yeniden üretilecek).
- 21:25 TSİ kullanıcı: strateji-veri özelliği (6 saatlik Telegram belgesi) tamamen kaldırılsın → Paket 2'ye eklendi.
- 21:34 TSİ Paket 1 CI #210 yeşil (18:16Z); kurulum 22:05'te durum kaydından doğrulanacak.

## 22:05 TSİ — Paket 1 kuruldu, Paket 2 gönderildi
- Paket 1 (6f78460) motor 18:20:56Z yeniden başladı; girişler açık, hata 0.
- Paket 2 (38341d9) push: ML1 yayın öncesi sınama, ölü mum, max_positions 14, hisse_teknoloji yok, arıza davranışları, strateji-veri kaldırıldı, pano/Telegram 15m ve eski sınav gösterimi yok. Yerel 8077 geçti.
- Not: bilgisiz modelin sınavı şansla geçme olasılığı ~%16 (n=240), ~%6 (n=400).
- 22:30 TSİ Paket 3 (8d41601) yerelde hazır, 8000 geçti; Paket 2 kurulunca gönderilecek.
- 22:55 TSİ Paket 2 CI iki kez hız testlerinde düştü (CI kosucusu yükü; yerelde iki committe de aynı süre). Hız testleri CPU süresine çevrildi (eşik aynı), d081830 push. Paket 3 6ea194b'ye yeniden dayandı.
- 23:33 TSİ CI #212 yine iki hız testinde düştü (CPU süresiyle bile: GitHub koşucusu bu akşam yavaş). Hız testleri makine ölçeğine bağlandı (aynı süreçte referans iş, ölçek ≤4x), 8bb626d push. Bot paper'da çalışıyor, 1 açık pozisyon.
- 23:50 TSİ Paket 2 CI #213 yeşil (20:47Z). Kullanıcı 'gönder' → Paket 3 (037309b) push.
- 00:15 TSİ (27.11) kullanıcı kararı: risk yöntemi — öğrenme aşamasında sabit %1 kalır; ML1 sınavı geçince risk ML1 güvenine göre ölçeklenecek (seçenek 3). Oranlar/aralık henüz belirlenmedi. Short etiket düzeltmesi yazılıyor.
- Kullanıcı onayı: ML1 güven→risk bantları: p 0.50-0.60 %0,5; 0.60-0.70 %1; >0.70 %1,5 (tavan %1,5; %6/%12 sınırları aynı). Sınav geçene dek kapalı kod olarak yazılacak.

## 01:03 TSİ (27.11) — Paket 3 kuruldu, etiket düzeltmesi gönderildi
- Paket 3 (037309b) motor 21:05:36Z; girişler açık, hata 0, max 14, 2 açık pozisyon.
- Short etiket düzeltmesi (89805d8) push.
- 01:20 TSİ risk bantları paketi hazır (yerel tam test), etiket düzeltmesi kurulunca gönderilecek.

## 02:08 TSİ — Etiket düzeltmesi kuruldu, risk bantları gönderildi
- 89805d8 CI #215 yeşil (22:11Z), motor 22:18:29Z; girişler açık, hata 0, 3 açık pozisyon.
- Risk bantları (65b5e88) push.

## 03:05 TSİ — Risk bantları kuruldu; short etiketleri netleştirildi
- 65b5e88 motor 23:20:36Z; hata 0. Kullanıcı: "Trend tepki yükselişi deyip short açıyor" → 7 short etiketi "düşüş trendi: tepkiden satış" biçimine çevrildi, push.
- 03:25 TSİ kullanıcı kararı: Fable'ın birleşik stop kuralı ölçümsüz uygulanacak: taban=max(0,5 ATR, maliyet/0,20); doğal ≥0,7·taban → tabana genişlet (risk % aynı), <0,7·taban → atla; 55 kurulum için tek kural.

## 04:11 TSİ — Etiket ("tepkiden satış") kuruldu; birleşik stop tabanı gönderildi
- 086c0e1 motor 00:20:49Z; hata 0, 4 açık pozisyon. Stop tabanı (5f4956e) push.

## 05:08 TSİ — Birleşik stop tabanı kuruldu
- 5f4956e CI #218 yeşil (01:21Z), motor 01:25:49Z; girişler açık, hata 0, 4 açık pozisyon. Bugünkü tüm işler sunucuda.

## 27.11 — Denetim 3 (güvenlik/QA) tamam: /home/user/denetim-raporu-3.md
- Kritik 0, Yüksek 1 (root oto-güncelleme/dal), Orta 10, Düşük 39, Şüphe 12. Puan: kâğıt 7,25/10, canlıya hazırlık 6,5/10.
- Canlıya geçiş listesi raporun 5. bölümünde 12 maddeye çıktı (önceki 3 + 9 yeni). Düzeltme kararı kullanıcıda.
- Kullanıcı: denetim-3 maddeleri 3/4/5 canlıya bırakıldı (minute_gaps=0). Telegram 2FA önerildi. Şu an düzeltme yok.
- 27.11 Telegram: açılışlar tek tek (kurulum adıyla), saatlik sınır 20. Push.
- 27.11 kullanıcı: ML1 açılmayan sinyallerden de öğrensin (seçenek 2, gölge öğrenme). Uygulanıyor.
- 27.11 kullanıcı onayı (Fable adım planı): (1) bu paketlerden sonra 200 işleme kadar kural dondurma, yalnız hata düzeltmesi;
  (3) canlıya geçiş ölçütü (ön kayıt, sonradan değişmez): ≥300 kapanan GERÇEK işlem ve ≥8 hafta; maliyet sonrası ort. R bootstrap %90 alt sınırı > 0;
  en büyük düşüş ≤ %15; son 4 haftada kritik hata yok; + denetim-3 bölüm 5 12 madde; ilk 2 hafta düşük risk (%0,25–0,5);
  (4) küme bazlı aynı yön risk sınırı (kripto/hisse/emtia) — oran %3 mü %4 mü soruldu; (7) sınav başarısızsa +100 etiketli satır sonra tekrar.
  Gölge öğrenme: yalnız ML1 sekmesinde küçük not; gerçek paper görünümlerine karışmaz.
- Küme risk sınırı (Fable seçti, kullanıcı 'Fable ne derse'): aynı yön kripto %3, hisse %3, emtia %2; genel %6/%12/14 aynı. Gölge öğrenme paketinden sonra uygulanacak (ETA ölçümüyle birlikte), sonra dondurma.
- 2026-11-27T17:20:23Z kume risk siniri (kripto3/hisse3/emtia2) + 200 varis tahmini push 3df0d45; 8094 gecti, 2 bilinen WAL
- 2026-11-27T17:42:17Z 3df0d45 CI yesil (17:28Z). KURAL DONDURMA: 200 etiketli isleme kadar yalniz hata duzeltmesi. Kurulum dogrulamasi 18:01 durumunda.
- 2026-11-27T18:09:46Z 3df0d45 kuruldu (started_at 17:33:32Z, ayar_surumu f5eef2c9). minute_gaps 17, artmiyor.
- 2026-11-28T11:39:10Z HATA DUZELTME 0ec3350: pano ML1 sekmesi ogrenici durum.json okumuyordu (sanal notu/hiz/esik bos). 8096 gecti, 2 bilinen WAL.
- 2026-11-28T12:25:37Z SAHIP ONAYI: iyilestirme 3 paket. P1 olcum dogrulugu (eksik dakikada 15m ile temkinli stop + golge-gercek kiyas, fark buyukse sanal agirlik 0.5); P2 ML1 sinavi cok dilimli + denemede cita artisi (ilk 200 oncesi), kalibrasyon karnesi, risk bantlari ancak >=100 ML islemi + karne olumluysa (o zamana kadar duz %1), model arsivi + girdi kayma uyarisi; P3 testnet dolum olcumu (paralel). Bekleyen: kol kapatma 300 sonrasi, guvenlik canliya geciste.
- 2026-11-28T12:28:27Z SAHIP ONAYI: kurulum karsilastirma 1-6 (TF-arasi mukerrer olcumu, ust TF/kume kolon kaydi, ~20 girdili sade model golgede, karneye R buyuklugu, kutuphane payi izleme + deneme kaydi, belge rakamlari) Paket 2'ye eklendi. 7 (dedup/girdi/etiket degisikligi) 200'u bekler.
- 2026-11-28T12:29:07Z push d3be6aa: pano/Telegram denetim duzeltmeleri (31 madde). 8118 gecti, 2 bilinen WAL.
- 2026-11-28T12:30:30Z SAHIP: iz suren stop/sure cikisi 1m-5m-15m karsi-olgu olcumu P1'e eklendi (yalniz kayit). Sahip endisesi: olcumler daginik/unutuluyor -> tum yeni olcumler tek modulde (olcumler), tek cikti (var/learner/olcum/ozet.json), tek liste trader/docs/arayuz/inceleme-200.md (soru/olcum/ne zaman/karar kurali) + liste-kod eslesme testi.
- 2026-11-28T12:38:21Z SAHIP: 15m + ust TF (1h+4h uyumu) filtresi cevrimdisi gecmis-veri testi SIRAYA alindi (P1/P2 sonrasi, ucuz model, sunucuya dokunmaz). Karar kurali: >=200 islem, net beklenti %95 GA alt ucu >0, ayni kurulumun 1h sonucundan iyi; gecmezse 15m kalici kapanir, filtre degistirip tekrar yok. inceleme-200.md'ye tek satir.
- 2026-11-28T13:03:34Z SAHIP: cevrimdisi HTF testi genisletildi: 15m'e ek olarak 1h (4h+1d), 4h (1d), 1d (haftalik) filtreli/filtresiz kiyas. Canli: P2b HTF baglam kaydi 1d icin haftalik trend de eklensin. Kesin karar 200'de canli kayitla.
- 2026-11-28T13:04:22Z push 7bfdd17: P1 olcum dogrulugu. 8161 gecti, 2 bilinen WAL.
- 2026-11-28T13:31:36Z SAHIP: ogretim karsilastirma 7 olcum maddesi kabul (gercek/sanal ayrimi + gercek alt sinir, geometri-taban kiyasi, etkili orneklem, R/gecme egilimi, kapi karnesi uyarisi, gecmis-on-egitimli model golgede, docstring). + Panoda ayri GOLGE sekmesi: her golge olcum/model icin ne yapar, durum, ise yariyor mu, tamamlanma %, kalan gun, karar kurali (gercek paper gorunumlerine karismaz). Paket P2c (P2 sonrasi).
- 2026-11-28T13:37:15Z push f471dd0: P2+P2b. 8250 gecti, 2 bilinen WAL. Acik: TEMIZ_SINAV_BASI sunucuda dogrulanmali; deneme sayisi alt sinir 130; HTF esik 0.15R/n>=40 onerisi; ml1_ogren yedek kapsami belirsiz.
- 2026-11-28T13:46:30Z SAHIP ONAYI (onerdigin gibi): (1) model yayinlaninca reddedilen adaylarin ~1/10'u en dusuk riskle 'kesif' olarak acilir (karar #11 degisti); (2) olay basina sanal aday rastgele secilir; (3) yeni model yayindakinden iyi degilse yayinlanmaz; (4) saglamlik olcutleri: ilk sinav gercek satir AUC belirsizligi +/-0.10, pratik esikler 0.10R/0.05R, karar 'veri yetince' (GA esigi disliyor); (5) aylarca bekleme kabul, 0.25R'ye yukseltilmez. P2c'ye eklenecek.
- 2026-11-28T14:12:24Z CEVRIMDISI HTF TESTI: 15m filtreli -0.178R (1h'den kotu) -> 15m KALICI KAPALI (on-kayitli kural). HTF filtresi farki 1h +0.017, 4h +0.019, 1d -0.035 R; 0.10R esigine uzak -> filtre onerilmez. Not: basitlestirilmis sim (kismi kar/basabas/kural cikisi/fonlama/ML1 yok) mutlak seviyeler negatif; yalniz goreli kiyas gecerli. Rapor scratchpad/htf_test/rapor.md
- 2026-11-28T14:40:33Z DOGRULANDI (sunucu): ilk giris 2026-11-26T20:00Z, 19 giris. TEMIZ_SINAV_BASI 17:11Z -> 20:00Z olarak P2c'de duzeltiliyor.
- 2026-11-28T15:08:25Z SAHIP KURALI: GOLGE paketinden sonra karmasiklik ekleyen yeni ozellik/olcum yok. Kucuk guclendirmeler (hata, dogruluk, sadelestirme) serbest; her yeni olcum icin once mevcut birini kaldirma/birlestirme dusunulur. Kanit vermeyen olcumler karar noktasinda silinir.
- 2026-11-28T15:12:11Z push 1df998a: P2c GOLGE. 8333 gecti, 2 bilinen WAL. Elle adim: tohum model egitimi sunucuda (tohum_egit.py) yeni haftada.
- 2026-11-28T15:34:49Z 1df998a CI KIRMIZI (readiness var/ yol testi, CI'da var/ yok). Duzeltme push 1704564. 1df998a kurulmadi.
- 2026-11-28T16:01:00Z 1704564 (P2c + test duzeltmesi) CI yesil 15:49Z; kurulum ~15:55Z.
- 2026-11-28T16:38:37Z push 8eafdef: GOLGE 5 grup. 8337 gecti, 2 bilinen WAL. Tohum egitimi sunucuda basladi (pid 437068, 1.3G history).
- 2026-11-28T16:47:16Z Tohum egitimi sunucuda basladi (.venv/bin/python, PYTHONPATH=src:paket, nice 19, pid 438142). Not: sunucu python'u .venv; sistem python3'te numpy yok.
- 2026-11-28T20:12:13Z SAHIP: 50 kripto cevrimdisi test onaylandi (bulutta, sunucuya dokunmaz). On-kayit: secim = USDT-M vadeli, stabil haric, 2024-01-01 oncesi listeli, son 90 gun quote hacmine gore ilk 50 (kar verisi kullanilmaz). Soru: 4h+1d'de 55 kurulum genis kriptoda kazandiriyor mu? Kural: mevcut 5 disindaki 45 coin havuzunda net beklenti %95 GA alt sinir >0 ise 'genis kenar' -> D lehine kanit; degilse kripto kenari sans olabilir. Kiyas tabani: ayni basit sim ile mevcut 14.
- 2026-11-28T20:26:27Z 50 KRIPTO TESTI: 45 coin havuzu 4h+1d -0.038R (GA -0.067..-0.008) -> genis kenar YOK, coin ekleme desteklenmez. Mevcut 5: -0.012 (GA 0'i kapsar). Hisse+emtia ayni sim: -0.118 (en kotu). Kademe: ilk10 -0.009, 26-50 -0.043. Basit sim (kismi kar/fonlama/ML1 yok); yalniz goreli. Rapor scratchpad/coin50/rapor.md
- 2026-11-28T20:33:51Z SAHIP KARARI: A - evren degismez (14 enstruman sabit), kripto eklenmez, hisse cikarilmaz. Canli kagit veri karar versin; sinif bazli sonuclar GOLGE/K-Z'de izlenir. Kural dondurmasi suruyor.
- 2026-11-29T09:39:59Z Tohum egitimi BITTI ama zayif: egitim penceresi yalniz 2026-03-31..2026-04-30 (n=5835, 15790 sn). Sunucu var/history yalniz o ayi kapsiyor; XAU/BZ veri yok. Hedef 2024-01-01..26.11 tutmadi. Secenek: bulutta tam veriyle egit + paketi repo ile tasi.
- 2026-11-29T09:41:02Z SAHIP: A - tohum model bulutta tam veriyle (2024-01-01..26.11) yeniden egitilecek, paket GitHub ile sunucuya tasinacak.
- 29.11 13:27 TSİ: GÖLGE kart 'Kar / ar' bölünme düzeltmesi (CSS) itildi, 5c5dec9.
- 29.11 13:30 TSİ: Sahip onayı: çıkışlar açık/kapalı çevrimdışı ölçüm başlatıldı (ucuz model, rapor: scratchpad/cikis_olcum/rapor.md). Bota dokunmaz.
- 29.11 13:35 TSİ: Sahip kararı: 55 kurulum birleştirme YAPILMAYACAK (şimdilik 55 kalır; ileride işlem sayısı artınca raporlamada aile adıyla toplama değerlendirilir).
- 29.11 13:39 TSİ: Çıkış ölçümü bitti: bot çıkışları vs sabit 2R fark +0.001R (GA -0.006..+0.007) = fark yok. Kısmi kâr +0.010R, başabaş -0.011R, birbirini götürüyor. Değişiklik önerilmedi (kural dondurma). Rapor scratchpad/cikis_olcum/rapor.md
- 29.11 13:46 TSİ: Simülatör doğrulaması başladı (sahip onayı): sunucu ledger kopyası veri-aktar dalına itildi (1.2MB, 20 giriş/12 çıkış); ucuz model sim'i gerçek işlemlerle işlem işlem kıyaslıyor. Bitince veri-aktar dalı silinecek.
- 29.11 13:58 TSİ: Fable değerlendirmesi: 4s+1g / 200 coin ÖNERİLMEZ (≈4 bağımsız bahis, alt sıralar daha kötü, küme limiti işlem sayısını artırmaz, karar süresi kısalmaz). 1s'i kapatmak ayrı aday; sim doğrulaması bitmeden değil. Öneri A (değişiklik yok). Sahip kararı bekleniyor. Rapor scratchpad/coin200_fable/rapor.md
- 29.11 13:59 TSİ: Sahip kararı: A — evren ve TF'ler değişmez (200 coin yok, 1s kalır). 1s sonucu sınavın TF kırılımından izlenecek.
- 29.11 14:02 TSİ: Sim doğrulaması bitti: çekirdek doğru (giriş 20/20), ama sim'de 3 eksik: kural çıkışı (EXIT_RULE) yok, stop tabanı yok, R birimi farklı (×1.17 şişik). Düzeltilince |ΔR| 0.32→0.01. Önceki testlerin mutlak R'ları şişik; göreli sonuçlar büyük ölçüde geçerli ama garanti değil. veri-aktar dalı buradan silinemedi (uzak bağlantıyı kesti); sahip GitHub'dan silecek. Sahip kararı bekleniyor (sim düzelt + 3 testi yeniden koş?).
- 29.11 14:04 TSİ: Sahip kararı A: sim_v2 (3 eksik düzeltilmiş) + gerçek işlemle kapı (|ΔR|≤0.03) + çıkış/HTF-15m/50 coin testleri yeniden. Çıktı scratchpad/sim_v2/rapor.md
- 29.11 TSİ: KALICI KURAL (sahip onayı): (1) Tek simülatör: sim_v2; her soru için yeni sim yazılmaz. (2) Her çevrimdışı testten önce sim, gerçek kâğıt işlemlerine karşı kapıdan geçer (ort |ΔR| ≤ 0.03), geçmezse test koşmaz. (3) Botun giriş/çıkış/stop kuralı değişirse sim yeniden doğrulanır. Sebep: önceki testlerde sim'de kural çıkışı, stop tabanı ve R birimi eksik/yanlıştı; denetimler yalnız botu kapsıyordu.
- 29.11 14:38 TSİ: sim_v2 kapıyı geçti (12 işlem ort |ΔR| 0.0055). Yeniden koşum: çıkışlar fark yok (A−2R −0.001) AYNI; 15m 1s'ten kötü (−0.095 vs −0.077) AYNI, HTF etkisi ≤+0.011 AYNI; 50 coin: hisse/emtia en kötü AYNI, 'alt sıra daha kötü' ZAYIFLADI (45 coin −0.016, GA sıfırı kapsıyor). 14 enstrüman TF: 1s −0.077, 4s −0.041, 1g +0.012; kripto 1s de net eksi. Kararlar değişmedi. Rapor scratchpad/sim_v2/rapor.md
- 29.11 15:09 TSİ: Fable: sim_v2 repoya EVET (koşullu: sabit yollar, gerçek kapı çıkış kodu, repo içi aday üretimi, import yan etkisi yok, maliyetler config'ten, test). Sahip 'Fable tamam derse ekle' dedi; ucuz model ayrı worktree'de hazırlıyor, ben doğrulayıp iteceğim.
- 29.11 15:39 TSİ: Tohum (gölge) model bulutta yeniden eğitildi: 2024-02-20 → 2026-11-26 16:00Z, n=270537 (sunucudaki 5835 yerine), sha256 0248f3a2…, commit 4323148 (tohum_egit 'simdi' hatası da düzeltildi). Motor dosyayı mtime ile kendisi yeniden okur, yeniden başlatma gerekmez; yalnız gölge puan, karara etki etmez. CI sürüyor; sahip kurulum sonrası install komutunu çalıştıracak.
- 29.11 15:51 TSİ: Devir: docs/devir/ (DEVIR.md, karar-kaydi.md, 13 rapor) repoya itildi 4924b45. Bundan sonra karar kaydı repodaki docs/devir/karar-kaydi.md'ye de işlenecek.
- 29.11 16:00 TSİ: Fable kurulum benzersizlik: icat 0, ~26 aile repolarda yaygın, ~21 nadir (kanıtsız). Hüküm: yöntemde net artı, kurulum setinde nötr/hafif eksi. Öneriler (sınav sonrası): kurulum karnesi, eksi aileleri kapatma, 1s gözden geçirme, 8 birleştirme yeniden. Sahip kararı yok.
- 29.11 16:06 TSİ: Sahip onayı ('yap şimdi'): GÖLGE kol_karnesi yerinde değişiyor → 18 fikir grubu düzeyinde karne (n≥20 ve %90 üst sınır<0 → grup kapatma adayı, düzeltme 18 gruba göre); kurulum ayrıntısı grup içinde yalnız bilgi. Yeni ölçüm eklenmedi (yerinde değişiklik).
- 29.11 16:18 TSİ: Sunucuya tohum paketi kuruldu, sha256 0248f3a2… doğrulandı. (Sunucu 'System restart required' diyor — işletim sistemi güncellemesi; yeniden başlatma sahip kararı, acil değil.)
- 29.11 16:21 TSİ: Sunucu yeniden başlatıldı (OS güncellemesi); 4 servis active, 22 zamanlayıcı kayıtlı.
- 29.11 16:37 TSİ: Fable evren kararı: yalnız HİSSE çıkar (7/7 eksi, kriptoya fark GA sıfırı dışlıyor), EMTİA kalır (kriptodan ayırt edilemiyor, kanıt yok). İki aşama: retired_pairs → son pozisyon kapanınca config'ten silme. Sınav sıfırlanmaz. Akış ~−%20. Emtia gözden geçirme: 200. işlemde, ≥30 emtia işlemi ve %90 üst sınır<0 ise çıkar. Sahip onayı bekleniyor.
- 29.11 16:39 TSİ: SAHİP KARARI: evren 6 enstrüman = 5 kripto (BTC, ETH, SOL, XRP, TRX) + XAU/USDT (Binance altın vadelisi, zaten evrende). Çıkanlar: 7 hisse + BZ (petrol). Fable planı: Aşama 1 retired_pairs (yeni giriş yok, açıklar normal kapanır), Aşama 2 son pozisyon kapanınca config/test temizliği. Sınav sıfırlanmaz. Not: BZ için ayrı kanıt yok (emtia kriptodan ayırt edilemiyordu), sadelik tercihi.
- 29.11 17:22 TSİ: Sahip: bu hafta canlıya geçme planı (100 USD). Küçük hesap kontrolü: motor adıma AŞAĞI yuvarlar, min_notional altında işlemi ATLAR (risk aşılmaz; risk.py:314-320). Risk: BTC gibi büyük adımlı çiftlerde 100 USD'de hiç işlem açılmayabilir. Canlı filtre değerleri sunucudan okunacak. Sıra önerisi: kontrol → güvenlik listesi → 1-2 gün testnet → canlı.
- 29.11 17:23 TSİ: SAHİP: canlıya geçince testnet olmayacak, doğrudan canlı. Canlı geçiş tarihi ve tutarı HENÜZ KARARLAŞMADI (100–700 USD konuşuldu; BTC min işlem ~60 USD → 500 USD ~%98, 700 USD ~%99.7 BTC işlemi açılır).
- 29.11 18:31 TSİ: İtildi: fikir grubu karnesi (64f749b), sim_v2 (96e6aaa), evren Aşama 1 (5e93ef8), testler (1480cd0). Tam set: 8355 geçti, yalnız 2 ortam kaynaklı hata.
- 29.11 20:56 TSİ: SAHİP: Aşama 2 hemen. Aşama 2a itildi: kâğıtta emekli çiftlerin açık pozisyonları (META, BZ) motor yeniden başlarken force_exit ile kapanır. Aşama 2b (config'ten silme) bunlar kapanınca.
- 30.11 TSİ ~14:40: Aşama 2b gönderildi (8f2655c + 8d66ffc). Evren 6. max_positions 6 (= çift sayısı kuralı; sahip "a" dedi). Readiness test saati 2054'e alındı (bugün 09:00Z sonrası clock_skew saatli bombası).
- 30.11 TSİ: Sahip 5 kurulum kaldırmayı geri çekti; yerine 8 birleştirme (55→47), sonra Fable notlama sistemi ile 47 kurulum notlanacak, karar notları görünce.
- 30.11 TSİ: Sahip onayı — Fable notu (5 ölçüt) 60 altı 5 kurulum kaldırılacak: IN1-HIZLIMA 43, IN1-FIYATMA 54, MF1-HARAMI 54, MF1-DELICI 55, MF1-CIMBIZ 57. Hedef 55→47 (8 birleştirme)→42. Gerekçe: işlem sayısı azalması sahibin umurunda değil.
- 30.11 TSİ: S1 birleşik çıkış: iz süren stop (A) — sahip 'sen karar ver' dedi; gerekçe: sim_v2'de çıkış türü fark yaratmadı (2R'ye karşı −0.001 R), değişiklik ölçüm gerektirmez, ölçülü hedef kayda yazılır.
- 30.11 TSİ: Gönderildi 7da3cfc (8 birleştirme, 47) + 0ca76ed (5 kaldırma, 42 kurulum / 123 kol). Yerel tam test: 2 bilinen readonly hatası dışında temiz.
- 30.11 TSİ: CI yeşil c78156b (42 kurulum + test toleransı). Sunucu otomatik kurar.
- 30.11 TSİ: Sahip onayı (Fable hükmü) — çakışma+not ile 4 kurulum kaldırılıyor: T1-GERI3, IN1-RSI2, MF1-DISBAR, IN1-TK (42→38). Birleşik T1-GERI3 içindeki H2-MINI alt türü de gider.
- 30.11 TSİ: Sahip kararı — işlem başı risk %2 (kilit 0.014→0.02 açılacak), kaldıraç 5, büyüklük tavanı (max_notional_ratio) 2x kasa, aynı yön tavanı %6 kalır, açık risk %12 kalır, günlük kayıp %8 kalır. Kağıt = canlı. Canlı kasa ≤2000 $, iyi giderse zamanla 4000 $.
- 30.11 TSİ: Gönderildi e8589b4 (4 kaldırma, 38 kurulum / 111 kol).
- 30.11 TSİ: CI yeşil e8589b4 (38 kurulum). Sunucu otomatik kurar; ETH (T1-GERI3) açık işlem kapanır.
- 30.11 TSİ: Gönderildi 1f0ef32+6bffdd9 (risk %2, kaldıraç 5, notional 2x, küme kripto 0.06/emtia 0.04, dolum toleransı %5). Tam test temiz (2 bilinen).
- 30.11 TSİ: Stop genişliği kuralı (Fable: kalsın). 4/4 atlama incelendi: IN1-BOLL/MF1-YUTAN 1h, stop %0,16–0,68 < %0,7 eşik; hata yok. Sahip: eşik 0,7→0,5 ölçümü şimdilik yok, canlı akış izlenecek.
- 30.11 TSİ: CI yeşil 6bffdd9 (risk paketi). Sunucu otomatik kurar.
- 30.11 TSİ: Ölçüm (sim, 8193 işlem, 2 yıl): 4s/1g iz stopu 1s güncelleme farkı +0,0008R [−0,0009;+0,0027] anlamsız; kısmi kâr 0,75R 4s'te zararlı (−0,024R, GA sıfırı dışlıyor). Kısmi kâr eşiği kodda 1,5R (BE 1,0R). Kapı: |ΔR| 0,0054 ama n=5 (<10) formal geçmedi. Öneri: değişiklik yok.

## 30.11 gece — Ofis/YouTube fikri İPTAL
- Kullanıcı kararı: izometrik ofis + YouTube canlı yayını fikri tamamen iptal, projeden çıkarıldı. ETRE arşivi incelendi (Sonnet), "ML ofis" yan oturumu açılmıştı; kapatıldı. Depoda fikir notları "İPTAL" olarak işaretlendi.

## 30.11 gece — Evren 43'e dönüyor + risk paketi 2 (SAHİP KARARI)
- Gerekçe (sahip): 6 enstrümanla işlem açılmıyor, ML1 sınavı için gereken işlem sayısına ulaşmak aylar sürer.
- Evren: 6 → 43 (19 kripto, 20 hisse, XAU XAG BZ COPPER) — 8294e96 listesi. Kâğıt + canlı.
- İşlem başı risk %2 → %1. Kaldıraç 5 → 3. Büyüklük tavanı 2x kalır.
- Açık pozisyon tavanı 6 → 20; toplam açık risk tavanı %12 → %20.
- Küme aynı-yön tavanları: kripto %6, hisse %6 (yeni), emtia %4.
- Not: 29.11'de hisse+petrol 5/5 kayıp nedeniyle çıkarılmıştı; az örnek, sahip geri döndürdü.
- Hesap geneli aynı-yön tavanı %6 → %20 (sahip kararı). Fiilen küme tavanları (kripto 6 + hisse 6 + emtia 4 = %16) bağlar.

## 01.12 — Yanlış "giriş kapısı kapalı" Telegram uyarısı düzeltildi
- Sebep: `ledger_errors` (süreç ömrü sayacı) için Telegram metni yoktu; "ledger_gate" metnine düşüyordu. Bot durmamıştı.
- Düzeltme: doğru metin ("Kayıt defterinde yazma hatası sayıldı; girişler açık") + uyarı yalnız sayaç ARTINCA; yeniden başlatmada sıfırlanma artış sayılmaz. Trade kurallarına dokunulmadı.

## 01.12 — Evren 107'ye genişliyor + risk paketi 3 (SAHİP KARARI)
- Evren: 43 → 107 (50 kripto, 50 hisse, XAU XAG XPT XPD BZ COPPER NATGAS). Yeni 64 çift isteğe bağlı: Binance'te listeli değilse yalnız o çift bekler (`optional_waiting`), motor durmaz. Kâğıt + canlı.
- İşlem başı risk %1 → %2. Kaldıraç 3 → 5. Büyüklük tavanı 2x kalır. Günlük zarar tavanı %8 → %20.
- Açık pozisyon tavanı 20 → 50. Toplam açık risk %20 ve hesap geneli aynı yön %20 kalır.
- Küme aynı-yön tavanları: kripto %20, hisse %20, emtia %10.
- Kod: PAPER_LIMITS/LIVE_LIMITS daily_max_loss 0,08 → 0,20 (HARD_LIMITS değişmedi). TON dışlama listesinden çıkarıldı.
- Binance futures'ta olmayan aday çıkarılıp sıradaki alınacak: sunucu `aday_binance` raporunu durum dosyasına yazar, final liste 2. commit'te (config/aday_listesi.json sırası).

## 01.12 — Sahip kararları (ek)
- Kayıt (ledger) hatasının sebebi durum dosyasına yazılacak.
- 27.11'deki "canlıda ilk 2 hafta düşük risk" ön-kaydı GEÇERSİZ.
- ML1 risk bantları yeni %2 tabana göre; tavan %2 (ML1 riski %2'nin üstüne çıkaramaz).
- Öğrenme dönemi başlangıcı: 01.12 (107 evren + risk %2/5x kurulumu). Amaç ML'i erken beslemek; sahip canlı öncesi istatistiklere göre ayarları yeniden belirleyecek.
- ML1 bantları %1 / %2 / %2 (0,50/0,60/0,70) olarak onaylandı (sahip).

## 01.12 akşam — Fable değerlendirmesi uygulanıyor (SAHİP KARARI: "Fable ne diyorsa yap")
- Kâğıt: işlem başı risk %2 → %1 (aynı anda ~2x işlem, ML daha hızlı beslenir). Kaldıraç 5x, günlük %20, 50 pozisyon, küme tavanları aynı. ML1 bantları %1 tabana geri: %0,5 / %1 / %1,5, tavan %1,5.
- Canlı ayrı ve temkinli set: risk %1, kaldıraç 3x, günlük zarar %8. "Kâğıt = canlı" artık bu üç değer dışında geçerli.
- Ayar dondurma: en az 200 işlem ya da 4–6 hafta ayar değişmez (Binance 50/50 liste tamamlaması hariç). Sonuçlar kripto / hisse / emtia ayrı okunur.
- Not: 107 evrende kurulumlar yeni varlıklarda sim_v2 doğrulaması olmadan çalışıyor (kural bilinçli esnetildi); bu dönem sonuçları "keşif", kanıt değil.
- Pano sıfırlama (sahip): kâğıt kasa 1000 $'a döner, açık pozisyonlar kapatılır (bu kapanışlar ML'e öğretilmez), pano yeni kurulumdan başlar. ML öğrenmesi ve defter geçmişi korunur. Deploy sonrası tek seferlik, otomatik.
- Kod: PAPER_LIMITS target 0,01 / daily 0,20; LIVE_LIMITS target 0,01 / daily 0,08 (HARD_LIMITS değişmedi).
- Kâğıt kasa tek seferlik sıfırlama (`kasa_sifirla` id 2026-12-01-ogrenme, bakiye 1000): motor açılışta açık pozisyonları piyasadan kapatır (defter kodu `manual`; ML1 öğrenme örneği OLMAZ), kâğıt cüzdanı 1000'e, gün başı equity'yi ve risk merdiveni tabanını (eski günlük `.bak` olarak saklanır) sıfırlar; `pano_baslangic.json` ile pano/rapor yalnız sonrasını gösterir. Defter ve ML1 verisi silinmez. Canlı bu işareti desteklemez.
- Saatlik durum yayınına ml1_durum.json eklendi (aday_binance + ledger_hata buradan okunur).
- (01.12) Sahip: kasa sıfırlama besleme düzeltmesinden sonra açılacak (onaylandı). Bekleyen fikirler listesi tutulacak; dondurma süresince uygulanmaz.

## 01.12 gece — 1 saatlik kollar kaldırılıyor + liste düzeltmesi (SAHİP KARARI)
- sim_v2 (2025-03 → 2026-11, data.binance.vision, 90 çift): işlem başı ort. R 1h −0,073 / 4h −0,043 / 1d −0,015; 1h her sınıfta en kötü. (Karar sonradan geri alındı, aşağıya bak.)
- CVX Binance'te Chevron değil Convex (kripto) → çıkarıldı. T de Threshold (kripto) → aday dışı.
- Binance'te olmayan hisseler (GE LIN MA MS PG PM RTX TMO WFC) + CVX yerine sıradakiler: ANET BABA DIS DELL GEV MCD C KLAC ARM QCOM.
- Kripto piyasa değeri sırasıyla, Binance'te olanlardan ilk 50: MNT yok → çıkarıldı; sırada önce gelen CC M JST VVV PIEVERSE NIGHT LIT eklenir, INJ CAKE STX DASH ZRO FIL çıkar.
- (01.12 gece, sahip) Kâğıt kaldıraç 5x → 3x (canlı ile aynı).
- (01.12 gece) Sunucu raporu: TON/USDT Binance'te işlem görmüyor → yerine sıradaki INJ.

## 02.12 — SAHİP KARARI: akşamki yeni yön tamamen iptal
- Price action/100 coin/1 günlük yeni yön ve ona bağlı bütün kararlar projeden kaldırıldı.
- 1 saatlik kollar geri (111 kol: 1s+4s+1g). Kaldıraç 3x ve evren düzeltmesi (50/50/7) aynen.
- Kâğıt kasa 2000 $ (kasa_sifirla yeni id 2026-12-02-2000).
- 02.12 SAHİP: Fable'ın ML1 güçlendirme planı kabul (adım 1 geçmiş tekrar oynatma + adım 2 dürüst sınav başladı; ucuz modeller: Haiku veri, Sonnet kod; Fable sonda tek inceleme).
