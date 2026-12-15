# Sonraki Oturum Devir Notu (`NEXT_SESSION_HANDOVER.md`)

## 1. Güncel Durum (2026-12-15)
- **PR #5 (Telegram Kontrol Merkezi 12B–12E):** `trader/src/trader_telegram/` (salt-okunur 12 butonlu menü, sayısal `TELEGRAM_USER_ID` + `TELEGRAM_CHAT_ID` kilidi, Gün/Hafta/Ay/Tümü performans, ML1 kovaları, BIST TRY/USD, yalnızca Ana 5 bildirim + ilk açılış geçmiş atlama + PNG R grafiği) ve `TELEGRAM_12E_KURULUM.md` `main` dalına birleşti.
- **PR #6 & PR #7 (Kripto 29 4H + 1D Otomasyon Köprüsü & Sync):** `scripts/crypto29_auto_scanner.py`, `scripts/crypto29_paper_bridge.py`, `scripts/sync_panel_readonly.py` (8 dosyalık SQLite Backup API + `journal_mode=DELETE` kopyalayıcı) ve `CRYPTO29_4H_OTOMASYON.md` `main` dalına birleşti.
- **PR #8 (Paper Performans & ML1 Kalibrasyon):** `scripts/ml1_paper_calibration.py` (`ECE`, skor kovaları, Üst %30 vs taban lift, atomik `durum.json` güncelleme; otomatik değişiklik kapalı) eklendi.
- **Onaylanan 3 Katmanlı Strateji Sözleşmesi (`config/paper_strategies.json`) & Pano A:** Aynen korunuyor (web geliştirmesi askıda).

## 2. Sıradaki adım

1. **Mevcut VM'de etkinleştirme:** `TELEGRAM_12E_KURULUM.md` (Telegram Kontrol Merkezi servisi) ve `CRYPTO29_4H_OTOMASYON.md` (Kripto 29 4H zamanlayıcı + 8 dosyalık salt-okunur sync) kurulumlarını tamamla.
2. **Öncelik 4 (Veri anahtarları hazır olduğunda):** ABD 30 (`Alpaca`), BIST 30 (`BIST EOD`) ve Emtia 9 (`OANDA/Dukascopy`) kaynaklarını aynı ayrı paper bar deposuna bağla.

## 3. Kırmızı Çizgiler (Değiştirilmeyecek Kurallar)
- Canlı/testnet emir kilidini (`LiveExecutionDisabledError`) ASLA gevşetme.
- Holdout dönemine (`>= 2026-05-01`) ASLA erişme.
- Enstrüman seçme (`TD-014`); TradingView Essential / Vakıfbank Mobil kazıma yapma.
- Harici veri eksikliğinde `F10/F13/F14/F23/F24` için sahte sayı üretme (`None` + `missing_reason` koru).
