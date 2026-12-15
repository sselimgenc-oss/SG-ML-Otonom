# DENETİM PAKETİ v2 — FAZ E7 (Denetim Bulguları Düzeltme, Kontrol ve Portföy Doğrulama)

Üretim: 2026-12-15 UTC | Dal: `development/swing-signal-system` | Holdout Kilidi: `< 2026-05-01T00:00:00Z` (0 ihlal)

Bu paket, v1 bağımsız denetim raporlarındaki tüm KRİTİK/YÜKSEK bulguları ve eksik kod taleplerini kapatmak için üretilmiştir. v1'de eksik olan `lifecycle.py` (`evaluate_swing_trade_after_costs`, `summarize_swing_evaluation`), `adapter.py` (`SWING_HOLDOUT_START`), `faz_d3_ingest_long_history.py` ve `universe.production.json` dosyalarının tamamı `kod/` klasörüne eklenmiştir.

## 1. v1 Denetim Bulgularının Kapatılma Durumu

| # | v1 Denetim Bulgusu | E7 Düzeltmesi & Doğrulama Kanıtı |
|--|--|--|
| 1 | `S03B` Darvas `BOX_ACTIVE` kilitlenme (deadlock) | `strategies.py:422-445, 497-514` düzeltildi; `c > frozen_top` (short: `c < frozen_bottom`) kırılım filtreleri geçmezse `INVALIDATED`. Birim testi: `test_e7_audit_fixes.py`. Sonuç: BIST ERA2 `3→15`, ABD ERA2 `2→16`, Emtia `0→4`; ancak `S03B` beklentisi 4 piyasada da negatif (`-0.07R..-0.23R`). |
| 2 | `_CachedFrozen8Engine` eşdeğerlik & soğuma atlaması | `faz_e7_audited_backtest.py`: 300-bar kesmesi kaldırıldı, soğuma ve 2014 ısınma barlarında `evaluate_strategy` artık atlanmıyor. 5 gerçek enstrümanda bar-bar eşdeğerlik testi (`test_e7_audit_fixes.py`): **0 sapma**. |
| 3 | 120-bar kapanmayan işlemlerin düşürülmesi (108/128 N farkı) | `lifecycle.py:387, 471-480`: `force_close_at_end=True` ile 120. barda açık işlemler son kapanıştan MTM kapatıldı. E7 CSV'de çıkışlar arası `N` farkı olan grup: **0 / 128** (tüm senaryolarda 982.452 işlem). |
| 4 | Kronolojik MaxDD tutarsızlığı (166 satır) | İşlemler `(exit_ts, decision_ts, instrument_id)` ile kronolojik sıralandı. Tutarsızlık **166 → 3** satıra indi (kalan 3 satır 2020 başı ERA1→ERA2 sınırını aşan `EX-D` işlemlerinden kaynaklı; sınır aşan oran `%3,2`). |
| 5 | Giriş=sinyal kapanışı, gecikme yokluğu ve 2× maliyet | 3 senaryo çalıştırıldı: `next_open_1x`, `next_open_2x_cost`, `next_open_delay_2x` (`min(high, open+0.25*ATR)` + 2× maliyet). `DUAL_ERA_WINNER`: E6 **369** → `next_open_1x` **356** → `2x` **296** → `delay+2x` **198**. |
| 6 | Eski önbellek karışma riski | Kontrol noktası 7 kaynak dosya + DB boyut/mtime SHA256 özetiyle anahtarlandı (`faz_e7_audited_backtest.py:_compute_run_content_hash`). |
| 7 | Ayırt edicilik / piyasa betası (Placebo & Al-Tut) | `faz_e7_benchmarks_and_controls.py` (100 tekrarlı rastgele giriş + HTF-trend rastgele giriş + eşit ağırlıklı Al-Tut). |
| 8 | BIST TL enflasyonu & Kripto dönem karışımı | `TRY=X` günlük kuru (3.209 gün, `<2026-05-01`, nedensel geri-doldurma) ile **BIST-USD** ve 2018-06 öncesi 7 coin ile **Kripto Ortak-7** çalıştırıldı. |
| 9 | Portföy simülasyonu, Walk-Forward & çoklu test | `faz_e7_portfolio_and_walkforward.py`: %1/%0.5 risk, maks 10/5 eşzamanlı pozisyon, aynı enstrümanda 1 pozisyon; 2019–2025 genişleyen sızıntısız Walk-Forward (`exit_ts < Y-01-01`); 3-aylık blok-bootstrap & White's Reality Check (WRC, `B=1000`). |

## 2. Ana Bulgular (Dürüst Özet)

