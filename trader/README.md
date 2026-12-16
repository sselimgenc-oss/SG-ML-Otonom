# Trader — SG-ML-Otonom

Çoklu piyasa (BIST, ABD Hisse, Kripto, Emtia) uzun-yönlü swing sinyal, paper simülasyon ve salt-okunur Telegram izleme katmanı.

## Klasör Yapısı

- `config/` — motor ve strateji ayarları (`engine.*.json`, `budget.json`)
- `deploy/` — systemd servis/timer birimleri ve kurulum betikleri
- `scripts/` — piyasa tarayıcı (`faz_h_paper_runner.py`), anlık stop takipçisi (`live_stop_watcher.py`), CI duman testi
- `src/trader_core/` — çekirdek göstergeler, risk, rejim, defter ve istatistik modülleri
- `src/trader_engine/` — motor, paper broker, kilitler (`LiveExecutionDisabledError`) ve ML1 köprüsü
- `src/trader_ml/` — ML1 özellik çıkarımı ve sıralama modeli
- `src/trader_reports/` — salt-okunur rapor üreticileri
- `src/trader_telegram/` — salt-okunur Telegram kontrol ve bildirim botu (`mode=ro`)
- `paket/` — ortak öğrenme paketi
- `docs/` — teknik şartnameler ve kurulum belgeleri
- `tests/` — otomatik birim ve uçtan uca testler

## Temel Güvenlik Kuralları

1. **Canlı Emir Kilidi:** `live` ve `testnet` modları `LiveExecutionDisabledError` ile kalıcı olarak engellenmiştir.
2. **3 Katmanlı Bildirim İzolasyonu:** Otomatik Telegram bildirimleri yalnızca 5 Ana strateji için üretilir; Gölge ve Gizli Arşiv stratejileri sessizce paper verisi toplar.
3. **Salt-Okunur Telegram:** `trader_telegram` paketi `trader_engine` içe aktarmaz ve SQLite veritabanlarını yalnızca `mode=ro` ile okur.
