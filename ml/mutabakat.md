# İşlem mutabakatı

Son kontrol: 2026-12-02 07:51 (TSİ). İşlem: 10 (kapanan 1, açık 9). Uyuşmazlık: 1.

## Kontroller

| Kontrol | Sonuç | Ayrıntı |
|---|---|---|
| Kasa = başlangıç + Σ net K/Z | kaldı | Kasa 993,52 $ olmalı, kayıtta 1.993,52 $ · fark 1.000,00 $ |
| Net K/Z: SQL toplamı = motor toplamı = brüt - komisyon - fonlama | geçti | Defter toplamları tutuyor (-3,63 $) |
| Long toplamı (motor = panel) | geçti | Long işlemler panelle aynı (0 işlem) |
| Short toplamı (motor = panel) | geçti | Short işlemler panelle aynı (1 işlem) |
| Toplam kapanan (motor = panel 'tümü') | geçti | Kapanan işlemlerin toplamı panelle aynı (1 işlem) |
| Açık pozisyon sayısı (motor = panel = şerit = durum) | geçti | 9 açık işlem, hepsi aynı |
| Açık K/Z fiyat kaynağı (panel = motor mark) | geçti | Açık işlemlerin kâr/zararı panelle aynı |
| Günlük zarar limiti oranı (panel = kâğıt ayarı) | geçti | Günlük zarar limiti %20,00 (panelle aynı) |

## Bilgi

- Açık işlemlerin anlık kâr/zararı: kasada +33,79 $, panelde +33,54 $ · fark 0,25 $ (fiyat zamanlaması, uyuşmazlık sayılmaz)

## Telegram kaynağı

Telegram geçmişine erişim yok; motorun gönderdi kaydı (imleç) kullanıldı. Sıra: (1) gönderim kaydı islem_gonderildi.jsonl (ts, işlem no, tür, yön, K/Z; kayıt başlangıcından itibaren), (2) outbox 'sent' işaretleri (teslim edilmiş mesajın anahtarı; mesaj metni yok), (3) islem_imleci.json (duyurulmuş işlem numaraları). Gönderim kaydından önceki işlemlerde imleç yalnız 'duyuruldu' sayıldığını gösterir, mesaj metnini kanıtlamaz; mesaj sisteminden önceki işlemler 'Telegram öncesi' sayılır, uyuşmazlık değildir.

## Uyuşmazlıklar

- Kasa 993,52 $ olmalı, kayıtta 1.993,52 $ · fark 1.000,00 $

## İşlemler

| İşlem no | Kol | Coin | Yön | Durum | Açılış (TSİ) | Kapanış (TSİ) | Giriş | Çıkış | Brüt $ | Komisyon $ | Fonlama $ | Net K/Z $ | Panel | Telegram açıldı | Telegram kapandı |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 53 | Grafik: üçgen aşağı kırılımı · 1 saat | XPT | short | açık | 2026-12-02 01:00 | — | 1.311,620000 | — | — | 0,3338 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 54 | Grafik: yükselen kama · 1 saat | ETH | short | açık | 2026-12-02 01:00 | — | 1.679,950000 | — | — | 0,3427 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 55 | Grafik: yükselen kama · 1 saat | SOL | short | açık | 2026-12-02 01:00 | — | 73,220000 | — | — | 0,6436 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 56 | Grafik: yükselen kama · 1 saat | ADA | short | açık | 2026-12-02 01:00 | — | 0,149800 | — | — | 0,5161 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 57 | Sıkışma aşağı kırılımı · 1 saat | LINK | short | açık | 2026-12-02 01:00 | — | 9,051000 | — | — | 0,3215 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 58 | Grafik: yükselen kama · 1 saat | AVAX | short | açık | 2026-12-02 01:00 | — | 6,566000 | — | — | 0,4169 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 59 | Gösterge: bulut altı kırılımı · 1 saat | XMR | short | kapalı | 2026-12-02 01:00 | 2026-12-02 04:00 | 387,570000 | 390,440000 | -3,4497 | 0,4676 | -0,2830 | -3,6343 | aynı | gönderildi (kayıt) | gönderildi (kayıt) |
| 60 | Grafik: yükselen kama · 1 saat | 1000PEPE | short | açık | 2026-12-02 01:00 | — | 0,003508 | — | — | 0,0955 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 61 | Sıkışma aşağı kırılımı · 1 saat | PIEVERSE | short | açık | 2026-12-02 01:00 | — | 2,903300 | — | — | 0,0682 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
| 65 | Gösterge: bulut üstü kırılımı · 4 saat | LTC | long | açık | 2026-12-02 07:00 | — | 43,170000 | — | — | 0,2103 | 0,0000 | — | aynı | gönderildi (kayıt) | — |
