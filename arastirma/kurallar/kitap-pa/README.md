# Kitap kuralları (veri)

Trading kitaplarından birebir çıkarılan Price action kuralları. Kod değil, sadece veri.

- `price_action.csv`: Price action ailesindeki 3.078 kural (205 kitap; 1.563'ünde giriş dolu).
- `price_action_tam.csv`: giriş, stop ve hedefin üçü de dolu 127 kural (53 kitap).

Sütunlar: kural_no, kitap_adi, sayfa, giris, stop, hedef, filtre, zaman_dilimi, piyasa, alinti.
Alanlar kitaptaki haliyle; yorum eklenmedi.

## Eski kolların ham halleri (03.12 eklendi)
- `eski_kollar_ham.csv`: Eski PA kollarının (ilk kurulum T1/R1, TF1, B1, F1, S1, H2) dayandığı ham kaynak:
  `arastirma/otonom-arastirma/price-action-kural-katalogu.md` (16.11; 7 PA kaynağı: Ansiklopedi, Rayner Teo, Pansheriya,
  Damir, Minev, Brooks, Galen Woods). 58 katalog kuralı, metin olduğu gibi. `eski_kol` sütunu hangi kolun hangi kurala dayandığını gösterir.
  DİKKAT: katalog kitapların model çıkarımıdır; "(varsayılan)" etiketli sayılar kitapta yok (`varsayilan_sayi_var` sütunu).
  Kolların koddaki ek sayıları (EMA 50, gövde 0,5, 0,3 ATR tampon vb.) sonradan eklenmiştir, bu dosyaya alınmadı.
- `price_action_birlesik.csv`: kitap PA kuralları (3.078, `kaynak=kitap_birebir`) + katalog (58, `kaynak=eski_kol_katalogu`) = 3.136 satır.

## Strateji listesi (03.12)
- `price_action_strateji.csv`: girişi dolu, harfi harfine tekrarı çıkarılmış, "kurtarılamaz" olanları atılmış 1.291 strateji.
  `stil` sütunu: breakout 583, pullback 220, ortalamaya_donus 220, trend_takip 191, momentum 62, sahte_kirilim 15.
  `stil_yontemi`: anahtar_kelime (766) ya da ajan (belirsiz kalan 802'den 525'i; 277'si kurtarılamaz diye atıldı).
- Atılanlar `price_action_birlesik.csv` içinde duruyor (silinmedi).

## Giriş mantığına göre tekilleştirme (03.12)
- Her stil kendi içinde, yalnız giriş mantığına göre gruplandı (Sonnet ajanları; emin olunmayan ayrı bırakıldı).
- `price_action_gruplu.csv`: 1.291 stratejinin hepsi + `grup`, `temsilci`, `grup_boyu`.
- `price_action_tekil.csv`: her gruptan bir temsilci = 637 farklı giriş (temsilci: grupta stop+hedefi yazılı olan varsa o). 91'inde stop+hedef de var.
  breakout 283, ortalamaya_donus 105, pullback 99, trend_takip 85, momentum 51, sahte_kirilim 14.

## Kodlanabilirlik (Fable, 03.12)
- `price_action_kodlanabilirlik.csv`: 637 tekil giriş; `kodlanabilir` A (olduğu gibi) 34, B (küçük kriterle) 199, C (kodlanamaz) 404.
  `fable_not`: B için eklenmesi gereken kriterler (sayılar "öneri"), C için sebep. Girişi olmayan katalog filtre satırları C sayıldı.
