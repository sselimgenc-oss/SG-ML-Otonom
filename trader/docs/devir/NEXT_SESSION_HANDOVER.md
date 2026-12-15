# Sonraki Oturum Devir Notu (`NEXT_SESSION_HANDOVER.md`)

## 1. Güncel Durum (2026-12-15)
- **Depo & Dal**: `SG-ML-Otonom`, dal `development/swing-signal-system` (`PR #3` ile `main`'e merge için hazır).
- **Tam Devir Özeti**: Yeni oturum / ChatGPT devri için [TAKIM_LIDERI_DEVIR_FORMU.md](file:///home/antigravity/sselimgenc-oss/SG-ML-Otonom/trader/docs/devir/TAKIM_LIDERI_DEVIR_FORMU.md) dosyasına bak.
- **Tamamlanan Son Paketler (FAZ E8 → Paper Test Kurulumu)**:
  - **FAZ E8 Temiz Backtest & Katalog**: Tüm 32 strateji (`8 çekirdek` + `24 aday C01–C24`) sıfır-lookahead, `2× masraf`, `geç giriş (+0.25 ATR)` ve `0× kaldıraç spot MTM` ile doğrulandı (`FAZ_E8_CLEAN_BACKTEST_SUMMARY.md`, `FAZ_E8_ALL_32_STRATEGIES_TABLE.md`, `FAZ_E8_SWING_CATALOG_32.md`).
  - **Onaylanan 3 Katmanlı Strateji Sözleşmesi (`config/paper_strategies.json`)**: **5 Ana** (`C10, C14, C16, C20, C08`) + **12 Gölge** (`S03A, S05A, C09, C06, C15, C19, C03, C17, C05, C18, C23, C24`) + **15 Gizli Arşiv** (kalanlar); Kripto `%0.5` / diğerleri `%1.0` risk, `>= 0.25 ATR` min stop, `> 0.25 ATR` geç giriş reddi, aynı enstrümanda tek pozisyon + bildirim birleştirme, BIST TRY+USD kayıt.
  - **32 Strateji Çekirdek + ML1 + Paper Runner + Pano A**: `src/trader_engine/swing/candidates.py`, `scripts/faz_f_ml1_shadow.py` (`main5`/`main_shadow`/`all32` + `--save-model`), `scripts/faz_h_paper_runner.py` (3 katmanlı DB/Pano A çıktısı) eklendi ve **84/84 test** geçti.
  - **Pano Kararı**: Tek ana pano **Pano A (`trader_panel`)**; Pano B (`dashboard.html`) kullanılmıyor.

## 2. Sıradaki Adım
1. **Canlı Paper Operasyon Kurulumu (Sunucu/PC)**: Pano A'yı (`trader_panel`, 127.0.0.1:8787) Tailscale/SSH tüneli üzerinden PC + telefondan senkron erişime açmak, Kripto-29 için 4 saatlik mum kapanışı zamanlayıcısını (`cron`/`systemd`) bağlamak ve Telegram bildirimlerini (`faz_g_telegram_digest.py`) yalnızca 5 Ana strateji için devreye almak.
2. **Diğer Piyasaların Canlı Veri Anahtarları**: ABD 30 (`Alpaca`), Emtia 9 (`OANDA`/`Dukascopy`), BIST 30 (`BIST DataStore`) anahtarları geldikçe aynı paper motoruna bağlamak.

## 3. Kırmızı Çizgiler (Değiştirilmeyecek Kurallar)
- Canlı/testnet emir kilidini (`LiveExecutionDisabledError`) ASLA gevşetme.
- Holdout dönemine (`>= 2026-05-01`) ASLA erişme.
- Enstrüman seçme (`TD-014`); TradingView Essential / Vakıfbank Mobil kazıma yapma.
- Harici veri eksikliğinde `F10/F13/F14/F23/F24` için sahte sayı üretme (`None` + `missing_reason` koru).
