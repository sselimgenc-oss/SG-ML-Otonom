# Kitap kartları

PDF kitaplığından LLM ile çıkarılmış özet kartlar. Kitapların kendisi değil; konu, puan ve projeye uyarlanmış fikir özetleri.
Yalnızca yerel dosya yolları (`dosya` alanı) kaldırıldı; başka hiçbir alan değiştirilmedi. `hata: json_okunamadi` olan 2 kartın içeriği `ham` alanındadır (kırpılmış JSON).

| Dosya | Kart | İçerik |
|---|---|---|
| a-kartlar.jsonl | 347 | Strateji klasörleri |
| b-kartlar.jsonl | 67 | Swing trade |
| c-kartlar.jsonl | 235 | Teknik analiz, price action |
| d-kartlar.jsonl | 2546 | Kripto, gösterge, forex, ekonomi, genel |
| ml-kartlar.jsonl | 43 | Algoritmik trading, makine öğrenmesi |
| derin_kartlar.jsonl | 163 | ML/algo kitaplarının bölüm bölüm derin okuması, S1–S12 uyarılarıyla |

Kart alanları (a–d, ml): `baslik_dosya`, `klasor`, `sha256`, `konu`, `tur`, `kitap_puani` (0–5), `okunacak_bolumler`,
`fikirler[]` → `baslik`, `tur` (strateji/risk/ozellik/dogrulama/ml_yontem), `kural`, `veri`, `zaman_dilimi`,
`kripto_7_24`, `maliyet_sonrasi`, `zaten_var`, `puan`, `ilginclik`.

Derin kart alanları: `kitap`, `sayfa`, `bolum_konusu`, `ilgili`, `yontemler[]` (`baslik`, `ne`, `nasil`, ...), `bizim_uygulamaya_uyari[]` (S1–S12).
