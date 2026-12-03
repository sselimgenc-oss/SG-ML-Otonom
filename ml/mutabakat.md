# İşlem mutabakatı

Son kontrol: 2026-12-03 07:40 (TSİ). İşlem: 13 (kapanan 13, açık 0). Uyuşmazlık: 0.

## Kontroller

| Kontrol | Sonuç | Ayrıntı |
|---|---|---|
| Kasa = başlangıç + Σ net K/Z | geçti | Cüzdan 1.969,72 $ tutuyor |
| Net K/Z: SQL toplamı = motor toplamı = brüt - komisyon - fonlama | geçti | Defter toplamları tutuyor (-30,28 $) |
| Long toplamı (motor = panel) | geçti | Long işlemler panelle aynı (2 işlem) |
| Short toplamı (motor = panel) | geçti | Short işlemler panelle aynı (11 işlem) |
| Toplam kapanan (motor = panel 'tümü') | geçti | Kapanan işlemlerin toplamı panelle aynı (13 işlem) |
| Açık pozisyon sayısı (motor = panel = şerit = durum) | geçti | 0 açık işlem, hepsi aynı |
| Açık K/Z fiyat kaynağı (panel = motor mark) | geçti | Açık işlem yok |
| Günlük zarar limiti oranı (panel = kâğıt ayarı) | geçti | Günlük zarar limiti %20,00 (panelle aynı) |

## Bilgi

- Açık işlemlerin anlık kâr/zararı: kasada +0,00 $, panelde +0,00 $ · fark 0,00 $ (fiyat zamanlaması, uyuşmazlık sayılmaz)

## Telegram kaynağı

Telegram geçmişine erişim yok; motorun gönderdi kaydı (imleç) kullanıldı. Sıra: (1) gönderim kaydı islem_gonderildi.jsonl (ts, işlem no, tür, yön, K/Z; kayıt başlangıcından itibaren), (2) outbox 'sent' işaretleri (teslim edilmiş mesajın anahtarı; mesaj metni yok), (3) islem_imleci.json (duyurulmuş işlem numaraları). Gönderim kaydından önceki işlemlerde imleç yalnız 'duyuruldu' sayıldığını gösterir, mesaj metnini kanıtlamaz; mesaj sisteminden önceki işlemler 'Telegram öncesi' sayılır, uyuşmazlık değildir.

## Uyuşmazlıklar

Yok.

## İşlemler

| İşlem no | Kol | Coin | Yön | Durum | Açılış (TSİ) | Kapanış (TSİ) | Giriş | Çıkış | Brüt $ | Komisyon $ | Fonlama $ | Net K/Z $ | Panel | Telegram açıldı | Telegram kapandı |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 53 | Grafik: üçgen aşağı kırılımı · 1 saat | XPT | short | kapalı | 2026-12-02 01:00 | 2026-12-02 15:33 | 1.311,620000 | 1.323,000000 | -5,7924 | 0,6705 | 0,0000 | -6,4629 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 54 | Grafik: yükselen kama · 1 saat | ETH | short | kapalı | 2026-12-02 01:00 | 2026-12-02 15:33 | 1.679,950000 | 1.683,830000 | -1,5830 | 0,6862 | -0,0755 | -2,1937 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 55 | Grafik: yükselen kama · 1 saat | SOL | short | kapalı | 2026-12-02 01:00 | 2026-12-02 11:00 | 73,220000 | 73,150000 | 1,2306 | 1,2866 | -0,0594 | 0,0034 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 56 | Grafik: yükselen kama · 1 saat | ADA | short | kapalı | 2026-12-02 01:00 | 2026-12-02 11:00 | 0,149800 | 0,149600 | 1,3780 | 1,0314 | -0,1080 | 0,4546 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 57 | Sıkışma aşağı kırılımı · 1 saat | LINK | short | kapalı | 2026-12-02 01:00 | 2026-12-02 15:33 | 9,051000 | 8,994000 | 4,0493 | 0,6410 | 0,0078 | 3,4005 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 58 | Grafik: yükselen kama · 1 saat | AVAX | short | kapalı | 2026-12-02 01:00 | 2026-12-02 15:33 | 6,566000 | 6,535000 | 3,9370 | 0,8319 | 0,0755 | 3,0296 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 59 | Gösterge: bulut altı kırılımı · 1 saat | XMR | short | kapalı | 2026-12-02 01:00 | 2026-12-02 04:00 | 387,570000 | 390,440000 | -3,4497 | 0,4676 | -0,2830 | -3,6343 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 60 | Grafik: yükselen kama · 1 saat | 1000PEPE | short | kapalı | 2026-12-02 01:00 | 2026-12-02 15:33 | 0,003508 | 0,003478 | 1,6328 | 0,1901 | 0,2399 | 1,2027 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 61 | Sıkışma aşağı kırılımı · 1 saat | PIEVERSE | short | kapalı | 2026-12-02 01:00 | 2026-12-02 12:16 | 2,903300 | 3,321000 | -19,6319 | 0,1463 | -0,0211 | -19,7571 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 65 | Gösterge: bulut üstü kırılımı · 4 saat | LTC | long | kapalı | 2026-12-02 07:00 | 2026-12-02 11:00 | 43,170000 | 42,470000 | -6,8215 | 0,4173 | 0,0414 | -7,2802 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 66 | Mum: pin bar (üst fitil) · 1 saat | XRP | short | kapalı | 2026-12-02 12:00 | 2026-12-02 15:33 | 0,947000 | 0,942300 | 7,7155 | 1,5507 | 0,0000 | 6,1648 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 67 | Grafik: ikili dip · 1 saat | DOGE | long | kapalı | 2026-12-02 12:00 | 2026-12-02 15:33 | 0,059600 | 0,059230 | -4,4896 | 0,7209 | 0,0000 | -5,2105 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 68 | Sıkışma aşağı kırılımı · 1 saat | XMR | short | kapalı | 2026-12-02 12:00 | 2026-12-02 15:33 | 386,080000 | 385,690000 | 0,4696 | 0,4646 | 0,0000 | 0,0050 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
