# Strateji kodlama rehberi (A ve B)

Dizin: `trader/research/kitap_test/`. Önce `ortak.py`, `motor.py`, `dogrula.py` oku (B için ayrıca `ortak_b.py`, `tanimlar.md`, `KODLAMA_REHBERI_B.md`).

## Modül biçimi (`stratejiler/<ad>.py`)
```python
from ortak import *          # B modülleri ayrıca: from ortak_b import *
STRATEJILER, KODLANMADI, NOT = {}, {}, {}
def s_<güvenli_id>(df):       # df: open, high, low, close, volume; UTC index
    ...
    return {"long_giris": ..., "short_giris": ..., "long_cikis": ..., "short_cikis": ..., "stop_atr": 2.0, "hedef_atr": None}
STRATEJILER["<kart id aynen>"] = s_<güvenli_id>
NOT["<kart id>"] = "kartta olmayıp varsayılandan alınan değerler: ..."
```
Dönen sözlükte `long_giris`/`short_giris`ten en az biri olmalı (bool Series, bar KAPANIŞINDA bilinen). Diğer anahtarlar isteğe bağlı; motorun davranışı `motor.py` başında.

## Kesin kurallar
1. UYDURMA YOK. Koşulları yalnız kartın `kural` metninden al. Kartta olmayan koşul EKLEME.
2. Kartta yazan sayı (periyot, eşik, oran) AYNEN kullanılır. Kartta olmayan parametre YALNIZ `VARSAYILAN` sözlüğünden (B için ayrıca ortak_b varsayılanları) alınır ve `NOT`a yazılır. Kendi sayını uydurma.
3. Stop/hedef: kart ATR, yüzde ya da swing ile veriyorsa uygula (yüzde ise `long_cikis`/`short_cikis` ile ya da stop_atr'ye çevirme YAPMA, çıkışı fiyatla kodla); vermiyorsa motorun varsayılanı (2×ATR stop, ters sinyalde çık). Kartta yazan çıkış kuralı varsa `long_cikis`/`short_cikis` ile kodla.
4. Kart yalnız long (ya da yalnız short) diyorsa yalnız onu kodla. "Tersi short için" diyorsa iki yönü kodla.
5. İleriye bakmak YASAK: `shift(-k)`, `center=True`, `bfill`, gelecekteki barı okuyan `.iloc[i+…]` yok.
6. Pip → %0,1 (`VARSAYILAN['yuzde_esik']` değil, sabit 0.001×fiyat). Sabit dolar/puan değerleri → aynı oranda yüzdeye çevir ve NOT'a yaz.
7. Kart 1m/5m/15m için yazılmışsa yine kodla (testte 4h/1d'de koşacak), NOT'a "kart kısa zaman dilimi" yaz.
8. Şu durumda KODLAMA, `KODLANMADI[id] = "neden"` yaz:
   - yalnız filtre / risk / boyut / çıkış kuralı, kendi giriş sinyali yok ("filtre: giriş yok")
   - ETIKET Z: saat/seans penceresi gerekir ve günlük/4s veride anlamsız ("saat penceresi")
   - ETIKET M: başka varlık (oran, spread, endeks, sepet) gerekir ("çoklu varlık")
   - ETIKET F: funding/OI/likidasyon gerekir ("vadeli verisi yok")
   - kural gerçekten mekanikleştirilemiyor (gerekçesiyle)
9. Her satırdaki id ya `STRATEJILER` ya `KODLANMADI` içinde olmalı; hiçbir id atlanmaz.
10. Bitince `cd trader/research/kitap_test && python3 dogrula.py stratejiler/<ad>.py` çalıştır; HATA varsa düzelt, hepsi TAMAM olana kadar.

## Ek kurallar (eksik tanımlar)
11. Kart "trend", "yükseliş/düşüş trendi", "trend yönünde" diyor ama tanım vermiyorsa: `trend_yonu(df)` kullan. "Yüksek hacim" tanımsızsa `asiri_hacim(df)`. "Üst zaman dilimi" (haftalık/günlük teyit) tanımsızsa `ust_tf(...)` ile bir üst periyot (1d veri için haftalık, 4h için günlük). Eşik/periyot eksikliği TEK BAŞINA kodlamama nedeni DEĞİLDİR: VARSAYILAN'dan al, NOT'a yaz.
12. Kart işlem yönünü belirtmiyorsa ve fikir doğası gereği simetrikse (kırılım, kesişim, sapma) iki yönü simetrik kodla; boğa/ayı formasyonu ise formasyonun yönünde kodla. NOT'a yaz.
13. "Mekanikleştirilemiyor" yalnız kural metninde hiçbir giriş koşulu yoksa kullanılır (yalnız genel fikir/tavsiye).
14. Pivot noktası (klasik/Camarilla/Fibonacci) ve Ichimoku: kartta formül/periyot yoksa ortak.py `pivot_noktalari`, `ichimoku` (standart formüller) kullanılır.
