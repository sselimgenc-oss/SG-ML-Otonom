# V4 uygulama notları (belirsiz noktalar ve seçilen en literal okuma)

- PDH/PDL: önceki takvim (UTC) günü, kapalı 15m barların max high / min low'u; veride eksik gün varsa seviye NaN (tetik yok).
- Bir barın seviyesi = barın AÇILIŞ gününe göre önceki gün. "Son 3 bar" tetik barı dahil, gün sınırını aşabilir; seviye tetik barının gününden alınır.
- "Gün/seviye/TF/yön başına ilk tetik": tetik barının açılış günü; ilk tetik, sonradan maliyet filtresi veya açık pozisyon nedeniyle elense bile sayılır (sonraki tetik alınmaz).
- Bağlam yalnız 4h trend (h4_trend); 15m için v1/v2'deki 1h EMA20/50 onayı KULLANILMAZ.
- ATR14 = tetik TF'sinin kendi ATR14'ü. Stop = son 3 barın min low'u (short: max high) -/+ 0.1*ATR14; taban yok. Giriş sonraki 15m open; open stop'un ötesindeyse (risk<=0) sinyal atılır.
- Maliyet filtresi ve 96 saat zaman çıkışı v2'nin `plan_trade` kodunu kullanır (`v4` bloğu max_cost_r/hold_hours sağlar; v2/v3 blokları yok). Yan etki: v2 maliyet filtresi (2*taker+2*slip)/risk.
- Özellikler aynı; tek değişiklik: `stop_atr` özelliği setup="sweep" için de |stop-kapanış|/ATR (NaN kalmasın).
- Arm C: HTF (4h) trend yönünde rastgele 15m girişler (bir önceki kapalı bar bilgisi); stop mesafesi (ATR cinsinden) OOS adaylarının |kapanış-stop|/ATR ampirik dağılımından çekilir; diğer her şey (maliyet filtresi, 2R, 96h) aynı. Arm D: önceki gibi.
- GA: 1-0.05/K iki yönlü, K=4 -> persantil 0.625/99.375 (%98.75). Gate n>=300 gevşetilmedi.
- Model logreg (config ml.model); OOS model seçimi yok. Tek koşu yapıldı: `docs/v4_raw/BTC_wf.txt`.
- XAU/SPX/OIL'de v4 yalnız ileri paper (bu repoda config_v4 enstrümanları var, değerlendirme yok).
