# GÖREV-12E · Telegram Kontrol Merkezi Kurulum ve Denetim Rehberi

> **Durum:** Kod ve testler (`12B + 12C + 12D`) tamamlandı; gerçek token ve sunucu kurulumu kullanıcı onayıyla bu rehberdeki sırayla yapılır.  
> **Güvenlik:** Canlı emir kilidi (`LiveExecutionDisabledError`), holdout kilidi (`< 2026-05-01`), salt-okunur izolasyon ve 32 strateji sözleşmesi korunur.

## 1. Sunucu Dizin ve Yetki Ayrımı (Mevcut VM)

- **Salt-okunur veri klasörü (`TELEGRAM_DATA_DIR`):** `/var/lib/trader-panel/learner`  
  - Mevcut 4 kopya (`status.json`, `ledger.sqlite`, `olcum/ozet.json`, `ml1_ogren/durum.json`) ile doğrudan çalışır.
  - Sinyaller, Gölge detay ve Gizli Arşiv için `/usr/local/sbin/sg-sync-panel-data.py` kopyalama listesine (salt-okunur, `journal_mode=DELETE` koruyarak) şu 4 dosya eklenebilir:
    1. `notifications_main.jsonl`
    2. `ml1_ogren/model_32.json`
    3. `shadow_trades.sqlite`
    4. `hidden_archive.sqlite`
- **Botun kendi yazılabilir klasörü (`TELEGRAM_STATE_DIR`):** `/var/lib/trader-telegram`  
  - Yalnızca `offset.json`, `prefs.json`, `favorites.json`, `watermark.json` ve token maskeli `audit.jsonl` tutulur.
  - `trader-panel` hesabı veya ayrı `trader-telegram` hesabı bu klasöre yazabilir; `/opt/trader/var/learner` klasörüne **hiçbir yazma izni verilmez**.

## 2. Sır ve Ortam Dosyası (`/etc/trader-telegram/env` — `chmod 600`)

Bu dosya **asla Git'e eklenmez**:
```ini
TELEGRAM_BOT_TOKEN=<BotFather_token>
TELEGRAM_CHAT_ID=<sayisal_ozel_sohbet_kimligi>
TELEGRAM_USER_ID=<sayisal_kullanici_kimligi>
TELEGRAM_DATA_DIR=/var/lib/trader-panel/learner
TELEGRAM_STATE_DIR=/var/lib/trader-telegram
```

## 3. Systemd Servis Şablonu (`/etc/systemd/system/sg-telegram-control.service`)

```ini
[Unit]
Description=SG-ML-Otonom Telegram Kontrol Merkezi (Salt-Okunur)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=trader-panel
Group=trader-panel
WorkingDirectory=/opt/trader
EnvironmentFile=/etc/trader-telegram/env
ExecStart=/opt/trader/.venv/bin/python /opt/trader/scripts/telegram_control_bot.py run
Restart=always
RestartSec=5
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ReadWritePaths=/var/lib/trader-telegram

[Install]
WantedBy=multi-user.target
```

## 4. Kurulum Sonrası Doğrulama Kontrol Listesi

1. **Eksik ayar reddi:** `TELEGRAM_USER_ID` boşken `telegram_control_bot.py once` çıkış kodu `1` dönmelidir.
2. **İlk açılış sessizliği:** Servis ilk kez açıldığında mevcut `notifications_main.jsonl` kayıtları **gönderilmemeli**, `/var/lib/trader-telegram/watermark.json` içinde `initialized: true` yazmalıdır.
3. **Menü testi:** Özel sohbette `/start` gönderilince 6×2 (12 butonlu) Ana Menü gelmeli; butonlar aynı mesajı güncellemelidir.
4. **Yetkisiz erişim testi:** Grup/kanal veya farklı kullanıcıdan gelen isteklere hiçbir yanıt dönmemelidir.
5. **Canlı Kripto 29 tarama açılışı (Sonraki adım):** Kripto 29 için kapanmış 4H + 1D otomatik tarama zamanlayıcısı bağlanıp veri tazeliği doğrulandıktan sonra otomatik yeni sinyal bildirimi aktif hale gelir.
