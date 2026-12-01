# İşlem mutabakatı

Son kontrol: 2026-12-01 19:56 (TSİ). İşlem: 39 (kapanan 27, açık 12). Uyuşmazlık: 0.

## Kontroller

| Kontrol | Sonuç | Ayrıntı |
|---|---|---|
| Kasa = başlangıç + Σ net K/Z | geçti | Kasa 933,08 $ tutuyor |
| Net K/Z: SQL toplamı = motor toplamı = brüt - komisyon - fonlama | geçti | Defter toplamları tutuyor (-65,21 $) |
| Long toplamı (motor = panel) | geçti | Long işlemler panelle aynı (3 işlem) |
| Short toplamı (motor = panel) | geçti | Short işlemler panelle aynı (24 işlem) |
| Toplam kapanan (motor = panel 'tümü') | geçti | Kapanan işlemlerin toplamı panelle aynı (27 işlem) |
| Açık pozisyon sayısı (motor = panel = şerit = durum) | geçti | 12 açık işlem, hepsi aynı |
| Açık K/Z fiyat kaynağı (panel = motor mark) | geçti | Açık işlemlerin kâr/zararı panelle aynı |
| Günlük zarar limiti oranı (panel = kâğıt ayarı) | geçti | Günlük zarar limiti %20,00 (panelle aynı) |

## Bilgi

- Açık işlemlerin anlık kâr/zararı: kasada +16,23 $, panelde +16,18 $ · fark 0,05 $ (fiyat zamanlaması, uyuşmazlık sayılmaz)

## Telegram kaynağı

Telegram geçmişine erişim yok; motorun gönderdi kaydı (imleç) kullanıldı. Sıra: (1) gönderim kaydı islem_gonderildi.jsonl (ts, işlem no, tür, yön, K/Z; kayıt başlangıcından itibaren), (2) outbox 'sent' işaretleri (teslim edilmiş mesajın anahtarı; mesaj metni yok), (3) islem_imleci.json (duyurulmuş işlem numaraları). Gönderim kaydından önceki işlemlerde imleç yalnız 'duyuruldu' sayıldığını gösterir, mesaj metnini kanıtlamaz; mesaj sisteminden önceki işlemler 'Telegram öncesi' sayılır, uyuşmazlık değildir.

## Uyuşmazlıklar

Yok.

## İşlemler

