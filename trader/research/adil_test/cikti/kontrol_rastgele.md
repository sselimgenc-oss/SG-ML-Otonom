# Şans kontrolü: rastgele stratejiler (betik çıktısı: kontrol_rastgele.py)

1000 rastgele strateji × 5 seri = 5000 satır. Sinyaller fiyattan bağımsızdır; hiçbirinde gerçek üstünlük YOKTUR.

| Ölçüt | Geçen strateji | Geçen strateji×seri |
|---|---|---|
| Önceki ölçüt (iki dönemde n≥30, PF>1.2) | 221 | 278 |
| K1..K5 (anlamlılık hariç) | 162 | 182 |
| Aday kademesi (K1..K5 + iki dönemde p<0,05) | 0 | 0 |
| Adil test, bütün kapılar (K1..K6) | 0 | 0 |

Önceki ölçütü geçen rastgele stratejilerin yön ve seri dağılımı (strateji×seri):

| yön | BRENT_1d | BTC_1d | BTC_4h | SPX_1d | XAU_1d |
|---|---|---|---|---|---|
| iki | 10 | 22 | 5 | 10 | 15 |
| long | 36 | 57 | 17 | 54 | 49 |
| short | 0 | 3 | 0 | 0 | 0 |

| yön | strateji | önceki ölçütü geçen strateji |
|---|---|---|
| iki | 333 | 56 |
| long | 334 | 162 |
| short | 333 | 3 |

