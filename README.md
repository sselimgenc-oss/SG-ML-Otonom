# SG-ML-Otonom

Çoklu piyasa (BIST, ABD Hisse, Kripto, Emtia) uzun-yönlü (long-only) swing sinyal ve paper takip sistemi.

| Klasör | İçerik |
|---|---|
| [`trader/`](trader/) | **Ana sistem:** çekirdek göstergeler, paper tarayıcı, anlık stop takipçisi, ML1, salt-okunur Telegram botu, testler ve systemd birimleri |
| [`trader/docs/`](trader/docs/README.md) | Teknik şartnameler ve operasyon belgeleri |
| [`.github/`](.github/) | Otomatik CI test akışı (`tests.yml`) |

**Güncel Durum (v8):**
- **Piyasalar & Zamanlayıcılar:** Her piyasa kendi kapanış saatinde taranır (BIST, ABD, Emtia günlük; Kripto 4 saatlik) + `live_stop_watcher.py` anlık stop takibi yapar.
- **Strateji & ML1:** 32 strateji 3 katmanlı izolasyonla (5 Ana bildirimli, 12 Gölge, 15 Gizli Arşiv) paper verisi toplar; piyasa bazlı gerçekçi komisyon/kayma (BIST 46 / Kripto 28 / Emtia 24 / ABD 16 bps) ve simetrik geç-giriş filtresi aktiftir.
- **Güvenlik Kilitleri:** Canlı emir yürütme kalıcı olarak kapalıdır (`LiveExecutionDisabledError`), Telegram botu salt-okunurdur (`mode=ro`) ve holdout veritabanı kilitlidir.
