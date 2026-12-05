# Devir belgesi (ML Otonom)

Yeni bir Claude oturumu (hangi hesapta olursa olsun) işe buradan başlar. Önce bu dosyayı, sonra `karar-kaydi.md` dosyasının son 100 satırını okur.

## 1. Proje (5 Aralık 2026 temizliği sonrası)
- Binance USDT-M vadeli işlemlerde kâğıt (paper) bot. **Paper = canlı gibi** davranılır.
- **Strateji yok:** etkin strateji `bos` (sinyal üretmez). Eski kurulumlar/kollar (IN1, GF1, MF1, PA2, T1, R1 ...) kaldırıldı. Yeni stratejiler `strategies/` altına yazılır, `strategies/registry.py` ile kaydedilir.
- Motor, risk, defter, panel, Telegram ve ML1 altyapısı çalışır durumda. ML1 eski kollarla eğitildiği için yeni stratejiyle sıfırdan öğrenecek (200 işlem soğuk başlangıç, eşik 0,50).
- Risk ayarları `guncel-rakamlar.md` içinde.
- Strateji fikirlerinin kaynağı: `arastirma/kaynaklar/kitap-kartlari/`.

## 2. Repo, dal, sunucu
- Repo: `sselimgenc-oss/SG-ML-Otonom`. Bazı araçlarda eski adıyla `SG-Github-AB-proje` görünür; ikisi de çalışır.
- Çalışma dalı: `main`. Sunucu, bu daldaki **CI'ı yeşil** commitleri (tests.yml) CI bittikten yaklaşık 5 dakika sonra kendisi kurar.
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

## 4. Açık işler
- Yeni strateji(ler)in tasarımı ve yazılması.
- `ml1/groups.py` ve `ml1_gorunum.py` içindeki kurulum→grup tablosu (iki kopya) yeni stratejiyle tek tabloya indirilecek.
- Canlı risk: `LiveRiskConfig` günlük kayıp hesabına açık riski katmıyor (`risk.py`); canlıya geçmeden düzeltilmeli.
- Testnet dolum ölçümü (P3): sahibin anahtarı ve onayı gerekir.
