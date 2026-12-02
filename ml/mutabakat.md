# İşlem mutabakatı

Son kontrol: 2026-12-02 13:49 (TSİ). İşlem: 13 (kapanan 5, açık 8). Uyuşmazlık: 0.

## Kontroller

| Kontrol | Sonuç | Ayrıntı |
|---|---|---|
| Kasa = başlangıç + Σ net K/Z | geçti | Cüzdan 1.966,66 $ tutuyor |
| Net K/Z: SQL toplamı = motor toplamı = brüt - komisyon - fonlama | geçti | Defter toplamları tutuyor (-30,21 $) |
| Long toplamı (motor = panel) | geçti | Long işlemler panelle aynı (1 işlem) |
| Short toplamı (motor = panel) | geçti | Short işlemler panelle aynı (4 işlem) |
| Toplam kapanan (motor = panel 'tümü') | geçti | Kapanan işlemlerin toplamı panelle aynı (5 işlem) |
| Açık pozisyon sayısı (motor = panel = şerit = durum) | geçti | 8 açık işlem, hepsi aynı |
| Açık K/Z fiyat kaynağı (panel = motor mark) | geçti | Açık işlemlerin kâr/zararı panelle aynı |
| Günlük zarar limiti oranı (panel = kâğıt ayarı) | geçti | Günlük zarar limiti %20,00 (panelle aynı) |

## Bilgi

- Açık işlemlerin anlık kâr/zararı: kasada +41,78 $, panelde +41,52 $ · fark 0,26 $ (fiyat zamanlaması, uyuşmazlık sayılmaz)

## Telegram kaynağı

Telegram geçmişine erişim yok; motorun gönderdi kaydı (imleç) kullanıldı. Sıra: (1) gönderim kaydı islem_gonderildi.jsonl (ts, işlem no, tür, yön, K/Z; kayıt başlangıcından itibaren), (2) outbox 'sent' işaretleri (teslim edilmiş mesajın anahtarı; mesaj metni yok), (3) islem_imleci.json (duyurulmuş işlem numaraları). Gönderim kaydından önceki işlemlerde imleç yalnız 'duyuruldu' sayıldığını gösterir, mesaj metnini kanıtlamaz; mesaj sisteminden önceki işlemler 'Telegram öncesi' sayılır, uyuşmazlık değildir.

## Uyuşmazlıklar

Yok.

## İşlemler

| İşlem no | Kol | Coin | Yön | Durum | Açılış (TSİ) | Kapanış (TSİ) | Giriş | Çıkış | Brüt $ | Komisyon $ | Fonlama $ | Net K/Z $ | Panel | Telegram açıldı | Telegram kapandı |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 53 | Grafik: üçgen aşağı kırılımı · 1 saat | XPT | short | açık | 2026-12-02 01:00 | — | 1.311,620000 | — | — | 0,3338 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 54 | Grafik: yükselen kama · 1 saat | ETH | short | açık | 2026-12-02 01:00 | — | 1.679,950000 | — | — | 0,3427 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 55 | Grafik: yükselen kama · 1 saat | SOL | short | kapalı | 2026-12-02 01:00 | 2026-12-02 11:00 | 73,220000 | 73,150000 | 1,2306 | 1,2866 | -0,0594 | 0,0034 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 56 | Grafik: yükselen kama · 1 saat | ADA | short | kapalı | 2026-12-02 01:00 | 2026-12-02 11:00 | 0,149800 | 0,149600 | 1,3780 | 1,0314 | -0,1080 | 0,4546 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 57 | Sıkışma aşağı kırılımı · 1 saat | LINK | short | açık | 2026-12-02 01:00 | — | 9,051000 | — | — | 0,3215 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 58 | Grafik: yükselen kama · 1 saat | AVAX | short | açık | 2026-12-02 01:00 | — | 6,566000 | — | — | 0,4169 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 59 | Gösterge: bulut altı kırılımı · 1 saat | XMR | short | kapalı | 2026-12-02 01:00 | 2026-12-02 04:00 | 387,570000 | 390,440000 | -3,4497 | 0,4676 | -0,2830 | -3,6343 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 60 | Grafik: yükselen kama · 1 saat | 1000PEPE | short | açık | 2026-12-02 01:00 | — | 0,003508 | — | — | 0,0955 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 61 | Sıkışma aşağı kırılımı · 1 saat | PIEVERSE | short | kapalı | 2026-12-02 01:00 | 2026-12-02 12:16 | 2,903300 | 3,321000 | -19,6319 | 0,1463 | -0,0211 | -19,7571 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 65 | Gösterge: bulut üstü kırılımı · 4 saat | LTC | long | kapalı | 2026-12-02 07:00 | 2026-12-02 11:00 | 43,170000 | 42,470000 | -6,8215 | 0,4173 | 0,0414 | -7,2802 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 66 | Mum: pin bar (üst fitil) · 1 saat | XRP | short | açık | 2026-12-02 12:00 | — | 0,947000 | — | — | 0,7773 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 67 | Grafik: ikili dip · 1 saat | DOGE | long | açık | 2026-12-02 12:00 | — | 0,059600 | — | — | 0,3616 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 68 | Sıkışma aşağı kırılımı · 1 saat | XMR | short | açık | 2026-12-02 12:00 | — | 386,080000 | — | — | 0,2324 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