| İşlem no | Kol | Coin | Yön | Durum | Açılış (TSİ) | Kapanış (TSİ) | Giriş | Çıkış | Brüt $ | Komisyon $ | Fonlama $ | Net K/Z $ | Panel | Telegram açıldı | Telegram kapandı |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Gösterge: RSI(2) tepe · 4 saat | SOL | short | kapalı | 2026-11-26 23:00 | 2026-11-28 03:00 | 71,230000 | 71,640000 | -1,1439 | 0,1993 | -0,0445 | -1,2987 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 2 | Gösterge: RSI(2) tepe · 1 saat | ETH | short | kapalı | 2026-11-27 00:00 | 2026-11-27 02:00 | 1.703,510000 | 1.693,470000 | 3,2429 | 0,5486 | 0,0000 | 2,6943 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 3 | Düşüş trendi: tepkiden satış · 1 saat | TRX | short | kapalı | 2026-11-27 02:00 | 2026-11-27 06:08 | 0,303910 | 0,305300 | -4,5884 | 1,0055 | 0,0099 | -5,6038 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 4 | Düşüş trendi: 3 yükselen dibin kırılımıyla satış · 1 saat | BTC | short | kapalı | 2026-11-27 02:00 | 2026-11-27 05:07 | 60.511,200000 | 61.009,500000 | -7,9728 | 0,9722 | -0,0955 | -8,8495 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 5 | Düşüş trendi: tepkiden satış · 4 saat | XRP | short | kapalı | 2026-11-27 03:00 | 2026-11-27 08:52 | 0,943300 | 0,970300 | -9,5256 | 0,3376 | 0,0000 | -9,8632 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 6 | Fiyat: önceki dönem tepesi · 1 saat | BTC | short | kapalı | 2026-11-27 08:00 | 2026-11-27 11:17 | 61.379,300000 | 62.036,700000 | -8,5462 | 0,8022 | -0,0403 | -9,3081 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 7 | Gösterge: RSI 70 altına dönüş · 1 saat | ETH | short | kapalı | 2026-11-27 10:00 | 2026-11-27 17:38 | 1.733,280000 | 1.691,720000 | 16,3331 | 0,6730 | -0,0480 | 15,7081 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 8 | Gösterge: RSI(2) tepe · 4 saat | TRX | short | kapalı | 2026-11-27 11:00 | 2026-11-27 19:00 | 0,305280 | 0,301130 | 8,4618 | 0,6182 | 0,0599 | 7,7837 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 9 | Mum: pin bar (üst fitil) · 1 saat | XRP | short | kapalı | 2026-11-27 12:00 | 2026-11-27 17:34 | 0,975700 | 0,954100 | 16,0574 | 0,7173 | 0,0000 | 15,3401 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 10 | Gösterge: RSI(2) dip · 1 saat | BZ | long | kapalı | 2026-11-27 18:00 | 2026-11-27 19:36 | 91,250000 | 90,020000 | -9,6924 | 0,7142 | 0,0000 | -10,4066 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 11 | Grafik: üçlü tepe · 1 saat | MSFT | short | kapalı | 2026-11-27 18:00 | 2026-11-29 18:00 | 490,760000 | 497,410000 | -5,1870 | 0,3854 | 0,0000 | -5,5724 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 12 | Mum: iç çubuk aşağı kırılımı · 1 saat | NVDA | short | kapalı | 2026-11-27 18:00 | 2026-11-29 18:00 | 146,500000 | 151,880000 | -5,4876 | 0,1522 | -0,0486 | -5,5911 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 13 | Grafik: üçlü tepe · 1 saat | GOOGL | short | kapalı | 2026-11-27 18:00 | 2026-11-29 18:00 | 272,170000 | 279,280000 | -6,4701 | 0,2509 | -0,0066 | -6,7144 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 15 | Grafik: üçlü tepe · 1 saat | BTC | short | kapalı | 2026-11-27 18:00 | 2026-11-29 11:22 | 59.166,100000 | 58.520,600000 | 1,9365 | 0,1765 | -0,0534 | 1,8134 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 16 | Fiyat: değer boşluğu · 4 saat | META | long | kapalı | 2026-11-27 19:00 | 2026-11-29 21:18 | 635,720000 | 631,460000 | -1,7040 | 0,2534 | 0,0000 | -1,9574 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 17 | Mum: iç çubuk · 1 saat | BZ | long | kapalı | 2026-11-27 23:00 | 2026-11-29 21:18 | 90,840000 | 90,700000 | -1,0794 | 0,6998 | 0,0000 | -1,7792 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 18 | Mum: ayı yutan · 1 saat | SOL | short | kapalı | 2026-11-28 06:00 | 2026-11-28 13:50 | 71,650000 | 70,530000 | 12,7456 | 0,8090 | -0,0361 | 11,9727 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 19 | Trend aşağı kırılımı · 1 saat | ETH | short | kapalı | 2026-11-28 14:00 | 2026-11-29 14:38 | 1.645,520000 | 1.632,412517 | 5,8853 | 0,7359 | -0,0992 | 5,2486 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 20 | Grafik: üçlü tepe · 1 saat | SOL | short | kapalı | 2026-11-28 14:00 | 2026-11-30 14:00 | 70,690000 | 71,730000 | -3,0992 | 0,2122 | -0,0463 | -3,2651 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 21 | Grafik: yükselen kanal · 1 saat | BTC | short | kapalı | 2026-11-29 12:00 | 2026-12-01 12:00 | 58.686,200000 | 60.888,500000 | -4,4046 | 0,1196 | -0,0537 | -4,4705 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 22 | Sıkışma aşağı kırılımı · 4 saat | TRX | short | kapalı | 2026-11-29 15:00 | 2026-11-30 15:18 | 0,297450 | 0,297450 | 0,0000 | 0,6589 | 0,6164 | -1,2753 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 23 | Grafik: sahte yukarı kırılım · 4 saat | XAU | short | kapalı | 2026-11-30 07:00 | 2026-11-30 18:01 | 3.669,270000 | 3.667,430000 | 0,3183 | 0,6346 | -0,0242 | -0,2921 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 24 | Düşüş trendi: 3 yükselen dibin kırılımıyla satış · 4 saat | ETH | short | kapalı | 2026-11-30 15:00 | 2026-11-30 19:05 | 1.655,390000 | 1.635,870000 | 4,9386 | 0,4163 | -0,0178 | 4,5400 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 25 | Gösterge: bulut altı kırılımı · 1 saat | ETH | short | kapalı | 2026-11-30 22:00 | 2026-12-01 01:14 | 1.627,790000 | 1.655,840000 | -18,5410 | 1,0852 | 0,0000 | -19,6263 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 26 | Mum: ayı yutan · 1 saat | SOL | short | kapalı | 2026-11-30 22:00 | 2026-12-01 00:06 | 70,390000 | 71,150000 | -17,9512 | 1,6716 | 0,0000 | -19,6228 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 27 | Grafik: yükselen kama · 4 saat | XAU | short | açık | 2026-12-01 03:00 | — | 3.624,890000 | — | — | 0,3444 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 28 | Düşüş trendi: iki bacaklı tepkiden satış · 1 gün | MSFT | short | açık | 2026-12-01 03:00 | — | 486,670000 | — | — | 0,1095 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 29 | Mum: iç çubuk aşağı kırılımı · 1 gün | AAPL | short | açık | 2026-12-01 03:00 | — | 354,460000 | — | — | 0,2588 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 30 | Grafik: ikili dip · 1 gün | TSLA | long | açık | 2026-12-01 03:00 | — | 413,510000 | — | — | 0,0248 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 31 | Gösterge: EMA20'ye tepkiden satış · 1 gün | JPM | short | açık | 2026-12-01 03:00 | — | 323,170000 | — | — | 0,2698 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 32 | Gösterge: EMA20'ye tepkiden satış · 1 gün | XOM | short | kapalı | 2026-12-01 03:00 | 2026-12-01 16:29 | 161,430000 | 164,350000 | -9,8112 | 0,5473 | 0,2913 | -10,6499 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 33 | Grafik: düşen kama · 1 gün | NFLX | long | açık | 2026-12-01 03:00 | — | 61,690000 | — | — | 0,0574 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 34 | Grafik: ikili tepe · 1 gün | COST | short | açık | 2026-12-01 03:00 | — | 1.080,410000 | — | — | 0,0918 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 35 | Grafik: düşen kama · 1 gün | BCH | long | açık | 2026-12-01 03:00 | — | 212,820000 | — | — | 0,0302 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 36 | Mum: iç çubuk aşağı kırılımı · 1 gün | XMR | short | açık | 2026-12-01 03:00 | — | 393,870000 | — | — | 0,0225 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 37 | Grafik: ikili dip · 4 saat | NVDA | long | açık | 2026-12-01 15:00 | — | 159,110000 | — | — | 0,0541 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 38 | Gösterge: VWAP altına geçiş · 1 saat | SUI | short | kapalı | 2026-12-01 17:00 | 2026-12-01 18:00 | 0,676400 | 0,679200 | -3,3527 | 0,8116 | 0,0000 | -4,1643 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 39 | Düşüş trendi: eski destekten (artık direnç) satış · 4 saat | KO | short | açık | 2026-12-01 19:00 | — | 94,620000 | — | — | 0,3146 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 40 | Trend geri çekilmesi: eski direnç · 4 saat | INTC | long | açık | 2026-12-01 19:00 | — | 61,250000 | — | — | 0,1326 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
