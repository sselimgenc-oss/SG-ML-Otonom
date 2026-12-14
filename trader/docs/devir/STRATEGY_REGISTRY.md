# Strateji Sicili (`STRATEGY_REGISTRY.md`)

- **Güncelleme Tarihi**: 2026-12-14 (Paket 1 + Paket 2 Kod Doğrulaması)
- **Hedef Sözleşme Kaynağı**: `SWING_RESEARCH_R2_1.zip` (SHA256 `67b0a703116a9c3a95a7ba1efea9299cd6495026ca84821a6a6288c13b3b6e85`, Sürüm `2.1.0`) — **NOT: Arşiv henüz yerel depoda mevcut değildir; aşağıdaki tablo yerel kaynak koddaki doğrulanmış gerçek uygulamayı yansıtır ve R2.1 arşivi gelene kadar kaynak sözleşmeyle bağımsız doğrulanmış sayılmaz.**
- **Uygulama Konumu**: `trader/src/trader_engine/swing/` (`strategies.py`, `exit_policies.py`, `indicators.py`, `lifecycle.py`, `features.py`)

## 1. Aktif 8 Dondurulmuş Strateji (15 Strateji-TF Kombinasyonu — Doğrulanmış Kod)

| Strateji | Kod Adı / Aile | Tetik TF | HTF Eşlemesi | Isınma (LTF / HTF) | Varsayılan Çıkış | Gerçek Uygulanan Çekirdek Kural (`strategies.py`) | BIST Nakit Short |
|---|---|---|---|---|---|---|---|
| `S01A` | Sade EMA20 Trend Pullback | `1h`, `4h` | `1h→4h`, `4h→1d` | `120 / 120` | `EX-A` | HTF `EMA20>EMA50` ve `Close>EMA50`, LTF `EMA20` dokunuşu + yönlü kapanış, `Close<EMA50` invalidation, stop `[0.5..2.5] ATR` | Engelli (`NEG_TREND_ALERT` / `EXIT`) |
| `S01B` | Filtreli EMA Trend Pullback | `1h`, `4h` | `1h→4h`, `4h→1d` | `250 / 250` | `EX-B` | HTF `EMA20>EMA50>EMA200` + `sep > 0.5 ATR`, LTF `EMA20` dokunuşu + `close_pos >= 0.65` + `retrace <= 0.75`, 2 ardışık `EMA50` kırılımı invalidation | Engelli (`NEG_TREND_ALERT` / `EXIT`) |
| `S02A` | Sade Breakout Retest (FSM) | `1h`, `4h` | `1h→4h`, `4h→1d` | `120 / 120` | `EX-B` | 8 durumlu kalıcı Retest FSM (`StateStore` kalıcı), `L_bo` donuk, aynı mum yasak, öncelik `INVALIDATED > EXPIRED > ENTRY_READY`, HTF `EMA20/EMA50` | Engelli (`NEG_TREND_ALERT` / `EXIT`) |
| `S02B` | Hacim & Dar Aralıklı Retest (FSM) | `1h`, `4h` | `1h→4h`, `4h→1d` | `120 / 120` | `EX-B` | 8 durumlu kalıcı Retest FSM + kırılım `Vol >= 1.5*VolSMA`, retest `Vol < 0.85*VolSMA`, `Range < ATR`, `close_pos >= 0.65` | Engelli (`NEG_TREND_ALERT` / `EXIT`) |
| `S03A` | Donchian Trend Breakout | `4h`, `1d` | `4h→1d`, `1d→1w` | `120 / 60` | `EX-A` | Nedensel `[t-20:t]` `DC_CLOSE` / `DC_HIGH_LOW` kırılımı + `2.0 ATR` stop *(Açık: HTF barları ısınmada kontrol edilir ama `_eval_s03a` içinde filtrelenmez; R2.1 arşiviyle teyit beklenir)* | Engelli (`NEG_TREND_ALERT` / `EXIT`) |
| `S03B` | Gerçek Darvas Box Breakout (FSM) | `4h`, `1d` | `4h→1d`, `1d→1w` | `250 / 60` | `EX-B` | 9 durumlu kalıcı Darvas FSM (`StateStore` kalıcı), 3 bar tavan + 3 bar taban + `BOX_ACTIVE` dondurulmuş kutu + `EMA200` + `Vol >= 1.5*VolSMA` *(Açık: HTF barları `_eval_s03b` içinde filtrelenmez; R2.1 arşiviyle teyit beklenir)* | Engelli (`NEG_TREND_ALERT` / `EXIT`) |
| `S04A` | Bollinger Volatility Squeeze | `1h`, `4h` | `1h→4h`, `4h→1d` | `140 / 120` | `EX-A` | `Bollinger(20, 2.0, ddof=0)`, son 3 barda `BBW <= P20(100)` sıkışması + genişleme + bant kırılımı + HTF `EMA20/EMA50` | Engelli (`NEG_TREND_ALERT` / `EXIT`) |
| `S05A` | Weinstein Günlük Trend Referansı | `1d` | `1d→1w` | `120 / 50` | `EX-A` | 1W `SMA10`/`SMA40` eğim+sıra ile Stage 2 (Long) / Stage 4 (Short) + 1D `SMA50` dokunuşu & geri dönüşü (Stage 1/3 işlem yok) | Engelli (`NEG_TREND_ALERT` / `EXIT`) |

*Toplam desteklenen kombinasyon: 7 strateji × 2 TF (`S01A/S01B/S02A/S02B/S04A`: `1h,4h`; `S03A/S03B`: `4h,1d`) + `S05A` × 1 TF (`1d`) = **15 kombinasyon** (`SUPPORTED_15_PAIRS`).*

## 2. Yedi Bağımsız Çıkış Politikası (`swing/exit_policies.py` + `SignalOnlyPipeline` / `Engine.step_virtual_positions`)

| Kod | Doğrulanmış Uygulama |
|---|---|
| `EX-A` | EMA / SMA / ters Donchian kapanış çıkışı (veya HTF evre bozulması) |
| `EX-B` | Monoton Chandelier Exit (bar `k` kapanışında güncellenir, asla geriye gevşemez) |
| `EX-C` | Kısmi kâr (%40 @ 2R) + Break-Even + kalan %60 Chandelier Exit |
| `EX-D` | Yapısal trend bozulması (onaylı `p+3` HL/LH kırılımı) |
| `EX-E` | Zaman stopu (`N_time` bar sonunda kâr `< 0.5*ATR14[entry]` ise kapanış çıkışı) |
| `EX-F` | Break-Even (`>= 1.0R` MFE) + Monoton Chandelier Exit |
| `EX-G` | Sabit R hedefi (aynı barda muhafazakâr `SL > TP` önceliği ve gap-through `open[k]` dolumu) |

## 3. Arşivlenen Stratejiler
- `neon_v1` (4 Neon setup): Geçmiş araştırma olarak korunur (`signal_only` modunda varsayılan kullanımı kapalıdır).
- `bos`: Eski çekirdek uyumluluk stratejisi (regresyon testleri için korunur).
