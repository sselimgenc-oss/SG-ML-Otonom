# SG-ML-Otonom — Güncel Üretim Durumu (Paper Modu)

- **Çalışma Modu:** Salt-okunur / Sanal İşlem (`paper`), canlı/testnet emir gönderimi kalıcı olarak kilitli (`LiveExecutionDisabledError`; eski Binance Futures broker kodları kaldırıldı).
- **Aktif Stratejiler:** **32 bağımsız strateji** tamamı `main` katmanında (`one_position_per_instrument: false`, birbirini bloklamadan yarışır; `shadow: []`, `hidden_archive: []`).
- **Telegram Arayüzü:** **Sessiz pano modu** (`notify: false`, anlık push kapalı) ve **5 aile Türkçe isimleri** (`Kırılım-1..7`, `Sıkışma-1..6`, `Pullback-1..7`, `Dip-1..5`, `Trend-1..7`).
- **Aktif Evren:** **104 enstrüman** (`35` Kripto 4H/1D, `30` ABD 1D, `30` BIST 1D, `9` Emtia 1D) — kaynak: `trader/config/universe.production.json`.
- **Sunucu Servisleri:** Canlı VM systemd birimleri `trader/deploy/systemd/` altında senkronizedir.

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
