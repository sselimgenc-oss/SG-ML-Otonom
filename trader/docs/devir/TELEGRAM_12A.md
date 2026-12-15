# Görev 12A · Telegram tasarımı

Antigravity ilk teslimde sadece analiz ve tasarım sunacak. Kullanıcıya menü örneklerini, her alanın kaynağını, eksik verileri ve sonraki geliştirme sırasını göster. Kod değişikliği, sunucu kurulumu, gerçek mesaj veya token gerekmez.

## İnceleme

- Önce [takım devrini](TAKIM_LIDERI_DEVIR_FORMU.md), ardından `trader/config/paper_strategies.json`, `trader/src/trader_panel/`, mevcut Telegram modülleri ve testlerini incele. `trader/scripts/` altında `faz_g_telegram_digest.py`, `faz_h_paper_runner.py`, `faz_f_ml1_shadow.py` ile veri akışını doğrula.
- Her ekran için kaynak dosya, tablo veya mevcut hesaplama fonksiyonunu göster. Mevcut dört salt okunur kopya ile elde edilemeyen alanları ayır. Eksik veride “Veri yok” ve gerekçe göster. Eski kayıtlar güncel sinyal gibi görünmesin.
- Telegram Bot API ve long polling kullanılması planlanıyor. Tek süreç, webhook gerektirmeyen kurulum, mevcut VM, PC ve telefonda aynı özel sohbet. Pano A hesaplarını yeniden kullan. Bot için web yayını gerekmez.

## Ana menü taslağı

Üstte sistem ve paper modu, son başarılı tarama, veri yaşı, aktif/hedef enstrüman sayısı, yeni sinyaller, açık ve kapanan işlemler görünsün. Sermaye ve dönem doğrulanırsa günlük ve haftalık getiri ekle. Başarı oranıyla birlikte örneklem sayısını ver. Saatleri Türkiye saatiyle göster, UTC sakla.

| Sol | Sağ |
| --- | --- |
| 🎯 Sinyaller | 💼 Portföy |
| 📊 Performans | 🧠 Yapay zekâ |
| 🌍 Piyasalar | 🧪 Stratejiler |
| 👁 Gölge takip | 📜 Geçmiş |
| 🔔 Bildirimler | ⚙️ Sistem |
| 🔄 Yenile | 🏠 Ana menü |

Butonlar mümkün olduğunda aynı mesajı güncellesin. Geri, ana menü, yenile ve sayfalama sun. Yenile son kaydı okur. Tarama veya işlem başlatmaz.

- **Sinyaller ve portföy** için piyasa filtresi, enstrüman, yön, süre, giriş, son fiyat ve zamanı, stop, mevcut hedefler, risk, R, ML1, birleşen stratejiler, geçerlilik, grafik ve favori tasarla. Portföyde beş satır/sayfa ve BIST için TRY ile USD gösterimi kullan.
- **Performans ve geçmiş** için gün, hafta, ay ve tüm dönem seçenekleri, kapanışlar, atlama nedenleri, başarı, toplam/ortalama R, kâr faktörü, maksimum düşüş ve mümkünse grafik tasarla. Farklı para birimlerini doğrudan toplama.
- **ML1** için model durumu, eğitim sayısı, skor dağılımı, puan aralığına göre gerçekleşen sonuç ve kalibrasyonu göster. Skoru kazanma olasılığı olarak sunma.
- **Piyasalar, stratejiler ve gölge** ekranlarında veri durumu, sonuçlar ve örneklem büyüklüğü bulunsun. Gizli arşiv yalnızca açık seçimle görüntülensin. Otomatik terfi yok.
- **Bildirimler ve sistem** için sinyal, paper stop/hedef/kapanış, günlük ve haftalık özet, veri kesintisi, son ve planlanan tarama, hata ve sürüm bilgileri tasarla. Bağlı olmayan kaynakları belirt.

## Güvenlik ve kabul ölçütleri

1. Her komut ve buton isteğinde sayısal kullanıcı ve özel sohbet kimliğini doğrula. Eksik ayarda erişimi reddet. Grup, kanal, yetkisiz kullanıcı ve eski butonları test et. Bot sohbetleri uçtan uca şifreli olmadığı için hassas veriyi en aza indir.
2. Motor ve orijinal veritabanları yazmaya kapalı kalsın. Tercih, favori ve bildirim geçmişini ayrı sakla. Emir, risk ve strateji değiştirme işlevi ekleme.
3. Yalnızca C10, C14, C16, C20, C08 işlem bildirimi üretebilir. Aynı enstrümanı birleştir. Gölge ve gizli kayıtları otomatik mesaj ve özetlere katma. İlk açılışta mevcut `notifications_main.jsonl` geçmişini atla. Son işlenen konumu ve olay kimliklerini kalıcı tut. Yeniden başlatma ve tekrar teslim testleri yap.
4. Gerçek anahtar, sohbet kimliği, OAuth dosyası, yedek veya işlem verisini Git'e ve günlüklere koyma. Testlerde Telegram'ı taklit et. Gerçek mesaj gönderme. Devir formundaki emir, risk ve holdout kilitlerini koru.

## Sonraki aşamalar

12B bot çekirdeği ve menüler, 12C veri bağlantıları ve ML1, 12D bildirimler ve grafikler, 12E test ve kurulum hazırlığı. Kullanıcı onayıyla ilerle. Kripto 29 için kapanmış 4 saatlik mumlar ve günlük veriyi doğrula. Tekrarlı çalıştırmada çift kayıt oluşmasını önle. Tarama sonrasında kopyaları yenile. ABD, BIST ve emtia kaynaklarını sonraki aşamada bağla. Gerçek veri akışı ve tazelik doğrulanmadan yeni sinyal gönderme.
