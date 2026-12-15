# Sonraki Oturum Devir Notu (`NEXT_SESSION_HANDOVER.md`)

## 1. Güncel Durum (15 Aralık 2026 · `main`)
- **Tüm 5 öncelik tamamlandı (PR #5 → PR #14) ve Google Cloud VM'de (`sg-ml-otonom`) canlıya alındı.**
- **Telegram Kontrol Merkezi (`sg-telegram-control.service`):** `active (running)`, salt-okunur, 12 butonlu menü, PNG R grafiği, yalnızca 5 Ana Strateji bildirimi, 10 dosyalık salt-okunur sync (`/var/lib/trader-panel/learner/`).
- **98 Enstrüman Otomatik Tarama (Sıfır Piyasa API Anahtarı):**
  - Kripto 29: 4H + 1D (`sg-crypto29-bridge.timer`, her 4 saatte bir UTC `:03`).
  - ABD 30 + BIST 30 + Emtia 9 + `USDTRY=X` + ML1 Kalibrasyon: Günlük (`sg-multimarket-daily.timer`, her gün `21:30 UTC` / `00:30 TSİ`).
- **Web Pano Temizliği:** Repodaki kullanılmayan web dosyaları (PR #12) ve Google Cloud'daki Cloud Run / pano kovaları temizlendi; yalnızca VM ve `sg-ml-otonom-backup-2026` yedek kovası korundu.
- Ayrıntılı tablo ve kurallar: [TAKIM_LIDERI_DEVIR_FORMU.md](TAKIM_LIDERI_DEVIR_FORMU.md).

## 2. Sıradaki Olası Geliştirmeler
1. Canlı 4H/1D sinyallerin `ledger.sqlite` sanal pozisyon açma/kapanış (stop/hedef) takibi ve Telegram kapanış bildirimlerinin gözlemlenmesi.
2. OKX'teki 2 coin (`LEO-USDT`, `CRO-USDT`) için 205+ 4H bar derinliğine ulaşacak 2-3 sayfalık çekim iyileştirmesi.
3. Yeterli yeni paper işlemi biriktikçe `ml1_paper_calibration.py` sonuçlarına göre (proje sahibi onayıyla) ML1 süzme değerlendirmesi.

## 3. Kırmızı Çizgiler
- Canlı/testnet emir kilidini (`LiveExecutionDisabledError`) ASLA gevşetme.
- Araştırma holdout dönemine (`>= 2026-05-01`, `faz_d_bars.sqlite`) ASLA dokunma.
- Enstrüman seçme (`TD-014`); TradingView / Vakıfbank kazıma yapma; sır/token commit etme.
