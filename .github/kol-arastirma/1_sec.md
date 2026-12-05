Sen kidemli bir kantitatif arastirmacisin. Yalniz okuyabilirsin (Read, Grep, Glob).
Kullanicinin trading PDF kutuphanesinden (69 kitap) cikarilmis 443 kural: arastirma/kurallar/yeni-kollar/kurallar.jsonl (alanlar: ad, tur, yon, giris, stop, hedef, filtre,
zaman_dilimi, iddia, sayfa, netlik, kitap, konu). Onceki deneme (tasarim_v2.md, kendi uydurdugumuz coklu teyitli surumler) gecmis veride zarar etti.
KULLANICI KARARI: uc kol (mum = MF1, grafik formasyonu = GF1, indikator = IN1) EKLENECEK ve motorda ogrenecek. Simdi kitaplarda EN COK KULLANILAN setuplari,
KITAPLARIN ANLATTIGI GIBI (kendi eklentilerimiz olmadan) deneyecegiz.

GOREV:
1. Tum 443 kurali oku. Benzer kurallari setup olarak grupla (or. "RSI 30 alti donus", "MACD sinyal kesisimi", "Bollinger alt bant donusu", "yutan + trend",
   "pin bar destekte", "OBO boyun kirilimi", "ikili dip", "bayrak kirilimi", "ucgen kirilimi", "hacimli kirilim", "MA kesisimi" ...).
   Her grup icin: kac kural, kac FARKLI kitap, ortalama netlik.
2. Her kategoride (mum / formasyon / indikator) en cok kitapta gecen 4 setupu sec (toplam 12). Esitlikte netligi yuksek olan.
3. Her setup icin kitaplarin COGUNLUGUNUN tarif ettigi kurali bilgisayarla test edilebilir kesinlikte yaz: giris (hangi mumda, hangi kosul), yon (long/short ayna),
   stop, hedef/cikis, zaman stopu (kitapta yoksa 48 mum), kitaplarin ortak filtresi (or. trend icin MA200) VARSA ekle, yoksa ekleme.
   Kitaplarda sayi farkliysa en sik gecen degeri kullan (or. RSI 14 ve 30/70). Pivot/formasyon tanimlarinda ileriye bakmayi engelleyen onay gecikmesini acikca yaz.
Son mesajinda YALNIZ Markdown, sade Turkce:
# Kitaplarda en cok kullanilan setuplar
## Grup sayimi (tablo: kategori | setup | kural | kitap | ort netlik), en cok kitaptan aza
## Secilen 12 setup (her biri: kod adi (or. MUM_YUTAN, FOR_IKILI_DIP, IND_RSI_3070), giris, stop, hedef, zaman stopu, filtre, dayanak kitaplar)
