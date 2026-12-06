# Adil test raporu (betik çıktısı: karar.py)

Okunan dosyalar: olcum_A.csv, olcum_B.csv, olcum_MA.csv. Oturumlar: A, B, MA.
Kapıların tanımı ve gerekçesi: `PLAN.md`. Sayım birimi: strateji (kaç seride geçerse geçsin 1 sayılır).

## Huni: her kapıdan sonra kalan (kapılar sırayla, birikimli)

| Kapı | Koşul | A strateji | B strateji | MA strateji | Toplam strateji | Toplam strateji×seri |
|---|---|---|---|---|---|---|
| - | sınanan | 920 | 1480 | 121 | 2521 | 12847 |
| K1 | ileriye bakma yok (sinyal, veri sonundan 300 bar kesilince değişmiyor) | 920 | 1480 | 121 | 2521 | 12847 |
| K2 | iç ve dış dönemde en az 30 işlem | 738 | 1158 | 112 | 2008 | 5058 |
| K3 | iç ve dış dönemde PF > 1.2 (önceki ölçüt K2+K3 idi) | 302 | 501 | 95 | 898 | 1046 |
| K4 | maliyet 2 katına çıkınca iki dönemde de PF > 1.0 | 302 | 501 | 95 | 898 | 1046 |
| K5 | piyasa yönünden arındırılmış getiri iki dönemde de > 0 | 283 | 474 | 92 | 849 | 972 |
| K6 | arındırılmış getiri İKİ dönemde de sıfırdan anlamlı büyük; çoklu test düzeltmeli (BH, q=0.1) | 0 | 0 | 0 | 0 | 0 |

- Önceki ölçüt (yalnız K2+K3: aynı seride iki dönemde n≥30 ve PF>1.2) bu veriyle: **898 strateji**, 1046 strateji×seri.
- K6 ailesi (K1+K2'yi geçen, birebir aynı işlemler teke indirilmiş strateji×seri sınaması): 3538.
- Nedensellik denetimini (K1) geçemeyen: 0 strateji, 0 strateji×seri.

## Sonuç

**Bütün kapıları geçen: 0 strateji** (0 strateji×seri). Birebir aynı işlemleri üretenler tek sayılınca: **0 tekil strateji**. Bu kademede geçenlerin şansla geçmiş olma payı beklenen değerde en çok %10'dur (BH).

## Aday kademesi (çoklu test düzeltmesi YOK; kanıt değil, izleme listesi)

Koşul: K1..K5 ve arındırılmış getiri iki dönemde AYRI AYRI p < 0.05. **14 strateji** (14 strateji×seri), 10 tekil strateji.
Şans ölçüsü: ailedeki 3538 sınamadan, hiçbirinde gerçek üstünlük olmasa bile, iki dönemde birden p < 0.05 çıkması beklenen sayı 3538 × 0.05² = 8.8. Gözlenen (K3..K5'e bakılmadan, tekil sınama): 10. Buna göre iki dönemde anlamlı çıkanların kabaca %88'i şans olabilir.

### Adaylar

| Grup | Oturum | Strateji | Seri | İç n | İç PF | İç p | Dış n | Dış PF | Dış p | Dış getiri | Dış maks. düşüş |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | A | d-kartlar#122.6 | BTC_4h | 46 | 5.25 | 0.0027 | 53 | 2.60 | 0.016 | 274.6% | -23.9% |
| 2 | A | d-kartlar#1339.0 | BTC_1d | 48 | 4.53 | 0.01 | 33 | 4.73 | 0.002 | 640.4% | -32.2% |
| 3 | A | d-kartlar#1716.0 | BTC_4h | 64 | 3.84 | 0.036 | 49 | 2.53 | 0.046 | 221.8% | -43.2% |
| 3 | A | d-kartlar#2050.1 | BTC_4h | 64 | 3.84 | 0.036 | 49 | 2.53 | 0.046 | 221.8% | -43.2% |
| 4 | A | d-kartlar#462.2 | BTC_4h | 100 | 2.02 | 0.041 | 82 | 2.05 | 0.022 | 249.1% | -44.5% |
| 5 | B | d-kartlar#1029.0 | BTC_1d | 56 | 2.58 | 0.026 | 45 | 2.63 | 0.017 | 298.6% | -26.4% |
| 6 | B | d-kartlar#1061.0 | BRENT_1d | 100 | 2.15 | 0.019 | 67 | 2.60 | 0.028 | 200.7% | -24.4% |
| 6 | B | d-kartlar#1061.4 | BRENT_1d | 100 | 2.15 | 0.019 | 67 | 2.60 | 0.028 | 200.7% | -24.4% |
| 7 | MA | G7 EMA50 geri çekilme | BTC_4h | 53 | 4.44 | 0.044 | 38 | 3.96 | 0.0079 | 501.9% | -32.4% |
| 7 | MA | S024 | BTC_4h | 53 | 4.44 | 0.044 | 38 | 3.96 | 0.0079 | 501.9% | -32.4% |
| 7 | MA | S087 | BTC_4h | 53 | 4.44 | 0.044 | 38 | 3.96 | 0.0079 | 501.9% | -32.4% |
| 8 | MA | S046 | BTC_1d | 51 | 3.18 | 0.033 | 45 | 2.59 | 0.039 | 313.4% | -38.5% |
| 9 | MA | S092 | ETH_4h | 255 | 2.63 | 0.047 | 179 | 2.76 | 0.012 | 1198.7% | -41.8% |
| 10 | MA | S093 | BTC_1d | 47 | 3.10 | 0.044 | 39 | 3.09 | 0.019 | 431.0% | -36.9% |

## Sınırlar

- Dış dönem (2024-) önceki seçimde görülmüştü; gerçek ileri test paper dönemidir. Bu rapor canlı kullanım önerisi değildir.
- p-değerleri bar log getirilerinde tek yönlü t-sınamasıdır; barlar arası bağımlılık ve oynaklık kümelenmesi modellenmedi.
- Stratejilerin çoğu aynı seride birbirine benzer (ilişkili) sonuç üretir: geçenler birlikte geçer, birlikte kalır. BH pozitif bağımlılıkta geçerlidir ama gerçekleşen şans payı oynaktır.
- Tekil sayım yalnız BİREBİR aynı işlemleri birleştirir; çok benzer stratejiler ayrı sayılır.
- Kaldıraç, fonlama, vade kaydırma ve likidite modellenmedi (önceki testlerle aynı).
