# SG-ML-Otonom

Binance USDT-M vadeli işlemlerde çalışan, makine öğrenmesi filtreli, kendini koruyan otonom alım-satım botu.

| Klasör | İçerik |
|---|---|
| [`trader/`](trader/) | **Ana sistem:** motor, risk, ML1, panel, Telegram, testler, sunucu kurulumu |
| [`trader/docs/`](trader/docs/README.md) | Tüm teknik belgeler, ana parçalara göre ayrılmış (motor, strateji, ml, risk, veri, arayüz, operasyon, denetim) |
| [`arastirma/`](arastirma/README.md) | Kitap kartları (PDF kütüphanesinin özetleri) ve kart üretme araçları |
| [`.github/`](.github/) | Otomatik testler (her gönderimde çalışır) |

**Durum (Aralık 2026):** Paper öğrenen profili `neon_v1` ile BTC/USDT ve XAU/USDT üzerinde çalışacak şekilde ayarlı. Canlı profil mevcut `bos` stratejisini ve ayrı geniş parite evrenini korur. Ortam ayarları ve geçiş adımları için [`trader/docs/`](trader/docs/README.md) belgelerine bakın.