### A. Placebo ve BIST-USD Gerçekliği (En Kritik Bulgu)
- **ABD (`us_equity`):** Rastgele uzun girişlerin **%100'ü** (`unfiltered_random` ve `htf_trend_random`) `DUAL_ERA_WINNER` oluyor (`EX-D` p95=`0.587R`, `EX-B` p95=`0.556R`). Eşit ağırlıklı Al-Tut CAGR `%34.2`. Dolayısıyla ABD'de `ExpR > 0` tek başına alfa kanıtı değildir; portföyde öne çıkan `C23 EX-F` (`CAGR %35.85, MaxDD %20.23, Sharpe 1.40`) getiriden çok düşüş kontrolü (risk-ayarlı verim) sunuyor.
- **BIST (`bist_equity`):** Nominal TL'de Al-Tut ERA2 `+%1.180` (CAGR `%54`), rastgele giriş geçiş oranı `%74–90`. **USD bazlı (kurdan arındırılmış) BIST'te** medyan `Exp R` `+0.3144R → -0.0007R`, kazanan sayısı **90/108 → 27/108** düştü. Enflasyon/kur arındırmasından sağ çıkanlar: `C16 EX-D` (`+0.574R`), `C09 EX-D` (`+0.457R`), `C10 EX-D` (`+0.332R`), `C23 EX-D` (`+0.293R`), `S03A EX-D` (`+0.237R`).
- **Emtia (`commodity_spot`):** White's Reality Check aile p-değeri **`0.1070`** (> 0.05). Çoklu test düzeltmesi sonrası **hiçbir emtia kombinasyonu %5 düzeyinde istatistiksel olarak anlamlı değildir.** (Ayrıca veri hâlâ roll-ayarlanmamış Yahoo sürekli vadeli.)
- **Kripto (`crypto`):** Rastgele giriş geçiş oranının düşük kaldığı tek piyasa (`EX-G` %1, `EX-B/F` %25–50). Aile WRC `p = 0.0010`. **Kripto Ortak-7** (2018-06 öncesi 7 coin) testinde `C09 EX-D` (`+1.144R`), `C16 EX-D` (`+1.126R`), `C23 EX-D` (`+1.019R`), `C10 EX-D` (`+0.905R`), `C15 EX-D` (`+0.902R`) `htf_trend_random` `EX-D` p95 eşiğini (`0.585R`) aştı. Ancak portföy MaxDD çok yüksek (`%47–68`, %1 risk/işlemde; 2022 ayı yılı `-37.8%`).

### B. Walk-Forward (2019–2025, Sızıntısız `exit_ts < Y-01-01`, `next_open_1x` / `2x`)
- `bist_equity` (nominal TL): Top-3 `7/7` pozitif yıl, OOS ExpR `1.015R` (`2x`: `1.031R`), Zincir MaxDD `%34.7`.
- `us_equity`: Top-3 `6/7` pozitif yıl (2022 `-21.6%`), OOS ExpR `0.296R` (`2x`: `0.258R`), Zincir CAGR `%20.0`, MaxDD `%29.1`.
- `crypto`: Top-3 `5/7` pozitif yıl (2022 `-37.8%`, 2025 `-25.0%`), OOS ExpR `0.488R` (`2x`: `0.495R`), Zincir MaxDD `%72.5`.
- `commodity_spot`: Top-3 `4/7` pozitif yıl (2022–2024 zayıf), OOS ExpR `0.623R` (`2x`: `0.579R`), MaxDD `%21.9`.

### C. Açık Kalan Sınırlamalar (Dürüst Bildirim)
1. **Hayatta kalma yanlılığı (Survivorship bias):** Evren hâlâ bugünün 98 enstrümanı (delist hisseler/coinler yok). ABD ve BIST getirilerini yukarı iter.
2. **Minimum risk mesafesi (Gap-near-stop uç değeri):** `next_open` aşağı gap ile `initial_stop`'un 1 tick üstüne düştüğünde `risk_dist ≈ 0` olup tek işlemde `-4900R` uç değer üretmektedir (BIST `S03A` ham tablosunda gözlendi; portföy simülasyonunda kapasite/aynı-enstrüman filtresi bu işlemi reddettiği için portföyde görünmedi). Canlı/sanal uygulamada `next_open - initial_stop >= 0.25 * ATR` iptal kuralı zorunlu olmalıdır.
3. **Emtia verisi:** Hâlâ Yahoo sürekli vadeli (`GC=F` vb.), spot Dukascopy/OANDA değil.
4. **4S verisi:** BIST/ABD/Emtia için 2015–2026 4S verisi yok (yalnız 1G).
5. **Canlı sermaye kararı:** Bu sonuçlar gerçek sermaye için hâlâ yeterli değildir; yalnızca **sanal ileri test (paper forward test)** adaylarını daraltmak için kullanılmalıdır.

### D. Sanal İleri Test İçin Dondurulması Önerilen Dar Aday Havuzu (Araştırma Önerisi)
1. `C23_KAUFMAN_ER_BO` (`EX-F` / `EX-D`) — ABD #1 Sharpe (`1.40`), Kripto #2 Sharpe (`1.35`), BIST-USD ve Kripto Ortak-7'de sağ kaldı.
2. `C16_120BAR_HIGH_PROX_BO` / `C09_TURTLE_55_BO` (`EX-D` / `EX-B`) — BIST-USD #1/#2, Kripto Ortak-7 #1/#2, BIST WF'de tutarlı.
3. `S03A` (`EX-F` / `EX-D`) — En güçlü çekirdek strateji (ABD Sharpe `1.31`, BIST-USD pozitif); minimum-risk-mesafesi koruması eklenerek.

## 3. Paket İçeriği
- `AUDIT_PACKAGE_FAZ_E7_COMPLETE.md` (bu belge)
- `AUDIT_PROMPT_E7_V2.md` (bağımsız v2 denetim istemi)
- `AUDIT_FAZ_E7_ALL_RESULTS.csv` (512 satır, 3 senaryo)
- `FAZ_E7_AUDITED_BACKTEST_SUMMARY.md`, `FAZ_E7_CONTROLS_SUMMARY.md`, `FAZ_E7_PORTFOLIO_WF_SUMMARY.md`
- `kod/`: `lifecycle.py`, `adapter.py`, `strategies.py`, `exit_policies.py`, `indicators.py`, `faz_d3_ingest_long_history.py`, `faz_e5_candidate_research.py`, `faz_e7_audited_backtest.py`, `faz_e7_benchmarks_and_controls.py`, `faz_e7_portfolio_and_walkforward.py`, `test_e7_audit_fixes.py`, `universe.production.json`
