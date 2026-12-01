# Devir belgesi (ML Otonom)

Yeni bir Claude oturumu (hangi hesapta olursa olsun) işe buradan başlar. Önce bu dosyayı, sonra `karar-kaydi.md` dosyasının son 100 satırını okur.

## 1. Proje
- Binance USDT-M vadeli işlemlerde kâğıt (paper) bot. **Paper = canlı gibi** davranılır.
- Evren: 6 enstrüman (BTC, ETH, SOL, XRP, TRX, XAU; 29.11'de 7 hisse + BZ çıkarıldı). Giriş zaman dilimleri 4s / 1g (01.12 gece 1s kolları kaldırıldı; 1s veri akışı göstergeler ve 1g birleştirme için kalır). 37 etkin kurulum (IN1-VWAP yalnız 1s idi), 73 kol (kurulum × TF; 30.11'de 5 kurulum kaldırıldı (Fable notu 60 altı: IN1-HIZLIMA, IN1-FIYATMA, MF1-HARAMI, MF1-DELICI, MF1-CIMBIZ), 4 kurulum daha kaldırıldı (T1-GERI3 ve içindeki H2-MINI alt türü, IN1-RSI2, MF1-DISBAR, IN1-TK) ve 8 ikiz kurulum birleşti, eski ad → kalan kimlik: `arms.BIRLESEN_KURULUM`). 15 dakika kalıcı kapalı.
- Risk (01.12 akşam sahip kararı, kâğıt ≠ canlı): KÂĞIT işlem başı risk %1, kaldıraç 3 (01.12 gece 5 → 3), daily_max_loss 0,20; CANLI ayrı temkinli set: işlem başı risk %1, kaldıraç 3, daily_max_loss 0,08 (parite testi yalnız daily_max_loss farkına ve kâğıda özel kasa_sifirla'ya izin verir). Ortak: pozisyon notional ≤ 2 × kasa, evren 107 enstrüman (50 kripto, 50 hisse, 7 emtia; yeni 64 çift isteğe bağlı), max_positions 50, max_open_risk 0,20, hesap geneli max_same_dir_risk 0,20. Küme aynı yön tavanları: kripto 0,20 / hisse 0,20 / emtia 0,10. Dolum sonrası risk kontrolü %5 tolerans taşır. HARD_LIMITS (testnet/geri test) değişmedi.
- ML1: giriş filtresi. Temiz sınav dönemi 2026-11-26T20:00Z'de başladı. Sınavı geçmeden risk düz %1'dir. ML1 bantları kâğıtta 0,50/0,60/0,70 → %0,5/%1,0/%1,5 (tavan %1,5). 01.12 akşam: kâğıt kasa tek seferlik 1000'e sıfırlandı (`kasa_sifirla` işareti; ML1 öğrenme verisi ve defter korunur, pano yalnız sonrasını gösterir).
- Gölge model (tohum): tarihsel veriyle eğitilmiş, yalnız puan kaydeder, karara etki etmez. Paket `research/ml1/tohum_paket/`.

## 2. Repo, dal, sunucu
- Repo: `sselimgenc-oss/SG-ML-Otonom`. Bazı araçlarda eski adıyla `SG-Github-AB-proje` görünür; ikisi de çalışır.
- Çalışma dalı: `claude/charming-hawking-ab5w5q`. Sunucu, bu daldaki **CI'ı yeşil** commitleri (tests.yml) CI bittikten yaklaşık 5 dakika sonra kendisi kurar.
- Saatlik durum `canli-durum` dalına yazılır (`ml/durum.json`, `ml/pano.html`).
- Sunucu dizini `/home/trader/SG-Github-AB-proje/trader`. Python `.venv/bin/python`, `PYTHONPATH=src:paket`. Sistem python3'ünde numpy yok.
- Sunucu komutları sahibe **bash bloğunda SSH satırı** olarak verilir. Sunucuda bir seferde tek değişiklik yapılır.

## 3. Sahip kuralları (değişmez)
- Anahtar ve sırlar ASLA sohbete yazılmaz; sahipten anahtar yapıştırması istenmez.
- skip / xfail yok. Sahip istemedikçe PR açılmaz. Commit mesajlarında model adı geçmez.
- Cevaplar kısa, sade Türkçe; saatler TSİ (UTC+3).
- Para, limit, canlıya geçiş ve anahtar kararları **sahibindir**. Ajan kendi başına karar vermez, seçenek sunar. Sahip "Fable karar versin" derse Fable karar verir.
- **Kural dondurma:** yalnız hata düzeltmeleri ve sahibin onayladığı işler. GÖLGE'den sonra karmaşıklık ekleyen özellik eklenmez. Küçük güçlendirme serbesttir. Yeni ölçüm ancak başka bir ölçüm çıkarılırsa ya da birleştirilirse eklenir.
- Kararlar sabit sayılarla değil, güven aralığına dayalı tetiklerle verilir ("200 kutsal değil").
- Token tasarrufu: kritik düşünme Fable'a, uygulama ucuz modele (Sonnet/Haiku) verilir; lider doğrular.
- Sahip "canlıya geçiyoruz" derse şunlar hatırlatılır: panel şifresi, GitHub dal koruması, 2FA, Telegram ikinci doğrulama, denetim-3 bölüm 5 listesi.

## 4. Simülatör kuralı (29.11, kalıcı)
1. Tek simülatör: `research/sim_v2.py`. Her soru için yeni simülatör yazılmaz.
2. Her çevrimdışı testten önce `research/sim_v2_recon.py` kapısı geçilir: gerçek kâğıt işlemlerine karşı ortalama |ΔR| ≤ 0.03. Geçmezse test koşmaz.
3. Botun giriş, çıkış veya stop kuralı değişirse simülatör yeniden doğrulanır.

## 5. Son durum (29.11.2026)
- Bitenler: pano/Telegram denetimi, P1, P2, P2c, GÖLGE sekmesi, çıkış ölçümü, simülatör doğrulaması, sim_v2 ile 3 testin yeniden koşulması, tohum modelin yeniden eğitimi.
- Kararlar (ayrıntı `karar-kaydi.md`):
  - Evren değişmez (A): 200 coin yok, 1s kalır.
  - 55 kurulum birleştirilmez. (30.11 sahip kararıyla değişti: 8 ikiz birleşti, 9 kaldırıldı, 38 kurulum; alt tür `reasons`ta `alt:<KOD>`.)
  - Çıkış kurallarında değişiklik yok.
- Açık işler:
  - Testnet dolum ölçümü (P3): sahibin anahtarı ve onayı gerekir. Anahtar sohbete yazılmaz.
  - "1s kapatılsın mı?": ML1 sınavının TF kırılımı gelince sim_v2 sayılarıyla birlikte (1s −0.077, 4s −0.041, 1g +0.012 R) karar verilir.
  - Sürekli: GÖLGE ve K/Z sekmelerine haftalık bakılır; eksik dakika sayısı (17) izlenir.

## 6. Raporlar
`raporlar/` klasöründe çevrimdışı testlerin ve incelemelerin raporları var. 29.11'den önceki simülatörle yapılanların mutlak R değerleri şişiktir; güncel sayılar için `raporlar/sim_v2.md` okunur.

## 7. İki hesapla çalışma (öneri)
- Lider oturum görevi `docs/devir/gorevler/<tarih>-<ad>.md` dosyasına yazar. Dosyada ne yapılacağı, hangi dosyaların değişeceği, nasıl test edileceği ve bitti sayılma koşulu bulunur.
- İşçi oturum işi ayrı bir dalda (`isci/<ad>`) yapar, testleri çalıştırır ve gönderir.
- Lider işi kontrol eder; sunucunun izlediği dala yalnız onaylanan iş girer.
- Görevi iki oturum arasında sahip taşır.
