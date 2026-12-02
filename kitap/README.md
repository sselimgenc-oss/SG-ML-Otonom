# Kitap kuralları (veri)

Trading kitaplarından birebir çıkarılan Price action kuralları. Kod değil, sadece veri.

- `price_action.csv`: Price action ailesindeki 3.078 kural (205 kitap; 1.563'ünde giriş dolu).
- `price_action_tam.csv`: giriş, stop ve hedefin üçü de dolu 127 kural (53 kitap).

Sütunlar: kural_no, kitap_adi, sayfa, giris, stop, hedef, filtre, zaman_dilimi, piyasa, alinti.
Alanlar kitaptaki haliyle; yorum eklenmedi.

## Eski kolların ham halleri (03.12 eklendi)
- `eski_kollar_ham.csv`: Eski PA kollarının (ilk kurulum T1/R1, TF1, B1, F1, S1, H2) dayandığı ham kaynak:
  `otonom-trading-arastirma/price-action-kural-katalogu.md` (16.11; 7 PA kaynağı: Ansiklopedi, Rayner Teo, Pansheriya,
  Damir, Minev, Brooks, Galen Woods). 58 katalog kuralı, metin olduğu gibi. `eski_kol` sütunu hangi kolun hangi kurala dayandığını gösterir.
  DİKKAT: katalog kitapların model çıkarımıdır; "(varsayılan)" etiketli sayılar kitapta yok (`varsayilan_sayi_var` sütunu).
  Kolların koddaki ek sayıları (EMA 50, gövde 0,5, 0,3 ATR tampon vb.) sonradan eklenmiştir, bu dosyaya alınmadı.
- `price_action_birlesik.csv`: kitap PA kuralları (3.078, `kaynak=kitap_birebir`) + katalog (58, `kaynak=eski_kol_katalogu`) = 3.136 satır.
