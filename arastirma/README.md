# Araştırma (tek çatı)

Daha önce 6 ayrı yerde duran araştırma malzemesi 5 Aralık 2026'da burada toplandı. Eski yollara yapılan tüm atıflar (workflow'lar, `.github/gorev` istemleri, belgeler) yeni yollara güncellendi. `surumler/` altındaki eski anlık görüntüler değiştirilmedi.

| Klasör | Eski yeri | İçerik |
|---|---|---|
| `kaynaklar/kitap-kartlari/` | `kitap-kartlari/` | 3.401 kitap özet kartı, yaklaşık 12.900 fikir (strateji, risk, özellik, doğrulama, ML) |
| `kurallar/kitap-pa/` | `surumler/0312-kitap-kurallar/kitap/` | 203 kitaptan 3.078 price action kuralı; stil ve grup sınıflaması, kodlanabilirlik notu (A/B/C) |
| `kurallar/yeni-kollar/` | `fikirler/yeni-kollar/` | LLM ile PDF'ten çıkarılmış kural setleri (kurallar, pa, pa_opus, pa_sonnet) ve çıkarım betikleri |
| `kurallar/pa_test/` | `surumler/0312-kitap-kurallar/pa_test/` | Kuralları koda dökme yönergesi, test protokolü, test kodu |
| `kurallar/katalog.csv` | yeni | **Tüm kurallar tek tabloda**: 4.696 kural, tekrar grupları |
| `kurallar/price-action-kural-katalogu.md` | `otonom-trading-arastirma/` | Elle yazılmış PA kural kataloğu (58 kural, `eski_kollar_ham.csv` ile aynı) |
| `kurallar/katalog_ozet.md` | yeni | Kaynak başına sayılar, tekrar analizi |
| `fikirler/` | `fikirler/` | 23 Kasım fikir tabloları, ajan görev sonuçları, düzeltme kayıtları |
| `otonom-arastirma/` | `otonom-trading-arastirma/` | GitHub otonom bot taramaları (Tur 3-6) ve dış kaynak notları. Projenin kendi tasarım belgeleri `trader/docs/` altına taşındı |
| `araclar/` | `arsiv-tarama/` ve yeni | Kitap tarama/kart betikleri, `katalog_olustur.py`, `sayfa_cakisma.py` |

**Taşınmayanlar:** `.github/kol-arastirma/` ve `.github/kol-test/` workflow'ların istem dosyalarıdır; `.github` altında kalmaları gerekir. `trader/research/` ise motorun kendi analiz kodudur.

## Kataloğu yeniden üretmek
```bash
python3 arastirma/araclar/katalog_olustur.py && python3 arastirma/araclar/sayfa_cakisma.py
```

## Tekrarlar: özet
- Ana klasörler arasında birebir aynı dosya yok. 247 dosya yalnızca `surumler/` yedeklerinde kopya olarak duruyor (beklenen durum).
- Kural düzeyinde iki sinyal var:
  - **Metin benzerliği:** 70 grup, büyük kısmı `price_action.csv` içinde.
  - **Kitap + sayfa:** 151 olası grup, 721 kural. Özellikle `kurallar_pa_opus` ve `kurallar_pa_sonnet` aynı 20 kitabı ayrı ayrı okumuş.
- `kitap-pa/price_action*.csv` dosyaları ayrı veri değil, aynı 3.078 kuralın ardışık süzme aşamaları.

## 5 Aralık temizliği
Mükerrer ve üretilmiş dosyalar silindi; klasör yaklaşık 113 MB'tan 28 MB'a indi. Silinenlerin tamamı `1f20659` commit'inde duruyor:
```bash
git checkout 1f20659 -- arastirma/<yol>
```
- `kurallar/kitap-pa/`: `price_action_tam`, `_strateji`, `_tekil` (birebir alt kümeler)
- `kurallar/pa_test/sonuc/`: `saglamlik/` (78 MB), `detay*.csv`, `PA_test_genis_evren.xlsx`. Özet dosyalar kaldı: `ozet_*.csv`, `PA_test_sonuclari.xlsx`
- `fikirler/pazartesi-23-11/`: `fikir-tablosu-ara-abc-ml.md`, `ml-fikir-tablosu-tur1.md` (final tabloda var)
- `fikirler/gorev/`: içeriği boş ya da yalnızca test çıktısı olan 8 koşu klasörü
- `otonom-arastirma/CLAUDE.md` (eski ajan bağlamı)
