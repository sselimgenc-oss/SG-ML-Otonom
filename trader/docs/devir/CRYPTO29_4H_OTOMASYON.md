# Kripto 29 · 4 Saatlik Otomatik Tarama ve Telegram Köprü Rehberi

> **Akış:** Kapanmış 4H + 1D Kripto 29 mumları (`paper_live_bars.sqlite`) → Tazelik doğrulaması (`>= %80`) → Yalnızca 5 Ana Strateji (`C10, C14, C16, C20, C08`) → `notifications_main.jsonl` (dedup) → Salt-okunur kopya yenileme (`/var/lib/trader-panel/learner`) → Telegram Kontrol Merkezi bildirimi.  
> **Güvenlik:** Araştırma holdout deposuna (`faz_d_bars.sqlite`) asla dokunulmaz; otomatik gerçek emir kalıcı olarak kilitlidir.

## 1. Systemd Servis Şablonu (`/etc/systemd/system/sg-crypto29-bridge.service`)

```ini
[Unit]
Description=SG-ML-Otonom Kripto 29 4H Paper Tarayici ve Salt-Okunur Sync
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=trader
Group=trader
WorkingDirectory=/opt/trader
ExecStart=/opt/trader/.venv/bin/python /opt/trader/scripts/crypto29_paper_bridge.py \
  --bars-db /opt/trader/var/paper_live_bars.sqlite \
  --learner-dir /opt/trader/var/learner \
  --sync-dest /var/lib/trader-panel/learner
NoNewPrivileges=yes
PrivateTmp=yes
```

## 2. Systemd 4 Saatlik Zamanlayıcı (`/etc/systemd/system/sg-crypto29-bridge.timer`)

Her 4 saatlik mum kapandıktan 3 dakika sonra (UTC `00:03, 04:03, 08:03, 12:03, 16:03, 20:03`) çalışır:

```ini
[Unit]
Description=SG-ML-Otonom Kripto 29 4H Kapanis Zamanlayicisi

[Timer]
OnCalendar=*-*-* 00,04,08,12,16,20:03:00 UTC
Persistent=true
RandomizedDelaySec=15

[Install]
WantedBy=timers.target
```

## 3. Etkinleştirme ve Tek Seferlik Test (Mevcut VM)

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now sg-crypto29-bridge.timer
sudo systemctl start sg-crypto29-bridge.service
journalctl -u sg-crypto29-bridge.service -n 20 --no-pager
```

Çıktıda `"freshness_ok": true`, `"synced": true` ve `"live_execution_disabled": true` görülmelidir.
